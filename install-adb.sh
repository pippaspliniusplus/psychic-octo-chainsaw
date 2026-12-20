#!/bin/bash
set -eu
cd "$(dirname "$0")"
adb get-state
adb shell '/usr/bin/python3 -c "import sys,sqlite3,ctypes,fcntl,resource; sys.exit(sys.version_info < (3,10))" && command -v qmlscene && click framework list | grep -F ubuntu-touch-24.04-1.x && systemctl --user show-environment >/dev/null'
pkg=openexpress.private_0.3.0_all.click
test -f "$pkg" || bash build.sh
adb push "$pkg" /home/phablet/Downloads/
adb shell "pkcon install-local --allow-untrusted /home/phablet/Downloads/$pkg"
stage=$(adb shell 'mktemp -d /home/phablet/.oe-stage-XXXXXXXX' | tr -d '\r')
[[ "$stage" =~ ^/home/phablet/\.oe-stage-[a-zA-Z0-9]+$ ]]
adb shell "mkdir '$stage/app' '$stage/helper'"
adb push helper/direct.py helper/watch.py "$stage/helper/"
adb push app/fit.py app/oecommon.py app/xmldevice.py "$stage/app/"
adb push install-helper.sh "$stage/"
adb shell "sh '$stage/install-helper.sh' && rm -r '$stage'"
