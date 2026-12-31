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
WATCH_ACTIVITY_TYPES=frozenset((4,20,33))
WATCH_AUX_TYPES=frozenset((10,29))
WATCH_FIT_TYPES=WATCH_WELLNESS_TYPES | WATCH_ACTIVITY_TYPES | WATCH_AUX_TYPES | {14,70}
# Only the formerly excluded categories actually reported by this watch.
# Their numeric type does not imply they contain activities.
WATCH_INSPECT_TYPES=frozenset((38,41,58,72,74))

def watch_catalog(raw,inspect_extra=False,solar=False):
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
        if subtype not in WATCH_FIT_TYPES and not (inspect_extra and subtype in WATCH_INSPECT_TYPES) and not (solar and subtype==58):continue
        if index in seen:raise ProtocolError('bad-directory')
        seen.add(index)
        entries.append((subtype,flags,(index,number,size,stamp)))
    # Health Snapshot and daily/nightly files first. A problematic unrelated
    # workout cannot prevent the already available health data from importing.
    entries.sort(key=lambda e:(3 if e[0]==70 else 2 if e[0] in WATCH_WELLNESS_TYPES else 1 if e[0] in WATCH_FIT_TYPES else 0,e[0] in (72,74),e[2][3],e[2][0]),reverse=True)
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

# Pinned Gadgetbridge FileType.java (Instinct 2S), numeric classification.
TYPE_NAMES={(128,38):'scorecard',(128,41):'change-log',(255,245):'shutdown-report',
            (255,247):'ulf-log',(255,248):'kpi-log'}
DIAGNOSTIC_LABELS={(255,245):'ErrorShutdownReports',(255,247):'ULFLogs',(255,248):'KPI'}
def safe_descriptor_label(typ,sub,label):
    if typ==128 and label.lower()==f'fit_type_{sub}':return f'FIT_TYPE_{sub}'
    expected=DIAGNOSTIC_LABELS.get((typ,sub))
    if expected and label.lower()==expected.lower():return expected
    return {'gpx':'GPX','.gpx':'GPX','gps exchange format':'GPX','application/gpx+xml':'GPX',
            'fit':'FIT','activity':'Activity','course':'Course','workout':'Workout','monitoring':'Monitoring'}.get(label.lower(),'')

def sync_signal_info(payload):
    """Legacy 5037 type, byte count and flags; malformed payload is not decoded."""
    out=dict(sync_signal_decoded=False)
    if len(payload) not in (6,10) or payload[1]!=len(payload)-2:return out
    mask=int.from_bytes(payload[2:],'little')
    return dict(sync_signal_decoded=True,sync_signal_type=payload[0],sync_signal_size=payload[1],
                sync_signal_bits=[n for n in range(payload[1]*8) if mask & (1<<n)],
                sync_activity_requested=bool(mask & (1<<5)),sync_summary_requested=bool(mask & (1<<21)))

def file_type_descriptors(body):
    """Bounded legacy count/type/subtype/label descriptors; never store raw labels.
    If the layout differs, report shape and parse failure rather than guessing.
    """
    if not body:return dict(file_types_decoded=False,file_types_bytes=0)
    count=body[0]
    result=dict(file_types_count=count,file_types_bytes=len(body),file_types_decoded=False,
                file_type_entries=[],file_types_parsed=0)
    pos=1
    entries=[]
    gpx=[]
    for _ in range(count):
        if pos+3>len(body):break
        typ,sub,sz=body[pos:pos+3]
        pos+=3
        if pos+sz>len(body):break
        label=body[pos:pos+sz].strip(b'\0 ').lower()
        pos+=sz
        # Exact generic names only. A vendor label could contain personal data.
        safe=safe_descriptor_label(typ,sub,label.decode('ascii',errors='replace'))
        if safe=='GPX':gpx.append(f'{typ}/{sub}')
        if len(entries)<64:entries.append(dict(type=typ,subtype=sub,label=safe,label_length=sz))
        result['file_types_parsed']+=1
    result['file_types_remaining']=len(body)-pos
    if result['file_types_parsed']==count and pos==len(body):
        result.update(file_types_decoded=True,file_type_entries=entries,gpx_types=sorted(set(gpx)))
    return result


