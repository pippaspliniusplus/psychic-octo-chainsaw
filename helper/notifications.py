# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only Lomiri/Ayatana messaging indicator snapshot and bounded GNCS mirror.

No D-Bus eavesdropping, app activation, notification dismissal, replies, files, raw
payload logging or access to the messaging database. An independent opt-in
allows a short-lived text preview from incoming oFono SMS signals. The user's explicit opt-in
allows the paired watch to display data from the ordinary phone message menu.
"""
import datetime
import hashlib
import hmac
import os
import re
import secrets
import struct
import threading
import time
from collections import Counter
from dataclasses import dataclass

MENUS = (
    ('ayatana','org.ayatana.indicator.messages','/org/ayatana/indicator/messages/phone'),
    ('canonical','com.canonical.indicator.messages','/com/canonical/indicator/messages/phone'),
    ('lomiri','com.lomiri.indicator.messages','/com/lomiri/indicator/messages/phone'),
)
MAX_GROUPS=32
MAX_ROWS=512
MAX_ACTIVE=16
COUNT_REFRESH_DELAY=10
COUNT_REFRESH_DEADLINE=15
# Avoid leaking a phone identifier across helper lifetimes; stable within this
# helper to reconcile items on reconnect. Calls use the other half of the ID space.
TOKEN_KEY=secrets.token_bytes(32)
APP_PREFIX=b'openexpress.notifications.'
APP_NAMES={0:b'Ubuntu Touch',2:b'Missed calls',3:b'Voicemail',5:b'Calendar',6:b'Email',12:b'Messages'}
APP_IDS={key:APP_PREFIX+str(key).encode() for key in APP_NAMES}
COUNTERS=('notification_inventory_checks','notification_inventory_success','notification_inventory_errors',
          'notification_updates_added','notification_updates_modified','notification_updates_removed',
          'notification_update_acks','notification_update_errors','notification_update_ambiguous',
          'notification_attribute_requests','notification_attribute_responses','notification_attribute_errors',
          'notification_data_acks','notification_data_errors','notification_data_timeouts',
          'notification_actions_refused','notification_deferred_calls','notification_subscription_requests',
          'notification_cleanup_updates','notification_token_collisions',
          'notification_foreground_updates','notification_background_updates','notification_calendar_updates',
          'notification_sms_signals','notification_sms_malformed','notification_sms_menu_matches',
          'notification_sms_fallback_added','notification_sms_expired','notification_sms_queue_dropped',
          'notification_sms_listener_errors')
GAUGES=('notification_phone_count','notification_source_items','notification_mirrored_count','notification_omitted_count',
        'notification_calendar_count','notification_sms_menu_count','notification_sms_fallback_count')
STATES=('disabled','waiting-subscription','waiting-source','available','unavailable','permission-denied',
        'timeout','invalid-menu','backend-error','stale','subscription-ended')
SOURCES=('ayatana','canonical','lomiri')

def clean_text(value,limit):
    if not isinstance(value,str):return ''
    # Keep unicode, including accents; remove control/bidi formatting (except line breaks).
    value=''.join(c if c=='\n' or c=='\t' or (ord(c)>=32 and ord(c)!=127 and not 0x202a<=ord(c)<=0x202e and not 0x2066<=ord(c)<=0x2069) else ' ' for c in value[:limit*2])
    return value.encode('utf-8','replace')[:limit].decode('utf-8','ignore')

def category(action):
    app=action.lower().split('.msg.',1)[0]
    if any(w in app for w in ('calendar','indicator-datetime')):return 5
    if 'voicemail' in app:return 3
    if any(w in app for w in ('messaging','sms','telegram','signal','whatsapp','matrix')):return 12
    if any(w in app for w in ('telephony','dialer','phone-app')):return 2
    if any(w in app for w in ('dekko','email','mail-app')):return 6
    return 0

def fit_utf8(value,limit):
    return value.encode('utf-8')[:limit].decode('utf-8','ignore').encode('utf-8')

@dataclass(frozen=True)
class Notice:
    key:str
    category:int
    title:str
    subtitle:str
    body:str
    stamp:str

def parse_menu(rows):
    if len(rows)>MAX_ROWS:raise ValueError('invalid-menu')
    result={};source_items=0
    for row in rows:
        if not isinstance(row,dict):raise ValueError('invalid-menu')
        typ=next((str(row[k]) for k in ('x-ayatana-type','x-canonical-type','x-lomiri-type') if k in row),'')
        if typ.endswith('.messages.sourceitem'):
            source_items+=1;continue # aggregate counters are not individual records
        if not typ.endswith('.messages.messageitem'):continue
        def get(suffix,default=''):
            return next((row[p+suffix] for p in ('x-ayatana-','x-canonical-','x-lomiri-') if p+suffix in row),default)
        action=row.get('action','')
        ident=get('message-id')
        # Apps can reuse an ID; the action contains the source app namespace.
        if not isinstance(action,str) or not isinstance(ident,str) or not action or not ident or len(action)>1024 or len(ident)>512:
            raise ValueError('invalid-menu')
        # Distinguish an identical notification ID in two apps.
        key=action+'\0'+ident
        if key in result:raise ValueError('invalid-menu')
        date=''
        ts=get('time',0)
        if isinstance(ts,int) and 946684800000000<=ts<=4102444800000000:
            try:date=datetime.datetime.fromtimestamp(ts/1e6).strftime('%Y%m%dT%H%M%S')
            except (ValueError,OverflowError,OSError):pass
        result[key]=Notice(key,category(action),clean_text(row.get('label',''),64),
                           clean_text(get('subtitle'),40),clean_text(get('text'),96),date)
    return result,source_items

def stable_token(key):
    return int.from_bytes(hmac.new(TOKEN_KEY,key.encode('utf-8','replace'),hashlib.sha256).digest()[:4],'little')|0x80000000

def update_packet(notice,token,kind,count,foreground):
    # GNCS ADD/MODIFY/REMOVE; category counts reflect already announced items.
    # No actions/attachments, never an incoming-call category.
    # Existing items are background; new arrivals are foreground.
    return struct.pack('<BBBBIB',kind,2 if foreground and kind!=2 else 1,notice.category,count,token,0)

def attributes(payload,notice):
    if not 5<=len(payload)<=128 or payload[0]!=0:raise ValueError('invalid-attributes')
    fields={0:APP_IDS[notice.category],1:notice.title.encode('utf-8'),2:notice.subtitle.encode('utf-8'),
            3:notice.body.encode('utf-8'),4:str(len(notice.body)).encode(),5:notice.stamp.encode(),
            6:b'',7:b'',127:b'\0\0\0\0',128:b'0'}
    out=bytearray(payload[:5]);requested={};pos=5
    while pos<len(payload):
        key=payload[pos];pos+=1
        if key not in fields or key in requested:raise ValueError('invalid-attributes')
        extra=2 if key in (1,2,3) else 3 if key==127 else 0
        if pos+extra>len(payload):raise ValueError('invalid-attributes')
        limit=int.from_bytes(payload[pos:pos+2],'little') if extra else 0
        pos+=extra
        value=fields[key]
        if key in (1,2,3) and limit:value=value[:limit].decode('utf-8','ignore').encode()
        requested[key]=value
    for key in sorted(requested,key=lambda k:k==4):
        value=requested[key];out.extend(struct.pack('<BH',key,len(value))+value)
    if len(out)>300:raise ValueError('invalid-attributes')
    return bytes(out)

def app_attributes(payload):
    if not payload or payload[0]!=1:return None
    for cat,app in APP_IDS.items():
        if payload[1:]==app+b'\0\0':
            label=APP_NAMES[cat]
            return b'\1'+app+b'\0'+struct.pack('<BH',0,len(label))+label
    return None

class IndicatorSource:
    """Snapshot only the existing GNOME menu; open a private session bus in worker."""
    def __init__(self):
        import dbus
        from dbus.mainloop import NULL_MAIN_LOOP
        self.dbus=dbus
        self.bus=dbus.SessionBus(private=True,mainloop=NULL_MAIN_LOOP)
    def read(self):
        for label,name,path in MENUS:
            if not self.bus.name_has_owner(name):continue
            owner=self.bus.get_name_owner(name)
            proxy=self.dbus.Interface(self.bus.get_object(owner,path,introspect=False),'org.gtk.Menus')
            rows=[];requested=set();pending={0};seen=set()
            try:
                while pending:
                    if len(requested|pending)>MAX_GROUPS:raise ValueError('invalid-menu')
                    group=next(iter(pending));pending.remove(group)
                    if group in requested:continue
                    requested.add(group)
                    items=proxy.Start(self.dbus.Array([group],signature='u'),timeout=.6)
                    for g,m,values in items:
                        key=(int(g),int(m))
                        if int(g)!=group or key in seen:raise ValueError('invalid-menu')
                        seen.add(key)
                        for row in values:
                            if len(rows)>=MAX_ROWS:raise ValueError('invalid-menu')
                            rows.append(row)
                            for link in (':section',':submenu'):
                                if link in row:
                                    ref=row[link]
                                    if not isinstance(ref,(tuple,list)) or len(ref)!=2:raise ValueError('invalid-menu')
                                    if int(ref[0]) not in requested:pending.add(int(ref[0]))
                if (0,0) not in seen:raise ValueError('invalid-menu')
            finally:
                if requested:
                    try:proxy.End(self.dbus.Array(sorted(requested),signature='u'),timeout=.6)
                    except Exception:pass
            # A daemon restart during snapshot isn't a valid empty inventory.
            if self.bus.get_name_owner(name)!=owner:raise ValueError('invalid-menu')
            # Stable action/id across same-service reconnects; no identifiers logged.
            notices,sources=parse_menu(rows)
            return label,notices,sources
        raise RuntimeError('unavailable')
    def close(self):self.bus.close()

def issue(exc):
    if isinstance(exc,ValueError):return 'invalid-menu'
    if isinstance(exc,RuntimeError) and exc.args==('unavailable',):return 'unavailable'
    try:name=exc.get_dbus_name()
    except Exception:name=''
    if name in ('org.freedesktop.DBus.Error.AccessDenied','org.freedesktop.DBus.Error.AuthFailed'):return 'permission-denied'
    if name in ('org.freedesktop.DBus.Error.NoReply','org.freedesktop.DBus.Error.Timeout'):return 'timeout'
    if name in ('org.freedesktop.DBus.Error.ServiceUnknown','org.freedesktop.DBus.Error.NameHasNoOwner','org.freedesktop.DBus.Error.UnknownObject','org.freedesktop.DBus.Error.UnknownMethod'):return 'unavailable'
    return 'backend-error'

# Arrival fallback is a live notification, NOT an unread message inventory.
# Never use SMS sending, pending-message queries, or a messaging database.
SMS_GRACE=4
SMS_TTL=120
SMS_LIMIT=8
SMS_PREFIX='live-sms:'

class SmsFallback:
    def __init__(self,bus,enabled,clock=time.monotonic):
        self.bus=bus;self.enabled=enabled;self.clock=clock
        self.lock=threading.Lock();self.matches=[];self.pending={}
        self.menu={};self.quiet={};self.counts=Counter();self.state='disabled'
        if bus is None:
            self.state='unavailable';return
        try:
            for signal in ('IncomingMessage','ImmediateMessage'):
                self.matches.append(bus.add_signal_receiver(self.arrival,signal_name=signal,
                    dbus_interface='org.ofono.MessageManager',bus_name='org.ofono'))
            self.state='listening'
        except Exception:
            self.close();self.state='registration-failed'
            self.counts['notification_sms_listener_errors']+=1

    def arrival(self,message=None,info=None,*extra,**unused):
        if not self.enabled():return
        with self.lock:
            if self.state!='listening':return
            self.counts['notification_sms_signals']+=1
            if not isinstance(message,str) or not isinstance(info,dict) or extra:
                self.counts['notification_sms_malformed']+=1;return
            body=clean_text(message,96)
            sender=clean_text(info.get('Sender',''),64)
            now=self.clock()
            # Bounded per-connection dedup of identical immediate/incoming repeats.
            if any(row.title==(sender or 'SMS received') and row.body==body and now-at<2
                   for row,at,_ in self.pending.values()):return
            if len(self.pending)>=SMS_LIMIT:
                self.pending.pop(next(iter(self.pending)))
                self.counts['notification_sms_queue_dropped']+=1
            key=SMS_PREFIX+secrets.token_hex(12)
            row=Notice(key,12,sender or 'SMS received','SMS arrival (temporary)',body,
                       datetime.datetime.now().strftime('%Y%m%dT%H%M%S'))
            self.pending[key]=(row,now,False)

    def observe_menu(self,menu):
        # If a corresponding individual SMS appears, prefer it (with its actual
        # phone dismissal semantics). Never infer a match from aggregate counts.
        with self.lock:
            if self.state!='listening':return
            active={key:row for key,row in menu.items() if row.category==12}
            for key,row in active.items():
                if self.menu.get(key)==row or not row.body:continue
                matches=[k for k,(sms,at,sent) in self.pending.items()
                         if sms.body==row.body and self.clock()-at<SMS_TTL]
                if len(matches)==1:
                    sms,at,sent=self.pending.pop(matches[0])
                    self.counts['notification_sms_menu_matches']+=1
                    if sent:
                        if len(self.quiet)>=MAX_ACTIVE*2:self.quiet.pop(next(iter(self.quiet)))
                        self.quiet[key]=self.clock()+SMS_TTL
            self.menu=active

    def snapshot(self):
        if not self.enabled():return {}
        with self.lock:
            if self.state!='listening':return {}
            now=self.clock()
            for k,(_,at,_) in list(self.pending.items()):
                if now-at>=SMS_TTL:
                    self.pending.pop(k);self.counts['notification_sms_expired']+=1
            self.quiet={k:v for k,v in self.quiet.items() if v>now}
            return {k:row for k,(row,at,_) in reversed(list(self.pending.items())) if now-at>=SMS_GRACE}

    def mark_sent(self,key):
        with self.lock:
            if key in self.pending:
                row,at,sent=self.pending[key]
                if not sent:
                    self.counts['notification_sms_fallback_added']+=1
                    self.pending[key]=(row,at,True)

    def quiet_key(self,key):
        with self.lock:return self.quiet.get(key,0)>self.clock()

    def status(self):
        with self.lock:
            active=sum(SMS_GRACE<=self.clock()-at<SMS_TTL for _,at,_ in self.pending.values())
            return dict(self.counts,notification_sms_listener_state=self.state,
                        notification_sms_fallback_count=active)

    def close(self):
        with self.lock:
            self.state='disabled';self.pending.clear();self.menu.clear();self.quiet.clear()
        for match in self.matches:
            try:match.remove()
            except Exception:pass
        self.matches=[]

class NotificationMonitor:
    def __init__(self,source_factory=IndicatorSource,clock=time.monotonic,autostart=True,sms_fallback=None):
        self.factory=source_factory;self.clock=clock;self.lock=threading.Lock()
        self.sms=sms_fallback
        self.stopped=threading.Event();self.source=None;self.kind=None
        self.state='waiting-source';self.notices=None;self.sources=0;self.at=None
        self.counts=Counter()
        if autostart:
            self.thread=threading.Thread(target=self.run,name='openexpress-notifications',daemon=True)
            self.thread.start()
    def sample(self):
        if self.stopped.is_set():return
        try:
            if self.source is None:self.source=self.factory()
            name,notices,sources=self.source.read()
        except Exception as exc:
            with self.lock:
                if self.stopped.is_set():return
                self.counts['notification_inventory_checks']+=1
                self.counts['notification_inventory_errors']+=1
                self.state=issue(exc);self.notices=None;self.at=None
            if self.source is not None:
                try:self.source.close()
                except Exception:pass
                self.source=None
            return
        with self.lock:
            if self.stopped.is_set():return
            self.counts['notification_inventory_checks']+=1;self.counts['notification_inventory_success']+=1
            if self.sms is not None:self.sms.observe_menu(notices)
            self.kind=name;self.state='available';self.notices=notices;self.sources=sources;self.at=self.clock()
    def run(self):
        try:
            while not self.stopped.is_set():
                self.sample()
                self.stopped.wait(2 if self.state=='available' else 5)
        finally:
            if self.source is not None:
                try:self.source.close()
                except Exception:pass
    def snapshot(self):
        with self.lock:
            if self.stopped.is_set() or self.at is None or self.clock()-self.at>10:return None
            return dict(self.notices)
    def status(self):
        with self.lock:
            state=self.state
            if state=='available' and (self.at is None or self.clock()-self.at>10):state='stale'
            r=dict(self.counts,notification_source_state=state)
            if self.kind in SOURCES:r['notification_source']=self.kind
            if state=='available' and self.notices is not None:
                r['notification_phone_count']=len(self.notices);r['notification_source_items']=self.sources
                r['notification_omitted_count']=max(0,len(self.notices)-MAX_ACTIVE)
                r['notification_calendar_count']=sum(row.category==5 for row in self.notices.values())
                r['notification_sms_menu_count']=sum(row.category==12 for row in self.notices.values())
            if self.sms is not None:r.update(self.sms.status())
            return r
    def close(self):
        self.stopped.set()
        if self.sms is not None:self.sms.close()
        with self.lock:self.notices=None;self.at=None;self.state='disabled'

class NotificationMirror:
    """Volatile cache with one small update per poll. No phone-side actions."""
    def __init__(self,monitor,enabled):
        self.monitor=monitor;self.enabled=enabled;self.announced={};self.seen=set()
        self.counts=Counter();self.initial=False;self.subscribed=False
        # Hardware-tested in 0.51.3. On by default across helper, session and
        # phone restarts; an explicit environment value of 0 disables it.
        self.count_refresh_enabled=os.environ.get('OPENEXPRESS_COUNTER_REFRESH','1')=='1'
        self.count_refresh={}
    def subscribe(self,yes):
        if yes!=self.subscribed:
            self.initial=False;self.seen.clear()
        self.subscribed=yes
        if not yes:self.announced.clear();self.count_refresh.clear()
        self.counts['notification_subscription_requests']+=1
    def current(self):
        if not self.subscribed or not self.enabled():return None
        menu=self.monitor.snapshot()
        sms=self.monitor.sms
        if sms is None:return menu
        # An absent/stale menu cannot authorize removing old real items;
        # live arrival alerts, however, can still be added/expired independently.
        live=sms.snapshot()
        if menu is None:
            menu={row.key:row for row in self.announced.values() if not row.key.startswith(SMS_PREFIX)}
            return {**menu,**live}
        return {**live,**menu}
    def next_update(self):
        if not self.subscribed:return None
        current=self.current()
        if current is None:return None # failure is not an authoritative empty list
        # Reconcile first sixteen in phone menu order; never make
        # aggregate menu-source counts into synthetic messages.
        target={}
        for key,row in list(current.items())[:MAX_ACTIVE]:
            token=stable_token(key)
            if token in target or (token in self.announced and self.announced[token].key!=key):
                self.counts['notification_token_collisions']+=1;continue
            target[token]=row
        if not self.initial and self.monitor.snapshot() is not None:
            self.seen.update(token for token,row in target.items() if not row.key.startswith(SMS_PREFIX));self.initial=True
        for token,row in list(self.announced.items()):
            if token not in target or target[token].category!=row.category:
                del self.announced[token]
                return self.packet(row,token,2,False)
        for token,row in target.items():
            previous=self.announced.get(token)
            if previous!=row:
                self.announced[token]=row
                # An updated conversation can carry a new SMS without a new ID.
                foreground=token not in self.seen and (self.initial or row.key.startswith(SMS_PREFIX))
                if previous is not None:
                    foreground=bool((not previous.stamp or not row.stamp or row.stamp>=previous.stamp) and (previous.body!=row.body or (row.stamp and row.stamp>previous.stamp)))
                if self.monitor.sms is not None:
                    if self.monitor.sms.quiet_key(row.key):foreground=False
                    if row.key.startswith(SMS_PREFIX):self.monitor.sms.mark_sent(row.key)
                if len(self.seen)>=512:self.seen.intersection_update(set(self.announced))
                self.seen.add(token)
                return self.packet(row,token,0 if previous is None else 1,foreground)
        if self.count_refresh_enabled:
            # One quiet, same-token refresh for each changed nonempty category;
            # genuine changes always take precedence. No repeat REMOVE or fake item.
            now=self.monitor.clock();menu=self.monitor.snapshot()
            for cat,(due,deadline) in list(self.count_refresh.items()):
                if now>deadline:self.count_refresh.pop(cat);continue
                if now<due or menu is None:continue
                self.count_refresh.pop(cat)
                for token,row in self.announced.items():
                    if row.category==cat and not row.key.startswith(SMS_PREFIX) and menu.get(row.key)==row:
                        return self.packet(row,token,1,False)
        return None
    def packet(self,row,token,kind,foreground):
        count=sum(item.category==row.category for item in self.announced.values())
        self.counts['notification_updates_'+('added','modified','removed')[kind]]+=1
        self.counts['notification_foreground_updates' if foreground and kind!=2 else 'notification_background_updates']+=1
        if row.category==5:self.counts['notification_calendar_updates']+=1
        if self.count_refresh_enabled and kind in (0,2) and not row.key.startswith(SMS_PREFIX):
            if count:
                now=self.monitor.clock()
                self.count_refresh[row.category]=(now+COUNT_REFRESH_DELAY,now+COUNT_REFRESH_DEADLINE)
            else:self.count_refresh.pop(row.category,None)
        return update_packet(row,token,kind,count,foreground)
    def lookup(self,token):
        row=self.announced.get(token)
        if row is None or not self.subscribed or not self.enabled():return None
        # A stale real menu must not authorize text disclosure, even while a
        # separate live SMS is available.
        current=self.monitor.sms.snapshot() if row.key.startswith(SMS_PREFIX) and self.monitor.sms is not None else self.monitor.snapshot()
        return row if current is not None and current.get(row.key)==row else None
    def cleanup(self):
        packets=[]
        for token,row in list(self.announced.items()):
            del self.announced[token]
            packets.append(self.packet(row,token,2,False))
        self.counts['notification_cleanup_updates']+=len(packets)
        return packets
    def status(self):
        r=self.monitor.status();r.update(self.counts)
        r['notification_subscribed']=self.subscribed
        r['notification_mirrored_count']=len(self.announced)
        return r
    def close(self):
        self.announced.clear();self.seen.clear();self.count_refresh.clear();self.subscribed=False;self.monitor.close()
