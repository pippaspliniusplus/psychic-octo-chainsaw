# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulated legacy GNCS wire and oFono regressions; no real calls are placed."""
import json
import struct
import time
import unittest
from unittest.mock import MagicMock, patch
from collections import Counter
from test_ble import Peer
from test_v046 import Media
import gfdi as g
import mobile, oecommon, diagnostics
from calls import (CallMonitor, Ofono, ACCEPT, REJECT, UPDATE, CONTROL, DATA, SUBSCRIPTION,
                   ACTIONS, APP_ID, VC, VCM, call_attributes)
from companion import CompanionSession, MUSIC_CONFIGURATION, MUSIC_COMMAND, MUSIC_CAPABILITIES, MUSIC_UPDATE
from companion_runtime import CompanionRuntime

class Phone:
    def __init__(self):
        self.target=(':1.42','/modem/voicecall01','private-number','')
        self.actions=[]
        self.failed=False
    def incoming(self):
        if self.failed:raise RuntimeError('private exception')
        return self.target
    def execute(self,target,action,authorized):
        if not authorized() or self.target!=target:return False
        self.actions.append(action)
        self.target=None
        return True
    def close(self):pass

class Calls(unittest.TestCase):
    def setUp(self):
        self.phone=Phone()
        self.monitor=CallMonitor(lambda:self.phone,autostart=False)
        self.monitor.tick()
        self.peer=Peer()
        self.opt_in=True
        self.media=Media()
        self.session=CompanionSession(self.peer,123,self.media,call_monitor=self.monitor,calls_enabled=lambda:self.opt_in)
        self.session.initialize(query_types=False)
    def subscribe(self):
        self.session.unsolicited(SUBSCRIPTION,b'\x01\0',133)
        self.assertEqual(self.peer.sent[-1],(g.RESPONSE,struct.pack('<HB',SUBSCRIPTION,0)+b'\0\1\0',133))
        self.session.calls.refresh()
        return self.monitor.snapshot()
    def action(self,token,code=ACCEPT,extra=b''):
        self.session.unsolicited(CONTROL,struct.pack('<BIB',128,token,code)+extra,134)
    def test_config_preserves_music_bits_and_calls_are_opt_in(self):
        self.assertEqual(self.session.configuration_payload,b'\x07\xe9\0\0\0\0\0\x10')
        normal=CompanionSession(Peer(),123,self.media)
        self.assertEqual(normal.configuration_payload,MUSIC_CONFIGURATION)
        normal.unsolicited(CONTROL,b'\x80',None)
        self.assertEqual(normal.transport.sent[-1][1],struct.pack('<HB',CONTROL,2))
    def test_ring_and_bounded_attribute_reply(self):
        token=self.subscribe()
        self.assertEqual(self.peer.sent[-1],(UPDATE,struct.pack('<BBBBIB',0,0x12,1,1,token,2),None))
        req=struct.pack('<BI',0,token)+b'\0\1\x20\0\x7f\xff\0\0\x04'
        self.session.unsolicited(CONTROL,req,135)
        self.assertEqual(self.peer.sent[-2][1],struct.pack('<HB',CONTROL,0)+b'\0\0')
        kind,body,_=self.peer.sent[-1]
        self.assertEqual(kind,DATA)
        size,crc,offset=struct.unpack('<HHH',body[:6])
        self.assertEqual((size,crc,offset),(len(body[6:]),g.crc16(body[6:]),0))
        self.assertIn(ACTIONS,body)
        self.assertIn(APP_ID,body)
        self.assertNotIn(b'private-number',body)
        self.session.unsolicited(g.RESPONSE,struct.pack('<HBB',DATA,0,0),None)
        self.assertEqual(self.peer.sent[-1][1],struct.pack('<HBB',DATA,0,0))
        self.assertEqual(self.session.status()['call_data_ack_ok'],1)
    def test_accept_and_reject_once_and_remove(self):
        for code in (ACCEPT,REJECT):
            self.phone.target=(':1.42','/modem/voicecall01','private-number','')
            self.monitor.tick()
            token=self.subscribe()
            self.action(token,code)
            self.action(token,code)
            self.assertEqual(self.phone.actions,[] if code==ACCEPT else [ACCEPT])
            self.monitor.tick()
            self.assertEqual(self.phone.actions,[ACCEPT] if code==ACCEPT else [ACCEPT,REJECT])
            self.session.calls.refresh()
            self.assertEqual(self.peer.sent[-1][1],struct.pack('<BBBBIB',2,0x12,1,0,token,0))
            self.monitor.tick()
    def test_stale_id_wrong_action_malformed_and_revocation(self):
        token=self.subscribe()
        self.action(token^1)
        self.action(token,94) # SMS reply is intentionally not accepted
        self.action(token,ACCEPT,b'text\0')
        self.assertEqual(self.phone.actions,[])
        self.action(token)
        self.opt_in=False # queued but not yet dispatched
        self.monitor.tick()
        self.assertEqual(self.phone.actions,[])
        self.assertEqual(self.monitor.status()['call_action_failed'],1)
    def test_phone_answered_or_ended_before_dispatch(self):
        token=self.subscribe()
        self.action(token,REJECT)
        self.phone.target=None
        self.monitor.tick()
        self.assertEqual(self.phone.actions,[])
    def test_closed_lease_revokes_queued_action(self):
        self.action(self.subscribe())
        self.session.close()
        self.monitor.tick()
        self.assertEqual(self.phone.actions,[])
    def test_new_ring_cannot_receive_old_action(self):
        token=self.subscribe()
        self.phone.target=(':1.42','/modem/voicecall02','private-number','')
        self.monitor.tick()
        self.session.calls.refresh()
        self.action(token,REJECT)
        self.monitor.tick()
        self.assertEqual(self.phone.actions,[])
    def test_backend_failure_does_not_break_metadata_and_commands(self):
        self.subscribe()
        self.phone.failed=True
        self.monitor.tick()
        self.session.calls.refresh()
        self.session.unsolicited(MUSIC_CAPABILITIES,b'',None)
        self.session.refresh_media()
        self.assertTrue(any(k==MUSIC_UPDATE for k,_,_ in self.peer.sent))
        self.session.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(self.media.actions,[1])
        self.assertFalse(self.session.status()['call_backend_available'])
        self.assertEqual(self.session.status()['call_backend_errors'],1)
    def test_backend_issue_allowlist(self):
        class Denied(Exception):
            def get_dbus_name(self):return 'org.freedesktop.DBus.Error.AccessDenied'
        self.phone.incoming=MagicMock(side_effect=Denied('private-number'))
        self.monitor.tick()
        result=diagnostics.companion_report(self.session.status())
        self.assertEqual(result['call_backend_issue'],'permission-denied')
        self.assertEqual(result['call_permission_errors'],1)
        self.assertNotIn('private-number',json.dumps(result))
    def test_interleaved_call_music_wire(self):
        token=self.subscribe()
        self.session.unsolicited(MUSIC_CAPABILITIES,b'',131)
        self.session.refresh_media()
        self.assertTrue(any(k==MUSIC_UPDATE for k,_,_ in self.peer.sent))
        self.action(token)
        self.session.unsolicited(MUSIC_COMMAND,b'\x02',None)
        self.monitor.tick()
        self.assertEqual(self.phone.actions,[ACCEPT])
        self.assertEqual(self.media.actions,[2])
    def test_disabled_subscription_cannot_offer_calls(self):
        self.opt_in=False
        self.session.unsolicited(SUBSCRIPTION,b'\1',None)
        self.session.calls.refresh()
        self.assertFalse(self.session.status()['call_subscribed'])
        self.assertFalse(any(k==UPDATE for k,_,_ in self.peer.sent))
    def test_export_is_structural_only(self):
        token=self.subscribe()
        self.action(token)
        self.monitor.tick()
        row=self.session.status()
        row.update(caller='private-number',call_id=token,ofono_path='/modem/voicecall01',raw='secret')
        result=diagnostics.companion_report(row)
        self.assertEqual(result['call_accept_dispatched'],1)
        for key in ('caller','call_id','ofono_path','raw'):self.assertNotIn(key,result)
        self.assertNotIn('private-number',json.dumps(result))
    def test_malformed_attrs_and_action_without_subscription(self):
        token=self.monitor.snapshot()
        self.action(token)
        self.monitor.tick()
        self.assertEqual(self.phone.actions,[])
        for bad in (b'\0',struct.pack('<BI',0,token)+b'\xff',struct.pack('<BI',0,token)+b'\x7f\0'):
            with self.assertRaises(ValueError):call_attributes(bad)
    def test_app_enable_disable_independent_and_no_switch_carryover(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_companion',{})
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id=k,name='Instinct 2S Solar',group='watch') for k in ('one','two')]))
        self.assertFalse(mobile.change('ble_calls_enable','one'))
        self.assertTrue(mobile.change('ble_companion_start','one'))
        self.assertTrue(mobile.change('ble_music_enable','one'))
        self.assertTrue(mobile.change('ble_calls_enable','one'))
        self.assertTrue(mobile.change('ble_calls_disable',True))
        self.assertTrue(mobile.change('ble_calls_enable','one'))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion',{})
            self.assertTrue(cfg['calls'] and cfg['music'])
        self.assertTrue(mobile.change('ble_music_disable',True))
        with oecommon.database() as db:self.assertTrue(oecommon.get(db,'ble_companion',{})['calls'])
        self.assertTrue(mobile.change('ble_companion_start','two'))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion',{})
            self.assertFalse(cfg['calls'] or cfg['music'])

