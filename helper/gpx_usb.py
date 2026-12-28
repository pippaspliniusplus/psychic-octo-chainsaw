# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit GPX copies on verified Garmin USB mass storage. No deletes or edits."""
import ctypes
import errno
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid
import mass
import gpx
import xmldevice
from oecommon import read,digest

DOWNLOADS=Path.home()/'Downloads'
MODEL=re.compile(r'gpsmap\s*66i\b',re.I)

def folders(downloads=DOWNLOADS):
    base=Path(downloads)
    outgoing=base/'openExpress-UT'/'GPX'/'ToDevice'
    incoming=outgoing.with_name('FromDevice')
    for p in (base,base/'openExpress-UT',outgoing.parent,outgoing,incoming):
        if p.is_symlink():raise ValueError('folder')
        p.mkdir(mode=0o700,exist_ok=True)
        if not p.is_dir() or p.is_symlink():raise ValueError('folder')
    return outgoing,incoming

def staged(downloads=DOWNLOADS):
    outgoing,_=folders(downloads)
    results=[]
    for p in sorted(outgoing.iterdir(),key=lambda p:p.name.casefold()):
        if p.suffix.lower()!='.gpx' or p.is_symlink():continue
        st=p.stat()
        if stat.S_ISREG(st.st_mode) and 0<st.st_size<=gpx.LIMIT:
            results.append(dict(name=p.name,size=st.st_size,token=gpx.token(p.name,st)))
        if len(results)>=200:break
    return results

def selected(token,downloads):
    outgoing,_=folders(downloads)
    for f in staged(downloads):
        if f['token']==token:
            path=outgoing/f['name']
            raw=read(path,gpx.LIMIT)
            if path.is_symlink() or gpx.token(path.name,path.stat())!=token:
                raise ValueError('changed')
            return path.name,raw,gpx.inspect(raw)
    raise ValueError('changed')

def safe_name(name):
    stem=re.sub(r'[^A-Za-z0-9_. -]+','_',Path(name).stem).strip(' .')[:100] or 'route'
    if stem.upper().split('.')[0] in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
        stem='gpx-'+stem
    return stem+'.gpx'

def same_volume(path,root):
    return not path.is_symlink() and path.resolve().is_relative_to(root.resolve()) and path.stat().st_dev==root.stat().st_dev

def locate(m):
    """Only existing Garmin/GPX folders on the matched volume; no arbitrary paths."""
    garmin=mass.child(m.root,'Garmin')
    if not garmin or not same_volume(garmin,m.root):return None
    folder=mass.child(garmin,'GPX')
    if not folder or not same_volume(folder,m.root):return None
    model=''
    try:
        xml=next(p for p in garmin.iterdir() if p.name.casefold()=='garmindevice.xml')
        if same_volume(xml,m.root):
            raw=read(xml,1024**2)
            if b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper() and b'\x00' not in raw:
                model=xmldevice.parse(raw).description or ''
    except Exception:pass
    return m,folder,model

def targets(usb,expected,write=False):
    found=mass.volumes(usb)
    if not found or any(v.usb_address!=expected for v in found):
        raise ValueError('disconnected')
    mounted=mass.mounts(found) if write else mass.ensure_mounted(usb)
    # Do not silently mount writable. User must explicitly mount using OS/script.
    if not mounted:raise ValueError('read-only' if write else 'folder')
    by_volume={}
    for m in mounted:
        target=locate(m)
        if target and (m.volume.mm not in by_volume or (by_volume[m.volume.mm][0].readonly and not m.readonly)):
            by_volume[m.volume.mm]=target
    result=list(by_volume.values())
    if not result:raise ValueError('folder')
    return result

def verify(usb,expected,m,folder,write=False):
    found=mass.volumes(usb)
    if not found or any(v.usb_address!=expected for v in found) or m.volume not in found:
        raise ValueError('disconnected')
    current=next((x for x in mass.mounts(found) if x.volume==m.volume and x.root==m.root),None)
    if current is None or not same_volume(folder,m.root):raise ValueError('disconnected')
    if write and current.readonly:raise ValueError('read-only')

def candidates(folder,root):
    n=0
    for base,dirs,files in os.walk(folder,followlinks=False):
        base=Path(base)
        dirs[:]=sorted(d for d in dirs if same_volume(base/d,root) and len((base/d).relative_to(folder).parts)<=8)
        for name in sorted(files):
            p=base/name
            if p.suffix.lower()=='.gpx' and same_volume(p,root) and p.is_file():
                n+=1
                if n>gpx.MAX_FILES:raise ValueError('limit')
                yield p

