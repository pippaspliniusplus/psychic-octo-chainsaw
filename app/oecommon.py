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

def validate(data):
    # Require activity evidence even when a file_id is missing.
    report=fit.inspect(data)
    if not report.whole:
        raise ValueError('damaged')
    if report.file_type==14:
        bloodpressure.decode_fit(data,report)
        return 'bpm'
    if health.is_snapshot(data,report):
        return 'snapshot'
    if wellness.is_wellness(report,data):
        return 'wellness'
    if report.file_type not in (4,None):
        raise ValueError({5:'workout',6:'course'}.get(report.file_type,'unsupported'))
    if not any(n in report.messages for n in (18,34)) or (
            report.file_type is None and any(n in report.messages for n in (26,31))):
        raise ValueError('unsupported')
    return 'activity'

def import_target(inbox,checksum,kind):
    """Route BP files to the private measurement inbox, not Activities."""
    folder=inbox/'BloodPressure' if kind=='bpm' else inbox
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
