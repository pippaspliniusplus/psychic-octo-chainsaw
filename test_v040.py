# SPDX-License-Identifier: GPL-3.0-or-later
"""Modern read-only recovery, MLR framing and metric-profile regressions.
All files/UUIDs/packets are synthetic; no physical watch is implied.
"""
import json,shutil,struct,time,unittest,zlib
from collections import deque
from test_ble import Peer,FakeBlueZ
from test_history import activity,fitfile,message,u32,T,catalog
import gfdi as g
import ble,mobile,oecommon,fitarchive,diagnostics
from bluez import Transport

def item(number,subtype,raw,tx,shared=0,key_only=False):
    uid=b'\x09'+struct.pack('<Q',number)+b'\x11'+b'\x00'*8
    dt=(b'' if key_only else g.pb_bytes(2,('FIT_TYPE_%s'%subtype).encode()))+g.pb_uint(3,shared)
    return g.pb_bytes(4,g.pb_bytes(1,uid)+g.pb_bytes(2,dt)+g.pb_uint(3,len(raw))+g.pb_uint(5,tx))

class ModernPeer(Peer):
    multilink=True
    def __init__(self,advertises=True,fail_status=False):
        super().__init__(modern=True)
        self.advertises=advertises
        self.fail_status=fail_status
        self.records={1:activity(20),2:activity(33,distance=99000),3:activity(4,60),4:activity(4,distance=50000)}
        self.pulls=[]
    def response(self,ident,service,method,raw):
        data=g.smart(service,method,raw)
        # Multiple GDI fragments, each itself fragmented into legacy ML packets.
        for pos in range(0,len(data),37):
            part=data[pos:pos+37]
            self.push(g.GDI_RESPONSE,struct.pack('<HIII',ident,pos,len(data),len(part))+part)
    def send(self,data):
        super().send(data)
        kind,body,_=self.sent[-1]
        if kind!=g.GDI_REQUEST:return
        ident,off,total,count=struct.unpack_from('<HIII',body)
        raw=body[14:]
        assert off==0 and total==count==len(raw)
        core=g.pb_one(raw,13,2)
        f=g.pb_one(raw,43,2)
        if core is not None:
            req=g.pb_one(core,8,2)
            assert g.pb_one(req,2,0)==1 and g.pb_one(req,16,2)==b''
            self.response(ident,13,9,g.pb_bytes(16,b'') if self.advertises else b'')
        elif (req:=g.pb_one(f,9,2)) is not None:
            dt=g.pb_one(req,6,2)
            label=g.pb_one(dt,2,2) if dt is not None else None
            cursor=g.pb_one(req,2,0)
            rows=b''
            next_cursor=0
            if label==b'FIT_TYPE_20' or label is None:
                rows+=item(1,20,self.records[1],1)
            if label==b'FIT_TYPE_33' or label is None:
                rows+=item(2,33,self.records[2],2)
            if label==b'FIT_TYPE_4':
                if cursor==0:
                    rows+=item(3,4,self.records[3],3,8)
                    next_cursor=3
                else:
                    rows+=item(4,4,self.records[4],4,8,True)
            if label is None:
                rows+=item(3,4,self.records[3],3)+item(4,4,self.records[4],4)
            self.response(ident,43,10,g.pb_uint(2,7)+g.pb_uint(3,next_cursor)+rows)
        else:
            req=g.pb_one(f,1,2)
            assert req is not None
            ref=g.pb_one(req,1,2)
            uid=g.pb_one(ref,1,2)
            handle=struct.unpack('<Q',g.pb_one(uid,1,1))[0]
            assert g.pb_one(ref,4,0) is None
            assert g.pb_one(req,3,0)==0 and g.pb_one(req,4,0)==0
            self.response(ident,43,2,g.pb_uint(3,handle)+g.pb_uint(7,15))
    def read_pipe(self,handle,size,window,on_gfdi,deadline):
        assert window==15 and size==len(self.records[handle])
        self.pulls.append(handle)
        if self.fail_status and handle==1:
            raw=g.smart(43,20,g.pb_uint(2,handle)+g.pb_uint(3,9))
            on_gfdi(g.frame(g.GDI_REQUEST,struct.pack('<HIII',99,0,len(raw),len(raw))+raw))
        return self.records[handle]

