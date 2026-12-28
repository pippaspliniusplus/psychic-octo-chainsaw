# SPDX-License-Identifier: GPL-3.0-or-later
"""User-supplied blood pressure measurements. No diagnosis or inferred pulse.
FIT file type 14, public FIT message 51; Garmin Connect English CSV reports."""
import csv
import datetime as dt
import io
import re
from collections import defaultdict
import fit
import scale

MAX_ROWS=20000

def valid_pair(s,d):
    # Encoding bounds, not clinical thresholds. Both members must be present.
    return isinstance(s,int) and isinstance(d,int) and 0<d<=s<65535

def valid_pulse(p):
    return isinstance(p,int) and 0<p<255

def decode_fit(data,report=None):
    report=report or fit.inspect(data)
    if not report.whole or report.file_type!=14:
        raise ValueError('unsupported')
    profiles=defaultdict(list);rejected=accepted=0
    for _,v in fit.iter_messages(data,wanted=(51,)):
        t=v.get(253);s=v.get(0);d=v.get(1);p=v.get(6)
        # Explicit FIT error status is not a successful measurement. Missing
        # status is accepted for standard exports that do not include it.
        if (not isinstance(t,int) or not 0x10000000<=t<0xffffffff or
                not valid_pair(s,d) or v.get(8) not in (None,0)):
            rejected+=1;continue
        values=dict(systolic=s,diastolic=d)
        if valid_pulse(p): values['pulse']=p
        profile=v.get(9)
        profile=str(profile) if isinstance(profile,int) and 0<=profile<=4095 else 'unknown-'+str(accepted)
        profiles[profile].append(dict(stamp=t+fit.FIT_EPOCH_OFFSET,values=values))
        accepted+=1
        if accepted>MAX_ROWS: raise ValueError('size')
    if not profiles: raise ValueError('unsupported')
    return profiles,rejected

def date_value(s):
    date=scale.date_value(s)
    if date: return date
    m=re.fullmatch(r'(\d{4})\s+([A-Za-z]{3})\s+(\d{1,2})',s.strip())
    if m and m[2].lower() in scale.MONTHS:
        try:
            date=dt.date(int(m[1]),scale.MONTHS[m[2].lower()],int(m[3]))
            return date if 1989<=date.year<=2199 else None
        except ValueError: pass
    return None

def exact_time(s):
    # Only unambiguous ISO 8601 date/time (offset optional). For a real offset,
    # preserve the absolute instant; naive CSV times remain wall-clock times.
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?',s):
        return None
    try:
        t=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
        if not 1989<=t.year<=2199: return None
        return dict(stamp=int(t.timestamp())) if t.tzinfo else dict(local=t.isoformat(timespec='seconds'))
    except (ValueError,OverflowError): return None

def integer(s,unit):
    if not isinstance(s,str): return None
    m=re.fullmatch(r'(\d{1,5})(?:\s*'+unit+r')?',s.strip(),re.I)
    return int(m[1]) if m else None

def pair(s):
    # Documented Garmin export: "130 Sys / 87 Dia". Also accept plain
    # "130/87 mmHg" in user-created reports; no guessing other formats.
    m=re.fullmatch(r'(\d{1,5})\s*(?:Sys)?\s*/\s*(\d{1,5})\s*(?:Dia|mmHg)?',s.strip(),re.I)
    return (int(m[1]),int(m[2])) if m else (None,None)

def decode_csv(data):
    """Garmin's English grouped date/Reading report plus explicit split
    systolic/diastolic columns. Notes and vendor classifications are ignored."""
    try: return _decode_csv(data)
    except csv.Error as exc: raise ValueError('unsupported') from exc

def _decode_csv(data):
    reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
    if not reader.fieldnames: raise ValueError('unsupported')
    headers={h.strip().lower():h for h in reader.fieldnames}
    time_key='time' if 'time' in headers else 'datetime' if 'datetime' in headers else None
    split={'systolic','diastolic'}<=headers.keys()
    if not time_key or not ('reading' in headers or split): raise ValueError('unsupported')
    pulse_key=next((k for k in ('heart rate','pulse','heart rate (bpm)') if k in headers),None)
    current=None;rows=[];rejected=0
    for i,raw in enumerate(reader):
        if i>=MAX_ROWS*2 or len(rows)>=MAX_ROWS: raise ValueError('size')
        def cell(k): return (raw.get(headers.get(k,'')) or '').strip()
        time_text=cell(time_key); day_text=cell('date')
        if split:
            s,d=integer(cell('systolic'),'mmHg'),integer(cell('diastolic'),'mmHg')
            has_reading=bool(cell('systolic') or cell('diastolic'))
        else:
            s,d=pair(cell('reading'));has_reading=bool(cell('reading'))
        if day_text:
            current=date_value(day_text)
        elif date_value(time_text):
            current=date_value(time_text)
            if not has_reading: continue
            rejected+=1;continue
        if not has_reading:
            if time_text and not scale.time_value(time_text): current=None
            continue
        stamp=exact_time(time_text)
        if stamp is None:
            clock=scale.time_value(time_text)
            if current is not None and clock is not None:
                stamp=dict(local=dt.datetime.combine(current,clock).isoformat(timespec='seconds'))
        if stamp is None or not valid_pair(s,d):
            rejected+=1;continue
        values=dict(systolic=s,diastolic=d)
        p=integer(cell(pulse_key),'bpm')
        if valid_pulse(p): values['pulse']=p
        rows.append(dict(stamp,values=values))
    if not rows: raise ValueError('unsupported')
    return {'csv':rows},rejected

