# SPDX-License-Identifier: GPL-3.0-or-later
"""Local, user-supplied weight-scale files. No device discovery or network I/O."""
import csv
import datetime as dt
import io
import re
from collections import defaultdict
import fit

METRICS = (
    ('weight','Weight','Gewicht','kg','#51cbb1'),
    ('bmi','BMI','BMI','kg/m²','#ab96e8'),
    ('fat','Body fat','Körperfett','%','#e5aa66'),
    ('water','Body water','Körperwasser','%','#63b9e8'),
    ('muscle','Muscle mass','Muskelmasse','kg','#9ac6a0'),
    ('bone','Bone mass','Knochenmasse','kg','#ed9d77'),
)
FIT_FIELDS = {0:('weight',100), 1:('fat',100), 2:('water',100),
              4:('bone',100), 5:('muscle',100), 13:('bmi',10)}
CSV_FIELDS = {'weight':'weight','bmi':'bmi','body fat':'fat',
              'body water':'water','skeletal muscle mass':'muscle','bone mass':'bone'}
MONTHS = {m.lower(): i for i,m in enumerate(
    ('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'),1)}
MAX_ROWS = 20000

def valid(key,value):
    return 0 <= value <= 100 if key in ('fat','water') else 0 < value <= 655.33

def decode_fit(data):
    report=fit.inspect(data)
    if not report.whole or report.file_type!=9:
        raise ValueError('unsupported')
    profiles=defaultdict(list)
    rejected=0; accepted=0
    for _,v in fit.iter_messages(data,wanted=(30,)):
        t=v.get(253)
        measurements={}
        for field,(key,scale) in FIT_FIELDS.items():
            n=v.get(field)
            # UINT16 invalid and weight-calculating sentinel are not readings.
            if isinstance(n,int) and 0<=n<65534 and valid(key,n/scale):
                measurements[key]=n/scale
        if not isinstance(t,int) or not 0x10000000<=t<0xffffffff or not measurements:
            rejected+=1; continue
        p=v.get(12)
        # Profile indices are file-local, not identities across exports.
        # Unknown profile readings are never combined with other records.
        profile=str(p) if isinstance(p,int) and 0<=p<=4095 else 'unknown-'+str(accepted)
        profiles[profile].append(dict(stamp=t+fit.FIT_EPOCH_OFFSET,values=measurements))
        accepted+=1
        if accepted>MAX_ROWS:
            raise ValueError('size')
    if not profiles:
        raise ValueError('unsupported')
    return profiles,rejected

def date_value(s):
    s=s.strip()
    try:
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}',s):
            date=dt.date.fromisoformat(s)
            return date if 1989<=date.year<=2199 else None
        m=re.fullmatch(r'([A-Za-z]{3})\s+(\d{1,2}),\s*(\d{4})',s)
        if m and m[1].lower() in MONTHS:
            date=dt.date(int(m[3]),MONTHS[m[1].lower()],int(m[2]))
            return date if 1989<=date.year<=2199 else None
    except ValueError:
        pass
    return None

def time_value(s):
    m=re.fullmatch(r'(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?',s.strip(),re.I)
    if not m:
        return None
    h,minute,second,ap=int(m[1]),int(m[2]),int(m[3] or 0),m[4]
    if ap:
        if not 1<=h<=12:
            return None
        h=h%12+(12 if ap.upper()=='PM' else 0)
    try:
        return dt.time(h,minute,second)
    except ValueError:
        return None

def number(key,s):
    m=re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)\s*(kg|lbs?|%|kg/m[²2])?',s.strip(),re.I)
    if not m:
        return None
    v=float(m[1]); unit=(m[2] or '').lower()
    if key in ('weight','muscle','bone'):
        if unit in ('lb','lbs'):
            v*=0.45359237
        elif unit!='kg':
            return None  # do not guess mass units
    elif key in ('fat','water'):
        if unit not in ('','%'): return None
    elif key=='bmi' and unit not in ('','kg/m²','kg/m2'):
        return None
    return round(v,3) if valid(key,v) else None

def decode_csv(data):
    try:
        return _decode_csv(data)
    except csv.Error as exc:
        raise ValueError('unsupported') from exc

