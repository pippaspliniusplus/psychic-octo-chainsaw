# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic MPRIS timing and Garmin entity-order regressions."""
import json,struct,unittest
from test_v047 import FakeMediaBus
from test_v046 import Media
from test_ble import Peer
from companion import Mpris,CompanionSession,MUSIC_UPDATE,PLAYER_IFACE,PROPS,media_time
import diagnostics,gfdi

def entities(payload):
    result={};i=0
    while i<len(payload):
        n=payload[i]
        result[tuple(payload[i+1:i+3])]=payload[i+4:i+1+n].decode()
        i+=n+1
    return result

class V0471(unittest.TestCase):
    def media(self,position=45000000,duration=180000000):
        b=FakeMediaBus()
        now=[100.]
        b.info['Position']=0
        meta=dict(b.info['Metadata'])
        if duration is not None:meta['mpris:length']=duration
        def get(iface,prop,**kw):
            if prop=='Position':return position
            if prop=='Metadata':return meta
            return 'Synthetic player'
        b.props.Get.side_effect=get
        return b,now,Mpris(b,b.interface,clock=lambda:now[0])
    def test_microseconds_to_wire_seconds(self):
        b,now,m=self.media()
        f=m.snapshot()
        self.assertEqual(f[(2,3)],'180')
        self.assertEqual(f[(0,1)],'1,1.0,45.000')
        self.assertEqual(m.counts['duration_direct_reads'],1)
        self.assertEqual(m.counts['position_direct_reads'],1)
        self.assertTrue(m.timing['duration_available'])
        self.assertTrue(m.timing['position_available'])
    def test_direct_position_replaces_getall_zero(self):
        b,now,m=self.media(position=12345678)
        self.assertEqual(m.snapshot()[(0,1)],'1,1.0,12.346')
        self.assertEqual(m.counts['position_positive_samples'],1)
    def test_unknown_duration_and_position_not_invented(self):
        b,now,m=self.media(position=None,duration=None)
        b.info.pop('Position')
        f=m.snapshot()
        self.assertEqual(f[(2,3)],'0')
        self.assertEqual(f[(0,1)],'1,1.0,0.000')
        self.assertFalse(m.timing['duration_available'])
        self.assertFalse(m.timing['position_available'])
        self.assertEqual(m.counts['position_missing_samples'],1)
        self.assertEqual(m.counts['duration_missing_samples'],1)
    def test_position_fallback_and_pause(self):
        b,now,m=self.media(position=None)
        b.info['Position']=18000000
        b.info['PlaybackStatus']='Paused'
        self.assertEqual(m.snapshot()[(0,1)],'0,0.0,18.000')
        self.assertEqual(m.counts['position_getall_fallback'],1)
    def test_duration_clamp_and_invalid_times(self):
        b,now,m=self.media(position=181000000)
        self.assertEqual(m.snapshot()[(0,1)],'1,1.0,180.000')
        for x in (None,True,'123',float('nan'),-1):self.assertIsNone(media_time(x))
    def test_track_before_separate_playback_and_position_only(self):
        b,now,m=self.media()
        p=Peer();s=CompanionSession(p,123,m);s.music_peer=True
        s.refresh_media()
        packets=[entities(body) for k,body,_ in p.sent if k==MUSIC_UPDATE]
        self.assertEqual(len(packets),2)
        self.assertEqual(packets[0][(2,3)],'180')
        self.assertNotIn((0,1),packets[0])
        self.assertEqual(packets[1],{(0,1):'1,1.0,45.000'})
        old_get=b.props.Get.side_effect
        b.props.Get.side_effect=lambda iface,prop,**kw:47000000 if prop=='Position' else old_get(iface,prop,**kw)
        now[0]+=2;s.last_media_poll=0;s.last_update=0
        s.refresh_media()
        self.assertEqual(entities(p.sent[-1][1]),{(0,1):'1,1.0,47.000'})
        self.assertEqual(s.counts['track_metadata_updates'],1)
        self.assertEqual(s.counts['playback_updates'],2)
        self.assertEqual(m.counts['position_advances'],1)
    def test_seek_signal_prompts_fresh_timing_read(self):
        b,now,m=self.media()
        m.snapshot()
        m.seeked(90000000)
        old=b.props.Get.side_effect
        b.props.Get.side_effect=lambda iface,prop,**kw:91000000 if prop=='Position' else old(iface,prop,**kw)
        self.assertEqual(m.snapshot()[(0,1)],'1,1.0,91.000')
        self.assertEqual(m.counts['media_seek_signals'],1)
    def test_changed_track_sends_duration_before_playback_again(self):
        b,now,m=self.media()
        p=Peer();s=CompanionSession(p,123,m);s.music_peer=True;s.refresh_media()
        b.change_track();b.info['Metadata']['mpris:length']=99000000
        now[0]+=1;s.last_media_poll=0;s.refresh_media()
        packets=[entities(body) for k,body,_ in p.sent if k==MUSIC_UPDATE]
        self.assertEqual(packets[-2][(2,3)],'99')
        self.assertEqual(set(packets[-1]),{(0,1)})
    def test_timing_export_is_structural_only(self):
        b,now,m=self.media()
        p=Peer();s=CompanionSession(p,123,m);s.music_peer=True;s.refresh_media()
        s.unsolicited(gfdi.RESPONSE,struct.pack('<HB',MUSIC_UPDATE,0),None)
        s.unsolicited(gfdi.RESPONSE,struct.pack('<HB',MUSIC_UPDATE,2),None)
        out=diagnostics.companion_report(dict(s.status(),title='Private title',position=45000000,duration=180000000,trackid='/track/1'))
        self.assertTrue(out['duration_available'])
        self.assertEqual(out['duration_sent'],1)
        self.assertEqual(out['music_update_ack_ok'],1)
        self.assertEqual(out['music_update_ack_error'],1)
        self.assertNotIn('Private title',json.dumps(out))
        self.assertNotIn('45000000',json.dumps(out))
        self.assertNotIn('180000000',json.dumps(out))
        self.assertNotIn('/track/1',json.dumps(out))

if __name__=='__main__':unittest.main()
