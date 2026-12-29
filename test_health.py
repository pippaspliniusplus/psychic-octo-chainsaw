# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic Health Snapshot FIT samples and simulated Bluetooth transfers."""
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import json
home=tempfile.TemporaryDirectory()
os.environ['HOME']=home.name
import sys
sys.path[:0]=['app','helper']
import fit, health, mobile, oecommon, ble, gfdi
from test_sports import message
# Import existing independently tested simulated protocol transport; its module
# sets HOME for its own tests but DATA is already bound to this test's directory.
from test_ble import Peer, FakeBlueZ

T=1100000000
def u8(v): return bytes([v])
def u16(v): return struct.pack('<H',v)
def s16(v): return struct.pack('<h',v)
def u32(v): return struct.pack('<I',v)
def msg(n,fields): return message(n,fields)
def make_fit(kind,*messages):
    body=msg(0,[(0,0,u8(kind)),(4,0x86,u32(T))])+b''.join(messages)
    data=struct.pack('<BBHI4s',12,16,100,len(body),b'.FIT')+body
    return data+u16(fit.crc16(data))
def dated_fit(kind,created,*messages):
    # Test files with independent creation and measurement timestamps.
    fields=[(0,0,u8(kind))]
    if created is not None:
        fields.append((4,0x86,u32(created)))
    body=msg(0,fields)+b''.join(messages)
    data=struct.pack('<BBHI4s',12,16,100,len(body),b'.FIT')+body
    return data+u16(fit.crc16(data))
def session(sport=60):
    return msg(18,[(2,0x86,u32(T)),(5,0,u8(sport)),(8,0x86,u32(120000)),
                   (16,2,u8(70)),(17,2,u8(77)),(64,2,u8(66)),
                   (169,0x84,u16(1430)),(194,2,u8(97)),(195,2,u8(25)),
                   (197,2,u8(35)),(198,2,u8(42))])
def pulse(t,hr,resp):
    return msg(20,[(253,0x86,u32(t)),(3,2,u8(hr)),(108,0x84,u16(resp))])
def stress(t,value):
    return msg(227,[(1,0x86,u32(t)),(0,0x83,s16(value))])
def ox(t,value):
    return msg(269,[(253,0x86,u32(t)),(0,2,u8(value))])
def respiration(t,value):
    return msg(297,[(253,0x86,u32(t)),(0,0x83,s16(value))])
def rr(*values):
    return msg(78,[(0,0x84,b''.join(u16(v) for v in values))])
def healthfile():
    return make_fit(70,session(),pulse(T,68,1400),pulse(T+10,72,1550),
                    pulse(T+20,255,65535),stress(T,0),stress(T+20,33),
                    stress(T+30,-2),ox(T+1,97),ox(T+14,98),ox(T+22,255),
                    respiration(T+20,1375),rr(840,860,65535,850))
def bykey(d):
    return {m['key']:m for m in d['metrics']}