def local_copy(folder,name,raw):
    name=safe_name(name)
    stem=Path(name).stem
    with tempfile.NamedTemporaryFile(dir=folder,prefix='.gpx-',suffix='.tmp') as tmp:
        tmp.write(raw);tmp.flush();os.fsync(tmp.fileno())
        for i in range(1000):
            p=folder/(name if i==0 else f'{stem}-{i}.gpx')
            try:os.link(tmp.name,p)
            except FileExistsError:
                try:
                    if digest(read(p,gpx.LIMIT))==digest(raw):return False,p.name
                except (OSError,ValueError):pass
                continue
            return True,p.name
    raise ValueError('collision')

def atomic_device_copy(folder,name,raw,check):
    """FAT cannot hard-link. Use Linux renameat2 NOREPLACE, or fail closed."""
    fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    temp='.openexpress-'+uuid.uuid4().hex+'.tmp'
    created=False
    try:
        check()
        if os.fstat(fd).st_dev!=folder.stat().st_dev or os.fstat(fd).st_ino!=folder.stat().st_ino:
            raise ValueError('disconnected')
        name=safe_name(name)
        stem=Path(name).stem
        # Case-insensitive collisions even when running on a case-sensitive mock FS.
        existing={p.casefold():p for p in os.listdir(fd)}
        for i in range(1000):
            dest=name if i==0 else f'{stem}-{i}.gpx'
            if dest.casefold() not in existing:break
            old=folder/existing[dest.casefold()]
            try:
                if digest(read(old,gpx.LIMIT))==digest(raw):return False,old.name
            except (OSError,ValueError):pass
        else:raise ValueError('collision')
        rename=getattr(ctypes.CDLL(None,use_errno=True),'renameat2',None)
        if rename is None:raise ValueError('atomic-unsupported')
        rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
        rename.restype=ctypes.c_int
        file_fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        created=True
        with os.fdopen(file_fd,'wb') as out:
            out.write(raw);out.flush();os.fsync(out.fileno())
        check()
        if rename(fd,os.fsencode(temp),fd,os.fsencode(dest),1)!=0:
            err=ctypes.get_errno()
            if err in (errno.ENOSYS,errno.EINVAL,errno.EOPNOTSUPP):raise ValueError('atomic-unsupported')
            if err==errno.EEXIST:raise ValueError('collision')
            raise OSError(err,os.strerror(err))
        created=False
        os.fsync(fd)
        check()
        return True,dest
    finally:
        if created:
            try:os.unlink(temp,dir_fd=fd)
            except OSError:pass
        os.close(fd)

def transfer(job,usb,downloads=DOWNLOADS,progress=lambda **kw:None):
    expected=(job['bus'],job['addr'])
    write=job['action']=='push'
    found=targets(usb,expected,write)
    if write:
        # Prefer the internal volume identifying itself as the 66i. If XML is
        # unavailable, USB model plus exactly one GPX volume is sufficient.
        exact=[x for x in found if MODEL.search(x[2])]
        if len(exact)==1:target=exact[0]
        elif not exact and len(found)==1 and not found[0][2] and MODEL.search(mass.attr(usb,'product')):
            target=found[0]
        else:raise ValueError('model' if not exact and len(found)==1 else 'ambiguous')
        m,folder,model=target
        def check():verify(usb,expected,m,folder,True)
        check()
        name,raw,counts=selected(job['file_token'],downloads)
        copied,dest=atomic_device_copy(folder,name,raw,check)
        return dict(added=int(copied),skipped=int(not copied),failed=0,file=dest,model=model or 'GPSMAP 66i',**counts)
    _,incoming=folders(downloads)
    added=failed=skipped=0
    counts=dict(tracks=0,routes=0,waypoints=0)
    model=next((x[2] for x in found if MODEL.search(x[2])),'')
    for m,folder,_ in found:
        for path in candidates(folder,m.root):
            verify(usb,expected,m,folder)
            try:
                raw=read(path,gpx.LIMIT)
                summary=gpx.inspect(raw)
                copied,_=local_copy(incoming,path.name,raw)
                added+=int(copied);skipped+=int(not copied)
                if copied:
                    for k,v in summary.items():counts[k]+=v
            except (ValueError,OSError):failed+=1
            progress(added=added,skipped=skipped,failed=failed)
    return dict(added=added,skipped=skipped,failed=failed,model=model,**counts)
