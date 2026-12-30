# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic activity notification, ExploreSync and archive regressions."""
import json,shutil,struct,time,unittest
from test_ble import Peer,ActivePeer,FakeBlueZ,data_requests
from test_history import activity,fitfile,message,catalog
import gfdi as g
import ble,mobile,oecommon,fitarchive,diagnostics,fit,explore_summary
from exploresync import ExploreSession

UID=b'private-line-123'
START=1798620000
END=START+600

class LinkPeer(ActivePeer):
    def __init__(self):
        super().__init__()
        self.files={0:catalog({1:(4,activity(4,60))}),1:activity(4,60),7:activity(20)}
    def send(self,data):
        super().send(data)
        kind,body,_=self.sent[-1]
        if kind==g.GDI_REQUEST:
            self.request=body[14:]
            r=g.smart(13,2,g.pb_uint(1,1))
            self.push(g.GDI_RESPONSE,struct.pack('<HIII',1,0,len(r),len(r))+r)
            self.push(5009,catalog({7:(20,self.files[7])})+b'\0')
            self.push(5009,catalog({8:(58,b'invalid')})+b'\0')

class ExplorePeer(Peer):
    def __init__(self,reject=False,invalid=False):
        super().__init__()
        self.reject=reject
        self.invalid=invalid
        self.ops=[]
        self.remote_id=100
    def emit(self,method,body,kind=g.GDI_REQUEST):
        data=g.smart(22,method,body)
        self.remote_id+=1
        for pos in range(0,len(data),17):
            part=data[pos:pos+17]
            self.push(kind,struct.pack('<HIII',self.remote_id,pos,len(data),len(part))+part)
    def line(self,subfield,raw,status=0,offset=None):
        line=g.pb_bytes(1,UID)+g.pb_uint(2,2)+g.pb_bytes(subfield,raw)
        self.emit(28,g.pb_uint(1,status)+g.pb_bytes(2,line)+(g.pb_uint(3,offset) if offset is not None else b''))
    def send(self,data):
        super().send(data)
        kind,body,_=self.sent[-1]
        if kind not in (g.GDI_REQUEST,g.GDI_RESPONSE):return
        service=g.pb_one(body[14:],22,2)
        if service is None:return
        if kind==g.GDI_REQUEST:
            req=g.pb_one(service,1,2)
            assert g.pb_one(req,1,0)==1 and g.pb_one(req,2,0)==2 and len(g.pb_one(req,3,2))==16
            self.emit(2,g.pb_uint(1,3 if self.reject else 1),g.GDI_RESPONSE)
            if not self.reject:
                ref=g.pb_bytes(1,UID)+g.pb_uint(2,2)
                deleted=g.pb_bytes(1,b'deleted-line-123')+g.pb_uint(2,2)+g.pb_uint(3,1)
                other=g.pb_bytes(1,b'private-route000')+g.pb_uint(2,1)
                self.emit(24,g.pb_bytes(1,g.pb_bytes(1,ref)+g.pb_bytes(1,deleted)+g.pb_bytes(1,other)))
        else:
            d=g.pb_one(service,25,2)
            op=g.pb_one(d,2,2) if d is not None else g.pb_one(g.pb_one(service,29,2,b''),1,2)
            if not op:
                self.emit(3,g.pb_uint(1,1));return
            assert g.pb_one(op,1,2)==UID
            part,offset=g.pb_one(op,2,0),g.pb_one(op,3,0)
            self.ops.append((part,offset))
            if part==2:
                if not offset:
                    self.line(8,g.pb_uint(4,START)+g.pb_uint(9,0),1,0 if self.invalid else 1)
                else:self.line(8,g.pb_bytes(4,g.pb_varint(END))+g.pb_uint(9,1))
            elif part==1:self.line(4,g.pb_bytes(2,b'private name')+g.pb_uint(3,END+10))
            elif part==4:self.line(5,g.pb_varint(2*8+5)+struct.pack('<f',812.5)+g.pb_uint(5,600)+g.pb_uint(6,600)+g.pb_uint(14,101))
            elif part==16:self.line(7,g.pb_uint(2,17)+g.pb_uint(3,0))

