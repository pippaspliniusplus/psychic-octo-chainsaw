# SPDX-License-Identifier: GPL-3.0-or-later
"""PDF rendering, all periods, queue, filesystem and privacy regressions."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os
import re
import shutil
import subprocess
import time
import zlib

from test_health import dated_fit,msg,u8,u16,u32,session
from test_wellness import heart,stress,stage,hrv
from test_counters import stamp,monitoring
from test_training import load_history,load,recovery
from test_fitness import maxmet
from test_breathing import ox,breath
from test_readiness import readiness
import mobile,report_pdf,report_export,reports,oecommon

DAY='2026-03-03'
def fixture():
    """Synthetic recordings exercise all report chart families."""
    a=stamp(DAY,8); b=stamp(DAY,12); c=stamp('2026-03-05',8); d=stamp('2026-07-06',9)
    inbox=mobile.INBOX;inbox.mkdir(parents=True,exist_ok=True)
    (inbox/'monitoring.fit').write_bytes(dated_fit(32,d,
        heart(a,70),heart(a+60,85),heart(c,78),heart(d,73),
        stress(a,34,65),stress(b,42,38),stress(d,20,90),
        monitoring(a,kind=6,steps=1000,cal=120,active=60,moderate=5),
        monitoring(b,kind=6,steps=3500,cal=450,active=200,vigorous=4),
        monitoring(b,kind=8,cal=900,active=0),
        breath(a,1450),ox(a,97),breath(b,1530),ox(b,95)))
    end=stamp(DAY,7);start=end-8*3600
    (inbox/'sleep.fit').write_bytes(dated_fit(49,end,
        msg(411,[(10,0x86,u32(start)),(8,0x86,u32(end)),(0,2,u8(80)),
                 (1,0x84,u16(100)),(2,0x84,u16(200)),(3,0x84,u16(120)),(4,0x84,u16(60))]),
        stage(start,2),stage(start+3600,3),stage(start+10800,4),stage(start+14400,1)))
    (inbox/'hrv.fit').write_bytes(dated_fit(68,d,hrv(a,4,42),hrv(c,3,44),hrv(d,2,38)))
    (inbox/'training.fit').write_bytes(dated_fit(44,d,
        load_history(a,1,400),load_history(c,2,460),load_history(d,3,420),
        load(a,350,240),load(d,300,210),recovery(a,120),recovery(b,100),
        readiness(a,82),readiness(b,70),readiness(d,72),maxmet(a,vo2=450,age=35)))
    # Weight/BP/pulse in two separated months; no legacy imported reports needed.
    for day,weight,s,dia,p in [(DAY,'80.2',120,78,66),('2026-03-05','79.8',118,76,65),('2026-07-06','78.5',117,75,64)]:
        for kind,fields in [('scale',{'weight':weight}),('bpm',{'systolic':s,'diastolic':dia,'pulse':p}),('pulse',{'pulse':p+4})]:
            assert mobile.manual_save(kind,day,'08:00:00',fields)['ok']
    mobile.scan()

def streams(raw):
    return [zlib.decompress(m.group(1)) for m in re.finditer(rb'\nstream\n(.*?)\nendstream',raw,re.S)]
def text_pdf(raw):
    # Optional desktop verification; no such dependency on the phone.
    if shutil.which('pdftotext'):
        return subprocess.check_output(['pdftotext','-layout','-','-'],input=raw).decode('utf-8')
    return b'\n'.join(streams(raw)).decode('ascii')

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.root=Path(self.home.name)
        self.patcher=patch.object(mobile,'INBOX',self.root/'data'/'inbox')
        self.patcher.start()
        self.data=self.root/'data';self.downloads=self.root/'Downloads'
    def tearDown(self):
        self.patcher.stop();self.home.cleanup()
    def test_all_four_periods_with_real_payloads(self):
        fixture()
        expected={'day':(DAY,DAY),'week':('2026-03-02','2026-03-08'),'month':('2026-03-01','2026-03-31'),'year':('2026-01-01','2026-12-31')}
        for mode,(start,end) in expected.items():
            with self.subTest(mode=mode):
                raw,s,e=reports.build(mode,DAY,False)
                self.assertEqual((s,e),(start,end))
                self.assertTrue(raw.startswith(b'%PDF-1.4'))
                self.assertTrue(raw.endswith(b'%%EOF\n'))
                xref=int(re.search(rb'startxref\n(\d+)\n',raw).group(1))
                self.assertEqual(raw[xref:xref+4],b'xref')
                self.assertGreater(len(streams(raw)),1)
                text=text_pdf(raw)
                for label in ('Blood pressure','Weight','Standalone manual pulse','Heart rate','Stress','Body Battery','Training readiness',start):
                    self.assertIn(label.lower(),text.lower())
                self.assertIn('mmHg',text);self.assertIn('kg',text)
                if start!=end:self.assertIn(end,text)
                self.assertNotIn('monitoring.fit',text)
                self.assertNotIn('latitude',text.lower())
                self.assertNotIn('garmin.com',text.lower())
                # Vector graphics, not just text.
                self.assertTrue(any(b' re f' in st and b' l S' in st for st in streams(raw)))
    def test_german_unicode_and_empty(self):
        raw,_,_=reports.build('day','2024-02-29',True)
        text=text_pdf(raw)
        self.assertIn('Tagesgesundheitsbericht',text)
        if shutil.which('pdftotext'):self.assertIn('Keine unterstützten',text)
        self.assertIn('2024-02-29',text)
        self.assertEqual(len(streams(raw)),1)
    def test_explicit_queue_and_repeated_exports(self):
        fixture()
        self.assertEqual(mobile.request_report('day',DAY,False)['error'],'offline')
        report_export.reset(self.data)
        self.assertFalse(self.downloads.exists())
        request=mobile.request_report('day',DAY,False)
        self.assertTrue(request['ok'])
        self.assertEqual(mobile.request_report('month',DAY,False)['error'],'busy')
        result=report_export.process(self.data,self.downloads,reports.build)
        self.assertEqual(result['code'],'done')
        self.assertEqual(result['id'],request['id'])
        path=self.downloads/result['file']
        orig=path.read_bytes()
        self.assertTrue(orig.startswith(b'%PDF-'))
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertIsNone(report_export.process(self.data,self.downloads,reports.build))
        self.assertTrue(mobile.request_report('day',DAY,True)['ok'])
        second=report_export.process(self.data,self.downloads,reports.build)
        self.assertEqual(second['code'],'done')
        self.assertNotEqual(second['file'],result['file'])
        self.assertEqual(path.read_bytes(),orig)
        with oecommon.database(self.data) as db:
            self.assertEqual(report_export.status(db)['file'],second['file'])
    def test_expired_interrupted_invalid_jobs(self):
        report_export.reset(self.data,now=1000)
        for mode,anchor,german in [('quarter',DAY,False),('day','../../etc/passwd',False),('week','2026-02-30',False),('day',DAY,'yes')]:
            self.assertEqual(report_export.request(self.data,mode,anchor,german,now=1001)['error'],'invalid')
        self.assertTrue(report_export.request(self.data,'day',DAY,False,now=1001)['ok'])
        self.assertIsNone(report_export.claim(self.data,now=1200))
        with oecommon.database(self.data) as db:self.assertEqual(report_export.status(db,1200)['error'],'expired')
        self.assertTrue(report_export.request(self.data,'day',DAY,False,now=1201)['ok'])
        report_export.reset(self.data,now=1202)
        self.assertIsNone(report_export.claim(self.data,now=1203))
        with oecommon.database(self.data) as db:self.assertEqual(report_export.status(db,1203)['error'],'interrupted')
        self.assertFalse(self.downloads.exists())
    def test_symlink_collision_and_failed_write_no_overwrite(self):
        raw,_,_=reports.build('day',DAY,False)
        outside=self.root/'outside';outside.mkdir()
        self.downloads.symlink_to(outside,target_is_directory=True)
        with self.assertRaises(ValueError):report_export.publish(self.downloads,'day',DAY,DAY,raw)
        self.assertEqual(list(outside.iterdir()),[])
        self.downloads.unlink()
        r=report_export.publish(self.downloads,'day',DAY,DAY,raw)
        dest=self.downloads/r;dest.unlink()
        victim=outside/'victim';victim.write_bytes(b'keep')
        dest.symlink_to(victim)
        r2=report_export.publish(self.downloads,'day',DAY,DAY,raw)
        self.assertNotEqual(r,r2);self.assertEqual(victim.read_bytes(),b'keep')
        with self.assertRaises(ValueError):report_export.publish(self.downloads,'day','../../bad',DAY,raw)
    def test_missing_data_does_not_invent_weight_or_pulse(self):
        mobile.manual_save('scale',DAY,'08:00',{'weight':'80'})
        raw,_,_=reports.build('month',DAY,False)
        text=text_pdf(raw)
        self.assertIn('Weight',text)
        self.assertNotIn('Blood pressure (mmHg)',text)
        self.assertNotIn('Standalone manual pulse',text)
        self.assertNotIn('BMI (',text)
    def test_literal_escaping(self):
        self.assertEqual(report_pdf.literal('a(b)\\c'),'('+'a\\050b\\051\\134c'+')')

if __name__=='__main__':unittest.main()
