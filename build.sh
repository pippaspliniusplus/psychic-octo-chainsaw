#!/bin/bash
set -eu
cd "$(dirname "$0")"
LC_ALL=C python3 -B test_qml_startup.py
python3 -B test_install_click.py
python3 -B test_signing.py
python3 -B test_openstore.py
python3 -B test.py
python3 -B test_mtp.py
python3 -B test_release.py
python3 -B test_ble.py
python3 -B test_pairing.py
python3 -B test_dependencies.py
python3 -B test_mass.py
python3 -B test_usb_lifecycle.py
python3 -B test_history.py
python3 -B test_v039.py
python3 -B test_v040.py
python3 -B test_v041.py
python3 -B test_v042.py
python3 -B test_v043.py
python3 -B test_v044.py
python3 -B test_v045.py
python3 -B test_v046.py
python3 -B test_v047.py
python3 -B test_v0471.py
python3 -B test_v0472.py
python3 -B test_v0473.py
python3 -B test_v048.py
python3 -B test_v0481.py
python3 -B test_v049.py
python3 -B test_v0495.py
python3 -B test_v0496.py
python3 -B test_v0497.py
python3 -B test_v0498.py
python3 -B test_v0499.py
python3 -B test_v050.py
python3 -B test_v0501.py
python3 -B test_v051.py
python3 -B test_v0511.py
python3 -B test_v0513.py
python3 -B test_v052.py
python3 -B test_v0521.py
python3 -B test_sports.py
python3 -B test_health.py
python3 -B test_wellness.py
python3 -B test_calendar.py
python3 -B test_insights.py
python3 -B test_counters.py
python3 -B test_movement.py
python3 -B test_calories.py
python3 -B test_fitness.py
python3 -B test_breathing.py
python3 -B test_training.py
python3 -B test_readiness.py
python3 -B test_scale.py
python3 -B test_scale_health.py
python3 -B test_bloodpressure.py
python3 -B test_manual.py
python3 -B test_reports.py
python3 -B test_gpx.py
python3 -B test_gpx_ble.py
if command -v node >/dev/null 2>&1; then node test_calendar.js; node test_insights.js; node test_search_keyboard.js; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/control"
python3 - "$tmp/control" <<'PY'
import json
import pathlib
import subprocess
import sys
m=json.load(open("manifest.json"))
m["installed-size"]=int(subprocess.check_output(["du","-ks","--apparent-size","app"],text=True).split()[0])
out=pathlib.Path(sys.argv[1])
(out/"manifest").write_text(json.dumps(m,indent=2)+"\n")
with (out/"control").open("w") as f:
    print("Click-Version: 0.4", file=f)
    print("Package:",m["name"],file=f)
    for key in ["version","architecture","maintainer","description","installed-size"]:
        print(key.title()+":",m[key],file=f)
PY
# Every member in the Click data tarball must be relative to "./".
# Avoid implicit inclusion of editor backups, bytecode, or test data.
(cd app && md5sum *.py *.svg *.qml *.json *.desktop LICENSE > "$tmp/control/md5sums" && tar --sort=name --mtime=@0 --owner=0 --group=0 -czf "$tmp/data.tar.gz" ./*.py ./*.svg ./*.qml ./*.json ./*.desktop ./LICENSE)
tar --sort=name --mtime=@0 --owner=0 --group=0 -C "$tmp/control" -czf "$tmp/control.tar.gz" .
echo 2.0 > "$tmp/debian-binary"
echo 0.4 > "$tmp/_click-binary"
out="$PWD/openexpress.private_0.52.11_all.click"
(cd "$tmp" && ar rcD package.click debian-binary _click-binary control.tar.gz data.tar.gz && mv package.click "$out")
# Check the actual finished archive, not just dpkg's permissive extractor.
python3 -B test_click.py "$out"
sha256sum "$(basename "$out")" > CLICK-SHA256SUMS
dpkg-deb -x "$out" "$tmp/check"
(cd "$tmp/check" && md5sum -c ../control/md5sums)
