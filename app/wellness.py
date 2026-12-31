# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode and aggregate recorded Garmin daily wellness values, entirely locally.

Public FIT 21.223 fields plus community-documented Garmin extensions:
directory subtypes 44 (metrics), 49 (sleep), 68 (HRV); stress message 227 field 3
(body energy), sleep summary messages 384/411. No proprietary algorithm or
inferred medical interpretation. Times are UTC seconds; days use phone local time.
"""
from collections import defaultdict
import datetime as dt
import math
import fit
import training

FILE_TYPES = frozenset((15,28,32,44,49,58,68))
FOLDERS = ('Monitor','Monitoring','Sleep','HRVStatus','Metrics','Device')
MESSAGES = frozenset((55,103,198,211,227,229,269,275,297,305,306,307,308,314,346,370,371,384,411)) | training.MESSAGES
METRICS = (
    ('heart_rate','Heart rate','Herzfrequenz','bpm','#e68587',300),
    ('stress','Stress','Stress','0–100','#e5aa66',300),
    ('body_battery','Body Battery','Body Battery','0–100','#51cbb1',600),
    ('spo2','Blood oxygen saturation (SpO₂)','Sauerstoffsättigung (SpO₂)','%','#63b9e8',900),
    ('respiration','Respiration rate','Atemfrequenz','breaths/min','#67cdbd',300),
    ('hrv','Overnight HRV','Nächtliche HFV','ms','#ab96e8',900),
    ('solar_intensity','Solar intensity','Solarintensität','%','#e5b54d',900),
)
# These two metrics use sparse, time-stamped monitor/metrics/sleep samples.
# FIT 269 #0 is percent, 297 #0 is breaths/min scaled by 100. Arrays 305
# and 307 use field 1 for samples and field 0 for their interval.
# Do not turn missing/off-wrist/motion codes into zero or use creation time.
BREATHING_KEYS = ('respiration','spo2')

def breathing_stamp(raw):
    # FIT date_time values below 0x10000000 may be relative, not UTC dates.
    if isinstance(raw,int) and 0x10000000<=raw<0xffffffff:
        return ts(raw)
    return None

# Public Garmin FIT max_met_data (229): update_time #0, VO2 max #2
# (scale 10), category #8 (generic=0, cycling=1). Community profile
# documents fitness_age #3, signed 8-bit years. Do not equate chronological
# age, first-VO2 baselines, or an activity's import time with these estimates.
FITNESS = (
    ('vo2_max','VO₂ max','VO₂max','mL/kg/min','#51cbb1'),
    ('cycling_vo2_max','Cycling VO₂ max','Radfahr-VO₂max','mL/kg/min','#63b9e8'),
    ('fitness_age','Fitness age','Fitnessalter','years','#ab96e8'),
)

def fitness_record(v):
    """Only dated, explicitly recorded max-met estimates; no modelled age."""
    raw=v.get(0)
    if not isinstance(raw,int) or raw<0x10000000 or raw>=0xffffffff:
        return []
    t=ts(raw)
    category=v.get(8)
    if category is None:
        category=1 if v.get(5)==2 else 0
    points=[]
    value=v.get(2)
    if isinstance(value,int) and 0<value<=2000 and category in (0,1):
        points.append((t,'cycling_vo2_max' if category==1 else 'vo2_max',value/10))
    age=v.get(3)
    if isinstance(age,int) and 0<age<127:
        points.append((t,'fitness_age',age))
    return points

def decode_fitness(data):
    """Also accept embedded max-met messages from validated activity files."""
    return [point for n,v in fit.iter_messages(data,wanted=(229,))
            for point in fitness_record(v)]

def decode_estimates(data):
    fitness=[];train=[]
    for n,v in fit.iter_messages(data,wanted=training.MESSAGES|{229}):
        if n==229:
            fitness.extend(fitness_record(v))
        else:
            train.extend(training.record(n,v))
    return fitness,train

def fitness_daily_values(files):
    """Latest timestamp per local recording date, with deterministic
    conflict resolution by original FIT creation and content digest."""
    by_key=defaultdict(dict)
    for f in sorted(files,key=lambda f:(f.get('created') or 0,f.get('id',''))):
        for t,key,value in f.get('fitness',[]):
            by_key[key][t]=value
    result={}
    for key,points in by_key.items():
        by_day={}
        for t,value in sorted(points.items()):
            by_day[day_key(t)]=(t,value)
        result[key]=by_day
    return result

def fitness_cards(day,files):
    """Latest known as of selected date, plus 30 days of actual updates."""
    d=dt.date.fromisoformat(day)
    start=d-dt.timedelta(days=29)
    values=fitness_daily_values(files)
    cards=[]
    for key,en,de,unit,color in FITNESS:
        recorded=values.get(key,{})
        prior=[(date,t,value) for date,(t,value) in sorted(recorded.items()) if date<=day]
        if not prior:
            continue
        last,t,value=prior[-1]
        points=[((dt.date.fromisoformat(date)-start).days,v)
                for date,_,v in prior if date>=start.isoformat()]
        cards.append(dict(key=key,en=en,de=de,unit=unit,color=color,
                          fitness_trend=True,points=points,xmax=29,xunit='days',gap=1,
                          ticks=[[i,(start+dt.timedelta(days=i)).strftime('%d.%m.')] for i in (0,7,14,21,29)],
                          measured=dict(latest=value,latest_day=last,latest_stamp=t)))
    return cards

# Monitoring message 55: accumulated per-activity steps, distance, calories,
# community-documented daily total ascent (35), and
# interval credits for moderate/vigorous minutes (33/34, not 37/38).
# Keep these separate from sampled metrics: neither averages nor sums of
# cumulative readings represent daily totals.
COUNTERS = (
    ('steps','Steps','Schritte','steps','#51cbb1',1800),
    ('walking_distance','Distance walked','Gehstrecke','km','#63b9e8',1800),
    ('floors_climbed','Floors climbed (est.)','Etagen (geschätzt)','floors','#9ac6a0',1800),
    ('calories','Total calories burned','Verbrannte Kalorien gesamt','kcal','#e5aa66',1800),
    ('active_calories','Active calories','Aktive Kalorien','kcal','#ed9d77',1800),
    ('resting_calories','Resting calories','Ruhekalorien','kcal','#72bce8',1800),
    ('intensity_minutes','Intensity minutes','Intensitätsminuten','min','#ab96e8',1800),
)
CALORIE_KEYS = ('calories','active_calories','resting_calories')
COUNTER_FIELDS = {1:'calories',2:'distance_cm',3:'cycles',8:'distance16',
                  9:'cycles16',19:'active_calories',33:'moderate',34:'vigorous',
                  35:'daily_ascent_mm'}
# Garmin describes a credited floor as approximately 3 m (10 ft) of ascent.
# The extension supplies daily ascent, not actual credited floors. This
# conversion is explicitly an estimate, never a reconstructed Garmin score.
MM_PER_FLOOR = 3000
DISTANCE_MODULO = 65536
# An engineering guard against implausible compressed counter jumps. If a
# time gap could contain multiple wraps, use only its minimal increase and
# mark the reading partial until a later full counter resolves the ambiguity.
MAX_WALK_CM_PER_SECOND = 500
STAGES = {0:('Unmeasurable','Nicht messbar','#6f8691'),
          1:('Awake','Wach','#e5aa66'),
          2:('Light','Leicht','#72bce8'),
          3:('Deep','Tief','#6576d2'),
          4:('REM','REM','#bd98e5')}
STATUS = {0:('No status','Kein Status'),1:('Poor','Schlecht'),2:('Low','Niedrig'),
          3:('Unbalanced','Unausgeglichen'),4:('Balanced','Ausgeglichen')}

def solar_samples(data):
    """Garmin community FIT profile 318: field 0 uint16 / 100, timestamp
    field 253 uint32. Require typed scalar fields and an absolute FIT time.
    No lux-hour or battery gain estimate without a verified integration interval.
    """
    valid=[]
    def definition(n,big,fields,dev):
        if n==318:
            valid.append(fields.count((0,2,132))==1 and fields.count((253,4,134))==1)
    points={}
    for n,v in fit.iter_messages(data,wanted=(318,),arrays=(318,),definition=definition):
        percent,stamp=v.get(0),v.get(253)
        if type(percent) is int and 0<=percent<65535 and type(stamp) is int and 0x10000000<=stamp<0xffffffff:
            points[stamp+fit.FIT_EPOCH_OFFSET]=percent/100
    # The generic parser returns field numbers, not a local-definition ID.
    # A conflicting layout makes the scalars ambiguous; reject, not guess.
    return points if valid and all(valid) else {}


def is_wellness(report,data=None):
    if report.file_type not in FILE_TYPES:
        return False
    if report.file_type==58:
        return data is not None and 318 in report.messages and bool(solar_samples(data))
    # Metrics is a broad file class. Retain only files containing relevant
    # daily wellness messages, not unrelated training/readiness/device metrics.
    if report.file_type == 44:
        ids=set(report.messages)
        if ids&(MESSAGES-training.MESSAGES):
            return True
        # A broad metrics file may contain unrelated user-profile/readiness
        # data. Retain training-only files only if an actual dated supported
        # training reading is present, rather than importing unrelated fields.
        if data is not None and ids&training.MESSAGES:
            return any(training.record(n,v) for n,v in fit.iter_messages(data,wanted=training.MESSAGES))
        return False
    # Keep valid device-specific files even if their proprietary payload is
    # not decoded yet: the UI reports that readings are unavailable.
    return bool(set(report.messages)-{0,23,49})

def val(raw, maximum=None, scale=1, zero=False):
    if not isinstance(raw,(int,float)) or not math.isfinite(raw):
        return None
    n=raw/scale
    return n if (n>=0 if zero else n>0) and (maximum is None or n<=maximum) else None

def ts(raw):
    return raw+fit.FIT_EPOCH_OFFSET if isinstance(raw,int) and raw>=0 else None

def modular_time(ref, low, bits, unit=1):
    """Expand a monitoring timestamp near its last explicit reference.
    A truncated counter alone cannot identify a date."""
    if ref is None or not isinstance(low,int) or not 0<=low<2**bits:
        return None
    base=(ref-fit.FIT_EPOCH_OFFSET)//unit
    modulo=2**bits
    delta=(low-(base%modulo)+modulo//2)%modulo-modulo//2
    return (base+delta)*unit+fit.FIT_EPOCH_OFFSET

def values(raw):
    return raw if isinstance(raw,tuple) else (raw,)

def day_key(stamp):
    return dt.datetime.fromtimestamp(stamp).date().isoformat()

def day_bounds(day):
    d=dt.date.fromisoformat(day)
    return (int(dt.datetime.combine(d,dt.time()).timestamp()),
            int(dt.datetime.combine(d+dt.timedelta(days=1),dt.time()).timestamp()))

def date_range(first,last):
    if first is None or last is None:
        return []
    a=dt.datetime.fromtimestamp(first).date()
    b=dt.datetime.fromtimestamp(last).date()
    # Actual files are short; cap anomalous timestamp spans, never enumerate
    # decades due to a malformed but CRC-valid device timestamp.
    span=(b-a).days
    if span<0 or span>370:
        return sorted({a.isoformat(),b.isoformat()})
    return [(a+dt.timedelta(days=i)).isoformat() for i in range(span+1)]

def update_counter(target,fields):
    # A full value and its low 16 bits belong to the same counter. Retain
    # useful high bits of an overlapping full reading only if consistent.
    for full,low in (('cycles','cycles16'),('distance_cm','distance16')):
        if low in fields and full not in fields and full in target:
            if target[full]%65536!=fields[low]:
                target.pop(full)
        if full in fields and low not in fields:
            target.pop(low,None)
    target.update(fields)

def decode(data,report=None):
    """Return file-local raw series and summaries, not resampled values."""
    report=report or fit.inspect(data)
    if not report.whole or not is_wellness(report,data):
        raise ValueError('unsupported')
    series=defaultdict(dict)
    hrv_summaries={}
    resting={}
    stages={}
    nights=[]
    sleep_scores=[]
    monitor_ref=None
    last_monitor=None
    counters=defaultdict(dict)
    calorie_snapshots=defaultdict(dict)
    fitness=[];train=[]
    def add(key,t,x):
        if t is not None and x is not None:
            series[key][t]=x
    if 318 in report.messages:
        for t,x in solar_samples(data).items():add('solar_intensity',t,x)
    # Device logs can carry unrelated proprietary data; decode solar only.
    for n,v in fit.iter_messages(data,wanted=() if report.file_type==58 else MESSAGES,arrays=(305,306,307,308,314)):
        t=ts(v.get(253))
        if n==229:
            fitness.extend(fitness_record(v))
        elif n in training.MESSAGES:
            train.extend(training.record(n,v))
        elif n==103 and t is not None:
            monitor_ref=t
            last_monitor=None
        elif n==55:
            t=t if t is not None else modular_time(monitor_ref,v.get(26),16)
            if t is None:
                t=modular_time(monitor_ref,v.get(25),8,60)
            if t is not None:
                monitor_ref=t
                last_monitor=t
                add('heart_rate',t,val(v.get(27),255))
            # Some monitoring groups contain multiple activity types at the
            # same timestamp; only inherit an established monitoring time.
            ct=t if t is not None else last_monitor if not any(v.get(k) is not None for k in (253,25,26)) else None
            if ct is not None:
                kind=v.get(5)
                packed=v.get(24)
                if kind is None and isinstance(packed,int):
                    kind=packed&31
                kind=kind if isinstance(kind,int) and 0<=kind<=13 else -1
                fields={name:v[k] for k,name in COUNTER_FIELDS.items()
                        if isinstance(v.get(k),int) and v[k]>=0}
                # FIT cycles is steps only for walking/running. Low-16
                # cycles explicitly stores raw steps; unknown types are
                # accepted only for the step-specific compressed field.
                if kind not in (1,6):
                    fields.pop('cycles',None)
                if kind not in (-1,0,1,6):
                    fields.pop('cycles16',None)
                # The request is walking distance, not combined running,
                # cycling or generic movement. Only type 6 proves walking.
                if kind!=6:
                    fields.pop('distance_cm',None)
                    fields.pop('distance16',None)
                for name in ('moderate','vigorous'):
                    if fields.get(name,0)>1440:
                        fields.pop(name,None)
                if fields:
                    # An interval ending exactly at midnight belongs to the
                    # preceding day (including month/year boundaries).
                    update_counter(counters[(ct-1,kind)],fields)
        elif n==198:
            # Community-documented TrueUp *snapshot* fields, only from
            # already available wellness files. Use the actual snapshot
            # timestamp, never file creation or message generation time.
            # Values below FIT's date_time threshold can be uptime seconds.
            raw=v.get(0)
            if isinstance(raw,int) and raw>=0x10000000:
                fields={key:v[i] for i,key in ((1,'calories'),(4,'active_calories'),(10,'resting_calories'))
                        if isinstance(v.get(i),int) and v[i]>=0}
                if fields:
                    calorie_snapshots[ts(raw)].update(fields)
        elif n==211 and t is not None:
            current=val(v.get(1),255)
            rolling=val(v.get(0),255)
            if current is not None or rolling is not None:
                resting[t]={'current':current,'recorded':rolling}
        elif n==227:
            t=ts(v.get(1)) or t
            add('stress',t,val(v.get(0),100,zero=True))
            # Community-documented stress_level field 3 (body energy).
            # Field 2 is average stress, NOT Body Battery.
            add('body_battery',t,val(v.get(3),100,zero=True))
        elif n==269:
            add('spo2',breathing_stamp(v.get(253)),val(v.get(0),100))
        elif n==297:
            add('respiration',breathing_stamp(v.get(253)),val(v.get(0),scale=100))
        elif n==371:
            add('hrv',t,val(v.get(0),scale=128,zero=True))
        elif n==370 and t is not None:
            row={k:val(v.get(i),scale=128,zero=True) for i,k in enumerate(
                ('weekly_average','last_night_average','last_night_high','baseline_low_upper','baseline_lower','baseline_upper'))}
            status=v.get(6)
            if status in STATUS:
                row['status']=status
            if any(x is not None for x in row.values()):
                hrv_summaries[t]=row
        elif n==275 and t is not None and v.get(0) in STAGES:
            stages[t]=v[0]
        elif n==346:
            score=val(v.get(6),100,zero=True)
            if score is not None:
                sleep_scores.append((t,score))
        elif n in (384,411):
            if n==384:
                start,end=ts(v.get(9)),ts(v.get(11))
                score=val(v.get(2),100,zero=True)
                durations={}
                awake=val(v.get(24),1440,zero=True)
                if awake is None:
                    awake=val(v.get(3),1440,zero=True)
                if awake is not None:
                    durations['1']=awake*60
            else:
                start,end=ts(v.get(10)),ts(v.get(8))
                score=val(v.get(0),100,zero=True)
                durations={}
                for stage,i in ((3,1),(2,2),(4,3),(1,4),(0,5)):
                    duration=val(v.get(i),1440,zero=True)
                    if duration is not None:
                        durations[str(stage)]=duration*60
            if start is not None and end is not None and 0<end-start<=36*3600:
                nights.append(dict(start=start,end=end,score=score,durations=durations,explicit=True))
        elif n in (305,306,307,308,314):
            key,field,maximum,scale,zero={
                305:('spo2',1,100,1,False),306:('stress',1,100,1,True),
                307:('respiration',1,None,100,False),308:('heart_rate',2,255,1,False),
                314:('body_battery',1,100,1,True)}[n]
            if key in BREATHING_KEYS or key=='solar_intensity':
                t=breathing_stamp(v.get(253))
            step=val(v.get(0))
            readings=values(v.get(field))
            if t is not None and (step is not None or len(readings)==1):
                for i,x in enumerate(readings):
                    # Public HSA arrays specify their own encoding bounds.
                    # SpO2 blanks are 240; respiration also has byte-valued
                    # blank/status codes documented in addition to signed
                    # invalid values. Reject those before scaling.
                    if n==305 and (not isinstance(x,int) or not 70<=x<=100):
                        continue
                    if n==307 and (not isinstance(x,int) or x in (240,252,253,254,255)
                                   or not 100<=x<=10000):
                        continue
                    add(key,t+i*(step or 0),val(x,maximum,scale,zero))
    # Keep un-timed score only if it can be associated unambiguously with
    # one night in this file. Don't invent a calendar date from a missing timestamp.
    if len(nights)==1 and nights[0]['score'] is None:
        candidates=[s for t,s in sleep_scores if t is None or nights[0]['start']<=t<=nights[0]['end']]
        if len(set(candidates))==1:
            nights[0]['score']=candidates[0]
    # A sleep file may contain only stage transitions. They define intervals
    # up to the last transition, not a confirmed final wake-up.
    if not nights and stages:
        groups=[]
        for t in sorted(stages):
            if not groups or t-groups[-1][-1]>12*3600:
                groups.append([])
            groups[-1].append(t)
        for group in groups:
            start,end=group[0],group[-1]
            score=sleep_scores[-1][1] if len(groups)==1 and len(sleep_scores)==1 else None
            nights.append(dict(start=start,end=end,score=score,durations={},explicit=False))
    all_times=[t for points in series.values() for t in points]
    all_times.extend(t for t,_ in counters)
    all_times.extend(calorie_snapshots)
    all_times.extend(t for t,_,_ in fitness)
    all_times.extend(t for t,_,_,_ in train)
    all_times.extend(resting);all_times.extend(hrv_summaries);all_times.extend(stages)
    all_times.extend(t for t,_ in sleep_scores if t is not None)
    all_times.extend(t for night in nights for t in (night['start'],night['end']))
    if not all_times and report.created:
        all_times.append(report.created)
    return dict(file_type=report.file_type,created=report.created or 0,
                first=min(all_times) if all_times else None,last=max(all_times) if all_times else None,
                series={k:sorted(p.items()) for k,p in series.items()},
                counters=[[t,k,row] for (t,k),row in sorted(counters.items())],
                calorie_snapshots=sorted(calorie_snapshots.items()),fitness=fitness,training=train,
                resting=sorted(resting.items()),hrv_summaries=sorted(hrv_summaries.items()),
                stages=sorted(stages.items()),nights=nights,sleep_scores=[(t,v) for t,v in sleep_scores if t is not None], message_ids=sorted(report.messages))

def days(decoded):
    """Index real calendar dates, including overnight recordings assigned to wake date."""
    dates=set()
    for points in decoded['series'].values():
        dates.update(day_key(t) for t,_ in points)
    dates.update(day_key(t) for t,_,_ in decoded.get('counters',[]))
    dates.update(day_key(t) for t,_ in decoded.get('calorie_snapshots',[]))
    dates.update(day_key(t) for t,_,_ in decoded.get('fitness',[]))
    dates.update(day_key(t) for t,_,_,_ in decoded.get('training',[]))
    dates.update(day_key(t) for key in ('resting','hrv_summaries') for t,_ in decoded[key])
    dates.update(day_key(n['end']) for n in decoded['nights'])
    dates.update(day_key(t) for t,_ in decoded.get('sleep_scores',[]))
    if not dates and decoded['first'] is not None:
        dates.add(day_key(decoded['first']))
    return sorted(dates,reverse=True)

def thin(points,limit=1200):
    """Preserve actual representative min/max values and endpoints, not averages.
    Daily heart-rate streams can exceed 1440 samples."""
    if len(points)<=limit:
        return points
    group=math.ceil(len(points)/((limit-2)//2))
    reduced=[points[0]]
    for i in range(1,len(points)-1,group):
        chunk=points[i:min(i+group,len(points)-1)]
        if chunk:
            low=min(chunk,key=lambda p:p[1]);high=max(chunk,key=lambda p:p[1])
            reduced.extend(sorted({tuple(low),tuple(high)}))
    reduced.append(points[-1])
    return reduced

def chart(key,year_start,year_end,points,meta,unit='clock'):
    _,en,de,u,color,gap=meta
    data=[[t-year_start,v] for t,v in sorted(points.items()) if year_start<=t<year_end]
    measured={}
    if data:
        nums=[p[1] for p in data]
        measured={'minimum':min(nums),'maximum':max(nums),'sample_average':sum(nums)/len(nums),'latest':nums[-1]}
        if key in BREATHING_KEYS or key=='solar_intensity':
            measured.update(sample_count=len(nums),first_stamp=year_start+data[0][0],
                            latest_stamp=year_start+data[-1][0])
    result=dict(key=key,en=en,de=de,unit=u,color=color,measured=measured,
                points=thin(data),xunit=unit,xmax=year_end-year_start,gap=gap)
    if key in ('stress','body_battery'):
        result['range']=[0,100]
    if key=='solar_intensity' and data:
        result['range']=[0,max(100,measured['maximum'])]
    if unit=='clock':
        # The labels show the actual local clock, including DST hour repeats.
        result['ticks']=[[int((year_end-year_start)*i/4),dt.datetime.fromtimestamp(year_start+(year_end-year_start)*i/4).strftime('%H:%M')] for i in range(5)]
    return result

def sleep_payload(night,stages):
    start,end=night['start'],night['end']
    selected=[(t,s) for t,s in sorted(stages.items()) if start<=t<=end]
    # If a summary defines the start, there may be a stage that precedes
    # but does not belong to this night. Never fill the initial unknown gap.
    segments=[]
    for i,(t,s) in enumerate(selected):
        stop=selected[i+1][0] if i+1<len(selected) else end
        if stop>t:
            segments.append([t-start,stop-start,s])
    totals=defaultdict(float)
    for a,b,s in segments:
        totals[str(s)]+=b-a
    totals.update(night['durations']) # recorded durations take precedence
    ticks=[[int((end-start)*i/4),dt.datetime.fromtimestamp(start+(end-start)*i/4).strftime('%H:%M')] for i in range(5)]
    return dict(start=start,end=end,explicit=night['explicit'],score=night.get('score'),durations=dict(totals),
                points=[],segments=segments,xmax=max(1,end-start),ticks=ticks,
                stages=[dict(value=s,en=en,de=de,color=c) for s,(en,de,c) in STAGES.items()],
                en='Sleep stages',de='Schlafphasen',key='sleep',unit='',color='#72bce8')

def merge(files):
    """Merge overlapping files once, newest FIT creation, then confirmed same-file revision, winning
    timestamp conflicts. Shared by daily charts and period statistics."""
    points=defaultdict(dict)
    resting={};statuses={};stages={};nights=defaultdict(dict);scores={}
    diagnostics=set();counters=defaultdict(dict);calorie_snapshots=defaultdict(dict)
    for f in sorted(files,key=lambda f:(f.get('created',0),f.get('revision_order',0),f.get('id',''))):
        diagnostics.update(f.get('message_ids',[]))
        for key,data in f['series'].items():
            points[key].update(data)
        # Merge individual fields, not whole records; duplicates from the
        # same or overlapping files must not add another interval credit.
        for t,k,row in f.get('counters',[]):
            update_counter(counters[(t,k)],row)
        for t,row in f.get('calorie_snapshots',[]):
            calorie_snapshots[t].update(row)
        scores.update(f.get('sleep_scores',[]))
        resting.update(f['resting']);statuses.update(f['hrv_summaries']);stages.update(f['stages'])
        for n in f['nights']:
            by_day=nights[day_key(n['end'])]
            k=(n['start'],n['end'])
            old=by_day.get(k)
            if old:
                n=dict(n,durations={**old['durations'],**n['durations']},score=n['score'] if n['score'] is not None else old['score'],explicit=n['explicit'] or old['explicit'])
            by_day[k]=n
    return dict(points=points,resting=resting,statuses=statuses,stages=stages,
                nights=nights,scores=scores,diagnostics=diagnostics,counters=counters,
                calorie_snapshots=calorie_snapshots)

def accumulated(rows,key):
    """Build a day-to-date series from distinct activity-type counters.

    FIT monitoring totals are daily accumulators by activity type. Take
    changes within each stream (including the first daily value), not the
    sum of successive readings. A decreasing full counter has an unknown
    reset/correction: preserve recorded progress and restart at its new
    baseline, flagging the day as incomplete rather than inventing steps.
    """
    streams=defaultdict(list)
    for t,k,r in rows:
        if key=='steps':
            raw=r.get('cycles')
            low=r.get('cycles16')
            if raw is not None or low is not None:
                streams[k].append((t,raw if raw is not None else low,raw is None))
        elif key in r:
            streams[k].append((t,r[key],False))
    if not streams:
        return None
    # Untyped totals may overlap typed values. Do not add them together.
    # Generic compressed steps (type 0) can be an unclassified aggregate.
    typed={k:v for k,v in streams.items() if k!=-1 and (key!='steps' or k in (1,6))}
    partial=bool(typed and len(typed)!=len(streams))
    if typed:
        streams=typed
    elif key=='steps' and -1 in streams and 0 in streams:
        streams={-1:streams[-1]}
        partial=True
    increments=defaultdict(int)
    for readings in streams.values():
        previous=None
        for t,raw,compressed in readings:
            if compressed and previous is not None:
                # Restore low 16 bits from the same activity/day. Only
                # recognize rollover near the boundary, not a random reset.
                value=(previous//65536)*65536+raw
                if value<previous and previous%65536>=61440 and raw<=4096:
                    value+=65536
            else:
                value=raw
            if previous is None:
                delta=value
            elif value>=previous:
                delta=value-previous
            else:
                delta=0
                partial=True
            increments[t]+=delta
            previous=value
    total=0;points={}
    for t,delta in sorted(increments.items()):
        total+=delta
        points[t]=total
    return dict(points=points,total=total,partial=partial)

def monitoring_resting(rows,totals):
    """Subtract only matched daily cumulative calorie readings.

    Field 1 and field 19 can be classified by activity type. Never subtract
    independent daily aggregates with different coverage or timestamps.
    Pair within each selected type and timestamp, then sum the distinct
    streams' latest compatible pairs (not every cumulative sample).
    """
    streams=defaultdict(list)
    for t,k,r in rows:
        if 'calories' in r or 'active_calories' in r:
            streams[k].append((t,r))
    if not streams:
        return None
    # Match the existing per-metric aggregate policy. An untyped aggregate
    # and activity-specific counters cannot be added or subtracted together.
    selected={}
    partial=False
    for key in CALORIE_KEYS[:2]:
        kinds={k for k,records in streams.items() if any(key in r for _,r in records)}
        typed=kinds-{-1}
        if typed and -1 in kinds:
            partial=True
        selected[key]=typed or kinds
    a,b=(selected[key] for key in CALORIE_KEYS[:2])
    if a!=b:
        partial=True
    pairs=defaultdict(dict)
    endpoints={}
    for k in sorted(a&b):
        latest={};last_pair=None;last_rest=None;broken=False
        for t,r in streams[k]:
            # A counter correction/reset makes matching later epochs unsafe:
            # keep only the valid prefix of this type for a partial subtotal.
            for field in CALORIE_KEYS[:2]:
                if field in r and field in latest and r[field]<latest[field][1]:
                    broken=True
                if field in r:
                    latest[field]=(t,r[field])
            if broken:
                partial=True
                continue
            total,active=r.get('calories'),r.get('active_calories')
            if total is None or active is None:
                continue
            if total<active:
                partial=True
                continue
            rest=total-active
            if last_rest is not None and rest<last_rest:
                # The watch corrected/rounded one of the values. Keep the
                # latest compatible pair and label the result partial.
                partial=True
            last_rest=rest
            last_pair=(t,total,active)
            pairs[t][k]=(total,active)
        if last_pair is None:
            partial=True
            continue
        endpoints[k]=last_pair
        if any(latest[key][0]!=last_pair[0] for key in CALORIE_KEYS[:2]):
            partial=True
    if not pairs:
        # Keep a compatible untyped pair as a fallback if the typed streams
        # could not be matched. Its coverage is uncertain in mixed files.
        if -1 in streams and len(streams)>1:
            fallback=monitoring_resting([(t,-1,r) for t,r in streams[-1]],totals)
            if fallback is not None:
                fallback['partial']=True
                return fallback
        return None
    points={};seen={}
    for t,updates in sorted(pairs.items()):
        seen.update(updates)
        points[t]=sum(total-active for total,active in seen.values())
    total=sum(v[1] for v in endpoints.values())
    active=sum(v[2] for v in endpoints.values())
    # If existing separate calorie metrics have extra data or reset epochs,
    # this remains a matched subtotal, not the difference of those totals.
    for key,value in (('calories',total),('active_calories',active)):
        current=totals.get(key)
        if current is None or current['partial'] or current['total']!=value:
            partial=True
    return dict(points=points,total=total-active,partial=partial,derived=True,
                calorie_source='monitor',paired_total=total,paired_active=active,
                paired_resting=total-active,through=max(points)+1)

def snapshot_calories(snapshots):
    """Read local cumulative TrueUp calorie snapshots as one alternative source.

    A snapshot can report total, active and directly recorded resting kcal.
    Complete missing components only from the other two *in that snapshot*.
    Never manufacture a value from the metabolic-rate field or a workout.
    """
    series=defaultdict(dict)
    partial=defaultdict(bool);latest={};last={}
    for t,row in sorted(snapshots):
        vals={k:row[k] for k in CALORIE_KEYS if k in row}
        raw=set(vals)
        total=vals.get('calories');active=vals.get('active_calories');rest=vals.get('resting_calories')
        # Validate same-snapshot identity. If the reported components are
        # inconsistent, keep their explicitly recorded values but never fill
        # in a missing component or claim an exact split.
        consistent=((total is None or active is None or total>=active) and
                    (total is None or rest is None or total>=rest) and
                    (len(vals)!=3 or total==active+rest))
        if consistent and len(vals)==2:
            if total is None:
                vals['calories']=active+rest
            elif active is None:
                vals['active_calories']=total-rest
            elif rest is None:
                vals['resting_calories']=total-active
        for key,value in vals.items():
            if not consistent or (key in last and value<last[key]):
                partial[key]=True
            last[key]=value
            series[key][t]=value
            item=dict(total=value,derived=key not in raw,calorie_source='snapshot',through=t)
            if key=='resting_calories' and consistent and len(vals)==3:
                item.update(paired_total=vals['calories'],paired_active=vals['active_calories'],
                            paired_resting=value)
            latest[key]=item
    return {key:dict(item,points=series[key],partial=partial[key])
            for key,item in latest.items()}

def select_calories(rows,snapshots,totals):
    """Select one source per kcal metric/day; do not sum overlapping sources."""
    rest=monitoring_resting(rows,totals)
    if rest is not None:
        totals['resting_calories']=rest
    candidates=snapshot_calories(snapshots)
    for key,item in candidates.items():
        current=totals.get(key)
        # Compare actual sample times: monitoring intervals are indexed at
        # timestamp - 1, whereas TrueUp snapshots use their snapshot time.
        previous_time=current.get('through',max(current['points'])+1) if current else 0
        if (current is None or
                ((not item['partial'] or current['partial']) and item['through']>=previous_time) or
                (key=='resting_calories' and current['partial'] and
                 not item['partial'] and not item['derived'])):
            totals[key]=item
    # Source metadata is explicit even for the established monitoring bars.
    for key in CALORIE_KEYS:
        if key in totals:
            item=totals[key]
            item.setdefault('calorie_source','monitor')
            item.setdefault('derived',False)
            item.setdefault('through',max(item['points'])+1)
    return totals

def walking_distance(rows):
    """Daily walking counter (FIT 55 fields 2/8, centimetres).
    
    Full counters anchor the day. Expand compressed low-16 values using
    the smallest compatible forward change. A wrap is 655.36 m, so a long
    gap may hide several wraps: don't guess them. A later full reading
    resolves the high bits. If full counters decrease, preserve only the
    largest verified daily counter (not a sum of reset/correction epochs)
    and flag the day partial.
    """
    readings=[(t,r.get('distance_cm'),r.get('distance16'))
              for t,k,r in rows if k==6 and ('distance_cm' in r or 'distance16' in r)]
    if not readings:
        return None
    full_high=0;previous=None;previous_t=None;last_full=None
    partial=False;uncertain=False;points={}
    for t,full,low in readings:
        if full is not None:
            if last_full is not None and full<last_full:
                # Cannot distinguish a reset (new epoch) from a correction.
                # Preserve the largest confirmed daily counter; never add
                # potentially duplicated epochs together.
                partial=True
            elif previous is not None and full<previous:
                # The full counter supersedes a mistaken low-bit expansion.
                # Preserve the authoritative total, not the inflated guess.
                partial=True
            previous=last_full=full
            full_high=max(full_high,full)
            uncertain=False
        elif previous is None:
            # Unknown high bits in an initial compressed record.
            previous=low
            uncertain=True
        else:
            delta=(low-previous%DISTANCE_MODULO)%DISTANCE_MODULO
            possible=MAX_WALK_CM_PER_SECOND*max(0,t-previous_t)
            if delta>possible:
                # Could be a correction/reset rather than a wrap; omit this
                # compressed reading rather than add an implausible jump.
                uncertain=True
                continue
            if possible>=delta+DISTANCE_MODULO:
                # More than one expansion is possible. Only the minimal
                # compatible increase is shown until an absolute anchor.
                uncertain=True
            previous+=delta
        previous_t=t
        points[t]=max(full_high,previous)/100000
    if not points:
        return None
    return dict(points=points,total=list(points.values())[-1],partial=partial or uncertain)

def floor_estimate(rows):
    """Daily vertical ascent -> estimated whole floors, not watch credits.

    Community field 35 is a *global* daily ascent in millimetres. It can
    recur on multiple activity types; treat it as one counter, never add
    per-type copies or activity-file elevation gain.
    """
    by_time=defaultdict(set)
    for t,k,row in rows:
        if 'daily_ascent_mm' in row:
            by_time[t].add(row['daily_ascent_mm'])
    if not by_time:
        return None
    previous=None;total=0;points={};partial=False
    for t,choices in sorted(by_time.items()):
        # Conflicting same-time copies can't be summed. Prefer the smaller
        # observed value conservatively and mark ambiguous readings partial.
        if len(choices)>1:
            partial=True
        raw=min(choices)
        if previous is not None and raw<previous:
            partial=True
        # A reset/correction or stale copy cannot justify adding another
        # epoch. Keep the highest verified daily ascent, conservatively.
        total=max(total,raw)
        previous=raw
        points[t]=total//MM_PER_FLOOR
    return dict(points=points,total=total//MM_PER_FLOOR,partial=partial,
                estimated=True,ascent_m=total/1000)

def intensity_credits(rows):
    # Minutes 33/34 describe credits in the logging interval, not a
    # cumulative weekly total. A record with just one component provides
    # that component only; an absent record never establishes a zero day.
    intervals=defaultdict(dict)
    for t,k,r in rows:
        if 'moderate' in r or 'vigorous' in r:
            intervals[t][k]=r
    if not intervals:
        return None
    moderate=vigorous=0;points={};partial=False
    for t,types in sorted(intervals.items()):
        # Avoid overlapping aggregate/type records at the same time.
        selected=[r for k,r in types.items() if k!=-1]
        if selected and -1 in types:
            partial=True
        for r in selected or list(types.values()):
            moderate+=r.get('moderate',0)
            vigorous+=r.get('vigorous',0)
        points[t]=moderate+2*vigorous
    return dict(points=points,total=moderate+2*vigorous,partial=partial,
                moderate=moderate,vigorous=vigorous)

def counter_days(merged,first,end):
    """Single shared aggregation for daily, weekly, monthly and yearly views."""
    groups=defaultdict(list);snapshot_days=defaultdict(list)
    for (t,k),row in sorted(merged.get('counters',{}).items()):
        if first<=t<end:
            groups[day_key(t)].append((t,k,row))
    for t,row in sorted(merged.get('calorie_snapshots',{}).items()):
        if first<=t<end:
            snapshot_days[day_key(t)].append((t,row))
    result={}
    for day in sorted(set(groups)|set(snapshot_days)):
        rows=groups[day]
        by_metric={}
        for key,*_ in COUNTERS:
            if key=='walking_distance':
                item=walking_distance(rows)
            elif key=='floors_climbed':
                item=floor_estimate(rows)
            elif key=='intensity_minutes':
                item=intensity_credits(rows)
            elif key=='resting_calories':
                continue
            else:
                item=accumulated(rows,key)
            if item is not None:
                by_metric[key]=item
        select_calories(rows,snapshot_days[day],by_metric)
        if by_metric:
            result[day]=by_metric
    return result

def sleep_for_day(nights,stages):
    """Deduplicate overlapping night reports using the same rules in both views."""
    # Suppress stage-only duplicate when explicit window from a separate file
    # covers that same night. Preserve naps/non-overlapping recordings.
    explicit=[n for n in nights.values() if n['explicit']]
    chosen=[n for n in nights.values() if n['explicit'] or not any(
        min(n['end'],e['end'])>max(n['start'],e['start']) for e in explicit)]
    # Collapse overlapping explicit sleep reports from multiple updated files,
    # choosing the latest-ending record with a deterministic tie break.
    chosen.sort(key=lambda n:(n['end'],n['start']),reverse=True)
    unique=[]
    for n in chosen:
        if not any(min(n['end'],u['end'])>max(n['start'],u['start']) for u in unique):
            unique.append(n)
    return [sleep_payload(n,stages) for n in sorted(unique,key=lambda n:n['start'])]

def daily(day,files,fitness_files=None,now=None):
    """Produce the day view using actual measurement times."""
    start,end=day_bounds(day)
    merged=merge(files)
    points=merged['points'];resting=merged['resting'];statuses=merged['statuses']
    scores=merged['scores'];diagnostics=merged['diagnostics']
    sleep=sleep_for_day(merged['nights'].get(day,{}),merged['stages'])
    metrics=[]
    for meta in METRICS:
        key=meta[0]
        if key=='hrv':
            if sleep:
                a=min(n['start'] for n in sleep);b=max(n['end'] for n in sleep)+1
            else:
                a,b=start,end
        else:
            a,b=start,end
        item=chart(key,a,b,points[key],meta)
        if item['points']:
            metrics.append(item)
    totals=[]
    counters=counter_days(merged,start,end).get(day,{})
    for meta in COUNTERS:
        key=meta[0]
        if key in counters:
            entry=counters[key]
            item=chart(key,start,end,entry['points'],meta)
            item['measured']={'recorded':entry['total']}
            item['counter']=True
            item['range']=[0,max(0.01 if key=='walking_distance' else 1,max(entry['points'].values())*1.05)]
            item['partial']=entry['partial']
            item['through']=entry.get('through',max(entry['points'])+1)
            if key in CALORIE_KEYS:
                item['derived']=entry['derived']
                item['calorie_source']=entry['calorie_source']
                for field in ('paired_total','paired_active','paired_resting'):
                    if field in entry:
                        item['measured'][field]=entry[field]
            if key=='floors_climbed':
                item['estimated']=True
                item['measured']['ascent_m']=entry['ascent_m']
            if key=='intensity_minutes':
                item['moderate']=entry['moderate']
                item['vigorous']=entry['vigorous']
            totals.append(item)
    today_rest=[(t,v) for t,v in resting.items() if start<=t<end]
    today_status=[(t,v) for t,v in statuses.items() if start<=t<end]
    # One recorded last-night summary per local date. Use the actual 7-day
    # average reported by the watch, not a recomputed medical status.
    trend_start=dt.date.fromisoformat(day)-dt.timedelta(days=6)
    perdate={}
    for t,v in sorted(statuses.items()):
        d=dt.datetime.fromtimestamp(t).date()
        if trend_start<=d<=dt.date.fromisoformat(day):
            perdate[d]=v
    trend={}
    for d,v in perdate.items():
        x=(d-trend_start).days
        if v.get('last_night_average') is not None:
            trend[x]=v['last_night_average']
    status=max(today_status,default=(0,{}),key=lambda p:p[0])[1]
    result=dict(date=day,metrics=metrics,totals=totals,sleep=sleep,
                fitness=fitness_cards(day,files if fitness_files is None else fitness_files),
                training=training.daily_cards(day,files if fitness_files is None else fitness_files),
                resting=max(today_rest,default=(0,{}),key=lambda p:p[0])[1],
                hrv_status=status,message_ids=sorted(diagnostics))
    if now is not None and day_key(now)==day:
        # Comparison to the native watch glance, not a reconstruction of its
        # firmware graph. Exactly six elapsed hours even across local midnight
        # or a daylight-saving transition; no interpolation or fabricated zero.
        stop=int(now)+1
        meta=next(m for m in METRICS if m[0]=='solar_intensity')
        rolling=chart('solar_intensity',stop-21600,stop,points['solar_intensity'],meta)
        result['solar_six_hours']=rolling
    dated_scores=[(t,v) for t,v in scores.items() if start<=t<end]
    if dated_scores:
        result['sleep_score']=max(dated_scores)[1]
    if trend:
        result['hrv_trend']=dict(key='hrv_trend',en='Nightly HRV · 7 days',de='Nächtliche HFV · 7 Tage',
            unit='ms',color='#ab96e8',measured={},points=sorted(trend.items()),xmax=6,xunit='days',
            gap=1,ticks=[[i,(trend_start+dt.timedelta(days=i)).strftime('%d.%m.')] for i in (0,2,4,6)])
    return result