class V043(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def test_activity_link(self):
        p=LinkPeer()
        result=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'),True,manual=True,activity_link=True)
        self.assertIsNone(result['error'],result)
        self.assertEqual(p.request,bytes.fromhex('6a040a020801'))
        self.assertIn(7,data_requests(p))
        self.assertNotIn(8,data_requests(p))
        self.assertEqual(result['unique_activities_added'],1)
        self.assertEqual(result['announcement_counts']['received'],2)
        self.assertNotIn(g.SYNCHRONIZATION,[p[0] for p in p.sent])
    def test_notifications_invalid_and_nonfit(self):
        s=g.Session(Peer(),123,active_sync=True)
        s.activity_notifications=True
        for data in (b'a',struct.pack('<HBBHBBII',0xfffd,128,20,1,0,128,50,123),
                     struct.pack('<HBBHBBII',5,128,20,1,0,4,50,123)):
            s.unsolicited(5009,data,None)
        self.assertEqual(s.announcement_counts['invalid'],3)
        self.assertFalse(s.announcements)
    def run_explore(self,p):
        return ble.recover_explore(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'))
    def test_explore_read_and_dedup(self):
        p=ExplorePeer()
        r=self.run_explore(p)
        self.assertEqual(r['status'],'complete',r)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(p.ops,[(16,0),(4,0),(2,0),(2,1)])
        self.assertEqual(r['explore_counts']['deleted'],1)
        rows=mobile.scan()['rows']
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]['derived_summary'])
        self.assertEqual((rows[0]['stamp'],rows[0]['metres'],rows[0]['seconds']),(START,812.5,600))
        self.assertEqual(self.run_explore(ExplorePeer())['activities_known'],1)
        with oecommon.database() as db:d=diagnostics.snapshot(db)
        self.assertEqual(d['bluetooth_explore']['activities_known'],1)
        self.assertNotIn('private-line',json.dumps(d))
        self.assertNotIn('812.5',json.dumps(d))
        self.assertNotIn(str(START),json.dumps(d))
        self.assertNotIn(g.DOWNLOAD,[x[0] for x in p.sent])
        self.assertNotIn(5008,[x[0] for x in p.sent])
    def test_explore_rejected(self):
        self.assertEqual(self.run_explore(ExplorePeer(reject=True))['status'],'explore-not-supported')
        self.assertEqual(mobile.scan()['rows'],[])
    def test_explore_bad_offset(self):
        r=self.run_explore(ExplorePeer(invalid=True))
        self.assertEqual(r['status'],'partial')
        self.assertNotIn('error',r)
        self.assertIn({'reason':'invalid-next-offset','count':1},r['explore_reasons'])
        self.assertEqual(mobile.scan()['rows'],[])
    def test_summary_no_guessing(self):
        v=dict(start=START,end=END,timer=600,sport=17,distance=812.5)
        self.assertEqual(oecommon.validate(explore_summary.encode(v)),'activity')
        for change in (dict(start=None),dict(sport=60),dict(timer=0),dict(timer=9999)):
            with self.assertRaises(ValueError):explore_summary.encode(dict(v,**change))
    def test_more_metrics(self):
        raw=fitfile(44,message(140,[(8,1,b'\x11'),(30,1,b'\xfd'),(31,1,b'\x45'),(41,0,b'\x03'),
                                  (69,132,struct.pack('<H',1234)),(70,132,b'\xff\xff'),(71,132,b'\0\0')]),
                    message(79,[(23,131,struct.pack('<h',-60)),(44,0,b'\x11')]),
                    message(384,[(10,131,struct.pack('<h',60)),(12,131,struct.pack('<h',120))]))
        rows=fitarchive.detail(raw)['community_metrics']
        vals=[{v['field']:v['value'] for v in x['values']} for x in rows]
        self.assertEqual(vals,[{8:17,30:-3,31:69,41:3,69:1234},{23:-60,44:17},{10:60,12:120}])

if __name__=='__main__':unittest.main()
