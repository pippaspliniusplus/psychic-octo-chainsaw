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
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from oecommon import DATA,LIMIT,database,digest,get,put,read,reason,validate
import xmldevice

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
                       model=attr('product') or 'Garmin',serial=serial)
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
            folder=store
            for part in ('garmin','activity'):
                folder=next((p for p in folder.iterdir() if p.name.lower()==part and not p.is_symlink() and p.is_dir()),None)
                if folder is None:
                    break
            else:
                if meta is not None:
                    try:
                        xml=next(p for p in folder.parent.iterdir() if p.name.lower()=='garmindevice.xml')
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
                entries=[]
                for p in folder.iterdir():
                    if not p.is_symlink() and p.is_file():
                        st=p.stat()
                        entries.append(Entry(p.name,st.st_size,p,str(store.relative_to(volume)),st.st_mtime_ns))
                yield entries

def copy_file(entry,out):
    out.write(read(entry.ref))

def progress(**fields):
    with database(DATA) as db:
        state=get(db,'live',{})
        state.update(fields,progress=time.time())
        put(db,'live',state)

def ingest(groups,fetch,identity='',force=False):
    entries=[e for group in groups for e in group if e.name.lower().endswith('.fit')]
    added=failed=skipped=0
    issues=[]
    last=0
    with database(DATA) as db:
        for index,e in enumerate(sorted(entries,key=lambda x:x.name,reverse=True)):
            if time.monotonic()-last>1 or index==0:
                progress(code='importing',count=index,total=len(entries),added=added)
                last=time.monotonic()
            source=e.store+'/'+e.name
            signature=f'{e.size}:{e.modified}'
            if identity and e.modified and not force:
                previous=db.execute('SELECT digest FROM transfers WHERE device=? AND source=? AND signature=?',
                                    (identity,source,signature)).fetchone()
                if previous:
                    dest=INBOX/(previous[0]+'.fit')
                    if not dest.is_symlink() and dest.is_file() and dest.stat().st_size==e.size:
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
                    validate(data)
                    key=digest(data)
                    dest=INBOX/(key+'.fit')
                    try:
                        os.link(out.name,dest)
                        added+=1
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
        result=dict(added=added,failed=failed,skipped=skipped,issues=issues,
                    total=len(entries),count=len(entries),finished=int(time.time()))
        put(db,'last',result)
    progress(code='done',**result)
    return added,failed

def worker(identity,force):
    resource.setrlimit(resource.RLIMIT_FSIZE,(LIMIT,LIMIT))
    found=list(devices())
    if len(found)!=1 or found[0]['id']!=identity:
        raise RuntimeError('ambiguous')
    d=found[0]
    bus,addr=d['bus'],d['addr']
    meta={'model':d['model']}
    groups=list(mounted(bus,addr,d['serial'] if d['stable'] else '',meta))
    def run(groups,fetch,backend):
        progress(backend=backend,**meta)
        if not groups:
            raise RuntimeError('folder')
        ingest(groups,fetch,identity if d['stable'] else '',force)
    if groups:
        run(groups,copy_file,'GVfs')
    else:
        with connect(bus,addr,meta) as (groups,fetch):
            run(list(groups),fetch,'libmtp')

def supervise(device,force):
    progress(code='reading',count=0,total=0)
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

def watch():
    with (DATA/'mtp.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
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
            with database(DATA) as db:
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
            if manual or (trusted and not completed and time.time()>=retry):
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
            progress(code=str(e) if str(e) in ('storage','ambiguous','folder') else 'error')
            print(type(e).__name__,flush=True)
            sys.exit(1)
    else:
        watch()
