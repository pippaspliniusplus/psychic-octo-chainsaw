# SPDX-License-Identifier: GPL-3.0-or-later
"""Training readiness must come from a valid, dated watch-reported score."""
from test_counters import stamp
from test_health import dated_fit,msg,u8,u16,u32,session,Peer,FakeBlueZ
from test_training import timed,load_history,load,recovery,daily,trends
import fit,wellness,training,insights,mobile,oecommon,ble
import os,json,shutil,struct,time,unittest
E=fit.FIT_EPOCH_OFFSET

def readiness(t,score=None,level=None,extra=()):
    fields=list(extra)
    if score is not None: fields.append((0,2,u8(score)))
    if level is not None: fields.append((1,0,u8(level)))
    return timed(369,t,fields)

def decoded(created,*messages,kind=44):
    return wellness.decode(dated_fit(kind,created,*messages))

class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()

    def test_readiness_only_metrics_original_timestamp_and_band(self):
        a,b=stamp('2026-03-01',23,30),stamp('2026-03-05',12)
        raw=dated_fit(44,b,readiness(a,84,255))
        self.assertEqual(oecommon.validate(raw),'wellness')
        f=wellness.decode(raw)
        self.assertEqual(wellness.days(f),['2026-03-01'])
        self.assertEqual(f['first'],a+E)
        r=daily('2026-03-01',[f])['training_readiness']
        self.assertEqual(r['points'],[(29,84)])
        self.assertEqual(r['measured']['latest'],84)
        self.assertEqual(r['measured']['latest_stamp'],a+E)
        self.assertEqual(r['measured']['band_en'],'High')
        self.assertEqual(r['measured']['band_de'],'Hoch')
        self.assertEqual(r['range'],[0,100])
        self.assertEqual(r['unit'],'score')
        self.assertEqual(r['measured']['updates_today'],1)

    def test_score_bands_exact_boundaries_ignore_undocumented_enum(self):
        a=stamp('2026-03-01',12)
        for score,en,de in [(1,'Poor','Schlecht'),(24,'Poor','Schlecht'),
                            (25,'Low','Niedrig'),(49,'Low','Niedrig'),
                            (50,'Moderate','Mäßig'),(74,'Moderate','Mäßig'),
                            (75,'High','Hoch'),(94,'High','Hoch'),
                            (95,'Prime','Optimal'),(100,'Prime','Optimal')]:
            with self.subTest(score=score):
                f=decoded(a,readiness(a,score,99))
                z=daily('2026-03-01',[f])['training_readiness']['measured']
                self.assertEqual((z['latest'],z['band_en'],z['band_de']),(score,en,de))

    def test_missing_invalid_out_of_range_untimed_not_inferred(self):
        a=stamp('2026-03-02',8)
        bad=[readiness(a,0),readiness(a,101),readiness(a,255),
             readiness(None,84),readiness(42,84),readiness(0xffffffff,84),
             readiness(a,None,3),readiness(None,90,extra=[(20,0x86,u32(a))])]
        for m in bad:
            with self.subTest(message=m):
                with self.assertRaisesRegex(ValueError,'unsupported'):
                    oecommon.validate(dated_fit(44,a,m))
        # Neither training status, sleep, recovery, load nor readiness's
        # auxiliary fields are used to reconstruct a missing readiness score.
        f=decoded(a,*bad,load_history(a,7,500),load(a,300,200),recovery(a,0),
                  readiness(a,None,1,[(4,2,u8(95)),(7,0x84,u16(0)),(22,0x84,u16(300))]))
        r=daily('2026-03-02',[f])
        self.assertNotIn('training_readiness',r)
        self.assertEqual(r['recovery_time']['measured']['latest'],0)
        self.assertEqual(r['acute_load']['measured']['latest'],300)

    def test_multiple_intraday_updates_duplicates_and_actual_clock(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,readiness(a,40),readiness(a+3600,55),readiness(a+7200,75))
        g=decoded(a+10800,readiness(a+3600,60),readiness(a+10800,90))
        r=daily('2026-03-04',[g,f,g])['training_readiness']
        self.assertEqual(r['points'],[(29,90)])
        self.assertEqual(r['intraday']['points'],[(28800,40),(32400,60),(36000,75),(39600,90)])
        self.assertEqual(r['intraday']['range'],[0,100])
        self.assertEqual(r['intraday']['gap'],1)
        self.assertEqual(r['measured']['updates_today'],4)
        self.assertEqual((r['measured']['today_minimum'],r['measured']['today_maximum']),(40,90))
        self.assertEqual(r['measured']['latest_stamp'],a+E+10800)
        self.assertEqual(r['measured']['band_en'],'High')

    def test_historical_reading_not_carried_forward_into_period(self):
        a,b=stamp('2026-01-03',8),stamp('2026-03-02',8)
        f=decoded(b,readiness(a,90),readiness(b,42))
        r=daily('2026-02-20',[f])['training_readiness']
        self.assertEqual(r['measured']['latest'],90)
        self.assertEqual(r['measured']['latest_day'],'2026-01-03')
        self.assertFalse(r['points'])
        self.assertEqual(r['measured']['updates_today'],0)
        self.assertNotIn('intraday',r)
        self.assertFalse(trends('month','2026-02-01',[f]))
        self.assertFalse(daily('2026-01-02',[f]))

    def test_week_month_latest_daily_scores_and_equal_day_weighting(self):
        a,b,c=(stamp(d,8) for d in ('2026-01-01','2026-01-03','2026-01-05'))
        f=decoded(c,readiness(a,1),readiness(a+60,10),readiness(a+120,40),
                  readiness(b,80),readiness(c,100))
        w=trends('week','2026-01-01',[f,f])['training_readiness']
        self.assertEqual(w['points'],[(3,40),(5,80)])
        self.assertEqual(w['measured']['mean'],60)
        self.assertEqual(w['measured']['days'],2)
        m=trends('month','2026-01-01',[f,f])['training_readiness']
        self.assertEqual(m['points'],[(0,40),(2,80),(4,100)])
        self.assertEqual(m['range'],[0,100])
        self.assertEqual(m['measured']['days'],3)
        self.assertAlmostEqual(m['measured']['mean'],220/3)
        self.assertEqual((m['measured']['minimum'],m['measured']['maximum']),(40,100))
        self.assertEqual(m['measured']['latest'],100)
        self.assertEqual(m['measured']['band_en'],'Prime')

    def test_annual_means_of_latest_daily_scores_whiskers_and_gaps(self):
        a,b,c,d,e=(stamp(x,8) for x in ('2026-01-01','2026-01-02','2026-01-30','2026-03-10','2027-01-01'))
        f=decoded(e,readiness(a,99),readiness(a+60,30),readiness(b,60),
                  readiness(c,90),readiness(d,100),readiness(e,1))
        m=trends('year','2026-01-01',[f,f])['training_readiness']
        self.assertEqual(m['points'],[(0,60),(2,100)])
        self.assertEqual(m['ranges'],[(0,30,90),(2,100,100)])
        self.assertEqual(m['range'],[0,100])
        self.assertEqual(m['measured']['days'],4)
        self.assertEqual(m['measured']['mean'],70)
        self.assertNotEqual(m['measured']['mean'],80)
        self.assertEqual(m['measured']['latest'],100)
        self.assertEqual(m['measured']['latest_day'],'2026-03-10')
        self.assertEqual(m['measured']['band_en'],'Prime')
        self.assertNotIn('total',m['measured'])
        self.assertEqual(m['xmax'],11)

    def test_local_midnight_and_dst_intraday_clock(self):
        a,b=stamp('2026-03-28',23,59),stamp('2026-03-29',0)
        f=decoded(b,readiness(a,97),readiness(b,50),readiness(b+3600,58))
        r=daily('2026-03-29',[f])['training_readiness']
        self.assertEqual(r['points'],[(28,97),(29,58)])
        self.assertEqual(r['intraday']['points'],[(0,50),(3600,58)])
        self.assertEqual(r['intraday']['xmax'],23*3600)
        self.assertEqual(wellness.days(f),['2026-03-29','2026-03-28'])

    def test_cache_upgrade_and_activity_detection(self):
        a,b,c=(stamp(x,8) for x in ('2026-03-01','2026-03-04','2026-04-04'))
        path=mobile.INBOX/'readiness.fit';path.write_bytes(dated_fit(44,b,readiness(a,75)))
        path2=mobile.INBOX/'run.fit';path2.write_bytes(dated_fit(4,c,session(1),readiness(b,55)))
        # Old build omitted the score and rejected a readiness-only metrics file.
        with oecommon.database() as db:
            db.execute('INSERT INTO cache VALUES(?,?,?)',(str(path),'training-metrics-v11:old',json.dumps({'error':'unsupported'})))
        result=mobile.scan()
        self.assertEqual(result['wellness_count'],1)
        self.assertEqual(len(result['rows']),1)
        self.assertEqual(result['rows'][0]['day'],'2026-04-04')
        self.assertTrue(result['calendar_days']['2026-03-01']['wellness'])
        self.assertTrue(result['calendar_days']['2026-03-04']['wellness'])
        r={m['key']:m for m in mobile.daily_health('2026-03-04')['training']}
        self.assertEqual(r['training_readiness']['measured']['latest'],55)
        y=mobile.period_stats('year','2026-01-01')
        self.assertEqual(y['activity']['count'],1)
        metric=next(m for m in y['health']['charts'] if m['key']=='training_readiness')
        self.assertEqual(metric['points'],[(2,65)])
        path2.unlink()
        r={m['key']:m for m in mobile.daily_health('2026-03-04')['training']}
        self.assertEqual(r['training_readiness']['measured']['latest'],75)

    def test_ble_readiness_only_metrics_sync_and_duplicate_accounting(self):
        a=stamp('2026-03-03',8)
        files=[(44,dated_fit(44,a,readiness(a,82))),(44,dated_fit(44,a+60,readiness(a+60,85)))]
        def peer():
            p=Peer()
            p.files={i+1:d for i,(_,d) in enumerate(files)}
            p.files[0]=b''.join(struct.pack('<HBBHBBII',i+1,128,k,43+i,0,128,len(d),110+i)
                               for i,(k,d) in enumerate(files))
            return p
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['total'],r['wellness_added'],r['failed']),(2,2,0))
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['wellness_known'],r['skipped']),(2,2))
        mobile.scan()
        z=next(m['measured'] for m in mobile.daily_health('2026-03-03')['training'] if m['key']=='training_readiness')
        self.assertEqual((z['latest'],z['updates_today']),(85,2))

if __name__=='__main__':
    unittest.main()
