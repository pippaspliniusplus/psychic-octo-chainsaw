# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the opt-in Lomiri Weather GPS-location cache; send FIT message 128.
No weather API, live GPS request, Weather app settings writes or OAuth changes.
Explicit opt-in enables the watch weather service and cache-based location replies.
Observe credential service requests without issuing or modifying credentials.
See WEATHER.md for the source schema, wire references and limitations.
"""
import configparser
from contextlib import closing
import hashlib
import json
import math
import os
import sqlite3
import struct
import threading
import time
from collections import Counter,deque
from datetime import datetime
from pathlib import Path

from gfdi import RESPONSE,SYSTEM_EVENT,GDI_REQUEST,SYNCHRONIZATION
from weather_auth import WeatherAuth
from weather_http import WeatherHTTP
from weather_location import location_notification

REQUEST,DEFINITION,DATA=5014,5011,5012
DEVICE_SETTINGS=5026
# One setting: count=1, ordinal=7 WEATHER_CONDITIONS_ENABLED, size=1, true.
# The separate weather opt-in authorizes this watch setting. Do not copy the
# reference client's auto-upload, alerts, time or other setting changes.
ENABLE_WEATHER=bytes((1,7,1,1))
ACTIVATION_TIMEOUT=5
ACTIVATION_REPLY=('ack','nak','unsupported','decode-error','crc-error','length-error')
CAPABILITY=26
# Only diagnostic observations; never advertise services we cannot provide.
PEER_CAPABILITIES={'weather_peer_legacy':26,'weather_peer_ciq_http':10,
                   'weather_peer_raw_http':88,'weather_peer_oauth':77,
                   'weather_peer_oauth2':98,'weather_peer_generic_credentials':99,
                   'weather_peer_feature_exchange':95,'weather_peer_connect_server':97,
                   'weather_peer_location_update':65,'weather_peer_location_provider':84,
                   'weather_peer_time_request':71}

EPOCH=631065600
DB_NAME=hashlib.md5(b'weather.ubports',usedforsecurity=False).hexdigest()+'.sqlite'
MAX_AGE=2*3600
ISSUES=('cache-missing','settings-missing','current-location-disabled','cache-unreadable',
        'cache-format','cache-stale','location-mismatch','weather-unavailable')
# Lomiri's Open-Meteo icon names collapse several weather codes; do not infer
# intensity from translated condition descriptions or fabricate a sunny icon.
ICONS={'sun':0,'moon':0,'few_cloud_sun':1,'few_cloud_moon':1,'scattered_cloud':1,
       'cloud':22,'fog':8,'rain':3,'snow':4,'thunder':6,'shower':13,'showers':13}
# FIT profile weather_conditions 128. Fixed UTF-8 string length includes NUL.
# (field number, FIT base type, size)
# Distinct local IDs for current (0), hourly (1), daily (2).
# The cache preserves actual forecast timestamps. A compatibility mode on
# the wire can substitute the observation time for daily forecast records.
COMMON=((253,0x86,4),(0,0,1))
CURRENT_FIELDS=COMMON+((1,1,1),(2,0,1),(3,0x84,2),(4,0x84,2),
        (5,2,1),(6,1,1),(7,2,1),(8,7,48),(9,0x86,4),(10,0x85,4),
        (11,0x85,4),(13,1,1),(14,1,1))
HOURLY_FIELDS=COMMON+((1,1,1),(2,0,1),(3,0x84,2),(4,0x84,2),
                      (5,2,1),(6,1,1),(7,2,1))
DAILY_FIELDS=COMMON+((2,0,1),(3,0x84,2),(4,0x84,2),(5,2,1),(7,2,1),
                     (12,0,1),(13,1,1),(14,1,1))
DEFINITIONS=(CURRENT_FIELDS,HOURLY_FIELDS,DAILY_FIELDS)
def definition_payload(locals_used):
    return b''.join(struct.pack('<BBBHB',0x40|local,0,0,128,len(DEFINITIONS[local]))+
        b''.join(bytes([n,size,typ]) for n,typ,size in DEFINITIONS[local])
        for local in sorted(set(locals_used)))

DEFINITION_PAYLOAD=definition_payload(range(3))
FORMATS={0:'<B',1:'<b',2:'<B',0x84:'<H',0x85:'<i',0x86:'<I'}
REQUEST_INTERVAL=10
AUTO_INTERVAL=60
TEST_LOCATION_SETTLE=1.5 # experimental: allow the watch to apply the acknowledged location

class WeatherError(Exception):
    pass

def number(value,lo,hi):
    if isinstance(value,bool) or not isinstance(value,(int,float,str)):return None
    try:v=float(value)
    except (ValueError,TypeError,OverflowError):return None
    return v if math.isfinite(v) and lo<=v<=hi else None

def integer(value,lo,hi,invalid,scale=1):
    val=number(value,lo,hi)
    return invalid if val is None else round(val*scale)

def unix_time(value):
    v=number(value,EPOCH+1,EPOCH+0xfffffffe)
    return int(v) if v is not None else None

def mapping(value):
    return value if isinstance(value,dict) else {}

def coordinates(lat,lon):
    lat=number(lat,-90,90);lon=number(lon,-180,180)
    return (lat,lon) if lat is not None and lon is not None else None

def distance_km(a,b):
    # Great-circle separation, including crossing the date line.
    p,q=math.radians(a[0]),math.radians(b[0])
    x=math.sin((p-q)/2)**2+math.cos(p)*math.cos(q)*math.sin(math.radians(a[1]-b[1])/2)**2
    return 12742*math.asin(math.sqrt(min(1,max(0,x))))

def semicircle(v):
    if v is None:return 0x7fffffff
    return max(-0x80000000,min(0x7ffffffe,round(v*2**31/180)))

def location_string(value):
    if not isinstance(value,str):return bytes(48)
    clean=''.join(c for c in value if c.isprintable())
    raw=clean.encode('utf-8','replace')[:47].decode('utf-8','ignore').encode('utf-8')
    return raw.ljust(48,b'\0')

def fit_time(v):
    return v-EPOCH if v is not None and EPOCH<v<EPOCH+0xffffffff else 0xffffffff

def record(row,report,when,*,name='',coord=None,observed=None,day=None,limits=None):
    row=mapping(row);metric=mapping(row.get('metric'));limits=mapping(limits)
    temp=integer(metric.get('temp'),-100,100,127)
    feels=integer(metric.get('feels_like'),-100,100,127)
    low=integer(limits.get('tempMin',metric.get('tempMin')),-100,100,127)
    high=integer(limits.get('tempMax',metric.get('tempMax')),-100,100,127)
    if low!=127 and high!=127 and low>high:low=high=127
    precip=integer(row.get('precipProp'),0,100,255) if report==0 else integer(row.get('pop'),0,1,255,100)
    direction=integer(row.get('windDeg'),0,360,65535)
    if direction==360:direction=0
    wind=integer(row.get('windSpeed'),0,65.534,65535,1000)
    icon=row.get('icon')
    condition=ICONS.get(icon,255) if isinstance(icon,str) else 255
    values={253:fit_time(when),0:report,1:temp,2:condition,3:direction,4:wind,
            5:precip,6:feels,7:integer(row.get('humidity'),0,100,255),8:location_string(name),
            9:fit_time(observed),10:semicircle(coord[0] if coord else None),
            11:semicircle(coord[1] if coord else None),12:day if day is not None else 255,
            13:high,14:low}
    return bytes([report])+b''.join(values[n] if typ==7 else struct.pack(FORMATS[typ],values[n])
                                  for n,typ,_ in DEFINITIONS[report])

def parse_cache(payload,updated_ms,now):
    """Only supported post-6.1 Open-Meteo normalized cache; no unit guessing."""
    if not isinstance(payload,dict):raise WeatherError('cache-format')
    updated=number(updated_ms,0,1e15)
    if updated is None:raise WeatherError('cache-format')
    if not -300<=now-updated/1000<=MAX_AGE:raise WeatherError('cache-stale')
    loc=mapping(payload.get('location'));coord=mapping(loc.get('coord'))
    location=coordinates(coord.get('lat'),coord.get('lon'))
    days=payload.get('data')
    if not isinstance(days,list) or not days or len(days)>32:raise WeatherError('weather-unavailable')
    today=mapping(days[0]);current=mapping(today.get('current'))
    if current.get('service')!='openmeteo':raise WeatherError('cache-format')
    observed=unix_time(current.get('timestamp'))
    if observed is None or not -300<=now-observed<=MAX_AGE:raise WeatherError('cache-stale')
    grid=coordinates(current.get('coordLAT'),current.get('coordLON'))
    if not location or not grid or distance_km(location,grid)>50:raise WeatherError('location-mismatch')
    if number(mapping(current.get('metric')).get('temp'),-100,100) is None:raise WeatherError('weather-unavailable')
    # Daily labels are from the timestamps in the app, not fabricated dates.
    today_date=datetime.fromtimestamp(now).date()
    day_time=unix_time(today.get('timestamp'))
    limits=mapping(today.get('metric')) if day_time and datetime.fromtimestamp(day_time).date()==today_date else {}
    records=[record(current,0,observed,name=loc.get('name'),coord=grid,observed=observed,limits=limits)]
    hours={}
    daily={}
    for day in days:
        if not isinstance(day,dict):continue
        when=unix_time(day.get('timestamp'))
        if when:
            date=datetime.fromtimestamp(when).date()
            if 0<=(date-today_date).days<=4:
                metric=mapping(day.get('metric'))
                low=number(metric.get('tempMin'),-100,100);high=number(metric.get('tempMax'),-100,100)
                if low is not None and high is not None and low<=high:
                    daily[date]=record(day,2,when,day=(date.weekday()+1)%7)
        hourly=day.get('hourly')
        if not isinstance(hourly,list) or len(hourly)>48:continue
        for hour in hourly:
            if not isinstance(hour,dict):continue
            ts=unix_time(hour.get('timestamp'))
            if ts and now-3600<=ts<=now+12*3600 and number(mapping(hour.get('metric')).get('temp'),-100,100) is not None:
                hours[ts]=record(hour,1,ts)
    records.extend(hours[t] for t in sorted(hours)[:12])
    records.extend(daily[t] for t in sorted(daily)[:5])
    return (observed,tuple(records),min(len(hours),12),len(daily),location)

def fit_transfer(snapshot, hours, forecast_dates=True):
    """Select reports and validate record boundaries before any BLE write.
    Profile 128 forecast time is preserved by default. Some firmware may
    expect the older observation timestamp on every daily record instead.
    """
    observed, rows, available_hours, available_days = snapshot[:4]
    if not (0 <= hours <= available_hours <= 12 and 0 <= available_days <= 5 and
            len(rows)==1+available_hours+available_days):
        raise ValueError('weather record count')
    selected=rows[:1+hours]+rows[1+available_hours:]
    expected=(0,)+(1,)*hours+(2,)*available_days
    encoded=[]
    for row,local in zip(selected,expected):
        if (len(row)!=1+sum(size for _,_,size in DEFINITIONS[local]) or row[0]!=local
                or row[5]!=local):raise ValueError('weather record shape')
        ts=int.from_bytes(row[1:5],'little')
        if not 0<ts<0xffffffff:raise ValueError('weather timestamp')
        if local==2 and not forecast_dates:
            row=row[:1]+struct.pack('<I',fit_time(observed))+row[5:]
        encoded.append(row)
    return definition_payload(expected),tuple(encoded),len(set(expected))


def cache_paths(home=None):
    default_home=home is None
    home=Path(home or Path.home())
    dataroot=Path(os.environ.get('XDG_DATA_HOME') or home/'.local/share') if default_home else home/'.local/share'
    confroot=Path(os.environ.get('XDG_CONFIG_HOME') or home/'.config') if default_home else home/'.config'
    data=dataroot/'weather.ubports'
    return ([data/'Databases'/DB_NAME,data/'QML/OfflineStorage/Databases'/DB_NAME],
            [confroot/'weather.ubports'/'weather.ubports.conf',confroot/'weather.ubports.conf'])

def read_cache(home=None,now=None):
    now=time.time() if now is None else now
    dbs,configs=cache_paths(home)
    config=next((x for x in configs if x.is_file()),None)
    if config is None:raise WeatherError('settings-missing')
    settings=configparser.ConfigParser(interpolation=None)
    try:
        if config.stat().st_size>65536:raise WeatherError('cache-format')
        settings.read(config,encoding='utf-8')
        if not settings.getboolean('weatherSettings','detectCurrentLocation',fallback=False) or not settings.getboolean('weatherSettings','addedCurrentLocation',fallback=False):
            raise WeatherError('current-location-disabled')
    except (OSError,ValueError,configparser.Error):raise WeatherError('cache-format') from None
    db=next((x for x in dbs if x.is_file()),None)
    if db is None:raise WeatherError('cache-missing')
    # The Weather app inserts GPS location at index zero and keeps it there.
    # Never substitute a saved city, and never query all the other locations.
    try:
        if db.stat().st_size>16*1024**2:raise WeatherError('cache-format')
        with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=.1)) as conn:
            conn.execute('PRAGMA query_only=ON')
            conn.execute('PRAGMA trusted_schema=OFF')
            row=conn.execute('SELECT CASE WHEN length(data)<=1048576 THEN data ELSE NULL END,date FROM Locations ORDER BY id ASC LIMIT 1').fetchone()
        if not row or not isinstance(row[0],str):raise WeatherError('weather-unavailable')
        payload=json.loads(row[0])
    except (sqlite3.Error,OSError):raise WeatherError('cache-unreadable') from None
    except (ValueError,RecursionError):raise WeatherError('cache-format') from None
    return parse_cache(payload,row[1],now)

class WeatherMonitor:
    """Bounded local cache access off the Bluetooth/music/call thread."""
    def __init__(self,reader=read_cache,background=True):
        self.reader=reader
        self.lock=threading.Lock()
        self.stopped=threading.Event()
        self.wake=threading.Event()
        self.value=None
        self.issue='weather-unavailable'
        self.counts=Counter()
        self.thread=None
        if background:
            self.thread=threading.Thread(target=self.run,daemon=True,name='weather-cache')
            self.thread.start()
    def tick(self):
        try:value=self.reader();issue=None
        except WeatherError as e:value=None;issue=str(e) if str(e) in ISSUES else 'cache-format'
        except Exception:value=None;issue='cache-unreadable'
        with self.lock:
            if self.stopped.is_set():return
            self.value,self.issue=value,issue
            self.counts['weather_cache_checks']+=1
            self.counts['weather_cache_valid' if value else 'weather_cache_unavailable']+=1
    def run(self):
        while not self.stopped.is_set():
            self.wake.clear()
            self.tick()
            self.wake.wait(20)
    def snapshot(self):
        return self.snapshot_generation()[0]
    def snapshot_generation(self):
        with self.lock:
            value=self.value if self.value and -300<=time.time()-self.value[0]<=MAX_AGE else None
            return value,self.counts['weather_cache_checks']

    def status(self):
        with self.lock:
            return dict(self.counts,weather_source_available=self.value is not None and -300<=time.time()-self.value[0]<=MAX_AGE,
                        weather_source_issue=self.issue or ('cache-stale' if self.value and not -300<=time.time()-self.value[0]<=MAX_AGE else None))
    def close(self):
        self.stopped.set();self.wake.set()
        with self.lock:self.value=None

class WeatherTransfer:
    """One bounded FIT definition/data transfer, ACK driven. No file writes."""
    def __init__(self,session,monitor,enabled,clock=time.monotonic,request_only=False,proactive_location=lambda:False,forecast_dates=True):
        self.session=session;self.monitor=monitor;self.enabled=enabled;self.clock=clock
        self.test=None;self.test_deadline=None;self.test_source=None;self.test_location_settle_until=None
        self.request_only=request_only
        self.proactive_location=proactive_location
        self.forecast_dates=forecast_dates
        self.location_attempted=False;self.location_deadline=None
        self.events=deque(maxlen=128);self.event_origin=clock();self.source_seen=None
        self.peer=False;self.counts=Counter()
        self.waiting=None;self.deadline=0
        self.pending=[];self.snapshot=None;self.last_sent=None;self.last_attempt=-1e9
        self.requested=False;self.blocked=False
        self.request_hours=0;self.request_generation=0
        self.http=WeatherHTTP(monitor,DEFINITIONS,EPOCH,lambda:self.clock())
        self.auth=WeatherAuth(session,clock=lambda:self.clock(),http=self.http,event=self.event)
        self.last_state='waiting-peer'
        self.activation_state='not-sent'
        self.activation_reply=None
        self.activation_reply_shape=None
        self.capabilities_known=False
        self.peer_caps={key:False for key in PEER_CAPABILITIES}
    def event(self,label):
        # Fixed event labels only. No raw bytes, source times or locations.
        stamp=int(time.time()*1000)
        self.events.append(dict(event=label,utc_ms=stamp,
                                elapsed_ms=max(0,int((self.clock()-self.event_origin)*1000))))
        if self.test_active():
            fields={'activation-sent':'activation_sent_utc_ms','activation-ack':'activation_ack_utc_ms',
                    'sync-ready-ack':'sync_ready_ack_utc_ms','source-valid':'source_valid_utc_ms',
                    'location-push-sent':'location_sent_utc_ms','location-push-ack':'location_ack_utc_ms',
                    'test-location-settled':'location_settled_utc_ms','fit-request-received':'fit_request_utc_ms',
                    'fit-definition-sent':'definition_sent_utc_ms','fit-definition-ack':'definition_ack_utc_ms',
                    'fit-data-ack':'last_data_ack_utc_ms','fit-transfer-acknowledged':'fit_complete_utc_ms'}
            if label in fields:self.test[fields[label]]=stamp
            if label=='fit-data-sent':self.test.setdefault('first_data_sent_utc_ms',stamp)
    def start_test(self, report):
        # The runtime grants one explicit test on a fresh companion session.
        # This temporary override is never written to normal feature settings.
        self.test=report
        self.test.update(result='running',phase='activation',automatic_fit=True,forecast_dates=True,proactive_location=True)
        self.test_deadline=self.clock()+75
        self.event('test-started')

    def test_active(self):
        return self.test is not None and self.test.get('result')=='running'

    def finish_test(self,result,reason=None):
        if not self.test_active():return
        self.test_details()
        self.test.update(result=result,last_phase=self.test.get('phase'),phase='finished',finished_utc_ms=int(time.time()*1000))
        self.test_source=None
        if reason:self.test['reason']=reason
        self.event('test-'+result)

    def test_details(self):
        if self.test is None:return
        # Session-local counts (not cumulative across earlier experiments).
        for key in ('weather_definitions_sent','weather_definition_acks','weather_data_sent','weather_data_acks',
                    'weather_current_records','weather_hourly_records','weather_daily_records'):
            self.test[key]=self.counts[key]

    def push_location(self):
        # One opted-in notification per connection; not tracking, an actual
        # GPS fix, or an answer to a request that was never received.
        if (self.location_attempted or not (self.proactive_location() or self.test_active()) or
                not self.peer_caps['weather_peer_location_update'] or
                self.session.response_statuses.get(SYSTEM_EVENT)!=0):return False
        snapshot=self.monitor.snapshot()
        body=location_notification(snapshot)
        if body is None:return False
        self.location_attempted=True
        self.location_deadline=self.clock()+5
        self.counts['weather_location_push_sent']+=1
        self.event('location-push-sent')
        if self.test_active():
            self.test_source=snapshot
            self.test.update(phase='location',location='sent')
        self.session.send(GDI_REQUEST,struct.pack('<HIII',0x5741,0,len(body),len(body))+body)
        return True
    def location_ack(self,payload):
        if self.location_deadline is None:return False
        if len(payload)==3:ok=payload[2]==0
        elif len(payload)==11:
            ref,status,rid,at,kept,error=struct.unpack('<HBHIBB',payload)
            if rid!=0x5741 or at!=0:return False
            ok=status==kept==error==0
        else:ok=False
        self.location_deadline=None
        self.counts['weather_location_push_acks' if ok else 'weather_location_push_errors']+=1
        self.event('location-push-ack' if ok else 'location-push-rejected')
        if self.test_active():
            self.test['location']='acknowledged' if ok else 'rejected'
            if ok:self.test_location_settle_until=self.clock()+TEST_LOCATION_SETTLE
        return True
    def capabilities(self,caps):
        self.capabilities_known=True
        self.counts['weather_capability_messages']+=1
        self.event('capabilities-received')
        self.peer_caps={key:bool(len(caps)>bit//8 and caps[bit//8]&(1<<(bit%8)))
                        for key,bit in PEER_CAPABILITIES.items()}
        if self.peer_caps['weather_peer_legacy']:self.peer=True
    def begin_activation(self,defer=False,before_ready=False):
        if not self.enabled() or not self.peer or self.blocked or self.activation_state!='not-sent':
            return False
        if defer:
            if before_ready:self.counts['weather_activation_call_deferred']+=1
            return False
        # As in the reference initialization, issue the setting before
        # SYNC_READY when possible. Never block or retry on a live link.
        self.waiting=DEVICE_SETTINGS
        self.deadline=self.clock()+ACTIVATION_TIMEOUT
        self.activation_state='waiting'
        self.last_state='activating'
        self.counts['weather_activation_sent']+=1
        self.counts['weather_activation_before_ready' if before_ready else 'weather_activation_after_ready']+=1
        self.event('activation-sent')
        self.session.send(DEVICE_SETTINGS,ENABLE_WEATHER)
        self.deadline=self.clock()+ACTIVATION_TIMEOUT
        return True
    def fail_activation(self,state):
        self.activation_state=state
        self.event('activation-'+state)
        self.waiting=None
        # The device-setting response and the watch's explicit weather
        # request are independent. Never infer that the setting succeeded;
        # only an opted-in, well-formed 5014 can authorize request-only FIT.
        # No second setting write or unsolicited forecast in this mode.
        if state=='disabled':
            self.requested=False
            self.blocked=True
            self.last_state='disabled'
        else:
            self.last_state='waiting-request'
    def activation_ack(self,payload):
        if self.waiting!=DEVICE_SETTINGS or self.activation_state!='waiting':
            self.counts['weather_activation_unmatched_acks']+=1
            return
        if not self.enabled():
            self.fail_activation('disabled')
            return
        # Community generic status parser reads the reference and status,
        # without an exact-length constraint. Do not interpret undocumented
        # trailing bytes as proof the setting was applied; classify structure
        # only, never export the raw packet.
        size=len(payload)
        self.activation_reply_shape=('reference-only' if size==2 else 'generic' if size==3 else
                                     'extended-4' if size==4 else 'extended-5' if size==5 else 'extended-6-plus')
        if size<3:
            self.activation_reply='unexpected-format'
            self.counts['weather_activation_bad_acks']+=1
            self.fail_activation('unexpected-reply')
            return
        code=payload[2]
        self.activation_reply=ACTIVATION_REPLY[code] if code<len(ACTIVATION_REPLY) else 'unknown-status'
        if size>3:self.counts['weather_activation_extended_replies']+=1
        if size==4:self.counts['weather_activation_extension_zero' if payload[3]==0 else 'weather_activation_extension_nonzero']+=1
        if code!=0:
            self.counts['weather_activation_rejected']+=1
            self.fail_activation('rejected')
            return
        # Hardware 0.49.4 repeatedly returned status=0, extension=0.
        # Permit a bounded automatic push only for this exact form.
        if size>3 and not (size==4 and payload[3]==0):
            self.fail_activation('extended-reply')
            return
        if size==4:self.counts['weather_activation_zero_extension_accepted']+=1
        self.activation_state='acknowledged'
        self.counts['weather_activation_acks']+=1
        self.waiting=None
        self.last_state='waiting-source'
        self.event('activation-ack')

    def close(self):
        self.finish_test('cancelled','link-closed')
        self.pending=[];self.snapshot=None;self.waiting=None;self.last_sent=None;self.location_deadline=None
        self.auth.close()
        self.monitor.close()
    def abort(self,status,block=True):
        self.pending=[];self.snapshot=None;self.waiting=None
        self.blocked=block
        self.requested=False
        self.last_state=status
        self.counts['weather_transfers_failed']+=1
        self.event('fit-'+status)
        if self.test_active():
            self.test['fit']=status
            self.finish_test('cancelled' if status=='disabled' else 'failed',status)
    def handle(self,kind,payload,compact):
        if self.enabled() and kind in (5052,SYNCHRONIZATION):self.event('time-request-received' if kind==5052 else 'sync-request-received')
        if self.enabled() and kind==RESPONSE and len(payload)>=2:
            ref=int.from_bytes(payload[:2],'little')
            if ref==GDI_REQUEST and self.location_ack(payload):return True
            if ref==SYSTEM_EVENT and len(payload)>=3:self.event('sync-ready-ack' if payload[2]==0 else 'sync-ready-rejected')
        if self.enabled() and self.auth.handle(kind,payload,compact):return True
        if kind==REQUEST:
            # 1-byte format, two 32-bit coordinates, 1-byte requested hours.
            if len(payload)!=10 or not self.enabled():
                self.session.ack(kind,compact,status=5 if len(payload)!=10 else 2)
                self.counts['weather_requests_refused']+=1
                self.event('fit-request-refused')
            else:
                self.peer=True
                self.counts['weather_requests_received']+=1
                self.event('fit-request-received')
                self.counts['weather_request_format_zero' if payload[0]==0 else 'weather_request_format_one' if payload[0]==1 else 'weather_request_format_other']+=1
                if self.blocked:
                    self.counts['weather_requests_refused']+=1
                    self.event('fit-request-refused')
                    self.session.ack(kind,compact,status=2)
                    return True
                # Latest request wins, but flood traffic cannot postpone the
                # pending cache check or create more than one queued transfer.
                if self.requested:self.counts['weather_requests_coalesced']+=1
                else:
                    self.request_generation=self.monitor.snapshot_generation()[1]+1
                    self.monitor.wake.set()
                    self.requested=True
                self.request_hours=min(12,payload[-1])
                # Format and coordinates have undocumented semantics; do not
                # use coordinates to locate the user or export either field.
                self.counts['weather_requests_zero_hours' if payload[-1]==0 else 'weather_requests_hourly']+=1
                if payload[-1]>12:self.counts['weather_requests_hours_capped']+=1
                self.session.ack(kind,compact)
                self.counts['weather_requests_accepted']+=1
                self.event('fit-request-accepted')
            return True
        if kind==RESPONSE and len(payload)>=2 and int.from_bytes(payload[:2],'little')==DEVICE_SETTINGS:
            self.activation_ack(payload)
            return True
        if kind==RESPONSE and len(payload)>=2 and int.from_bytes(payload[:2],'little') in (DEFINITION,DATA):
            ref=int.from_bytes(payload[:2],'little')
            if ref!=self.waiting:
                self.counts['weather_unmatched_acks']+=1
                return True
            if not self.enabled():
                self.abort('disabled')
            elif len(payload)!=4 or payload[2:]!=b'\0\0':
                self.counts['weather_definition_errors' if ref==DEFINITION else 'weather_data_errors']+=1
                self.abort('rejected')
            else:
                self.counts['weather_definition_acks' if ref==DEFINITION else 'weather_data_acks']+=1
                self.event('fit-definition-ack' if ref==DEFINITION else 'fit-data-ack')
                self.waiting=None
                if ref==DATA and not self.pending:
                    self.counts['weather_transfers_completed']+=1
                    self.event('fit-transfer-acknowledged')
                    self.last_sent=self.snapshot
                    self.snapshot=None
                    self.last_state='acknowledged'
                    if self.test_active():
                        self.test['fit']='acknowledged'
                        self.finish_test('acknowledged')
            return True
        return False
    def tick(self,defer=False):
        if not self.enabled():
            self.finish_test('cancelled','settings-changed')
            if self.waiting==DEVICE_SETTINGS:self.fail_activation('disabled')
            elif self.waiting or self.pending:self.abort('disabled')
            self.activation_state='disabled'
            self.last_state='disabled'
            self.requested=False;self.location_deadline=None;self.auth.close()
            return
        now=self.clock()
        if self.test_active() and now>=self.test_deadline:
            if self.test.get('location')=='sent':self.test['location']='timeout'
            if self.test.get('fit')=='sending':self.test['fit']='timeout'
            self.finish_test('failed','test-timeout')
            if self.waiting in (DEFINITION,DATA) or self.pending:self.abort('timeout')
            self.location_deadline=None
            return
        available=self.monitor.snapshot() is not None
        if available!=self.source_seen:
            self.source_seen=available;self.event('source-valid' if available else 'source-unavailable')
        if self.location_deadline is not None:
            if now<self.location_deadline:return
            self.location_deadline=None
            self.counts['weather_location_push_timeouts']+=1;self.event('location-push-timeout')
            if self.test_active():self.test['location']='timeout'
        http_pending=self.auth.outgoing is not None
        fit_pending=bool(self.pending or self.waiting in (DEFINITION,DATA))
        self.auth.tick(defer=defer or fit_pending)
        if http_pending and not fit_pending:return
        if self.blocked:return
        if self.waiting is not None:
            if now>=self.deadline:
                if self.waiting==DEVICE_SETTINGS:
                    self.counts['weather_activation_timeouts']+=1
                    self.fail_activation('timeout')
                else:
                    self.counts['weather_ack_timeouts']+=1
                    self.abort('timeout')
            return
        if defer:return
        # Generic ACK or the observed four-byte all-zero form permits the
        # existing automatic weather path. Otherwise require a real request.
        if self.activation_state=='not-sent':
            if not self.begin_activation():self.last_state='waiting-peer'
            return
        if self.activation_state in ('waiting','disabled'):return
        if self.test_active():
            if self.activation_state!='acknowledged':
                self.finish_test('failed','activation-failed')
                return
            ready=self.session.response_statuses.get(SYSTEM_EVENT)
            if ready is None:
                self.test['phase']='sync-ready'
                return
            if ready!=0:
                self.finish_test('failed','sync-ready-rejected')
                return
            if not available:
                self.test['phase']='source'
                if self.pending:self.abort('source-changed')
                return
            if self.test_location_settle_until is not None:
                if now<self.test_location_settle_until:
                    self.test['phase']='location-settle'
                    return
                self.test_location_settle_until=None
                self.event('test-location-settled')
            # Explicit one-shot test permits location even if the ordinary
            # proactive setting is off. Try FIT even if location fails;
            # separate outcomes avoid treating either ACK as a display proof.
            if not self.pending and not self.location_attempted:
                if not self.peer_caps['weather_peer_location_update']:
                    self.test['location']='unsupported'
                elif self.push_location():return
                else:self.test['location']='unavailable'
            if self.test_source is not None and self.monitor.snapshot()!=self.test_source:
                self.abort('source-changed')
                return
            self.test['phase']='fit'
        request_only=(self.request_only and not self.test_active()) or self.activation_state!='acknowledged'
        if not self.test_active() and not self.pending and not self.requested and self.push_location():return
        if self.pending:
            # Revalidate opt-in and freshness; no further sends after revoke.
            value=self.monitor.snapshot()
            if value is None or value!=self.snapshot:
                self.abort('source-changed')
                return
            body=self.pending.pop(0)
            self.waiting=DATA;self.deadline=now+5
            self.event('fit-data-sent')
            self.session.send(DATA,body)
            self.deadline=self.clock()+5
            self.counts['weather_data_sent']+=1
            return
        if request_only and not self.requested:
            if self.last_state!='acknowledged':self.last_state='waiting-request'
            return
        if not self.peer:
            self.last_state='waiting-peer'
            return
        value,generation=self.monitor.snapshot_generation()
        if self.requested and generation<self.request_generation:
            self.last_state='waiting-cache'
            return
        if value is None:
            self.last_state='waiting-source'
            return
        if now-self.last_attempt<(REQUEST_INTERVAL if self.requested else AUTO_INTERVAL):
            if self.requested:self.last_state='request-queued'
            return
        if value==self.last_sent and not self.requested:return
        requested=self.requested
        hours=min(value[2],self.request_hours) if requested else value[2]
        try:definitions,rows,definition_count=fit_transfer(value,hours,self.forecast_dates or self.test_active())
        except (ValueError,TypeError,IndexError,struct.error):
            self.counts['weather_fit_validation_errors']+=1
            self.abort('rejected');return
        self.snapshot=value;self.last_attempt=now;self.requested=False
        self.counts['weather_request_transfers' if requested else 'weather_automatic_transfers']+=1
        if self.activation_state!='acknowledged':self.counts['weather_activation_request_fallbacks']+=1
        self.event('fit-request-transfer' if requested else 'fit-automatic-transfer')
        # FIT records must remain intact. Conservative 220-byte body chunks
        # bound the time spent sending before the next call priority check.
        chunk=b''
        for item in rows:
            if chunk and len(chunk)+len(item)>220:
                self.pending.append(chunk);chunk=b''
            chunk+=item
        if chunk:self.pending.append(chunk)
        self.waiting=DEFINITION;self.deadline=now+5
        self.last_state='sending'
        if self.test_active():self.test.update(phase='fit',fit='sending')
        self.counts['weather_definitions_sent']+=1
        self.counts['weather_definition_records']+=definition_count
        self.counts['weather_current_records']+=1
        self.counts['weather_hourly_records']+=hours
        self.counts['weather_daily_records']+=value[3]
        self.event('fit-definition-sent')
        self.session.send(DEFINITION,definitions)
        self.deadline=self.clock()+5
    def status(self):
        ready=self.session.response_statuses.get(SYSTEM_EVENT)
        result=dict(self.counts,weather_peer=self.peer,weather_transfer_state=self.last_state,
                    weather_request_only=self.request_only,weather_fit_forecast_dates=self.forecast_dates,
                    weather_proactive_location=self.proactive_location(),weather_events=[dict(e,session=0) for e in self.events],
                    weather_activation_state=self.activation_state,
                    weather_sync_ready_state='not-observed' if ready is None else 'acknowledged' if ready==0 else 'rejected',
                    weather_peer_capabilities_known=self.capabilities_known,
                    **self.peer_caps,**self.monitor.status(),**self.auth.status())
        if self.test_active():self.test_details()
        if self.test is not None:result['weather_test']=dict(self.test)
        if self.activation_reply is not None:result['weather_activation_reply']=self.activation_reply
        if self.activation_reply_shape is not None:result['weather_activation_reply_shape']=self.activation_reply_shape
        return result
