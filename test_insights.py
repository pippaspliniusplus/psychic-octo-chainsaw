# SPDX-License-Identifier: GPL-3.0-or-later
"""Period grouping, aggregation, cache invalidation and missing values."""
from test_health import dated_fit,msg,u8,u16,u32,session
from test_wellness import heart,stress,stage,hrv,timed
from test_calendar import stamp
from unittest.mock import patch
import datetime as dt
import unittest,os,time,shutil
import fit,wellness,insights,mobile
E=fit.FIT_EPOCH_OFFSET
def chart(report,key,section='health'):
    return next(x for x in report[section]['charts'] if x['key']==key)
def row(id,day,metres=None,seconds=None,up=None):
    return dict(id=id,kind='activity',day=day,metres=metres,seconds=seconds,up=up,name_en='Running',name_de='Laufen')
def decoded(data):
    return wellness.decode(data)
class InsightTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True);mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def test_calendar_periods_leap_and_dst(self):
        a,b,prev=insights.bounds('week','2026-03-29')
        self.assertEqual((str(a),str(b),str(prev)),('2026-03-23','2026-03-30','2026-03-16'))
        self.assertEqual(wellness.day_bounds(str(b))[0]-wellness.day_bounds(str(a))[0],167*3600)
        a,b,prev=insights.bounds('month','2024-02-29')
        self.assertEqual((str(a),str(b),str(prev)),('2024-02-01','2024-03-01','2024-01-01'))
        a,b,prev=insights.bounds('month','2026-12-19')
        self.assertEqual((str(a),str(b),str(prev)),('2026-12-01','2027-01-01','2026-11-01'))
        self.assertEqual(mobile.period_stats('quarter','2026-12-01'),{'error':True})
        self.assertEqual(mobile.period_stats('week','invalid'),{'error':True})
    def test_activity_totals_duplicates_partial_and_future_days(self):
        records=[row('a','2026-01-01',1000,600,0),row('b','2026-01-01',None,1200,None),
                 row('c','2026-01-02',2000,None,25),row('d','2026-02-01',90000,1,1)]
        out=insights.report('month','2026-01-01',records+[records[0]],[],today='2026-01-03')
        a=out['activity']
        self.assertEqual(a['count'],3);self.assertEqual(a['active_days'],2)
        self.assertEqual(a['metres'],{'total':3000,'known':2,'count':3})
        self.assertEqual(a['seconds']['total'],1800)
        self.assertEqual(a['up']['total'],25)
        self.assertEqual(chart(out,'distance','activity')['points'],[(0,1.0),(1,2.0),(2,0.0)])
        self.assertEqual(chart(out,'distance','activity')['partial'],[[0,1,2]])
        self.assertEqual(chart(out,'activity_count','activity')['points'],[(0,2),(1,1),(2,0)])
        self.assertEqual(a['sports'][0]['count'],3)
        self.assertEqual(out['health']['charts'],[])
    def test_no_missing_metric_zero(self):
        out=insights.report('week','2026-01-01',[row('a','2026-01-01')],[],today='2026-01-05')
        self.assertIsNone(out['activity']['metres']['total'])
        self.assertEqual([x['key'] for x in out['activity']['charts']],['activity_count'])
    def test_health_daily_means_equal_weight_and_overlapping_files(self):
        a=stamp(2026,1,1,12);b=stamp(2026,1,3,12)
        old=decoded(dated_fit(32,a,heart(a,60),heart(a+60,80),stress(a,0,95),heart(b,100)))
        newer=decoded(dated_fit(32,b,heart(a,70),heart(a+120,90),stress(b,40,40)))
        out=insights.report('month','2026-01-01',[],[old,newer,old],today='2026-01-03')
        r=chart(out,'heart_rate')
        self.assertEqual(r['points'],[(0,80),(2,100)])
        self.assertEqual(r['ranges'],[(0,70,90),(2,100,100)])
        self.assertEqual(r['measured']['mean'],90)
        self.assertEqual(r['measured']['days'],2)
        stress_chart=chart(out,'stress')
        self.assertEqual(stress_chart['points'],[(0,0),(2,40)])
        self.assertEqual(stress_chart['range'],[0,100])
        self.assertEqual(chart(out,'body_battery')['points'],[(0,95),(2,40)])
        self.assertEqual(out['health']['days'],2)
    def test_sleep_end_date_scores_and_hrv_status(self):
        end=stamp(2026,3,1,7);start=end-8*3600
        data=dated_fit(49,end,msg(411,[(10,0x86,u32(start)),(8,0x86,u32(end)),
                       (0,2,u8(80)),(1,0x84,u16(100)),(2,0x84,u16(200)),
                       (3,0x84,u16(120)),(4,0x84,u16(60))]))
        sleep=decoded(data)
        h=decoded(dated_fit(68,end,hrv(end,4,42),hrv(end+86400*2,3,40)))
        out=insights.report('month','2026-03-01',[],[sleep,sleep,h])
        self.assertEqual(chart(out,'sleep_hours')['points'],[(0,7)])
        self.assertEqual(chart(out,'sleep_score')['points'],[(0,80)])
        self.assertEqual(chart(out,'nightly_hrv')['points'],[(0,42),(2,40)])
        status=chart(out,'hrv_status')
        self.assertEqual(status['mode'],'status')
        self.assertEqual(status['points'],[(0,4),(2,3)])
        self.assertEqual(status['measured']['counts'],[0,0,0,1,1])
        self.assertEqual(out['health']['days'],2)
    def test_local_date_and_cache_update(self):
        a=stamp(2026,4,30,22,10);b=stamp(2026,4,30,12)
        p=mobile.INBOX/'activity.fit'
        with patch('test_health.T',b):p.write_bytes(dated_fit(4,a,session(1)))
        (mobile.INBOX/'copy.fit').write_bytes(p.read_bytes())
        q=mobile.INBOX/'daily.fit';q.write_bytes(dated_fit(32,a,heart(a,80),heart(b,70)))
        mobile.scan()
        may=mobile.period_stats('month','2026-05-01')
        april=mobile.period_stats('month','2026-04-30')
        self.assertEqual(may['activity']['count'],1)
        self.assertEqual(april['activity']['count'],0)
        self.assertEqual(chart(may,'heart_rate')['points'],[(0,80)])
        self.assertEqual(chart(april,'heart_rate')['points'],[(29,70)])
        # Deleted/changed files do not produce stale charts even before rescanning.
        p.unlink();(mobile.INBOX/'copy.fit').unlink();q.write_bytes(dated_fit(32,a,heart(a,90)))
        before=mobile.period_stats('month','2026-05-01')
        self.assertEqual(before['activity']['count'],0);self.assertEqual(before['health']['charts'],[])
        mobile.scan()
        self.assertEqual(chart(mobile.period_stats('month','2026-05-01'),'heart_rate')['points'],[(0,90)])
    def test_calendar_year_leap_and_rollover(self):
        a,b,prev=insights.bounds('year','2024-02-29')
        self.assertEqual((str(a),str(b),str(prev)),('2024-01-01','2025-01-01','2023-01-01'))
        self.assertEqual((b-a).days,366)
        report=insights.report('year','2024-12-31',[],[],today='2024-12-31')
        self.assertEqual(report['start'],'2024-01-01')
        self.assertEqual(report['end'],'2024-12-31')
        self.assertEqual(report['day_count'],366)
        self.assertEqual(report['next'],'2025-01-01')
        self.assertEqual(chart(report,'activity_count','activity')['xmax'],11)

    def test_annual_activity_monthly_totals_partial_and_future_months(self):
        records=[row('a','2026-01-01',1000,600,0),row('b','2026-01-10',None,1200,None),
                 row('c','2026-02-02',None,60,25),row('d','2026-03-03',2000,None,20),
                 row('outside','2025-12-31',90000,1,1)]
        out=insights.report('year','2026-02-01',records+[records[0]],[],today='2026-04-15')
        self.assertEqual(out['activity']['count'],4)
        self.assertEqual(out['activity']['active_days'],4)
        self.assertEqual(out['activity']['metres'],{'total':3000,'known':2,'count':4})
        c=chart(out,'distance','activity')
        self.assertEqual(c['points'],[(0,1.0),(2,2.0),(3,0)])
        self.assertEqual(c['partial'],[[0,1,2]])
        self.assertEqual(c['granularity'],'month')
        self.assertEqual(c['ticks'][11],[11,'12'])
        self.assertEqual(chart(out,'activity_count','activity')['points'],[(0,2),(1,1),(2,1),(3,0)])

    def test_annual_health_weights_days_not_months_and_preserves_gaps(self):
        a=stamp(2026,1,1,12);b=stamp(2026,1,2,12);c=stamp(2026,3,1,12)
        j=decoded(dated_fit(32,b,heart(a,40),heart(a+60,80),heart(b,70),stress(a,0,95)))
        m=decoded(dated_fit(32,c,heart(c,100),stress(c,40,45)))
        out=insights.report('year','2026-01-01',[],[j,j,m],today='2026-03-01')
        r=chart(out,'heart_rate')
        self.assertEqual(r['points'],[(0,65),(2,100)])
        self.assertEqual(r['ranges'],[(0,60,70),(2,100,100)])
        self.assertAlmostEqual(r['measured']['mean'],230/3)
        self.assertEqual(r['measured']['minimum'],60)
        self.assertEqual(r['measured']['days'],3)
        self.assertEqual(out['health']['days'],3)
        self.assertEqual(chart(out,'stress')['points'],[(0,0),(2,40)])
        self.assertEqual(chart(out,'stress')['range'],[0,100])

    def test_annual_hrv_categories_counts_not_average(self):
        a=stamp(2026,1,1,7);b=stamp(2026,3,1,7)
        data=decoded(dated_fit(68,b,hrv(a,0,42),hrv(a+86400,4,43),hrv(b,3,44)))
        out=insights.report('year','2026-01-01',[],[data])
        c=chart(out,'hrv_status')
        self.assertEqual(c['mode'],'status_months')
        self.assertEqual(c['points'],[(0,2),(2,1)])
        self.assertEqual(c['stacks'],[[0,[1,0,0,0,1]],[2,[0,0,0,1,0]]])
        self.assertEqual(c['measured'],{'days':3,'counts':[1,0,0,1,1]})
        self.assertNotIn('mean',c['measured'])
        self.assertEqual(chart(out,'nightly_hrv')['points'],[(0,42.5),(2,44)])

    def test_annual_cache_streams_months_keeps_new_year_sleep(self):
        end=stamp(2026,1,1,5);start=end-8*3600
        # The stage file has timestamps in the previous year, the summary
        # includes a real window ending in January. Month query includes both.
        (mobile.INBOX/'sleep-stage.fit').write_bytes(dated_fit(49,start,stage(start,2),
            stage(start+3600,3)))
        (mobile.INBOX/'sleep.fit').write_bytes(dated_fit(49,end,msg(411,[(10,0x86,u32(start)),
            (8,0x86,u32(end)),(0,2,u8(80)),(1,0x84,u16(100)),(2,0x84,u16(200)),
            (3,0x84,u16(120)),(4,0x84,u16(60))])))
        q=mobile.INBOX/'daily.fit'
        q.write_bytes(dated_fit(32,end,heart(end,80),heart(stamp(2026,10,25,1),90)))
        mobile.scan()
        with patch.object(mobile,'cached_wellness',wraps=mobile.cached_wellness) as read_month:
            result=mobile.period_stats('year','2026-07-01')
            self.assertEqual(read_month.call_count,12)
            for call in read_month.call_args_list:
                _,lo,hi=call.args
                self.assertLessEqual(hi-lo,34*86400)
        self.assertEqual(chart(result,'sleep_hours')['points'],[(0,7)])
        self.assertEqual(chart(result,'sleep_score')['points'],[(0,80)])
        self.assertEqual(chart(result,'heart_rate')['points'],[(0,80),(9,90)])
        self.assertEqual(result['health']['days'],2)
        q.unlink()
        self.assertFalse(any(c['key']=='heart_rate' for c in mobile.period_stats('year','2026-01-01')['health']['charts']))

    def test_empty_period_future_not_zero_health(self):
        r=insights.report('month','2026-02-01',[],[],today='2026-01-01')
        self.assertEqual(r['day_count'],28)
        self.assertEqual(r['health']['days'],0)
        self.assertEqual(r['health']['charts'],[])
        self.assertEqual(chart(r,'activity_count','activity')['points'],[])
if __name__=='__main__':unittest.main(verbosity=2)
