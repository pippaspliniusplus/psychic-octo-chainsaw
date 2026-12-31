# SPDX-License-Identifier: GPL-3.0-or-later
import datetime as dt
import json
import re
import shutil
import sys
import time
from pathlib import Path
import fit
import health
import wellness
import insights
import sports
import scale
import bloodpressure
import manual
import report_export
import diagnostics
import usb_jobs
import fitarchive
import gpx
import xmldevice
from oecommon import DATA,LIMIT,STALE,database,get,put,digest,validate,read,reason,fit_sync_device,device_group

INBOX=DATA/'inbox'

def measurement_spec(kind):
    if kind=='scale':
        return 'Scale',scale,'scale_cache','scale_includes','scale-v2'
    if kind=='bpm':
        return 'BloodPressure',bloodpressure,'bpm_cache','bpm_includes','bpm-v1'
    raise ValueError('unsupported')

def measurement_folder(kind):
    folder,_,_,_,_=measurement_spec(kind)
    path=INBOX/folder
    INBOX.mkdir(mode=0o700,parents=True,exist_ok=True)
    if INBOX.is_symlink():
        raise ValueError('unsupported')
    path.mkdir(mode=0o700,exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError('unsupported')
    return path

def measurement_file(kind,name):
    _,parser,_,_,_=measurement_spec(kind)
    if not isinstance(name,str) or Path(name).name!=name or name in ('.','..'):
        raise ValueError('unsupported')
    path=measurement_folder(kind)/name
    if path.suffix.lower() not in ('.fit','.csv'):
        raise ValueError('unsupported')
    data=read(path,4*1024**2)
    return parser.decode_fit(data) if path.suffix.lower()=='.fit' else parser.decode_csv(data)

def measurement_signature(st,kind):
    _,_,_,_,version=measurement_spec(kind)
    return f'{version}:{time.tzname}:{time.timezone}:{time.altzone}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'

def cache_measurement_file(db,path,kind):
    _,parser,table,_,_=measurement_spec(kind)
    key=str(path.absolute())
    sig=measurement_signature(path.stat(),kind)
    hit=db.execute(f'SELECT summary FROM {table} WHERE path=? AND signature=?',(key,sig)).fetchone()
    if hit:
        return json.loads(hit[0])
    try:
        data=read(path,4*1024**2)
        profiles,rejected=parser.decode_fit(data) if path.suffix.lower()=='.fit' else parser.decode_csv(data)
        file_id=digest(data)
        sources=[]
        for profile,rows in profiles.items():
            ordered=parser.history(rows)
            sources.append(dict(file=path.name,profile=profile,id=file_id+':'+profile,
                count=len(ordered),latest=scale.recording_time(ordered[0]).isoformat(timespec='minutes')))
        summary=dict(sources=sources,rejected=rejected)
        content=dict(profiles)
    except (OSError,ValueError,TypeError):
        summary=dict(error='unsupported')
        content={}
    db.execute(f'INSERT OR REPLACE INTO {table} VALUES(?,?,?,?)',
               (key,sig,json.dumps(summary,separators=(',',':')),json.dumps(content,separators=(',',':'))))
    return summary

def index_measurements(db,kind):
    """Cache source metadata; deduplicate exact file copies by content ID.
    Selection is tied to file bytes and a file-local user profile, not a path.
    A replaced or newly imported report will never silently join a history.
    """
    _,_,table,selection,_=measurement_spec(kind)
    sources=[];issues=[];paths=set();seen=set()
    file_limit=2048 if kind=="bpm" else 64
    source_limit=4096 if kind=="bpm" else 256
    try:
        candidates=sorted(p for p in measurement_folder(kind).iterdir()
                    if p.suffix.lower() in ('.fit','.csv') and not p.is_symlink())
        for path in candidates[:file_limit]:
            paths.add(str(path.absolute()))
            try:
                summary=cache_measurement_file(db,path,kind)
                if 'error' in summary:
                    issues.append(dict(file=path.name,code=summary['error']))
                    continue
                for source in summary['sources']:
                    if source['id'] not in seen:
                        seen.add(source['id'])
                        sources.append(source)
                if summary['rejected']:
                    issues.append(dict(file=path.name,code='skipped',count=summary['rejected']))
            except (OSError,ValueError,TypeError):
                issues.append(dict(file=path.name,code='unsupported'))
            if len(sources)>source_limit:
                issues.append(dict(file='',code='limit'))
                break
        if len(candidates)>file_limit:
            issues.append(dict(file='',code='limit'))
    except (OSError,ValueError):
        issues.append(dict(file='',code='unreadable'))
    # Deleted or inaccessible files are not retained/displayed as cached readings.
    db.executemany(f'DELETE FROM {table} WHERE path=?',
                   [(p,) for p, in db.execute(f'SELECT path FROM {table}') if p not in paths])
    sources.sort(key=lambda x:(x['latest'],x['file'],x['profile']),reverse=True)
    sources=sources[:source_limit]
    selected=get(db,selection,None)
    if selected is None:
        # The private inbox contains exactly one identified report/profile:
        # default to that source once. Never auto-select an unassigned FIT
        # reading or choose between people; never add a second report.
        if len(sources)==1 and not issues and not sources[0]['profile'].startswith('unknown-'):
            selected=[sources[0]['id']]
            put(db,selection,selected)
        else:
            selected=[]
    if not isinstance(selected,list):
        selected=[]
    selected={s for s in selected if isinstance(s,str)}
    active=0
    for source in sources:
        source['included']=source['id'] in selected
        active+=source['included']
    return dict(sources=sources,issues=issues,included=active,missing=len(selected)-active)

def measurement_sources(kind):
    with database(INBOX.parent) as db:
        return index_measurements(db,kind)

def measurement_include(kind,source_id,include):
    """User attests a source/profile belongs to their personal history."""
    _,_,_,selection,_=measurement_spec(kind)
    if not isinstance(source_id,str) or not isinstance(include,bool):
        return False
    with database(INBOX.parent) as db:
        index=index_measurements(db,kind)
        if source_id not in {s['id'] for s in index['sources']}:
            return False
        selected=get(db,selection,[])
        if not isinstance(selected,list): selected=[]
        selected={s for s in selected if isinstance(s,str)}
        if include:
            selected.add(source_id)
        else:
            selected.discard(source_id)
        put(db,selection,sorted(selected))
        return True

def measurement_clear(kind):
    _,_,_,selection,_=measurement_spec(kind)
    with database(INBOX.parent) as db:
        put(db,selection,[])
    return True

def selected_measurement_history(db,kind):
    _,parser,table,_,_=measurement_spec(kind)
    index=index_measurements(db,kind)
    rows=manual.rows(db,kind)
    manual_count=len(rows)
    # Load only included reports. A single report can cover many years.
    # Cache data is indexed by an unchanged validated file generation.
    for source in index['sources']:
        if not source['included']:
            continue
        try:
            path=measurement_folder(kind)/source['file']
            sig=measurement_signature(path.stat(),kind)
            raw=db.execute(f'SELECT content FROM {table} WHERE path=? AND signature=?',
                           (str(path.absolute()),sig)).fetchone()
            if path.is_symlink() or not raw:
                continue
            rows.extend(json.loads(raw[0])[source['profile']])
        except (OSError,ValueError,TypeError,KeyError):
            continue
        if len(rows)>100000:
            return [],{},dict(included=index['included'],available=len(index['sources']),
                              missing=index['missing'],manual=manual_count,error='limit')
    merged,conflicts=parser.combine(rows)
    return merged,conflicts,dict(included=index['included'],available=len(index['sources']),missing=index['missing'],manual=manual_count)

def measurement_detail(kind,name,profile,days):
    _,parser,_,_,_=measurement_spec(kind)
    try:
        profiles,_=measurement_file(kind,name)
        return parser.charts(profiles[str(profile)],days) if str(profile) in profiles and days in (7,30,365) else dict(error=True)
    except (KeyError,ValueError,TypeError,OSError):
        return dict(error=True)

# Stable QML APIs; scale selections/cache retain their 0.18.0 identity.
def scale_folder(): return measurement_folder('scale')
def scale_file(name): return measurement_file('scale',name)
def scale_sources(): return measurement_sources('scale')
def scale_include(source_id,include): return measurement_include('scale',source_id,include)
def scale_clear(): return measurement_clear('scale')
def scale_detail(name,profile,days): return measurement_detail('scale',name,profile,days)
def selected_scale_history(db): return selected_measurement_history(db,'scale')

def bpm_folder(): return measurement_folder('bpm')
def bpm_sources(): return measurement_sources('bpm')
def bpm_include(source_id,include): return measurement_include('bpm',source_id,include)
def bpm_clear(): return measurement_clear('bpm')
def bpm_detail(name,profile,days): return measurement_detail('bpm',name,profile,days)
def selected_bpm_history(db): return selected_measurement_history(db,'bpm')

def manual_entries(day):
    with database(INBOX.parent) as db:
        return manual.day_entries(db,day)

def manual_save(kind,day,clock,fields,entry_id=None,expected_version=None):
    with database(INBOX.parent) as db:
        r=manual.save(db,kind,day,clock,fields,entry_id,expected_version)
        if r.get('ok'):put(db,'revision',str(time.time_ns()))
        return r

def manual_delete(entry_id,expected_version):
    with database(INBOX.parent) as db:
        r=manual.delete(db,entry_id,expected_version)
        if r.get('ok'):put(db,'revision',str(time.time_ns()))
        return r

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
    from fitpaths import directories as fit_directories
    yield from fit_directories(root)
    archive=child(root,'fitarchive')
    if archive and archive.is_dir():yield archive


def cache_signature(st):
    return f'archive-history-v15:{time.tzname}:{time.timezone}:{time.altzone}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'

def cached(db,path):
    st=path.stat()
    signature=cache_signature(st)
    key=str(path.absolute())
    hit=db.execute('SELECT result FROM cache WHERE path=? AND signature=?',(key,signature)).fetchone()
    if hit:
        row=json.loads(hit[0])
        if row.get('kind')!='wellness' or db.execute(
                'SELECT 1 FROM wellness_cache WHERE path=? AND signature=?',(key,signature)).fetchone():
            return row
    db.execute('DELETE FROM wellness_cache WHERE path=?',(key,))
    try:
        data=read(path)
        report=fit.inspect(data)
        kind=validate(data,report)
        if kind=='bpm':
            raise ValueError('unsupported')
        if kind in ('metrics','auxiliary'):
            meta=fitarchive.describe(data,report)
            result=dict(meta,id=digest(data),kind=kind,stamp=report.created or 0)
        elif kind=='wellness':
            w=wellness.decode(data)
            w['id']=digest(data)
            db.execute('INSERT OR REPLACE INTO wellness_cache VALUES(?,?,?,?,?)',
                       (key,signature,w['first'],w['last'],json.dumps(w,separators=(',',':'))))
            result=dict(id=w['id'],kind=kind,stamp=w['created'] or w['last'] or 0,created=w['created'] or None,
                        days=wellness.days(w),file_type=w['file_type'],fitness=w['fitness'],training=w['training'])
        elif kind=='snapshot':
            h=health.decode(data)
            result=dict(id=digest(data),kind=kind,stamp=h['created'] or h['stamp'] or 0,created=h['created'],
                        recorded_stamp=h['stamp'] or None,seconds=h['seconds'],
                        metrics=[{k:v for k,v in m.items() if k!='points'} for m in h['metrics']],
                        name_en='Health Snapshot',name_de='Health Snapshot',
                        metres=None,up=None)
        else:
            s=fit.summary(data)
            if s.state!=fit.FileState.WHOLE:
                raise ValueError('damaged')
            name_en, name_de = sports.labels(s.sport, s.sub_sport, s.sport_name)
            fitness,train=wellness.decode_estimates(data)
            # Strong, local-only device identity for merging a summary and
            # full recording. Never export the serial number or this digest.
            identity=fit.find_message(data,0) or {}
            dev=tuple(identity.get(i) for i in (1,2,3))
            device_key=digest(json.dumps(dev).encode()) if all(isinstance(v,int) and v>0 for v in dev) else None
            result=dict(id=digest(data),kind=kind,file_type=report.file_type,stamp=s.created or s.start or 0,created=s.created,
                        recorded_stamp=s.start,sport=s.sport,derived_summary=report.file_type==20 and report.manufacturer==255 and report.product==0x4f45,
                        sub_sport=s.sub_sport,sport_name=s.sport_name,
                        name_en=name_en,name_de=name_de,
                        metres=s.distance,seconds=s.timer_time,up=s.ascent,
                        fitness=fitness,training=train,device_key=device_key,has_records=20 in report.messages)
    except OSError:
        raise
    except Exception as exc:
        result=dict(error=reason(exc))
    db.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?)',(key,signature,json.dumps(result)))
    db.commit()
    return result

