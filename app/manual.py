# SPDX-License-Identifier: GPL-3.0-or-later
"""Private, explicitly user-entered measurements; recorded times are local wall time."""
import datetime as dt
import json
import re
import sqlite3
import uuid
from collections import defaultdict
import scale
import bloodpressure

KINDS=('scale','bpm','pulse')
MAX_ENTRIES=100000
ID_RE=re.compile(r'[0-9a-f]{32}')

def clean_text(v):
    if isinstance(v,bool) or not isinstance(v,(str,int,float)):
        return ''
    s=str(v).strip()
    return s if len(s)<=32 else ''

def integer(v):
    s=clean_text(v)
    return int(s) if re.fullmatch(r'[0-9]{1,5}',s) else None

def normalize(kind,day,clock,fields):
    """Format and encoding validation only, not medical interpretation."""
    if kind not in KINDS or not isinstance(fields,dict):
        raise ValueError('invalid-kind')
    if not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) or scale.date_value(day) is None:
        raise ValueError('invalid-date')
    if not isinstance(clock,str) or not re.fullmatch(r'\d{2}:\d{2}(?::\d{2})?',clock):
        raise ValueError('invalid-time')
    t=scale.time_value(clock)
    if t is None: raise ValueError('invalid-time')
    recorded=dt.datetime.combine(dt.date.fromisoformat(day),t).isoformat(timespec='seconds')
    if kind=='scale':
        s=clean_text(fields.get('weight'))
        if not re.fullmatch(r'[0-9]{1,3}(?:[.,][0-9]{1,3})?',s):
            raise ValueError('invalid-weight')
        n=float(s.replace(',','.'))
        if not scale.valid('weight',n): raise ValueError('invalid-weight')
        values={'weight':n}
    elif kind=='bpm':
        s=integer(fields.get('systolic'));d=integer(fields.get('diastolic'))
        if not bloodpressure.valid_pair(s,d): raise ValueError('invalid-pressure')
        values=dict(systolic=s,diastolic=d)
        # Omitted pulse is valid for pressure entries; a nonempty invalid
        # input is not silently discarded.
        raw=fields.get('pulse')
        if raw is not None and (not isinstance(raw,str) or raw.strip()):
            p=integer(raw)
            if not bloodpressure.valid_pulse(p):raise ValueError('invalid-pulse')
            values['pulse']=p
    else:
        p=integer(fields.get('pulse'))
        if not bloodpressure.valid_pulse(p):raise ValueError('invalid-pulse')
        values={'pulse':p}
    return recorded,values

def entry(row):
    id_,kind,recorded,raw,version=row
    return dict(id=id_,kind=kind,date=recorded[:10],time=recorded[11:],values=json.loads(raw),version=version)

def valid_version(v):
    # QML/JavaScript numbers may cross the Qt bridge as doubles.
    return type(v) in (int,float) and 0<=v<=2147483647 and v==int(v)

def save(db,kind,day,clock,fields,entry_id=None,expected_version=None):
    try:
        recorded,values=normalize(kind,day,clock,fields)
    except ValueError as exc:
        return dict(ok=False,error=str(exc))
    raw=json.dumps(values,sort_keys=True,separators=(',',':'))
    is_edit=entry_id is not None and entry_id!=''
    if is_edit and (not isinstance(entry_id,str) or not ID_RE.fullmatch(entry_id)
                    or not valid_version(expected_version)):
        return dict(ok=False,error='stale')
    try:
        if is_edit:
            # Never update an imported entry, another kind or a changed revision.
            cur=db.execute('UPDATE manual_measurements SET recorded=?,values_json=?,version=version+1 WHERE id=? AND version=? AND kind=?',
                           (recorded,raw,entry_id,expected_version,kind))
            if cur.rowcount!=1:return dict(ok=False,error='stale')
        else:
            if db.execute('SELECT count(*) FROM manual_measurements').fetchone()[0]>=MAX_ENTRIES:
                return dict(ok=False,error='limit')
            entry_id=uuid.uuid4().hex
            db.execute('INSERT INTO manual_measurements VALUES(?,?,?,?,0)',(entry_id,kind,recorded,raw))
    except sqlite3.IntegrityError:
        # Exact identical timestamp / kind / values are already stored.
        return dict(ok=False,error='duplicate')
    return dict(ok=True,entry=entry(db.execute('SELECT id,kind,recorded,values_json,version FROM manual_measurements WHERE id=?',(entry_id,)).fetchone()))

