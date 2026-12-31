# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic FIT and GFDI tests; no physical watch or audio playback."""
import shutil
import struct
import time
import unittest
from test_health import make_fit,msg,u16,u32,T,mobile,oecommon,fit,ble,gfdi,Peer
from test_v046 import Media
from companion import CompanionSession
from findphone import FindPhone,REQUEST,CANCEL,MAX_SECONDS,RATE,alert_audio
import wellness
import mass

class Process:
    def __init__(self):self.code=None;self.terminated=False
    def poll(self):return self.code
    def terminate(self):self.terminated=True;self.code=-15
    def wait(self,timeout):return self.code

class Ack:
    def __init__(self):self.acks=[]
    def ack(self,kind,compact,status=0):self.acks.append((kind,compact,status))

class FindPhoneTest(unittest.TestCase):
    def setUp(self):
        self.now=100;self.enabled=True;self.busy=False;self.starts=[]
        self.peer=Ack()
        def start(seconds):
            proc=Process();self.starts.append((seconds,proc));return proc
        self.fp=FindPhone(self.peer,lambda:self.enabled,lambda:self.busy,lambda:self.now,start)
    def test_request_cancel_and_duplicates(self):
        self.assertTrue(self.fp.handle(REQUEST,b'\x08',22))
        self.assertEqual(self.starts[0][0],8)
        self.now+=2
        self.fp.handle(REQUEST,b'\x1e',23)
        self.assertEqual(len(self.starts),1)
        self.assertEqual(self.fp.deadline,108)
        self.fp.handle(CANCEL,b'',24)
        self.assertTrue(self.starts[0][1].terminated)
        self.assertEqual(self.peer.acks,[(REQUEST,22,0),(REQUEST,23,0),(CANCEL,24,0)])
        self.assertEqual(self.fp.status()['findphone_state'],'cancelled')
    def test_malformed_revocation_busy_and_timeout(self):
        self.fp.handle(REQUEST,b'',1)
        self.fp.handle(CANCEL,b'\1',2)
        self.assertEqual([x[-1] for x in self.peer.acks],[5,5])
        self.enabled=False;self.fp.handle(REQUEST,b'\1',3)
        self.assertEqual(self.peer.acks[-1][-1],2)
        self.enabled=True;self.fp.handle(REQUEST,b'\xff',4)
        self.assertEqual(self.starts[-1][0],MAX_SECONDS)
        self.now+=MAX_SECONDS;self.fp.tick()
        self.assertTrue(self.starts[-1][1].terminated)
        self.assertEqual(self.fp.state,'timeout')
        self.fp.handle(REQUEST,b'\0',5)
        self.busy=True;self.fp.tick()
        self.assertEqual(self.fp.state,'interrupted')
        self.fp.handle(REQUEST,b'\2',6)
        self.assertEqual(self.peer.acks[-1][-1],2)
        self.busy=False;self.fp.handle(REQUEST,b'\2',7)
        self.enabled=False;self.fp.tick()
        self.assertTrue(self.starts[-1][1].terminated)
    def test_audio_error_and_disconnect(self):
        def fail(_):raise OSError()
        self.fp.start=fail
        self.fp.handle(REQUEST,b'\2',1)
        self.assertEqual(self.peer.acks[-1][-1],2)
        self.assertEqual(self.fp.state,'audio-error')
        self.fp.start=lambda _:Process()
        self.fp.handle(REQUEST,b'\2',2)
        p=self.fp.process
        self.fp.close()
        self.assertTrue(p.terminated)
        self.assertEqual(len(alert_audio(2)),RATE*2*2)
    def test_companion_capability_and_wire(self):
        base=CompanionSession(Peer(),123,Media())
        peer=Peer()
        session=CompanionSession(peer,123,Media(),findphone_enabled=lambda:True)
        expected=bytearray(base.configuration_payload);expected[2]|=1
        self.assertEqual(session.configuration_payload,bytes(expected))
        session.findphone.start=lambda _:Process()
        session.unsolicited(REQUEST,b'\x05',133)
        self.assertEqual(peer.sent[-1],(gfdi.RESPONSE,struct.pack('<HB',REQUEST,0),133))
        session.unsolicited(CANCEL,b'',134)
        self.assertEqual(peer.sent[-1],(gfdi.RESPONSE,struct.pack('<HB',CANCEL,0),134))
        self.assertEqual(session.status()['findphone_cancels'],1)
        self.assertEqual(CompanionSession(Peer(),123,Media(),findphone_enabled=lambda:False).configuration_payload,base.configuration_payload)
    def test_private_opt_in_persistent_per_watch(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_companion',{})
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id=k,name='Instinct 2S Solar',group='watch') for k in ('one','two')]))
        self.assertFalse(mobile.change('ble_findphone_enable','one'))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        self.assertTrue(mobile.change('ble_music_enable','one'))
        self.assertTrue(mobile.change('ble_findphone_enable','one'))
        with oecommon.database() as db:self.assertTrue(oecommon.get(db,'ble_companion',{})['findphone'])
        self.assertTrue(mobile.change('ble_findphone_disable',True))
        with oecommon.database() as db:self.assertTrue(oecommon.get(db,'ble_companion',{})['music'])
        self.assertTrue(mobile.change('ble_findphone_enable','one'))
        self.assertTrue(mobile.change('ble_companion_start','two'))
        with oecommon.database() as db:self.assertFalse(oecommon.get(db,'ble_companion',{}).get('findphone'))

