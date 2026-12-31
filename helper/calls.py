# SPDX-License-Identifier: GPL-3.0-or-later
"""Incoming cellular calls only. No caller identity crosses the Bluetooth link.
Independent implementation of the GNCS notification wire format, informed by
Gadgetbridge NotificationsHandler and Notification{Update,Control,Data,Subscription}
at 87c7c32a6a4aa63b61d88aa817d1063eef656ea7; oFono VoiceCall/VoiceCallManager API.
"""
import datetime
import secrets
import struct
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass
from gfdi import RESPONSE, crc16
from notifications import attributes as notice_attributes, app_attributes as notice_app_attributes

UPDATE, CONTROL, DATA, SUBSCRIPTION = 5033, 5034, 5035, 5036
ACCEPT, REJECT = 96, 97
APP_ID = b'openexpress.private'
CALL_TEXT = b'Incoming call'
# Current call notification, not a message-reply or arbitrary app notification.
ACTIONS = bytes((2, REJECT, 4, 1, 32, ACCEPT, 2, 1, 32))
OFONO = 'org.ofono'
VCM = OFONO + '.VoiceCallManager'
VC = OFONO + '.VoiceCall'

# Export only relative, bounded timing aggregates; no wall time, token,
# call identity or per-call trace. Totals and maxima stay distinct.
LATENCY_STAGES=('signal_to_detect','detect_inventory','detect_to_update','update_write',
                'update_to_ack','update_to_attributes','attributes_to_data',
                'data_to_ack','detect_to_attributes_ack','action_queue',
                'action_method','action_to_observed')

def record_latency(book, stage, seconds):
    if stage not in LATENCY_STAGES or not 0<=seconds<=120:return
    ms=int(seconds*1000)
    row=book.setdefault(stage,dict(samples=0,total_ms=0,max_ms=0,last_ms=0))
    row['samples']+=1
    row['total_ms']+=ms
    row['max_ms']=max(row['max_ms'],ms)
    row['last_ms']=ms

def merge_latency(old,new):
    result={k:dict(v) for k,v in old.items()}
    for key,row in new.items():
        prev=result.get(key,dict(samples=0,total_ms=0,max_ms=0,last_ms=0))
        result[key]=dict(samples=prev['samples']+row['samples'],total_ms=prev['total_ms']+row['total_ms'],
                         max_ms=max(prev['max_ms'],row['max_ms']),last_ms=row['last_ms'])
    return result

@dataclass(frozen=True)
class ActionResult:
    attempted:bool
    acknowledged:bool
    error:str=''
    def __bool__(self):return self.acknowledged


