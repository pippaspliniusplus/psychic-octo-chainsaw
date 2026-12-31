# SPDX-License-Identifier: GPL-3.0-or-later
"""One companion lease, suspended before other Bluetooth work."""
import time
from collections import Counter,deque
from companion import CompanionSession,Mpris
from calls import CallMonitor,SmsMonitor,merge_latency
from notifications import NotificationMonitor,SmsFallback,GAUGES
from weather import WeatherMonitor,PEER_CAPABILITIES
from gfdi import ProtocolError,SYSTEM_EVENT

# Per-attempt measurements are not cumulative counters across reconnects.
RESUME_LAST_FIELDS=('music_resume_last_result','music_resume_delay_ms','music_resume_stability_ms',
                    'music_resume_source','music_resume_cause','music_resume_pre_call_evidence','music_resume_interruption_state','music_resume_interruption_ms','music_resume_play_samples',
                    'music_resume_position_reads','music_resume_position_advances','music_resume_delayed_state','music_resume_delayed_sms_ms')
def cumulative_fields(status):
    return {k:v for k,v in status.items() if type(v) is int and k!='first_metadata_ms'
            and k not in RESUME_LAST_FIELDS and k not in GAUGES and not k.endswith('_utc_ms')}

class CompanionRuntime:
    def __init__(self,report,selected,client,clock=time.monotonic):
        self.report=report
        self.selected=selected
        self.client=client
        self.clock=clock
        self.ctx=None
        self.session=None
        self.key=None
        self.music=False
        self.resume_pref=False
        self.sms_resume_pref=False
        self.resume_last={}
        self.resume_events=deque(maxlen=64)
        self.playback_events=deque(maxlen=64)
        self.sms_arrival_events=deque(maxlen=32)
        self.lifecycle_events=deque(maxlen=32)
        self.calls_enabled=False
        self.findphone_enabled=False
        self.notifications_enabled=False
        self.sms_fallback_enabled=False
        self.notification_monitor=None
        self.call_monitor=None
        self.weather_enabled=False
        self.weather_monitor=None
        self.weather_request_only=True
        self.weather_fit_forecast_dates=True
        self.weather_proactive_location=False
        self.weather_events=deque(maxlen=128)
        self.test=None;self.test_token=None
        self.retry_at=0
        self.failures=0
        self.connections=0
        self.connected_at=None
        self.last_heartbeat=-100
        self.last_status=None
        self.bus_unavailable=False
        self.last_session={}
        self.totals=Counter()
        self.call_latency={}
        self.attempts=0
        self.disconnects=0
        self.link_failures=0
        self.intentional_disconnects=0
        self.last_session_seconds=None
        self.longest_session_seconds=0
        self.last_disconnect_weather_phase=None
        self.last_error=None
        self.connect_ms=None
        self.last_metadata_ms=None
        self.media=None

    def remember_resume(self,status):
        armed=status.get('music_resume_armed_utc_ms')
        if armed is not None and armed!=self.resume_last.get('music_resume_armed_utc_ms'):
            self.resume_last={}
        for k,v in status.items():
            if k in RESUME_LAST_FIELDS or (k.startswith('music_resume_') and k.endswith('_utc_ms')):self.resume_last[k]=v

    def publish(self,state,error=None,**extra):
        data=dict(state=state,connections=self.connections,connection_attempts=self.attempts,
                  disconnects=self.disconnects,consecutive_failures=self.failures,music_enabled=self.music,calls_enabled=self.calls_enabled,weather_enabled=self.weather_enabled,notifications_enabled=self.notifications_enabled,findphone_enabled=self.findphone_enabled,sms_fallback_enabled=self.sms_fallback_enabled,**extra)
        if error:self.last_error=error;data['error']=error
        if self.last_error:data['last_error']=self.last_error
        data['music_resume_enabled']=self.resume_pref
        data['sms_resume_enabled']=self.sms_resume_pref
        data.update(weather_request_only=self.weather_request_only,weather_fit_forecast_dates=self.weather_fit_forecast_dates,
                    weather_proactive_location=self.weather_proactive_location)
        data.update(link_failures=self.link_failures,intentional_disconnects=self.intentional_disconnects)
        if self.connected_at is not None:data['connected_seconds']=max(0,int(self.clock()-self.connected_at))
        if self.last_session_seconds is not None:data.update(last_session_seconds=self.last_session_seconds,longest_session_seconds=self.longest_session_seconds)
        if self.last_disconnect_weather_phase:data['last_disconnect_weather_phase']=self.last_disconnect_weather_phase
        if self.connect_ms is not None:data['connect_ms']=self.connect_ms
        if self.session:self.last_session=self.session.status()
        live_events=self.last_session.get('weather_events',[]) if self.session else []
        events=(list(self.weather_events)+[dict(e,session=self.attempts) for e in live_events])[-128:]
        if events:data['weather_events']=events
        if 'first_metadata_ms' in self.last_session:self.last_metadata_ms=self.last_session['first_metadata_ms']
        if self.last_metadata_ms is not None:data['first_metadata_ms']=self.last_metadata_ms
        data.update(self.totals+Counter(cumulative_fields(self.last_session)))
        resume_events=(list(self.resume_events)+[dict(e,session=self.attempts) for e in self.last_session.get('music_resume_events',[]) if self.session])[-64:]
        if resume_events:data['music_resume_events']=resume_events
        playback_events=(list(self.playback_events)+[dict(e,session=self.attempts) for e in self.last_session.get('media_playback_events',[]) if self.session])[-64:]
        if playback_events:data['media_playback_events']=playback_events
        for name,history in (('sms_arrival_events',self.sms_arrival_events),('call_lifecycle_events',self.lifecycle_events)):
            events=(list(history)+[dict(e,session=self.attempts) for e in self.last_session.get(name,[]) if self.session])[-32:]
            if events:data[name]=events
        if self.session and self.last_session.get('sms_signal_state'):
            data['sms_signal_state']=self.last_session['sms_signal_state'];data['sms_signal_listening']=bool(self.last_session.get('sms_signal_listening'))
        self.remember_resume(self.last_session)
        data.update(self.resume_last)
        if self.session and self.last_session.get('media_playback_state'):data['media_playback_state']=self.last_session['media_playback_state']
        if self.session and 'music_resume_state' in self.last_session:data['music_resume_state']=self.last_session['music_resume_state']
        if self.session and type(self.last_session.get('call_lifecycle_busy')) is bool:data['call_lifecycle_busy']=self.last_session['call_lifecycle_busy']
        timing=merge_latency(self.call_latency,self.last_session.get('call_latency',{}))
        if timing:data['call_latency']=timing
        # Live booleans indicate availability, not previously cached state.
        data['music_peer']=bool(self.session and self.last_session.get('music_peer'))
        data['player_available']=bool(self.session and self.last_session.get('player_available'))
        for key in ('duration_available','position_available','position_advancing','position_nanoseconds','position_unit_pending','call_backend_available','call_peer','call_subscribed','call_ringing','call_signal_listening','weather_peer','weather_source_available','weather_peer_capabilities_known')+tuple(PEER_CAPABILITIES):
            data[key]=bool(self.session and self.last_session.get(key))
        for key in ('notification_source_state','notification_source','notification_subscribed','notification_transport_failed','notification_sms_listener_state')+GAUGES:
            if self.session and key in self.last_session:data[key]=self.last_session[key]
        for key in ('findphone_peer','findphone_audio_available'):
            data[key]=bool(self.session and self.last_session.get(key))
        if self.session and 'findphone_state' in self.last_session:data['findphone_state']=self.last_session['findphone_state']
        if self.session and self.last_session.get('call_backend_issue'):data['call_backend_issue']=self.last_session['call_backend_issue']
        for key in ('weather_source_issue','weather_transfer_state','weather_auth_state','weather_activation_state','weather_activation_reply','weather_activation_reply_shape','weather_sync_ready_state'):
            if self.session and self.last_session.get(key):data[key]=self.last_session[key]
        if self.test is not None:data['weather_test']=dict(self.test)
        self.last_status=data
        self.report(data)

    def finish_test(self,result,reason):
        if self.test and self.test.get('result') in ('queued','running'):
            self.test.update(result=result,last_phase=self.test.get('phase'),phase='finished',reason=reason,finished_utc_ms=max(self.test_token,int(time.time()*1000)))

    def close(self,state='paused'):
        # Release only this client's subscription and link lease.
        ctx=self.ctx
        self.ctx=None
        if self.session and getattr(self.session,'findphone',None) is not None:self.session.findphone.close()
        if self.session and self.session.calls is not None:
            # Revoke any in-flight call authority before releasing the link.
            self.session.calls.subscribed=False
            self.session.calls.generation+=1
            self.session.calls.monitor.close()
            if state!='disconnected' and getattr(self.session.calls,'notifications',None) is not None:self.session.calls.cleanup_notices()
            try:self.session.calls.refresh()
            except Exception:pass
        if ctx is not None:
            try:ctx.__exit__(None,None,None)
            except Exception:pass
        if self.session:
            if self.session.weather is not None:
                self.session.weather.event('link-lost' if state=='disconnected' else 'link-closed')
                self.session.weather.finish_test('failed' if state=='disconnected' else 'cancelled','link-lost' if state=='disconnected' else 'link-closed')
            self.session.close()
            st=self.session.status()
            self.weather_events.extend(dict(e,session=self.attempts) for e in st.get('weather_events',[]))
            self.call_latency=merge_latency(self.call_latency,st.get('call_latency',{}))
            self.totals.update(cumulative_fields(st))
            self.resume_events.extend(dict(e,session=self.attempts) for e in st.get('music_resume_events',[]))
            self.playback_events.extend(dict(e,session=self.attempts) for e in st.get('media_playback_events',[]))
            self.sms_arrival_events.extend(dict(e,session=self.attempts) for e in st.get('sms_arrival_events',[]))
            self.lifecycle_events.extend(dict(e,session=self.attempts) for e in st.get('call_lifecycle_events',[]))
            self.remember_resume(st)
            if 'first_metadata_ms' in st:self.last_metadata_ms=st['first_metadata_ms']
        elif self.media is not None:self.media.close()
        if self.call_monitor is not None:self.call_monitor.close()
        self.call_monitor=None
        if self.notification_monitor is not None:self.notification_monitor.close()
        self.notification_monitor=None
        if self.weather_monitor is not None:self.weather_monitor.close()
        self.weather_monitor=None
        if self.connected_at is not None:
            self.disconnects+=1
            self.last_session_seconds=max(0,int(self.clock()-self.connected_at))
            self.longest_session_seconds=max(self.longest_session_seconds,self.last_session_seconds)
            if state=='disconnected':self.link_failures+=1
            else:self.intentional_disconnects+=1
            # Snapshot only fixed protocol stage, never the active request.
            self.last_disconnect_weather_phase=self.last_session.get('weather_transfer_state') if self.weather_enabled else None
        self.finish_test('failed' if state=='disconnected' else 'cancelled','link-lost' if state=='disconnected' else 'link-closed')
        self.session=None
        self.media=None
        self.last_session={}
        self.connected_at=None
        self.publish(state)

    def allowed(self):
        config=self.selected()
        return bool(config.get('device')==self.key and config.get('music') is True)

    def calls_allowed(self):
        config=self.selected()
        return bool(self.ctx is not None and config.get('device')==self.key and config.get('calls') is True)

    def findphone_allowed(self):
        config=self.selected()
        return bool(self.ctx is not None and config.get('device')==self.key and config.get('findphone') is True)

    def notifications_allowed(self):
        config=self.selected()
        return bool(self.ctx is not None and config.get('device')==self.key and config.get('notifications') is True)

    def sms_fallback_allowed(self):
        return self.notifications_allowed() and self.selected().get('sms_fallback') is True

    def resume_allowed(self):
        if not self.resume_pref:return False
        config=self.selected()
        return bool(self.ctx is not None and config.get('device')==self.key and config.get('music') is True
                    and config.get('calls') is True and config.get('music_resume') is True)

    def sms_resume_allowed(self):
        if not self.sms_resume_pref:return False
        config=self.selected()
        return bool(self.ctx is not None and config.get('device')==self.key and config.get('music') is True
                    and config.get('calls') is True and config.get('music_resume_sms') is True)

    def weather_allowed(self):
        config=self.selected()
        if self.test and self.test.get('result')=='running' and config.get('weather_test')!=self.test_token:return False
        return bool(self.ctx is not None and config.get('device')==self.key and config.get('weather') is True and
                    (config.get('weather_request_only') is not False)==self.weather_request_only and
                    (config.get('weather_fit_forecast_dates') is not False)==self.weather_fit_forecast_dates and
                    (config.get('weather_proactive_location') is True)==self.weather_proactive_location)

    def location_allowed(self):
        return self.weather_proactive_location and self.weather_allowed()

    def heartbeat(self):
        now=self.clock()
        if now-self.last_heartbeat>=2:
            self.last_heartbeat=now
            if self.last_status is not None:self.report(self.last_status)

    def step(self,bluez,found,config):
        key=config.get('device')
        music=config.get('music') is True
        calls=config.get('calls') is True
        weather=config.get('weather') is True
        notifications=config.get('notifications') is True
        findphone=config.get('findphone') is True
        sms_fallback=notifications and config.get('sms_fallback') is True
        self.resume_pref=music and calls and config.get('music_resume') is True
        self.sms_resume_pref=music and calls and config.get('music_resume_sms') is True
        request_only=config.get('weather_request_only') is not False
        forecast_dates=config.get('weather_fit_forecast_dates') is not False
        proactive_location=weather and config.get('weather_proactive_location') is True
        if (key!=self.key or music!=self.music or calls!=self.calls_enabled or weather!=self.weather_enabled or notifications!=self.notifications_enabled or findphone!=self.findphone_enabled or sms_fallback!=self.sms_fallback_enabled or
            (request_only,forecast_dates,proactive_location)!=(self.weather_request_only,self.weather_fit_forecast_dates,self.weather_proactive_location)):
            if self.ctx is not None:self.close('paused')
            self.key,self.music,self.calls_enabled,self.weather_enabled,self.notifications_enabled=key,music,calls,weather,notifications
            self.findphone_enabled=findphone
            self.sms_fallback_enabled=sms_fallback
            self.weather_request_only,self.weather_fit_forecast_dates,self.weather_proactive_location=request_only,forecast_dates,proactive_location
            self.last_session={}
            self.retry_at=0;self.failures=0
        token=config.get('weather_test')
        if type(token) is int and token!=self.test_token and key and weather:
            now=int(time.time()*1000)
            if not -1000<=now-token<90000:
                self.test_token=token
                self.test=dict(requested_utc_ms=token,result='queued',phase='queued',location='pending',fit='pending')
                self.finish_test('failed','queue-timeout')
                self.publish('connected' if self.ctx is not None else 'waiting-device')
                return
            # Do not let a manual test interrupt an actively ringing call.
            cn=self.session.calls if self.session is not None else None
            if ((cn is not None and (cn.announced is not None or cn.upload or cn.monitor.lifecycle().get('busy') is True))
                    or (self.session is not None and getattr(self.session,'music_resume',None) is not None and (self.session.music_resume.key is not None or getattr(self.session.music_resume,'delayed_pause',None) is not None))) and -1000<=now-token<90000:
                self.session.poll(.10)
                self.publish('connected')
                return
            if self.ctx is not None:self.close('paused')
            self.test_token=token
            self.test=dict(requested_utc_ms=token,result='queued',phase='queued',location='pending',fit='pending')
            self.retry_at=0;self.failures=0
        if self.test and self.test.get('result')=='queued':
            if not weather or token!=self.test_token:self.finish_test('cancelled','settings-changed')
            elif int(time.time()*1000)-self.test_token>=90000:self.finish_test('failed','queue-timeout')
        if not key:
            if self.ctx is not None:self.close('disabled')
            elif self.last_status is None or self.last_status.get('state')!='disabled' or self.last_status.get('music_enabled')!=self.music or self.last_status.get('calls_enabled')!=self.calls_enabled or self.last_status.get('weather_enabled')!=self.weather_enabled or self.last_status.get('notifications_enabled')!=self.notifications_enabled or self.last_status.get('findphone_enabled')!=self.findphone_enabled or self.last_status.get('sms_fallback_enabled')!=self.sms_fallback_enabled:self.publish('disabled')
            return
        device=found.get(key)
        if device is None:
            if self.ctx is not None:self.close('waiting-device')
            else:self.publish('waiting-device')
            return
        if self.clock()<self.retry_at:
            self.publish('retry-wait',retry_seconds=max(0,int(self.retry_at-self.clock())))
            return
        try:
            if self.ctx is None:
                self.attempts+=1
                if self.test and self.test.get('result')=='queued':
                    self.test.update(result='running',phase='connecting',session=self.attempts,started_utc_ms=max(self.test_token,int(time.time()*1000)))
                started=self.clock()
                self.publish('connecting')
                media=None
                self.bus_unavailable=False
                if music:
                    try:media=Mpris();self.media=media
                    except Exception:self.bus_unavailable=True
                # A session bus that is temporarily unavailable should be
                # retried; never advertise an unavailable phone capability.
                if self.bus_unavailable:raise ProtocolError('media-bus-unavailable')
                ctx=bluez.connect(device,self.heartbeat,scan_watch=True)
                transport=ctx.__enter__()
                self.ctx=ctx
                cid=self.client()
                transport.register(cid)
                if calls:self.call_monitor=CallMonitor(signal_bus=getattr(bluez,'bus',None))
                options={}
                if findphone:options.update(findphone_enabled=self.findphone_allowed)
                if notifications:
                    # Notification-only mode does not read or control phone calls.
                    if self.call_monitor is None:self.call_monitor=CallMonitor(autostart=False)
                    self.notification_monitor=NotificationMonitor(sms_fallback=SmsFallback(getattr(bluez,'bus',None),self.sms_fallback_allowed) if sms_fallback else None)
                    options.update(notification_monitor=self.notification_monitor,notifications_enabled=self.notifications_allowed)
                if weather:
                    self.weather_monitor=WeatherMonitor()
                    options.update(weather_monitor=self.weather_monitor,weather_enabled=self.weather_allowed,
                                 weather_request_only=self.weather_request_only,weather_fit_forecast_dates=self.weather_fit_forecast_dates,
                                 weather_proactive_location=self.location_allowed)
                self.session=CompanionSession(transport,cid,media=media,enabled=self.allowed,
                                              call_monitor=self.call_monitor,calls_enabled=self.calls_allowed,music_resume_enabled=self.resume_allowed,
                                              sms_resume_enabled=self.sms_resume_allowed,sms_monitor=SmsMonitor(getattr(bluez,'bus',None)) if calls and music else None,**options)
                if self.session.weather is not None:
                    self.session.weather.event('link-initializing')
                    self.session.weather.event('mode-request-only' if self.weather_request_only else 'mode-automatic')
                    self.session.weather.event('fit-forecast-dates' if self.weather_fit_forecast_dates else 'fit-observation-time')
                    self.session.weather.event('location-push-enabled' if self.weather_proactive_location else 'location-push-disabled')
                    if self.test and self.test.get('result')=='running':self.session.weather.start_test(self.test)
                self.session.initialize(query_types=False)
                if calls or notifications:self.session.service_calls()
                self.session.refresh_media()
                # This setting belongs to the explicit weather opt-in only.
                # Preserve call priority: a ringing call defers activation until
                # normal polling, and neither media nor calls wait for its ACK.
                if self.session.weather is not None:
                    cn=self.session.calls
                    self.session.weather.begin_activation(
                        defer=bool(cn is not None and (cn.announced is not None or cn.upload)),before_ready=True)
                # Documented SYNC_READY only, as used in the ordinary active
                # session. Never send PAIR_COMPLETE/SYNC_COMPLETE or archive.
                if self.session.weather is not None:self.session.weather.event('sync-ready-sent')
                self.session.send(SYSTEM_EVENT,b'\x08\x00')
                self.session.wait_for(lambda:SYSTEM_EVENT in self.session.response_statuses,2)
                # Revalidate selection after potentially lengthy connection.
                if self.selected().get('device')!=key or (self.selected().get('music') is True)!=music or (self.selected().get('calls') is True)!=calls or (self.selected().get('weather') is True)!=weather or (self.selected().get('notifications') is True)!=notifications or (self.selected().get('findphone') is True)!=findphone or (sms_fallback and not self.sms_fallback_allowed()) or (weather and not self.weather_allowed()):
                    self.close('paused');return
                if self.session.weather is not None:self.session.weather.event('link-connected')
                self.connections+=1
                self.connected_at=self.clock()
                self.connect_ms=int((self.connected_at-started)*1000)
                self.publish('connected')
            self.session.poll(.10 if calls else .25 if music or weather or notifications or findphone else .8)
            if self.connected_at is not None and self.clock()-self.connected_at>=30:self.failures=0
            self.publish('connected')
        except Exception as exc:
            code=str(exc) if isinstance(exc,ProtocolError) and str(exc) in ('media-bus-unavailable','link-lost','link-timeout','service-timeout','timeout','authentication','unsupported-protocol','busy-watch','registration-rejected','bad-frame','bad-transfer') else 'bluetooth-error'
            self.close('disconnected')
            self.failures+=1
            self.retry_at=self.clock()+min(300,5*2**min(6,self.failures-1))
            self.publish('retry-wait',code,retry_seconds=int(self.retry_at-self.clock()))
