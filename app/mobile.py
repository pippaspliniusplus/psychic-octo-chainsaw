# SPDX-License-Identifier: GPL-3.0-or-later
import datetime as dt
import json
import shutil
import sys
import time
from pathlib import Path
import fit
import xmldevice
from oecommon import DATA,LIMIT,STALE,database,get,put,digest,validate,read,reason

INBOX=DATA/'inbox'

def child(folder,name):
    return next((p for p in folder.iterdir() if p.name.lower()==name and not p.is_symlink()),None)

def directories(root,notes):
    for base in (root,child(root,'garmin')):
        if not base or not base.is_dir():
            continue
        yield base
        xml=child(base,'garmindevice.xml')
        if xml:
            try:
                raw=read(xml,2**20)
                if b'<!DOCTYPE' in raw.upper() or b'\x00' in raw:
                    raise ValueError()
                dev=xmldevice.parse(raw)
                notes.append(f'{dev.description[:80]} · {dev.software_version_str}')
            except Exception:
                notes.append('GarminDevice.xml ?')
        activity=child(base,'activity')
        if activity and activity.is_dir():
            yield activity

def cached(db,path):
    st=path.stat()
    signature=f'{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'
    key=str(path.absolute())
    hit=db.execute('SELECT result FROM cache WHERE path=? AND signature=?',(key,signature)).fetchone()
    if hit:
        return json.loads(hit[0])
    try:
        data=read(path)
        validate(data)
        s=fit.summary(data)
        if s.state!=fit.FileState.WHOLE:
            raise ValueError('damaged')
        result=dict(id=digest(data),stamp=s.start or s.created or 0,sport=s.sport,
                    metres=s.distance,seconds=s.timer_time,up=s.ascent)
    except OSError:
        raise
    except Exception as exc:
        result=dict(error=reason(exc))
    db.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?)',(key,signature,json.dumps(result)))
    db.commit()
    return result

def scan(folder=None):
    INBOX.mkdir(mode=0o700,parents=True,exist_ok=True)
    roots=[Path(folder)] if folder else [INBOX]
    notes,rows,issues,seen,paths=[],[],[],set(),set()
    if not folder and __name__=='__main__':
        for parent in ('/media','/run/media'):
            base=Path(parent)/Path.home().name
            if base.is_dir():
                roots.extend(p for p in base.glob('*') if p.is_dir() and not p.is_symlink())
    with database(INBOX.parent) as db:
        for root in roots:
            try:
                for directory in directories(root,notes):
                    for path in directory.iterdir():
                        if path.suffix.lower()!='.fit' or path.is_symlink():
                            continue
                        paths.add(str(path.absolute()))
                        try:
                            row=cached(db,path)
                        except OSError:
                            row={'error':'unreadable'}
                        if 'error' in row:
                            issues.append(dict(file=path.name,code=row['error']))
                            continue
                        if row['id'] in seen:
                            continue
                        seen.add(row['id'])
                        stamp=row['stamp']
                        title=dt.datetime.fromtimestamp(stamp).strftime('%d.%m.%Y · %H:%M') if stamp else path.name
                        parts=[]
                        if row['metres'] is not None:
                            parts.append(f"{row['metres']/1000:.2f} km")
                        if row['seconds'] is not None:
                            parts.append(str(dt.timedelta(seconds=int(row['seconds']))))
                        if row['up'] is not None:
                            parts.append(f"↑ {row['up']} m")
                        rows.append(dict(row,title=title,file=path.name,detail='   '.join(parts)))
            except OSError:
                issues.append(dict(file=root.name,code='unreadable'))
        if not folder and __name__!='__main__':
            stale=[(p,) for p, in db.execute('SELECT path FROM cache') if p not in paths]
            db.executemany('DELETE FROM cache WHERE path=?',stale)
    rows.sort(key=lambda i:i['stamp'],reverse=True)
    today=dt.date.today()
    monday=dt.datetime.combine(today-dt.timedelta(days=today.weekday()),dt.time()).timestamp()
    week=[r for r in rows if monday<=r['stamp']<=time.time()]
    return dict(rows=rows,issues=issues,notes=notes,status='\n'.join(notes+[x['file'] for x in issues[:5]]),
                week=[len(week),sum(r['metres'] or 0 for r in week),sum(r['seconds'] or 0 for r in week)])

def details(activity):
    with database() as db:
        for path,result in db.execute('SELECT path,result FROM cache'):
            if json.loads(result).get('id')!=activity:
                continue
            p=Path(path)
            if not p.resolve().is_relative_to(INBOX.resolve()):
                continue
            try:
                data=read(p)
                if digest(data)!=activity:
                    continue
                a=fit.activity_data(data)
                if a.state!=fit.FileState.WHOLE:
                    continue
                values={k:v for k,v in vars(a).items() if isinstance(v,(float,int))}
                gps=[s for s in a.samples if s.latitude is not None and s.longitude is not None]
                if gps:
                    values['gps']=[f'{s.latitude:.5f}, {s.longitude:.5f}' for s in (gps[0],gps[-1])]
                values['laps']=[vars(l) for l in a.laps]
                values['zones']=list(a.zones.times) if a.zones else []
                values['bounds']=list(a.zones.bounds) if a.zones else []
                return values
            except Exception:
                continue
    return {'error':True}

def state():
    with database() as db:
        live=get(db,'live',{})
        if time.time()-live.get('heartbeat',0)>STALE:
            live={'code':'offline'}
        for key in ('heartbeat','progress','issues'):
            live.pop(key,None)
        return dict(live=live,prefs=get(db,'prefs',{}),
                    trusted=[dict(id=i,label=l) for i,l in db.execute('SELECT id,label FROM devices WHERE trusted=1')],
                    free=round(shutil.disk_usage(DATA).free/2**30,2),
                    revision=get(db,'revision',0),last=get(db,'last',{}))

def change(key,value):
    with database() as db:
        if key in ('dark','imperial','de'):
            prefs=get(db,'prefs',{})
            prefs[key]=bool(value)
            put(db,'prefs',prefs)
        elif key=='forget':
            db.execute('UPDATE devices SET trusted=0 WHERE id=?',(value,))
        else:
            live=get(db,'live',{})
            if not value or value!=live.get('id') or time.time()-live.get('heartbeat',0)>STALE:
                return False
            if key=='trust' and live.get('stable'):
                db.execute('UPDATE devices SET trusted=1 WHERE id=?',(value,))
            elif key in ('sync','verify'):
                put(db,'request',[value,key])
            else:
                return False
    return True

if __name__=='__main__':
    print(json.dumps(scan(*sys.argv[1:]),indent=2))