def deduplicate_activities(rows):
    """Suppress only summary/full pairs with a strong same-device match.

    Preserve both FIT bytes and cache rows, and keep ambiguous matches.
    Require positive dated duration, same session start and sport, compatible
    subtype and close duration/distance. No cross-device guessing.
    """
    full={}
    def key(r):
        if not r.get('device_key') or not r.get('recorded_stamp') or r.get('sport') is None or not r.get('seconds'):
            return None
        return (r['device_key'],r['recorded_stamp'],r['sport'])
    for row in rows:
        k=key(row)
        if k and row.get('file_type')==4 and row.get('has_records'):
            full.setdefault(k,[]).append(row)
    result=[]
    for row in rows:
        k=key(row)
        matches=[]
        if k and row.get('file_type')==20:
            for candidate in full.get(k,[]):
                if abs(row['seconds']-candidate['seconds'])>1:continue
                if row.get('sub_sport') is not None and candidate.get('sub_sport') is not None and row['sub_sport']!=candidate['sub_sport']:continue
                if row.get('metres') is not None and candidate.get('metres') is not None and abs(row['metres']-candidate['metres'])>2:continue
                matches.append(candidate)
        if len(matches)!=1:result.append(row)
    return result

def calendar_index(rows,snapshots,wellness_days,scale_dates=None,scale_values=None,bpm_dates=None,bpm_values=None,pulse_dates=None):
    """Index the same local dates used by the activity lists and health charts.
    Unknown FIT dates stay in their normal lists without a fabricated calendar day.
    Inputs are the already deduplicated rows from scan().
    """
    dates={}
    def entry(day):
        return dates.setdefault(day,dict(activities=0,snapshots=0,wellness=False))
    for group,key in ((rows,'activities'),(snapshots,'snapshots')):
        for row in group:
            if row.get('day'):
                entry(row['day'])[key]+=1
    for day in wellness_days:
        entry(day)['wellness']=True
    for day,count in (scale_dates or {}).items():
        entry(day)['scale']=count
        entry(day)['scale_values']=(scale_values or {}).get(day,{})
    for day,count in (bpm_dates or {}).items():
        entry(day)['bpm']=count
        entry(day)['bpm_values']=(bpm_values or {}).get(day,{})
    for day,info in (pulse_dates or {}).items():
        entry(day)['manual_pulse']=info['count']
        entry(day)['manual_pulse_values']=info
    return dates

