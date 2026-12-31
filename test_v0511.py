# SPDX-License-Identifier: GPL-3.0-or-later
"""Notification-source fallback and calendar/foreground hardware regression fixtures."""
import json
import struct
import time
import unittest
from test_v051 import Source,item
from test_v048 import Peer,Media,Phone
from calls import CallMonitor,CONTROL,UPDATE,DATA,SUBSCRIPTION
from companion import CompanionSession
from companion_runtime import cumulative_fields,CompanionRuntime
import diagnostics, mobile, oecommon, gfdi as g
import notifications as n

class Match:
    def __init__(self):self.removed=False
    def remove(self):self.removed=True
class Bus:
    def __init__(self):self.callbacks={};self.matches=[]
    def add_signal_receiver(self,callback,**kw):
        assert kw['dbus_interface']=='org.ofono.MessageManager'
        assert kw['bus_name']=='org.ofono'
        self.callbacks[kw['signal_name']]=callback
        m=Match();self.matches.append(m);return m
    def sms(self,body='private test SMS'):
        self.callbacks['IncomingMessage'](body,{'Sender':'private test sender'})

class Fallback(unittest.TestCase):
    def setUp(self):
        self.now=100;self.opt=True;self.source=Source();self.source.rows=[]
        self.bus=Bus();self.sms=n.SmsFallback(self.bus,lambda:self.opt,clock=lambda:self.now)
        self.monitor=n.NotificationMonitor(lambda:self.source,clock=lambda:self.now,autostart=False,sms_fallback=self.sms)
        self.monitor.sample();self.mirror=n.NotificationMirror(self.monitor,lambda:True);self.mirror.subscribe(True)
        self.assertIsNone(self.mirror.next_update())
    def advance(self,seconds,sample=True):
        self.now+=seconds
        if sample:self.monitor.sample()
    def packet(self):
        b=self.mirror.next_update()
        self.assertIsNotNone(b)
        return struct.unpack('<BBBBIB',b)
    def test_arrival_after_grace_foreground_expires_and_not_unread(self):
        self.bus.sms()
        self.advance(3)
        self.assertIsNone(self.mirror.next_update())
        self.advance(1)
        op,flag,cat,count,token,actions=self.packet()
        self.assertEqual((op,flag,cat,count,actions),(0,2,12,1,0))
        row=self.mirror.lookup(token)
        self.assertEqual(row.body,'private test SMS')
        self.assertEqual(row.title,'private test sender')
        self.assertIsNone(self.mirror.next_update())
        status=diagnostics.companion_report(self.mirror.status())
        self.assertEqual(status['notification_phone_count'],0)
        self.assertEqual(status['notification_sms_fallback_count'],1)
        self.assertEqual(status['notification_sms_fallback_added'],1)
        self.assertEqual(status['notification_foreground_updates'],1)
        self.assertNotIn('private',json.dumps(status))
        self.advance(116)
        self.assertEqual(self.packet()[:5],(2,1,12,0,token))
        self.assertEqual(self.mirror.status()['notification_sms_expired'],1)
    def test_menu_match_before_grace_no_duplicate_and_real_dismiss(self):
        self.bus.sms();self.source.rows=[item(body='private test SMS')]
        self.advance(1)
        op,flag,cat,count,token,_=self.packet()
        self.assertEqual((op,flag,cat,count),(0,2,12,1))
        self.advance(10)
        self.assertEqual(self.packet()[:5],(1,1,12,1,token))
        self.assertIsNone(self.mirror.next_update())
        self.assertEqual(self.mirror.status()['notification_sms_menu_matches'],1)
        self.assertEqual(self.mirror.status().get('notification_sms_fallback_added',0),0)
        self.source.rows=[];self.monitor.sample()
        self.assertEqual(self.packet()[:5],(2,1,12,0,token))
    def test_late_menu_match_replaces_without_second_foreground(self):
        self.bus.sms();self.advance(4);token=self.packet()[4]
        self.source.rows=[item(body='private test SMS')];self.advance(4)
        self.assertEqual(self.packet()[:5],(2,1,12,0,token))
        self.assertEqual(self.packet()[:4],(0,1,12,1))
        self.assertIsNone(self.mirror.next_update())
    def test_live_sms_if_menu_missing_keep_real_items_and_refuse_stale_data(self):
        self.source.rows=[item(app='dialer-app')];self.monitor.sample()
        real=self.packet()[4]
        self.source.fail=True;self.monitor.sample();self.bus.sms();self.advance(4)
        self.assertEqual(self.packet()[:4],(0,2,12,1))
        self.assertIsNone(self.mirror.lookup(real))
        self.assertNotIn('notification_phone_count',self.mirror.status())
        self.assertEqual(len(self.mirror.announced),2)
        self.advance(120);self.assertEqual(self.packet()[:4],(2,1,12,0))
        self.assertIn(real,self.mirror.announced)
    def test_duplicate_signal_optout_and_close(self):
        self.bus.sms();self.bus.sms()
        self.advance(4);self.packet();self.assertIsNone(self.mirror.next_update())
        self.opt=False;self.bus.sms('another secret')
        self.assertEqual(self.packet()[:4],(2,1,12,0))
        self.sms.close()
        self.assertTrue(all(m.removed for m in self.bus.matches))
        self.assertEqual(self.sms.snapshot(),{})
    def test_malformed_signal_and_bounded_queue(self):
        self.bus.callbacks['IncomingMessage']('secret',None)
        for i in range(10):self.bus.sms(str(i))
        self.advance(4)
        self.assertEqual(len(self.sms.snapshot()),8)
        self.assertEqual(self.sms.status()['notification_sms_malformed'],1)
        self.assertEqual(self.sms.status()['notification_sms_queue_dropped'],2)
    def test_first_source_unavailable_sms_still_foreground(self):
        self.source.fail=True;self.monitor.sample()
        self.mirror=n.NotificationMirror(self.monitor,lambda:True);self.mirror.subscribe(True)
        self.bus.sms();self.advance(4)
        self.assertEqual(self.packet()[:4],(0,2,12,1))
    def test_calendar_category_and_modification_foreground(self):
        self.source.rows=[item(app='com.ubuntu.calendar_calendar',body='appointment')]
        self.monitor.sample()
        op,flags,cat,count,token,_=self.packet()
        self.assertEqual((op,flags,cat,count),(0,2,5,1))
        row=self.mirror.lookup(token);self.assertIn(b'Calendar',n.app_attributes(b'\1'+n.APP_IDS[5]+b'\0\0'))
        self.assertIn(b'appointment',n.attributes(struct.pack('<BI',0,token)+b'\3\x60\0',row))
        self.source.rows=[item(app='com.ubuntu.calendar_calendar',body='changed appointment')];self.monitor.sample()
        self.assertEqual(self.packet()[:5],(1,2,5,1,token))
        self.assertEqual(self.mirror.status()['notification_calendar_count'],1)
        self.source.rows=[];self.monitor.sample()
        self.assertEqual(self.packet()[:5],(2,1,5,0,token))
        self.assertEqual(n.category('indicator-datetime.msg.id'),5)

