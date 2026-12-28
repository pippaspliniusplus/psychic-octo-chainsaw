# SPDX-License-Identifier: GPL-3.0-or-later
"""Manual entry persistence, validation, calendar and trend integration."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_health import make_fit
from test_scale import CSV as SCALE_CSV
from test_bloodpressure import CSV as BP_CSV
import mobile
import oecommon

class ManualTests(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.patcher=patch.object(mobile,'INBOX',Path(self.home.name)/'inbox')
        self.patcher.start()
    def tearDown(self):
        self.patcher.stop()
        self.home.cleanup()
    def add(self,kind,day,clock,**values):
        r=mobile.manual_save(kind,day,clock,values)
        self.assertTrue(r['ok'],r)
        return r['entry']
    def test_weight_calendar_and_all_periods(self):
        self.add('scale','2026-12-25','07:00',weight='80,1')
        self.add('scale','2026-12-25','18:15:30',weight='80')
        self.add('scale','2026-12-27','08:00',weight='79.8')
        r=mobile.scan()
        self.assertEqual(r['scale_days'],['2026-12-27','2026-12-25'])
        self.assertEqual(r['rows'],[])
        self.assertEqual(r['scale_status']['included'],0)
        self.assertEqual(r['scale_status']['manual'],3)
        self.assertEqual(r['calendar_days']['2026-12-25']['scale'],2)
        daily=mobile.daily_health('2026-12-25')['scale']
        self.assertEqual([x['key'] for x in daily['metrics']],['weight'])
        self.assertEqual(daily['metrics'][0]['points'],[(25200,80.1),(65730,80)])
        self.assertEqual(daily['metrics'][0]['measured']['latest'],80)
        for mode,points in [('week',[(4,80),(6,79.8)]),('month',[(24,80),(26,79.8)]),('year',[(11,79.9)])]:
            r=mobile.period_stats(mode,'2026-12-27')['scale']
            self.assertEqual(r['count'],3)
            self.assertEqual(r['days'],2)
            self.assertEqual(r['charts'][0]['points'],points)
        self.assertEqual(mobile.daily_health('2026-12-26')['scale']['count'],0)
    def test_pressure_pulse_reports(self):
        self.add('bpm','2026-12-25','07:00',systolic='120',diastolic='80',pulse='65')
        self.add('bpm','2026-12-25','09:00',systolic='124',diastolic='82',pulse='')
        self.add('pulse','2026-12-25','09:30',pulse='72')
        self.add('pulse','2026-12-26','10:00',pulse='70')
        r=mobile.scan()
        self.assertEqual(r['bpm_days'],['2026-12-25'])
        self.assertEqual(r['manual_pulse_days'],['2026-12-26','2026-12-25'])
        self.assertEqual(r['calendar_days']['2026-12-26']['manual_pulse'],1)
        self.assertEqual(r['calendar_days']['2026-12-26']['manual_pulse_values']['latest'],70)
        d=mobile.daily_health('2026-12-25')
        self.assertEqual(d['bpm']['count'],2)
        self.assertEqual(d['bpm']['pressure']['measured']['mean_systolic'],122)
        self.assertEqual(d['bpm']['pressure']['measured']['mean_diastolic'],81)
        self.assertEqual(d['bpm']['pulse']['points'],[(25200,65)])
        self.assertEqual(d['manual_pulse']['chart']['points'],[(34200,72)])
        self.assertEqual(d['manual_pulse']['chart']['measured']['mean'],72)
        for mode in ('week','month','year'):
            r=mobile.period_stats(mode,'2026-12-27')
            self.assertEqual(r['bpm']['pressure']['measured']['mean_systolic'],122)
            self.assertEqual(r['manual_pulse']['chart']['measured']['mean'],71)
        self.assertFalse(mobile.daily_health('2026-12-24')['manual_pulse'].get('chart'))
    def test_edit_moves_date_and_versioned_delete(self):
        e=self.add('scale','2026-11-02','08:00',weight='82')
        before=mobile.manual_entries('2026-11-02')['entries'][0]
        self.assertEqual(before,e)
        self.assertEqual(mobile.manual_save('pulse','2026-11-02','08:00',{'pulse':65},e['id'],e['version'])['error'],'stale')
        r=mobile.manual_save('scale','2026-12-15','20:48',{'weight':'81.2'},e['id'],float(e['version']))
        self.assertTrue(r['ok'],r)
        self.assertEqual(r['entry']['version'],e['version']+1)
        self.assertEqual(mobile.manual_entries('2026-11-02')['entries'],[])
        self.assertEqual(mobile.scan()['scale_days'],['2026-12-15'])
        self.assertEqual(mobile.period_stats('month','2026-11-02')['scale']['count'],0)
        self.assertEqual(mobile.daily_health('2026-12-15')['scale']['metrics'][0]['measured']['latest'],81.2)
        self.assertEqual(mobile.manual_delete(e['id'],e['version'])['error'],'stale')
        self.assertTrue(mobile.manual_delete(e['id'],r['entry']['version'])['ok'])
        self.assertEqual(mobile.scan()['scale_days'],[])
        self.assertEqual(mobile.manual_entries('2026-12-15')['days'],[])
    def test_invalid_and_duplicate_no_changes(self):
        day='2026-12-25'
        e=self.add('pulse',day,'08:00',pulse='68')
        with oecommon.database(mobile.INBOX.parent) as db:
            rev=oecommon.get(db,'revision')
        for kind,d,t,fields,err in [
            ('pulse',day,'08:00:00',{'pulse':'68'},'duplicate'),
            ('pulse','2026-02-29','08:00',{'pulse':'68'},'invalid-date'),
            ('pulse',day,'24:00',{'pulse':'68'},'invalid-time'),
            ('pulse',day,'08:00',{'pulse':'255'},'invalid-pulse'),
            ('pulse',day,'08:00',{'pulse':True},'invalid-pulse'),
            ('scale',day,'08:00',{'weight':'NaN'},'invalid-weight'),
            ('scale',day,'08:00',{'weight':'0'},'invalid-weight'),
            ('scale',day,'08:00',{'weight':'800'},'invalid-weight'),
            ('bpm',day,'08:00',{'systolic':'120'},'invalid-pressure'),
            ('bpm',day,'08:00',{'systolic':'80','diastolic':'120'},'invalid-pressure'),
            ('bpm',day,'08:00',{'systolic':'120','diastolic':'80','pulse':'abc'},'invalid-pulse'),
            ('unknown',day,'08:00',{},'invalid-kind')]:
            with self.subTest(err=err,fields=fields):
                self.assertEqual(mobile.manual_save(kind,d,t,fields),dict(ok=False,error=err))
        with oecommon.database(mobile.INBOX.parent) as db:
            self.assertEqual(oecommon.get(db,'revision'),rev)
        self.assertEqual(mobile.manual_entries(day)['entries'],[e])
    def test_imported_sources_coexist_and_clear_keeps_manual_entries(self):
        scale_path=mobile.scale_folder()/'Weight.csv';scale_path.write_bytes(SCALE_CSV)
        bp_path=mobile.bpm_folder()/'BP.csv';bp_path.write_bytes(BP_CSV)
        day='2026-12-25'
        w=self.add('scale',day,'07:00',weight='80.0')
        b=self.add('bpm',day,'07:00',systolic='120',diastolic='80',pulse='65')
        self.assertEqual(mobile.daily_health(day)['scale']['count'],2)
        self.assertEqual(mobile.daily_health(day)['bpm']['count'],2)
        self.assertTrue(mobile.scale_clear());self.assertTrue(mobile.bpm_clear())
        self.assertEqual(mobile.daily_health(day)['scale']['count'],1)
        self.assertEqual(mobile.daily_health(day)['bpm']['count'],1)
        self.assertTrue(mobile.manual_delete(w['id'],w['version'])['ok'])
        self.assertTrue(mobile.manual_delete(b['id'],b['version'])['ok'])
        self.assertEqual(scale_path.read_bytes(),SCALE_CSV)
        self.assertEqual(bp_path.read_bytes(),BP_CSV)
    def test_annual_equal_day_mean_and_missing_months(self):
        self.add('pulse','2026-01-01','08:00',pulse='60')
        self.add('pulse','2026-01-01','10:00',pulse='70')
        self.add('pulse','2026-01-02','07:00',pulse='70')
        self.add('pulse','2026-07-01','18:00',pulse='80')
        r=mobile.period_stats('year','2026-12-27')['manual_pulse']
        self.assertEqual(r['days'],3);self.assertEqual(r['count'],4)
        self.assertEqual(r['chart']['points'],[(0,67.5),(6,80)])
        self.assertAlmostEqual(r['chart']['measured']['mean'],215/3)
        self.assertEqual(r['chart']['ranges'],[(0,65,70),(6,80,80)])
    def test_same_time_distinct_pulse_preserves_readings_and_explains_tie(self):
        self.add('pulse','2026-12-25','08:00',pulse='60')
        self.add('pulse','2026-12-25','08:00',pulse='70')
        d=mobile.daily_health('2026-12-25')['manual_pulse']
        self.assertTrue(d['chart']['measured']['latest_tied'])
        self.assertNotIn('latest',d['chart']['measured'])
        self.assertEqual(d['chart']['points'],[(28800,60),(28800,70)])

if __name__=='__main__':unittest.main()