def delete(db,entry_id,expected_version):
    if not isinstance(entry_id,str) or not ID_RE.fullmatch(entry_id) or not valid_version(expected_version):
        return dict(ok=False,error='stale')
    row=db.execute('SELECT recorded FROM manual_measurements WHERE id=? AND version=?',(entry_id,expected_version)).fetchone()
    if not row:return dict(ok=False,error='stale')
    cur=db.execute('DELETE FROM manual_measurements WHERE id=? AND version=?',(entry_id,expected_version))
    return dict(ok=True,day=row[0][:10]) if cur.rowcount==1 else dict(ok=False,error='stale')

def day_entries(db,day):
    if not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) or scale.date_value(day) is None:
        return dict(error='invalid-date',entries=[],days=[])
    entries=[entry(row) for row in db.execute(
        'SELECT id,kind,recorded,values_json,version FROM manual_measurements WHERE recorded>=? AND recorded<? ORDER BY recorded DESC,id',
        (day+'T00:00:00',(dt.date.fromisoformat(day)+dt.timedelta(days=1)).isoformat()+'T00:00:00'))]
    days=[dict(day=d,count=n) for d,n in db.execute(
        'SELECT substr(recorded,1,10),count(*) FROM manual_measurements GROUP BY substr(recorded,1,10) ORDER BY 1 DESC')]
    return dict(entries=entries,days=days)

def rows(db,kind):
    return [dict(local=recorded,values=json.loads(raw)) for recorded,raw in db.execute(
        'SELECT recorded,values_json FROM manual_measurements WHERE kind=? ORDER BY recorded,id',(kind,))]

def pulse_day_groups(rows):
    by_day=defaultdict(list)
    for r in rows:by_day[scale.recording_time(r).date().isoformat()].append(r)
    return by_day

def pulse_latest(rows):
    latest=max(scale.recording_time(r) for r in rows)
    values={r['values']['pulse'] for r in rows if scale.recording_time(r)==latest}
    if len(values)!=1:
        return dict(latest_tied=True,latest_stamp=latest.isoformat(timespec='seconds'))
    return dict(latest=next(iter(values)),latest_stamp=latest.isoformat(timespec='seconds'))

def pulse_calendar(rows):
    result={}
    for day,group in pulse_day_groups(rows).items():
        result[day]=dict(count=len(group),**pulse_latest(group))
    return result

def pulse_metadata():
    return dict(key='manual_pulse',en='Standalone manual pulse',de='Separat erfasster Puls',
                unit='bpm',color='#d3a7e8')

def pulse_daily(day,rows):
    group=pulse_day_groups(rows).get(day,[])
    result=dict(count=len(group),manual=len(rows))
    if not group:return result
    times=[(scale.recording_time(r),r['values']['pulse']) for r in group]
    pts=sorted((t.hour*3600+t.minute*60+t.second,v) for t,v in times)
    if len(pts)>1200:
        from wellness import thin
        pts=thin(pts)
    values=[v for _,v in times]
    measured=dict(pulse_latest(group),count=len(group),minimum=min(values),maximum=max(values),mean=sum(values)/len(values))
    result['chart']=dict(pulse_metadata(),points=pts,xmax=86400,xunit='clock',discrete=True,
                         ticks=[[i*3600,f'{i:02d}:00'] for i in (0,6,12,18,24)],measured=measured)
    return result

def pulse_period(mode,start,stop,rows):
    from insights import dates,axis
    dates_in_period=dates(start,stop);index={d:i for i,d in enumerate(dates_in_period)}
    groups={d:g for d,g in pulse_day_groups(rows).items() if d in index}
    result=dict(count=sum(map(len,groups.values())),days=len(groups),manual=len(rows))
    if not groups:return result
    means={d:sum(r['values']['pulse'] for r in group)/len(group) for d,group in groups.items()}
    daily=list(means.values());flat=[r for g in groups.values() for r in g]
    measured=dict(pulse_latest(flat),days=len(groups),mean=sum(daily)/len(daily),minimum=min(daily),maximum=max(daily))
    chart=dict(pulse_metadata(),mode='line',measured=measured)
    if mode=='year':
        months=defaultdict(list)
        for day,v in means.items():months[int(day[5:7])-1].append(v)
        chart.update(points=[(m,sum(v)/len(v)) for m,v in sorted(months.items())],
                     ranges=[(m,min(v),max(v)) for m,v in sorted(months.items())],
                     ticks=[[m,f'{m+1:02d}'] for m in range(12)],xmax=11,granularity='month')
    else:
        chart.update(points=[(index[d],v) for d,v in sorted(means.items())],
                     ticks=axis(dates_in_period),xmax=len(dates_in_period)-1)
    result['chart']=chart
    return result