class Wire(unittest.TestCase):
    def test_fallback_signal_only_with_no_calls_music_resume_or_menu(self):
        now=[100];bus=Bus();sms=n.SmsFallback(bus,lambda:True,clock=lambda:now[0])
        source=Source();source.fail=True
        monitor=n.NotificationMonitor(lambda:source,autostart=False,clock=lambda:now[0],sms_fallback=sms);monitor.sample()
        peer=Peer();phone=Phone();call=CallMonitor(lambda:phone,autostart=False)
        session=CompanionSession(peer,123,Media(),call_monitor=call,calls_enabled=lambda:False,
            notification_monitor=monitor,notifications_enabled=lambda:True)
        session.initialize(query_types=False)
        session.unsolicited(SUBSCRIPTION,b'\1\0',133)
        bus.sms();now[0]+=4;session.calls.refresh_notices()
        k,b,_=peer.sent[-1];self.assertEqual(k,UPDATE)
        self.assertEqual(b[:4],b'\0\2\x0c\1')
        token=struct.unpack('<I',b[4:8])[0]
        session.unsolicited(g.RESPONSE,struct.pack('<HB',UPDATE,0),None)
        session.unsolicited(CONTROL,struct.pack('<BI',0,token)+b'\3\x60\0',135)
        k,b,_=peer.sent[-1];self.assertEqual(k,DATA)
        self.assertIn(b'private test SMS',b)
        session.unsolicited(g.RESPONSE,struct.pack('<HBB',DATA,0,0),None)
        result=diagnostics.companion_report(session.status())
        self.assertEqual(result['notification_data_acks'],1)
        self.assertNotIn('private',json.dumps(result))
        self.assertNotIn('notification_sms_fallback_count',cumulative_fields(result))
        session.close();self.assertTrue(all(m.removed for m in bus.matches))

class Settings(unittest.TestCase):
    def test_sms_fallback_opt_in_revoked_by_disabling_notifications(self):
        with oecommon.database() as db:
            for k,v in (('ble_companion',{}),('ble_companion_saved',{}),('ble_weather_test_last',{})):
                oecommon.put(db,k,v)
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id=k,name='Instinct 2S Solar',group='watch') for k in ('one','two')]))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        self.assertFalse(mobile.change('ble_sms_fallback',True))
        self.assertTrue(mobile.change('ble_notifications_enable','one'))
        self.assertTrue(mobile.change('ble_sms_fallback',True))
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertTrue(mobile.change('ble_companion_start','two'))
        with oecommon.database() as db:self.assertFalse(oecommon.get(db,'ble_companion',{}).get('sms_fallback',False))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        with oecommon.database() as db:self.assertTrue(oecommon.get(db,'ble_companion',{}).get('sms_fallback'))
        self.assertTrue(mobile.change('ble_notifications_disable',True))
        with oecommon.database() as db:
            self.assertFalse(oecommon.get(db,'ble_companion',{}).get('sms_fallback',False))
            self.assertFalse(diagnostics.companion_config_report(db)['features']['notifications'])

if __name__=='__main__':unittest.main(verbosity=2)
