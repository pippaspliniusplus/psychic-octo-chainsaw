# SPDX-License-Identifier: GPL-3.0-or-later
"""Daily respiration/SpO2 regression tests: sparse, real FIT measurements."""
from test_counters import stamp
from test_health import dated_fit,msg,u8,u16,u32,s16,session,healthfile,Peer,FakeBlueZ
from test_wellness import timed
import fit,wellness,insights,mobile,oecommon,ble
import datetime as dt
import os,json,shutil,struct,time,unittest
E=fit.FIT_EPOCH_OFFSET

def ox(t,v):
    return msg(269,([(253,0x86,u32(t))] if t is not None else [])+[(0,2,u8(v))])

def breath(t,v):
    return msg(297,([(253,0x86,u32(t))] if t is not None else [])+[(0,0x83,s16(v))])

def array(n,t,interval,values):
    typ=2 if n==305 else 0x83
    packed=bytes(values) if n==305 else b''.join(s16(v) for v in values)
    return msg(n,([(253,0x86,u32(t))] if t is not None else [])+
        ([(0,0x84,u16(interval))] if interval is not None else [])+[(1,typ,packed)])

def decoded(created,*messages,kind=32):
    return wellness.decode(dated_fit(kind,created,*messages))

def daily(day,files):
    return {m['key']:m for m in wellness.daily(day,files)['metrics']}

def trends(mode,anchor,files):
    return {m['key']:m for m in insights.report(mode,anchor,[],files)['health']['charts']}

class BreathingTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()

    def test_decoding_units_and_latest_sample_time(self):
        a,b=stamp('2026-03-03',8),stamp('2026-03-05',12)
        f=decoded(b,ox(a,98),ox(a+60,96),breath(a,1250),breath(a+60,1450),kind=44)
        self.assertEqual(wellness.days(f),['2026-03-03'])
        result=daily('2026-03-03',[f])
        self.assertEqual(result['spo2']['unit'],'%')
        self.assertEqual(result['respiration']['unit'],'breaths/min')
        self.assertEqual(result['respiration']['points'],[[28800,12.5],[28860,14.5]])
        r=result['respiration']['measured']
        self.assertEqual(r['sample_average'],13.5);self.assertEqual(r['latest'],14.5)
        self.assertEqual(r['first_stamp'],a+E);self.assertEqual(r['latest_stamp'],a+E+60)
        self.assertEqual(r['sample_count'],2)
        self.assertEqual(result['spo2']['measured']['sample_average'],97)
        self.assertFalse(daily('2026-03-05',[f]))

    def test_invalid_motion_off_wrist_and_non_absolute_dates(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,ox(a,0),ox(a,255),ox(a,101),ox(None,95),ox(12,97),
                  breath(a,0),breath(a,-100),breath(a,-200),breath(a,-300),
                  breath(a,32767),breath(None,1500),breath(12,1500),
                  array(305,12,60,[97,98]),array(307,None,60,[1400,1500]),
                  ox(a+60,97),breath(a+60,1450))
        result=daily('2026-03-04',[f])
        self.assertEqual(result['respiration']['measured']['sample_count'],1)
        self.assertEqual(result['spo2']['measured']['sample_count'],1)
        self.assertEqual(wellness.days(f),['2026-03-04'])
        self.assertEqual(f['series']['spo2'],[(a+60+E,97)])
        self.assertEqual(f['series']['respiration'],[(a+60+E,14.5)])

    def test_hsa_arrays_in_wellness_preserve_gaps(self):
        a=stamp('2026-03-05',12)
        f=decoded(a,array(305,a,10,[96,0,240,255,98]),
                  array(307,a,10,[1200,-100,255,240,1525,25200,32767]),
                  array(305,a+100,None,[97,99]),array(307,a+100,None,[1300,1400]),
                  array(305,a+110,None,[100]),array(307,a+110,None,[1550]))
        r=daily('2026-03-05',[f])
        self.assertEqual(r['spo2']['points'],[[43200,96],[43240,98],[43310,100]])
        self.assertEqual(r['respiration']['points'],[[43200,12],[43240,15.25],[43310,15.5]])

    def test_sparse_week_month_equal_weight_and_sample_range(self):
        a,b=stamp('2026-01-01',8),stamp('2026-01-03',8)
        old=decoded(a,ox(a,94),ox(a+60,98),ox(b,99),
                    breath(a,1000),breath(a+60,1200),breath(b,1800))
        newer=decoded(b,ox(a,96),ox(a+120,100),breath(a,1100),breath(a+120,1300))
        for mode,indices in [('week',(3,5)),('month',(0,2))]:
            r=trends(mode,'2026-01-01',[old,newer,old])
            o=r['spo2']
            self.assertEqual(o['points'],[(indices[0],98),(indices[1],99)])
            self.assertEqual(o['ranges'],[(indices[0],96,100),(indices[1],99,99)])
            self.assertEqual(o['measured'],dict(days=2,mean=98.5,minimum=98,maximum=99,sample_count=4,sample_minimum=96,sample_maximum=100))
            z=r['respiration']['measured']
            self.assertEqual(z['mean'],15)
            self.assertEqual((z['sample_count'],z['sample_minimum'],z['sample_maximum']),(4,11,18))
            self.assertNotEqual(z['mean'],(11+12+13+18)/4)
        self.assertEqual(trends('month','2026-02-01',[old,newer]),{})

    def test_annual_monthly_means_and_actual_sample_extrema(self):
        a,b,c,d=(stamp(x,8) for x in ('2026-01-01','2026-01-03','2026-03-02','2027-01-01'))
        f=decoded(d,ox(a,90),ox(a+60,98),ox(b,98),ox(c,100),ox(d,85),
                  breath(a,1000),breath(a+60,1400),breath(b,16*100),breath(c,2000),breath(d,700))
        r=trends('year','2026-01-01',[f,f])
        self.assertEqual(r['spo2']['points'],[(0,96),(2,100)])
        self.assertEqual(r['spo2']['ranges'],[(0,94,98),(2,100,100)])
        self.assertEqual(r['respiration']['points'],[(0,14),(2,20)])
        z=r['spo2']['measured']
        self.assertEqual(z['days'],3)
        self.assertAlmostEqual(z['mean'],(94+98+100)/3)
        self.assertEqual((z['sample_count'],z['sample_minimum'],z['sample_maximum']),(4,90,100))
        self.assertEqual(r['respiration']['measured']['sample_minimum'],10)

    def test_local_midnight_and_dst(self):
        a=stamp('2026-03-28',23,59);b=stamp('2026-03-29',0)
        f=decoded(b,array(305,a,60,[96,97,98]),breath(a,1250),breath(b,1425),kind=49)
        self.assertEqual(wellness.days(f),['2026-03-29','2026-03-28'])
        r=daily('2026-03-29',[f])
        self.assertEqual(r['spo2']['points'],[[0,97],[60,98]])
        self.assertEqual(r['spo2']['xmax'],23*3600)
        self.assertEqual(r['respiration']['measured']['sample_count'],1)

    def test_cache_upgrade_deletion_and_workout_snapshot_separation(self):
        a,b=stamp('2026-03-03',8),stamp('2026-03-05',12)
        (mobile.INBOX/'metrics.fit').write_bytes(dated_fit(44,b,ox(a,98),breath(a,1525)))
        (mobile.INBOX/'workout.fit').write_bytes(dated_fit(4,a,session(1),ox(a,85),breath(a,2500)))
        (mobile.INBOX/'snapshot.fit').write_bytes(healthfile())
        data=mobile.scan()
        self.assertEqual((data['wellness_count'],len(data['rows']),len(data['snapshots'])),(1,1,1))
        self.assertTrue(data['calendar_days']['2026-03-03']['wellness'])
        with oecommon.database() as db:
            db.execute("UPDATE cache SET signature='fitness-metrics-v9:old' WHERE path LIKE '%metrics.fit'")
            db.execute("UPDATE wellness_cache SET signature='fitness-metrics-v9:old',content='{}' WHERE path LIKE '%metrics.fit'")
        self.assertFalse(mobile.daily_health('2026-03-03')['metrics'])
        mobile.scan()
        r={m['key']:m for m in mobile.daily_health('2026-03-03')['metrics']}
        self.assertEqual(r['spo2']['measured']['latest'],98)
        self.assertEqual(r['respiration']['measured']['latest'],15.25)
        for mode in ('week','month','year'):
            charts={m['key']:m for m in mobile.period_stats(mode,'2026-03-03')['health']['charts']}
            self.assertEqual(charts['spo2']['measured']['sample_count'],1)
            self.assertEqual(charts['respiration']['measured']['mean'],15.25)
        (mobile.INBOX/'metrics.fit').unlink()
        self.assertFalse(mobile.daily_health('2026-03-03')['metrics'])

    def test_ble_existing_metrics_file_types_and_dedup(self):
        a=stamp('2026-03-03',8)
        files=[(32,dated_fit(32,a,ox(a,98))),
               (44,dated_fit(44,a,breath(a,1525))),
               (49,dated_fit(49,a,ox(a+60,99),breath(a+60,1425)))]
        def peer():
            p=Peer()
            p.files={i+1:d for i,(_,d) in enumerate(files)}
            p.files[0]=b''.join(struct.pack('<HBBHBBII',i+1,128,k,43+i,0,128,len(d),110+i)
                               for i,(k,d) in enumerate(files))
            return p
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['total'],r['wellness_added'],r['failed']),(3,3,0))
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['wellness_known'],r['skipped']),(3,3))
        mobile.scan()
        charts={m['key']:m for m in mobile.daily_health('2026-03-03')['metrics']}
        self.assertEqual(charts['spo2']['measured']['sample_count'],2)
        self.assertEqual(charts['respiration']['measured']['sample_average'],14.75)

if __name__=='__main__':
    unittest.main()
