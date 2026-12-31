# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent wire checks for 0.49.5 weather/location and privacy."""
import gzip
import json
import struct
import unittest
from collections import deque
from test_v049 import Transfer,fixture
import weather as w
import gfdi as g
import diagnostics
from weather_codec import encode
from companion_runtime import CompanionRuntime
from companion import CompanionSession,MUSIC_CONFIGURATION,MUSIC_COMMAND
from test_ble import Peer
from test_v046 import Media

# Decode section layout independently, including breadth-first nested containers.
def decode(buf):
    p=0;strings={}
    if buf[:4]==bytes.fromhex('abcdabcd'):
        length=struct.unpack_from('>I',buf,4)[0];p=8
        while p<8+length:
            offset=p-8;n=struct.unpack_from('>H',buf,p)[0];p+=2
            assert buf[p+n-1]==0
            strings[offset]=buf[p:p+n-1].decode();p+=n
    assert buf[p:p+4]==bytes.fromhex('da7ada7a')
    n=struct.unpack_from('>I',buf,p+4)[0];p+=8;assert len(buf)==p+n
    pending=deque()
    def read():
        nonlocal p
        marker=buf[p];p+=1
        if marker==0:return None
        if marker==9:value=bool(buf[p]);p+=1;return value
        fmt={1:'>i',2:'>f',3:'>I',5:'>I',11:'>I',14:'>q',15:'>d'}[marker]
        v=struct.unpack_from(fmt,buf,p)[0];p+=struct.calcsize(fmt)
        if marker==3:return strings[v]
        if marker in (5,11):
            value=[] if marker==5 else {};pending.append((value,v));return value
        return v
    value=read()
    while pending:
        container,n=pending.popleft()
        for _ in range(n):
            if isinstance(container,list):container.append(read())
            else:
                key=read();container[key]=read()
    assert p==len(buf)
    return value

