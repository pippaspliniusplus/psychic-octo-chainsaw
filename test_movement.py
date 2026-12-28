# SPDX-License-Identifier: GPL-3.0-or-later
"""FIT monitoring walking distance and explicit floor-estimate tests."""
from test_counters import stamp,monitoring,decoded,totals,values,trends
from test_health import dated_fit,msg,u8,u16,u32
import os,shutil,time,unittest
import fit,wellness,insights,mobile,oecommon

E=fit.FIT_EPOCH_OFFSET
def move(t=None,kind=None,packed=None,distance=None,low=None,ascent=None,extra=()):
    fields=list(extra)
    for k,typ,encoder,value in (
        (2,0x86,u32,distance),(8,0x84,u16,low),(35,0x86,u32,ascent)):
        if value is not None:
            fields.append((k,typ,encoder(value)))
    return monitoring(t,kind,packed,extra=fields)

class MovementTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def test_only_walking_distance_and_global_ascent(self):
        a,b,c=stamp('2026-01-02',8),stamp('2026-01-02',12),stamp('2026-01-03')
        f=decoded(a,move(a,kind=6,distance=125000,ascent=3200),
                  move(a,kind=1,distance=300000,ascent=3200),
                  move(a,kind=2,distance=400000,ascent=3200),
                  move(b,packed=6|(3<<5),distance=240000,ascent=6200),
                  move(b,kind=0,distance=1000000,ascent=6200),
                  move(b,distance=5000000,ascent=6200),
                  move(c,kind=6,distance=345000,ascent=9300),
                  move(c,kind=7,ascent=9300))
        result=totals('2026-01-02',[f,f])
        self.assertAlmostEqual(result['walking_distance']['measured']['recorded'],3.45)
        self.assertEqual(result['floors_climbed']['measured']['recorded'],3)
        self.assertEqual(result['floors_climbed']['measured']['ascent_m'],9.3)
        self.assertTrue(result['floors_climbed']['estimated'])
        self.assertFalse(result['floors_climbed']['partial'])
        self.assertEqual(result['walking_distance']['through'],c+E)
        self.assertEqual(values('2026-01-03',[f]),{})
        self.assertEqual(wellness.days(f),['2026-01-02'])
    def test_compressed_distance_wrap_at_655_metres(self):
        a=stamp('2026-03-01',10)
        # 630 m, 665.36 m, 765.36 m: 16-bit low part wraps at 655.36 m.
        f=decoded(a,move(a,kind=6,distance=63000),
                  move(a+60,kind=6,low=1000),
                  move(a+120,packed=6,low=11000))
        r=totals('2026-03-01',[f])['walking_distance']
        self.assertEqual([x[1] for x in r['points']],[0.63,.66536,.76536])
        self.assertAlmostEqual(r['measured']['recorded'],.76536)
        self.assertFalse(r['partial'])
        # A wrap can be known even when it didn't start in the last 4096 cm.
        g=decoded(a,move(a,kind=6,distance=55000),
                  move(a+60,kind=6,low=5000))
        self.assertAlmostEqual(values('2026-03-01',[g])['walking_distance'],.70536)
    def test_compressed_partial_and_full_anchor(self):
        a=stamp('2026-03-02',10)
        f=decoded(a,move(a,kind=6,low=1000),move(a+60,kind=6,low=9000))
        r=totals('2026-03-02',[f])['walking_distance']
        self.assertTrue(r['partial'])
        self.assertAlmostEqual(r['measured']['recorded'],.09)
        # Multiple wraps could be hidden in a long gap.
        g=decoded(a,move(a,kind=6,distance=100000),
                  move(a+3600,kind=6,low=45000))
        r=totals('2026-03-02',[g])['walking_distance']
        self.assertTrue(r['partial'])
        self.assertAlmostEqual(r['measured']['recorded'],1.10536)
        h=decoded(a+3700,move(a+3700,kind=6,distance=241608))
        r=totals('2026-03-02',[g,h])['walking_distance']
        self.assertFalse(r['partial'])
        self.assertAlmostEqual(r['measured']['recorded'],2.41608)
        # A later full anchor resolves initial ambiguous high bits as well.
        full=decoded(a+120,move(a+120,kind=6,distance=147000))
        r=totals('2026-03-02',[f,full])['walking_distance']
        self.assertFalse(r['partial'])
        self.assertAlmostEqual(r['measured']['recorded'],1.47)
    def test_counter_correction_and_implausible_compressed(self):
        a=stamp('2026-03-03',9)
        f=decoded(a,move(a,kind=6,distance=60000,ascent=9000),
                  move(a+1,kind=6,low=1000), # 65.36 m in a second; not credible.
                  move(a+60,kind=6,distance=50000,ascent=6000),
                  move(a+120,kind=6,distance=70000,ascent=9200))
        r=totals('2026-03-03',[f])
        self.assertTrue(r['walking_distance']['partial'])
        self.assertAlmostEqual(r['walking_distance']['measured']['recorded'],.7)
        self.assertEqual(len(r['walking_distance']['points']),3)
        self.assertTrue(r['floors_climbed']['partial'])
        self.assertEqual(r['floors_climbed']['measured']['ascent_m'],9.2)
        self.assertEqual(r['floors_climbed']['measured']['recorded'],3)
    def test_overlap_and_same_timestamp_conflict(self):
        a=stamp('2026-03-04',9);b=a+60
        f=decoded(a,move(a,kind=6,distance=100000,ascent=3000),
                  move(b,kind=6,distance=110000,ascent=6000))
        # Newer field at same timestamp corrects distance; identical global
        # ascent copied to several modes must not add another floor.
        g=decoded(b,move(b,kind=6,distance=120000,ascent=6000),
                  move(b,kind=8,ascent=6000),move(b,kind=1,ascent=6000))
        r=totals('2026-03-04',[g,f,g,f])
        self.assertAlmostEqual(r['walking_distance']['measured']['recorded'],1.2)
        self.assertEqual(r['floors_climbed']['measured']['recorded'],2)
        self.assertFalse(r['floors_climbed']['partial'])
        h=decoded(b+1,move(b,kind=2,ascent=9000))
        r=totals('2026-03-04',[f,g,h])['floors_climbed']
        self.assertEqual(r['measured']['recorded'],2)
        self.assertTrue(r['partial'])
    def test_zero_missing_invalid_untyped_and_unrelated_ascent(self):
        a=stamp('2026-04-01',12)
        f=decoded(a,move(a,kind=6,distance=0,ascent=0),
                  move(a+60,kind=6,distance=4294967295,low=65535,ascent=4294967295))
        self.assertEqual(values('2026-04-01',[f]),{'walking_distance':0,'floors_climbed':0})
        b=stamp('2026-04-02',12)
        g=decoded(b,move(b,kind=6,extra=[(31,0x86,u32(25000)),(36,0x86,u32(10000))]),
                  move(b,kind=1,distance=100000),move(b,distance=100000),
                  move(b,kind=0,low=50000))
        self.assertEqual(values('2026-04-02',[g]),{})
        # Ascent below 3 m is a recorded zero estimate, not a missing value.
        h=decoded(b,move(b,ascent=2999))
        r=totals('2026-04-02',[h])['floors_climbed']
        self.assertEqual(r['measured']['recorded'],0)
        self.assertEqual(r['measured']['ascent_m'],2.999)
    def test_period_totals_means_daily_floor_rounding_and_gaps(self):
        a,b,c=(stamp(d,12) for d in ('2026-01-01','2026-01-03','2026-02-01'))
        f=decoded(a,move(a,kind=6,distance=100000,ascent=5900),
                  move(a+60,kind=6,distance=220000),move(b,kind=6,distance=0,ascent=2900),
                  move(c,kind=6,distance=400000,ascent=9100))
        for mode in ('week','month'):
            r=trends(mode,'2026-01-01',[f,f])
            self.assertAlmostEqual(r['walking_distance']['measured']['total'],2.2)
            self.assertAlmostEqual(r['walking_distance']['measured']['mean'],1.1)
            self.assertEqual(r['walking_distance']['measured']['days'],2)
            self.assertEqual([v for _,v in r['walking_distance']['points']],[2.2,0])
            self.assertEqual(r['floors_climbed']['measured']['total'],1)
            self.assertAlmostEqual(r['floors_climbed']['measured']['ascent_m'],8.8)
            self.assertTrue(r['floors_climbed']['estimated'])
        r=trends('year','2026-01-01',[f,f])
        self.assertEqual(r['walking_distance']['points'],[(0,2.2),(1,4.0)])
        self.assertAlmostEqual(r['walking_distance']['measured']['total'],6.2)
        self.assertAlmostEqual(r['walking_distance']['measured']['mean'],6.2/3)
        self.assertEqual(r['floors_climbed']['points'],[(0,1),(1,3)])
        self.assertEqual(r['floors_climbed']['measured']['total'],4)
        self.assertEqual(r['floors_climbed']['measured']['days'],3)
        self.assertAlmostEqual(r['floors_climbed']['measured']['ascent_m'],17.9)
        self.assertTrue(r['floors_climbed']['estimated'])
        self.assertEqual(r['floors_climbed']['partial'],[[0,2,31],[1,1,28]])
    def test_cache_upgrade_and_year_boundary_workout_separation(self):
        a=stamp('2027-01-01');b=a+60
        p=mobile.INBOX/'movement.fit'
        p.write_bytes(dated_fit(32,a,move(a,kind=6,distance=123400,ascent=6000),
                                   move(b,kind=6,distance=5000,ascent=3000)))
        mobile.scan()
        # Emulate an older cached decoder record.
        with oecommon.database(mobile.INBOX.parent) as db:
            db.execute("UPDATE cache SET signature='monitor-counters-v6:old'")
            db.execute("UPDATE wellness_cache SET signature='monitor-counters-v6:old',content='{}'")
        # A separate workout contains distance and actual session floor
        # count; it must not be added to daily monitoring totals.
        workout=msg(18,[(2,0x86,u32(a)),(5,0,u8(11)),(9,0x86,u32(100000)),
                        (22,0x84,u16(120)),(157,0x84,u16(40))])
        (mobile.INBOX/'workout.fit').write_bytes(dated_fit(4,a,workout))
        scan=mobile.scan()
        self.assertIn('2026-12-31',scan['wellness_days'])
        self.assertIn('2027-01-01',scan['wellness_days'])
        day=mobile.daily_health('2026-12-31')
        t={m['key']:m['measured']['recorded'] for m in day['totals']}
        self.assertEqual(t,{'walking_distance':1.234,'floors_climbed':2})
        for year,n,month,floors in [('2026',1.234,11,2),('2027',.05,0,1)]:
            p=mobile.period_stats('year',year+'-01-01')
            c={x['key']:x for x in p['health']['charts']}
            self.assertEqual(c['walking_distance']['points'],[(month,n)])
            self.assertEqual(c['floors_climbed']['points'],[(month,floors)])
        self.assertEqual(mobile.period_stats('year','2027-01-01')['activity']['count'],1)
    def test_dst_boundary(self):
        a=stamp('2026-03-29',10);end=stamp('2026-03-30')
        f=decoded(a,move(a,kind=6,distance=100000,ascent=3000),
                  move(end,kind=6,distance=120000,ascent=6500))
        r=totals('2026-03-29',[f])
        self.assertEqual(r['walking_distance']['xmax'],23*3600)
        self.assertEqual(r['walking_distance']['points'][-1],[23*3600-1,1.2])
        self.assertEqual(r['floors_climbed']['points'][-1],[23*3600-1,2])

if __name__=='__main__':unittest.main(verbosity=2)
