# SPDX-License-Identifier: GPL-3.0-or-later
"""Notification menu inventory, GNCS wire, privacy and companion regression."""
import json
import struct
import unittest
import time
from test_v048 import Phone, Peer, Media
from calls import CallMonitor, CONTROL, UPDATE, DATA, SUBSCRIPTION, ACCEPT
from companion import CompanionSession, MUSIC_COMMAND
from companion_runtime import cumulative_fields
import notifications as n
import gfdi as g
import diagnostics, mobile, oecommon

def item(ident='a',body='private test message',app='messaging-app'):
    return {'x-ayatana-type':'org.ayatana.indicator.messages.messageitem',
            'action':app+'.msg.'+ident,'x-ayatana-message-id':ident,
            'label':'private sender','x-ayatana-subtitle':'private subtitle',
            'x-ayatana-text':body,'x-ayatana-time':1798718400000000}

class Source:
    def __init__(self):self.rows=[item()];self.fail=False
    def read(self):
        if self.fail:raise RuntimeError('private exception')
        return ('ayatana',*n.parse_menu(self.rows))
    def close(self):pass

class Inventory(unittest.TestCase):
    def test_multiple_apps_aggregate_and_utf8_bounds(self):
        rows=[item(body='€'*100),item(app='dekko'),{'x-ayatana-type':'org.ayatana.indicator.messages.sourceitem','label':'3 unread'}]
        notices,sources=n.parse_menu(rows)
        self.assertEqual(len(notices),2);self.assertEqual(sources,1)
        self.assertEqual({r.category for r in notices.values()},{6,12})
        self.assertTrue(all(len(r.body.encode())<=96 for r in notices.values()))
        self.assertEqual(n.category('voicemail.msg.x'),3)
        with self.assertRaises(ValueError):n.parse_menu([item(),item()])
    def test_menu_group_traversal_and_end(self):
        class Menu:
            def __init__(self):self.started=[];self.ended=[];self.fail=False
            def Start(self,groups,timeout):
                group=groups[0];self.started.append(group)
                if group==0:return [(0,0,[{':section':(1,0)}])]
                if self.fail:raise ValueError('bad private payload')
                return [(1,0,[item()])]
            def End(self,groups,timeout):self.ended.append(list(groups))
        class Bus:
            def name_has_owner(self,name):return True
            def get_name_owner(self,name):return ':1.23'
            def get_object(self,*args,**kw):return menu
        class DBus:
            @staticmethod
            def Interface(obj,iface):return obj
            @staticmethod
            def Array(x,signature):return x
        menu=Menu()
        src=n.IndicatorSource.__new__(n.IndicatorSource);src.dbus=DBus;src.bus=Bus()
        label,rows,count=src.read()
        self.assertEqual((label,len(rows),count),('ayatana',1,0))
        self.assertEqual(menu.started,[0,1]);self.assertEqual(menu.ended,[[0,1]])
        menu.fail=True
        with self.assertRaises(ValueError):src.read()
        self.assertEqual(menu.ended,[[0,1],[0,1]])
    def test_inventory_unavailable_is_not_empty_and_counts_are_gauges(self):
        clock=[100];source=Source();m=n.NotificationMonitor(lambda:source,clock=lambda:clock[0],autostart=False)
        m.sample();self.assertEqual(m.status()['notification_phone_count'],1)
        clock[0]+=11;self.assertIsNone(m.snapshot());self.assertNotIn('notification_phone_count',m.status())
        source.fail=True;m.sample();self.assertIsNone(m.snapshot())
        self.assertNotIn('private',json.dumps(m.status()))
        self.assertNotIn('notification_phone_count',cumulative_fields({'notification_phone_count':1,'notification_inventory_success':3}))
        source.fail=False;source.rows=[];m.sample()
        self.assertEqual(m.snapshot(),{});self.assertEqual(m.status()['notification_phone_count'],0)
        m.close();self.assertIsNone(m.snapshot())
    def test_cap_and_duplicate_subscription(self):
        source=Source();source.rows=[item(str(i)) for i in range(20)]
        monitor=n.NotificationMonitor(lambda:source,autostart=False);monitor.sample()
        mirror=n.NotificationMirror(monitor,lambda:True);mirror.subscribe(True)
        packets=[mirror.next_update() for _ in range(16)]
        self.assertTrue(all(p[1]==1 and p[0]==0 for p in packets))
        self.assertIsNone(mirror.next_update())
        self.assertEqual(mirror.status()['notification_omitted_count'],4)
        mirror.subscribe(True);self.assertIsNone(mirror.next_update())
        source.rows.insert(0,item('new'));monitor.sample()
        self.assertEqual(mirror.next_update()[0],2)
        self.assertEqual(mirror.next_update()[:2],b'\0\2')