def _decode_csv(data):
    """Garmin's English Weight export, including date-heading rows.
    Explicitly reject ambiguous dates, undocumented unitless mass and other reports.
    CSV date/time is already local wall time, so preserve it exactly as written.
    """
    reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
    if not reader.fieldnames:
        raise ValueError('unsupported')
    headers={h.strip().lower():h for h in reader.fieldnames}
    if not {'time','weight'}<=headers.keys() or not (set(CSV_FIELDS)-{'weight'})&headers.keys():
        raise ValueError('unsupported')
    rows=[]; rejected=0; current=None
    for i,raw in enumerate(reader):
        if i>=MAX_ROWS*2 or len(rows)>=MAX_ROWS:
            raise ValueError('size')
        def cell(key):
            return (raw.get(headers.get(key,'')) or '').strip()
        time_text=cell('time')
        explicit=cell('date')
        if explicit:
            current=date_value(explicit)
        elif date_value(time_text):
            current=date_value(time_text)
            if not any(cell(k) for k in CSV_FIELDS):
                continue
            rejected+=1; continue
        if not any(cell(k) for k in CSV_FIELDS):
            # A malformed date-heading cannot inherit yesterday's date.
            if time_text and not time_value(time_text):
                current=None
            continue
        clock=time_value(time_text)
        values={}
        for header,key in CSV_FIELDS.items():
            val=number(key,cell(header))
            if val is not None:
                values[key]=val
        if current is None or clock is None or not values:
            rejected+=1; continue
        rows.append(dict(local=dt.datetime.combine(current,clock).isoformat(timespec='seconds'),values=values))
    if not rows:
        raise ValueError('unsupported')
    return {'csv':rows},rejected

def recording_time(row):
    return dt.datetime.fromisoformat(row['local']) if 'local' in row else dt.datetime.fromtimestamp(row['stamp'])

def history(rows):
    # Source/profile isolated by caller. Preserve conflicting readings instead of
    # deduplicating by only a date; collapse exact identical records.
    unique={(r.get('stamp'),recording_time(r),tuple(sorted(r['values'].items()))):r for r in rows}
    return sorted(unique.values(),key=order_time,reverse=True)

