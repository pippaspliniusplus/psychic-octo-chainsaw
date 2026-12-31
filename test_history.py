# SPDX-License-Identifier: GPL-3.0-or-later
"""Historical FIT recovery and diagnostic regression tests, entirely synthetic."""
import sys,struct,shutil,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=['app','helper']
from test_ble import ActivePeer,Peer,SequenceBlueZ,FakeBlueZ,data_requests
from test_sports import message
import fit,fitpaths,oecommon,ble,watch,mass,mobile,gfdi,direct

T=1000000000
def u32(v):return struct.pack('<I',v)
def fitfile(kind,*msgs):
    body=message(0,[(0,0,bytes([kind])),(4,0x86,u32(T))])+b''.join(msgs)
    data=struct.pack('<BBHI4s',12,16,100,len(body),b'.FIT')+body
    return data+struct.pack('<H',fit.crc16(data))
def activity(kind=4,sport=1,distance=300000):
    return fitfile(kind,message(18,[(2,0x86,u32(T)),(5,0,bytes([sport])),
                                    (8,0x86,u32(120000)),(9,0x86,u32(distance))]))
def malformed_metrics():
    return fitfile(44,message(987,[(0,2,b'\x11')]))
def catalog(files):
    return b''.join(struct.pack('<HBBHBBII',idx,128,kind,idx,0,128,len(raw),T) for idx,(kind,raw) in files.items())

