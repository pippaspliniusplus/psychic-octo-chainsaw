# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in Garmin companion: independently implemented legacy GFDI media bridge.
Wire reference: Gadgetbridge pinned community MusicControl{,Capabilities,EntityUpdate}
and GarminCapability descriptions. No notification, call, cloud or write-file services.
"""
import math
import time
from collections import Counter
from gfdi import Session, ProtocolError, RESPONSE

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
        self.cache=None
        self.refreshed=-100
        self.dirty=True
        self.signals=[]
        self.counts=Counter()
        self.pending_change=None
        self.identities={}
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
        self.cache=None
        self.identities.clear()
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

    def choose(self,force=False):
        now=self.clock()
        if not force and not self.dirty and now-self.refreshed<.6:
            return self.cache
        self.dirty=False
        self.refreshed=now
        names=sorted(str(x) for x in self.bus.list_names() if str(x).startswith('org.mpris.MediaPlayer2.'))[:8]
        available=[]
        for name in names:
            try:
                obj=self.bus.get_object(name,PATH,introspect=False)
                props=self.interface(obj,PROPS)
                info=dict(props.GetAll(PLAYER_IFACE,timeout=1))
                if not info.get('CanControl'):continue
                rank={'Playing':0,'Paused':1,'Stopped':2}.get(str(info.get('PlaybackStatus')),3)
                available.append((rank,name!=self.previous,name,obj,props,info))
            except Exception:continue
        if not available:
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

    def read_timing(self,name,props,info):
        metadata=info.get('Metadata',{})
        if not isinstance(metadata,dict):metadata={}
        duration=media_time(metadata.get('mpris:length'),positive=True)
        if duration is None:
            # Some proxies provide stale/incomplete GetAll metadata.
            try:direct=props.Get(PLAYER_IFACE,'Metadata',timeout=1)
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
        try:direct_pos=media_time(props.Get(PLAYER_IFACE,'Position',timeout=1),raw_position=True)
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
            props.Set(PLAYER_IFACE,'Volume',self.double(max(0,min(1,v+(.05 if command==3 else -.05)))),timeout=2)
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
            getattr(self.interface(obj,PLAYER_IFACE),method)(timeout=2)
            self.pending_change=(COMMAND_LABELS[command],target,before,self.clock())
            self.position_units.reset_observation()
        else:getattr(self.interface(obj,PLAYER_IFACE),method)(timeout=2)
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
            try:self.identities[self.previous]=props.Get(ROOT_IFACE,'Identity',timeout=1)
            except Exception:self.identities[self.previous]=''
        fields[(0,0)]=self.identities[self.previous]
        return fields

class CompanionSession(Session):
    def __init__(self,transport,client_id,media=None,trace=lambda **kw:None,enabled=lambda:True):
        super().__init__(transport,client_id,trace,active_sync=True)
        self.probe_only=True # do not enter modern transfer services
        self.media=media
        self.enabled=enabled
        self.configuration_payload=MUSIC_CONFIGURATION if media is not None else b'\x01\x29'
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

    def unsolicited(self,kind,payload,compact):
        if kind==RESPONSE and len(payload)>=3 and int.from_bytes(payload[:2],'little')==MUSIC_UPDATE:
            self.counts['music_update_ack_ok' if payload[2]==0 else 'music_update_ack_error']+=1
        if kind==5050:
            caps=payload[1:1+payload[0]] if payload else b''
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
            self.counts['media_errors']+=1;return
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
        self.refresh_media()
        try:
            self.unsolicited(*self.next(time.monotonic()+seconds))
            for _ in range(15):
                if not self.pending:break
                self.unsolicited(*self.next(time.monotonic()))
        except ProtocolError as exc:
            if str(exc)!='timeout':raise
            self.transport.check_link()
        self.refresh_media()

    def close(self):
        if self.media is not None and hasattr(self.media,'close'):self.media.close()
        self.last_payload=None
        self.last_static=None
        self.last_playback=None

    def status(self):
        counts=self.counts+getattr(self.media,'counts',Counter())
        result=dict(music_peer=bool(self.music_peer),player_available=self.player_available,**dict(counts))
        result.update(getattr(self.media,'timing',{}))
        if self.first_metadata_ms is not None:result['first_metadata_ms']=self.first_metadata_ms
        return result