def scan(folder=None):
    INBOX.mkdir(mode=0o700,parents=True,exist_ok=True)
    roots=[Path(folder)] if folder else [INBOX]
    notes,rows,snapshots,issues,seen,paths=[],[],[],[],set(),set()
    wellness_days=set()
    wellness_count=0
    archived=[]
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
                        wellness_days.update(wellness.day_key(t) for t,_,_ in row.get('fitness',[]))
                        wellness_days.update(wellness.day_key(t) for t,_,_,_ in row.get('training',[]))
                        if row.get('kind') in ('metrics','auxiliary'):
                            archived.append(dict(row,file=path.name))
                            continue
                        if row.get('kind')=='wellness':
                            wellness_days.update(row.get('days',[]))
                            wellness_count+=1
                            continue
                        stamp=row['stamp']
                        when=dt.datetime.fromtimestamp(stamp) if stamp else None
                        title=when.strftime('%d.%m.%Y · %H:%M') if when else path.name
                        parts=[]
                        if row['metres'] is not None:
                            parts.append(f"{row['metres']/1000:.2f} km")
                        if row['seconds'] is not None:
                            parts.append(str(dt.timedelta(seconds=int(row['seconds']))))
                        if row['up'] is not None:
                            parts.append(f"↑ {row['up']} m")
                        (snapshots if row.get('kind')=='snapshot' else rows).append(dict({k:v for k,v in row.items() if k not in ('fitness','training')},title=title,day=when.date().isoformat() if when else None,file=path.name,detail='   '.join(parts)))
            except OSError:
                issues.append(dict(file=root.name,code='unreadable'))
        if not folder and __name__!='__main__':
            stale=[(p,) for p, in db.execute('SELECT path FROM cache') if p not in paths]
            db.executemany('DELETE FROM cache WHERE path=?',stale)
            db.executemany('DELETE FROM wellness_cache WHERE path=?',stale)
        if folder:
            scale_dates={};scale_values={};scale_status=dict(included=0,available=0,missing=0)
            bpm_dates={};bpm_values={};bpm_status=dict(included=0,available=0,missing=0)
            pulse_dates={}
        else:
            scale_rows,_,scale_status=selected_scale_history(db)
            scale_dates=scale.date_counts(scale_rows)
            scale_values=scale.calendar_values(scale_rows)
            bpm_rows,_,bpm_status=selected_bpm_history(db)
            bpm_dates=bloodpressure.date_counts(bpm_rows)
            bpm_values=bloodpressure.calendar_values(bpm_rows)
            pulse_dates=manual.pulse_calendar(manual.rows(db,"pulse"))
    # file_id.time_created takes priority (already normalized into stamp).
    # If absent, use a FIT recording timestamp, else place undated files last.
    # A content digest provides stable tie ordering independent of import order.
    date_order=lambda i:(i['stamp'],i['id'])
    original_count=len(rows)
    rows=deduplicate_activities(rows)
    # Never send the device identity fingerprint to the QML view.
    for row in rows:row.pop('device_key',None)
    archived.sort(key=date_order,reverse=True)
    rows.sort(key=date_order,reverse=True)
    snapshots.sort(key=date_order,reverse=True)
    today=dt.date.today()
    monday=dt.datetime.combine(today-dt.timedelta(days=today.weekday()),dt.time()).timestamp()
    week=[r for r in rows if monday<=(r['recorded_stamp'] or r['created'] or 0)<=time.time()]
    return dict(rows=rows,snapshots=snapshots,archive=archived[:300],archive_count=len(archived),summaries_merged=original_count-len(rows),wellness_days=sorted(wellness_days,reverse=True),wellness_count=wellness_count,calendar_days=calendar_index(rows,snapshots,wellness_days,scale_dates,scale_values,bpm_dates,bpm_values,pulse_dates),manual_pulse_days=sorted(pulse_dates,reverse=True),bpm_days=sorted(bpm_dates,reverse=True),bpm_status=bpm_status,scale_days=sorted(scale_dates,reverse=True),scale_status=scale_status,issues=issues,notes=notes,status='\n'.join(notes+[x['file'] for x in issues[:5]]),
                week=[len(week),sum(r['metres'] or 0 for r in week),sum(r['seconds'] or 0 for r in week)])