class Recovery(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def write(self,path,raw):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(raw)
        return p
    def test_summary_and_multisport_containers_require_recorded_session(self):
        for kind in (20,33):
            self.assertEqual(oecommon.validate(activity(kind)),'activity')
            self.assertEqual(oecommon.validate(activity(kind,60)),'snapshot')
            with self.assertRaisesRegex(ValueError,'unsupported'):
                oecommon.validate(fitfile(kind,message(987,[(0,2,b'\x11')])))
            with self.assertRaisesRegex(ValueError,'unsupported'):
                oecommon.validate(fitfile(kind,message(18,[(5,0,b'\x01')])))
        for kind in (2,58,72,74):
            with self.assertRaisesRegex(ValueError,'unsupported'):
                oecommon.validate(activity(kind))
    def test_mass_recovery_archive_xml_other_and_dedup(self):
        archived=self.write('Garmin/Activity/Archive/old.fit',activity(4))
        nested=self.write('Garmin/History/2023/old2.fit',activity(20,distance=10000))
        declared=self.write('Garmin/OEMRecords/custom.fit',activity(33,distance=55500))
        unknown=self.write('Garmin/SomeFolder/deep/old3.fit',activity(4,distance=45000))
        self.write('Garmin/Metrics/example-metrics-a.fit',malformed_metrics())
        self.write('Garmin/Metrics/example-metrics-b.fit',fitfile(44,message(998,[(0,2,b'\x11')])))
        self.write('Garmin/Activity/snapshot.fit',activity(4,60))
        outside=self.write('Unrelated/no.fit',activity(4,distance=60000))
        (self.root/'Garmin/link').symlink_to(outside.parent,target_is_directory=True)
        self.write('Garmin/GarminDevice.xml',b'<Device xmlns="http://www.garmin.com/xmlschemas/GarminDevice/v2"><MassStorageMode><DataType><Name>FIT</Name><File><Location><Path>Garmin/OEMRecords</Path><FileExtension>FIT</FileExtension></Location><TransferDirection>OutputFromUnit</TransferDirection></File><File><Location><Path>../Unrelated</Path><FileExtension>FIT</FileExtension></Location><TransferDirection>OutputFromUnit</TransferDirection></File></DataType></MassStorageMode></Device>')
        normal=fitpaths.directories(self.root)
        self.assertIn(archived.parent,normal)
        self.assertIn(declared.parent,normal)
        self.assertNotIn(nested.parent,normal)
        self.assertNotIn(unknown.parent,normal)
        v=mass.Volume(Path('/dev/syn'),self.root,(1,1),1)
        with patch.object(mass,'ensure_mounted',return_value=[mass.Mounted(v,self.root,True)]),patch.object(mass,'current_volume',return_value=True):
            groups=mass.groups(self.root,recover=True)
        self.assertCountEqual([e.name for g in groups for e in g],['old.fit','old2.fit','custom.fit','old3.fit','snapshot.fit','example-metrics-a.fit','example-metrics-b.fit'])
        self.assertEqual(watch.ingest(groups,watch.copy_file,'test',True,'Instinct 2S Solar'),(7,0))
        with oecommon.database() as db:
            r=oecommon.get(db,'last')
        self.assertEqual((r['activities_added'],r['snapshots_added'],r['metrics_added'],r['failed']),(4,1,2,0))
        self.assertEqual({i['file']:i['fit_messages'] for i in r['archived_candidates']},{'example-metrics-a.fit':[0,987],'example-metrics-b.fit':[0,998]})
        self.assertTrue(all(i['fit_integrity']=='valid' and i['fit_type']==44 for i in r['archived_candidates']))
        self.assertEqual(len(mobile.scan()['rows']),4)
        self.assertEqual(len(mobile.scan()['snapshots']),1)
        self.assertEqual(watch.ingest(groups,watch.copy_file,'test',False,'Instinct 2S Solar'),(0,0))
        with oecommon.database() as db:
            r=oecommon.get(db,'last')
        self.assertEqual((r['activities_known'],r['snapshots_known'],r['metrics_known'],r['skipped']),(4,1,2,7))
        self.assertEqual(len(list(mobile.INBOX.glob('*.fit'))),5)
        self.assertEqual(archived.read_bytes(),activity(4))
    def test_scan_limit_explicit_and_no_symlink_traversal(self):
        self.write('Garmin/Activity/run.fit',activity())
        self.write('Garmin/Activity/Archive/run2.fit',activity())
        with patch.object(fitpaths,'MAX_DIRS',1):
            with self.assertRaisesRegex(RuntimeError,'scan-limit'):
                fitpaths.directories(self.root,True)
    def test_direct_mtp_recovery_subfolder(self):
        folder={1:[('Activity',2,0,0,0),('Vendor',3,0,0,0)],
                2:[('Archive',4,0,0,0)],3:[('Old',5,0,0,0)],
                4:[('old.fit',10,30,1,1)],5:[('extra.fit',11,30,1,1)]}
        def children(sid,parent):return folder[parent]
        self.assertEqual([e.name for g in direct.mtp_groups(children,1,1) for e in g],['old.fit'])
        self.assertCountEqual([e.name for g in direct.mtp_groups(children,1,1,True) for e in g],['old.fit','extra.fit'])
    def test_bluetooth_verify_resolves_payloads_in_extra_and_filtered_catalogs(self):
        snapshot=activity(4,60)
        first={1:(4,snapshot),2:(44,malformed_metrics()),3:(58,activity(4,distance=6000)),
               4:(72,fitfile(72,message(988,[(0,2,b'\x11')]))),
               5:(74,fitfile(74,message(989,[(0,2,b'\x11')])) )}
        historical={6:(20,activity(20,distance=10000)),7:(33,activity(33,distance=20000))}
        class A(ActivePeer):
            def __init__(self):
                super().__init__()
                self.files={0:catalog(first),**{i:raw for i,(_,raw) in first.items()}}
        class B(ActivePeer):
            def __init__(self):
                super().__init__()
                self.files={0:bytes(32),**{i:raw for i,(_,raw) in historical.items()}}
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==gfdi.DIRECTORY_FILTER and body==b'\0':self.files[0]=catalog(historical)
        a,b=A(),B()
        result=ble.run_sync(SequenceBlueZ(a,b),'watch',dict(name='Instinct 2S Solar'),True)
        self.assertEqual(result['error'],None)
        self.assertEqual(result['activities_added'],3)
        self.assertEqual(result['snapshots_added'],1)
        self.assertEqual(result['inspected_extra'],3)
        self.assertEqual(result['failed'],0)
        self.assertEqual((result['metrics_added'],result['auxiliary_added']),(1,2))
        self.assertEqual({x['fit_type'] for x in result['archived_candidates']},{44,72,74})
        self.assertTrue(all(x['fit_integrity']=='valid' for x in result['archived_candidates']))
        self.assertEqual([x['filter'] for x in result['catalog_attempts']],[3,1,0,None,1,3,0])
        self.assertEqual(len(mobile.scan()['rows']),3)
        self.assertEqual(len(mobile.scan()['snapshots']),1)
        self.assertEqual(len(list(mobile.INBOX.glob('*.fit'))),4)
        self.assertEqual([i for i in data_requests(a) if i in (3,4,5)],[3,5,4])
    def test_optional_probe_failure_does_not_prevent_standard_recovery(self):
        class ProbeFailure(ActivePeer):
            def __init__(self):
                super().__init__(fail=True)
                files={2:(58,activity())}
                self.files={0:catalog(files),2:files[2][1]}
        # A failed rolling CRC in an optional probe cannot make us consume
        # stale chunks or prevent the independent original catalog check.
        normal=Peer()
        result=ble.run_sync(SequenceBlueZ(ProbeFailure(),normal),'watch',dict(name='Instinct 2S Solar'),True)
        self.assertEqual(result['inspection_error'],'bad-transfer')
        self.assertEqual(result['activities_added'],1)
        self.assertIsNone(result['error'])
        self.assertEqual(len(mobile.scan()['rows']),1)
    def test_verify_can_recover_same_directory_metadata_with_changed_payload(self):
        snap=activity(4,60)
        run=activity(4,1)
        self.assertEqual(len(snap),len(run))
        class AliasPeer(ActivePeer):
            def __init__(self):
                super().__init__()
                self.files={0:catalog({1:(4,snap)}),1:snap}
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==gfdi.DIRECTORY_FILTER and body==b'\0':
                    # File index, size, number and stamp are unchanged.
                    self.files[1]=run
        standard=Peer();standard.files[0]=bytes(32)
        result=ble.run_sync(SequenceBlueZ(AliasPeer(),standard),'watch',dict(name='Instinct 2S Solar'),True)
        self.assertEqual((result['activities_added'],result['snapshots_added']),(1,1))
        self.assertEqual(len(mobile.scan()['rows']),1)
    def test_gvfs_recovery_only_walks_selected_garmin(self):
        import os
        base=self.root/'gvfs/mtp:host=%5Busb%3A001%2C002%5D/Internal Storage/Garmin'
        p=base/'Unlisted/Year/run.fit'
        p.parent.mkdir(parents=True)
        p.write_bytes(activity())
        outside=base.parent/'Unrelated/no.fit'
        outside.parent.mkdir()
        outside.write_bytes(activity())
        with patch.dict(os.environ,XDG_RUNTIME_DIR=str(self.root)):
            normal=list(watch.mounted(1,2))
            recovery=list(watch.mounted(1,2,recover=True))
        self.assertEqual([e.name for g in normal for e in g],[])
        self.assertEqual([e.name for g in recovery for e in g],['run.fit'])
    def test_ordinary_bluetooth_does_not_read_backup_categories(self):
        p=Peer()
        files={1:(4,activity()),2:(58,activity(4,distance=12300))}
        p.files={0:catalog(files),**{i:raw for i,(_,raw) in files.items()}}
        r=ble.run_sync(FakeBlueZ(p),'watch',dict(name='Other watch'),False)
        self.assertEqual(r['activities_added'],1)
        self.assertEqual(data_requests(p),[1])
        self.assertEqual(r['inspected_extra'],0)
if __name__=='__main__':unittest.main(verbosity=2)
