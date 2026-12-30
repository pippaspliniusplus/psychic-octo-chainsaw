# SPDX-License-Identifier: GPL-3.0-or-later
"""Private archive of recognized but not necessarily decoded Garmin FITs.

Type 44 metrics are not automatically health readings. Preserve entire files,
inspect unknown message layouts and show unscaled fields locally on request.
Never derive physiological measurements from unknown message/field IDs.
"""
import math
import fit

TYPES={10:'totals',29:'records',38:'scorecard',41:'change-log',44:'metrics',72:'lha-backup',74:'ptd-backup'}
META={0,23,49}
MAX_LAYOUTS=128
MAX_RECORDS=48
MAX_FIELDS=48

def kind(report):
    """Only nonempty, valid payloads of relevant file classes."""
    if not report.whole:return None
    ids=set(report.messages)-META
    if report.file_type==44 and ids:return 'metrics'
    if report.file_type==10 and 33 in ids:return 'auxiliary'
    if report.file_type==29 and ids&{114,331}:return 'auxiliary'
    if report.file_type in (38,41,72,74) and ids and not ids&{18,20,34}:return 'auxiliary'
    return None

def layouts(data,max_fields=MAX_FIELDS):
    """Numeric schema, including lengths and developer field indices, no values."""
    definitions={}
    truncated=False
    def add(num,big,fields,dev):
        nonlocal truncated
        key=(num,big,tuple(fields),tuple(dev))
        if key in definitions:return
        if len(definitions)>=MAX_LAYOUTS:
            truncated=True;return
        if len(fields)>max_fields or len(dev)>max_fields:truncated=True
        definitions[key]=dict(message=num,big_endian=big,fields=[list(x) for x in fields[:max_fields]],
                              developer_fields=[list(x) for x in dev[:max_fields]])
    for _ in fit.iter_messages(data,wanted=(),definition=add):pass
    return dict(layouts=list(definitions.values()),layouts_truncated=truncated)

def describe(data,report=None):
    report=report or fit.inspect(data)
    if not kind(report):raise ValueError('unsupported')
    return dict(file_type=report.file_type,category=TYPES[report.file_type],
                bytes=report.size,created=report.created,
                messages=[dict(id=n,count=c) for n,c in sorted(report.messages.items())[:128]],
                message_types=len(report.messages))

def safe_value(value):
    # JSON-safe local preview. Unknown data can be arrays, invalid or strings.
    if isinstance(value,tuple):return [safe_value(x) for x in value[:32]]
    if isinstance(value,str):return value[:96]
    if isinstance(value,float) and not math.isfinite(value):return None
    return value

# Exact field layouts observed in the Instinct 2S Solar type-44 diagnostic
# export (2026-12-30). These are structural signatures, NOT metric definitions
# or scale/unit mappings. The official SDK does not define these messages;
# separately documented community fields are interpreted only below.
OBSERVED_METRICS={
    241:((253,4,134),(0,4,134),(1,1,0)),
    281:((253,4,134),(0,4,134),(1,4,134),(2,4,134),(3,4,134),(4,2,132),(5,2,132),(11,2,132),(13,2,132),(6,1,2),(7,1,0),(8,1,0),(9,1,2),(10,1,2),(12,1,2)),
    339:((253,4,134),(0,4,134),(1,2,132),(2,2,132),(3,2,132),(4,2,132)),
}
BASE_NAMES=('enum','sint8','uint8','sint16','uint16','sint32','uint32','string',
            'float32','float64','uint8z','uint16z','uint32z','byte','sint64','uint64','uint64z')

def metric_profiles(defs,report):
    """Typed field definitions, independent of stored values and units."""
    result=[]
    if report.file_type not in (44,72,74):return result
    for d in defs['layouts']:
        n=d['message']
        if n in META:continue
        observed=OBSERVED_METRICS.get(n)
        matched=bool(observed and not d['developer_fields'] and sorted(map(tuple,d['fields']))==sorted(observed))
        result.append(dict(message=n,observed_layout=matched,count=report.messages.get(n,0),
                           fields=[dict(number=f,size=b,base_type=BASE_NAMES[t&31] if (t&31)<len(BASE_NAMES) else 'unknown',
                                        timestamp=((f,b,t)==(253,4,134))) for f,b,t in d['fields']],
                           developer_count=len(d['developer_fields'])))
    return result