class Session:
    def __init__(self,transport,client_id,trace=lambda **kw:None,active_sync=False):
        self.transport=transport
        self.trace=trace
        self.file_types=None
        self.active_sync=active_sync
        self.sync_signaled=False
        self.sync_signals=[]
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
        self.activity_notifications=False
        self.announcements=[]
        self.announcement_seen=set()
        self.announcement_counts=Counter()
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
            if modern and not getattr(self,'probe_only',False):
                raise ProtocolError('unsupported-protocol') # modern FileAccess/Sync2
            if not self.configuration:
                self.send(5050,getattr(self,'configuration_payload',b'\x01\x29')) # session capability subset
                self.configuration=True
        elif kind==5009 and self.activity_notifications:
            # FILE_AVAILABLE: watch-originated directory entry, optional byte.
            if len(payload) not in (16,17):
                self.ack(kind,compact,status=5)
                self.announcement_counts['invalid']+=1
                return
            index,typ,sub,number,tf,flags,size,stamp=struct.unpack_from('<HBBHBBII',payload)
            self.ack(kind,compact)
            self.announcement_counts['received']+=1
            if typ!=128 or sub not in WATCH_ACTIVITY_TYPES:
                self.announcement_counts['other']+=1
            elif not 0<index<0xfffd or not 0<size<=16*1024**2 or not flags&0x80 or flags&4:
                self.announcement_counts['invalid']+=1
            elif payload[:16] not in self.announcement_seen and len(self.announcement_seen)<128:
                self.announcement_seen.add(payload[:16])
                self.announcements.append(payload[:16])
                self.announcement_counts['candidates']+=1
            else:
                self.announcement_counts['limited']+=1
        elif self.active_sync and kind==SYNCHRONIZATION:
            # Expected device-initiated synchronization event. ACK receipt;
            # never claim a sync completed or archive remote files.
            self.ack(kind,compact)
            self.sync_signaled=True
            signal=sync_signal_info(payload)
            if len(self.sync_signals)<16:self.sync_signals.append(signal)
            self.trace(sync_request_received=True,**signal)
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
                    self.file_types.update(file_type_descriptors(payload[3:]))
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

    def request_gdi_sync(self,use_this_connection=False):
        # Documented legacy sync startup uses the Core.SyncRequest
        # Smart extension. The empty request is the observed wire form.
        self.gdi_id=1
        self.gdi_data.clear()
        self.gdi_total=None
        self.gdi_status=None
        self.response_statuses.pop(GDI_REQUEST,None)
        body=smart(13,1,pb_uint(1,1)) if use_this_connection else b'\x6a\x02\x0a\x00'
        self.trace(stage='gdi-sync-request')
        self.send(GDI_REQUEST,struct.pack('<HIII',self.gdi_id,0,len(body),len(body))+body)
        self.wait_for(lambda:(self.sync_signaled and not use_this_connection) or self.gdi_status is not None or self.response_statuses.get(GDI_REQUEST,0)!=0,8)
        self.trace(gdi_request_status=self.response_statuses.get(GDI_REQUEST,-1))
        if not self.sync_signaled and self.gdi_status==1:self.wait_for(lambda:self.sync_signaled,4)

    def activity_link_initialize(self):
        """Explicit current-link Core SyncRequest, never originate event 5037."""
        self.activity_notifications=True
        self.initialize(query_types=False)
        self.trace(stage='activity-foreground')
        self.response_statuses.pop(SYSTEM_EVENT,None)
        self.send(SYSTEM_EVENT,b'\x06\x00')
        self.wait_for(lambda:SYSTEM_EVENT in self.response_statuses,4)
        self.trace(foreground_status=self.response_statuses.get(SYSTEM_EVENT,-1))
        self.trace(stage='activity-link-request')
        self.request_gdi_sync(use_this_connection=True)
        self.response_statuses.pop(SYSTEM_EVENT,None)
        self.send(SYSTEM_EVENT,b'\x08\x00')
        self.wait_for(lambda:SYSTEM_EVENT in self.response_statuses,4)
        self.trace(sync_request_received=self.sync_signaled)

    def legacy_history_initialize(self):
        """Alternative phone-initiated Core.SyncRequest BEFORE any system event.
        Select pending then request capabilities in the resulting sync session.
        No sync-complete or archive messages are sent.
        """
        if not self.active_sync:raise ProtocolError('invalid')
        self.initialize(query_types=False)
        self.trace(stage='gdi-first-sync',sync_request_received=False)
        self.request_gdi_sync()
        if not self.sync_signaled:self.wait_for(lambda:self.sync_signaled,4)
        self.trace(sync_request_received=self.sync_signaled)

    def watch_initiated_initialize(self):
        """Wait for a spontaneous sync after ordinary handshake, no host trigger."""
        self.initialize(query_types=False)
        self.trace(stage='watch-sync-wait')
        return self.wait_for(lambda:self.sync_signaled,15)

    def query_view_types(self):
        self.file_types=None
        self.query_file_types()
        self.wait_for(lambda:self.file_types is not None,3)
        return dict(self.file_types or {})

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
            self.request_gdi_sync()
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

