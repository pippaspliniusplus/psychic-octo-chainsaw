# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental read-only Garmin legacy GFDI, based on public protocol descriptions.

No Garmin account, file-write, delete, archive or sync-complete commands.
See BLE.md for references and the supported subset.
"""
import struct
import re
from collections import Counter
import time

MAX_FRAME=65535
MAX_DIRECTORY=16*65535
DOWNLOAD, DATA, RESPONSE, DEVICE_INFO = 5002, 5004, 5000, 5024

class ProtocolError(RuntimeError):
    pass

class FileRejected(ProtocolError):
    """A complete explicit nonzero DOWNLOAD reply, before data is sent."""


def crc16(data, seed=0):
    for byte in data:
        seed ^= byte
        for _ in range(8):
            seed=(seed >> 1)^ (0xa001 if seed & 1 else 0)
    return seed

def cobs_encode(data):
    out=bytearray(b'\0')
    start=0
    code=1
    for byte in data:
        if byte:
            out.append(byte)
            code+=1
        if not byte or code==255:
            out[start]=code
            start=len(out)
            out.append(0)
            code=1
    out[start]=code
    return bytes(out)

def cobs_decode(data):
    out=bytearray()
    pos=0
    while pos<len(data):
        code=data[pos]
        pos+=1
        if not code or pos+code-1>len(data):
            raise ProtocolError('bad-frame')
        out.extend(data[pos:pos+code-1])
        pos+=code-1
        if code!=255 and pos<len(data):
            out.append(0)
    return bytes(out)

def frame(kind, payload=b'', compact=None):
    if compact is None:
        tag=kind
    else:
        if not 5000<=kind<=5255:
            raise ProtocolError('bad-frame')
        tag=kind-5000 | (compact<<8)
    raw=struct.pack('<HH',6+len(payload),tag)+payload
    raw+=struct.pack('<H',crc16(raw))
    return b'\0'+cobs_encode(raw)+b'\0'

class Decoder:
    def __init__(self):
        self.buffer=bytearray()
    def feed(self,data):
        for byte in data:
            if byte:
                self.buffer.append(byte)
                if len(self.buffer)>MAX_FRAME+260:
                    raise ProtocolError('bad-frame')
            elif self.buffer:
                message=cobs_decode(self.buffer)
                self.buffer.clear()
                if len(message)<6 or len(message)!=int.from_bytes(message[:2],'little') or crc16(message):
                    raise ProtocolError('bad-frame')
                tag=int.from_bytes(message[2:4],'little')
                compact=tag>>8 if tag & 0x8000 else None
                kind=5000+(tag&255) if compact is not None else tag
                yield kind, message[4:-2], compact

def directory(raw,subtypes=(4,14,15,28,32,44,49,68,70)):
    if len(raw)%16 or len(raw)>MAX_DIRECTORY:
        raise ProtocolError('bad-directory')
    entries=[]
    seen=set()
    for index,datatype,subtype,number,typeflags,flags,size,stamp in struct.iter_unpack('<HBBHBBII',raw):
        if index in (0,0xfffd) or datatype!=128 or subtype not in subtypes:
            continue
        if index in seen:
            raise ProtocolError('bad-directory')
        seen.add(index)
        entries.append((index,number,size,stamp))
    return sorted(entries,key=lambda e:(e[3],e[0]),reverse=True)

WATCH_WELLNESS_TYPES=frozenset((15,28,32,44,49,68))
WATCH_FIT_TYPES=WATCH_WELLNESS_TYPES | {4,14,70}

def watch_catalog(raw):
    """FIT-only catalog, including unknown subtypes for diagnostics.

    Unlike a positional header assumption, ignore reserved indexes and only
    accept actual FIT entries. A duplicate supported index is ambiguous.
    """
    if len(raw)%16 or len(raw)>MAX_DIRECTORY:
        raise ProtocolError('bad-directory')
    entries=[]
    seen=set()
    counts=Counter()
    for index,datatype,subtype,number,typeflags,flags,size,stamp in struct.iter_unpack('<HBBHBBII',raw):
        if index in (0,0xfffd) or datatype!=128:
            continue
        counts[subtype]+=1
        if subtype not in WATCH_FIT_TYPES:continue
        if index in seen:raise ProtocolError('bad-directory')
        seen.add(index)
        entries.append((subtype,flags,(index,number,size,stamp)))
    # Health Snapshot and daily/nightly files first. A problematic unrelated
    # workout cannot prevent the already available health data from importing.
    entries.sort(key=lambda e:(2 if e[0]==70 else 1 if e[0] in WATCH_WELLNESS_TYPES else 0,e[2][3],e[2][0]),reverse=True)
    return entries,counts

def catalog_summary(raw):
    """Report only aggregated type/subtype counts from the legacy directory."""
    if len(raw)>MAX_DIRECTORY or len(raw)%16:
        raise ProtocolError('bad-directory')
    counts=Counter()
    readable=Counter()
    seen=set()
    # The legacy format has a 16-byte directory header.
    for index,datatype,subtype,number,typeflags,flags,size,stamp in struct.iter_unpack('<HBBHBBII',raw[16:]):
        if index in (0,0xfffd):continue
        if index in seen:raise ProtocolError('bad-directory')
        seen.add(index)
        pair=(datatype,subtype)
        counts[pair]+=1
        if flags&0x80 and not flags&0x04:
            readable[pair]+=1
    # Bound persisted/UI metadata rather than exposing the original directory.
    rows=[dict(type=t,subtype=u,count=n,readable=readable[(t,u)])
          for (t,u),n in sorted(counts.items())[:64]]
    return dict(catalog_entries=len(seen),catalog_types=rows,catalog_type_count=len(counts))

# Documented host-initiated Garmin initialization messages. See BLE.md.
SYSTEM_EVENT, DIRECTORY_FILTER, SYNCHRONIZATION = 5030, 5007, 5037
GDI_REQUEST, GDI_RESPONSE = 5043, 5044
GARMIN_EPOCH=631065600

def phone_time_reply(payload,now=None):
    """Reply only to a valid clock request, using the phone's current timezone."""
    if len(payload)!=4:raise ProtocolError('bad-frame')
    now=int(time.time() if now is None else now)
    stamp=now-GARMIN_EPOCH
    if not 0<=stamp<=0xffffffff:raise ProtocolError('bad-time')
    local=time.localtime(now)
    offset=local.tm_gmtoff
    # Discover actual forthcoming daylight-saving state transitions, not
    # the current DST preference or a hard-coded European timezone.
    start=end=0
    before=now
    previous=local.tm_isdst
    for after in range(now+86400,now+401*86400,86400):
        state=time.localtime(after).tm_isdst
        if state!=previous:
            lo,hi=before,after
            while hi-lo>1:
                mid=(lo+hi)//2
                if time.localtime(mid).tm_isdst==previous:lo=mid
                else:hi=mid
            if state==1 and not start:start=hi-GARMIN_EPOCH
            elif state==0 and not end:end=hi-GARMIN_EPOCH
            if start and end:break
        before=after
        previous=state
    if not (0<=start<=0xffffffff and 0<=end<=0xffffffff):
        raise ProtocolError('bad-time')
    return payload+struct.pack('<IiII',stamp,offset,start,end)