# Pinned Gadgetbridge community profile (87c7c32a6a4aa63b61d88aa817d1063eef656ea7).
# These are local archive views, not automatic daily history imports. Accept
# only the documented scalar/array base type and size from actual definitions.
# (field number, byte size, base type, label, unit, scale, maximum)
COMMUNITY_FIELDS={
    281:((4,2,132,'Acclimatization altitude','raw',1,65534),(11,2,132,'Altitude','raw',1,65534)),
    339:((1,2,132,'Predicted 5 km','s',1,65534),(2,2,132,'Predicted 10 km','s',1,65534),
         (3,2,132,'Predicted half marathon','s',1,65534),(4,2,132,'Predicted marathon','s',1,65534)),
    79:((8,2,132,'Remaining recovery time','min',1,65534),(11,2,132,'Lactate threshold HR','bpm',1,254),
        (12,2,132,'Lactate threshold power','W',1,65534),(13,2,132,'Lactate threshold speed','km/h',10,65534),
        (6,1,2,'Maximum heart rate','bpm',1,254),(10,1,2,'Minimum heart rate','bpm',1,254),
        (9,2,132,'Monthly load','raw',1,65534),(15,1,2,'Starting Body Battery','%',1,100),
        (29,4,134,'Running maximum distance','m',100,4294967294),(30,4,134,'Cycling maximum distance','m',100,4294967294),
        (31,1,2,'Load stamina potential','%',1,100),(32,1,2,'Distance stamina potential','%',1,100),
        (33,2,132,'Recovery minutes','min',1,65534),(38,2,132,'Sleep need','min',1,1440),
        (5,1,0,'Activity score (recorded code)','raw',1,254),(23,2,131,'Time zone offset','min',1,840),
        (44,1,0,'Sport (recorded code)','raw',1,254)),
    140:((9,2,132,'Recovery time','min',1,65534),(14,2,132,'Lactate threshold HR','bpm',1,254),
         (15,2,132,'Lactate threshold power','W',1,65534),(16,2,132,'Lactate threshold speed','km/h',10,65534),
         (4,1,2,'Aerobic training effect','',10,50),(20,1,2,'Anaerobic training effect','',10,50),
         (0,1,2,'Average heart rate','bpm',1,254),(1,1,2,'New maximum heart rate','bpm',1,254),
         (13,1,2,'Minimum heart rate','bpm',1,254),(53,1,2,'Maximum heart rate','bpm',1,254),
         (63,1,2,'Average heart rate (field 63)','bpm',1,254),
         (17,1,1,'Ending performance condition','raw',1,126),
         (5,4,133,'Energy expenditure rate','kcal/min',65536,2147483646),
         (6,4,133,'Total energy expenditure','kcal',65536,2147483646),
         (25,1,2,'Ending Body Battery','%',1,100),(49,1,2,'Ending load stamina','%',1,100),
         (50,1,2,'Ending distance stamina','%',1,100),
         (32,4,133,'Average altitude','m',65536,2147483646),
         (35,4,134,'Elapsed time','s',1000,4294967294),(36,4,134,'Distance','m',100,4294967294),
         (57,2,132,'Slow ascent time','min',1,65534),(58,2,132,'Fast ascent time','min',1,65534),
         (60,2,132,'Total ascent','m',1,65534),(61,2,132,'Total descent','m',1,65534),
         (62,2,132,'Average power','W',1,65534),
         (8,1,1,'MET max minutes','min',1,126),
         (30,1,1,'Average temperature','°C',1,126),(31,1,1,'Average humidity (stored value)','raw',1,126),
         (41,1,0,'Primary training benefit (recorded code)','raw',1,254),
         (69,2,132,'Predicted 5 km','s',1,65534),(70,2,132,'Predicted 10 km','s',1,65534),
         (71,2,132,'Predicted half marathon','s',1,65534),(72,2,132,'Predicted marathon','s',1,65534)),
    384:((0,1,2,'Minimum heart rate','bpm',1,254),(2,1,2,'Sleep score','/100',1,100),
         (3,2,132,'Awake duration','min',1,1440),(14,1,2,'Body Battery at sleep start','/100',1,100),
         (16,1,2,'Body Battery at sleep end','/100',1,100),
         (15,1,2,'Body Battery at previous sleep end','/100',1,100),
         (24,2,132,'Sleep awake duration','min',1,1440),
         (20,1,1,'Sleep duration score','raw',1,126),(23,1,1,'Sleep recovery score','raw',1,126),
         (25,1,1,'Sleep quality score','raw',1,126),(22,2,131,'Sleep pressure','raw',1,32766),
         (10,2,131,'Sleep start time zone offset','min',1,840),(12,2,131,'Sleep end time zone offset','min',1,840)),
    282:((1,4,133,'Altitude (stored value, unit unknown)','raw',1,2147483646),),
    411:((0,1,2,'Sleep score','/100',1,100),(1,2,132,'Deep sleep','min',1,1440),(2,2,132,'Light sleep','min',1,1440),
         (3,2,132,'REM sleep','min',1,1440),(4,2,132,'Awake','min',1,1440),(5,2,132,'Unmeasurable duration','min',1,1440)),
    401:((2,56,132,'Sleep HRV values','ms',1,65534),(3,56,132,'Target minimum values','ms',1,65534),
         (4,56,132,'Target maximum values','ms',1,65534)),
}
COMMUNITY_NAMES={241:'Metrics time',281:'Acclimatization',339:'Race prediction',79:'User metrics',
                 140:'Physiological metrics',282:'Daily altitude',384:'Daily sleep',401:'HRV statistics',411:'Sleep summary'}

