# SPDX-License-Identifier: GPL-3.0-or-later
"""Local calendar-week/month/year statistics from original FIT metadata and samples."""
import datetime as dt
import calendar
from collections import defaultdict
import math
import wellness
import training

def bounds(mode,anchor):
    """A Monday-first calendar week, calendar month or calendar year; end exclusive."""
    day=dt.date.fromisoformat(anchor)
    if mode=='week':
        start=day-dt.timedelta(days=day.weekday())
        stop=start+dt.timedelta(days=7)
        previous=start-dt.timedelta(days=7)
    elif mode=='month':
        start=day.replace(day=1)
        stop=start+dt.timedelta(days=calendar.monthrange(start.year,start.month)[1])
        previous=(start-dt.timedelta(days=1)).replace(day=1)
    elif mode=='year':
        start=dt.date(day.year,1,1)
        stop=dt.date(day.year+1,1,1)
        previous=dt.date(day.year-1,1,1)
    else:
        raise ValueError('unsupported period')
    return start,stop,previous

def dates(start,stop):
    return [(start+dt.timedelta(days=i)).isoformat() for i in range((stop-start).days)]

def axis(days):
    # At phone widths use four or five labels, not one label per day.
    n=len(days)
    ticks=list(dict.fromkeys(round((n-1)*i/4) for i in range(5)))
    return [[x,dt.date.fromisoformat(days[x]).strftime('%d.%m.')] for x in ticks]

def finite(v):
    return isinstance(v,(int,float)) and math.isfinite(v) and v>=0

def metric(key,en,de,unit,color,points,days,mode='line',limits=None,ranges=None,measured=None):
    """A daily statistic is one actual aggregate per day. Omitted x is missing."""
    pts=sorted((int(x),v) for x,v in points.items() if finite(v))
    nums=[v for _,v in pts]
    if measured is None and nums:
        measured=dict(days=len(nums),mean=sum(nums)/len(nums),minimum=min(nums),maximum=max(nums))
    chart=dict(key=key,en=en,de=de,unit=unit,color=color,mode=mode,
               points=pts,ticks=axis(days),xmax=len(days)-1,measured=measured or {})
    if limits is not None: chart['range']=limits
    if ranges: chart['ranges']=[(i,*r) for i,r in sorted(ranges.items())]
    return chart

def activities(rows,days,today):
    """Use exactly the activity date in list/calendar (FIT creation preferred).
    Count is a count of locally imported workouts, not all workouts on the watch.
    Known sums for distance/time/ascent; a missing field is not a recorded zero."""
    index={d:i for i,d in enumerate(days)}
    buckets=defaultdict(list)
    unique=set()
    for r in rows:
        day=r.get('day') or (wellness.day_key(r['stamp']) if r.get('stamp') else None)
        if day not in index or r.get('kind')!='activity' or r['id'] in unique:
            continue
        unique.add(r['id']);buckets[index[day]].append(r)
    count={i:len(buckets[i]) for i,d in enumerate(days) if d<=today or i in buckets}
    active=sum(bool(v) for v in count.values())
    result=dict(count=sum(count.values()),active_days=active,sports=[],charts=[])
    result['charts'].append(metric('activity_count','Activities per day','Aktivitäten pro Tag','count','#e5aa66',
                                   count,days,'bar',measured={'total':result['count']}))
    for field,key,en,de,unit,color,scale in (
        ('metres','distance','Distance per day','Distanz pro Tag','km','#63b9e8',1000),
        ('seconds','duration','Active time per day','Aktivzeit pro Tag','h','#51cbb1',3600),
        ('up','ascent','Ascent per day','Aufstieg pro Tag','m','#ab96e8',1)):
        pts={};included=0;total_raw=0;coverage={}
        for i in count:
            group=buckets[i]
            valid=[r[field] for r in group if finite(r.get(field))]
            if not group or valid:
                pts[i]=sum(valid)/scale
                if group and len(valid)!=len(group):
                    coverage[i]=[len(valid),len(group)]
            included+=len(valid);total_raw+=sum(valid)
        # Expose totals only if at least one recorded metric exists.
        result[field]={'total':total_raw if included else None,'known':included,'count':result['count']}
        if included:
            chart=metric(key,en,de,unit,color,pts,days,'bar',
                         measured={'total':total_raw/scale,'known':included,'count':result['count']})
            if coverage: chart['partial']=[[i,*c] for i,c in sorted(coverage.items())]
            result['charts'].append(chart)
    sports=defaultdict(lambda:{'count':0,'seconds':0,'timed':0})
    for group in buckets.values():
        for r in group:
            k=(r.get('name_en') or 'Activity',r.get('name_de') or 'Aktivität')
            s=sports[k];s['count']+=1
            if finite(r.get('seconds')):
                s['seconds']+=r['seconds'];s['timed']+=1
    result['sports']=[dict(en=en,de=de,**s) for (en,de),s in sorted(sports.items(),key=lambda x:(-x[1]['count'],x[0]))]
    return result