def current_cache_path(path,signature):
    """Do not show removed, changed or out-of-inbox files from old cache rows."""
    p=Path(path)
    try:
        return (not p.is_symlink() and p.resolve().is_relative_to(INBOX.resolve())
                and p.is_file() and cache_signature(p.stat())==signature)
    except OSError:
        return False

def cached_wellness(db,first,end):
    files=[];seen=set()
    ranks=dict(db.execute('SELECT digest,refreshed FROM wellness_updates'))
    records=db.execute('SELECT w.path,w.signature,w.content FROM wellness_cache w JOIN cache c ON c.path=w.path AND c.signature=w.signature WHERE w.first_stamp<? AND w.last_stamp>=?',(end,first))
    for path,signature,raw in records:
        if not current_cache_path(path,signature):
            continue
        try:
            f=json.loads(raw)
            if f['id'] not in seen:
                f['revision_order']=ranks.get(f['id'],0)
                seen.add(f['id']);files.append(f)
        except (ValueError,KeyError):
            continue
    return files

def cached_fitness(db):
    """Compact fitness/training estimates from wellness and activity files.
    Avoid loading raw historical heart-rate/monitoring samples for this trend."""
    files=[];seen=set()
    for path,signature,raw in db.execute('SELECT path,signature,result FROM cache'):
        try:
            r=json.loads(raw)
            if (not r.get('fitness') and not r.get('training')) or r['id'] in seen or not current_cache_path(path,signature):
                continue
            seen.add(r['id'])
            files.append(dict(id=r['id'],created=r.get('created'),fitness=r.get('fitness',[]),training=r.get('training',[])))
        except (ValueError,TypeError,KeyError):
            continue
    return files

