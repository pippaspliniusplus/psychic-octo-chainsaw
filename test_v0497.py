# SPDX-License-Identifier: GPL-3.0-or-later
"""One-shot weather test, persistence, and privacy regression tests."""
import json
import struct
import time
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from test_v049 import Transfer,fixture
from test_ble import Peer
from test_v046 import Media
from companion import CompanionSession,MUSIC_COMMAND
from companion_runtime import CompanionRuntime
import ble,diagnostics,gfdi as g,mobile,oecommon
import weather as w

class TestWeather(Transfer):
    def begin(self,location=True):
        self.transfer.request_only=True
        self.transfer.forecast_dates=False
        self.transfer.proactive_location=lambda:False
        self.test=dict(requested_utc_ms=int(time.time()*1000),session=2,result='running',location='pending',fit='pending')
        self.transfer.start_test(self.test)
        caps=bytearray(12)
        for bit in (26,65) if location else (26,):caps[bit//8]|=1<<(bit%8)
        self.session.unsolicited(5050,bytes([len(caps)])+caps,None)
        self.transfer.tick();self.activation_ack()
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',g.SYSTEM_EVENT,0),None)
    def location_frames(self):return [b for k,b,_ in self.peer.sent if k==g.GDI_REQUEST]
    def finish_fit(self):
        self.ack(w.DEFINITION)
        while self.transfer.pending:self.transfer.tick();self.ack(w.DATA)

    def test_explicit_push_after_location_ack_without_request_and_one_shot(self):
        self.begin()
        self.transfer.tick(defer=True)
        self.assertEqual(self.location_frames(),[])
        self.transfer.tick()
        self.assertEqual(len(self.location_frames()),1)
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.test['location'],'sent')
        self.transfer.tick()
        self.assertEqual(self.weather_frames(),[])
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',g.GDI_REQUEST,0),None)
        self.transfer.tick();self.assertEqual(self.weather_frames(),[])
        self.clock[0]+=w.TEST_LOCATION_SETTLE
        self.transfer.tick()
        self.assertEqual(self.weather_frames()[0][0],w.DEFINITION)
        self.assertEqual(self.test['location'],'acknowledged')
        self.session.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(self.session.media.actions,[1])
        self.finish_fit()
        self.assertEqual(self.test['result'],'acknowledged')
        self.assertEqual(self.test['fit'],'acknowledged')
        self.assertEqual(self.test['weather_definition_acks'],1)
        self.assertGreater(self.test['weather_data_acks'],0)
        self.assertIn('location_ack_utc_ms',self.test)
        self.assertIn('fit_complete_utc_ms',self.test)
        self.assertTrue(self.transfer.request_only)
        self.assertFalse(self.transfer.proactive_location())
        self.assertFalse(self.transfer.forecast_dates)
        before=list(self.weather_frames())
        self.clock[0]+=120;self.transfer.tick()
        self.assertEqual(self.weather_frames(),before)
        self.assertEqual(len(self.location_frames()),1)
        report=diagnostics.companion_report(self.session.status())
        self.assertEqual(report['weather_test']['result'],'acknowledged')
        self.assertIn('test-acknowledged',[e['event'] for e in report['weather_events']])

    def test_location_timeout_continues_fit_and_retains_independent_result(self):
        self.begin();self.transfer.tick()
        self.clock[0]+=5;self.transfer.tick()
        self.assertEqual(self.test['location'],'timeout')
        self.finish_fit()
        self.assertEqual(self.test['result'],'acknowledged')
        self.assertEqual(self.test['location'],'timeout')

    def test_unsupported_location_does_not_invent_coordinates_or_block_forecast(self):
        self.begin(location=False)
        self.transfer.tick()
        self.assertEqual(self.location_frames(),[])
        self.finish_fit()
        self.assertEqual(self.test['location'],'unsupported')
        self.assertEqual(self.test['result'],'acknowledged')

    def test_unavailable_source_timeout_and_revocation(self):
        self.begin();self.monitor.value=None
        self.transfer.tick()
        self.assertEqual(self.test['phase'],'source')
        self.clock[0]+=76;self.transfer.tick()
        self.assertEqual(self.test['result'],'failed')
        self.assertEqual(self.test['reason'],'test-timeout')
        self.assertEqual(self.weather_frames(),[])
        self.assertEqual(self.location_frames(),[])
        self.begin();self.opt=False;self.transfer.tick()
        self.assertEqual(self.test['result'],'cancelled')

    def test_rejected_fit_cannot_claim_success(self):
        self.begin(location=False);self.transfer.tick();self.ack(w.DEFINITION,1)
        self.assertEqual(self.test['result'],'failed')
        self.assertEqual(self.test['fit'],'rejected')
        self.assertNotIn('fit_complete_utc_ms',self.test)