class Wire(unittest.TestCase):
    def setUp(self):
        self.phone=Phone();self.phone.target=None
        self.call_monitor=CallMonitor(lambda:self.phone,autostart=False)
        self.call_monitor.tick()
        self.source=Source();self.monitor=n.NotificationMonitor(lambda:self.source,autostart=False);self.monitor.sample()
        self.enabled=True;self.calls=True;self.peer=Peer();self.media=Media()
        self.session=CompanionSession(self.peer,123,self.media,call_monitor=self.call_monitor,
            calls_enabled=lambda:self.calls,notification_monitor=self.monitor,notifications_enabled=lambda:self.enabled)
        self.session.initialize(query_types=False)
        self.session.unsolicited(SUBSCRIPTION,b'\1\0',133)
        self.cn=self.session.calls
    def update(self):
        self.cn.refresh_notices()
        k,b,_=self.peer.sent[-1];self.assertEqual(k,UPDATE)
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',UPDATE,0),None)
        return struct.unpack('<BBBBIB',b)
    def request(self,token):
        self.session.unsolicited(CONTROL,struct.pack('<BI',0,token)+b'\0\1\x20\0\3\x60\0\x7f\xff\0\0',135)
    def data_ack(self):
        self.session.unsolicited(g.RESPONSE,struct.pack('<HBB',DATA,0,0),None)
    def test_initial_new_modify_remove_and_payload_crc(self):
        op,flags,cat,count,token,actions=self.update()
        self.assertEqual((op,flags,cat,count,actions),(0,1,12,1,0))
        self.assertGreaterEqual(token,0x80000000)
        self.request(token);k,body,_=self.peer.sent[-1];self.assertEqual(k,DATA)
        self.assertEqual(struct.unpack('<HHH',body[:6]),(len(body[6:]),g.crc16(body[6:]),0))
        self.assertIn(b'private test message',body);self.assertIn(b'private sender',body)
        self.data_ack();self.assertEqual(self.session.status()['notification_data_acks'],1)
        self.source.rows.insert(0,item('b'));self.monitor.sample()
        op,flags,cat,count,new,_=self.update();self.assertEqual((op,flags,count),(0,2,2))
        self.assertNotEqual(token,new)
        self.source.rows[0]=item('b','changed');self.monitor.sample()
        self.assertEqual(self.update()[:4],(1,2,12,2))
        self.source.rows.pop();self.monitor.sample()
        self.assertEqual(self.update()[:5],(2,1,12,1,token))
        before=len(self.peer.sent);self.cn.refresh_notices();self.assertEqual(len(self.peer.sent),before)
        status=diagnostics.companion_report(self.session.status())
        self.assertEqual(status['notification_phone_count'],1)
        self.assertEqual(status['notification_updates_removed'],1)
        self.assertNotIn('private',json.dumps(status))
    def test_refuse_actions_and_stale_or_disabled_content(self):
        token=self.update()[4]
        self.session.unsolicited(CONTROL,struct.pack('<BIB',128,token,ACCEPT),None)
        self.assertEqual(self.phone.actions,[])
        self.assertEqual(self.session.status()['notification_actions_refused'],1)
        self.source.fail=True;self.monitor.sample()
        before=len(self.peer.sent);self.cn.refresh_notices();self.assertEqual(len(self.peer.sent),before)
        self.request(token);self.assertNotEqual(self.peer.sent[-1][0],DATA)
        self.source.fail=False;self.monitor.sample();self.enabled=False
        self.request(token);self.assertNotEqual(self.peer.sent[-1][0],DATA)
        self.cn.cleanup_notices();self.assertEqual(self.peer.sent[-1][0],UPDATE)
        self.assertEqual(self.peer.sent[-1][1][0],2)
    def test_notification_only_without_calls(self):
        self.calls=False;self.assertEqual(self.update()[2],12)
        self.phone.target=(':1.42','/modem/call','private-number','')
        self.call_monitor.tick();before=len(self.peer.sent);self.cn.refresh()
        self.assertEqual(len(self.peer.sent),before)
    def test_call_priority_and_music(self):
        token=self.update()[4];self.request(token)
        self.phone.target=(':1.42','/modem/call','private-number','')
        self.call_monitor.tick();self.cn.refresh()
        ring=self.call_monitor.snapshot();self.assertLess(ring,0x80000000)
        self.assertEqual(self.peer.sent[-1][0],UPDATE)
        self.assertEqual(self.peer.sent[-1][1][2],1)
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',UPDATE,0),None)
        req=struct.pack('<BI',0,ring)+b'\0\1\x20\0'
        self.session.unsolicited(CONTROL,req,136)
        self.assertIsNotNone(self.cn.deferred_call)
        self.data_ack();self.cn.refresh()
        self.assertEqual(self.peer.sent[-1][0],DATA)
        self.data_ack()
        self.session.unsolicited(CONTROL,struct.pack('<BIB',128,ring,ACCEPT),None)
        self.call_monitor.tick();self.assertEqual(self.phone.actions,[ACCEPT])
        self.session.unsolicited(MUSIC_COMMAND,b'\1',None);self.assertEqual(self.media.actions,[1])
    def test_nak_stops_ordinary_without_stopping_calls(self):
        self.cn.refresh_notices()
        self.session.unsolicited(g.RESPONSE,struct.pack('<HB',UPDATE,1),None)
        self.assertTrue(self.session.status()['notification_transport_failed'])
        self.phone.target=(':1.42','/modem/call','private-number','')
        self.call_monitor.tick();self.cn.refresh()
        self.assertEqual(self.peer.sent[-1][1][2],1)

