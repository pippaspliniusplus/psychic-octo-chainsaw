# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only Garmin importer. Only the supervisor enumerates USB while idle."""
import fcntl
from contextlib import contextmanager
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote
from direct import connect, Entry
import mass
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from oecommon import import_target,DATA,LIMIT,database,digest,get,put,read,reason,validate,device_group,fit_metadata,import_folders
import xmldevice
import gpx
import gpx_usb
from diagnostics import Findings,UniquePayloads
import usb_jobs

INBOX=DATA/'inbox'
IDLE=180

def devices():
    for path in Path('/sys/bus/usb/devices').glob('*/idVendor'):
        try:
            if path.read_text().strip().lower()!='091e':
                continue
            def attr(key,default=''):
                try:
                    return (path.parent/key).read_text().strip()
                except OSError:
                    return default
            bus,addr=int(attr('busnum')),int(attr('devnum'))
            serial=attr('serial')
            stable=bool(serial.strip('0 ')) and serial.lower() not in ('unknown','none')
            identity=digest((attr('idProduct')+':'+serial).encode()) if stable else f'usb-{bus}-{addr}'
            yield dict(bus=bus,addr=addr,id=identity,stable=stable,
                       model=attr('product') or 'Garmin',serial=serial,
                       transport='mass' if '08' in mass.interface_classes(path.parent) else 'mtp')
        except (OSError,ValueError):
            continue

def mounted(bus,addr,serial='',meta=None,recover=False):
    base=Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))/'gvfs'
    exact=[]
    named=[]
    for volume in base.glob('mtp:host=*'):
        host=unquote(volume.name)
        if host.lower()==f'mtp:host=[usb:{bus:03},{addr:03}]':
            exact.append(volume)
        elif serial and host.lower().startswith(('mtp:host=garmin_','mtp:host=091e_')) and host.endswith('_'+serial):
            named.append(volume)
    matches=exact or named
    if len(matches)>1:
        raise RuntimeError('ambiguous')
    for volume in matches:
        if volume.is_symlink():
            continue
        for store in [volume,*volume.iterdir()]:
            if not store.is_dir() or store.is_symlink():
                continue
            garmin=next((p for p in store.iterdir() if p.name.lower()=='garmin' and not p.is_symlink() and p.is_dir()),None)
            if garmin is None:
                continue
            if meta is not None:
                try:
                    xml=next(p for p in garmin.iterdir() if p.name.lower()=='garmindevice.xml')
                    raw=read(xml,2**20)
                    if b'<!DOCTYPE' not in raw.upper() and b'\x00' not in raw:
                        dev=xmldevice.parse(raw)
                        meta.update(model=dev.description or meta['model'],firmware=dev.software_version_str)
                except Exception:
                    pass
                try:
                    space=shutil.disk_usage(store)
                    if space.total:
                        meta['space']=round(space.free/2**30,2)
                except OSError:
                    pass
            from fitpaths import directories
            for folder in directories(store,recover):
                entries=[]
                source=str(store.relative_to(volume))+'/'+str(folder.relative_to(store))
                for p in folder.iterdir():
                    if not p.is_symlink() and p.is_file() and p.stat().st_dev==store.stat().st_dev:
                        st=p.stat()
                        entries.append(Entry(p.name,st.st_size,p,source,st.st_mtime_ns))
                yield entries


def copy_file(entry,out):
    out.write(read(entry.ref))

def progress(**fields):
    with database(DATA) as db:
        db.execute('BEGIN IMMEDIATE')
        state=get(db,'live',{})
        state.update(fields,progress=time.time(),helper_build=usb_jobs.BUILD)
        put(db,'live',state)
        job=get(db,'usb_attempt',{})
        if job.get('code')=='running':
            job.update({k:v for k,v in fields.items() if k in usb_jobs.PROGRESS})
            put(db,'usb_attempt',job)