def protobuf_fields(raw):
    """Small, bounded protobuf reader for the documented Core SyncResponse."""
    def varint(pos):
        n=0
        for shift in range(0,70,7):
            if pos>=len(raw):raise ProtocolError('bad-frame')
            b=raw[pos];pos+=1
            n|=(b&127)<<shift
            if b<128:return n,pos
        raise ProtocolError('bad-frame')
    pos=0
    while pos<len(raw):
        tag,pos=varint(pos)
        number,wire=tag>>3,tag&7
        if not number:raise ProtocolError('bad-frame')
        if wire==0:value,pos=varint(pos)
        elif wire in (1,2,5):
            if wire==2:size,pos=varint(pos)
            else:size=8 if wire==1 else 4
            if size>len(raw)-pos:raise ProtocolError('bad-frame')
            value=raw[pos:pos+size];pos+=size
        else:raise ProtocolError('bad-frame')
        yield number,wire,value

def gdi_sync_status(raw):
    core=[v for n,w,v in protobuf_fields(raw) if n==13 and w==2]
    if len(core)!=1:return None
    response=[v for n,w,v in protobuf_fields(core[0]) if n==2 and w==2]
    if len(response)!=1:return None
    statuses=[v for n,w,v in protobuf_fields(response[0]) if n==1 and w==0]
    return statuses[0] if len(statuses)==1 and statuses[0] in (0,1,2) else None

