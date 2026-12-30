# SPDX-License-Identifier: GPL-3.0-or-later
"""Protocol and importer regression tests; all Bluetooth peers are simulated."""
import os
import struct
import sys
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import deque
from unittest.mock import patch

home=TemporaryDirectory()
os.environ['HOME']=home.name
sys.path[:0]=['app','helper']
from gfdi import *
from gfdi import DATA as CHUNK
from oecommon import database, put, digest
import mobile
import ble
from bluez import Transport

sample=Path('sample.fit').read_bytes()

class Peer:
    """Emulates a watch's legacy GFDI response stream in small notifications."""
    multilink=False
    def __init__(self,fail=False,modern=False):
        self.queue=deque()
        self.sent=[]
        self.fail=fail
        self.parser=Decoder()
        self.files={0:struct.pack('<HBBHBBII',1,128,4,43,0,128,len(sample),111)
                      +struct.pack('<HBBHBBII',2,128,2,1,0,128,12,120),1:sample}
        self.push(5024,struct.pack('<HHIHH',112,123,456,100,512),128|3)
        self.push(5050,b'\x0c'+b'\0'*11+(b'\x04' if modern else b'\0'),128|4)
    def register(self,client):
        self.client=client
    def push(self,kind,body=b'',seq=None):
        data=frame(kind,body,seq)
        self.queue.extend(data[i:i+7] for i in range(0,len(data),7))
    def send(self,data):
        for kind,payload,seq in self.parser.feed(data):
            self.sent.append((kind,payload,seq))
            if kind==DOWNLOAD:
                index,offset,request,seed,size=struct.unpack('<HIBHI',payload)
                assert offset==seed==size==0 and request==1
                raw=self.files[index]
                self.push(RESPONSE,struct.pack('<HBBI',DOWNLOAD,0,0,len(raw)))
                rolling=0
                for pos in range(0,len(raw),13):
                    part=raw[pos:pos+13]
                    rolling=crc16(part,rolling)
                    wrong=bool(self.fail and index and pos>0)
                    self.push(CHUNK,struct.pack('<BHI',0,rolling ^ int(wrong),pos)+part,0x80|((pos//13)%32))
    def recv(self,deadline):
        if not self.queue:
            raise ProtocolError('timeout')
        return self.queue.popleft()

class FakeBlueZ:
    def __init__(self,peer):
        self.peer=peer
    @contextmanager
    def connect(self,device,tick,**kwargs):
        tick()
        yield self.peer

class SequenceBlueZ:
    """A fresh simulated transport per connection, like the real BlueZ client."""
    def __init__(self,*peers):
        self.peers=deque(peers)
        self.connected=0
    @contextmanager
    def connect(self,device,tick,**kwargs):
        self.connected+=1
        tick()
        yield self.peers.popleft()

class ActivePeer(Peer):
    def send(self,data):
        super().send(data)
        kind,body,_=self.sent[-1]
        if kind==SYSTEM_EVENT:
            self.push(RESPONSE,struct.pack('<HB',SYSTEM_EVENT,0))
            self.push(SYNCHRONIZATION,b'')
        elif kind==DIRECTORY_FILTER:
            self.push(RESPONSE,struct.pack('<HB',DIRECTORY_FILTER,0))
        elif kind==5031:
            self.push(RESPONSE,struct.pack('<HB',5031,0)+b'\0')

def variant(distance):
    # Same size and catalog signature, different valid activity content.
    body=sample[:-8]+struct.pack('<I',distance)+sample[-4:-2]
    return body+struct.pack('<H',crc16(body))

def data_requests(peer):
    return [struct.unpack_from('<H',x[1])[0] for x in peer.sent if x[0]==DOWNLOAD and struct.unpack_from('<H',x[1])[0]]

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def test_wire_independent_examples(self):
        self.assertEqual(crc16(b'123456789'),0xbb3d)
        self.assertEqual(frame(5031).hex(),'00020605a7133b7500')
        self.assertEqual(frame(5002,struct.pack('<HIBHI',0,0,1,0,0)).hex(),
                         '000213038a1301010101010201010101010103f54100')
        self.assertEqual(frame(5000,struct.pack('<HBBI',5004,0,0,502)).hex(),
                         '00020e0588138c130103f6010103fe5900')
        for raw in (b'',b'abc\0\0def',bytes(range(256))*3,b'z'*254,b'z'*255):
            self.assertEqual(cobs_decode(cobs_encode(raw)),raw)
        # Compact sequence reference from protocol docs.
        self.assertEqual(list(Decoder().feed(b'\0'+cobs_encode(bytes.fromhex('09000898280110d7f5'))+b'\0'))[0],
                         (5008,bytes.fromhex('280110'),0x98))
    def test_frame_integrity(self):
        with self.assertRaisesRegex(ProtocolError,'bad-frame'):
            list(Decoder().feed(b'\0'+cobs_encode(bytes.fromhex('0600a7133b74'))+b'\0'))
        d=Decoder()
        raw=frame(5031)
        self.assertEqual(list(d.feed(raw[:4])),[])
        self.assertEqual(list(d.feed(raw[4:])),[(5031,b'',None)])
        with self.assertRaisesRegex(ProtocolError,'bad-directory'):
            directory(b'abc')
    def test_session_and_directory(self):
        peer=Peer()
        s=Session(peer,100)
        s.initialize()
        self.assertEqual(directory(s.download(0,MAX_DIRECTORY)),[(1,43,len(sample),111)])
        self.assertEqual(s.download(1,1000,expected=len(sample)),sample)
        self.assertTrue(all(kind in (RESPONSE,5050,5031,DOWNLOAD) for kind,body,seq in peer.sent))
        self.assertIn(0x83,[seq for kind,body,seq in peer.sent if kind==RESPONSE])
    def test_modern_protocol_refused(self):
        with self.assertRaisesRegex(ProtocolError,'unsupported-protocol'):
            Session(Peer(modern=True),99).initialize()
    def test_download_size(self):
        s=Session(Peer(),99)
        s.initialize()
        with self.assertRaisesRegex(ProtocolError,'bad-size'):
            s.download(1,1)
    def test_sync_and_deduplicate_across_repeat(self):
        device=dict(name='Example watch')
        r=ble.run_sync(FakeBlueZ(Peer()),'key',device,False)
        self.assertEqual((r['added'],r['failed'],r['error']),(1,0,None))
        self.assertEqual(len(mobile.scan()['rows']),1)
        peer=Peer()
        r=ble.run_sync(FakeBlueZ(peer),'key',device,False)
        self.assertEqual((r['added'],r['skipped']),(0,1))
        self.assertEqual(len([x for x in peer.sent if x[0]==DOWNLOAD and struct.unpack_from('<H',x[1])[0]!=0]),0)
        self.assertEqual(len([x for x in peer.sent if x[0]==DOWNLOAD]),3)
        r=ble.run_sync(FakeBlueZ(Peer()),'key',device,True)
        self.assertEqual(r['skipped'],1)
        (mobile.INBOX/(digest(sample)+'.fit')).unlink()
        r=ble.run_sync(FakeBlueZ(Peer()),'key',device,False)
        self.assertEqual(r['added'],1)
    def test_failed_chunk_never_published(self):
        peer=Peer(fail=True)
        r=ble.run_sync(FakeBlueZ(peer),'key',dict(name='Example watch'),False)
        self.assertEqual(r['error'],'bad-transfer')
        self.assertEqual(list(mobile.INBOX.iterdir()),[])
    def test_ui_request_and_auto(self):
        self.assertFalse(mobile.change('ble_sync','x'))
        with database() as db:
            put(db,'ble_live',dict(code='ready',heartbeat=time.time(),devices=[dict(id='x')]))
        self.assertFalse(mobile.change('ble_sync','not-paired'))
        self.assertTrue(mobile.change('ble_sync','x'))
        self.assertFalse(mobile.change('ble_verify','x'))
        self.assertTrue(mobile.change('ble_auto','x'))
        self.assertTrue(mobile.change('ble_stop_auto',True))
        self.assertEqual(mobile.state()['ble']['code'],'ready')
        with database() as db:
            put(db,'ble_live',dict(code='reading',heartbeat=time.time()-60,devices=[dict(id='x')]))
        self.assertFalse(mobile.change('ble_sync','x'))
        self.assertEqual(mobile.state()['ble']['code'],'helper-offline')
    def test_fit_requests_are_isolated_from_gps_and_scale(self):
        devices=[dict(id='watch',name='Instinct 2S Solar',group='watch'),
                 dict(id='gps1',name='GPSMAP 66i',gps=True),
                 dict(id='gps2',name='GPSMAP 66i',gps=True),
                 dict(id='scale',name='Index S2',group='scale'),
                 dict(id='bp',name='Index BPM',group='bpm')]
        with database() as db:
            put(db,'ble_live',dict(code='ready',heartbeat=time.time(),devices=devices))
        for target in ('gps1','gps2','scale'):
            for action in ('ble_sync','ble_verify','ble_auto','ble_recovery','ble_standard'):
                self.assertFalse(mobile.change(action,target))
        self.assertTrue(mobile.change('ble_recovery','watch'))
        self.assertTrue(mobile.state()['ble']['pending'])
        self.assertFalse(mobile.change('ble_sync','watch'))
        self.assertFalse(mobile.request_gpx_ble('tracks','gps1')['ok'])
        with database() as db:
            self.assertEqual(ble.get(db,'ble_request')[:2],['watch','recovery'])
            put(db,'ble_request',None)
        self.assertTrue(mobile.request_gpx_ble('tracks','gps1')['ok'])
        self.assertFalse(mobile.change('ble_sync','watch'))
        self.assertFalse(mobile.change('ble_recovery','watch'))

    def test_active_default_is_model_specific_and_standard_override_queues(self):
        target=dict(id='watch',name='My Garmin',model_name='instinct 2s solar',connected=False)
        self.assertTrue(ble.prefer_active_watch(target))
        self.assertTrue(ble.prefer_active_watch(dict(name='Garmin Instinct® 2S Solar')))
        self.assertTrue(ble.device_view('watch',target)['active_default'])
        for d in (dict(name='Instinct 2'),dict(name='Instinct 2 Solar'),dict(name='Forerunner 255'),
                  dict(name='Instinct 2S Solar',group='bpm'),dict(name='Instinct 2S Solar',gps=True),
                  dict(name='Instinct 2S Solar',model_name='unrelated watch')):
            self.assertFalse(ble.prefer_active_watch(d))
        with database() as db:
            put(db,'ble_live',dict(code='ready',heartbeat=time.time(),devices=[ble.device_view('watch',target)]))
        self.assertTrue(mobile.change('ble_standard','watch'))
        self.assertFalse(mobile.change('ble_sync','watch'))
        with database() as db:
            self.assertEqual(ble.get(db,'ble_request')[:2],['watch','standard'])
            put(db,'ble_request',None)
        self.assertTrue(mobile.change('ble_auto','watch'))
        self.assertTrue(mobile.change('ble_verify','watch'))
        with database() as db:
            self.assertEqual(ble.get(db,'ble_auto'),'watch')
            self.assertEqual(ble.get(db,'ble_request')[:2],['watch','verify'])
    def test_watch_empty_catalog_is_not_success(self):
        p=Peer()
        p.files[0]=bytes(16)
        r=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'),False,standard=True)
        self.assertEqual(r['error'],'no-files')
        self.assertEqual(r['activity_files'],0)
        self.assertEqual(r['stage'],'directory-download')

    def test_watch_recovers_from_one_unavailable_file(self):
        class RejectingPeer(Peer):
            def send(self,data):
                # Decode a complete outgoing frame and consume an explicit
                # generic rejection for index 2; serve remaining valid files.
                messages=list(Decoder().feed(data))
                if messages and messages[0][0]==DOWNLOAD and struct.unpack_from('<H',messages[0][1])[0]==2:
                    self.sent.extend(messages)
                    self.push(RESPONSE,struct.pack('<HB',DOWNLOAD,1))
                else:super().send(data)
        p=RejectingPeer()
        p.files[0]=bytes(16)+struct.pack('<HBBHBBII',2,128,4,43,0,128,len(sample),200)+struct.pack('<HBBHBBII',1,128,4,44,0,128,len(sample),100)
        r=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'),False,standard=True)
        self.assertEqual((r['added'],r['failed'],r['count'],r['error']),(1,1,2,None))
        self.assertEqual(r['issues'],[dict(file='FIT #2',code='download-rejected',catalog_type=4,session='standard',disposition='failed',category='download-rejected')])
        self.assertEqual(r['activity_files'],2)
        self.assertEqual(len(mobile.scan()['rows']),1)

    def test_watch_active_recovery_imports_fit_and_deduplicates(self):
        class ActivePeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==5030:
                    self.push(RESPONSE,struct.pack('<HB',5030,0))
                    self.push(5037,b'')
                elif kind==5007:
                    self.push(RESPONSE,struct.pack('<HB',5007,0))
                elif kind==5031:
                    self.push(RESPONSE,struct.pack('<HB',5031,0)+b'\0')
        device=dict(name='Example watch')
        for expected in (1,0):
            p=ActivePeer()
            r=ble.run_sync(FakeBlueZ(p),'watch',device,False,recovery=True)
            self.assertEqual((r['added'],r['error']),(expected,None))
            self.assertTrue(r['recovery'])
            self.assertIn((5030,b'\x08\x00',None),p.sent)
            self.assertIn((5007,b'\0',None),p.sent)
            self.assertEqual(r['activity_files'],1)
        self.assertEqual(len(mobile.scan()['rows']),1)

    def test_instinct_checks_standard_activity_catalog_despite_known_active_entries(self):
        # 0.35 could report known activity candidates and never look at the
        # standard catalog. The two catalogs may reuse an identical index,
        # number, size and timestamp but contain different activity payloads.
        device=dict(name='Instinct 2S Solar')
        entry=(1,43,len(sample),111)
        ble.persist(sample,'watch',entry)
        def peers(raw):
            a=ActivePeer()
            b=Peer()
            b.files[1]=raw
            return a,b
        other=variant(700000)
        self.assertEqual(len(other),len(sample))
        self.assertEqual(ble.validate(other),'activity')
        a,b=peers(other)
        r=ble.run_sync(SequenceBlueZ(a,b),'watch',device,False)
        self.assertEqual((r['activities_added'],r['activities_known'],r['error']),(1,1,None))
        self.assertEqual(len(mobile.scan()['rows']),2)
        self.assertEqual(data_requests(a),[1])
        self.assertEqual(data_requests(b),[1])
        self.assertEqual(r['catalog_attempts'][-1]['purpose'],'activity-check')
        self.assertEqual(r['catalog_attempts'][-1]['activities_added'],1)
        self.assertFalse(any(x[0]==DIRECTORY_FILTER for x in b.sent))
        # On an automatic repeat, session-scoped, intact checkpoints avoid
        # re-downloading both activity files.
        a,b=peers(other)
        r=ble.run_sync(SequenceBlueZ(a,b),'watch',device,False)
        self.assertEqual((r['activities_added'],r['activities_known']),(0,2))
        self.assertEqual(data_requests(a),[])
        self.assertEqual(data_requests(b),[])
        # Explicit sync re-reads both possible activity/snapshot candidates,
        # even if a watch reused the same directory signature.
        a,b=peers(variant(900000))
        r=ble.run_sync(SequenceBlueZ(a,b),'watch',device,False,manual=True)
        self.assertEqual((r['activities_added'],r['activities_known']),(1,1))
        self.assertEqual(len(mobile.scan()['rows']),3)
        self.assertEqual(data_requests(a),[1])
        self.assertEqual(data_requests(b),[1])

    def test_instinct_standard_pass_failure_retains_active_import(self):
        a,b=ActivePeer(),Peer(fail=True)
        r=ble.run_sync(SequenceBlueZ(a,b),'watch',dict(name='Instinct 2S Solar'),False)
        self.assertEqual(r['error'],'bad-transfer')
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(len(mobile.scan()['rows']),1)

    def test_watch_original_catalog_survives_empty_filtered_catalogs(self):
        class EmptyFilteredPeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==DIRECTORY_FILTER:
                    self.files[0]=bytes(16) if body==b'\x00' else b''
                    self.push(RESPONSE,struct.pack('<HB',DIRECTORY_FILTER,0))
        p=EmptyFilteredPeer()
        r=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'),False,standard=True)
        self.assertEqual((r['added'],r['failed'],r['error']),(1,0,None))
        self.assertEqual([x['filter'] for x in r['catalog_attempts']],[None,3,0])
        self.assertEqual([x['bytes'] for x in r['catalog_attempts']],[32,0,16])
        self.assertEqual([x['supported'] for x in r['catalog_attempts']],[1,0,0])
        self.assertEqual(r['catalog_attempts'][-1]['reserved'],1)
        requests=[struct.unpack_from('<H',x[1])[0] for x in p.sent if x[0]==DOWNLOAD]
        self.assertEqual(requests,[0,1,0,0])
        self.assertEqual(r['preferred_session'],'standard')
        self.assertFalse(any(x[0]==SYSTEM_EVENT for x in p.sent))
    def test_watch_empty_active_retries_original_session(self):
        class ActiveEmptyPeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==SYSTEM_EVENT:
                    self.push(RESPONSE,struct.pack('<HB',SYSTEM_EVENT,0))
                    self.push(SYNCHRONIZATION,b'')
                elif kind==DIRECTORY_FILTER:
                    self.files[0]=b''
                    self.push(RESPONSE,struct.pack('<HB',DIRECTORY_FILTER,0))
                elif kind==5031:
                    self.push(RESPONSE,struct.pack('<HB',5031,0)+b'\0')
        peers=[ActiveEmptyPeer(),Peer()]
        class SequenceBlueZ:
            def __init__(self):self.connected=0
            @contextmanager
            def connect(self,device,tick,**kwargs):
                p=peers[self.connected]
                self.connected+=1
                yield p
        b=SequenceBlueZ()
        r=ble.run_sync(b,'watch',dict(name='Instinct 2S Solar'),False)
        self.assertEqual(r['preferred_session'],'active')
        self.assertFalse(r['recovery'])
        self.assertEqual((b.connected,r['added'],r['error']),(2,1,None))
        self.assertEqual([(a['session'],a['filter'],a['supported']) for a in r['catalog_attempts']],
                         [('active',3,0),('active',1,0),('active',0,0),('standard',None,1)])
        self.assertFalse(any(x[0]==DIRECTORY_FILTER for x in peers[1].sent))
    def test_watch_catalog_diagnostics_non_fit_and_unknown(self):
        p=Peer()
        p.files[0]=bytes(16)+struct.pack('<HBBHBBII',1,12,7,43,0,128,40,111)+struct.pack('<HBBHBBII',2,128,99,44,0,128,30,112)
        r=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'),False,standard=True)
        self.assertEqual((r['error'],r['total']),('no-files',0))
        self.assertEqual(len(r['catalog_attempts']),3)
        a=r['catalog_attempts'][0]
        self.assertEqual((a['bytes'],a['entries'],a['fit'],a['supported']),(48,2,1,0))
        self.assertEqual(a['types'],[dict(type=12,subtype=7,count=1),dict(type=128,subtype=99,count=1)])
        self.assertEqual(r['catalog_types'],[dict(subtype=99,available=1,selected=0,added=0,known=0,failed=0)])
        self.assertEqual([struct.unpack_from('<H',x[1])[0] for x in p.sent if x[0]==DOWNLOAD],[0,0,0])
    def test_watch_directory_not_ready_tries_pending_filter(self):
        class DirectoryNotReadyPeer(Peer):
            def __init__(self):
                super().__init__()
                self.first=True
            def send(self,data):
                messages=list(Decoder().feed(data))
                if self.first and messages and messages[0][0]==DOWNLOAD:
                    self.first=False
                    self.sent.extend(messages)
                    self.push(RESPONSE,struct.pack('<HBBI',DOWNLOAD,0,3,0))
                else:super().send(data)
        p=DirectoryNotReadyPeer()
        r=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'),False,standard=True)
        self.assertEqual((r['added'],r['error']),(1,None))
        self.assertEqual(r['catalog_attempts'][0]['error'],'file-not-ready')
        self.assertEqual(r['catalog_attempts'][1]['supported'],1)
    def test_readonly_fileaccess_probe_and_chunked_catalog(self):
        class ProbePeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind!=GDI_REQUEST:return
                ident,offset,total,length=struct.unpack_from('<HIII',body)
                self.assert_request=body[14:]
                assert offset==0 and total==length==len(body)-14
                if ident==1:
                    # Independent wire fixture: Smart Core.CapabilityRequest
                    # with only an empty FileAccess extension (no GUID).
                    assert body[14:]==bytes.fromhex('6a054203820100')
                    raw=pb_bytes(13,pb_bytes(9,pb_uint(2,1)+pb_bytes(16,b'')))
                else:
                    req=pb_one(pb_one(body[14:],43,2),9,2)
                    assert pb_one(req,3,0)==128
                    dtype=pb_one(req,6,2)
                    assert pb_one(dtype,2,2)==b'FIT_TYPE_4'
                    # Different device response ID, multi-chunk page and
                    # key-only earlier item; no file UUID or label persisted.
                    first=pb_bytes(2,pb_uint(3,9))
                    second=pb_bytes(2,pb_bytes(2,b'FIT_TYPE_4')+pb_uint(3,9))
                    other=pb_bytes(2,pb_bytes(2,b'private-identifier'))
                    raw=pb_bytes(43,pb_bytes(10,pb_uint(3,42)+pb_bytes(4,first)+pb_bytes(4,second)+pb_bytes(4,other)))
                for pos in range(0,len(raw),7):
                    part=raw[pos:pos+7]
                    self.push(GDI_RESPONSE,struct.pack('<HIII',ident+100,pos,len(raw),len(part))+part,0x83)
        peer=ProbePeer()
        with database() as db:put(db,'ble_last',dict(added=5))
        result=ble.probe_file_access(FakeBlueZ(peer),'watch',dict(name='Instinct 2S Solar'))
        self.assertEqual((result['status'],result['catalog_items'],result['activity_candidates'],result['unknown_items'],result['more_pages']),('catalog',3,2,1,True))
        self.assertNotIn('private-identifier',repr(result))
        self.assertEqual(mobile.state()['ble_last']['added'],5)
        self.assertEqual(mobile.state()['ble_probe_last'],result)
        self.assertFalse(any(x[0] in (DOWNLOAD,5008,5030) for x in peer.sent))
        self.assertTrue(any(x[0]==RESPONSE and x[1][:3]==struct.pack('<HB',GDI_RESPONSE,0) for x in peer.sent))
        self.assertFalse(list(mobile.INBOX.iterdir()))

    def test_fileaccess_negative_results_and_auth_not_bypassed(self):
        class EmptyCaps(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==GDI_REQUEST:
                    payload=pb_bytes(13,pb_bytes(9,b''))
                    self.push(GDI_RESPONSE,struct.pack('<HIII',1,0,len(payload),len(payload))+payload)
        for peer,expected in ((Peer(),'capability-no-response'),(EmptyCaps(),'fileaccess-not-advertised')):
            result=ble.probe_file_access(FakeBlueZ(peer),'watch',dict(name='Instinct 2S Solar'))
            self.assertEqual(result['status'],expected)
            self.assertEqual(len([x for x in peer.sent if x[0]==GDI_REQUEST]),1)
        p=Peer();p.push(5101,b'')
        r=ble.probe_file_access(FakeBlueZ(p),'watch',dict(name='Instinct 2S Solar'))
        self.assertEqual(r.get('error'),'authentication')
        self.assertFalse(any(x[0]==DOWNLOAD for x in p.sent))
        with database() as db:
            put(db,'ble_live',dict(code='ready',heartbeat=time.time(),devices=[dict(id='watch',name='Instinct 2S Solar',group='watch'),dict(id='bpm',name='Index BPM',group='bpm')]))
        self.assertFalse(mobile.change('ble_fileaccess_probe','bpm'))
        self.assertTrue(mobile.change('ble_fileaccess_probe','watch'))
        self.assertFalse(mobile.change('ble_sync','watch'))
        with database() as db:self.assertEqual(ble.get(db,'ble_request')[:2],['watch','fileaccess-probe'])

    def test_fileaccess_malformed_page_cannot_be_activity(self):
        # Conflicting type keys and oversized catalogs are explicit errors.
        one=pb_bytes(2,pb_bytes(2,b'FIT_TYPE_4')+pb_uint(3,1))
        two=pb_bytes(2,pb_bytes(2,b'FIT_TYPE_32')+pb_uint(3,1))
        with self.assertRaisesRegex(ProtocolError,'bad-frame'):
            probe_catalog_summary(pb_bytes(4,one)+pb_bytes(4,two))
        with self.assertRaisesRegex(ProtocolError,'bad-size'):
            probe_catalog_summary(pb_bytes(4,one)*129)

    def test_explicit_export(self):
        (mobile.INBOX/'example.fit').write_bytes(sample)
        ident=mobile.scan()['rows'][0]['id']
        with database() as db:
            put(db,'ble_live',dict(code='bluetooth-off',heartbeat=time.time(),devices=[]))
        self.assertFalse(mobile.change('export_fit','../other'))
        self.assertTrue(mobile.change('export_fit',ident))
        ble.process_export()
        result=mobile.state()['export_last']
        self.assertEqual(result['code'],'exported')
        self.assertEqual((Path.home()/'Downloads'/result['file']).read_bytes(),sample)
        self.assertFalse(mobile.change('export_fit','0'*64))
        self.assertTrue(mobile.change('export_fit',ident))
        (mobile.INBOX/'example.fit').write_bytes(b'changed')
        ble.process_export()
        self.assertEqual(mobile.state()['export_last']['code'],'export-error')
    def test_multilink_registration_and_fragmentation(self):
        # Exercise the actual transport methods without D-Bus.
        t=Transport.__new__(Transport)
        t.multilink=True
        t.control_rx=False
        t.trace=lambda **kw:None
        t.handle=None
        writes=[]
        t.write=writes.append
        key=struct.pack('<QH',123,1)
        t.packet=lambda _: b'\0\1'+key+b'\0\x12\0'
        t.register(123)
        self.assertEqual(t.handle,0x12)
        self.assertEqual(writes[0],b'\0\0'+key+b'\0')
        t.send(bytes(range(40)))
        self.assertEqual([len(x) for x in writes[1:]],[20,20,3])
        self.assertEqual(b''.join(x[1:] for x in writes[1:]),bytes(range(40)))
        t.packet=lambda _: b'\0\1'+key+b'\0\x82\1'
        with self.assertRaisesRegex(ProtocolError,'unsupported-protocol'):
            t.register(123)

    def test_multilink_writable_notification_control(self):
        from unittest.mock import Mock
        t=Transport.__new__(Transport)
        t.multilink=True
        t.control_rx=True
        t.rx_mode="request"
        t.trace=Mock()
        t.tick=lambda:None
        t.handle=None
        t.receiver=Mock()
        t.bluez=Mock()
        t.bluez.dbus.ByteArray.side_effect=lambda x:x
        t.write=Mock()
        key=struct.pack('<QH',123,1)
        t.packet=lambda _: b'\0\1'+key+b'\0\x12\0'
        t.register(123)
        self.assertEqual(t.receiver.WriteValue.call_args.args[0],b'\0\0'+key+b'\0')
        t.write.assert_not_called()
        t.send(b'abc')
        t.write.assert_called_once_with(b'\x12abc')

class GPSMAPWriteModeTests(unittest.TestCase):
    """Regression fixture reconstructed from the user's 0.24.0 capability screenshots."""
    def fixture(self):
        from unittest.mock import Mock
        import bluez
        b=bluez.BlueZ.__new__(bluez.BlueZ)
        b.dbus=Mock()
        b.dbus.ByteArray.side_effect=bytes
        b.dbus.Dictionary.side_effect=lambda values,**kw:dict(values)
        b.dbus.DBusException=RuntimeError
        b.bus=Mock()
        b.pump=Mock()
        path='/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF'
        ml=path+'/service0001'
        old=path+'/service0002'
        both=['notify','read','write','write-without-response']
        command=['write-without-response']
        objects={ml:{bluez.GATT:{'UUID':bluez.ML}},
                 old:{bluez.GATT:{'UUID':bluez.uuid('8022')}}}
        chars={}
        for service,short,flags in [(ml,'2803',['read','write','write-without-response'])]+[
            v for i in range(3) for v in [(ml,'281'+str(i),both),(ml,'282'+str(i),command)]
        ]+[(old,'cd28',['notify','read']),(old,'4c80',command)]:
            p=service+'/char'+short
            objects[p]={bluez.CHAR:{'UUID':bluez.uuid(short),'Flags':list(flags),'Service':service}}
            chars[p]=Mock()
        device=Mock()
        props=Mock()
        props.Get.side_effect=lambda iface,prop,**kw: {
            'Paired':True,'Connected':True,'ServicesResolved':True,'Address':'AA:BB:CC:DD:EE:FF'
        }[prop]
        props.GetAll.return_value={'Paired':True,'Connected':True,'ServicesResolved':True,'Address':'AA:BB:CC:DD:EE:FF'}
        b.interface=lambda p,iface: props if iface==bluez.PROPS else (device if iface==bluez.DEVICE else chars[p])
        b.objects=lambda:objects
        return b,dict(path=path,address='AA:BB:CC:DD:EE:FF',gps=True),objects,chars,ml,old

    def test_exact_gpsmap_characteristics_all_modes(self):
        from bluez import uuid
        for mode,rx,tx,control,control_mode in (
            ('auto','2810','2820','2810','request'),
            ('ml-rx','2810','2820','2810','request'),
            ('ml-tx','2810','2820','2820','command'),
            ('legacy','cd28','4c80',None,None)
        ):
            with self.subTest(mode=mode):
                b,d,objects,chars,ml,old=self.fixture()
                service=old if mode=='legacy' else ml
                receiver=chars[service+'/char'+rx]
                writer=chars[service+'/char'+tx]
                trace=[]
                with b.connect(d,lambda:None,mode=mode,trace=lambda **kw:trace.append(kw)) as t:
                    receiver.StartNotify.assert_called_once()
                    self.assertEqual(t.tx_mode,'command')
                    if control:
                        # Registration uses the appropriate channel, and is
                        # not successful until the peer replies.
                        key=struct.pack('<QH',44,1)
                        t.packet=lambda _: b'\0\1'+key+b'\0\x12\0'
                        t.register(44)
                        reg=chars[service+'/char'+control]
                        reg.WriteValue.assert_called_once_with(b'\0\0'+key+b'\0',{'type':control_mode},timeout=10)
                        reg.WriteValue.reset_mock()
                    else:
                        t.register(44)
                        self.assertFalse(writer.WriteValue.called)
                    t.send(b'abc')
                    writer.WriteValue.assert_called_once_with((b'\x12' if control else b'')+b'abc',{'type':'command'},timeout=10)
                    selected=next(x for x in trace if x.get('stage')=='subscribe')
                    self.assertEqual(selected['data_write_mode'],'command')
                    self.assertEqual(selected['notify_uuid'],uuid(rx))
                    self.assertEqual(selected['write_uuid'],uuid(tx))
                    if control:self.assertEqual(selected['registration_write_mode'],control_mode)
                receiver.StopNotify.assert_called_once()
                b.bus.add_signal_receiver.return_value.remove.assert_called_once()

    def test_preserve_request_on_devices_supporting_both(self):
        b,d,objects,chars,ml,old=self.fixture()
        objects[ml+'/char2820']['org.bluez.GattCharacteristic1']['Flags']=['write','write-without-response']
        d['gps']=False
        with b.connect(d,lambda:None) as t:
            self.assertEqual(t.tx_mode,'request')
            self.assertFalse(t.control_rx)
            t.write(b'abc')
        chars[ml+'/char2820'].WriteValue.assert_called_once_with(b'abc',{'type':'request'},timeout=10)

    def test_never_select_nonwritable_or_cross_service_channel(self):
        import bluez
        b,d,objects,chars,ml,old=self.fixture()
        for i in range(3):
            objects[ml+'/char282'+str(i)][bluez.CHAR]['Flags']=['read']
        # A same-UUID but different service does not make a valid pair.
        objects[ml+'/char2820'][bluez.CHAR]['Service']=old
        objects[ml+'/char2820'][bluez.CHAR]['Flags']=['write-without-response']
        with self.assertRaisesRegex(ProtocolError,'unsupported-protocol'):
            with b.connect(d,lambda:None,mode='ml-rx'):
                self.fail('selected an invalid pair')
        self.assertFalse(any(c.WriteValue.called or c.StartNotify.called for c in chars.values()))

class LinkConnectionTests(unittest.TestCase):
    """Simulated BlueZ state and async replies, not a physical radio test."""
    class DBusError(Exception):
        def __init__(self,name,message=""):super().__init__(name);self.name=name;self.message=message
        def get_dbus_name(self):return self.name
        def get_dbus_message(self):return self.message

    def connection_fixture(self,connected_at=22,resolved_at=25,reply='org.freedesktop.DBus.Error.NoReply'):
        import bluez
        b,d,objects,chars,ml,old=GPSMAPWriteModeTests.fixture(self)
        props=b.interface(d['path'],bluez.PROPS)
        proxy=b.interface(d['path'],bluez.DEVICE)
        b.dbus.DBusException=self.DBusError
        clock=[0.]
        def state(*a,**kw):
            return dict(Paired=True,Address=d['address'],Connected=clock[0]>=connected_at,ServicesResolved=clock[0]>=resolved_at)
        props.GetAll.side_effect=state
        def connect(**kw):
            if reply:kw['error_handler'](self.DBusError(reply))
            else:kw['reply_handler']()
        proxy.Connect.side_effect=connect
        return b,d,props,proxy,clock

    def test_no_reply_then_link_resolves_without_second_connect(self):
        b,d,props,proxy,clock=self.connection_fixture()
        traces=[];ticks=[]
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            result=b.establish_link(d,lambda:ticks.append(clock[0]),lambda **kw:traces.append(kw))
        self.assertEqual(result['stage'],'link-ready')
        self.assertGreaterEqual(clock[0],25)
        self.assertGreater(len(ticks),30)
        proxy.Connect.assert_called_once()
        self.assertEqual(proxy.Connect.call_args.kwargs['timeout'],45)
        proxy.Disconnect.assert_not_called()
        self.assertTrue(any(x.get('connect_reply')=='org.freedesktop.DBus.Error.NoReply' for x in traces))
        self.assertTrue(any(x.get('link_connected') is True and x.get('services_resolved') is False for x in traces))
        self.assertTrue(traces[-1]['services_resolved'])

    def test_connect_timeout_cancels_own_attempt(self):
        b,d,props,proxy,clock=self.connection_fixture(connected_at=1000,resolved_at=1000)
        trace=[]
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaisesRegex(ProtocolError,'link-timeout'):
                b.establish_link(d,lambda:None,lambda **kw:trace.append(kw))
        self.assertGreaterEqual(clock[0],60)
        proxy.Connect.assert_called_once()
        proxy.Disconnect.assert_called_once()
        self.assertFalse(trace[-1]['link_connected'])

    def test_services_timeout_is_distinct(self):
        b,d,props,proxy,clock=self.connection_fixture(connected_at=1,resolved_at=1000,reply=None)
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaisesRegex(ProtocolError,'service-timeout'):
                b.establish_link(d,lambda:None)
        self.assertGreaterEqual(clock[0],31)
        proxy.Disconnect.assert_called_once()

    def test_authentication_error_not_ignored_or_retried(self):
        b,d,props,proxy,clock=self.connection_fixture(reply='org.bluez.Error.AuthenticationRejected')
        with self.assertRaisesRegex(self.DBusError,'AuthenticationRejected'):
            b.establish_link(d,lambda:None)
        proxy.Connect.assert_called_once()
        proxy.Disconnect.assert_called_once()

    def test_in_progress_foreign_connection_not_disconnected(self):
        b,d,props,proxy,clock=self.connection_fixture(connected_at=1,resolved_at=2,reply='org.bluez.Error.InProgress')
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with b.resolved_link(d,lambda:None):pass
        proxy.Connect.assert_called_once()
        proxy.Disconnect.assert_not_called()

    def test_external_scan_released_before_gatt_without_second_scan(self):
        from unittest.mock import Mock
        b,d,props,proxy,clock=self.connection_fixture(connected_at=1,resolved_at=2,reply=None)
        release=Mock();b.scan_assist=Mock()
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with b.resolved_link(d,lambda:None,scan_release=release):
                release.assert_called_once();b.scan_assist.assert_not_called()
        proxy.Connect.assert_called_once();proxy.Disconnect.assert_called_once()

    def test_bond_property_timeout_never_calls_connect(self):
        b,d,props,proxy,clock=self.connection_fixture()
        props.GetAll.side_effect=self.DBusError('org.freedesktop.DBus.Error.NoReply')
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaisesRegex(ProtocolError,'link-properties-timeout'):
                b.establish_link(d,lambda:None)
        proxy.Connect.assert_not_called()
        proxy.Disconnect.assert_not_called()

    def test_bond_mismatch_refused_without_connection(self):
        b,d,props,proxy,clock=self.connection_fixture()
        props.GetAll.side_effect=None
        props.GetAll.return_value=dict(Paired=True,Address='AA:AA:AA:AA:AA:AA',Connected=False,ServicesResolved=False)
        with self.assertRaisesRegex(ProtocolError,'not-paired'):
            b.establish_link(d,lambda:None)
        proxy.Connect.assert_not_called()

class ScanAssistedConnectionTests(unittest.TestCase):
    def fixture(self,seen_at=1,connected_at=3,resolved_at=4,reply=None):
        import bluez
        from unittest.mock import Mock
        b,d,props,proxy,clock=LinkConnectionTests.connection_fixture(self,connected_at,resolved_at,reply)
        state=props.GetAll.side_effect
        props.GetAll.side_effect=lambda *a,**kw:dict(state(*a,**kw),Adapter='/org/bluez/hci0')
        bus=Mock();adapter=Mock();trace=[];events=[]
        b.dbus.SystemBus.return_value=bus
        b.dbus.Interface.return_value=adapter
        callback=[None];seen=[False]
        def subscribe(fn,**kw):
            callback[0]=fn
            self.assertEqual(kw['path'],d['path'])
            self.assertEqual(kw['arg0'],bluez.DEVICE)
            return Mock()
        bus.add_signal_receiver.side_effect=subscribe
        def pump():
            if callback[0] and not seen[0] and clock[0]>=seen_at:
                callback[0](bluez.DEVICE,{'RSSI':-58},[]);seen[0]=True
        b.pump.side_effect=pump
        adapter.StartDiscovery.side_effect=lambda **kw:events.append('start-scan')
        adapter.StopDiscovery.side_effect=lambda **kw:events.append('stop-scan')
        connect=proxy.Connect.side_effect
        def call_connect(**kw):
            events.append('connect');connect(**kw)
        proxy.Connect.side_effect=call_connect
        return b,d,props,proxy,clock,bus,adapter,trace,events

    def test_scan_active_until_services_resolved(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture()
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            self.assertEqual(b.establish_link(d,lambda:None,lambda **kw:t.append(kw))['stage'],'link-ready')
        b.dbus.SystemBus.assert_called_once_with(private=True)
        a.SetDiscoveryFilter.assert_called_once_with({'Transport':'le'},timeout=5)
        self.assertEqual(events,['start-scan','connect','stop-scan'])
        self.assertTrue(any(x.get('scan_target_seen') is True and x.get('scan_rssi')==-58 for x in t))
        bus.close.assert_called_once()
        proxy.Disconnect.assert_not_called()

    def test_no_report_still_attempts_connection_once(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture(seen_at=1000,connected_at=9,resolved_at=10)
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            b.establish_link(d,lambda:None,lambda **kw:t.append(kw))
        self.assertEqual(events,['start-scan','connect','stop-scan'])
        self.assertFalse(any(x.get('scan_target_seen') for x in t))
        self.assertGreaterEqual(clock[0],10)

    def test_failed_connection_releases_scan_and_reports_reason(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture()
        proxy.Connect.side_effect=lambda **kw:kw['error_handler'](self.DBusError('org.bluez.Error.Failed','le-connection-abort-by-local'))
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaises(self.DBusError):b.establish_link(d,lambda:None,lambda **kw:t.append(kw))
        self.assertTrue(any(x.get('connect_reason')=='le-connection-abort-by-local' for x in t))
        a.StopDiscovery.assert_called_once();bus.close.assert_called_once();proxy.Disconnect.assert_called_once()

    def test_scan_start_error_falls_back_to_one_connect(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture()
        a.StartDiscovery.side_effect=self.DBusError('org.bluez.Error.NotSupported')
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            b.establish_link(d,lambda:None,lambda **kw:t.append(kw))
        self.assertTrue(any(x.get('scan_error')=='org.bluez.Error.NotSupported' for x in t))
        proxy.Connect.assert_called_once();a.StopDiscovery.assert_not_called();bus.close.assert_called_once()

    def test_already_connected_and_other_garmin_do_not_scan(self):
        for connected_at,gps in [(0,True),(1,False)]:
            b,d,props,proxy,clock,bus,a,t,events=self.fixture(connected_at=connected_at,resolved_at=connected_at)
            d['gps']=gps
            with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
                b.establish_link(d,lambda:None,lambda **kw:t.append(kw))
            b.dbus.SystemBus.assert_not_called();a.StartDiscovery.assert_not_called()
            self.assertEqual(proxy.Connect.call_count,int(not gps))

    def test_bond_changes_while_scanning_no_connection(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture()
        state=props.GetAll.side_effect
        props.GetAll.side_effect=lambda *args,**kw:dict(state(*args,**kw),Paired=clock[0]<1)
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaisesRegex(ProtocolError,'not-paired'):b.establish_link(d,lambda:None)
        proxy.Connect.assert_not_called();a.StopDiscovery.assert_called_once();bus.close.assert_called_once()

    def test_external_connection_during_scan_is_reused(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture(seen_at=3,connected_at=1,resolved_at=2)
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with b.resolved_link(d,lambda:None):pass
        self.assertEqual(events,['start-scan','stop-scan'])
        proxy.Connect.assert_not_called();proxy.Disconnect.assert_not_called();bus.close.assert_called_once()

    def test_stop_discovery_error_still_closes_private_bus(self):
        b,d,props,proxy,clock,bus,a,t,events=self.fixture()
        a.StopDiscovery.side_effect=self.DBusError('org.freedesktop.DBus.Error.NoReply')
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            b.establish_link(d,lambda:None,lambda **kw:t.append(kw))
        bus.close.assert_called_once()
        self.assertTrue(any(x.get('scan_stop_error')=='org.freedesktop.DBus.Error.NoReply' for x in t))
        proxy.Disconnect.assert_not_called()

    def test_reason_allowlist_does_not_expose_raw_details(self):
        from bluez import connect_error_reason
        self.assertEqual(connect_error_reason(self.DBusError('org.bluez.Error.Failed','PIN or Key Missing AA:BB:CC:DD:EE:FF')),'pin-or-key-missing')
        self.assertEqual(connect_error_reason(self.DBusError('org.bluez.Error.Failed','private device AA:BB:CC:DD:EE:FF')),'unclassified')

    DBusError=LinkConnectionTests.DBusError

if __name__=='__main__':
    unittest.main(verbosity=2)
