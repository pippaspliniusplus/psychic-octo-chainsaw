# SPDX-License-Identifier: GPL-3.0-or-later
"""0.39 recovery, supplementary archives and metadata-only export regressions."""
import json,shutil,tempfile,time,unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from test_history import fitfile,activity,catalog,message,u32,T
from test_ble import ActivePeer,SequenceBlueZ,Peer
import fitarchive,diagnostics,fitpaths,oecommon,mobile,watch,ble,gfdi

class V039(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def entry(self,folder,name,data):
        path=self.root/'Garmin'/folder/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        return watch.Entry(name,len(data),path,'mass/test/Garmin/'+folder,1)
    def test_normal_summary_and_grouped_scan_with_archive(self):
        summary=self.entry('Summary','old.fit',activity(20))
        metric=fitfile(44,*[message(n,[(0,2,b'\x11')]) for n in (241,281,339)])
        metric2=fitfile(44,*[message(n,[(0,2,b'\x12')]) for n in (241,281)])
        a=self.entry('Metrics','example-metrics-a.fit',metric)
        b=self.entry('Metrics','example-metrics-b.fit',metric2)
        entries=[summary,a,b]+[self.entry('Sports',f'S{i}.fit',fitfile(3,message(12,[(0,2,b'\x01')]))) for i in range(63)]
        entries += [self.entry('Device',f'D{i}.fit',fitfile(58,message(162,[(0,2,b'\x01')]))) for i in range(35)]
        entries += [self.entry('Activity','bad.fit',activity()[:-2]+b'xx')]
        self.assertIn(self.root/'Garmin'/'Summary',fitpaths.directories(self.root))
        self.assertEqual(watch.ingest([entries],watch.copy_file,'test',True),(3,1))
        with oecommon.database() as db:
            report=oecommon.get(db,'last')
        self.assertEqual((report['ignored'],report['failed'],report['unrecognized']),(98,1,0))
        self.assertEqual(sum(r['count'] for r in report['issue_groups'] if r['category']=='sport-profile'),63)
        self.assertEqual({tuple(r['fit_messages']) for r in report['archived_candidates']},{(0,241,281),(0,241,281,339)})
        dataset=mobile.scan()
        self.assertEqual((len(dataset['rows']),dataset['archive_count']),(1,2))
        one=next(r for r in dataset['archive'] if len(r['messages'])==4)
        detail=mobile.archive_detail(one['id'])
        self.assertEqual({r['message'] for r in detail['raw']},{241,281,339})
        self.assertEqual(detail['totals'],[])
        self.assertEqual((mobile.INBOX/'FitArchive'/ (one['id']+'.fit')).read_bytes(),metric)
        self.assertEqual(watch.ingest([entries],watch.copy_file,'test',False),(0,1))
    def test_totals_and_record_archive_are_not_activities(self):
        total=fitfile(10,message(33,[(0,0x86,u32(120)),(1,0x86,u32(450)),(2,0x86,u32(55)),(3,0,b'\x01'),(5,0x86,u32(2))]))
        record=fitfile(29,message(114,[(0,0,b'\x01'),(1,0,b'\x02'),(5,0x86,u32(1234))]))
        self.assertEqual(oecommon.validate(total),'auxiliary')
        self.assertEqual(fitarchive.detail(total)['totals'],[dict(seconds=120,metres=450,calories=55,sport=1,sessions=2)])
        self.assertEqual(fitarchive.detail(record)['records'][0]['record_raw'],1234)
        self.assertEqual(watch.ingest([[self.entry('Totals','Totals.fit',total),self.entry('Records','Records.fit',record)]],watch.copy_file),(2,0))
        result=mobile.scan()
        self.assertEqual(result['rows'],[])
        self.assertEqual(result['archive_count'],2)
    def test_manual_bluetooth_history_and_failed_link_retry(self):
        historical={6:(20,activity(20))}
        class A(ActivePeer):
            def __init__(self):
                super().__init__()
                self.files={0:catalog({1:(4,activity(4,60))}),1:activity(4,60)}
        class B(ActivePeer):
            def __init__(self):
                super().__init__()
                self.files={0:bytes(32),6:historical[6][1]}
            def send(self,data):
                super().send(data)
                kind,body,_=self.sent[-1]
                if kind==gfdi.DIRECTORY_FILTER and body==b'\0':self.files[0]=catalog(historical)
        class LinkFailure(Exception):
            def get_dbus_name(self):return 'org.bluez.Error.Failed'
            def get_dbus_message(self):return 'le-connection-abort-by-local'
        class Retry(SequenceBlueZ):
            def __init__(self,*peers):
                super().__init__(*peers);self.attempts=[]
            @contextmanager
            def connect(self,device,tick,**kwargs):
                self.attempts.append(kwargs)
                if len(self.attempts)==1:raise LinkFailure()
                with super().connect(device,tick,**kwargs) as peer:yield peer
        z=Retry(A(),B())
        result=ble.run_sync(z,'watch',dict(name='Instinct 2S Solar'),False,manual=True)
        self.assertIsNone(result['error'])
        self.assertEqual(result['link_retries'],1)
        self.assertEqual(result['activities_added'],1)
        self.assertEqual(result['snapshots_added'],1)
        self.assertEqual([x.get('filter') for x in result['catalog_attempts']],[3,1,0,None,1,3,0])
        self.assertEqual(len(result['connection_attempts']),3)
    def test_summary_dedup_requires_strong_identity(self):
        a=dict(id='full',device_key='device',recorded_stamp=123,sport=1,seconds=120,metres=123,file_type=4,has_records=True)
        b=dict(a,id='summary',file_type=20,has_records=False)
        self.assertEqual(mobile.deduplicate_activities([a,b]),[a])
        for difference in (dict(device_key='another'),dict(device_key=None),dict(seconds=124),dict(metres=140),dict(recorded_stamp=124)):
            x=dict(b,**difference)
            self.assertEqual(mobile.deduplicate_activities([a,x]),[a,x])
        c=dict(a,id='ambiguous')
        self.assertEqual(mobile.deduplicate_activities([a,b,c]),[a,b,c])
    def test_diagnostics_export_privacy_and_unique_files(self):
        root=mobile.DATA;downloads=self.root/'Downloads'
        sentinel='PRIVATE_FILENAME_AND_VALUE'
        f=diagnostics.Findings()
        data=fitfile(44,message(241,[(0,7,(sentinel+'\0').encode())]))
        f.archive(data,dict(file=sentinel+'.fit',folder='/private/'+sentinel+'/Metrics',fit_type=44,fit_messages=[0,241],raw=sentinel,created=123))
        self.assertEqual(diagnostics.request(root)['error'],'offline')
        with oecommon.database() as db:
            oecommon.put(db,'pdf_heartbeat',time.time())
            oecommon.put(db,'last',dict(added=1,**f.payload()))
            oecommon.put(db,'ble_last',dict(error='link-timeout',device=sentinel,connection_attempts=[dict(stage='link-connect-failed',error=sentinel)]))
        first=diagnostics.request(root)
        self.assertTrue(first['ok'])
        self.assertEqual(diagnostics.request(root)['error'],'busy')
        result=diagnostics.process(root,downloads)
        self.assertEqual(result['code'],'done')
        dest=downloads/result['file']
        raw=dest.read_text()
        self.assertNotIn(sentinel,raw)
        self.assertNotIn('created',raw)
        payload=json.loads(raw)
        self.assertEqual(payload['usb']['archived_candidates'][0]['folder'],'Metrics')
        self.assertEqual(payload['usb']['archived_candidates'][0]['layouts'][1]['message'],241)
        self.assertEqual(payload['bluetooth']['connection_attempts'][0]['error'],'other')
        self.assertEqual(dest.stat().st_mode & 0o777,0o600)
        self.assertTrue(diagnostics.request(root)['ok'])
        second=diagnostics.process(root,downloads)
        self.assertNotEqual(second['file'],result['file'])
        self.assertEqual(dest.read_text(),raw)
        self.assertTrue(diagnostics.request(root)['ok'])
        evil=self.root/'symlink';evil.symlink_to(downloads,target_is_directory=True)
        self.assertEqual(diagnostics.process(root,evil)['code'],'error')

if __name__=='__main__':unittest.main(verbosity=2)
