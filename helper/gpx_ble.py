# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only, capability-gated Bluetooth GPX import for bonded handhelds.

Raw GPX over advertised OBEX FTP; otherwise an explicitly distinct experimental
FIT-to-GPX mode using the existing legacy Garmin GFDI activity transport.
No attempt to emulate undocumented Garmin Explore sync or ANT+.
"""
from contextlib import contextmanager
import datetime as dt
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import xml.etree.ElementTree as ET

import fit
import gpx
import gpx_usb
from bluez import DEVICE,PROPS,FTP
from gfdi import Session,ProtocolError,directory,catalog_summary,MAX_DIRECTORY
from oecommon import digest,read,validate

OBEX='org.bluez.obex'
CLIENT=OBEX+'.Client1'
TRANSFER=OBEX+'.Transfer1'
FILES=OBEX+'.FileTransfer1'
MAX_FILES=300
MAX_SECONDS=600

def filename(name):
    return isinstance(name,str) and 0<len(name)<=255 and name not in ('.','..') and not re.search(r'[\\/\x00-\x1f\x7f]',name)

def fit_to_gpx(raw):
    """Convert recorded positions only; no fabricated timestamps or interpolation."""
    if validate(raw)!='activity':raise ValueError('unsupported')
    activity=fit.activity_data(raw)
    if activity.state!=fit.FileState.WHOLE:raise ValueError('damaged')
    root=ET.Element('gpx',version='1.1',creator='openExpress-UT',
                    xmlns='http://www.topografix.com/GPX/1/1')
    trk=ET.SubElement(root,'trk')
    ET.SubElement(trk,'name').text='Recorded FIT activity'
    segment=None
    previous=None
    points=0
    for sample in activity.samples:
        lat,lon=sample.latitude,sample.longitude
        if lat is None or lon is None or not (-90<=lat<=90 and -180<=lon<=180):
            segment=None
            previous=None
            continue
        try:stamp=dt.datetime.fromtimestamp(sample.time,dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
        except (ValueError,OverflowError,OSError):
            segment=None;previous=None
            continue
        if segment is None or previous is None or sample.time<=previous or sample.time-previous>300:
            segment=ET.SubElement(trk,'trkseg')
        point=ET.SubElement(segment,'trkpt',lat=f'{lat:.8f}',lon=f'{lon:.8f}')
        if sample.altitude is not None and math.isfinite(sample.altitude):
            ET.SubElement(point,'ele').text=f'{sample.altitude:.2f}'
        ET.SubElement(point,'time').text=stamp
        previous=sample.time
        points+=1
        if points>100000:raise ValueError('limit')
    if not points:raise ValueError('no-gps')
    result=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    gpx.inspect(result)
    return result,points

def check_device(bluez,device):
    props=bluez.interface(device['path'],PROPS)
    if not props.Get(DEVICE,'Paired',timeout=5) or str(props.Get(DEVICE,'Address',timeout=5)).upper()!=device['address'].upper():
        raise ProtocolError('not-paired')
    return props

class Obex:
    """BlueZ session-bus FTP client; no PUT, delete, rename or remote mkdir."""
    def __init__(self,bluez,device,tick):
        self.bluez,self.device,self.tick=bluez,device,tick
        self.dbus=bluez.dbus
        self.session=None
    def interface(self,path,interface):
        return self.dbus.Interface(self.bus.get_object(OBEX,path),interface)
    @contextmanager
    def connect(self):
        props=check_device(self.bluez,self.device)
        if FTP not in {str(u).lower() for u in props.Get(DEVICE,'UUIDs',timeout=5)}:
            raise ProtocolError('no-ftp')
        try:
            self.bus=self.dbus.SessionBus()
            self.client=self.interface('/org/bluez/obex',CLIENT)
        except self.dbus.DBusException as exc:
            raise ProtocolError('obex-unavailable') from exc
        options={'Target':'ftp'}
        if re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',self.device.get('adapter_address','')):
            options['Source']=self.device['adapter_address']
        try:
            self.session=self.client.CreateSession(self.device['address'],self.dbus.Dictionary(options,signature='sv'),timeout=30)
        except self.dbus.DBusException as exc:
            name=exc.get_dbus_name() or ''
            raise ProtocolError('obex-unavailable' if name.endswith(('ServiceUnknown','NameHasNoOwner','Spawn.ExecFailed')) else 'obex-connect') from exc
        try:
            self.ftp=self.interface(self.session,FILES)
            yield self
        finally:
            try:self.client.RemoveSession(self.session,timeout=8)
            except self.dbus.DBusException:pass
    def list(self):
        self.tick()
        result=self.ftp.ListFolder(timeout=20)
        if len(result)>10000:raise ProtocolError('limit')
        entries=[]
        seen=set()
        for row in result:
            name=str(row.get('Name',''))
            kind=str(row.get('Type','')).lower()
            if not filename(name) or kind not in ('file','folder'):continue
            if name.casefold() in seen:raise ProtocolError('ambiguous')
            seen.add(name.casefold())
            entries.append((name,kind,int(row.get('Size',-1))))
        return entries
    def cd(self,name):
        if not filename(name) and name!='..':raise ProtocolError('folder')
        self.tick()
        self.ftp.ChangeFolder(name,timeout=20)
    def get(self,name,size,target):
        if not filename(name) or not name.lower().endswith('.gpx') or not 0<size<=gpx.LIMIT:
            raise ValueError('size')
        check_device(self.bluez,self.device)
        transfer=None
        completed=False
        events={}
        # BlueZ may remove a completed short transfer quickly. Listen before
        # requesting it, and only accept status from this session's own path.
        def changed(interface,update,invalidated,path=None):
            if path and str(path).startswith(str(self.session)+'/transfer'):
                events.setdefault(str(path),{}).update(update)
        signal=self.bus.add_signal_receiver(changed,signal_name='PropertiesChanged',
                    dbus_interface=PROPS,bus_name=OBEX,arg0=TRANSFER,path_keyword='path')
        try:
            transfer,initial=self.ftp.GetFile(str(target),name,timeout=20)
            props=self.interface(transfer,PROPS)
            deadline=time.monotonic()+120
            last_size=-1
            while True:
                self.tick()
                self.bluez.pump()
                state=dict(initial)
                state.update(events.get(str(transfer),{}))
                if state.get('Status') not in ('complete','error'):
                    try:state.update(props.GetAll(TRANSFER,timeout=8))
                    except self.dbus.DBusException:
                        self.bluez.pump()
                        state.update(events.get(str(transfer),{}))
                        if state.get('Status') not in ('complete','error'):
                            raise ProtocolError('obex-transfer')
                status=str(state.get('Status','queued'))
                transferred=int(state.get('Transferred',0))
                if int(state.get('Size',size))!=size or transferred>size or transferred>gpx.LIMIT:
                    raise ProtocolError('bad-size')
                if target.exists() and (target.is_symlink() or target.stat().st_size>size):
                    raise ProtocolError('bad-size')
                if status=='complete':
                    completed=True
                    raw=read(target,gpx.LIMIT)
                    if len(raw)!=size:raise ProtocolError('bad-size')
                    return raw
                if status=='error':raise ProtocolError('obex-transfer')
                if transferred>last_size:
                    last_size=transferred
                    deadline=time.monotonic()+120
                if time.monotonic()>deadline:raise ProtocolError('timeout')
                time.sleep(.2)
        finally:
            signal.remove()
            if transfer and not completed:
                try:self.interface(transfer,TRANSFER).Cancel(timeout=5)
                except self.dbus.DBusException:pass

def choose_folder(entries,label):
    return next((name for name,kind,_ in entries if kind=='folder' and name.casefold()==label),None)

def pull_raw(client,downloads,progress):
    """Only descend Garmin/GPX, or GPX if the server advertises that as its root."""
    _,incoming=gpx_usb.folders(downloads)
    result=dict(added=0,skipped=0,failed=0,tracks=0,routes=0,waypoints=0,count=0)
    root=client.list()
    garmin=choose_folder(root,'garmin')
    if garmin:
        client.cd(garmin)
        root=client.list()
    folder=choose_folder(root,'gpx')
    if not folder:raise ProtocolError('folder')
    client.cd(folder)
    def walk(depth):
        if depth>8:return
        for name,kind,size in client.list():
            if kind=='folder' and depth<8:
                client.cd(name)
                try:walk(depth+1)
                finally:client.cd('..')
            elif kind=='file' and name.lower().endswith('.gpx'):
                if result['count']>=MAX_FILES:raise ProtocolError('limit')
                if not 0<size<=gpx.LIMIT:
                    result['failed']+=1
                else:
                    if shutil.disk_usage(incoming).free<gpx.LIMIT+16*1024**2:raise ProtocolError('storage')
                    # Directory owned by the helper, not a path chosen by the remote.
                    with tempfile.TemporaryDirectory(dir=incoming,prefix='.obex-') as tmp:
                        raw=client.get(name,size,Path(tmp)/'download')
                    try:summary=gpx.inspect(raw)
                    except ValueError:result['failed']+=1
                    else:
                        added,_=gpx_usb.local_copy(incoming,name,raw)
                        result['added' if added else 'skipped']+=1
                        if added:
                            for key,value in summary.items():result[key]+=value
                result['count']+=1
                progress(**result)
    walk(0)
    return result

def pull_tracks(bluez,device,cid,downloads,tick,progress,scan_release=None):
    _,incoming=gpx_usb.folders(downloads)
    result=dict(added=0,skipped=0,failed=0,no_gps=0,count=0,total=0,points=0)
    kwargs={"scan_release":scan_release} if scan_release is not None else {}
    with bluez.connect(device,tick,trace=progress,**kwargs) as transport:
        transport.register(cid)
        session=Session(transport,cid,trace=progress,active_sync=bool(device.get('gps')))
        if device.get('gps'):
            session.active_initialize()
        else:
            session.initialize()
        # Avoid a database write for every file-transfer fragment. Keep only
        # explicit authentication diagnostics during the transfer itself.
        session.trace=lambda **kw:progress(**kw) if kw.get("stage")=="application-authentication" else None
        progress(stage='catalog-request')
        raw=session.download(0,MAX_DIRECTORY)
        if device.get('gps'):progress(**catalog_summary(raw),catalog_bytes=len(raw))
        entries=directory(raw,subtypes=(4,))
        result['total']=len(entries)
        progress(stage='import-tracks',**result)
        for index,number,size,stamp in entries:
            tick()
            if result['count']>=MAX_FILES:raise ProtocolError('limit')
            if not 0<size<=gpx.LIMIT:
                result['failed']+=1
            else:
                if shutil.disk_usage(incoming).free<2*gpx.LIMIT+16*1024**2:raise ProtocolError('storage')
                raw=session.download(index,gpx.LIMIT,expected=size)
                try:converted,points=fit_to_gpx(raw)
                except (ValueError,fit.FitError) as exc:
                    result['no_gps' if str(exc)=='no-gps' else 'failed']+=1
                else:
                    added,_=gpx_usb.local_copy(incoming,'ble-fit-'+digest(raw)+'.gpx',converted)
                    result['added' if added else 'skipped']+=1
                    if added:result['points']+=points
            result['count']+=1
            progress(**result)
    if not result['total']:raise ProtocolError('no-activities')
    return result

def run(bluez,device,mode,cid,downloads,update,tick,scan_release=None):
    start=time.monotonic()
    def bounded_tick():
        if time.monotonic()-start>MAX_SECONDS:raise ProtocolError('timeout')
        tick()
    if mode=='link-connect':
        return bluez.establish_link(device,bounded_tick,trace=update)
    if mode=='probe':
        return bluez.inspect_services(device,bounded_tick,trace=update)
    if mode in ('handshake-ml-rx','handshake-ml-tx','handshake-legacy'):
        # Diagnostic only: a normal bonded application handshake and a single
        # file-type query, no directory or file download, no sync-complete.
        with bluez.connect(device,bounded_tick,mode=mode.removeprefix('handshake-'),trace=update) as transport:
            transport.register(cid)
            result=Session(transport,cid,trace=update).inspect_handshake()
        return dict(result,stage='handshake-complete')
    if mode in ('observe-companion','catalog','active-catalog'):
        with bluez.connect(device,bounded_tick,mode='ml-rx',trace=update) as transport:
            transport.register(cid)
            session=Session(transport,cid,trace=update,active_sync=mode=='active-catalog')
            result=session.active_initialize() if mode=='active-catalog' else session.inspect_handshake()
            if mode=='observe-companion':
                observation=session.observe(60)
                result=dict(session.file_types or result,**observation,stage='observation-complete')
            else:
                update(stage='catalog-request')
                # Only request file zero (directory metadata), not any user file.
                # Avoid status writes for each directory-data chunk.
                session.trace=lambda **kw:update(**kw) if kw.get('last_message')!=5004 else None
                raw=session.download(0,MAX_DIRECTORY)
                result.update(catalog_summary(raw),catalog_bytes=len(raw),received_message_ids=sorted(session.received_ids),stage='catalog-complete')
                if mode=='active-catalog':
                    # Report the catalog immediately, then keep the real
                    # session open for the user to observe the pairing screen.
                    update(**result)
                    session.trace=update
                    result.update(session.observe(30),received_message_ids=sorted(session.received_ids),stage='active-catalog-complete')
        return result
    if mode=='files':
        with Obex(bluez,device,bounded_tick).connect() as client:
            return pull_raw(client,downloads,update)
    if mode=='tracks':
        return pull_tracks(bluez,device,cid,downloads,bounded_tick,update,scan_release=scan_release)
    raise ProtocolError('invalid')