def history(rows):
    return scale.history(rows)

def combine(rows):
    """Keep actual simultaneous pressure pairs together; collapse exact
    duplicates. Different pairs at the same local time can be successive
    measurements (CSV time may be minute-resolution); preserve both. If the
    same pair at the same timestamp has conflicting pulse values, omit pulse.
    Never combine pressure from one reading with pulse from a different pair.
    """
    wall=defaultdict(list)
    for r in rows: wall[scale.recording_time(r)].append(r)
    merged=[];conflicts=defaultdict(int)
    for t,group in sorted(wall.items()):
        stamps=defaultdict(set)
        for r in group:
            v=r['values'];p=(v['systolic'],v['diastolic'])
            if 'stamp' in r: stamps[p].add(r['stamp'])
        buckets=defaultdict(set)
        for r in group:
            v=r['values'];p=(v['systolic'],v['diastolic'])
            stamp=r.get('stamp')
            if stamp is None and len(stamps[p])==1: stamp=next(iter(stamps[p]))
            bucket=buckets[(stamp,*p)]
            if 'pulse' in v: bucket.add(v['pulse'])
        for (stamp,s,d),pulses in sorted(buckets.items(),key=lambda kv:(kv[0][0] is None,kv[0][0] or 0,kv[0][1],kv[0][2])):
            values=dict(systolic=s,diastolic=d)
            if len(pulses)==1: values['pulse']=next(iter(pulses))
            elif len(pulses)>1: conflicts[t.date().isoformat()]+=1
            r=dict(local=t.isoformat(timespec='seconds'),values=values)
            if stamp is not None: r['stamp']=stamp
            merged.append(r)
    return merged,dict(conflicts)

def date_counts(rows):
    return scale.date_counts(rows)

def latest_row(rows):
    # At tied CSV times, ordering is unknown; do not claim a precise order.
    return max(rows,key=scale.order_time) if rows else None

def tied_latest(rows):
    last=latest_row(rows)
    return [r for r in rows if scale.order_time(r)[0]==scale.order_time(last)[0]] if last else []

def calendar_values(rows):
    by_day=defaultdict(list)
    for r in rows: by_day[scale.recording_time(r).date().isoformat()].append(r)
    result={}
    for day,group in by_day.items():
        tied=tied_latest(group)
        if len({(r['values']['systolic'],r['values']['diastolic']) for r in tied})>1:
            result[day]=dict(tied=True)
        else:
            result[day]=dict(tied[0]['values'])
    return result

def paired_points(rows,coord):
    return sorted((coord(scale.recording_time(r)),r['values']['systolic'],r['values']['diastolic']) for r in rows)

def summary(rows,representatives=None):
    if not rows: return {}
    reps=representatives or [(r['values']['systolic'],r['values']['diastolic']) for r in rows]
    latest=latest_row(rows)
    v=latest['values']
    date=scale.recording_time(latest)
    z=dict(count=len(rows),latest_systolic=v['systolic'],latest_diastolic=v['diastolic'],
        latest_stamp=date.isoformat(timespec='minutes'),mean_systolic=sum(s for s,_ in reps)/len(reps),
        mean_diastolic=sum(d for _,d in reps)/len(reps),
        min_systolic=min(r['values']['systolic'] for r in rows),max_systolic=max(r['values']['systolic'] for r in rows),
        min_diastolic=min(r['values']['diastolic'] for r in rows),max_diastolic=max(r['values']['diastolic'] for r in rows))
    if 'pulse' in v:z['latest_pulse']=v['pulse']
    # Preserve all readings rather than presenting a pair as uniquely latest
    # when multiple different measurements share the latest recorded time.
    tied=tied_latest(rows)
    if len({(r['values']['systolic'],r['values']['diastolic']) for r in tied})>1:
        z['latest_tied']=True
        for f in ('latest_systolic','latest_diastolic','latest_pulse'): z.pop(f,None)
    return z