class Settings(unittest.TestCase):
    def setUp(self):
        with oecommon.database() as db:
            for k,v in (('ble_companion',{}),('ble_companion_saved',{}),('ble_weather_test_last',{})):
                oecommon.put(db,k,v)
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id=k,name='Instinct 2S Solar',group='watch') for k in ('one','two')]))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        for feature in ('music','calls','weather'):self.assertTrue(mobile.change('ble_'+feature+'_enable','one'))
    def get(self,name):
        with oecommon.database() as db:return oecommon.get(db,name,{})
    def test_manual_stop_restores_only_same_watch_and_explicit_disable_persists(self):
        self.assertTrue(mobile.change('ble_weather_request_only',False))
        self.assertTrue(mobile.change('ble_weather_proactive_location',True))
        self.assertTrue(mobile.change('ble_weather_fit_forecast_dates',False))
        expected=self.get('ble_companion')
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertEqual(ble.companion_settings(),{})
        self.assertTrue(mobile.change('ble_companion_start','two'))
        self.assertFalse(self.get('ble_companion')['weather'])
        self.assertTrue(mobile.change('ble_companion_start','one'))
        self.assertEqual(self.get('ble_companion'),expected)
        self.assertTrue(mobile.change('ble_weather_disable',True))
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        cfg=self.get('ble_companion')
        self.assertTrue(cfg['music'] and cfg['calls'])
        self.assertFalse(cfg['weather'])
        self.assertNotIn('weather_proactive_location',cfg)
    def test_test_opt_in_no_persistent_override_and_no_replay_after_stop(self):
        expected=self.get('ble_companion')
        self.assertFalse(mobile.change('ble_weather_test','two'))
        self.assertTrue(mobile.change('ble_weather_test','one'))
        self.assertFalse(mobile.change('ble_weather_test','one'))
        token=self.get('ble_companion')['weather_test']
        self.assertEqual(self.get('ble_weather_test_last')['result'],'queued')
        self.assertNotIn('weather_test',self.get('ble_companion_saved')['one'])
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertEqual(self.get('ble_weather_test_last')['result'],'cancelled')
        self.assertTrue(mobile.change('ble_companion_start','one'))
        self.assertEqual(self.get('ble_companion'),expected)
        ble.companion_report(dict(weather_test=dict(requested_utc_ms=token,result='acknowledged')))
        self.assertEqual(self.get('ble_weather_test_last')['result'],'cancelled')
    def test_full_helper_weather_test_with_music_calls_and_real_ack_flow(self):
        from calls import CallMonitor
        from test_v048 import Phone
        actual_now=int(time.time())
        def monitor():
            m=w.WeatherMonitor(reader=lambda:w.parse_cache(fixture(actual_now),actual_now*1000,actual_now),background=False)
            m.tick();return m
        class Watch(Peer):
            def __init__(self):
                super().__init__()
                self.queue.clear()
                self.push(5024,struct.pack('<HHIHH',112,123,456,100,512),131)
                caps=bytearray(12)
                for bit in (6,7,26,65):caps[bit//8]|=1<<(bit%8)
                self.push(5050,bytes([len(caps)])+caps,132)
            def check_link(self):pass
            def send(self,data):
                start=len(self.sent)
                super().send(data)
                for k,body,_ in self.sent[start:]:
                    if k==w.DEVICE_SETTINGS:
                        # Actual 0.49.x observed response: status + zero extension.
                        self.push(g.RESPONSE,struct.pack('<HBB',k,0,0))
                    elif k in (g.SYSTEM_EVENT,g.GDI_REQUEST):
                        self.push(g.RESPONSE,struct.pack('<HB',k,0))
                    elif k in (w.DEFINITION,w.DATA):
                        self.push(g.RESPONSE,struct.pack('<HBB',k,0,0))
        opened=[]
        class B:
            @contextmanager
            def connect(self,*a,**kw):
                peer=Watch();opened.append(peer);yield peer
        phone=Phone();phone.target=None
        def callmonitor(**kw):return CallMonitor(lambda:phone,autostart=False)
        runtime=CompanionRuntime(ble.companion_report,ble.companion_settings,lambda:123)
        b=B()
        with patch('companion_runtime.WeatherMonitor',side_effect=monitor),patch('companion_runtime.Mpris',side_effect=Media),patch('companion_runtime.CallMonitor',side_effect=callmonitor),patch('weather.TEST_LOCATION_SETTLE',0):
            runtime.step(b,{'one':{}},ble.companion_settings())
            self.assertTrue(mobile.change('ble_weather_test','one'))
            for _ in range(25):
                runtime.step(b,{'one':{}},ble.companion_settings())
                if self.get('ble_weather_test_last')['result']=='acknowledged':break
            last=self.get('ble_weather_test_last')
            self.assertEqual(last['result'],'acknowledged',last)
            self.assertEqual(last['location'],'acknowledged')
            self.assertEqual(last['weather_current_records'],1)
            self.assertEqual(last['weather_hourly_records'],12)
            self.assertEqual(last['weather_daily_records'],5)
            self.assertEqual(len(opened),2)
            kinds=[k for k,_,_ in opened[-1].sent]
            self.assertLess(kinds.index(g.GDI_REQUEST),kinds.index(w.DEFINITION))
            self.assertLess(kinds.index(w.DEFINITION),kinds.index(w.DATA))
            self.assertTrue(runtime.music and runtime.calls_enabled)
            self.assertTrue(runtime.session.weather.request_only)
            self.assertNotIn('weather_test',ble.companion_settings())
            runtime.step(b,{'one':{}},ble.companion_settings())
            self.assertEqual(len(opened),2)
            runtime.close()

    def test_store_result_separately_and_repeat(self):
        self.assertTrue(mobile.change('ble_weather_test','one'))
        token=self.get('ble_companion')['weather_test']
        ble.companion_report(dict(weather_test=dict(requested_utc_ms=token,result='acknowledged',phase='finished',location='acknowledged',fit='acknowledged',weather_data_acks=2,coordinates=[48,9],secret='private')))
        self.assertNotIn('weather_test',self.get('ble_companion'))
        last=self.get('ble_weather_test_last')
        self.assertEqual(last['weather_data_acks'],2)
        self.assertNotIn('coordinates',last)
        with oecommon.database() as db:
            diag=diagnostics.snapshot(db)
        self.assertEqual(diag['bluetooth_weather_test'],last)
        self.assertNotIn('private',json.dumps(last))
        self.assertTrue(mobile.change('ble_weather_test','one'))
        self.assertGreater(self.get('ble_companion')['weather_test'],token)

class Runtime(unittest.TestCase):
    def test_new_token_reconnects_once_and_reconnect_does_not_replay(self):
        cfg=dict(device='watch',weather=True,music=True,calls=False)
        reports=[];opened=[]
        now=int(time.time())
        def monitor():
            m=w.WeatherMonitor(reader=lambda:w.parse_cache(fixture(now),now*1000,now),background=False)
            m.tick();return m
        class B:
            @contextmanager
            def connect(self,*a,**kw):
                peer=Peer();peer.check_link=lambda:None
                opened.append(peer)
                yield peer
        runtime=CompanionRuntime(reports.append,lambda:cfg,lambda:123)
        b=B()
        with patch('companion_runtime.WeatherMonitor',side_effect=monitor),patch('companion_runtime.Mpris',return_value=Media()),patch.object(CompanionSession,'wait_for',return_value=False):
            runtime.step(b,{'watch':{}},cfg)
            self.assertEqual(len(opened),1)
            cfg['weather_test']=int(time.time()*1000)
            runtime.step(b,{'watch':{}},cfg)
            self.assertEqual(len(opened),2)
            self.assertTrue(runtime.session.weather.test_active())
            self.assertTrue(runtime.music)
            self.assertTrue(runtime.weather_request_only)
            runtime.step(b,{'watch':{}},cfg)
            self.assertEqual(len(opened),2)
            runtime.close('disconnected')
            self.assertEqual(reports[-1]['weather_test']['result'],'failed')
            runtime.step(b,{'watch':{}},cfg)
            self.assertEqual(len(opened),3)
            self.assertIsNone(runtime.session.weather.test)
            runtime.close()

if __name__=='__main__':
    suite=unittest.TestSuite()
    for cls in (TestWeather,Settings,Runtime):
        for name in sorted(cls.__dict__):
            if name.startswith('test_'):suite.addTest(cls(name))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