class NewProtocols(Transfer):
    # Inherit the regression fixture and its existing wire tests.
    def ciq(self,path='current',typ=0,limit=8192,extra=b'',method=1,ident=14):
        url=f'https://api.gcs.garmin.com/weather/v2/{path}?tempUnit=CELSIUS'.encode()
        request=g.pb_bytes(1,url)+g.pb_uint(2,method)+g.pb_uint(5,limit)+g.pb_uint(8,typ)+extra
        self.send_rpc(g.pb_bytes(2,g.pb_bytes(1,request)),ident=ident)
    def ciq_reply(self,ident=14):return g.pb_one(g.pb_one(self.get_http_response(ident),2,2),2,2)
    def location_reply(self,ident=14):return g.pb_one(g.pb_one(self.get_http_response(ident),13,2),4,2)
    def test_binary_json_reference_vectors(self):
        self.assertEqual(encode(1),bytes.fromhex('da7ada7a000000050100000001'))
        self.assertEqual(encode('x'),bytes.fromhex('abcdabcd0000000400027800da7ada7a000000050300000000'))
        self.assertEqual(decode(encode({'x':[1,1.25,True,None,{'ä':'x'}]})),{'x':[1,1.25,True,None,{'ä':'x'}]})
    def test_exact_extended_zero_activation_proactive(self):
        self.cap();self.transfer.tick();self.ack(w.DEVICE_SETTINGS)
        self.assertEqual(self.transfer.activation_state,'acknowledged')
        self.transfer.tick();self.assertEqual(self.weather_frames()[-1][0],w.DEFINITION)
        self.ack(w.DEFINITION)
        while self.transfer.pending:self.transfer.tick();self.ack(w.DATA)
        st=diagnostics.companion_report(self.session.status())
        self.assertEqual(st['weather_activation_zero_extension_accepted'],1)
        self.assertEqual(st['weather_automatic_transfers'],1)
        self.assertEqual(st['weather_transfers_completed'],1)
    def test_ciq_current_binary_body_headers_and_no_secret(self):
        self.ciq(extra=g.pb_uint(6,1)+g.pb_bytes(3,b'private header')+g.pb_uint(7,1))
        self.transfer.tick(defer=True)
        self.assertFalse(any(k==g.GDI_RESPONSE for k,_,_ in self.peer.sent))
        response=self.ciq_reply()
        self.assertEqual(g.pb_one(response,1,0),100)
        self.assertEqual(g.pb_one(response,2,0),200)
        self.assertEqual(g.pb_one(response,5,0),0)
        value=decode(g.pb_one(response,3,2))
        self.assertEqual(value['temperature'],{'value':-2,'units':'CELSIUS'})
        self.assertEqual(decode(g.pb_one(response,4,2)),{'Content-Type':'application/json'})
        self.assertEqual(self.transfer.auth.status()['weather_http_ciq_success_acks'],1)
        self.assertNotIn('private',json.dumps(diagnostics.companion_report(self.session.status())))
    def test_ciq_forecast_and_queue_responses(self):
        self.ciq('forecast/hour',ident=14);self.ciq('forecast/day',ident=15)
        self.assertEqual(len(decode(g.pb_one(self.ciq_reply(14),3,2))),12)
        self.assertEqual(len(decode(g.pb_one(self.ciq_reply(15),3,2))),5)
        self.assertEqual(self.transfer.auth.counts['weather_http_queued'],1)
        self.assertEqual(self.transfer.auth.counts['weather_http_ciq_success_acks'],2)
    def test_ciq_plain_text_and_limits(self):
        self.ciq(typ=2);r=self.ciq_reply()
        self.assertEqual(json.loads(decode(g.pb_one(r,3,2)))['temperature']['value'],-2)
        self.ciq(limit=20,ident=15);self.assertEqual(g.pb_one(self.ciq_reply(15),1,0),402)
        self.ciq(typ=3,ident=16);self.assertEqual(g.pb_one(self.ciq_reply(16),1,0),400)
    def test_raw_gzip(self):
        hdr=g.pb_bytes(1,b'Accept-Encoding')+g.pb_bytes(2,b'gzip')
        self.raw_rpc('https://api.gcs.garmin.com/weather/v2/current',extra=g.pb_bytes(5,hdr))
        r=g.pb_one(g.pb_one(self.get_http_response(),2,2),6,2)
        self.assertEqual(json.loads(gzip.decompress(g.pb_one(r,3,2)))['temperature']['value'],-2)
        self.assertEqual(self.transfer.auth.status()['weather_http_raw_success_acks'],1)
    def test_location_uses_phone_entry_not_grid_and_no_fake_fix(self):
        now=self.value[0];f=fixture(now);f['location']['coord']={'lat':48.05,'lon':8.9}
        self.monitor.value=w.parse_cache(f,now*1000,now)
        self.send_rpc(g.pb_bytes(13,g.pb_bytes(3,b'')))
        response=self.location_reply();self.assertEqual(g.pb_one(response,1,0),1)
        data=g.pb_one(response,2,2);self.assertEqual(set(n for n,_,_ in g.protobuf_fields(data)),{1,6})
        self.assertEqual(g.pb_one(data,6,0),1)
        point=g.pb_one(data,1,2)
        def degrees(n):return ((n>>1)^-(n&1))*180/2**31
        self.assertAlmostEqual(degrees(g.pb_one(point,1,0)),48.05,places=6)
        self.assertAlmostEqual(degrees(g.pb_one(point,2,0)),8.9,places=6)
        self.assertEqual(self.transfer.auth.status()['weather_location_responses_acked'],1)
        self.assertNotIn('48.05',json.dumps(diagnostics.companion_report(self.session.status())))
    def test_location_emergency_no_source_and_revoke(self):
        self.send_rpc(g.pb_bytes(13,g.pb_bytes(3,g.pb_uint(1,1))))
        self.assertEqual(g.pb_one(self.location_reply(),1,0),3)
        self.monitor.value=None
        self.send_rpc(g.pb_bytes(13,g.pb_bytes(3,b'')),ident=15)
        self.assertEqual(g.pb_one(self.location_reply(15),1,0),2)
        self.assertNotIn('weather_location_responses_acked',self.transfer.auth.status())
        self.monitor.value=self.value
        self.send_rpc(g.pb_bytes(13,g.pb_bytes(3,b'')),ident=16)
        self.opt=False;self.transfer.tick()
        self.assertIsNone(self.transfer.auth.outgoing)
        self.assertEqual(len([k for k,_,_ in self.peer.sent if k==g.GDI_RESPONSE]),2)
    def test_no_live_tracking_subscription_or_auth(self):
        self.send_rpc(g.pb_bytes(13,g.pb_bytes(5,g.pb_uint(1,1))))
        r=g.pb_one(g.pb_one(self.get_http_response(),13,2),6,2)
        self.assertEqual(g.pb_one(r,1,0),2)
        self.send_rpc(g.pb_bytes(13,g.pb_bytes(8,g.pb_bytes(13,g.pb_bytes(2,b'private key'))+g.pb_bytes(22,b''))),ident=15)
        r=g.pb_one(g.pb_one(self.get_http_response(15),13,2),9,2)
        self.assertEqual(list(g.protobuf_fields(r)),[(13,2,b'')])
        self.send_rpc(g.pb_bytes(2,g.pb_bytes(7,g.pb_bytes(1,b'private oauth URL'))),ident=16)
        st=diagnostics.companion_report(self.session.status())
        self.assertEqual(st['weather_http_rpc_oauth'],1)
        self.assertEqual(st['weather_http_encryption_key_present'],1)
        self.assertEqual(st['weather_credential_capability_queries'],1)
        self.assertEqual(st['weather_auth_state'],'http-auth-requested')
        self.assertNotIn('private',json.dumps(st))
    def test_unknown_http_diagnostics_and_refusal(self):
        self.raw_rpc('https://api.gcs.garmin.com/weather/v99/unknown?private=secret')
        self.raw_rpc('https://other.invalid/private')
        self.ciq(method=3)
        st=diagnostics.companion_report(self.session.status())
        for key in ('weather_http_unknown_weather_path','weather_http_other_host','weather_http_method_or_body_refused','weather_http_rpc_ciq'):
            self.assertEqual(st[key],1)
        self.assertEqual(st['weather_gdi_unsupported'],3)
        self.assertNotIn('secret',json.dumps(st))
    def test_connection_duration_and_disconnect_classes(self):
        clock=[100.0];reports=[]
        runtime=CompanionRuntime(reports.append,lambda:{},lambda:42,clock=lambda:clock[0])
        runtime.connected_at=clock[0];clock[0]=145.5;runtime.publish('connected')
        self.assertEqual(reports[-1]['connected_seconds'],45)
        runtime.close('paused');self.assertEqual(reports[-1]['intentional_disconnects'],1)
        runtime.connected_at=clock[0];clock[0]+=90;runtime.close('disconnected')
        st=diagnostics.companion_report(reports[-1])
        self.assertEqual(st['link_failures'],1)
        self.assertEqual(st['last_session_seconds'],90)
        self.assertEqual(st['longest_session_seconds'],90)
        self.assertNotIn('connected_seconds',st)
    def test_no_new_capabilities_without_optin(self):
        p=Peer();s=CompanionSession(p,42,Media(),weather_monitor=self.monitor,weather_enabled=lambda:False)
        s.initialize(query_types=False)
        self.assertIn((5050,MUSIC_CONFIGURATION,None),p.sent)
        body=g.pb_bytes(13,g.pb_bytes(3,b''))
        s.unsolicited(g.GDI_REQUEST,struct.pack('<HIII',1,0,len(body),len(body))+body,None)
        s.weather.tick();self.assertFalse(any(k==g.GDI_RESPONSE for k,_,_ in p.sent))
        s.unsolicited(MUSIC_COMMAND,b'\x01',None);self.assertEqual(s.media.actions,[1])

if __name__=='__main__':
    # Run only newly defined checks here; inherited tests run in test_v049.py.
    suite=unittest.TestSuite(NewProtocols(name) for name in sorted(NewProtocols.__dict__) if name.startswith('test_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
