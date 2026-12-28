# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic GPSMAP 66i transfer and queue regressions (no actual USB device)."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=['app','helper']
import gpx
import gpx_usb as usb
import mass
from oecommon import database,get,put

GPX=b'''<?xml version="1.0" encoding="UTF-8"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test">
<wpt lat="49.0" lon="8.4"><name>Test waypoint</name></wpt>
<rte><name>Test route</name><rtept lat="49.1" lon="8.5"/></rte>
<trk><name>Test track</name><trkseg><trkpt lat="49.1" lon="8.5"/></trkseg></trk></gpx>'''
XML=b'<Device xmlns="http://www.garmin.com/xmlschemas/GarminDevice/v2"><Model><Description>GPSMAP 66i</Description><SoftwareVersion>100</SoftwareVersion></Model><Id>123</Id></Device>'

class GPXTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.downloads=self.root/'Downloads'
        self.device=self.root/'gps'
        self.folder=self.device/'Garmin'/'GPX'
        self.folder.mkdir(parents=True)
        (self.folder.parent/'GarminDevice.xml').write_bytes(XML)
        self.v=mass.Volume(Path('/dev/mock'),self.root/'sys',(8,1),1,(1,4))
        self.mount=mass.Mounted(self.v,self.device,False)
        self.outgoing,self.incoming=usb.folders(self.downloads)
        self.job=dict(id='test',action='pull',device='gps',bus=1,addr=4)
        self.data=self.root/'db'
    def patches(self,mounts=None):
        from contextlib import ExitStack
        stack=ExitStack()
        selected=[self.mount] if mounts is None else mounts
        stack.enter_context(patch.object(mass,'volumes',return_value=[m.volume for m in selected]))
        stack.enter_context(patch.object(mass,'mounts',return_value=selected))
        stack.enter_context(patch.object(mass,'ensure_mounted',return_value=selected))
        return stack
    def push_job(self,name='ride.gpx',raw=GPX):
        (self.outgoing/name).write_bytes(raw)
        item=next(f for f in usb.staged(self.downloads) if f['name']==name)
        return dict(self.job,action='push',file_token=item['token'])
    def test_validate(self):
        self.assertEqual(gpx.inspect(GPX),dict(tracks=1,routes=1,waypoints=1))
        self.assertEqual(gpx.inspect(GPX.replace(b'1/1',b'1/0').replace(b'version="1.1"',b'version="1.0"'))['tracks'],1)
        for raw in (b'<gpx/>',b'<!DOCTYPE gpx [<!ENTITY x "a">]>'+GPX,GPX.replace(b'49.0',b'91'),GPX[:-10],GPX.replace(b'8.4',b'nan'),GPX.decode().encode('utf-16')):
            with self.assertRaises(ValueError):gpx.inspect(raw)
    def test_pull_archive_current_duplicate_and_rejection(self):
        archive=self.folder/'Archive';archive.mkdir()
        (archive/'old.GPX').write_bytes(GPX)
        (self.folder/'Current.gpx').write_bytes(GPX.replace(b'Test track',b'Current track'))
        (self.folder/'invalid.gpx').write_bytes(b'invalid')
        (self.root/'foreign.gpx').write_bytes(GPX)
        (self.folder/'external.gpx').symlink_to(self.root/'foreign.gpx')
        with self.patches():
            result=usb.transfer(self.job,None,self.downloads)
            self.assertEqual((result['added'],result['failed'],result['tracks']),(2,1,2))
            self.assertEqual(usb.transfer(self.job,None,self.downloads)['skipped'],2)
        self.assertEqual((self.incoming/'old.gpx').read_bytes(),GPX)
        self.assertEqual(len(list(self.incoming.glob('*.gpx'))),2)
        self.assertTrue((archive/'old.GPX').exists())
    def test_push_unique_unchanged_and_collision(self):
        job=self.push_job()
        (self.folder/'RIDE.GPX').write_bytes(GPX.replace(b'Test track',b'existing'))
        with self.patches():
            result=usb.transfer(job,None,self.downloads)
            self.assertEqual(result['file'],'ride-1.gpx')
            self.assertEqual(usb.transfer(job,None,self.downloads)['skipped'],1)
        self.assertEqual((self.folder/'ride-1.gpx').read_bytes(),GPX)
        self.assertIn(b'existing',(self.folder/'RIDE.GPX').read_bytes())
        self.assertFalse(list(self.folder.glob('*.tmp')))
    def test_readonly_and_identity(self):
        job=self.push_job()
        with self.patches([mass.Mounted(self.v,self.device,True)]):
            with self.assertRaisesRegex(ValueError,'read-only'):usb.transfer(job,None,self.downloads)
        (self.folder.parent/'GarminDevice.xml').write_bytes(XML.replace(b'66i',b'67i'))
        with self.patches():
            with self.assertRaisesRegex(ValueError,'model'):usb.transfer(job,None,self.downloads)
        self.assertEqual(list(self.folder.iterdir()),[])
    def test_ambiguous_and_internal_preferred(self):
        job=self.push_job()
        sd=self.root/'sd';(sd/'Garmin'/'GPX').mkdir(parents=True)
        sv=mass.Volume(Path('/dev/card'),self.root/'sd-sys',(8,2),1,(1,4))
        sm=mass.Mounted(sv,sd,False)
        with self.patches([sm,self.mount]):
            self.assertEqual(usb.transfer(job,None,self.downloads)['added'],1)
            (sd/'Garmin'/'GarminDevice.xml').write_bytes(XML)
            with self.assertRaisesRegex(ValueError,'ambiguous'):usb.transfer(job,None,self.downloads)
        self.assertEqual(list((sd/'Garmin'/'GPX').iterdir()),[])
    def test_changed_invalid_and_disconnect(self):
        job=self.push_job()
        (self.outgoing/'ride.gpx').write_bytes(GPX+b' ')
        with self.patches():
            with self.assertRaisesRegex(ValueError,'changed'):usb.transfer(job,None,self.downloads)
        job=self.push_job('bad.gpx',b'not gpx')
        with self.patches():
            with self.assertRaisesRegex(ValueError,'invalid-gpx'):usb.transfer(job,None,self.downloads)
        with self.patches([]):
            with self.assertRaisesRegex(ValueError,'disconnected'):usb.transfer(job,None,self.downloads)
        self.assertFalse(list(self.folder.iterdir()))
    def test_atomic_cleanup_before_publish(self):
        checks=iter([None,ValueError('disconnected')])
        def check():
            error=next(checks)
            if error:raise error
        with self.assertRaisesRegex(ValueError,'disconnected'):
            usb.atomic_device_copy(self.folder,'test.gpx',GPX,check)
        self.assertFalse(list(self.folder.iterdir()))
    def test_staging_rejects_symlink(self):
        (self.root/'outside.gpx').write_bytes(GPX)
        (self.outgoing/'linked.gpx').symlink_to(self.root/'outside.gpx')
        self.assertEqual(usb.staged(self.downloads),[])
    def test_request_claim_restart_and_device_binding(self):
        device=dict(id='gps',bus=1,addr=4,transport='mass')
        with database(self.data) as db:
            put(db,'live',dict(device,heartbeat=time.time(),code='ready'))
            put(db,'gpx_heartbeat',time.time())
            put(db,'gpx_files',[])
        self.assertFalse(gpx.request(self.data,'push','gps','a'*64)['ok'])
        self.assertTrue(gpx.request(self.data,'pull','gps')['ok'])
        self.assertFalse(gpx.request(self.data,'pull','gps')['ok'])
        with database(self.data) as db:
            self.assertIsNone(gpx.claim(db,dict(device,addr=5)))
            self.assertEqual(get(db,'gpx_last')['error'],'disconnected')
        self.assertTrue(gpx.request(self.data,'pull','gps')['ok'])
        with database(self.data) as db:
            job=gpx.claim(db,device)
            self.assertEqual(job['code'],'running')
            gpx.reset(db)
            self.assertEqual(get(db,'gpx_last')['error'],'interrupted')
            self.assertIsNone(gpx.claim(db,device))
    def test_source_packaging_and_ui(self):
        self.assertIn('helper/gpx_usb.py',Path('install-adb.sh').read_text())
        self.assertIn('helper/gpx_usb.py',Path('install-helper.sh').read_text())
        self.assertIn('mobile.request_gpx',Path('app/Main.qml').read_text())
        self.assertIn('gpx_send',Path('app/Main.qml').read_text())

if __name__=='__main__':unittest.main(verbosity=2)
