# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded read-only discovery, confined to a selected Garmin volume."""
from pathlib import Path, PurePosixPath
import xmldevice

FOLDERS=('Activity','Activities','HSA','Monitor','Monitoring','Sleep','HRVStatus','Metrics','Device','Summary','MltSport','Totals','Records','Archive','History')
HISTORY={'activity','activities','archive','history','summary','mltsport','pendinghd'}
MAX_DIRS=512
MAX_DEPTH=8
MAX_ENTRIES=30000

def child(path,name):
    matches=[p for p in path.iterdir() if p.name.casefold()==name.casefold() and not p.is_symlink() and p.is_dir()]
    if len(matches)>1:raise RuntimeError('ambiguous')
    return matches[0] if matches else None

def declared_paths(dev):
    for entry in dev.files:
        if not entry.readable or entry.extension.casefold().lstrip('.')!='fit':continue
        raw=entry.path.replace('\\','/')
        p=PurePosixPath(raw)
        if p.is_absolute() or '..' in p.parts or ':' in raw or len(p.parts)>MAX_DEPTH:continue
        if p.parts:yield p.parts

def device_xml(base):
    for directory in (child(base,'Garmin'),base):
        if directory is None or directory.stat().st_dev!=base.stat().st_dev:continue
        for p in directory.iterdir():
            if p.name.casefold()!='garmindevice.xml' or p.is_symlink() or not p.is_file():continue
            if p.stat().st_dev!=base.stat().st_dev or p.stat().st_size>2**20:continue
            try:
                with p.open('rb') as src:raw=src.read(2**20+1)
                if len(raw)>2**20 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper() or b'\0' in raw:continue
                return xmldevice.parse(raw)
            except Exception:
                continue
    return None

def directories(root,recover=False):
    """Normal imports use known and XML-declared FIT paths. Verify recursively
    searches the selected Garmin directory only, never follows links or crosses
    filesystem boundaries. No arbitrary recursive walk of a host mount."""
    root=Path(root)
    if root.is_symlink() or not root.is_dir():return []
    dev=root.stat().st_dev
    result=[]
    visited=set()
    examined=0
    def safe(p):
        return p is not None and not p.is_symlink() and p.is_dir() and p.stat().st_dev==dev
    def visit(p,depth=0,walk=False):
        nonlocal examined
        if not safe(p) or p in visited:return
        if depth>MAX_DEPTH or len(visited)>=MAX_DIRS:raise RuntimeError('scan-limit')
        visited.add(p)
        result.append(p)
        if walk:
            for c in p.iterdir():
                examined+=1
                if examined>MAX_ENTRIES:raise RuntimeError('scan-limit')
                if safe(c):visit(c,depth+1,True)
        elif p.name.casefold() in HISTORY:
            for name in ('PendingHD','Archive','History','Activity','Activities','Summary','MltSport'):
                c=child(p,name)
                if safe(c):visit(c,depth+1)
    bases=[root,child(root,'Primary')]
    for base in bases:
        if not safe(base):continue
        garmin=child(base,'Garmin')
        for folder in (garmin,base):
            if not safe(folder):continue
            for name in FOLDERS:
                visit(child(folder,name),walk=recover and name.casefold() in HISTORY)
        xml=device_xml(base)
        if xml:
            for parts in declared_paths(xml):
                p=base
                for part in parts:
                    p=child(p,part)
                    if not safe(p):break
                else:visit(p,walk=recover)
        if recover and safe(garmin):
            # Visit all other device subtrees; prior visits may already have
            # included known folders. Verify intentionally includes FITs in
            # previously unknown subfolders but validates each payload.
            def extra(p,depth=0):
                nonlocal examined
                if not safe(p):return
                if depth>MAX_DEPTH:raise RuntimeError('scan-limit')
                if p not in visited:visit(p)
                for c in p.iterdir():
                    examined+=1
                    if examined>MAX_ENTRIES:raise RuntimeError('scan-limit')
                    if safe(c):extra(c,depth+1)
            extra(garmin)
    return result
