# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic mixed time units, observation guards and remaining time."""
from collections import Counter
import json,unittest
from test_v047 import FakeMediaBus
from test_v0471 import entities
from test_ble import Peer
from companion import Mpris,CompanionSession,PositionUnits,MUSIC_UPDATE,playback_rate
import diagnostics

KEY=('/sample/1',('Synthetic track','',''))
DURATION=270000000
class V0472(unittest.TestCase):
    def test_requires_two_measured_nanosecond_intervals(self):
        c=Counter();u=PositionUnits()
        self.assertIsNone(u.convert('player',KEY,67000000000,DURATION,1,100,c))
        self.assertIsNone(u.convert('player',KEY,68000000000,DURATION,1,101,c))
        self.assertEqual(u.convert('player',KEY,69000000000,DURATION,1,102,c),69000000)
        self.assertEqual(u.scale,1000)
        self.assertEqual(c['position_nanosecond_confirmations'],1)
        self.assertEqual(c['position_out_of_range'],2)
    def test_standard_microseconds_unchanged(self):
        c=Counter();u=PositionUnits()
        for i in range(5):self.assertEqual(u.convert('player',KEY,67000000+i*1000000,DURATION,1,100+i,c),67000000+i*1000000)
        self.assertEqual(u.scale,1)
        self.assertFalse(c['position_nanosecond_confirmations'])
    def test_calibrated_scale_survives_track_change(self):
        c=Counter();u=PositionUnits()
        for i in range(3):u.convert('player',KEY,67000000000+i*1000000000,DURATION,1,100+i,c)
        self.assertEqual(u.convert('player',('/sample/2',('second','','')),300000000,180000000,1,103,c),300000)
    def test_player_change_resets_scale(self):
        c=Counter();u=PositionUnits()
        for i in range(3):u.convert('player',KEY,67000000000+i*1000000000,DURATION,1,100+i,c)
        self.assertEqual(u.convert('other',KEY,7000000,DURATION,1,103,c),7000000)
        self.assertEqual(u.scale,1)
    def test_isolated_big_jump_is_not_calibration(self):
        c=Counter();u=PositionUnits()
        u.convert('player',KEY,67000000000,DURATION,1,100,c)
        u.convert('player',KEY,68000000000,DURATION,1,101,c)
        u.reset_observation() # seek notification
        u.convert('player',KEY,70000000000,DURATION,1,102,c)
        self.assertEqual(u.scale,1)
        self.assertEqual(c['position_nanosecond_confirmations'],0)
    def test_paused_or_out_of_duration_no_guess(self):
        c=Counter();u=PositionUnits()
        for i in range(3):self.assertIsNone(u.convert('player',KEY,67000000000+i*1000000000,DURATION,0,100+i,c))
        self.assertEqual(u.scale,1)
        self.assertIsNone(u.convert('player',KEY,500000000,DURATION,1,110,c))
    def test_mixed_units_and_missing_rate_realistic_wire_messages(self):
        b=FakeMediaBus();now=[100.];raw=[67000000000]
        b.info['Metadata']['mpris:length']=DURATION
        b.info.pop('Rate',None)
        def get(iface,prop,**kw):
            if prop=='Position':return raw[0]
            return 'Synthetic player'
        b.props.Get.side_effect=get
        m=Mpris(b,b.interface,clock=lambda:now[0])
        p=Peer();s=CompanionSession(p,123,m);s.music_peer=True
        for i in range(3):
            s.last_media_poll=0;s.last_update=0
            s.refresh_media()
            now[0]+=1;raw[0]+=1000000000
        packets=[entities(body) for k,body,_ in p.sent if k==MUSIC_UPDATE]
        self.assertEqual(packets[0][(2,3)],'270')
        self.assertEqual(packets[-1][(0,1)],'1,1.0,69.000')
        self.assertTrue(m.timing['position_nanoseconds'])
        self.assertTrue(m.timing['position_available'])
        self.assertEqual(m.counts['rate_default_samples'],3)
        self.assertEqual(270-69,201)
        report=diagnostics.companion_report(s.status())
        self.assertTrue(report['position_nanoseconds'])
        self.assertEqual(report['position_nanosecond_confirmations'],1)
        self.assertNotIn('67000000000',json.dumps(report))
        self.assertNotIn('270000000',json.dumps(report))
    def test_rate_missing_zero_and_paused(self):
        self.assertEqual(playback_rate({'PlaybackStatus':'Playing'}),1)
        self.assertEqual(playback_rate({'PlaybackStatus':'Playing','Rate':0}),1)
        self.assertEqual(playback_rate({'PlaybackStatus':'Playing','Rate':1.5}),1.5)
        self.assertEqual(playback_rate({'PlaybackStatus':'Paused'}),0)
    def test_detects_return_to_standard_microseconds(self):
        c=Counter();u=PositionUnits()
        for i in range(3):u.convert('player',KEY,67000000000+i*1000000000,DURATION,1,100+i,c)
        for i in range(3):p=u.convert('player',KEY,70000000+i*1000000,DURATION,1,103+i,c)
        self.assertEqual(p,72000000)
        self.assertEqual(u.scale,1)
        self.assertEqual(c['position_microsecond_confirmations'],1)
if __name__=='__main__':unittest.main()
