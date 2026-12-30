# SPDX-License-Identifier: GPL-3.0-or-later
"""USB Verify requests are acknowledged, tracked, and never silently discarded."""
import json
import os
import resource
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from unittest.mock import patch

home=TemporaryDirectory()
os.environ['HOME']=home.name
sys.path[:0]=['app','helper']
import diagnostics
import mobile
import oecommon as common
import usb_jobs as jobs
import watch

DEVICE=dict(id='usb-1-3',bus=1,addr=3,transport='mass',stable=False,model='Instinct 2S Solar')
OLD=dict(finished=1000,added=0,skipped=246,failed=115)

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(watch.DATA,ignore_errors=True)
        watch.INBOX.mkdir(parents=True)
        self.live=dict(DEVICE,code='ready',heartbeat=time.time(),helper_build=jobs.BUILD)
        with common.database() as db:
            common.put(db,'live',self.live)
            common.put(db,'last',OLD)
    def queue(self):
        self.assertTrue(mobile.change('verify',DEVICE['id']))
        return mobile.state()['usb_attempt']
    def claim(self,device=DEVICE,n=1,now=None):
        with common.database() as db:
            db.execute('BEGIN IMMEDIATE')
            return jobs.claim(db,device,n,now)
    def test_disconnect_gap_and_exact_attachment(self):
        queued=self.queue()
        self.assertEqual(queued['code'],'queued')
        self.assertIsNone(self.claim({},0))
        self.assertTrue(mobile.state()['usb_pending'])
        self.assertFalse(mobile.change('verify',DEVICE['id']))
        running=self.claim()
        self.assertEqual(running['token'],queued['token'])
        self.assertEqual(running['code'],'running')
        self.assertFalse(mobile.state()['usb_pending'])
        with common.database() as db:jobs.finish(db,running,'failed','disconnected')
        self.assertEqual(mobile.state()['last'],OLD)
    def test_changed_device_and_expiry(self):
        self.queue()
        self.assertIsNone(self.claim(dict(DEVICE,addr=4,id='usb-1-4')))
        self.assertEqual(mobile.state()['usb_attempt']['error'],'device-changed')
        queued=self.queue()
        self.assertIsNone(self.claim({},0,queued['requested']+jobs.TTL))
        self.assertEqual(mobile.state()['usb_attempt']['error'],'request-expired')
        self.assertFalse(mobile.state()['usb_pending'])
        self.assertEqual(mobile.state()['last'],OLD)
    def test_ambiguous(self):
        self.queue()
        self.assertIsNone(self.claim({},2))
        self.assertEqual(mobile.state()['usb_attempt']['error'],'ambiguous')
    def test_old_helper_consumed_request(self):
        self.queue()
        with common.database() as db:
            common.put(db,'request',None)
            common.put(db,'live',dict(DEVICE,code='ready',heartbeat=time.time()))
        self.assertEqual(mobile.state()['usb_attempt']['error'],'helper-outdated')
        with common.database() as db:jobs.claim(db,DEVICE,1)
        self.assertEqual(mobile.state()['usb_attempt']['error'],'interrupted')
    def test_supervisor_does_not_consume_verify_when_gpx_takes_priority(self):
        queued=self.queue()
        def gpx_operation(job):
            with common.database() as db:
                self.assertEqual(common.get(db,'request')[2],queued['token'])
                self.assertEqual(common.get(db,'usb_attempt')['code'],'queued')
        def verify_operation(device,job):
            self.assertEqual(job['token'],queued['token'])
            self.assertEqual(job['mode'],'verify')
            return True
        with patch.object(watch,'devices',return_value=[DEVICE]),patch.object(watch.gpx_usb,'staged',return_value=[]),patch.object(watch.gpx,'claim',side_effect=[dict(id='gpx-test'),None]),patch.object(watch,'supervise_gpx',side_effect=gpx_operation),patch.object(watch,'run_attempt',side_effect=verify_operation) as sync,patch.object(watch.time,'sleep',side_effect=[None,StopIteration()]):
            with self.assertRaises(StopIteration):watch.watch()
        sync.assert_called_once()
    def test_completed_no_new_files_updates_last(self):
        sample=Path('sample.fit').read_bytes()
        dest=watch.INBOX/(common.digest(sample)+'.fit')
        dest.write_bytes(sample)
        entry=watch.Entry('sample.fit',len(sample),dest,'mass/Garmin/Summary',1)
        queued=self.queue()
        running=self.claim()
        with patch.object(watch,'supervise',side_effect=lambda d,force: (self.assertTrue(force),watch.ingest([[entry]],watch.copy_file,'',force,DEVICE['model']),True)[-1]):
            self.assertTrue(watch.run_attempt(DEVICE,running))
        view=mobile.state()
        self.assertEqual(view['last']['added'],0)
        self.assertEqual(view['last']['skipped'],1)
        self.assertGreater(view['last']['finished'],OLD['finished'])
        self.assertEqual(view['last']['attempt_token'],queued['token'])
        self.assertEqual(view['usb_attempt']['code'],'done')
        self.assertEqual(view['usb_attempt']['finished_import'],view['last']['finished'])
        self.assertEqual(view['last']['helper_build'],jobs.BUILD)
    def test_worker_failure_is_durable_and_report_is_private(self):
        self.queue()
        running=self.claim()
        def bad(d,force):
            watch.progress(code='mass-mount-failed',phase='mounting',error_class='PermissionError',errno=13)
            return False
        with patch.object(watch,'supervise',side_effect=bad):
            self.assertFalse(watch.run_attempt(DEVICE,running))
        with common.database() as db:
            common.put(db,'live',dict(code='waiting',helper_build=jobs.BUILD,heartbeat=time.time()))
            report=diagnostics.snapshot(db)
        self.assertEqual(report['usb']['finished'],OLD['finished'])
        self.assertEqual(report['usb_attempt']['error'],'mass-mount-failed')
        self.assertEqual(report['usb_attempt']['phase'],'mounting')
        self.assertEqual(report['usb_attempt']['errno'],13)
        self.assertEqual(report['usb_attempt']['transport'],'mass')
        self.assertNotIn(DEVICE['id'],json.dumps(report))
        self.assertNotIn(running['token'],json.dumps(report))
    def test_child_positive_exit_without_status_and_zero_exit_without_result(self):
        for returncode,expected in [(1,'worker-exit'),(-25,'worker-exit'),(0,'no-result')]:
            with self.subTest(returncode=returncode):
                self.queue()
                running=self.claim()
                with patch.object(watch.subprocess,'Popen') as popen:
                    proc=popen.return_value.__enter__.return_value
                    proc.poll.return_value=returncode
                    proc.returncode=returncode
                    self.assertFalse(watch.run_attempt(DEVICE,running))
                attempt=mobile.state()['usb_attempt']
                self.assertEqual(attempt['error'],expected)
                if returncode:self.assertEqual(attempt['exit_code'],returncode)
                self.assertEqual(mobile.state()['last'],OLD)
    def test_helper_restart_mid_scan(self):
        self.queue()
        self.claim()
        with common.database() as db:jobs.reset(db)
        self.assertEqual(mobile.state()['usb_attempt']['error'],'interrupted')
        self.assertEqual(mobile.state()['last'],OLD)
    def test_large_database_and_bounded_download(self):
        # Reproduce a DB larger than the per-FIT cap. DB writes outside the
        # download must continue; even an overlong direct MTP write is limited.
        with common.database() as db:
            db.execute('CREATE TABLE large_test(x BLOB)')
            db.execute('INSERT INTO large_test VALUES(zeroblob(?))',(common.LIMIT+4096,))
        self.assertGreater((watch.DATA/'openexpress.sqlite').stat().st_size,common.LIMIT)
        before=resource.getrlimit(resource.RLIMIT_FSIZE)
        with TemporaryFile(dir=watch.DATA) as dest:
            with watch.file_limit():
                self.assertLessEqual(resource.getrlimit(resource.RLIMIT_FSIZE)[0],common.LIMIT)
                with self.assertRaises(OSError):os.ftruncate(dest.fileno(),common.LIMIT+1)
        self.assertEqual(resource.getrlimit(resource.RLIMIT_FSIZE),before)
        self.test_completed_no_new_files_updates_last()

if __name__=='__main__':unittest.main(verbosity=2)
