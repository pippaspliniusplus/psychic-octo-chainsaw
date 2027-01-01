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
from oecommon import DATA,LIMIT,database,digest,get,put,read,validate,import_target,device_group,fit_sync_device,fit_metadata,import_folders
from gfdi import HistorySession,HISTORY_TYPES,HISTORY_MAX_FILES,HISTORY_MAX_BYTES,HISTORY_MAX_ITEMS,Session,FileAccessProbe,ProtocolError,FileRejected,watch_catalog,WATCH_WELLNESS_TYPES,WATCH_ACTIVITY_TYPES,WATCH_INSPECT_TYPES,WATCH_AUX_TYPES,MAX_DIRECTORY,GARMIN_EPOCH
from bluez import BlueZ,error_name,connect_error_reason
from diagnostics import Findings,UniquePayloads,companion_report as clean_companion_report,weather_test_report
import gpx
import gpx_ble
import fit
import explore_summary
from exploresync import ExploreSession
from companion_runtime import CompanionRuntime
from xmldevice import capability_summary

INBOX=DATA/'inbox'
BUSY=set(gpx.BLE_BUSY)
HELPER_BUILD="0.52.11"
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

def candidates(bluez,objects=None):
    found={}
    for d in (bluez.candidates() if objects is None else bluez.candidates(objects=objects)):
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

def transfer_source(entry,subtype,session_scope=None):
    index,number,_,_=entry
    prefix=f'ble/{session_scope}' if session_scope else 'ble'
    return f'{prefix}/{subtype}/{index}/{number}'

def compatible_kind(subtype,kind):
    if subtype==44:return kind in ('wellness','metrics')
    if subtype==58:return kind=='wellness' # actual file type also checked below
    if subtype in WATCH_AUX_TYPES or subtype in WATCH_INSPECT_TYPES:return kind=='auxiliary'
    if subtype in WATCH_WELLNESS_TYPES:return kind=='wellness'
    if subtype==70:return kind=='snapshot'
    if subtype==14:return kind=='bpm'
    return subtype in WATCH_ACTIVITY_TYPES and kind in ('activity','snapshot')

def save_payload(raw,kind):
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
    return added,checksum

def persist(raw,key,entry,force=False,subtype=4,session_scope=None):
    index,number,size,stamp=entry
    if len(raw)!=size or not 0<size<=LIMIT:
        raise ValueError('size')
    kind=validate(raw)
    added,checksum=save_payload(raw,kind)
    with database() as db:
        source=transfer_source(entry,subtype,session_scope)
        previous=db.execute('SELECT signature,digest FROM transfers WHERE device=? AND source=?',(key,source)).fetchone()
        if subtype in WATCH_WELLNESS_TYPES|{58} and kind=='wellness' and stamp and previous and previous[0].rsplit(':',1)[-1]==str(stamp) and previous[1]!=checksum:
            # True revisions of the same logical file take precedence on
            # overlapping samples, even if FIT creation time did not change.
            db.execute('INSERT OR REPLACE INTO wellness_updates VALUES(?,?)',(checksum,time.time_ns()))
        db.execute('INSERT OR REPLACE INTO transfers VALUES(?,?,?,?,?)',
                   (key,source,f'{size}:{stamp}',checksum,time.time()))
        put(db,'revision',str(time.time_ns()))
    return added,kind

def existing(key,entry,subtype=4,session_scope=None,with_digest=False):
    index,number,size,stamp=entry
    if not stamp:
        return False
    # Sleep/monitoring/HRV files can be rewritten in place with identical
    # index, timestamp and byte length after the overnight calculation.
    if subtype in WATCH_WELLNESS_TYPES|{58} and stamp+GARMIN_EPOCH>=time.time()-RECENT_WELLNESS:
        return False
    with database() as db:
        hit=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                       (key,transfer_source(entry,subtype,session_scope),f'{size}:{stamp}')).fetchone()
        # Reuse pre-0.33 activity checkpoints only after checking the actual
        # payload classification. Re-read old health checkpoints once.
        if not hit and subtype==4 and not session_scope:
            hit=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                           (key,f'ble/{index}/{number}',f'{size}:{stamp}')).fetchone()
    if not hit:
        return False
    # Verify an already transferred file in either supported inbox.
    for folder in import_folders(INBOX):
        if folder.is_symlink() or INBOX.is_symlink(): continue
        try:
            path=folder/(hit[0]+'.fit')
            raw=read(path)
            if digest(raw)!=hit[0]: continue
            # A directory subtype is not enough to prove the FIT file is
            # a solar log. Reject misleading old checkpoints.
            report=fit.inspect(raw)
            kind=validate(raw,report)
            if subtype==58 and report.file_type!=58:continue
            return ((kind,hit[0]) if with_digest else kind) if compatible_kind(subtype,kind) else False
        except (OSError,ValueError):
            continue
    return False