def community_record(n,v,defs):
    if n not in COMMUNITY_FIELDS or defs['layouts_truncated']:return None
    layouts=[d for d in defs['layouts'] if d['message']==n]
    if not layouts:return None
    def matches(f,size,base):
        # A redefined message with an ambiguous field cannot be interpreted
        # without associating individual records with their local definition.
        return all([f,size,base] in d['fields'] for d in layouts)
    def stamp(f):
        raw=v.get(f)
        return raw+fit.FIT_EPOCH_OFFSET if matches(f,4,134) and type(raw) is int and 0x10000000<=raw<0xffffffff else None
    values=[]
    for f,size,base,label,unit,scale,max_value in COMMUNITY_FIELDS[n]:
        if not matches(f,size,base):continue
        value=v.get(f)
        if n==401:
            if not isinstance(value,tuple) or len(value)!=28:continue
            val=[x if type(x) is int and 0<x<=max_value else None for x in value]
            if not any(x is not None for x in val):continue
            values.append(dict(field=f,label=label,unit=unit,value=val))
        elif type(value) is int and {1:-128,131:-32768,133:-2147483648}.get(base,0)<=value<=max_value:
            if value==0 and (n==339 or (n==140 and f in (69,70,71,72)) or unit in ('bpm','W','km/h')):continue
            if 'zone offset' in label.lower() and value < -840:continue
            if n==140 and f==8 and value<0:continue
            if value<0 and unit in ('kcal','kcal/min'):continue
            values.append(dict(field=f,label=label,unit=unit,value=value/scale if scale!=1 else value))
    if not values:return None
    out=dict(message=n,name=COMMUNITY_NAMES[n],values=values,timestamp=stamp(253))
    if n in (384,411):
        start,end=(9,11) if n==384 else (10,8)
        out.update(sleep_start=stamp(start),sleep_end=stamp(end))
    if n==401:out['array_dates_unknown']=True
    return out

