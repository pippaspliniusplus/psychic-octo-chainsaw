# SPDX-License-Identifier: GPL-3.0-or-later
"""Signing layout, fingerprint pinning and real detached GPG authentication.
The environment has no native debsig tools; their complete integration is tested
on signing desktops with ar/debsig-verify and on Ubuntu Touch."""
import importlib.util
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
import os
import json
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

def assert_policy(test, path, fpr):
    # Literal expected namespace rather than reading the implementation constant:
    # Ubuntu Noble debsig-verify 0.29 rejects the obsolete HTTP URI.
    ns='https://www.debian.org/debsig/1.0/'
    root=ET.parse(path).getroot()
    test.assertEqual(root.tag,f'{{{ns}}}Policy')
    test.assertIn(f'<!DOCTYPE Policy SYSTEM "{ns}policy.dtd">',path.read_text())
    test.assertIn(fpr,path.read_text())
    keyid=fpr[-16:]
    origin=root.find(f'{{{ns}}}Origin')
    test.assertEqual(origin.attrib['id'],keyid)
    test.assertEqual(origin.attrib['Name'],'openExpress-UT')
    for section in ('Selection','Verification'):
        rule=root.find(f'{{{ns}}}{section}/{{{ns}}}Required')
        test.assertEqual(rule.attrib,{'Type':'origin','File':'openexpress.gpg','id':keyid})
    test.assertEqual(root.find(f'{{{ns}}}Verification').attrib['MinOptional'],'0')