def health_trends(files,days,start_stamp,stop_stamp,fitness_files=None):
    """Deduplicate raw points once, then summarize per measurement date.
    Period means equally weight recorded days, not sample-dense days.
    Never fill missing days. Sleep is attached to the date of the recording end."""
    index={d:i for i,d in enumerate(days)}
    merged=wellness.merge(files)
    health_days=set()
    charts=[]
    for key,en,de,unit,color,_ in wellness.METRICS:
        buckets=defaultdict(list)
        for t,v in merged['points'][key].items():
            if start_stamp<=t<stop_stamp and finite(v):
                day=wellness.day_key(t)
                if day in index: buckets[index[day]].append(v)
        if not buckets: continue
        daily_mean={i:sum(nums)/len(nums) for i,nums in buckets.items()}
        ranges={i:(min(nums),max(nums)) for i,nums in buckets.items()}
        health_days.update(buckets)
        if key=='hrv':
            en,de='HRV samples · daily mean','HFV-Messwerte · Tagesmittel'
        else:
            en,de=en+' · daily mean',de+' · Tagesmittel'
        c=metric(key,en,de,unit,color,daily_mean,days,
                 limits=[0,max(100,max(r[1] for r in ranges.values()))] if key=='solar_intensity' else [0,100] if key in ('stress','body_battery') else None,ranges=ranges)
        if key in wellness.BREATHING_KEYS or key=='solar_intensity':
            # Keep raw sample counts and extrema distinct from the range of
            # daily means. No sample-density weighting of period averages.
            c['measured'].update(sample_count=sum(len(nums) for nums in buckets.values()),
                                 sample_minimum=min(r[0] for r in ranges.values()),
                                 sample_maximum=max(r[1] for r in ranges.values()))
        charts.append(c)

    # Activity-tracking metrics are daily totals, never sample means.
    totals=wellness.counter_days(merged,start_stamp,stop_stamp)
    for key,en,de,unit,color,_ in wellness.COUNTERS:
        entries={index[d]:v[key] for d,v in totals.items() if d in index and key in v}
        if not entries:
            continue
        pts={i:r['total'] for i,r in entries.items()}
        partial=[[i,0,1] for i,r in sorted(entries.items()) if r['partial']]
        measured=dict(total=sum(pts.values()),days=len(pts),mean=sum(pts.values())/len(pts),
                      partial_days=len(partial))
        if key in wellness.CALORIE_KEYS:
            measured['derived_days']=sum(bool(r.get('derived')) for r in entries.values())
            measured['direct_days']=len(pts)-measured['derived_days']
            measured['snapshot_days']=sum(r.get('calorie_source')=='snapshot' for r in entries.values())
            if key=='resting_calories':
                paired=[r for r in entries.values() if 'paired_total' in r]
                measured['matched_days']=len(paired)
                if paired:
                    for field in ('paired_total','paired_active','paired_resting'):
                        measured[field]=sum(r[field] for r in paired)
        if key=='floors_climbed':
            measured['ascent_m']=sum(r['ascent_m'] for r in entries.values())
        if key=='intensity_minutes':
            for field in ('moderate','vigorous'):
                measured[field]=sum(r[field] for r in entries.values())
        c=metric(key,en+' · daily total',de+' · Tagessumme',unit,color,
                 pts,days,'bar',measured=measured)
        c['health_total']=True
        if key=='floors_climbed':
            c['estimated']=True
        if partial:
            c['partial']=partial
        charts.append(c)
        health_days.update(pts)

    def latest_by_date(mapping):
        latest={}
        for t,value in sorted(mapping.items()):
            if start_stamp<=t<stop_stamp:
                day=wellness.day_key(t)
                if day in index: latest[index[day]]=value
        return latest
    def add(key,en,de,unit,color,pts,limits=None):
        pts={i:v for i,v in pts.items() if finite(v)}
        if not pts: return
        health_days.update(pts)
        charts.append(metric(key,en,de,unit,color,pts,days,limits=limits))

    resting=latest_by_date(merged['resting'])
    add('resting_hr','Resting heart rate','Ruheherzfrequenz','bpm','#e68587',
        {i:v.get('current') for i,v in resting.items()})
    scores=latest_by_date(merged['scores'])
    # Only observed/recorded sleep-stage time, never substitute entire sleep window.
    sleep_hours={}
    for d,i in index.items():
        nights=wellness.sleep_for_day(merged['nights'].get(d,{}),merged['stages'])
        stage_seconds=[]
        for n in nights:
            for k in ('2','3','4'):
                v=n['durations'].get(k)
                if finite(v): stage_seconds.append(v)
        if stage_seconds: sleep_hours[i]=sum(stage_seconds)/3600
        night_scores=[n['score'] for n in nights if finite(n.get('score'))]
        if night_scores: scores[i]=night_scores[-1]
    add('sleep_hours','Recorded sleep-stage time','Erfasste Schlafphasenzeit','h','#72bce8',sleep_hours)
    add('sleep_score','Sleep score','Schlafscore','0–100','#72bce8',scores,[0,100])
    hrv=latest_by_date(merged['statuses'])
    add('nightly_hrv','Watch-reported nightly HRV','Nächtliche HFV der Uhr','ms','#ab96e8',
        {i:v.get('last_night_average') for i,v in hrv.items()})
    add('weekly_hrv','Watch-reported 7-day HRV','7-Tage-HFV der Uhr','ms','#ab96e8',
        {i:v.get('weekly_average') for i,v in hrv.items()})
    status={i:v['status'] for i,v in hrv.items() if v.get('status') in wellness.STATUS}
    if status:
        health_days.update(status)
        counts=[sum(v==code for v in status.values()) for code in wellness.STATUS]
        chart=metric('hrv_status','Watch-reported HRV status','HFV-Status der Uhr','',
                     '#ab96e8',status,days,'status',measured={'days':len(status),'counts':counts})
        chart['categories']=[dict(value=code,en=labels[0],de=labels[1]) for code,labels in wellness.STATUS.items()]
        charts.append(chart)
    # Estimates are sparse: keep the actual latest update per local date,
    # no carry-forward into statistics and no averaging of VO2 modalities.
    fitness=wellness.fitness_daily_values(files if fitness_files is None else fitness_files)
    for key,en,de,unit,color in wellness.FITNESS:
        entries=sorted((date,t,v) for date,(t,v) in fitness.get(key,{}).items() if date in index and start_stamp<=t<stop_stamp)
        if not entries:
            continue
        pts={index[d]:v for d,_,v in entries}
        first,_,initial=entries[0];last,t,latest=entries[-1]
        measured=dict(days=len(pts),first=initial,first_day=first,latest=latest,
                      latest_day=last,latest_stamp=t,minimum=min(pts.values()),maximum=max(pts.values()))
        if len(pts)>1:
            measured['change']=latest-initial
        c=metric(key,en+' · last recorded per day',de+' · letzter Tageswert',unit,color,pts,days,measured=measured)
        c['fitness_trend']=True
        charts.append(c);health_days.update(pts)
    train,covered=training.period_charts(files if fitness_files is None else fitness_files,days,start_stamp,stop_stamp)
    charts.extend(train);health_days.update(covered)
    return dict(days=len(health_days),charts=charts)

