# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulated BlueZ discovery and explicitly selected pairing regression tests."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

home=tempfile.TemporaryDirectory()
os.environ['HOME']=home.name
sys.path[:0]=['app','helper']
import bluez,ble,gpx
from gfdi import ProtocolError
from oecommon import database,get,put

class DBusError(Exception):
    def __init__(self,name,message=''):
        super().__init__(name);self.name=name;self.message=message
    def get_dbus_name(self):return self.name
    def get_dbus_message(self):return self.message

ADAPTER='/org/bluez/hci0'
def entry(address,paired=False,name='GPSMAP 66i'):
    path=ADAPTER+'/dev_'+address.replace(':','_')
    values=dict(Address=address,AddressType='random',Name=name,Alias=name,Adapter=ADAPTER,Paired=paired,Bonded=paired,Connected=False,RSSI=-54,UUIDs=[bluez.ML] if paired else [])
    return path,{bluez.DEVICE:values}
A,AI=entry('C0:01:02:03:04:05',True)
B,BI=entry('F0:01:02:03:04:06')
C,CI=entry('D0:01:02:03:04:07',False,'Other device')

class DiscoveryTests(unittest.TestCase):
    def fixture(self):
        b=bluez.BlueZ.__new__(bluez.BlueZ);b.dbus=Mock();b.dbus.DBusException=DBusError
        b.dbus.Dictionary.side_effect=lambda d,**kw:dict(d)
        bus=Mock();adapter=Mock();b.dbus.SystemBus.return_value=bus;b.dbus.Interface.return_value=adapter
        clock=[0.];b.pump=Mock()
        base={ADAPTER:{bluez.ADAPTER:{'Powered':True}},A:AI,C:CI}
        b.objects=lambda:dict(base,**({B:BI} if clock[0]>=.5 else {}))
        return b,bus,adapter,clock

    def test_discovery_separates_same_model_and_keeps_scan_for_pair(self):
        b,bus,adapter,clock=self.fixture();views=[];traces=[]
        def pair(client,d,tick,trace):
            self.assertIs(client,bus);self.assertEqual(d['path'],B)
            adapter.StartDiscovery.assert_called_once();adapter.StopDiscovery.assert_not_called()
            return dict(stage='pair-complete',paired=True)
        b.pair_gpsmap=Mock(side_effect=pair)
        def select():return ble.identity(next(d for d in views[-1] if d['path']==B)) if any(d['path']==B for d in views[-1]) else None
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            r=b.discover_gpsmaps(lambda:None,lambda **kw:traces.append(kw),lambda d,s:views.append(d),select,ble.identity)
        self.assertTrue(r['paired']);b.pair_gpsmap.assert_called_once()
        self.assertEqual({d['path'] for d in views[-1]},{A,B})
        self.assertNotEqual(ble.identity(views[-1][0]),ble.identity(views[-1][1]))
        adapter.StopDiscovery.assert_called_once();bus.close.assert_called_once()
        adapter.SetDiscoveryFilter.assert_called_once_with({'Transport':'le'},timeout=5)

    def test_disappeared_or_unseen_identity_is_never_paired(self):
        b,bus,adapter,clock=self.fixture();traces=[];b.pair_gpsmap=Mock()
        choices=iter(['unknown','finish'])
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            r=b.discover_gpsmaps(lambda:None,lambda **kw:traces.append(kw),lambda *_:None,lambda:next(choices),ble.identity)
        self.assertEqual(r['stage'],'discovery-complete');b.pair_gpsmap.assert_not_called()
        self.assertTrue(any(x.get('selection_error')=='pair-device-changed' for x in traces));bus.close.assert_called_once()

    def test_paired_rows_remain_separate_and_unpaired_not_in_watch_list(self):
        b,bus,adapter,clock=self.fixture();clock[0]=1
        paired=b.candidates();all_gps=b.candidates(True)
        self.assertEqual([x['path'] for x in paired],[A]);self.assertEqual({x['path'] for x in all_gps},{A,B})
        view=ble.device_view(ble.identity(all_gps[0]),all_gps[0],True)
        self.assertEqual(view['identity_suffix'],'03:04:05');self.assertNotIn('address',view)
        self.assertNotIn('C0:01:02:03:04:05',str(view))

    def test_selected_cached_bond_waits_for_exact_identity(self):
        b,bus,adapter,clock=self.fixture();views=[];traces=[];b.pair_gpsmap=Mock()
        selected=ble.identity(b.candidates()[0]);choices=iter([selected])
        callback=[None];seen=[False]
        def subscribe(fn,**kw):callback[0]=fn;return Mock()
        bus.add_signal_receiver.side_effect=subscribe
        def pump():
            if clock[0]>=2 and not seen[0]:
                callback[0](bluez.DEVICE,{'RSSI':-51},[],path=A);seen[0]=True
        b.pump.side_effect=pump
        def import_tracks(d,release):
            self.assertEqual(d['path'],A);self.assertGreaterEqual(clock[0],2)
            adapter.StopDiscovery.assert_not_called();bus.close.assert_not_called()
            release();adapter.StopDiscovery.assert_called_once();bus.close.assert_not_called()
            return dict(added=1,total=1)
        handler=Mock(side_effect=import_tracks)
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            r=b.discover_gpsmaps(lambda:None,lambda **kw:traces.append(kw),lambda d,s:views.append(d),lambda:next(choices,None),ble.identity,on_tracks=handler)
        self.assertEqual(r['stage'],'live-import-complete');self.assertEqual(r['added'],1)
        self.assertTrue(any(x.get('target_wait') for x in traces));self.assertNotIn('link_connected',r)
        b.pair_gpsmap.assert_not_called();handler.assert_called_once();adapter.StopDiscovery.assert_called_once();bus.close.assert_called_once()

    def test_unseen_selected_bond_does_not_import_other_identity(self):
        b,bus,adapter,clock=self.fixture();selected=ble.identity(b.candidates()[0]);choices=iter([selected]);handler=Mock();b.pair_gpsmap=Mock()
        with patch('bluez.DISCOVERY_WAIT',3),patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaisesRegex(ProtocolError,'target-not-seen'):
                b.discover_gpsmaps(lambda:None,lambda **kw:None,lambda *_:None,lambda:next(choices,None),ble.identity,on_tracks=handler)
        handler.assert_not_called();b.pair_gpsmap.assert_not_called();bus.close.assert_called_once()

    def test_pair_and_import_before_private_bus_is_closed(self):
        b,bus,adapter,clock=self.fixture();views=[];paired=[False]
        objects=b.objects
        def current():
            result=objects()
            if B in result and paired[0]:result[B]={bluez.DEVICE:dict(BI[bluez.DEVICE],Paired=True,Bonded=True,Connected=True)}
            return result
        b.objects=current
        def pair(client,d,tick,trace):
            self.assertIs(client,bus);self.assertEqual(d['path'],B);paired[0]=True
            adapter.StopDiscovery.assert_not_called()
            return dict(stage='pair-complete',paired=True,bonded=True,link_connected=True)
        b.pair_gpsmap=Mock(side_effect=pair)
        def select():return ble.identity(next(d for d in views[-1] if d['path']==B)) if any(d['path']==B for d in views[-1]) else None
        def importer(d,release):
            self.assertTrue(d['paired'] and d['connected']);self.assertEqual(d['path'],B)
            bus.close.assert_not_called();adapter.StopDiscovery.assert_not_called();release()
            bus.close.assert_not_called();return dict(added=1,total=1)
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            r=b.discover_gpsmaps(lambda:None,lambda **kw:None,lambda d,s:views.append(d),select,ble.identity,on_tracks=importer)
        self.assertEqual(r['stage'],'live-import-complete');self.assertEqual(r['added'],1)
        b.pair_gpsmap.assert_called_once();bus.close.assert_called_once();adapter.StopDiscovery.assert_called_once()

    def test_pair_identity_changed_does_not_import_alternative(self):
        b,bus,adapter,clock=self.fixture();views=[];b.pair_gpsmap=Mock(return_value=dict(stage='pair-complete',paired=True))
        # Original selected unpaired entry never becomes paired in BlueZ.
        handler=Mock()
        def select():return ble.identity(next(d for d in views[-1] if d['path']==B)) if any(d['path']==B for d in views[-1]) else None
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            r=b.discover_gpsmaps(lambda:None,lambda **kw:None,lambda d,s:views.append(d),select,ble.identity,on_tracks=handler)
        self.assertEqual(r['stage'],'pair-refresh');handler.assert_not_called();bus.close.assert_called_once()

