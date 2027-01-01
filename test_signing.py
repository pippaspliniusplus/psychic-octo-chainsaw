# SPDX-License-Identifier: GPL-3.0-or-later
"""Signing layout, fingerprint pinning and real detached GPG authentication.
The environment has no native debsig tools; their complete integration is tested
on signing desktops with debsigs/debsig-verify and on Ubuntu Touch."""
import importlib.util
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('package_signing', pathlib.Path('package-signing.py'))
signing=importlib.util.module_from_spec(spec)
spec.loader.exec_module(signing)

def archive(parts):
    data=b'!<arch>\n'
    for name,payload in parts:
        data+=(f'{name+"/":<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(payload):<10}`\n').encode()+payload
        if len(payload)%2: data+=b'\n'
    return data

PARTS=[('debian-binary',b'2.0\n'),('_click-binary',b'0.4\n'),
       ('control.tar.gz',b'control'),('data.tar.gz',b'data')]

class Layout(unittest.TestCase):
    def test_unsigned_layout(self):
        self.assertEqual(tuple(signing.members(archive(PARTS))),signing.UNSIGNED)
    def test_signed_layout(self):
        self.assertEqual(tuple(signing.members(archive(PARTS+[('_gpgorigin',b'sig')]))),signing.SIGNED)
    def test_bad_layout(self):
        for invalid in (PARTS+[('_gpgorigin',b'')],PARTS+[('_gpgorigin',b'sig'),('_gpgorigin',b'x')],
                        PARTS+[('_gpgother',b'other')],PARTS[::-1]):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                signing.members(archive(invalid))
        with self.assertRaises(ValueError): signing.members(archive(PARTS)[:-1])
    def test_full_fingerprint_required(self):
        self.assertEqual(signing.fingerprint('a'*40),'A'*40)
        for fpr in ('A'*16,'G'*40,'A'*41,''):
            with self.assertRaises(ValueError): signing.fingerprint(fpr)

class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=pathlib.Path(self.temp.name)
        self.source=self.base/'openExpress-UT-0.52.6.zip'
        self.prefix='openExpress-UT-0.52.6/'
        self.click='openexpress.private_0.52.6_all.click'
        self.raw=archive(PARTS)
        self.fpr='A'*40
        self.calls=[]
        self.native_failure=False
        with zipfile.ZipFile(self.source,'w') as z:
            z.writestr(self.prefix+self.click,self.raw)
            z.writestr(self.prefix+'CLICK-SHA256SUMS',signing.package_sha(self.raw,self.click))
            z.writestr(self.prefix+'helper/example.py','helper code')
    def fake_run(self,*args,**kwargs):
        self.calls.append(args)
        result=subprocess.CompletedProcess(args,0,stdout=b'',stderr=b'')
        if args[0]=='gpg' and '--list-secret-keys' in args:
            result.stdout=f'sec:::::::::\nfpr:::::::::{self.fpr}:\n'
        elif args[0]=='gpg' and '--export' in args:
            result.stdout=b'public fixture'
        elif args[0]=='debsigs':
            path=pathlib.Path(args[-1])
            path.write_bytes(archive(PARTS+[('_gpgorigin',b'mocked native signature')]))
        elif args[0]=='debsig-verify':
            if self.native_failure: raise subprocess.CalledProcessError(13,args)
        elif '--detach-sign' in args:
            pathlib.Path(args[args.index('--output')+1]).write_bytes(b'mocked detached signature')
        return result
    def execute(self):
        with patch.object(signing.shutil,'which',return_value='/mock/tool'), \
             patch.object(signing,'prepare_trust',return_value=self.fpr[-16:]), \
             patch.object(signing,'run',side_effect=self.fake_run):
            signing.sign_release(self.source,self.fpr,self.base/'signed')
    def test_native_and_zip_verification_required_before_output(self):
        self.execute()
        output=self.base/'signed'
        with zipfile.ZipFile(output/self.source.name) as z:
            signed=z.read(self.prefix+self.click)
            self.assertEqual(tuple(signing.members(signed)),signing.SIGNED)
            self.assertEqual(z.read(self.prefix+'CLICK-SHA256SUMS'),signing.package_sha(signed,self.click))
            self.assertEqual(z.read(self.prefix+'helper/example.py'),b'helper code')
        self.assertEqual((output/self.click).read_bytes(),signed)
        self.assertIn('--default-key='+self.fpr+'!',next(c for c in self.calls if c[0]=='debsigs'))
        self.assertTrue(any(c[0]=='debsig-verify' for c in self.calls))
        self.assertTrue(any('--verify' in c for c in self.calls))
    def test_native_failure_does_not_publish(self):
        self.native_failure=True
        with self.assertRaises(subprocess.CalledProcessError): self.execute()
        self.assertFalse((self.base/'signed').exists())
        self.assertFalse(any('--detach-sign' in c for c in self.calls))
    def test_existing_destination_rejected(self):
        (self.base/'signed').mkdir()
        with self.assertRaises(ValueError): self.execute()
        self.assertEqual(self.calls,[])

