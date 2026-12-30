# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulated missing-sport TRACK and MPRIS playback observation tests."""
import json,shutil,time,unittest
from unittest.mock import MagicMock,patch
from collections import Counter
from contextlib import contextmanager
from test_v045 import ScriptPeer,response,sport,stats,points,summary,START,END,uid
from test_v046 import Media
from test_ble import Peer,FakeBlueZ
import ble,mobile,oecommon,diagnostics
import gfdi as g
from companion import Mpris,CompanionSession,MUSIC_COMMAND,MUSIC_CAPABILITIES,MUSIC_UPDATE,PLAYER_IFACE,PROPS
from companion_runtime import CompanionRuntime

EMPTY_SPORT=g.pb_bytes(7,g.pb_uint(3,0))

class FakeMediaBus:
    def __init__(self):
        self.player=MagicMock()
        self.props=MagicMock()
        self.props.Get.return_value='Synthetic player'
        self.info={'CanControl':True,'CanPause':True,'CanPlay':True,'CanGoNext':True,'CanGoPrevious':True,
                   'PlaybackStatus':'Playing','Position':10000000,'Metadata':{'mpris:trackid':'/track/1','xesam:title':'Private title'}}
        self.props.GetAll.side_effect=lambda *a,**kw:dict(self.info)
        self.subscriptions=[]
        self.names=['org.mpris.MediaPlayer2.example']
    def list_names(self):return self.names
    def get_object(self,name,path,introspect=False):return name
    def interface(self,obj,kind):return self.props if kind==PROPS else self.player
    def add_signal_receiver(self,callback,**kw):
        signal=MagicMock();self.subscriptions.append((callback,signal));return signal
    def signal(self):self.subscriptions[0][0](PLAYER_IFACE,{},[])
    def change_track(self):
        self.info['Metadata']={'mpris:trackid':'/track/2','xesam:title':'Another private title'}
        self.signal()

