# SPDX-License-Identifier: GPL-3.0-or-later
"""Calendar indexes must use original FIT/measurement dates, not import dates."""
from test_health import dated_fit,msg,u8,u32,session,pulse
from test_wellness import heart,stage,hrv,stress
import datetime as dt
import os, shutil, time, unittest
from unittest.mock import patch
import fit, mobile, wellness
from oecommon import digest

E=fit.FIT_EPOCH_OFFSET
def stamp(y,m,d,h=0,minute=0):
    return int(dt.datetime(y,m,d,h,minute,tzinfo=dt.timezone.utc).timestamp())-E

class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.oldtz=os.environ.get('TZ')
        os.environ['TZ']='Europe/Berlin';time.tzset()
        shutil.rmtree(mobile.DATA,ignore_errors=True)
        mobile.INBOX.mkdir(parents=True)
    def tearDown(self):
        if self.oldtz is None: os.environ.pop('TZ',None)
        else: os.environ['TZ']=self.oldtz
        time.tzset()
    def save(self,name,kind,created,*messages):
        p=mobile.INBOX/(name+'.fit')
        p.write_bytes(dated_fit(kind,created,*messages))
        return p
    def workout(self,name,created,start,sport=1,kind=4):
        # session helper consults test_health.T
        with patch('test_health.T',start):
            return self.save(name,kind,created,session(sport),pulse(start,78,1300))

    def test_calendar_original_creation_date_and_counts(self):
        # UTC 23:30 is 00:30 on the next day in Berlin.
        creation=stamp(2026,1,1,23,30)
        previous=stamp(2026,1,1,12)
        a=self.workout('walk',creation,previous,11)
        b=self.workout('cycle',creation+60,previous,2)
        self.workout('snap',creation+120,previous,60,70)
        (mobile.INBOX/'duplicate.fit').write_bytes(a.read_bytes())
        self.save('health',32,stamp(2026,1,3,12),heart(creation,71),stress(creation,20,60))
        result=mobile.scan()
        self.assertEqual(result['calendar_days'],{
            '2026-01-02':{'activities':2,'snapshots':1,'wellness':True}})
        self.assertEqual([r['id'] for r in result['rows'] if r['day']=='2026-01-02'],[digest(b.read_bytes()),digest(a.read_bytes())])
        self.assertEqual(result['snapshots'][0]['day'],'2026-01-02')
        self.assertEqual(result['wellness_days'],['2026-01-02'])
        os.utime(a,(E+previous,E+previous))
        os.utime(b,None)
        self.assertEqual(mobile.scan()['calendar_days'],result['calendar_days'])

    def test_unknown_dates_excluded_but_still_listed(self):
        self.save('unknown',4,None,msg(18,[(5,0,u8(1))]))
        self.save('unknown-snapshot',70,None,msg(999,[(0,2,u8(10))]))
        start=stamp(2026,4,30,22,10) # local May 1
        self.workout('fallback',None,start)
        r=mobile.scan()
        self.assertEqual(len(r['rows']),2)
        self.assertEqual(len(r['snapshots']),1)
        self.assertIsNone(r['rows'][-1]['day'])
        self.assertIsNone(r['snapshots'][0]['day'])
        self.assertEqual(r['calendar_days'],{'2026-05-01':{'activities':1,'snapshots':0,'wellness':False}})

    def test_overnight_sleep_assigned_to_end_date(self):
        start=stamp(2026,3,28,21)
        end=stamp(2026,3,29,6)
        self.save('sleep',49,end,stage(start,2),stage(start+3600,3),stage(end,1))
        self.save('hrv',68,end,hrv(end))
        result=mobile.scan()
        self.assertEqual(result['calendar_days'],{'2026-03-29':{'activities':0,'snapshots':0,'wellness':True}})
        self.assertTrue(mobile.daily_health('2026-03-29')['sleep'])

    def test_deletion_and_refresh_updates_markers(self):
        t=stamp(2026,12,31,22)
        p=self.workout('run',t,t)
        w=self.save('daily',32,t,heart(t,71))
        self.assertEqual(mobile.scan()['calendar_days']['2026-12-31']['activities'],1)
        p.unlink()
        self.assertEqual(mobile.scan()['calendar_days'],{'2026-12-31':{'activities':0,'snapshots':0,'wellness':True}})
        w.unlink()
        self.assertEqual(mobile.scan()['calendar_days'],{})

    def test_two_measurement_dates_one_monitor_file(self):
        a=stamp(2026,10,24,21,30)
        b=stamp(2026,10,25,0,30)
        self.save('monitor',32,stamp(2026,10,26),heart(a,71),heart(b,70))
        self.assertEqual(set(mobile.scan()['calendar_days']),{'2026-10-24','2026-10-25'})

if __name__=='__main__': unittest.main(verbosity=2)
