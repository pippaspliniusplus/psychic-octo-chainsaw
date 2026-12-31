# SPDX-License-Identifier: GPL-3.0-or-later
"""0.49.6 weather acceptance experiment and diagnostics regression tests."""
import json
import struct
import time
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from test_v049 import Transfer,fixture,decode_definitions,decode_record
from test_ble import Peer
from companion import CompanionSession,MUSIC_COMMAND
from companion_runtime import CompanionRuntime
import diagnostics,gfdi as g,mobile,oecommon
import weather as w

class WeatherExperiment(Transfer):
    def push_caps(self):
        caps=bytearray(12)
        for bit in (26,65,84):caps[bit//8]|=1<<(bit%8)
        self.session.unsolicited(5050,bytes([len(caps)])+caps,None)
    def ready(self):
        self.push_caps();self.transfer.tick();self.activation_ack()
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',g.SYSTEM_EVENT,0),None)
    def pushes(self):return [b for k,b,_ in self.peer.sent if k==g.GDI_REQUEST]
    def finish_fit(self):
        self.ack(w.DEFINITION)
        while self.transfer.pending:self.transfer.tick();self.ack(w.DATA)
    def test_request_only_even_with_exact_activation_ack(self):
        self.transfer.request_only=True
        self.ready();self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.transfer.last_state,'waiting-request')
        self.request(3);self.monitor.tick();self.transfer.tick();self.finish_fit()
        self.assertEqual(self.transfer.counts['weather_request_transfers'],1)
        self.assertEqual(self.transfer.counts['weather_automatic_transfers'],0)
        self.clock[0]+=120;self.transfer.tick()
        self.assertEqual(self.transfer.counts['weather_transfers_completed'],1)
        self.assertTrue(diagnostics.companion_report(self.session.status())['weather_request_only'])
    def test_fit_forecast_time_and_observation_compatibility(self):
        base=self.value
        for forecast in (True,False):
            defs,rows,n=w.fit_transfer(base,3,forecast)
            self.assertEqual(n,3)
            self.assertEqual(set(decode_definitions(defs)),{0,1,2})
            self.assertEqual([r[0] for r in rows],[0]+[1]*3+[2]*5)
            self.assertEqual(rows[0],base[1][0])
            self.assertEqual(rows[1:4],base[1][1:4])
            got=[decode_record(r)[253] for r in rows[-5:]]
            expected=[d['timestamp']-w.EPOCH if forecast else base[0]-w.EPOCH for d in fixture(base[0])['data']]
            self.assertEqual(got,expected)
            self.assertEqual([r[5:] for r in rows[-5:]],[r[5:] for r in base[1][-5:]])
    def test_no_hourly_definition_for_zero_hours_and_bad_records_refused(self):
        defs,rows,n=w.fit_transfer(self.value,0)
        self.assertEqual(set(decode_definitions(defs)),{0,2});self.assertEqual(n,2)
        self.assertEqual(len(rows),6)
        bad=(self.value[0],(self.value[1][0][:-1],)+self.value[1][1:],*self.value[2:])
        self.monitor.value=bad;self.ready();self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.transfer.counts['weather_fit_validation_errors'],1)
    def test_proactive_location_wire_once_after_ready_and_call_priority(self):
        self.transfer.request_only=True;self.transfer.proactive_location=lambda:True
        self.push_caps();self.transfer.tick();self.activation_ack()
        self.transfer.tick();self.assertEqual(self.pushes(),[])
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',g.SYSTEM_EVENT,0),None)
        self.transfer.tick(defer=True);self.assertEqual(self.pushes(),[])
        self.transfer.tick()
        body=self.pushes()[0]
        ident,offset,total,length=struct.unpack_from('<HIII',body)
        self.assertEqual((ident,offset,total,length),(0x5741,0,len(body)-14,len(body)-14))
        data=g.pb_one(g.pb_one(g.pb_one(body[14:],13,2),7,2),1,2)
        self.assertEqual(set(n for n,_,_ in g.protobuf_fields(data)),{1,6})
        self.assertEqual(g.pb_one(data,6,0),1)
        point=g.pb_one(data,1,2)
        def unzigzag(x):return ((x>>1)^-(x&1))*180/2**31
        self.assertAlmostEqual(unzigzag(g.pb_one(point,1,0)),48,places=6)
        self.assertAlmostEqual(unzigzag(g.pb_one(point,2,0)),9,places=6)
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',g.GDI_REQUEST,0),None)
        self.clock[0]+=70;self.transfer.tick();self.assertEqual(len(self.pushes()),1)
        self.assertEqual(self.transfer.counts['weather_location_push_acks'],1)
        self.assertFalse(self.weather_frames())
    def test_location_opt_in_and_peer_capability_are_required(self):
        self.transfer.request_only=True;self.ready();self.transfer.tick()
        self.assertFalse(self.pushes())
        self.transfer.proactive_location=lambda:True
        self.transfer.peer_caps['weather_peer_location_update']=False;self.transfer.tick()
        self.assertFalse(self.pushes())
        self.transfer.peer_caps['weather_peer_location_update']=True
        self.monitor.value=None;self.transfer.tick();self.assertFalse(self.pushes())
        self.monitor.value=self.value;self.opt=False;self.transfer.tick();self.assertFalse(self.pushes())
    def test_location_timeout_does_not_block_waiting_fit_request(self):
        self.transfer.proactive_location=lambda:True;self.transfer.request_only=True
        self.ready();self.transfer.tick();self.request(2);self.monitor.tick()
        self.transfer.tick();self.assertFalse(self.weather_frames())
        self.clock[0]+=5;self.transfer.tick()
        self.assertEqual(self.transfer.counts['weather_location_push_timeouts'],1)
        self.assertEqual(len(self.pushes()),1)
        self.assertEqual(self.weather_frames()[0][0],w.DEFINITION)
    def test_timeline_allowlist_bounded_and_no_private_values(self):
        self.transfer.event_origin=100
        self.transfer.request_only=True;self.ready();self.transfer.tick()
        self.clock[0]+=60;self.request(2);self.monitor.tick();self.transfer.tick();self.finish_fit()
        timeline=diagnostics.companion_report(self.session.status())['weather_events']
        self.assertEqual(timeline[-1]['event'],'fit-transfer-acknowledged')
        self.assertEqual(timeline[-1]['elapsed_ms'],60000)
        self.assertTrue(all(type(e['utc_ms']) is int for e in timeline))
        for _ in range(140):self.transfer.event('fit-data-ack')
        st=self.session.status();st['weather_events'].append(dict(event='private token',utc_ms=1,elapsed_ms=1,session=0))
        st['weather_events'].append(dict(event='link-connected',utc_ms=1,elapsed_ms=2,session=0,coordinates=[48,9]))
        out=diagnostics.companion_report(st);self.assertLessEqual(len(out['weather_events']),128)
        self.assertNotIn('private',json.dumps(out));self.assertNotIn('coordinates',json.dumps(out))
        self.assertEqual(set(out['weather_events'][-1]),{'event','utc_ms','elapsed_ms','session'})
    def test_mode_settings_keep_call_music_and_clear_location_permission_on_disable(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_companion',dict(device='one',music=True,calls=True,weather=True))
        for key in ('ble_weather_request_only','ble_weather_fit_forecast_dates','ble_weather_proactive_location'):
            self.assertTrue(mobile.change(key,True));self.assertFalse(mobile.change(key,'true'))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion',{})
            self.assertTrue(cfg['music'] and cfg['calls'] and cfg['weather_proactive_location'])
        self.assertTrue(mobile.change('ble_weather_disable',True))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion',{})
            self.assertTrue(cfg['music'] and cfg['calls']);self.assertNotIn('weather_proactive_location',cfg)
        self.assertFalse(mobile.change('ble_weather_proactive_location',True))
    def test_runtime_default_request_only_and_timeline_survives_close(self):
        cfg=dict(device='watch',weather=True)
        reports=[];peer=Peer();peer.check_link=lambda:None
        class B:
            @contextmanager
            def connect(self,*a,**kw):yield peer
        runtime=CompanionRuntime(reports.append,lambda:cfg,lambda:123)
        with patch('companion_runtime.WeatherMonitor',return_value=self.monitor),patch.object(CompanionSession,'wait_for',return_value=False):
            runtime.step(B(),{'watch':{}},cfg)
            self.assertTrue(runtime.session.weather.request_only)
            self.assertTrue(reports[-1]['weather_request_only'])
            self.assertFalse(reports[-1]['weather_proactive_location'])
            runtime.close()
            events=diagnostics.companion_report(reports[-1])['weather_events']
            self.assertEqual(events[-1]['event'],'link-closed');self.assertEqual(events[-1]['session'],1)
            self.assertIn('mode-request-only',[e['event'] for e in events])
    def test_music_control_survives_weather_mode(self):
        self.transfer.request_only=True;self.transfer.proactive_location=lambda:True
        self.ready();self.transfer.tick()
        self.session.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(self.session.media.actions,[1])

if __name__=='__main__':
    suite=unittest.TestSuite(WeatherExperiment(name) for name in sorted(WeatherExperiment.__dict__) if name.startswith('test_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
