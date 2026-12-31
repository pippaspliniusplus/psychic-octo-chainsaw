# SPDX-License-Identifier: GPL-3.0-or-later
"""Native-first notification recovery, exact pre-call evidence and privacy."""
import json,time,unittest
from unittest.mock import MagicMock
import test_v0498 as previous
from companion import NotificationAwareResume,Mpris,CompanionSession,PLAYER_IFACE,PROPS,POST_CALL_SMS_WINDOW
from calls import CallMonitor,SmsMonitor
from companion_runtime import CompanionRuntime
from test_v047 import FakeMediaBus
from test_ble import Peer
import diagnostics,mobile,oecommon

class SignalBus:
    def __init__(self):self.matches=[];self.fail=False
    def add_signal_receiver(self,callback,**kw):
        if self.fail:raise RuntimeError('private exception')
        match=MagicMock();self.matches.append((callback,kw,match));return match

class Player(previous.Player):
    def __init__(self):super().__init__();self.other=None;self.preferred=[]
    def resume_sample(self,preferred=None):
        self.preferred.append(preferred)
        if self.other is not None and preferred is None:return self.other,'Playing'
        return self.key,self.state
    def resume_exact(self,key,allowed):
        if self.other is not None:return False
        return super().resume_exact(key,allowed)

class Recovery(unittest.TestCase):
    sample=previous.Lifecycle.sample
    def setUp(self):
        self.clock=[100.];self.phone=previous.Phone();self.player=Player();self.enabled=True;self.sms_on=False
        self.monitor=CallMonitor(lambda:self.phone,autostart=False,clock=lambda:self.clock[0]);self.monitor.tick()
        self.bus=SignalBus();self.sms=SmsMonitor(self.bus,clock=lambda:self.clock[0])
        self.resume=NotificationAwareResume(self.player,self.monitor,lambda:self.enabled,lambda:self.sms_on,self.sms,clock=lambda:self.clock[0])
    def signal(self):
        self.clock[0]+=.1;self.sms.arrival('private SMS body',{'Sender':'private number'})
    def wait(self,n):
        for _ in range(n):self.sample(1)
    def call(self):
        self.sample();self.sample(.5,['incoming'],'Paused');self.sample(1,['active'])
        self.assertEqual(self.resume.cause,'call');self.assertTrue(self.resume.paused)
    def end_call(self):self.sample(.5,[])
    def stand_sms(self):
        self.enabled=False;self.sms_on=True;self.sample();self.signal();self.sample(.5,status='Paused')
        self.assertEqual(self.resume.cause,'sms');self.assertTrue(self.resume.paused)

    def test_native_call_grace_and_one_exact_command(self):
        self.call();self.end_call();self.wait(11)
        self.assertFalse(self.player.actions)
        self.wait(1);self.assertEqual(len(self.player.actions),1)
        self.sample(.5,status='Playing');self.wait(5)
        self.assertEqual(self.resume.last_result,'stable')
        self.assertEqual(self.resume.counts['music_resume_call_attempted'],1)

    def test_natural_call_resume_takes_priority(self):
        self.call();self.end_call();self.wait(4);self.sample(.5,status='Playing');self.wait(5)
        self.assertFalse(self.player.actions);self.assertEqual(self.resume.last_result,'stable')
        self.assertEqual(self.resume.resume_source,'natural')

    def test_sms_during_call_grace_delays_only_call_attempt(self):
        self.call();self.end_call();self.wait(10);self.signal();self.sample(.1);self.wait(7)
        self.assertFalse(self.player.actions)
        self.wait(1);self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.resume.cause,'call')

    def test_post_call_mailbox_sms_after_verified_resume(self):
        self.call();self.end_call();self.wait(12);self.sample(.5,status='Playing');self.wait(5)
        self.assertEqual(len(self.player.actions),1);self.assertEqual(self.resume.last_result,'stable')
        self.signal();self.sample(.2,status='Paused')
        self.assertEqual(self.resume.cause,'post-call-sms');self.wait(7)
        self.assertEqual(len(self.player.actions),1);self.wait(1)
        self.assertEqual(len(self.player.actions),2)
        self.assertEqual(self.resume.counts['music_resume_post_call_sms_attempted'],1)
        self.sample(.5,status='Playing');self.wait(5)
        self.assertEqual(self.resume.last_result,'stable')
        # Further SMS signals in the same post-call window cannot trigger
        # another call-linked recovery. Standalone opt-in is still off.
        self.signal();self.sample(.2,status='Paused');self.wait(12)
        self.assertEqual(len(self.player.actions),2)

    def test_post_call_sms_during_verification_is_distinct_episode(self):
        self.call();self.end_call();self.wait(12);self.sample(.4,status='Playing');self.wait(1)
        self.signal();self.sample(.2,status='Paused');self.assertEqual(self.resume.cause,'post-call-sms')
        self.assertEqual(self.resume.counts['music_resume_superseded_sms'],1)
        self.wait(2);self.sample(.5,status='Playing');self.wait(5)
        self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.resume.resume_source,'natural')

    def test_sms_has_separate_playing_evidence_after_call_skipped(self):
        self.sample(status='Paused');self.sample(.5,['incoming']);self.sample(.5,['active']);self.end_call()
        self.assertFalse(self.player.actions)
        self.assertEqual(self.resume.pre_call_evidence,'no-recent-playing')
        self.sample(.5,status='Playing');self.wait(2);self.signal();self.sample(.2,status='Paused')
        self.assertEqual(self.resume.cause,'post-call-sms');self.wait(8)
        self.assertEqual(len(self.player.actions),1)

    def test_manual_during_call_blocks_post_call_sms_context(self):
        self.call();self.resume.manual('pause');self.end_call();self.sample(.5,status='Playing')
        self.signal();self.sample(.2,status='Paused');self.wait(12)
        self.assertFalse(self.player.actions)

    def test_sms_after_unrelated_call_window_is_not_call_recovery(self):
        self.call();self.end_call();self.sample(.5,status='Playing');self.wait(int(POST_CALL_SMS_WINDOW)+1)
        self.signal();self.sample(.2,status='Paused');self.wait(12)
        self.assertFalse(self.player.actions);self.assertIsNone(self.resume.key)

    def test_standalone_sms_off_never_dispatches(self):
        self.sample();self.signal();self.sample(.2,status='Paused');self.wait(15)
        self.assertFalse(self.player.actions);self.assertIn('sms-no-eligible-playing',[x['event'] for x in self.resume.events])

    def test_standalone_sms_on_observes_native_recovery_first(self):
        self.stand_sms();self.wait(2);self.sample(.2,status='Playing');self.wait(5)
        self.assertFalse(self.player.actions);self.assertEqual(self.resume.last_result,'stable')
        self.assertEqual(self.resume.cause,'sms')

    def test_standalone_sms_confirmed_pause_and_quiet_gate(self):
        self.stand_sms();self.wait(7);self.assertFalse(self.player.actions)
        self.wait(1);self.assertEqual(len(self.player.actions),1)
        self.sample(.5,status='Playing');self.sample(.5,status='Paused');self.wait(10)
        self.assertEqual(self.resume.last_result,'interrupted');self.assertEqual(len(self.player.actions),1)

    def test_sms_burst_coalesces_before_dispatch(self):
        self.stand_sms();self.wait(6);self.signal();self.sample(.1);self.wait(7)
        self.assertFalse(self.player.actions);self.wait(1);self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.sms.report()['sms_signals_received'],2)

    def test_sms_while_previously_paused_is_not_authority(self):
        self.enabled=False;self.sms_on=True;self.sample(status='Paused');self.signal();self.sample(.1);self.wait(20)
        self.assertFalse(self.player.actions);self.assertIsNone(self.resume.key)

    def test_sms_without_pause_expires(self):
        self.enabled=False;self.sms_on=True;self.sample();self.signal();self.sample(.1);self.wait(5)
        self.assertEqual(self.resume.last_result,'sms-no-pause');self.assertFalse(self.player.actions)
        self.sample(.1,status='Paused');self.wait(10);self.assertFalse(self.player.actions)

    def test_plain_pause_without_sms_never_resumes(self):
        self.enabled=False;self.sms_on=True;self.sample();self.sample(.5,status='Paused');self.wait(20)
        self.assertFalse(self.player.actions)

    def test_user_command_during_sms_revokes_authority(self):
        self.stand_sms();self.resume.manual('pause');self.wait(15)
        self.assertEqual(self.resume.last_result,'cancelled-manual');self.assertFalse(self.player.actions)

    def test_sms_pause_then_new_call_or_inventory_loss_cancels(self):
        self.stand_sms();self.sample(.5,['incoming']);self.wait(10)
        self.assertEqual(self.resume.last_result,'cancelled-new-call');self.assertFalse(self.player.actions)
        self.sample(.5,[],status='Playing');self.signal();self.sample(.2,status='Paused');self.phone.fail=True;self.sample(.5)
        self.assertEqual(self.resume.last_result,'cancelled-inventory');self.assertFalse(self.player.actions)

    def test_pre_call_original_survives_temporary_selected_player(self):
        self.sample();original=self.player.key;self.player.other=('notification',':other','/other',('other',))
        self.sample(.5,['incoming'],'Paused');self.assertEqual(self.resume.key,original)
        self.assertEqual(self.resume.pre_call_evidence,'matched-prior-playing')
        self.player.other=None;self.sample(1,['active']);self.end_call();self.wait(12)
        self.assertEqual(self.player.actions,[original])

    def test_original_missing_at_call_start_never_arms(self):
        self.sample();self.player.key=('other',':other','/other',('other',))
        self.sample(.5,['incoming'],'Paused');self.end_call();self.wait(20)
        self.assertIsNone(self.resume.key);self.assertFalse(self.player.actions)
        self.assertEqual(self.resume.pre_call_evidence,'original-unavailable')

    def test_new_sms_between_check_and_dispatch_revokes_play(self):
        self.stand_sms();original=self.player.resume_exact
        def changed(key,allowed):
            self.signal();return original(key,allowed)
        self.player.resume_exact=changed;self.wait(10)
        self.assertEqual(self.resume.last_result,'refused');self.assertFalse(self.player.actions)

    def test_opt_out_unregisters_signal_receivers(self):
        self.stand_sms();self.sms_on=False;self.sample(.5)
        self.assertEqual(self.resume.last_result,'cancelled-disabled');self.assertIsNone(self.sms.snapshot())
        self.assertTrue(all(x[2].remove.call_count==1 for x in self.bus.matches))
        self.signal();self.wait(10);self.assertEqual(self.sms.report()['sms_signals_received'],1)
        self.assertFalse(self.player.actions)

    def test_private_events_and_reconnect_retention(self):
        self.stand_sms();self.wait(8);self.sample(.5,status='Playing');self.wait(5)
        record=dict(self.resume.report(),**self.monitor.status());record['media_playback_events']=[dict(event='paused',utc_ms=10,elapsed_ms=2,identity='private track')]
        class Session:
            calls=weather=None
            def status(self):return record
            def close(self):pass
        reports=[];rt=CompanionRuntime(reports.append,lambda:{},lambda:0);rt.session=Session();rt.attempts=1
        rt.publish('connected');rt.close();rt.publish('waiting-device')
        clean=diagnostics.companion_report(reports[-1])
        self.assertEqual(clean['music_resume_cause'],'sms');self.assertEqual(clean['sms_signals_received'],1)
        self.assertEqual(clean['music_resume_sms_attempted'],1);self.assertEqual(clean['media_playback_events'][0]['session'],1)
        self.assertIn('sms-received',[e['event'] for e in clean['music_resume_events']]);self.assertNotIn('private',json.dumps(clean))
        self.assertEqual(clean['sms_arrival_events'][0]['session'],1)
        self.assertEqual(clean['call_lifecycle_events'][0]['event'],'call-idle')

