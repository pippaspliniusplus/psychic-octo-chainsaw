# SPDX-License-Identifier: GPL-3.0-or-later
"""ExploreSync classification, interrupted recovery and private diagnostics."""
import json,shutil,struct,unittest
from unittest.mock import patch
from test_v043 import ExplorePeer,START,END
from test_ble import Peer,FakeBlueZ
import gfdi as g
import ble,mobile,oecommon,diagnostics,exploresync,explore_summary

def uid(n):return struct.pack('<QQ',0x1234567890abcdef,n)

class CatalogPeer(ExplorePeer):
    def __init__(self,lines,interrupt=None,version=1):
        super().__init__()
        self.lines=lines
        self.interrupt=interrupt
        self.version=version
        self.requests=[]
    def respond(self,u,field,raw,status=0,offset=None):
        line=g.pb_bytes(1,u)+g.pb_uint(2,2)+g.pb_bytes(field,raw)
        self.emit(28,g.pb_uint(1,status)+g.pb_bytes(2,line)+(g.pb_uint(3,offset) if offset is not None else b''))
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
        if self.interrupt==u:raise g.ProtocolError('link-lost')
        v=self.lines[u]
        if part==16:
            if v.get('remote'):self.emit(28,g.pb_uint(1,2));return
            self.respond(u,7,g.pb_uint(2,v['sport']) if 'sport' in v else b'')
        elif part==4:
            self.respond(u,5,(g.pb_uint(5,v['timer']) if 'timer' in v else b'')+(g.pb_uint(6,v['elapsed']) if 'elapsed' in v else b''))
        elif part==1:self.respond(u,4,b'')
        elif part==2:
            start=v.get('start',START)
            end=v.get('end',END)
            self.respond(u,8,(g.pb_uint(4,start)+g.pb_uint(4,end) if not v.get('no_points') else b'')+g.pb_uint(9,0))
        else:raise AssertionError(part)

class V044(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def recover(self,peer,key='watch',recheck=False):
        return ble.recover_explore(FakeBlueZ(peer),key,dict(name='Instinct 2S Solar'),recheck)
    def test_198_snapshots_and_sport(self):
        lines={uid(i):dict(sport=60) for i in range(198)}
        lines[uid(198)]=dict(sport=17,timer=600)
        p=CatalogPeer(lines)
        r=self.recover(p)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['explore_counts']['activity_references'],199)
        self.assertEqual(r['explore_counts']['snapshots'],198)
        self.assertEqual(r['explore_counts']['pages'],201)
        self.assertEqual([x for x in p.requests if x[0]!=uid(198)],[(uid(i),16,0) for i in range(198)])
        p=CatalogPeer(lines)
        r=self.recover(p)
        self.assertEqual(r['activities_known'],1)
        self.assertEqual(r['explore_counts']['cached_snapshots'],198)
        self.assertEqual(p.requests,[])
    def test_incremental_commit_and_retry_order(self):
        lines={uid(0):dict(sport=17,timer=600),uid(1):dict(sport=17,timer=600,start=START+900,end=END+900),uid(2):dict(sport=60)}
        r=self.recover(CatalogPeer(lines,interrupt=uid(1)))
        self.assertEqual(r['status'],'partial',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(len(mobile.scan()['rows']),1)
        p=CatalogPeer(lines)
        r=self.recover(p)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(p.requests[0],(uid(2),16,0))
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['activities_known'],1)
        self.assertEqual(len(mobile.scan()['rows']),2)
    def test_batch_and_failures(self):
        lines={uid(0):dict(remote=True),uid(1):dict(sport=60),uid(2):dict(sport=17,timer=600)}
        with patch.object(exploresync,'MAX_LINES',1):
            r=self.recover(CatalogPeer(lines))
            self.assertEqual(r['explore_stop'],'batch-limit')
            self.assertEqual(r['explore_counts']['pending_retry'],3)
            r=self.recover(CatalogPeer(lines))
            self.assertEqual(r['explore_counts']['snapshots'],1)
            r=self.recover(CatalogPeer(lines))
            self.assertEqual(r['activities_added'],1)
        lines[uid(0)]=dict(sport=17,timer=600,start=START-900,end=END-900)
        self.assertEqual(self.recover(CatalogPeer(lines))['activities_added'],1)
    def test_recheck_version_and_file_recovery(self):
        lines={uid(0):dict(sport=60),uid(1):dict(sport=17,timer=600)}
        self.recover(CatalogPeer(lines))
        p=CatalogPeer(lines,version=2)
        self.assertEqual(self.recover(p)['activities_known'],1)
        self.assertEqual(len(p.requests),4)
        p=CatalogPeer(lines,version=2)
        self.assertEqual(self.recover(p,key='another-watch')['activities_known'],1)
        self.assertEqual(len(p.requests),4)
        p=CatalogPeer(lines,version=2)
        self.assertEqual(self.recover(p,recheck=True)['activities_known'],1)
        self.assertEqual(len(p.requests),4)
        for f in mobile.INBOX.glob('explore-*.fit'):f.unlink()
        p=CatalogPeer(lines,version=2)
        self.assertEqual(self.recover(p)['activities_added'],1)
        self.assertEqual([x[0] for x in p.requests],[uid(1)]*3)
    def test_detailed_reasons_and_privacy(self):
        lines={uid(0):{},uid(1):dict(sport=255),uid(2):dict(sport=17),uid(3):dict(sport=17,timer=0),
               uid(4):dict(sport=17,timer=600,no_points=True),uid(5):dict(sport=17,timer=600,start=END,end=START),
               uid(6):dict(sport=17,timer=9000),uid(7):dict(sport=17,timer=600,elapsed=600,end=START+10)}
        r=self.recover(CatalogPeer(lines))
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(r['failed'],7)
        reasons={v['reason']:v['count'] for v in r['explore_reasons']}
        for reason in ('missing-sport','invalid-sport','missing-timer','invalid-timer','missing-timestamps','invalid-timestamps','timer-span-mismatch','summary-added'):
            self.assertEqual(reasons[reason],1)
        with oecommon.database() as db:
            report=diagnostics.snapshot(db)
            rows=db.execute('SELECT line,version FROM explore_checkpoint').fetchall()
            self.assertEqual(len(rows),8)
            self.assertTrue(all(len(line)==len(version)==64 for line,version in rows))
        encoded=json.dumps(report)
        self.assertIn('missing-timer',encoded)
        self.assertNotIn(str(START),encoded)
        self.assertNotIn(uid(0).hex(),encoded)
        self.assertNotIn(rows[0][0],encoded)
    def test_timer_incomplete_optional_metrics(self):
        raw=explore_summary.encode(dict(start=START,end=END,timer=600,sport=0,distance=float('nan'),avg_hr=255))
        self.assertEqual(oecommon.validate(raw),'activity')

if __name__=='__main__':unittest.main()
