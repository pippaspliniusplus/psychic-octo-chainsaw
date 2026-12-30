# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only libmtp.so.9 interface, LP64 Linux."""
import ctypes as c
from contextlib import contextmanager
from collections import namedtuple
P, U, B, H, S, L = c.c_void_p, c.c_uint32, c.c_uint8, c.c_uint16, c.c_char_p, c.c_uint64
class Raw(c.Structure):
    _fields_ = [('vendor',S),('vid',H),('product',S),('pid',H),('flags',U),('bus',U),('addr',B)]
class Storage(c.Structure):
    pass
SP=c.POINTER(Storage)
Storage._fields_=[('id',U),('kind',H),('fs',H),('access',H),('capacity',L),('free',L),('objects',L),('description',S),('volume',S),('next',SP),('prev',SP)]
class Device(c.Structure):
    _fields_=[('bits',B),('params',P),('usb',P),('storage',SP)]
class File(c.Structure):
    pass
FP=c.POINTER(File)
File._fields_=[('id',U),('parent',U),('store',U),('name',S),('size',L),('time',c.c_long),('kind',U),('next',FP)]
Entry=namedtuple('Entry','name size ref store modified',defaults=('',0))

def mtp_groups(children,sid,parent,recover=False):
    """Bounded traversal under the identified Garmin MTP folder."""
    from fitpaths import FOLDERS,HISTORY,MAX_DIRS,MAX_DEPTH,MAX_ENTRIES
    allowed={name.casefold() for name in FOLDERS}
    visited={parent,0xffffffff}
    examined=0
    def walk(node,store,depth,only_known=False):
        nonlocal examined
        if depth>MAX_DEPTH or len(visited)>MAX_DIRS:raise RuntimeError('scan-limit')
        contents=children(sid,node)
        examined+=len(contents)
        if examined>MAX_ENTRIES:raise RuntimeError('scan-limit')
        yield [Entry(name,size,ident,store,mtime) for name,ident,size,kind,mtime in contents if kind!=0]
        for name,ident,_,kind,_ in contents:
            if kind!=0 or (not recover and (store.rsplit('/',1)[-1].casefold() not in HISTORY or name.casefold() not in HISTORY)):continue
            if ident in visited:raise RuntimeError('ambiguous')
            visited.add(ident)
            yield from walk(ident,store+'/'+name,depth+1)
    if recover:
        yield from walk(parent,str(sid)+'/Garmin',0)
    else:
        for folder,i,_,kind,_ in children(sid,parent):
            if kind==0 and folder.casefold() in allowed:
                if i in visited:raise RuntimeError('ambiguous')
                visited.add(i)
                yield from walk(i,str(sid)+'/'+folder,1)


@contextmanager
def connect(bus,addr,metadata=None,recover=False):
    if c.sizeof(P)!=8:
        raise RuntimeError("direct-64bit")
    try:
        lib=c.CDLL("libmtp.so.9")
    except OSError as exc:
        raise RuntimeError("missing-mtp") from exc
    def bind(name,result,*args):
        f=getattr(lib,'LIBMTP_'+name)
        f.argtypes=args
        f.restype=result
        return f
    bind('Init',None)()
    raw=c.POINTER(Raw)()
    n=c.c_int()
    detect=bind('Detect_Raw_Devices',c.c_int,c.POINTER(type(raw)),c.POINTER(c.c_int))
    if detect(c.byref(raw),c.byref(n)):
        raise RuntimeError("mtp-no-device")
    dev=None
    try:
        for i in range(n.value):
            r=raw[i]
            if (r.vid,r.bus,r.addr)==(0x091e,bus,addr):
                dev=bind('Open_Raw_Device_Uncached',c.POINTER(Device),type(raw))(c.byref(r))
                break
        if not dev:
            raise RuntimeError("mtp-open-failed")
        if bind('Get_Storage',c.c_int,P,c.c_int)(dev,0)<0:
            raise RuntimeError("mtp-storage-failed")
        listing=bind('Get_Files_And_Folders',FP,P,U,U)
        destroy=bind('destroy_file_t',None,FP)
        download=bind('Get_File_To_File_Descriptor',c.c_int,P,U,c.c_int,P,P)
        def children(store,parent):
            ptr=listing(dev,store,parent)
            entries=[]
            while ptr:
                f=ptr.contents
                entries.append(((f.name or b'').decode(errors='replace'),f.id,f.size,f.kind,f.time))
                nxt=c.cast(c.cast(f.next,P).value,FP)
                f.next=FP()
                destroy(ptr)
                ptr=nxt
            return entries
        if metadata is not None:
            for field,func in [('model','Get_Modelname'),('firmware','Get_Deviceversion')]:
                if hasattr(lib,'LIBMTP_'+func):
                    value=bind(func,P,P)(dev)
                    if value:
                        metadata[field]=c.string_at(value).decode(errors='replace')[:100]
                        c.CDLL(None).free(P(value))
            if dev.contents.storage:
                metadata['space']=round(dev.contents.storage.contents.free/2**30,2)
        def files():
            storage=dev.contents.storage
            ids=[]
            while storage:
                ids.append(storage.contents.id)
                storage=storage.contents.next
            for sid in ids:
                parent=next((i for name,i,_,kind,_ in children(sid,0xffffffff)
                             if kind==0 and name.lower()=='garmin'),None)
                if parent is None:
                    continue
                yield from mtp_groups(children,sid,parent,recover)
        def fetch(entry,out):
            if download(dev,entry.ref,out.fileno(),None,None):
                raise OSError("MTP transfer failed")
        yield files(),fetch
    finally:
        if dev:
            bind('Release_Device',None,P)(dev)
        c.CDLL(None).free(c.cast(raw,P))
