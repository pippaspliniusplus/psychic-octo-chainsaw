# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
import sqlite3
import time
import re
from contextlib import contextmanager, closing
from pathlib import Path
import fit
import health
import wellness
import bloodpressure
import fitarchive

DATA = Path.home()/'.local/share/openexpress.private'
LIMIT = 16*1024**2
STALE = 25
SCHEMA = """
CREATE TABLE IF NOT EXISTS cache(path TEXT PRIMARY KEY, signature TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS wellness_cache(path TEXT PRIMARY KEY, signature TEXT,
 first_stamp INTEGER, last_stamp INTEGER, content TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS wellness_span ON wellness_cache(first_stamp,last_stamp);
CREATE TABLE IF NOT EXISTS scale_cache(path TEXT PRIMARY KEY, signature TEXT,
 summary TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bpm_cache(path TEXT PRIMARY KEY, signature TEXT,
 summary TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS manual_measurements(
 id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('scale','bpm','pulse')),
 recorded TEXT NOT NULL, values_json TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0,
 UNIQUE(kind,recorded,values_json));
CREATE INDEX IF NOT EXISTS manual_recorded ON manual_measurements(recorded);
CREATE INDEX IF NOT EXISTS manual_kind_recorded ON manual_measurements(kind,recorded);
CREATE TABLE IF NOT EXISTS transfers(device TEXT, source TEXT, signature TEXT,
 digest TEXT, imported REAL, PRIMARY KEY(device, source));
CREATE TABLE IF NOT EXISTS wellness_updates(digest TEXT PRIMARY KEY, refreshed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS explore_checkpoint(
 device TEXT NOT NULL, line TEXT NOT NULL, attempts INTEGER NOT NULL,
 state TEXT NOT NULL, reason TEXT NOT NULL, checksum TEXT, version TEXT NOT NULL,
 PRIMARY KEY(device,line));
CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, label TEXT, trusted INTEGER DEFAULT 0);
"""

@contextmanager
def database(root=DATA):
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/'openexpress.sqlite',timeout=10)) as db:
        db.executescript(SCHEMA)
        with db:
            yield db

def get(db,key,default=None):
    row=db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default

def put(db,key,value):
    db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,json.dumps(value)))

def device_group(name='',gps=False):
    """Classify Garmin hardware without requiring or changing its bond."""
    model=str(name or '').casefold()
    if gps or 'gpsmap' in model:
        return 'gps'
    if re.search(r'index\s*bpm|blood\s*pressure', model):
        return 'bpm'
    if re.search(r'\bindex\b|\bscale\b', model):
        return 'scale'
    return 'watch'

def fit_sync_device(device):
    return not device.get('gps') and (device.get('group') or device_group(device.get('model_name') or device.get('name'))) in ('watch','bpm')

def digest(data):
    return hashlib.sha256(data).hexdigest()

ACTIVITY_TYPES=frozenset((4,20,33))

def validate(data,report=None):
    # Require activity evidence even when a file_id is missing.
    report=report or fit.inspect(data)
    if not report.whole:
        raise ValueError('damaged')
    if report.file_type==14:
        bloodpressure.decode_fit(data,report)
        return 'bpm'
    if health.is_snapshot(data,report):
        return 'snapshot'
    if wellness.is_wellness(report,data):
        return 'wellness'
    other=fitarchive.kind(report)
    if other:return other
    if report.file_type not in ACTIVITY_TYPES|{None}:
        raise ValueError({5:'workout',6:'course'}.get(report.file_type,'unsupported'))
    if not any(n in report.messages for n in (18,34)) or (
            report.file_type is None and any(n in report.messages for n in (26,31))):
        raise ValueError('unsupported')
    # A summary/multisport container is not automatically a workout.
    # Require a dated session with an actual recorded duration and sport.
    if report.file_type in (20,33):
        if any(n in report.messages for n in (26,31)) or not any(
            isinstance(v.get(2),int) and v[2]>0 and
            isinstance(v.get(8),int) and v[8]>0 and
            isinstance(v.get(5),int) and v[5]!=health.SNAPSHOT_SPORT
            for _,v in fit.iter_messages(data,wanted=(18,))):
            raise ValueError('unsupported')
    return 'activity'

def fit_metadata(data,report=None):
    """Safe diagnostic structure: no coordinates, timestamps or measurements."""
    report=report or fit.inspect(data)
    ids=sorted(report.messages)
    return dict(fit_type=report.file_type,fit_bytes=report.size,
                fit_messages=ids[:32],fit_message_count=len(ids),
                fit_integrity=('valid' if report.whole else
                    report.not_whole.problem.name.lower() if report.not_whole else 'decode-error'))

def import_folders(inbox):
    return (inbox,inbox/'BloodPressure',inbox/'FitArchive')

def import_target(inbox,checksum,kind):
    """Route BP files to the private measurement inbox, not Activities."""
    folder=inbox/('BloodPressure' if kind=='bpm' else 'FitArchive') if kind in ('bpm','metrics','auxiliary') else inbox
    if inbox.is_symlink() or folder.is_symlink():
        raise ValueError('unsupported')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    return folder/(checksum+'.fit')

def read(path,limit=LIMIT):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:
        raise ValueError('size')
    with path.open('rb') as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError('size')
    return data

def reason(exc):
    code=str(exc)
    return code if code in ('damaged','course','workout','unsupported','size','transfer') else 'unreadable'
