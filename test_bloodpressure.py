# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic CSV/FIT, aggregation, source isolation and simulated GFDI transfers."""
import datetime as dt
import os, shutil, struct, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from test_health import make_fit,msg,u8,u16,u32,T,Peer,FakeBlueZ
import fit,bloodpressure as bp,mobile,oecommon,ble,gfdi
from test_scale import CSV as SCALE_CSV

# Synthetic readings use the publicly described grouped English export columns.
CSV=b'''Time,Reading,Heart Rate,Category,Notes,
" 2026 Dec 25",
07:00,120 Sys / 80 Dia,65 bpm,,"a note, includes comma",
09:00,124 Sys / 82 Dia,--,,,
" 2026 Dec 27",
20:15,118 Sys / 78 Dia,62 bpm,,,
'''
def pressure(t,s,d,p=None,profile=0,status=0):
    fields=[(253,0x86,u32(t)),(0,0x84,u16(s)),(1,0x84,u16(d)),(8,0,u8(status))]
    if p is not None:fields.append((6,2,u8(p)))
    if profile is not None:fields.append((9,0x84,u16(profile)))
    return msg(51,fields)
def row(day,clock,s,d,p=None):
    v=dict(systolic=s,diastolic=d)
    if p is not None:v['pulse']=p
    return dict(local=day+'T'+clock,values=v)

