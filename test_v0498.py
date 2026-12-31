# SPDX-License-Identifier: GPL-3.0-or-later
"""Complete-call and exact-player auto-resume tests, plus settings privacy."""
import json
import time
import unittest
from unittest.mock import MagicMock
from test_v047 import FakeMediaBus
from companion import MusicResume,Mpris
from calls import CallMonitor
import mobile,oecommon,diagnostics

class Phone:
    def __init__(self):
        self.states=[];self.last_inventory=None;self.owner=':phone';self.fail=False
    def incoming(self):
        if self.fail:raise RuntimeError('private exception')
        calls=[((self.owner,'/modem/'+str(i),'private caller',''),state) for i,state in enumerate(self.states)]
        self.last_inventory=(self.owner,('/modem',),calls)
        return calls[0][0] if len(calls)==1 and calls[0][1]=='incoming' else None
    def close(self):pass

class Player:
    def __init__(self):
        self.key=('private player',':unique','/private/track',('private song',))
        self.state='Playing';self.actions=[];self.fail=False;self.refuse=False
        self.position=1000000;self.sample_at=100.;self.advance=True;self.fresh=True;self.seek=0
    def resume_observation(self):return self.sample_at,self.position,self.seek,1
    def resume_sample(self):return self.key,self.state
    def resume_exact(self,key,allowed):
        if self.refuse or key!=self.key or not allowed():return False
        self.actions.append(key)
        if self.fail:raise TimeoutError()
        return True

class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.clock=[100.]
        self.phone=Phone()
        self.monitor=CallMonitor(lambda:self.phone,autostart=False,clock=lambda:self.clock[0])
        self.player=Player();self.enabled=True
        self.resume=MusicResume(self.player,self.monitor,lambda:self.enabled,clock=lambda:self.clock[0])
        self.monitor.tick()
    def sample(self,delta=0,states=None,status=None):
        self.clock[0]+=delta
        if states is not None:self.phone.states=states
        if status is not None:self.player.state=status
        if self.player.fresh:
            self.player.sample_at=self.clock[0]
            if self.player.position is not None and self.player.state=='Playing' and self.player.advance:self.player.position+=delta*1000000
        self.monitor.tick();self.resume.tick()
    def interrupted(self):
        self.sample();self.sample(.5,['incoming'],'Paused');self.sample(1,['active'])
        self.assertEqual(self.resume.counts['music_resume_armed'],1)
        self.assertEqual(self.resume.counts['music_resume_pause_observed'],1)
    def end(self):
        self.sample(.5,[]);self.sample(2);self.sample(2);self.sample(1.1)
    def test_entire_call_including_active_and_held_then_exact_once(self):
        self.interrupted()
        self.sample(4,['held','active'])
        self.assertEqual(self.player.actions,[])
        self.sample(.5,[]);self.assertEqual(self.player.actions,[])
        self.sample(2);self.assertEqual(self.player.actions,[])
        self.sample(2.9);self.assertEqual(self.player.actions,[])
        self.sample(.2);self.assertEqual(self.player.actions,[self.player.key])
        self.sample(.8,status='Playing')
        for _ in range(5):self.sample(1)
        self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.resume.last_result,'stable')
        self.assertEqual(self.monitor.counts['call_lifecycle_started'],1)
        self.assertEqual(self.monitor.counts['call_lifecycle_ended'],1)
        report=diagnostics.companion_report(dict(self.resume.report(),**self.monitor.status()))
        self.assertEqual(report['music_resume_observed'],1)
        self.assertIn('music_resume_delay_ms',report)
        self.assertNotIn('private',json.dumps(report))
    def test_paused_before_call_and_no_inventory_never_resume(self):
        self.sample(status='Paused')
        self.sample(.5,['incoming']);self.sample(.5,['active']);self.end()
        self.assertFalse(self.player.actions)
        self.assertEqual(self.resume.counts['music_resume_skipped_no_playing'],1)
    def test_manual_watch_command_disarms_and_never_rearms_mid_call(self):
        self.interrupted();self.resume.manual();self.sample(.5,['active']);self.end()
        self.assertFalse(self.player.actions)
        self.assertEqual(self.resume.last_result,'cancelled-manual')
    def test_changed_player_track_or_owner_blocks_resume(self):
        self.interrupted();self.player.key=('other',':other','/new',('new',))
        self.sample(.5,['active']);self.end()
        self.assertFalse(self.player.actions)
        self.assertEqual(self.resume.last_result,'cancelled-player')
    def test_inventory_failure_and_owner_change_are_not_call_end(self):
        self.interrupted();self.phone.fail=True
        self.sample(.5)
        self.assertIsNone(self.monitor.lifecycle()['busy'])
        self.assertEqual(self.resume.last_result,'cancelled-inventory')
        self.phone.fail=False;self.phone.owner=':new-phone';self.end()
        self.assertFalse(self.player.actions)
    def test_new_signal_prevents_dispatch_until_reconciled(self):
        self.interrupted();self.sample(.5,[])
        self.sample(4.9)
        self.clock[0]+=.2
        self.monitor.signal(key=(':phone','/modem/new'),incoming=True)
        self.assertTrue(self.monitor.lifecycle()['pending'])
        self.resume.tick();self.assertFalse(self.player.actions)
        self.sample(0,['incoming']);self.sample(.5,['active'])
        self.assertFalse(self.player.actions)
    def test_natural_resume_no_play_and_disabled_revokes_authority(self):
        self.interrupted();self.sample(.5,[],status='Playing')
        for _ in range(5):self.sample(1)
        self.assertFalse(self.player.actions)
        self.assertEqual(self.resume.last_result,'stable')
        self.assertEqual(self.resume.resume_source,'natural')
        self.interrupted_after_second()
        self.enabled=False;self.end()
        self.assertFalse(self.player.actions)
    def interrupted_after_second(self):
        self.sample(.5,[],status='Playing')
        self.sample(.5,['incoming'],'Paused');self.sample(.5,['active'])
    def test_method_timeout_never_retries(self):
        self.interrupted();self.player.fail=True;self.end()
        self.assertEqual(len(self.player.actions),1)
        for _ in range(10):self.sample(1)
        self.assertEqual(len(self.player.actions),1)
        self.assertEqual(self.resume.last_result,'unverified')
        self.assertEqual(self.resume.counts['music_resume_method_errors'],1)
    def test_incoming_becomes_active_not_idle_and_action_token_still_removed(self):
        self.sample();self.sample(.5,['incoming'])
        self.assertIsNotNone(self.monitor.snapshot())
        self.sample(.5,['active'])
        self.assertIsNone(self.monitor.snapshot())
        self.assertTrue(self.monitor.lifecycle()['busy'])
        self.sample(.5,['active','waiting'])
        self.assertTrue(self.monitor.lifecycle()['busy'])
        self.sample(.5,[])
        self.assertFalse(self.monitor.lifecycle()['busy'])