class Ofono:
    """Read only call state and use per-call methods, never HangupAll/Dial.
    Private bus and short timeouts keep telephony I/O off the media thread.
    Reconcile a bounded call inventory rather than depend on signals being
    delivered while the companion is suspended by sync or phone sleep.
    """
    def __init__(self, bus=None, interface=None):
        if bus is None:
            import dbus
            from dbus.mainloop import NULL_MAIN_LOOP
            bus = dbus.SystemBus(private=True, mainloop=NULL_MAIN_LOOP)
            interface = dbus.Interface
        self.bus, self.interface = bus, interface
        self.last_inventory=None

    def proxy(self, owner, path, iface):
        return self.interface(self.bus.get_object(owner, path, introspect=False), iface)

    def incoming(self):
        owner = str(self.proxy('org.freedesktop.DBus', '/org/freedesktop/DBus',
                               'org.freedesktop.DBus').GetNameOwner(OFONO, timeout=.6))
        modems = self.proxy(owner, '/', OFONO+'.Manager').GetModems(timeout=.6)
        calls = []
        managers = [str(path) for path, props in modems if VCM in props.get('Interfaces', [])]
        if not managers or len(managers)>8:
            raise RuntimeError('no-voice-manager')
        for path in managers:
            calls.extend(self.proxy(owner, path, VCM).GetCalls(timeout=.6))
        self.last_inventory=(owner,tuple(managers),
                             [(self.identity(owner,path,props),str(props.get('State',''))) for path,props in calls])
        # Deliberately decline to control waiting, conference, multiple or
        # active calls. The user can deal with those on the handset.
        if len(calls)!=1 or calls[0][1].get('State')!='incoming':
            return None
        path, props = calls[0]
        return self.identity(owner, path, props)

    @staticmethod
    def identity(owner, path, props):
        # Private transient comparison only; never transmitted, logged or written.
        return (owner, str(path), str(props.get('LineIdentification','')),
                str(props.get('StartTime','')))

    def execute(self, target, action, authorized):
        if action not in (ACCEPT, REJECT) or not authorized():
            return False
        # Re-read the inventory and the exact per-call object immediately
        # before dispatch. Unique service owner prevents stale daemon routing.
        if self.incoming()!=target:
            return False
        call = self.proxy(target[0], target[1], VC)
        props = call.GetProperties(timeout=.6)
        if props.get('State')!='incoming' or self.identity(target[0],target[1],props)!=target or not authorized():
            return False
        try:
            (call.Answer if action==ACCEPT else call.Hangup)(timeout=3)
            return ActionResult(True,True)
        except Exception as exc:
            # The method was called once. A lost reply can coexist with a
            # successful call-state transition; observe instead of retrying.
            return ActionResult(True,False,backend_error(exc))

    def observe_last(self,target,action):
        # Only use a fresh, successful inventory of the same modem and
        # unique daemon owner. A daemon/modem disappearance is NOT rejection.
        if self.last_inventory is None:return 'unknown'
        owner,managers,calls=self.last_inventory
        if owner!=target[0] or not any(target[1].startswith(m.rstrip('/')+'/') for m in managers):
            return 'unknown'
        for identity,state in calls:
            if identity[1]!=target[1]:continue
            # StartTime may be assigned when an incoming call goes active.
            if identity[:3]!=target[:3]:return 'unknown'
            if action==ACCEPT and state=='active':return 'observed'
            if action==REJECT and state=='disconnected':return 'observed'
            if state=='incoming':return 'ringing'
            return 'unknown'
        return 'observed' if action==REJECT else 'unknown'


    def close(self):
        self.bus.close()


def backend_error(exc):
    # Fixed categories only; exception text may contain caller info or a path.
    try:name=exc.get_dbus_name()
    except Exception:name=''
    if name in ('org.freedesktop.DBus.Error.AccessDenied','org.ofono.Error.AccessDenied',
                'org.ofono.Error.NotAllowed','org.freedesktop.DBus.Error.AuthFailed'):
        return 'permission-denied'
    if name in ('org.freedesktop.DBus.Error.ServiceUnknown','org.freedesktop.DBus.Error.NameHasNoOwner'):
        return 'service-unavailable'
    if name in ('org.freedesktop.DBus.Error.NoReply','org.freedesktop.DBus.Error.Timeout'):
        return 'timeout'
    if isinstance(exc,RuntimeError) and exc.args==('no-voice-manager',):
        return 'no-voice-manager'
    if isinstance(exc,ImportError):
        return 'dbus-unavailable'
    return 'backend-error'


class SmsMonitor:
    """Opt-in arrival-only observation on the existing normal system bus.

    oFono MessageManager emits IncomingMessage/ImmediateMessage. Ignore ALL
    signal arguments (including text, sender, modem and provider timestamps).
    No message queries, notification content, permissions changes or watch SMS.
    """
    def __init__(self,bus=None,clock=time.monotonic):
        self.bus=bus;self.clock=clock;self.matches=[];self.requested=False
        self.lock=threading.Lock();self.sequence=0;self.last=None;self.counts=Counter()
        self.state='disabled';self.created=clock();self.events=deque(maxlen=32)

    def set_enabled(self,enabled):
        enabled=bool(enabled)
        if enabled==self.requested:return
        self.requested=enabled
        if not enabled:
            self.remove();return
        if self.bus is None:
            self.state='unavailable';return
        try:
            for name in ('IncomingMessage','ImmediateMessage'):
                self.matches.append(self.bus.add_signal_receiver(self.arrival,signal_name=name,
                    dbus_interface=OFONO+'.MessageManager',bus_name=OFONO))
            self.state='listening'
        except Exception:
            self.remove();self.state='registration-failed';self.counts['sms_signal_registration_errors']+=1

    def arrival(self,*_unused,**_ignored):
        with self.lock:
            if not self.requested or self.state!='listening':return
            self.sequence+=1
            self.last=(self.sequence,self.clock(),int(time.time()*1000))
            self.events.append(dict(event='sms-received',utc_ms=self.last[2],elapsed_ms=max(0,int((self.last[1]-self.created)*1000))))
            self.counts['sms_signals_received']+=1

    def snapshot(self):
        with self.lock:return self.last

    def remove(self):
        with self.lock:self.state='disabled';self.last=None
        for match in self.matches:
            try:match.remove()
            except Exception:pass
        self.matches=[]

    def close(self):
        self.requested=False;self.remove()

    def report(self):
        with self.lock:return dict(self.counts,sms_signal_state=self.state,sms_signal_listening=self.state=='listening',sms_arrival_events=list(self.events))