def run_sync(bluez,key,device,force,recovery=False,standard=False,manual=False,legacy_history=False,activity_test=False,activity_link=False):
    focused=legacy_history or activity_test or activity_link
    counters=dict(added=0,skipped=0,failed=0,total=0,count=0,activity_files=0,wellness_files=0,snapshot_files=0,catalog_types=[],catalog_read=False,catalog_attempts=[],helper_build=HELPER_BUILD,activities_added=0,activities_known=0,snapshots_added=0,snapshots_known=0,wellness_added=0,wellness_known=0,solar_added=0,solar_known=0,solar_available=0,solar_selected=0,solar_remaining=0,solar_complete=False,bpm_added=0,bpm_known=0,metrics_added=0,metrics_known=0,auxiliary_added=0,auxiliary_known=0,ignored=0,unrecognized=0,connection_attempts=[],link_retries=0)
    findings=Findings()
    unique=UniquePayloads()
    diagnostics={}
    legacy_bytes=0
    group=device.get('group') or device_group(device.get('model_name') or device.get('name'),device.get('gps',False))
    model=device.get('name','Garmin')
    active_first=group=='watch' and not standard and (recovery or prefer_active_watch(device))
    dual_catalog=prefer_active_watch(device)
    counters['preferred_session']='activity-link' if activity_link else 'activity-test' if activity_test else 'gdi-first' if legacy_history else 'active' if active_first else 'standard'
    counters['dual_catalog']=bool(dual_catalog and active_first)
    # A user-initiated historical sync checks all directory views even if
    # pending health files are complete. Automatic sync keeps its old cadence.
    history_scan=group=='watch' and (force or (manual and dual_catalog))
    inspect_extra=bool(force and dual_catalog and group=='watch' and not focused)
    counters['recovery_scan']=inspect_extra
    counters['inspected_extra']=0
    counters['inspection_limited']=0
    counters['activity_candidates']=[]
    counters['inspection_error']=None
    counters['sync_signals']=[]
    counters['device_xml']={}
    activity_dates={}
    started=time.time()
    session_name='active'
    inspection_bytes=0
    # Solar logs are confirmed on this model. Their finite catalog + existing
    # per-file integrity, size and free-space checks replace the small
    # exploratory 32-reference budget. Other optional types keep that budget.
    solar_enabled=dual_catalog and not focused
    other_inspected=0
    solar_listed=set()
    solar_selected=set()
    solar_verified=set()
    class InspectionInterrupted(Exception):pass
    # Active and ordinary sessions can reuse the same directory index and
    # file metadata for different activity payloads. Scope only activity
    # checkpoints for the tested model; health checkpoints remain unchanged.
    def scope(subtype,active):
        if focused and subtype in WATCH_ACTIVITY_TYPES:return session_name
        return ('active' if active else 'standard') if dual_catalog and subtype in WATCH_ACTIVITY_TYPES else None
    last_beat=0
    def trace(**values):
        if 'sync_signal_decoded' in values and len(counters['sync_signals'])<48:
            counters['sync_signals'].append(dict(session=session_name,**{k:v for k,v in values.items() if k.startswith('sync_signal_') or k in ('sync_activity_requested','sync_summary_requested')}))
        # Keep bounded stage/status metadata only, not identifiers or FIT bytes.
        fields={k:v for k,v in values.items() if k in ('stage','transport','registration_status','protocol_version','connect_reply','connect_reason','sync_ready_status','sync_request_received','gdi_request_status','gdi_sync_status','time_request_answered','directory_filter_status','file_types_status','file_types_count','file_type_entries','file_types_decoded','file_types_bytes','file_types_parsed','file_types_remaining','received_message_ids','unsupported_message_ids','foreground_status','link_connected','services_resolved','scan_state','scan_target_seen','scan_reason','scan_error','connection_elapsed','connection_property_error')}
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
    def solar_progress():
        counters.update(solar_available=len(solar_listed),solar_selected=len(solar_selected),
                        solar_remaining=len(solar_listed-solar_verified),
                        solar_complete=bool(solar_listed and solar_listed<=solar_verified))
    def solar_token(entry,active):
        return (scope(58,active),58,*entry)
    def aggregate_catalog(raw,attempt,active):
        nonlocal inspection_bytes,legacy_bytes,other_inspected
        entries,by_type=watch_catalog(raw,inspect_extra and attempt['filter']==0,solar=solar_enabled)
        if attempt.get('filter')!='announced':counters['catalog_read']=True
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
                token=(scope(subtype,active),subtype,index,number,size,stamp)
                if solar_enabled and subtype==58:solar_listed.add(token)
                if token not in seen_fit:
                    seen_fit.add(token)
                    row=stats.setdefault(subtype,dict(subtype=subtype,available=0,selected=0,added=0,known=0,failed=0))
                    row['available']+=1
        attempt.update(bytes=len(raw),records=len(raw)//16,reserved=reserved,entries=sum(types.values()),fit=sum(by_type.values()),supported=len(entries),activity_entries=sum(by_type.get(t,0) for t in WATCH_ACTIVITY_TYPES),
                       types=[dict(type=t,subtype=u,count=n) for (t,u),n in sorted(types.items())[:32]],type_count=len(types))
        # Indexes are tied to the current catalog. Download before changing
        # its filter. Avoid retrying identical references in later catalogs.
        selected=[]
        for subtype,flags,entry in entries:
            if focused and subtype not in WATCH_ACTIVITY_TYPES:continue
            if focused and (counters['total']+len(selected)>=HISTORY_MAX_FILES or legacy_bytes+entry[2]>HISTORY_MAX_BYTES):
                counters['inspection_limited']+=1
                continue
            token=(scope(subtype,active),subtype,entry,flags & 4)
            # For an explicit recovery, do not assume unchanged activity
            # metadata across different directory selectors means identical bytes.
            if (inspect_extra or focused) and subtype in WATCH_ACTIVITY_TYPES:
                token+=(attempt['filter'],attempt.get('transport'),attempt.get('connection_mode'))
            if token in seen:continue
            seen.add(token)
            if subtype in WATCH_INSPECT_TYPES:
                # Retain the old budget for unproven optional types.
                # All exposed solar references are selected separately.
                if not (solar_enabled and subtype==58):
                    if other_inspected>=32 or inspection_bytes+entry[2]>32*1024**2:
                        counters['inspection_limited']+=1
                        continue
                    other_inspected+=1
                    inspection_bytes+=entry[2]
                counters['inspected_extra']+=1
            if solar_enabled and subtype==58:solar_selected.add(solar_token(entry,active))
            stats[subtype]['selected']+=1
            selected.append((subtype,flags,entry))
            if focused:legacy_bytes+=entry[2]
        counters['catalog_types']=[stats[k] for k in sorted(stats)[:64]]
        counters['total']+=len(selected)
        counters['activity_files']=sum(stats.get(t,{}).get('available',0) for t in WATCH_ACTIVITY_TYPES)
        counters['wellness_files']=sum(stats.get(k,{}).get('available',0) for k in WATCH_WELLNESS_TYPES)
        counters['snapshot_files']=stats.get(70,{}).get('available',0)
        solar_progress()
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

    def session_once(active,selectors,complement=False,scan_watch=False,mode_override=None,startup=None):
        nonlocal last_directory_error,session_name
        session_name=startup or ('gdi-first' if legacy_history else 'active' if active else 'standard')
        trace(stage='connecting')
        report('connecting')
        with bluez.connect(device,tick,trace=trace,**({'scan_watch':True} if scan_watch else {}),**({'mode':mode_override} if mode_override else {})) as transport:
            cid=client_id()
            transport.register(cid)
            report('reading')
            session=Session(transport,cid,trace=trace,active_sync=active)
            def drain_announcements():
                # Process individually: an index can be reused with new metadata.
                while session.announcements:
                    row=session.announcements.pop(0)
                    attempt=dict(session=session_name,filter='announced')
                    entries=aggregate_catalog(row,attempt,active)
                    import_entries(session,entries,active)
                counters['announcement_counts']=dict(session.announcement_counts)
            if activity_link:
                session.activity_link_initialize()
                drain_announcements()
            elif startup=='watch-initiated':
                if not session.watch_initiated_initialize():
                    trace(stage='watch-sync-not-seen')
                    return
            elif legacy_history:
                session.legacy_history_initialize()
            elif active:
                # GPSMAP keeps the old initialization order. For watches
                # explicitly select the directory only after initialization.
                session.active_initialize(require_types=False,select_all=False)
            else:
                session.initialize()
            for position,mode in enumerate(selectors):
                # Stop when actual supported health content is present
                # (not merely when an activity directory entry exists).
                if position and has_health() and not history_scan:
                    # Even complete health data do not establish that the
                    # pending view exposes every recorded activity.
                    if dual_catalog and active:
                        if mode!=0 and (counters['activities_added']+counters['activities_known']):continue
                    else:break
                attempt=dict(session=session_name,filter=mode,status=None,transport=diagnostics.get('transport',''),protocol=diagnostics.get('protocol_version'))
                if focused:attempt['connection_mode']=mode_override or 'auto'
                if active:attempt.update(sync_signaled=session.sync_signaled,gdi_status=session.gdi_status)
                if complement:attempt['purpose']='activity-check'
                counters['catalog_attempts'].append(attempt)
                report('reading')
                if mode is not None:
                    attempt['status']=session.request_directory_filter(mode)
                if focused:session.query_view_types()
                if session.file_types is not None:
                    attempt.update({k:v for k,v in session.file_types.items() if k.startswith('file_type')})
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
                trace(stage='directory-download')
                entries=aggregate_catalog(raw,attempt,active)
                if session.file_types is not None:
                    attempt.update({k:v for k,v in session.file_types.items() if k.startswith('file_type')})
                    attempt['advertised_count']=session.file_types.get('file_types_count')
                    attempt['advertised_status']=session.file_types.get('file_types_status')
                # Save bounded numeric synchronization flags per directory.
                if getattr(session,'sync_signals',None):
                    attempt['sync_signals']=list(session.sync_signals)
                # Record the directory response even if its length is zero.
                report('reading')
                before=(counters['activities_added'],counters['activities_known'])
                try:
                    import_entries(session,entries,active)
                except InspectionInterrupted:
                    # Optional diagnostic read broke the stream. Close this
                    # connection rather than consuming stale chunks; the
                    # next ordinary catalog session remains independent.
                    attempt['inspection_error']=counters['inspection_error']
                    break
                if activity_link:drain_announcements()
                attempt.update(activities_added=counters['activities_added']-before[0],activities_known=counters['activities_known']-before[1])
                report('reading')
            if activity_link:
                drain_announcements()
                trace(stage='activity-link-wait')
                deadline=time.monotonic()+60
                while time.monotonic()<deadline and counters['activities_added']==0:
                    if session.wait_for(lambda:bool(session.announcements),min(5,max(0,deadline-time.monotonic()))):
                        drain_announcements()
                    tick()
                counters['announcement_counts']=dict(session.announcement_counts)
            if activity_test and startup!='watch-initiated':
                # Published reserved read-only Device XML index, not an activity.
                trace(stage='device-xml-read')
                try:
                    counters['device_xml']=capability_summary(session.download(0xfffd,512*1024))
                except (FileRejected,ProtocolError,ValueError) as exc:
                    counters['device_xml']=dict(status='invalid' if isinstance(exc,ValueError) else str(exc))
                    if str(exc)=='authentication':raise
                report('reading')

    def run_session(active,selectors,complement=False):
        for attempt in (1,2):
            # Avoid a stale stage or reason being mistaken for this attempt.
            trace(stage='connecting',connect_reply='',connect_reason='',link_connected=None,services_resolved=None,scan_state='')
            start=len(counters['catalog_attempts'])
            try:
                session_once(active,selectors,complement,scan_watch=attempt==2)
            except Exception as exc:
                name=error_name(exc)
                code=str(exc) if isinstance(exc,ProtocolError) else name
                reason=connect_error_reason(exc)
                stage=diagnostics.get('stage','')
                counters['connection_attempts'].append(dict(session='active' if active else 'standard',attempt=attempt,error=code,dbus_error=name,**{k:diagnostics[k] for k in ('stage','connect_reason','connect_reply','scan_state','link_connected','services_resolved') if k in diagnostics}))
                # Never retry pairing/authentication, permission errors, or a
                # session which has begun reading files. A failed BLE link is
                # retried once, with LE discovery for this bonded watch.
                transient=code in ('link-timeout','link-properties-timeout','service-timeout','link-lost') or (
                    name=='org.bluez.Error.Failed' and reason in (
                        '','unclassified','le-connection-abort-by-local','le-connection-abort-by-remote',
                        'le-connection-failed','connection-failed-to-establish','connection-timed-out',
                        'connection-reset-by-peer','local-connection-abort','io-error'))
                pre_catalog=len(counters['catalog_attempts'])==start
                link_stage=stage.startswith(('link-','bond-','services-')) or stage=='connecting'
                if attempt==1 and dual_catalog and pre_catalog and link_stage and transient:
                    counters['link_retries']+=1
                    trace(stage='link-retry')
                    report('connecting')
                    # Service owns and closes its failed connection before retry.
                    until=time.monotonic()+1.5
                    while time.monotonic()<until:
                        tick();time.sleep(.15)
                    continue
                raise
            else:
                counters['connection_attempts'].append(dict(session='active' if active else 'standard',attempt=attempt,stage=diagnostics.get('stage',''),scan_state=diagnostics.get('scan_state','')))
                return

    def import_entries(session,entries,active):
        if not entries:return
        trace(stage='file-download')
        report('importing')
        for subtype,flags,entry in entries:
            tick()
            index,number,size,stamp=entry
            summary=stats[subtype]
            session_scope=scope(subtype,active)
            issue_label=f'FIT #{index}'
            def failed(code,raw=None):
                issue=dict(file=issue_label,code=code,catalog_type=subtype,session=session_name)
                if raw is not None:issue.update(fit_metadata(raw))
                state=findings.record(issue)
                counters[state]+=1
                summary[state]=summary.get(state,0)+1
            if not 0<size<=LIMIT:
                failed('size')
            elif flags&0x04:
                failed('file-encrypted')
            elif not force and not (recovery and subtype in WATCH_WELLNESS_TYPES|{70}) and not (session_scope and (manual or recovery)) and (cached:=existing(key,entry,subtype,session_scope,with_digest=True)):
                known,checksum=cached
                unique.add(checksum,known,False)
                counters['skipped']+=1
                summary['known']+=1
                if known=='snapshot':
                    counters['snapshots_known']+=1
                elif known=='wellness':
                    counters['wellness_known']+=1
                    if subtype==58:
                        counters['solar_known']+=1
                        if solar_enabled:solar_verified.add(solar_token(entry,active))
                elif known=='bpm':
                    counters['bpm_known']+=1
                elif known=='activity':
                    counters['activities_known']+=1
                elif known in ('metrics','auxiliary'):
                    counters[known+'_known']+=1
            else:
                if shutil.disk_usage(DATA).free<LIMIT+64*1024**2:
                    raise ProtocolError('storage')
                try:
                    # A current wellness file may grow between catalog and
                    # DOWNLOAD response. Validate the announced length,
                    # rolling CRC and complete FIT instead of aborting on
                    # stale catalog size. Other file classes remain strict.
                    raw=session.download(index,LIMIT,expected=None if subtype in WATCH_WELLNESS_TYPES|{58} else size)
                except FileRejected as exc:
                    # An explicit rejected request ends that file, not the
                    # session. Other entries can still be downloaded.
                    failed(str(exc))
                    counters['count']+=1
                    report('importing')
                    continue
                except ProtocolError as exc:
                    if subtype not in WATCH_INSPECT_TYPES or str(exc)=='authentication':
                        raise
                    failed(str(exc))
                    counters['count']+=1
                    counters['inspection_error']=str(exc)
                    report('importing')
                    raise InspectionInterrupted from exc
                try:
                    actual=(index,number,len(raw),stamp)
                    added,kind=persist(raw,key,actual,force,subtype,session_scope)
                except (ValueError,OSError) as exc:
                    failed(str(exc) if str(exc) in ('size','damaged','unsupported','workout','course') else 'unreadable',raw)
                else:
                    unique.add(digest(raw),kind,added)
                    counters['added' if added else 'skipped']+=1
                    summary['added' if added else 'known']+=1
                    if (subtype in WATCH_ACTIVITY_TYPES or kind in ('activity','snapshot')) and len(counters['activity_candidates'])<24:
                        counters['activity_candidates'].append(dict(file=issue_label,catalog_type=subtype,kind=kind,known=not added,session=session_name,**fit_metadata(raw)))
                    if kind in ('metrics','auxiliary'):
                        counters[kind+('_added' if added else '_known')]+=1
                        findings.archive(raw,dict(file=issue_label,catalog_type=subtype,kind=kind,known=not added,session=session_name,**fit_metadata(raw)))
                    elif kind=='snapshot':
                        counters['snapshots_added' if added else 'snapshots_known']+=1
                    elif kind=='wellness':
                        counters['wellness_added' if added else 'wellness_known']+=1
                        if subtype==58 and fit.inspect(raw).file_type==58:
                            counters['solar_added' if added else 'solar_known']+=1
                            if solar_enabled:solar_verified.add(solar_token(entry,active))
                    elif kind=='bpm':
                        counters['bpm_added' if added else 'bpm_known']+=1
                    elif kind=='activity':
                        counters['activities_added' if added else 'activities_known']+=1
                        if activity_test or activity_link:
                            times=[v.get(2) for _,v in fit.iter_messages(raw,wanted=(18,))]
                            times=[v+fit.FIT_EPOCH_OFFSET for v in times if type(v) is int and 0x10000000<=v<0xffffffff]
                            activity_dates[digest(raw)]=min(times) if times else None
            counters['count']+=1
            solar_progress()
            report('importing')
    error=None
    try:
        if not fit_sync_device(device):raise ProtocolError('not-paired')
        update(id=key,model=model,group=group,stage='connecting',transport='',registration_status=None,protocol_version=None,connect_reply='',connect_reason='',sync_ready_status=None,directory_filter_status=None,file_type_entries=[],file_types_status=None,file_types_count=None)
        if activity_link:
            if group!='watch':raise ProtocolError('not-paired')
            session_once(True,(3,1,0),scan_watch=True,startup='activity-link')
            if not (counters['activities_added'] or counters['activities_known']):
                error='no-activity-exposed'
        elif activity_test:
            if group!='watch':raise ProtocolError('not-paired')
            # First the proven active session, then a fresh watch-initiated
            # session if no exercise was returned. No uploaded/archive flags.
            for startup in ('activity-test','watch-initiated'):
                try:
                    trace(stage='connecting',transport='',protocol_version=None)
                    session_once(True,(3,1,0),scan_watch=True,startup=startup)
                except ProtocolError as exc:
                    counters['connection_attempts'].append(dict(session=startup,stage=diagnostics.get('stage'),error=str(exc)))
                    if str(exc) not in ('unsupported-protocol','registration-rejected','timeout','link-lost','link-timeout','service-timeout','link-properties-timeout'):raise
                else:
                    counters['connection_attempts'].append(dict(session=startup,stage=diagnostics.get('stage')))
                if counters['activities_added']+counters['activities_known']:break
                if counters['total']>=HISTORY_MAX_FILES or legacy_bytes>=HISTORY_MAX_BYTES:break
            if not (counters['activities_added']+counters['activities_known']):
                error=('no-files-imported' if counters['failed'] or counters['inspection_limited'] else 'no-activity-exposed') if counters['catalog_read'] else next((d['error'] for d in reversed(counters['connection_attempts']) if d.get('error')),'no-files')
        elif legacy_history:
            if group!='watch':raise ProtocolError('not-paired')
            # Fresh sessions, alternate registration channel, plus the separate
            # legacy service if present. Never retry auth or write to the watch.
            for mode in ('auto','ml-rx','legacy'):
                try:
                    trace(stage='connecting',transport='',protocol_version=None)
                    session_once(True,(3,1,0),scan_watch=True,mode_override=mode)
                except ProtocolError as exc:
                    counters['connection_attempts'].append(dict(session='gdi-first',mode=mode,stage=diagnostics.get('stage'),error=str(exc)))
                    if str(exc) not in ('unsupported-protocol','registration-rejected','timeout','link-lost','link-timeout','service-timeout','link-properties-timeout'):raise
                else:
                    counters['connection_attempts'].append(dict(session='gdi-first',mode=mode,stage=diagnostics.get('stage')))
                if counters['activities_added']+counters['activities_known']:break
                if counters['total']>=HISTORY_MAX_FILES or legacy_bytes>=HISTORY_MAX_BYTES:break
            if not (counters['activities_added']+counters['activities_known']):
                error=('no-files-imported' if counters['failed'] or counters['inspection_limited'] else 'no-activity-exposed') if counters['catalog_read'] else next((d['error'] for d in reversed(counters['connection_attempts']) if d.get('error')),'no-files')
        elif group=='watch':
            if active_first:
                # Use the exact active pending sequence confirmed on the
                # Instinct 2S Solar; no change to the handshake itself.
                # Pending-upload, default and unfiltered are documented
                # directory views. Treat the standard original directory
                # as a complementary activity catalog on the tested model,
                # even if the active path already imported health files.
                # Read it in a fresh session without a selector message.
                run_session(True,(3,1,0))
                if dual_catalog or not counters['total']:
                    run_session(False,(None,1,3,0) if history_scan else (None,),complement=dual_catalog)
            else:
                # Preserve the 0.32 normal session exactly BEFORE asking
                # for other directory views. Never let a filter hide it.
                run_session(False,(None,3,1,0) if force else (None,3,0))
        else:
            run_session(False,(None,))
        if counters['total']==0 and not error:
            error='no-files' if counters['catalog_read'] else last_directory_error or 'no-files'
    except ProtocolError as exc:
        error=str(exc)
    except Exception as exc:
        # Do not log addresses, PINs, payloads, or sensitive D-Bus messages.
        print(type(exc).__name__,flush=True)
        error='bluetooth-error'
        name=error_name(exc)
        if name!='unknown':diagnostics['dbus_error']=name
    if not error and counters['total'] and not (counters['added'] or counters['skipped']):
        error='no-files-imported'
    health_only=bool(not error and group=='watch' and not (counters['activities_added']+counters['activities_known']) and
                     counters['snapshots_added']+counters['snapshots_known']+counters['wellness_added']+counters['wellness_known'])
    counters['health_only']=health_only
    if activity_test or activity_link:
        counters.update(recent_activities=sum(v is not None and started-86400<=v<=started+300 for v in activity_dates.values()),
                        older_activities=sum(v is not None and v<started-86400 for v in activity_dates.values()),
                        activity_time_unknown=sum(v is None or v>started+300 for v in activity_dates.values()))
    solar_progress()
    payload=findings.payload()
    result=dict(counters,**diagnostics,group=group,model=model,recovery=recovery,finished=int(time.time()),error=error)
    result.update(payload)
    result.update(unique.report())
    with database() as db:
        put(db,'ble_activity_link_last' if activity_link else 'ble_activity_test_last' if activity_test else 'ble_legacy_history_last' if legacy_history else 'ble_last',result)
    report(error or ('health-only' if health_only else 'done'))
    return result

