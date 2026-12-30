# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded read-only activity summary retrieval over GDI ExploreSync (Smart 22).

Protocol reference: pinned community schema gdi_explore_sync.proto,
87c7c32a6a4aa63b61d88aa817d1063eef656ea7. No remote mutations,
account impersonation, course/track import, or deletion reconciliation.
"""
import hashlib
import math
import struct
import time
from collections import Counter, deque
from gfdi import (HistorySession, ProtocolError, GDI_REQUEST, GDI_RESPONSE,
                  protobuf_fields, pb_one, pb_uint, pb_bytes, smart)

MAX_LINES=128
MAX_PAGES=1024
MAX_LINE_PAGES=128
MAX_BYTES=64*1024**2
PARTS=(2,1,4,16)

def packed_uint(raw):
    n=shift=0
    for b in raw:
        n|=(b&127)<<shift
        if b&128:
            shift+=7
            if shift>=35:raise ProtocolError('bad-frame')
        else:
            if n>0xffffffff:raise ProtocolError('bad-frame')
            yield n
            n=shift=0
    if shift:raise ProtocolError('bad-frame')

def scalar_float(raw,n):
    v=pb_one(raw,n,5)
    if v is None:return None
    v=struct.unpack('<f',v)[0]
    return v if math.isfinite(v) else None

class ExploreSession(HistorySession):
    MAX_RESPONSE=512*1024

    def __init__(self,transport,client_id,trace=lambda **kw:None):
        super().__init__(transport,client_id,trace)
        self.deadline=time.monotonic()+240
        self.queue=deque()
        self.seen=set()
        self.current=None
        self.completed=[]
        self.counts=Counter()
        self.methods=Counter()
        self.start_status=None
        self.finish_status=None
        self.started=False
        self.bytes_read=0

    def send_reply(self,ident,method,body=b''):
        raw=smart(22,method,body)
        self.send(GDI_RESPONSE,struct.pack('<HIII',ident,0,len(raw),len(raw))+raw)

    def next_op(self):
        if self.current is None and self.queue:
            uid=self.queue.popleft()
            self.current=dict(uid=uid,part=0,offset=0,pages=0,values={})
        if self.current is None:return b''
        c=self.current
        return pb_bytes(1,c['uid'])+pb_uint(2,PARTS[c['part']])+pb_uint(3,c['offset'])

    def digest(self,body):
        self.counts['digests']+=1
        for n,w,ref in protobuf_fields(pb_one(body,1,2,b'')):
            if (n,w)!=(1,2):continue
            self.counts['references']+=1
            if pb_one(ref,2,0)!=2:
                self.counts['other']+=1
                continue
            if pb_one(ref,3,0,0):
                self.counts['deleted']+=1
                continue
            uid=pb_one(ref,1,2,b'')
            if len(uid)!=16:
                self.counts['invalid']+=1;continue
            if uid in self.seen:continue
            if len(self.seen)>=MAX_LINES:
                self.counts['limited']+=1;continue
            self.seen.add(uid)
            self.queue.append(uid)
            self.counts['activity_references']+=1
        return pb_uint(1,0)+(pb_bytes(2,op) if (op:=self.next_op()) else b'')

    def data_ready(self,body):
        c=self.current
        if c is None:raise ProtocolError('bad-transfer')
        self.counts['pages']+=1
        c['pages']+=1
        if self.counts['pages']>MAX_PAGES or c['pages']>MAX_LINE_PAGES:raise ProtocolError('explore-limit')
        status=pb_one(body,1,0)
        if status==2:
            self.counts['failed']+=1
            self.current=None
            return pb_bytes(1,op) if (op:=self.next_op()) else b''
        line=pb_one(body,2,2,b'')
        if status not in (0,1) or pb_one(line,1,2)!=c['uid'] or pb_one(line,2,0)!=2:
            raise ProtocolError('bad-transfer')
        part=PARTS[c['part']]
        raw=pb_one(line,{2:8,1:4,4:5,16:7}[part],2)
        if raw is None:raise ProtocolError('bad-transfer')
        v=c['values']
        if part==2:
            if pb_one(raw,9,0,c['offset'])!=c['offset']:raise ProtocolError('bad-transfer')
            # Only timestamps are retained. Coordinates, names and sensor streams
            # never reach the generated summary or the diagnostics.
            for n,w,value in protobuf_fields(raw):
                if n!=4:continue
                for stamp in (value,) if w==0 else packed_uint(value) if w==2 else ():
                    if not 631065600+0x10000000<=stamp<=0xffffffff or stamp>time.time()+86400:
                        raise ProtocolError('bad-transfer')
                    if 'end' in v and stamp<v['end']:raise ProtocolError('bad-transfer')
                    v.setdefault('start',stamp)
                    v['end']=stamp
            if status==1:
                off=pb_one(body,3,0)
                if off is None or not c['offset']<off<=0xffffffff:raise ProtocolError('bad-transfer')
                c['offset']=off
                return pb_bytes(1,self.next_op())
        elif part==4:
            for field,key in ((2,'distance'),(3,'ascent'),(4,'descent'),(16,'avg_speed')):
                value=scalar_float(raw,field)
                if value is not None:v[key]=value
            for field,key in ((5,'timer'),(6,'elapsed'),(13,'calories'),(14,'avg_hr'),(15,'avg_cadence')):
                value=pb_one(raw,field,0)
                if value is not None:v[key]=value
        elif part==16:
            v['sport']=pb_one(raw,2,0)
            v['sub_sport']=pb_one(raw,3,0)
        if status!=0:raise ProtocolError('bad-transfer')
        c['part']+=1;c['offset']=0
        if c['part']==len(PARTS):
            self.completed.append(v)
            self.current=None
            self.counts['complete_lines']+=1
        return pb_bytes(1,op) if (op:=self.next_op()) else b''

    def handle_gdi(self,kind,ident,raw):
        service=pb_one(raw,22,2)
        if service is None:return False
        self.bytes_read+=len(raw)
        if self.bytes_read>MAX_BYTES or time.monotonic()>=self.deadline:raise ProtocolError('explore-limit')
        fields=list(protobuf_fields(service))
        if len(fields)!=1 or fields[0][1]!=2:raise ProtocolError('bad-frame')
        method,_,body=fields[0]
        self.methods[method if 1<=method<=33 else 0]+=1
        if method==2 and self.start_status is None:
            self.start_status=pb_one(body,1,0,-1)
            return True
        if not self.started or self.start_status!=1:return True
        if method==3:
            self.finish_status=pb_one(body,1,0,-1)
        elif method==24:
            self.send_reply(ident,25,self.digest(body))
        elif method==28:
            self.send_reply(ident,29,self.data_ready(body))
        elif method==18:
            # Empty host change summary: do not propose any edits.
            self.send_reply(ident,19)
        elif method in (4,6,8,10,12,14,16,26,30,32):
            # Acknowledge incoming non-activity catalogs; the local side has
            # no collection, waypoint, active recording or line edits to send.
            self.send_reply(ident,method+1,pb_uint(1,0))
        else:
            self.counts['unsupported_methods']+=1
        return True

    def retrieve(self):
        self.initialize(query_types=False)
        self.trace(stage='explore-start')
        # Stable private application identity, independent of Garmin Connect.
        app_id=hashlib.sha256(b'openExpress UT ExploreSync\0'+struct.pack('<Q',self.client_id)).digest()[:16]
        body=smart(22,1,pb_uint(1,1)+pb_uint(2,2)+pb_bytes(3,app_id))
        self.probe_id=0x0800
        self.started=True
        self.send(GDI_REQUEST,struct.pack('<HIII',self.probe_id,0,len(body),len(body))+body)
        self.wait_for(lambda:self.start_status is not None or self.response_statuses.get(GDI_REQUEST,0)!=0,12)
        if self.start_status!=1:
            return 'explore-not-supported' if self.start_status==3 else 'explore-rejected' if self.start_status==2 or self.response_statuses.get(GDI_REQUEST,0)!=0 else 'explore-no-response'
        self.trace(stage='explore-read')
        while self.finish_status is None and time.monotonic()<self.deadline:
            self.wait_for(lambda:self.finish_status is not None,min(5,max(0,self.deadline-time.monotonic())))
        if self.finish_status is None:return 'partial' if self.completed else 'explore-no-response'
        return 'complete' if self.finish_status==1 and not self.queue and self.current is None and not (self.counts['limited'] or self.counts['failed'] or self.counts['invalid']) else 'partial'