@contextmanager
def file_limit():
    # Keep the cap on device-supplied payloads, NOT on SQLite and its journal.
    # A large existing wellness database may already exceed LIMIT.
    previous=resource.getrlimit(resource.RLIMIT_FSIZE)
    soft=LIMIT if previous[0]==resource.RLIM_INFINITY else min(LIMIT,previous[0])
    resource.setrlimit(resource.RLIMIT_FSIZE,(soft,previous[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE,previous)

def ingest(groups,fetch,identity='',force=False,model=''):
    entries=[e for group in groups for e in group if e.name.lower().endswith('.fit')]
    added=failed=skipped=0
    kinds=('activity','snapshot','wellness','bpm','metrics','auxiliary')
    def count_row():
        return dict(total=0,failed=0,ignored=0,unrecognized=0,solar_added=0,solar_known=0,**{k+'_'+state:0 for k in kinds for state in ('added','known')})
    catalog={}
    counts=count_row()
    findings=Findings()
    unique=UniquePayloads()
    candidates=[]
    last=0
    def classify(data,kind,e,known,row):
        unique.add(digest(data),kind,not known)
        for target in (counts,row):
            target[kind+('_known' if known else '_added')]+=1
        if kind=='wellness' and fit_metadata(data)['fit_type']==58:
            for target in (counts,row):target['solar_known' if known else 'solar_added']+=1
        if kind in ('metrics','auxiliary'):
            findings.archive(data,dict(file=e.name,folder=e.store,kind=kind,known=known,**fit_metadata(data)))
        if kind in ('activity','snapshot') and len(candidates)<24:
            candidates.append(dict(file=e.name,folder=e.store,kind=kind,known=known,**fit_metadata(data)))
    with database(DATA) as db:
        for index,e in enumerate(sorted(entries,key=lambda x:x.name,reverse=True)):
            if time.monotonic()-last>1 or index==0:
                progress(code='importing',count=index,total=len(entries),added=added,phase='copying')
                last=time.monotonic()
            source=e.store+'/'+e.name
            row=catalog.setdefault(e.store,count_row())
            row['total']+=1
            counts['total']+=1
            signature=f'{e.size}:{e.modified}'
            if identity and e.modified and not force:
                previous=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                                    (identity,source,signature)).fetchone()
                if previous:
                    # Do not let an old size-only checkpoint mask an activity
                    # or report a stale classification. Check the actual inbox.
                    local=None
                    for folder in import_folders(INBOX):
                        if INBOX.is_symlink() or folder.is_symlink():continue
                        try:
                            raw=read(folder/(previous[0]+'.fit'))
                            if len(raw)==e.size and digest(raw)==previous[0]:
                                local=(raw,validate(raw))
                                break
                        except (OSError,ValueError):
                            continue
                    if local is not None:
                        classify(*local,e,True,row)
                        skipped+=1
                        continue
            if shutil.disk_usage(DATA).free<LIMIT+64*1024**2:
                raise RuntimeError('storage')
            data=None
            try:
                if not 0<e.size<=LIMIT:
                    raise ValueError('size')
                with tempfile.NamedTemporaryFile(dir=DATA,prefix='.oe-part-') as out:
                    with file_limit():
                        fetch(e,out)
                    out.seek(0)
                    data=out.read(LIMIT+1)
                    if len(data)!=e.size:
                        raise ValueError('transfer')
                    kind=validate(data)
                    key=digest(data)
                    dest=import_target(INBOX,key,kind)
                    try:
                        os.link(out.name,dest)
                        added+=1
                        known=False
                    except FileExistsError:
                        if digest(read(dest))!=key:
                            raise ValueError('damaged')
                        skipped+=1
                        known=True
                    classify(data,kind,e,known,row)
            except Exception as exc:
                issue=dict(file=e.name,folder=e.store,code=reason(exc))
                if data is not None and len(data)<=LIMIT:
                    issue.update(fit_metadata(data))
                state=findings.record(issue)
                row[state]+=1
                counts[state]+=1
                failed+=state=='failed'
                continue
            if identity:
                db.execute('INSERT OR REPLACE INTO transfers VALUES(?,?,?,?,?)',
                           (identity,source,signature,key,time.time()))
            put(db,'revision',str(time.time_ns()))
            db.commit()
        result=dict(added=added,failed=failed,skipped=skipped,**findings.payload(),**unique.report(),
                    activities_added=counts['activity_added'],activities_known=counts['activity_known'],
                    snapshots_added=counts['snapshot_added'],snapshots_known=counts['snapshot_known'],
                    wellness_added=counts['wellness_added'],wellness_known=counts['wellness_known'],
                    solar_added=counts['solar_added'],solar_known=counts['solar_known'],
                    bpm_added=counts['bpm_added'],bpm_known=counts['bpm_known'],
                    metrics_added=counts['metrics_added'],metrics_known=counts['metrics_known'],
                    auxiliary_added=counts['auxiliary_added'],auxiliary_known=counts['auxiliary_known'],
                    file_catalog=[dict(folder=k,**v) for k,v in sorted(catalog.items())[:512]],
                    catalog_folder_count=len(catalog),activity_candidates=candidates,
                    recovery_scan=bool(force),total=len(entries),count=len(entries),finished=int(time.time()),group=device_group(model),model=model)
        job=get(db,'usb_attempt',{})
        if job.get('code')=='running':
            result['attempt_token']=job['token']
        result['helper_build']=usb_jobs.BUILD
        put(db,'last',result)
    progress(code='done',phase='complete',**{k:v for k,v in result.items() if k not in ('issues','archived_candidates','activity_candidates','file_catalog','issue_groups','attempt_token')})
    return added,failed


def worker(identity,force):
    found=list(devices())
    if len(found)!=1 or found[0]['id']!=identity:
        raise RuntimeError('ambiguous')
    d=found[0]
    bus,addr=d['bus'],d['addr']
    meta={'model':d['model']}
    def run(groups,fetch,backend):
        progress(backend=backend,**meta)
        if not groups:
            raise RuntimeError('folder')
        ingest(groups,fetch,identity if d['stable'] else '',force,meta['model'])
    if d.get('transport')=='mass':
        progress(backend='Mass storage',phase='detecting')
        usb=mass.usb_device(bus,addr)
        groups=mass.groups(usb,lambda phase:progress(backend='Mass storage',phase=phase),meta,recover=force)
        run(groups,lambda entry,out:mass.fetch(usb,entry,out,read,(bus,addr)),'Mass storage')
        return
    progress(backend='MTP',phase='detecting')
    groups=list(mounted(bus,addr,d['serial'] if d['stable'] else '',meta,recover=force))
    if groups:
        run(groups,copy_file,'GVfs')
    else:
        progress(backend='libmtp',phase='opening')
        with connect(bus,addr,meta,recover=force) as (groups,fetch):
            progress(backend='libmtp',phase='listing')
            run(list(groups),fetch,'libmtp')

def supervise(device,force):
    # Nonzero exits, including crashes before worker exception handling, must
    # surface as a durable failed attempt rather than the old successful scan.
    try:
        return supervise_worker(device,force)
    except Exception as exc:
        progress(code='worker-exit',error_class=type(exc).__name__)
        return False

def supervise_worker(device,force):
    progress(code='reading',count=0,total=0,phase='detecting')
    with subprocess.Popen([sys.executable,'-B',__file__,'--worker',device['id'],str(int(force))]) as proc:
        while proc.poll() is None:
            try:
                proc.wait(timeout=4)
                break
            except subprocess.TimeoutExpired:
                with database(DATA) as db:
                    db.execute('BEGIN IMMEDIATE')
                    live=get(db,'live',{})
                    live['heartbeat']=time.time()
                    put(db,'live',live)
                if time.time()-live.get('progress',0)>IDLE:
                    proc.kill()
                    proc.wait()
                    progress(code='timeout',exit_code=proc.returncode)
                    return False
                if [(d['id'],d['bus'],d['addr']) for d in devices()]!=[(device['id'],device['bus'],device['addr'])]:
                    proc.kill()
                    proc.wait()
                    progress(code='disconnected',exit_code=proc.returncode)
                    return False
        if proc.returncode!=0:
            with database(DATA) as db:
                live=get(db,'live',{})
            # Preserve a specific worker error if the child recorded one.
            if live.get('code') not in usb_jobs.ERRORS:
                progress(code='worker-exit',exit_code=proc.returncode)
            else:
                progress(exit_code=proc.returncode)
            return False
        return True

def run_attempt(device,job):
    ok=supervise(device,job['mode']=='verify')
    with database(DATA) as db:
        db.execute('BEGIN IMMEDIATE')
        live=get(db,'live',{})
        result=get(db,'last',{})
        if result.get('attempt_token')==job['token']:
            usb_jobs.finish(db,job,'done',finished_import=result['finished'],
                            count=result.get('count',0),total=result.get('total',0),added=result.get('added',0),phase='complete')
            put(db,'live',dict(live,code='done',phase='complete'))
            return True
        error='no-result' if ok else live.get('code','worker-exit')
        usb_jobs.finish(db,job,'failed',error,**{k:v for k,v in live.items() if k in usb_jobs.PROGRESS})
        if ok:put(db,'live',dict(live,code='no-result'))
        return False

def gpx_worker(job_id):
    with database(DATA) as db:
        job=get(db,'gpx_last',{})
    if job.get('id')!=job_id or job.get('code')!='running':
        return
    try:
        found=list(devices())
        if len(found)!=1 or any(job[k]!=found[0].get('id' if k=='device' else k) for k in ('device','bus','addr')) or found[0]['transport']!='mass':
            raise ValueError('disconnected')
        usb=mass.usb_device(job['bus'],job['addr'])
        def update(**values):
            with database(DATA) as db:
                state=get(db,'gpx_last',{})
                if state.get('id')==job_id:
                    put(db,'gpx_last',dict(state,progress=time.time(),**values))
        update()
        result=gpx_usb.transfer(job,usb,progress=update)
        with database(DATA) as db:
            gpx.finish(db,job,code='done',**result)
    except Exception as exc:
        code=str(exc)
        if code not in ('disconnected','ambiguous','folder','read-only','model','changed','invalid-gpx','limit','collision','atomic-unsupported','mass-no-block','mass-mount-required','mass-mount-failed'):
            code='io'
        with database(DATA) as db:
            gpx.finish(db,job,code='error',error=code)

def supervise_gpx(job):
    with subprocess.Popen([sys.executable,'-B',__file__,'--gpx-worker',job['id']]) as proc:
        while proc.poll() is None:
            try:proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                with database(DATA) as db:
                    db.execute('BEGIN IMMEDIATE')
                    live=get(db,'live',{})
                    live['heartbeat']=time.time()
                    put(db,'live',live)
                    put(db,'gpx_heartbeat',time.time())
                    state=get(db,'gpx_last',{})
                connected=list(devices())
                error='disconnected' if len(connected)!=1 or any(job[k]!=connected[0].get('id' if k=='device' else k) for k in ('device','bus','addr')) else ''
                if not error and time.time()-state.get('progress',job['requested'])>IDLE:
                    error='timeout'
                if error:
                    proc.kill();proc.wait()
                    with database(DATA) as db:
                        gpx.finish(db,job,code='error',error=error)
                    return
        with database(DATA) as db:
            if get(db,'gpx_last',{}).get('code')=='running':
                gpx.finish(db,job,code='error',error='interrupted')

def watch():
    with (DATA/'mtp.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with database(DATA) as db:
            db.execute('BEGIN IMMEDIATE')
            gpx.reset(db)
            usb_jobs.reset(db)
        previous=None
        completed=False
        retry=0
        while True:
            found=list(devices())
            d=found[0].copy() if len(found)==1 else {}
            d.pop('serial',None)
            changed=d!=previous
            if changed:
                completed=False
                retry=0
            previous=d
            try:
                staged=gpx_usb.staged()
                folder_error=False
            except (OSError,ValueError):
                staged=[];folder_error=True
            with database(DATA) as db:
                db.execute('BEGIN IMMEDIATE')
                live={} if changed else get(db,'live',{})
                trusted=False
                if not d:
                    live={'code':'ambiguous' if found else 'waiting'}
                else:
                    if changed:
                        live=dict(d,code='ready')
                    if d['stable']:
                        db.execute('INSERT OR IGNORE INTO devices(id,label) VALUES(?,?)',
                                   (d['id'],d['model']+' · '+d['id'][:6]))
                        trusted=bool(db.execute('SELECT trusted FROM devices WHERE id=?',(d['id'],)).fetchone()[0])
                    live['trusted']=trusted
                live['heartbeat']=time.time()
                live['helper_build']=usb_jobs.BUILD
                put(db,'live',live)
                put(db,'gpx_heartbeat',time.time())
                put(db,'gpx_files',staged)
                put(db,'gpx_folder_error',folder_error)
                job=gpx.claim(db,d)
                scan_job=None if job else usb_jobs.claim(db,d,len(found))
                if not job and not scan_job and not get(db,'request') and trusted and not completed and time.time()>=retry:
                    scan_job=usb_jobs.start(db,usb_jobs.make(d,'auto'))
                if scan_job:
                    for key in ('error_class','errno','exit_code'):
                        live.pop(key,None)
                    put(db,'live',dict(live,code='reading',phase='detecting',count=0,total=0,progress=time.time()))
            if job:
                supervise_gpx(job)
            elif scan_job:
                completed=run_attempt(d,scan_job)
                retry=time.time()+30
                for p in DATA.glob('.oe-part-*'):
                    p.unlink(missing_ok=True)
            time.sleep(4)

if __name__=='__main__':
    os.umask(0o077)
    INBOX.mkdir(parents=True,exist_ok=True)
    if sys.argv[1:2]==['--worker']:
        try:
            worker(sys.argv[2],sys.argv[3]=='1')
        except Exception as e:
            progress(code=str(e) if str(e) in usb_jobs.ERRORS else 'error',error_class=type(e).__name__,errno=getattr(e,'errno',None))
            print(type(e).__name__, str(e) if isinstance(e,(RuntimeError,ValueError)) else (getattr(e,'strerror',None) or 'I/O error'),flush=True)
            sys.exit(1)
    elif sys.argv[1:2]==['--gpx-worker']:
        gpx_worker(sys.argv[2])
    else:
        watch()