class CallMonitor:
    """One bounded worker and signal wake-ups from the existing GLib bus.

    Incoming-call signals only trigger inventory reads; they never authorize
    actions or send packets. Polling remains a fallback if signals are lost.
    """
    def __init__(self, factory=Ofono, autostart=True, signal_bus=None, clock=time.monotonic):
        self.factory=factory
        self.clock=clock
        self.backend=None
        self.lock=threading.Lock()
        self.stopped=threading.Event()
        self.wake=threading.Event()
        self.available=False
        self.issue=None
        self.target=None
        self.token=None
        self.detected_at=None
        self.ring_signal=None
        self.used=False
        self.pending=None
        self.confirmations=[]
        self.counts=Counter()
        self.latency={}
        self.signals=[]
        # Complete inventory is separate from the incoming-call action token.
        # Unknown is never equivalent to idle; no caller or path in reports.
        self.lifecycle_busy=None
        self.lifecycle_events=deque(maxlen=32);self.lifecycle_created=clock()
        self.lifecycle_owner=None
        self.lifecycle_epoch=0
        self.lifecycle_observed=None
        self.lifecycle_idle_since=None
        self.lifecycle_signals=0
        self.lifecycle_reconciled=0
        self.thread=None
        if autostart:
            try:
                from dbus.mainloop.glib import threads_init
                threads_init()
            except Exception:pass
        if signal_bus is not None:self.subscribe_signals(signal_bus)
        if autostart:
            self.thread=threading.Thread(target=self.run, name='openexpress-calls', daemon=True)
            self.thread.start()

    def subscribe_signals(self,bus):
        try:
            self.signals.append(bus.add_signal_receiver(self.call_added,signal_name='CallAdded',
                dbus_interface=VCM,bus_name=OFONO,sender_keyword='sender'))
            self.signals.append(bus.add_signal_receiver(self.call_removed,signal_name='CallRemoved',
                dbus_interface=VCM,bus_name=OFONO,sender_keyword='sender'))
            self.signals.append(bus.add_signal_receiver(self.state_changed,signal_name='PropertyChanged',
                dbus_interface=VC,bus_name=OFONO,path_keyword='path',sender_keyword='sender'))
            self.signals.append(bus.add_signal_receiver(self.owner_changed,signal_name='NameOwnerChanged',
                dbus_interface='org.freedesktop.DBus',bus_name='org.freedesktop.DBus',arg0=OFONO))
        except Exception:
            self.remove_signals()
            self.counts['call_signal_setup_errors']+=1

    def remove_signals(self):
        for match in self.signals:
            try:match.remove()
            except Exception:pass
        self.signals=[]

    def signal(self,key=None,incoming=False):
        if self.stopped.is_set():return
        with self.lock:
            self.counts['call_state_signals']+=1
            self.lifecycle_signals+=1
            if incoming and key and key[0] and key[1]:
                if (self.target is None or self.target[:2]!=key) and (self.ring_signal is None or self.ring_signal[0]!=key):
                    self.ring_signal=(key,self.clock())
                self.counts['call_incoming_signals']+=1
            elif key and self.ring_signal and self.ring_signal[0]==key:
                self.ring_signal=None
        self.wake.set()

    def call_added(self,path,props,sender=None):
        self.signal((str(sender or ''),str(path)),props.get('State')=='incoming')

    def call_removed(self,path,sender=None):
        self.signal((str(sender or ''),str(path)))

    def state_changed(self,name,value,path=None,sender=None):
        if str(name)=='State':self.signal((str(sender or ''),str(path or '')),str(value)=='incoming')

    def owner_changed(self,name,old,new):
        if str(name)==OFONO:
            with self.lock:self.ring_signal=None
            self.signal()

    def snapshot(self):
        with self.lock:
            return self.token if self.available and not self.used else None

    def detected(self,token):
        with self.lock:return self.detected_at if token==self.token else None

    def lifecycle(self):
        with self.lock:
            return dict(busy=self.lifecycle_busy,epoch=self.lifecycle_epoch,
                        observed=self.lifecycle_observed,idle_since=self.lifecycle_idle_since,
                        pending=self.lifecycle_signals!=self.lifecycle_reconciled)

    def lifecycle_event(self,name,now):
        self.lifecycle_events.append(dict(event=name,utc_ms=int(time.time()*1000),
                                          elapsed_ms=max(0,int((now-self.lifecycle_created)*1000))))

    def update_lifecycle(self,inventory,now,serial):
        # Called under the monitor lock only. Fake/old backends without a
        # complete inventory stay unknown, never authorize automatic Play.
        if not isinstance(inventory,tuple) or len(inventory)!=3:
            if self.lifecycle_busy is not None:
                self.lifecycle_epoch+=1;self.lifecycle_event('call-inventory-unknown',now)
            self.lifecycle_busy=self.lifecycle_observed=self.lifecycle_idle_since=None
            self.lifecycle_owner=None
            return
        owner,managers,calls=inventory
        identity=(owner,tuple(sorted(managers)))
        if identity!=self.lifecycle_owner:
            if self.lifecycle_owner is not None:self.lifecycle_event('call-inventory-changed',now)
            self.lifecycle_epoch+=1
            self.lifecycle_owner=identity
            self.lifecycle_busy=None
            self.lifecycle_idle_since=None
        busy=any(state!='disconnected' for _,state in calls)
        if busy!=self.lifecycle_busy:
            self.lifecycle_event('call-busy' if busy else 'call-idle',now)
            if self.lifecycle_busy is False and busy:self.counts['call_lifecycle_started']+=1
            if self.lifecycle_busy is True and not busy:self.counts['call_lifecycle_ended']+=1
            self.lifecycle_idle_since=None if busy else now
        self.lifecycle_busy=busy
        self.lifecycle_observed=now
        self.lifecycle_reconciled=serial

    def status(self):
        with self.lock:
            result=dict(call_backend_available=self.available,call_signal_listening=bool(self.signals),
                        **dict(self.counts))
            if self.lifecycle_busy is not None:result['call_lifecycle_busy']=self.lifecycle_busy
            if self.lifecycle_events:result['call_lifecycle_events']=list(self.lifecycle_events)
            if self.issue:result['call_backend_issue']=self.issue
            if self.latency:result['call_latency']={k:dict(v) for k,v in self.latency.items()}
            return result

    def request(self, token, action, authorized):
        with self.lock:
            if (self.stopped.is_set() or not self.available or self.used or
                    token is None or token!=self.token or action not in (ACCEPT,REJECT) or not authorized()):
                return False
            self.used=True
            self.pending=(self.target, action, authorized, self.clock())
        self.wake.set()
        return True

    def observe(self,valid):
        # Observe only the next successful inventory, not the preflight
        # snapshot that preceded method invocation.
        now=self.clock()
        remaining=[]
        for target,action,started,ack in self.confirmations:
            outcome='unknown'
            if valid and self.backend is not None and hasattr(self.backend,'observe_last'):
                outcome=self.backend.observe_last(target,action)
            if outcome=='observed':
                label='accept' if action==ACCEPT else 'reject'
                self.counts['call_'+label+'_observed']+=1
                if not ack:self.counts['call_'+label+'_observed_after_error']+=1
                record_latency(self.latency,'action_to_observed',now-started)
            elif now-started>=8:
                if outcome=='ringing' and not ack:self.counts['call_action_failed']+=1
                else:self.counts['call_action_unverified']+=1
            else:remaining.append((target,action,started,ack))
        self.confirmations=remaining

    def tick(self):
        if self.stopped.is_set():return
        inventory_started=self.clock()
        with self.lock:serial=self.lifecycle_signals
        try:
            if self.backend is None:self.backend=self.factory()
            current=self.backend.incoming()
        except Exception as exc:
            with self.lock:
                self.available=False
                self.update_lifecycle(None,self.clock(),serial)
                self.issue=backend_error(exc)
                if self.issue=='permission-denied':self.counts['call_permission_errors']+=1
                self.target=self.token=self.detected_at=None
                self.used=False
                if self.pending:self.counts['call_action_failed']+=1
                self.pending=None
                self.counts['call_backend_errors']+=1
                self.observe(False)
            if self.backend is not None:
                try:self.backend.close()
                except Exception:pass
                self.backend=None
            return
        now=self.clock()
        with self.lock:
            if self.stopped.is_set():return
            self.available=True
            self.issue=None
            self.update_lifecycle(getattr(self.backend,'last_inventory',None),now,serial)
            self.observe(True)
            if current!=self.target:
                self.target=current
                self.token=secrets.randbelow(0x7fffffff)+1 if current is not None else None
                self.detected_at=now if current is not None else None
                self.used=False
                if current is not None:
                    self.counts['call_rings_seen']+=1
                    record_latency(self.latency,'detect_inventory',now-inventory_started)
                    if self.ring_signal and self.ring_signal[0]==current[:2] and 0<=now-self.ring_signal[1]<=5:
                        self.counts['call_signal_detected']+=1
                        record_latency(self.latency,'signal_to_detect',now-self.ring_signal[1])
                    else:self.counts['call_poll_detected']+=1
                    self.ring_signal=None
            job=self.pending
            self.pending=None
        if job:
            target, action, authorized, queued=job
            def allowed():
                return not self.stopped.is_set() and self.clock()-queued<3 and authorized()
            started=self.clock()
            # Never retry a method, even if its reply was lost.
            try:
                result=self.backend.execute(target,action,allowed) if current==target and allowed() else False
            except Exception as exc:
                result=ActionResult(False,False,backend_error(exc))
            if not isinstance(result,ActionResult):result=ActionResult(bool(result),bool(result))
            with self.lock:
                record_latency(self.latency,'action_queue',started-queued)
                if result.attempted:
                    self.counts['call_action_attempted']+=1
                    record_latency(self.latency,'action_method',self.clock()-started)
                    if result.acknowledged:
                        self.counts['call_action_dispatched']+=1
                        self.counts['call_accept_dispatched' if action==ACCEPT else 'call_reject_dispatched']+=1
                    else:
                        self.counts['call_method_errors']+=1
                        if result.error=='timeout':self.counts['call_method_timeouts']+=1
                    if self.stopped.is_set():
                        self.counts['call_action_unverified']+=1
                    else:
                        if len(self.confirmations)>=4:
                            self.confirmations.pop(0)
                            self.counts['call_action_unverified']+=1
                        self.confirmations.append((target,action,started,result.acknowledged))
                        self.wake.set() # Reconcile the outcome without waiting for the poll.
                else:
                    self.counts['call_action_not_attempted']+=1
                    self.counts['call_action_failed']+=1
                if result.error=='permission-denied':self.counts['call_permission_errors']+=1

    def run(self):
        try:
            while not self.stopped.is_set():
                self.wake.clear()
                self.tick()
                self.wake.wait(.65 if self.available else 3)
        finally:
            if self.backend is not None:
                try:self.backend.close()
                except Exception:pass

    def close(self):
        self.stopped.set()
        self.wake.set()
        self.remove_signals()
        with self.lock:
            self.available=False
            self.update_lifecycle(None,self.clock(),self.lifecycle_signals)
            self.counts['call_action_unverified']+=len(self.confirmations)
            self.confirmations=[]
            if self.pending:self.counts['call_action_not_attempted']+=1
            self.target=self.token=self.detected_at=self.pending=self.ring_signal=None
        # No blocking wait on a telephony service during Bluetooth teardown.