def daily_health(day):
    """Read only cached files intersecting the requested date and HRV history."""
    try:
        start,end=wellness.day_bounds(day)
        first=wellness.day_bounds((dt.date.fromisoformat(day)-dt.timedelta(days=7)).isoformat())[0]
    except (ValueError,TypeError,OverflowError):
        return {'error':True}
    with database(INBOX.parent) as db:
        files=cached_wellness(db,first,end)
        fitness_files=cached_fitness(db)
        scale_rows,scale_conflicts,scale_status=selected_scale_history(db)
        bpm_rows,bpm_conflicts,bpm_status=selected_bpm_history(db)
        manual_pulse_rows=manual.rows(db,"pulse")
    result=wellness.daily(day,files,fitness_files,now=int(time.time()))
    result['scale']=dict(scale.daily_health(day,scale_rows,scale_conflicts),**scale_status)
    result['bpm']=dict(bloodpressure.daily_health(day,bpm_rows,bpm_conflicts),**bpm_status)
    result['manual_pulse']=manual.pulse_daily(day,manual_pulse_rows)
    return result

def period_stats(mode,anchor):
    """Statistics for one calendar period, using already validated local cache.
    Read intersecting wellness files, including preceding overnight stages.
    Yearly reports stream one month at a time to bound memory use."""
    try:
        start,stop,_=insights.bounds(mode,anchor)
        first=wellness.day_bounds(start.isoformat())[0]
        end=wellness.day_bounds(stop.isoformat())[0]
        overnight=wellness.day_bounds((start-dt.timedelta(days=2)).isoformat())[0]
    except (ValueError,TypeError,OverflowError):
        return {'error':True}
    rows=[];seen=set()
    with database(INBOX.parent) as db:
        for path,signature,raw in db.execute('SELECT path,signature,result FROM cache'):
            try:
                r=json.loads(raw)
                if (r.get('kind')!='activity' or not r.get('stamp',0)
                        or r['id'] in seen or not current_cache_path(path,signature)):
                    continue
                rows.append(dict(r,day=wellness.day_key(r['stamp'])));seen.add(r['id'])
            except (TypeError,ValueError,KeyError):
                continue
        rows=[r for r in deduplicate_activities(rows) if first<=r.get('stamp',0)<end]
        fitness_files=cached_fitness(db)
        scale_rows,scale_conflicts,scale_status=selected_scale_history(db)
        scale_result=dict(scale.period_health(mode,start,stop,scale_rows,scale_conflicts),**scale_status)
        bpm_rows,bpm_conflicts,bpm_status=selected_bpm_history(db)
        bpm_result=dict(bloodpressure.period_health(mode,start,stop,bpm_rows,bpm_conflicts),**bpm_status)
        pulse_result=manual.pulse_period(mode,start,stop,manual.rows(db,'pulse'))
        if mode=='year':
            def monthly():
                for a,b in insights.year_months(start.year):
                    lo=wellness.day_bounds(a.isoformat())[0]
                    hi=wellness.day_bounds(b.isoformat())[0]
                    before=wellness.day_bounds((a-dt.timedelta(days=2)).isoformat())[0]
                    # Consume raw readings one month at a time; don't retain
                    # the previous month's raw arrays in the generator.
                    yield insights.health_trends(cached_wellness(db,before,hi),
                                                insights.dates(a,b),lo,hi,fitness_files)
            result=insights.year_report(anchor,rows,monthly())
            result['scale']=scale_result
            result['bpm']=bpm_result
            result['manual_pulse']=pulse_result
            return result
        files=cached_wellness(db,overnight,end)
    result=insights.report(mode,anchor,rows,files,fitness_files=fitness_files)
    result['scale']=scale_result
    result['bpm']=bpm_result
    result['manual_pulse']=pulse_result
    return result

