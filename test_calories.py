# SPDX-License-Identifier: GPL-3.0-or-later
"""Calorie component regression tests with synthetic timestamped FIT files."""
from test_counters import stamp,monitoring,decoded,totals,values,trends
from test_health import dated_fit,msg,u16,u32,u8
import os,shutil,time,unittest
import fit,wellness,mobile,oecommon

E=fit.FIT_EPOCH_OFFSET
def snapshot(t=None,total=None,active=None,rest=None,generated=None):
    fields=[]
    for field,typ,enc,val in (
        (0,0x86,u32,t),(1,0x84,u16,total),(4,0x84,u16,active),
        (10,0x84,u16,rest),(253,0x86,u32,generated)):
        if val is not None:
            fields.append((field,typ,enc(val)))
    return msg(198,fields)

def rmr(t,value=1800):
    return msg(103,[(253,0x86,u32(t)),(5,0x84,u16(value))])

class CalorieTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def test_matched_types_and_midnight(self):
        a,b,c=stamp('2026-01-01',8),stamp('2026-01-01',12),stamp('2026-01-02')
        f=decoded(a,monitoring(a,kind=6,cal=150,active=100),
                  monitoring(a,kind=8,cal=600,active=0),
                  monitoring(b,kind=6,cal=200,active=130),
                  monitoring(c,kind=8,cal=1500,active=0),
                  monitoring(c,kind=6,cal=300,active=200))
        r=totals('2026-01-01',[f,f])
        self.assertEqual(values('2026-01-01',[f]),dict(calories=1800,active_calories=200,resting_calories=1600))
        cals=r['resting_calories'];z=cals['measured']
        self.assertEqual((z['paired_total'],z['paired_active'],z['paired_resting']),(1800,200,1600))
        self.assertTrue(cals['derived']);self.assertFalse(cals['partial'])
        self.assertEqual(cals['through'],c+E)
        self.assertEqual([x[1] for x in cals['points']],[650,670,1600])
        self.assertEqual(values('2026-01-02',[f]),{})
    def test_separate_fields_same_time_across_files(self):
        a=stamp('2026-02-01',10)
        f=decoded(a,monitoring(a,kind=6,cal=200))
        g=decoded(a+1,monitoring(a,kind=6,active=75))
        h=decoded(a+2,monitoring(a,kind=6,active=80))
        r=totals('2026-02-01',[f,h,g,f,h])['resting_calories']
        self.assertEqual(r['measured']['recorded'],120)
        self.assertFalse(r['partial'])
        self.assertEqual(r['measured']['paired_active'],80)
    def test_different_endpoints_partial_not_subtraction_of_daily_totals(self):
        a=stamp('2026-02-02',8)
        f=decoded(a,monitoring(a,kind=6,cal=100,active=20),
                  monitoring(a+3600,kind=6,cal=130))
        r=totals('2026-02-02',[f])
        self.assertEqual(r['calories']['measured']['recorded'],130)
        self.assertEqual(r['resting_calories']['measured']['recorded'],80)
        self.assertEqual(r['resting_calories']['measured']['paired_total'],100)
        self.assertTrue(r['resting_calories']['partial'])
        self.assertEqual(r['resting_calories']['through'],a+E)
        # Another activity type with no matching active counter cannot
        # silently be interpreted as zero active calories.
        g=decoded(a+60,monitoring(a+60,kind=8,cal=600))
        r=totals('2026-02-02',[f,g])['resting_calories']
        self.assertEqual(r['measured']['recorded'],80)
        self.assertTrue(r['partial'])
    def test_no_pair_no_estimate(self):
        a=stamp('2026-02-03',8)
        cases=[
            [monitoring(a,kind=6,cal=100),monitoring(a+60,kind=6,active=40)],
            [monitoring(a,kind=6,cal=100),monitoring(a,kind=1,active=40)],
            [monitoring(a,kind=6,cal=40,active=100)],
            [monitoring(a,kind=6,cal=65535,active=40),rmr(a)],
            [rmr(a)],
            [monitoring(a,cal=100),monitoring(a,kind=6,active=40)],
            [snapshot(None,rest=800,generated=a)],
            [snapshot(1234,rest=800,generated=a)],
        ]
        for records in cases:
            with self.subTest(records=records):
                f=decoded(a,*records)
                self.assertNotIn('resting_calories',values('2026-02-03',[f]))
        f=decoded(a,monitoring(a,kind=6,cal=100,active=100))
        self.assertEqual(values('2026-02-03',[f])['resting_calories'],0)
    def test_mixed_aggregate_fallback_not_summed(self):
        a=stamp('2026-02-04',8)
        f=decoded(a,monitoring(a,kind=6,cal=200),monitoring(a,kind=1,active=100),
                  monitoring(a,cal=1000,active=250))
        r=totals('2026-02-04',[f])['resting_calories']
        self.assertEqual(r['measured']['recorded'],750)
        self.assertTrue(r['partial'])
        self.assertEqual(r['measured']['paired_total'],1000)
    def test_counter_reset_or_negative_pair(self):
        a=stamp('2026-02-05',8)
        f=decoded(a,monitoring(a,kind=6,cal=300,active=100),
                  monitoring(a+60,kind=6,cal=10,active=5),
                  monitoring(a+120,kind=6,cal=50,active=10))
        r=totals('2026-02-05',[f])['resting_calories']
        self.assertEqual(r['measured']['recorded'],200)
        self.assertTrue(r['partial'])
        self.assertEqual(r['through'],a+E)
        # A later active reading greater than total must not be clamped
        # to a false zero or included in a subtraction.
        g=decoded(a,monitoring(a,kind=6,cal=100,active=50),
                  monitoring(a+60,kind=6,cal=100,active=110))
        r=totals('2026-02-05',[g])['resting_calories']
        self.assertEqual(r['measured']['recorded'],50)
        self.assertTrue(r['partial'])
    def test_direct_snapshot_prevents_source_double_count(self):
        a,b=stamp('2026-03-01',9),stamp('2026-03-01',18)
        f=decoded(a,monitoring(a,kind=6,cal=800,active=200))
        g=decoded(b+86400,snapshot(b,total=1800,active=500,rest=1300,generated=b+86400))
        r=totals('2026-03-01',[f,g,g,f])
        self.assertEqual(values('2026-03-01',[f,g]),dict(calories=1800,active_calories=500,resting_calories=1300))
        self.assertEqual(r['resting_calories']['calorie_source'],'snapshot')
        self.assertFalse(r['resting_calories']['derived'])
        self.assertEqual(r['resting_calories']['through'],b+E)
        self.assertEqual(r['resting_calories']['measured']['paired_total'],1800)
        self.assertEqual(wellness.days(g),['2026-03-01'])
        self.assertEqual(values('2026-03-02',[g]),{})
        # An older complete snapshot must not replace more recent valid
        # monitoring totals, nor be added to them.
        h=decoded(a,snapshot(a-60,total=600,active=100,rest=500))
        r=totals('2026-03-01',[f,h])['resting_calories']
        self.assertEqual(r['measured']['recorded'],600)
        self.assertEqual(r['calorie_source'],'monitor')
    def test_snapshot_completes_only_compatible_components(self):
        a=stamp('2026-03-02',12)
        for record,key,value,expected in [
            (snapshot(a,total=900,active=200),'resting_calories',700,True),
            (snapshot(a,total=900,rest=700),'active_calories',200,True),
            (snapshot(a,active=200,rest=700),'calories',900,True),
            (snapshot(a,rest=0),'resting_calories',0,False),
        ]:
            with self.subTest(key=key):
                r=totals('2026-03-02',[decoded(a,record)])[key]
                self.assertEqual(r['measured']['recorded'],value)
                self.assertEqual(r['derived'],expected)
        f=decoded(a,snapshot(a,total=900,active=200,rest=600))
        r=totals('2026-03-02',[f])['resting_calories']
        self.assertEqual(r['measured']['recorded'],600)
        self.assertFalse(r['derived'])
        self.assertTrue(r['partial'])
        self.assertNotIn('paired_total',r['measured'])
        f=decoded(a,snapshot(a,total=100,active=200))
        self.assertNotIn('resting_calories',values('2026-03-02',[f]))
    def test_direct_snapshot_for_unmatched_monitor(self):
        a=stamp('2026-03-03',12)
        f=decoded(a,monitoring(a,kind=6,active=200),rmr(a))
        g=decoded(a,snapshot(a-60,rest=700))
        r=totals('2026-03-03',[f,g])
        self.assertEqual(r['active_calories']['measured']['recorded'],200)
        self.assertEqual(r['resting_calories']['measured']['recorded'],700)
        self.assertNotIn('calories',r)
        self.assertNotIn('paired_total',r['resting_calories']['measured'])
    def test_period_sums_breakdown_coverage_and_no_cross_day_pair(self):
        a,b,c,d,e=(stamp(x,12) for x in ('2026-01-01','2026-01-03','2026-01-04','2026-02-01','2026-02-02'))
        f=decoded(a,monitoring(a,kind=6,cal=1000,active=300),
                  snapshot(b,total=1600,active=400,rest=1200),
                  monitoring(c,kind=6,cal=1500), # no active
                  snapshot(d,rest=800), # direct only
                  monitoring(e,kind=6,active=100)) # no total
        for mode in ('week','month'):
            r=trends(mode,'2026-01-01',[f,f])
            z=r['resting_calories']['measured']
            self.assertEqual(z['total'],1900)
            self.assertEqual(z['days'],2)
            self.assertEqual(z['mean'],950)
            self.assertEqual((z['derived_days'],z['direct_days'],z['matched_days']),(1,1,2))
            self.assertEqual((z['paired_total'],z['paired_active'],z['paired_resting']),(2600,700,1900))
            self.assertEqual([p[1] for p in r['resting_calories']['points']],[700,1200])
        r=trends('year','2026-01-01',[f,f])
        z=r['resting_calories']['measured']
        self.assertEqual(r['resting_calories']['points'],[(0,1900),(1,800)])
        self.assertEqual(z['total'],2700)
        self.assertEqual(z['days'],3)
        self.assertEqual(z['mean'],900)
        self.assertEqual((z['derived_days'],z['direct_days'],z['matched_days']),(1,2,2))
        self.assertEqual((z['paired_total'],z['paired_active'],z['paired_resting']),(2600,700,1900))
        self.assertEqual(r['calories']['measured']['total'],4100)
        self.assertEqual(r['active_calories']['measured']['total'],800)
        self.assertNotEqual(z['total'],4100-800)
    def test_cache_upgrade_snapshot_date_and_midnight_year_boundary(self):
        a=stamp('2027-01-01');b=a+60
        p=mobile.INBOX/'monitor.fit'
        p.write_bytes(dated_fit(32,b,monitoring(a,kind=6,cal=2000,active=500)))
        q=mobile.INBOX/'metrics.fit'
        q.write_bytes(dated_fit(44,b,snapshot(b,total=20,active=0,rest=20)))
        mobile.scan()
        with oecommon.database(mobile.INBOX.parent) as db:
            db.execute("UPDATE cache SET signature='monitor-movement-v7:old'")
            db.execute("UPDATE wellness_cache SET signature='monitor-movement-v7:old',content='{}'")
        scan=mobile.scan()
        self.assertIn('2026-12-31',scan['wellness_days'])
        self.assertIn('2027-01-01',scan['wellness_days'])
        for day,year,month,amount in [('2026-12-31','2026',11,1500),('2027-01-01','2027',0,20)]:
            view=mobile.daily_health(day)
            z=next(x for x in view['totals'] if x['key']=='resting_calories')
            self.assertEqual(z['measured']['recorded'],amount)
            report=mobile.period_stats('year',year+'-01-01')
            c=next(x for x in report['health']['charts'] if x['key']=='resting_calories')
            self.assertEqual(c['points'],[(month,amount)])
        # Workout calories are not a day-to-date source.
        workout=msg(18,[(2,0x86,u32(b)),(5,0,u8(1)),(11,0x84,u16(500))])
        (mobile.INBOX/'workout.fit').write_bytes(dated_fit(4,b,workout))
        mobile.scan()
        self.assertEqual(next(x for x in mobile.daily_health('2027-01-01')['totals']
                              if x['key']=='resting_calories')['measured']['recorded'],20)

if __name__=='__main__':unittest.main(verbosity=2)
