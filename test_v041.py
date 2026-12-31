# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic regression tests; not a physical Instinct test."""
import json,shutil,struct,unittest
from contextlib import contextmanager
from test_ble import Peer
from test_history import activity,fitfile,message,u32,T,catalog
import gfdi as g
import ble,mobile,oecommon,fitarchive,diagnostics

class LegacyPeer(Peer):
    def __init__(self,mode,has_activity):
        super().__init__()
        self.mode=mode
        self.raw=activity(20) if has_activity else activity(4,60)
        subtype=20 if has_activity else 4
        self.files={0:catalog({1:(subtype,self.raw),2:(subtype,self.raw)}),1:self.raw,2:self.raw}
        self.started=False
    def send(self,data):
        super().send(data)
        kind,body,_=self.sent[-1]
        if kind==g.GDI_REQUEST:
            assert body[14:]==b'\x6a\x02\x0a\x00'
            self.started=True
            self.push(g.RESPONSE,struct.pack('<HB',g.GDI_REQUEST,0))
            self.push(g.SYNCHRONIZATION)
        if kind==g.DIRECTORY_FILTER:
            assert self.started
            self.push(g.RESPONSE,struct.pack('<HB',g.DIRECTORY_FILTER,0))
        if kind==5031:
            label=b'private-person-name'
            self.push(g.RESPONSE,struct.pack('<HB',5031,0)+b'\x02\x80\x14\x08Activity'+bytes((128,4,len(label)))+label)

class AlternateBlueZ:
    def __init__(self,success_mode='ml-rx'):
        self.peers=[];self.modes=[];self.success_mode=success_mode
    @contextmanager
    def connect(self,device,tick,mode='auto',trace=lambda **kw:None,**kwargs):
        self.modes.append(mode)
        if mode=='legacy':raise g.ProtocolError('unsupported-protocol')
        trace(transport='ml-tx' if mode=='auto' else mode)
        p=LegacyPeer(mode,mode==self.success_mode)
        self.peers.append(p)
        yield p

