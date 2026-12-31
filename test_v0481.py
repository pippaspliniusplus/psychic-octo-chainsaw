# SPDX-License-Identifier: GPL-3.0-or-later
"""Signal, timing, outcome and priority regressions; simulated devices."""
import json
import struct
import unittest
from unittest.mock import MagicMock
from collections import Counter
import test_v048 as old
from test_ble import Peer
from test_v046 import Media
import diagnostics
from calls import (CallMonitor, Ofono, ActionResult, ACCEPT, REJECT, UPDATE,
                   CONTROL, DATA, SUBSCRIPTION, merge_latency, record_latency)
from companion import CompanionSession, Mpris, MUSIC_COMMAND, MUSIC_UPDATE, MUSIC_CAPABILITIES, MUSIC_CONFIGURATION
import gfdi as g

class Clock:
    def __init__(self):self.now=100.
    def __call__(self):return self.now
    def advance(self,seconds):self.now+=seconds

class Backend:
    def __init__(self):
        self.target=(':1.10','/modem/voicecall01','private-number','')
        self.state='incoming'
        self.actions=[]
        self.result=ActionResult(True,False,'timeout')
        self.after='ended'
    def incoming(self):
        return self.target if self.state=='incoming' else None
    def execute(self,target,action,allowed):
        if not allowed():return False
        self.actions.append(action)
        self.state=self.after
        return self.result
    def observe_last(self,target,action):
        return 'observed' if self.state==('ended' if action==REJECT else 'active') else 'ringing' if self.state=='incoming' else 'unknown'
    def close(self):pass

