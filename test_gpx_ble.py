# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulate GPX file transfer and FIT GPS track conversion; no physical peers."""
import os
import struct
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch,Mock
import xml.etree.ElementTree as ET

home=tempfile.TemporaryDirectory()
os.environ['HOME']=home.name
sys.path[:0]=['app','helper']
import gpx
import gpx_ble as bt
import gpx_usb
import bluez
import fit
import mobile
from gfdi import directory,catalog_summary,ProtocolError,DOWNLOAD,RESPONSE
from oecommon import database,get,put
from test_ble import Peer,FakeBlueZ
# test_ble sets HOME after oecommon import, so use explicit temp roots for queue.
from test_sports import message,record,make_fit

RAW=b'<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test"><wpt lat="49" lon="8"/></gpx>'

def track_fit():
    def point(t,lat=None,lon=None):
        fields=[(253,0x86,struct.pack('<I',t))]
        for n,val in ((0,lat),(1,lon)):
            if val is not None:fields.append((n,0x85,struct.pack('<i',round(val*2**31/180))))
        fields.append((2,0x84,struct.pack('<H',3000)))
        return message(20,fields)
    return make_fit(record(17),point(1100000000,49,8),point(1100000001,49.01,8.01),
                    point(1100000002),point(1100000003,49.02,8.02),point(1100000400,49.03,8.03))

