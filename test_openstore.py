# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing

def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(name+'.py'))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

class StoreCandidateTests(unittest.TestCase):
    def test_preflight_matches_installed_code_and_rejects_mismatch(self):
        mod=load('store-preflight');manifest=json.loads(Path('manifest.json').read_text())
        self.assertEqual(manifest['name'],'openexpress.private')
        self.assertEqual(manifest['version'],'0.52.11')
        self.assertNotIn('example.invalid',manifest['maintainer'])
        with tempfile.TemporaryDirectory() as t:
            app=Path(t)/'app';shutil.copytree('app',app)
            mod.verify(manifest,manifest,app,Path('app'))
            with self.assertRaisesRegex(ValueError,'version'):
                mod.verify(dict(manifest,version='0.52.10'),manifest,app,Path('app'))
            (app/'mobile.py').write_text('modified')
            with self.assertRaisesRegex(ValueError,'mobile.py'):
                mod.verify(manifest,manifest,app,Path('app'))
    def test_backup_copies_never_changes_source_and_rejects_symlink(self):
        mod=load('backup-app-data')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);source=root/'source';source.mkdir();(source/'inbox').mkdir();(source/'inbox'/'demo.fit').write_bytes(b'demo')
            with closing(sqlite3.connect(source/'openexpress.sqlite')) as db:
                db.execute('create table demo (n int)');db.execute('insert into demo values (1)');db.commit()
            before=mod.hashes(source);target=mod.backup(source,root/'backups')
            self.assertEqual(before,mod.hashes(source));self.assertEqual((target/'data/inbox/demo.fit').read_bytes(),b'demo');self.assertEqual(target.stat().st_mode & 0o777,0o700)
            subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=target,check=True,stdout=subprocess.DEVNULL)
            other=mod.backup(source,root/'backups');self.assertNotEqual(target,other)
            (source/'unsafe').symlink_to(root)
            with self.assertRaisesRegex(ValueError,'symbolic links'):
                mod.backup(source,root/'backups')
    def test_demo_fixture_is_synthetic_and_isolated(self):
        result=subprocess.check_output([sys.executable,'-B','demo-preview.py','--check'],text=True)
        self.assertIn('6 activities, 4 snapshots, 12 calendar days',result)
    def test_no_confinement_expansion(self):
        self.assertEqual(json.loads(Path('app/policy.json').read_text()),{'policy_groups':[],'policy_version':2404.1})

if __name__=='__main__': unittest.main(verbosity=2)