def update_packet(token, remove=False):
    # ADD/REMOVE, foreground+decline, incoming-call category, count, id,
    # modern action flag. Only the two supported incoming-call actions.
    return struct.pack('<BBBBIB',2 if remove else 0,0x12,1,0 if remove else 1,token,0 if remove else 2)


def call_attributes(payload):
    """Build bounded, ASCII-only attribute replies. Unknown fields fail closed."""
    fields={0:APP_ID,1:CALL_TEXT,2:b'',3:CALL_TEXT,4:str(len(CALL_TEXT)).encode(),
            5:datetime.datetime.now().strftime('%Y%m%dT%H%M%S').encode(),
            7:b'Decline',127:ACTIONS,128:b'0'}
    if len(payload)<5 or len(payload)>128:
        raise ValueError('bad-attributes')
    result=bytearray(payload[:5])
    pos=5
    requested={}
    while pos<len(payload):
        key=payload[pos];pos+=1
        if key not in fields:raise ValueError('unknown-attribute')
        size=0
        extra=2 if key in (1,2,3) else 3 if key==127 else 0
        if pos+extra>len(payload):raise ValueError('short-attributes')
        if extra:size=int.from_bytes(payload[pos:pos+2],'little')
        pos+=extra
        value=fields[key]
        if size and key!=127:value=value[:size]
        requested[key]=value
    # Garmin expects message size last if requested.
    for key in sorted(requested,key=lambda k:k==4):
        value=requested[key]
        result.extend(struct.pack('<BH',key,len(value))+value)
    return bytes(result)