def probe_file_access(bluez,key,device):
    """One explicit read-only FileAccess probe; never replace the sync result."""
    diagnostics={}
    group=device.get('group') or device_group(device.get('model_name') or device.get('name'),device.get('gps',False))
    result=dict(status='error',model=device.get('name','Garmin'),helper_build=HELPER_BUILD)
    def trace(**values):
        # No protobuf bytes, device identifiers, UUIDs, file names or sizes.
        fields={k:v for k,v in values.items() if k in ('stage','transport','protocol_version','registration_status','modern_protocol')}
        diagnostics.update(fields)
        if fields:update(**fields)
    def tick():update()
    try:
        if group!='watch' or not fit_sync_device(device):raise ProtocolError('not-paired')
        update(code='connecting',id=key,group=group,model=result['model'],stage='fileaccess-connect')
        with bluez.connect(device,tick,trace=trace) as transport:
            cid=client_id()
            transport.register(cid)
            update(code='reading')
            result.update(FileAccessProbe(transport,cid,trace=trace).inspect_file_access())
    except ProtocolError as exc:
        result['error']=str(exc)
    except Exception as exc:
        result['error']='bluetooth-error'
        name=error_name(exc)
        if name!='unknown':result['dbus_error']=name
    result.update(diagnostics,finished=int(time.time()))
    with database() as db:
        put(db,'ble_probe_last',result)
    update(code='ready',stage='',transport='')
    return result

