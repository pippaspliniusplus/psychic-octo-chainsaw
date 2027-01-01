#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy private app data into a new private verified backup; never migrate or overwrite it."""
import datetime as dt
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing

SERVICES=('openexpress-mtp.service','openexpress-ble.service','openexpress-report.service')

def hashes(root):
    result=[]
    for p in sorted(root.rglob('*')):
        if p.is_symlink() or not (p.is_dir() or p.is_file()): raise ValueError('Backup refuses symbolic links and special files')
        if p.is_file():
            if any(c in p.name for c in ('\n','\r','\\')): raise ValueError('Unsafe backup filename')
            with p.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
            result.append((p.relative_to(root).as_posix(),digest))
    return result

def backup(source,parent):
    if not source.is_dir() or source.is_symlink(): raise ValueError('Private app data directory missing or unsafe')
    if parent.is_symlink(): raise ValueError('Backup parent is a symlink')
    parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    if parent.stat().st_mode & 0o077: raise ValueError('Backup parent must be private (chmod 700)')
    before=hashes(source)
    target=Path(tempfile.mkdtemp(prefix=dt.datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=parent))
    try:
        dest=target/'data';shutil.copytree(source,dest,symlinks=True)
        if before!=hashes(source) or before!=hashes(dest): raise ValueError('Source changed during backup; stop app and helpers and retry')
        db=dest/'openexpress.sqlite'
        if db.exists():
            # SQLite checks a copied database, not the live source. Opening
            # may checkpoint the copied WAL, so record final backup hashes.
            with closing(sqlite3.connect(db)) as conn:
                if conn.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise ValueError('SQLite integrity check failed')
        for p in dest.rglob('*'):
            os.chmod(p,0o700 if p.is_dir() else 0o600)
        os.chmod(dest,0o700)
        (target/'SHA256SUMS').write_text(''.join(f'{digest}  data/{path}\n' for path,digest in hashes(dest)))
        os.chmod(target/'SHA256SUMS',0o600)
    except BaseException:
        shutil.rmtree(target);raise
    return target

def main():
    if os.getuid()==0: raise SystemExit('Do not run with sudo.')
    # Require a functioning user service manager; unknown is not proof of stopped.
    subprocess.run(['systemctl','--user','show-environment'],check=True,stdout=subprocess.DEVNULL)
    for service in SERVICES:
        state=subprocess.check_output(['systemctl','--user','show','-p','ActiveState','--value',service],text=True).strip()
        if state!='inactive': raise SystemExit(f'Stop {service} first (state: {state}).')
    if input('Close openExpress first. Private backup includes health data and settings. Type BACKUP: ')!='BACKUP': raise SystemExit('Cancelled.')
    print('Private backup:',backup(Path.home()/'.local/share/openexpress.private',Path.home()/'.local/share/openexpress-backups'))

if __name__=='__main__': main()
