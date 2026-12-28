# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, out-of-confinement Bluetooth companion service."""
import fcntl
import os
import re
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from oecommon import DATA,LIMIT,database,digest,get,put,read,validate,import_target
from gfdi import Session,ProtocolError,directory,MAX_DIRECTORY
from bluez import BlueZ
import gpx
import gpx_ble

INBOX=DATA/'inbox'
BUSY=set(gpx.BLE_BUSY)
AUTO_PERIOD=15*60

def update(**fields):
    with database() as db:
        state=get(db,'ble_live',{})
        state.update(fields,heartbeat=time.time())
        put(db,'ble_live',state)

def identity(device):
    # Bonded identity scoped to adapter; never display/store raw MAC outside BlueZ.
    adapter=device['path'].rsplit('/',1)[0]
    return digest(('ble:'+adapter+':'+device['address'].upper()).encode())

def candidates(bluez):
    found={}
    for d in bluez.candidates():
        key=identity(d)
        if key in found:
            raise ProtocolError('ambiguous')
        found[key]=d
    return found

def device_view(key,d,discovery=False):
    view=dict(id=key,name=d['name'],connected=d['connected'],gps=d.get('gps',False),ftp=d.get('ftp',False),gfdi=d.get('gfdi',False))
    if d.get('gps'):
        # Suffix distinguishes same-name identities without publishing a full MAC.
        view.update(identity_suffix=d['address'][-8:],address_type=d.get('address_type','unknown'),paired=d.get('paired',True),bonded=d.get('bonded',True))
    if discovery:view.update(fresh=bool(d.get('fresh')),blocked=bool(d.get('blocked')),rssi=d.get('rssi') if d.get('fresh') else None)
    return view

def client_id():
    with database() as db:
        value=get(db,'ble_client')
        if not isinstance(value,int) or not 1<value<2**64:
            value=secrets.randbits(64)|2
            put(db,'ble_client',value)
        return value

def persist(raw,key,entry,force=False):
    index,number,size,stamp=entry
    if len(raw)!=size or not 0<size<=LIMIT:
        raise ValueError('size')
    kind=validate(raw)
    checksum=digest(raw)
    target=import_target(INBOX,checksum,kind)
    with tempfile.NamedTemporaryFile(dir=DATA,prefix='.ble-part-') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
        try:
            os.link(f.name,target)
            added=True
        except FileExistsError:
            if digest(read(target))!=checksum:
                raise ValueError('damaged')
            added=False
    with database() as db:
        db.execute('INSERT OR REPLACE INTO transfers VALUES(?,?,?,?,?)',
                   (key,f'ble/{index}/{number}',f'{size}:{stamp}',checksum,time.time()))
        put(db,'revision',str(time.time_ns()))
    return added,kind

def existing(key,entry):
    index,number,size,stamp=entry
    if not stamp:
        return False
    with database() as db:
        hit=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                       (key,f'ble/{index}/{number}',f'{size}:{stamp}')).fetchone()
    if not hit:
        return False
    # Verify an already transferred file in either supported inbox.
    for folder in (INBOX,INBOX/'BloodPressure'):
        if folder.is_symlink() or INBOX.is_symlink(): continue
        try:
            path=folder/(hit[0]+'.fit')
            raw=read(path)
            if digest(raw)!=hit[0]: continue
            with database() as db:
                cached=db.execute('SELECT result FROM cache WHERE path=?',(str(path.absolute()),)).fetchone()
            if cached:
                import json
                row=json.loads(cached[0])
                if row.get('id')==hit[0] and row.get('kind') in ('activity','snapshot','wellness'):
                    return row['kind']
            return validate(raw)
        except (OSError,ValueError):
            continue
    return False