def recover_history(bluez,key,device):
    """Manual modern historical recovery, independent of legacy health sync."""
    group=device.get('group') or device_group(device.get('model_name') or device.get('name'),device.get('gps',False))
    unique=UniquePayloads()
    result=dict(status='error',helper_build=HELPER_BUILD,started=int(time.time()),
                activities_added=0,activities_known=0,snapshots_added=0,snapshots_known=0,
                catalog_items=0,activity_candidates=0,unknown_items=0,failed=0,limited=0,pages=0,
                views=[],catalog_types=[],activity_candidates_details=[])
    def trace(**values):
        safe={k:v for k,v in values.items() if k in ('stage','transport','protocol_version','registration_status','modern_protocol','connection_ready')}
        result.update(safe)
        if safe:update(**safe)
    def tick():update()
    def report(code):
        update(code=code,count=result['activities_added']+result['activities_known']+result['snapshots_added']+result['snapshots_known']+result['failed'],
               total=result['activity_candidates'])
    try:
        if group!='watch' or not fit_sync_device(device):raise ProtocolError('not-paired')
        update(code='connecting',id=key,group=group,model=device.get('name','Garmin'),stage='history-connect')
        with bluez.connect(device,tick,trace=trace,scan_watch=True) as transport:
            cid=client_id()
            transport.register(cid)
            session=HistorySession(transport,cid,trace=trace)
            report('reading')
            result['status']=session.enable()
            result['capability_status']=result['status']
            if result['status']=='advertised':
                items={}
                # Filtered views first so a large unfiltered history cannot
                # exhaust the bounded catalog before activity summaries.
                for subtype in (20,33,4,None):
                    view=dict(subtype=subtype,items=0,pages=0,complete=False)
                    result['views'].append(view)
                    try:rows,pages,complete=session.catalog(subtype)
                    except (ProtocolError,FileRejected) as exc:
                        view['status']=str(exc)
                        if str(exc) not in ('catalog-rejected','catalog-no-response'):raise
                        continue
                    view.update(items=len(rows),pages=pages,complete=complete,status='catalog')
                    result['pages']+=pages
                    for row in rows:
                        previous=items.get(row['uid'])
                        if previous is not None:
                            if previous['size']!=row['size'] or (previous['subtype'] is not None and row['subtype'] is not None and previous['subtype']!=row['subtype']):
                                raise ProtocolError('bad-directory')
                            if row['subtype'] is None:continue
                        if len(items)>=HISTORY_MAX_ITEMS and row['uid'] not in items:
                            result['limited']+=1;continue
                        items[row['uid']]=row
                counts=Counter(r['subtype'] for r in items.values() if r['subtype'] is not None)
                result.update(catalog_items=len(items),unknown_items=sum(r['subtype'] is None for r in items.values()),
                              catalog_types=[dict(subtype=t,count=n) for t,n in sorted(counts.items())[:64]],
                              activity_candidates=sum(counts[t] for t in HISTORY_TYPES))
                chosen=sorted((r for r in items.values() if r['subtype'] in HISTORY_TYPES),
                              key=lambda r:(r['subtype']==4,-r['tx']))
                report('importing')
                byte_budget=0
                payloads=set()
                for seq,item in enumerate(chosen):
                    if seq>=HISTORY_MAX_FILES or byte_budget+item['size']>HISTORY_MAX_BYTES:
                        result['limited']+=1;continue
                    if shutil.disk_usage(DATA).free<LIMIT+64*1024**2:raise ProtocolError('storage')
                    byte_budget+=item['size']
                    try:
                        raw=session.pull(item)
                        if len(raw)!=item['size'] or len(raw)>LIMIT:raise ValueError('size')
                        kind=validate(raw)
                        meta=fit_metadata(raw)
                        if kind not in ('activity','snapshot') or meta['fit_type']!=item['subtype']:
                            raise ValueError('unsupported')
                        checksum=digest(raw)
                        if checksum in payloads:
                            unique.add(checksum,kind,False)
                            continue
                        added,_=save_payload(raw,kind)
                        payloads.add(checksum)
                        unique.add(checksum,kind,added)
                        result[('activities' if kind=='activity' else 'snapshots')+('_added' if added else '_known')]+=1
                        if len(result['activity_candidates_details'])<24:
                            result['activity_candidates_details'].append(dict(meta,kind=kind,known=not added,catalog_type=item['subtype']))
                        with database() as db:put(db,'revision',str(time.time_ns()))
                    except (FileRejected,ValueError,OSError) as exc:
                        result['failed']+=1
                        result['last_file_error']=str(exc) if str(exc) in ('bad-size','download-rejected','bad-transfer','size','unsupported','damaged') else 'unreadable'
                    report('importing')
                result['status']='complete' if all(v['complete'] for v in result['views']) and not result['limited'] and not result['failed'] else 'partial'
    except ProtocolError as exc:
        result.update(status='error',error=str(exc))
    except Exception as exc:
        result.update(status='error',error='bluetooth-error',dbus_error=error_name(exc))
    result['finished']=int(time.time())
    result.update(unique.report())
    with database() as db:put(db,'ble_history_last',result)
    update(code='ready',stage='',transport='')
    return result

