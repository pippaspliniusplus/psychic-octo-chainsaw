# SPDX-License-Identifier: GPL-3.0-or-later
"""One companion lease, suspended before other Bluetooth work."""
import time
from collections import Counter
from companion import CompanionSession,Mpris
from gfdi import ProtocolError,SYSTEM_EVENT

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
        self.retry_at=0
        self.failures=0
        self.connections=0
        self.connected_at=None
        self.last_heartbeat=-100
        self.last_status=None
        self.bus_unavailable=False
        self.last_session={}
        self.totals=Counter()
        self.attempts=0
        self.disconnects=0
        self.last_error=None
        self.connect_ms=None
        self.last_metadata_ms=None
        self.media=None

    def publish(self,state,error=None,**extra):
        data=dict(state=state,connections=self.connections,connection_attempts=self.attempts,
                  disconnects=self.disconnects,consecutive_failures=self.failures,music_enabled=self.music,**extra)
        if error:self.last_error=error;data['error']=error
        if self.last_error:data['last_error']=self.last_error
        if self.connect_ms is not None:data['connect_ms']=self.connect_ms
        if self.session:self.last_session=self.session.status()
        if 'first_metadata_ms' in self.last_session:self.last_metadata_ms=self.last_session['first_metadata_ms']
        if self.last_metadata_ms is not None:data['first_metadata_ms']=self.last_metadata_ms
        data.update(self.totals+Counter({k:v for k,v in self.last_session.items() if type(v) is int and k!='first_metadata_ms'}))
        # Live booleans indicate availability, not previously cached state.
        data['music_peer']=bool(self.session and self.last_session.get('music_peer'))
        data['player_available']=bool(self.session and self.last_session.get('player_available'))
        for key in ('duration_available','position_available','position_advancing','position_nanoseconds','position_unit_pending'):
            data[key]=bool(self.session and self.last_session.get(key))
        self.last_status=data
        self.report(data)

    def close(self,state='paused'):
        # Release only this client's subscription and link lease.
        ctx=self.ctx
        self.ctx=None
        if ctx is not None:
            try:ctx.__exit__(None,None,None)
            except Exception:pass
        if self.session:
            self.session.close()
            st=self.session.status()
            self.totals.update({k:v for k,v in st.items() if type(v) is int and k!='first_metadata_ms'})
            if 'first_metadata_ms' in st:self.last_metadata_ms=st['first_metadata_ms']
        elif self.media is not None:self.media.close()
        if self.connected_at is not None:self.disconnects+=1
        self.session=None
        self.media=None
        self.last_session={}
        self.connected_at=None
        self.publish(state)

    def allowed(self):
        config=self.selected()
        return bool(config.get('device')==self.key and config.get('music') is True)

    def heartbeat(self):
        now=self.clock()
        if now-self.last_heartbeat>=2:
            self.last_heartbeat=now
            if self.last_status is not None:self.report(self.last_status)

    def step(self,bluez,found,config):
        key=config.get('device')
        music=config.get('music') is True
        if key!=self.key or music!=self.music:
            if self.ctx is not None:self.close('paused')
            self.key,self.music=key,music
            self.last_session={}
            self.retry_at=0;self.failures=0
        if not key:
            if self.ctx is not None:self.close('disabled')
            elif self.last_status is None or self.last_status.get('state')!='disabled' or self.last_status.get('music_enabled')!=self.music:self.publish('disabled')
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
                self.session=CompanionSession(transport,cid,media=media,enabled=self.allowed)
                self.session.initialize(query_types=False)
                self.session.refresh_media()
                # Documented SYNC_READY only, as used in the ordinary active
                # session. Never send PAIR_COMPLETE/SYNC_COMPLETE or archive.
                self.session.send(SYSTEM_EVENT,b'\x08\x00')
                self.session.wait_for(lambda:SYSTEM_EVENT in self.session.response_statuses,2)
                # Revalidate selection after potentially lengthy connection.
                if self.selected().get('device')!=key or (self.selected().get('music') is True)!=music:
                    self.close('paused');return
                self.connections+=1
                self.connected_at=self.clock()
                self.connect_ms=int((self.connected_at-started)*1000)
                self.publish('connected')
            self.session.poll(.25 if music else .8)
            if self.connected_at is not None and self.clock()-self.connected_at>=30:self.failures=0
            self.publish('connected')
        except Exception as exc:
            code=str(exc) if isinstance(exc,ProtocolError) and str(exc) in ('media-bus-unavailable','link-lost','link-timeout','service-timeout','timeout','authentication','unsupported-protocol','busy-watch','registration-rejected','bad-frame','bad-transfer') else 'bluetooth-error'
            self.close('disconnected')
            self.failures+=1
            self.retry_at=self.clock()+min(300,5*2**min(6,self.failures-1))
            self.publish('retry-wait',code,retry_seconds=int(self.retry_at-self.clock()))
