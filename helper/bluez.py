# SPDX-License-Identifier: GPL-3.0-or-later
"""BlueZ transport. Uses OS bonding; never requests or stores a pairing PIN."""
from collections import deque
import re
from contextlib import contextmanager, ExitStack
import struct
import time
from gfdi import ProtocolError

SUFFIX='-667b-11e3-949a-0800200c9a66'
def uuid(short):
    return '6a4e'+short+SUFFIX
ML=uuid('2800')
LEGACY_SERVICES={uuid('2401'),uuid('8022'),'9b012401-bc30-ce9a-e111-0f67e491abde'}
SERVICES={ML,*LEGACY_SERVICES}
FTP='00001106-0000-1000-8000-00805f9b34fb'
GPSMAP=re.compile(r'\bgpsmap\s*[0-9]',re.I)
DEVICE='org.bluez.Device1'
CHAR='org.bluez.GattCharacteristic1'
GATT='org.bluez.GattService1'
ADAPTER='org.bluez.Adapter1'
PROPS='org.freedesktop.DBus.Properties'

def write_mode(flags):
    # The GPSMAP 66i advertises WRITE WITHOUT RESPONSE only on its data
    # channels. BlueZ requires type='command' for these characteristics.
    # Preserve acknowledged writes where the remote supports both.
    if 'write' in flags:return 'request'
    if 'write-without-response' in flags:return 'command'
    return None


# A D-Bus timeout does not establish whether the radio link exists.
LINK_WAIT=60
SERVICE_WAIT=30
SCAN_WAIT=8
DISCOVERY_WAIT=90
PAIR_WAIT=90
DISCOVERY_FRESH=30
DEFERRED_ERRORS={'org.freedesktop.DBus.Error.NoReply','org.freedesktop.DBus.Error.Timeout',
                 'org.freedesktop.DBus.Error.TimedOut','org.bluez.Error.InProgress',
                 'org.bluez.Error.AlreadyConnected'}

def error_name(exc):
    getter=getattr(exc,'get_dbus_name',None)
    name=str(getter() or '') if getter else ''
    if len(name)<=100 and re.fullmatch(r'(?:org\.bluez\.Error\.|org\.freedesktop\.DBus\.Error\.)[A-Za-z0-9._]+',name):
        return name
    return 'unknown'

def connect_error_reason(exc):
    """Return only recognized BlueZ/controller reasons, never arbitrary messages."""
    getter=getattr(exc,'get_dbus_message',None)
    message=str(getter() or '').strip().lower() if getter else ''
    # The message often carries the actual controller reason while the D-Bus
    # name is just org.bluez.Error.Failed. Keep a fixed vocabulary for privacy.
    reasons=(
        ('le-connection-abort-by-local','le-connection-abort-by-local'),
        ('le-connection-abort-by-remote','le-connection-abort-by-remote'),
        ('le-connection-failed','le-connection-failed'),
        ('br-connection-profile-unavailable','br-connection-profile-unavailable'),
        ('br-connection-page-timeout','br-connection-page-timeout'),
        ('connection failed to be established','connection-failed-to-establish'),
        ('connection timed out','connection-timed-out'),
        ('connection timeout','connection-timed-out'),
        ('connection refused','connection-refused'),
        ('connection reset by peer','connection-reset-by-peer'),
        ('software caused connection abort','local-connection-abort'),
        ('operation already in progress','in-progress'),
        ('protocol not available','profile-unavailable'),
        ('host is down','host-down'),
        ('network is down','network-down'),
        ('no route to host','host-unreachable'),
        ('authentication failed','authentication-failed'),
        ('authentication rejected','authentication-rejected'),
        ('pin or key missing','pin-or-key-missing'),
        ('no agent','no-system-agent'),
        ('not authorized','not-authorized'),
        ('permission denied','permission-denied'),
        ('input/output error','io-error'),
    )
    for match,reason in reasons:
        if match in message:return reason
    return 'unclassified' if message else ''