class ExploreCheckpoint:
    """Private, per-bond ledger. Incomplete lines restart from their first part.

    Cache only explicit snapshots and successfully validated local summaries.
    A failed or interrupted line remains eligible, behind unattempted lines.
    Never reconcile remote removals or delete local recordings.
    """
    def __init__(self,key,recheck=False):
        self.key=key
        with database() as db:
            if recheck:db.execute('DELETE FROM explore_checkpoint WHERE device=?',(key,))
            self.rows={line:(attempts,state,reason,checksum,version) for line,attempts,state,reason,checksum,version in
                       db.execute('SELECT line,attempts,state,reason,checksum,version FROM explore_checkpoint WHERE device=?',(key,))}
        self.versions={}

    def target(self,checksum):
        p=import_target(INBOX,checksum,'activity')
        return p.with_name('explore-'+p.name)

    def lookup(self,uid,version):
        line=digest(uid)
        self.versions[line]=version
        attempts,state,reason,checksum,old_version=self.rows.get(line,(0,'pending','',None,version))
        if old_version!=version:
            self.rows.pop(line,None)
            return 'pending',0
        if state=='saved':
            try:
                raw=read(self.target(checksum))
                if digest(raw)!=checksum or validate(raw)!='activity':raise ValueError('damaged')
            except (OSError,ValueError,TypeError):
                return 'retry',attempts
        return state,attempts

    def write(self,uid,attempts,state,reason,checksum=None,revision=False):
        line=digest(uid)
        with database() as db:
            db.execute('INSERT OR REPLACE INTO explore_checkpoint VALUES(?,?,?,?,?,?,?)',
                       (self.key,line,attempts,state,reason,checksum,self.versions[line]))
            if revision:put(db,'revision',str(time.time_ns()))
        self.rows[line]=(attempts,state,reason,checksum,self.versions[line])

    def attempt(self,uid):
        attempts=self.rows.get(digest(uid),(0,))[0]
        self.write(uid,attempts+1,'retry','interrupted')

    def mark(self,uid,state,reason):
        self.write(uid,self.rows[digest(uid)][0],state,reason)

    def save(self,uid,value):
        try:
            raw=explore_summary.encode(value)
        except (ValueError,OverflowError) as exc:
            reason=str(exc)
            if reason not in ('missing-timestamps','invalid-timestamps','missing-sport','invalid-sport','missing-timer','invalid-timer','timer-span-mismatch'):
                reason='fit-encoding'
            self.mark(uid,'retry',reason)
            return 'failed',reason
        try:
            if validate(raw)!='activity':raise ValueError('unsupported')
        except ValueError:
            self.mark(uid,'retry','fit-validation')
            return 'failed','fit-validation'
        checksum=digest(raw)
        try:
            target=self.target(checksum)
            with tempfile.NamedTemporaryFile(dir=DATA,prefix='.ble-part-') as f:
                f.write(raw);f.flush();os.fsync(f.fileno())
                try:os.link(f.name,target)
                except FileExistsError:
                    if digest(read(target))!=checksum:raise ValueError('damaged')
                    outcome='known'
                else:
                    # Make the directory entry durable before recording success.
                    fd=os.open(str(target.parent),os.O_RDONLY|os.O_DIRECTORY)
                    try:os.fsync(fd)
                    finally:os.close(fd)
                    outcome='added'
        except (OSError,ValueError):
            self.mark(uid,'retry','storage-error')
            return 'failed','storage-error'
        self.write(uid,self.rows[digest(uid)][0],'saved','summary-'+outcome,checksum,revision=True)
        return outcome,'summary-'+outcome

