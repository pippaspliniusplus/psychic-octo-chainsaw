# SPDX-License-Identifier: GPL-3.0-or-later
"""Dependency installer regressions; no network or host package changes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,'helper')
import dependencies as d
import direct

class Provider:
    def __init__(self):
        self.items=[]
        self.initialized=True
    def fetch(self,name,dest):
        self.items.append(name)
        (dest/name).touch()

class Dependencies(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=Path(self.temp.name)
        self.triplet='aarch64-linux-gnu'
    def tearDown(self):
        self.temp.cleanup()
    def test_existing_system_preferred(self):
        with patch.object(d,'probe',return_value=(True,'')):
            values,origin=d.find_usable('usb',self.base,self.triplet)
        self.assertEqual(origin,'system')
        self.assertEqual(values['LD_LIBRARY_PATH'],'')
    def test_manual_extract_reused(self):
        legacy=self.base/'deps'
        legacy.mkdir()
        with patch.object(d,'probe',side_effect=lambda f,e: (str(legacy) in e['LD_LIBRARY_PATH'],'')):
            values,origin=d.find_usable('usb',self.base,self.triplet)
        self.assertEqual(origin,'local')
        self.assertIn(str(legacy),values['LD_LIBRARY_PATH'])
    def test_usb_download_missing_transitive_and_activation(self):
        provider=Provider()
        def probe(f,e):
            if not e['LD_LIBRARY_PATH']:
                return False,'libmtp.so.9: missing'
            stage=Path(e['LD_LIBRARY_PATH']).parents[2]
            if not (stage/'libusb-1.0-0').exists():
                return False,'libusb-1.0.so.0: cannot open shared object file'
            return True,''
        with patch.object(d,'probe',side_effect=probe):
            values=d.provision('usb',self.base,self.triplet,provider)
            reused,origin=d.find_usable('usb',self.base,self.triplet)
        self.assertEqual(provider.items,['libmtp9t64','libmtp-common','libusb-1.0-0'])
        self.assertEqual(reused,values)
        self.assertEqual(origin,'local')
        self.assertNotIn('.staging-',values['LD_LIBRARY_PATH'])
        d.write_env('usb',self.base,values)
        self.assertIn('LD_LIBRARY_PATH="'+values['LD_LIBRARY_PATH']+'"',(self.base/'usb.env').read_text())
        self.assertEqual((self.base/'usb.env').stat().st_mode & 0o777,0o600)
    def test_failed_stage_never_activated(self):
        provider=Provider()
        with patch.object(d,'probe',return_value=(False,'libc.so.6: version not found')):
            with self.assertRaises(RuntimeError):
                d.provision('usb',self.base,self.triplet,provider)
        self.assertEqual(list((self.base/'deps-managed').iterdir()),[])
        self.assertFalse((self.base/'usb.env').exists())
        self.assertNotIn('libc6',provider.items)
    def test_ble_existing_dbus_only_download_gi(self):
        provider=Provider()
        def probe(f,e):
            if f=='dbus':
                return True,''
            root=Path(e['LD_LIBRARY_PATH']).parents[2]
            return ((root/'python3-gi').exists(), 'No module named gi')
        with patch.object(d.sys,'version_info',(3,12,0)),patch.object(d,'probe',side_effect=probe):
            d.provision('ble',self.base,self.triplet,provider)
        self.assertEqual(provider.items,['python3-gi','gir1.2-glib-2.0','gir1.2-girepository-2.0'])
    def test_offline_never_downloads(self):
        with patch.object(d,'arch_info',return_value=('arm64',self.triplet)),patch.object(d,'probe',return_value=(False,'missing')),patch.object(d,'provision') as install,patch.object(d.os,'getuid',return_value=1000):
            self.assertFalse(d.configure(self.base,offline=True))
            self.assertFalse(d.configure(self.base,check=True))
            install.assert_not_called()
        self.assertIn('LD_LIBRARY_PATH=""',(self.base/'usb.env').read_text())
    def test_isolated_apt_sources(self):
        keyring=self.base/'test-keyring.gpg'
        keyring.touch()
        work=self.base/'apt'
        work.mkdir()
        with patch.object(d,'noble',return_value=True),patch.object(d,'KEYRING',keyring),patch.object(d.subprocess,'run') as command:
            p=d.UbuntuPackages('arm64',work)
            p.initialize()
        self.assertTrue(p.initialized)
        command.assert_called_once()
        self.assertEqual(command.call_args.args[0],['apt-get','update'])
        env=command.call_args.kwargs['env']
        self.assertEqual(env['APT_CONFIG'],str(work/'apt.conf'))
        sources=(work/'sources.list').read_text()
        self.assertIn('signed-by='+str(keyring),sources)
        self.assertIn('https://ports.ubuntu.com/ubuntu-ports noble-security main',sources)
        config=(work/'apt.conf').read_text()
        self.assertIn('Acquire::AllowInsecureRepositories "false";',config)
        self.assertIn('APT::Get::AllowUnauthenticated "false";',config)
        self.assertIn('Dir::State::lists "'+str(work/'lists')+'"',config)
    def test_fail_without_signed_keyring(self):
        work=self.base/'apt'
        work.mkdir()
        with patch.object(d,'noble',return_value=True),patch.object(d,'KEYRING',self.base/'missing'),patch.object(d.subprocess,'run') as call:
            with self.assertRaisesRegex(RuntimeError,'keyring'):
                d.UbuntuPackages('arm64',work).initialize()
            call.assert_not_called()
    def test_package_identity_check(self):
        # Mock only the downloader; dpkg-deb performs real inspection and extraction.
        work=self.base/'apt'
        (work/'packages').mkdir(parents=True)
        dst=self.base/'output'
        dst.mkdir()
        p=d.UbuntuPackages('arm64',work)
        p.initialized=True
        p.env={}
        real_run=subprocess.run
        def fetch(cmd,**kwargs):
            if cmd[:2]==['apt-get','download']:
                # Deliberately produce a package of the wrong architecture.
                pkgdir=Path(kwargs['cwd'])/'sample'
                (pkgdir/'DEBIAN').mkdir(parents=True)
                (pkgdir/'DEBIAN/control').write_text('Package: libmtp9t64\nVersion: 1.0\nArchitecture: amd64\nMaintainer: Test <test@example.invalid>\nDescription: Synthetic test package\n')
                real_run(['dpkg-deb','--build',str(pkgdir),str(pkgdir.parent/'sample.deb')],check=True,capture_output=True)
            else:
                return real_run(cmd,**kwargs)
        with patch.object(d.subprocess,'run',side_effect=fetch):
            with self.assertRaisesRegex(RuntimeError,'architecture mismatch'):
                p.fetch('libmtp9t64',dst)
        self.assertFalse(list(dst.iterdir()))
    def test_missing_direct_library_explicit(self):
        with patch.object(direct.c,'CDLL',side_effect=OSError('missing')):
            with self.assertRaisesRegex(RuntimeError,'missing-mtp'):
                with direct.connect(1,2):
                    self.fail('unexpected connection')

if __name__=='__main__':
    unittest.main(verbosity=2)
