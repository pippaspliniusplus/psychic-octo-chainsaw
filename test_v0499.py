# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-call settling, sustained playback, no replay, and diagnostic retention."""
import json
import unittest
import test_v0498 as previous
from companion_runtime import CompanionRuntime
import diagnostics

class PlaybackStability(unittest.TestCase):
    setUp=previous.Lifecycle.setUp
    sample=previous.Lifecycle.sample
    interrupted=previous.Lifecycle.interrupted
    end=previous.Lifecycle.end

    def start_play(self):
        self.interrupted();self.end()
        self.assertEqual(len(self.player.actions),1)
        self.sample(.5,status='Playing')
        self.assertEqual(self.resume.state,'checking-stability')
        self.assertEqual(self.resume.counts['music_resume_observed'],1)
        self.assertIsNone(self.resume.last_result)

    def test_wait_five_seconds_after_complete_call(self):
        self.interrupted();self.sample(.5,[])
        self.sample(1.5);self.sample(1.5);self.sample(1.9)
        self.assertFalse(self.player.actions)
        self.sample(.2)
        self.assertEqual(len(self.player.actions),1)
        for _ in range(20):self.sample(1)
        self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.resume.last_result,'unverified')

    def test_play_then_immediate_pause_is_interrupted_not_success(self):
        self.start_play();self.sample(.5,status='Paused')
        self.assertEqual(self.resume.last_result,'interrupted')
        for _ in range(20):self.sample(1)
        self.assertEqual(len(self.player.actions),1)
        report=diagnostics.companion_report(self.resume.report())
        self.assertEqual(report['music_resume_last_result'],'interrupted')
        self.assertEqual(report['music_resume_interruption_state'],'paused')
        self.assertEqual(report['music_resume_interruption_ms'],500)
        self.assertEqual(report.get('music_resume_stable',0),0)
        names=[x['event'] for x in report['music_resume_events']]
        self.assertEqual(names,['armed','pause-observed','call-idle','play-attempt','play-dispatched','playing-observed','interrupted'])
        self.assertIn('music_resume_interrupted_utc_ms',report)

    def test_play_then_stopped_is_interrupted(self):
        self.start_play();self.sample(1,status='Stopped')
        self.assertEqual(self.resume.last_result,'interrupted')
        self.assertEqual(self.resume.interruption_state,'stopped')
        self.assertEqual(len(self.player.actions),1)

    def test_only_five_seconds_of_fresh_advancing_playback_is_stable(self):
        self.start_play()
        for _ in range(4):self.sample(1)
        self.assertIsNone(self.resume.last_result)
        self.sample(1)
        self.assertEqual(self.resume.last_result,'stable')
        self.assertEqual(self.resume.play_samples,6)
        self.assertGreaterEqual(self.resume.position_advances,2)
        self.assertEqual(self.resume.stability_ms,5000)
        self.assertEqual(len(self.player.actions),1)

    def test_player_without_position_has_separate_status_only_outcome(self):
        self.player.position=None;self.start_play()
        for _ in range(5):self.sample(1)
        self.assertEqual(self.resume.last_result,'stable-status-only')
        self.assertEqual(self.resume.counts['music_resume_stable'],0)
        self.assertEqual(self.resume.position_reads,0)

    def test_frozen_position_is_not_stable(self):
        self.player.advance=False;self.start_play()
        for _ in range(18):self.sample(1)
        self.assertEqual(self.resume.last_result,'unverified-position')
        self.assertEqual(self.resume.counts['music_resume_stable'],0)
        self.assertEqual(len(self.player.actions),1)

    def test_position_stall_after_two_advances_is_not_stable(self):
        self.start_play();self.sample(.5);self.sample(.5);self.player.advance=False
        for _ in range(20):self.sample(1)
        self.assertEqual(self.resume.last_result,'unverified-position')
        self.assertEqual(self.resume.position_advances,2)

    def test_cached_samples_cannot_fabricate_stability(self):
        self.start_play();self.player.fresh=False
        for _ in range(6):self.sample(1)
        self.assertEqual(self.resume.last_result,'verification-gap')
        self.assertEqual(self.resume.play_samples,1)
        self.assertEqual(len(self.player.actions),1)

    def test_gap_between_fresh_samples_is_not_continuous(self):
        self.start_play();self.sample(3.1)
        self.assertEqual(self.resume.last_result,'verification-gap')

    def test_natural_play_then_pause_does_not_trigger_companion_play(self):
        self.interrupted();self.sample(.5,[],status='Playing')
        self.sample(1,status='Paused')
        for _ in range(20):self.sample(1)
        self.assertEqual(self.resume.last_result,'interrupted')
        self.assertEqual(self.resume.resume_source,'natural')
        self.assertFalse(self.player.actions)

    def test_watch_pause_cancels_verification(self):
        self.start_play();self.resume.manual('pause');self.sample(.1,status='Paused')
        for _ in range(6):self.sample(1)
        self.assertEqual(self.resume.last_result,'cancelled-manual')
        self.assertEqual(len(self.player.actions),1)
        self.assertIn('watch-pause',[e['event'] for e in self.resume.events])

    def test_new_call_or_changed_track_ends_verification(self):
        self.start_play();self.sample(.5,['incoming'],'Paused')
        self.assertEqual(self.resume.last_result,'cancelled-new-call')
        self.sample(1,[]);self.sample(5)
        self.assertEqual(len(self.player.actions),1)

    def test_inventory_must_still_be_fresh_after_cooperative_read(self):
        self.start_play()
        original=self.player.resume_sample
        def delayed():
            value=original();self.clock[0]+=3.1;return value
        self.player.resume_sample=delayed
        self.sample(.5)
        self.assertEqual(self.resume.last_result,'cancelled-inventory')
        self.assertEqual(len(self.player.actions),1)

    def test_seek_does_not_supply_progress_evidence(self):
        self.start_play();self.player.seek+=1;self.sample(1)
        self.assertEqual(self.resume.last_result,'cancelled-playback-changed')

    def test_result_and_events_retained_across_disconnect_privately(self):
        self.start_play();self.sample(1,status='Paused')
        result=self.resume.report()
        class Session:
            calls=weather=None
            def status(self):return result
            def close(self):pass
        reports=[]
        runtime=CompanionRuntime(reports.append,lambda:{},lambda:0)
        runtime.session=Session();runtime.attempts=1
        runtime.publish('connected');runtime.close();runtime.attempts=2;runtime.publish('waiting-device')
        report=diagnostics.companion_report(reports[-1])
        self.assertEqual(report['music_resume_play_samples'],1)
        self.assertEqual(report['music_resume_interruption_ms'],1000)
        self.assertEqual(report['music_resume_interrupted'],1)
        self.assertEqual(report['music_resume_events'][-1]['session'],1)
        self.assertEqual(len(report['music_resume_events']),len(result['music_resume_events']))
        self.assertNotIn('private',json.dumps(report))
        dirty=dict(result,music_resume_events=result['music_resume_events']+[
            dict(event='private caller',utc_ms=1,elapsed_ms=1),
            dict(event='watch-pause',utc_ms=1,elapsed_ms=1,position=12345,track='private song')])
        clean=diagnostics.companion_report(dirty)
        self.assertNotIn('private',json.dumps(clean));self.assertNotIn('position',clean['music_resume_events'][-1])

if __name__=='__main__':unittest.main(verbosity=2)
