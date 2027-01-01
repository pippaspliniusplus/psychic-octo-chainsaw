# SPDX-License-Identifier: GPL-3.0-or-later
"""Persistent count refresh: preserve the tested 0.51.3 behavior and startup."""
import json
import os
import struct
import unittest
from unittest.mock import patch
from test_v051 import Source,item
import notifications as n
import mobile, diagnostics, oecommon

class Recovery(unittest.TestCase):
    def setUp(self):
        self.now=100;self.source=Source();self.source.rows=[]
        self.monitor=n.NotificationMonitor(lambda:self.source,clock=lambda:self.now,autostart=False)
        self.monitor.sample()
    def mirror(self,enable=False):
        with patch.dict(os.environ,OPENEXPRESS_COUNTER_REFRESH='1' if enable else '0'):
            self.m=n.NotificationMirror(self.monitor,lambda:True)
        self.m.subscribe(True)
        self.assertIsNone(self.m.next_update())
    def advance(self,seconds,rows=None):
        self.now+=seconds
        if rows is not None:self.source.rows=rows
        self.monitor.sample()
    def packet(self):
        return struct.unpack('<BBBBIB',self.m.next_update())
    def test_explicit_off_no_refresh_no_new_status_fields(self):
        self.mirror()
        self.advance(1,[item()]);token=self.packet()[4]
        self.advance(10);self.assertIsNone(self.m.next_update())
        self.advance(10,[]);self.assertEqual(self.packet()[:5],(2,1,12,0,token))
        self.assertNotIn('notification_update_events',self.m.status())
    def test_default_on_after_restart_without_environment(self):
        with patch.dict(os.environ):
            os.environ.pop('OPENEXPRESS_COUNTER_REFRESH',None)
            self.m=n.NotificationMirror(self.monitor,lambda:True)
            self.assertTrue(self.m.count_refresh_enabled)
            self.m.subscribe(True)
            self.assertIsNone(self.m.next_update())
            self.advance(1,[item()]);token=self.packet()[4]
            self.advance(9);self.assertIsNone(self.m.next_update())
            self.advance(1);self.assertEqual(self.packet()[:5],(1,1,12,1,token))
            self.advance(5);self.assertIsNone(self.m.next_update())
            # Fresh helper: no systemd session environment required.
            self.m=n.NotificationMirror(self.monitor,lambda:True)
            self.assertTrue(self.m.count_refresh_enabled)
            self.m.subscribe(True)
            self.assertEqual(self.packet()[:5],(0,1,12,1,token))
            self.advance(10);self.assertEqual(self.packet()[:5],(1,1,12,1,token))
            self.assertIsNone(self.m.next_update())
    def test_opt_in_once_quiet_and_dismiss_immediate(self):
        self.mirror(True)
        self.advance(1,[item()]);token=self.packet()[4]
        self.advance(9);self.assertIsNone(self.m.next_update())
        self.advance(1);self.assertEqual(self.packet()[:5],(1,1,12,1,token))
        self.advance(15);self.assertIsNone(self.m.next_update())
        self.advance(1,[]);self.assertEqual(self.packet()[:5],(2,1,12,0,token))
        self.advance(15);self.assertIsNone(self.m.next_update())
    def test_no_late_or_stale_reassert(self):
        self.mirror(True)
        self.advance(1,[item()]);self.packet()
        self.source.fail=True;self.advance(12);self.assertIsNone(self.m.next_update())
        self.source.fail=False;self.advance(4);self.assertIsNone(self.m.next_update())
    def test_app_state_with_old_experimental_timeline(self):
        # A previous build may have left its structural telemetry in SQLite.
        # Verify the known GUI's Python entry points with that stored shape.
        import time
        with oecommon.database() as db:
            oecommon.put(db,'ble_live',dict(heartbeat=time.time(),code='ready',devices=[],companion=dict(
                state='connected',notification_update_events=[dict(event='ack',operation='modify',utc_ms=1798736400000,
                sequence=i,category=12,count=1,refresh=True) for i in range(32)])))
            oecommon.put(db,'ble_companion_last',dict(state='connected'))
        state=mobile.state()
        self.assertIsInstance(state['ble'],dict)
        self.assertNotIn('notification_update_events',state['ble']['companion'])
        with oecommon.database() as db:
            self.assertEqual(len(oecommon.get(db,'ble_live')['companion']['notification_update_events']),32)
        json.dumps(state)
        result=mobile.scan()
        self.assertIn('rows',result)
        with oecommon.database() as db:
            d=diagnostics.snapshot(db)
        self.assertEqual(d['app_version'],'0.52.10')
        self.assertNotIn('notification_update_events',d['bluetooth_companion'])

if __name__=='__main__':unittest.main(verbosity=2)