def daily_health(day,rows,conflicts=None):
    today=dt.date.fromisoformat(day)
    readings=[r for r in rows if scale.recording_time(r).date()==today]
    result=dict(count=len(readings),conflicts=(conflicts or {}).get(day,0),records=[])
    if not readings: return result
    readings.sort(key=scale.order_time,reverse=True)
    clock=lambda t:t.hour*3600+t.minute*60+t.second
    ticks=[[i*3600,f'{i:02d}:00'] for i in (0,6,12,18,24)]
    z=summary(readings)
    result['pressure']=dict(points=paired_points(readings,clock),ticks=ticks,xmax=86400,
                            mode='clock',measured=z)
    pulse=[(scale.recording_time(r),r['values']['pulse']) for r in readings if 'pulse' in r['values']]
    if pulse:
        nums=[v for _,v in pulse]
        result['pulse']=dict(key='bpm_pulse',en='Pulse with blood pressure',de='Puls bei Blutdruckmessung',unit='bpm',color='#e5aa66',
            points=sorted((clock(t),v) for t,v in pulse),xmax=86400,ticks=ticks,xunit='clock',discrete=True,
            measured=dict(latest=pulse[0][1],date=pulse[0][0].isoformat(timespec='minutes'),count=len(pulse),minimum=min(nums),maximum=max(nums)))
    if pulse:
        recent_pulses=[r for r in readings if 'pulse' in r['values']]
        if len({r['values']['pulse'] for r in tied_latest(recent_pulses)})>1:
            result['pulse']['measured']['latest_tied']=True
    result['records']=[dict(date=scale.recording_time(r).isoformat(timespec='seconds'),**r['values']) for r in readings[:20]]
    return result

def period_health(mode,start,stop,rows,conflicts=None):
    from insights import dates,axis
    dates_in_period=dates(start,stop);index={d:i for i,d in enumerate(dates_in_period)}
    groups=defaultdict(list)
    for r in rows:
        day=scale.recording_time(r).date().isoformat()
        if day in index: groups[day].append(r)
    result=dict(days=len(groups),dates=sorted(groups),count=sum(map(len,groups.values())),
                conflicts=sum(v for d,v in (conflicts or {}).items() if d in index))
    if not groups: return result
    # Daily means use paired measurements, not independently selected readings.
    means={};pmeans={}
    for day,group in sorted(groups.items()):
        means[day]=(sum(r['values']['systolic'] for r in group)/len(group),
                    sum(r['values']['diastolic'] for r in group)/len(group))
        pulse=[r['values']['pulse'] for r in group if 'pulse' in r['values']]
        if pulse: pmeans[day]=sum(pulse)/len(pulse)
    flat=[r for group in groups.values() for r in group]
    z=summary(flat,list(means.values()))
    z['days']=len(means)
    if mode=='year':
        months=defaultdict(list)
        for day,pair_value in means.items(): months[int(day[5:7])-1].append(pair_value)
        pressure_points=[(m,sum(s for s,d in vals)/len(vals),sum(d for s,d in vals)/len(vals))
                         for m,vals in sorted(months.items())]
        ticks=[[m,f'{m+1:02d}'] for m in range(12)];xmax=11
    else:
        pressure_points=[(index[d],s,dia) for d,(s,dia) in sorted(means.items())]
        ticks=axis(dates_in_period);xmax=len(dates_in_period)-1
    result['pressure']=dict(points=pressure_points,ticks=ticks,xmax=xmax,
                            mode='month' if mode=='year' else 'day',measured=z)
    if pmeans:
        pulse_rows=sorted([r for r in flat if 'pulse' in r['values']],key=scale.order_time)
        pulse_latest=pulse_rows[-1];ps=list(pmeans.values())
        measured=dict(latest=pulse_latest['values']['pulse'],latest_stamp=scale.recording_time(pulse_latest).isoformat(timespec='minutes'),
                      days=len(ps),mean=sum(ps)/len(ps),minimum=min(ps),maximum=max(ps))
        if len({r['values']['pulse'] for r in tied_latest(pulse_rows)})>1: measured['latest_tied']=True
        pulse_chart=dict(key='bpm_pulse',en='Pulse with blood pressure',de='Puls bei Blutdruckmessung',unit='bpm',color='#e5aa66',
                         ticks=ticks,xmax=xmax,mode='line',measured=measured)
        if mode=='year':
            months=defaultdict(list)
            for day,v in pmeans.items():months[int(day[5:7])-1].append(v)
            pulse_chart.update(points=[(m,sum(v)/len(v)) for m,v in sorted(months.items())],
                ranges=[(m,min(v),max(v)) for m,v in sorted(months.items())],granularity='month')
        else:pulse_chart['points']=[(index[d],v) for d,v in sorted(pmeans.items())]
        result['pulse']=pulse_chart
    return result

def charts(rows,days):
    rows,conflicts=combine(rows)
    if not rows or days not in (7,30,365):return {}
    end=max(scale.recording_time(r).date() for r in rows)
    start=end-dt.timedelta(days=days-1)
    return dict(period_health('history',start,end+dt.timedelta(days=1),rows,conflicts),start=start.isoformat(),end=end.isoformat())
