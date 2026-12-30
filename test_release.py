# SPDX-License-Identifier: GPL-3.0-or-later
import os
import sys
import time
import struct
import unittest
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory

tmp=TemporaryDirectory()
os.environ.update(HOME=tmp.name,XDG_RUNTIME_DIR=tmp.name)
sys.path[:0]=['app','helper']
import mobile as m
import watch as w
import fit
import oecommon as common

sample=Path('sample.fit').read_bytes()

def make(payload):
    block=struct.pack('<BBHI4s',12,16,100,len(payload),b'.FIT')+payload
    return block+struct.pack('<H',fit.crc16(block))

def typed(n):
    return make(bytes([64,0,0,0,0,1,0,1,0,0,n])+sample[12:-2])

class Regression(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(m.DATA,ignore_errors=True)
        m.INBOX.mkdir(parents=True)
        self.file=m.INBOX/'loose.fit'
        self.file.write_bytes(sample)

    def test_mixed_and_duplicates(self):
        a=m.INBOX/'GARMIN/Activity'
        a.mkdir(parents=True)
        (a/'run.FIT').write_bytes(typed(4))
        (a/'same.fit').write_bytes(sample)
        self.assertEqual(len(m.scan()['rows']),2)

    def test_type_crc_incomplete(self):
        for name,data in [('course',typed(6)),('workout',typed(5)),('bad',sample[:-2]+b'xx'),('short',sample[:20])]:
            (m.INBOX/(name+'.fit')).write_bytes(data)
        r=m.scan()
        self.assertEqual(len(r['rows']),1)
        self.assertCountEqual([e['code'] for e in r['issues']],['course','workout','damaged','damaged'])
        self.assertEqual(w.ingest([[w.Entry(p.name,p.stat().st_size,p) for p in m.INBOX.iterdir()]],w.copy_file),(1,2))

    def test_truncated_messages_with_valid_crc(self):
        for body in (sample[12:-3],sample[12:-2]+b'\x40'):
            with self.assertRaisesRegex(ValueError,'damaged'):
                common.validate(make(body))

    def test_device_isolation(self):
        with TemporaryDirectory() as runtime,patch.dict(os.environ,XDG_RUNTIME_DIR=runtime):
            base=Path(runtime)/'gvfs/mtp:host=Garmin_Test_ABC/Garmin/Activity'
            base.mkdir(parents=True)
            (base/'x.fit').write_bytes(sample)
            self.assertFalse(list(w.mounted(2,3)))
            self.assertFalse(list(w.mounted(2,3,'XYZ')))
            self.assertTrue(list(w.mounted(2,3,'ABC')))
            (Path(runtime)/'gvfs/mtp:host=Garmin_Other_ABC').mkdir()
            with self.assertRaises(RuntimeError):
                list(w.mounted(2,3,'ABC'))

    def test_resume_and_verify(self):
        entry=w.Entry('run.fit',len(sample),self.file,'s',1)
        def run(e,force=False):
            return w.ingest([[e]],fetch,'watch-a',force)
        calls=[]
        def fetch(e,out):
            calls.append(e.name)
            w.copy_file(e,out)
        self.assertEqual(run(entry),(1,0))
        self.assertEqual(run(entry),(0,0))
        self.assertEqual(len(calls),1)
        run(entry,True)
        run(entry._replace(modified=2))
        self.assertEqual(len(calls),3)
        (m.INBOX/(common.digest(sample)+'.fit')).unlink()
        self.assertEqual(run(entry),(1,0))
        self.assertEqual(len(m.scan()['rows']),1)

    def test_cache_and_details(self):
        r=m.scan()['rows'][0]
        with patch.object(fit,'summary',side_effect=AssertionError):
            self.assertEqual(m.scan()['rows'][0],r)
        self.assertEqual(m.details(r['id'])['ascent'],83)
        self.file.write_bytes(typed(5))
        self.assertEqual(m.scan()['rows'],[])
        self.assertTrue(m.details(r['id'])['error'])

    def test_heartbeat_trust_and_request(self):
        with common.database() as db:
            common.put(db,'live',dict(id='x',heartbeat=time.time()-26))
        self.assertEqual(m.state()['live']['code'],'offline')
        self.assertFalse(m.change('sync','x'))
        with common.database() as db:
            db.execute("INSERT INTO devices VALUES('x','Watch',0)")
            common.put(db,'live',dict(id='x',stable=True,heartbeat=time.time()))
        self.assertFalse(m.change('trust','y'))
        self.assertTrue(m.change('trust','x'))
        self.assertTrue(m.change('sync','x'))
        self.assertEqual(len(m.state()['trusted']),1)
        m.change('forget','x')
        self.assertFalse(m.state()['trusted'])
        for key in ('dark','de','imperial'):
            self.assertTrue(m.change(key,True))
            self.assertTrue(m.state()['prefs'][key])

    def test_inactivity_watchdog(self):
        import subprocess
        d=dict(id='x',bus=1,addr=1)
        with patch.object(w.subprocess,'Popen') as popen,patch.object(w,'IDLE',-1):
            proc=popen.return_value.__enter__.return_value
            proc.poll.return_value=None
            proc.wait.side_effect=[subprocess.TimeoutExpired('mock',4),-9]
            proc.returncode=-9
            self.assertFalse(w.supervise(d,False))
            proc.kill.assert_called_once()
            self.assertEqual(m.state()['live']['code'],'timeout')

if __name__=='__main__':
    unittest.main(verbosity=2)
