# SPDX-License-Identifier: GPL-3.0-or-later
"""ExploreSync response recovery: simulated wire shapes, not a watch capture."""
import hashlib
import json
import shutil
import unittest
from unittest.mock import patch
from collections import Counter

from test_v044 import CatalogPeer,uid
from test_v043 import START,END
from test_ble import Peer,FakeBlueZ
import gfdi as g
import ble,mobile,oecommon,diagnostics,exploresync

def sport(code=17):return g.pb_bytes(7,g.pb_uint(2,code)+g.pb_uint(3,0))
def stats(timer=600):return g.pb_bytes(5,g.pb_uint(5,timer)+g.pb_uint(6,timer))
def points(*stamps,offset=0):
    return g.pb_bytes(8,b''.join(g.pb_uint(4,t) for t in stamps)+g.pb_uint(9,offset))
def summary():return g.pb_bytes(4,g.pb_bytes(2,b'private summary name')+g.pb_uint(3,END+10))

def response(u,parts=b'',status=0,line_type=2,next_offset=None,with_line=True):
    line=(g.pb_bytes(1,u) if u is not None else b'')+(g.pb_uint(2,line_type) if line_type is not None else b'')+parts
    return ((g.pb_uint(1,status) if status is not None else b'')+
            (g.pb_bytes(2,line) if with_line else b'')+
            (g.pb_uint(3,next_offset) if next_offset is not None else b''))

class ScriptPeer(CatalogPeer):
    def __init__(self,lines,script):
        super().__init__(lines)
        self.script=script
        self.visits=Counter()
    def send(self,data):
        Peer.send(self,data)
        kind,body,_=self.sent[-1]
        if kind not in (g.GDI_REQUEST,g.GDI_RESPONSE):return
        service=g.pb_one(body[14:],22,2)
        if service is None:return
        if kind==g.GDI_REQUEST:
            self.emit(2,g.pb_uint(1,1),g.GDI_RESPONSE)
            refs=b''.join(g.pb_bytes(1,g.pb_bytes(1,u)+g.pb_uint(2,2)+g.pb_bytes(7,g.pb_uint(1,self.version))) for u in self.lines)
            self.emit(24,g.pb_bytes(1,refs))
            return
        d=g.pb_one(service,25,2)
        op=g.pb_one(d,2,2) if d is not None else g.pb_one(g.pb_one(service,29,2,b''),1,2)
        if not op:
            self.emit(3,g.pb_uint(1,1));return
        u,part,offset=g.pb_one(op,1,2),g.pb_one(op,2,0),g.pb_one(op,3,0)
        self.requests.append((u,part,offset))
        key=(u,part,offset)
        self.visits[key]+=1
        raw=self.script(u,part,offset,self.visits[key])
        if raw is None:
            v=self.lines[u]
            if part==16:raw=response(u,sport(v.get('sport',17)))
            elif part==4:raw=response(u,stats(v.get('timer',600)))
            elif part==2:raw=response(u,points(v.get('start',START),v.get('end',END),offset=offset))
            elif part==1:raw=response(u,summary())
            else:raise AssertionError(part)
        self.emit(28,raw)

