# SPDX-License-Identifier: GPL-3.0-or-later
"""Companion and mismatched TRACK/ACTIVITY regressions; entirely synthetic peers."""
import shutil,json,struct,time,unittest
from unittest.mock import patch,MagicMock
from contextlib import contextmanager
from test_v045 import ScriptPeer,response,sport,stats,points,START,END,uid
from test_ble import Peer,FakeBlueZ
import ble,mobile,oecommon,diagnostics
import gfdi as g
from companion import CompanionSession,Mpris,COMMANDS,MUSIC_CONFIGURATION,MUSIC_COMMAND,MUSIC_CAPABILITIES,MUSIC_UPDATE,entity_update
from companion_runtime import CompanionRuntime

class Media:
    def __init__(self):self.actions=[];self.fields={(2,2):'Synthetic tune',(2,0):'Synthetic artist'}
    def execute(self,command,authorized=lambda:True):
        if not authorized():return False
        self.actions.append(command);return True
    def snapshot(self):return self.fields

class V046(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def recover(self,script,lines=None):
        p=ScriptPeer(lines or {uid(1):{}},script)
        return ble.recover_explore(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar')),p
    def test_activity_digest_track_reply_with_real_sport_timer_points(self):
        def script(u,p,o,n):
            return response(u,{16:sport(17),4:stats(),2:points(START,END)}[p],line_type=0)
        r,p=self.recover(script)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['explore_counts']['track_derived_activities'],1)
        self.assertEqual(r['explore_counts']['track_replies'],1)
        self.assertEqual(len(mobile.scan()['rows']),1)
        r,p=self.recover(script)
        self.assertEqual(r['activities_known'],1)
        self.assertEqual(p.requests,[])
    def test_generic_track_not_activity(self):
        r,p=self.recover(lambda u,p,o,n:response(u,{16:sport(0),4:stats(),2:points(START,END)}[p],line_type=0))
        self.assertEqual(r['activities_added'],0)
        self.assertEqual(r['explore_counts']['track_unconfirmed'],1)
        self.assertEqual(r['status'],'partial')
        self.assertEqual(mobile.scan()['rows'],[])
    def test_conflicting_line_type_rejected(self):
        r,p=self.recover(lambda u,p,o,n:response(u,{16:sport(17),4:stats(),2:points(START,END)}[p],line_type=0 if p==16 else 2))
        self.assertEqual(r['activities_added'],0)
        self.assertTrue(any(x['reason']=='line-type-changed' for x in r['explore_anomalies']))
    def test_track_snapshot_not_workout(self):
        r,p=self.recover(lambda u,p,o,n:response(u,sport(60),line_type=0))
        self.assertEqual(r['explore_counts']['track_snapshots'],1)
        self.assertEqual(r['activities_added'],0)
        self.assertEqual(p.requests,[(uid(1),16,0)])
    def test_track_missing_timestamp_not_created(self):
        r,p=self.recover(lambda u,p,o,n:response(u,{16:sport(),4:stats(),2:points()}[p],line_type=0))
        self.assertEqual(r['activities_added'],0)
        self.assertEqual(r['explore_counts']['track_unconfirmed'],1)
    def test_music_capabilities_and_commands_including_compact_ack(self):
        p=Peer();media=Media();session=CompanionSession(p,123,media)
        session.initialize(query_types=False)
        self.assertIn((5050,MUSIC_CONFIGURATION,None),p.sent)
        session.unsolicited(MUSIC_CAPABILITIES,b'',131)
        self.assertEqual(p.sent[-1],(g.RESPONSE,struct.pack('<HB',MUSIC_CAPABILITIES,0)+bytes((len(COMMANDS),*COMMANDS)),131))
        for code in COMMANDS:
            session.last_command=0
            session.unsolicited(MUSIC_COMMAND,bytes([code]),132)
            self.assertEqual(p.sent[-1],(g.RESPONSE,struct.pack('<HB',MUSIC_COMMAND,0),132))
        self.assertEqual(media.actions,list(COMMANDS))
        session.unsolicited(MUSIC_COMMAND,b'\xff',None)
        self.assertEqual(media.actions,list(COMMANDS))
    def test_music_disabled_or_revoked_does_not_send_commands(self):
        p=Peer();media=Media();session=CompanionSession(p,123,media,enabled=lambda:False)
        session.unsolicited(MUSIC_COMMAND,b'\0',None)
        session.unsolicited(MUSIC_CAPABILITIES,b'',None)
        self.assertEqual(media.actions,[])
        self.assertEqual(p.sent[-1][1],struct.pack('<HB',MUSIC_CAPABILITIES,2))
        no=CompanionSession(Peer(),123)
        no.initialize(query_types=False)
        self.assertEqual(no.configuration_payload,b'\x01\x29')
    def test_metadata_bounded_and_not_in_diagnostics(self):
        p=Peer();p.check_link=lambda:None
        media=Media();session=CompanionSession(p,123,media)
        session.initialize(query_types=False)
        session.unsolicited(MUSIC_CAPABILITIES,b'\0',None)
        # One actual GFDI response in the stream triggers metadata update.
        p.push(g.RESPONSE,struct.pack('<HB',5050,0))
        session.poll(.1)
        self.assertEqual(p.sent[-1][0],MUSIC_UPDATE)
        self.assertIn(b'Synthetic tune',p.sent[-1][1])
        enc=entity_update({(2,2):'🌲'*300+'\n'})
        self.assertEqual(enc[0],len(enc)-1)
        enc[4:].decode('utf-8')
        st=session.status();st.update(title='Synthetic tune',uuid='private',state='connected')
        self.assertNotIn('Synthetic tune',json.dumps(diagnostics.companion_report(st)))
        self.assertNotIn('private',json.dumps(diagnostics.companion_report(st)))
    def test_mpris_uses_bounded_volume_and_capabilities(self):
        class Bus:
            def list_names(self):return ['org.mpris.MediaPlayer2.example','org.other']
            def get_object(self,name,path,introspect=False):return name
        props=MagicMock()
        player=MagicMock()
        props.GetAll.return_value={'CanControl':True,'CanPause':True,'CanPlay':True,'CanGoNext':False,'Volume':.99,'PlaybackStatus':'Playing','Metadata':{'xesam:title':'Private song'}}
        m=Mpris(Bus(),lambda obj,kind:props if kind=='org.freedesktop.DBus.Properties' else player)
        self.assertTrue(m.execute(0));player.PlayPause.assert_called_once_with(timeout=2)
        self.assertFalse(m.execute(1));player.Next.assert_not_called()
        self.assertTrue(m.execute(3));self.assertEqual(props.Set.call_args.args[2],1)
        self.assertFalse(m.execute(5,lambda:False));player.Play.assert_not_called()
        self.assertEqual(m.snapshot()[(2,2)],'Private song')
    def test_runtime_keeps_one_lease_and_releases_when_disabled(self):
        opened=[];closed=[];p=Peer()
        p.check_link=lambda:None
        class B:
            @contextmanager
            def connect(self,*args,**kw):
                opened.append(1)
                try:yield p
                finally:closed.append(1)
        cfg={'device':'watch','music':False}
        reports=[]
        with patch.object(CompanionSession,'poll',return_value=None),patch.object(CompanionSession,'wait_for',return_value=False):
            rt=CompanionRuntime(reports.append,lambda:cfg,lambda:123)
            rt.step(B(),{'watch':{}},cfg);rt.step(B(),{'watch':{}},cfg)
            self.assertEqual(opened,[1]);self.assertEqual(closed,[])
            self.assertEqual(reports[-1]['state'],'connected')
            cfg.clear();rt.step(B(),{},cfg)
            self.assertEqual(closed,[1]);self.assertEqual(reports[-1]['state'],'disabled')
    def test_config_requires_explicit_paired_watch_and_opt_in(self):
        with oecommon.database() as db:
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),devices=[dict(id='watch',name='Instinct 2S Solar',group='watch'),dict(id='bp',name='Index BPM',group='bpm')]))
        self.assertFalse(mobile.change('ble_companion_start','bp'))
        self.assertFalse(mobile.change('ble_music_enable','watch'))
        self.assertTrue(mobile.change('ble_companion_start','watch'))
        self.assertFalse(ble.companion_settings()['music'])
        self.assertTrue(mobile.change('ble_music_enable','watch'))
        self.assertTrue(ble.companion_settings()['music'])
        self.assertTrue(mobile.change('ble_companion_stop',True))
        self.assertEqual(ble.companion_settings(),{})
    def test_reconnect_backoff(self):
        class B:
            @contextmanager
            def connect(self,*args,**kw):
                raise g.ProtocolError('link-lost')
                yield
        now=[100.]
        cfg={'device':'watch','music':False}
        reports=[]
        rt=CompanionRuntime(reports.append,lambda:cfg,lambda:123,clock=lambda:now[0])
        rt.step(B(),{'watch':{}},cfg)
        self.assertEqual(reports[-1]['state'],'retry-wait')
        self.assertEqual(reports[-1]['retry_seconds'],5)
        rt.step(B(),{'watch':{}},cfg)
        self.assertEqual(rt.failures,1)
        now[0]+=6;rt.step(B(),{'watch':{}},cfg)
        self.assertEqual(rt.failures,2)
        self.assertEqual(reports[-1]['retry_seconds'],10)

if __name__=='__main__':unittest.main()
