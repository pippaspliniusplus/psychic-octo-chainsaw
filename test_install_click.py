# SPDX-License-Identifier: GPL-3.0-or-later
"""Mocked Click/user-session integration: no host installation or root changes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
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
elif cmd=='python3':
    if len(args)>1 and args[1]=='prepare-trust':
        if os.environ.get('MOCK_TRUST_FAIL'): sys.exit(1)
        keyid=args[3][-16:]
        dest=Path(args[4])
        (dest/'keyrings'/keyid).mkdir(parents=True)
        (dest/'keyrings'/keyid/'openexpress.gpg').write_bytes(b'public fixture')
        print(keyid)
    else:
        os.execv(sys.executable,[sys.executable,*args])
elif cmd=='unshare':
    # The mock never changes the host mount namespace. Validate the boundary
    # and simulate the two native operations in order.
    if args[:5]!=['--mount','--propagation','private','/bin/bash','-s'] or args[5]!='--': sys.exit(93)
    payload=sys.stdin.read()
    for part in ('mount -o bind,ro', 'debsig-verify --verbose "$package"', 'click install --user="$user" "$package"', 'Staged public key fingerprint mismatch', 'Mount propagation is not private'):
        if part not in payload: sys.exit(94)
    if '--allow-unauthenticated' in payload: sys.exit(95)
    pkg,trust,user,sha,fpr,ns=args[6:]
    if not (Path(trust)/'keyrings'/fpr[-16:]/'openexpress.gpg').is_file(): sys.exit(96)
    if not ns.startswith('mnt:['): sys.exit(97)
    import subprocess
    r=subprocess.run(['debsig-verify','--verbose',pkg])
    if r.returncode: sys.exit(r.returncode)
    print('Native Click signature verified using private temporary trust.')
    os.execvp('click',['click','install','--user='+user,pkg])
elif cmd=='debsig-verify':
    sys.exit(1 if os.environ.get('MOCK_SIGNATURE_FAIL') else 0)
elif cmd=='click':
    if args[:2]==['framework','list']: print('ubuntu-touch-24.04-1.x')
    elif args[0]=='info':
        if args[1]=='openexpress.private' and not (root/'registered').exists(): sys.exit(1)
        print(json.dumps({'name':'openexpress.private','version':(root/'registered').read_text() if args[1]=='openexpress.private' else '0.52.11'}))
    elif args[0]=='install':
        if os.environ.get('MOCK_INSTALL_FAIL'): sys.exit(12)
        if not os.environ.get('MOCK_REGISTER_FIX'): (root/'registered').write_text('0.52.11')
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
        for cmd in ('id','busctl','sudo','click','debsig-verify','unshare','python3'):
            f=self.bin/cmd;f.write_text(MOCK.replace('#!/usr/bin/env python3','#!'+sys.executable,1));f.chmod(0o755)
        installed=self.root/'installed';installed.mkdir()
        for name in ('Main.qml','mobile.py'): (installed/name).touch()
        self.pkg=self.root/'openexpress.private_0.52.11_all.click';self.write_click()
        self.pub=self.root/'public.gpg';self.pub.write_bytes(b'public fixture')
        self.fpr='0123456789ABCDEF0123456789ABCDEF01234567'
        self.env=dict(os.environ,PATH=str(self.bin)+':'+os.environ['PATH'],MOCK_DIR=str(self.root),DBUS_SESSION_BUS_ADDRESS='unix:path=/mock/bus',XDG_RUNTIME_DIR='/mock/runtime')
    def write_click(self, signed=False):
        members=[('debian-binary',b'2.0\n'),('_click-binary',b'0.4\n'),('control.tar.gz',b'fake control'),('data.tar.gz',b'fake data')]
        if signed: members.append(('_gpgorigin',b'fake signature'))
        payload=b'!<arch>\n'
        for name,data in members:
            payload+=(f'{name+"/":<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n').encode()+data
            if len(data)%2: payload+=b'\n'
        self.pkg.write_bytes(payload)
        (self.root/'CLICK-SHA256SUMS').write_text(hashlib.sha256(payload).hexdigest()+'  '+self.pkg.name+'\n')
    def run_install(self,allow_unsigned=True,extra=None,**flags):
        opts=(['--allow-unsigned'] if allow_unsigned else [])+(extra or [])
        result=subprocess.run(['bash',str(SCRIPT),str(self.pkg),*opts],env=dict(self.env,**flags),text=True,capture_output=True)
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
        self.assertIn('--allow-unauthenticated',install)
        self.assertIn('Registered and verified',r.stdout)
    def test_registration_repair_and_original_warnings(self):
        r,calls=self.run_install(MOCK_REGISTER_FIX='1',MOCK_WARN='1')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn(['click','register','--user=phablet','openexpress.private','0.52.11'],calls)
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
    def test_unsigned_requires_explicit_development_opt_in(self):
        r,calls=self.run_install(allow_unsigned=False)
        self.assertNotEqual(r.returncode,0)
        self.assertIn('Unsigned development Click',r.stderr)
        self.assertFalse(any(x[0]=='sudo' for x in calls))
    def test_signed_click_never_uses_unauthenticated(self):
        self.write_click(signed=True)
        for allow_unsigned in (False,True):
            with self.subTest(allow_unsigned=allow_unsigned):
                (self.root/'calls').unlink(missing_ok=True)
                r,calls=self.run_install(allow_unsigned=allow_unsigned)
                self.assertEqual(r.returncode,0,r.stderr)
                install=next(x for x in calls if x[:2]==['sudo','env'])
                self.assertNotIn('--allow-unauthenticated',install)
                self.assertTrue(any(x[0]=='debsig-verify' for x in calls))
                self.assertIn('Native Click signature verified',r.stdout)
    def test_bad_signed_click_does_not_downgrade(self):
        self.write_click(signed=True)
        r,calls=self.run_install(MOCK_SIGNATURE_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertIn('Native signature verification failed',r.stderr)
        self.assertFalse(any(x[0]=='sudo' for x in calls))
    def temporary(self,**flags):
        return self.run_install(allow_unsigned=False,extra=['--temporary-trust',str(self.pub),self.fpr],**flags)
    def test_temporary_requires_signed_click(self):
        r,calls=self.temporary()
        self.assertNotEqual(r.returncode,0)
        self.assertIn('Temporary trust requires a signed Click',r.stderr)
        self.assertFalse(any(c[0]=='sudo' for c in calls))
    def test_temporary_rejects_bad_fingerprint_and_unsigned_opt_in(self):
        self.write_click(signed=True)
        for opts,allow in ((['--temporary-trust',str(self.pub),'A'*16],False),
                           (['--temporary-trust',str(self.pub),self.fpr],True)):
            r,calls=self.run_install(allow_unsigned=allow,extra=opts)
            self.assertNotEqual(r.returncode,0)
            self.assertFalse(any(c[0]=='sudo' for c in calls))
    def test_temporary_validates_key_before_privilege(self):
        self.write_click(signed=True)
        r,calls=self.temporary(MOCK_TRUST_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(any(c[0]=='sudo' for c in calls))
    def test_temporary_verifies_before_click_with_no_bypass(self):
        self.write_click(signed=True)
        r,calls=self.temporary()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        call=next(c for c in calls if c[0]=='unshare')
        self.assertEqual(call[1:4],['--mount','--propagation','private'])
        verify=next(i for i,c in enumerate(calls) if c[0]=='debsig-verify')
        install=next(i for i,c in enumerate(calls) if c[:2]==['click','install'])
        self.assertLess(verify,install)
        self.assertNotIn('--allow-unauthenticated',calls[install])
        self.assertIn('Registered and verified',r.stdout)
    def test_temporary_bad_signature_no_install(self):
        self.write_click(signed=True)
        r,calls=self.temporary(MOCK_SIGNATURE_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(any(c[:2]==['click','install'] for c in calls))
    def test_temporary_bus_failure_no_privilege(self):
        self.write_click(signed=True)
        r,calls=self.temporary(MOCK_BUS_FAIL='1')
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(any(c[0]=='sudo' for c in calls))
    def test_malformed_signature_layout_with_updated_checksum_fails(self):
        self.pkg.write_bytes(b'not an ar file')
        (self.root/'CLICK-SHA256SUMS').write_text(hashlib.sha256(self.pkg.read_bytes()).hexdigest()+'  '+self.pkg.name+'\n')
        r,calls=self.run_install()
        self.assertNotEqual(r.returncode,0)
        self.assertIn('Invalid Click signature layout',r.stderr)
        self.assertFalse(any(x[0]=='sudo' for x in calls))
if __name__=='__main__': unittest.main(verbosity=2)
