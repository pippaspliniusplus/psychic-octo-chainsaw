#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 -B test.py
python3 -B test_mtp.py
python3 -B test_release.py
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/control"
cp manifest.json "$tmp/control/manifest"
python3 - <<'PY' > "$tmp/control/control"
import json
m=json.load(open("manifest.json"))
print("Click-Version: 0.4")
print("Package:",m["name"])
for key in ["version","architecture","maintainer","description"]:
    print(key.title()+":",m[key])
PY
(cd app && md5sum *.py *.svg *.qml *.json *.desktop LICENSE > "$tmp/control/md5sums" && tar --sort=name --mtime=@0 --owner=0 --group=0 -czf "$tmp/data.tar.gz" *.py *.svg *.qml *.json *.desktop LICENSE)
tar --sort=name --mtime=@0 --owner=0 --group=0 -C "$tmp/control" -czf "$tmp/control.tar.gz" .
echo 2.0 > "$tmp/debian-binary"
echo 0.4 > "$tmp/_click-binary"
out="$PWD/openexpress.private_0.3.0_all.click"
(cd "$tmp" && ar rcD package.click debian-binary _click-binary control.tar.gz data.tar.gz && mv package.click "$out")
dpkg-deb -x "$out" "$tmp/check"
(cd "$tmp/check" && md5sum -c ../control/md5sums)