class Layout(unittest.TestCase):
    def test_unsigned_layout(self):
        self.assertEqual(tuple(signing.members(archive(PARTS))),signing.UNSIGNED)
    def test_signed_layout(self):
        self.assertEqual(tuple(signing.members(archive(PARTS+[('_gpgorigin',b'sig')]))),signing.SIGNED)
    def test_origin_payload_excludes_click_marker_and_headers(self):
        parts=signing.members(archive(PARTS))
        self.assertEqual(signing.origin_payload(parts),b'2.0\ncontroldata')
        parts['_gpgorigin']=b'signature'
        self.assertEqual(signing.origin_payload(parts),b'2.0\ncontroldata')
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
        self.source=self.base/'openExpress-UT-0.52.11.zip'
        self.prefix='openExpress-UT-0.52.11/'
        self.click='openexpress.private_0.52.11_all.click'
        self.raw=archive(PARTS)
        self.fpr='0123456789ABCDEF0123456789ABCDEF01234567'
        self.calls=[]
        self.native_failure=False
        self.origin_verification_failure=False
        self.zip_verification_failure=False
        self.tamper_append=False
        self.pin_calls=[]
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
        elif args[0]=='ar':
            self.assertEqual(args[1],'rD')
            path=pathlib.Path(args[2])
            signature=pathlib.Path(args[3])
            self.assertEqual(signature.name,'_gpgorigin')
            self.assertEqual(signature.read_bytes(),b'mocked native signature')
            parts=PARTS[:-1]+[('data.tar.gz',b'changed')] if self.tamper_append else PARTS
            path.write_bytes(archive(parts+[('_gpgorigin',signature.read_bytes())]))
        elif args[0]=='debsig-verify':
            # Exercise the actual policy generator, not a mock policy.
            pol=pathlib.Path(args[args.index('--policies-dir')+1])/self.fpr[-16:]/'openexpress.pol'
            assert_policy(self,pol,self.fpr)
            keyring=pathlib.Path(args[args.index('--keyrings-dir')+1])/self.fpr[-16:]/'openexpress.gpg'
            self.assertEqual(keyring.read_bytes(),b'public fixture')
            if self.native_failure: raise subprocess.CalledProcessError(12,args)
        elif args[0]=='gpgv':
            keyring=pathlib.Path(args[args.index('--keyring')+1])
            self.assertEqual(keyring.read_bytes(),b'public fixture')
            self.assertEqual(keyring.parent.name,self.fpr[-16:])
            if pathlib.Path(args[-2]).name=='_gpgorigin':
                self.assertEqual(pathlib.Path(args[-2]).read_bytes(),b'mocked native signature')
                self.assertEqual(pathlib.Path(args[-1]).read_bytes(),b'2.0\ncontroldata')
                if self.origin_verification_failure: raise subprocess.CalledProcessError(1,args)
            elif self.zip_verification_failure: raise subprocess.CalledProcessError(1,args)
        elif '--detach-sign' in args:
            self.assertIn('--pinentry-mode',args)
            self.assertEqual(args[args.index('--pinentry-mode')+1],'loopback')
            self.assertEqual(args[args.index('--local-user')+1],self.fpr+'!')
            path=pathlib.Path(args[args.index('--output')+1])
            if path.name=='_gpgorigin':
                self.assertIn('--no-armor',args)
                self.assertEqual(pathlib.Path(args[-1]).read_bytes(),b'2.0\ncontroldata')
                path.write_bytes(b'mocked native signature')
            else:
                self.assertIn('--armor',args)
                path.write_bytes(b'mocked detached signature')
        return result
    def fake_public_key(self,key_file,expected,dest):
        self.pin_calls.append(expected)
        self.assertEqual(expected,self.fpr)
        dest.write_bytes(key_file.read_bytes())
    def execute(self):
        with patch.object(signing.shutil,'which',return_value='/mock/tool'), \
             patch.object(signing,'gpg_public',side_effect=self.fake_public_key), \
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
        self.assertFalse(any(c[0]=='debsigs' for c in self.calls))
        self.assertEqual(len([c for c in self.calls if c[0]=='gpgv']),2)
        self.assertLess(next(i for i,c in enumerate(self.calls) if c[0]=='gpgv'),
                        next(i for i,c in enumerate(self.calls) if c[0]=='debsig-verify'))
        self.assertTrue(any(c[0]=='debsig-verify' for c in self.calls))
        self.assertTrue(any(c[0]=='gpgv' for c in self.calls))
        self.assertEqual(self.pin_calls,[self.fpr])
    def test_native_failure_does_not_publish(self):
        self.native_failure=True
        with self.assertRaises(subprocess.CalledProcessError): self.execute()
        self.assertFalse((self.base/'signed').exists())
        self.assertEqual(len([c for c in self.calls if '--detach-sign' in c]),1)
        self.assertEqual(len([c for c in self.calls if c[0]=='debsig-verify']),2)
        debug=next(c for c in self.calls if c[0]=='debsig-verify' and '--debug' in c)
        self.assertNotIn('--verbose',debug)
    def test_origin_verification_failure_no_release(self):
        self.origin_verification_failure=True
        with self.assertRaises(subprocess.CalledProcessError): self.execute()
        self.assertFalse((self.base/'signed').exists())
        self.assertFalse(any(c[0]=='debsig-verify' for c in self.calls))
    def test_modified_payload_rejected_before_verification(self):
        self.tamper_append=True
        with self.assertRaises(ValueError): self.execute()
        self.assertFalse((self.base/'signed').exists())
        self.assertFalse(any(c[0]=='gpgv' for c in self.calls))
    def test_detached_zip_failure_no_release(self):
        self.zip_verification_failure=True
        with self.assertRaises(subprocess.CalledProcessError): self.execute()
        self.assertFalse((self.base/'signed').exists())
        self.assertTrue(any(c[0]=='gpgv' for c in self.calls))
    def test_existing_destination_rejected(self):
        (self.base/'signed').mkdir()
        with self.assertRaises(ValueError): self.execute()
        self.assertEqual(self.calls,[])

