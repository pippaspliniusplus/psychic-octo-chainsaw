# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic coverage for 0.42.0 activity test, privacy and community fields."""
import json,shutil,struct,unittest
from test_ble import Peer,ActivePeer,SequenceBlueZ,data_requests
from test_history import activity,fitfile,message,u32,T,catalog
import gfdi as g
import ble,mobile,oecommon,fitarchive,diagnostics
from xmldevice import capability_summary

XML=b'<Device xmlns="http://www.garmin.com/xmlschemas/GarminDevice/v2"><Id>private-serial</Id><MassStorageMode><DataType><Name>FitnessHistory</Name><File><Location><Path>GARMIN/Activity/private-user</Path></Location></File></DataType><DataType><Name>FIT_TYPE_20</Name></DataType><DataType><Name>secret-profile</Name></DataType></MassStorageMode></Device>'
SIGNAL=b'\x00\x08'+struct.pack('<Q',(1<<5)|(1<<21)|(1<<36))
class ActivityPeer(ActivePeer):
    def __init__(self,has_activity=False,passive=False):
        super().__init__()
        self.files={0:catalog({1:(4,activity(4,60)),2:(20,activity(20))} if has_activity else {1:(4,activity(4,60))}),1:activity(4,60),2:activity(20),0xfffd:XML}
        if passive:self.push(g.SYNCHRONIZATION,SIGNAL)
    def send(self,data):
        super().send(data)
        if self.sent[-1][0]==g.SYSTEM_EVENT:self.push(g.SYNCHRONIZATION,SIGNAL)

class V042(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def test_signal(self):
        s=g.sync_signal_info(SIGNAL)
        self.assertEqual(s['sync_signal_bits'],[5,21,36])
        self.assertTrue(s['sync_activity_requested'])
        self.assertTrue(s['sync_summary_requested'])
        self.assertFalse(g.sync_signal_info(SIGNAL[:-1])['sync_signal_decoded'])
        self.assertFalse(g.sync_signal_info(b'')['sync_signal_decoded'])
    def test_descriptor_safety(self):
        pairs=[(128,38,b'FIT_TYPE_38'),(128,41,b'FIT_TYPE_41'),(255,245,b'ErrorShutdownReports'),
               (255,247,b'ULFLogs'),(255,248,b'KPI'),(128,44,b'private-serial'),(255,244,b'KPI')]
        data=bytes((len(pairs),))+b''.join(bytes((a,b,len(c)))+c for a,b,c in pairs)
        d=g.file_type_descriptors(data)
        out=diagnostics.report_sync(dict(d,catalog_read=True,catalog_attempts=[dict(types=[dict(type=128,subtype=38,count=2)])]))
        self.assertEqual([x.get('category') for x in out['file_type_entries'][:5]],['scorecard','change-log','shutdown-report','ulf-log','kpi-log'])
        self.assertNotIn('private-serial',json.dumps(out))
        self.assertNotIn('label',out['file_type_entries'][-1])
        self.assertEqual(next(x for x in out['remaining_type_evidence'] if x['subtype']==38)['max_catalog_entries'],2)
    def test_xml_privacy(self):
        d=capability_summary(XML)
        self.assertTrue(d['activity_declared'] and d['summary_declared'])
        self.assertEqual(d['folders'],['Activity'])
        self.assertNotIn('private',json.dumps(d))
        self.assertNotIn('secret',json.dumps(d))
        with self.assertRaises(ValueError):capability_summary(b'<!DOCTYPE Device [<!ENTITY x "secret">]><Device>&x;</Device>')
        with self.assertRaises(ValueError):capability_summary(b'<Bad/>')
    def test_activity_transfer(self):
        a,b=ActivityPeer(),ActivityPeer(True,True)
        z=SequenceBlueZ(a,b)
        with oecommon.database() as db:oecommon.put(db,'ble_last',dict(added=99))
        r=ble.run_sync(z,'watch',dict(name='Instinct 2S Solar'),True,manual=True,activity_test=True)
        self.assertIsNone(r['error'],r)
        self.assertEqual(r['unique_activities_added'],1)
        self.assertEqual(r['older_activities'],1)
        self.assertEqual(z.connected,2)
        self.assertIn(0xfffd,data_requests(a))
        self.assertNotIn(0xfffd,data_requests(b))
        self.assertNotIn(g.SYSTEM_EVENT,[x[0] for x in b.sent])
        self.assertNotIn(5008,[x[0] for x in a.sent+b.sent])
        with oecommon.database() as db:d=diagnostics.snapshot(db)
        self.assertEqual(d['bluetooth']['added'],99)
        self.assertTrue(d['bluetooth_activity_test']['device_xml']['activity_declared'])
        self.assertTrue(any(x.get('sync_activity_requested') for x in d['bluetooth_activity_test']['sync_signals']))
        self.assertNotIn('private',json.dumps(d))
    def test_auxiliary_types(self):
        for typ in (38,41):
            raw=fitfile(typ,message(300,[(0,2,b'\x01')]))
            self.assertEqual(oecommon.validate(raw),'auxiliary')
            self.assertEqual(g.watch_catalog(catalog({1:(typ,raw)}))[0],[])
            self.assertEqual(len(g.watch_catalog(catalog({1:(typ,raw)}),True)[0]),1)
    def test_firstbeat_fields(self):
        raw=fitfile(44,message(79,[(9,132,struct.pack('<H',300)),(31,2,b'\x5a'),(38,132,struct.pack('<H',480)),(29,134,u32(150000))]),
                    message(140,[(17,1,b'\xfd'),(5,133,struct.pack('<i',65536*3)),(6,133,struct.pack('<i',-1)),(32,133,struct.pack('<i',-65536*3)),(35,134,u32(60000)),(36,134,u32(200000)),(49,2,b'\xff')]),
                    message(384,[(22,131,struct.pack('<h',-10)),(25,1,b'\x7f')]))
        rows=fitarchive.detail(raw)['community_metrics']
        vals=[{v['field']:v['value'] for v in x['values']} for x in rows]
        self.assertEqual(vals[0],{9:300,31:90,38:480,29:1500})
        self.assertEqual(vals[1],{17:-3,5:3,32:-3,35:60,36:2000})
        self.assertEqual(vals[2],{22:-10})
if __name__=='__main__':unittest.main()
