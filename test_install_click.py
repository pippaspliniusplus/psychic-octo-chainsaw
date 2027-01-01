# SPDX-License-Identifier: GPL-3.0-or-later
"""Mocked Click/user-session integration: no host installation or root changes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT=Path('install-click.sh').resolve()
MOCK=r'''#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
cmd=Path(sys.argv[0]).name
args=sys.argv[1:]
root=Path(os.environ['MOCK_DIR'])
with (root/'calls').open('a') as f: f.write(json.dumps([cmd,*args])+'\n')
if cmd=='id':
    print('1000' if args==['-u'] else 'phablet')
elif cmd=='busctl':
    sys.exit(1 if os.environ.get('MOCK_BUS_FAIL') else 0)
elif cmd=='sudo':
    if args[0]!='env': sys.exit(90)
    env=os.environ.copy()
    for assignment in args[1:3]:
        k,v=assignment.split('=',1);env[k]=v
    os.execvpe(args[3],args[3:],env)
elif cmd=='click':
    if args[:2]==['framework','list']: print('ubuntu-touch-24.04-1.x')
    elif args[0]=='info':
        if args[1]=='openexpress.private' and not (root/'registered').exists(): sys.exit(1)
        print(json.dumps({'name':'openexpress.private','version':(root/'registered').read_text() if args[1]=='openexpress.private' else '0.52.5'}))
    elif args[0]=='install':
        if os.environ.get('MOCK_INSTALL_FAIL'): sys.exit(12)
        if not os.environ.get('MOCK_REGISTER_FIX'): (root/'registered').write_text('0.52.5')
        if os.environ.get('MOCK_WARN'):
            print('Unable to connect to user bus: dbus-launch')
            print("ERROR: Error removing '/var/cache/apparmor/click_openexpress.private_openexpress_0.52.1'")
    elif args[0]=='register':
        if os.environ.get('MOCK_REGISTER_FAIL'): sys.exit(13)
        (root/'registered').write_text(args[-1])
    elif args[0]=='pkgdir': print(root/'installed')
    else: sys.exit(91)
else: sys.exit(92)
'''
class Installer(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.bin=self.root/'bin'; self.bin.mkdir()
        for cmd in ('id','busctl','sudo','click'):
            f=self.bin/cmd;f.write_text(MOCK);f.chmod(0o755)
        installed=self.root/'installed';installed.mkdir()
        for name in ('Main.qml','mobile.py'): (installed/name).touch()
        self.pkg=self.root/'openexpress.private_0.52.5_all.click';self.pkg.write_bytes(b'fake Click')
        (self.root/'CLICK-SHA256SUMS').write_text(hashlib.sha256(self.pkg.read_bytes()).hexdigest()+'  '+self.pkg.name+'\n')
        self.env=dict(os.environ,PATH=str(self.bin)+':'+os.environ['PATH'],MOCK_DIR=str(self.root),DBUS_SESSION_BUS_ADDRESS='unix:path=/mock/bus',XDG_RUNTIME_DIR='/mock/runtime')
    def run_install(self,**flags):
        result=subprocess.run(['bash',str(SCRIPT),str(self.pkg)],env=dict(self.env,**flags),text=True,capture_output=True)
        calls=[json.loads(line) for line in (self.root/'calls').read_text().splitlines()] if (self.root/'calls').exists() else []
        return result,calls
    def test_explicit_user_and_bus(self):
        r,calls=self.run_install()
        self.assertEqual(r.returncode,0,r.stderr)
        install=next(x for x in calls if x[:2]==['sudo','env'])
        self.assertIn('DBUS_SESSION_BUS_ADDRESS=unix:path=/mock/bus',install)
        self.assertIn('XDG_RUNTIME_DIR=/mock/runtime',install)
        self.assertIn('--user=phablet',install)
        self.assertNotIn('--all-users',install)
        self.assertIn('Registered and verified',r.stdout)
    def test_registration_repair_and_original_warnings(self):
        r,calls=self.run_install(MOCK_REGISTER_FIX='1',MOCK_WARN='1')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn(['click','register','--user=phablet','openexpress.private','0.52.5'],calls)
        self.assertIn('Error removing',r.stdout)
        self.assertIn('No cache or policy was deleted',r.stderr)
        self.assertIn('System user-bus hook still reported',r.stderr)
    def test_no_bus_no_privileged_action(self):
        r,calls=self.run_install(MOCK_BUS_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(any(x[0]=='sudo' for x in calls))
    def test_checksum_error_no_privileged_action(self):
        self.pkg.write_bytes(b'corrupt')
        r,calls=self.run_install()
        self.assertNotEqual(r.returncode,0)
        self.assertIn('checksum mismatch',r.stderr)
        self.assertFalse(any(x[0]=='sudo' for x in calls))
    def test_click_failure_is_not_masked(self):
        r,calls=self.run_install(MOCK_INSTALL_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertIn('Helpers were not updated',r.stderr)
        self.assertFalse(any(x[:2]==['click','register'] for x in calls))
    def test_register_failure_is_not_masked(self):
        r,calls=self.run_install(MOCK_REGISTER_FIX='1',MOCK_REGISTER_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertIn('registration failed',r.stderr)
if __name__=='__main__': unittest.main(verbosity=2)