class SnapshotTests(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def test_device_file_type_and_sport_60(self):
        self.assertEqual(oecommon.validate(healthfile()),'snapshot')
        self.assertEqual(oecommon.validate(make_fit(4,session())),'snapshot')
        self.assertEqual(oecommon.validate(make_fit(4,session(1))),'activity')
        with self.assertRaisesRegex(ValueError,'unsupported'):
            oecommon.validate(make_fit(2,pulse(T,70,1300)))
        self.assertEqual(oecommon.validate(make_fit(4,session(1),session(60))),'activity')
    def test_private_summary_only_retained(self):
        d=health.decode(make_fit(70,msg(999,[(0,2,u8(10))])))
        self.assertEqual(d['metrics'],[])
        self.assertEqual(d['stamp'],T+fit.FIT_EPOCH_OFFSET)
    def test_scaled_series_and_summary(self):
        result=health.decode(healthfile())
        m=bykey(result)
        self.assertEqual(result['stamp'],T+fit.FIT_EPOCH_OFFSET)
        self.assertEqual(result['seconds'],120)
        self.assertEqual(m['heart_rate']['points'],[[0,68],[10,72]])
        self.assertEqual(m['heart_rate']['measured']['average'],70)
        self.assertAlmostEqual(m['respiration']['measured']['average'],14.3)
        self.assertEqual(m['respiration']['points'][-1],[20,13.75])
        self.assertEqual(m['stress']['points'],[[0,0],[20,33]])
        self.assertEqual(m['spo2']['points'],[[1,97],[14,98]])
        self.assertEqual(m['rmssd']['measured']['recorded'],42)
        self.assertEqual(m['sdrr']['measured']['recorded'],35)
        self.assertEqual(m['beat_interval']['points'],[[1,840],[2,860],[4,850]])
        self.assertEqual(m['beat_interval']['xunit'],'beat')
    def test_hsa_arrays_and_missing_values(self):
        raw=make_fit(70,
            msg(308,[(253,0x86,u32(T)),(0,0x84,u16(5)),(2,2,bytes([65,255,66]))]),
            msg(305,[(253,0x86,u32(T)),(0,0x84,u16(5)),(1,2,bytes([96,0,98]))]),
            msg(306,[(253,0x86,u32(T)),(0,0x84,u16(5)),(1,1,bytes([0,255,20]))]),
            msg(307,[(253,0x86,u32(T)),(0,0x84,u16(5)),(1,0x83,s16(1400)+s16(-1)+s16(1500))]))
        d=bykey(health.decode(raw))
        self.assertEqual(d['heart_rate']['points'],[[0,65],[10,66]])
        self.assertEqual(d['spo2']['points'],[[0,96],[10,98]])
        self.assertEqual(d['stress']['points'],[[0,0],[10,20]])
        self.assertEqual(d['respiration']['points'],[[0,14],[10,15]])
        self.assertNotIn('average',d['respiration']['measured'])
        self.assertEqual(d['respiration']['measured']['sample_average'],14.5)
    def test_timed_hrv_vs_raw_intervals(self):
        raw=make_fit(70,msg(371,[(253,0x86,u32(T)),(0,0x84,u16(40*128))]))
        d=bykey(health.decode(raw))
        self.assertEqual(d['hrv']['points'],[[0,40]])
        self.assertNotIn('rmssd',d)
    def test_legacy_and_enhanced_beat_interval_messages(self):
        raw=make_fit(70,
            msg(18,[(2,0x86,u32(T)),(5,0,u8(60)),(147,2,u8(14))]),
            msg(20,[(253,0x86,u32(T)),(99,2,u8(15))]),
            rr(900,910),
            msg(290,[(253,0x86,u32(T)),(1,0x84,u16(850)+u16(855))]))
        d=bykey(health.decode(raw))
        self.assertEqual(d['respiration']['measured']['average'],14)
        self.assertEqual(d['respiration']['points'],[[0,15]])
        self.assertEqual(d['beat_interval']['points'],[[1,850],[2,855]])

    def test_summary_does_not_invent_plot(self):
        d=bykey(health.decode(make_fit(4,session())))
        self.assertEqual(d['heart_rate']['points'],[])
        self.assertEqual(d['rmssd']['points'],[])
    def test_old_cache_migrates_and_stats_exclude_snapshots(self):
        data=healthfile()
        p=mobile.INBOX/'old.fit';p.write_bytes(data)
        st=p.stat()
        sig=f'labels-v2:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'
        with oecommon.database() as db:
            db.execute('INSERT INTO cache VALUES(?,?,?)',(str(p),sig,json.dumps({'sport':60})))
        (mobile.INBOX/'run.fit').write_bytes(make_fit(4,session(1)))
        out=mobile.scan()
        self.assertEqual(len(out['rows']),1)
        self.assertEqual(len(out['snapshots']),1)
        self.assertEqual(out['snapshots'][0]['kind'],'snapshot')
        self.assertEqual(p.read_bytes(),data)
        self.assertEqual(bykey(mobile.details(out['snapshots'][0]['id']))['rmssd']['measured']['recorded'],42)
        self.assertEqual(mobile.scan(),out)
    def test_weekly_workout_total_excludes_current_snapshot(self):
        import time
        with patch(__name__+'.T',int(time.time())-fit.FIT_EPOCH_OFFSET):
            (mobile.INBOX/'today-snapshot.fit').write_bytes(healthfile())
            (mobile.INBOX/'today-run.fit').write_bytes(make_fit(4,session(1)))
        out=mobile.scan()
        self.assertEqual(out['week'][0],1)
        self.assertEqual(out['week'][2],120)

    def test_fit_creation_controls_activity_and_snapshot_dates(self):
        import datetime as dt
        base=T
        e=fit.FIT_EPOCH_OFFSET
        for kind,sport,prefix in ((4,1,'activity'),(70,60,'snapshot')):
            # Newer recorded start has older embedded creation and newer phone mtime.
            older=mobile.INBOX/(prefix+'-a.fit')
            newer=mobile.INBOX/(prefix+'-z.fit')
            with patch(__name__+'.T',base+300):
                older.write_bytes(dated_fit(kind,base,session(sport),pulse(base+300,70,1300)))
            with patch(__name__+'.T',base-60):
                newer.write_bytes(dated_fit(kind,base+120,session(sport),pulse(base-60,71,1300)))
            os.utime(older,(e+base+9999,e+base+9999))
            os.utime(newer,(e+base-9999,e+base-9999))
            # Simulate previous release's cache, which used recording time.
            st=older.stat()
            sig=f'wellness-v4:{__import__("time").tzname}:{__import__("time").timezone}:{__import__("time").altzone}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'
            with oecommon.database() as db:
                db.execute('INSERT INTO cache VALUES(?,?,?)',(str(older),sig,json.dumps({'stamp':base+300+e})))
        result=mobile.scan()
        for key in ('rows','snapshots'):
            rows=result[key]
            self.assertEqual(len(rows),2)
            self.assertTrue(rows[0]['file'].endswith('-z.fit'))
            self.assertEqual([r['stamp'] for r in rows],[base+120+e,base+e])
            self.assertEqual(rows[0]['title'],dt.datetime.fromtimestamp(base+120+e).strftime('%d.%m.%Y · %H:%M'))
            self.assertEqual(rows[0]['recorded_stamp'],base-60+e)
        # Snapshot graph remains anchored to the measurement time.
        snapshot=mobile.details(result['snapshots'][0]['id'])
        self.assertEqual(snapshot['stamp'],base-60+e)
        self.assertEqual(snapshot['created'],base+120+e)
        self.assertEqual(bykey(snapshot)['heart_rate']['points'],[[0,71]])
        # Touching files or rescanning does not change order or displayed dates.
        for p in mobile.INBOX.glob('*.fit'):
            os.utime(p,None)
        self.assertEqual(mobile.scan(),result)

    def test_missing_creation_fallback_and_unknown_date_last(self):
        fallback=mobile.INBOX/'fallback.fit'
        fallback.write_bytes(dated_fit(4,None,session(1)))
        unknown=mobile.INBOX/'unknown.fit'
        unknown.write_bytes(dated_fit(4,None,msg(18,[(5,0,u8(1))])))
        os.utime(unknown,None)
        unknown_snapshot=mobile.INBOX/'unknown-hsa.fit'
        unknown_snapshot.write_bytes(dated_fit(70,None,msg(999,[(0,2,u8(10))])))
        result=mobile.scan()
        first,last=result['rows']
        self.assertEqual(first['file'],'fallback.fit')
        self.assertIsNone(first['created'])
        self.assertEqual(first['stamp'],T+fit.FIT_EPOCH_OFFSET)
        self.assertEqual(last['file'],'unknown.fit')
        self.assertEqual(last['stamp'],0)
        self.assertEqual(result['snapshots'][0]['stamp'],0)

    def test_weekly_metrics_follow_recording_not_creation(self):
        import datetime as dt
        import time
        monday=int(dt.datetime.combine(dt.date.today()-dt.timedelta(days=dt.date.today().weekday()),dt.time()).timestamp())
        today=min(monday+1,int(time.time()))-fit.FIT_EPOCH_OFFSET
        prior=monday-3600-fit.FIT_EPOCH_OFFSET
        with patch(__name__+'.T',today):
            (mobile.INBOX/'current.fit').write_bytes(dated_fit(4,prior,session(1)))
        with patch(__name__+'.T',prior):
            (mobile.INBOX/'prior.fit').write_bytes(dated_fit(4,today,session(1)))
        out=mobile.scan()
        self.assertEqual(out['rows'][0]['file'],'prior.fit')
        self.assertEqual(out['week'][0],1)
        self.assertEqual(out['week'][2],120)

    def test_compressed_time_rollover(self):
        # A normal timestamp record followed by two local-type-1 compressed
        # records whose definition contains only a heart-rate field.
        base=(T & ~31)+30
        defn=bytes([0x41,0,0,20,0,1,3,1,2])
        compressed=bytes([0xA0|31,71,0xA0|2,72])
        data=make_fit(70,pulse(base,70,1400),defn+compressed)
        series=bykey(health.decode(data))['heart_rate']['points']
        self.assertEqual(series,[[0,70],[1,71],[4,72]])

    def test_hsa_folder_manual_scan_and_mass(self):
        import mass
        root=mobile.INBOX/'GARMIN'
        (root/'HSA').mkdir(parents=True)
        (root/'Activity').mkdir()
        (root/'Settings').mkdir()
        (root/'HSA'/'a.fit').write_bytes(healthfile())
        (root/'Settings'/'daily.fit').write_bytes(make_fit(2,pulse(T,70,1300)))
        self.assertEqual(set(mass.activity_dirs(mobile.INBOX)),{root/'HSA',root/'Activity'})
        out=mobile.scan()
        self.assertEqual(len(out['snapshots']),1)
        self.assertFalse(out['issues'])
    def test_snapshot_not_exported_to_download_or_cloud(self):
        data=healthfile();(mobile.INBOX/'snap.fit').write_bytes(data)
        row=mobile.scan()['snapshots'][0]
        with oecommon.database() as db:
            oecommon.put(db,'ble_live',{'heartbeat':__import__('time').time(),'code':'ready'})
        self.assertFalse(mobile.change('export_fit',row['id']))
        with self.assertRaisesRegex(ValueError,'unavailable'):
            ble.export_activity(row['id'])
    def test_corruption_still_rejected(self):
        data=healthfile()
        with self.assertRaisesRegex(ValueError,'damaged'):
            oecommon.validate(data[:-1]+bytes([data[-1]^1]))
    def test_ble_requests_hsa_counts_and_deduplicates(self):
        data=healthfile(); activity=make_fit(4,session(1))
        def peer():
            p=Peer()
            p.files={0:struct.pack('<HBBHBBII',1,128,4,43,0,128,len(activity),110)
                +struct.pack('<HBBHBBII',2,128,70,45,0,128,len(data),111)
                +struct.pack('<HBBHBBII',3,128,2,55,0,128,12,120),
                1:activity,2:data}
            return p
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['total'],r['count'],r['added'],r['activities_added'],r['snapshots_added'],r['failed'],r['error']),
                         (2,2,2,1,1,0,None))
        self.assertEqual(len(mobile.scan()['snapshots']),1)
        self.assertEqual(len(mobile.scan()['rows']),1)
        p=peer();r=ble.run_sync(FakeBlueZ(p),'watch',{},False)
        self.assertEqual((r['added'],r['skipped'],r['snapshots_known'],r['total']),(0,2,1,2))
        self.assertEqual([struct.unpack_from('<H',s[1])[0] for s in p.sent if s[0]==gfdi.DOWNLOAD],[0,0,0])
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},True)
        self.assertEqual((r['skipped'],r['snapshots_known']),(2,1))

if __name__=='__main__':
    unittest.main(verbosity=2)