class PhoneWrapper(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=pathlib.Path(temp.name)
        self.downloads=self.home/'Downloads'; self.downloads.mkdir()
        self.folder=self.downloads/'extracted release'; self.folder.mkdir()
        for name in ('sign-phone.sh','package-signing.py'):
            shutil.copyfile(name,self.folder/name)
        (self.downloads/'openExpress-UT-0.52.11.zip').touch()
        bin=self.home/'bin';bin.mkdir()
        launcher=bin/'libertine-launch'
        launcher.write_text('#!/usr/bin/env python3\nimport os,sys,json\nopen(os.path.join(os.environ["HOME"],"launch.json"),"w").write(json.dumps({"args":sys.argv[1:],"display":os.environ.get("DISPLAY")}))\n')
        launcher.chmod(0o755)
        self.env=dict(os.environ,HOME=str(self.home),PATH=str(bin)+':'+os.environ['PATH'])
        self.fpr='0123456789ABCDEF0123456789ABCDEF01234567'
    def invoke(self,container='noble-2',fpr=None):
        return subprocess.run(['bash',str(self.folder/'sign-phone.sh'),container,fpr or self.fpr],
                              env=self.env,capture_output=True,text=True)
    def test_native_launches_exact_container_and_fingerprint(self):
        r=self.invoke()
        self.assertEqual(r.returncode,0,r.stderr)
        launch=json.loads((self.home/'launch.json').read_text())
        self.assertEqual(launch['display'],'')
        self.assertEqual(launch['args'][:4],['-i','noble-2','/bin/bash','-c'])
        self.assertEqual(launch['args'][-4:],['bash','extracted release/package-signing.py','0.52.11',self.fpr])
    def test_no_unsafe_container_or_short_fingerprint(self):
        self.assertNotEqual(self.invoke(container='noble;false').returncode,0)
        self.assertNotEqual(self.invoke(fpr='A'*16).returncode,0)
        self.assertFalse((self.home/'launch.json').exists())
    def test_does_not_replace_signed_archive(self):
        (self.downloads/'signed-0.52.11').mkdir()
        self.assertNotEqual(self.invoke().returncode,0)
        self.assertFalse((self.home/'launch.json').exists())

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
            assert_policy(self,root/'trust'/'policies'/keyid/'openexpress.pol',fpr)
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
        assert_policy(self,output/'policies'/keyid/'openexpress.pol',self.fpr)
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
    @unittest.skipUnless(all(shutil.which(x) for x in ('ar','debsig-verify','gpgv')),
                         'Native debsig and gpgv tools unavailable')
    def test_native_signed_release_and_tamper(self):
        # Real integration test on hosts with the native verifier and a working
        # GPG agent; this never enrolls a trust key or modifies the OS.
        source=self.base/'openExpress-UT-0.52.11.zip'
        prefix='openExpress-UT-0.52.11/'
        name='openexpress.private_0.52.11_all.click'
        data=archive(PARTS)
        with zipfile.ZipFile(source,'w') as z:
            z.writestr(prefix+name,data)
            z.writestr(prefix+'CLICK-SHA256SUMS',signing.package_sha(data,name))
            z.writestr(prefix+'helper/example.py','test only')
        output=self.base/'native-signed'
        with patch.dict(os.environ,{'GNUPGHOME':str(self.home)}):
            signing.sign_release(source,self.fpr,output)
        self.assertTrue((output/(source.name+'.asc')).is_file())
        trust=self.base/'native-trust'
        signing.prepare_trust(self.pub,self.fpr,trust)
        signed=signing.members((output/name).read_bytes())
        signed['data.tar.gz']+=b'tampered payload'
        altered=self.base/'altered.click'; altered.write_bytes(archive(signed.items()))
        result=subprocess.run(['debsig-verify','--policies-dir',str(trust/'policies'),
                               '--keyrings-dir',str(trust/'keyrings'),str(altered)],capture_output=True)
        self.assertNotEqual(result.returncode,0)

    def test_secret_key_not_accepted_as_public(self):
        key=self.base/'secret-test-only'
        try:
            key.write_bytes(subprocess.check_output(self.gpg+['--pinentry-mode','loopback','--passphrase','','--export-secret-keys',self.fpr]))
            with self.assertRaises(ValueError): signing.prepare_trust(key,self.fpr,self.base/'secret')
        finally: key.unlink(missing_ok=True)

if __name__=='__main__': unittest.main(verbosity=2)
