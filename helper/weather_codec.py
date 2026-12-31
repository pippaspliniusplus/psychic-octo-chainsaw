# SPDX-License-Identifier: GPL-3.0-or-later
"""Encode the bounded subset of Garmin binary JSON needed for weather replies.
Wire format: big-endian section headers, UTF-8 string table with offset refs,
then a breadth-first stream of tagged values. No decoder for arbitrary inputs.
See WEATHER.md for protocol reference. Only internally constructed values.
"""
from collections import deque
import math
import struct

MAX_ENCODED=8192

def encode(value):
    strings={}; table=bytearray(); data=bytearray()
    queue=deque([value]); count=0
    while queue:
        obj=queue.popleft();count+=1
        if count>2048:raise ValueError('too many JSON values')
        if obj is None:data.append(0)
        elif type(obj) is bool:data.extend((9,int(obj)))
        elif type(obj) is int:
            if -2**31<=obj<2**31:data.extend(b'\x01'+struct.pack('>i',obj))
            elif -2**63<=obj<2**63:data.extend(b'\x0e'+struct.pack('>q',obj))
            else:raise ValueError('integer range')
        elif type(obj) is float:
            if not math.isfinite(obj):raise ValueError('non-finite')
            data.extend(b'\x0f'+struct.pack('>d',obj))
        elif isinstance(obj,str):
            if obj not in strings:
                raw=obj.encode('utf-8')
                if len(raw)>1024 or b'\0' in raw:raise ValueError('string range')
                strings[obj]=len(table)
                table.extend(struct.pack('>H',len(raw)+1)+raw+b'\0')
            data.extend(b'\x03'+struct.pack('>I',strings[obj]))
        elif isinstance(obj,list):
            data.extend(b'\x05'+struct.pack('>I',len(obj)));queue.extend(obj)
        elif isinstance(obj,dict):
            data.extend(b'\x0b'+struct.pack('>I',len(obj)))
            for k,v in obj.items():
                if not isinstance(k,str):raise ValueError('non-string key')
                queue.extend((k,v))
        else:raise ValueError('unsupported value')
        if len(table)+len(data)+16>MAX_ENCODED:raise ValueError('encoded size')
    prefix=b'\xab\xcd\xab\xcd'+struct.pack('>I',len(table))+table if table else b''
    return bytes(prefix+b'\xda\x7a\xda\x7a'+struct.pack('>I',len(data))+data)
