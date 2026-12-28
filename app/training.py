# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode and display watch-recorded training estimates, not Firstbeat models.

Garmin-specific FIT fields are documented by the Gadgetbridge community
profile. See README for the pinned references and provisional status codes.
No inferred status, automatic recovery countdown, or rolling load algorithm.
"""
import datetime as dt
from collections import defaultdict, Counter
import fit

MESSAGES=frozenset((79,140,232,284,357,369,378))
# Status values 0/2/3/6 are provisional community mappings. Missing field 2
# does not demonstrate No Status or Paused. An unknown explicit code is kept.
STATUS={
    0:('No status*','Kein Status*','#8996a1'),
    1:('Detraining','Formverlust','#88a3d4'),
    2:('Unproductive*','Unproduktiv*','#be94df'),
    3:('Overreaching*','Überbelastung*','#e68483'),
    4:('Maintaining','Formerhalt','#66a9d8'),
    5:('Recovery','Erholung','#51cbb1'),
    6:('Peaking*','Höchstform*','#e5bd70'),
    7:('Productive','Produktiv','#99ce85'),
    8:('Strained','Belastet','#da9a79'),
    9:('Unknown code','Unbekannter Code','#b2b5b9'),
}
PROVISIONAL=frozenset((0,2,3,6))
METRICS=(
    ('training_readiness','Training readiness','Trainingsbereitschaft','score','#91c9a0'),
    ('training_status','Training status','Trainingszustand','','#ab96e8'),
    ('acute_load','Acute training load','Akute Trainingsbelastung','load','#51cbb1'),
    ('weekly_load','7-day training load','7-Tage-Trainingsbelastung','load','#63b9e8'),
    ('chronic_load','Chronic training load','Chronische Trainingsbelastung','load','#ab96e8'),
    ('recovery_time','Recovery time','Erholungszeit','h','#e5aa66'),
)

def absolute(raw):
    if isinstance(raw,int) and 0x10000000<=raw<0xffffffff:
        return raw+fit.FIT_EPOCH_OFFSET
    return None

def record(n,v):
    """Emit (UTC timestamp, metric, raw value, source priority).

    At equal timestamps prefer dedicated metric records to auxiliary echoes.
    Source priority never replaces a newer measurement with an older one.
    """
    t=absolute(v.get(1) if n==284 else v.get(253))
    if t is None:
        return []
    fields={
        232:((2,'training_status',4),(5,'weekly_load',4)),
        378:((3,'acute_load',4),(4,'chronic_load',4)),
        284:((0,'recovery_time',4),),
        357:((2,'recovery_time',3),),
        369:((0,'training_readiness',4),(7,'recovery_time',2),(22,'acute_load',2)),
        140:((9,'recovery_time',2),),
        # User metrics' remaining recovery field is a dated observed
        # estimate, not the previous activity's original recovery duration.
        79:((8,'recovery_time',1),),
    }.get(n,())
    out=[]
    for field,key,priority in fields:
        value=v.get(field)
        # Garmin publishes a readiness score on the scale 1–100.
        # Zero is not a recorded readiness score (unlike recovery/load).
        minimum=1 if key=='training_readiness' else 0
        maximum=100 if key=='training_readiness' else 254 if key=='training_status' else 65534
        if isinstance(value,int) and minimum<=value<=maximum:
            out.append((t,key,value,priority))
    return out

def merge(files):
    """Resolve overlapping FITs by real timestamp, priority, then source date."""
    resolved=defaultdict(dict)
    for f in sorted(files,key=lambda f:(f.get('created') or 0,f.get('id',''))):
        for t,key,value,priority in f.get('training',[]):
            old=resolved[key].get(t)
            if old is None or priority>=old[1]:
                resolved[key][t]=(value,priority)
    return {key:{t:v for t,(v,_) in points.items()} for key,points in resolved.items()}

def day_key(t):
    return dt.datetime.fromtimestamp(t).date().isoformat()

def latest_by_day(points):
    daily={}
    for t,value in sorted(points.items()):
        daily[day_key(t)]=(t,value)
    return daily

def category(value):
    return value if value in STATUS and value!=9 else 9

def categories(codes):
    return [dict(value=code,en=STATUS[code][0],de=STATUS[code][1],color=STATUS[code][2])
            for code in sorted(set(codes))]

def display_value(key,value):
    return value/60 if key=='recovery_time' else value

def readiness_band(score):
    """Garmin's published Instinct 2 score bands; not a decoded level field,
    nor a derived readiness score or individualized training recommendation."""
    if score>=95:
        return 'Prime','Optimal'
    if score>=75:
        return 'High','Hoch'
    if score>=50:
        return 'Moderate','Mäßig'
    if score>=25:
        return 'Low','Niedrig'
    return 'Poor','Schlecht'

def measured_latest(key,entries):
    """Entries sorted by date, carrying raw value and actual timestamp."""
    day,t,value=entries[-1]
    result=dict(latest=display_value(key,value),latest_day=day,latest_stamp=t)
    if key=='training_status':
        code=category(value)
        result.update(latest_code=value,latest_en=STATUS[code][0],latest_de=STATUS[code][1],
                      provisional=value in PROVISIONAL)
    elif key=='training_readiness':
        band_en,band_de=readiness_band(value)
        result.update(band_en=band_en,band_de=band_de)
    return result

def status_chart(entries,index,meta,ticks,xmax):
    key,en,de,unit,color=meta
    pts=[(index[d],category(v)) for d,_,v in entries]
    observed=Counter(v for _,v in pts)
    cats=categories(observed)
    z=measured_latest(key,entries)
    z.update(days=len(pts),counts=[observed[c['value']] for c in cats],
             provisional_days=sum(v in PROVISIONAL for _,_,v in entries))
    return dict(key=key,en=en,de=de,unit=unit,color=color,training_trend=True,
                mode='training_status',points=pts,ticks=ticks,xmax=xmax,
                measured=z,categories=cats)

def daily_cards(day,files):
    """Show the last known reading as of the selected date, plus 30 days of
    recorded updates. Recovery time is an estimate at the recorded moment,
    never a live countdown. Intraday updates are shown when available."""
    d=dt.date.fromisoformat(day)
    start=d-dt.timedelta(days=29)
    dates=[(start+dt.timedelta(days=i)).isoformat() for i in range(30)]
    index={x:i for i,x in enumerate(dates)}
    ticks=[[i,(start+dt.timedelta(days=i)).strftime('%d.%m.')] for i in (0,7,14,21,29)]
    points=merge(files)
    cards=[]
    for meta in METRICS:
        key,en,de,unit,color=meta
        series=points.get(key,{})
        entries=[(date,t,v) for date,(t,v) in sorted(latest_by_day(series).items()) if date<=day]
        if not entries:
            continue
        recent=[e for e in entries if e[0] in index]
        z=measured_latest(key,entries)
        if key=='training_status':
            if recent:
                card=status_chart(recent,index,meta,ticks,29)
                card['measured'].update(z)
            else:
                card=dict(key=key,en=en,de=de,unit=unit,color=color,training_trend=True,
                          mode='training_status',points=[],ticks=ticks,xmax=29,measured=z)
        else:
            card=dict(key=key,en=en,de=de,unit=unit,color=color,training_trend=True,
                      points=[(index[date],display_value(key,v)) for date,_,v in recent],
                      xunit='days',xmax=29,gap=1,ticks=ticks,measured=z)
            if key=='training_readiness':
                card['range']=[0,100]
            if key in ('recovery_time','training_readiness'):
                lo=int(dt.datetime.combine(d,dt.time()).timestamp())
                hi=int(dt.datetime.combine(d+dt.timedelta(days=1),dt.time()).timestamp())
                actual=[(t-lo,display_value(key,v)) for t,v in sorted(series.items()) if lo<=t<hi]
                if key=='training_readiness':
                    z['updates_today']=len(actual)
                    if actual:
                        z.update(today_minimum=min(v for _,v in actual),today_maximum=max(v for _,v in actual))
                if len(actual)>1:
                    # Discrete observations: never draw a synthetic countdown
                    # or invent readiness between independent watch estimates.
                    card['intraday']=dict(key=key,en=en+' · recorded updates',
                        de=de+' · erfasste Aktualisierungen',unit=unit,color=color,
                        points=actual,xunit='clock',xmax=hi-lo,gap=1,
                        ticks=[[int((hi-lo)*i/4),dt.datetime.fromtimestamp(lo+(hi-lo)*i/4).strftime('%H:%M')] for i in range(5)])
                    if key=='training_readiness':
                        card['intraday']['range']=[0,100]
        cards.append(card)
    return cards

def period_charts(files,days,first,end):
    """Use one latest actual estimate per day. Training load is a rolling
    value, not summed across days. Status is a discrete category."""
    index={d:i for i,d in enumerate(days)}
    n=len(days)
    ticks=[[i,dt.date.fromisoformat(days[i]).strftime('%d.%m.')]
           for i in dict.fromkeys(round((n-1)*j/4) for j in range(5))]
    charts=[];covered=set()
    merged=merge(files)
    for meta in METRICS:
        key,en,de,unit,color=meta
        entries=[(d,t,v) for d,(t,v) in sorted(latest_by_day(merged.get(key,{})).items())
                 if d in index and first<=t<end]
        if not entries: continue
        covered.update(index[d] for d,_,_ in entries)
        if key=='training_status':
            c=status_chart(entries,index,meta,ticks,n-1)
            c.update(en=en+' · last recorded per day',de=de+' · letzter Tageswert')
        else:
            pts=[(index[d],display_value(key,v)) for d,_,v in entries]
            vals=[v for _,v in pts]
            z=measured_latest(key,entries)
            z.update(days=len(pts),minimum=min(vals),maximum=max(vals))
            c=dict(key=key,en=en+' · last recorded per day',de=de+' · letzter Tageswert',
                   unit=unit,color=color,training_trend=True,mode='line',points=pts,ticks=ticks,
                   xmax=n-1,measured=z)
            if key=='training_readiness':
                # One latest score per day. Weight recorded days equally,
                # not the number of times the watch recalculated the score.
                z['mean']=sum(vals)/len(vals)
                c['range']=[0,100]
        charts.append(c)
    return charts,covered
