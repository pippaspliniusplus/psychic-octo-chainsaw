# SPDX-License-Identifier: GPL-3.0-or-later
"""GPX validation and explicit, short-lived USB transfer requests."""
import hashlib
import re
import time
import uuid
import xml.etree.ElementTree as ET
from oecommon import database,get,put,STALE

LIMIT=16*1024**2
MAX_FILES=4000
TTL=120
ACTIVE=('queued','running')
TOKEN=re.compile(r'[0-9a-f]{64}')

def inspect(raw):
    """Validate GPX 1.0/1.1 without changing its bytes or extensions."""
    if not 0<len(raw)<=LIMIT or b'\x00' in raw or re.search(br'<!\s*(DOCTYPE|ENTITY)',raw,re.I):
        raise ValueError('invalid-gpx')
    try:
        # Accept UTF-8 only; prevents alternate-encoding markup bypasses.
        raw.decode('utf-8-sig')
        root=ET.fromstring(raw)
        version=root.get('version')
        if version not in ('1.0','1.1'):
            raise ValueError('invalid-gpx')
        ns='{http://www.topografix.com/GPX/'+version.replace('.','/')+'}'
        if root.tag not in (ns+'gpx','gpx'):
            raise ValueError('invalid-gpx')
        prefix=ns if root.tag.startswith('{') else ''
        counts={key:len(root.findall(prefix+tag)) for key,tag in (('tracks','trk'),('routes','rte'),('waypoints','wpt'))}
        if not any(counts.values()):
            raise ValueError('invalid-gpx')
        # Coordinates must be finite and within GPX bounds.
        for tag in ('wpt','trkpt','rtept'):
            for point in root.iter(prefix+tag):
                lat,lon=float(point.attrib['lat']),float(point.attrib['lon'])
                if not (-90<=lat<=90 and -180<=lon<=180):
                    raise ValueError('invalid-gpx')
        return counts
    except (ET.ParseError,UnicodeError,KeyError,ValueError,TypeError,OverflowError) as exc:
        raise ValueError('invalid-gpx') from exc

def token(name,st):
    return hashlib.sha256(f'{name}\0{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'.encode()).hexdigest()

def status(db):
    result=get(db,'gpx_last',{})
    return dict(result, files=get(db,'gpx_files',[]), folder_error=get(db,'gpx_folder_error',False),
                online=0<=time.time()-get(db,'gpx_heartbeat',0)<STALE)

def request(root,action,device,file_token=''):
    if action not in ('pull','push') or (action=='push' and (not isinstance(file_token,str) or not TOKEN.fullmatch(file_token))):
        return dict(ok=False,error='invalid')
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        live=get(db,'live',{})
        state=status(db)
        if not state['online'] or live.get('transport')!='mass' or live.get('id')!=device or not device or not 0<=time.time()-live.get('heartbeat',0)<STALE:
            return dict(ok=False,error='offline')
        if state.get('code') in ACTIVE or live.get('code') in ('reading','importing') or get(db,'request'):
            return dict(ok=False,error='busy')
        if action=='push' and file_token not in [f['token'] for f in state['files']]:
            return dict(ok=False,error='changed')
        job=dict(id=uuid.uuid4().hex,action=action,device=device,bus=live['bus'],addr=live['addr'],
                 file_token=file_token,requested=time.time(),code='queued')
        put(db,'gpx_request',job)
        put(db,'gpx_last',job)
        return dict(ok=True,**job)

def reset(db):
    last=get(db,'gpx_last',{})
    if last.get('code') in ACTIVE:
        put(db,'gpx_last',dict(last,code='error',error='interrupted'))
    put(db,'gpx_request',None)

def claim(db,device):
    job=get(db,'gpx_request')
    put(db,'gpx_request',None)
    if not job:return None
    last=get(db,'gpx_last',{})
    if last.get('id')!=job.get('id') or last.get('code')!='queued':return None
    if not device or any(job[k]!=device.get('id' if k=='device' else k) for k in ('device','bus','addr')) or device.get('transport')!='mass' or not 0<=time.time()-job['requested']<TTL:
        put(db,'gpx_last',dict(job,code='error',error='disconnected'))
        return None
    job=dict(job,code='running')
    put(db,'gpx_last',job)
    return job