# Read-only experimental FileAccess detection. Wire field numbers come from
# the published OpenGarmin GDI protocol notes and GDICore/GDIFileAccess schemas.
def pb_varint(value):
    if not isinstance(value,int) or not 0<=value<2**64:raise ProtocolError('bad-frame')
    out=bytearray()
    while value>=128:
        out.append((value&127)|128)
        value>>=7
    out.append(value)
    return bytes(out)

def pb_uint(number,value):
    return pb_varint(number<<3)+pb_varint(value)

def pb_bytes(number,value):
    return pb_varint((number<<3)|2)+pb_varint(len(value))+value

def pb_one(raw,number,wire,default=None):
    values=[v for n,w,v in protobuf_fields(raw) if n==number and w==wire]
    if len(values)>1:raise ProtocolError('bad-frame')
    return values[0] if values else default

def probe_catalog_summary(raw):
    """Report one bounded page of metadata; discard UUIDs and file names."""
    status=pb_one(raw,1,0,0)
    if status>6:raise ProtocolError('bad-frame')
    next_page=bool(pb_one(raw,3,0,0))
    items=[v for n,w,v in protobuf_fields(raw) if n==4 and w==2]
    if len(items)>128:raise ProtocolError('bad-size')
    descriptors=[]
    names={}
    for item in items:
        dtype=pb_one(item,2,2,b'')
        fmt=pb_one(dtype,1,0,0)
        label=pb_one(dtype,2,2,b'')
        key=pb_one(dtype,3,0)
        subtype=None
        if fmt==0 and re.fullmatch(rb'FIT_TYPE_[0-9]{1,3}',label):
            subtype=int(label[9:])
            if not 0<=subtype<=255:subtype=None
        if fmt==0 and key is not None and label:
            # Even a non-FIT label is remembered as unknown; a conflicting
            # definition must never be treated as a valid activity match.
            if key in names and names[key]!=subtype:raise ProtocolError('bad-frame')
            names[key]=subtype
        descriptors.append((fmt,subtype,key,bool(label)))
    counts=Counter()
    unknown=0
    for fmt,subtype,key,explicit in descriptors:
        if subtype is None and fmt==0 and not explicit:subtype=names.get(key)
        if subtype is None:unknown+=1
        else:counts[subtype]+=1
    return dict(catalog_status=status,catalog_items=len(items),activity_candidates=counts[4],
                unknown_items=unknown,more_pages=next_page,
                catalog_types=[dict(subtype=k,count=n) for k,n in sorted(counts.items())[:32]])