class CallNotifications:
    """One bounded notification exchange on the existing GFDI session."""
    def __init__(self, session, monitor, enabled, clock=time.monotonic, notifications=None):
        self.session=session
        self.monitor=monitor
        self.enabled=enabled
        self.clock=clock
        self.subscribed=False
        self.peer=False
        self.announced=None
        self.upload=False
        self.upload_at=0
        self.upload_ring=None
        self.data_unreliable=False
        self.latency={}
        self.update_pending=deque()
        self.update_ambiguous=False
        self.update_unreliable=False
        self.ring_detected_at=None
        self.ring_update_at=None
        self.ring_attributes=False
        self.ring_data_ack=False
        self.counts=Counter()
        self.generation=0
        self.notifications=notifications
        self.upload_notice=False
        self.notice_failed=False
        self.deferred_call=None

    def record(self,stage,started):
        if started is not None:record_latency(self.latency,stage,self.clock()-started)

    @staticmethod
    def is_call_message(kind,payload):
        return kind in (CONTROL,SUBSCRIPTION) or (kind==RESPONSE and len(payload)>=3
                 and int.from_bytes(payload[:2],'little') in (UPDATE,DATA))

    def send_update(self,token,remove):
        started=self.clock()
        if self.update_pending:self.update_ambiguous=True
        if len(self.update_pending)>=8:
            self.update_pending.clear()
            self.update_unreliable=True
        if not self.update_unreliable:self.update_pending.append((remove,started,False))
        self.session.send(UPDATE,update_packet(token,remove))
        if not remove:self.record('update_write',started)

    def send_notice(self,body):
        # Shared UPDATE ACKs contain no IDs. Do not send another ordinary
        # update until previous ACKs settle; incoming call updates never wait.
        if self.update_pending:self.update_ambiguous=True
        if not self.update_unreliable:self.update_pending.append((body[0]==2,self.clock(),True))
        self.session.send(UPDATE,body)

    def refresh_notices(self):
        n=self.notifications
        if n is None or self.notice_failed or not self.subscribed or not n.enabled():return
        if self.announced is not None or self.upload or self.update_pending or self.update_unreliable:
            return
        if self.enabled() and self.monitor.lifecycle().get('busy') is True:
            return
        body=n.next_update()
        if body is not None and n.enabled():self.send_notice(body)

    def cleanup_notices(self):
        # Best effort during deliberate teardown only. Never invoke a phone action.
        if self.notifications is not None and self.notifications.subscribed:
            for body in self.notifications.cleanup():
                try:self.session.send(UPDATE,body)
                except Exception:break

    def refresh(self):
        now=self.clock()
        if self.upload and now-self.upload_at>=3:
            self.upload=False
            self.upload_ring=None
            self.data_unreliable=True
            if self.upload_notice and self.notifications is not None:
                self.notifications.counts['notification_data_timeouts']+=1
                self.notice_failed=True
                self.upload_notice=False
            else:self.counts['call_data_ack_error']+=1
        if self.update_pending and now-self.update_pending[0][1]>=12:
            if self.notifications is not None:
                self.notice_failed=True
            if self.notifications is not None and any(x[2] for x in self.update_pending):
                self.notifications.counts['notification_update_ambiguous']+=1
                self.notice_failed=True
            self.update_pending.clear()
            # No ID in UPDATE ACK; a very late ACK cannot be correlated.
            self.update_unreliable=True
            self.counts['call_update_ack_ambiguous']+=1
        current=self.monitor.snapshot() if self.subscribed else None
        if current is not None and not self.enabled():current=None
        if self.deferred_call is not None and not self.upload:
            payload,compact=self.deferred_call
            self.deferred_call=None
            self.handle(CONTROL,payload,compact)
        if self.announced==current:return
        if self.announced is not None:
            self.send_update(self.announced,True)
            self.counts['call_notifications_removed']+=1
            self.announced=None
            self.ring_detected_at=self.ring_update_at=None
        if current is not None:
            self.ring_detected_at=self.monitor.detected(current)
            self.ring_update_at=self.clock()
            self.ring_attributes=self.ring_data_ack=False
            self.record('detect_to_update',self.ring_detected_at)
            self.send_update(current,False)
            self.announced=current
            self.counts['call_notifications_sent']+=1

    def ack_control(self, compact, ok):
        self.session.ack(CONTROL,compact,b'\0\0' if ok else b'\x01\xa0',status=0 if ok else 1)

    def handle(self, kind, payload, compact):
        if kind==RESPONSE:
            if len(payload)>=3 and int.from_bytes(payload[:2],'little')==DATA and self.upload:
                self.upload=False
                ok=payload[2:4]==b'\0\0'
                if self.upload_notice and self.notifications is not None:
                    self.upload_notice=False
                    self.notifications.counts['notification_data_acks' if ok else 'notification_data_errors']+=1
                    if ok:self.session.ack(DATA,compact,b'\0')
                    else:self.notice_failed=True
                    return True
                self.counts['call_data_ack_ok' if ok else 'call_data_ack_error']+=1
                if ok:
                    if not self.data_unreliable:
                        self.record('data_to_ack',self.upload_at)
                        if self.upload_ring==self.announced and self.upload_ring is not None and not self.ring_data_ack:
                            self.record('detect_to_attributes_ack',self.ring_detected_at)
                            self.ring_data_ack=True
                    else:self.counts['call_data_ack_ambiguous']+=1
                    self.session.ack(DATA,compact,b'\0')
                self.upload_ring=None
                return True
            if len(payload)>=3 and int.from_bytes(payload[:2],'little')==DATA:
                self.counts['call_data_ack_ambiguous']+=1
                return True
            if len(payload)>=3 and int.from_bytes(payload[:2],'little')==UPDATE:
                notice_ack=bool(self.update_pending and self.update_pending[0][2] and self.notifications is not None)
                if notice_ack:
                    self.notifications.counts['notification_update_ambiguous' if self.update_ambiguous else ('notification_update_acks' if payload[2]==0 else 'notification_update_errors')]+=1
                    if payload[2]!=0 or self.update_ambiguous:self.notice_failed=True
                else:self.counts['call_update_ack_ok' if payload[2]==0 else 'call_update_ack_error']+=1
                if self.update_pending:
                    remove,started,ordinary=self.update_pending.popleft()
                    if not ordinary:
                        if not self.update_ambiguous and not remove and payload[2]==0:
                            self.record('update_to_ack',started)
                        elif self.update_ambiguous:self.counts['call_update_ack_ambiguous']+=1
                    if not self.update_pending:self.update_ambiguous=False
                else:self.counts['call_update_ack_ambiguous']+=1
                return True
            return False
        if kind==SUBSCRIPTION:
            if len(payload) not in (1,2) or payload[0] not in (0,1):
                self.session.ack(kind,compact,status=5);return True
            permitted=self.enabled() or (self.notifications is not None and self.notifications.enabled())
            self.subscribed=bool(payload[0] and permitted)
            self.peer=True
            if self.notifications is not None:self.notifications.subscribe(self.subscribed and self.notifications.enabled())
            self.generation+=1
            self.counts['call_subscription_requests']+=1
            self.session.ack(kind,compact,bytes((0 if permitted else 1,payload[0],0)))
            if not self.subscribed:
                if self.upload:self.data_unreliable=True
                self.upload=False
                self.upload_ring=None
                self.upload_notice=False
                self.deferred_call=None
            return True
        if kind!=CONTROL:return False
        if self.notifications is not None and self.subscribed and payload:
            n=self.notifications
            app=notice_app_attributes(payload) if payload[0]==1 else None
            is_notice=payload[0]!=1 and len(payload)>=5 and int.from_bytes(payload[1:5],'little')>=0x80000000
            if app is not None or is_notice:
                # A watch action on an ordinary message is always refused.
                if payload[0] not in (0,1):
                    n.counts['notification_actions_refused']+=1
                    self.ack_control(compact,False);return True
                n.counts['notification_attribute_requests']+=1
                if not n.enabled() or not n.subscribed or self.notice_failed or self.upload or (self.enabled() and (self.announced is not None or self.monitor.lifecycle().get('busy') is True)):
                    n.counts['notification_attribute_errors']+=1
                    self.ack_control(compact,False);return True
                try:
                    row=n.lookup(int.from_bytes(payload[1:5],'little')) if is_notice else None
                    if app is None and row is None:raise ValueError('stale-notice')
                    body=app if app is not None else notice_attributes(payload,row)
                except ValueError:
                    n.counts['notification_attribute_errors']+=1
                    self.ack_control(compact,False);return True
                if not n.enabled():
                    self.ack_control(compact,False);return True
                self.ack_control(compact,True)
                self.session.send(DATA,struct.pack('<HHH',len(body),crc16(body),0)+body)
                self.upload=True;self.upload_notice=True;self.upload_at=self.clock();self.upload_ring=None
                n.counts['notification_attribute_responses']+=1
                return True
        if not self.enabled() or not self.subscribed or not payload:
            self.ack_control(compact,False);return True
        command=payload[0]
        request_at=self.clock()
        upload_ring=None
        if command==1:
            # GET_APP_ATTRIBUTES for our own generic app identifier only.
            if payload[1:]==APP_ID+b'\0\0':
                body=b'\1'+APP_ID+b'\0'+struct.pack('<BH',0,len(b'Phone'))+b'Phone'
            else:
                self.ack_control(compact,False);return True
        else:
            if len(payload)<5:
                self.ack_control(compact,False);return True
            token=int.from_bytes(payload[1:5],'little')
            if token!=self.announced or token!=self.monitor.snapshot():
                self.counts['call_stale_commands']+=1
                self.ack_control(compact,False);return True
            if command==128:
                self.counts['call_actions_received']+=1
                # Recent firmware omits the optional null; do not accept
                # reply text, legacy actions or unrelated notification controls.
                valid=len(payload) in (6,7) and (len(payload)==6 or payload[6]==0) and payload[5] in (ACCEPT,REJECT)
                generation=self.generation
                def authorized():
                    return self.subscribed and self.generation==generation and self.enabled()
                try:ok=valid and self.monitor.request(token,payload[5],authorized)
                except Exception:ok=False
                self.counts['call_actions_queued' if ok else 'call_actions_refused']+=1
                self.ack_control(compact,ok)
                return True
            if command!=0:
                self.counts['call_actions_refused']+=1
                self.ack_control(compact,False);return True
            if not self.ring_attributes:
                self.record('update_to_attributes',self.ring_update_at)
                self.ring_attributes=True
            upload_ring=token
            try:body=call_attributes(payload)
            except ValueError:
                self.counts['call_attribute_errors']+=1
                self.ack_control(compact,False);return True
        if self.upload_notice and self.upload and self.deferred_call is None:
            # One pending call attribute request can wait for the bounded
            # ordinary DATA ACK. Incoming UPDATE and accept/reject stay immediate.
            self.deferred_call=(payload,compact)
            if self.notifications is not None:self.notifications.counts['notification_deferred_calls']+=1
            return True
        if len(body)>300 or self.upload:
            self.counts['call_attribute_errors']+=1
            self.ack_control(compact,False);return True
        self.ack_control(compact,True)
        self.session.send(DATA,struct.pack('<HHH',len(body),crc16(body),0)+body)
        self.upload=True
        self.upload_at=self.clock()
        self.upload_ring=upload_ring
        if upload_ring is not None:self.record('attributes_to_data',request_at)
        self.counts['call_attribute_responses']+=1
        return True

    def close(self):
        self.subscribed=False
        self.generation+=1
        self.monitor.close()
        if self.notifications is not None:self.notifications.close()
        self.deferred_call=None
        self.announced=None

    def status(self):
        result=self.monitor.status()
        monitor_latency=result.pop('call_latency',{})
        result.update(self.counts)
        combined=merge_latency(monitor_latency,self.latency)
        if combined:result['call_latency']=combined
        if self.notifications is not None:result.update(self.notifications.status(),notification_transport_failed=self.notice_failed)
        result.update(call_peer=self.peer,call_subscribed=self.subscribed and self.enabled(),
                      call_ringing=self.announced is not None)
        return result
