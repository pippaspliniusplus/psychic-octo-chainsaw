# SPDX-License-Identifier: GPL-3.0-or-later
"""Check packaging invariants that dpkg-deb alone does not enforce."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

path=sys.argv[1]
def member(name):
    return subprocess.check_output(['ar','p',path,name])
assert subprocess.check_output(['ar','t',path],text=True).splitlines() in (
    ['debian-binary','_click-binary','control.tar.gz','data.tar.gz'],
    ['debian-binary','_click-binary','control.tar.gz','data.tar.gz','_gpgorigin'])
assert member('debian-binary')==b'2.0\n'
assert member('_click-binary')==b'0.4\n'
with tarfile.open(fileobj=io.BytesIO(member('control.tar.gz')),mode='r:gz') as ctl:
    manifest=json.load(ctl.extractfile('./manifest'))
    sums=ctl.extractfile('./md5sums').read().decode().splitlines()
    control=ctl.extractfile('./control').read().decode()
assert manifest['name']=='openexpress.private'
assert manifest['version']==json.loads(Path('manifest.json').read_text())['version']
assert manifest['architecture']=='all'
assert manifest['framework']=='ubuntu-touch-24.04-1.x'
assert isinstance(manifest['installed-size'],int) and manifest['installed-size']>0
assert 'Click-Version: 0.4\n' in control
assert 'Installed-Size: '+str(manifest['installed-size'])+'\n' in control
expected=dict((name,checksum) for checksum,name in [line.split(maxsplit=1) for line in sums])
actual={}
with tarfile.open(fileobj=io.BytesIO(member('data.tar.gz')),mode='r:gz') as data:
    for m in data:
        assert m.name.startswith('./'), f'Invalid Click member: {m.name}'
        assert m.isfile(), f'Unexpected entry: {m.name}'
        filename=m.name[2:]
        assert filename and '/' not in filename and filename not in actual
        assert m.mode & 0o444 == 0o444
        raw=data.extractfile(m).read()
        actual[filename]=hashlib.md5(raw).hexdigest()
        assert raw==Path('app',filename).read_bytes()
assert actual==expected
assert {'Main.qml','fit.py','health.py','wellness.py','training.py','scale.py','bloodpressure.py','manual.py','report_pdf.py','report_export.py','gpx.py','ManualEntry.qml','insights.py','BloodPressureChart.qml','HealthChart.qml','SleepChart.qml','MonthCalendar.qml','PeriodControl.qml','PeriodChart.qml','sports.py','mobile.py','openexpress.desktop','policy.json','LICENSE'}<=actual.keys()
for hooks in manifest['hooks'].values():
    assert all(value in actual for value in hooks.values())
print('Click structure, manifest, relative paths and checksums: OK')
