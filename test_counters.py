# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for local monitoring counts and interval credits."""
from test_health import dated_fit,msg,u8,u16,u32
import datetime as dt
import os,json,shutil,time,unittest
import fit,wellness,insights,mobile,oecommon

E=fit.FIT_EPOCH_OFFSET
def stamp(day,hour=0,minute=0):
    return int(dt.datetime.combine(dt.date.fromisoformat(day),
                                  dt.time(hour,minute)).timestamp())-E
def monitoring(t=None,kind=None,packed=None,steps=None,low=None,cal=None,active=None,moderate=None,vigorous=None,extra=()):
    fields=list(extra)
    for k,typ,encoder,value in (
        (253,0x86,u32,t),(5,0,u8,kind),(24,13,u8,packed),(3,0x86,u32,steps),
        (9,0x84,u16,low),(1,0x84,u16,cal),(19,0x84,u16,active),
        (33,0x84,u16,moderate),(34,0x84,u16,vigorous)):
        if value is not None: fields.append((k,typ,encoder(value)))
    return msg(55,fields)
def decoded(created,*messages):
    return wellness.decode(dated_fit(32,created,*messages))
def totals(day,files):
    return {m['key']:m for m in wellness.daily(day,files)['totals']}
def values(day,files):
    return {k:v['measured']['recorded'] for k,v in totals(day,files).items()}
def trends(mode,anchor,files):
    return {m['key']:m for m in insights.report(mode,anchor,[],files)['health']['charts']}
class CounterTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def test_typed_totals_full_compressed_and_midnight(self):
        a,b,c=stamp('2026-01-01',8),stamp('2026-01-01',12),stamp('2026-01-02')
        f=decoded(a,monitoring(a,kind=6,steps=100,cal=10,active=5,moderate=2),
                  monitoring(b,packed=6|(3<<5),low=160,cal=20,active=10,vigorous=3),
                  monitoring(kind=1,steps=40,cal=4,active=3),
                  monitoring(kind=2,steps=3000,low=3200,cal=20,active=12),
                  monitoring(c,kind=6,steps=200,cal=50,active=20,moderate=0),
                  monitoring(kind=8,cal=900,active=0))
        self.assertEqual(values('2026-01-01',[f]),dict(steps=240,calories=974,active_calories=35,resting_calories=939,intensity_minutes=8))
        self.assertEqual(values('2026-01-02',[f]),{})
        self.assertEqual(wellness.days(f),['2026-01-01'])
        m=totals('2026-01-01',[f])['intensity_minutes']
        self.assertEqual((m['moderate'],m['vigorous']),(2,3))
        self.assertEqual(totals('2026-01-01',[f])['steps']['through'],c+E)
    def test_overlap_duplicate_and_updated_fields(self):
        a=stamp('2026-02-02',8);b=a+60
        f=decoded(a,monitoring(a,kind=6,steps=100,cal=100,moderate=2),
                  monitoring(b,kind=6,steps=130,cal=101,vigorous=1))
        g=decoded(b,monitoring(b,kind=6,low=135,active=2,vigorous=2))
        want=dict(steps=135,calories=101,active_calories=2,resting_calories=99,intensity_minutes=6)
        self.assertEqual(values('2026-02-02',[f,g,f,g]),want)
    def test_rollover_reset_and_mixed_counters(self):
        a=stamp('2026-03-01',10)
        f=decoded(a,monitoring(a,kind=6,steps=65500),
                  monitoring(a+60,kind=6,low=50),
                  monitoring(a+120,kind=6,steps=25),
                  monitoring(a+180,kind=6,steps=45),
                  monitoring(a+190,low=500))
        r=totals('2026-03-01',[f])['steps']
        self.assertEqual(r['measured']['recorded'],65606)
        self.assertTrue(r['partial'])
        p=trends('month','2026-03-01',[f])['steps']
        self.assertEqual(p['partial'],[[0,0,1]])
    def test_compressed_time_and_no_untimed_invention(self):
        a=stamp('2026-04-04',9)
        f=decoded(a,monitoring(kind=6,steps=9000),
                  monitoring(a,kind=6,steps=50),
                  monitoring(kind=6,low=60,extra=[(26,0x84,u16((a+60)%65536))]),
                  monitoring(kind=6,low=75,extra=[(25,2,u8(((a+120)//60)%256))]))
        self.assertEqual(values('2026-04-04',[f]),{'steps':75})
    def test_zero_missing_invalid_and_wrong_fields(self):
        a=stamp('2026-04-01',12)
        f=decoded(a,monitoring(a,kind=6,steps=0,cal=65535,active=0,moderate=0,vigorous=65535),
                  monitoring(a+60,kind=5,steps=700,extra=[(28,2,u8(90)),(37,0x84,u16(120)),(38,0x84,u16(80))]),
                  msg(103,[(253,0x86,u32(a)),(5,0x84,u16(1500))]))
        self.assertEqual(values('2026-04-01',[f]),dict(steps=0,active_calories=0,intensity_minutes=0))
        b=stamp('2026-04-02',12)
        g=decoded(b,monitoring(b,kind=2,steps=1000,extra=[(28,2,u8(50)),(37,0x84,u16(80))]))
        self.assertEqual(values('2026-04-02',[g]),{})
    def test_stats_sums_day_mean_and_missing_dates(self):
        a,b,c=(stamp(d,12) for d in ('2026-01-01','2026-01-03','2026-02-01'))
        f=decoded(a,monitoring(a,kind=6,steps=100,cal=200,moderate=3,vigorous=1),
                  monitoring(a+60,kind=6,steps=200,cal=220,moderate=2),
                  monitoring(b,kind=6,steps=0,cal=100,moderate=0),
                  monitoring(c,kind=6,steps=300,cal=600,vigorous=2))
        for mode,anchor in [('week','2026-01-01'),('month','2026-01-01')]:
            r=trends(mode,anchor,[f,f])
            self.assertEqual(r['steps']['measured']['total'],200)
            self.assertEqual(r['steps']['measured']['days'],2)
            self.assertEqual(r['steps']['measured']['mean'],100)
            self.assertEqual([v for _,v in r['steps']['points']],[200,0])
            self.assertEqual(r['calories']['measured']['total'],320)
            self.assertEqual(r['intensity_minutes']['measured']['total'],7)
        y=trends('year','2026-01-01',[f,f])
        self.assertEqual(y['steps']['points'],[(0,200),(1,300)])
        self.assertEqual(y['steps']['measured']['total'],500)
        self.assertAlmostEqual(y['steps']['measured']['mean'],500/3)
        self.assertEqual(y['calories']['points'],[(0,320),(1,600)])
        self.assertEqual(y['intensity_minutes']['measured']['total'],11)
        self.assertEqual(y['intensity_minutes']['measured']['moderate'],5)
        self.assertEqual(y['intensity_minutes']['measured']['vigorous'],3)
        self.assertEqual(y['steps']['mode'],'bar')
        self.assertEqual(y['steps']['measured']['days'],3)
        self.assertEqual(y['steps']['partial'],[[0,2,31],[1,1,28]])
    def test_cache_upgrade_and_year_end_midnight(self):
        a=stamp('2027-01-01');b=a+60
        p=mobile.INBOX/'monitor.fit'
        p.write_bytes(dated_fit(32,a,monitoring(a,kind=6,steps=1234,cal=234,moderate=10),
                                   monitoring(b,kind=6,steps=5,cal=2,vigorous=1)))
        mobile.scan()
        # Simulate an existing, older decoder cache. Scan must rebuild it.
        with oecommon.database(mobile.INBOX.parent) as db:
            db.execute("UPDATE cache SET signature='fit-creation-v5:old'")
            db.execute("UPDATE wellness_cache SET signature='fit-creation-v5:old',content='{}'")
        scan=mobile.scan()
        self.assertIn('2026-12-31',scan['wellness_days'])
        self.assertIn('2027-01-01',scan['wellness_days'])
        day=mobile.daily_health('2026-12-31')
        self.assertEqual(day['totals'][0]['measured']['recorded'],1234)
        for year,n,month in [('2026',1234,11),('2027',5,0)]:
            p=mobile.period_stats('year',year+'-01-01')
            c=next(x for x in p['health']['charts'] if x['key']=='steps')
            self.assertEqual(c['points'],[(month,n)])
        self.assertEqual(mobile.period_stats('year','2026-01-01')['activity']['count'],0)
    def test_dst_day_end(self):
        a=stamp('2026-03-29',10);end=stamp('2026-03-30')
        f=decoded(a,monitoring(a,kind=6,steps=100),monitoring(end,kind=6,steps=120))
        c=totals('2026-03-29',[f])['steps']
        self.assertEqual(c['xmax'],23*3600)
        self.assertEqual(c['points'][-1],[23*3600-1,120])

if __name__=='__main__':unittest.main(verbosity=2)