class Integration(unittest.TestCase):
    def test_signal_filters_and_no_content_retention(self):
        b=SignalBus();s=SmsMonitor(b);s.set_enabled(True)
        self.assertEqual([x[1]['signal_name'] for x in b.matches],['IncomingMessage','ImmediateMessage'])
        self.assertTrue(all(x[1]['bus_name']=='org.ofono' and x[1]['dbus_interface']=='org.ofono.MessageManager' for x in b.matches))
        b.matches[0][0]('private SMS',{'Sender':'private phone'})
        self.assertEqual(s.report()['sms_signals_received'],1);self.assertNotIn('private',str(s.snapshot()))
        s.close();s.arrival('private',{});self.assertIsNone(s.snapshot())
        b.fail=True;s.set_enabled(True);self.assertEqual(s.report()['sms_signal_state'],'registration-failed')

    def test_passive_playback_state_events_no_resume_opt_in(self):
        b=FakeMediaBus();clock=[100.];m=Mpris(b,b.interface,clock=lambda:clock[0]);m.snapshot()
        b.info['PlaybackStatus']='Paused';b.signal();clock[0]+=1;m.snapshot()
        b.info['PlaybackStatus']='Playing';b.signal();clock[0]+=1;m.snapshot()
        self.assertEqual([e['event'] for e in m.playback_events],['playing','paused','playing'])
        self.assertNotIn('Private title',json.dumps(list(m.playback_events)))
        b.player.Play.assert_not_called();b.player.Pause.assert_not_called()

    def test_real_mpris_original_sample_without_switching_selected_player(self):
        b=FakeMediaBus();name=b.names[0];other='org.mpris.MediaPlayer2.notification'
        b.player.GetNameOwner.side_effect=lambda n,**kw:':original' if n==name else ':notification'
        b.props.GetAll.side_effect=lambda *a,**kw:dict(b.info)
        m=Mpris(b,b.interface);m.choose(force=True);key,status=m.resume_sample()
        self.assertEqual(status,'Playing');b.info['PlaybackStatus']='Paused'
        notification=MagicMock();notification.GetAll.return_value=dict(b.info,PlaybackStatus='Playing',Metadata={'mpris:trackid':'/notice'})
        original_interface=b.interface
        m.interface=lambda obj,kind:notification if obj==other and kind==PROPS else original_interface(obj,kind)
        b.names.append(other);m.choose(force=True)
        self.assertEqual(m.previous,other)
        self.assertEqual(m.resume_sample(key),(key,'Paused'));self.assertEqual(m.previous,other)
        self.assertIsNone(m.resume_observation()[1]);self.assertFalse(m.resume_exact(key,lambda:True))
        b.player.Play.assert_not_called()

    def test_companion_uses_notification_aware_resume(self):
        monitor=CallMonitor(lambda:previous.Phone(),autostart=False)
        b=SignalBus();sms=SmsMonitor(b)
        session=CompanionSession(Peer(),1,media=Player(),call_monitor=monitor,sms_monitor=sms)
        self.assertIsInstance(session.music_resume,NotificationAwareResume)
        self.assertIs(session.music_resume.sms_monitor,sms)
        session.close()

    def test_sms_pref_is_independent_and_saved_without_identifiers(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_companion',{});oecommon.put(db,'ble_companion_saved',{});oecommon.put(db,'ble_companion_config_events',[])
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id='private-watch',name='Instinct 2S Solar',group='watch')]))
        self.assertTrue(mobile.change('ble_companion_start','private-watch'))
        self.assertFalse(mobile.change('ble_music_resume_sms',True))
        for k in ('ble_music_enable','ble_calls_enable'):self.assertTrue(mobile.change(k,'private-watch'))
        self.assertTrue(mobile.change('ble_music_resume_sms',True))
        self.assertTrue(mobile.change('ble_music_resume',False))
        self.assertTrue(mobile.change('ble_companion_stop',True));self.assertTrue(mobile.change('ble_companion_start','private-watch'))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion');self.assertTrue(cfg['music_resume_sms']);self.assertFalse(cfg['music_resume'])
            out=diagnostics.companion_config_report(db);self.assertNotIn('private-watch',json.dumps(out))
            self.assertIn('sms-resume-enabled',[e['action'] for e in out['events']])
        self.assertTrue(mobile.change('ble_calls_disable',True))
        with oecommon.database() as db:self.assertNotIn('music_resume_sms',oecommon.get(db,'ble_companion'))

if __name__=='__main__':unittest.main(verbosity=2)