def recover_explore(bluez,key,device,recheck=False):
    """Read only explicitly announced historical activity lines."""
    result=dict(helper_build=HELPER_BUILD,started=int(time.time()),status='error',
                activities_added=0,activities_known=0,failed=0,recheck=recheck)
    session=None
    def trace(**values):
        safe={k:v for k,v in values.items() if k in ('stage','transport','protocol_version','registration_status','modern_protocol')}
        result.update(safe)
        if 'explore_progress' in values:safe['explore_progress']=values['explore_progress']
        if safe:update(**safe)
    try:
        if not fit_sync_device(device) or (device.get('group') or device_group(device.get('name')))!='watch':
            raise ProtocolError('not-paired')
        update(code='connecting',id=key,group='watch',model=device.get('name','Garmin'),stage='explore-connect',explore_progress={})
        with bluez.connect(device,lambda:update(),trace=trace,scan_watch=True) as transport:
            cid=client_id()
            transport.register(cid)
            ledger=ExploreCheckpoint(key,recheck)
            session=ExploreSession(transport,cid,trace=trace,checkpoint=ledger)
            update(code='reading')
            result['status']=session.retrieve()
    except ProtocolError as exc:
        result.update(status='error',error=str(exc))
    except Exception as exc:
        result.update(status='error',error='bluetooth-error',dbus_error=error_name(exc))
    if session is not None:
        if not session.stop_reason:
            session.stop_reason='interrupted' if result.get('error') else result['status']
        if session.current is not None:
            session.reasons['interrupted']+=1
        result.update(session.report())
        for name in ('activities_added','activities_known','failed'):
            result[name]=session.counts[name]
        if result['failed'] or (result['status']=='error' and (session.counts['activity_references'] or session.counts['attempted'])):
            result['status']='partial'
    result['finished']=int(time.time())
    with database() as db:put(db,'ble_explore_last',result)
    update(code='ready',stage='',transport='',explore_progress={})
    return result

