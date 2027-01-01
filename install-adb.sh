#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mode=""
auth=""
for arg in "$@"; do
    case "$arg" in
        --offline) mode=--offline ;;
        --allow-unsigned) auth=--allow-unsigned ;;
        *) echo "Usage: bash install-adb.sh [--offline] [--allow-unsigned]" >&2; exit 2 ;;
    esac
done
adb get-state || { echo "No ADB device. If this is the phone terminal, run bash install-phone.sh instead." >&2; exit 1; }
adb shell '/usr/bin/python3 -c "import sys,sqlite3,ctypes,fcntl,resource; sys.exit(sys.version_info < (3,10))" && command -v qmlscene && click framework list | grep -F ubuntu-touch-24.04-1.x && systemctl --user show-environment >/dev/null'
pkg=openexpress.private_0.52.10_all.click
test -f "$pkg" && test -f CLICK-SHA256SUMS || bash build.sh
stage=$(adb shell 'mktemp -d /home/phablet/.oe-stage-XXXXXXXX' | tr -d '\r')
[[ "$stage" =~ ^/home/phablet/\.oe-stage-[a-zA-Z0-9]+$ ]]
adb shell "mkdir '$stage/app' '$stage/helper'"
adb push helper/direct.py helper/mass.py helper/watch.py helper/gpx_usb.py helper/gpx_ble.py helper/bluez.py helper/gfdi.py helper/exploresync.py helper/companion.py helper/findphone.py helper/weather.py helper/weather_auth.py helper/weather_http.py helper/weather_codec.py helper/weather_location.py helper/calls.py helper/notifications.py helper/companion_runtime.py helper/ble.py helper/dependencies.py helper/reports.py "$stage/helper/"
adb push app/*.py "$stage/app/"
adb push "$pkg" CLICK-SHA256SUMS install-click.sh install-helper.sh package-signing.py "$stage/"
echo "Installing Click (native signature verification unless explicitly unsigned); enter the phone sudo password if prompted."
adb shell -t "bash '$stage/install-click.sh' '$stage/$pkg' $auth && sh '$stage/install-helper.sh' $mode && rm -r '$stage'"
