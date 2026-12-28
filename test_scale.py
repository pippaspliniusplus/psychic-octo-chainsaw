# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic local scale files, never connected to a scale or cloud account."""
import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path
from test_health import make_fit,msg,u16,u32,T
import fit,mobile,scale

CSV=b'''Time,Weight,Change,BMI,Body Fat,Skeletal Muscle Mass,Bone Mass,Body Water
"Dec 25, 2026",,,,,,,
7:00 AM,80.0 kg,0.0 kg,23.2,21.1%,30.2 kg,3.3 kg,57%
9:05 AM,176.37 lbs,0.0 kg,23.2,--,--,--,--
"Dec 27, 2026",,,,,,,
8:15 PM,79.8 kg,-0.2 kg,23.1,21%,30.1 kg,3.3 kg,57.2%
'''
def weigh(stamp,weight,profile=None):
    fields=[(253,0x86,u32(stamp)),(0,0x84,u16(weight)),
            (1,0x84,u16(2100)),(2,0x84,u16(5700)),
            (4,0x84,u16(330)),(5,0x84,u16(3010)),(13,0x84,u16(231))]
    if profile is not None: fields.append((12,0x84,u16(profile)))
    return msg(30,fields)

class ScaleTests(unittest.TestCase):
    def test_grouped_csv_and_units(self):
        profiles,rejected=scale.decode_csv(CSV)
        self.assertEqual(rejected,0)
        rows=scale.history(profiles['csv'])
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['local'],'2026-12-27T20:15:00')
        self.assertEqual(rows[0]['values']['weight'],79.8)
        self.assertAlmostEqual(rows[1]['values']['weight'],80,places=1)
        self.assertNotIn('fat',rows[1]['values'])
        self.assertEqual(rows[0]['values']['muscle'],30.1)
    def test_flat_csv_and_invalid_date(self):
        raw=b'Date,Time,Weight,BMI,Body Fat\n2026-12-24,18:05,80 kg,23,21%\n12/25/26,18:30,81 kg,23,21%\n2026-12-26,07:00,82,--,--\n'
        profiles,rejected=scale.decode_csv(raw)
        self.assertEqual(rejected,2)
        self.assertEqual(profiles['csv'][0]['local'],'2026-12-24T18:05:00')
    def test_fit_fields_and_profile_isolation(self):
        profiles,rejected=scale.decode_fit(make_fit(9,weigh(T,8050,0),weigh(T+60,6200,1),weigh(T+120,8100)))
        self.assertEqual(rejected,0)
        self.assertEqual(set(profiles),{'0','1','unknown-2'})
        self.assertEqual(profiles['0'][0]['stamp'],T+fit.FIT_EPOCH_OFFSET)
        self.assertEqual(profiles['0'][0]['values'],dict(weight=80.5,fat=21,water=57,bone=3.3,muscle=30.1,bmi=23.1))
        self.assertEqual(profiles['1'][0]['values']['weight'],62)
        self.assertNotEqual(profiles['unknown-2'],profiles['0'])
    def test_invalid_fit_and_no_fabricated_date(self):
        with self.assertRaises(ValueError): scale.decode_fit(make_fit(4,weigh(T,8000)))
        with self.assertRaises(ValueError): scale.decode_fit(make_fit(9,weigh(12,8000)))
        with self.assertRaises(ValueError): scale.decode_fit(make_fit(9,weigh(T,8000))[:-1])
        profiles,_=scale.decode_fit(make_fit(9,weigh(T,65534,0),weigh(T+1,65535,0)))
        self.assertTrue(all('weight' not in row['values'] for row in profiles['0']))
    def test_trend_window_no_import_time_and_duplicates(self):
        rows=scale.decode_csv(CSV)[0]['csv']
        response=scale.charts(rows+rows,7)
        self.assertEqual(response['start'],'2026-12-21')
        self.assertEqual(response['end'],'2026-12-27')
        self.assertEqual(response['count'],3)
        weight=next(m for m in response['metrics'] if m['key']=='weight')
        self.assertEqual(weight['measured']['date'],'2026-12-27T20:15')
        self.assertEqual(weight['measured']['latest'],79.8)
        self.assertLess(weight['points'][0][0],weight['points'][-1][0])
        self.assertEqual(scale.charts(rows,365)['start'],'2025-12-28')
    def test_folder_scope_and_import_readonly(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(mobile,'INBOX',Path(tmp)/'inbox'):
            folder=mobile.scale_folder()
            (folder/'Weight.csv').write_bytes(CSV)
            (folder/'Weight.fit').write_bytes(make_fit(9,weigh(T,8000,1),weigh(T,7000,2)))
            (folder/'bad.csv').write_bytes(b'bad')
            (Path(tmp)/'outside.csv').write_bytes(CSV)
            (folder/'link.csv').symlink_to(Path(tmp)/'outside.csv')
            result=mobile.scale_sources()
            self.assertEqual(len(result['sources']),3)
            self.assertEqual(result['issues'][0]['file'],'bad.csv')
            self.assertTrue(mobile.scale_detail('../outside.csv','csv',30)['error'])
            self.assertTrue(mobile.scale_detail('link.csv','csv',30)['error'])
            self.assertTrue(mobile.scale_detail('Weight.fit','0',30)['error'])
            self.assertEqual(mobile.scale_detail('Weight.csv','csv',30)['count'],3)
            self.assertEqual((folder/'Weight.csv').read_bytes(),CSV)
if __name__=='__main__': unittest.main()
