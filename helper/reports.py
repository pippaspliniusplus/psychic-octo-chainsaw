#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, offline PDF export worker for Ubuntu Touch confinement."""
import fcntl
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'app'))
import mobile
import report_export
import report_pdf
import diagnostics
from oecommon import DATA

def build(mode,anchor,german):
    # Reuse the same cached, validated local measurements as the application.
    if mode=='day':
        data=mobile.daily_health(anchor);start=end=anchor
    else:
        data=mobile.period_stats(mode,anchor)
        start=data.get('start');end=data.get('end')
    return report_pdf.build(mode,anchor,data,german),start,end

def watch():
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (DATA/'report.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        report_export.reset(DATA)
        diagnostics.reset(DATA)
        while True:
            try:
                diagnostics.process(DATA,Path.home()/'Downloads')
                report_export.process(DATA,Path.home()/'Downloads',build)
            except Exception as exc:print(type(exc).__name__,flush=True)
            time.sleep(2)

if __name__=='__main__':
    os.umask(0o077)
    watch()