class FileAccessProbe(Session):
    """Explicit, one-page capability/catalog query, NOT a modern file importer.

    No MLR or transport pipe negotiation, download, account login, fake
    authorization, file flags, remote settings changes or data writes.
    """
    probe_only=True
    MAX_RESPONSE=128*1024

    def __init__(self,transport,client_id,trace=lambda **kw:None):
        super().__init__(transport,client_id,trace=trace,active_sync=True)
        self.expected=None
        self.reply=None
        self.probe_id=0
        self.partial={}
        self.modern_config=False

    def unsolicited(self,kind,payload,compact):
        if kind==5050 and payload and len(payload)>=1+payload[0]:
            caps=payload[1:1+payload[0]]
            self.modern_config=bool(len(caps)>11 and caps[11]&4)
        if kind!=GDI_RESPONSE or self.expected is None:
            super().unsolicited(kind,payload,compact)
            return
        if len(payload)<14:raise ProtocolError('bad-frame')
        ident,offset,total,length=struct.unpack_from('<HIII',payload)
        chunk=payload[14:]
        old=self.partial.get(ident)
        if (total>self.MAX_RESPONSE or length!=len(chunk) or offset+length>total or
                (total and not length) or (not old and offset) or
                (old and (old[0]!=total or offset!=len(old[1]))) or
                (not old and len(self.partial)>=4)):
            self.ack(kind,compact,struct.pack('<HIBB',ident,offset,1,102))
            raise ProtocolError('bad-frame')
        if not old:
            old=(total,bytearray())
            self.partial[ident]=old
        old[1].extend(chunk)
        self.ack(kind,compact,struct.pack('<HIBB',ident,offset,0,0))
        if len(old[1])==total:
            raw=bytes(old[1])
            self.partial.pop(ident)
            service=pb_one(raw,self.expected[0],2)
            if service is not None:
                # The device may use its own GDI response ID; only accept
                # the expected Smart service/response type while outstanding.
                body=pb_one(service,self.expected[1],2)
                if body is not None:self.reply=body

    def exchange(self,body,expected,seconds=12):
        self.probe_id+=1
        ident=self.probe_id
        self.expected=expected
        self.reply=None
        self.partial.clear()
        self.response_statuses.pop(GDI_REQUEST,None)
        self.send(GDI_REQUEST,struct.pack('<HIII',ident,0,len(body),len(body))+body)
        self.wait_for(lambda:self.reply is not None or self.response_statuses.get(GDI_REQUEST,0)!=0,seconds)
        result=self.reply
        ack=self.response_statuses.get(GDI_REQUEST)
        self.expected=None
        self.partial.clear()
        return result,ack

    def inspect_file_access(self):
        self.initialize(query_types=False)
        self.trace(stage='fileaccess-capabilities')
        result=dict(modern_config=self.modern_config,capability_response=False,file_access=False)
        # Request the capability extension (16); no GUID or Garmin account.
        request=pb_bytes(13,pb_bytes(8,pb_bytes(16,b'')))
        raw,ack=self.exchange(request,(13,9))
        result['capability_ack']=ack
        if raw is None:
            result['status']='capability-rejected' if ack not in (None,0) else 'capability-no-response'
            return result
        result.update(capability_response=True,feature_version=pb_one(raw,2,0,0),
                      file_access=pb_one(raw,16,2) is not None)
        if not result['file_access']:
            result['status']='fileaccess-not-advertised'
            return result
        self.trace(stage='fileaccess-catalog')
        # One page only; no guessed continuation cursor, no file reads.
        # DataType format GDXML(0), explicit FIT activity subtype 4.
        dtype=pb_uint(1,0)+pb_bytes(2,b'FIT_TYPE_4')
        req=pb_uint(1,0)+pb_uint(2,0)+pb_uint(3,128)+pb_bytes(6,dtype)
        raw,ack=self.exchange(pb_bytes(43,pb_bytes(9,req)),(43,10))
        result['catalog_ack']=ack
        if raw is None:
            result['status']='catalog-rejected' if ack not in (None,0) else 'catalog-no-response'
            return result
        result.update(probe_catalog_summary(raw))
        result['status']='catalog-rejected' if result['catalog_status'] else 'catalog'
        return result

