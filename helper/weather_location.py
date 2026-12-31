# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in, on-demand Core location provider for the cached phone weather area.
Not a live GPS provider or a source for emergency/ongoing tracking requests.
The location is from Weather's current-location entry, not forecast grid.
"""
import math
from collections import Counter
from gfdi import pb_one,pb_bytes,pb_uint,protobuf_fields,ProtocolError


def sc(degrees):
    return max(-2**31,min(2**31-1,round(degrees*2**31/180)))

def zigzag(v):return (v<<1) ^ (v>>31)

def location_data(snapshot):
    location=snapshot[4] if snapshot and len(snapshot)>=5 else None
    if not (isinstance(location,tuple) and len(location)==2 and all(type(v) in (int,float) and math.isfinite(v) for v in location) and -90<=location[0]<=90 and -180<=location[1]<=180):return None
    point=pb_uint(1,zigzag(sc(location[0])))+pb_uint(2,zigzag(sc(location[1])))
    # GENERAL_LOCATION, not a live fix, motion or tracking observation.
    return pb_bytes(1,point)+pb_uint(6,1)


def location_notification(snapshot):
    data=location_data(snapshot)
    return pb_bytes(13,pb_bytes(7,pb_bytes(1,data))) if data is not None else None


class WeatherLocation:
    def __init__(self,monitor):
        self.monitor=monitor;self.counts=Counter()
    def handle(self,field,payload):
        if field==3:
            self.counts['weather_location_requests']+=1
            request=pb_one(payload,1,0,0)
            if any(n!=1 or wire!=0 for n,wire,_ in protobuf_fields(payload)) or request!=0:
                self.counts['weather_location_nonstandard_refused']+=1
                return pb_bytes(13,pb_bytes(4,pb_uint(1,3))),None
            snapshot=self.monitor.snapshot()
            data=location_data(snapshot)
            if data is None:
                self.counts['weather_location_unavailable']+=1
                return pb_bytes(13,pb_bytes(4,pb_uint(1,2))),None
            self.counts['weather_location_responses']+=1
            return pb_bytes(13,pb_bytes(4,pb_uint(1,1)+pb_bytes(2,data))),snapshot
        if field==5:
            # No continuous tracking from a weather cache. Reply explicitly.
            enabled=pb_one(payload,1,0)
            if enabled not in (0,1):return None
            self.counts['weather_location_subscription_requests']+=1
            self.counts['weather_location_subscription_refused']+=int(enabled==1)
            return pb_bytes(13,pb_bytes(6,pb_uint(1,2 if enabled else 1))),None
        return None