@unittest.skipUnless(shutil.which('gpg') and pathlib.Path('/usr/share/keyrings/debian-archive-bookworm-stable.pgp').is_file(),
                     'Local distro public key fixture not available')
class PublicKeyFixture(unittest.TestCase):
    def test_real_public_key_normalization_without_agent(self):
        # A pre-existing public distro key is used only as a temporary test fixture.
        # It is never enrolled, published with the app or used to sign it.
        key=pathlib.Path('/usr/share/keyrings/debian-archive-bookworm-stable.pgp')
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            gpg=['gpg','--no-options','--homedir',tmp,'--batch','--no-autostart']
            keys=subprocess.check_output(gpg+['--with-colons','--show-keys',str(key)],text=True)
            fpr=signing.primary_fingerprints(keys)[0]
            keyid=signing.prepare_trust(key,fpr,root/'trust')
            self.assertEqual(keyid,fpr[-16:])
            self.assertEqual((root/'trust'/'keyrings'/keyid/'openexpress.gpg').read_bytes(),key.read_bytes())
            with self.assertRaises(ValueError):
                signing.prepare_trust(key,'0'*40,root/'bad')

@unittest.skipUnless(shutil.which('gpg'),'GnuPG unavailable')
class Crypto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.base=pathlib.Path(cls.temp.name)
        cls.home=cls.base/'home'; cls.home.mkdir(mode=0o700)
        cls.gpg=['gpg','--no-options','--homedir',str(cls.home),'--batch']
        # Ephemeral test-only key; never exported as a secret or used for releases.
        generated=subprocess.run(cls.gpg+['--pinentry-mode','loopback','--passphrase','','--quick-generate-key',
                     'Ephemeral openExpress CI test','rsa2048','sign','1d'], capture_output=True)
        if generated.returncode:
            cls.temp.cleanup()
            if b'agent' in generated.stderr.lower():
                raise unittest.SkipTest('GPG agent unavailable in this execution environment; run on signing computer')
            generated.check_returncode()
        cls.fpr=signing.primary_fingerprints(subprocess.check_output(
                    cls.gpg+['--with-colons','--list-keys'],text=True))[0]
        cls.pub=cls.base/'pub.gpg'; cls.pub.write_bytes(subprocess.check_output(cls.gpg+['--export',cls.fpr]))
    @classmethod
    def tearDownClass(cls):
        if shutil.which('gpgconf'): subprocess.run(['gpgconf','--homedir',str(cls.home),'--kill','gpg-agent'],capture_output=True)
        cls.temp.cleanup()
    def test_policy_pins_full_fingerprint(self):
        output=self.base/'trust'
        keyid=signing.prepare_trust(self.pub,self.fpr,output)
        self.assertEqual(keyid,self.fpr[-16:])
        policy=(output/'policies'/keyid/'openexpress.pol').read_text()
        self.assertIn(self.fpr,policy)
        self.assertIn('Type="origin"',policy)
        self.assertTrue((output/'keyrings'/keyid/'openexpress.gpg').stat().st_size)
    def test_wrong_public_key_rejected(self):
        with self.assertRaises(ValueError): signing.prepare_trust(self.pub,'0'*40,self.base/'wrong')
    def test_detached_signature_tamper(self):
        data=self.base/'test.zip'; data.write_bytes(b'complete ZIP bytes')
        sig=self.base/'test.zip.asc'
        subprocess.run(self.gpg+['--local-user',self.fpr+'!','--armor','--detach-sign','--output',str(sig),str(data)],check=True,capture_output=True)
        verify=self.gpg+['--verify',str(sig),str(data)]
        self.assertEqual(subprocess.run(verify,capture_output=True).returncode,0)
        data.write_bytes(b'tampered helper code')
        self.assertNotEqual(subprocess.run(verify,capture_output=True).returncode,0)
    def test_secret_key_not_accepted_as_public(self):
        key=self.base/'secret-test-only'
        try:
            key.write_bytes(subprocess.check_output(self.gpg+['--pinentry-mode','loopback','--passphrase','','--export-secret-keys',self.fpr]))
            with self.assertRaises(ValueError): signing.prepare_trust(key,self.fpr,self.base/'secret')
        finally: key.unlink(missing_ok=True)

if __name__=='__main__': unittest.main(verbosity=2)