class V047(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def recover(self,script):
        p=ScriptPeer({uid(1):{}},script)
        return ble.recover_explore(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar')),p
    def test_missing_sport_probes_all_independent_parts(self):
        r,p=self.recover(lambda u,part,o,n:response(u,{16:EMPTY_SPORT,2:points(START,END),1:summary(),4:stats()}[part],line_type=0,next_offset=1))
        self.assertEqual(p.requests,[(uid(1),16,0),(uid(1),2,0),(uid(1),1,0),(uid(1),4,0),(uid(1),16,0)])
        self.assertEqual(r['status'],'partial',r)
        self.assertEqual(r['explore_counts']['track_probe_deferred'],1)
        self.assertEqual(r['explore_counts']['track_unconfirmed'],1)
        self.assertEqual(mobile.scan()['rows'],[])
    def test_empty_sport_with_paginated_points_preserves_samples(self):
        def script(u,part,o,n):
            if part==16 and n==1:return response(u,EMPTY_SPORT+points(START),status=1,line_type=0,next_offset=1)
            if part==2:return response(u,points(END,offset=o),line_type=0)
            return response(u,{1:summary(),4:stats(),16:sport()}[part],line_type=0)
        r,p=self.recover(script)
        self.assertIn((uid(1),2,1),p.requests)
        self.assertEqual(r['activities_added'],1)
    def test_missing_sport_then_explicit_sport_recovers(self):
        def script(u,part,o,n):
            return response(u,{16:EMPTY_SPORT if n==1 else sport(),2:points(START,END),1:summary(),4:stats()}[part],line_type=0)
        r,p=self.recover(script)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['explore_counts']['track_probe_recovered'],1)
        self.assertEqual(len(mobile.scan()['rows']),1)
    def test_probe_unavailable_parts_can_still_classify_snapshot(self):
        def script(u,part,o,n):
            if part==16:return response(u,EMPTY_SPORT if n==1 else sport(60),line_type=0)
            return response(u,status=2,with_line=False)
        r,p=self.recover(script)
        self.assertEqual(r['status'],'complete')
        self.assertEqual(r['explore_counts']['track_snapshots'],1)
        self.assertEqual(r['activities_added'],0)
    def test_unknown_track_timer_missing_still_retries_sport(self):
        def script(u,part,o,n):
            return response(u,{16:EMPTY_SPORT,2:points(START,END),1:summary(),4:g.pb_bytes(5,b'')}[part],line_type=0)
        r,p=self.recover(script)
        self.assertEqual(len(p.requests),5)
        self.assertEqual(r['activities_added'],0)
        self.assertEqual(r['explore_counts']['track_probe_deferred'],1)
    def test_probe_layout_export_excludes_data(self):
        r,p=self.recover(lambda u,part,o,n:response(u,{16:EMPTY_SPORT,2:points(START,END),1:summary(),4:stats()}[part],line_type=0))
        out=diagnostics.explore_report(r)
        self.assertTrue(any(x.get('part_layouts') for x in out['explore_anomalies']))
        self.assertNotIn('private summary name',json.dumps(out))
        self.assertNotIn(str(START),json.dumps(out))
    def media(self):
        b=FakeMediaBus();now=[100.]
        m=Mpris(b,b.interface,clock=lambda:now[0])
        return b,now,m
    def test_signal_refresh_and_identity_cached(self):
        b,now,m=self.media()
        self.assertEqual(m.snapshot()[(2,2)],'Private title')
        b.change_track()
        self.assertEqual(m.snapshot()[(2,2)],'Another private title')
        self.assertEqual(m.counts['media_signals'],1)
        self.assertEqual(sum(call.args[:2]==('org.mpris.MediaPlayer2','Identity') for call in b.props.Get.call_args_list),1)
        m.close()
        for _,sig in b.subscriptions:sig.remove.assert_called_once()
    def test_next_exactly_once_change_confirmed(self):
        b,now,m=self.media()
        self.assertTrue(m.execute(1))
        self.assertEqual(m.counts['next_changed'],0)
        b.change_track();m.snapshot()
        self.assertEqual(m.counts['next_changed'],1)
        b.player.Next.assert_called_once_with(timeout=2)
    def test_previous_restart_not_track_change(self):
        b,now,m=self.media()
        self.assertTrue(m.execute(2))
        b.info['Position']=100000;b.signal();m.snapshot()
        self.assertEqual(m.counts['previous_restarted'],1)
        self.assertEqual(m.counts['previous_changed'],0)
        b.player.Previous.assert_called_once_with(timeout=2)
    def test_unchanged_does_not_repeat_command(self):
        b,now,m=self.media()
        m.execute(1)
        now[0]+=4.1
        m.snapshot()
        self.assertEqual(m.counts['next_unchanged'],1)
        b.player.Next.assert_called_once()
    def test_multiple_commands_supersede_not_duplicate(self):
        b,now,m=self.media()
        m.execute(1);m.execute(2)
        self.assertEqual(m.counts['next_superseded'],1)
        m.close()
        self.assertEqual(m.counts['previous_unverified'],1)
        self.assertEqual(b.player.Next.call_count,1)
        self.assertEqual(b.player.Previous.call_count,1)
    def test_peer_receives_metadata_before_wait_and_fast_changed_fields(self):
        p=Peer();p.check_link=lambda:None
        media=Media();session=CompanionSession(p,123,media)
        session.initialize(query_types=False)
        session.unsolicited(MUSIC_CAPABILITIES,b'',None)
        session.refresh_media()
        self.assertEqual(p.sent[-1][0],MUSIC_UPDATE)
        media.fields[(2,2)]='Changed'
        session.last_media_poll=0;session.refresh_media()
        self.assertIn(b'Changed',p.sent[-1][1])
        session.unsolicited(MUSIC_COMMAND,b'\x01',None)
        self.assertEqual(session.status()['next_dispatched'],1)
    def test_position_updates_throttled(self):
        p=Peer();m=Media();s=CompanionSession(p,123,m)
        s.music_peer=True;m.fields[(0,1)]='1,1.0,1.000';s.refresh_media()
        before=s.counts['metadata_updates']
        m.fields[(0,1)]='1,1.0,2.000';s.last_media_poll=0;s.refresh_media()
        self.assertEqual(s.counts['metadata_updates'],before)
        s.last_media_poll=0;s.last_update=0;s.refresh_media()
        self.assertEqual(s.counts['metadata_updates'],before+1)
    def test_diagnostics_persist_after_disconnect_and_restart(self):
        session=CompanionSession(Peer(),123,Media())
        session.counts.update(next_received=1,next_dispatched=1)
        cfg={'device':'watch','music':True}
        reports=[]
        rt=CompanionRuntime(reports.append,lambda:cfg,lambda:123)
        rt.session=session;rt.media=session.media;rt.music=True;rt.attempts=1
        rt.connections=1;rt.connected_at=100
        rt.publish('connected');rt.close('paused');rt.music=False;rt.publish('disabled')
        self.assertEqual(reports[-1]['next_dispatched'],1)
        self.assertFalse(reports[-1]['music_peer'])
        ble.companion_report(reports[-1])
        ble.companion_report(dict(state='disabled',connection_attempts=0))
        with oecommon.database() as db:
            d=diagnostics.snapshot(db)
        self.assertEqual(d['bluetooth_companion_last']['next_dispatched'],1)
        self.assertEqual(d['bluetooth_companion']['state'],'disabled')
        self.assertNotIn('Private title',json.dumps(d))
    def test_metadata_and_ids_never_export(self):
        out=diagnostics.companion_report(dict(state='disabled',next_changed=2,first_metadata_ms=150,metadata='secret',title='secret',trackid='secret',player='secret'))
        self.assertEqual(out,dict(state='disabled',next_changed=2,first_metadata_ms=150))

if __name__=='__main__':unittest.main()