def finish(db,job,**values):
    if get(db,'gpx_last',{}).get('id')==job['id']:
        put(db,'gpx_last',dict(job,finished=time.time(),**values))


# Separate short-lived requests for the existing BLE helper. USB requests and
# the proven mass-storage path are intentionally unchanged.
BLE_MODES=('files','tracks','probe','handshake-ml-rx','handshake-ml-tx','handshake-legacy','observe-companion','catalog','active-catalog','link-connect','discover','discover-tracks')
DISCOVERY_MODES=('discover','discover-tracks')
BLE_BUSY=('connecting','reading','importing','gpx-running')

def ble_status(db):
    last=get(db,'gpx_ble_last',{})
    live=get(db,'ble_live',{})
    return dict(last,online=0<=time.time()-live.get('heartbeat',0)<STALE)

def ble_request(root,mode,device):
    if mode not in BLE_MODES or not isinstance(device,str) or (mode in DISCOVERY_MODES and device!='') or (mode not in DISCOVERY_MODES and not device):
        return dict(ok=False,error='invalid')
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        live=get(db,'ble_live',{})
        status=ble_status(db)
        if not status['online']:
            return dict(ok=False,error='offline')
        selected=next((x for x in live.get('devices',[]) if x.get('id')==device and x.get('gps')),None)
        if mode not in DISCOVERY_MODES and not selected:return dict(ok=False,error='not-paired')
        if status.get('code') in ACTIVE or live.get('code') in BLE_BUSY or get(db,'ble_request') or get(db,'export_request'):
            return dict(ok=False,error='busy')
        job=dict(id=uuid.uuid4().hex,mode=mode,device=device,requested=time.time(),code='queued')
        put(db,'gpx_ble_selection',None)
        put(db,'gpx_ble_request',job)
        put(db,'gpx_ble_last',job)
        return dict(ok=True,**job)

def ble_reset(db,error='interrupted'):
    last=get(db,'gpx_ble_last',{})
    if last.get('code') in ACTIVE:
        put(db,'gpx_ble_last',dict(last,code='error',error=error))
    put(db,'gpx_ble_request',None)
    put(db,'gpx_ble_selection',None)

def ble_claim(db,found):
    job=get(db,'gpx_ble_request')
    put(db,'gpx_ble_request',None)
    if not job:return None
    last=get(db,'gpx_ble_last',{})
    if last.get('id')!=job.get('id') or last.get('code')!='queued':return None
    if job.get('mode') not in BLE_MODES or (job.get('mode') in DISCOVERY_MODES and job.get('device')!='') or (job.get('mode') not in DISCOVERY_MODES and (job.get('device') not in found or not found[job['device']].get('gps'))) or not 0<=time.time()-job['requested']<TTL:
        put(db,'gpx_ble_last',dict(job,code='error',error='not-paired'))
        return None
    job=dict(job,code='running')
    put(db,'gpx_ble_last',job)
    return job

def ble_update(db,job,**values):
    last=get(db,'gpx_ble_last',{})
    if last.get('id')==job['id']:
        put(db,'gpx_ble_last',dict(last,**values))


def ble_select(root,job_id,device):
    """Explicit selection from this live scan, never a free-form address."""
    if not isinstance(job_id,str) or not isinstance(device,str):return dict(ok=False,error='invalid')
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        last=ble_status(db)
        if not last['online'] or last.get('id')!=job_id or last.get('mode') not in DISCOVERY_MODES or last.get('code')!='running' or last.get('stage')!='discovering-gpsmap':
            return dict(ok=False,error='discovery-expired')
        if get(db,'gpx_ble_selection'):return dict(ok=False,error='busy')
        importing=last.get('mode')=='discover-tracks'
        if device!='finish' and (last.get('target_wait') or not any(d['id']==device and not d.get('blocked') and ((importing and d.get('paired')) or (d.get('fresh') and not d.get('paired'))) for d in last.get('discovered',[]))):
            return dict(ok=False,error='pair-device-changed')
        put(db,'gpx_ble_selection',dict(job=job_id,device=device,requested=time.time()))
        return dict(ok=True)

def ble_take_selection(db,job):
    selection=get(db,'gpx_ble_selection')
    put(db,'gpx_ble_selection',None)
    if not selection or selection.get('job')!=job['id'] or not 0<=time.time()-selection.get('requested',0)<15:
        return None
    return selection.get('device')