def year_months(year):
    """Yield the 12 calendar month bounds, exclusive end."""
    for month in range(1,13):
        first=dt.date(year,month,1)
        yield first,first+dt.timedelta(days=calendar.monthrange(year,month)[1])

def monthly_chart(template,points,measured,ranges=None,partial=None,stacks=None):
    """Use a fixed Jan–Dec x-axis regardless of data availability."""
    out=dict(template,points=sorted(points.items()),xmax=11,
             ticks=[[i,f'{i+1:02d}'] for i in range(12)],
             granularity='month',measured=measured)
    # Daily payload fields must not survive the change in time granularity.
    for key in ('ranges','partial','stacks'):
        out.pop(key,None)
    if ranges:
        out['ranges']=[(i,*r) for i,r in sorted(ranges.items())]
    if partial:
        out['partial']=[[i,*c] for i,c in sorted(partial.items())]
    if stacks:
        out['mode']='status_months'
        out['stacks']=[[i,counts] for i,counts in sorted(stacks.items())]
    return out

def annual_activities(rows,year,today):
    # Deduplicate once across the year, then aggregate the existing daily logic
    # per month. "No recordings" and unavailable distance/time/ascent differ.
    rows=list({r['id']:r for r in rows}.values())
    first,last,_=bounds('year',f'{year:04d}-01-01')
    annual=activities(rows,dates(first,last),today)
    windows=list(year_months(year))
    months=[activities(rows,dates(a,b),today) for a,b in windows]
    charts=[]
    for src in annual['charts']:
        key=src['key']
        template=dict(src,en=src['en'].replace('per day','per month'),
                      de=src['de'].replace('pro Tag','pro Monat'))
        points={};partial={}
        for i,m in enumerate(months):
            if windows[i][0].isoformat()>today and m['count']==0:
                continue
            if key=='activity_count':
                points[i]=m['count']
                continue
            field,scale={'distance':('metres',1000),'duration':('seconds',3600),
                         'ascent':('up',1)}[key]
            summary=m[field]
            if m['count']==0:
                points[i]=0
            elif summary['known']:
                points[i]=summary['total']/scale
                if summary['known']<summary['count']:
                    partial[i]=[summary['known'],summary['count']]
            # All values missing for a nonempty month: leave that month blank.
        charts.append(monthly_chart(template,points,src['measured'],partial=partial))
    annual['charts']=charts
    return annual