def run_sync(bluez,key,device,force):
    counters=dict(added=0,skipped=0,failed=0,total=0,count=0,activities_added=0,snapshots_added=0,snapshots_known=0,wellness_added=0,wellness_known=0,bpm_added=0,bpm_known=0)
    issues=[]
    last_beat=0
    def tick():
        nonlocal last_beat
        if time.monotonic()-last_beat>3:
            update()
            last_beat=time.monotonic()
    def report(code):
        update(code=code,**counters)
    error=None
    try:
        report('connecting')
        with bluez.connect(device,tick) as transport:
            cid=client_id()
            transport.register(cid)
            report('reading')
            session=Session(transport,cid)
            session.initialize()
            entries=directory(session.download(0,MAX_DIRECTORY))
            counters['total']=len(entries)
            report('importing')
            for entry in entries:
                tick()
                index,number,size,stamp=entry
                if not 0<size<=LIMIT:
                    counters['failed']+=1
                    if len(issues)<100:
                        issues.append(dict(file=f'FIT #{index}',code='size'))
                elif not force and (known:=existing(key,entry)):
                    counters['skipped']+=1
                    if known=='snapshot':
                        counters['snapshots_known']+=1
                    elif known=='wellness':
                        counters['wellness_known']+=1
                    elif known=='bpm':
                        counters['bpm_known']+=1
                else:
                    if shutil.disk_usage(DATA).free<LIMIT+64*1024**2:
                        raise ProtocolError('storage')
                    raw=session.download(index,LIMIT,expected=size)
                    try:
                        added,kind=persist(raw,key,entry,force)
                    except (ValueError,OSError) as exc:
                        counters['failed']+=1
                        if len(issues)<100:
                            issues.append(dict(file=f'FIT #{index}',code=str(exc) if str(exc) in ('size','damaged','unsupported','workout','course') else 'unreadable'))
                    else:
                        counters['added' if added else 'skipped']+=1
                        if kind=='snapshot':
                            counters['snapshots_added' if added else 'snapshots_known']+=1
                        elif kind=='wellness':
                            counters['wellness_added' if added else 'wellness_known']+=1
                        elif kind=='bpm':
                            counters['bpm_added' if added else 'bpm_known']+=1
                        elif added:
                            counters['activities_added']+=1
                counters['count']+=1
                report('importing')
    except ProtocolError as exc:
        error=str(exc)
    except Exception as exc:
        # Do not log addresses, PINs, payloads, or sensitive D-Bus messages.
        print(type(exc).__name__,flush=True)
        error='bluetooth-error'
    result=dict(counters,finished=int(time.time()),issues=issues,error=error)
    with database() as db:
        put(db,'ble_last',result)
    report(error or 'done')
    return result

def export_activity(activity):
    """Export a specifically requested local FIT into Downloads; no network upload."""
    if not isinstance(activity,str) or not re.fullmatch(r'[0-9a-f]{64}',activity):
        raise ValueError('invalid activity')
    with database() as db:
        rows=db.execute('SELECT path,result FROM cache').fetchall()
    import json
    raw=None
    for path,result in rows:
        if json.loads(result).get('id')!=activity:
            continue
        p=Path(path)
        if not p.resolve().is_relative_to(INBOX.resolve()):
            continue
        try:
            contents=read(p)
            if digest(contents)==activity:
                if validate(contents)!='activity':
                    continue
                raw=contents
                break
        except (OSError,ValueError):
            continue
    if raw is None:
        raise ValueError('unavailable')
    downloads=Path.home()/'Downloads'
    target=downloads/'openExpress-UT'
    for folder in (downloads,target):
        if folder.is_symlink():
            raise ValueError('invalid export directory')
        folder.mkdir(mode=0o700,exist_ok=True)
        if not folder.is_dir():
            raise ValueError('invalid export directory')
    dest=target/(activity+'.fit')
    with tempfile.NamedTemporaryFile(dir=target,prefix='.export-') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
        try:
            os.link(f.name,dest)
        except FileExistsError:
            if digest(read(dest))!=activity:
                raise ValueError('export collision')
    return str(dest.relative_to(downloads))

def process_export():
    with database() as db:
        request=get(db,'export_request')
        put(db,'export_request',None)
    if not request:
        return
    activity,stamp=request
    result=dict(id=activity,finished=int(time.time()))
    if time.time()-120<stamp<=time.time():
        try:
            result.update(file=export_activity(activity),code='exported')
        except (OSError,ValueError):
            result.update(code='export-error')
    else:
        result.update(code='export-error')
    with database() as db:
        put(db,'export_last',result)

