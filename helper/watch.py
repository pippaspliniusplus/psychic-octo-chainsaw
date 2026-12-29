# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only Garmin importer. Only the supervisor enumerates USB while idle."""
import fcntl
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
from oecommon import import_target,DATA,LIMIT,database,digest,get,put,read,reason,validate,device_group
import xmldevice
import gpx
import gpx_usb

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

def mounted(bus,addr,serial='',meta=None):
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
            for folder in garmin.iterdir():
                if folder.is_symlink() or not folder.is_dir() or folder.name.lower() not in ('activity','activities','hsa','monitor','monitoring','sleep','hrvstatus','metrics'):
                    continue
                entries=[]
                source=str(store.relative_to(volume))+('' if folder.name.lower()=='activity' else '/'+folder.name)
                for p in folder.iterdir():
                    if not p.is_symlink() and p.is_file():
                        st=p.stat()
                        entries.append(Entry(p.name,st.st_size,p,source,st.st_mtime_ns))
                yield entries

def copy_file(entry,out):
    out.write(read(entry.ref))

def progress(**fields):
    with database(DATA) as db:
        state=get(db,'live',{})
        state.update(fields,progress=time.time())
        put(db,'live',state)

def ingest(groups,fetch,identity='',force=False,model=''):
    entries=[e for group in groups for e in group if e.name.lower().endswith('.fit')]
    added=failed=skipped=0
    activities_added=snapshots_added=wellness_added=bpm_added=0
    issues=[]
    last=0
    with database(DATA) as db:
        for index,e in enumerate(sorted(entries,key=lambda x:x.name,reverse=True)):
            if time.monotonic()-last>1 or index==0:
                progress(code='importing',count=index,total=len(entries),added=added,phase='copying')
                last=time.monotonic()
            source=e.store+'/'+e.name
            signature=f'{e.size}:{e.modified}'
            if identity and e.modified and not force:
                previous=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                                    (identity,source,signature)).fetchone()
                if previous:
                    candidates=[folder/(previous[0]+'.fit') for folder in (INBOX,INBOX/'BloodPressure') if not folder.is_symlink()]
                    if any(not dest.is_symlink() and dest.is_file() and dest.stat().st_size==e.size for dest in candidates):
                        skipped+=1
                        continue
            if shutil.disk_usage(DATA).free<LIMIT+64*1024**2:
                raise RuntimeError('storage')
            try:
                if not 0<e.size<=LIMIT:
                    raise ValueError('size')
                with tempfile.NamedTemporaryFile(dir=DATA,prefix='.oe-part-') as out:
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
                        if kind=='snapshot':
                            snapshots_added+=1
                        elif kind=='wellness':
                            wellness_added+=1
                        elif kind=='bpm':
                            bpm_added+=1
                        else:
                            activities_added+=1
                    except FileExistsError:
                        if digest(read(dest))!=key:
                            raise ValueError('damaged')
                        skipped+=1
            except Exception as exc:
                failed+=1
                if len(issues)<100:
                    issues.append(dict(file=e.name,code=reason(exc)))
                continue
            if identity:
                db.execute('INSERT OR REPLACE INTO transfers VALUES(?,?,?,?,?)',
                           (identity,source,signature,key,time.time()))
            put(db,'revision',str(time.time_ns()))
            db.commit()
        result=dict(added=added,failed=failed,skipped=skipped,issues=issues,activities_added=activities_added,snapshots_added=snapshots_added,wellness_added=wellness_added,bpm_added=bpm_added,
                    total=len(entries),count=len(entries),finished=int(time.time()),group=device_group(model),model=model)
        put(db,'last',result)
    progress(code='done',phase='complete',**result)
    return added,failed

def worker(identity,force):
    resource.setrlimit(resource.RLIMIT_FSIZE,(LIMIT,LIMIT))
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
        groups=mass.groups(usb,lambda phase:progress(backend='Mass storage',phase=phase),meta)
        run(groups,lambda entry,out:mass.fetch(usb,entry,out,read,(bus,addr)),'Mass storage')
        return
    progress(backend='MTP',phase='detecting')
    groups=list(mounted(bus,addr,d['serial'] if d['stable'] else '',meta))
    if groups:
        run(groups,copy_file,'GVfs')
    else:
        progress(backend='libmtp',phase='opening')
        with connect(bus,addr,meta) as (groups,fetch):
            progress(backend='libmtp',phase='listing')
            run(list(groups),fetch,'libmtp')

def supervise(device,force):
    progress(code='reading',count=0,total=0,phase='detecting')
    with subprocess.Popen([sys.executable,'-B',__file__,'--worker',device['id'],str(int(force))]) as proc:
        while proc.poll() is None:
            try:
                proc.wait(timeout=4)
                break
            except subprocess.TimeoutExpired:
                with database(DATA) as db:
                    live=get(db,'live',{})
                    live['heartbeat']=time.time()
                    put(db,'live',live)
                if time.time()-live.get('progress',0)>IDLE:
                    proc.kill()
                    proc.wait()
                    progress(code='timeout')
                    return False
                if [(d['id'],d['bus'],d['addr']) for d in devices()]!=[(device['id'],device['bus'],device['addr'])]:
                    proc.kill()
                    proc.wait()
                    progress(code='disconnected')
                    return False
        if proc.returncode<0:
            progress(code='error')
        return proc.returncode==0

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
            gpx.reset(db)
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
                request=get(db,'request')
                put(db,'request',None)
                manual=bool(d and request and request[0]==d['id'])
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
                put(db,'live',live)
                put(db,'gpx_heartbeat',time.time())
                put(db,'gpx_files',staged)
                put(db,'gpx_folder_error',folder_error)
                job=gpx.claim(db,d)
            if job:
                supervise_gpx(job)
            elif manual or (trusted and not completed and time.time()>=retry):
                completed=supervise(d,manual and request[1]=='verify')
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
            progress(code=str(e) if str(e) in ('storage','ambiguous','folder','missing-mtp','direct-64bit','mass-no-block','mass-mount-required','mass-mount-failed','mass-unreadable','disconnected','mtp-no-device','mtp-open-failed','mtp-storage-failed') else 'error')
            print(type(e).__name__, str(e) if isinstance(e,(RuntimeError,ValueError)) else (getattr(e,'strerror',None) or 'I/O error'),flush=True)
            sys.exit(1)
    elif sys.argv[1:2]==['--gpx-worker']:
        gpx_worker(sys.argv[2])
    else:
        watch()