class ExactPlayer(unittest.TestCase):
    def setUp(self):
        self.bus=FakeMediaBus();self.owner=':1.55'
        self.bus.player.GetNameOwner.side_effect=lambda *a,**kw:self.owner
        self.m=Mpris(self.bus,self.bus.interface)
        self.m.choose(force=True)
        self.key,status=self.m.resume_sample()
        self.assertEqual(status,'Playing')
        self.bus.info['PlaybackStatus']='Paused'
    def test_unique_owner_exact_paused_track_and_play_only(self):
        self.assertTrue(self.m.resume_exact(self.key,lambda:True))
        self.bus.player.Play.assert_called_once_with(timeout=2)
        self.bus.player.PlayPause.assert_not_called()
    def test_new_dbus_owner_or_track_or_revoked_does_not_play(self):
        self.owner=':1.56'
        self.assertFalse(self.m.resume_exact(self.key,lambda:True))
        self.owner=':1.55';self.bus.change_track()
        self.assertFalse(self.m.resume_exact(self.key,lambda:True))
        self.assertFalse(self.m.resume_exact(self.key,lambda:False))
        self.bus.player.Play.assert_not_called()

class Preferences(unittest.TestCase):
    def test_resume_opt_in_and_saved_config_privacy(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_companion',{})
            oecommon.put(db,'ble_companion_saved',{})
            oecommon.put(db,'ble_companion_config_events',[])
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id='private-watch',name='Instinct 2S Solar',group='watch')]))
        self.assertTrue(mobile.change('ble_companion_start','private-watch'))
        self.assertFalse(mobile.change('ble_music_resume',True))
        for key in ('ble_music_enable','ble_calls_enable'):self.assertTrue(mobile.change(key,'private-watch'))
        self.assertFalse(mobile.change('ble_music_resume','true'))
        self.assertTrue(mobile.change('ble_music_resume',True))
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertTrue(mobile.change('ble_companion_start','private-watch'))
        with oecommon.database() as db:
            cfg=oecommon.get(db,'ble_companion')
            self.assertTrue(cfg['music_resume'] and cfg['music'] and cfg['calls'])
            report=diagnostics.snapshot(db)['bluetooth_companion_configuration']
        self.assertNotIn('private-watch',json.dumps(report))
        self.assertIn('resume-enabled',[e['action'] for e in report['events']])
        self.assertTrue(mobile.change('ble_calls_disable',True))
        with oecommon.database() as db:
            self.assertNotIn('music_resume',oecommon.get(db,'ble_companion'))

if __name__=='__main__':unittest.main(verbosity=2)
