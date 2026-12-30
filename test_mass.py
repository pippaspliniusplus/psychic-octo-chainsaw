# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic Garmin block topology, mountinfo, FIT import and mount regressions."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import subprocess

home=tempfile.TemporaryDirectory()
os.environ['HOME']=home.name
sys.path[:0]=['app','helper']
import mass
import watch as w
import mobile as mobile
import oecommon
import direct

sample=Path('sample.fit').read_bytes()

class MassTests(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(w.DATA,ignore_errors=True)
        w.INBOX.mkdir(parents=True)
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.sysusb=self.root/'sysbus'
        self.sysusb.mkdir()
        self.sysblock=self.root/'sysclass'
        self.sysblock.mkdir()
        self.devroot=self.root/'dev'
        self.devroot.mkdir()
        self.usb=self.root/'physical/1-1'
        self.usb.mkdir(parents=True)
        self.writeattrs(self.usb,idVendor='091e',busnum='1',devnum='4')
        self.alias=self.sysusb/'1-1'
        self.alias.symlink_to(self.usb,target_is_directory=True)
        interface=self.usb/'1-1:1.0'
        interface.mkdir()
        self.writeattrs(interface,bInterfaceClass='08')
        (self.sysusb/interface.name).symlink_to(interface,target_is_directory=True)
        disk=interface/'host0/target0:0:0/block/sda'
        disk.mkdir(parents=True)
        self.writeattrs(disk,dev='8:0')
        part=disk/'sda1'
        part.mkdir()
        self.writeattrs(part,dev='8:1',partition='1')
        # An unrelated block disk with similar name and Garmin-like directory.
        foreign=self.root/'foreign/sdb'
        foreign.mkdir(parents=True)
        self.writeattrs(foreign,dev='8:16')
        for p in (disk,part,foreign):
            (self.sysblock/p.name).symlink_to(p,target_is_directory=True)
        self.mountpoint=self.root/'Garmin storage'
        self.mountpoint.mkdir()
        self.other=self.root/'other'
        self.other.mkdir()
        self.minfo=self.root/'mountinfo'
        self.minfo.write_text('')
        self.v=mass.volumes(self.alias,self.sysblock,self.devroot,False)[0]
    def tearDown(self):
        self.temp.cleanup()
    @staticmethod
    def writeattrs(path,**values):
        for k,v in values.items():
            (path/k).write_text(v+'\n')
    def fake_mount(self,root,number='8:1',fs='vfat',opts='ro,nosuid,nodev,noexec',sub='/'):
        point=str(root).replace(' ','\\040')
        return f'40 28 {number} {sub} {point} {opts} - {fs} /dev/sda1 {opts}\n'
    def make_fit(self,root,relative='GARMIN/ACTIVITY'):
        p=root/relative
        p.mkdir(parents=True)
        (p/'run.FIT').write_bytes(sample)
        return p
    def test_device_class_and_topology(self):
        self.assertEqual(mass.interface_classes(self.alias),{'08'})
        self.assertEqual(mass.usb_device(1,4,self.sysusb),self.alias)
        self.assertEqual(self.v.node.name,'sda1')
        self.assertEqual(self.v.mm,(8,1))
        self.assertEqual(self.v.usb_address,(1,4))
        self.assertEqual([x.node.name for x in mass.volumes(self.alias,self.sysblock,self.devroot,False)],['sda1'])
        self.assertEqual(mass.volumes(self.alias,self.sysblock,self.devroot,True),[])
    def test_halium_block_node_alias(self):
        def number(node):
            return (8,1) if node==self.devroot/'block'/'sda1' else None
        with patch.object(mass,'block_number',side_effect=number):
            found=mass.volumes(self.alias,self.sysblock,self.devroot,True)
        self.assertEqual(found[0].node,self.devroot/'block'/'sda1')
    def test_superfloppy_without_partition(self):
        (self.sysblock/'sda1').unlink()
        found=mass.volumes(self.alias,self.sysblock,self.devroot,False)
        self.assertEqual([v.node.name for v in found],['sda'])
    def test_non_garmin_not_selected(self):
        self.writeattrs(self.usb,idVendor='ffff')
        self.assertEqual(mass.garmins(self.sysusb),[])
        self.assertEqual(mass.volumes(self.alias,self.sysblock,self.devroot,False),[])
    def test_mountinfo_exact_match_and_escaped_path(self):
        self.minfo.write_text(self.fake_mount(self.other,'8:16')+self.fake_mount(self.mountpoint))
        matched=mass.mounts([self.v],self.minfo)
        self.assertEqual(matched,[mass.Mounted(self.v,self.mountpoint,True)])
        # Bind mounts of a subdirectory do not count as a whole volume.
        self.minfo.write_text(self.fake_mount(self.mountpoint,sub='/GARMIN'))
        self.assertFalse(mass.mounts([self.v],self.minfo))
    def test_fuse_requires_real_block_source(self):
        self.minfo.write_text(self.fake_mount(self.mountpoint,'0:43','fuseblk'))
        with patch.object(mass,'block_number',return_value=(8,16)):
            self.assertFalse(mass.mounts([self.v],self.minfo))
        with patch.object(mass,'block_number',return_value=(8,1)):
            self.assertEqual(mass.mounts([self.v],self.minfo)[0].root,self.mountpoint)
    def test_readonly_and_existing_mount(self):
        self.minfo.write_text(self.fake_mount(self.mountpoint,opts='rw,nosuid,nodev'))
        m=mass.mounts([self.v],self.minfo)[0]
        self.assertFalse(m.readonly)
        with patch.object(mass,'volumes',return_value=[self.v]),patch.object(mass,'mounts',return_value=[m]),patch.object(mass.shutil,'which') as which:
            self.assertEqual(mass.ensure_mounted(self.alias),[m])
        # Existing read-write OS mount is reused; importer does not write.
    def test_udisks_mount_options_and_verified_result(self):
        m=mass.Mounted(self.v,self.mountpoint,True)
        done=Mock(returncode=0,stdout='IdType: vfat\n')
        with patch.object(mass,'volumes',return_value=[self.v]),patch.object(mass,'mounts',side_effect=[[],[m]]),patch.object(mass.shutil,'which',return_value='/usr/bin/udisksctl'),patch.object(mass,'udisks_type',return_value='vfat'),patch.object(mass.subprocess,'run',return_value=done) as proc:
            self.assertEqual(mass.ensure_mounted(self.alias),[m])
        cmd=proc.call_args.args[0]
        self.assertIn('ro,nosuid,nodev,noexec',cmd)
        self.assertIn('--no-user-interaction',cmd)
        self.assertIn(str(self.v.node),cmd)
    def test_no_block_no_mount_and_unverified_mount(self):
        with patch.object(mass,'volumes',return_value=[]):
            with self.assertRaisesRegex(mass.MassError,'mass-no-block'):
                mass.ensure_mounted(self.alias)
        with patch.object(mass,'volumes',return_value=[self.v]),patch.object(mass,'mounts',return_value=[]),patch.object(mass.shutil,'which',return_value=None):
            with self.assertRaisesRegex(mass.MassError,'mass-mount-required'):
                mass.ensure_mounted(self.alias)
        with patch.object(mass,'volumes',return_value=[self.v]),patch.object(mass,'mounts',side_effect=[[],[mass.Mounted(self.v,self.mountpoint,False)]]),patch.object(mass.shutil,'which',return_value='/usr/bin/udisksctl'),patch.object(mass,'udisks_type',return_value='vfat'),patch.object(mass.subprocess,'run',return_value=Mock()):
            with self.assertRaisesRegex(mass.MassError,'mass-mount-failed'):
                mass.ensure_mounted(self.alias)
    def test_readonly_activity_import_and_deduplication(self):
        activity=self.make_fit(self.mountpoint,'Primary/Garmin/Activity')
        self.make_fit(self.other)
        (activity/'broken.fit').write_bytes(b'bad')
        (activity/'external.fit').symlink_to(self.other/'GARMIN/ACTIVITY/run.FIT')
        (activity/'ignore.txt').write_bytes(sample)
        mounted=mass.Mounted(self.v,self.mountpoint,True)
        with patch.object(mass,'ensure_mounted',return_value=[mounted]),patch.object(mass,'current_volume',return_value=True):
            groups=mass.groups(self.alias)
        self.assertCountEqual([e.name for e in groups[0]],['run.FIT','broken.fit'])
        self.assertEqual(w.ingest(groups,w.copy_file),(1,1))
        self.assertEqual(w.ingest(groups,w.copy_file),(0,1))
        self.assertEqual(len(mobile.scan()['rows']),1)
        self.assertEqual((activity/'run.FIT').read_bytes(),sample)
        self.assertEqual((activity/'broken.fit').read_bytes(),b'bad')
    def test_gpsmap_66i_plural_activities_and_model(self):
        activity=self.make_fit(self.mountpoint,'Garmin/Activities')
        (activity.parent/'GarminDevice.xml').write_bytes(b'<Device xmlns="http://www.garmin.com/xmlschemas/GarminDevice/v2"><Model><Description>GPSMAP 66i</Description><SoftwareVersion>100</SoftwareVersion></Model><Id>123</Id></Device>')
        meta={'model':'Garmin'}
        mounted=mass.Mounted(self.v,self.mountpoint,True)
        with patch.object(mass,'ensure_mounted',return_value=[mounted]),patch.object(mass,'current_volume',return_value=True):
            groups=mass.groups(self.alias,meta=meta)
        self.assertEqual(meta['model'],'GPSMAP 66i')
        self.assertEqual(meta['firmware'],'1.00')
        self.assertEqual(groups[0][0].name,'run.FIT')
        self.assertEqual(w.ingest(groups,w.copy_file),(1,0))
    def test_pendinghd_activity_import_is_read_only(self):
        activity=self.make_fit(self.mountpoint,'Garmin/Activity/PendingHD')
        # Other subfolders are not searched.
        self.make_fit(self.mountpoint,'Garmin/Activity/Other')
        with patch.object(mass,'ensure_mounted',return_value=[mass.Mounted(self.v,self.mountpoint,True)]),patch.object(mass,'current_volume',return_value=True):
            groups=mass.groups(self.alias)
        entries=[e for group in groups for e in group]
        self.assertEqual(len(entries),1)
        self.assertIn('PendingHD',entries[0].store)
        self.assertEqual(w.ingest(groups,w.copy_file),(1,0))
        self.assertEqual(w.ingest(groups,w.copy_file),(0,0))
        self.assertEqual((activity/'run.FIT').read_bytes(),sample)
        self.assertEqual(len(mobile.scan()['rows']),1)

    def test_no_fit_activity_folder(self):
        with patch.object(mass,'ensure_mounted',return_value=[mass.Mounted(self.v,self.mountpoint,True)]),patch.object(mass,'current_volume',return_value=True):
            with self.assertRaisesRegex(mass.MassError,'folder'):
                mass.groups(self.alias)
    def test_fetch_requires_current_mount(self):
        import io
        path=self.make_fit(self.mountpoint)/'run.FIT'
        e=direct.Entry(path.name,len(sample),path,'mass',1)
        with patch.object(mass,'volumes',return_value=[self.v]),patch.object(mass,'mounts',return_value=[mass.Mounted(self.v,self.mountpoint,True)]):
            out=io.BytesIO()
            mass.fetch(self.alias,e,out,oecommon.read)
            self.assertEqual(out.getvalue(),sample)
        with patch.object(mass,'volumes',return_value=[]),patch.object(mass,'mounts',return_value=[]):
            with self.assertRaisesRegex(mass.MassError,'disconnected'):
                mass.fetch(self.alias,e,io.BytesIO(),oecommon.read)
    def test_worker_mass_not_mtp(self):
        device=dict(bus=1,addr=4,id='usb-1-4',stable=False,model='Garmin',serial='',transport='mass')
        activity=self.make_fit(self.mountpoint)
        entry=direct.Entry('run.FIT',len(sample),activity/'run.FIT','mass/sda1',1)
        with patch.object(w.resource,'setrlimit'),patch.object(w,'devices',return_value=[device]),patch.object(mass,'usb_device',return_value=self.alias),patch.object(mass,'groups',return_value=[[entry]]),patch.object(mass,'fetch',side_effect=lambda usb,e,out,read,expected:out.write(read(e.ref))),patch.object(w,'connect') as mtp,patch.object(w,'mounted') as gvfs:
            w.worker(device['id'],False)
        mtp.assert_not_called()
        gvfs.assert_not_called()
        self.assertEqual(len(mobile.scan()['rows']),1)
        with oecommon.database() as db:
            self.assertEqual(oecommon.get(db,'live')['backend'],'Mass storage')
            self.assertEqual(oecommon.get(db,'live')['code'],'done')

if __name__=='__main__':
    unittest.main(verbosity=2)