# GDI FileAccess recovery (read-only), independently implemented from the
# public GDIFileAccess.proto and Multi-Link protocol descriptions in BLE.md.
# No remote archive flags, cut-wellness, write or sync-complete commands.
HISTORY_TYPES=frozenset((4,20,33))
HISTORY_PAGE=100
HISTORY_MAX_PAGES=20
HISTORY_MAX_ITEMS=2000
HISTORY_MAX_FILES=128
HISTORY_MAX_BYTES=64*1024**2
HISTORY_FILE_LIMIT=16*1024**2

def smart(service,method,body=b''):
    return pb_bytes(service,pb_bytes(method,body))

def history_page(raw,labels):
    """Decode a bounded page, remembering shared GDXML label definitions.

    UUID and transaction IDs stay in memory; no identifiers enter diagnostics.
    """
    status=pb_one(raw,1,0,0)
    if status:raise FileRejected('catalog-rejected')
    session=pb_one(raw,2,0,0); cursor=pb_one(raw,3,0,0)
    items=[v for n,w,v in protobuf_fields(raw) if n==4 and w==2]
    if len(items)>HISTORY_PAGE or max(session,cursor)>0xffffffff:raise ProtocolError('bad-directory')
    for item in items:
        dtype=pb_one(item,2,2,b'')
        label=pb_one(dtype,2,2,b'')
        key=pb_one(dtype,3,0,0)
        if key and label:
            value=label if pb_one(dtype,1,0,0)==0 else b''
            if key in labels and labels[key]!=value:raise ProtocolError('bad-directory')
            labels[key]=value
    rows=[]
    for item in items:
        dtype=pb_one(item,2,2,b'')
        label=pb_one(dtype,2,2,b'') or labels.get(pb_one(dtype,3,0,0),b'')
        subtype=int(label[9:]) if pb_one(dtype,1,0,0)==0 and re.fullmatch(rb'FIT_TYPE_[0-9]{1,3}',label) else None
        uid=pb_one(item,1,2,b'')
        # UUID has two optional fixed64 halves; normalize so field order and
        # omitted zero halves cannot cause duplicate downloads.
        halves=[pb_one(uid,n,1,b'\0'*8) for n in (1,2)]
        identity=b''.join(halves)
        tx=pb_one(item,5,0,0)
        size=pb_one(item,3,0,0)
        if tx>0xffffffff:raise ProtocolError('bad-directory')
        # Reconstruct only fields necessary for a READ. Do not echo flags.
        ref=pb_bytes(1,b'\x09'+halves[0]+b'\x11'+halves[1])+pb_bytes(2,dtype)+pb_uint(3,size)+pb_uint(5,tx)
        rows.append(dict(uid=identity if any(identity) else None,subtype=subtype,size=size,tx=tx,ref=ref,labelkey=pb_one(dtype,3,0,0),explicit=bool(pb_one(dtype,2,2,b'')),format=pb_one(dtype,1,0,0)))
    return session,cursor,rows