def run_gpx(bluez,job,device):
    last_beat=0
    def tick():
        nonlocal last_beat
        if time.monotonic()-last_beat>3:
            update(code='gpx-running')
            last_beat=time.monotonic()
    def report(**values):
        with database() as db:
            gpx.ble_update(db,job,**values)
        tick()
    try:
        # A new explicit job is the only trigger for GPX transfer.
        if job['mode'] in gpx.DISCOVERY_MODES:
            update(code='gpx-running',id='',model='GPSMAP')
            def publish(devices,remaining):report(discovered=[device_view(identity(d),d,True) for d in devices],seconds_remaining=remaining)
            def select():
                with database() as db:
                    db.execute('BEGIN IMMEDIATE')
                    return gpx.ble_take_selection(db,job)
            if job['mode']=='discover-tracks':
                def on_tracks(target,release):
                    # No queue gap, no second selected identity. Reuse the
                    # discovery/PIN client's live link and then transfer FIT.
                    return gpx_ble.run(bluez,target,'tracks',client_id(),Path.home()/'Downloads',report,tick,scan_release=release)
                result=bluez.discover_gpsmaps(tick,report,publish,select,identity,on_tracks=on_tracks)
            else:result=bluez.discover_gpsmaps(tick,report,publish,select,identity)
        else:
            update(code='gpx-running',id=job['device'],model=device['name'])
            report(target_identity=device['address'][-8:],target_name=device['name'])
            result=gpx_ble.run(bluez,device,job['mode'],client_id(),Path.home()/'Downloads',report,tick)
        report(code='done',finished=time.time(),**result)
    except ProtocolError as exc:
        report(code='error',error=str(exc),finished=time.time())
    except Exception as exc:
        # Avoid logging device addresses or data from D-Bus messages.
        print(type(exc).__name__,flush=True)
        # D-Bus error names are standardized identifiers; never log messages.
        details={}
        if hasattr(exc,'get_dbus_name'):
            name=exc.get_dbus_name() or ''
            if name.startswith(('org.bluez.Error.','org.freedesktop.DBus.Error.')) and len(name)<100 and all(c.isalnum() or c in '._' for c in name):
                details['dbus_error']=name
        report(code='error',error='bluetooth-error',finished=time.time(),**details)
    finally:
        with database() as db:put(db,'gpx_ble_selection',None)
        update(code='ready')

def watch():
    with (DATA/'ble.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for p in DATA.glob('.ble-part-*'):
            p.unlink(missing_ok=True)
        bluez=None
        last_attempt=time.monotonic()-AUTO_PERIOD
        # A stale request from a previous service instance is never replayed.
        with database() as db:
            put(db,'ble_request',None)
            put(db,'export_request',None)
            put(db,'ble_live',{})
            gpx.ble_reset(db)
        while True:
            try:
                process_export()
                if bluez is None:
                    bluez=BlueZ()
                found=candidates(bluez)
                with database() as db:
                    db.execute('BEGIN IMMEDIATE')
                    state=get(db,'ble_live',{})
                    auto=get(db,'ble_auto')
                    request=get(db,'ble_request')
                    put(db,'ble_request',None)
                    state['devices']=[device_view(k,d) for k,d in sorted(found.items())]
                    state['heartbeat']=time.time()
                    state['auto']=auto
                    # Preserve the last result, except when the device list disappears.
                    if not found or state.get('code') in (None,'no-watch','bluetooth-off','bluetooth-error','missing-dependency','not-paired','helper-offline'):
                        state['code']='ready' if found else 'no-watch'
                    job=gpx.ble_claim(db,found)
                    manual=bool(request and len(request)==3 and time.time()-120<request[2]<=time.time() and request[0] in found)
                    due=auto in found and time.monotonic()-last_attempt>=AUTO_PERIOD
                    if job:state['code']='gpx-running'
                    elif manual or due:state['code']='connecting'
                    put(db,'ble_live',state)
                if job:
                    run_gpx(bluez,job,found.get(job['device']))
                elif manual or due:
                    key=request[0] if manual else auto
                    last_attempt=time.monotonic()
                    update(id=key,model=found[key]['name'])
                    run_sync(bluez,key,found[key],manual and request[1]=='verify')
                elif request and request[0] not in found:
                    update(code='not-paired')
            except ImportError:
                with database() as db:gpx.ble_reset(db,'missing-dependency')
                update(code='missing-dependency',devices=[])
            except ProtocolError as exc:
                with database() as db:gpx.ble_reset(db,str(exc))
                update(code=str(exc),devices=[])
            except Exception as exc:
                print(type(exc).__name__,flush=True)
                bluez=None
                with database() as db:gpx.ble_reset(db,'bluetooth-error')
                update(code='bluetooth-error',devices=[])
            time.sleep(4)

if __name__=='__main__':
    os.umask(0o077)
    INBOX.mkdir(parents=True,exist_ok=True)
    watch()