class OfonoTests(unittest.TestCase):
    def setUp(self):
        self.manager=MagicMock()
        self.manager.GetModems.return_value=[('/modem',{'Interfaces':[VCM]})]
        self.dbus=MagicMock()
        self.dbus.GetNameOwner.return_value=':1.10'
        self.vcm=MagicMock()
        self.call=MagicMock()
        self.props={'State':'incoming','LineIdentification':'private-number'}
        self.vcm.GetCalls.return_value=[('/modem/voicecall01',self.props)]
        self.call.GetProperties.return_value=self.props
        bus=MagicMock()
        bus.get_object.side_effect=lambda owner,path,introspect: path
        self.ofono=Ofono(bus,lambda obj,iface:{'org.freedesktop.DBus':self.dbus,'org.ofono.Manager':self.manager,VCM:self.vcm,VC:self.call}[iface])
    def test_exact_call_methods(self):
        target=self.ofono.incoming()
        self.assertTrue(self.ofono.execute(target,ACCEPT,lambda:True))
        self.call.Answer.assert_called_once_with(timeout=3)
        self.assertTrue(self.ofono.execute(target,REJECT,lambda:True))
        self.call.Hangup.assert_called_once_with(timeout=3)
    def test_active_waiting_multiple_changed_owner_or_disabled_not_controlled(self):
        target=self.ofono.incoming()
        for state in ('active','waiting','dialing','disconnected'):
            self.props['State']=state
            self.assertFalse(self.ofono.execute(target,REJECT,lambda:True))
        self.props['State']='incoming'
        self.vcm.GetCalls.return_value.append(('/modem/voicecall02',{'State':'active'}))
        self.assertFalse(self.ofono.execute(target,REJECT,lambda:True))
        self.vcm.GetCalls.return_value.pop()
        self.dbus.GetNameOwner.return_value=':1.11'
        self.assertFalse(self.ofono.execute(target,ACCEPT,lambda:True))
        self.assertFalse(self.ofono.execute(target,ACCEPT,lambda:False))
        self.call.Answer.assert_not_called()
        self.call.Hangup.assert_not_called()
    def test_state_changes_after_inventory(self):
        target=self.ofono.incoming()
        self.call.GetProperties.return_value={'State':'active','LineIdentification':'private-number'}
        self.assertFalse(self.ofono.execute(target,REJECT,lambda:True))
        self.call.Hangup.assert_not_called()

if __name__=='__main__':unittest.main()