class Session:
    def __init__(self,transport,client_id,trace=lambda **kw:None,active_sync=False):
        self.transport=transport
        self.trace=trace
        self.file_types=None
        self.active_sync=active_sync
        self.sync_signaled=False
        self.response_statuses={}
        self.gdi_id=None
        self.gdi_data=bytearray()
        self.gdi_total=None
        self.gdi_status=None
        self.received_ids=set()
        self.unsupported_ids=set()
        self.client_id=client_id
        self.decoder=Decoder()
        self.pending=[]
        self.device_info=False
        self.configuration=False
    def send(self,kind,payload=b'',compact=None):
        self.transport.send(frame(kind,payload,compact))
    def ack(self,kind,compact,payload=b'',status=0):
        self.send(RESPONSE,struct.pack('<HB',kind,status)+payload,compact)
    def next(self,deadline):
        while not self.pending:
            self.pending.extend(self.decoder.feed(self.transport.recv(deadline)))
        kind,payload,compact=self.pending.pop(0)
        details=dict(last_message=kind,last_message_size=len(payload))
        if kind not in self.received_ids and len(self.received_ids)<64:
            self.received_ids.add(kind)
            details['received_message_ids']=sorted(self.received_ids)
        if kind==RESPONSE and len(payload)>=3:
            details.update(response_to=int.from_bytes(payload[:2],'little'),response_status=payload[2])
        self.trace(**details)
        return kind,payload,compact
    def unsupported(self,kind,compact):
        if kind not in self.unsupported_ids and len(self.unsupported_ids)<64:
            self.unsupported_ids.add(kind)
            self.trace(unsupported_message_ids=sorted(self.unsupported_ids))
        self.ack(kind,compact,status=2)
    def unsolicited(self,kind,payload,compact):
        if kind==DEVICE_INFO:
            # Identify the independent host, not Garmin Connect.
            # Only advertise bounded packet size; use a per-installation id.
            strings=[b'openExpress UT',b'openExpress',b'Ubuntu Touch']
            if len(payload)<12:
                raise ProtocolError('bad-frame')
            version=min(150,int.from_bytes(payload[:2],'little'))
            if self.active_sync:
                # The documented phone response uses reserved all-ones fields,
                # not the device/unit ID or a guessed packet-size value.
                version=150 if version>=150 else 113 if version>=113 else version
                identity=struct.pack('<HHIHH',version,0xffff,0xffffffff,27,0xffff)
            else:
                identity=struct.pack('<HHIHH',version,0xffff,self.client_id & 0xffffffff,400,4096)
            identity+=b''.join(bytes([len(s)])+s for s in strings)+b'\x01'
            self.ack(kind,compact,identity)
            self.device_info=True
            self.trace(stage="device-info",device_info=True,protocol_version=int.from_bytes(payload[:2],"little"))
        elif kind==5050:
            if not payload or len(payload)<1+payload[0]:
                raise ProtocolError('bad-frame')
            self.ack(kind,compact)
            caps=payload[1:1+payload[0]]
            modern=bool(len(caps)>11 and caps[11]&4)
            self.trace(stage="configuration",configuration=True,modern_protocol=modern)
            if modern:
                raise ProtocolError('unsupported-protocol') # modern FileAccess/Sync2
            if not self.configuration:
                self.send(5050,b'\x01\x29') # FIT link, sync, host-initiated sync
                self.configuration=True
        elif self.active_sync and kind==SYNCHRONIZATION:
            # Expected device-initiated synchronization event. ACK receipt;
            # never claim a sync completed or archive remote files.
            self.ack(kind,compact)
            self.sync_signaled=True
            self.trace(sync_request_received=True)
        elif self.active_sync and kind==5052:
            try:reply=phone_time_reply(payload)
            except ProtocolError:
                self.unsupported(kind,compact)
            else:
                self.ack(kind,compact,reply)
                self.trace(time_request_answered=True)
        elif self.active_sync and kind==GDI_RESPONSE and self.gdi_id is not None:
            self.gdi_response(payload,compact)
        elif kind in (5014,5036,5042,5043,5044,5052):
            # Unsupported optional phone services (weather, notifications, time, protobuf).
            self.unsupported(kind,compact)
        elif kind==RESPONSE:
            if len(payload)>=3:
                ref=int.from_bytes(payload[:2],'little')
                if ref in (SYSTEM_EVENT,DIRECTORY_FILTER,GDI_REQUEST):
                    self.response_statuses[ref]=payload[2]
                    if self.active_sync:
                        key={SYSTEM_EVENT:'sync_ready_status',DIRECTORY_FILTER:'directory_filter_status',GDI_REQUEST:'gdi_request_status'}[ref]
                        self.trace(**{key:payload[2]})
            # Report only the bounded file-type descriptors, not actual filenames,
            # file contents or raw payloads.
            if len(payload)>=3 and int.from_bytes(payload[:2],'little')==5031:
                status=payload[2]
                self.file_types=dict(file_types_status=status)
                if status==0 and len(payload)>=4:
                    self.file_types['file_types_count']=payload[3]
                    # Public legacy format: count, then type/subtype/name-length/name.
                    # Classify explicit GPX labels; restrict display labels to safe
                    # protocol metadata, excluding markup and identifiers of arbitrary length.
                    pos=4
                    found=[]
                    entries=[]
                    count=payload[3]
                    for _ in range(count):
                        if pos+3>len(payload):break
                        typ,sub,sz=payload[pos:pos+3]
                        pos+=3
                        if pos+sz>len(payload):break
                        label=payload[pos:pos+sz].strip(b'\0 ')
                        pos+=sz
                        safe=label.decode('ascii') if re.fullmatch(rb'[A-Za-z0-9 _./()+:-]{1,48}',label) else ''
                        if len(entries)<64:
                            entries.append(dict(type=typ,subtype=sub,label=safe))
                        label=label.lower()
                        if label in (b'gpx',b'.gpx',b'gps exchange format',b'application/gpx+xml'):
                            found.append(f'{typ}/{sub}')
                    else:
                        if pos==len(payload):
                            self.file_types['gpx_types']=sorted(set(found))
                            self.file_types['file_type_entries']=entries
                            self.file_types['file_types_decoded']=True
                self.trace(stage='file-types-response',**self.file_types)
        elif 5100<=kind<=5199:
            self.trace(stage='application-authentication',authentication_message=kind)
            self.unsupported(kind,compact)
            raise ProtocolError('authentication')
        else:
            self.unsupported(kind,compact)
    def gdi_response(self,payload,compact):
        # Only service the response to the single Core.SyncRequest issued by
        # this client. No raw protobuf payloads or account data are retained.
        if len(payload)<14:
            self.unsupported(GDI_RESPONSE,compact)
            return
        ident,offset,total,length=struct.unpack_from('<HIII',payload)
        if ident!=self.gdi_id:
            self.unsupported(GDI_RESPONSE,compact)
            return
        chunk=payload[14:]
        if not 0<total<=4096 or length!=len(chunk) or not length or offset!=len(self.gdi_data) or offset+length>total or (self.gdi_total is not None and total!=self.gdi_total):
            self.ack(GDI_RESPONSE,compact,struct.pack('<HIBB',ident,offset,1,102))
            raise ProtocolError('bad-frame')
        self.gdi_total=total
        self.gdi_data.extend(chunk)
        self.ack(GDI_RESPONSE,compact,struct.pack('<HIBB',ident,offset,0,0))
        if len(self.gdi_data)==total:
            status=gdi_sync_status(bytes(self.gdi_data))
            self.gdi_status=-1 if status is None else status
            self.trace(gdi_sync_status=self.gdi_status)
            self.gdi_id=None
            self.gdi_data.clear()
            if status==2:raise ProtocolError('busy-watch')

    def wait_for(self,predicate,seconds):
        deadline=time.monotonic()+seconds
        while not predicate():
            try:msg=self.next(deadline)
            except ProtocolError as exc:
                if str(exc)!='timeout':raise
                getattr(self.transport,'check_link',lambda:None)()
                return False
            self.unsolicited(*msg)
        return True

    def initialize(self,query_types=True):
        self.trace(stage="waiting-for-garmin")
        deadline=time.monotonic()+15
        while not (self.device_info and self.configuration):
            self.unsolicited(*self.next(deadline))
        if query_types:self.query_file_types()
    def query_file_types(self):
        # Query file types (no archive, sync-complete or file modification).
        self.trace(stage='file-types-request')
        self.send(5031)
    def wait_file_types(self):
        deadline=time.monotonic()+12
        while self.file_types is None:
            self.unsolicited(*self.next(deadline))
        return dict(self.file_types)
    def inspect_handshake(self):
        self.initialize()
        return self.wait_file_types()

    def request_directory_filter(self,mode,seconds=4):
        # Documented session-scoped directory selectors only. These never
        # mark files uploaded, archived or erased.
        if mode not in (0,1,3):raise ProtocolError('invalid')
        self.trace(stage='directory-filter-request')
        self.response_statuses.pop(DIRECTORY_FILTER,None)
        self.send(DIRECTORY_FILTER,bytes([mode]))
        self.wait_for(lambda:DIRECTORY_FILTER in self.response_statuses,seconds)
        status=self.response_statuses.get(DIRECTORY_FILTER,-1)
        self.trace(directory_filter_status=status)
        return status

    def request_all_files(self,seconds=4):
        return self.request_directory_filter(0,seconds)

    def active_initialize(self,require_types=True,select_all=True):
        if not self.active_sync:raise ProtocolError('invalid')
        self.initialize(query_types=False)
        self.trace(stage='sync-ready-request',sync_request_received=False)
        self.send(SYSTEM_EVENT,b'\x08\x00')
        # Garmin Connect writes the event value byte. Older implementations
        # use only the event byte; try that ONLY on explicit LENGTH_ERROR.
        self.wait_for(lambda:self.sync_signaled or SYSTEM_EVENT in self.response_statuses,8)
        if self.response_statuses.get(SYSTEM_EVENT)==5 and not self.sync_signaled:
            self.response_statuses.pop(SYSTEM_EVENT,None)
            self.trace(sync_ready_short_retry=True)
            self.send(SYSTEM_EVENT,b'\x08')
            self.wait_for(lambda:self.sync_signaled or SYSTEM_EVENT in self.response_statuses,5)
        self.trace(sync_ready_status=self.response_statuses.get(SYSTEM_EVENT,-1))
        if not self.sync_signaled:
            self.wait_for(lambda:self.sync_signaled,4)
        if not self.sync_signaled:
            # Documented legacy sync startup uses the Core.SyncRequest
            # Smart extension. The empty request is the observed wire form.
            self.gdi_id=1
            body=b'\x6a\x02\x0a\x00'
            self.trace(stage='gdi-sync-request')
            self.send(GDI_REQUEST,struct.pack('<HIII',self.gdi_id,0,len(body),len(body))+body)
            self.wait_for(lambda:self.sync_signaled or self.gdi_status is not None or self.response_statuses.get(GDI_REQUEST,0)!=0,8)
            self.trace(gdi_request_status=self.response_statuses.get(GDI_REQUEST,-1))
            if not self.sync_signaled and self.gdi_status==1:self.wait_for(lambda:self.sync_signaled,4)
        self.trace(sync_request_received=self.sync_signaled)
        if select_all:self.request_all_files(seconds=8)
        self.query_file_types()
        # The watch's directory may be readable even if optional file-type
        # metadata is absent. GPSMAP catalog/handshake diagnostics still
        # demand the metadata by default.
        if require_types:
            return self.wait_file_types()
        self.wait_for(lambda:self.file_types is not None,3)
        return dict(self.file_types or {})
    def observe(self,seconds=60):
        """Keep the legitimate session subscribed, without faking sync/authorization."""
        deadline=time.monotonic()+seconds
        check=getattr(self.transport,'check_link',lambda:None)
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:break
            check()
            self.trace(stage='observing-companion',seconds_remaining=max(1,int(remaining+0.999)))
            # Use bounded receive windows so silence is not confused with
            # connection failure. Check the actual BlueZ link between windows.
            until=min(deadline,time.monotonic()+3)
            try:
                while time.monotonic()<until:
                    msg=self.next(until)
                    self.unsolicited(*msg)
            except ProtocolError as exc:
                if str(exc)!='timeout':raise
                # A valid receive timeout may also be simulated by a fake transport.
                # If it returned early, avoid a busy loop.
                pause=until-time.monotonic()
                if pause>0:time.sleep(min(pause,3))
        check()
        self.trace(stage='observation-complete',seconds_remaining=0)
        return dict(observed_seconds=seconds,seconds_remaining=0)
    def download(self,index,limit,expected=None,recover_directory=False):
        # Legacy file request: whole file, starting at offset 0; no compression.
        request=struct.pack('<HIBHI',index,0,1,0,0)
        if getattr(self.transport,'multilink',False):
            request+=b'\0' # optional uncompressed-transfer flag
        self.send(DOWNLOAD,request)
        deadline=time.monotonic()+25
        while True:
            kind,payload,compact=self.next(deadline)
            if kind==RESPONSE and len(payload)>=3 and int.from_bytes(payload[:2],'little')==DOWNLOAD:
                if payload[2]!=0:
                    if payload[2]==2:raise ProtocolError('unsupported-protocol')
                    if payload[2]==1:raise FileRejected('download-rejected')
                    raise ProtocolError('download-rejected')
                if len(payload)<4:
                    raise ProtocolError('bad-frame')
                download_status=payload[3]
                if download_status:
                    # An ACK can carry an explicit file-level refusal BEFORE
                    # the transfer begins. Only known unavailable-file codes
                    # are recoverable; never ignore CRC/length/protocol errors.
                    if download_status in (1,2,3) and (index!=0 or recover_directory):
                        raise FileRejected({1:'file-not-found',2:'file-not-readable',3:'file-not-ready'}[download_status])
                    raise ProtocolError('download-rejected')
                if len(payload)<8:
                    raise ProtocolError('bad-frame')
                size=int.from_bytes(payload[4:8],'little')
                if size>limit or (expected is not None and size!=expected):
                    raise ProtocolError('bad-size')
                break
            self.unsolicited(kind,payload,compact)
        result=bytearray()
        rolling=0
        deadline=time.monotonic()+25
        while len(result)<size:
            kind,payload,compact=self.next(deadline)
            if kind!=DATA:
                self.unsolicited(kind,payload,compact)
                continue
            if len(payload)<7:
                raise ProtocolError('bad-frame')
            flags,check,offset=struct.unpack_from('<BHI',payload)
            chunk=payload[7:]
            # Transfer status is distinct from generic GFDI ACK. Reject unexpected
            # offsets or CRC and terminate the session rather than accepting a partial file.
            if not chunk or offset!=len(result) or len(result)+len(chunk)>size or crc16(chunk,rolling)!=check:
                self.ack(kind,compact,struct.pack('<BI',2,len(result)))
                raise ProtocolError('bad-transfer')
            result.extend(chunk)
            rolling=check
            self.ack(kind,compact,struct.pack('<BI',0,len(result)))
            deadline=time.monotonic()+25
        return bytes(result)
