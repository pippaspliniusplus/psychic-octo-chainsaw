#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Match registered store Click code to the verified standalone helper bundle."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent

def verify(installed, manifest, appdir, source):
    for key in ('name','version','framework','architecture'):
        if installed.get(key)!=manifest.get(key):
            raise ValueError(f'Installed Click {key} does not match this release')
    if not appdir.is_dir():
        raise ValueError('Registered Click directory is unavailable')
    for path in sorted(source.iterdir()):
        if not path.is_file() or path.suffix not in ('.py','.qml','.json','.svg','.desktop') and path.name!='LICENSE':
            continue
        actual=appdir/path.name
        if not actual.is_file() or actual.is_symlink() or hashlib.sha256(actual.read_bytes()).digest()!=hashlib.sha256(path.read_bytes()).digest():
            raise ValueError(f'Installed Click differs from verified release: {path.name}')
    if not (source/'Main.qml').is_file() or not (source/'mobile.py').is_file():
        raise ValueError('Incomplete release source')

def main():
    try:
        manifest=json.loads((ROOT/'manifest.json').read_text())
        installed=json.loads(subprocess.check_output(['click','info',manifest['name']],text=True))
        appdir=Path(subprocess.check_output(['click','pkgdir',manifest['name']],text=True).strip())
        if not appdir.is_absolute(): raise ValueError('Click directory unavailable')
        verify(installed,manifest,appdir,ROOT/'app')
    except (OSError,ValueError,subprocess.CalledProcessError) as e:
        print(f'Helper setup refused: {e}',file=sys.stderr); return 1
    print('Registered Click version, framework and installed app source bytes match the release.')
    return 0

if __name__=='__main__': raise SystemExit(main())
