# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic max-met measurements: original dates, sparse graphs and cache."""
from test_counters import stamp
from test_health import dated_fit,msg,u8,u16,u32,session
import fit,wellness,insights,mobile,oecommon
import os,json,shutil,struct,time,unittest

def maxmet(t=None,vo2=None,age=None,category=None,sport=None,extra=()):
    fields=list(extra)
    for k,typ,encoder,value in (
        (0,0x86,u32,t),(2,0x84,u16,vo2),(3,1,lambda v:struct.pack('b',v),age),
        (8,0,u8,category),(5,0,u8,sport)):
        if value is not None: fields.append((k,typ,encoder(value)))
    return msg(229,fields)

def decoded(created,*messages):
    return wellness.decode(dated_fit(44,created,*messages))

def cards(day,files):
    return {m['key']:m for m in wellness.daily(day,files)['fitness']}

def trends(mode,anchor,files):
    return {m['key']:m for m in insights.report(mode,anchor,[],files)['health']['charts']}

class FitnessTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()

    def test_metrics_type_and_original_update_date(self):
        a,b=stamp('2026-03-01',23,30),stamp('2026-03-05',12)
        raw=dated_fit(44,b,maxmet(a,487,35,0))
        self.assertEqual(oecommon.validate(raw),'wellness')
        f=wellness.decode(raw)
        self.assertEqual(f['created'],b+fit.FIT_EPOCH_OFFSET)
        self.assertEqual(wellness.days(f),['2026-03-01'])
        self.assertEqual(f['first'],a+fit.FIT_EPOCH_OFFSET)
        r=cards('2026-03-01',[f])
        self.assertEqual(r['vo2_max']['measured']['latest'],48.7)
        self.assertEqual(r['fitness_age']['measured']['latest'],35)
        self.assertEqual(r['fitness_age']['points'],[(29,35)])

    def test_separate_categories_and_sport_fallback(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,maxmet(a,480,34,0),maxmet(a+60,512,None,1),
                  maxmet(a+120,516,None,sport=2),maxmet(a+180,490,None,sport=1))
        r=cards('2026-03-04',[f])
        self.assertEqual(r['vo2_max']['measured']['latest'],49)
        self.assertEqual(r['cycling_vo2_max']['measured']['latest'],51.6)
        self.assertEqual(r['fitness_age']['measured']['latest'],34)
        self.assertEqual(len(r['cycling_vo2_max']['points']),1)

    def test_invalid_missing_time_and_no_age_inference(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,maxmet(None,510,32),maxmet(100,480,34),
                  maxmet(0xffffffff,480,35),maxmet(a,65535,127),
                  maxmet(a+1,0,-1),maxmet(a+2,500,0,9),
                  msg(79,[(253,0x86,u32(a)),(1,2,u8(36))]),
                  maxmet(a+3,480,None))
        self.assertEqual(list(cards('2026-03-04',[f])),['vo2_max'])
        self.assertEqual(f['fitness'],[(a+3+fit.FIT_EPOCH_OFFSET,'vo2_max',48)])

    def test_latest_as_of_day_30day_chart_not_future_or_filled(self):
        a,b,c=(stamp(d,12) for d in ('2026-01-02','2026-03-05','2026-03-10'))
        f=decoded(c,maxmet(a,430,45),maxmet(b,451,41),maxmet(c,460,40))
        r=cards('2026-03-08',[f])
        self.assertEqual(r['vo2_max']['points'],[(26,45.1)])
        self.assertEqual(r['vo2_max']['measured']['latest_day'],'2026-03-05')
        r=cards('2026-02-15',[f])
        self.assertEqual(r['fitness_age']['points'],[])
        self.assertEqual(r['fitness_age']['measured']['latest_day'],'2026-01-02')
        self.assertEqual(cards('2026-01-01',[f]),{})

    def test_overlapping_files_latest_record_and_conflict(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,maxmet(a,480,34),maxmet(a+60,481,33))
        g=decoded(a+3600,maxmet(a+60,482,32))
        for files in ([f,g,f,g],[g,f]):
            r=cards('2026-03-04',files)
            self.assertEqual(r['vo2_max']['points'],[(29,48.2)])
            self.assertEqual(r['fitness_age']['measured']['latest'],32)

    def test_week_month_year_sparse_latest_not_means(self):
        a,b,c,d,e=(stamp(x,12) for x in ('2026-01-01','2026-01-03','2026-01-20','2026-03-02','2027-01-01'))
        f=decoded(e,maxmet(a,400,40),maxmet(a+60,410,39),
                  maxmet(b,420,38),maxmet(c,440,37),maxmet(d,460,35),maxmet(e,500,30))
        w=trends('week','2026-01-01',[f,f])
        self.assertEqual(w['vo2_max']['points'],[(3,41),(5,42)])
        self.assertEqual(w['fitness_age']['measured']['days'],2)
        m=trends('month','2026-01-01',[f])
        self.assertEqual(m['vo2_max']['points'],[(0,41),(2,42),(19,44)])
        self.assertEqual(m['vo2_max']['measured']['change'],3)
        y=trends('year','2026-01-01',[f])
        self.assertEqual(y['vo2_max']['points'],[(0,44),(2,46)])
        self.assertEqual(y['fitness_age']['points'],[(0,37),(2,35)])
        self.assertEqual(y['vo2_max']['measured']['latest_day'],'2026-03-02')
        self.assertEqual(y['vo2_max']['measured']['first_day'],'2026-01-01')
        self.assertEqual(y['vo2_max']['measured']['days'],4)
        self.assertEqual(y['vo2_max']['measured']['change'],5)
        self.assertEqual(y['fitness_age']['measured']['change'],-4)
        self.assertNotIn('mean',y['vo2_max']['measured'])
        self.assertEqual(trends('month','2026-02-01',[f]),{})

    def test_single_value_has_no_change(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,maxmet(a,430,41))
        for mode in ('week','month','year'):
            self.assertNotIn('change',trends(mode,'2026-03-04',[f])['fitness_age']['measured'])

    def test_cache_upgrade_activity_and_wellness_calendar(self):
        a,b,c=(stamp(x,12) for x in ('2026-03-01','2026-03-04','2026-04-04'))
        path=mobile.INBOX/'metrics.fit';path.write_bytes(dated_fit(44,b,maxmet(a,440,40)))
        path2=mobile.INBOX/'run.fit';path2.write_bytes(dated_fit(4,c,session(1),maxmet(b,460,38)))
        # Old build rejected the first file and omitted fitness from activities.
        with oecommon.database() as db:
            db.execute('INSERT INTO cache VALUES(?,?,?)',(str(path),'monitor-calorie-split-v8:old',json.dumps({'error':'unsupported'})))
        result=mobile.scan()
        self.assertEqual(result['wellness_count'],1)
        self.assertEqual(len(result['rows']),1)
        self.assertEqual(result['rows'][0]['day'],'2026-04-04')
        self.assertTrue(result['calendar_days']['2026-03-01']['wellness'])
        self.assertTrue(result['calendar_days']['2026-03-04']['wellness'])
        self.assertEqual(mobile.daily_health('2026-03-04')['fitness'][0]['measured']['latest'],46)
        # Compact history is still available long after raw daily files age out.
        self.assertEqual(mobile.daily_health('2026-06-01')['fitness'][0]['measured']['latest_day'],'2026-03-04')
        y=mobile.period_stats('year','2026-01-01')
        self.assertEqual(y['activity']['count'],1)
        v=next(m for m in y['health']['charts'] if m['key']=='vo2_max')
        self.assertEqual(v['points'],[(2,46)])
        path2.unlink()
        self.assertEqual(mobile.daily_health('2026-03-04')['fitness'][0]['measured']['latest'],44)

    def test_no_reading_in_unrelated_metrics(self):
        with self.assertRaisesRegex(ValueError,'unsupported'):
            oecommon.validate(dated_fit(44,stamp('2026-01-01'),msg(79,[(1,2,u8(36))])))

if __name__=='__main__':
    unittest.main()
