# SPDX-License-Identifier: GPL-3.0-or-later
"""Local-only weather HTTP and location services for the paired Garmin companion.

Uses the validated current-location cache already represented as FIT records.
No sockets, HTTP client, Garmin account, token handling, generic web proxy or
filesystem data transfer. Unknown services and unsupported operations fail closed.
"""
import gzip
import json
import struct
from collections import Counter
from urllib.parse import urlsplit, parse_qs
from gfdi import ProtocolError, protobuf_fields, pb_one, pb_uint, pb_bytes
from weather_codec import encode as binary_json
from weather_location import WeatherLocation

ENDPOINTS={'/weather/v%d/%s'%(v,p):(v,p) for v in (1,2)
           for p in ('current','forecast/hour','forecast/day')}
HOSTS=('api.gcs.garmin.com','api.gcs.garmin.cn','cache.dciwx.com')
MAX_BODY=8192
# Independent mapping from FIT weather enum to approximate documented HTTP
# icon groups. No fabricated observations or substituted temperatures.
ICONS={0:(3,'Clear'),1:(7,'Partly cloudy'),2:(13,'Mostly cloudy'),
       22:(15,'Cloudy'),3:(17,'Rain'),4:(30,'Snow'),6:(27,'Thunderstorms'),
       8:(47,'Fog'),13:(18,'Showers')}
INVALID={1:127,2:255,3:65535,4:65535,5:255,6:127,7:255,12:255,13:127,14:127}
FORMATS={0:'B',1:'b',2:'B',0x84:'H',0x85:'i',0x86:'I'}

def decode(row,definitions):
    pos=1;out={}
    for n,typ,size in definitions[row[0]]:
        raw=row[pos:pos+size];pos+=size
        value=raw.split(b'\0',1)[0].decode('utf-8','replace') if typ==7 else struct.unpack('<'+FORMATS[typ],raw)[0]
        if value!=INVALID.get(n) and value!='':out[n]=value
    if pos!=len(row):raise ValueError('record')
    return out

def temp(value,unit):
    if unit=='FAHRENHEIT':value=round(value*9/5+32,1)
    elif unit=='KELVIN':value=round(value+273.15,2)
    return dict(value=value,units=unit)

