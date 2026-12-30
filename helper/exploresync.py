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
from collections import Counter
from gfdi import (HistorySession, ProtocolError, GDI_REQUEST, GDI_RESPONSE,
                  protobuf_fields, pb_one, pb_uint, pb_bytes, smart)

MAX_REFERENCES=8192
MAX_LINES=512
MAX_PAGES=2048
MAX_LINE_PAGES=256
MAX_SECONDS=360
MAX_BYTES=64*1024**2
PARTS=(16,4,2)
FALLBACK_PARTS=(2,1,4,16)
PART_NAMES={16:"sport",4:"statistics",2:"points",1:"summary"}
PART_FIELDS={16:7,4:5,2:8,1:4}
MAX_ANOMALIES=32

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

    def __init__(self,transport,client_id,trace=lambda **kw:None,checkpoint=None):
        super().__init__(transport,client_id,trace)
        self.deadline=time.monotonic()+MAX_SECONDS
        self.queue=[]
        self.seen=set()
        self.current=None
        self.checkpoint=checkpoint
        self.counts=Counter()
        self.methods=Counter()
        self.sports=Counter()
        self.subsports=Counter()
        self.field_presence=Counter()
        self.reasons=Counter()
        self.parts=Counter()
        self.anomalies=[]
        self.completed_uids=set()
        self.start_status=None
        self.finish_status=None
        self.started=False
        self.bytes_read=0
        self.stop_reason=''
        self.last_progress=0

    def send_reply(self,ident,method,body=b''):
        raw=smart(22,method,body)
        self.send(GDI_RESPONSE,struct.pack('<HIII',ident,0,len(raw),len(raw))+raw)

    def report(self):
        counts=dict(self.counts)
        counts['remaining']=len(self.queue)+int(self.current is not None)
        counts['bytes_received']=self.bytes_read
        counts['pending_retry']=self.counts['failed']+counts['remaining']
        return dict(explore_counts=counts,
                    explore_sports=[dict(sport=k,count=v) for k,v in sorted(self.sports.items())],
                    explore_subsports=[dict(sport=k[0],sub_sport=k[1],count=v) for k,v in sorted(self.subsports.items())[:256]],
                    explore_fields=[dict(field=k,count=v) for k,v in sorted(self.field_presence.items())],
                    explore_reasons=[dict(reason=k,count=v) for k,v in sorted(self.reasons.items())],
                    explore_parts=[dict(part=k,count=v) for k,v in sorted(self.parts.items())],
                    explore_methods=[dict(method=k,count=v) for k,v in sorted(self.methods.items())],
                    explore_anomalies=list(self.anomalies),
                    explore_start_status=self.start_status,explore_finish_status=self.finish_status,
                    explore_stop=self.stop_reason or 'running')

    def progress(self,force=False):
        now=time.monotonic()
        if force or now-self.last_progress>=1:
            self.last_progress=now
            self.trace(explore_progress=self.report())

    def next_op(self):
        if self.current is None and self.queue:
            if self.counts['attempted']>=MAX_LINES:
                self.stop_reason='batch-limit'
                return b''
            if self.counts['pages']>=MAX_PAGES:
                self.stop_reason='page-limit'
                return b''
            if time.monotonic()>=self.deadline:
                self.stop_reason='deadline'
                return b''
            _,uid,stamps=self.queue.pop(0)
            if self.checkpoint:self.checkpoint.attempt(uid)
            self.counts['attempted']+=1
            self.current=dict(uid=uid,part=16,offset=0,pages=0,values={},done=set(),
                              fallback=False,stamps=stamps,point_pending=False,late_retry=False,unavailable={},response_type=None,track_probe=False)
        if self.current is None:return b''
        c=self.current
        return pb_bytes(1,c['uid'])+pb_uint(2,c['part'])+pb_uint(3,c['offset'])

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
                self.counts['invalid']+=1;self.reasons['invalid-reference']+=1
                continue
            if uid in self.seen:
                self.counts['duplicate_references']+=1;continue
            if len(self.seen)>=MAX_REFERENCES:
                self.counts['limited']+=1;continue
            self.seen.add(uid)
            self.counts['activity_references']+=1
            # Version stamps are opaque private metadata; only retain a hash.
            stamp_fields={n:pb_one(ref,n,2) for n in (4,5,7,8)}
            stamps=b''.join(pb_bytes(n,v or b'') for n,v in stamp_fields.items())
            version=hashlib.sha256(stamps).hexdigest()
            state,attempts=self.checkpoint.lookup(uid,version) if self.checkpoint else ('pending',0)
            if state=='saved':
                self.counts['cached_activities']+=1
                self.counts['activities_known']+=1
                continue
            if state=='snapshot':
                self.counts['cached_snapshots']+=1
                continue
            if attempts:self.counts['retry_candidates']+=1
            self.queue.append((attempts,uid,[n for n,v in stamp_fields.items() if v is not None]))
        # New and least-attempted lines come first; ties retain digest order.
        self.queue.sort(key=lambda item:item[0])
        op=self.next_op() if self.current is None else b''
        self.progress(True)
        return pb_uint(1,0)+(pb_bytes(2,op) if op else b'')

    def finish_line(self,state,reason):
        c=self.current
        if self.checkpoint:self.checkpoint.mark(c['uid'],state,reason)
        self.reasons[reason]+=1
        if state=='snapshot':
            self.counts['snapshots']+=1
            if c['fallback']:self.counts['fallback_recovered']+=1
        else:self.counts['failed']+=1
        self.completed_uids.add(c['uid'])
        self.current=None
        self.progress()

    def next_reply(self):
        op=self.next_op()
        return pb_bytes(1,op) if op else b''

    def anomaly(self,reason,shape):
        # Never retain body bytes, UUIDs, names, timestamps, or version values.
        self.counts['protocol_anomalies']+=1
        if len(self.anomalies)<MAX_ANOMALIES:
            self.anomalies.append(dict(shape,reason=reason))
        else:self.counts['anomalies_omitted']+=1

    def fallback(self):
        c=self.current
        c['fallback']=True
        self.counts['fallback_lines']+=1
        return self.advance()

    def reject(self,reason,shape,allow_fallback=False):
        self.anomaly(reason,shape)
        c=self.current
        if allow_fallback and c['part']==16 and not c['fallback'] and 16 not in c['done']:
            return self.fallback()
        # During the alternate probe, continue independent metadata reads
        # after an explicitly unavailable part. It can still classify a
        # snapshot, but incomplete sports data can never be saved.
        if ((c['track_probe'] and c['part'] in (2,4,16) and reason in
                ('remote-points-unavailable','remote-statistics-unavailable','remote-sport-unavailable','requested-part-missing','missing-timer','missing-sport'))
                or (c['fallback'] and c['part'] in (2,4) and reason in
                ('remote-points-unavailable','remote-statistics-unavailable','requested-part-missing'))):
            c['unavailable'][c['part']]=reason
            if c['part']==2:
                c['point_pending']=False
                c['offset']=0
                c['values'].pop('start',None);c['values'].pop('end',None)
            return self.advance()
        # The response was successfully framed at GDI level. Defer only this
        # line; don't consume another line's data or terminate the full digest.
        self.finish_line('retry',reason)
        return self.next_reply()

    def advance(self):
        c=self.current
        v=c['values']
        if all(part in c['done'] or part in c['unavailable'] for part in PARTS) and any(part not in c['done'] for part in PARTS):
            reason=next(c['unavailable'][part] for part in PARTS if part not in c['done'])
            if c['track_probe']:
                self.counts['track_unconfirmed']+=1
                self.counts['track_probe_deferred']+=1
                reason='track-insufficient-evidence'
            self.finish_line('retry',reason)
            return self.next_reply()
        if all(part in c['done'] for part in PARTS):
            self.counts['complete_lines']+=1
            # A matching TRACK reply to an advertised ACTIVITY is ambiguous.
            # Require independently specific sport, recorded timer and actual
            # point times. Generic/unknown tracks are not exercise recordings.
            if c['response_type']==0 and (v.get('sport') in (None,0,254) or 'start' not in v or 'end' not in v or v['end']<=v['start']):
                self.counts['track_unconfirmed']+=1
                if c['track_probe']:self.counts['track_probe_deferred']+=1
                self.finish_line('retry','track-insufficient-evidence')
                return self.next_reply()
            if 'start' in v and 'end' in v:
                self.field_presence['timestamps']+=1
                if v.get('timer',0)>v['end']-v['start']+120:self.counts['short_point_span']+=1
            outcome,reason=self.checkpoint.save(c['uid'],v) if self.checkpoint else ('failed','storage-error')
            self.reasons[reason]+=1
            if outcome in ('added','known'):
                self.counts['activities_'+outcome]+=1
                if c['fallback']:self.counts['fallback_recovered']+=1
                if c['response_type']==0:self.counts['track_derived_activities']+=1
                if c['track_probe']:self.counts['track_probe_recovered']+=1
            else:self.counts['failed']+=1
            self.completed_uids.add(c['uid'])
            self.current=None
            self.progress()
            return self.next_reply()
        if c['pages']>=MAX_LINE_PAGES:
            self.finish_line('retry','line-page-limit')
            return self.next_reply()
        if self.counts['pages']>=MAX_PAGES:
            self.stop_reason='page-limit'
            raise ProtocolError('explore-limit')
        if c['point_pending']:
            c['part']=2
        else:
            c['part']=next(part for part in (FALLBACK_PARTS if c['fallback'] else PARTS) if part not in c['done'] and part not in c['unavailable'])
            c['offset']=0
        self.progress()
        return self.next_reply()

    @staticmethod
    def code(value):
        # Bound protocol enum diagnostics; distinguish missing (-1) and
        # out-of-range (-2) without retaining arbitrary numeric data.
        return -1 if value is None else value if type(value) is int and 0<=value<=255 else -2

    @staticmethod
    def layout(raw):
        # Field numbers and wire types are protocol structure, not payload.
        return [list(pair) for pair in sorted({(n,w) for n,w,_ in protobuf_fields(raw) if 1<=n<=255})[:32]]

    def data_ready(self,body):
        self.counts['pages']+=1
        if self.counts['pages']>MAX_PAGES:
            self.stop_reason='page-limit'
            raise ProtocolError('explore-limit')
        c=self.current
        shape=dict(requested=c['part'] if c else 0,
                   fallback=bool(c and c['fallback']),digest_stamps=c['stamps'] if c else [],
                   status=-1,line_type=-1,line_present=False,uuid_relation='absent',
                   uuid_length=0,parts=[],next_offset=False,next_offset_forward=False,
                   point_offset=False,point_offset_matches=False,
                   response_bytes=len(body),line_bytes=0,envelope_layout=[],line_layout=[])
        if c is None:
            self.anomaly('unexpected-response',shape)
            return b''
        c['pages']+=1
        part=c['part']
        self.parts[PART_NAMES[part]]+=1
        try:
            shape['envelope_layout']=self.layout(body)
            status=pb_one(body,1,0)
            shape['status']=self.code(status)
            line=pb_one(body,2,2)
            shape['line_present']=line is not None
            off=pb_one(body,3,0)
            shape['next_offset']=off is not None
            shape['next_offset_forward']=off is not None and c['offset']<off<=0xffffffff
            received={}
            actual_uuid=None
            line_type=None
            if line is not None:
                shape['line_bytes']=len(line)
                shape['line_layout']=self.layout(line)
                actual_uuid=pb_one(line,1,2)
                line_type=pb_one(line,2,0)
                shape['line_type']=self.code(line_type)
                if actual_uuid is not None:
                    shape['uuid_length']=min(len(actual_uuid),256)
                    shape['uuid_relation']=('match' if actual_uuid==c['uid'] else
                            'previous' if actual_uuid in self.completed_uids else 'other')
                received={p:v for p,f in PART_FIELDS.items() if (v:=pb_one(line,f,2)) is not None}
                shape['parts']=sorted(received)
                # Record only field numbers/wire types and lengths, never values.
                shape['part_layouts']=[dict(part=p,bytes=len(raw),layout=self.layout(raw)) for p,raw in sorted(received.items())]
        except ProtocolError:
            return self.reject('malformed-response',shape,allow_fallback=True)
        if status not in (0,1,2):
            return self.reject('missing-status' if status is None else 'unexpected-status',shape,allow_fallback=True)
        # ERROR may legitimately omit the entire Line. Any present identity
        # must still match. An old response must not be assigned to this line.
        if line is not None:
            if actual_uuid is None:
                return self.reject('missing-uuid',shape,allow_fallback=True)
            if len(actual_uuid)!=16:
                return self.reject('invalid-uuid-length',shape,allow_fallback=True)
            if actual_uuid!=c['uid']:
                if actual_uuid in self.completed_uids and not c['late_retry'] and c['pages']<MAX_LINE_PAGES and self.counts['pages']<MAX_PAGES:
                    c['late_retry']=True
                    self.anomaly('late-response',shape)
                    self.counts['late_retries']+=1
                    return self.next_reply()
                return self.reject('uuid-mismatch',shape,allow_fallback=True)
            # Only ACTIVITY digest candidates reached this point. Some peers
            # return an explicit TRACK type for the identical requested UUID.
            # Accept this narrowly scoped representation, never an arbitrary
            # route, live recording, course, or a separately advertised track.
            if line_type not in (0,2):
                return self.reject('missing-line-type' if line_type is None else 'line-type-mismatch',shape,allow_fallback=line_type is None)
            if status!=2:
                if c['response_type'] is not None and c['response_type']!=line_type:
                    return self.reject('line-type-changed',shape)
                if c['response_type'] is None:
                    c['response_type']=line_type
                    if line_type==0:
                        self.counts['track_replies']+=1
                        self.anomaly('activity-returned-track',shape)
        if c['track_probe'] and line_type==0:self.anomaly('track-probe-response',shape)
        if status==2:
            if part==1:
                self.anomaly('summary-unavailable',shape)
                c['done'].add(1)
                return self.advance()
            return self.reject('remote-'+PART_NAMES[part]+'-unavailable',shape,allow_fallback=True)
        if line is None:
            return self.reject('missing-line',shape,allow_fallback=True)
        if part not in received or len(received)>1:
            self.counts['mixed_responses']+=1
        v=c['values']
        before=set(c['done'])
        probe_started=False
        try:
            # First classify when a sport is volunteered, regardless of which
            # part was requested. Explicit Health Snapshot needs no other data.
            if 16 in received:
                sport=pb_one(received[16],2,0)
                if sport is None and c['response_type']==0:
                    self.anomaly('missing-sport',shape)
                    if not c['track_probe']:
                        c['track_probe']=True
                        probe_started=True
                        self.counts['track_probe_lines']+=1
                        # Independently request points, summary, statistics,
                        # then re-request sport once. Never infer sport from name.
                        if not c['fallback']:
                            c['fallback']=True
                            self.counts['fallback_lines']+=1
                    # Empty sport can also accompany another useful part.
                    # Only mark unavailable on the explicit second sport read.
                    elif part==16:
                        c['unavailable'][16]='missing-sport'
                    received.pop(16)
                elif sport is None:
                    return self.reject('missing-sport',shape)
            if 16 in received:
                sport=pb_one(received[16],2,0)
                c['unavailable'].pop(16,None)
                if not 0<=sport<255:
                    return self.reject('invalid-sport',shape)
                if 16 in c['done'] and v.get('sport')!=sport:
                    return self.reject('conflicting-sport',shape)
                if 16 not in c['done']:
                    self.sports[sport]+=1
                    self.field_presence['sport']+=1
                    sub_sport=pb_one(received[16],3,0)
                    if type(sub_sport) is int and 0<=sub_sport<255:
                        self.subsports[sport,sub_sport]+=1
                        self.field_presence['sub_sport']+=1
                    if sport==60:
                        if c['response_type']==0:self.counts['track_snapshots']+=1
                        if status==1:self.anomaly('snapshot-more',shape)
                        self.finish_line('snapshot','health-snapshot')
                        return self.next_reply()
                    self.counts['sport_candidates']+=1
                    v['sport']=sport
                    v['sub_sport']=sub_sport
                    c['done'].add(16)
            if 1 in received:
                # The summary name and creation time are neither needed nor
                # valid substitutes for the actual recorded start timestamp.
                c['done'].add(1)
            if 4 in received and 4 not in c['done']:
                raw=received[4]
                for field,key in ((2,'distance'),(3,'ascent'),(4,'descent'),(16,'avg_speed')):
                    value=scalar_float(raw,field)
                    if value is not None:
                        v[key]=value;self.field_presence[key]+=1
                for field,key in ((5,'timer'),(6,'elapsed'),(13,'calories'),(14,'avg_hr'),(15,'avg_cadence')):
                    value=pb_one(raw,field,0)
                    if value is not None:
                        v[key]=value;self.field_presence[key]+=1
                if 'timer' not in v:
                    if c['track_probe']:
                        self.anomaly('missing-timer',shape)
                        if part==4:c['unavailable'][4]='missing-timer'
                    else:return self.reject('missing-timer',shape)
                if 'timer' in v:
                    if not 0<v['timer']<=4294967:
                        return self.reject('invalid-timer',shape)
                    c['unavailable'].pop(4,None)
                    c['done'].add(4)
            if 2 in received and 2 not in c['done']:
                raw=received[2]
                explicit_offset=pb_one(raw,9,0)
                shape['point_offset']=explicit_offset is not None
                shape['point_offset_matches']=explicit_offset is None or explicit_offset==c['offset']
                if not shape['point_offset_matches']:
                    return self.reject('point-offset-mismatch',shape)
                for n,w,value in protobuf_fields(raw):
                    if n!=4:continue
                    for stamp in (value,) if w==0 else packed_uint(value) if w==2 else ():
                        if not 631065600+0x10000000<=stamp<=0xffffffff or stamp>time.time()+86400 or ('end' in v and stamp<v['end']):
                            return self.reject('invalid-timestamps',shape)
                        v.setdefault('start',stamp)
                        v['end']=stamp
                if status==1:
                    if not shape['next_offset_forward']:
                        return self.reject('invalid-next-offset',shape)
                    c['offset']=off
                    c['point_pending']=True
                    # Some firmware sends points on the sport request. Follow
                    # the explicitly paginated point stream, not the old part.
                    if part==16 and 16 not in c['done'] and not c['fallback']:
                        self.anomaly('points-first-response',shape)
                        return self.fallback()
                    return self.advance()
                c['done'].add(2)
                c['point_pending']=False
                c['offset']=0
            elif status==1 and 2 in received:
                return self.reject('unexpected-point-page',shape)
        except ProtocolError:
            return self.reject('malformed-part',shape,allow_fallback=True)
        if status==1 and 2 not in received:
            self.anomaly('more-without-points',shape)
        if part==1 and 1 not in c['done']:
            self.anomaly('summary-unavailable',shape)
            c['done'].add(1)
        if part in c['unavailable'] or (probe_started and part==16):return self.advance()
        if part not in c['done']:
            if part!=16 and c['done']!=before:
                # A useful different part was returned. One more explicit
                # request is safe; repeated no-progress replies are deferred.
                self.anomaly('requested-part-missing',shape)
                return self.advance()
            # If sport-first isn't understood, try the independently
            # documented points→summary→stat→sport sequence once. Already
            # valid volunteered parts remain available; don't reread them.
            return self.reject('requested-part-missing',shape,allow_fallback=True)
        return self.advance()

    def handle_gdi(self,kind,ident,raw):
        service=pb_one(raw,22,2)
        if service is None:return False
        self.bytes_read+=len(raw)
        if self.bytes_read>MAX_BYTES or time.monotonic()>=self.deadline:
            self.stop_reason='byte-limit' if self.bytes_read>MAX_BYTES else 'deadline'
            raise ProtocolError('explore-limit')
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
        if self.finish_status is None:
            self.stop_reason=self.stop_reason or 'deadline'
            return 'partial' if self.counts['attempted'] or self.counts['activity_references'] else 'explore-no-response'
        self.stop_reason=self.stop_reason or ('peer-finished' if self.finish_status==1 else 'peer-failed')
        return 'complete' if self.finish_status==1 and not self.queue and self.current is None and not (self.counts['limited'] or self.counts['failed'] or self.counts['invalid']) else 'partial'