class V040(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def run_peer(self,peer):
        return ble.recover_history(FakeBlueZ(peer),'watch',dict(name='Instinct 2S Solar'))
    def test_paginated_history_and_dedup(self):
        peer=ModernPeer()
        result=self.run_peer(peer)
        self.assertEqual(result['status'],'complete',result)
        self.assertEqual(result['pages'],5)
        self.assertEqual(result['catalog_items'],4)
        self.assertEqual((result['activities_added'],result['snapshots_added']),(3,1))
        self.assertEqual(len(peer.pulls),4)
        self.assertEqual(len(mobile.scan()['rows']),3)
        self.assertNotIn(g.DOWNLOAD,[x[0] for x in peer.sent])
        self.assertEqual(self.run_peer(ModernPeer())['activities_known'],3)
        with oecommon.database() as db:
            report=diagnostics.snapshot(db)
        self.assertEqual(report['bluetooth_history']['activities_known'],3)
        self.assertNotIn('uid',json.dumps(report['bluetooth_history']))
        self.assertNotIn('"ref"',json.dumps(report['bluetooth_history']))
    def test_negative_capability_does_not_download(self):
        p=ModernPeer(False)
        result=self.run_peer(p)
        self.assertEqual(result['status'],'fileaccess-not-advertised')
        self.assertEqual(p.pulls,[])
        self.assertFalse(list(mobile.INBOX.iterdir()))
    def test_device_failure_never_commits_file(self):
        r=self.run_peer(ModernPeer(fail_status=True))
        self.assertEqual((r['status'],r['failed'],r['activities_added']),('partial',1,2),r)
        self.assertFalse((mobile.INBOX/(oecommon.digest(activity(20))+'.fit')).exists())
    def test_bad_labels_and_conflicting_size(self):
        raw=activity(4)
        data=item(1,4,raw,1,4)+item(2,20,raw,2,4)
        with self.assertRaisesRegex(g.ProtocolError,'bad-directory'):g.history_page(data,{})
    def test_backup_priority(self):
        raw=activity(4)
        rows=catalog({i:(58,raw) for i in range(1,50)})+catalog({50:(72,raw),51:(74,raw)})
        entries,_=g.watch_catalog(rows,True)
        self.assertEqual({e[0] for e in entries[:2]},{72,74})
    def test_metric_layouts(self):
        msg=message(241,[(253,134,u32(T)),(0,134,u32(150)),(1,0,b'\x01')])
        detail=fitarchive.detail(fitfile(44,msg))
        self.assertTrue(detail['metric_profiles'][0]['observed_layout'])
        self.assertEqual(detail['metric_profiles'][0]['fields'][1]['base_type'],'uint32')
        self.assertEqual(detail['raw'][0]['fit_timestamp'],T+631065600)
        self.assertFalse(fitarchive.detail(fitfile(44,message(241,[(0,2,b'\x11')])))['metric_profiles'][0]['observed_layout'])
    def test_raw_mlr_pipe_sequence_and_compression(self):
        raw=activity(20)
        compressed=zlib.compress(raw)
        self.pipe(raw,compressed,15)
        self.pipe(raw,raw,0)
        with self.assertRaisesRegex(g.ProtocolError,'bad-transfer'):
            self.pipe(raw,compressed[:-1],15)
        with self.assertRaisesRegex(g.ProtocolError,'bad-transfer'):
            self.pipe(raw,raw+b'X',0)
    def pipe(self,expected,wire,window):
        # Directly drive actual BlueZ Transport.read_pipe with independent
        # wire-format fixtures (registration, configuration, duplicate,
        # out-of-order, cumulative ACK, and remote close).
        t=object.__new__(Transport)
        t.multilink=True;t.handle=1;t.client=0x1234
        controls=[];writes=[];gfdi=[]
        t.write_control=controls.append;t.write=writes.append
        key=struct.pack('<QH',t.client,0x2018)
        q=deque([b'\0\1'+key+b'\0\x82\x01',b'\x01hello',b'\xa0\x40\0\0\0'])
        # seq=1 first data, seq=2 sent before seq=1, retry, duplicate
        packets=[b'\xa0'+bytes(((i+1)&63,))+wire[j:j+5] for i,j in enumerate(range(0,len(wire),5))]
        if len(packets)>1:q.append(packets[1])
        q.extend([packets[0],packets[0]]+packets[1:])
        q.append(b'\0\3'+key+b'\x82\0')
        t.packet=lambda deadline:q.popleft()
        actual=t.read_pipe(23,len(expected),window,gfdi.append,time.monotonic()+3)
        self.assertEqual(actual,expected)
        self.assertEqual(gfdi,[b'hello'])
        self.assertEqual(controls[0],b'\0\0'+key+b'\x02')
        self.assertEqual(writes[0],b'\xa0\0\0\0'+struct.pack('<I',23))
        self.assertEqual(writes[1],b'\xa0\x40') # ACK configure

if __name__=='__main__':unittest.main(verbosity=2)