def export_activity(activity):
    """Export a specifically requested local FIT into Downloads; no network upload."""
    if not isinstance(activity,str) or not re.fullmatch(r'[0-9a-f]{64}',activity):
        raise ValueError('invalid activity')
    with database() as db:
        rows=db.execute('SELECT path,result FROM cache').fetchall()
    import json
    raw=None
    derived=False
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
                derived=bool(json.loads(result).get('derived_summary'))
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
    dest=target/(('explore-' if derived else '')+activity+'.fit')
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

def companion_settings():
    with database() as db:
        cfg=get(db,'ble_companion',{})
        return cfg if isinstance(cfg,dict) else {}

def companion_report(status):
    # Keep only allowlisted counters/timings. Preserve the last test when
    # restarting the helper or disabling the companion; no media metadata.
    status=clean_companion_report(status)
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        test=status.get('weather_test',{})
        last=weather_test_report(get(db,'ble_weather_test_last',{}))
        # A late helper report cannot resurrect a cancelled/superseded test.
        if test and test.get('requested_utc_ms')==last.get('requested_utc_ms') and last.get('result') in ('queued','running'):
            put(db,'ble_weather_test_last',test)
            if test.get('result') not in ('queued','running'):
                cfg=get(db,'ble_companion',{})
                if isinstance(cfg,dict) and cfg.get('weather_test')==test['requested_utc_ms']:
                    cfg.pop('weather_test',None);put(db,'ble_companion',cfg)
        state=get(db,'ble_live',{})
        state.update(companion=status,heartbeat=time.time())
        put(db,'ble_live',state)
        if status.get('connection_attempts',0) or status.get('connections',0):
            put(db,'ble_companion_last',status)

