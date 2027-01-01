#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch an isolated real QML viewer populated exclusively with invented data."""
import argparse
import datetime as dt
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent

def seed(home):
    # The caller runs this in a fresh process with a fresh HOME, never the
    # installed app's home directory. Import only after HOME is set.
    if Path.home().resolve()!=home.resolve() or not (home/'.openexpress-demo').is_file():
        raise ValueError('Refusing to seed a non-demo home')
    sys.path.insert(0,str(ROOT/'app'))
    import fit, mobile, oecommon
    def msg(n,fields):
        return bytes([0x40,0,0])+struct.pack('<H',n)+bytes([len(fields)])+b''.join(bytes([f,len(v),t]) for f,t,v in fields)+b'\0'+b''.join(v for _,_,v in fields)
    u8=lambda n: bytes([n])
    u32=lambda n: struct.pack('<I',n)
    s16=lambda n: struct.pack('<h',n)
    def stamp(day,hour): return int(dt.datetime.combine(day,dt.time(hour)).timestamp())-fit.FIT_EPOCH_OFFSET
    def write(name,kind,t,*messages):
        body=msg(0,[(0,0,u8(kind)),(4,0x86,u32(t))])+b''.join(messages)
        raw=struct.pack('<BBHI4s',12,16,100,len(body),b'.FIT')+body
        raw+=struct.pack('<H',fit.crc16(raw))
        oecommon.validate(raw)
        (mobile.INBOX/(name+'.fit')).write_bytes(raw)
    mobile.INBOX.mkdir(mode=0o700,parents=True,exist_ok=False)
    today=dt.date.today()
    for i in range(12):
        day=today-dt.timedelta(days=i)
        t=stamp(day,7)
        if i%2==0:
            sport=2 if i%4==0 else 11
            write('demo-activity-'+str(i),4,t,msg(18,[(2,0x86,u32(t)),(5,0,u8(sport)),(8,0x86,u32((1800+i*90)*1000)),(9,0x86,u32((4200+i*300)*100)),(16,2,u8(105+i)),(17,2,u8(141+i))]))
        if i%3==0:
            write('demo-snapshot-'+str(i),70,t,msg(18,[(2,0x86,u32(t)),(5,0,u8(60)),(8,0x86,u32(120000))]),*[msg(20,[(253,0x86,u32(t+j*10)),(3,2,u8(62+(i+j)%9))]) for j in range(12)])
        write('demo-wellness-'+str(i),32,t,*[msg(55,[(253,0x86,u32(t+j*900)),(27,2,u8(60+(j*7+i)%24))]) for j in range(12)],*[msg(227,[(1,0x86,u32(t+j*900)),(0,0x83,s16((j*9+i)%50)),(3,0x83,s16(78-j))]) for j in range(12)])
        assert mobile.manual_save('scale',day.isoformat(),'07:15',{'weight':f'{73.2+(i%5)*0.1:.1f}'})['ok']
        if i%2==0: assert mobile.manual_save('bpm',day.isoformat(),'07:25',{'systolic':str(114+i%7),'diastolic':str(72+i%5),'pulse':str(62+i%6)})['ok']
    scan=mobile.scan()
    assert len(scan['rows'])==6 and len(scan['snapshots'])==4 and len(scan['calendar_days'])==12
    print('Synthetic demo: 6 activities, 4 snapshots, 12 calendar days; no live devices or personal data.')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--check',action='store_true',help='Create and validate demo data, without launching a GUI');args=ap.parse_args()
    if os.getuid()==0: raise SystemExit('Run as an ordinary user')
    with tempfile.TemporaryDirectory(prefix='openexpress-demo-') as name:
        home=Path(name);(home/'.openexpress-demo').touch()
        env=dict(os.environ,HOME=name,XDG_DATA_HOME=str(home/'data'),XDG_CONFIG_HOME=str(home/'config'),XDG_CACHE_HOME=str(home/'cache'),PYTHONDONTWRITEBYTECODE='1')
        # Do not import any local data or start any of the real helper services.
        subprocess.run([sys.executable,'-B','-c','import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); import importlib.util; s=importlib.util.spec_from_file_location("demo",sys.argv[1]+"/demo-preview.py"); m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.seed(Path(sys.argv[2]))',str(ROOT),name],env=env,check=True)
        if args.check: return
        app=home/'app';shutil.copytree(ROOT/'app',app,ignore=shutil.ignore_patterns('__pycache__'))
        qml=app/'Main.qml';text=qml.read_text();text=text.replace('applicationName: "openexpress.private"','applicationName: "openexpress.demo"',1).replace('busy?"•••":"0.52.11"','busy?"•••":"DEMO · 0.52.11"',1);qml.write_text(text)
        print('Capture the demo screen only; close this viewer to remove the temporary demo data.',flush=True)
        subprocess.run(['qmlscene',str(qml)],cwd=app,env=env,check=True)

if __name__=='__main__': main()
