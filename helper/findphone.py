# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded local audio alert for the selected watch's Find My Phone requests.
Wire facts: Gadgetbridge FindMyPhoneRequestMessage (5039, one duration byte),
FindMyPhoneCancelMessage (5040, empty), GarminCapability ordinal 8.
No volume/routing changes, MPRIS calls, remote file access or phone tracking.
"""
import math
import shutil
import struct
import subprocess
import tempfile
import time
from collections import Counter

REQUEST=5039
CANCEL=5040
CAPABILITY=8
MAX_SECONDS=30
RATE=16000

def alert_audio(seconds):
    # A non-musical alternating alert with silent gaps and short fades.
    # Limit digital peak to half scale; the phone controls actual volume.
    samples=bytearray()
    for i in range(RATE):
        pos=i/RATE
        freq=880 if pos<.22 else 1320 if .32<=pos<.54 else 0
        phase=pos if pos<.22 else pos-.32
        amplitude=min(1.,max(0.,phase/.015),max(0.,(.22-phase)/.015)) if freq else 0
        samples.extend(struct.pack('<h',int(15000*amplitude*math.sin(2*math.pi*freq*phase))))
    return bytes(samples)*seconds

def start_audio(seconds):
    executable=shutil.which('paplay')
    if not executable:raise FileNotFoundError('paplay')
    with tempfile.TemporaryFile() as raw:
        raw.write(alert_audio(seconds));raw.seek(0)
        return subprocess.Popen([executable,'--raw','--format=s16le','--rate='+str(RATE),
            '--channels=1','--property=media.role=alarm','--client-name=openExpress Find Phone'],
            stdin=raw,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

class FindPhone:
    def __init__(self,session,enabled,call_busy=lambda:False,clock=time.monotonic,start=start_audio):
        self.session=session;self.enabled=enabled;self.call_busy=call_busy
        self.clock=clock;self.start=start;self.process=None;self.deadline=0
        self.counts=Counter();self.peer=False;self.state='idle'
    def permitted(self):
        try:return bool(self.enabled() and not self.call_busy())
        except Exception:return False
    def capabilities(self,caps):
        self.peer=self.peer or bool(len(caps)>1 and caps[1]&1)
    def stop(self,state):
        p=self.process;self.process=None
        if p is not None:
            try:
                if p.poll() is None:p.terminate()
                try:p.wait(timeout=.1)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=.1)
            except (OSError,subprocess.TimeoutExpired):self.counts['findphone_audio_errors']+=1
        self.state=state
    def tick(self):
        if self.process is None:return
        if not self.permitted():
            self.stop('interrupted');self.counts['findphone_interrupted']+=1
        elif self.clock()>=self.deadline:
            self.stop('timeout');self.counts['findphone_timeouts']+=1
        else:
            code=self.process.poll()
            if code is not None:
                self.stop('audio-error' if code else 'completed')
                self.counts['findphone_audio_errors' if code else 'findphone_completed']+=1
    def handle(self,kind,payload,compact):
        if kind not in (REQUEST,CANCEL):return False
        self.peer=True
        self.counts['findphone_requests' if kind==REQUEST else 'findphone_cancels']+=1
        if len(payload)!=(1 if kind==REQUEST else 0):
            self.counts['findphone_invalid']+=1
            self.session.ack(kind,compact,status=5);return True
        if kind==CANCEL:
            self.stop('cancelled');self.session.ack(kind,compact);return True
        if not self.permitted():
            self.counts['findphone_refused']+=1
            self.session.ack(kind,compact,status=2);return True
        self.tick()
        if self.process is not None:
            # Retry acknowledged without prolonging or stacking audio.
            self.counts['findphone_duplicates']+=1
            self.session.ack(kind,compact);return True
        seconds=min(MAX_SECONDS,payload[0] or MAX_SECONDS)
        try:
            self.process=self.start(seconds)
            if self.process.poll() is not None:raise OSError('audio-exited')
        except Exception:
            self.stop('audio-error');self.counts['findphone_audio_errors']+=1
            self.session.ack(kind,compact,status=2);return True
        self.deadline=self.clock()+seconds
        self.state='playing';self.counts['findphone_started']+=1
        self.session.ack(kind,compact);return True
    def close(self):
        if self.process is not None:self.stop('interrupted');self.counts['findphone_interrupted']+=1
    def status(self):
        return dict(self.counts,findphone_peer=self.peer,findphone_state=self.state,
                    findphone_audio_available=bool(shutil.which('paplay')))
