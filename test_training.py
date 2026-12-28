# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic FIT validation for training status, load and recovery estimates."""
from test_counters import stamp
from test_health import dated_fit,msg,u8,u16,u32,session,Peer,FakeBlueZ
import fit,wellness,training,insights,mobile,oecommon,ble
import os,json,shutil,struct,time,unittest
E=fit.FIT_EPOCH_OFFSET

def timed(n,t,values):
    fields=[] if t is None else [(253,0x86,u32(t))]
    fields.extend(values)
    return msg(n,fields)

def load_history(t,status=None,weekly=None):
    fields=[]
    if status is not None: fields.append((2,0,u8(status)))
    if weekly is not None: fields.append((5,0x84,u16(weekly)))
    return timed(232,t,fields)

def load(t,acute=None,chronic=None):
    fields=[]
    if acute is not None: fields.append((3,0x84,u16(acute)))
    if chronic is not None: fields.append((4,0x84,u16(chronic)))
    return timed(378,t,fields)

def recovery(t,minutes):
    return msg(284,([(1,0x86,u32(t))] if t is not None else [])+[(0,0x84,u16(minutes))])

def echo(n,t,field,value):
    return timed(n,t,[(field,0x84,u16(value))])

def decoded(created,*messages,kind=44):
    return wellness.decode(dated_fit(kind,created,*messages))

def daily(day,files):
    return {m['key']:m for m in wellness.daily(day,files)['training']}

def trends(mode,anchor,files):
    return {m['key']:m for m in insights.report(mode,anchor,[],files)['health']['charts']}

class TrainingTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()

    def test_metrics_classification_actual_dates_and_units(self):
        a,b=stamp('2026-03-01',23,30),stamp('2026-03-05',12)
        raw=dated_fit(44,b,load_history(a,7,450),load(a,400,300),recovery(a,165))
        self.assertEqual(oecommon.validate(raw),'wellness')
        f=wellness.decode(raw)
        self.assertEqual(wellness.days(f),['2026-03-01'])
        self.assertEqual(f['first'],a+E)
        r=daily('2026-03-01',[f])
        self.assertEqual(r['training_status']['measured']['latest_en'],'Productive')
        self.assertEqual(r['training_status']['measured']['latest_code'],7)
        self.assertEqual(r['weekly_load']['measured']['latest'],450)
        self.assertEqual(r['acute_load']['measured']['latest'],400)
        self.assertEqual(r['chronic_load']['measured']['latest'],300)
        self.assertEqual(r['recovery_time']['measured']['latest'],2.75)
        self.assertEqual(r['recovery_time']['measured']['latest_stamp'],a+E)
        self.assertEqual(r['recovery_time']['unit'],'h')

    def test_zero_missing_invalid_unknown_and_provisional_codes(self):
        a=stamp('2026-03-02',8)
        f=decoded(a,load_history(a,0,0),load(a,0,0),recovery(a,0),
                  load_history(a+60,255,65535),load(a+60,65535,65535),
                  recovery(a+60,65535),recovery(None,90),recovery(42,120),
                  load_history(None,7,500),load(42,300,200))
        r=daily('2026-03-02',[f])
        self.assertEqual(r['training_status']['measured']['latest_code'],0)
        self.assertTrue(r['training_status']['measured']['provisional'])
        for key in ('weekly_load','acute_load','chronic_load','recovery_time'):
            self.assertEqual(r[key]['measured']['latest'],0)
        g=decoded(a,load_history(a,12,None))
        r=daily('2026-03-02',[g])['training_status']
        self.assertEqual(r['points'],[(29,9)])
        self.assertEqual(r['measured']['latest_code'],12)
        self.assertEqual(r['measured']['latest_en'],'Unknown code')
        x=decoded(a,load_history(a,None,50))
        self.assertNotIn('training_status',daily('2026-03-02',[x]))

    def test_auxiliary_recovery_and_acute_source_priority(self):
        a=stamp('2026-03-04',8)
        f=decoded(a,load(a,300,200),recovery(a,120))
        # A newer file with lower-priority copies must not replace dedicated
        # records at the same timestamp; later readings are still respected.
        g=decoded(a+600,echo(369,a,22,250),echo(357,a,2,90),
                  echo(140,a+60,9,180),echo(79,a+120,8,150),
                  echo(369,a+180,7,60),echo(369,a+180,22,330))
        merged=training.merge([g,f,g])
        self.assertEqual(merged['acute_load'][a+E],300)
        self.assertEqual(merged['recovery_time'][a+E],120)
        self.assertEqual(merged['recovery_time'][a+E+60],180)
        self.assertEqual(merged['recovery_time'][a+E+120],150)
        r=daily('2026-03-04',[g,f])['recovery_time']
        self.assertEqual(r['measured']['latest'],1)
        self.assertEqual([v for _,v in r['intraday']['points']],[2,3,2.5,1])
        self.assertEqual(r['intraday']['gap'],1)
        self.assertEqual(daily('2026-03-04',[f,g])['acute_load']['measured']['latest'],330)

    def test_no_inferred_countdown_or_carry_forward_in_statistics(self):
        a,b=stamp('2026-01-03',8),stamp('2026-03-02',8)
        f=decoded(b,recovery(a,90),load(a,400,300),load_history(a,5,440),recovery(b,180))
        r=daily('2026-02-20',[f])
        self.assertEqual(r['recovery_time']['measured']['latest'],1.5)
        self.assertEqual(r['recovery_time']['measured']['latest_day'],'2026-01-03')
        self.assertFalse(r['recovery_time']['points'])
        self.assertFalse(trends('month','2026-02-01',[f]))
        self.assertFalse(daily('2026-01-02',[f]))
        self.assertEqual(daily('2026-03-03',[f])['recovery_time']['measured']['latest'],3)

    def test_week_month_last_per_day_status_counts_not_numeric_scores(self):
        a,b,c=(stamp(d,8) for d in ('2026-01-01','2026-01-03','2026-01-05'))
        f=decoded(c,load_history(a,7,450),load_history(a+60,5,460),
                  load_history(b,7,500),load_history(c,2,520),recovery(a,180),
                  recovery(a+60,120),recovery(b,60),recovery(c,0),
                  load(a,410,300),load(b,430,310))
        w=trends('week','2026-01-01',[f,f])
        self.assertEqual(w['weekly_load']['points'],[(3,460),(5,500)])
        self.assertEqual(w['recovery_time']['points'],[(3,2),(5,1)])
        self.assertEqual(w['training_status']['mode'],'training_status')
        self.assertEqual(w['training_status']['points'],[(3,5),(5,7)])
        m=trends('month','2026-01-01',[f])
        z=m['training_status']['measured']
        self.assertEqual(m['training_status']['points'],[(0,5),(2,7),(4,2)])
        self.assertEqual(z['counts'],[1,1,1])
        self.assertEqual(z['provisional_days'],1)
        self.assertEqual(z['days'],3)
        self.assertNotIn('mean',z)
        self.assertNotIn('total',m['weekly_load']['measured'])
        self.assertEqual(m['recovery_time']['measured']['minimum'],0)

    def test_annual_last_monthly_estimates_and_stacked_status(self):
        a,b,c,d,e=(stamp(x,8) for x in ('2026-01-01','2026-01-02','2026-01-30','2026-03-10','2027-01-01'))
        f=decoded(e,load_history(a,5,300),load_history(b,5,350),load_history(c,7,400),
                  load_history(d,1,500),load_history(e,3,700),
                  load(a,100,120),load(b,200,130),load(c,300,140),load(d,400,200),
                  recovery(a,120),recovery(b,180),recovery(c,60),recovery(d,0))
        y=trends('year','2026-01-01',[f])
        self.assertEqual(y['weekly_load']['points'],[(0,400),(2,500)])
        self.assertEqual(y['acute_load']['points'],[(0,300),(2,400)])
        self.assertEqual(y['chronic_load']['points'],[(0,140),(2,200)])
        self.assertEqual(y['recovery_time']['points'],[(0,1),(2,0)])
        self.assertEqual(y['recovery_time']['measured']['maximum'],3)
        self.assertEqual(y['weekly_load']['measured']['latest_day'],'2026-03-10')
        self.assertEqual(y['weekly_load']['measured']['days'],4)
        s=y['training_status']
        self.assertEqual(s['mode'],'status_months')
        self.assertEqual([x['value'] for x in s['categories']],[1,5,7])
        self.assertEqual(s['stacks'],[[0,[0,2,1]],[2,[1,0,0]]])
        self.assertEqual(s['measured']['counts'],[1,2,1])
        self.assertEqual(s['measured']['latest_code'],1)
        self.assertEqual(s['measured']['days'],4)

    def test_duplicate_updates_and_midnight(self):
        a,b=stamp('2026-03-28',23,59),stamp('2026-03-29',0)
        f=decoded(a,load_history(a,5,230),recovery(a,60),recovery(b,45))
        g=decoded(b,recovery(b,30),load_history(b,7,270))
        r=daily('2026-03-29',[f,f,g])
        self.assertEqual(r['recovery_time']['points'],[(28,1),(29,0.5)])
        self.assertEqual(r['training_status']['points'],[(28,5),(29,7)])
        self.assertEqual(wellness.days(f),['2026-03-29','2026-03-28'])

    def test_cache_upgrade_activity_data_and_deletion(self):
        a,b,c=(stamp(x,8) for x in ('2026-03-01','2026-03-04','2026-04-04'))
        path=mobile.INBOX/'metrics.fit';path.write_bytes(dated_fit(44,b,load_history(a,7,440),recovery(a,120)))
        path2=mobile.INBOX/'run.fit';path2.write_bytes(dated_fit(4,c,session(1),echo(140,b,9,180)))
        with oecommon.database() as db:
            db.execute('INSERT INTO cache VALUES(?,?,?)',(str(path),'breathing-metrics-v10:old',json.dumps({'error':'unsupported'})))
        result=mobile.scan()
        self.assertEqual(result['wellness_count'],1)
        self.assertEqual(len(result['rows']),1)
        self.assertEqual(result['rows'][0]['day'],'2026-04-04')
        self.assertTrue(result['calendar_days']['2026-03-01']['wellness'])
        self.assertTrue(result['calendar_days']['2026-03-04']['wellness'])
        r={m['key']:m for m in mobile.daily_health('2026-03-04')['training']}
        self.assertEqual(r['recovery_time']['measured']['latest'],3)
        self.assertEqual(r['weekly_load']['measured']['latest'],440)
        y=mobile.period_stats('year','2026-01-01')
        self.assertEqual(y['activity']['count'],1)
        metric=next(m for m in y['health']['charts'] if m['key']=='recovery_time')
        self.assertEqual(metric['points'],[(2,3)])
        path2.unlink()
        r={m['key']:m for m in mobile.daily_health('2026-03-04')['training']}
        self.assertEqual(r['recovery_time']['measured']['latest'],2)

    def test_unrelated_user_metrics_and_untimed_not_wellness(self):
        a=stamp('2026-01-01')
        for bad in (timed(79,a,[(1,2,u8(36))]),load_history(None,7,300),load_history(a,255,65535)):
            with self.assertRaisesRegex(ValueError,'unsupported'):
                oecommon.validate(dated_fit(44,a,bad))
        self.assertEqual(oecommon.validate(dated_fit(44,a,echo(79,a,8,120))),'wellness')

    def test_ble_existing_metrics_type_imports_training(self):
        a=stamp('2026-03-03',8)
        files=[(44,dated_fit(44,a,load_history(a,7,400))),
               (44,dated_fit(44,a,load(a,380,270),recovery(a,0))),
               (4,dated_fit(4,a,session(1),echo(140,a+60,9,45)))]
        def peer():
            p=Peer()
            p.files={i+1:d for i,(_,d) in enumerate(files)}
            p.files[0]=b''.join(struct.pack('<HBBHBBII',i+1,128,k,43+i,0,128,len(d),110+i)
                               for i,(k,d) in enumerate(files))
            return p
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual((r['total'],r['wellness_added'],r['activities_added'],r['failed']),(3,2,1,0))
        r=ble.run_sync(FakeBlueZ(peer()),'watch',{},False)
        self.assertEqual(r['skipped'],3)
        mobile.scan()
        cards={m['key']:m for m in mobile.daily_health('2026-03-03')['training']}
        self.assertEqual(cards['recovery_time']['measured']['latest'],0.75)
        self.assertEqual(cards['acute_load']['measured']['latest'],380)

if __name__=='__main__':
    unittest.main()