class V045(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def recover(self,peer):
        return ble.recover_explore(FakeBlueZ(peer),'watch',dict(name='Instinct 2S Solar'))
    def state(self):
        with oecommon.database() as db:return diagnostics.snapshot(db)['bluetooth_explore']
    def seed_044(self,lines):
        version=hashlib.sha256(b''.join(g.pb_bytes(n,g.pb_uint(1,1) if n==7 else b'') for n in (4,5,7,8))).hexdigest()
        with oecommon.database() as db:
            for u in lines:
                db.execute('INSERT INTO explore_checkpoint VALUES(?,?,?,?,?,?,?)',
                           ('watch',oecommon.digest(u),1 if u!=uid(197) else 2,'snapshot' if u!=uid(197) else 'retry',
                            'health-snapshot' if u!=uid(197) else 'interrupted',None,version))
    def test_existing_197_checkpoint_and_mixed_more(self):
        lines={uid(i):dict(sport=60) for i in range(197)}
        lines[uid(197)]=dict(sport=17)
        self.seed_044(lines)
        def script(u,p,o,visit):
            if p==16:return response(u,sport()+points(START),status=1,next_offset=1)
            if p==2:return response(u,points(END,offset=1))
        peer=ScriptPeer(lines,script)
        r=self.recover(peer)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['explore_counts']['cached_snapshots'],197)
        self.assertEqual(r['explore_counts']['retry_candidates'],1)
        self.assertEqual(peer.requests,[(uid(197),16,0),(uid(197),2,1),(uid(197),4,0)])
        self.assertEqual(len(mobile.scan()['rows']),1)
    def test_points_first_fallback_with_volunteered_parts(self):
        def script(u,p,o,visit):
            if p==16 and visit==1:return response(u,points(START),status=1,next_offset=1)
            if p==2:return response(u,points(END,offset=1)+stats())
            if p==1:return response(u,summary()+sport())
        peer=ScriptPeer({uid(1):{}},script)
        r=self.recover(peer)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(peer.requests,[(uid(1),16,0),(uid(1),2,1),(uid(1),1,0)])
        self.assertEqual(r['explore_counts']['fallback_lines'],1)
        self.assertEqual(r['explore_counts']['fallback_recovered'],1)
        self.assertEqual(self.state()['explore_anomalies'][0]['reason'],'points-first-response')
        self.assertNotIn('private summary name',json.dumps(self.state()))
    def test_snapshot_with_more_does_not_download_points(self):
        p=ScriptPeer({uid(0):{}},lambda u,p,o,n:response(u,sport(60),status=1,next_offset=10))
        r=self.recover(p)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(p.requests,[(uid(0),16,0)])
        self.assertEqual(r['explore_counts']['snapshots'],1)
        self.assertEqual(r['explore_anomalies'][0]['reason'],'snapshot-more')
        self.assertEqual(mobile.scan()['rows'],[])
    def test_unknown_status_fallback_success(self):
        def script(u,p,o,n):
            if p==16 and n==1:return response(None,status=9,with_line=False)
        p=ScriptPeer({uid(1):{}},script)
        r=self.recover(p)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual([x[1] for x in p.requests],[16,2,1,4,16])
        obj=self.state()['explore_anomalies'][0]
        self.assertEqual((obj['reason'],obj['status'],obj['line_present']),('unexpected-status',9,False))
        self.assertEqual(obj['envelope_layout'],[[1,0]])
    def test_mismatch_and_changed_line_type_do_not_block_following_record(self):
        lines={uid(0):{},uid(1):{},uid(2):{},uid(3):dict(sport=60)}
        def script(u,p,o,n):
            if u==uid(0):return response(uid(999),sport(17)+stats()+points(START,END))
            if u==uid(1):return response(u,sport(17),line_type=3)
            if u==uid(2):return b'\x00'  # malformed protobuf field number
        r=self.recover(ScriptPeer(lines,script))
        self.assertEqual(r['status'],'partial',r)
        self.assertNotIn('error',r)
        self.assertEqual(r['failed'],3)
        self.assertEqual(r['explore_counts']['snapshots'],1)
        self.assertEqual(r['explore_finish_status'],1)
        self.assertEqual(mobile.scan()['rows'],[])
        anomalies=self.state()['explore_anomalies']
        self.assertTrue(any(x['reason']=='uuid-mismatch' and x['uuid_relation']=='other' and x['parts']==[2,4,16] for x in anomalies))
        self.assertTrue(any(x['reason']=='line-type-mismatch' and x['line_type']==3 for x in anomalies))
        self.assertTrue(any(x['reason']=='malformed-response' for x in anomalies))
        self.assertNotIn(uid(999).hex(),json.dumps(anomalies))
        self.assertNotIn(str(START),json.dumps(anomalies))
    def test_late_response_retries_same_record_not_previous_one(self):
        lines={uid(0):dict(sport=60),uid(1):dict(sport=17)}
        def script(u,p,o,n):
            if u==uid(1) and p==16 and n==1:return response(uid(0),sport(60))
        r=self.recover(ScriptPeer(lines,script))
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['explore_counts']['late_retries'],1)
        self.assertEqual(r['explore_counts']['snapshots'],1)
    def test_unavailable_point_fallback_classifies_snapshot_but_never_fabricates_exercise(self):
        lines={uid(0):dict(sport=60),uid(1):dict(sport=17)}
        def script(u,p,o,n):
            if p==2 or (p==16 and n==1):return response(None,status=2,with_line=False)
        r=self.recover(ScriptPeer(lines,script))
        self.assertEqual(r['status'],'partial',r)
        self.assertEqual(r['explore_counts']['snapshots'],1)
        self.assertEqual(r['failed'],1)
        self.assertEqual(r['activities_added'],0)
        self.assertEqual(r['explore_counts']['pending_retry'],1)
        self.assertEqual(mobile.scan()['rows'],[])
    def test_anomalies_are_bounded_and_privacy_filtered(self):
        lines={uid(i):{} for i in range(40)}
        r=self.recover(ScriptPeer(lines,lambda u,p,o,n:response(u,sport(),line_type=3)))
        self.assertEqual(r['failed'],40)
        self.assertEqual(r['explore_counts']['protocol_anomalies'],40)
        self.assertEqual(r['explore_counts']['anomalies_omitted'],8)
        self.assertEqual(len(self.state()['explore_anomalies']),32)
        row=dict(explore_anomalies=[dict(reason='uuid-mismatch',uuid_relation='other',requested=16,
                                        status=0,line_type=2,uuid='private-id',parts=[16,999],line_layout=[[7,2],[9,9]],
                                        digest_stamps=[7,999],raw='private-data')])
        shape=diagnostics.explore_report(row)['explore_anomalies'][0]
        self.assertNotIn('uuid',shape)
        self.assertNotIn('raw',shape)
        self.assertEqual(shape['parts'],[16])
        self.assertEqual(shape['line_layout'],[[7,2]])
        self.assertEqual(shape['digest_stamps'],[7])
    def test_invalid_point_continuation_does_not_abort_other_records(self):
        lines={uid(0):{},uid(1):dict(sport=60)}
        def script(u,p,o,n):
            if u==uid(0) and p==2:return response(u,points(START),status=1,next_offset=0)
        r=self.recover(ScriptPeer(lines,script))
        self.assertEqual(r['status'],'partial',r)
        self.assertEqual(r['failed'],1)
        self.assertEqual(r['explore_counts']['snapshots'],1)
        self.assertEqual(r['explore_finish_status'],1)
        self.assertEqual(self.state()['explore_anomalies'][0]['reason'],'invalid-next-offset')
        self.assertEqual(mobile.scan()['rows'],[])

if __name__=='__main__':unittest.main()