def annual_health(monthly):
    """Consume monthly health summaries, never hold a year of raw samples.
    Each annual metric weights recorded days equally. Monthly whiskers show
    min/max of actual daily aggregate values (not individual sample extremes).
    HRV status is a category and is summarized as counts, never averaged.
    """
    series={};all_days=0
    for i,summary in enumerate(monthly):
        all_days+=summary['days']
        for c in summary['charts']:
            key=c['key']
            group=series.setdefault(key,dict(template=c,points={},ranges={},days=0,total=0,
                                             minima=[],maxima=[],stacks={},counts=[0]*len(wellness.STATUS),
                                             partial={},partial_days=0,moderate=0,vigorous=0,ascent_m=0,
                                             derived_days=0,direct_days=0,snapshot_days=0,matched_days=0,
                                             paired_total=0,paired_active=0,paired_resting=0))
            pts=c['points']
            if not pts:
                continue
            if c['key']=='training_status':
                z=c['measured']
                counts={cat['value']:count for cat,count in zip(c['categories'],z['counts'])}
                group.setdefault('status_by_month',{})[i]=counts
                aggregate=group.setdefault('status_counts',defaultdict(int))
                for code,count in counts.items():
                    aggregate[code]+=count
                group['points'][i]=sum(counts.values());group['days']+=sum(counts.values())
                group['provisional_days']=group.get('provisional_days',0)+z['provisional_days']
                for field in ('latest','latest_day','latest_stamp','latest_code','latest_en','latest_de','provisional'):
                    group[field]=z[field]
                continue
            if c['mode']=='status':
                counts=c['measured']['counts']
                group['stacks'][i]=counts
                group['points'][i]=sum(counts)
                group['days']+=sum(counts)
                group['counts']=[a+b for a,b in zip(group['counts'],counts)]
                continue
            vals=[v for _,v in pts]
            if c.get('training_trend'):
                z=c['measured']
                if key=='training_readiness':
                    # Use monthly means of latest actual daily scores for
                    # readiness; preserve the last measured score separately.
                    group['points'][i]=sum(vals)/len(vals)
                    group['ranges'][i]=(min(vals),max(vals))
                    group['total']+=sum(vals)
                    group['band_en']=z['band_en'];group['band_de']=z['band_de']
                else:
                    group['points'][i]=z['latest']
                group['days']+=z['days']
                group['minima'].append(z['minimum']);group['maxima'].append(z['maximum'])
                for field in ('latest','latest_day','latest_stamp'):
                    group[field]=z[field]
                continue
            if c.get('fitness_trend'):
                z=c['measured']
                group['points'][i]=z['latest']
                group['days']+=z['days']
                group['minima'].append(z['minimum']);group['maxima'].append(z['maximum'])
                group.setdefault('first',z['first'])
                group.setdefault('first_day',z['first_day'])
                for field in ('latest','latest_day','latest_stamp'):
                    group[field]=z[field]
                continue
            if c.get('health_total'):
                group['points'][i]=sum(vals)
                group['days']+=len(vals);group['total']+=sum(vals)
                partial_days=c['measured'].get('partial_days',0)
                group['partial_days']+=partial_days
                # A month without every day's value is a recorded subtotal.
                if partial_days or len(vals)<c['xmax']+1:
                    group['partial'][i]=[len(vals)-partial_days,c['xmax']+1]
                for field in ('moderate','vigorous','ascent_m','derived_days','direct_days',
                              'snapshot_days','matched_days','paired_total','paired_active','paired_resting'):
                    group[field]+=c['measured'].get(field,0)
                continue
            group['points'][i]=sum(vals)/len(vals)
            group['ranges'][i]=(min(vals),max(vals))
            group['days']+=len(vals);group['total']+=sum(vals)
            group['minima'].append(min(vals));group['maxima'].append(max(vals))
            if (key in wellness.BREATHING_KEYS or key=='solar_intensity') and 'sample_count' in c['measured']:
                z=c['measured']
                group['sample_count']=group.get('sample_count',0)+z['sample_count']
                group['sample_minimum']=min(group.get('sample_minimum',z['sample_minimum']),z['sample_minimum'])
                group['sample_maximum']=max(group.get('sample_maximum',z['sample_maximum']),z['sample_maximum'])
    charts=[]
    for key,g in series.items():
        if not g['days']:
            continue
        template=g['template']
        if key=='hrv_status':
            template=dict(template,en='HRV status · days per month',
                          de='HFV-Status · Tage pro Monat',unit='days')
            measured=dict(days=g['days'],counts=g['counts'])
            chart=monthly_chart(template,g['points'],measured,stacks=g['stacks'])
        elif key=='training_status':
            cats=training.categories(g['status_counts'])
            template=dict(template,en='Training status · days per month',
                          de='Trainingszustand · Tage pro Monat',unit='days',categories=cats)
            measured={k:g[k] for k in ('days','latest','latest_day','latest_stamp','latest_code',
                                       'latest_en','latest_de','provisional','provisional_days')}
            measured['counts']=[g['status_counts'][c['value']] for c in cats]
            stacks={i:[counts.get(c['value'],0) for c in cats] for i,counts in g['status_by_month'].items()}
            chart=monthly_chart(template,g['points'],measured,stacks=stacks)
        elif key=='training_readiness':
            template=dict(template,en='Training readiness · monthly mean',de='Trainingsbereitschaft · Monatsmittel')
            measured={k:g[k] for k in ('days','latest','latest_day','latest_stamp','band_en','band_de')}
            measured.update(mean=g['total']/g['days'],minimum=min(g['minima']),maximum=max(g['maxima']))
            chart=monthly_chart(template,g['points'],measured,ranges=g['ranges'])
        elif template.get('training_trend'):
            template=dict(template,en=template['en'].replace(' · last recorded per day',' · last recorded per month'),
                          de=template['de'].replace(' · letzter Tageswert',' · letzter Monatswert'))
            measured={k:g[k] for k in ('days','latest','latest_day','latest_stamp')}
            measured.update(minimum=min(g['minima']),maximum=max(g['maxima']))
            chart=monthly_chart(template,g['points'],measured)
        elif template.get('fitness_trend'):
            template=dict(template,en=template['en'].replace(' · last recorded per day',' · last recorded per month'),
                          de=template['de'].replace(' · letzter Tageswert',' · letzter Monatswert'))
            measured={k:g[k] for k in ('days','first','first_day','latest','latest_day','latest_stamp')}
            measured.update(minimum=min(g['minima']),maximum=max(g['maxima']))
            if g['days']>1:
                measured['change']=g['latest']-g['first']
            chart=monthly_chart(template,g['points'],measured)
        elif template.get('health_total'):
            template=dict(template,en=template['en'].replace(' · daily total',' · monthly total'),
                          de=template['de'].replace(' · Tagessumme',' · Monatssumme'))
            measured=dict(days=g['days'],total=g['total'],mean=g['total']/g['days'],
                          partial_days=g['partial_days'])
            if key=='intensity_minutes':
                measured.update(moderate=g['moderate'],vigorous=g['vigorous'])
            if key=='floors_climbed':
                measured['ascent_m']=g['ascent_m']
            if key in wellness.CALORIE_KEYS:
                for field in ('derived_days','direct_days','snapshot_days'):
                    measured[field]=g[field]
                if key=='resting_calories':
                    measured['matched_days']=g['matched_days']
                    if g['matched_days']:
                        for field in ('paired_total','paired_active','paired_resting'):
                            measured[field]=g[field]
            chart=monthly_chart(template,g['points'],measured,partial=g['partial'])
        else:
            en=template['en'].replace(' · daily mean','')
            de=template['de'].replace(' · Tagesmittel','')
            template=dict(template,en=en+' · monthly mean',de=de+' · Monatsmittel')
            measured=dict(days=g['days'],mean=g['total']/g['days'],
                          minimum=min(g['minima']),maximum=max(g['maxima']))
            if (key in wellness.BREATHING_KEYS or key=='solar_intensity') and 'sample_count' in g:
                measured.update({field:g[field] for field in ('sample_count','sample_minimum','sample_maximum')})
            if key=='solar_intensity' and 'sample_maximum' in measured:
                template=dict(template,range=[0,max(100,measured['sample_maximum'])])
            chart=monthly_chart(template,g['points'],measured,ranges=g['ranges'])
        charts.append(chart)
    # Keep the metric order consistent even when a metric first appears later.
    order=[m[0] for m in wellness.COUNTERS+wellness.METRICS]+['resting_hr','sleep_hours','sleep_score',
                                          'nightly_hrv','weekly_hrv','hrv_status']
    charts.sort(key=lambda c:(order.index(c['key']) if c['key'] in order else len(order),c['key']))
    return dict(days=all_days,charts=charts)