def watch():
    with (DATA/'ble.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for p in DATA.glob('.ble-part-*'):
            p.unlink(missing_ok=True)
        bluez=None
        companion=CompanionRuntime(companion_report,companion_settings,client_id)
        last_attempt=time.monotonic()-AUTO_PERIOD
        found={};last_scan=-100.0
        # A stale request from a previous service instance is never replayed.
        with database() as db:
            put(db,'ble_request',None)
            put(db,'export_request',None)
            put(db,'ble_live',dict(helper_build=HELPER_BUILD))
            cfg=get(db,'ble_companion',{})
            if isinstance(cfg,dict) and cfg.pop('weather_test',None) is not None:put(db,'ble_companion',cfg)
            last=weather_test_report(get(db,'ble_weather_test_last',{}))
            if last.get('result') in ('queued','running'):
                last.update(result='cancelled',phase='finished',reason='helper-restarted',finished_utc_ms=int(time.time()*1000))
                put(db,'ble_weather_test_last',last)
            gpx.ble_reset(db)
        while True:
            try:
                process_export()
                if bluez is None:
                    bluez=BlueZ()
                    last_scan=-100.0
                # Avoid a costly ObjectManager round trip for every media
                # frame. Re-enumerate at least once per second while connected.
                if companion.ctx is None or time.monotonic()-last_scan>=1:
                    if companion.session is not None and companion.session.calls is not None:
                        found=candidates(bluez,bluez.objects(priority=companion.session.priority_dbus))
                    else:found=candidates(bluez)
                    last_scan=time.monotonic()
                with database() as db:
                    db.execute('BEGIN IMMEDIATE')
                    state=get(db,'ble_live',{})
                    auto=get(db,'ble_auto')
                    companion_cfg=get(db,'ble_companion',{})
                    if not isinstance(companion_cfg,dict):companion_cfg={}
                    target=companion_cfg.get('device')
                    test=weather_test_report(get(db,'ble_weather_test_last',{}))
                    token=companion_cfg.get('weather_test')
                    if type(token) is int and test.get('requested_utc_ms')==token and test.get('result')=='queued' and int(time.time()*1000)-token>=90000:
                        test.update(result='failed',phase='finished',reason='queue-timeout',finished_utc_ms=int(time.time()*1000))
                        put(db,'ble_weather_test_last',test)
                        companion_cfg.pop('weather_test',None);put(db,'ble_companion',companion_cfg)
                    if target in found and (not fit_sync_device(found[target]) or device_view(target,found[target])['group']!='watch'):
                        if test.get('result') in ('queued','running'):
                            test.update(result='cancelled',phase='finished',reason='settings-changed',finished_utc_ms=int(time.time()*1000));put(db,'ble_weather_test_last',test)
                        companion_cfg={};put(db,'ble_companion',{})
                    state['companion_config']=companion_cfg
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
                    manual=bool(request and len(request)==3 and time.time()-120<request[2]<=time.time() and request[0] in found and fit_sync_device(found[request[0]]) and request[1] in ('sync','verify','recovery','standard','fileaccess-probe','history','legacy-history','activity-test','activity-link','explore-history','explore-recheck') and (request[1] not in ('fileaccess-probe','history','legacy-history','activity-test','activity-link','explore-history','explore-recheck') or device_group(found[request[0]].get('model_name') or found[request[0]].get('name'),found[request[0]].get('gps',False))=='watch'))
                    # An automatic history job must not interrupt an explicit
                    # weather test or the short period for observing the glance.
                    # Explicit sync actions still take priority.
                    test_active=bool(companion_cfg.get('weather_test') and test.get('result') in ('queued','running'))
                    test_grace=bool(target and test.get('finished_utc_ms') and 0<=int(time.time()*1000)-test['finished_utc_ms']<75000)
                    # Avoid automatic sync tearing down the bridge mid-call
                    # or while an opted-in resume is awaiting verification.
                    call_busy=bool(companion.call_monitor and companion.call_monitor.lifecycle().get('busy') is True)
                    resume_guard=bool(companion.session and companion.session.music_resume and (companion.session.music_resume.key is not None or getattr(companion.session.music_resume,"delayed_pause",None) is not None))
                    due=not (test_active or test_grace or call_busy or resume_guard) and auto in found and fit_sync_device(found[auto]) and time.monotonic()-last_attempt>=AUTO_PERIOD
                    if job:state['code']='gpx-running'
                    elif manual or due:state['code']='connecting'
                    put(db,'ble_live',state)
                if job or manual or due:
                    if companion.ctx is not None:companion.close('paused-for-sync')
                if job:
                    run_gpx(bluez,job,found.get(job['device']))
                elif manual or due:
                    key=request[0] if manual else auto
                    last_attempt=time.monotonic()
                    update(id=key,model=found[key]['name'])
                    if manual and request[1]=='history':
                        recover_history(bluez,key,found[key])
                    elif manual and request[1]=='activity-link':
                        run_sync(bluez,key,found[key],True,manual=True,activity_link=True)
                    elif manual and request[1] in ('explore-history','explore-recheck'):
                        recover_explore(bluez,key,found[key],request[1]=='explore-recheck')
                    elif manual and request[1]=='activity-test':
                        run_sync(bluez,key,found[key],True,manual=True,activity_test=True)
                    elif manual and request[1]=='legacy-history':
                        run_sync(bluez,key,found[key],True,manual=True,legacy_history=True)
                    elif manual and request[1]=='fileaccess-probe':
                        probe_file_access(bluez,key,found[key])
                    else:
                        run_sync(bluez,key,found[key],manual and request[1]=='verify',recovery=manual and request[1]=='recovery',standard=manual and request[1]=='standard',manual=manual)
                elif request:
                    update(code='not-paired')
                else:
                    companion.step(bluez,found,companion_cfg)
            except ImportError:
                if companion.ctx is not None:companion.close('disconnected')
                with database() as db:gpx.ble_reset(db,'missing-dependency')
                update(code='missing-dependency',devices=[])
            except ProtocolError as exc:
                if companion.ctx is not None:companion.close('disconnected')
                with database() as db:gpx.ble_reset(db,str(exc))
                update(code=str(exc),devices=[])
            except Exception as exc:
                if companion.ctx is not None:companion.close('disconnected')
                print(type(exc).__name__,flush=True)
                bluez=None
                with database() as db:gpx.ble_reset(db,'bluetooth-error')
                update(code='bluetooth-error',devices=[])
            time.sleep(.05 if companion.ctx is not None else 1 if companion.key else 2)

if __name__=='__main__':
    os.umask(0o077)
    INBOX.mkdir(parents=True,exist_ok=True)
    watch()
