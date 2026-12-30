# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Health Snapshot decoder. No networking, clinical scoring or inferred health values.

Public FIT profile 21.223 defines the fields and scales below. Device-specific type
70 (HSA) and sport 60 are also reported for Instinct 2S by the Gadgetbridge project.
"""
from collections import defaultdict
import math
import fit

SNAPSHOT_FILE = 70
SNAPSHOT_SPORT = 60
SENSOR_MESSAGES = {20, 55, 78, 227, 269, 290, 297, 305, 306, 307, 308, 371}
# A supported snapshot may contain only an activity summary, even when all readings failed.
SNAPSHOT_MESSAGES = SENSOR_MESSAGES | {18, 34}

# IDs and units are protocol facts from the public FIT SDK.
METRICS = (
    ("heart_rate", "Heart rate", "Herzfrequenz", "bpm", "#e68587"),
    ("spo2", "Oxygen saturation", "Sauerstoffsättigung", "%", "#63b9e8"),
    ("respiration", "Respiration", "Atemfrequenz", "breaths/min", "#51cbb1"),
    ("stress", "Stress level", "Stresslevel", "0–100", "#e5aa66"),
    ("rmssd", "HRV · RMSSD", "HFV · RMSSD", "ms", "#ab96e8"),
    ("sdrr", "HRV · SDRR", "HFV · SDRR", "ms", "#ab96e8"),
    ("hrv", "HRV samples", "HFV-Messwerte", "ms", "#ab96e8"),
    ("beat_interval", "Beat intervals", "Schlagintervalle", "ms", "#ab96e8"),
)

def is_snapshot(data, report):
    if report.file_type == SNAPSHOT_FILE:
        return bool(set(report.messages)-{0,23,49})
    if report.file_type not in (4, 20, 33, None):
        return False
    # Prefer actual sessions to a sport profile message. Do not relabel mixed sessions.
    if 18 not in report.messages:
        return False
    sessions, names, profiles = set(), set(), set()
    for num, values in fit.iter_messages(data, wanted=(12, 18)):
        raw = values.get(5 if num == 18 else 0)
        if isinstance(raw, int):
            (sessions if num == 18 else profiles).add(raw)
        name = values.get(110 if num == 18 else 3)
        if isinstance(name, str):
            names.add(" ".join(name.casefold().replace("-", " ").split()))
    return (sessions == {SNAPSHOT_SPORT} or
            (not sessions and profiles == {SNAPSHOT_SPORT}) or
            (sessions <= {0, SNAPSHOT_SPORT} and bool(names & {
                "health snapshot", "health monitoring", "gesundheitssnapshot", "gesundheits snapshot"
            })))

def number(raw, scale=1, hi=None, allow_zero=False):
    if not isinstance(raw, (int, float)) or not math.isfinite(raw):
        return None
    val = raw / scale
    if val < 0 or (not allow_zero and val == 0) or (hi is not None and val > hi):
        return None
    return val

def stamp(raw):
    return raw + fit.FIT_EPOCH_OFFSET if isinstance(raw, int) and raw >= 0 else None

def arr(raw):
    return raw if isinstance(raw, tuple) else (raw,)

def decode(data, report=None):
    """Report only available measurements; charts keep gaps and correct physical units."""
    report = report or fit.inspect(data)
    if not report.whole or not is_snapshot(data, report):
        raise ValueError("unsupported")
    points = defaultdict(dict)
    summaries = defaultdict(dict)
    intervals = []
    enhanced_intervals = []
    starts, finishes = [], []
    duration = None
    def add(key, t, value):
        if t is not None and value is not None:
            points[key][t] = value
    def summary(key, role, raw, scale=1, hi=None, allow_zero=False):
        v = number(raw, scale, hi, allow_zero)
        if v is not None:
            summaries[key][role] = v
    for num, v in fit.iter_messages(data, wanted=SNAPSHOT_MESSAGES,
                                    arrays=(78,290,305,306,307,308)):
        t = stamp(v.get(253))
        if num == 18:
            start = stamp(v.get(2))
            if start is not None:
                starts.append(start)
            if t is not None:
                finishes.append(t)
            raw_duration = number(v.get(8), 1000)
            if raw_duration is None:
                raw_duration = number(v.get(7), 1000)
            if raw_duration is not None:
                duration = (duration or 0) + raw_duration
            for role, f in (("average",16),("maximum",17),("minimum",64)):
                summary("heart_rate", role, v.get(f), hi=255)
            for role, enhanced, legacy in (("average",169,147),("maximum",170,148),("minimum",180,149)):
                if number(v.get(enhanced),100) is not None:
                    summary("respiration",role,v.get(enhanced),100)
                else:
                    summary("respiration",role,v.get(legacy))
            summary("spo2", "average", v.get(194), hi=100)
            summary("stress", "average", v.get(195), hi=100, allow_zero=True)
            summary("sdrr", "recorded", v.get(197), allow_zero=True)
            summary("rmssd", "recorded", v.get(198), allow_zero=True)
        elif num == 20:
            add("heart_rate", t, number(v.get(3), hi=255))
            resp = number(v.get(108),100)
            add("respiration",t,resp if resp is not None else number(v.get(99)))
            add("stress", t, number(v.get(116), 100, 100, True))
        elif num == 55:
            add("heart_rate",t,number(v.get(27),hi=255))
        elif num == 227:
            add("stress", stamp(v.get(1)) or t, number(v.get(0), hi=100, allow_zero=True))
        elif num == 269:
            add("spo2", t, number(v.get(0), hi=100))
        elif num == 297:
            add("respiration", t, number(v.get(0), 100))
        elif num == 371:
            add("hrv", t, number(v.get(0), 128, allow_zero=True))
        elif num == 78:
            for raw in arr(v.get(0)):
                intervals.append(number(raw))
        elif num == 290:
            for raw in arr(v.get(1)):
                enhanced_intervals.append(number(raw))
        elif num in (305,306,307,308):
            key, field, scale, hi, zero = {
                305:("spo2",1,1,100,False), 306:("stress",1,1,100,True),
                307:("respiration",1,100,None,False), 308:("heart_rate",2,1,255,False)
            }[num]
            step = number(v.get(0))
            values = arr(v.get(field))
            # The timestamp identifies the message; without an interval we cannot
            # assign a separate timestamp to each reading.
            if t is not None and (step is not None or len(values)==1):
                for i, raw in enumerate(values):
                    add(key,t+i*(step or 0),number(raw,scale,hi,zero))
    if any(v is not None for v in enhanced_intervals):
        intervals=enhanced_intervals
    times = [t for series in points.values() for t in series]
    start = min(starts + times) if starts or times else report.created
    if duration is None and start is not None and (times or finishes):
        duration = max(0,max(times + finishes) - start)
    metrics = []
    for key,en,de,unit,color in METRICS:
        measured = summaries[key]
        if key == "beat_interval":
            series = [[i+1, val] for i,val in enumerate(intervals) if val is not None]
            xunit = "beat"
        else:
            series = [[t-start,val] for t,val in sorted(points[key].items())] if start is not None else []
            xunit = "seconds"
        if not measured and not series:
            continue
        vals = [p[1] for p in series]
        if vals and key not in ("beat_interval", "hrv"):
            if "average" not in measured:
                measured["sample_average"]=sum(vals)/len(vals)
            measured.setdefault("minimum",min(vals))
            measured.setdefault("maximum",max(vals))
        # Typical snapshot is two minutes. Bound UI payload, retaining the actual
        # first and last points; never synthesize measurement values.
        if len(series)>1200:
            stride=math.ceil(len(series)/1199)
            series=series[::stride]+([series[-1]] if (len(series)-1)%stride else [])
        xmax = max([p[0] for p in series] + ([duration or 0] if xunit=="seconds" else [len(intervals)]))
        metrics.append(dict(key=key,en=en,de=de,unit=unit,color=color,
                            measured=measured,points=series,xunit=xunit,xmax=xmax))
    return dict(stamp=start or report.created or 0,created=report.created,seconds=duration,metrics=metrics,
                file_type=report.file_type,message_ids=sorted(report.messages))