def detail(data):
    report=fit.inspect(data)
    meta=describe(data,report)
    totals=[];records=[];raw=[];truncated=False
    defs=layouts(data)
    profiles=metric_profiles(defs,report)
    # A PTD backup can have more than 48 fields in a definition. Keep the
    # export/preview cap, but inspect the entire bounded on-wire definition
    # internally so valid fields in that file are not silently discarded.
    full_defs=layouts(data,max_fields=255) if defs['layouts_truncated'] else defs
    field_stats={}
    time_messages={n for n in {p['message'] for p in full_defs['layouts']} if n not in META and all([253,4,134] in p['fields'] for p in full_defs['layouts'] if p['message']==n)}
    timestamps={}
    decoded=[]
    decoded_truncated=False
    for n,v in fit.iter_messages(data,wanted=set(report.messages)-META,arrays=set(report.messages)-META):
        if report.file_type==10 and n==33 and len(totals)<MAX_RECORDS:
            # FIT totals fields are cumulative per sport, not daily samples.
            # Do not sum successive snapshots or add them to activity totals.
            fields={0:'seconds',1:'metres',2:'calories',3:'sport',4:'elapsed_seconds',5:'sessions',6:'active_seconds',9:'sport_index'}
            totals.append({name:v[k] for k,name in fields.items() if isinstance(v.get(k),int) and v[k]>=0})
        if report.file_type==29 and n==114 and len(records)<MAX_RECORDS:
            # Community documented field labels; the scale/unit of field 5
            # depends on record metric. Display the numeric stored value only.
            fields={0:'metric_code',1:'sport',2:'distance_raw',5:'record_raw'}
            records.append({name:v[k] for k,name in fields.items() if isinstance(v.get(k),(float,int)) and math.isfinite(v[k])})
        if report.file_type in (44,72,74):
            row=community_record(n,v,full_defs)
            if row:
                if len(decoded)<MAX_RECORDS:decoded.append(row)
                else:decoded_truncated=True
            # Bounded counts of decoded valid and invalid elements, grouped by
            # global message/field, not inferred physiological measurements.
            for k,value in v.items():
                key=(n,k)
                if key not in field_stats and len(field_stats)>=MAX_LAYOUTS*MAX_FIELDS:continue
                row=field_stats.setdefault(key,dict(message=n,field=k,records=0,valid=0,invalid=0))
                row['records']+=1
                values=value if isinstance(value,tuple) else (value,)
                for x in values:
                    valid=x is not None and (not isinstance(x,float) or math.isfinite(x))
                    row['valid' if valid else 'invalid']+=1
            stamp=v.get(253)
            if not full_defs['layouts_truncated'] and n in time_messages and type(stamp) is int and 0x10000000<=stamp<0xffffffff:
                unix=stamp+fit.FIT_EPOCH_OFFSET
                row=timestamps.setdefault(n,dict(message=n,count=0,first=unix,last=unix))
                row['count']+=1
                row['first']=min(row['first'],unix)
                row['last']=max(row['last'],unix)
        if len(raw)<MAX_RECORDS:
            raw.append(dict(message=n,fields=[[k,safe_value(x)] for k,x in sorted(v.items())[:MAX_FIELDS]]))
            if len(v)>MAX_FIELDS:truncated=True
        else:truncated=True
    for record in raw:
        # Field 253 is the FIT reserved timestamp field. Convert only on
        # exact known structural signatures and leave the original intact.
        candidates=[p for p in profiles if p['message']==record['message']]
        value=dict(record['fields']).get(253)
        if not full_defs['layouts_truncated'] and record['message'] in time_messages and type(value) is int and 0x10000000<=value<0xffffffff:
            record['fit_timestamp']=value+fit.FIT_EPOCH_OFFSET
    return dict(meta,**defs,metric_profiles=profiles,community_metrics=decoded,community_metrics_truncated=decoded_truncated,field_stats=list(field_stats.values()),timestamp_ranges=list(timestamps.values()),totals=totals,records=records,raw=raw,raw_truncated=truncated)
