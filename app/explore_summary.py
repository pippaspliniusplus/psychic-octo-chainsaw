# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert a validated ExploreSync line to a *derived* local summary FIT."""
import math
import struct
import fit

def record(local,global_id,fields):
    out=bytearray([0x40|local,0,0])+struct.pack('<H',global_id)+bytes([len(fields)])
    for n,size,base,value in fields:out.extend((n,size,base))
    out.append(local)
    for n,size,base,value in fields:out.extend(int(value).to_bytes(size,'little'))
    return bytes(out)

def encode(v):
    start,end,timer,sport=(v.get(k) for k in ('start','end','timer','sport'))
    if not all(type(a) is int for a in (start,end,timer,sport)):raise ValueError('unsupported')
    if not (fit.FIT_EPOCH_OFFSET+0x10000000<=start<=end<=0xffffffff and 0<timer<=4294967 and 0<=sport<255 and sport!=60):
        raise ValueError('unsupported')
    # First/last recorded point time, not the upload/creation time.
    # Do not infer a starting time if no timestamps were present.
    if timer>end-start+120:raise ValueError('unsupported')
    f=[(2,4,134,start-fit.FIT_EPOCH_OFFSET),(253,4,134,end-fit.FIT_EPOCH_OFFSET),
       (5,1,0,sport),(8,4,134,timer*1000)]
    def opt(key,n,size,base,scale=1,minimum=0):
        val=v.get(key)
        if type(val) not in (int,float) or not math.isfinite(val) or val<minimum:return
        val=round(val*scale)
        if 0<=val<(1<<(size*8))-1:f.append((n,size,base,val))
    opt('sub_sport',6,1,0)
    if type(v.get('elapsed')) is int and v['elapsed']>=timer:opt('elapsed',7,4,134,1000)
    opt('distance',9,4,134,100);opt('ascent',22,2,132);opt('descent',23,2,132)
    opt('calories',11,2,132);opt('avg_hr',16,1,2,minimum=1)
    opt('avg_cadence',18,1,2);opt('avg_speed',14,2,132,1000)
    payload=record(0,0,[(0,1,0,20),(1,2,132,255),(2,2,132,0x4f45)])+record(1,18,f)
    header=struct.pack('<BBHI4s',14,0x10,0,len(payload),b'.FIT')
    header+=struct.pack('<H',fit.crc16(header))
    raw=header+payload
    return raw+struct.pack('<H',fit.crc16(raw))
