# SPDX-License-Identifier: GPL-3.0-or-later
"""Persistent USB request lifecycle, independent of the last completed import."""
import time
import uuid
from oecommon import device_group,get,put,STALE

BUILD='0.52.10'
TTL=120
ACTIVE=('queued','running')
PROGRESS=('phase','backend','count','total','added','error_class','errno','exit_code')
ERRORS=frozenset(('storage','ambiguous','folder','missing-mtp','direct-64bit',
                  'mass-no-block','mass-mount-required','mass-mount-failed','mass-unreadable',
                  'disconnected','mtp-no-device','mtp-open-failed','mtp-storage-failed',
                  'scan-limit','timeout','error','worker-exit','no-result','interrupted',
                  'request-expired','device-changed','helper-outdated','helper-offline'))

def make(device,mode,now=None):
    now=time.time() if now is None else now
    return dict(token=uuid.uuid4().hex,device=device['id'],bus=device.get('bus'),
                addr=device.get('addr'),group=device_group(device.get('model')),
                transport=device.get('transport'),mode=mode,requested=int(now),code='queued')

def enqueue(db,device,mode):
    job=make(device,mode)
    # First two fields retain the legacy queue format for upgrade compatibility.
    put(db,'request',[job['device'],mode,job['token']])
    put(db,'usb_attempt',job)
    return job

def finish(db,job,code,error=None,**extra):
    if get(db,'usb_attempt',{}).get('token')!=job['token']:
        return
    row=get(db,'usb_attempt',{})
    row.update(extra,code=code,finished=int(time.time()))
    if error:row['error']=error if error in ERRORS else 'error'
    put(db,'usb_attempt',row)

def reset(db):
    job=get(db,'usb_attempt',{})
    if job.get('code')=='running':
        result=get(db,'last',{})
        if result.get('attempt_token')==job['token']:
            finish(db,job,'done',finished_import=result.get('finished'),phase='complete',
                   count=result.get('count',0),total=result.get('total',0),added=result.get('added',0))
        else:
            finish(db,job,'failed','interrupted')
    # A queued job is left intact; a previous helper may have consumed it.

def claim(db,device,found_count,now=None):
    """Claim the exact attachment under the same DB lock as the live-state update."""
    now=time.time() if now is None else now
    request=get(db,'request')
    job=get(db,'usb_attempt',{})
    if not request:
        if job.get('code')=='queued':finish(db,job,'failed','interrupted')
        return None
    if not isinstance(request,list) or len(request)<2 or request[1] not in ('sync','verify'):
        put(db,'request',None)
        return None
    if len(request)==2:  # Pending legacy app request, never switch to a different device.
        if not device or device['id']!=request[0]:
            job=make(dict(id=request[0]),request[1])
            put(db,'usb_attempt',job)
            put(db,'request',None)
            finish(db,job,'failed','ambiguous' if found_count>1 else 'device-changed' if device else 'disconnected')
            return None
        job=enqueue(db,device,request[1])
    elif job.get('token')!=request[2] or job.get('code')!='queued':
        put(db,'request',None)
        return None
    error=None
    if not 0<=now-job['requested']<TTL:error='request-expired'
    elif found_count>1:error='ambiguous'
    elif device and any(job[k]!=device.get('id' if k=='device' else k) for k in ('device','bus','addr')):
        error='device-changed'
    if error:
        put(db,'request',None)
        finish(db,job,'failed',error)
        return None
    if not device: # Allow a brief enumeration gap; never queue indefinitely.
        return None
    put(db,'request',None)
    return start(db,job,now)

def start(db,job,now=None):
    job=dict(job,code='running',started=int(time.time() if now is None else now),helper_build=BUILD,phase='detecting')
    put(db,'usb_attempt',job)
    return job

def status(db,now=None):
    """Expose old helper / lost-service cases even when no helper can update the DB."""
    now=time.time() if now is None else now
    job=get(db,'usb_attempt',{}).copy()
    live=get(db,'live',{})
    if job.get('code')=='running':
        result=get(db,'last',{})
        if result.get('attempt_token')==job['token']:
            return dict(job,code='done',phase='complete',finished=result['finished'],
                        finished_import=result['finished'],count=result.get('count',0),
                        total=result.get('total',0),added=result.get('added',0))
    if job.get('code') in ACTIVE:
        if now-live.get('heartbeat',0)>STALE:
            job.update(code='failed',error='helper-offline')
        elif live.get('helper_build')!=BUILD:
            job.update(code='failed',error='helper-outdated')
        elif job.get('code')=='queued' and now-job.get('requested',0)>=TTL:
            job.update(code='failed',error='request-expired')
    return job
