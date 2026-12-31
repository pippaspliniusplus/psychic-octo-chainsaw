# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in Garmin companion: independently implemented legacy GFDI media bridge.
Wire reference: Gadgetbridge pinned community MusicControl{,Capabilities,EntityUpdate}
and GarminCapability descriptions. No cloud or write-file services. Incoming calls use a separate opt-in bridge.
"""
import math
import time
from collections import Counter,deque
from gfdi import Session, ProtocolError, RESPONSE
from calls import CallNotifications,SmsMonitor
from notifications import NotificationMirror
from weather import WeatherTransfer
from findphone import FindPhone, CAPABILITY as FINDPHONE_CAPABILITY

MUSIC_COMMAND=5041
MUSIC_CAPABILITIES=5042
MUSIC_UPDATE=5049
COMMAND_LABELS={0:'play_pause',1:'next',2:'previous',3:'volume_up',4:'volume_down',5:'play',6:'pause'}
COMMANDS={0:'PlayPause',1:'Next',2:'Previous',3:'volume-up',4:'volume-down',5:'Play',6:'Pause'}
# Capability ordinals 7 (advanced music) and 52 (basic music).
MUSIC_CONFIGURATION=b'\x07\xa9\0\0\0\0\0\x10'
PLAYER_IFACE='org.mpris.MediaPlayer2.Player'
PROPS='org.freedesktop.DBus.Properties'
ROOT_IFACE='org.mpris.MediaPlayer2'
PATH='/org/mpris/MediaPlayer2'

def cooperative_dbus(method,*args,timeout,checkpoint):
    """Await one D-Bus method with GNCS checkpoints; never replay a command."""
    result=[]
    def reply(*values):
        result.append((True,values[0] if len(values)==1 else values if values else None))
    def error(exc):result.append((False,exc))
    method(*args,timeout=timeout,reply_handler=reply,error_handler=error)
    deadline=time.monotonic()+timeout+.25
    while not result:
        checkpoint()
        if result:break
        if time.monotonic()>=deadline:raise TimeoutError('dbus-reply-timeout')
        time.sleep(.015)
    ok,value=result[0]
    if not ok:raise value
    return value

def safe_number(value,default=0):
    try:v=float(value)
    except (TypeError,ValueError,OverflowError):return default
    return v if math.isfinite(v) else default

def media_time(value,positive=False,raw_position=False):
    # MPRIS time values are microseconds. Never guess units or use a
    # nonnumeric D-Bus value as a position or a measured duration.
    if isinstance(value,bool) or not isinstance(value,(int,float)):return None
    n=safe_number(value,-1)
    if n<0 or (positive and n==0) or n>365*86400*(1000000000 if raw_position else 1000000):return None
    return n

def playback_rate(info):
    if str(info.get('PlaybackStatus'))!='Playing':return 0.0
    value=safe_number(info.get('Rate'),-1)
    return value if 0<value<=16 else 1.0

class PositionUnits:
    """Identify a nonstandard nanosecond Position by measured playback slope.

    MPRIS duration remains microseconds. A large absolute value is NOT enough
    to select the conversion: require two same-track, advancing observations
    with a plausible nanosecond slope, consistent with the reported duration.
    No track identity, actual time, or slope values are persisted/exported.
    """
    def __init__(self):
        self.player=None
        self.scale=1
        self.anchor=None
        self.candidate=None
        self.votes=0

    def reset_observation(self):
        self.anchor=None
        self.candidate=None
        self.votes=0

    def reset(self):
        self.player=None
        self.scale=1
        self.reset_observation()

    def convert(self,name,key,raw,duration,rate,now,counts):
        if self.player!=name:
            self.reset()
            self.player=name
        if raw is None:
            self.reset_observation()
            return None
        # A normal microsecond reading is used unless a nonstandard source
        # has been demonstrated. A large out-of-range reading is not clamped
        # to the end of the song while we wait for confirmation.
        anchor=self.anchor
        identifiable=bool(key[0] or any(key[1]))
        if rate<=0 or not identifiable or duration is None:
            self.reset_observation()
        elif anchor is None or anchor[0]!=key or anchor[3]!=duration or abs(anchor[4]-rate)>.1:
            self.reset_observation()
            self.anchor=(key,now,raw,duration,rate)
        else:
            elapsed=now-anchor[1]
            if elapsed>.4:
                delta=raw-anchor[2]
                match=None
                if elapsed<=8 and delta>0:
                    slope=delta/(elapsed*rate)
                    # Explicitly require out-of-range standard interpretation,
                    # and in-range nanosecond interpretation. Reject isolated
                    # seeks, discontinuities and zero/negative differences.
                    if .35e9<=slope<=2.8e9 and raw>2*duration and raw/1000<=duration+2000000:
                        match=1000
                    elif .35e6<=slope<=2.8e6 and raw<=duration+2000000:
                        match=1
                if match is None:
                    self.candidate=None
                    self.votes=0
                elif self.candidate==match:self.votes+=1
                else:self.candidate=match;self.votes=1
                if match is not None and self.votes>=2 and self.scale!=match:
                    self.scale=match
                    counts['position_nanosecond_confirmations' if match==1000 else 'position_microsecond_confirmations']+=1
                self.anchor=(key,now,raw,duration,rate)
        corrected=media_time(raw/self.scale)
        if corrected is None or (duration is not None and corrected>duration+2000000):
            counts['position_out_of_range']+=1
            return None
        if self.scale==1000:counts['position_nanosecond_samples']+=1
        return corrected

def text_field(value):
    # Bound encoded lengths, strip control characters and never split UTF-8.
    s=''.join(c for c in str(value or '')[:252] if c.isprintable())
    return s.encode('utf-8')[:252].decode('utf-8','ignore').encode('utf-8')

# Only text entities can be padded; duration, state, volume and position
# are numeric protocol values and must retain their exact representation.
MEDIA_TEXT_FIELDS=frozenset({(0,0),(2,0),(2,1),(2,2)})

def entity_update(fields,previous_text=None,counts=None):
    result=bytearray()
    for (entity,attribute),value in fields.items():
        raw=text_field(value)
        key=(entity,attribute)
        if previous_text is not None and key in MEDIA_TEXT_FIELDS:
            # Some watch previews appear to overwrite the previous string's
            # prefix without clearing its suffix. Overwrite that suffix with
            # spaces using the actual sanitized UTF-8 length sent previously.
            # Also cover character-based buffers where possible. Keep the
            # one-byte length prefix valid; never split a multibyte character.
            old=text_field(previous_text.get(key,''))
            padding=min(252-len(raw),max(0,len(old)-len(raw),len(old.decode('utf-8'))-len(raw.decode('utf-8'))))
            if padding:
                raw+=b' '*padding
                if counts is not None:counts['metadata_text_padded_fields']+=1
        result.extend(bytes((len(raw)+3,entity,attribute,0))+raw)
    return bytes(result)

class Mpris:
    """Only existing, named MPRIS players on the normal user's session bus.
    No process launch, arbitrary bus destinations or global volume adjustment.
    """
    def __init__(self,bus=None,interface=None,clock=time.monotonic):
        if bus is None:
            import dbus
            bus=dbus.SessionBus()
            interface=dbus.Interface
            self.double=dbus.Double
        else:self.double=float
        self.bus=bus
        self.interface=interface
        self.previous=None
        self.clock=clock
        self.priority_hook=None
        self.cache=None
        self.refreshed=-100
        self.dirty=True
        self.signals=[]
        self.counts=Counter()
        self.pending_change=None
        self.identities={}
        self.resume_owners={};self.resume_candidates={};self.resume_choice=None
        self.playback_events=deque(maxlen=64);self.playback_state=None;self.created=clock()
        self.timing=dict(duration_available=False,position_available=False,position_advancing=False)
        self.previous_timing=None
        self.position_units=PositionUnits()
        # BlueZ already services the default GLib context. Signal callbacks
        # only invalidate the cache; never trust signal contents as commands.
        if hasattr(bus,'add_signal_receiver'):
            try:
                self.signals.append(bus.add_signal_receiver(self.properties_changed,
                    signal_name='PropertiesChanged',dbus_interface=PROPS,path=PATH))
                self.signals.append(bus.add_signal_receiver(self.owner_changed,
                    signal_name='NameOwnerChanged',dbus_interface='org.freedesktop.DBus',
                    bus_name='org.freedesktop.DBus'))
                self.signals.append(bus.add_signal_receiver(self.seeked,
                    signal_name='Seeked',dbus_interface=PLAYER_IFACE,path=PATH))
            except Exception:
                for signal in self.signals:
                    try:signal.remove()
                    except Exception:pass
                self.signals=[]

    def properties_changed(self,interface,changed,invalidated):
        if str(interface)==PLAYER_IFACE:
            self.dirty=True
            self.counts['media_signals']+=1

    def seeked(self,position):
        # A Seeked notification invalidates the cache; only read the selected
        # player's actual Position over D-Bus, never trust an arbitrary signal.
        self.dirty=True
        self.counts['media_seek_signals']+=1
        self.position_units.reset_observation()

    def owner_changed(self,name,old,new):
        if str(name).startswith('org.mpris.MediaPlayer2.'):
            self.dirty=True
            self.identities.pop(str(name),None)
            self.resume_owners.pop(str(name),None)
            if self.position_units.player==str(name):self.position_units.reset()
            if self.pending_change and self.pending_change[1]==str(name):self.finish_change('unverified')
            self.counts['media_owner_changes']+=1

    def close(self):
        if self.pending_change:
            self.finish_change('unverified')
        for signal in self.signals:
            try:signal.remove()
            except Exception:pass
        self.signals=[]
        self.cache=None;self.resume_candidates={};self.resume_choice=None
        self.identities.clear()
        self.resume_owners.clear()
        self.previous_timing=None
        self.position_units.reset()

    @staticmethod
    def track_evidence(info):
        metadata=info.get('Metadata',{})
        if not isinstance(metadata,dict):metadata={}
        tid=str(metadata.get('mpris:trackid',''))
        if tid.endswith('/NoTrack'):tid=''
        # Only transient equality comparisons, never persistent titles/IDs.
        descr=tuple(str(metadata.get(k,'')) for k in ('xesam:title','xesam:artist','xesam:album'))
        pos=safe_number(info.get('Position'),-1)
        return tid,descr,pos

    def finish_change(self,outcome):
        if self.pending_change:
            self.counts[self.pending_change[0]+'_'+outcome]+=1
            self.pending_change=None

    def observe_change(self,name,info):
        if not self.pending_change:return
        label,target,before,started=self.pending_change
        if name!=target or info is None:
            if self.clock()-started>=4:self.finish_change('unverified')
            return
        prev_id,prev_desc,prev_pos=before
        tid,desc,pos=self.track_evidence(info)
        identifiable=bool((prev_id and tid) or (any(prev_desc) and any(desc)))
        if (prev_id and tid and prev_id!=tid) or (any(prev_desc) and any(desc) and prev_desc!=desc):
            self.finish_change('changed')
        elif identifiable and prev_pos>=3000000 and pos>=0 and prev_pos-pos>=2500000:
            # Previous may restart the current track, depending on player.
            self.finish_change('restarted')
        elif self.clock()-started>=4:
            self.finish_change('unchanged' if identifiable else 'unverified')

    def priority_call(self,method,*args,timeout):
        # Without a call lease, the existing synchronous path is unchanged.
        if self.priority_hook is None:return method(*args,timeout=timeout)
        return cooperative_dbus(method,*args,timeout=timeout,checkpoint=self.priority_hook)

    def player_names(self):
        if self.priority_hook is None:return self.bus.list_names()
        obj=self.bus.get_object('org.freedesktop.DBus','/org/freedesktop/DBus',introspect=False)
        return self.priority_call(self.interface(obj,'org.freedesktop.DBus').ListNames,timeout=1)
    
    def choose(self,force=False):
        now=self.clock()
        if not force and not self.dirty and now-self.refreshed<.6:
            return self.cache
        self.dirty=False
        self.refreshed=now
        names=sorted(str(x) for x in self.player_names() if str(x).startswith('org.mpris.MediaPlayer2.'))[:8]
        available=[]
        for name in names:
            try:
                obj=self.bus.get_object(name,PATH,introspect=False)
                props=self.interface(obj,PROPS)
                info=dict(self.priority_call(props.GetAll,PLAYER_IFACE,timeout=1))
                if not info.get('CanControl'):continue
                rank={'Playing':0,'Paused':1,'Stopped':2}.get(str(info.get('PlaybackStatus')),3)
                available.append((rank,name!=self.previous,name,obj,props,info))
            except Exception:continue
        self.resume_candidates={row[2]:row[5] for row in available}
        if not available:
            self.record_play_state('unavailable')
            self.previous=None
            self.cache=None
            self.observe_change(None,None)
            self.timing=dict(duration_available=False,position_available=False,position_advancing=False)
            self.previous_timing=None
            self.position_units.reset()
            return None
        _,_,name,obj,props,info=min(available,key=lambda x:x[:3])
        if name!=self.previous:self.counts['media_player_changes']+=1
        self.previous=name
        self.read_timing(name,props,info)
        self.cache=(obj,props,info)
        self.observe_change(name,info)
        return self.cache

    def record_play_state(self,state):
        if state==self.playback_state:return
        self.playback_state=state
        self.playback_events.append(dict(event=state,utc_ms=int(time.time()*1000),
                                        elapsed_ms=max(0,int((self.clock()-self.created)*1000))))

    def read_timing(self,name,props,info):
        metadata=info.get('Metadata',{})
        if not isinstance(metadata,dict):metadata={}
        duration=media_time(metadata.get('mpris:length'),positive=True)
        if duration is None:
            # Some proxies provide stale/incomplete GetAll metadata.
            try:direct=self.priority_call(props.Get,PLAYER_IFACE,'Metadata',timeout=1)
            except Exception:direct=None
            if isinstance(direct,dict) and media_time(direct.get('mpris:length'),positive=True) is not None:
                # Take one coherent metadata record, never graft a duration
                # from a second track onto the old track's metadata.
                metadata=direct
                info['Metadata']=metadata
                duration=media_time(metadata.get('mpris:length'),positive=True)
                self.counts['duration_direct_reads']+=1
        self.counts['duration_available_samples' if duration is not None else 'duration_missing_samples']+=1
        # Position need not emit PropertiesChanged, and some media proxies do
        # not populate it in GetAll. Prefer an explicit read of the property.
        all_pos=media_time(info.get('Position'),raw_position=True)
        try:direct_pos=media_time(self.priority_call(props.Get,PLAYER_IFACE,'Position',timeout=1),raw_position=True)
        except Exception:direct_pos=None
        if direct_pos is not None:
            self.counts['position_direct_reads']+=1
            pos=direct_pos
        else:
            self.counts['position_direct_unavailable']+=1
            pos=all_pos
            if pos is not None:self.counts['position_getall_fallback']+=1
        track_id,desc,_=self.track_evidence(info)
        rate=playback_rate(info)
        if rate>0 and not 0<safe_number(info.get('Rate'),-1)<=16:self.counts['rate_default_samples']+=1
        raw_pos=pos
        pos=self.position_units.convert(name,(track_id,desc),raw_pos,duration,rate,self.clock(),self.counts)
        if pos is None:
            info.pop('Position',None)
            self.counts['position_missing_samples']+=1
        else:
            info['Position']=pos
            self.counts['position_positive_samples' if pos>0 else 'position_zero_samples']+=1
        key=(name,track_id,desc)
        advancing=False
        if pos is not None:
            if self.previous_timing and (track_id or any(desc)) and self.previous_timing[0]==key and pos>self.previous_timing[1]:
                advancing=True
                self.counts['position_advances']+=1
            self.previous_timing=(key,pos)
        else:self.previous_timing=None
        self.timing=dict(duration_available=duration is not None,position_available=pos is not None,
                         position_advancing=advancing,position_nanoseconds=self.position_units.scale==1000,
                         position_unit_pending=raw_pos is not None and pos is None)
        if info.get('PlaybackStatus') in ('Playing','Paused','Stopped'):
            self.timing['media_playback_state']=str(info['PlaybackStatus']).lower();self.record_play_state(self.timing['media_playback_state'])
        else:self.record_play_state('unknown')

    def execute(self,command,authorized=lambda:True):
        current=self.choose(force=True)
        if current is None:return False
        obj,props,info=current
        method=COMMANDS.get(command)
        if not method or not authorized():return False
        if method.startswith('volume-'):
            if 'Volume' not in info:return False
            v=safe_number(info['Volume'],-1)
            if v<0:return False
            self.priority_call(props.Set,PLAYER_IFACE,'Volume',self.double(max(0,min(1,v+(.05 if command==3 else -.05)))),timeout=2)
            self.dirty=True
            return True
        capability={'Next':'CanGoNext','Previous':'CanGoPrevious','Play':'CanPlay','Pause':'CanPause',
                    'PlayPause':'CanPause' if info.get('PlaybackStatus')=='Playing' else 'CanPlay'}[method]
        if not info.get(capability):return False
        if method in ('Next','Previous'):
            # Exactly one MPRIS call per watch command. Observe independently;
            # never retry Next/Previous automatically (could skip two tracks).
            if self.pending_change:self.finish_change('superseded')
            before=self.track_evidence(info)
            target=self.previous
            self.priority_call(getattr(self.interface(obj,PLAYER_IFACE),method),timeout=2)
            self.pending_change=(COMMAND_LABELS[command],target,before,self.clock())
            self.position_units.reset_observation()
        else:self.priority_call(getattr(self.interface(obj,PLAYER_IFACE),method),timeout=2)
        self.dirty=True
        return True

    def player_owner(self,name):
        obj=self.bus.get_object('org.freedesktop.DBus','/org/freedesktop/DBus',introspect=False)
        owner=str(self.priority_call(self.interface(obj,'org.freedesktop.DBus').GetNameOwner,name,timeout=1))
        if not owner.startswith(':'):raise ValueError('invalid-owner')
        return owner

    def resume_sample(self,preferred=None):
        # Prefer the last confirmed pre-interruption track when requested.
        # The existing player inventory already contains GetAll for every
        # candidate; do not change the selected watch player or wake another
        # player just to inspect it. Dispatch still requires selected owner.
        self.resume_choice=None
        if not self.cache or not self.previous:return None
        name=preferred[0] if preferred is not None else self.previous
        info=self.resume_candidates.get(name)
        if info is None:return None
        tid,desc,_=self.track_evidence(info)
        if not tid and not any(desc):return None
        if name not in self.resume_owners:
            owner=self.player_owner(name)
            if name not in self.resume_candidates:return None
            self.resume_owners[name]=owner
        self.resume_choice=name
        return ((name,self.resume_owners[name],tid,desc),str(info.get('PlaybackStatus','')))

    def resume_observation(self):
        if self.resume_choice is None or self.resume_choice not in self.resume_candidates:return None
        # Only the selected player's position received normalized timing reads.
        # For a temporarily unselected original player, state only, no guessed
        # progress and no extra D-Bus calls. The unique owner is checked at Play.
        pos=media_time(self.cache[2].get('Position')) if self.resume_choice==self.previous and self.cache else None
        return (self.refreshed,pos,self.counts['media_seek_signals'],self.position_units.scale)

    def resume_exact(self,key,authorized):
        current=self.choose(force=True)
        if current is None or self.previous!=key[0] or not authorized():return False
        if self.player_owner(key[0])!=key[1]:return False
        obj=self.bus.get_object(key[1],PATH,introspect=False)
        props=self.interface(obj,PROPS)
        info=dict(self.priority_call(props.GetAll,PLAYER_IFACE,timeout=1))
        tid,desc,_=self.track_evidence(info)
        if (tid,desc)!=key[2:] or str(info.get('PlaybackStatus'))!='Paused' or not info.get('CanControl') or not info.get('CanPlay') or self.player_owner(key[0])!=key[1] or not authorized():return False
        self.priority_call(self.interface(obj,PLAYER_IFACE).Play,timeout=2)
        self.dirty=True
        return True

    def snapshot(self):
        current=self.choose()
        if current is None:return None
        _,props,info=current
        metadata=info.get('Metadata',{})
        if not isinstance(metadata,dict):metadata={}
        artists=metadata.get('xesam:artist',[])
        artist=', '.join(str(x) for x in artists[:8]) if isinstance(artists,(list,tuple)) else ''
        playing=info.get('PlaybackStatus')=='Playing'
        duration=media_time(metadata.get('mpris:length'),positive=True)
        position=media_time(info.get('Position'))
        # Clamp a real position to the reported duration, but do not estimate
        # a missing duration or position from playback status or wall time.
        shown_pos=min(position,duration) if position is not None and duration is not None else position
        fields={(0,1):f'{int(playing)},{playback_rate(info):.1f},{(shown_pos or 0)/1e6:.3f}',
                (2,0):artist,(2,1):metadata.get('xesam:album',''),(2,2):metadata.get('xesam:title',''),
                (2,3):str(int(duration/1e6) if duration is not None else 0)}
        if 'Volume' in info:fields[(0,2)]=f'{max(0,min(1,safe_number(info["Volume"]))):.2f}'
        if self.previous not in self.identities:
            try:self.identities[self.previous]=self.priority_call(props.Get,ROOT_IFACE,'Identity',timeout=1)
            except Exception:self.identities[self.previous]=''
        fields[(0,0)]=self.identities[self.previous]
        return fields

RESUME_SETTLE_SECONDS=5.0
RESUME_STABLE_SECONDS=5.0
RESUME_MAX_SAMPLE_GAP=3.0
RESUME_START_TIMEOUT=8.0
RESUME_IDLE_TIMEOUT=18.0
RESUME_VERIFY_TIMEOUT=17.0

class MusicResume:
    """One explicit Play at most, then bounded observation of real playback.
    No track/owner/phone identifiers in diagnostics or persisted state.
    """
    def __init__(self,media,monitor,enabled,clock=time.monotonic):
        self.media=media;self.monitor=monitor;self.enabled=enabled;self.clock=clock
        self.counts=Counter();self.created=clock();self.events=deque(maxlen=64)
        self.baseline=None;self.key=None;self.epoch=None
        self.busy=False;self.paused=False;self.dispatched_at=None
        self.state='idle';self.last_result=None
        self.call_end_at=None;self.resume_delay_ms=None
        self.stamps={};self.manual_generation=0
        self.verify_started=None;self.first_playing_at=None;self.last_play_sample=None
        self.previous_position=None;self.last_advance_at=None;self.position_reads=0;self.position_advances=0
        self.play_samples=0;self.stability_ms=None;self.resume_source=None
        self.interruption_state=None;self.interruption_ms=None

    def event(self,name):
        self.events.append(dict(event=name,utc_ms=int(time.time()*1000),
                                elapsed_ms=max(0,int((self.clock()-self.created)*1000))))

    def stamp(self,name):
        self.stamps['music_resume_'+name+'_utc_ms']=int(time.time()*1000)

    def clear(self,result=None):
        if result:
            self.last_result=result
            self.counts['music_resume_'+result.replace('-','_')]+=1
            self.stamp('finished');self.event(result)
        self.baseline=self.key=self.epoch=None
        self.paused=False;self.dispatched_at=None
        self.call_end_at=None;self.verify_started=None
        self.first_playing_at=None;self.last_play_sample=None;self.previous_position=None
        self.state='idle'

    def manual(self,label='transport'):
        self.manual_generation+=1
        self.event('watch-'+label.replace('_','-'))
        if self.key is not None:self.clear('cancelled-manual')
        else:self.baseline=None
        # Do not re-arm mid-call after an explicit playback/track command.

    def authorized(self,epoch):
        if not self.enabled():return False
        lifecycle=self.monitor.lifecycle();now=self.clock()
        return (lifecycle['busy'] is False and not lifecycle['pending'] and lifecycle['epoch']==epoch
                and lifecycle['observed'] is not None and 0<=now-lifecycle['observed']<=2.5
                and lifecycle['idle_since'] is not None and now-lifecycle['idle_since']>=RESUME_SETTLE_SECONDS)

    def observe(self,now,status,observation):
        # Called only for the same selected track/owner and a reconciled idle
        # call inventory. A transient Playing status is NOT success.
        if status in ('Paused','Stopped'):
            if self.first_playing_at is not None:
                self.interruption_state=status.lower();self.interruption_ms=max(0,int((now-self.first_playing_at)*1000));self.stamp('interrupted')
                self.clear('interrupted') # no repeat Play; a pause may be intentional
            elif now-self.verify_started>=RESUME_START_TIMEOUT:self.clear('unverified')
            return
        if status!='Playing':self.clear('cancelled-player');return
        at,pos,seek,scale=observation
        if self.first_playing_at is None:
            if now-self.verify_started>=RESUME_START_TIMEOUT:
                self.clear('unverified');return
            if self.resume_source=='companion' and at<self.verify_started:return
            self.first_playing_at=at;self.stamp('observed');self.event('playing-observed')
            self.resume_delay_ms=max(0,int((now-self.call_end_at)*1000))
            if self.resume_source=='companion':self.counts['music_resume_observed']+=1
            self.state='checking-stability'
        if self.last_play_sample is not None:
            if at==self.last_play_sample:
                if now-self.last_play_sample>RESUME_MAX_SAMPLE_GAP:self.clear('verification-gap')
                return
            if not 0<at-self.last_play_sample<=RESUME_MAX_SAMPLE_GAP:
                self.clear('verification-gap');return
        self.last_play_sample=at;self.play_samples+=1
        self.stability_ms=max(0,int((at-self.first_playing_at)*1000))
        if pos is not None:
            self.position_reads+=1
            if self.previous_position is not None:
                old,old_seek,old_scale=self.previous_position
                if seek!=old_seek:
                    self.clear('cancelled-playback-changed');return
                if scale==old_scale and pos-old>=100000:
                    self.position_advances+=1;self.last_advance_at=at
                    if self.position_advances==1:self.stamp('first_advance');self.event('position-advancing')
            self.previous_position=(pos,seek,scale)
        if self.stability_ms>=int(1000*RESUME_STABLE_SECONDS) and self.play_samples>=3:
            if self.position_advances>=2 and self.last_advance_at is not None and at-self.last_advance_at<=RESUME_MAX_SAMPLE_GAP:
                self.stamp('stable');self.clear('stable')
            elif self.position_reads==0:
                self.stamp('stable');self.clear('stable-status-only')
            elif now-self.verify_started>=RESUME_VERIFY_TIMEOUT:self.clear('unverified-position')
        elif now-self.verify_started>=RESUME_VERIFY_TIMEOUT:self.clear('verification-gap')

    def tick(self):
        if not self.enabled():
            if self.key is not None:self.clear('cancelled-disabled')
            self.baseline=None;self.busy=False
            return
        now=self.clock();life=self.monitor.lifecycle()
        if life['busy'] is None or life['observed'] is None or not 0<=now-life['observed']<=3:
            if self.key is not None:self.clear('cancelled-inventory')
            self.baseline=None;self.busy=False
            return
        if self.verify_started is not None and now-self.verify_started>RESUME_VERIFY_TIMEOUT+RESUME_MAX_SAMPLE_GAP:
            self.clear('verification-gap');return
        if self.call_end_at is not None and self.verify_started is None and now-self.call_end_at>=RESUME_IDLE_TIMEOUT:
            self.clear('cancelled-inventory');return
        if life['pending']:return
        serial=self.manual_generation
        try:
            sample=self.media.resume_sample()
            observation=self.media.resume_observation() if sample is not None else None
        except Exception:sample=observation=None
        # A cooperative D-Bus read may run signal/command handlers.
        current=self.monitor.lifecycle();now=self.clock()
        if serial!=self.manual_generation or current['pending'] or current['epoch']!=life['epoch'] or current['busy']!=life['busy']:return
        life=current
        if life['observed'] is None or not 0<=now-life['observed']<=3:
            if self.key is not None:self.clear('cancelled-inventory')
            self.baseline=None;self.busy=False;return
        key,status=sample if sample is not None else (None,None)
        if observation is None or not 0<=now-observation[0]<=RESUME_MAX_SAMPLE_GAP:
            if self.key is not None:self.clear('verification-gap' if self.verify_started is not None else 'cancelled-player')
            self.baseline=None
            return
        if life['busy']:
            if not self.busy:
                self.busy=True
                if self.key is not None:self.clear('cancelled-new-call')
                if self.baseline and self.baseline[0]==key and self.baseline[1]==life['epoch'] and 0<=now-self.baseline[2]<=3:
                    self.key=key;self.epoch=life['epoch'];self.state='in-call'
                    self.last_result=None;self.resume_delay_ms=None;self.resume_source=None
                    self.position_reads=self.position_advances=self.play_samples=0
                    self.stability_ms=None;self.interruption_state=None;self.interruption_ms=None;self.last_advance_at=None
                    self.stamps={};self.stamp('armed');self.event('armed')
                    self.counts['music_resume_armed']+=1
                else:
                    self.counts['music_resume_skipped_no_playing']+=1;self.event('skipped-no-playing')
                self.baseline=None
            if self.key is not None:
                if life['epoch']!=self.epoch or key!=self.key or status not in ('Playing','Paused'):
                    self.clear('cancelled-player')
                elif status=='Paused':
                    if not self.paused:
                        self.counts['music_resume_pause_observed']+=1;self.stamp('pause');self.event('pause-observed')
                    self.paused=True
                elif self.paused:self.clear('cancelled-playback-changed')
            return
        self.busy=False
        if self.key is None:
            self.baseline=(key,life['epoch'],observation[0]) if key is not None and status=='Playing' else None
            return
        if self.epoch!=life['epoch'] or key!=self.key:
            self.clear('cancelled-player');return
        if self.verify_started is not None:
            self.observe(now,status,observation);return
        if status not in ('Playing','Paused'):
            self.clear('cancelled-player');return
        if not self.paused:self.clear('skipped-no-pause');return
        if self.call_end_at is None:
            self.call_end_at=life['idle_since'];self.stamp('idle');self.event('call-idle')
        if self.call_end_at is None or now-self.call_end_at>=RESUME_IDLE_TIMEOUT:
            self.clear('cancelled-inventory');return
        self.state='settling'
        if status=='Playing':
            # Natural resumption is observed too, but never supplemented by
            # another Play if the player subsequently pauses or stops.
            self.resume_source='natural';self.verify_started=now
            self.counts['music_resume_already_playing']+=1;self.event('natural-playing')
            self.observe(now,status,observation);return
        if not self.authorized(self.epoch):return
        expected=self.key;epoch=self.epoch
        def allowed():return self.key==expected and self.epoch==epoch and self.authorized(epoch)
        self.dispatched_at=now;self.verify_started=now;self.resume_source='companion';self.state='verifying'
        self.counts['music_resume_attempted']+=1;self.stamp('attempt');self.event('play-attempt')
        try:ok=self.media.resume_exact(expected,allowed)
        except Exception:
            if self.key==expected:
                self.counts['music_resume_method_errors']+=1;self.stamp('method_error');self.event('play-method-error')
            return # Observe outcome; never retry the command.
        if self.key!=expected:return
        if ok:
            self.counts['music_resume_dispatched']+=1;self.stamp('dispatched');self.event('play-dispatched')
        else:self.clear('refused')

    def report(self):
        out=dict(self.counts,music_resume_state=self.state,**self.stamps)
        if self.events:out['music_resume_events']=list(self.events)
        if self.last_result:out['music_resume_last_result']=self.last_result
        if self.resume_delay_ms is not None:out['music_resume_delay_ms']=self.resume_delay_ms
        if self.resume_source is not None:out['music_resume_source']=self.resume_source
        if self.stability_ms is not None:out['music_resume_stability_ms']=self.stability_ms
        if self.interruption_state:out['music_resume_interruption_state']=self.interruption_state
        if self.interruption_ms is not None:out['music_resume_interruption_ms']=self.interruption_ms
        if self.stamps:
            out.update(music_resume_play_samples=self.play_samples,music_resume_position_reads=self.position_reads,
                       music_resume_position_advances=self.position_advances)
        return out

# Give the phone its own recovery opportunity, then allow one explicit action
# per separately identified interruption, never a repeated command on a pause.
CALL_NATIVE_GRACE=12.0
SMS_NATIVE_GRACE=8.0
SMS_PAUSE_WINDOW=4.0
DELAYED_SMS_WINDOW=15.0
POST_CALL_SMS_WINDOW=45.0
INTERRUPTION_TIMEOUT=35.0
PRE_EVENT_MAX_AGE=4.0

class NotificationAwareResume(MusicResume):
    """Native-first call/SMS recovery; exact track, fresh idle, bounded lease.

    SMS arrival is evidence of a notification, NOT proof of audio focus or of
    the reason for Paused. No SMS bodies, sender, raw positions or IDs leave
    transient memory. Standalone SMS recovery is independently opt-in.
    """
    def __init__(self,media,monitor,enabled,sms_enabled=lambda:False,sms_monitor=None,clock=time.monotonic):
        super().__init__(media,monitor,enabled,clock)
        self.sms_enabled=sms_enabled;self.sms_monitor=sms_monitor or SmsMonitor(clock=clock)
        self.cause=None;self.pre_call_evidence=None;self.pause_at=None
        self.sms_at=None;self.sms_seq=0;self.last_sms_at=None
        self.post_call=None;self.post_call_blocked=False
        self.post_play=None;self.delayed_pause=None;self.delayed_blocked=False
        self.delayed_guard=None;self.delayed_state="idle";self.delayed_sms_ms=None

    def delayed_event(self,state):
        self.delayed_state=state
        self.counts['music_resume_delayed_'+state.replace('-','_')]+=1
        self.event('delayed-'+state)

    def reset_delayed(self,reason='revoked',block=False):
        if self.delayed_pause is not None:self.delayed_event(reason)
        self.delayed_pause=self.post_play=None
        if block:self.delayed_blocked=True

    def track_delayed_pause(self,now,key,status,observation,selected,epoch,new_event=None):
        # This is deliberately narrower than normal SMS recovery: require a
        # matched pre-call track, actual post-call position advance, then a
        # fresh uninterrupted series of Paused samples on that same track.
        context=self.post_call
        if self.delayed_blocked or context is None or context[0] is None or context[3]:
            self.reset_delayed('revoked');return
        if not selected or context[0]!=key or context[1]!=epoch or observation is None or status not in ('Playing','Paused'):
            self.reset_delayed('revoked',block=self.delayed_pause is not None or self.post_play is not None);return
        at,pos,seek,scale=observation
        if not 0<=now-at<=RESUME_MAX_SAMPLE_GAP:
            self.reset_delayed('revoked',block=True);return
        if self.delayed_pause is not None:
            pause=self.delayed_pause
            received_in_time=(new_event is not None and 0<=new_event[1]-pause['at']<=DELAYED_SMS_WINDOW
                and 0<=now-new_event[1]<=SMS_PAUSE_WINDOW)
            if now-pause['at']>DELAYED_SMS_WINDOW and not received_in_time:
                self.reset_delayed('expired',block=True);return
            if not 0<=at-pause['last']<=RESUME_MAX_SAMPLE_GAP or (seek,scale)!=pause['timing']:
                self.reset_delayed('revoked',block=True);return
            if status=='Paused':
                pause['last']=at;return
            self.reset_delayed('native-playing')
        previous=self.post_play
        if previous is not None and (not 0<=at-previous['at']<=RESUME_MAX_SAMPLE_GAP or (seek,scale)!=previous['timing']):
            self.reset_delayed('revoked',block=True);return
        if status=='Playing':
            advance_at=previous['advance_at'] if previous else None
            if (previous and at>previous['at'] and pos is not None and previous['position'] is not None
                    and pos-previous['position']>=100000):
                advance_at=at
            self.post_play=dict(at=at,position=pos,timing=(seek,scale),advance_at=advance_at)
        else:
            if (previous and previous['advance_at'] is not None and at>previous['at']
                    and 0<=at-previous['advance_at']<=RESUME_MAX_SAMPLE_GAP):
                self.delayed_pause=dict(key=key,epoch=epoch,at=at,last=at,timing=(seek,scale),
                    utc_ms=int(time.time()*1000-max(0,now-at)*1000))
                self.delayed_event('pause-retained')
            self.post_play=None

    def opted(self):
        if self.cause in ('call','post-call-sms'):return self.enabled()
        if self.cause=='sms':return self.sms_enabled()
        return False

    def clear(self,result=None):
        # Never retain post-call authority following an explicit user action,
        # lost identity/inventory, disabled preference, or a new conversation.
        if result in ('cancelled-manual','cancelled-disabled','cancelled-inventory','cancelled-player',
                      'cancelled-new-call','cancelled-link','cancelled-playback-changed','verification-gap'):
            self.post_call=None;self.post_call_blocked=True
            self.reset_delayed('revoked',block=True)
        super().clear(result);self.pause_at=None;self.sms_at=None;self.delayed_guard=None

    def manual(self,label='transport'):
        self.post_call=None;self.post_call_blocked=True
        self.reset_delayed('revoked',block=True)
        super().manual(label)

    def arm(self,key,epoch,cause,event_at=None):
        self.key=key;self.epoch=epoch;self.cause=cause;self.state='in-call' if cause=='call' else 'waiting-sms-pause'
        self.paused=False;self.pause_at=None;self.sms_at=event_at;self.delayed_guard=None
        self.delayed_state='idle';self.delayed_sms_ms=None
        self.call_end_at=event_at if cause!='call' else None
        self.last_result=None;self.resume_delay_ms=None;self.resume_source=None
        self.position_reads=self.position_advances=self.play_samples=0
        self.stability_ms=None;self.interruption_state=None;self.interruption_ms=None;self.last_advance_at=None
        self.dispatched_at=self.verify_started=self.first_playing_at=self.last_play_sample=self.previous_position=None
        self.stamps={};self.stamp('armed');self.event('armed' if cause=='call' else 'sms-armed')
        self.counts['music_resume_armed']+=1
        self.counts['music_resume_'+cause.replace('-','_')+'_armed']+=1

    def record_pause(self,now):
        if not self.paused:
            self.counts['music_resume_pause_observed']+=1;self.stamp('pause');self.event('pause-observed')
            self.pause_at=now
        self.paused=True

    def authorized(self,epoch):
        if not self.opted() or self.key is None:return False
        if self.delayed_guard is not None:
            try:observation=self.media.resume_observation()
            except Exception:return False
            if observation is None or tuple(observation[2:])!=self.delayed_guard:return False
        lifecycle=self.monitor.lifecycle();now=self.clock();latest=self.sms_monitor.snapshot()
        if latest is not None and latest[0]!=self.sms_seq:return False # reconcile new SMS first
        if self.call_end_at is None or self.pause_at is None:return False
        if now-self.call_end_at>=INTERRUPTION_TIMEOUT:return False
        if self.last_sms_at is not None and now-self.last_sms_at<SMS_NATIVE_GRACE:return False
        if self.cause=='call':quiet=now-self.call_end_at>=CALL_NATIVE_GRACE
        else:quiet=self.sms_at is not None and now-self.sms_at>=SMS_NATIVE_GRACE and now-self.pause_at>=5
        return (quiet and lifecycle['busy'] is False and not lifecycle['pending'] and lifecycle['epoch']==epoch
                and lifecycle['observed'] is not None and 0<=now-lifecycle['observed']<=2.5)

    def handle_sms_signal(self,event):
        if event is None or event[0]==self.sms_seq:return None
        self.sms_seq,self.last_sms_at,utc=event
        self.events.append(dict(event='sms-received',utc_ms=utc,elapsed_ms=max(0,int((event[1]-self.created)*1000))))
        return event

    def sms_context(self,now,key,epoch):
        if self.post_call is not None:
            target,owner_epoch,until,used=self.post_call
            if now>=until or owner_epoch!=epoch or not self.enabled():self.post_call=None
            elif target is None or target==key:
                if used:return None
                return 'post-call-sms'
        return 'sms' if self.sms_enabled() else None

    def tick(self):
        call_on=bool(self.enabled());sms_on=bool(self.sms_enabled())
        self.sms_monitor.set_enabled(call_on or sms_on)
        if not call_on and not sms_on:
            if self.key is not None:self.clear('cancelled-disabled')
            self.baseline=None;self.busy=False;self.post_call=None;self.last_sms_at=None
            self.reset_delayed('revoked',block=True)
            return
        if self.key is not None and not self.opted():self.clear('cancelled-disabled')
        now=self.clock();life=self.monitor.lifecycle()
        if life['busy'] is None or life['observed'] is None or not 0<=now-life['observed']<=3:
            if self.key is not None:self.clear('cancelled-inventory')
            self.baseline=None;self.busy=False;self.post_call=None
            self.reset_delayed('revoked',block=True)
            return
        if self.verify_started is not None and now-self.verify_started>RESUME_VERIFY_TIMEOUT+RESUME_MAX_SAMPLE_GAP:
            self.clear('verification-gap');return
        if self.call_end_at is not None and self.verify_started is None and now-self.call_end_at>=INTERRUPTION_TIMEOUT:
            self.clear('cancelled-inventory');return
        if life['pending']:return
        serial=self.manual_generation;prior=self.baseline
        event=self.sms_monitor.snapshot();new_sms=event is not None and event[0]!=self.sms_seq
        # When a call or SMS interrupts selection, inspect the previous real
        # player's already-read inventory rather than the transient player.
        preferred=self.key or (prior[0] if prior and (life['busy'] or new_sms) else None)
        try:
            sample=self.media.resume_sample(preferred)
            observation=self.media.resume_observation() if sample is not None else None
        except Exception:sample=observation=None
        current=self.monitor.lifecycle();now=self.clock()
        if serial!=self.manual_generation or current['pending'] or current['epoch']!=life['epoch'] or current['busy']!=life['busy']:return
        life=current
        if life['observed'] is None or not 0<=now-life['observed']<=3:
            if self.key is not None:self.clear('cancelled-inventory')
            self.baseline=None;self.busy=False;self.post_call=None;self.reset_delayed('revoked',block=True);return
        new_event=self.handle_sms_signal(self.sms_monitor.snapshot())
        key,status=sample if sample is not None else (None,None)
        fresh=observation is not None and 0<=now-observation[0]<=RESUME_MAX_SAMPLE_GAP
        if not fresh:key,status=None,None
        # A confirmed inventory transition is independent of MPRIS availability.
        if life['busy']:
            if not self.busy:
                self.busy=True;self.post_call=None
                if self.key is not None:self.clear('cancelled-new-call')
                self.post_call_blocked=False
                self.reset_delayed('revoked');self.delayed_blocked=False
                if call_on:
                    if prior and prior[1]==life['epoch'] and 0<=now-prior[2]<=PRE_EVENT_MAX_AGE:
                        if key==prior[0] and status in ('Playing','Paused'):
                            self.pre_call_evidence='matched-prior-playing';self.event('pre-call-matched')
                            self.arm(key,life['epoch'],'call')
                        else:self.pre_call_evidence='original-unavailable'
                    else:self.pre_call_evidence='no-recent-playing'
                    if self.key is None:
                        self.counts['music_resume_skipped_no_playing']+=1;self.event('skipped-no-playing')
                self.baseline=None
            if self.key is not None:
                if life['epoch']!=self.epoch or key!=self.key or status not in ('Playing','Paused'):
                    self.clear('cancelled-player')
                elif status=='Paused':self.record_pause(now)
                elif self.paused:self.clear('cancelled-playback-changed')
            if new_event:self.event('sms-during-call')
            return
        # Call idle begins the bounded voicemail/SMS association window.
        if self.busy:
            self.busy=False
            if self.key is not None and self.cause=='call' and self.paused and life['idle_since'] is not None:
                self.call_end_at=life['idle_since'];self.stamp('idle');self.event('call-idle')
                self.post_call=(self.key,self.epoch,self.call_end_at+POST_CALL_SMS_WINDOW,False)
            elif call_on and not self.post_call_blocked and life['idle_since'] is not None:
                # A call may have ended without eligible pre-call evidence.
                # Still observe a subsequent real Playing sample as authority
                # for a *distinct* SMS, never for the earlier call.
                self.post_call=(None,life['epoch'],life['idle_since']+POST_CALL_SMS_WINDOW,False)
        if self.post_call is not None and (now>=self.post_call[2] or life['epoch']!=self.post_call[1] or not call_on):self.post_call=None
        if self.key is not None and (not fresh or self.epoch!=life['epoch'] or key!=self.key):
            self.clear('verification-gap' if not fresh and self.verify_started is not None else 'cancelled-player');return
        selected=(getattr(self.media,'resume_choice',key[0] if key else None)==getattr(self.media,'previous',key[0] if key else None))
        if self.delayed_guard is not None and (not selected or observation is None or tuple(observation[2:])!=self.delayed_guard):
            self.clear('cancelled-playback-changed');return
        self.track_delayed_pause(now,key,status,observation if fresh else None,selected,life['epoch'],new_event)
        # An independently observed SMS can arm a NEW episode only if its
        # arrival follows a recent verified Playing sample of this exact track.
        # Do not retry a call Play or an earlier SMS Play solely because Paused.
        if new_event:
            seq,arrival,_=new_event
            eligible=prior and prior[0]==key and prior[1]==life['epoch'] and 0<=arrival-prior[2]<=RESUME_MAX_SAMPLE_GAP and 0<=now-arrival<=SMS_PAUSE_WINDOW
            cause=self.sms_context(now,key,life['epoch']) if eligible else None
            delayed=self.delayed_pause
            # A later signal can identify the distinct interruption even
            # after natural call recovery has already reported interrupted.
            # It must arrive within 15 s of a proven post-call pause.
            delayed_match=(not cause and delayed is not None and status=='Paused' and selected and fresh
                and delayed['key']==key and delayed['epoch']==life['epoch']
                and 0<=arrival-delayed['at']<=DELAYED_SMS_WINDOW and 0<=now-arrival<=SMS_PAUSE_WINDOW
                and self.sms_context(now,key,life['epoch'])=='post-call-sms')
            if delayed_match:cause='post-call-sms'
            can_replace=self.key is None or (self.cause=='call' and self.verify_started is not None and self.first_playing_at is not None)
            if can_replace and cause and status in ('Playing','Paused'):
                if self.key is not None:self.clear('superseded-sms')
                if cause=='post-call-sms':self.post_call=(key,self.post_call[1],self.post_call[2],True)
                self.arm(key,life['epoch'],cause,arrival)
                self.stamps['music_resume_sms_utc_ms']=new_event[2]
                if delayed_match:
                    self.delayed_pause=self.post_play=None
                    self.delayed_guard=delayed['timing']
                    self.delayed_sms_ms=int((arrival-delayed['at'])*1000)
                    self.record_pause(now);self.pause_at=delayed['at']
                    self.stamps['music_resume_pause_utc_ms']=delayed['utc_ms']
                    self.stamps['music_resume_delayed_pause_utc_ms']=delayed['utc_ms']
                    self.delayed_event('sms-correlated')
                else:self.reset_delayed('revoked')
            elif self.key is not None:self.event('sms-deferred-or-coalesced')
            else:self.event('sms-no-eligible-playing')
        # Preserve evidence only from real selected Playing samples at idle;
        # clear it on any selected Paused/Stopped/unavailable state. A cached
        # sample retains its actual read time, never an inflated current time.
        self.baseline=(key,life['epoch'],observation[0]) if fresh and key is not None and status=='Playing' and selected else None
        if self.key is None:return
        if self.verify_started is not None:
            self.observe(now,status,observation)
            if self.key is None and status=='Playing' and selected and fresh:self.baseline=(key,life['epoch'],observation[0])
            return
        if status not in ('Playing','Paused'):
            self.clear('cancelled-player');return
        if self.cause=='call':
            if not self.paused:self.clear('skipped-no-pause');return
            if self.call_end_at is None:
                self.call_end_at=life['idle_since'];self.stamp('idle');self.event('call-idle')
        else:
            if not self.paused:
                if self.sms_at is None or now-self.sms_at>SMS_PAUSE_WINDOW:
                    self.clear('sms-no-pause');return
                if status=='Paused':self.record_pause(now)
                else:return
        self.state='settling'
        if self.call_end_at is None or now-self.call_end_at>=INTERRUPTION_TIMEOUT:
            self.clear('cancelled-inventory');return
        if status=='Playing':
            self.resume_source='natural';self.verify_started=now
            self.counts['music_resume_already_playing']+=1;self.event('natural-playing')
            self.observe(now,status,observation);return
        if not self.authorized(self.epoch):return
        expected=self.key;epoch=self.epoch
        def allowed():return self.key==expected and self.epoch==epoch and self.authorized(epoch)
        self.dispatched_at=now;self.verify_started=now;self.resume_source='companion';self.state='verifying'
        self.counts['music_resume_attempted']+=1;self.stamp('attempt');self.event('play-attempt')
        self.counts['music_resume_'+self.cause.replace('-','_')+'_attempted']+=1
        try:ok=self.media.resume_exact(expected,allowed)
        except Exception:
            if self.key==expected:
                self.counts['music_resume_method_errors']+=1;self.stamp('method_error');self.event('play-method-error')
            return
        if self.key!=expected:return
        if ok:
            self.counts['music_resume_dispatched']+=1;self.stamp('dispatched');self.event('play-dispatched')
        else:self.clear('refused')

    def report(self):
        out=super().report();out.update(self.sms_monitor.report())
        out['music_resume_delayed_state']=self.delayed_state
        if self.delayed_sms_ms is not None:out['music_resume_delayed_sms_ms']=self.delayed_sms_ms
        if self.cause:out['music_resume_cause']=self.cause
        if self.pre_call_evidence:out['music_resume_pre_call_evidence']=self.pre_call_evidence
        return out

class CompanionSession(Session):
    def __init__(self,transport,client_id,media=None,trace=lambda **kw:None,enabled=lambda:True,call_monitor=None,calls_enabled=lambda:False,weather_monitor=None,weather_enabled=lambda:False,weather_request_only=False,weather_proactive_location=lambda:False,weather_fit_forecast_dates=True,music_resume_enabled=lambda:False,sms_resume_enabled=lambda:False,sms_monitor=None,notification_monitor=None,notifications_enabled=lambda:False,findphone_enabled=None):
        super().__init__(transport,client_id,trace,active_sync=True)
        self.probe_only=True # do not enter modern transfer services
        self.media=media
        self.enabled=enabled
        self.configuration_payload=MUSIC_CONFIGURATION if media is not None else b'\x01\x29'
        self.calls=CallNotifications(self,call_monitor,calls_enabled,notifications=NotificationMirror(notification_monitor,notifications_enabled) if notification_monitor is not None else None) if call_monitor is not None else None
        self.music_resume=NotificationAwareResume(media,call_monitor,music_resume_enabled,sms_resume_enabled,sms_monitor) if media is not None and call_monitor is not None and hasattr(media,'resume_sample') else None
        if self.calls is not None:
            # Add only GNCS (ordinal 6), preserving every music capability bit.
            self.configuration_payload=self.configuration_payload[:1]+bytes([self.configuration_payload[1]|0x40])+self.configuration_payload[2:]
        self.weather=WeatherTransfer(self,weather_monitor,weather_enabled,request_only=weather_request_only,proactive_location=weather_proactive_location,forecast_dates=weather_fit_forecast_dates) if weather_monitor is not None else None
        if self.weather is not None and weather_enabled():
            # FIT (26), local-only Connect IQ HTTP (10), raw resource (88),
            # on-demand cached location (84) and feature exchange (95).
            # No OAuth, real-time location updates or arbitrary proxy.
            caps=bytearray(self.configuration_payload[1:])
            caps.extend(b'\0'*max(0,12-len(caps)))
            for bit in (10,26,84,88,95):caps[bit//8]|=1<<(bit%8)
            self.configuration_payload=bytes([len(caps)])+bytes(caps)
        self.findphone=FindPhone(self,findphone_enabled,
            lambda:bool(self.calls is not None and (self.calls.announced is not None or
            self.calls.monitor.lifecycle().get('busy') is True))) if findphone_enabled is not None else None
        if self.findphone is not None and findphone_enabled():
            caps=bytearray(self.configuration_payload[1:])
            caps.extend(b'\0'*max(0,2-len(caps)))
            caps[FINDPHONE_CAPABILITY//8]|=1<<(FINDPHONE_CAPABILITY%8)
            self.configuration_payload=bytes([len(caps)])+bytes(caps)
        self.counts=Counter()
        self.music_peer=False
        self.player_available=False
        self.last_payload=None
        self.last_update=0
        self.last_command=0
        self.last_media_poll=0
        self.first_metadata_ms=None
        self.created=time.monotonic()
        self.force_metadata=True
        self.force_playback=True
        self.last_static=None
        self.last_playback=None
        self.last_seek_signals=0
        self.priority_busy=False
        self.priority_error=None
        self.last_call_link_check=-100
        if self.calls is not None and isinstance(media,Mpris) and hasattr(transport,'bluez'):
            media.priority_hook=self.priority_checkpoint

    def priority_checkpoint(self):
        # While an MPRIS method is awaiting its async reply, service call-only
        # traffic on this same thread. Defer media and all other GFDI messages
        # in original order; never recursively execute a music command.
        if self.priority_error is None:
            try:self.service_calls()
            except Exception as exc:self.priority_error=exc
        # Continue pumping callbacks even if the BLE link failed.
        bluez=getattr(self.transport,'bluez',None)
        if self.priority_error is not None and bluez is not None:bluez.pump()

    def priority_dbus(self,method,*args,timeout):
        value=cooperative_dbus(method,*args,timeout=timeout,checkpoint=self.priority_checkpoint)
        if self.priority_error is not None:raise self.priority_error
        return value

    def service_calls(self):
        if self.calls is None or self.priority_busy:return
        if self.priority_error is not None:raise self.priority_error
        self.priority_busy=True
        deferred=[]
        try:
            bluez=getattr(self.transport,'bluez',None)
            if bluez is not None:bluez.pump()
            self.calls.refresh()
            # Handle only complete GNCS frames when available. Preserve partial
            # decoder state, and cap work to prevent media starvation.
            for _ in range(24):
                if not self.pending and not getattr(self.transport,'queue',None):break
                try:msg=self.next(time.monotonic()+.008)
                except ProtocolError as exc:
                    if str(exc)!='timeout':raise
                    break
                if self.calls.is_call_message(msg[0],msg[1]):self.calls.handle(*msg)
                else:
                    deferred.append(msg)
                    if len(deferred)>=16:break
            self.calls.refresh()
        finally:
            self.pending=deferred+self.pending
            self.priority_busy=False

    def unsolicited(self,kind,payload,compact):
        if self.calls is not None and self.calls.handle(kind,payload,compact):return
        if self.findphone is not None and self.findphone.handle(kind,payload,compact):return
        if self.weather is not None and self.weather.handle(kind,payload,compact):return
        if kind==RESPONSE and len(payload)>=3 and int.from_bytes(payload[:2],'little')==MUSIC_UPDATE:
            self.counts['music_update_ack_ok' if payload[2]==0 else 'music_update_ack_error']+=1
        if kind==5050:
            caps=payload[1:1+payload[0]] if payload else b''
            if self.weather is not None and payload and len(payload)>=1+payload[0]:self.weather.capabilities(caps)
            if self.calls is not None:self.calls.peer=self.calls.peer or bool(caps and caps[0]&64)
            if self.findphone is not None:self.findphone.capabilities(caps)
            self.music_peer=self.music_peer or bool((len(caps)>0 and caps[0]&128) or (len(caps)>6 and caps[6]&16))
            return super().unsolicited(kind,payload,compact)
        if kind not in (MUSIC_COMMAND,MUSIC_CAPABILITIES,MUSIC_UPDATE):
            return super().unsolicited(kind,payload,compact)
        if self.media is None or not self.enabled():
            self.unsupported(kind,compact)
            return
        if kind==MUSIC_CAPABILITIES:
            if len(payload)>1:
                self.ack(kind,compact,status=5);return
            self.music_peer=True
            self.counts['capability_queries']+=1
            self.ack(kind,compact,bytes((len(COMMANDS),*COMMANDS)))
            self.force_metadata=True
        elif kind==MUSIC_UPDATE:
            # No inbound media entity parsing: no local data is changed.
            self.ack(kind,compact)
        else:
            if len(payload)!=1 or payload[0] not in COMMANDS:
                self.counts['unsupported_commands']+=1
                self.unsupported(kind,compact);return
            self.music_peer=True
            self.counts['commands_received']+=1
            label=COMMAND_LABELS[payload[0]]
            self.counts[label+'_received']+=1
            now=time.monotonic()
            if now-self.last_command<.15:
                self.counts['rate_limited']+=1
                self.counts[label+'_rate_limited']+=1
                self.ack(kind,compact,status=2);return
            self.last_command=now
            if self.music_resume is not None and payload[0] in (0,1,2,5,6):self.music_resume.manual(label)
            # Recheck the local opt-in immediately before an actual action.
            try:ok=self.enabled() and self.media.execute(payload[0],self.enabled)
            except Exception:ok=False
            self.counts['commands_applied' if ok else 'commands_failed']+=1
            self.counts[label+('_dispatched' if ok else '_failed')]+=1
            self.ack(kind,compact,status=0 if ok else 2)
            self.force_playback=True
            self.last_media_poll=0

    def refresh_media(self):
        now=time.monotonic()
        if self.media is None or not self.enabled() or not self.music_peer:return
        dirty=getattr(self.media,'dirty',False)
        force=self.force_metadata or self.force_playback
        if not force and not dirty and now-self.last_media_poll<1:return
        if not force and now-self.last_media_poll<.15:return
        self.last_media_poll=now
        try:fields=self.media.snapshot()
        except Exception:
            self.counts['media_errors']+=1
            if self.music_resume is not None:
                if self.music_resume.key is not None:self.music_resume.clear('verification-gap' if self.music_resume.verify_started is not None else 'cancelled-player')
                else:self.music_resume.baseline=None;self.music_resume.reset_delayed('revoked',block=True)
            return
        if self.calls is not None:self.service_calls()
        if self.music_resume is not None:self.music_resume.tick()
        self.player_available=fields is not None
        if fields is None:
            fields={(0,0):'',(0,1):'0,0.0,0.000',(0,2):'',(2,0):'',(2,1):'',(2,2):'',(2,3):'0'}
        # The watch receives track identity/duration first, then playback
        # state in a separate message. Re-sending unchanged TRACK data along
        # with progress can reset the preview's playback indicator.
        static={k:v for k,v in fields.items() if k!=(0,1)}
        playback=fields.get((0,1))
        track_changed=static!=self.last_static
        sent=False
        if static and (self.force_metadata or track_changed):
            padding_counts=Counter()
            self.send(MUSIC_UPDATE,entity_update(static,self.last_static,padding_counts))
            if padding_counts:
                self.counts.update(padding_counts)
                self.counts['metadata_text_padded_updates']+=1
            self.counts['metadata_updates']+=1
            self.counts['track_metadata_updates']+=1
            if safe_number(static.get((2,3)),0)>0:self.counts['duration_sent']+=1
            self.last_static=static
            sent=True
        seek_signals=getattr(self.media,'counts',{}).get('media_seek_signals',0)
        seek_changed=seek_signals!=self.last_seek_signals
        state_changed=playback is not None and (self.last_playback is None or str(playback).rsplit(',',1)[0]!=str(self.last_playback).rsplit(',',1)[0])
        if playback is not None and (self.force_metadata or self.force_playback or track_changed or state_changed or seek_changed or (
                playback!=self.last_playback and now-self.last_update>=2)):
            self.send(MUSIC_UPDATE,entity_update({(0,1):playback}))
            self.counts['metadata_updates']+=1
            self.counts['playback_updates']+=1
            if getattr(self.media,'timing',{}).get('position_available'):self.counts['position_sent']+=1
            self.last_playback=playback
            self.last_update=now
            sent=True
        self.last_seek_signals=seek_signals
        if sent and self.first_metadata_ms is None and self.player_available:
            self.first_metadata_ms=int((now-self.created)*1000)
        self.force_metadata=False
        self.force_playback=False

    def poll(self,seconds=.25):
        # Refresh before waiting, so the first metadata update need not wait
        # for a timeout. Drain already buffered messages with a bounded burst.
        if self.calls is not None:self.service_calls()
        self.refresh_media()
        if self.calls is not None:self.service_calls()
        try:
            self.unsolicited(*self.next(time.monotonic()+seconds))
            for _ in range(15):
                if not self.pending:break
                self.unsolicited(*self.next(time.monotonic()))
        except ProtocolError as exc:
            if str(exc)!='timeout':raise
            if self.calls is not None:
                # A shorter receive wait must not multiply expensive BlueZ
                # Connected/Paired D-Bus checks. Keep the lease check bounded.
                self.service_calls()
                if time.monotonic()-self.last_call_link_check>=1:
                    self.last_call_link_check=time.monotonic()
                    priority_check=getattr(self.transport,'priority_link_check',None)
                    if priority_check is not None:
                        if not priority_check(self.priority_dbus):raise ProtocolError('link-lost')
                    else:self.transport.check_link()
            else:self.transport.check_link()
        if self.calls is not None:self.service_calls()
        self.refresh_media()
        if self.calls is not None:self.service_calls()
        # Defer weather until call and media traffic is serviced. A single
        # small frame at a time; acknowledgment state advances on later polls.
        if self.weather is not None:self.weather.tick(defer=bool(self.calls is not None and (self.calls.announced is not None or self.calls.upload)))
        if self.calls is not None and self.weather is not None:self.service_calls()
        if self.calls is not None and self.calls.notifications is not None:self.calls.refresh_notices()
        if self.findphone is not None:self.findphone.tick()

    def close(self):
        if self.findphone is not None:self.findphone.close()
        if self.music_resume is not None:
            if self.music_resume.key is not None:self.music_resume.clear('cancelled-link')
            self.music_resume.reset_delayed('revoked',block=True)
            self.music_resume.sms_monitor.close()
        if self.weather is not None:self.weather.close()
        if self.calls is not None:self.calls.close()
        if isinstance(self.media,Mpris):self.media.priority_hook=None
        if self.media is not None and hasattr(self.media,'close'):self.media.close()
        self.last_payload=None
        self.last_static=None
        self.last_playback=None

    def status(self):
        counts=self.counts+getattr(self.media,'counts',Counter())
        result=dict(music_peer=bool(self.music_peer),player_available=self.player_available,**dict(counts))
        result.update(getattr(self.media,'timing',{}))
        if getattr(self.media,'playback_events',None):result['media_playback_events']=list(self.media.playback_events)
        if self.calls is not None:result.update(self.calls.status())
        if self.weather is not None:result.update(self.weather.status())
        if self.findphone is not None:result.update(self.findphone.status())
        if self.music_resume is not None:result.update(self.music_resume.report())
        if self.first_metadata_ms is not None:result['first_metadata_ms']=self.first_metadata_ms
        return result
