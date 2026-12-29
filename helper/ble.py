# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, out-of-confinement Bluetooth companion service."""
import fcntl
import os
import re
from pathlib import Path
import secrets
import shutil
import struct
from collections import Counter
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from oecommon import DATA,LIMIT,database,digest,get,put,read,validate,import_target,device_group,fit_sync_device
from gfdi import Session,ProtocolError,FileRejected,watch_catalog,WATCH_WELLNESS_TYPES,MAX_DIRECTORY,GARMIN_EPOCH
from bluez import BlueZ,error_name
import gpx
import gpx_ble

INBOX=DATA/'inbox'
BUSY=set(gpx.BLE_BUSY)
HELPER_BUILD="0.35.0"
AUTO_PERIOD=15*60
RECENT_WELLNESS=3*24*60*60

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

def prefer_active_watch(device):
    """Only the physically tested model gets the active session by default.

    Prefer BlueZ's device name over a user-edited alias; never select active
    default for GPSMAP, blood pressure devices or other watches by guesswork.
    """
    group=device.get('group') or device_group(device.get('model_name') or device.get('name'),device.get('gps',False))
    model=' '.join(str(device.get('model_name') or device.get('name') or '').casefold().replace('®','').replace('™','').split())
    return not device.get('gps') and group=='watch' and model in ('instinct 2s solar','garmin instinct 2s solar')

def device_view(key,d,discovery=False):
    view=dict(id=key,name=d['name'],connected=d['connected'],group=d.get('group') or device_group(d.get('model_name') or d['name'],d.get('gps',False)),gps=d.get('gps',False),ftp=d.get('ftp',False),gfdi=d.get('gfdi',False))
    if view['group']=='watch':view['active_default']=prefer_active_watch(d)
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

def transfer_source(entry,subtype):
    index,number,_,_=entry
    return f'ble/{subtype}/{index}/{number}'

def compatible_kind(subtype,kind):
    if subtype in WATCH_WELLNESS_TYPES:return kind=='wellness'
    if subtype==70:return kind=='snapshot'
    if subtype==14:return kind=='bpm'
    return subtype==4 and kind in ('activity','snapshot')

def persist(raw,key,entry,force=False,subtype=4):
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
        source=transfer_source(entry,subtype)
        previous=db.execute('SELECT signature,digest FROM transfers WHERE device=? AND source=?',(key,source)).fetchone()
        if subtype in WATCH_WELLNESS_TYPES and kind=='wellness' and stamp and previous and previous[0].rsplit(':',1)[-1]==str(stamp) and previous[1]!=checksum:
            # True revisions of the same logical file take precedence on
            # overlapping samples, even if FIT creation time did not change.
            db.execute('INSERT OR REPLACE INTO wellness_updates VALUES(?,?)',(checksum,time.time_ns()))
        db.execute('INSERT OR REPLACE INTO transfers VALUES(?,?,?,?,?)',
                   (key,source,f'{size}:{stamp}',checksum,time.time()))
        put(db,'revision',str(time.time_ns()))
    return added,kind

def existing(key,entry,subtype=4):
    index,number,size,stamp=entry
    if not stamp:
        return False
    # Sleep/monitoring/HRV files can be rewritten in place with identical
    # index, timestamp and byte length after the overnight calculation.
    if subtype in WATCH_WELLNESS_TYPES and stamp+GARMIN_EPOCH>=time.time()-RECENT_WELLNESS:
        return False
    with database() as db:
        hit=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                       (key,transfer_source(entry,subtype),f'{size}:{stamp}')).fetchone()
        # Reuse pre-0.33 activity checkpoints only after checking the actual
        # payload classification. Re-read old health checkpoints once.
        if not hit and subtype==4:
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
                if row.get('id')==hit[0] and compatible_kind(subtype,row.get('kind')):
                    return row['kind']
            kind=validate(raw)
            return kind if compatible_kind(subtype,kind) else False
        except (OSError,ValueError):
            continue
    return False