class OptIn(unittest.TestCase):
    def setUp(self):
        with oecommon.database() as db:
            for k,v in (('ble_companion',{}),('ble_companion_saved',{}),('ble_weather_test_last',{})):
                oecommon.put(db,k,v)
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id=k,name='Instinct 2S Solar',group='watch') for k in ('one','two')]))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        for feature in ('music','calls','weather'):self.assertTrue(mobile.change('ble_'+feature+'_enable','one'))
    def get(self,name):
        with oecommon.database() as db:return oecommon.get(db,name,{})
    def test_independent_notification_opt_in_per_watch(self):
        self.assertNotIn('notifications',self.get('ble_companion'))
        self.assertTrue(mobile.change('ble_notifications_enable','one'))
        self.assertTrue(self.get('ble_companion')['notifications'])
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertTrue(mobile.change('ble_companion_start','two'))
        self.assertFalse(self.get('ble_companion').get('notifications',False))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        self.assertTrue(self.get('ble_companion')['notifications'])
        self.assertTrue(mobile.change('ble_notifications_disable',True))
        self.assertFalse(self.get('ble_companion')['notifications'])
        self.assertTrue(self.get('ble_companion')['music'])
        self.assertTrue(self.get('ble_companion')['calls'])
        self.assertTrue(self.get('ble_companion')['weather'])

if __name__=='__main__':unittest.main(verbosity=2)