class V041(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def test_alternate_legacy_and_unique(self):
        z=AlternateBlueZ()
        with oecommon.database() as db:oecommon.put(db,'ble_last',dict(added=99))
        r=ble.run_sync(z,'watch',dict(name='Instinct 2S Solar'),True,manual=True,legacy_history=True)
        self.assertIsNone(r['error'],r)
        self.assertEqual(z.modes,['auto','ml-rx'])
        self.assertEqual((r['unique_files'],r['unique_activities_added'],r['unique_snapshots_added']),(2,1,1))
        self.assertEqual(r['duplicate_references'],r['verified_references']-2)
        for p in z.peers:
            kinds=[x[0] for x in p.sent]
            self.assertLess(kinds.index(g.GDI_REQUEST),kinds.index(g.DIRECTORY_FILTER))
            self.assertLess(kinds.index(g.DIRECTORY_FILTER),kinds.index(5031))
            self.assertLess(kinds.index(5031),kinds.index(g.DOWNLOAD))
            self.assertNotIn(g.SYSTEM_EVENT,kinds)
            self.assertNotIn(5008,kinds)
        with oecommon.database() as db:d=diagnostics.snapshot(db)
        self.assertEqual(d['bluetooth']['added'],99)
        self.assertEqual(d['bluetooth_legacy_history']['unique_activities_added'],1)
        self.assertEqual(d['bluetooth_legacy_history']['catalog_attempts'][0]['file_type_entries'][0]['subtype'],20)
        self.assertNotIn('private-person-name',json.dumps(d))
        self.assertEqual(d['schema'],19)
        self.assertEqual(len(mobile.scan()['rows']),1)
    def test_legacy_empty_history(self):
        z=AlternateBlueZ(success_mode='never')
        r=ble.run_sync(z,'watch',dict(name='Instinct 2S Solar'),True,legacy_history=True)
        self.assertEqual(z.modes,['auto','ml-rx','legacy'])
        self.assertEqual(r['error'],'no-activity-exposed')
        self.assertEqual(r['unique_activities_added'],0)
        self.assertEqual(r['unique_files'],1)
    def test_descriptors_truncated(self):
        r=g.file_type_descriptors(b'\x02\x80\x14\x08Activity\x80')
        self.assertFalse(r['file_types_decoded'])
        self.assertEqual(r['file_types_parsed'],1)
        self.assertFalse(r['file_type_entries'])
    def test_backup_schema_and_timestamp(self):
        for kind,n in ((72,383),(74,140)):
            raw=fitfile(kind,message(n,[(253,134,u32(T)),(7,2,b'\x01\xff\x02')]))
            result=fitarchive.detail(raw)
            self.assertEqual(result['timestamp_ranges'][0]['first'],T+631065600)
            self.assertEqual(result['raw'][0]['fit_timestamp'],T+631065600)
            field=next(x for x in result['field_stats'] if x['field']==7)
            self.assertEqual((field['valid'],field['invalid']),(2,1))
            self.assertFalse(result['metric_profiles'][0]['observed_layout'])
    def test_community_metrics_and_unknown_units(self):
        race=message(339,[(253,134,u32(T)),(0,134,u32(T+3600)),
                           (1,132,struct.pack('<H',1500)),(2,132,b'\xff\xff'),(3,132,struct.pack('<H',6000)),(4,132,struct.pack('<H',13000))])
        accl=message(281,[(253,134,u32(T)),(4,132,struct.pack('<H',1234)),(11,132,struct.pack('<H',1500))])
        r=fitarchive.detail(fitfile(44,race,accl))
        self.assertEqual(r['community_metrics'][0]['values'][0]['value'],1500)
        self.assertEqual(r['community_metrics'][0]['values'][0]['unit'],'s')
        self.assertEqual(len(r['community_metrics'][0]['values']),3)
        self.assertEqual(r['community_metrics'][1]['values'][0]['unit'],'raw')
        b=fitarchive.detail(fitfile(72,message(79,[(253,134,u32(T)),(8,132,struct.pack('<H',90))]),
              message(411,[(0,2,b'\x55'),(1,132,struct.pack('<H',60)),(8,134,u32(T)),(10,134,u32(T-28800))]),
              message(401,[(2,132,struct.pack('<28H',*([50]*27+[65535])))])))
        self.assertEqual(b['community_metrics'][0]['values'][0]['value'],90)
        self.assertEqual(b['community_metrics'][1]['sleep_start'],T-28800+631065600)
        self.assertEqual(b['community_metrics'][2]['values'][0]['value'][-1],None)
        self.assertTrue(b['community_metrics'][2]['array_dates_unknown'])
        self.assertFalse(fitarchive.detail(fitfile(44,message(339,[(1,131,b'\x20\x00')])))['community_metrics'])
    def test_long_ptd_definition_decodes_without_expanding_export(self):
        fields=[(253,134,u32(T)),(9,132,struct.pack('<H',90))]+[(f,2,b'\x01') for f in range(80,140)]
        raw=fitfile(74,message(140,fields))
        result=fitarchive.detail(raw)
        self.assertTrue(result['layouts_truncated'])
        self.assertEqual(len(result['layouts'][-1]['fields']),48)
        self.assertEqual(result['community_metrics'][0]['values'][0]['value'],90)
    def test_unique_new_precedence(self):
        u=diagnostics.UniquePayloads()
        u.add('secret','activity',False);u.add('secret','activity',True);u.add('secret','activity',False)
        self.assertEqual(u.report()['unique_activities_added'],1)
        self.assertEqual(u.report()['unique_activities_known'],0)
        self.assertEqual(u.report()['duplicate_references'],2)
        self.assertNotIn('secret',json.dumps(u.report()))
if __name__=='__main__':unittest.main()
