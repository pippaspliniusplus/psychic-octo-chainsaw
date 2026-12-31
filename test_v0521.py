# SPDX-License-Identifier: GPL-3.0-or-later
"""Complete read-only solar catalog retrieval and rolling comparison regressions."""
import shutil
import struct
import unittest
from test_v052 import make_fit,solar,T,mobile,oecommon,fit,ble,gfdi,wellness
from test_ble import ActivePeer,SequenceBlueZ,data_requests
from test_history import fitfile,activity
from test_sports import message
import diagnostics

WATCH={'name':'Instinct 2S Solar'}

def files(count=50):
    return {i:(58,make_fit(58,solar(T+i*3600,i*100)),T+i*3600)
            for i in range(1,count+1)}

def directory(entries):
    return b''.join(struct.pack('<HBBHBBII',idx,128,kind,idx,0,128,len(raw),stamp)
                    for idx,(kind,raw,stamp) in entries.items())

class CatalogPeer(ActivePeer):
    def __init__(self,entries,views=None,**kwargs):
        super().__init__(**kwargs)
        self.files={0:directory(entries),**{i:raw for i,(_,raw,_) in entries.items()}}
        self.views=views or {}
    def send(self,data):
        super().send(data)
        kind,body,_=self.sent[-1]
        if kind==gfdi.DIRECTORY_FILTER and body and body[0] in self.views:
            self.files[0]=directory(self.views[body[0]])

class CompleteSolar(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def sync(self,entries,views=None,force=False):
        a,b=CatalogPeer(entries,views),CatalogPeer({})
        r=ble.run_sync(SequenceBlueZ(a,b),'watch',WATCH,force,manual=True)
        return a,b,r
    def test_existing_32_then_missing_18(self):
        entries=files()
        for idx,(kind,raw,stamp) in entries.items():
            if idx>18:
                ble.persist(raw,'watch',(idx,idx,len(raw),stamp),subtype=58)
        a,b,r=self.sync(entries)
        self.assertIsNone(r['error'])
        self.assertEqual((r['solar_available'],r['solar_selected'],r['solar_added'],r['solar_known'],r['solar_remaining']),(50,50,18,32,0))
        self.assertTrue(r['solar_complete'])
        self.assertEqual(r['inspection_limited'],0)
        self.assertCountEqual(data_requests(a),list(range(1,19)))
        self.assertFalse(data_requests(b))
        self.assertEqual(len(list(mobile.INBOX.glob('*.fit'))),50)
        self.assertTrue(diagnostics.report_sync(r)['solar_complete'])
        mobile.scan()
        # The sample timestamps really span multiple days.
        day=wellness.day_key(T+10*3600+fit.FIT_EPOCH_OFFSET)
        chart=next(i for i in mobile.daily_health(day)['metrics'] if i['key']=='solar_intensity')
        self.assertGreater(chart['measured']['sample_count'],0)
        a,_,r=self.sync(entries)
        self.assertEqual((r['solar_added'],r['solar_known'],r['solar_remaining']),(0,50,0))
        self.assertFalse(data_requests(a))
    def test_verify_every_view_and_other_budget_unchanged(self):
        entries=files()
        # 34 non-solar proprietary references must retain the old 32 cap.
        for i in range(100,134):
            entries[i]=(72,fitfile(72,message(988,[(0,2,bytes([i]))])),T)
        pending={i:v for i,v in entries.items() if i<=25}
        standard={i:v for i,v in entries.items() if 25<i<=50}
        a,_,r=self.sync(entries,{3:pending,1:standard,0:entries},True)
        self.assertIsNone(r['error'])
        self.assertTrue(r['solar_complete'])
        self.assertEqual((r['solar_added'],r['solar_remaining'],r['inspection_limited']),(50,0,2))
        req=data_requests(a)
        self.assertEqual(len(req),82)
        self.assertCountEqual([i for i in req if i<=50],range(1,51))
        self.assertEqual(r['catalog_types'][1]['subtype'],72)
        self.assertEqual(r['catalog_types'][1]['selected'],32)
    def test_mislabeled_reference_not_solar_complete(self):
        entries=files(2)
        entries[3]=(58,activity(),T)
        # A true FIT activity retains its prior classification even when its
        # directory calls it "solar"; it must not be a verified solar file.
        a,_,r=self.sync(entries)
        self.assertEqual((r['solar_available'],r['solar_added'],r['solar_remaining']),(3,2,1))
        self.assertFalse(r['solar_complete'])
        self.assertEqual(r['activities_added'],1)
    def test_verified_solar_scope_is_model_specific(self):
        a=CatalogPeer(files(50))
        r=ble.run_sync(SequenceBlueZ(a),'not-solar',{'name':'Other watch'},False)
        self.assertEqual(r['solar_added'],0)
        self.assertFalse(data_requests(a))

class Comparison(unittest.TestCase):
    def test_last_six_hours_crosses_midnight_keeps_zero_and_gaps(self):
        local_midnight=wellness.day_bounds('2026-12-31')[0]
        now=local_midnight+1800
        stamps=(now-21601,now-18000,now-10000,now-20,now+60)
        raw=make_fit(58,*[solar(t-fit.FIT_EPOCH_OFFSET,x) for t,x in zip(stamps,(9000,0,2500,10000,9000))])
        decoded=wellness.decode(raw)
        out=wellness.daily('2026-12-31',[decoded,decoded],now=now)
        chart=out['solar_six_hours']
        self.assertEqual(chart['xmax'],21600)
        self.assertEqual(chart['measured']['sample_count'],3)
        self.assertEqual(chart['measured']['minimum'],0)
        self.assertEqual(chart['measured']['latest_stamp'],now-20)
        self.assertEqual([x[1] for x in chart['points']],[0,25,100])
        self.assertEqual(len(chart['points']),3)
        self.assertNotIn('solar_six_hours',wellness.daily('2026-12-30',[decoded],now=now))
    def test_no_samples_not_zero(self):
        now=wellness.day_bounds('2026-12-31')[0]+3600
        c=wellness.daily('2026-12-31',[],now=now)['solar_six_hours']
        self.assertEqual(c['points'],[])
        self.assertEqual(c['measured'],{})

if __name__=='__main__':unittest.main()