def run_sync(bluez,key,device,force,recovery=False,standard=False):
    counters=dict(added=0,skipped=0,failed=0,total=0,count=0,activity_files=0,wellness_files=0,snapshot_files=0,catalog_types=[],catalog_read=False,catalog_attempts=[],helper_build=HELPER_BUILD,activities_added=0,snapshots_added=0,snapshots_known=0,wellness_added=0,wellness_known=0,bpm_added=0,bpm_known=0)
    issues=[]
    diagnostics={}
    group=device.get('group') or device_group(device.get('model_name') or device.get('name'),device.get('gps',False))
    model=device.get('name','Garmin')
    active_first=group=='watch' and not standard and (recovery or prefer_active_watch(device))
    counters['preferred_session']='active' if active_first else 'standard'
    last_beat=0
    def trace(**values):
        # Keep bounded stage/status metadata only, not identifiers or FIT bytes.
        fields={k:v for k,v in values.items() if k in ('stage','transport','registration_status','protocol_version','connect_reply','connect_reason','sync_ready_status','sync_request_received','gdi_request_status','gdi_sync_status','time_request_answered','directory_filter_status','file_types_status','file_types_count','file_type_entries')}
        changed={k:v for k,v in fields.items() if diagnostics.get(k)!=v}
        if changed:
            diagnostics.update(changed)
            update(**changed)
    def tick():
        nonlocal last_beat
        if time.monotonic()-last_beat>3:
            update()
            last_beat=time.monotonic()
    def report(code):
        update(code=code,**counters)
    stats={}
    seen=set()
    seen_fit=set()
    last_directory_error=None
    def aggregate_catalog(raw,attempt):
        entries,by_type=watch_catalog(raw)
        counters['catalog_read']=True
        types=Counter()
        reserved=0
        # Report actual byte length and all type pairs, even if none are FIT.
        # Neither raw directory bytes, timestamps nor individual filenames
        # enter the diagnostics. Skip header/reserved index records.
        for index,datatype,subtype,number,typeflags,flags,size,stamp in struct.iter_unpack('<HBBHBBII',raw):
            if index in (0,0xfffd):
                reserved+=1
                continue
            types[(datatype,subtype)]+=1
            if datatype==128:
                token=(subtype,index,number,size,stamp)
                if token not in seen_fit:
                    seen_fit.add(token)
                    row=stats.setdefault(subtype,dict(subtype=subtype,available=0,selected=0,added=0,known=0,failed=0))
                    row['available']+=1
        attempt.update(bytes=len(raw),records=len(raw)//16,reserved=reserved,entries=sum(types.values()),fit=sum(by_type.values()),supported=len(entries),
                       types=[dict(type=t,subtype=u,count=n) for (t,u),n in sorted(types.items())[:32]],type_count=len(types))
        # Indexes are tied to the current catalog. Download before changing
        # its filter. Avoid retrying identical references in later catalogs.
        selected=[]
        for subtype,flags,entry in entries:
            token=(subtype,entry,flags & 4)
            if token in seen:continue
            seen.add(token)
            stats[subtype]['selected']+=1
            selected.append((subtype,flags,entry))
        counters['catalog_types']=[stats[k] for k in sorted(stats)[:64]]
        counters['total']+=len(selected)
        counters['activity_files']=stats.get(4,{}).get('available',0)
        counters['wellness_files']=sum(stats.get(k,{}).get('available',0) for k in WATCH_WELLNESS_TYPES)
        counters['snapshot_files']=stats.get(70,{}).get('available',0)
        return selected

    def has_health():
        # A generic daily metrics file alone does not establish that the
        # overnight sleep report was exposed. Look for actual successfully
        # imported sleep, monitoring and snapshot records.
        def imported(subtype):
            row=stats.get(subtype,{})
            return row.get('added',0)+row.get('known',0)>0
        return (imported(49) and any(imported(k) for k in (15,28,32,44,68)) and
                counters['snapshots_added']+counters['snapshots_known']>0)

    def run_session(active,selectors):
        nonlocal last_directory_error
        trace(stage='connecting')
        report('connecting')
        with bluez.connect(device,tick,trace=trace) as transport:
            cid=client_id()
            transport.register(cid)
            report('reading')
            session=Session(transport,cid,trace=trace,active_sync=active)
            if active:
                # GPSMAP keeps the old initialization order. For watches
                # explicitly select the directory only after initialization.
                session.active_initialize(require_types=False,select_all=False)
            else:
                session.initialize()
            for position,mode in enumerate(selectors):
                # Stop when actual supported health content is present
                # (not merely when an activity directory entry exists).
                if position and has_health():break
                attempt=dict(session='active' if active else 'standard',filter=mode,status=None,transport=diagnostics.get('transport',''),protocol=diagnostics.get('protocol_version'))
                if active:attempt.update(sync_signaled=session.sync_signaled,gdi_status=session.gdi_status)
                counters['catalog_attempts'].append(attempt)
                report('reading')
                if mode is not None:
                    attempt['status']=session.request_directory_filter(mode)
                trace(stage='directory-download')
                report('reading')
                try:
                    raw=session.download(0,MAX_DIRECTORY,recover_directory=(group=='watch'))
                except FileRejected as exc:
                    if group!='watch':raise
                    last_directory_error=str(exc)
                    attempt['error']=last_directory_error
                    report('reading')
                    continue
                entries=aggregate_catalog(raw,attempt)
                if session.file_types is not None:
                    attempt['advertised_count']=session.file_types.get('file_types_count')
                    attempt['advertised_status']=session.file_types.get('file_types_status')
                # Record the directory response even if its length is zero.
                report('reading')
                import_entries(session,entries)

    def import_entries(session,entries):
        if not entries:return
        trace(stage='file-download')
        report('importing')
        for subtype,flags,entry in entries:
            tick()
            index,number,size,stamp=entry
            summary=stats[subtype]
            issue_label=f'FIT #{index}'
            def failed(code):
                counters['failed']+=1
                summary['failed']+=1
                if len(issues)<100:issues.append(dict(file=issue_label,code=code))
            if not 0<size<=LIMIT:
                failed('size')
            elif flags&0x04:
                failed('file-encrypted')
            elif not force and not (recovery and subtype in WATCH_WELLNESS_TYPES|{70}) and (known:=existing(key,entry,subtype)):
                counters['skipped']+=1
                summary['known']+=1
                if known=='snapshot':
                    counters['snapshots_known']+=1
                elif known=='wellness':
                    counters['wellness_known']+=1
                elif known=='bpm':
                    counters['bpm_known']+=1
            else:
                if shutil.disk_usage(DATA).free<LIMIT+64*1024**2:
                    raise ProtocolError('storage')
                try:
                    # A current wellness file may grow between catalog and
                    # DOWNLOAD response. Validate the announced length,
                    # rolling CRC and complete FIT instead of aborting on
                    # stale catalog size. Other file classes remain strict.
                    raw=session.download(index,LIMIT,expected=None if subtype in WATCH_WELLNESS_TYPES else size)
                except FileRejected as exc:
                    # An explicit rejected request ends that file, not the
                    # session. Other entries can still be downloaded.
                    failed(str(exc))
                    counters['count']+=1
                    report('importing')
                    continue
                try:
                    actual=(index,number,len(raw),stamp)
                    added,kind=persist(raw,key,actual,force,subtype)
                except (ValueError,OSError) as exc:
                    failed(str(exc) if str(exc) in ('size','damaged','unsupported','workout','course') else 'unreadable')
                else:
                    counters['added' if added else 'skipped']+=1
                    summary['added' if added else 'known']+=1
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
    error=None
    try:
        if not fit_sync_device(device):raise ProtocolError('not-paired')
        update(id=key,model=model,group=group,stage='connecting',transport='',registration_status=None,protocol_version=None,connect_reply='',connect_reason='',sync_ready_status=None,directory_filter_status=None,file_type_entries=[],file_types_status=None,file_types_count=None)
        if group=='watch':
            if active_first:
                # Use the exact active pending sequence confirmed on the
                # Instinct 2S Solar; no change to the handshake itself.
                # Pending-upload, default and unfiltered are documented
                # directory views. If the active handshake exposes nothing,
                # make ONE ordinary session with no selector message.
                run_session(True,(3,1,0))
                if not counters['total']:
                    run_session(False,(None,))
            else:
                # Preserve the 0.32 normal session exactly BEFORE asking
                # for other directory views. Never let a filter hide it.
                run_session(False,(None,3,0))
        else:
            run_session(False,(None,))
        if counters['total']==0:
            error='no-files' if counters['catalog_read'] else last_directory_error or 'no-files'
    except ProtocolError as exc:
        error=str(exc)
    except Exception as exc:
        # Do not log addresses, PINs, payloads, or sensitive D-Bus messages.
        print(type(exc).__name__,flush=True)
        error='bluetooth-error'
        name=error_name(exc)
        if name!='unknown':diagnostics['dbus_error']=name
    if not error and counters['total'] and counters['failed']==counters['total']:
        error='no-files-imported'
    result=dict(counters,**diagnostics,group=group,model=model,recovery=recovery,finished=int(time.time()),issues=issues,error=error)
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
        update(code='ready',id='',model='',group='',stage='',transport='')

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
            put(db,'ble_live',dict(helper_build=HELPER_BUILD))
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
                    state['helper_build']=HELPER_BUILD
                    state['devices']=[device_view(k,d) for k,d in sorted(found.items())]
                    state['heartbeat']=time.time()
                    # A GPSMAP/scale must never consume the watch request or
                    # an automatic watch job saved by an older release.
                    if auto in found and not fit_sync_device(found[auto]):
                        auto=None
                        put(db,'ble_auto',None)
                    state['auto']=auto
                    # Preserve the last result, except when the device list disappears.
                    if not found or state.get('code') in (None,'no-watch','bluetooth-off','bluetooth-error','missing-dependency','not-paired','helper-offline'):
                        state['code']='ready' if found else 'no-watch'
                    job=gpx.ble_claim(db,found)
                    manual=bool(request and len(request)==3 and time.time()-120<request[2]<=time.time() and request[0] in found and fit_sync_device(found[request[0]]) and request[1] in ('sync','verify','recovery','standard'))
                    due=auto in found and fit_sync_device(found[auto]) and time.monotonic()-last_attempt>=AUTO_PERIOD
                    if job:state['code']='gpx-running'
                    elif manual or due:state['code']='connecting'
                    put(db,'ble_live',state)
                if job:
                    run_gpx(bluez,job,found.get(job['device']))
                elif manual or due:
                    key=request[0] if manual else auto
                    last_attempt=time.monotonic()
                    update(id=key,model=found[key]['name'])
                    run_sync(bluez,key,found[key],manual and request[1]=='verify',recovery=manual and request[1]=='recovery',standard=manual and request[1]=='standard')
                elif request:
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