def year_report(anchor,rows,monthly,today=None):
    start,stop,previous=bounds('year',anchor)
    today=today or dt.date.today().isoformat()
    return dict(mode='year',start=start.isoformat(),end=(stop-dt.timedelta(days=1)).isoformat(),
                previous=previous.isoformat(),next=stop.isoformat(),day_count=(stop-start).days,
                activity=annual_activities(rows,start.year,today),health=annual_health(monthly))

def report(mode,anchor,rows,files,today=None,fitness_files=None):
    start,stop,previous=bounds(mode,anchor)
    days=dates(start,stop);today=today or dt.date.today().isoformat()
    first=wellness.day_bounds(days[0])[0]
    end=wellness.day_bounds(stop.isoformat())[0]
    if mode=='year':
        files=list(files)
        # In-memory convenience for tests/callers with decoded files already
        # available. The phone uses year_report with a bounded cache iterator.
        def monthly():
            for a,b in year_months(start.year):
                lo=wellness.day_bounds(a.isoformat())[0]
                hi=wellness.day_bounds(b.isoformat())[0]
                overnight=wellness.day_bounds((a-dt.timedelta(days=2)).isoformat())[0]
                relevant=[f for f in files if f.get('first') is not None and f['first']<hi
                          and f.get('last') is not None and f['last']>=overnight]
                yield health_trends(relevant,dates(a,b),lo,hi,files if fitness_files is None else fitness_files)
        return year_report(anchor,rows,monthly(),today)
    return dict(mode=mode,start=days[0],end=days[-1],previous=previous.isoformat(),
                next=stop.isoformat(),day_count=len(days),
                activity=activities(rows,days,today),
                health=health_trends(files,days,first,end,fitness_files))