def solar(t,value):
    return msg(318,[(253,0x86,u32(t)),(0,0x84,u16(value)),(1,0x84,u16(0)),(3,0x86,u32(500))])

def example():
    return make_fit(58,solar(T,0),solar(T+60,2525),solar(T+120,10000),solar(T+180,65535))

class SolarTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def test_decode_scaled_zero_and_sentinel(self):
        raw=example()
        self.assertEqual(oecommon.validate(raw),'wellness')
        points=wellness.solar_samples(raw)
        self.assertEqual(points,{T+fit.FIT_EPOCH_OFFSET:0.,T+60+fit.FIT_EPOCH_OFFSET:25.25,T+120+fit.FIT_EPOCH_OFFSET:100.})
        day=wellness.day_key(T+fit.FIT_EPOCH_OFFSET)
        decoded=wellness.decode(raw)
        chart=next(i for i in wellness.daily(day,[decoded,decoded])['metrics'] if i['key']=='solar_intensity')
        self.assertEqual(chart['measured']['sample_count'],3)
        self.assertEqual(chart['measured']['minimum'],0)
        self.assertEqual(chart['measured']['sample_average'],41.75)
        self.assertEqual(chart['measured']['latest_stamp'],T+120+fit.FIT_EPOCH_OFFSET)
        self.assertEqual(chart['range'],[0,100])
    def test_invalid_layout_timestamp_or_payload(self):
        for raw in (make_fit(58,solar(T,65535)),make_fit(58,solar(100,999)),
                    make_fit(58,msg(318,[(253,0x86,u32(T)),(0,0x86,u32(5000))])),
                    make_fit(58,msg(318,[(0,0x84,u16(5000))])),
                    make_fit(58,msg(162,[(0,0x84,u16(5000))]))):
            self.assertFalse(wellness.solar_samples(raw))
            self.assertNotEqual(wellness.is_wellness(fit.inspect(raw),raw),True)
    def test_usb_scan_cache_and_bluetooth_dedup(self):
        folder=mobile.INBOX/'GARMIN'/'Device'
        folder.mkdir(parents=True)
        raw=example();(folder/'DCT00000.FIT').write_bytes(raw)
        self.assertIn(folder,mass.activity_dirs(mobile.INBOX))
        mobile.scan()
        day=wellness.day_key(T+fit.FIT_EPOCH_OFFSET)
        chart=next(i for i in mobile.daily_health(day)['metrics'] if i['key']=='solar_intensity')
        self.assertEqual(chart['measured']['sample_count'],3)
        entry=(8,1,len(raw),T)
        self.assertEqual(ble.persist(raw,'watch',entry,subtype=58),(True,'wellness'))
        self.assertEqual(ble.persist(raw,'watch',entry,subtype=58),(False,'wellness'))
        self.assertEqual(ble.existing('watch',entry,58),'wellness')
        mobile.scan()
        chart=next(i for i in mobile.daily_health(day)['metrics'] if i['key']=='solar_intensity')
        self.assertEqual(chart['measured']['sample_count'],3)
    def test_catalog_bounds_and_opt_in(self):
        raw=b''.join(struct.pack('<HBBHBBII',idx,128,kind,1,0,128,300,T) for idx,kind in ((1,4),(2,58),(3,72)))
        self.assertEqual([x[0] for x in gfdi.watch_catalog(raw)[0]],[4])
        self.assertEqual([x[0] for x in gfdi.watch_catalog(raw,solar=True)[0]],[4,58])
        self.assertEqual({x[0] for x in gfdi.watch_catalog(raw,True)[0]},{4,58,72})

if __name__=='__main__':unittest.main()