class BPTests(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.patcher=patch.object(mobile,'INBOX',Path(self.home.name)/'inbox')
        self.patcher.start()
        self.folder=mobile.bpm_folder()
        self.oldtz=os.environ.get('TZ');os.environ['TZ']='Europe/Berlin';time.tzset()
    def tearDown(self):
        self.patcher.stop();self.home.cleanup()
        if self.oldtz is None: os.environ.pop('TZ',None)
        else:os.environ['TZ']=self.oldtz
        time.tzset()
    def save(self,name,raw):
        p=self.folder/name;p.write_bytes(raw);return p
    def test_grouped_csv_and_missing_pulse(self):
        profiles,rejected=bp.decode_csv(CSV)
        self.assertEqual(rejected,0)
        rows=profiles['csv']
        self.assertEqual(rows[0],row('2026-12-25','07:00:00',120,80,65))
        self.assertEqual(rows[1],row('2026-12-25','09:00:00',124,82))
        self.assertEqual(rows[-1],row('2026-12-27','20:15:00',118,78,62))
    def test_explicit_csv_split_and_invalid_pairs(self):
        raw=b'Date,Time,Systolic,Diastolic,Pulse\n2026-12-25,07:00,120 mmHg,80,65\n12/25/26,12:00,120,80,60\n2026-12-26,08:00,0,85,70\n2026-12-26,09:00,80,90,66\n2026-12-26,10:00,125,--,61\n'
        profiles,rejected=bp.decode_csv(raw)
        self.assertEqual(rejected,4)
        self.assertEqual(profiles['csv'],[row('2026-12-25','07:00:00',120,80,65)])
        with self.assertRaises(ValueError):bp.decode_csv(SCALE_CSV)
    def test_iso_timestamp_with_offset(self):
        data=b'Time,Reading,Heart Rate\n2026-12-25T23:30:00Z,120/80 mmHg,65 bpm\n'
        r=bp.decode_csv(data)[0]['csv'][0]
        self.assertEqual(dt.datetime.fromtimestamp(r['stamp']).isoformat(),'2026-12-26T00:30:00')
    def test_fit_decode_profiles_and_errors(self):
        raw=make_fit(14,pressure(T,120,80,65,0),pressure(T+1,124,80,255,1),
                     pressure(T+2,130,90,75,0,status=1),pressure(T+3,65535,80,65,0))
        profiles,rejected=bp.decode_fit(raw)
        self.assertEqual(rejected,2)
        self.assertEqual(profiles['0'][0]['values'],dict(systolic=120,diastolic=80,pulse=65))
        self.assertEqual(profiles['1'][0]['values'],dict(systolic=124,diastolic=80))
        self.assertEqual(profiles['0'][0]['stamp'],T+fit.FIT_EPOCH_OFFSET)
        self.assertEqual(oecommon.validate(raw),'bpm')
        with self.assertRaises(ValueError):bp.decode_fit(raw[:-1])
        with self.assertRaises(ValueError):bp.decode_fit(make_fit(4,pressure(T,120,80)))
        with self.assertRaises(ValueError):bp.decode_fit(make_fit(14,pressure(12,120,80)))
    def test_keep_actual_pairs_and_remove_conflicting_pulse(self):
        rows=[row('2026-12-25','07:00:00',120,80,65),
              row('2026-12-25','07:00:00',120,80,66),
              row('2026-12-25','07:00:00',124,82,70)]
        combined,conflicts=bp.combine(rows+rows)
        self.assertEqual(len(combined),2)
        self.assertEqual(conflicts,{'2026-12-25':1})
        self.assertNotIn('pulse',combined[0]['values'])
        self.assertEqual(combined[1]['values']['pulse'],70)
        daily=bp.daily_health('2026-12-25',combined,conflicts)
        self.assertTrue(daily['pressure']['measured']['latest_tied'])
        self.assertNotIn('latest_systolic',daily['pressure']['measured'])
        self.assertEqual(bp.calendar_values(combined)['2026-12-25'],dict(tied=True))
    def test_daily_calendar_and_period_integration(self):
        self.save('Blood Pressure.csv',CSV)
        scale_folder=mobile.scale_folder();(scale_folder/'Weight.csv').write_bytes(SCALE_CSV)
        r=mobile.scan()
        self.assertEqual(r['bpm_days'],['2026-12-27','2026-12-25'])
        self.assertEqual(r['calendar_days']['2026-12-25']['bpm'],2)
        self.assertEqual(r['calendar_days']['2026-12-25']['bpm_values'],dict(systolic=124,diastolic=82))
        self.assertEqual(r['calendar_days']['2026-12-25']['scale'],2)
        self.assertFalse(r['calendar_days']['2026-12-25']['wellness'])
        self.assertEqual(r['rows'],[])
        d=mobile.daily_health('2026-12-25')['bpm']
        self.assertEqual(d['pressure']['points'],[(25200,120,80),(32400,124,82)])
        self.assertEqual(d['pressure']['measured']['mean_systolic'],122)
        self.assertEqual(d['pressure']['measured']['mean_diastolic'],81)
        self.assertNotIn('latest_pulse',d['pressure']['measured'])
        self.assertEqual(d['pulse']['measured']['date'],'2026-12-25T07:00')
        self.assertEqual(mobile.daily_health('2026-12-26')['bpm']['count'],0)
        wk=mobile.period_stats('week','2026-12-27')['bpm']
        self.assertEqual(wk['pressure']['points'],[(4,122,81),(6,118,78)])
        self.assertEqual(wk['pressure']['measured']['mean_systolic'],120)
        mo=mobile.period_stats('month','2026-12-27')['bpm']
        self.assertEqual(mo['pressure']['points'],[(24,122,81),(26,118,78)])
        yr=mobile.period_stats('year','2026-12-27')['bpm']
        self.assertEqual(yr['pressure']['points'],[(11,120,79.5)])
        self.assertEqual(yr['pressure']['xmax'],11)
        # Clearing BP selection must not affect scale history.
        self.assertTrue(mobile.bpm_clear())
        after=mobile.scan()
        self.assertFalse(after['bpm_days'])
        self.assertEqual(after['scale_days'],r['scale_days'])
    def test_annual_equal_day_weight_and_gaps(self):
        rows=[row('2024-01-02','07:00:00',120,80,60),
              row('2024-01-02','08:00:00',124,82,62),
              row('2024-01-03','08:00:00',130,90),
              row('2024-07-04','08:00:00',118,78,70),
              row('2023-12-31','08:00:00',111,70,50)]
        y=bp.period_health('year',dt.date(2024,1,1),dt.date(2025,1,1),rows)
        self.assertEqual(y['pressure']['points'],[(0,126,85.5),(6,118,78)])
        self.assertEqual(y['pressure']['measured']['mean_systolic'],(122+130+118)/3)
        self.assertEqual(y['pulse']['points'],[(0,61),(6,70)])
        self.assertEqual(y['days'],3)
        self.assertEqual(y['count'],4)
    def test_profile_and_changed_file_selection(self):
        path=self.save('Shared.fit',make_fit(14,pressure(T,120,80,65,0),pressure(T+1,145,90,75,1)))
        sources=mobile.bpm_sources()['sources']
        self.assertEqual(len(sources),2)
        self.assertEqual(mobile.bpm_sources()['included'],0)
        mine=next(s for s in sources if s['profile']=='0')
        self.assertTrue(mobile.bpm_include(mine['id'],True))
        day=dt.datetime.fromtimestamp(T+fit.FIT_EPOCH_OFFSET).date().isoformat()
        d=mobile.daily_health(day)['bpm']
        self.assertEqual(d['count'],1)
        self.assertEqual(d['pressure']['measured']['latest_systolic'],120)
        path.write_bytes(make_fit(14,pressure(T,125,80,65,0)))
        self.assertEqual(mobile.bpm_sources()['missing'],1)
        self.assertFalse(mobile.daily_health(day)['bpm']['count'])
        replacement=mobile.bpm_sources()['sources'][0]
        self.assertTrue(mobile.bpm_include(replacement['id'],True))
        self.assertEqual(mobile.daily_health(day)['bpm']['pressure']['measured']['latest_systolic'],125)
        path.unlink()
        self.assertFalse(mobile.daily_health(day)['bpm']['count'])
    def test_simulated_bluetooth_routes_bp_and_counts_it_separately(self):
        raw=make_fit(14,pressure(T,120,80,65,0))
        device=dict(name='Index BPM (simulated)')
        def peer():
            p=Peer();p.files={0:struct.pack('<HBBHBBII',1,128,14,1,0,128,len(raw),111),1:raw}
            return p
        # Isolate all helper paths and db for this test.
        with patch.object(ble,'DATA',mobile.INBOX.parent),patch.object(ble,'INBOX',mobile.INBOX),patch.object(ble,'database',lambda:oecommon.database(mobile.INBOX.parent)):
            r=ble.run_sync(FakeBlueZ(peer()),'bpm-test',device,False)
            self.assertEqual((r['added'],r['bpm_added'],r['activities_added'],r['error']),(1,1,0,None))
            dest=mobile.bpm_folder()/(oecommon.digest(raw)+'.fit')
            self.assertEqual(dest.read_bytes(),raw)
            r=ble.run_sync(FakeBlueZ(peer()),'bpm-test',device,False)
            self.assertEqual((r['added'],r['bpm_known'],r['skipped']),(0,1,1))
            self.assertEqual(mobile.scan()['rows'],[])
            self.assertEqual(len(mobile.scan()['bpm_days']),1)
    def test_bad_csv_does_not_break_watch_or_scale_data(self):
        self.save('Invalid.csv',b'Time,Reading,Heart Rate\n'+b'a'*200000)
        self.assertEqual(mobile.bpm_sources()['issues'][0]['code'],'unsupported')
        self.assertEqual(mobile.scan()['bpm_days'],[])

if __name__=='__main__':unittest.main()
