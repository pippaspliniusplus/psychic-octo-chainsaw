# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic daily FIT files and separate sync/import accounting."""
from test_health import make_fit,msg,u8,u16,u32,s16,session,healthfile,Peer,FakeBlueZ
import datetime as dt
import os, time, shutil, struct, unittest
from unittest.mock import patch
import fit, wellness, oecommon, mobile, ble, gfdi, mass
T=1100000000
E=fit.FIT_EPOCH_OFFSET
def timed(n,t,fields):
    return msg(n,[(253,0x86,u32(t)),*fields])
def heart(t,v):
    return timed(55,t,[(27,2,u8(v))])
def stress(t,s,b):
    return msg(227,[(1,0x86,u32(t)),(0,0x83,s16(s)),(2,0x83,s16(88)),(3,0x83,s16(b))])
def stage(t,s):
    return timed(275,t,[(0,0,u8(s))])
def hrv(t,status=4,avg=42):
    return timed(370,t,[(0,0x84,u16(40*128)),(1,0x84,u16(avg*128)),
                         (2,0x84,u16(51*128)),(4,0x84,u16(35*128)),
                         (5,0x84,u16(60*128)),(6,0,u8(status))])
def monitoring():
    return make_fit(32,heart(T,70),heart(T+60,80),stress(T,0,90),stress(T+60,32,88))
def metrics(d):
    return {m['key']:m for m in d['metrics']}
class DailyTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ')
        os.environ['TZ']='UTC';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def test_monitoring_fields_and_wrap(self):
        base=(T&~65535)+65530
        raw=make_fit(32,timed(103,base,[]),heart(base,61),
                     msg(55,[(26,0x84,u16(4)),(27,2,u8(72))]),
                     msg(55,[(25,2,u8(((base+60)//60)%256)),(27,2,u8(82))]),
                     stress(base,0,100),stress(base+10,-1,88),stress(base+20,127,255),
                     timed(211,base,[(0,2,u8(60)),(1,2,u8(58))]))
        d=wellness.decode(raw)
        self.assertEqual(d['series']['heart_rate'],sorted([(base+E,61),(base+10+E,72),((base+60)//60*60+E,82)]))
        self.assertEqual(len(d['series']['heart_rate']),3)
        self.assertEqual(d['series']['stress'],[(base+E,0)])
        self.assertEqual(d['series']['body_battery'],[(base+E,100),(base+10+E,88)])
        self.assertEqual(d['resting'][0][1],{'current':58,'recorded':60})
        x=wellness.decode(make_fit(32,msg(55,[(26,0x84,u16(4)),(27,2,u8(72))])))
        self.assertFalse(x['series'])
    def test_sleep_overnight_and_no_invented_end(self):
        end=int(dt.datetime(2026,1,2,7,tzinfo=dt.timezone.utc).timestamp())-E
        start=end-8*3600
        summary=msg(411,[(10,0x86,u32(start)),(8,0x86,u32(end)),
                         (0,2,u8(83)),(1,0x84,u16(90)),(2,0x84,u16(250)),
                         (3,0x84,u16(90)),(4,0x84,u16(50))])
        decoded=wellness.decode(make_fit(49,summary,stage(start,2),stage(start+3600,3),
                                         stage(start+7200,4),stage(end-3600,1)))
        self.assertEqual(wellness.days(decoded),['2026-01-02'])
        result=wellness.daily('2026-01-02',[decoded])['sleep'][0]
        self.assertEqual(result['score'],83)
        self.assertEqual(result['durations']['3'],5400)
        self.assertEqual(result['segments'][-1],[25200,28800,1])
        d=wellness.decode(make_fit(49,stage(start,2),stage(start+60,3)))
        result=wellness.daily(wellness.day_key(start+E),[d])['sleep'][0]
        self.assertFalse(result['explicit'])
        self.assertEqual(result['segments'],[[0,60,2]])
        self.assertNotIn('3',result['durations'])
        score=wellness.decode(make_fit(49,timed(346,end,[(6,2,u8(77))])))
        self.assertEqual(wellness.daily('2026-01-02',[score])['sleep_score'],77)
    def test_hrv_history_and_dedup(self):
        files=[wellness.decode(make_fit(68,hrv(T+86400*i,4,40+i),
                 timed(371,T+86400*i,[(0,0x84,u16(42*128))]))) for i in range(7)]
        day=wellness.day_key(T+6*86400+E)
        result=wellness.daily(day,files+files)
        self.assertEqual(result['hrv_status']['status'],4)
        self.assertEqual(result['hrv_status']['last_night_average'],46)
        self.assertEqual(result['hrv_status']['baseline_lower'],35)
        self.assertEqual(result['hrv_trend']['points'],[(i,40+i) for i in range(7)])
        self.assertEqual(metrics(result)['hrv']['measured']['latest'],42)
    def test_local_day_dst_and_thinning(self):
        os.environ['TZ']='Europe/Berlin';time.tzset()
        start,end=wellness.day_bounds('2026-03-29')
        self.assertEqual(end-start,23*3600)
        points=[[i,(i%31)] for i in range(2400)]
        result=wellness.thin(points)
        self.assertLessEqual(len(result),1200)
        self.assertEqual(result[0],points[0]);self.assertEqual(result[-1],points[-1])
        self.assertEqual(max(v for _,v in result),30)
        self.assertEqual(min(v for _,v in result),0)
    def test_cache_import_privacy_and_deletion(self):
        root=mobile.INBOX/'GARMIN'
        (root/'Monitor').mkdir(parents=True);(root/'Sleep').mkdir()
        p=root/'Monitor'/'daily.fit'; p.write_bytes(monitoring())
        (root/'Monitor'/'copy.fit').write_bytes(monitoring())
        (mobile.INBOX/'snap.fit').write_bytes(healthfile())
        (mobile.INBOX/'run.fit').write_bytes(make_fit(4,session(1)))
        self.assertEqual(set(mass.activity_dirs(mobile.INBOX)),{root/'Monitor',root/'Sleep'})
        r=mobile.scan()
        self.assertEqual((len(r['rows']),len(r['snapshots']),r['wellness_count']),(1,1,1))
        day=wellness.day_key(T+E)
        self.assertEqual(r['wellness_days'],[day])
        d=mobile.daily_health(day)
        self.assertEqual(metrics(d)['heart_rate']['measured']['sample_average'],75)
        self.assertEqual(metrics(d)['body_battery']['range'],[0,100])
        self.assertFalse(mobile.change('export_fit',str(p)))
        self.assertEqual(mobile.scan(),r)
        p.unlink();(root/'Monitor'/'copy.fit').unlink()
        self.assertFalse(mobile.daily_health(day)['metrics'])
        self.assertEqual(mobile.scan()['wellness_count'],0)
    def test_ble_daily_files_and_separate_counts(self):
        files=[(32,monitoring()),(49,make_fit(49,stage(T,2),stage(T+60,3))),
               (68,make_fit(68,hrv(T))),(44,make_fit(44,stress(T,20,58))),
               (70,healthfile()),(4,make_fit(4,session(1)))]
        def peer():
            p=Peer()
            p.files={i+1:d for i,(_,d) in enumerate(files)}
            p.files[0]=b''.join(struct.pack('<HBBHBBII',i+1,128,k,43+i,0,128,len(d),110+i)
                               for i,(k,d) in enumerate(files))
            return p
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['total'],r['added'],r['wellness_added'],r['activities_added'],r['snapshots_added'],r['failed']),(6,6,4,1,1,0))
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['added'],r['wellness_known'],r['skipped']),(0,4,6))
    def test_creation_date_does_not_move_daily_measurements(self):
        from test_health import dated_fit
        p=mobile.INBOX/'monitoring.fit'
        p.write_bytes(dated_fit(32,T+86400*2,heart(T,75),stress(T,16,88)))
        day=wellness.day_key(T+E)
        report=mobile.scan()
        self.assertEqual(report['wellness_days'],[day])
        self.assertEqual(metrics(mobile.daily_health(day))['heart_rate']['measured']['latest'],75)
        self.assertFalse(mobile.daily_health(wellness.day_key(T+E+86400*2))['metrics'])
    def test_corrupt_and_unrelated_files(self):
        self.assertEqual(oecommon.validate(monitoring()),'wellness')
        with self.assertRaisesRegex(ValueError,'unsupported'):
            oecommon.validate(make_fit(44,msg(999,[(0,2,u8(2))])))
        raw=monitoring()
        with self.assertRaisesRegex(ValueError,'damaged'):
            oecommon.validate(raw[:-1]+bytes([raw[-1]^1]))
if __name__=='__main__': unittest.main(verbosity=2)
