# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic Weather app cache and Garmin transfer regression tests."""
import json
import sqlite3
import struct
import time
import unittest
from contextlib import closing,contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from test_ble import Peer
from test_v046 import Media
from test_v048 import Phone
from calls import CallMonitor
from companion import CompanionSession,MUSIC_CONFIGURATION,MUSIC_COMMAND,MUSIC_UPDATE
from companion_runtime import CompanionRuntime
import gfdi as g
import weather as w
import diagnostics,mobile,oecommon

def fixture(now):
    midnight=int(datetime.fromtimestamp(now).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    hours=[dict(timestamp=now+n*3600,metric=dict(temp=-2+n),pop=.35,icon='snow',windSpeed=3) for n in range(13)]
    days=[dict(timestamp=midnight+n*86400,metric=dict(tempMin=-4,tempMax=3),pop=.4,icon='cloud',hourly=hours if n==0 else []) for n in range(5)]
    days[0]['current']=dict(service='openmeteo',timestamp=now,coordLAT=48,coordLON=9,
                            metric=dict(temp=-2,feels_like=-6),humidity=82,windSpeed=3.25,windDeg=180,precipProp=35,icon='snow')
    return dict(location=dict(name='Synthetic city',coord=dict(lat=48,lon=9)),data=days)

def decode_definitions(raw):
    # Independent decoder: verify FIT local-header, global message, size and
    # base type. Reject duplicate local definitions and duplicate fields.
    result={}
    pos=0
    while pos<len(raw):
        header,reserved,arch,global_id,count=struct.unpack_from('<BBBHB',raw,pos)
        assert header in (64,65,66) and reserved==arch==0 and global_id==128
        pos+=6
        local=header&15
        assert local not in result
        fields=[]
        for _ in range(count):
            n,size,typ=struct.unpack_from('BBB',raw,pos);pos+=3
            assert n not in [f[0] for f in fields]
            fields.append((n,size,typ))
        result[local]=fields
    assert pos==len(raw)
    return result

def decode_record(raw):
    fields=decode_definitions(w.DEFINITION_PAYLOAD)[raw[0]]
    out={};pos=1
    formats={0:'B',1:'b',2:'B',132:'H',133:'i',134:'I'}
    for n,size,typ in fields:
        out[n]=raw[pos:pos+size] if typ==7 else struct.unpack('<'+formats[typ],raw[pos:pos+size])[0]
        pos+=size
    assert pos==len(raw)
    return out

class Cache(unittest.TestCase):
    def setUp(self):
        self.now=int(time.time())
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.db=w.cache_paths(self.home)[0][0]
        self.cfg=w.cache_paths(self.home)[1][0]
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text('[weatherSettings]\ndetectCurrentLocation=true\naddedCurrentLocation=true\n')
        self.db.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('CREATE TABLE Locations(id INTEGER PRIMARY KEY AUTOINCREMENT,data TEXT,date TEXT)')
            db.execute('INSERT INTO Locations VALUES(0,?,?)',(json.dumps(fixture(self.now)),str(self.now*1000)))
            saved=fixture(self.now);saved['location']['name']='Saved city must not be used'
            db.execute('INSERT INTO Locations VALUES(1,?,?)',(json.dumps(saved),str(self.now*1000)))
            db.commit()
    def read(self):return w.read_cache(self.home,self.now)
    def replace(self,payload,age=0):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('UPDATE Locations SET data=?,date=? WHERE id=0',(json.dumps(payload),str((self.now-age)*1000)))
            db.commit()
    def test_read_only_current_cache(self):
        before=self.db.read_bytes()
        observed,records,hours,days,location=self.read()
        self.assertEqual(location,(48,9))
        self.assertEqual(observed,self.now)
        self.assertEqual((hours,days),(12,5))
        self.assertEqual(len(records),18)
        self.assertIn(b'Synthetic city',records[0])
        self.assertNotIn(b'Saved city',b''.join(records))
        self.assertEqual(before,self.db.read_bytes())
        self.assertEqual([x[5] for x in records],[0]+[1]*12+[2]*5)
    def test_fit_definition_lengths_and_exact_units(self):
        _,records,_,_,_=self.read()
        definitions=decode_definitions(w.DEFINITION_PAYLOAD)
        self.assertEqual(set(definitions),{0,1,2})
        self.assertEqual([x[0] for x in records],[0]+[1]*12+[2]*5)
        self.assertEqual([set(n for n,_,_ in definitions[k]) for k in range(3)],
            [{253,0,1,2,3,4,5,6,7,8,9,10,11,13,14},
             {253,0,1,2,3,4,5,6,7},{253,0,2,3,4,5,7,12,13,14}])
        v=decode_record(records[0])
        self.assertEqual([v[n] for n in (253,0,1,2,3,4,5,6,7)],
            [self.now-w.EPOCH,0,-2,4,180,3250,35,-6,82])
        self.assertEqual([v[n] for n in (9,10,11,13,14)],
            [self.now-w.EPOCH,w.semicircle(48),w.semicircle(9),3,-4])
        hour=decode_record(records[1])
        self.assertEqual(hour[5],35)
        self.assertEqual(hour[6],127)
        self.assertEqual(hour[7],255)
        daily=[decode_record(r) for r in records[-5:]]
        self.assertEqual([r[253] for r in daily],[d['timestamp']-w.EPOCH for d in fixture(self.now)['data']])
        dow=(datetime.fromtimestamp(self.now).weekday()+1)%7
        self.assertEqual([r[12] for r in daily],[(dow+i)%7 for i in range(5)])
        self.assertEqual([(r[13],r[14]) for r in daily],[(3,-4)]*5)
    def test_missing_optional_values_not_fabricated(self):
        f=fixture(self.now)
        f['data'][0]['current'].update(icon='unknown',humidity=-255,windSpeed=None,windDeg=None,precipProp=-255)
        f['data'][0]['current']['metric'].pop('feels_like')
        self.replace(f)
        row=self.read()[1][0]
        self.assertEqual([decode_record(row)[n] for n in (2,3,4,5,6,7)],[255,65535,65535,255,127,255])
        self.assertEqual(len(w.location_string('£'*99)),48)
        w.location_string('£'*99).rstrip(b'\0').decode('utf8')
    def test_refuse_disabled_gps_or_stale_without_saved_city_fallback(self):
        for text in ('[weatherSettings]\ndetectCurrentLocation=false\naddedCurrentLocation=true\n','[weatherSettings]\ndetectCurrentLocation=true\naddedCurrentLocation=false\n'):
            self.cfg.write_text(text)
            with self.assertRaisesRegex(w.WeatherError,'current-location-disabled'):self.read()
        self.cfg.write_text('[weatherSettings]\ndetectCurrentLocation=true\naddedCurrentLocation=true\n')
        self.replace(fixture(self.now),age=w.MAX_AGE+1)
        with self.assertRaisesRegex(w.WeatherError,'cache-stale'):self.read()
    def test_refuse_wrong_location_and_invalid_temperature(self):
        f=fixture(self.now);f['data'][0]['current']['coordLAT']=0;self.replace(f)
        with self.assertRaisesRegex(w.WeatherError,'location-mismatch'):self.read()
        f=fixture(self.now);f['data'][0]['current']['metric']['temp']=-255;self.replace(f)
        with self.assertRaisesRegex(w.WeatherError,'weather-unavailable'):self.read()
    def test_stale_observation_not_refreshed_by_storage_date(self):
        f=fixture(self.now);f['data'][0]['current']['timestamp']-=w.MAX_AGE+1;self.replace(f)
        with self.assertRaisesRegex(w.WeatherError,'cache-stale'):self.read()
    def test_no_cache_or_unknown_schema(self):
        self.db.unlink()
        with self.assertRaisesRegex(w.WeatherError,'cache-missing'):self.read()
        self.db.touch()
        with self.assertRaisesRegex(w.WeatherError,'cache-unreadable'):self.read()

class Transfer(unittest.TestCase):
    def setUp(self):
        now=int(time.time())
        self.value=w.parse_cache(fixture(now),now*1000,now)
        self.monitor=w.WeatherMonitor(reader=lambda:self.value,background=False)
        self.monitor.tick()
        self.opt=True
        self.peer=Peer()
        self.peer.check_link=lambda:None
        self.session=CompanionSession(self.peer,42,Media(),weather_monitor=self.monitor,weather_enabled=lambda:self.opt)
        self.session.initialize(query_types=False)
        self.clock=[100.]
        self.transfer=self.session.weather
        self.transfer.clock=lambda:self.clock[0]
    def weather_frames(self):return [(k,b) for k,b,_ in self.peer.sent if k in (w.DEFINITION,w.DATA)]
    def cap(self):self.session.unsolicited(5050,b'\x04\x00\x00\x00\x04',None)
    def ack(self,kind,status=0,applied=0):
        self.session.unsolicited(g.RESPONSE,struct.pack('<HBB',kind,status,applied),None)
    def activation_frames(self):return [(k,b) for k,b,_ in self.peer.sent if k==w.DEVICE_SETTINGS]
    def activation_ack(self,code=0):
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',w.DEVICE_SETTINGS,code),None)
    def activate(self):
        self.transfer.tick()
        self.assertEqual(self.activation_frames(),[(5026,b'\x01\x07\x01\x01')])
        self.assertEqual(self.transfer.activation_state,'waiting')
        self.activation_ack()
        self.assertEqual(self.transfer.activation_state,'acknowledged')

    def test_capability_gate_and_disabled_unchanged(self):
        self.transfer.tick();self.assertEqual(self.weather_frames(),[])
        caps=bytearray(MUSIC_CONFIGURATION[1:]);caps.extend(b'\0'*(12-len(caps)))
        for bit in (10,26,84,88,95):caps[bit//8]|=1<<(bit%8)
        self.assertIn((5050,bytes([len(caps)])+caps,None),self.peer.sent)
        p=Peer();s=CompanionSession(p,42,Media());s.initialize(query_types=False)
        self.assertIn((5050,MUSIC_CONFIGURATION,None),p.sent)
        s.unsolicited(w.REQUEST,bytes(10),None)
        self.assertIn((g.RESPONSE,struct.pack('<HB',w.REQUEST,2),None),p.sent)
    def test_weather_activation_exact_setting_and_gate(self):
        self.cap()
        self.assertTrue(self.transfer.begin_activation(before_ready=True))
        self.assertEqual(self.activation_frames(),[(5026,b'\x01\x07\x01\x01')])
        self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.assertFalse(self.transfer.begin_activation())
        # An application data ACK cannot activate the setting.
        self.ack(w.DATA)
        self.assertEqual(self.transfer.activation_state,'waiting')
        self.activation_ack()
        self.transfer.tick()
        self.assertEqual(self.weather_frames(),[(w.DEFINITION,w.DEFINITION_PAYLOAD)])
        report=diagnostics.companion_report(self.session.status())
        self.assertEqual(report['weather_activation_state'],'acknowledged')
        self.assertEqual(report['weather_activation_reply'],'ack')
        self.assertEqual(report['weather_activation_before_ready'],1)
        self.assertEqual(report['weather_activation_acks'],1)
        self.assertEqual(report['weather_activation_sent'],1)

    def request(self,hours=3):
        self.session.unsolicited(w.REQUEST,bytes(9)+bytes([hours]),None)

    def complete_request_only(self):
        self.monitor.tick()
        self.transfer.tick()
        self.assertEqual(self.weather_frames()[-1],(w.DEFINITION,w.DEFINITION_PAYLOAD))
        self.ack(w.DEFINITION)
        while self.transfer.pending:
            self.transfer.tick()
            self.ack(w.DATA)
        self.assertEqual(self.transfer.last_state,'acknowledged')
        self.assertEqual(self.transfer.counts['weather_activation_request_fallbacks'],1)
        self.assertEqual(self.transfer.counts['weather_transfers_completed'],1)
        self.assertEqual(self.transfer.counts['weather_automatic_transfers'],0)
        frames=self.weather_frames()
        self.clock[0]+=w.AUTO_INTERVAL+1
        self.transfer.tick()
        self.assertEqual(self.weather_frames(),frames)
        self.assertEqual(len(self.activation_frames()),1)

    def test_activation_rejected_allow_only_explicit_request(self):
        self.cap();self.transfer.tick();self.activation_ack(2)
        self.clock[0]+=100
        self.transfer.tick()
        self.assertEqual(self.activation_frames(),[(5026,b'\x01\x07\x01\x01')])
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.transfer.activation_state,'rejected')
        self.assertEqual(self.transfer.activation_reply,'unsupported')
        self.assertEqual(self.transfer.last_state,'waiting-request')
        self.request()
        self.assertEqual(self.transfer.counts['weather_requests_accepted'],1)
        self.assertIn((g.RESPONSE,struct.pack('<HB',w.REQUEST,0),None),self.peer.sent)
        self.session.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(self.session.media.actions,[1])
        self.complete_request_only()
        self.assertEqual(self.transfer.activation_state,'rejected')

    def test_activation_extended_nonzero_ack_accept_requests_not_automatic(self):
        self.cap();self.transfer.tick()
        self.ack(w.DEVICE_SETTINGS,applied=1)
        self.assertEqual(self.transfer.activation_state,'extended-reply')
        self.assertEqual(self.transfer.activation_reply,'ack')
        self.assertEqual(self.transfer.activation_reply_shape,'extended-4')
        self.assertEqual(self.transfer.counts['weather_activation_extended_replies'],1)
        self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.request()
        self.complete_request_only()
        report=diagnostics.companion_report(self.session.status())
        self.assertEqual(report['weather_activation_state'],'extended-reply')
        self.assertEqual(report['weather_activation_reply_shape'],'extended-4')
        self.assertEqual(report['weather_requests_accepted'],1)
        self.assertEqual(report['weather_activation_request_fallbacks'],1)
        self.assertEqual(report['weather_activation_extended_replies'],1)
        self.assertNotIn('weather_activation_acks',report)

    def test_extended_status_rejection_is_not_ack(self):
        self.cap();self.transfer.tick()
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',w.DEVICE_SETTINGS,2)+b'private',None)
        self.assertEqual(self.transfer.activation_state,'rejected')
        self.assertEqual(self.transfer.activation_reply,'unsupported')
        self.assertEqual(self.transfer.activation_reply_shape,'extended-6-plus')
        self.assertEqual(self.weather_frames(),[])
        self.request()
        self.complete_request_only()
        self.assertNotIn('private',json.dumps(diagnostics.companion_report(self.session.status())))

    def test_activation_unexpected_reply_preserves_queued_request(self):
        self.cap();self.transfer.tick()
        self.request()
        self.session.unsolicited(g.RESPONSE,struct.pack('<H',w.DEVICE_SETTINGS),None)
        self.assertEqual(self.transfer.activation_state,'unexpected-reply')
        self.assertEqual(self.transfer.activation_reply,'unexpected-format')
        self.assertEqual(self.transfer.activation_reply_shape,'reference-only')
        self.assertEqual(self.transfer.counts['weather_activation_bad_acks'],1)
        self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.complete_request_only()

    def test_activation_timeout_late_ack_still_requests_only(self):
        self.cap();self.transfer.tick()
        self.clock[0]+=w.ACTIVATION_TIMEOUT+1
        self.transfer.tick()
        self.assertEqual(self.transfer.activation_state,'timeout')
        self.assertEqual(self.transfer.counts['weather_activation_timeouts'],1)
        self.activation_ack();self.transfer.tick()
        self.assertEqual(self.transfer.counts['weather_activation_unmatched_acks'],1)
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(len(self.activation_frames()),1)
        self.request()
        self.complete_request_only()
        self.assertEqual(self.transfer.activation_state,'timeout')

    def test_request_only_respects_disable_and_malformed_requests(self):
        self.cap();self.transfer.tick();self.ack(w.DEVICE_SETTINGS,applied=1)
        self.session.unsolicited(w.REQUEST,bytes(9),None)
        self.monitor.tick();self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.request()
        self.opt=False;self.monitor.tick();self.transfer.tick()
        self.request()
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.transfer.counts['weather_requests_refused'],2)
        self.assertEqual(self.transfer.last_state,'disabled')

    def test_request_only_respects_call_priority_and_fit_rejection(self):
        self.cap();self.transfer.tick();self.ack(w.DEVICE_SETTINGS,applied=1)
        self.request();self.monitor.tick();self.transfer.tick(defer=True)
        self.assertEqual(self.weather_frames(),[])
        self.transfer.tick();self.ack(w.DEFINITION,0,1)
        self.assertEqual(self.transfer.last_state,'rejected')
        self.request();self.monitor.tick();self.clock[0]+=100;self.transfer.tick()
        self.assertEqual(len(self.weather_frames()),1)
        self.assertEqual(self.transfer.counts['weather_requests_refused'],1)

    def test_activation_revoked_while_waiting(self):
        self.cap();self.transfer.tick()
        self.opt=False;self.activation_ack()
        self.transfer.tick()
        self.assertEqual(self.transfer.activation_state,'disabled')
        self.assertEqual(self.transfer.last_state,'disabled')
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(len(self.activation_frames()),1)

    def test_activation_initial_defer_and_disabled(self):
        self.cap()
        self.assertFalse(self.transfer.begin_activation(defer=True,before_ready=True))
        self.assertEqual(self.transfer.counts['weather_activation_call_deferred'],1)
        self.assertEqual(self.activation_frames(),[])
        self.opt=False
        self.assertFalse(self.transfer.begin_activation())
        self.transfer.tick()
        self.assertEqual(self.activation_frames(),[])
        self.assertEqual(self.weather_frames(),[])

    def test_peer_weather_capabilities_and_ready_status(self):
        caps=bytearray(13)
        for bit in (10,26,65,77,88,95,98,99):caps[bit//8]|=1<<(bit%8)
        self.session.unsolicited(5050,bytes([len(caps)])+caps,None)
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',g.SYSTEM_EVENT,0),None)
        report=diagnostics.companion_report(self.session.status())
        for key in ('weather_peer_capabilities_known','weather_peer_legacy','weather_peer_ciq_http','weather_peer_raw_http','weather_peer_oauth','weather_peer_oauth2','weather_peer_generic_credentials','weather_peer_feature_exchange','weather_peer_location_update'):
            self.assertTrue(report[key],key)
        for key in ('weather_peer_connect_server','weather_peer_location_provider','weather_peer_time_request'):
            self.assertFalse(report[key],key)
        self.assertEqual(report['weather_sync_ready_state'],'acknowledged')
        # Reject arbitrary extra values; no raw capability bytes or data.
        st=self.session.status()
        st.update(weather_activation_state='private',weather_activation_reply='private',weather_activation_reply_shape='private',weather_sync_ready_state='private',weather_peer_oauth='secret',weather_raw_caps='private')
        clean=diagnostics.companion_report(st)
        for key in ('weather_activation_state','weather_activation_reply','weather_activation_reply_shape','weather_sync_ready_state','weather_peer_oauth','weather_raw_caps'):self.assertNotIn(key,clean)

    def test_runtime_weather_setting_precedes_sync_ready(self):
        cfg=dict(device='watch',weather=True,weather_request_only=False)
        reports=[]
        peer=Peer();peer.check_link=lambda:None
        peer.queue.clear()
        peer.push(5024,struct.pack('<HHIHH',112,123,456,100,512),128|3)
        peer.push(5050,b'\x04\0\0\0\x04',128|4)
        orig=peer.send
        def respond(frame):
            before=len(peer.sent);orig(frame)
            for k,_,_ in peer.sent[before:]:
                if k in (w.DEVICE_SETTINGS,g.SYSTEM_EVENT):
                    peer.push(g.RESPONSE,struct.pack('<HB',k,0))
        peer.send=respond
        class B:
            @contextmanager
            def connect(self,*args,**kwargs):yield peer
        runtime=CompanionRuntime(reports.append,lambda:cfg,lambda:123)
        with patch('companion_runtime.WeatherMonitor',return_value=self.monitor):
            runtime.step(B(),{'watch':{}},cfg)
            sent=[k for k,_,_ in peer.sent]
            self.assertIn(w.DEVICE_SETTINGS,sent)
            self.assertIn(g.SYSTEM_EVENT,sent)
            self.assertLess(sent.index(w.DEVICE_SETTINGS),sent.index(g.SYSTEM_EVENT))
            self.assertLess(sent.index(g.SYSTEM_EVENT),sent.index(w.DEFINITION))
            self.assertEqual(reports[-1]['state'],'connected')
            self.assertEqual(reports[-1]['weather_activation_state'],'acknowledged')
            self.assertEqual(reports[-1]['weather_sync_ready_state'],'acknowledged')
            runtime.close()

    def test_full_acknowledged_transfer_and_no_replay(self):
        self.cap();self.activate();self.transfer.tick()
        self.assertEqual(self.weather_frames(),[(w.DEFINITION,w.DEFINITION_PAYLOAD)])
        self.transfer.tick();self.assertEqual(len(self.weather_frames()),1)
        self.ack(w.DEFINITION)
        while self.transfer.pending:
            self.transfer.tick()
            self.assertEqual(self.transfer.waiting,w.DATA)
            self.ack(w.DATA)
        self.assertEqual(self.transfer.last_state,'acknowledged')
        frames=self.weather_frames()
        self.assertTrue(all(len(b)<=220 for _,b in frames))
        self.assertEqual(b''.join(b for k,b in frames if k==w.DATA),b''.join(self.value[1]))
        self.clock[0]+=65
        self.transfer.tick();self.assertEqual(self.weather_frames(),frames)
        self.session.unsolicited(w.REQUEST,bytes(10),None)
        self.transfer.tick();self.assertEqual(self.transfer.last_state,'waiting-cache')
        self.monitor.tick()
        self.transfer.tick();self.assertEqual(self.weather_frames()[-1][0],w.DEFINITION)
    def test_request_only_respects_hours_and_coalesces(self):
        def request(hours):self.session.unsolicited(w.REQUEST,bytes(9)+bytes([hours]),None)
        request(255);request(3)
        self.activate();self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.transfer.last_state,'waiting-cache')
        self.monitor.tick();self.transfer.tick()
        self.assertEqual(self.transfer.counts['weather_requests_coalesced'],1)
        self.assertEqual(self.transfer.counts['weather_requests_hours_capped'],1)
        self.assertEqual(self.transfer.counts['weather_request_transfers'],1)
        self.ack(w.DEFINITION)
        while self.transfer.pending:
            self.transfer.tick();self.ack(w.DATA)
        self.assertEqual(b''.join(b for k,b in self.weather_frames() if k==w.DATA),
                         b''.join(self.value[1][:4]+self.value[1][13:]))
        self.assertEqual(self.transfer.counts['weather_hourly_records'],3)
        self.assertEqual(self.transfer.counts['weather_definition_records'],3)
        request(0);self.monitor.tick();self.transfer.tick()
        self.assertEqual(self.transfer.last_state,'request-queued')
        self.clock[0]+=w.REQUEST_INTERVAL;self.transfer.tick()
        self.ack(w.DEFINITION)
        while self.transfer.pending:
            self.transfer.tick();self.ack(w.DATA)
        self.assertEqual(self.transfer.counts['weather_request_transfers'],2)
        self.assertEqual(self.transfer.counts['weather_hourly_records'],3)
        self.assertEqual(self.transfer.counts['weather_daily_records'],10)
        before=self.weather_frames()
        self.clock[0]+=w.AUTO_INTERVAL+1;self.transfer.tick()
        self.assertEqual(self.weather_frames(),before)

    def test_malformed_request_does_not_grant_peer(self):
        self.session.unsolicited(w.REQUEST,bytes(9),None)
        self.assertFalse(self.transfer.peer)
        self.assertEqual(self.transfer.counts['weather_requests_refused'],1)

    def raw_rpc(self,url,*,xfer=False,method=1,extra=b'',limit=8192,ident=14,fragmented=False):
        req=g.pb_bytes(1,url.encode())+g.pb_uint(2,limit)+g.pb_uint(3,method)+g.pb_uint(6,int(xfer))+extra
        body=g.pb_bytes(2,g.pb_bytes(5,req))
        self.send_rpc(body,ident,fragmented)

    def send_rpc(self,body,ident=14,fragmented=False):
        chunks=[body[:10],body[10:]] if fragmented else [body]
        offset=0
        for part in chunks:
            self.session.unsolicited(g.GDI_REQUEST,struct.pack('<HIII',ident,offset,len(body),len(part))+part,None)
            offset+=len(part)

    def get_http_response(self,ident=14):
        result=b''
        for _ in range(50):
            self.transfer.tick()
            frames=[b for k,b,_ in self.peer.sent if k==g.GDI_RESPONSE]
            rid,off,total,n=struct.unpack_from('<HIII',frames[-1])
            self.assertEqual((rid,off,n),(ident,len(result),len(frames[-1])-14))
            result+=frames[-1][14:]
            self.session.unsolicited(g.RESPONSE,struct.pack('<HBHIBB',g.GDI_RESPONSE,0,rid,off,0,0),None)
            if len(result)==total:return result
        self.fail('HTTP response exceeded bound')

    def test_raw_current_weather_and_privacy(self):
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/current?tempUnit=CELSIUS&private=secret',fragmented=True)
        self.transfer.tick(defer=True)
        self.assertFalse(any(k==g.GDI_RESPONSE for k,_,_ in self.peer.sent))
        response=g.pb_one(g.pb_one(self.get_http_response(),2,2),6,2)
        self.assertEqual(g.pb_one(response,1,0),100)
        self.assertEqual(g.pb_one(response,2,0),200)
        body=json.loads(g.pb_one(response,3,2))
        self.assertEqual(body['temperature'],dict(value=-2,units='CELSIUS'))
        self.assertEqual(body['locationName'],'Synthetic city')
        self.assertEqual(body['epochSeconds'],self.value[0])
        self.assertEqual(body['icon'],30)
        report=diagnostics.companion_report(self.session.status())
        self.assertEqual(report['weather_http_raw_responses'],1)
        self.assertEqual(report['weather_http_responses_acked'],1)
        self.assertNotIn('Synthetic city',json.dumps(report))
        self.assertNotIn('secret',json.dumps(report))

    def test_raw_hourly_fragmented_response_and_matching_ack(self):
        self.raw_rpc('https://api.gcs.garmin.com/weather/v1/forecast/hour?duration=5&tempUnit=FAHRENHEIT')
        response=g.pb_one(g.pb_one(self.get_http_response(),2,2),6,2)
        body=json.loads(g.pb_one(response,3,2))
        self.assertEqual(len(body),5)
        self.assertEqual(body[0]['temp']['value'],28.4)
        self.assertGreater(self.transfer.auth.counts['weather_http_response_chunks_sent'],1)

    def test_raw_download_item_bounded_and_only_memory(self):
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/forecast/day?duration=2',xfer=True)
        response=g.pb_one(g.pb_one(self.get_http_response(),2,2),6,2)
        item=g.pb_one(response,4,2);ident=g.pb_one(item,1,0);size=g.pb_one(item,2,0)
        data=b''
        while len(data)<size:
            request=g.pb_uint(1,ident)+g.pb_uint(2,len(data))+g.pb_uint(3,100)
            self.send_rpc(g.pb_bytes(7,g.pb_bytes(1,request)),ident=15)
            response=g.pb_one(g.pb_one(self.get_http_response(15),7,2),2,2)
            self.assertEqual(g.pb_one(response,1,0),1)
            data+=g.pb_one(response,4,2)
        self.assertEqual(len(json.loads(data)),2)
        self.monitor.value=None
        self.send_rpc(g.pb_bytes(7,g.pb_bytes(1,g.pb_uint(1,ident)+g.pb_uint(2,0))),ident=15)
        response=g.pb_one(g.pb_one(self.get_http_response(15),7,2),2,2)
        self.assertEqual(g.pb_one(response,1,0),2)
        self.assertIsNone(g.pb_one(response,4,2))

    def test_raw_http_refuses_arbitrary_urls_and_auth(self):
        for url in ('https://evil.example/weather/v2/current','https://api.gcs.garmin.com.evil.example/weather/v2/current','http://api.gcs.garmin.com/weather/v2/current','https://api.gcs.garmin.com@evil.example/weather/v2/current','https://api.gcs.garmin.com/oauth/refresh_token/token'):
            self.raw_rpc(url)
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/current',method=3)
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/current',extra=g.pb_bytes(7,b'secret body'))
        self.transfer.tick()
        self.assertFalse(any(k==g.GDI_RESPONSE for k,_,_ in self.peer.sent))
        self.assertEqual(self.transfer.auth.counts['weather_gdi_unsupported'],7)

    def test_raw_http_size_revocation_and_source_guards(self):
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/current',limit=10)
        response=g.pb_one(g.pb_one(self.get_http_response(),2,2),6,2)
        self.assertEqual(g.pb_one(response,1,0),300)
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/current')
        before=len([k for k,_,_ in self.peer.sent if k==g.GDI_RESPONSE])
        self.opt=False;self.transfer.tick()
        self.assertEqual(before,len([k for k,_,_ in self.peer.sent if k==g.GDI_RESPONSE]))
        self.assertFalse(self.transfer.http.items)

    def test_credential_observer_and_privacy(self):
        def packet(body,offset=0,total=None):
            return struct.pack('<HIII',1,offset,len(body) if total is None else total,len(body))+body
        def incoming(body,kind=g.GDI_REQUEST):
            self.session.unsolicited(kind,packet(body),None)
        # Top-level credentials capability inquiry, not authentication.
        incoming(g.pb_bytes(13,g.pb_bytes(8,g.pb_bytes(22,b''))))
        self.assertEqual(self.transfer.auth.state,'credentials-capability-query')
        incoming(g.pb_bytes(27,g.pb_bytes(1,b'')))
        incoming(g.pb_bytes(27,g.pb_bytes(3,b'')))
        incoming(g.pb_bytes(27,g.pb_bytes(5,g.pb_uint(1,1)+g.pb_bytes(2,b'private-client'))))
        incoming(g.pb_bytes(27,g.pb_bytes(6,b'private-token')),g.GDI_RESPONSE)
        incoming(g.pb_bytes(2,b'private-http'))
        incoming(g.pb_bytes(27,g.pb_bytes(7,b''))) # SIP, not weather auth
        result=diagnostics.companion_report(self.session.status())
        self.assertEqual(result['weather_auth_state'],'credentials-requested')
        for k in ('weather_gc_oauth_requests','weather_di_oauth2_requests','weather_oauth2_requests','weather_credential_responses','weather_http_service_packets','weather_credential_capability_queries'):
            self.assertEqual(result[k],1)
        self.assertEqual(result['weather_gdi_unsupported'],7)
        self.assertNotIn('private-',json.dumps(result))
        self.assertFalse(any(k==g.GDI_RESPONSE for k,_,_ in self.peer.sent))
        self.assertIn((g.RESPONSE,struct.pack('<HB',g.GDI_REQUEST,2),None),self.peer.sent)
        # Media commands still processed after an authentication request.
        self.session.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(self.session.media.actions,[1])

    def test_known_http_endpoints_only_no_url_export(self):
        def incoming(url,service_field=5):
            body=g.pb_bytes(2,g.pb_bytes(service_field,g.pb_bytes(1,url.encode())+g.pb_bytes(4,b'private-body')))
            self.session.unsolicited(g.GDI_REQUEST,struct.pack('<HIII',1,0,len(body),len(body))+body,None)
        incoming('https://api.gcs.garmin.com/weather/v2/current?lat=48&lon=9')
        incoming('https://connectapi.garmin.com/oauth/refresh_token/token?token=private-token')
        incoming('https://api.gcs.garmin.com/weather/v1/forecast/day',1)
        incoming('https://api.gcs.garmin.com.evil.example/weather/v2/current')
        incoming('https://api.gcs.garmin.com@evil.example/weather/v2/current')
        incoming('http://api.gcs.garmin.com/weather/v2/current')
        incoming('https://api.gcs.garmin.com:8000/weather/v2/current')
        incoming('https://example.com/api/oauth/token')
        result=diagnostics.companion_report(self.session.status())
        self.assertEqual(result['weather_http_service_packets'],8)
        self.assertEqual(result['weather_http_weather_requests'],2)
        self.assertEqual(result['weather_http_oauth_requests'],1)
        self.assertEqual(result['weather_auth_state'],'http-auth-requested')
        self.assertNotIn('private-',json.dumps(result))
        self.assertNotIn('lat=',json.dumps(result))
        self.assertFalse(any(k==g.GDI_RESPONSE for k,_,_ in self.peer.sent))

    def test_credential_fragments_expiry_and_disabled(self):
        body=g.pb_bytes(27,g.pb_bytes(5,g.pb_uint(1,1)+g.pb_bytes(2,b'private-client')))
        def send(offset,chunk,total=len(body)):
            self.session.unsolicited(g.GDI_REQUEST,struct.pack('<HIII',3,offset,total,len(chunk))+chunk,None)
        send(0,body[:3])
        self.assertEqual(self.transfer.auth.state,'not-observed')
        send(3,body[3:])
        self.assertEqual(self.transfer.auth.state,'credentials-requested')
        self.assertIsNone(self.transfer.auth.fragment)
        send(0,body[:3])
        self.clock[0]+=6;self.transfer.tick()
        self.assertIsNone(self.transfer.auth.fragment)
        self.assertEqual(self.transfer.auth.counts['weather_gdi_fragment_timeouts'],1)
        send(3,body[3:])
        send(0,body[:3],100000)
        self.assertEqual(self.transfer.auth.counts['weather_gdi_parse_errors'],2)
        self.opt=False
        prior=self.transfer.auth.counts.copy()
        send(0,body)
        self.assertEqual(prior,self.transfer.auth.counts)
        self.transfer.tick()

    def test_credential_response_does_not_mean_authenticated(self):
        body=g.pb_bytes(27,g.pb_bytes(1,b''))
        self.session.unsolicited(g.GDI_RESPONSE,struct.pack('<HIII',1,0,len(body),len(body))+body,None)
        self.assertEqual(self.transfer.auth.state,'not-observed')
        st=self.session.status();st['weather_auth_state']='private'
        self.assertNotIn('weather_auth_state',diagnostics.companion_report(st))

    def test_unmatched_ack_reject_and_no_retry(self):
        self.cap();self.activate();self.transfer.tick()
        self.ack(w.DATA);self.assertEqual(self.transfer.waiting,w.DEFINITION)
        self.ack(w.DEFINITION,0,1)
        self.clock[0]+=90;self.transfer.tick()
        self.assertEqual(self.transfer.last_state,'rejected')
        self.assertEqual(len(self.weather_frames()),1)
    def test_timeout_and_revocation(self):
        self.cap();self.activate();self.transfer.tick()
        self.clock[0]+=6;self.transfer.tick()
        self.assertEqual(self.transfer.last_state,'timeout')
        self.ack(w.DEFINITION);self.transfer.tick()
        self.assertEqual(len(self.weather_frames()),1)
        self.assertEqual(self.transfer.counts['weather_ack_timeouts'],1)
    def test_disable_before_data_no_leak(self):
        self.cap();self.activate();self.transfer.tick();self.ack(w.DEFINITION)
        self.opt=False;self.transfer.tick()
        self.assertEqual(self.transfer.last_state,'disabled')
        self.assertEqual(len(self.weather_frames()),1)
    def test_source_disappears_or_call_priority(self):
        self.cap()
        self.transfer.tick(defer=True)
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.activation_frames(),[])
        self.activate()
        self.transfer.tick();self.ack(w.DEFINITION)
        self.transfer.tick(defer=True)
        self.assertEqual(len(self.weather_frames()),1)
        self.monitor.value=None;self.transfer.tick()
        self.assertEqual(self.transfer.last_state,'source-changed')
        self.assertEqual(len(self.weather_frames()),1)
    def test_call_and_music_coexist(self):
        p=Peer();p.check_link=lambda:None
        phone=Phone();calls=CallMonitor(factory=lambda:phone,autostart=False)
        s=CompanionSession(p,42,Media(),call_monitor=calls,calls_enabled=lambda:True,weather_monitor=self.monitor,weather_enabled=lambda:True)
        s.initialize(query_types=False)
        expected=bytearray(MUSIC_CONFIGURATION)+bytearray(5);expected[0]=12;expected[1]|=64
        for bit in (10,26,84,88,95):expected[1+bit//8]|=1<<(bit%8)
        self.assertIn((5050,bytes(expected),None),p.sent)
        s.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(s.media.actions,[1])
        s.refresh_media()
        self.assertTrue(any(k==MUSIC_UPDATE for k,_,_ in p.sent))
        s.close()
    def test_diagnostics_no_location_sample_or_unknown_state(self):
        self.cap();self.activate();self.transfer.tick()
        st=self.session.status()
        st.update(weather_location='Synthetic city',weather_coordinates=[48,9],weather_temp=-2,raw='private')
        result=diagnostics.companion_report(st)
        self.assertTrue(result['weather_source_available'])
        self.assertEqual(result['weather_definitions_sent'],1)
        for k in ('weather_location','weather_coordinates','weather_temp','raw'):self.assertNotIn(k,result)
        st['weather_source_issue']='secret path';st['weather_transfer_state']='private'
        result=diagnostics.companion_report(st)
        self.assertNotIn('weather_source_issue',result)
        self.assertNotIn('weather_transfer_state',result)
    def test_opt_in_and_switch_do_not_modify_other_features(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_companion',{})
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id=k,name='Instinct 2S Solar',group='watch') for k in ('one','two')]))
        self.assertFalse(mobile.change('ble_weather_enable','one'))
        for key in ('ble_companion_start','ble_music_enable','ble_calls_enable','ble_weather_enable'):
            self.assertTrue(mobile.change(key,'one'))
        self.assertTrue(mobile.change('ble_weather_disable',True))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion',{})
            self.assertEqual(cfg,dict(device='one',music=True,calls=True,weather=False))
        self.assertTrue(mobile.change('ble_weather_enable','one'))
        self.assertTrue(mobile.change('ble_companion_start','two'))
        with oecommon.database() as db:
            self.assertEqual(oecommon.get(db,'ble_companion',{}),dict(device='two',music=False,calls=False,weather=False))
    def test_runtime_weather_worker_and_revoke(self):
        cfg=dict(device='watch',weather=True)
        reports=[]
        peer=Peer();peer.check_link=lambda:None
        class B:
            @contextmanager
            def connect(self,*args,**kwargs):yield peer
        runtime=CompanionRuntime(reports.append,lambda:cfg,lambda:123)
        with patch('companion_runtime.WeatherMonitor',return_value=self.monitor),patch.object(CompanionSession,'wait_for',return_value=False):
            runtime.step(B(),{'watch':{}},cfg)
            self.assertTrue(reports[-1]['weather_enabled'])
            self.assertTrue(runtime.weather_allowed())
            self.assertEqual(reports[-1]['state'],'connected')
            cfg.clear();self.assertFalse(runtime.weather_allowed())
            runtime.step(B(),{},cfg)
            self.assertTrue(self.monitor.stopped.is_set())
            self.assertEqual(reports[-1]['state'],'disabled')

if __name__=='__main__':unittest.main(verbosity=2)