def charts(rows,days):
    rows=history(rows)
    if not rows or days not in (7,30,365):
        return {}
    end=recording_time(rows[0]).date()
    start=end-dt.timedelta(days=days-1)
    recent=[r for r in rows if recording_time(r).date()>=start]
    metrics=[]
    for key,en,de,unit,color in METRICS:
        points=[(recording_time(r),r['values'][key]) for r in recent if key in r['values']]
        if not points: continue
        latest=points[0]
        xy=sorted(((t.date()-start).days+(t.hour*3600+t.minute*60+t.second)/86400,v) for t,v in points)
        # Keep every data point for ordinary reports; cap unusually dense graphs.
        if len(xy)>1200:
            from wellness import thin
            xy=thin(xy)
        tick_positions=sorted({0,(days-1)//2,days-1})
        metrics.append(dict(key=key,en=en,de=de,unit=unit,color=color,
                            measured=dict(latest=latest[1],date=latest[0].isoformat(timespec='minutes'),count=len(points)),
                            points=xy,xmax=days,xunit='days',gap=7,
                            ticks=[[i,(start+dt.timedelta(days=i)).strftime('%d.%m.%y')] for i in tick_positions]))
    return dict(start=start.isoformat(),end=end.isoformat(),count=len(recent),metrics=metrics)

# Health integration uses only explicitly included source/profile snapshots.
# Keep recorded local timestamps rather than file mtime or the import date.
def combine(rows):
    """Deduplicate matching readings at the same local timestamp.

    Accept complementary fields. Never arbitrate contradictory values at an
    identical recorded time; omit just the conflicting field and count it.
    Keep separate absolute FIT timestamps in the DST repeated hour. CSV times
    have no offset, so do not equate them with an ambiguous repeated FIT time.
    """
    wall=defaultdict(list)
    for row in rows:
        t=recording_time(row)
        wall[t].append(row)
    merged=[]; conflicts=defaultdict(int)
    for t,group in sorted(wall.items()):
        stamps=sorted({r['stamp'] for r in group if 'stamp' in r})
        buckets=defaultdict(lambda:defaultdict(set))
        for r in group:
            stamp=r.get('stamp')
            if stamp is None and len(stamps)==1:
                stamp=stamps[0]
            for key,v in r['values'].items():
                buckets[stamp][key].add(v)
        for stamp,fields in sorted(buckets.items(),key=lambda kv:(kv[0] is None,kv[0] or 0)):
            values={}
            for key,nums in fields.items():
                if len(nums)==1:
                    values[key]=next(iter(nums))
                else:
                    conflicts[t.date().isoformat()]+=1
            if values:
                result=dict(local=t.isoformat(timespec='seconds'),values=values)
                if stamp is not None:
                    result['stamp']=stamp
                merged.append(result)
    return merged,dict(conflicts)

def order_time(row):
    # Local wall time is all CSV provides. For FIT rows, round-trip actual
    # local offset through UTC so fall-back hour readings sort correctly.
    t=recording_time(row)
    if 'stamp' in row:
        return (row['stamp'],0)
    return (t.timestamp(),1)

def date_counts(rows):
    counts=defaultdict(int)
    for row in rows:
        counts[recording_time(row).date().isoformat()]+=1
    return dict(counts)

def day_latest(rows):
    """Latest actual value per metric per local day; no carry-forward."""
    result=defaultdict(dict)
    for row in sorted(rows,key=order_time):
        stamp=recording_time(row)
        day=stamp.date().isoformat()
        for key,value in row['values'].items():
            result[key][day]=(stamp,value)
    return result

def daily_health(day,rows,conflicts=None):
    """Selected day's real readings and an intraday graph. Never show an
    earlier date as today's recorded value."""
    today=dt.date.fromisoformat(day)
    today_rows=[r for r in rows if recording_time(r).date()==today]
    today_rows.sort(key=order_time)
    charts=[]
    for key,en,de,unit,color in METRICS:
        points=[(recording_time(r),r['values'][key]) for r in today_rows if key in r['values']]
        if not points:
            continue
        latest=points[-1]
        xy=sorted((t.hour*3600+t.minute*60+t.second,v) for t,v in points)
        if len(xy)>1200:
            from wellness import thin
            xy=thin(xy)
        # Discrete points for weigh-ins rather than interpolation.
        charts.append(dict(key=key,en=en,de=de,unit=unit,color=color,
            points=xy,xmax=86400,xunit='clock',discrete=True,
            ticks=[[i*3600,f'{i:02d}:00'] for i in (0,6,12,18,24)],
            measured=dict(latest=latest[1],date=latest[0].isoformat(timespec='minutes'),
                          count=len(points),minimum=min(v for _,v in points),maximum=max(v for _,v in points))))
    return dict(count=len(today_rows),metrics=charts,conflicts=(conflicts or {}).get(day,0))

def period_health(mode,start,stop,rows,conflicts=None):
    """Weekly/monthly last reading per day; annual mean of those daily
    values per month. Annual summaries weight each recorded day equally.
    Empty dates/months are omitted; latest, change and min/max are actual
    daily representatives, never sums of mass or percentages.
    """
    from insights import dates,axis
    dates_in_period=dates(start,stop)
    index={d:i for i,d in enumerate(dates_in_period)}
    rows=[r for r in rows if recording_time(r).date().isoformat() in index]
    latest=day_latest(rows)
    charts=[]
    for key,en,de,unit,color in METRICS:
        daily=sorted(latest.get(key,{}).items())
        if not daily:
            continue
        values=[v for _,(_,v) in daily]
        z=dict(days=len(daily),latest=values[-1],latest_day=daily[-1][0],
               latest_stamp=daily[-1][1][0].isoformat(timespec='minutes'),
               minimum=min(values),maximum=max(values),mean=sum(values)/len(values))
        if len(values)>1:
            z['change']=values[-1]-values[0]
        if mode=='year':
            months=defaultdict(list)
            for day,(_,v) in daily:
                months[int(day[5:7])-1].append(v)
            pts=[(m,sum(v)/len(v)) for m,v in sorted(months.items())]
            ranges=[(m,min(v),max(v)) for m,v in sorted(months.items())]
            chart=dict(points=pts,ranges=ranges,xmax=11,
                       ticks=[[m,f'{m+1:02d}'] for m in range(12)],granularity='month')
        else:
            chart=dict(points=[(index[d],v) for d,(_,v) in daily],xmax=len(dates_in_period)-1,
                       ticks=axis(dates_in_period))
        charts.append(dict(chart,key=key,en=en,de=de,unit=unit,color=color,mode='line',measured=z))
    covered=date_counts(rows)
    return dict(days=len(covered),dates=sorted(covered),count=len(rows),charts=charts,
                conflicts=sum(v for d,v in (conflicts or {}).items() if d in index))

def calendar_values(rows):
    by_day=defaultdict(dict)
    for key,days in day_latest(rows).items():
        for day,(stamp,value) in days.items():
            by_day[day][key]=value
    return dict(by_day)