def archive_detail(activity):
    if not isinstance(activity,str) or not re.fullmatch(r'[0-9a-f]{64}',activity):
        return {'error':True}
    with database(INBOX.parent) as db:
        for path,signature,raw in db.execute('SELECT path,signature,result FROM cache'):
            try:
                row=json.loads(raw)
                if row.get('id')!=activity or row.get('kind') not in ('metrics','auxiliary') or not current_cache_path(path,signature):continue
                data=read(Path(path))
                if digest(data)==activity:return fitarchive.detail(data)
            except (OSError,ValueError,fit.FitError):continue
    return {'error':True}

def request_diagnostics():
    return diagnostics.request(INBOX.parent)

def request_report(mode,anchor,german):
    """Request a local PDF export from the independent Downloads helper."""
    return report_export.request(INBOX.parent,mode,anchor,german)

def request_gpx(action,device,file_token=""):
    return gpx.request(INBOX.parent,action,device,file_token)

def request_gpx_ble(mode,device):
    return gpx.ble_request(INBOX.parent,mode,device)

def select_gpx_ble(job_id,device):
    return gpx.ble_select(INBOX.parent,job_id,device)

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
                kind=validate(data)
                if kind=='snapshot':
                    return health.decode(data)
                if kind!='activity':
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
        for key in ('heartbeat','progress','issues','archived_candidates','activity_candidates','issue_groups','file_catalog'):
            live.pop(key,None)
        ble=get(db,'ble_live',{})
        if time.time()-ble.get('heartbeat',0)>STALE:
            ble={'code':'helper-offline','devices':[],'auto':get(db,'ble_auto')}
        ble.pop('heartbeat',None)
        # 0.51.2 experimental timelines are not needed to render the UI.
        # Ignore a residual timeline from that helper, without mutating SQLite.
        companion=ble.get('companion')
        if isinstance(companion,dict) and 'notification_update_events' in companion:
            ble['companion']={k:v for k,v in companion.items() if k!='notification_update_events'}
        ble['pending']=bool(get(db,'ble_request'))
        ble['companion_config']=get(db,'ble_companion',{})
        ble['weather_test']=diagnostics.weather_test_report(get(db,'ble_weather_test_last',{}))
        return dict(live=live,usb_attempt=usb_jobs.status(db),usb_pending=bool(get(db,'request')),ble=ble,ble_last=get(db,'ble_last',{}),ble_probe_last=get(db,'ble_probe_last',{}),ble_history_last=get(db,'ble_history_last',{}),ble_legacy_history_last=get(db,'ble_legacy_history_last',{}),ble_activity_test_last=get(db,'ble_activity_test_last',{}),ble_activity_link_last=get(db,'ble_activity_link_last',{}),ble_explore_last=get(db,'ble_explore_last',{}),export_last=get(db,'export_last',{}),report_export=report_export.status(db),diagnostics_export=diagnostics.status(db),gpx=gpx.status(db),gpx_ble=gpx.ble_status(db),prefs=get(db,'prefs',{}),
                    trusted=[dict(id=i,label=l) for i,l in db.execute('SELECT id,label FROM devices WHERE trusted=1')],
                    free=round(shutil.disk_usage(DATA).free/2**30,2),
                    revision=get(db,'revision',0),last=get(db,'last',{}))

COMPANION_FLAGS=('music','calls','weather','findphone','notifications','sms_fallback','music_resume','music_resume_sms','weather_request_only','weather_fit_forecast_dates','weather_proactive_location')

def companion_flags(cfg):
    # Only boolean feature choices, never a transient test authorization.
    flags={k:cfg[k] for k in COMPANION_FLAGS if type(cfg.get(k)) is bool}
    for k in ('music','calls','weather'):flags.setdefault(k,False)
    return flags

def saved_companion(db,device):
    saved=get(db,'ble_companion_saved',{})
    cfg=saved.get(device,{}) if isinstance(saved,dict) else {}
    return companion_flags(cfg if isinstance(cfg,dict) else {})

