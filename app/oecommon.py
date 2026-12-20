# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager, closing
from pathlib import Path
import fit

DATA = Path.home()/'.local/share/openexpress.private'
LIMIT = 16*1024**2
STALE = 25
SCHEMA = """
CREATE TABLE IF NOT EXISTS cache(path TEXT PRIMARY KEY, signature TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS transfers(device TEXT, source TEXT, signature TEXT,
 digest TEXT, imported REAL, PRIMARY KEY(device, source));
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

def digest(data):
    return hashlib.sha256(data).hexdigest()

def validate(data):
    # Require activity evidence even when a file_id is missing.
    report=fit.inspect(data)
    if not report.whole:
        raise ValueError('damaged')
    if report.file_type not in (4,None):
        raise ValueError({5:'workout',6:'course'}.get(report.file_type,'unsupported'))
    if not any(n in report.messages for n in (18,34)) or (
            report.file_type is None and any(n in report.messages for n in (26,31))):
        raise ValueError('unsupported')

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