class HistorySession(FileAccessProbe):
    """Separate, explicit modern GDI session; legacy sync stays unchanged."""
    def __init__(self,transport,client_id,trace=lambda **kw:None):
        super().__init__(transport,client_id,trace)
        self.ready_notification=False
        self.incoming={}
        self.transfer_status={}
        self.deadline=time.monotonic()+480

    def unsolicited(self,kind,payload,compact):
        if kind==5050:
            if not payload or len(payload)!=payload[0]+1:raise ProtocolError('bad-frame')
            caps=payload[1:]
            self.modern_config=bool(len(caps)>11 and caps[11]&4)
            self.ack(kind,compact)
            if not self.configuration:
                # Advertise only the existing read-only legacy subset and the
                # FileAccess bit when the peer explicitly advertises it.
                chosen=bytearray(12 if self.modern_config else 1)
                chosen[0]=0x29
                if self.modern_config:chosen[11]=4
                self.send(5050,bytes([len(chosen)])+chosen)
                self.configuration=True
            self.trace(modern_protocol=self.modern_config)
            return
        if kind==5057:
            if len(payload)<2:raise ProtocolError('bad-frame')
            core=pb_one(payload[2:],13,2,b'')
            if pb_one(core,14,2) is not None:
                self.ready_notification=True
                self.trace(connection_ready=True)
            return
        if kind not in (GDI_REQUEST,GDI_RESPONSE):
            return super().unsolicited(kind,payload,compact)
        if len(payload)<14:
            if kind==GDI_REQUEST and len(payload)>=2:
                if int.from_bytes(payload[:2],'little')==self.probe_id and self.expected:
                    raise ProtocolError('download-rejected')
                self.unsupported(kind,compact)
                return
            raise ProtocolError('bad-frame')
        ident,offset,total,length=struct.unpack_from('<HIII',payload)
        chunk=payload[14:]
        key=(kind,ident)
        old=self.incoming.get(key)
        if (total>self.MAX_RESPONSE or length!=len(chunk) or offset+length>total or
            (total and not length) or (old is None and (offset or len(self.incoming)>=8)) or
            (old is not None and (old[0]!=total or offset!=len(old[1])))):
            self.ack(kind,compact,struct.pack('<HIBB',ident,offset,1,102))
            raise ProtocolError('bad-frame')
        if old is None:
            old=(total,bytearray())
            self.incoming[key]=old
        old[1].extend(chunk)
        self.ack(kind,compact,struct.pack('<HIBB',ident,offset,0,0))
        if len(old[1])!=total:return
        raw=bytes(old[1]);del self.incoming[key]
        if self.handle_gdi(kind,ident,raw):return
        if self.expected:
            service=pb_one(raw,self.expected[0],2)
            if service is not None:
                body=pb_one(service,self.expected[1],2)
                if body is not None:
                    self.reply=body
                    return
        core=pb_one(raw,13,2,b'')
        if pb_one(core,14,2) is not None:
            self.ready_notification=True
            self.trace(connection_ready=True)
            return
        file=pb_one(raw,43,2,b'')
        status=pb_one(file,20,2)
        if status is not None:
            handle=pb_one(status,2,0)
            failed=pb_one(status,3,0) is not None or bool(pb_one(status,6,0,0))
            if handle is not None:
                if len(self.transfer_status)>=128:self.transfer_status.clear()
                self.transfer_status[handle]=failed
            if kind==GDI_REQUEST:
                body=smart(43,21)
                self.send(GDI_RESPONSE,struct.pack('<HIII',ident,0,len(body),len(body))+body)
        # No invented user/account, settings, location or notification replies.

    def handle_gdi(self,kind,ident,raw):
        return False

    def exchange(self,body,expected,seconds=12):
        if time.monotonic()>=self.deadline:raise ProtocolError('timeout')
        return super().exchange(body,expected,min(seconds,max(.1,self.deadline-time.monotonic())))

    def enable(self):
        self.initialize(query_types=False)
        # Distinguish phone-initiated request IDs from common watch IDs.
        self.probe_id=0x07ff
        self.trace(stage='fileaccess-capabilities')
        raw,ack=self.exchange(smart(13,8,pb_uint(2,1)+pb_bytes(16,b'')),(13,9))
        if raw is None:return 'capability-rejected' if ack not in (None,0) else 'capability-no-response'
        return 'advertised' if pb_one(raw,16,2) is not None else 'fileaccess-not-advertised'

    def catalog(self,subtype):
        cursor=session=0
        labels={}
        all_rows={}
        complete=False
        pages=0
        for _ in range(HISTORY_MAX_PAGES):
            self.trace(stage='history-catalog')
            req=pb_uint(1,session)+pb_uint(2,cursor)+pb_uint(3,HISTORY_PAGE)
            if subtype is not None:req+=pb_bytes(6,pb_uint(1,0)+pb_bytes(2,('FIT_TYPE_%d'%subtype).encode()))
            raw,ack=self.exchange(smart(43,9,req),(43,10))
            if raw is None:raise ProtocolError('catalog-rejected' if ack not in (None,0) else 'catalog-no-response')
            next_session,next_cursor,rows=history_page(raw,labels)
            pages+=1
            if session and next_session and next_session!=session:raise ProtocolError('bad-directory')
            session=next_session or session
            for row in rows:
                # Never infer a file type from a filter alone.
                if row['uid'] is None:continue
                previous=all_rows.get(row['uid'])
                if previous and (previous['size'],previous['subtype'])!=(row['size'],row['subtype']):
                    if previous['size']!=row['size'] or (previous['subtype'] is not None and row['subtype'] is not None):raise ProtocolError('bad-directory')
                    if row['subtype'] is None:continue
                all_rows[row['uid']]=row
            if not next_cursor and len(rows)<HISTORY_PAGE:
                complete=True;break
            # Some watches return zero next_transaction_id even on full
            # pages. Continue via the largest item transaction id instead.
            candidate=next_cursor or max((r['tx'] for r in rows),default=0)
            if candidate<=cursor:break
            cursor=candidate
        for row in all_rows.values():
            if row['subtype'] is None and not row['explicit'] and row['format']==0:
                label=labels.get(row['labelkey'],b'')
                if re.fullmatch(rb'FIT_TYPE_[0-9]{1,3}',label):row['subtype']=int(label[9:])
        return list(all_rows.values()),pages,complete

    def feed_pipe_gfdi(self,chunk):
        for msg in self.decoder.feed(chunk):self.unsolicited(*msg)

    def pull(self,item):
        size=item['size']
        if not 0<size<=HISTORY_FILE_LIMIT:raise FileRejected('bad-size')
        if not getattr(self.transport,'multilink',False):raise ProtocolError('unsupported-protocol')
        subtype=item['subtype']
        if subtype not in HISTORY_TYPES:raise FileRejected('unsupported')
        ref=item['ref']
        dtype=pb_bytes(2,('FIT_TYPE_%d'%subtype).encode())
        ref=pb_bytes(1,pb_one(ref,1,2))+pb_bytes(2,dtype)+pb_uint(3,size)+pb_uint(5,item['tx'])
        req=pb_bytes(1,ref)+pb_uint(2,30)+pb_uint(3,0)+pb_uint(4,0)+pb_uint(5,15)
        self.transfer_status.clear()
        self.trace(stage='history-pull')
        raw,ack=self.exchange(smart(43,1,req),(43,2),20)
        if raw is None:raise ProtocolError('download-rejected' if ack not in (None,0) else 'timeout')
        if pb_one(raw,1,0,0):raise FileRejected('download-rejected')
        handle=pb_one(raw,3,0)
        window=pb_one(raw,7,0,0)
        if pb_one(raw,2,0,0)!=0 or handle is None or handle>0xffffffff or window not in (0,*range(9,16)):
            raise ProtocolError('unsupported-protocol')
        self.trace(stage='history-pipe')
        data=self.transport.read_pipe(handle,size,window,self.feed_pipe_gfdi,min(self.deadline,time.monotonic()+120))
        # Watch may report a failed transfer just after closing the pipe.
        self.wait_for(lambda:handle in self.transfer_status,1)
        if self.transfer_status.pop(handle,False):raise FileRejected('bad-transfer')
        return data
