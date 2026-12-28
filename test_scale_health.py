# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions for inclusion, local timestamp handling, and health/calendar graphs."""
import datetime as dt
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from test_health import make_fit,msg,u16,u32,T
from test_scale import CSV,weigh
import fit,mobile,scale,oecommon

def row(day,clock,**values):
    return dict(local=day+'T'+clock,values=values)

def metric(result,key,collection='charts'):
    return next(m for m in result[collection] if m['key']==key)

class ScaleHealthTests(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.patcher=patch.object(mobile,'INBOX',Path(self.home.name)/'inbox')
        self.patcher.start()
        self.folder=mobile.scale_folder()
        self.oldtz=os.environ.get('TZ')
        os.environ['TZ']='Europe/Berlin';time.tzset()
    def tearDown(self):
        self.patcher.stop()
        self.home.cleanup()
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def save(self,name,raw):
        path=self.folder/name
        path.write_bytes(raw)
        return path
    def test_one_report_automatically_selected_and_calendar_scale_only(self):
        self.save('Weight.csv',CSV)
        result=mobile.scan()
        self.assertEqual(result['scale_status']['included'],1)
        self.assertEqual(result['scale_days'],['2026-12-27','2026-12-25'])
        self.assertEqual(result['calendar_days']['2026-12-25']['scale'],2)
        self.assertFalse(result['calendar_days']['2026-12-25']['wellness'])
        self.assertEqual(result['calendar_days']['2026-12-27']['scale_values']['weight'],79.8)
        self.assertEqual(result['rows'],[])
        self.assertEqual(result['snapshots'],[])
        d=mobile.daily_health('2026-12-27')['scale']
        self.assertEqual(d['count'],1)
        m=metric(d,'weight','metrics')
        self.assertEqual(m['measured']['date'],'2026-12-27T20:15')
        self.assertEqual(m['points'],[(72900,79.8)])
        self.assertEqual(mobile.daily_health('2026-12-26')['scale']['metrics'],[])
        self.assertEqual(mobile.daily_health('2026-12-25')['scale']['count'],2)
        w=mobile.period_stats('week','2026-12-27')['scale']
        self.assertEqual(w['days'],2)
        self.assertEqual([x for x,v in metric(w,'weight')['points']],[4,6])
        m=mobile.period_stats('month','2026-12-27')['scale']
        self.assertEqual([x for x,v in metric(m,'weight')['points']],[24,26])
        y=mobile.period_stats('year','2026-12-27')['scale']
        self.assertEqual(metric(y,'weight')['xmax'],11)
        self.assertEqual(metric(y,'weight')['points'][0][0],11)
        # When excluded, scale-only days disappear but the source file remains.
        self.assertTrue(mobile.scale_clear())
        self.assertEqual(mobile.scan()['scale_days'],[])
        self.assertTrue((self.folder/'Weight.csv').exists())
    def test_multiple_profiles_no_automatic_merge_and_explicit_include(self):
        self.save('Weight.fit',make_fit(9,weigh(T,8050,0),weigh(T+60,6200,1)))
        sources=mobile.scale_sources()['sources']
        self.assertEqual(len(sources),2)
        self.assertTrue(all(not s['included'] for s in sources))
        self.assertEqual(mobile.scan()['scale_days'],[])
        ours=next(s for s in sources if s['profile']=='0')
        self.assertTrue(mobile.scale_include(ours['id'],True))
        day=dt.datetime.fromtimestamp(T+fit.FIT_EPOCH_OFFSET).date().isoformat()
        d=mobile.daily_health(day)['scale']
        self.assertEqual(d['included'],1)
        self.assertEqual(metric(d,'weight','metrics')['measured']['latest'],80.5)
        self.assertFalse(mobile.scale_include('not-a-valid-source',True))
        self.assertTrue(mobile.scale_include(ours['id'],False))
        self.assertFalse(mobile.daily_health(day)['scale']['metrics'])
    def test_duplicate_file_and_changed_report_requires_new_selection(self):
        p=self.save('Weight.csv',CSV)
        dup=self.save('Copy.csv',CSV)
        source=mobile.scale_sources()['sources'][0]
        self.assertEqual(len(mobile.scale_sources()['sources']),1)
        self.assertTrue(source['included'])
        self.assertEqual(mobile.scan()['calendar_days']['2026-12-27']['scale'],1)
        p.unlink()  # Identical bytes under the other filename retain selection.
        self.assertEqual(mobile.scan()['scale_status']['included'],1)
        changed=CSV.replace(b'79.8 kg',b'77.1 kg')
        dup.write_bytes(changed)
        r=mobile.scan()
        self.assertEqual(r['scale_status']['included'],0)
        self.assertEqual(r['scale_status']['missing'],1)
        self.assertEqual(r['scale_days'],[])
        self.assertFalse(mobile.scale_include(source['id'],True))
        replacement=mobile.scale_sources()['sources'][0]
        self.assertTrue(mobile.scale_include(replacement['id'],True))
        self.assertEqual(mobile.scan()['calendar_days']['2026-12-27']['scale_values']['weight'],77.1)
        dup.unlink()
        self.assertFalse(mobile.daily_health('2026-12-27')['scale']['metrics'])
        with oecommon.database(mobile.INBOX.parent) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM scale_cache').fetchone()[0],0)
    def test_unassigned_fit_requires_confirmation(self):
        self.save('Unknown.fit',make_fit(9,weigh(T,8050)))
        self.assertEqual(mobile.scan()['scale_status']['included'],0)
        source=mobile.scale_sources()['sources'][0]
        self.assertTrue(source['profile'].startswith('unknown-'))
        self.assertTrue(mobile.scale_include(source['id'],True))
        self.assertEqual(len(mobile.scan()['scale_days']),1)
    def test_overlap_complement_and_conflict(self):
        rows=[row('2026-12-25','07:00:00',weight=80,bmi=23),
              row('2026-12-25','07:00:00',weight=80,fat=20),
              row('2026-12-25','07:00:00',weight=81,water=57),
              row('2026-12-25','08:00:00',weight=79.8)]
        merged,conflicts=scale.combine(rows+rows)
        self.assertEqual(len(merged),2)
        self.assertEqual(conflicts,{'2026-12-25':1})
        self.assertEqual(merged[0]['values'],{'bmi':23,'fat':20,'water':57})
        daily=scale.daily_health('2026-12-25',merged,conflicts)
        self.assertEqual(daily['count'],2)
        self.assertEqual(metric(daily,'weight','metrics')['measured']['count'],1)
        self.assertEqual(metric(daily,'weight','metrics')['measured']['latest'],79.8)
        self.assertEqual(daily['conflicts'],1)
    def test_multiple_selected_overlapping_csv_reports(self):
        self.save('Weight.csv',CSV)
        self.save('More.csv',CSV+b'"Dec 28, 2026",,,,,,,\n8:00 AM,79.4 kg,0 kg,23,20%,30 kg,3.3 kg,57%\n')
        sources=mobile.scale_sources()['sources']
        self.assertEqual(sum(s['included'] for s in sources),0)
        for source in sources:
            self.assertTrue(mobile.scale_include(source['id'],True))
        result=mobile.scan()
        self.assertEqual(result['scale_status']['included'],2)
        self.assertEqual(result['calendar_days']['2026-12-27']['scale'],1)
        self.assertEqual(result['calendar_days']['2026-12-28']['scale_values']['weight'],79.4)
    def test_period_summary_weights_each_recorded_day(self):
        rows=[row('2024-01-02','07:00:00',weight=85,bmi=24),
              row('2024-01-02','18:00:00',weight=80),
              row('2024-01-03','08:00:00',weight=82),
              row('2024-02-29','08:00:00',fat=21),
              row('2024-07-04','08:00:00',weight=90),
              row('2023-12-31','08:00:00',weight=111),
              row('2025-01-01','08:00:00',weight=100)]
        r=scale.period_health('year',dt.date(2024,1,1),dt.date(2025,1,1),rows)
        w=metric(r,'weight')
        self.assertEqual(w['points'],[(0,81),(6,90)])
        self.assertEqual(w['ranges'],[(0,80,82),(6,90,90)])
        self.assertEqual(w['measured']['days'],3)
        self.assertEqual(w['measured']['mean'],84)
        self.assertEqual(w['measured']['latest'],90)
        self.assertEqual(w['measured']['change'],10)
        self.assertEqual(r['days'],4)
        self.assertEqual(metric(r,'fat')['points'],[(1,21)])
        self.assertEqual(metric(r,'bmi')['measured']['latest'],24)
        w=metric(scale.period_health('month',dt.date(2024,1,1),dt.date(2024,2,1),rows),'weight')
        self.assertEqual(w['points'],[(1,80),(2,82)])
        self.assertEqual(w['measured']['mean'],81)
    def test_fit_timezone_and_dst_repeated_hour(self):
        # The local date crosses midnight, and 02:30 appears twice in Europe/Berlin.
        def epoch(y,m,d,h,mi):
            return int(dt.datetime(y,m,d,h,mi,tzinfo=dt.timezone.utc).timestamp())
        a=epoch(2026,10,24,22,30)
        b=epoch(2026,10,25,0,45)
        c=epoch(2026,10,25,1,30)
        rows=[dict(stamp=a,values={'weight':80}),dict(stamp=b,values={'weight':81}),
              dict(stamp=c,values={'weight':82})]
        merged,conflicts=scale.combine(rows)
        self.assertEqual(conflicts,{})
        self.assertEqual(scale.date_counts(merged),{'2026-10-25':3})
        self.assertEqual(scale.daily_health('2026-10-25',merged)['metrics'][0]['measured']['latest'],82)
        a=epoch(2026,10,25,0,30)
        m,conf=scale.combine([dict(stamp=a,values={'weight':80}),dict(stamp=c,values={'weight':82})])
        self.assertEqual(len(m),2)
        self.assertEqual(conf,{})
        self.assertEqual(scale.day_latest(m)['weight']['2026-10-25'][1],82)
    def test_invalid_csv_does_not_break_watch_scan(self):
        self.save('Malformed.csv', b'Time,Weight,BMI\n' + b'A'*200000)
        r=mobile.scan()
        self.assertEqual(r['scale_days'],[])
        self.assertEqual(mobile.scale_sources()['issues'][0]['code'],'unsupported')

if __name__=='__main__': unittest.main()