class V0481(unittest.TestCase):
    def setUp(self):
        self.clock=Clock()
        self.backend=Backend()
        self.bus=MagicMock()
        self.monitor=CallMonitor(lambda:self.backend,False,self.bus,self.clock)
    def test_signals_wake_inventory_and_correlate_only_matching_sender_path(self):
        self.assertTrue(self.monitor.status()['call_signal_listening'])
        self.monitor.call_added('/modem/voicecall01',{'State':'incoming','LineIdentification':'private-number'},sender=':1.10')
        self.assertTrue(self.monitor.wake.is_set())
        self.clock.advance(.25)
        self.monitor.tick()
        st=self.monitor.status()
        self.assertEqual(st['call_signal_detected'],1)
        self.assertEqual(st['call_latency']['signal_to_detect']['last_ms'],250)
        self.assertNotIn('private-number',json.dumps(st))
        self.monitor.close()
        self.assertFalse(self.monitor.status()['call_signal_listening'])
        self.assertEqual(self.bus.add_signal_receiver.return_value.remove.call_count,4)
    def test_wrong_signal_and_missing_signal_fallback(self):
        self.monitor.call_added('/modem/voicecall99',{'State':'incoming'},sender=':1.11')
        self.monitor.tick()
        st=self.monitor.status()
        self.assertEqual(st['call_poll_detected'],1)
        self.assertNotIn('signal_to_detect',st['call_latency'])
    def test_signal_registration_failure_polls(self):
        self.bus.add_signal_receiver.side_effect=RuntimeError('test')
        mon=CallMonitor(lambda:self.backend,False,self.bus,self.clock)
        mon.tick()
        self.assertFalse(mon.status()['call_signal_listening'])
        self.assertTrue(mon.status()['call_backend_available'])
        self.assertEqual(mon.status()['call_signal_setup_errors'],1)
    def test_reject_timeout_then_observed_ended_not_false_failure_or_retry(self):
        self.monitor.tick()
        self.assertTrue(self.monitor.request(self.monitor.snapshot(),REJECT,lambda:True))
        self.clock.advance(.1)
        self.monitor.tick()
        st=self.monitor.status()
        self.assertEqual(st['call_method_timeouts'],1)
        self.assertEqual(st['call_method_errors'],1)
        self.assertEqual(st.get('call_action_failed',0),0)
        self.clock.advance(.2)
        self.monitor.tick()
        st=self.monitor.status()
        self.assertEqual(st['call_reject_observed'],1)
        self.assertEqual(st['call_reject_observed_after_error'],1)
        self.assertEqual(st.get('call_action_failed',0),0)
        self.assertEqual(self.backend.actions,[REJECT])
        self.assertGreaterEqual(st['call_latency']['action_to_observed']['last_ms'],199)
    def test_negative_ack_and_still_ringing_is_failure_after_confirmation_window(self):
        self.backend.after='incoming'
        self.monitor.tick()
        self.monitor.request(self.monitor.snapshot(),REJECT,lambda:True)
        self.monitor.tick()
        self.clock.advance(8.1)
        self.monitor.tick()
        self.assertEqual(self.monitor.status()['call_action_failed'],1)
        self.assertEqual(self.backend.actions,[REJECT])
    def test_unknown_outcome_not_mistaken_for_success(self):
        self.backend.after='unknown'
        self.monitor.tick()
        self.monitor.request(self.monitor.snapshot(),REJECT,lambda:True)
        self.monitor.tick()
        self.clock.advance(8.1)
        self.monitor.tick()
        self.assertEqual(self.monitor.status()['call_action_unverified'],1)
        self.assertNotIn('call_reject_observed',self.monitor.status())
    def test_accept_ack_and_observed_active_separate(self):
        self.backend.result=ActionResult(True,True)
        self.backend.after='active'
        self.monitor.tick()
        self.monitor.request(self.monitor.snapshot(),ACCEPT,lambda:True)
        self.monitor.tick()
        self.assertEqual(self.monitor.status()['call_accept_dispatched'],1)
        self.monitor.tick()
        self.assertEqual(self.monitor.status()['call_accept_observed'],1)
    def test_phone_end_before_dispatch_does_not_count_as_reject(self):
        self.monitor.tick()
        self.monitor.request(self.monitor.snapshot(),REJECT,lambda:True)
        self.backend.state='ended'
        self.monitor.tick()
        self.assertEqual(self.monitor.status()['call_action_not_attempted'],1)
        self.assertEqual(self.backend.actions,[])
        self.assertNotIn('call_reject_observed',self.monitor.status())
    def make_session(self,media=None):
        self.monitor.tick()
        p=Peer()
        session=CompanionSession(p,123,media,call_monitor=self.monitor,calls_enabled=lambda:True)
        session.initialize(query_types=False)
        session.calls.clock=self.clock
        session.unsolicited(SUBSCRIPTION,b'\1',None)
        return session,p
    def test_latency_stages_bound_and_match_notification(self):
        session,p=self.make_session()
        self.clock.advance(.2)
        session.calls.refresh()
        token=self.monitor.snapshot()
        self.clock.advance(.3)
        session.unsolicited(g.RESPONSE,struct.pack('<HB',UPDATE,0),None)
        self.clock.advance(.5)
        session.unsolicited(CONTROL,struct.pack('<BI',0,token)+b'\1\x20\0',None)
        self.clock.advance(.1)
        session.unsolicited(g.RESPONSE,struct.pack('<HBB',DATA,0,0),None)
        st=session.status()
        timing=st['call_latency']
        for field in ('detect_to_update','update_write','update_to_ack','update_to_attributes','attributes_to_data','data_to_ack','detect_to_attributes_ack'):
            self.assertEqual(timing[field]['samples'],1,field)
        self.assertAlmostEqual(timing['detect_to_attributes_ack']['last_ms'],1100,delta=2)
        st['call_latency']['raw']={'timestamp':123,'private':'x'}
        st['call_latency']['detect_to_update']['token']=token
        export=diagnostics.companion_report(st)
        self.assertNotIn('raw',export['call_latency'])
        self.assertNotIn('token',export['call_latency']['detect_to_update'])
    def test_overlapping_update_acks_not_correlated(self):
        session,p=self.make_session()
        session.calls.refresh()
        self.backend.state='ended'
        self.monitor.tick()
        session.calls.refresh()
        for _ in range(2):session.unsolicited(g.RESPONSE,struct.pack('<HB',UPDATE,0),None)
        st=session.status()
        self.assertEqual(st['call_update_ack_ambiguous'],2)
        self.assertNotIn('update_to_ack',st['call_latency'])
    def test_priority_does_not_execute_or_reorder_music_commands(self):
        session,p=self.make_session(Media())
        self.assertEqual(session.configuration_payload,b'\x07\xe9\0\0\0\0\0\x10')
        token=self.monitor.snapshot()
        session.calls.refresh()
        p.push(MUSIC_COMMAND,b'\1')
        p.push(CONTROL,struct.pack('<BIB',128,token,REJECT))
        p.push(MUSIC_COMMAND,b'\2')
        session.service_calls()
        self.assertEqual(session.media.actions,[])
        self.assertEqual([msg[1] for msg in session.pending],[b'\1',b'\2'])
        self.assertEqual(session.status()['call_actions_queued'],1)
        for _ in range(2):
            session.last_command=0
            session.unsolicited(*session.next(0))
        self.assertEqual(session.media.actions,[1,2])
    def test_async_media_method_serves_priority_and_is_called_once(self):
        m=Mpris(MagicMock(),lambda obj,kind:MagicMock())
        calls=[]
        handlers=[]
        def method(*args,**kwargs):handlers.append(kwargs);calls.append(args)
        def checkpoint():
            handlers[0]['reply_handler']({'Position':42})
        m.priority_hook=checkpoint
        result=m.priority_call(method,'Read',timeout=1)
        self.assertEqual(result,{'Position':42})
        self.assertEqual(calls,[('Read',)])
        # Music-only call path retains synchronous method signature.
        m.priority_hook=None
        simple=MagicMock(return_value=123)
        self.assertEqual(m.priority_call(simple,'Position',timeout=1),123)
        simple.assert_called_once_with('Position',timeout=1)
    def test_async_media_wait_sends_ring_before_reply(self):
        # Simulate GLib delivering an asynchronous media response only AFTER
        # the call worker detects a ring. Ensure the actual UPDATE was written
        # and a queued music command was left in order before reply completion.
        self.backend.state='ended'
        self.monitor.tick()
        peer=Peer()
        callbacks=[]
        pumps=[0]
        class Blue:
            def pump(inner):
                pumps[0]+=1
                if callbacks:
                    if pumps[0]==1:
                        self.backend.state='incoming'
                        self.monitor.tick()
                        peer.push(MUSIC_COMMAND,b'\1')
                    elif pumps[0]>=2 and any(k==UPDATE for k,_,_ in peer.sent):
                        callbacks.pop()(123)
        peer.bluez=Blue()
        media=Mpris(MagicMock(),lambda obj,kind:MagicMock())
        session=CompanionSession(peer,123,media,call_monitor=self.monitor,calls_enabled=lambda:True)
        session.initialize(query_types=False)
        session.unsolicited(SUBSCRIPTION,b'\1',None)
        def pending(*args,**kwargs):callbacks.append(kwargs['reply_handler'])
        self.assertEqual(media.priority_call(pending,timeout=.5),123)
        self.assertTrue(any(k==UPDATE for k,_,_ in peer.sent))
        self.assertEqual([msg[0] for msg in session.pending],[MUSIC_COMMAND])
    def test_latency_merges_maximum_not_sum(self):
        a,b={},{}
        record_latency(a,'update_write',.4)
        record_latency(b,'update_write',.1)
        result=merge_latency(a,b)['update_write']
        self.assertEqual(result,dict(samples=2,total_ms=500,max_ms=400,last_ms=100))