class PairTests(unittest.TestCase):
    def fixture(self,reply='success',already=False):
        b=bluez.BlueZ.__new__(bluez.BlueZ);b.dbus=Mock();b.dbus.DBusException=DBusError;b.pump=Mock()
        bus=Mock();proxy=Mock();props=Mock();b.dbus.Interface.side_effect=lambda obj,i:props if i==bluez.PROPS else proxy
        values=dict(BI[bluez.DEVICE],Paired=already,Bonded=already)
        props.GetAll.side_effect=lambda *a,**kw:dict(values)
        def pair(**kw):
            if reply=='success':values.update(Paired=True,Bonded=True,Connected=True,ServicesResolved=True);kw['reply_handler']()
            elif reply=='no-agent':kw['error_handler'](DBusError('org.bluez.Error.Failed','No agent available'))
            elif reply=='rejected':kw['error_handler'](DBusError('org.bluez.Error.AuthenticationRejected'))
        proxy.Pair.side_effect=pair
        device=dict(path=B,address=values['Address'],adapter_path=ADAPTER,name=values['Name'])
        return b,bus,proxy,props,values,device

    def test_explicit_pair_verified_does_not_change_trust_or_remove_bond(self):
        b,bus,proxy,props,values,d=self.fixture();t=[]
        r=b.pair_gpsmap(bus,d,lambda:None,lambda **kw:t.append(kw))
        self.assertTrue(r['paired'] and r['bonded']);self.assertEqual(r['stage'],'pair-complete')
        proxy.Pair.assert_called_once();proxy.CancelPairing.assert_not_called();props.Set.assert_not_called()
        self.assertEqual([c[0] for c in proxy.method_calls],['Pair'])
        self.assertTrue(any(x.get('stage')=='pairing-gpsmap' for x in t))

    def test_existing_bond_never_pairs_again(self):
        b,bus,proxy,props,values,d=self.fixture(already=True)
        self.assertEqual(b.pair_gpsmap(bus,d,lambda:None,lambda **kw:None)['pair_reply'],'already-paired')
        proxy.Pair.assert_not_called()

    def test_changed_device_refused_before_pair(self):
        b,bus,proxy,props,values,d=self.fixture();values['Address']='00:00:00:00:00:00'
        with self.assertRaisesRegex(ProtocolError,'pair-device-changed'):b.pair_gpsmap(bus,d,lambda:None,lambda **kw:None)
        proxy.Pair.assert_not_called()

    def test_no_system_agent_or_rejection_reported_no_retry(self):
        for reason in ('no-agent','rejected'):
            b,bus,proxy,props,values,d=self.fixture(reason);t=[]
            with self.assertRaises(DBusError):b.pair_gpsmap(bus,d,lambda:None,lambda **kw:t.append(kw))
            if reason=='no-agent':self.assertTrue(any(x.get('pair_reason')=='no-system-agent' for x in t))
            proxy.Pair.assert_called_once();proxy.CancelPairing.assert_not_called()

    def test_timeout_cancels_only_own_pending_pair(self):
        b,bus,proxy,props,values,d=self.fixture('pending');clock=[0.]
        with patch('bluez.time.monotonic',side_effect=lambda:clock[0]),patch('bluez.time.sleep',side_effect=lambda x:clock.__setitem__(0,clock[0]+x)):
            with self.assertRaisesRegex(ProtocolError,'pair-timeout'):b.pair_gpsmap(bus,d,lambda:None,lambda **kw:None)
        proxy.Pair.assert_called_once();proxy.CancelPairing.assert_called_once()

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        with database(self.root) as db:put(db,'ble_live',dict(code='no-watch',heartbeat=time.time(),devices=[]))
    def test_scan_without_existing_bond_select_only_fresh_explicit_identity(self):
        self.assertFalse(gpx.ble_request(self.root,'discover','arbitrary')['ok'])
        self.assertTrue(gpx.ble_request(self.root,'discover','')['ok'])
        with database(self.root) as db:
            job=gpx.ble_claim(db,{})
            gpx.ble_update(db,job,stage='discovering-gpsmap',discovered=[dict(id='new',fresh=True,paired=False),dict(id='old',fresh=True,paired=True),dict(id='stale',fresh=False,paired=False)])
        self.assertFalse(gpx.ble_select(self.root,'wrong','new')['ok'])
        self.assertFalse(gpx.ble_select(self.root,job['id'],'old')['ok'])
        self.assertFalse(gpx.ble_select(self.root,job['id'],'stale')['ok'])
        self.assertTrue(gpx.ble_select(self.root,job['id'],'new')['ok'])
        self.assertFalse(gpx.ble_select(self.root,job['id'],'new')['ok'])
        with database(self.root) as db:
            self.assertEqual(gpx.ble_take_selection(db,job),'new')
            self.assertIsNone(gpx.ble_take_selection(db,job))
            gpx.ble_reset(db)
        self.assertFalse(gpx.ble_select(self.root,job['id'],'new')['ok'])

    def test_live_import_queue_allows_cached_paired_but_not_stale_unpaired(self):
        self.assertTrue(gpx.ble_request(self.root,'discover-tracks','')['ok'])
        with database(self.root) as db:
            job=gpx.ble_claim(db,{})
            gpx.ble_update(db,job,stage='discovering-gpsmap',discovered=[dict(id='old',fresh=False,paired=True),dict(id='stale',fresh=False,paired=False)])
        self.assertFalse(gpx.ble_select(self.root,job['id'],'stale')['ok'])
        self.assertTrue(gpx.ble_select(self.root,job['id'],'old')['ok'])
        with database(self.root) as db:
            self.assertEqual(gpx.ble_take_selection(db,job),'old')
            gpx.ble_update(db,job,target_wait=True)
        self.assertFalse(gpx.ble_select(self.root,job['id'],'old')['ok'])
        self.assertTrue(gpx.ble_select(self.root,job['id'],'finish')['ok'])

if __name__=='__main__':unittest.main(verbosity=2)
