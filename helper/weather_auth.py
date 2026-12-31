# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe Garmin credential service requests on the opted-in companion link.

This is NOT a Garmin account login. Classify requests and answer only the
local weather RawResource/Connect IQ services, bounded in-memory downloads,
and cached standard location requests. Reject unsupported services; do not
fabricate credentials, proxy HTTP, log tokens or alter authorization.
See WEATHER.md for protocol references.
"""
import struct
from collections import Counter,deque
from urllib.parse import urlsplit
from gfdi import GDI_REQUEST, GDI_RESPONSE, RESPONSE, ProtocolError, protobuf_fields, pb_one

MAX_BODY=8192
FRAGMENT_TTL=5
AUTH_REQUESTS={1:'weather_gc_oauth_requests',3:'weather_di_oauth2_requests',
               5:'weather_oauth2_requests'}

# Exact endpoint paths from the community protocol implementation. Only
# classify; do not make a network request or return a synthetic HTTP response.
OAUTH_PATHS=frozenset(('/oauth/connect_exchange/token','/oauthTokenExchangeService/connectToIT',
                       '/oauth/refresh_token/token','/api/oauth/token'))
WEATHER_PATHS=frozenset('/weather/v%d/%s'%(v,p) for v in (1,2)
                        for p in ('current','forecast/hour','forecast/day'))

def http_label(raw):
    """Fixed classes only. Never return URI, host, query, header or token."""
    if not 0<len(raw)<=2048:return 'weather_http_url_invalid'
    try:
        url=bytes(raw).decode('ascii')
        if any(ord(c)<=32 or ord(c)==127 for c in url):return 'weather_http_url_invalid'
        parsed=urlsplit(url);host=parsed.hostname
        if parsed.scheme!='https' or not host or parsed.username is not None or parsed.password is not None or parsed.port not in (443,None) or parsed.fragment:
            return 'weather_http_url_invalid'
        garmin=host in ('garmin.com','garmin.cn') or host.endswith(('.garmin.com','.garmin.cn'))
        if garmin and parsed.path in OAUTH_PATHS:return 'weather_http_oauth_requests'
        if not garmin and parsed.path in OAUTH_PATHS:return 'weather_http_auth_path_other_host'
        if host in ('api.gcs.garmin.com','api.gcs.garmin.cn','cache.dciwx.com'):
            if parsed.path in WEATHER_PATHS:return 'weather_http_weather_requests'
            if parsed.path.startswith('/weather/'):return 'weather_http_unknown_weather_path'
        if garmin or host=='cache.dciwx.com':
            if 'oauth' in parsed.path.lower():return 'weather_http_other_oauth_path'
            return 'weather_http_other_garmin_endpoint'
        return 'weather_http_other_host'
    except (ValueError,UnicodeError):return 'weather_http_url_invalid'

HTTP_FIELDS={1:'ciq',2:'ciq_response',3:'image',4:'image_response',5:'raw',6:'raw_response',
             7:'oauth',8:'oauth_response',9:'oauth_complete',10:'oauth_complete_response',11:'open_webpage'}

def classify(body,request=True):
    """Fixed structural labels only; never parse credential response fields."""
    labels=set()
    for service,wire,value in protobuf_fields(body):
        if wire!=2:continue
        if service==27:
            for n,w,item in protobuf_fields(value):
                if w==2 and n in AUTH_REQUESTS and request:
                    labels.add(AUTH_REQUESTS[n])
                    if n==5:
                        # Only enum values, never client ID or tokens.
                        types=[v for f,t,v in protobuf_fields(item) if f==1 and t==0]
                        if len(types)==1:labels.add('weather_credential_type_'+({0:'alpha',1:'generic',2:'music'}.get(types[0],'other')))
                elif w==2 and n in (2,4,6):labels.add('weather_credential_responses')
                elif w==2 and n in (7,8):labels.add('weather_credential_sip_messages')
        elif service==13:
            for n,w,cap in protobuf_fields(value):
                if n==8 and w==2 and request:
                    for k,t,sub in protobuf_fields(cap):
                        if t!=2:continue
                        if k==22:labels.add('weather_credential_capability_queries')
                        elif k==18:labels.add('weather_location_capability_queries')
                        elif k==13:
                            labels.add('weather_http_capability_queries')
                            if any(f==2 and wt==2 for f,wt,_ in protobuf_fields(sub)):
                                labels.add('weather_http_encryption_key_present')
                elif n==9 and w==2:labels.add('weather_feature_capability_responses')
        elif service==2:
            labels.add('weather_http_service_packets')
            try:
                for n,w,item in protobuf_fields(value):
                    if w!=2:continue
                    labels.add('weather_http_rpc_'+HTTP_FIELDS.get(n,'other'))
                    if not request or n not in (1,5):continue
                    parts=list(protobuf_fields(item))
                    urls=[v for k,t,v in parts if k==1 and t==2]
                    labels.add(http_label(urls[0]) if len(urls)==1 else 'weather_http_url_invalid')
                    method_field=2 if n==1 else 3
                    methods=[v for k,t,v in parts if k==method_field and t==0]
                    labels.add('weather_http_method_'+('get' if methods==[1] else 'other' if methods else 'missing'))
                    if n==5 and any(k==11 for k,_,_ in parts):labels.add('weather_http_encrypted_raw_requests')
                    if any(k==(3 if n==1 else 5) and t==2 for k,t,_ in parts):labels.add('weather_http_headers_present')
            except ProtocolError:labels.add('weather_gdi_parse_errors')
    return labels

class WeatherAuth:
    def __init__(self,session,clock,http=None,event=lambda label:None):
        self.session=session;self.clock=clock;self.event=event
        self.counts=Counter()
        self.state='not-observed'
        self.fragment=None
        self.http=http
        self.outgoing=None
        self.sent_chunk=None
        self.queued=deque()

    def clear_fragment(self):
        if self.fragment is not None:self.fragment[2].clear()
        self.fragment=None

    def close(self):
        self.clear_fragment();self.outgoing=None;self.sent_chunk=None;self.queued.clear()
        if self.http:self.http.close()

    def expire(self):
        if self.fragment is not None and self.clock()>=self.fragment[3]:
            self.clear_fragment()
            self.counts['weather_gdi_fragment_timeouts']+=1

    def observe(self,kind,body):
        try:labels=classify(body,kind==GDI_REQUEST)
        except ProtocolError:
            self.counts['weather_gdi_parse_errors']+=1
            self.event('gdi-parse-error')
            return
        self.counts.update(labels)
        if 'weather_http_service_packets' in labels:self.event('gdi-http-observed')
        if 'weather_http_weather_requests' in labels:self.event('gdi-http-weather-request')
        if labels.intersection(AUTH_REQUESTS.values()):self.event('gdi-credential-request')
        if 'weather_credential_capability_queries' in labels:self.event('gdi-credential-capability')
        if labels.intersection(('weather_http_oauth_requests','weather_http_rpc_oauth','weather_http_rpc_oauth_complete')):self.event('gdi-http-auth')
        if labels.intersection(AUTH_REQUESTS.values()):
            self.state='credentials-requested'
        elif kind==GDI_REQUEST and labels.intersection(('weather_http_oauth_requests','weather_http_other_oauth_path','weather_http_rpc_oauth','weather_http_rpc_oauth_complete')) and self.state!='credentials-requested':
            self.state='http-auth-requested'
        elif 'weather_credential_capability_queries' in labels and self.state=='not-observed':
            self.state='credentials-capability-query'

    def queue_response(self,kind,ident,body):
        self.observe(kind,body)
        if kind!=GDI_REQUEST or self.http is None:return False
        if self.outgoing is not None and (len(self.queued)>=3 or self.outgoing[0]==ident or any(q[0]==ident for q in self.queued)):
            self.counts['weather_http_busy']+=1
            return False
        before=self.http.location.counts['weather_location_requests']
        result=self.http.handle(body)
        if self.http.location.counts['weather_location_requests']>before:self.event('gdi-location-query')
        if result is None:return False
        raw,guard=result
        if len(raw)>MAX_BODY:
            self.counts['weather_http_size_refusals']+=1
            return False
        item=(ident,raw,0,guard)
        if self.outgoing is not None:
            self.queued.append(item);self.counts['weather_http_queued']+=1
        else:self.outgoing=item
        return True

    def finish(self):
        self.outgoing=self.queued.popleft() if self.queued else None
        self.sent_chunk=None

    def tick(self,defer=False):
        self.expire()
        if self.http:self.http.expire()
        if self.outgoing is None:return
        ident,raw,offset,guard=self.outgoing
        if guard is not None and self.http.monitor.snapshot()!=guard:
            self.counts['weather_http_response_errors']+=1
            self.event('gdi-response-rejected')
            self.finish()
            return
        if self.sent_chunk is not None:
            if self.clock()>=self.sent_chunk[2]:
                self.counts['weather_http_response_timeouts']+=1
                self.event('gdi-response-timeout')
                self.finish()
            return
        if defer:return
        part=raw[offset:offset+220]
        self.sent_chunk=(offset,len(part),self.clock()+5)
        self.session.send(GDI_RESPONSE,struct.pack('<HIII',ident,offset,len(raw),len(part))+part)
        self.counts['weather_http_response_chunks_sent']+=1
        self.event('gdi-response-sent')

    def response_ack(self,payload):
        if self.outgoing is None or self.sent_chunk is None:return False
        ident,raw,offset,guard=self.outgoing
        start,length,_=self.sent_chunk
        if len(payload)==11:
            ref,status,rid,at,kept,error=struct.unpack('<HBHIBB',payload)
            if rid!=ident or at!=start:
                self.counts['weather_http_unmatched_acks']+=1
                return True
            ok=status==kept==error==0
        elif len(payload)==3 and start==0 and length==len(raw):
            ok=payload[2]==0
        else:ok=False
        self.sent_chunk=None
        if not ok:
            self.counts['weather_http_response_errors']+=1
            self.event('gdi-response-rejected')
            self.finish()
        elif start+length==len(raw):
            # Record actual completed response class, not merely queued.
            service,_,inner=next(iter(protobuf_fields(raw)))
            field,_,payload=next(iter(protobuf_fields(inner)))
            if (service,field)==(13,4):
                self.counts['weather_location_replies_acked']+=1
                if pb_one(payload,1,0)==1:self.counts['weather_location_responses_acked']+=1
            elif service==2 and field in (2,6):
                self.counts['weather_http_ciq_acks' if field==2 else 'weather_http_raw_acks']+=1
                if pb_one(payload,1,0)==100:self.counts['weather_http_ciq_success_acks' if field==2 else 'weather_http_raw_success_acks']+=1
            self.counts['weather_http_responses_acked']+=1
            self.event('gdi-response-ack')
            self.finish()
        else:
            self.outgoing=(ident,raw,start+length,guard)
        return True

    def handle(self,kind,payload,compact):
        if kind==RESPONSE and len(payload)>=2 and int.from_bytes(payload[:2],'little')==GDI_RESPONSE:
            return self.response_ack(payload)

        if 5100<=kind<=5199:
            # Preserve the existing legacy authentication failure behavior.
            self.counts['weather_legacy_auth_messages']+=1
            return False
        if kind not in (GDI_REQUEST,GDI_RESPONSE):return False
        self.counts['weather_gdi_packets']+=1
        self.event('gdi-request-received' if kind==GDI_REQUEST else 'gdi-response-received')
        self.counts['weather_gdi_requests' if kind==GDI_REQUEST else 'weather_gdi_responses']+=1
        self.expire()
        if len(payload)<14:
            self.counts['weather_gdi_parse_errors']+=1
            self.event('gdi-parse-error')
            self.session.ack(kind,compact,status=5)
            return True
        ident,offset,total,length=struct.unpack_from('<HIII',payload)
        chunk=payload[14:]
        old=self.fragment
        if (not 0<total<=MAX_BODY or not length or length!=len(chunk)
                or offset+length>total or (old is None and offset)
                or (old is not None and (old[0]!=(kind,ident) or total!=old[1] or offset!=len(old[2])))):
            self.counts['weather_gdi_parse_errors']+=1
            self.event('gdi-parse-error')
            self.clear_fragment()
            self.session.ack(kind,compact,status=5)
            return True
        if offset==0 and length==total:
            if self.queue_response(kind,ident,chunk):
                self.session.ack(kind,compact)
                return True
            self.session.unsupported(kind,compact)
        else:
            if old is None:
                old=((kind,ident),total,bytearray(),self.clock()+FRAGMENT_TTL)
                self.fragment=old
            old[2].extend(chunk)
            if len(old[2])<total:
                self.session.ack(kind,compact,struct.pack('<HIBB',ident,offset,0,0))
                return True
            try:handled=self.queue_response(kind,ident,bytes(old[2]))
            finally:self.clear_fragment()
            # Kept for a supported local service; discard unsupported RPCs.
            self.session.ack(kind,compact,struct.pack('<HIBB',ident,offset,0 if handled else 1,0 if handled else 201))
            if handled:return True
        self.counts['weather_gdi_unsupported']+=1
        self.event('gdi-unsupported')
        return True

    def status(self):
        return dict(self.counts+(self.http.counts+self.http.location.counts if self.http else Counter()),weather_auth_state=self.state)