class OfonoObservation(old.OfonoTests):
    def test_reject_observation_requires_same_daemon_and_modem(self):
        target=self.ofono.incoming()
        self.vcm.GetCalls.return_value=[]
        self.ofono.incoming()
        self.assertEqual(self.ofono.observe_last(target,REJECT),'observed')
        self.assertEqual(self.ofono.observe_last(target,ACCEPT),'unknown')
        self.dbus.GetNameOwner.return_value=':1.11'
        self.ofono.incoming()
        self.assertEqual(self.ofono.observe_last(target,REJECT),'unknown')
    def test_method_error_denotes_attempt_not_retry(self):
        target=self.ofono.incoming()
        self.call.Hangup.side_effect=RuntimeError('private error')
        result=self.ofono.execute(target,REJECT,lambda:True)
        self.assertTrue(result.attempted)
        self.assertFalse(result.acknowledged)
        self.call.Hangup.assert_called_once_with(timeout=3)
    def test_active_call_start_time_change_is_observed(self):
        target=self.ofono.incoming()
        self.props['State']='active'
        self.props['StartTime']='private-time'
        self.ofono.incoming()
        self.assertEqual(self.ofono.observe_last(target,ACCEPT),'observed')
        self.assertEqual(self.ofono.observe_last(target,REJECT),'unknown')

if __name__=='__main__':unittest.main()