def save_companion(db,cfg):
    if not isinstance(cfg,dict) or not isinstance(cfg.get('device'),str) or not cfg['device']:return
    saved=get(db,'ble_companion_saved',{})
    if not isinstance(saved,dict):saved={}
    saved[cfg['device']]=companion_flags(cfg)
    put(db,'ble_companion_saved',saved)

def cancel_weather_test(db,cfg):
    token=cfg.pop('weather_test',None)
    last=diagnostics.weather_test_report(get(db,'ble_weather_test_last',{}))
    if token and last.get('requested_utc_ms')==token and last.get('result') in ('queued','running'):
        last.update(result='cancelled',phase='finished',reason='settings-changed',finished_utc_ms=int(time.time()*1000))
        put(db,'ble_weather_test_last',last)

def companion_config_event(db,action,cfg):
    # No watch identifier, caller, player name, titles or private settings.
    events=get(db,'ble_companion_config_events',[])
    if not isinstance(events,list):events=[]
    events=events[-31:]+[dict(action=action,utc_ms=int(time.time()*1000),
                             active=bool(cfg.get('device')),**companion_flags(cfg))]
    put(db,'ble_companion_config_events',events)

def change(key,value):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        if key in ('dark','imperial','de'):
            prefs=get(db,'prefs',{})
            prefs[key]=bool(value)
            put(db,'prefs',prefs)
        elif key=='export_fit':
            ble=get(db,'ble_live',{})
            if time.time()-ble.get('heartbeat',0)>STALE or ble.get('code') in gpx.BLE_BUSY or get(db,'gpx_ble_last',{}).get('code') in gpx.ACTIVE or get(db,'export_request') or not isinstance(value,str) or not re.fullmatch(r'[0-9a-f]{64}',value):
                return False
            if not any(item.get('id')==value and item.get('kind') in (None,'activity') for item in (json.loads(row[0]) for row in db.execute('SELECT result FROM cache'))):
                return False
            put(db,'export_last',{'id':value,'code':'export-pending'})
            put(db,'export_request',[value,time.time()])
        elif key=='ble_sms_fallback':
            cfg=get(db,'ble_companion',{})
            if not isinstance(cfg,dict) or not cfg.get('device') or cfg.get('notifications') is not True or type(value) is not bool:return False
            cfg['sms_fallback']=value
            put(db,'ble_companion',cfg);save_companion(db,cfg)
            companion_config_event(db,'sms-fallback-enabled' if value else 'sms-fallback-disabled',cfg)
        elif key in ('ble_music_resume','ble_music_resume_sms'):
            cfg=get(db,'ble_companion',{})
            if (not isinstance(cfg,dict) or not cfg.get('device') or cfg.get('music') is not True
                    or cfg.get('calls') is not True or type(value) is not bool):return False
            cfg[key.removeprefix('ble_')]=value
            put(db,'ble_companion',cfg);save_companion(db,cfg)
            companion_config_event(db,('sms-resume-enabled' if value else 'sms-resume-disabled') if key=='ble_music_resume_sms' else ('resume-enabled' if value else 'resume-disabled'),cfg)
        elif key=='ble_weather_test':
            cfg=get(db,'ble_companion',{})
            ble=get(db,'ble_live',{})
            if (not isinstance(cfg,dict) or not cfg.get('device') or cfg.get('weather') is not True
                    or value!=cfg['device'] or time.time()-ble.get('heartbeat',0)>STALE
                    or not any(d.get('id')==value and (d.get('group') or device_group(d.get('name')))=='watch' and fit_sync_device(d) for d in ble.get('devices',[]))):
                return False
            now=int(time.time()*1000)
            last=diagnostics.weather_test_report(get(db,'ble_weather_test_last',{}))
            if last.get('result') in ('queued','running') and 0<=now-last.get('requested_utc_ms',0)<120000:return False
            token=max(now,last.get('requested_utc_ms',0)+1)
            cfg['weather_test']=token
            put(db,'ble_companion',cfg)
            put(db,'ble_weather_test_last',dict(requested_utc_ms=token,result='queued',phase='queued',location='pending',fit='pending'))
            companion_config_event(db,'weather-test-requested',cfg)
        elif key in ('ble_weather_request_only','ble_weather_fit_forecast_dates','ble_weather_proactive_location'):
            cfg=get(db,'ble_companion',{})
            if not isinstance(cfg,dict) or not cfg.get('device') or cfg.get('weather') is not True or type(value) is not bool:return False
            cancel_weather_test(db,cfg)
            cfg[key.removeprefix('ble_')]=value
            put(db,'ble_companion',cfg)
            save_companion(db,cfg)
            companion_config_event(db,key.removeprefix('ble_').replace('_','-'),cfg)
        elif key in ('ble_companion_start','ble_companion_stop','ble_music_enable','ble_music_disable','ble_calls_enable','ble_calls_disable','ble_weather_enable','ble_weather_disable','ble_notifications_enable','ble_notifications_disable','ble_findphone_enable','ble_findphone_disable'):
            cfg=get(db,'ble_companion',{})
            if not isinstance(cfg,dict):cfg={}
            if key=='ble_companion_stop':
                save_companion(db,cfg)
                cancel_weather_test(db,cfg)
                put(db,'ble_companion',{})
                companion_config_event(db,'companion-stopped',{})
                return True
            if key in ('ble_music_disable','ble_calls_disable','ble_weather_disable','ble_notifications_disable','ble_findphone_disable'):
                if not cfg.get('device'):return False
                cancel_weather_test(db,cfg)
                cfg[key.split('_')[1]]=False
                if key=='ble_weather_disable':cfg.pop('weather_proactive_location',None)
                if key=='ble_notifications_disable':cfg.pop('sms_fallback',None)
                if key in ('ble_music_disable','ble_calls_disable'):
                    cfg.pop('music_resume',None);cfg.pop('music_resume_sms',None)
                put(db,'ble_companion',cfg)
                save_companion(db,cfg)
                companion_config_event(db,key.removeprefix('ble_').replace('_','-'),cfg)
                return True
            ble=get(db,'ble_live',{})
            if time.time()-ble.get('heartbeat',0)>STALE or not isinstance(value,str) or not any(d.get('id')==value and (d.get('group') or device_group(d.get('name')))=='watch' and fit_sync_device(d) for d in ble.get('devices',[])):
                return False
            if key in ('ble_music_enable','ble_calls_enable','ble_weather_enable','ble_notifications_enable','ble_findphone_enable') and cfg.get('device')!=value:
                return False
            if cfg.get('device')==value and key=='ble_companion_start':return True
            save_companion(db,cfg)
            cancel_weather_test(db,cfg)
            if cfg.get('device')!=value:
                cfg=saved_companion(db,value)
            cfg=dict(device=value,**companion_flags(cfg))
            if key in ('ble_music_enable','ble_calls_enable','ble_weather_enable','ble_notifications_enable','ble_findphone_enable'):cfg[key.split('_')[1]]=True
            put(db,'ble_companion',cfg)
            save_companion(db,cfg)
            companion_config_event(db,'companion-restored' if key=='ble_companion_start' else key.removeprefix('ble_').replace('_','-'),cfg)
        elif key in ('ble_sync','ble_verify','ble_recovery','ble_standard','ble_fileaccess_probe','ble_history','ble_legacy_history','ble_activity_test','ble_activity_link','ble_explore_history','ble_explore_recheck','ble_auto','ble_stop_auto'):
            if key=='ble_stop_auto':
                put(db,'ble_auto',None)
                return True
            ble=get(db,'ble_live',{})
            if time.time()-ble.get('heartbeat',0)>STALE or value not in [d.get('id') for d in ble.get('devices',[]) if fit_sync_device(d)]:
                return False
            if key in ('ble_fileaccess_probe','ble_history','ble_legacy_history','ble_activity_test','ble_activity_link','ble_explore_history','ble_explore_recheck') and not any(d.get('id')==value and (d.get('group') or device_group(d.get('name')))=='watch' and fit_sync_device(d) for d in ble.get('devices',[])):
                return False
            if key=='ble_auto':
                put(db,'ble_auto',value)
            else:
                if ble.get('code') in gpx.BLE_BUSY or get(db,'gpx_ble_last',{}).get('code') in gpx.ACTIVE or get(db,'ble_request'):
                    return False
                put(db,'ble_request',[value,{'ble_verify':'verify','ble_recovery':'recovery','ble_standard':'standard','ble_fileaccess_probe':'fileaccess-probe','ble_history':'history','ble_legacy_history':'legacy-history','ble_activity_test':'activity-test','ble_activity_link':'activity-link','ble_explore_history':'explore-history','ble_explore_recheck':'explore-recheck'}.get(key,'sync'),time.time()])
        elif key=='forget':
            db.execute('UPDATE devices SET trusted=0 WHERE id=?',(value,))
        else:
            live=get(db,'live',{})
            if not value or value!=live.get('id') or time.time()-live.get('heartbeat',0)>STALE:
                return False
            if key=='trust' and live.get('stable'):
                db.execute('UPDATE devices SET trusted=1 WHERE id=?',(value,))
            elif key in ('sync','verify'):
                if get(db,'gpx_last',{}).get('code') in gpx.ACTIVE or live.get('code') in ('reading','importing') or get(db,'request'):return False
                usb_jobs.enqueue(db,live,key)
            else:
                return False
    return True

if __name__=='__main__':
    print(json.dumps(scan(*sys.argv[1:]),indent=2))
