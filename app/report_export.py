# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit PDF request queue and safe local export to the Downloads directory."""
import datetime as dt
import os
from pathlib import Path
import re
import tempfile
import time
import uuid
from oecommon import database,get,put

MODES=('day','week','month','year')
HEARTBEAT=30
REQUEST_TTL=180
RUN_LIMIT=600

def valid(mode,anchor,german):
    if mode not in MODES or type(german) is not bool or not isinstance(anchor,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',anchor):
        return False
    try:return 1989<=dt.date.fromisoformat(anchor).year<=2199
    except ValueError:return False

def status(db,now=None):
    now=time.time() if now is None else now
    last=get(db,'pdf_last',{})
    if not isinstance(last,dict):last={}
    online=0<=now-get(db,'pdf_heartbeat',0)<HEARTBEAT
    # Running jobs can take longer than a heartbeat; do not allow overlapping
    # jobs or claim the worker is disconnected while a long export is running.
    if last.get('code') in ('queued','running'):
        max_age=RUN_LIMIT if last['code']=='running' else REQUEST_TTL
        if not 0<=now-last.get('requested',0)<max_age:
            last=dict(last,code='error',error='expired')
    return dict(last,online=online)

def request(root,mode,anchor,german,now=None):
    if not valid(mode,anchor,german):return dict(ok=False,error='invalid')
    now=time.time() if now is None else now
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        state=status(db,now)
        if state.get('code') in ('queued','running'):return dict(ok=False,error='busy')
        if not state['online']:return dict(ok=False,error='offline')
        job=dict(id=uuid.uuid4().hex,mode=mode,anchor=anchor,german=german,requested=now,code='queued')
        put(db,'pdf_request',job)
        put(db,'pdf_last',job)
        return dict(ok=True,**job)

def reset(root,now=None):
    """Do not replay personal-data exports on a restarted worker."""
    now=time.time() if now is None else now
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        last=get(db,'pdf_last',{})
        if last.get('code') in ('queued','running'):
            put(db,'pdf_last',dict(last,code='error',error='interrupted'))
        put(db,'pdf_request',None)
        put(db,'pdf_heartbeat',now)

def claim(root,now=None):
    now=time.time() if now is None else now
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        put(db,'pdf_heartbeat',now)
        job=get(db,'pdf_request')
        if not job:return None
        put(db,'pdf_request',None)
        last=get(db,'pdf_last',{})
        if not isinstance(job,dict) or job.get('id')!=last.get('id') or last.get('code')!='queued':
            return None
        if not valid(job.get('mode'),job.get('anchor'),job.get('german')) or not 0<=now-job.get('requested',0)<REQUEST_TTL:
            put(db,'pdf_last',dict(last,code='error',error='expired'))
            return None
        job=dict(job,code='running')
        put(db,'pdf_last',job)
        return job

def publish(downloads,mode,start,end,raw):
    """Write privately, then atomically link into place. Never overwrite a file."""
    if not valid(mode,start,False) or not valid(mode,end,False) or start>end:
        raise ValueError('invalid period')
    if not raw.startswith(b'%PDF-') or len(raw)>32*1024**2:raise ValueError('invalid PDF')
    downloads=Path(downloads);target=downloads/'openExpress-UT'/'HealthReports'
    for folder in (downloads,downloads/'openExpress-UT',target):
        if folder.is_symlink():raise ValueError('invalid export directory')
        folder.mkdir(mode=0o700,exist_ok=True)
        if not folder.is_dir() or folder.is_symlink():raise ValueError('invalid export directory')
    stem=f'openExpress-health-{mode}-{start}'+('' if start==end else f'_{end}')
    # Temp file is 0600; no user input is used as a path or a command.
    with tempfile.NamedTemporaryFile(dir=target,prefix='.pdf-',suffix='.tmp') as temp:
        temp.write(raw);temp.flush();os.fsync(temp.fileno())
        for i in range(1,1000):
            dest=target/(stem+('' if i==1 else f'-{i}')+'.pdf')
            try:os.link(temp.name,dest)
            except FileExistsError:continue
            return str(dest.relative_to(downloads))
    raise OSError('too many report files')

def process(root,downloads,build,now=None):
    """Consume one explicitly requested job; build returns (bytes,start,end)."""
    job=claim(root,now)
    if not job:return None
    outcome=dict(job)
    try:
        raw,start,end=build(job['mode'],job['anchor'],job['german'])
        path=publish(downloads,job['mode'],start,end,raw)
        outcome.update(code='done',file=path,start=start,end=end)
    except Exception as exc:
        # Never put measurement values or paths from traceback into logs/status.
        outcome.update(code='error',error='write' if isinstance(exc,OSError) else 'generate')
    outcome['finished']=time.time()
    with database(root) as db:
        db.execute('BEGIN IMMEDIATE')
        if get(db,'pdf_last',{}).get('id')==job['id']:
            put(db,'pdf_last',outcome)
        put(db,'pdf_heartbeat',time.time())
    return outcome