class BlueZ:
    def __init__(self):
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        DBusGMainLoop(set_as_default=True)
        self.dbus=dbus
        self.loop=GLib.MainContext.default()
        self.bus=dbus.SystemBus()
    def interface(self,path,interface):
        return self.dbus.Interface(self.bus.get_object('org.bluez',path),interface)
    def objects(self,priority=None):
        if priority is None:return self.interface('/','org.freedesktop.DBus.ObjectManager').GetManagedObjects(timeout=8)
        # When a call-enabled companion is active, don't stall the notification
        # channel during a full ObjectManager enumeration. This is read-only.
        obj=self.bus.get_object('org.bluez','/',introspect=False)
        return priority(self.dbus.Interface(obj,'org.freedesktop.DBus.ObjectManager').GetManagedObjects,timeout=8)
    def candidates(self,include_unpaired_gps=False,objects=None):
        if objects is None:objects=self.objects()
        powered=any(p.get(ADAPTER,{}).get('Powered',False) for p in objects.values())
        if not powered:
            raise ProtocolError('bluetooth-off')
        out=[]
        for path,ifaces in objects.items():
            d=ifaces.get(DEVICE,{})
            if not objects.get(d.get('Adapter'),{}).get(ADAPTER,{}).get('Powered'):
                continue
            name=str(d.get('Alias',d.get('Name','Garmin')))[:80]
            model=str(d.get('Name','')).lower()
            advertised={str(u).lower() for u in d.get('UUIDs',[])}
            gps=bool(GPSMAP.search(model))
            if not d.get('Paired') and not (include_unpaired_gps and gps):continue
            known=gps or bool(SERVICES.intersection(advertised))
            known=known or 0x0087 in d.get('ManufacturerData',{}) or model.startswith(
                ('garmin','forerunner','fenix','fēnix','venu','vivoactive','vivomove','vivosmart','vívo','instinct','epix','descent','tactix','enduro','quatix','marq','approach','edge','lily','index bpm'))
            if known and d.get('Address'):
                out.append(dict(path=str(path),name=name,address=str(d['Address']),connected=bool(d.get('Connected')),
                                model_name=model,gps=gps,ftp=FTP in advertised,gfdi=bool(SERVICES.intersection(advertised)),
                                paired=bool(d.get('Paired')),bonded=bool(d.get('Bonded',d.get('Paired'))),
                                address_type=str(d.get('AddressType','unknown')) if str(d.get('AddressType')) in ('public','random') else 'unknown',
                                adapter_path=str(d.get('Adapter','')),blocked=bool(d.get('Blocked')),
                                rssi=int(d['RSSI']) if 'RSSI' in d and -127<=int(d['RSSI'])<=20 else None,
                                adapter_address=str(objects.get(d.get('Adapter'),{}).get(ADAPTER,{}).get('Address',''))))
        return out
    def link_properties(self,props,device):
        values=props.GetAll(DEVICE,timeout=4)
        if not values.get('Paired') or str(values.get('Address','')).upper()!=device['address'].upper():
            raise ProtocolError('not-paired')
        return values

    def pair_gpsmap(self,bus,device,tick,trace):
        """Explicit Pair on a live selected identity, using the system agent.

        BlueZ routes challenge/confirmation to its default agent. We do not
        collect or store PINs, register as default agent, set trust, or remove
        any existing bond. Pair and discovery belong to this private client.
        """
        path=device['path']
        obj=bus.get_object('org.bluez',path)
        props=self.dbus.Interface(obj,PROPS)
        proxy=self.dbus.Interface(obj,DEVICE)
        before=props.GetAll(DEVICE,timeout=4)
        if (str(before.get('Address','')).upper()!=device['address'].upper() or
            str(before.get('Adapter',''))!=device['adapter_path'] or
            not GPSMAP.search(str(before.get('Name',''))) or before.get('Blocked')):
            raise ProtocolError('pair-device-changed')
        if before.get('Paired'):
            return dict(stage='pair-complete',paired=True,bonded=bool(before.get('Bonded',True)),pair_reply='already-paired')
        reply={'state':'pending','error':None}
        def answered(*args):reply.update(state='acknowledged',error=None)
        def failed(exc):reply.update(state=error_name(exc),error=exc)
        trace(stage='pairing-gpsmap',pair_reply='pending',pair_identity=device['address'][-8:],pair_name=device['name'])
        tick()
        try:proxy.Pair(reply_handler=answered,error_handler=failed,timeout=75)
        except self.dbus.DBusException as exc:failed(exc)
        deadline=time.monotonic()+PAIR_WAIT
        completed=False
        try:
            last=None
            while True:
                tick();self.pump()
                state=reply['state']
                deferred=state in DEFERRED_ERRORS or state=='org.bluez.Error.AlreadyExists'
                if reply['error'] is not None and not deferred:
                    trace(stage='pair-failed',pair_reply=state,pair_reason=connect_error_reason(reply['error']))
                    raise reply['error']
                try:current=props.GetAll(DEVICE,timeout=4)
                except self.dbus.DBusException as exc:
                    if error_name(exc) in ('org.freedesktop.DBus.Error.UnknownObject','org.bluez.Error.DoesNotExist') and state=='acknowledged':
                        # BlueZ may resolve an identity to a new device object.
                        # Do not silently follow or authorize a different address.
                        completed=True
                        return dict(stage='pair-refresh',pair_reply=state,paired=False)
                    if error_name(exc) not in DEFERRED_ERRORS:raise
                    current={}
                now=time.monotonic()
                if current and (not GPSMAP.search(str(current.get('Name',''))) or str(current.get('Adapter',''))!=device['adapter_path']):
                    raise ProtocolError('pair-device-changed')
                paired=bool(current.get('Paired'))
                # A changed address on the same object is accepted only after
                # a successful Pair reply and a fresh paired property.
                same=str(current.get('Address','')).upper()==device['address'].upper()
                if current and not same and not (paired and state=='acknowledged'):
                    raise ProtocolError('pair-device-changed')
                detail=(state,paired)
                if detail!=last:
                    trace(pair_reply=state,pair_reason=connect_error_reason(reply['error']),paired=paired)
                    last=detail
                self.pump()
                if reply['error'] is not None and reply['state'] not in DEFERRED_ERRORS and reply['state']!='org.bluez.Error.AlreadyExists':
                    trace(stage='pair-failed',pair_reply=reply['state'],pair_reason=connect_error_reason(reply['error']))
                    raise reply['error']
                if paired and (reply['state']=='acknowledged' or reply['state']=='org.bluez.Error.AlreadyExists' or (same and reply['state'] in DEFERRED_ERRORS)):
                    completed=True
                    return dict(stage='pair-complete',pair_reply=reply['state'],paired=True,bonded=bool(current.get('Bonded',True)),link_connected=bool(current.get('Connected')),services_resolved=bool(current.get('ServicesResolved')))
                if now>=deadline:raise ProtocolError('pair-timeout')
                time.sleep(.4)
        finally:
            # Never cancel a foreign ongoing pairing or undo a completed bond.
            if not completed and reply['state'] in ('pending','org.freedesktop.DBus.Error.NoReply','org.freedesktop.DBus.Error.Timeout','org.freedesktop.DBus.Error.TimedOut'):
                try:proxy.CancelPairing(timeout=4)
                except self.dbus.DBusException:pass

    def discover_gpsmaps(self,tick,trace,publish,select,keyfn,on_tracks=None):
        """Keep a bounded LE discovery session open until explicit selection.

        A row is keyed by adapter and address, never merged by model/name.
        Cached paired rows may be shown, but only a recently observed unpaired
        GPSMAP is eligible for Pair. No other devices are published.
        """
        objects=self.objects()
        adapters=[str(p) for p,v in objects.items() if v.get(ADAPTER,{}).get('Powered') and re.fullmatch(r'/org/bluez/hci[0-9]+',str(p))][:4]
        if not adapters:raise ProtocolError('bluetooth-off')
        def gpsmaps(objs):return [d for d in self.candidates(True,objs) if d['gps'] and d['adapter_path'] in adapters and re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',d['address'])]
        baseline={d['path'] for d in gpsmaps(objects)}
        known=set(baseline)
        seen={}
        bus=self.dbus.SystemBus(private=True)
        scans=[];signal=None
        # Keep the private client alive until the selected operation is done,
        # but release its discovery sessions as soon as the GATT link is ready.
        def release_scan():
            while scans:
                a=scans.pop()
                try:a.StopDiscovery(timeout=4)
                except self.dbus.DBusException as exc:trace(scan_stop_error=error_name(exc))
            trace(scan_state='released')
        def changed(interface,updated,invalidated,path=None):
            # Do not keep bystander addresses or advertisement bytes.
            if path in known and set(updated).intersection({'RSSI','ManufacturerData','ServiceData','Name'}):
                seen[path]=time.monotonic()
        try:
            signal=bus.add_signal_receiver(changed,signal_name='PropertiesChanged',dbus_interface=PROPS,bus_name='org.bluez',arg0=DEVICE,path_keyword='path')
            for path in adapters:
                tick()
                a=self.dbus.Interface(bus.get_object('org.bluez',path),ADAPTER)
                try:
                    a.SetDiscoveryFilter(self.dbus.Dictionary({'Transport':'le'},signature='sv'),timeout=5)
                    tick();a.StartDiscovery(timeout=5)
                    scans.append(a)
                except self.dbus.DBusException as exc:
                    trace(scan_error=error_name(exc),scan_reason=connect_error_reason(exc))
            if not scans:raise ProtocolError('discovery-failed')
            deadline=time.monotonic()+DISCOVERY_WAIT
            trace(stage='discovering-gpsmap',scan_state='active')
            last_views=None;last_report=-1;target=None
            while True:
                tick();self.pump()
                now=time.monotonic()
                devices=[]
                for d in gpsmaps(self.objects()):
                    path=d['path']
                    if path not in known:
                        # Newly created/named GPSMAP object while scanning.
                        seen[path]=now;known.add(path)
                    fresh=path in seen and 0<=now-seen[path]<DISCOVERY_FRESH
                    devices.append(dict(d,fresh=fresh))
                devices=sorted(devices,key=lambda d:(not d['paired'],d['name'],d['address']))[:32]
                by_id={keyfn(d):d for d in devices}
                signature=tuple((keyfn(d),d['paired'],d['connected'],d['fresh'],d['rssi'],d['gfdi']) for d in devices)
                remaining=max(0,int(deadline-now))
                if signature!=last_views or now-last_report>=2:
                    publish(devices,remaining);last_views=signature;last_report=now
                choice=select()
                if choice=='finish' or now>=deadline:
                    if target and choice!='finish':raise ProtocolError('target-not-seen')
                    return dict(stage='discovery-complete',seconds_remaining=0)
                if choice and target is None:
                    d=by_id.get(choice)
                    if not d or d['blocked'] or (not d['fresh'] and not (on_tracks and d['paired'])):
                        trace(selection_error='pair-device-changed')
                    elif d['paired'] and not on_tracks:
                        trace(selection_error='already-paired')
                    elif on_tracks and d['paired'] and not (d['fresh'] or d['connected']):
                        # Explicitly selected existing bond: wait for that exact
                        # identity, not whichever same-name entry appears first.
                        target=choice
                        trace(target_wait=True,target_identity=d['address'][-8:],target_name=d['name'],selection_error='')
                    else:target=choice
                if target:
                    d=by_id.get(target)
                    if d and not d['blocked'] and (d['fresh'] or (d['paired'] and d['connected'])):
                        trace(target_wait=False,target_identity=d['address'][-8:],target_name=d['name'],selection_error='')
                        if d['paired']:
                            # Do not call Pair again on a previously bonded identity.
                            result=dict(stage='pair-complete',paired=True,bonded=d.get('bonded',True),link_connected=d['connected'],pair_reply='already-paired')
                        else:
                            result=self.pair_gpsmap(bus,d,tick,trace)
                        if result.get('paired'):
                            d.update(paired=True,bonded=result.get('bonded',True),connected=result.get('link_connected',d['connected']))
                            publish(devices,0)
                            if on_tracks:
                                # Only reuse the selected, revalidated address and
                                # BlueZ object. Never follow a changed identity.
                                fresh=next((x for x in self.candidates() if x['gps'] and x['path']==d['path'] and x['address'].upper()==d['address'].upper()),None)
                                if not fresh:return dict(result,stage='pair-refresh')
                                trace(**dict(result,stage='live-import-start'))
                                imported=on_tracks(fresh,release_scan)
                                return {**{k:v for k,v in result.items() if k not in ('link_connected','services_resolved','stage')},**imported,'stage':'live-import-complete'}
                        return result
                time.sleep(.7)
        finally:
            try:
                if scans:release_scan()
                if signal is not None:signal.remove()
            finally:bus.close()
            trace(scan_state='released')

    @contextmanager
    def scan_assist(self,device,adapter_path,tick,trace):
        """Own a temporary LE discovery session on an independent D-Bus client.

        Only observe fresh discovery-property signals for the chosen bonded
        device. Absence of a change is inconclusive, not proof it is absent.
        Closing the private bus also releases this client's discovery session
        if StartDiscovery or StopDiscovery timed out.
        """
        if not re.fullmatch(r'/org/bluez/hci[0-9]+',adapter_path) or not device['path'].startswith(adapter_path+'/dev_'):
            trace(scan_state='adapter-unavailable')
            yield
            return
        bus=adapter=signal=None
        acquired=False
        seen=False
        def changed(interface,updated,invalidated):
            nonlocal seen
            if not seen and set(updated).intersection({'RSSI','ManufacturerData','ServiceData'}):
                seen=True
                details=dict(scan_target_seen=True)
                if 'RSSI' in updated:
                    rssi=int(updated['RSSI'])
                    if -127<=rssi<=20:details['scan_rssi']=rssi
                trace(**details)
        try:
            # Avoid reconfiguring or stopping another client's discovery.
            # Do not request discoverability, change bonding, or enumerate
            # bystander devices. The kernel/BlueZ manages radio discovery.
            try:
                tick()
                trace(stage='le-scan-start',scan_state='starting',scan_target_seen=False)
                bus=self.dbus.SystemBus(private=True)
                adapter=self.dbus.Interface(bus.get_object('org.bluez',adapter_path),ADAPTER)
                signal=bus.add_signal_receiver(changed,signal_name='PropertiesChanged',
                    dbus_interface=PROPS,bus_name='org.bluez',path=device['path'],arg0=DEVICE)
                adapter.SetDiscoveryFilter(self.dbus.Dictionary({'Transport':'le'},signature='sv'),timeout=5)
                tick()
                adapter.StartDiscovery(timeout=5)
                acquired=True
                trace(stage='le-scan-wait',scan_state='active')
                deadline=time.monotonic()+SCAN_WAIT
                while time.monotonic()<deadline and not seen:
                    tick()
                    self.pump()
                    if not seen:time.sleep(.25)
                trace(scan_state='active',scan_target_seen=seen)
            except self.dbus.DBusException as exc:
                # Older stacks may not support LE-only discovery. Allow the
                # original connection method once, with the scan error visible.
                trace(scan_state='failed',scan_error=error_name(exc),scan_reason=connect_error_reason(exc))
            yield
        finally:
            try:
                if acquired:
                    try:adapter.StopDiscovery(timeout=5)
                    except self.dbus.DBusException as exc:trace(scan_stop_error=error_name(exc))
                if signal is not None:signal.remove()
            finally:
                if bus is not None:bus.close()
            if acquired:trace(scan_state='released',scan_target_seen=seen)

    @contextmanager
    def resolved_link(self,device,tick,trace=lambda **kw:None,keep=False,scan_release=None,scan_watch=False):
        """One bounded async Connect, verifying independent BlueZ link properties."""
        path=device['path']
        d=self.interface(path,DEVICE)
        props=self.interface(path,PROPS)
        started=False
        success=False
        reply={'state':'existing','error':None}
        scan=ExitStack()
        t0=time.monotonic()
        try:
            trace(stage='bond-check')
            bond_deadline=time.monotonic()+12
            while True:
                tick()
                self.pump()
                try:info=self.link_properties(props,device)
                except self.dbus.DBusException as exc:
                    name=error_name(exc)
                    if name not in DEFERRED_ERRORS:raise
                    trace(stage='bond-check-wait',connection_property_error=name,
                          connection_elapsed=int(time.monotonic()-t0))
                    if time.monotonic()>=bond_deadline:raise ProtocolError('link-properties-timeout') from exc
                    time.sleep(.45)
                else:break
            if (device.get('gps') or scan_watch) and not info.get('Connected') and scan_release is None:
                # Scan before Connect, keep our own scan session active until
                # BlueZ reports a verified link and resolved services.
                scan.enter_context(self.scan_assist(device,str(info.get('Adapter','')),tick,trace))
                tick()
                info=self.link_properties(props,device)
            connected=bool(info.get('Connected'))
            service_deadline=time.monotonic()+SERVICE_WAIT if connected else None
            if not connected:
                started=True
                reply['state']='pending'
                def answered(*args):
                    reply.update(state='acknowledged',error=None)
                def failed(exc):
                    reply.update(state=error_name(exc),error=exc)
                trace(stage='link-connect-request',connect_reply='pending',link_connected=False,services_resolved=False)
                # The GLib context is pumped below. Never block the helper's
                # heartbeat, or issue a second Connect while this one is pending.
                try:
                    d.Connect(reply_handler=answered,error_handler=failed,timeout=45)
                except self.dbus.DBusException as exc:
                    failed(exc)
            link_deadline=time.monotonic()+LINK_WAIT
            last_trace=None
            last_update=-1.
            prop_error=''
            while True:
                tick()
                self.pump()
                if reply['error'] is not None and reply['state'] not in DEFERRED_ERRORS:
                    # An authentication, rejection or unrelated connection
                    # error must not be hidden by a stale Connected property.
                    trace(stage='link-connect-failed' if reply['state']=='org.bluez.Error.Failed' else 'link-connect-rejected',connect_reply=reply['state'],connect_reason=connect_error_reason(reply['error']))
                    raise reply['error']
                try:
                    current=self.link_properties(props,device)
                except self.dbus.DBusException as exc:
                    prop_error=error_name(exc)
                    if prop_error not in DEFERRED_ERRORS:raise
                    current=None
                else:
                    prop_error=''
                now=time.monotonic()
                # Only a successful fresh property read can authorize GATT use.
                if current is not None:
                    fresh=bool(current.get('Connected'))
                    if connected and not fresh:
                        trace(stage='link-lost',link_connected=False,services_resolved=False)
                        raise ProtocolError('link-lost')
                    if fresh and not connected:
                        connected=True
                        service_deadline=now+SERVICE_WAIT
                    resolved=fresh and bool(current.get('ServicesResolved'))
                else:
                    fresh=resolved=None
                stage='services-wait' if connected else 'link-wait'
                detail=dict(stage=stage,connect_reply=reply['state'],connect_reason=connect_error_reason(reply['error']),link_connected=fresh,
                            services_resolved=resolved,connection_property_error=prop_error,
                            connection_elapsed=int(now-t0))
                signature=(stage,reply['state'],fresh,resolved,prop_error)
                if signature!=last_trace or now-last_update>=3:
                    trace(**detail)
                    last_trace=signature
                    last_update=now
                if current is not None and fresh and resolved:
                    # Dispatch any error delivered while GetAll was pending
                    # before allowing the Garmin session to send bytes.
                    self.pump()
                    if reply['error'] is not None and reply['state'] not in DEFERRED_ERRORS:
                        trace(stage='link-connect-failed' if reply['state']=='org.bluez.Error.Failed' else 'link-connect-rejected',connect_reply=reply['state'],connect_reason=connect_error_reason(reply['error']))
                        raise reply['error']
                    scan.close()
                    if scan_release is not None:scan_release()
                    # Service discovery can take time; recheck after releasing
                    # our discovery session before giving access to GATT.
                    current=self.link_properties(props,device)
                    if not current.get('Connected') or not current.get('ServicesResolved'):
                        trace(stage='link-lost',link_connected=bool(current.get('Connected')),services_resolved=bool(current.get('ServicesResolved')))
                        raise ProtocolError('link-lost')
                    self.pump()
                    if reply['error'] is not None and reply['state'] not in DEFERRED_ERRORS:
                        trace(stage='link-connect-failed' if reply['state']=='org.bluez.Error.Failed' else 'link-connect-rejected',connect_reply=reply['state'],connect_reason=connect_error_reason(reply['error']))
                        raise reply['error']
                    trace(**dict(detail,stage='services-resolved',connect_reply=reply['state'],connect_reason=connect_error_reason(reply['error'])))
                    success=True
                    yield d,props,current
                    return
                if not connected and now>=link_deadline:
                    raise ProtocolError('link-timeout')
                if connected and service_deadline is not None and now>=service_deadline:
                    raise ProtocolError('service-timeout')
                time.sleep(.45)
        finally:
            scan.close()
            # InProgress / AlreadyConnected indicate some connection was
            # initiated elsewhere. Do not disconnect that client's link.
            foreign=reply['state'] in ('org.bluez.Error.InProgress','org.bluez.Error.AlreadyConnected')
            if started and not foreign and (not keep or not success):
                try:d.Disconnect(timeout=8)
                except self.dbus.DBusException:pass

    def establish_link(self,device,tick,trace=lambda **kw:None):
        with self.resolved_link(device,tick,trace,keep=True):
            return dict(stage='link-ready',link_connected=True,services_resolved=True)

    def inspect_services(self,device,tick,trace=lambda **kw:None):
        path=device['path']
        with self.resolved_link(device,tick,trace) as (d,props,info):
            tick()
            advertised={str(u).lower() for u in info.get('UUIDs',[])}
            objects=self.objects()
            services={str(ifs[GATT].get('UUID','')).lower() for p,ifs in objects.items()
                      if str(p).startswith(path+'/') and GATT in ifs}
            uuids=sorted(x for x in advertised|services if re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',x))[:128]
            characteristics=[]
            for p,ifs in objects.items():
                c=ifs.get(CHAR,{})
                if not str(p).startswith(path+'/') or not c:continue
                service=str(objects.get(c.get('Service'),{}).get(GATT,{}).get('UUID','')).lower()
                characteristic=str(c.get('UUID','')).lower()
                if (service in SERVICES or service==uuid("3e10") or service=="00003e10-0000-1000-8000-00805f9b34fb") and re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',characteristic):
                    flags=sorted(set(map(str,c.get('Flags',[])))&{'read','write','write-without-response','notify','indicate','encrypt-read','encrypt-write','encrypt-authenticated-write'})
                    characteristics.append(dict(service=service,uuid=characteristic,flags=flags))
            return dict(uuids=uuids,ftp=FTP in uuids,gfdi=bool(SERVICES.intersection(uuids)),characteristics=characteristics[:64])
    def pump(self):
        # Bound each drain against other devices continuously emitting signals.
        for _ in range(128):
            if not self.loop.pending():
                break
            self.loop.iteration(False)
    @contextmanager
    def connect(self,device,tick,mode="auto",trace=lambda **kw:None,scan_release=None,scan_watch=False):
        path=device['path']
        if mode not in ('auto','ml-rx','ml-tx','legacy'):
            raise ProtocolError('unsupported-protocol')
        with self.resolved_link(device,tick,trace,scan_release=scan_release,**({'scan_watch':True} if scan_watch else {})) as (d,props,info):
            chars={}
            objects=self.objects()
            for p,ifs in objects.items():
                c=ifs.get(CHAR,{})
                if not str(p).startswith(path+'/') or not c:
                    continue
                service=objects.get(c.get('Service'),{}).get(GATT,{})
                if str(service.get('UUID','')).lower() in SERVICES:
                    chars.setdefault(str(c.get('UUID','')).lower(),[]).append((str(p),set(map(str,c.get('Flags',[]))),str(c.get('Service'))))
            # Prefer the documented ordinary Multi-Link subset; legacy UUIDs are fallback.
            pairs=[(uuid('281'+str(i)),uuid('282'+str(i)),True) for i in range(5)]
            pairs += [(uuid('cd28'),uuid('4c80'),False),
                      ('4acbcd28-7425-868e-f447-915c8f00d0cb','df334c80-e6a7-d082-274d-78fc66f85e16',False)]
            matches=[]
            for rx,tx,ml in pairs:
                if (mode=='legacy' and ml) or (mode in ('ml-rx','ml-tx') and not ml):
                    continue
                for r in chars.get(rx,[]):
                    for t in chars.get(tx,[]):
                        tx_mode=write_mode(t[1])
                        rx_mode=write_mode(r[1])
                        if r[2]!=t[2] or not r[1].intersection({'notify','indicate'}) or not tx_mode:
                            continue
                        control_rx=ml and (mode=='ml-rx' or (mode=='auto' and device.get('gps') and rx_mode is not None))
                        if control_rx and not rx_mode:continue
                        matches.append((r[0],t[0],ml,control_rx,rx,tx,tx_mode,rx_mode))
            if matches:
                r,t,ml,control_rx,rx,tx,tx_mode,rx_mode=matches[0]
                transport=Transport(self,r,t,ml,tick,control_rx=control_rx,trace=trace,
                                    tx_mode=tx_mode,rx_mode=rx_mode,
                                    link_check=lambda:bool(props.Get(DEVICE,"Connected",timeout=5) and props.Get(DEVICE,"Paired",timeout=5)))
                transport.priority_link_check=lambda run:bool(run(props.Get,DEVICE,"Connected",timeout=5)
                                                               and run(props.Get,DEVICE,"Paired",timeout=5))
                info=dict(stage='subscribe',transport='ml-rx' if control_rx else ('ml-tx' if ml else 'legacy'),
                          notify_uuid=rx,write_uuid=tx,data_write_mode=tx_mode)
                if ml:info.update(registration_write_mode=rx_mode if control_rx else tx_mode)
                trace(**info)
                try:
                    transport.start()
                    trace(stage='subscribed')
                    yield transport
                    return
                finally:
                    transport.close()
            raise ProtocolError('unsupported-protocol')

class Transport:
    def __init__(self,bluez,rx,tx,multilink,tick,control_rx=False,trace=lambda **kw:None,tx_mode='request',rx_mode='request',link_check=lambda:True):
        self.bluez=bluez
        self.rx=rx
        self.tx=bluez.interface(tx,CHAR)
        self.receiver=bluez.interface(rx,CHAR)
        self.multilink=multilink
        self.control_rx=control_rx
        self.tx_mode=tx_mode
        self.rx_mode=rx_mode
        self.link_check=link_check
        self.trace=trace
        self.tick=tick
        self.queue=deque()
        self.overflow=False
        self.handle=None
        self.client=None
        self.signal=None
        self.notifying=False
    def check_link(self):
        self.tick()
        if not self.link_check():raise ProtocolError("link-lost")
    def start(self):
        self.signal=self.bluez.bus.add_signal_receiver(self.changed,signal_name='PropertiesChanged',
            dbus_interface=PROPS,bus_name='org.bluez',path=self.rx,arg0=CHAR)
        self.receiver.StartNotify(timeout=10)
        self.notifying=True
    def changed(self,interface,updated,invalidated):
        if 'Value' in updated:
            data=bytes(updated['Value'])
            if len(self.queue)>=4096 or len(data)>512:
                self.overflow=True
            elif data:
                self.queue.append(data)
    def write_characteristic(self,target,data,mode):
        if mode not in ('request','command'):
            raise ProtocolError('unsupported-protocol')
        self.tick()
        target.WriteValue(self.bluez.dbus.ByteArray(data),self.bluez.dbus.Dictionary({'type':mode},signature='sv'),timeout=10)
        # A command has no ATT acknowledgement. Allow brief pacing and still
        # require the existing application registration/CRC responses.
        if mode=='command':
            time.sleep(.015)
        self.bluez.pump()
    def write(self,data):
        self.write_characteristic(self.tx,data,self.tx_mode)
    def write_control(self,data):
        # Documented Garmin implementation uses writable 281x for registration
        # and 282x for data. Do not send control to a read-only characteristic.
        if not self.control_rx:
            self.write(data)
            return
        self.write_characteristic(self.receiver,data,self.rx_mode)
    def packet(self,deadline):
        while True:
            self.tick()
            self.bluez.pump()
            if self.overflow:
                raise ProtocolError('bad-transfer')
            if time.monotonic()>deadline:
                raise ProtocolError('timeout')
            if self.queue:
                return self.queue.popleft()
            time.sleep(.02)
    def register(self,client):
        if not self.multilink:
            self.trace(stage='legacy-selected')
            return
        self.client=client
        key=struct.pack('<QH',client,1)
        self.trace(stage='ml-register')
        self.write_control(b'\0\0'+key+b'\0')
        deadline=time.monotonic()+12
        while True:
            packet=self.packet(deadline)
            if packet[:12]!=b'\0\1'+key:
                continue
            if len(packet)<14 or packet[12]!=0:
                code=packet[12] if len(packet)>12 else 255
                self.trace(stage='ml-registration-rejected',registration_status=code)
                raise ProtocolError({2:'authentication',3:'busy-watch',4:'registration-rejected'}.get(code,'unsupported-protocol'))
            self.handle=packet[13]
            if not self.handle or any(packet[14:]):
                self.trace(stage='ml-unsupported-flags')
                raise ProtocolError('unsupported-protocol')
            self.trace(stage='ml-registered',registration_status=0)
            return
    def send(self,data):
        if self.multilink and self.handle is None:
            raise ProtocolError('unsupported-protocol')
        prefix=bytes([self.handle]) if self.multilink else b''
        length=20-len(prefix)
        for i in range(0,len(data),length):
            self.write(prefix+data[i:i+length])
    def recv(self,deadline):
        while True:
            packet=self.packet(deadline)
            if not self.multilink:
                return packet
            if packet[0]==self.handle and len(packet)>1:
                return packet[1:]
    def read_pipe(self,transfer_handle,expected,window,on_gfdi,deadline):
        """Read a single reliable Multi-Link pipe; never write a user file.

        Control packets keep the existing GFDI handle alive. In-order MLR
        fragments are acknowledged cumulatively; a duplicate is not appended.
        A device close plus exact bounded length is required before import.
        """
        import zlib
        if not self.multilink or self.handle is None or self.client is None:
            raise ProtocolError('unsupported-protocol')
        if not 0<expected<=16*1024**2:raise ProtocolError('bad-size')
        service=0x2018
        key=struct.pack('<QH',self.client,service)
        self.write_control(b'\0\0'+key+b'\x02')
        handle=None
        registered=False
        configured=False
        rxseq=0
        data=bytearray()
        inflater=zlib.decompressobj(window) if window else None
        wire_count=0
        closed=False
        def header(req,seq):
            return bytes((0x80|(handle<<4)|(req>>2),((req&3)<<6)|seq))
        try:
            while time.monotonic()<deadline:
                pkt=self.packet(deadline)
                if pkt[:12]==b'\0\1'+key:
                    if registered or len(pkt)<14:raise ProtocolError('registration-rejected')
                    if pkt[12]!=0:raise ProtocolError({2:'authentication',3:'busy-watch'}.get(pkt[12],'registration-rejected'))
                    raw_handle=pkt[13]
                    reliable=bool(pkt[14]) if len(pkt)>14 else bool(raw_handle&0x80)
                    if not reliable or not raw_handle&0x80 or raw_handle&0x78:
                        raise ProtocolError('unsupported-protocol')
                    handle=raw_handle&7
                    if self.handle&0x80 and (self.handle>>4)&7==handle:raise ProtocolError('unsupported-protocol')
                    registered=True
                    self.write(header(0,0)+b'\0\0'+struct.pack('<I',transfer_handle))
                    continue
                if registered and pkt[:12] in (b'\0\3'+key,b'\0\2'+key):
                    if len(pkt)<13 or pkt[12] not in (handle,0x80|handle):
                        raise ProtocolError('bad-frame')
                    if pkt[1]==2:self.write_control(b'\0\3'+key+bytes((pkt[12],0)))
                    closed=True
                    break
                if pkt[0]==self.handle and len(pkt)>1 and (not registered or not (pkt[0]&0x80 and (pkt[0]>>4)&7==handle)):
                    on_gfdi(pkt[1:])
                    continue
                if not registered or len(pkt)<2 or not pkt[0]&0x80 or (pkt[0]>>4)&7!=handle:
                    continue
                payload=pkt[2:]
                # Empty frames carry ACKs only; no file bytes or receive
                # sequence advancement. The initial configure reply has data.
                if not payload:continue
                seq=pkt[1]&63
                if seq!=rxseq:
                    self.write(header(rxseq,0))
                    continue
                if not configured:
                    if len(payload)!=3 or payload!=b'\0\0\0':
                        raise ProtocolError('download-rejected')
                    configured=True
                else:
                    wire_count+=len(payload)
                    if wire_count>expected+max(65536,expected//8):raise ProtocolError('bad-size')
                    try:
                        decoded=inflater.decompress(payload,expected-len(data)+1) if inflater else payload
                    except zlib.error as exc:raise ProtocolError('bad-transfer') from exc
                    data.extend(decoded)
                    if len(data)>expected or (inflater and (inflater.unused_data or inflater.unconsumed_tail)):
                        raise ProtocolError('bad-transfer')
                rxseq=(rxseq+1)&63
                self.write(header(rxseq,0))
            if not closed:raise ProtocolError('timeout')
            if not configured or len(data)!=expected or (inflater and not inflater.eof):
                raise ProtocolError('bad-transfer')
            return bytes(data)
        finally:
            if registered and not closed:
                try:self.write_control(b'\0\2'+key+bytes((0x80|handle,)))
                except Exception:pass

    def close(self):
        if self.handle is not None:
            try:
                self.write_control(b'\0\2'+struct.pack('<QHB',self.client,1,self.handle))
            except Exception:
                pass
        if self.notifying:
            try:
                self.receiver.StopNotify(timeout=5)
            except Exception:
                pass
        if self.signal is not None:
            self.signal.remove()