class FTP:
    def __init__(self):
        self.dir=()
        self.requests=[]
        self.entries={():[('GARMIN','folder',0),('private','folder',0)],
          ('GARMIN',):[('GPX','folder',0),('Settings','folder',0)],
          ('GARMIN','GPX'):[('route.GPX','file',len(RAW)),('Other','folder',0),('bad.gpx','file',5),('picture.jpg','file',10)],
          ('GARMIN','GPX','Other'):[('track.gpx','file',len(RAW))]}
    def list(self):return self.entries[self.dir]
    def cd(self,name):self.dir=self.dir[:-1] if name=='..' else self.dir+(name,)
    def get(self,name,size,target):
        self.requests.append((self.dir,name))
        return b'wrong' if name=='bad.gpx' else RAW

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.downloads=self.root/'Downloads'
    def test_fit_tracks_real_synthetic_records(self):
        raw,n=bt.fit_to_gpx(track_fit())
        self.assertEqual(n,4)
        root=ET.fromstring(raw);ns={'g':'http://www.topografix.com/GPX/1/1'}
        self.assertEqual(len(root.findall('.//g:trkseg',ns)),3)
        p=root.find('.//g:trkpt',ns)
        self.assertAlmostEqual(float(p.get('lat')),49)
        self.assertAlmostEqual(float(p.get('lon')),8)
        self.assertTrue(p.find('g:time',ns).text.endswith('Z'))
        self.assertEqual(gpx.inspect(raw)['tracks'],1)
        with self.assertRaisesRegex(ValueError,'no-gps'):bt.fit_to_gpx(Path('sample.fit').read_bytes())
    def test_pull_original_data_and_dedup(self):
        f=FTP();r=bt.pull_raw(f,self.downloads,lambda **kw:None)
        self.assertEqual((r['added'],r['failed']),(2,1))
        self.assertTrue(all('GPX' in path for path,_ in f.requests))
        self.assertNotIn('picture.jpg',[name for _,name in f.requests])
        _,dest=gpx_usb.folders(self.downloads)
        self.assertEqual((dest/'route.gpx').read_bytes(),RAW)
        r=bt.pull_raw(FTP(),self.downloads,lambda **kw:None)
        self.assertEqual(r['skipped'],2)
    def test_bluetooth_tracks_only_and_duplicate(self):
        raw=track_fit()
        def peer():
            p=Peer()
            p.files={0:struct.pack('<HBBHBBII',1,128,4,43,0,128,len(raw),111)
                     +struct.pack('<HBBHBBII',2,128,14,1,0,128,12,120),1:raw}
            return p
        p=peer()
        r=bt.pull_tracks(FakeBlueZ(p),{},12,self.downloads,lambda:None,lambda **kw:None)
        self.assertEqual((r['added'],r['points'],r['total']),(1,4,1))
        indices=[struct.unpack_from('<H',body)[0] for kind,body,_ in p.sent if kind==DOWNLOAD]
        self.assertEqual(indices,[0,1])
        self.assertEqual(bt.pull_tracks(FakeBlueZ(peer()),{},12,self.downloads,lambda:None,lambda **kw:None)['skipped'],1)
    def test_corrupt_chunk_never_published(self):
        p=Peer(fail=True);raw=track_fit()
        p.files={0:struct.pack('<HBBHBBII',1,128,4,43,0,128,len(raw),111),1:raw}
        with self.assertRaisesRegex(ProtocolError,'bad-transfer'):
            bt.pull_tracks(FakeBlueZ(p),{},12,self.downloads,lambda:None,lambda **kw:None)
        self.assertEqual(list(gpx_usb.folders(self.downloads)[1].iterdir()),[])
    def test_no_ftp_no_session(self):
        b=Mock()
        b.interface.return_value.Get.side_effect=lambda iface,prop,**kw: {'Paired':True,'Address':'AA:BB:CC:DD:EE:FF','UUIDs':[]}[prop]
        d=dict(path='/paired',address='AA:BB:CC:DD:EE:FF')
        with self.assertRaisesRegex(ProtocolError,'no-ftp'):
            with bt.Obex(b,d,lambda:None).connect():pass
        b.dbus.SessionBus.assert_not_called()
    def test_obex_transfer_status_and_cleanup(self):
        class DbusError(Exception):pass
        b=Mock()
        b.dbus.DBusException=DbusError
        b.interface.return_value.Get.side_effect=lambda iface,prop,**kw: {'Paired':True,'Address':'AA:BB:CC:DD:EE:FF'}[prop]
        d=dict(path='/paired',address='AA:BB:CC:DD:EE:FF')
        client=bt.Obex(b,d,lambda:None)
        client.session='/org/bluez/obex/client/session0'
        client.bus=Mock();client.ftp=Mock()
        target=self.root/'tmp'
        props=Mock();cancel=Mock()
        client.interface=Mock(side_effect=lambda path,iface: props if iface==bt.PROPS else cancel)
        def getfile(dest,name,**kw):
            Path(dest).write_bytes(RAW)
            return client.session+'/transfer0',{'Status':'queued'}
        client.ftp.GetFile.side_effect=getfile
        props.GetAll.side_effect=[{'Status':'queued'}, {'Status':'complete','Transferred':len(RAW)}]
        with patch.object(bt.time,'sleep'):
            self.assertEqual(client.get('test.gpx',len(RAW),target),RAW)
        client.bus.add_signal_receiver.return_value.remove.assert_called_once()
        cancel.Cancel.assert_not_called()
        props.GetAll.side_effect=[{'Status':'active','Transferred':len(RAW)+1}]
        with self.assertRaisesRegex(ProtocolError,'bad-size'):
            client.get('test.gpx',len(RAW),target)
        cancel.Cancel.assert_called_once()
    def test_profile_discovery_only_paired_gpsmap(self):
        b=object.__new__(bluez.BlueZ)
        b.objects=lambda:{'/hci0':{bluez.ADAPTER:{'Powered':True,'Address':'00:01:02:03:04:05'}},
                          '/hci0/dev1':{bluez.DEVICE:{'Paired':True,'Adapter':'/hci0','Name':'GPSMAP 66i','Address':'AA:BB:CC:DD:EE:FF','UUIDs':[bluez.FTP,bluez.ML]}},
                          '/hci0/dev2':{bluez.DEVICE:{'Paired':False,'Adapter':'/hci0','Name':'GPSMAP 66i','Address':'XX'}}}
        options=b.candidates()
        self.assertEqual(len(options),1)
        self.assertTrue(options[0]['gps'] and options[0]['ftp'] and options[0]['gfdi'])
    def test_gpx_request_explicit_and_no_replay(self):
        with database(self.root) as db:
            put(db,'ble_live',dict(code='ready',heartbeat=time.time(),devices=[dict(id='gps',gps=True),dict(id='watch',gps=False)]))
        self.assertFalse(gpx.ble_request(self.root,'files','watch')['ok'])
        self.assertTrue(gpx.ble_request(self.root,'tracks','gps')['ok'])
        self.assertFalse(gpx.ble_request(self.root,'files','gps')['ok'])
        with database(self.root) as db:
            job=gpx.ble_claim(db,{'gps':dict(gps=True)})
            self.assertEqual(job['mode'],'tracks')
            gpx.ble_reset(db)
            self.assertEqual(get(db,'gpx_ble_last')['error'],'interrupted')
            self.assertIsNone(gpx.ble_claim(db,{'gps':dict(gps=True)}))
    def test_remote_filename_and_caps(self):
        for name in ('..','a/b.gpx','a\\b.gpx','\x00bad'):
            self.assertFalse(bt.filename(name))
        self.assertTrue(bt.filename('track 1.GPX'))
        self.assertEqual(directory(struct.pack('<HBBHBBII',1,128,14,0,0,128,12,1),subtypes=(4,)),[])

    def test_handshake_modes_no_download_or_reconstruction(self):
        for mode in ('handshake-ml-rx','handshake-ml-tx','handshake-legacy'):
            p=Peer()
            p.push(RESPONSE,struct.pack('<HB',5031,0)+b'\x02\x80\x04\x03FIT\x11\x01\x03GPX')
            trace=[]
            r=bt.run(FakeBlueZ(p),{},mode,12,self.downloads,lambda **kw:trace.append(kw),lambda:None)
            self.assertEqual(r['stage'],'handshake-complete')
            self.assertEqual(r['gpx_types'],['17/1'])
            self.assertTrue(any(x.get('stage')=='device-info' for x in trace))
            self.assertTrue(any(x.get('stage')=='configuration' for x in trace))
            self.assertFalse(any(kind==DOWNLOAD for kind,body,seq in p.sent))
        self.assertFalse(self.downloads.exists())

    def test_authentication_not_accepted(self):
        p=Peer()
        p.push(5101,b'\0'*5)
        trace=[]
        with self.assertRaisesRegex(ProtocolError,'authentication'):
            bt.run(FakeBlueZ(p),{},'handshake-ml-rx',12,self.downloads,lambda **kw:trace.append(kw),lambda:None)
        self.assertTrue(any(x.get('authentication_message')==5101 for x in trace))
        self.assertTrue(any(kind==RESPONSE and body[:3]==struct.pack('<HB',5101,2) for kind,body,seq in p.sent))
        self.assertFalse(any(kind==DOWNLOAD for kind,body,seq in p.sent))
        self.assertFalse(self.downloads.exists())

    def test_handshake_timeout_retains_stage(self):
        p=Peer()
        trace=[]
        with self.assertRaisesRegex(ProtocolError,'timeout'):
            bt.run(FakeBlueZ(p),{},'handshake-legacy',12,self.downloads,lambda **kw:trace.append(kw),lambda:None)
        self.assertEqual(trace[-1]['stage'],'file-types-request')
        self.assertFalse(any(kind==DOWNLOAD for kind,body,seq in p.sent))

    def test_file_type_metadata_and_catalog_only(self):
        p=Peer()
        response=struct.pack('<HB',5031,0)+b'\x03\x80\x04\x08Activity\x80\x06\x06Course\x11\x01\x05<b>X>'
        p.push(RESPONSE,response)
        # Directory metadata only: protocol header + records.
        p.files[0]=bytes(16)+struct.pack('<HBBHBBII',1,128,4,43,0,128,400,111)+struct.pack('<HBBHBBII',2,128,4,44,0,132,400,113)+struct.pack('<HBBHBBII',3,128,6,1,0,128,200,112)
        trace=[]
        r=bt.run(FakeBlueZ(p),{},'catalog',12,self.downloads,lambda **kw:trace.append(kw),lambda:None)
        self.assertEqual(r['catalog_entries'],3)
        self.assertEqual(r['catalog_types'],[dict(type=128,subtype=4,count=2,readable=1),dict(type=128,subtype=6,count=1,readable=1)])
        self.assertEqual([x['label'] for x in r['file_type_entries']],['Activity','Course',''])
        self.assertEqual([struct.unpack_from('<H',body)[0] for kind,body,_ in p.sent if kind==DOWNLOAD],[0])
        self.assertFalse(self.downloads.exists())
        self.assertTrue(any(x.get('stage')=='catalog-request' for x in trace))
        with self.assertRaisesRegex(ProtocolError,'bad-directory'):
            catalog_summary(p.files[0]+p.files[0][16:32])

    def test_observe_companion_keeps_session_and_captures_late_message(self):
        p=Peer()
        p.push(RESPONSE,struct.pack('<HB',5031,0)+b'\0')
        p.push(5052,b'\x00')
        p.push(5043,b'\x00')
        clock=[0.]
        checks=[]
        p.check_link=lambda:checks.append(clock[0])
        trace=[]
        def advance(s):clock[0]+=s
        with patch('gfdi.time.monotonic',side_effect=lambda:clock[0]),patch('gfdi.time.sleep',side_effect=advance):
            r=bt.run(FakeBlueZ(p),{},'observe-companion',12,self.downloads,lambda **kw:trace.append(kw),lambda:None)
        self.assertEqual(r['observed_seconds'],60)
        self.assertGreaterEqual(clock[0],60)
        self.assertGreaterEqual(len(checks),20)
        self.assertTrue(any(x.get('unsupported_message_ids')==[5043,5052] for x in trace))
        self.assertFalse(any(kind==DOWNLOAD for kind,body,seq in p.sent))
        self.assertFalse(self.downloads.exists())

    def test_observation_stops_on_late_authentication_or_link_loss(self):
        for late_auth in (True,False):
            p=Peer()
            p.push(RESPONSE,struct.pack('<HB',5031,0)+b'\0')
            if late_auth:p.push(5101,b'\0'*5)
            else:
                def disconnected():raise ProtocolError('link-lost')
                p.check_link=disconnected
            with self.assertRaisesRegex(ProtocolError,'authentication' if late_auth else 'link-lost'):
                bt.run(FakeBlueZ(p),{},'observe-companion',12,self.downloads,lambda **kw:None,lambda:None)
            self.assertFalse(any(kind==DOWNLOAD for kind,body,seq in p.sent))

    def test_active_catalog_phone_initiated_sync(self):
        class ActivePeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==5030:
                    self.push(RESPONSE,struct.pack('<HB',5030,0))
                    self.push(5037,b'')
                    self.push(5052,struct.pack('<I',123))
                elif kind==5007:
                    self.push(RESPONSE,struct.pack('<HB',5007,0))
                elif kind==5031:
                    self.push(RESPONSE,struct.pack('<HB',5031,0)+b'\x01\x80\x04\x0aFIT_TYPE_4')
        p=ActivePeer()
        p.files[0]=bytes(16)+struct.pack('<HBBHBBII',1,128,4,43,0,128,400,111)
        trace=[]
        clock=[0.]
        with patch('gfdi.time.monotonic',side_effect=lambda:clock[0]),patch('gfdi.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            r=bt.run(FakeBlueZ(p),{},'active-catalog',12,self.downloads,lambda **kw:trace.append(kw),lambda:None)
        self.assertEqual(r['catalog_entries'],1)
        self.assertEqual(r['catalog_bytes'],32)
        self.assertEqual(r['stage'],'active-catalog-complete')
        self.assertEqual(r['observed_seconds'],30)
        self.assertTrue(any(x.get('sync_request_received') for x in trace))
        self.assertTrue(any(x.get('time_request_answered') for x in trace))
        self.assertIn((5030,b'\x08\x00',None),p.sent)
        self.assertIn((5007,b'\x00',None),p.sent)
        self.assertTrue(any(kind==RESPONSE and body[:3]==struct.pack('<HB',5037,0) for kind,body,seq in p.sent))
        info=next(body[3:] for kind,body,seq in p.sent if kind==RESPONSE and body[:3]==struct.pack('<HB',5024,0))
        self.assertEqual(struct.unpack_from('<HHIHH',info),(112,65535,0xffffffff,27,65535))
        clock_response=next(body[3:] for kind,body,seq in p.sent if kind==RESPONSE and body[:3]==struct.pack('<HB',5052,0))
        self.assertEqual(len(clock_response),20)
        self.assertEqual(int.from_bytes(clock_response[:4],'little'),123)
        self.assertEqual([struct.unpack_from('<H',body)[0] for kind,body,_ in p.sent if kind==DOWNLOAD],[0])
        self.assertFalse(any(kind in (5003,5005,5008,5026) or (kind==5030 and body.startswith(b'\0')) for kind,body,_ in p.sent))
        self.assertFalse(self.downloads.exists())

    def test_live_track_import_catalog_and_single_session(self):
        class ActivePeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==5030:self.push(RESPONSE,struct.pack('<HB',5030,0));self.push(5037,b'')
                elif kind==5007:self.push(RESPONSE,struct.pack('<HB',5007,0))
                elif kind==5031:self.push(RESPONSE,struct.pack('<HB',5031,0)+b'\x01\x80\x04\x0aFIT_TYPE_4')
        class LiveBlueZ(FakeBlueZ):
            calls=0
            @contextmanager
            def connect(self,device,tick,**kwargs):
                self.calls+=1
                kwargs['scan_release']()
                yield self.peer
        raw=track_fit();p=ActivePeer();p.files={0:bytes(16)+struct.pack('<HBBHBBII',1,128,4,43,0,128,len(raw),111),1:raw}
        blue=LiveBlueZ(p);release=Mock();trace=[]
        result=bt.run(blue,dict(gps=True),'tracks',12,self.downloads,lambda **kw:trace.append(kw),lambda:None,scan_release=release)
        self.assertEqual((result['added'],result['total'],result['points']),(1,1,4));self.assertEqual(blue.calls,1);release.assert_called_once()
        self.assertTrue(any(x.get('catalog_entries')==1 and x.get('catalog_types')==[dict(type=128,subtype=4,count=1,readable=1)] for x in trace))
        self.assertEqual([struct.unpack_from('<H',body)[0] for kind,body,_ in p.sent if kind==DOWNLOAD],[0,1])

    def test_gdi_sync_fallback_and_length_retry(self):
        from gfdi import Session
        class FallbackPeer(Peer):
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==5030:
                    self.push(RESPONSE,struct.pack('<HB',5030,5 if len(body)==2 else 0))
                elif kind==5043:
                    i,offset,total,length=struct.unpack_from('<HIII',body)
                    assert body[14:]==b'\x6a\x02\x0a\x00'
                    self.push(RESPONSE,struct.pack('<HB',5043,0))
                    response=b'\x6a\x04\x12\x02\x08\x01'
                    for o in (0,3):
                        self.push(5044,struct.pack('<HIII',i,o,len(response),3)+response[o:o+3],0x83)
                    self.push(5037)
                elif kind==5007:self.push(RESPONSE,struct.pack('<HB',5007,0))
                elif kind==5031:self.push(RESPONSE,struct.pack('<HB',5031,0)+b'\0')
        p=FallbackPeer()
        trace=[]
        session=Session(p,12,trace=lambda **kw:trace.append(kw),active_sync=True)
        session.active_initialize()
        self.assertEqual([b for k,b,_ in p.sent if k==5030],[b'\x08\x00',b'\x08'])
        self.assertEqual(session.gdi_status,1)
        self.assertTrue(session.sync_signaled)
        self.assertEqual(len([1 for k,b,_ in p.sent if k==RESPONSE and b[:3]==struct.pack('<HB',5044,0)]),2)

    def test_active_sync_authentication_still_refused(self):
        from gfdi import Session
        p=Peer()
        p.push(5101,b'\0'*5)
        with self.assertRaisesRegex(ProtocolError,'authentication'):
            Session(p,12,active_sync=True).active_initialize()
        self.assertTrue(any(k==RESPONSE and b[:3]==struct.pack('<HB',5101,2) for k,b,_ in p.sent))
        self.assertFalse(any(k==5002 for k,b,_ in p.sent))

    def test_time_reply_actual_current_timezone(self):
        import time,calendar
        from gfdi import phone_time_reply,GARMIN_EPOCH
        old=os.environ.get('TZ')
        try:
            os.environ['TZ']='Europe/Berlin';time.tzset()
            now=calendar.timegm((2026,1,1,12,0,0))
            ref=struct.pack('<I',100)
            r=phone_time_reply(ref,now)
            ident,stamp,offset,start,end=struct.unpack('<IIiII',r)
            self.assertEqual((ident,stamp,offset),(100,now-GARMIN_EPOCH,3600))
            self.assertEqual(start+GARMIN_EPOCH,calendar.timegm((2026,3,29,1,0,0)))
            self.assertEqual(end+GARMIN_EPOCH,calendar.timegm((2026,10,25,1,0,0)))
            os.environ['TZ']='America/New_York';time.tzset()
            self.assertEqual(struct.unpack('<IIiII',phone_time_reply(ref,now))[2],-18000)
        finally:
            if old is None:os.environ.pop('TZ',None)
            else:os.environ['TZ']=old
            time.tzset()

if __name__=='__main__':unittest.main(verbosity=2)