def weather_json(snapshot,definitions,epoch,endpoint,query):
    version,kind=endpoint
    unit=query.get('tempUnit',['CELSIUS'])[0]
    speed_unit=query.get('speedUnit',['METERS_PER_SECOND'])[0]
    if unit not in ('CELSIUS','FAHRENHEIT','KELVIN') or speed_unit not in ('METERS_PER_SECOND','KILOMETERS_PER_HOUR'):
        raise ValueError('units')
    duration=min(12 if kind=='forecast/hour' else 5,max(1,int(query.get('duration',['12' if kind=='forecast/hour' else '5'])[0])))
    rows=[decode(r,definitions) for r in snapshot[1]]
    def basic(r):
        out={}
        if r.get(2) in ICONS:out['icon'],out['description']=ICONS[r[2]]
        if 7 in r:out['relativeHumidity']=r[7]
        if 4 in r or 3 in r:
            wind={}
            if 4 in r:wind['speed']={'value':round(r[4]/1000*(3.6 if speed_unit=='KILOMETERS_PER_HOUR' else 1),3),'units':speed_unit}
            if 3 in r:
                wind['direction']=r[3];wind['directionString']=('N','NE','E','SE','S','SW','W','NW')[int((r[3]+22.5)//45)%8]
            out['wind']=wind
        return out
    def current(r,hour=False):
        out=basic(r);out['epochSeconds']=r[253]+epoch
        if 1 in r:out['temp' if hour else 'temperature']=temp(r[1],unit)
        if 6 in r:out['feelsLikeTemperature']=temp(r[6],unit)
        if hour and 5 in r:out['precipProb']=r[5]
        if not hour and 8 in r:out['locationName']=r[8]
        return out
    if kind=='current':result=current(rows[0])
    elif kind=='forecast/hour':result=[current(r,True) for r in rows if r[0]==1][:duration]
    else:
        result=[]
        for r in rows:
            if r[0]!=2 or not all(n in r for n in (12,13,14)):continue
            out=basic(r);out['dayOfWeek']=((r[12]-1)%7+1) if version==2 else r[12]+1
            out['high']=temp(r[13],unit);out['low']=temp(r[14],unit)
            if 'description' in out:out['summary']=out['description']
            if 5 in r:out['precipProb']=r[5]
            if 7 in r:out['humidity']=out.pop('relativeHumidity')
            result.append(out)
        result=result[:duration]
    return json.dumps(result,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()

class WeatherHTTP:
    def __init__(self,monitor,definitions,epoch,clock):
        self.monitor=monitor;self.definitions=definitions;self.epoch=epoch;self.clock=clock
        self.counts=Counter();self.items={};self.next_id=0x57400000
        self.location=WeatherLocation(monitor)
    def close(self):self.items.clear()
    def expire(self):
        value=self.monitor.snapshot();now=self.clock()
        for key,(data,snapshot,until) in list(self.items.items()):
            if now>=until or value!=snapshot:del self.items[key]
    def handle(self,raw):
        """Return response bytes and source guard or None for unsupported RPC."""
        try:
            # One service per RPC. Ignore unknown services entirely.
            fields=list(protobuf_fields(raw))
            if len(fields)!=1 or fields[0][1]!=2:return None
            service,_,body=fields[0]
            inner=list(protobuf_fields(body))
            if len(inner)!=1 or inner[0][1]!=2:
                self.counts['weather_http_unhandled_rpc_shape']+=1
                return None
            req,_,payload=inner[0]
            if (service,req)==(2,5):return self.raw_request(payload)
            if (service,req)==(2,1):return self.ciq_request(payload)
            if service==13 and req in (3,5):return self.location.handle(req,payload)
            if (service,req)==(13,8):return self.feature_request(payload)
            if (service,req)==(7,1):return self.download(payload)
        except (ProtocolError,ValueError,TypeError,OverflowError,UnicodeError,struct.error):
            self.counts['weather_http_invalid_requests']+=1
        return None
    def feature_request(self,payload):
        # Only reply to the explicitly defined HTTP capability query. Omit
        # all auth/other feature fields, including attached encryption keys.
        fields=list(protobuf_fields(payload))
        if not any(n==13 and w==2 for n,w,_ in fields):return None
        self.counts['weather_http_capability_responses']+=1
        return pb_bytes(13,pb_bytes(9,pb_bytes(13,b''))),None

    def endpoint(self,request):
        uri=pb_one(request,1,2,b'')
        if not 0<len(uri)<=2048:
            self.counts['weather_http_uri_invalid']+=1;return None
        try:
            address=uri.decode('ascii')
            if any(ord(c)<=32 or ord(c)==127 for c in address):raise ValueError('uri')
            url=urlsplit(address)
            if url.scheme!='https' or url.port not in (443,None) or url.username is not None or url.password is not None or url.fragment:
                raise ValueError('uri')
        except (ValueError,UnicodeError):
            self.counts['weather_http_uri_invalid']+=1;return None
        if url.hostname not in HOSTS or url.path not in ENDPOINTS:
            self.counts['weather_http_endpoint_refused']+=1;return None
        query=parse_qs(url.query,max_num_fields=32,keep_blank_values=True)
        if any(len(v)!=1 for k,v in query.items() if k in ('duration','tempUnit','speedUnit')):
            self.counts['weather_http_invalid_requests']+=1;return None
        return ENDPOINTS[url.path],query

    def ciq_request(self,request):
        entry=self.endpoint(request)
        if entry is None:return None
        fields=list(protobuf_fields(request))
        if pb_one(request,2,0,0)!=1 or any(n==4 for n,_,_ in fields):
            self.counts['weather_http_method_or_body_refused']+=1;return None
        self.counts['weather_http_ciq_requests']+=1
        def reply(status,body=None,header=None,response_type=0):
            msg=pb_uint(1,status)+pb_uint(2,200 if status==100 else 0)
            if body is not None:
                msg+=pb_bytes(3,body)+pb_uint(5,0)+pb_uint(6,response_type)
            if header is not None:msg+=pb_bytes(4,header)
            return pb_bytes(2,pb_bytes(2,msg))
        response_type=pb_one(request,8,0,0)
        if response_type not in (0,2):
            self.counts['weather_http_ciq_format_refused']+=1
            return reply(400),None
        snapshot=self.monitor.snapshot()
        if snapshot is None:
            self.counts['weather_http_source_unavailable']+=1
            return reply(300),None
        try:
            raw=weather_json(snapshot,self.definitions,self.epoch,*entry)
            body=binary_json(json.loads(raw) if response_type==0 else raw.decode('utf-8'))
            header=binary_json({'Content-Type':'application/json'}) if pb_one(request,6,0,0) else None
        except (ValueError,OverflowError,UnicodeError):
            self.counts['weather_http_invalid_requests']+=1
            return reply(400),None
        if len(body)>min(MAX_BODY,pb_one(request,5,0,MAX_BODY) or MAX_BODY):
            self.counts['weather_http_size_refusals']+=1
            return reply(402),None
        if pb_one(request,7,0,0):self.counts['weather_http_ciq_uncompressed_replies']+=1
        self.counts['weather_http_ciq_responses']+=1
        return reply(100,body,header,response_type),snapshot

    def raw_request(self,request):
        entry=self.endpoint(request)
        if entry is None:return None
        # No request body or multipart/encrypted request. Never propagate
        # authorization headers. Only recognize an optional gzip preference.
        if pb_one(request,3,0,0)!=1 or any(n in (4,7,8,11) for n,_,_ in protobuf_fields(request)):
            self.counts['weather_http_method_or_body_refused']+=1;return None
        accept_gzip=False
        for n,w,header in protobuf_fields(request):
            if n==5 and w==2 and pb_one(header,1,2,b'').lower()==b'accept-encoding':
                accept_gzip=b'gzip' in [part.strip().lower() for part in pb_one(header,2,2,b'').split(b',')]
        self.counts['weather_http_raw_requests']+=1
        snapshot=self.monitor.snapshot()
        def response(status,code=0,body=b'',item=None,compressed=False):
            data=pb_uint(1,status)
            if code:data+=pb_uint(2,code)
            if body:data+=pb_bytes(3,body)
            if item is not None:data+=pb_bytes(4,pb_uint(1,item)+pb_uint(2,len(self.items[item][0])))
            if status==100:data+=pb_bytes(5,pb_bytes(1,b'Content-Type')+pb_bytes(2,b'application/json'))
            if compressed:data+=pb_bytes(5,pb_bytes(1,b'Content-Encoding')+pb_bytes(2,b'gzip'))
            return pb_bytes(2,pb_bytes(6,data))
        if snapshot is None:
            self.counts['weather_http_source_unavailable']+=1
            return response(200),None
        try:body=weather_json(snapshot,self.definitions,self.epoch,*entry)
        except (ValueError,OverflowError):
            self.counts['weather_http_invalid_requests']+=1
            return response(200),None
        compressed=accept_gzip and not pb_one(request,6,0,0)
        if compressed:
            body=gzip.compress(body,mtime=0)
            self.counts['weather_http_raw_gzip_replies']+=1
        if len(body)>min(MAX_BODY,pb_one(request,2,0,MAX_BODY) or MAX_BODY):
            self.counts['weather_http_size_refusals']+=1
            return response(300),None
        self.expire()
        if pb_one(request,6,0,0):
            if len(self.items)>=3:
                self.counts['weather_http_busy']+=1
                return response(400),None
            self.next_id+=1
            self.items[self.next_id]=(body,snapshot,self.clock()+90)
            self.counts['weather_http_xfer_offered']+=1
            answer=response(100,200,item=self.next_id)
        else:answer=response(100,200,body,compressed=compressed)
        self.counts['weather_http_raw_responses']+=1
        return answer,snapshot
    def download(self,request):
        ident=pb_one(request,1,0);offset=pb_one(request,2,0);maximum=pb_one(request,3,0,200)
        if ident is None or offset is None or not 0<=ident<=0xffffffff or not 0<=offset<=0xffffffff or not maximum:return None
        self.expire()
        item=self.items.get(ident)
        data=b'';guard=None
        if item is None:status=2
        elif offset>=len(item[0]):status=3
        else:
            body,guard,_=item
            data=body[offset:offset+min(maximum,1024)]
            status=1
            self.counts['weather_http_xfer_reads']+=1
            if offset+len(data)==len(body):self.counts['weather_http_xfer_final_chunks']+=1
        result=pb_uint(1,status)+pb_uint(2,ident)+pb_uint(3,offset)
        if data:result+=pb_bytes(4,data)
        return pb_bytes(7,pb_bytes(2,result)),guard
