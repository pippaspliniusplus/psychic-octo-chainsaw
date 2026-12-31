# SPDX-License-Identifier: GPL-3.0-or-later
"""Delayed SMS correlation: reproduce the 0.50.0 hardware timeline."""
import json,unittest
import test_v050 as base
from companion import DELAYED_SMS_WINDOW
from companion_runtime import CompanionRuntime
import diagnostics

class DelayedRecovery(unittest.TestCase):
    setUp=base.Recovery.setUp
    sample=base.Recovery.sample
    signal=base.Recovery.signal
    wait=base.Recovery.wait
    call=base.Recovery.call
    end_call=base.Recovery.end_call
    def pause_after_call(self,advance=True,position=True):
        self.call();self.end_call()
        self.player.advance=advance
        if not position:self.player.position=None
        self.sample(.581,status='Playing');self.sample(1.109)
        self.sample(.389,status='Paused')
        self.assertEqual(self.resume.last_result,'interrupted')
        self.assertFalse(self.player.actions)
    def delayed_signal(self):
        self.wait(7);self.sample(.632);self.signal();self.sample(.732)
    def assert_no_resume(self):
        self.wait(20);self.assertFalse(self.player.actions)
    def test_exact_hardware_timing_native_then_delayed_mailbox(self):
        self.pause_after_call();self.assertIsNotNone(self.resume.delayed_pause)
        self.delayed_signal();self.assertEqual(self.resume.cause,'post-call-sms')
        self.assertEqual(self.resume.delayed_state,'sms-correlated')
        self.assertAlmostEqual(self.resume.delayed_sms_ms,7732,delta=2)
        self.assertTrue(self.resume.paused)
        self.assertFalse(self.sms_on)
        self.wait(7);self.assertFalse(self.player.actions)
        self.wait(1);self.assertEqual(self.player.actions,[self.player.key])
        self.sample(.5,status='Playing');self.wait(5)
        self.assertEqual(self.resume.last_result,'stable')
        report=self.resume.report()
        self.assertEqual(report['music_resume_delayed_sms_correlated'],1)
        self.assertEqual(report['music_resume_post_call_sms_attempted'],1)
        self.assertEqual(report['music_resume_pause_utc_ms'],report['music_resume_delayed_pause_utc_ms'])
        self.signal();self.sample(.5,status='Paused');self.wait(15)
        self.assertEqual(len(self.player.actions),1)

    def test_delayed_signal_without_playing_progress_refused(self):
        self.pause_after_call(advance=False);self.assertIsNone(self.resume.delayed_pause)
        self.delayed_signal();self.assert_no_resume()
    def test_frozen_position_after_earlier_advance_not_authority(self):
        self.call();self.end_call();self.sample(.5,status='Playing');self.sample(1)
        self.player.advance=False;self.wait(4);self.sample(.5,status='Paused')
        self.assertIsNone(self.resume.delayed_pause);self.delayed_signal();self.assert_no_resume()
    def test_delayed_sms_after_explicit_call_play_is_distinct(self):
        self.call();self.end_call();self.wait(12)
        self.assertEqual(len(self.player.actions),1)
        self.sample(.5,status='Playing');self.wait(5);self.sample(.5,status='Paused')
        self.assertIsNotNone(self.resume.delayed_pause)
        self.delayed_signal();self.wait(8);self.assertEqual(len(self.player.actions),2)
        self.sample(.5,status='Playing');self.wait(5)
        self.assertEqual(self.resume.last_result,'stable')
    def test_call_window_expiry_revokes_delayed_pause(self):
        self.call();self.end_call();self.sample(.5,status='Playing');self.wait(40)
        self.sample(.5,status='Paused');self.assertIsNotNone(self.resume.delayed_pause)
        self.delayed_signal();self.assert_no_resume()
    def test_final_dispatch_guard_refuses_seek_during_dbus(self):
        self.pause_after_call();self.delayed_signal()
        original=self.player.resume_exact
        def changed(key,allowed):
            self.player.seek+=1
            return original(key,allowed)
        self.player.resume_exact=changed;self.wait(8)
        self.assertEqual(self.resume.last_result,'refused');self.assert_no_resume()
    def test_status_only_is_not_delayed_authority(self):
        self.pause_after_call(position=False);self.assertIsNone(self.resume.delayed_pause)
        self.delayed_signal();self.assert_no_resume()
    def test_no_sms_never_resumes_and_candidate_expires(self):
        self.pause_after_call();self.wait(16)
        self.assertIsNone(self.resume.delayed_pause);self.assertEqual(self.resume.delayed_state,'expired')
        self.assert_no_resume()
    def test_late_signal_not_authority(self):
        self.pause_after_call();self.wait(16);self.signal();self.sample(.5)
        self.assert_no_resume()
    def test_arrival_within_15_seconds_even_if_processed_just_after(self):
        self.pause_after_call();self.wait(14);self.sample(.7);self.signal();self.sample(.5)
        self.assertEqual(self.resume.delayed_state,'sms-correlated')
        self.assertLess(self.resume.delayed_sms_ms,15000)
        self.wait(8);self.assertEqual(len(self.player.actions),1)
    def test_watch_pause_revokes_retained_evidence(self):
        self.pause_after_call();self.resume.manual('pause')
        self.assertEqual(self.resume.delayed_state,'revoked')
        self.delayed_signal();self.assert_no_resume()
    def test_watch_next_revokes_after_correlation(self):
        self.pause_after_call();self.delayed_signal();self.resume.manual('next')
        self.assertEqual(self.resume.last_result,'cancelled-manual')
        self.assert_no_resume()
    def test_track_change_and_return_cannot_reuse_old_pause(self):
        self.pause_after_call();old=self.player.key
        self.player.key=('private different',':other','/changed',('new',));self.sample(.5)
        self.player.key=old;self.sample(.5)
        self.assertIsNone(self.resume.delayed_pause);self.delayed_signal();self.assert_no_resume()
    def test_seek_invalidates_before_and_after_signal(self):
        self.pause_after_call();self.player.seek+=1;self.sample(.5)
        self.delayed_signal();self.assert_no_resume()
    def test_seek_after_correlation_revokes(self):
        self.pause_after_call();self.delayed_signal();self.player.seek+=1;self.sample(.5)
        self.assertEqual(self.resume.last_result,'cancelled-playback-changed');self.assert_no_resume()
    def test_stopped_never_restarts(self):
        self.pause_after_call();self.sample(.5,status='Stopped')
        self.delayed_signal();self.assert_no_resume()
    def test_new_call_revokes_retained_pause(self):
        self.pause_after_call();self.sample(.5,['incoming']);self.end_call()
        self.delayed_signal();self.assert_no_resume()
    def test_failed_inventory_revokes_retained_pause(self):
        self.pause_after_call();self.phone.fail=True;self.sample(.5)
        self.phone.fail=False;self.sample(.5);self.delayed_signal();self.assert_no_resume()
    def test_stale_media_observation_revokes_retained_pause(self):
        self.pause_after_call();self.player.fresh=False;self.wait(4)
        self.player.fresh=True;self.sample(.5);self.delayed_signal();self.assert_no_resume()
    def test_setting_disabled_revokes_retained_pause(self):
        self.pause_after_call();self.enabled=False;self.sample(.5)
        self.enabled=True;self.sample(.5);self.delayed_signal();self.assert_no_resume()
    def test_native_recovery_before_signal_supersedes_pause(self):
        self.pause_after_call();self.wait(3);self.sample(.5,status='Playing')
        self.assertEqual(self.resume.delayed_state,'native-playing')
        self.delayed_signal();self.assert_no_resume()
    def test_native_recovery_after_signal_has_priority(self):
        self.pause_after_call();self.delayed_signal();self.wait(2)
        self.sample(.5,status='Playing');self.wait(5)
        self.assertFalse(self.player.actions);self.assertEqual(self.resume.last_result,'stable')
    def test_notification_burst_extends_quiet_interval(self):
        self.pause_after_call();self.delayed_signal();self.wait(5)
        self.signal();self.sample(.3);self.wait(7);self.assertFalse(self.player.actions)
        self.wait(1);self.assertEqual(len(self.player.actions),1)
    def test_standalone_sms_delayed_path_not_enabled(self):
        self.enabled=False;self.sms_on=True
        self.sample();self.sample(1);self.sample(.5,status='Paused')
        self.delayed_signal();self.assert_no_resume()
    def test_originally_paused_call_not_late_sms_authority(self):
        self.sample(status='Paused');self.sample(.5,['incoming']);self.end_call()
        self.sample(.5,status='Playing');self.sample(1);self.sample(.5,status='Paused')
        self.assertIsNone(self.resume.delayed_pause)
        self.delayed_signal();self.assert_no_resume()
    def test_no_retry_if_explicit_recovery_fails(self):
        self.pause_after_call();self.delayed_signal();self.wait(8)
        self.wait(12);self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.resume.last_result,'unverified')
    def test_diagnostics_and_reconnect_not_cumulative_delay(self):
        self.pause_after_call();self.delayed_signal();self.wait(8)
        self.sample(.5,status='Playing');self.wait(5)
        record=self.resume.report();record['music_resume_events'][-1]['private']='private track'
        class Session:
            calls=weather=None
            def status(self):return record
            def close(self):pass
        reports=[];rt=CompanionRuntime(reports.append,lambda:{},lambda:0)
        rt.session=Session();rt.attempts=1;rt.publish('connected');rt.close();rt.publish('waiting-device')
        clean=diagnostics.companion_report(reports[-1])
        self.assertEqual(clean['music_resume_delayed_sms_ms'],self.resume.delayed_sms_ms)
        self.assertEqual(clean['music_resume_delayed_sms_correlated'],1)
        self.assertEqual(clean['music_resume_delayed_state'],'sms-correlated')
        self.assertIn('music_resume_delayed_pause_utc_ms',clean)
        self.assertIn('delayed-sms-correlated',[e['event'] for e in clean['music_resume_events']])
        self.assertNotIn('private',json.dumps(clean))

if __name__=='__main__':unittest.main(verbosity=2)
