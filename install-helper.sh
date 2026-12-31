#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" -eq 0 ]; then
    echo "Run install-helper.sh as the normal phone user, not sudo." >&2
    exit 1
fi
case "${1:-}" in
    ""|--offline) ;;
    *) echo "Usage: sh install-helper.sh [--offline]" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
/usr/bin/python3 -c 'import sys,sqlite3,ctypes,fcntl,resource; sys.exit(0 if sys.version_info >= (3,10) else "Python 3.10+ required")'
systemctl --user show-environment >/dev/null
# Only the normal user's local data directory is changed. Existing imports are untouched.
/usr/bin/python3 -B helper/dependencies.py "$@" ||
    echo "One or more optional dependencies are unavailable; installing helpers with reduced functionality."
if systemctl --user is-active --quiet openexpress-mtp.service; then
    systemctl --user stop openexpress-mtp.service
fi
if systemctl --user is-active --quiet openexpress-ble.service; then
    systemctl --user stop openexpress-ble.service
fi
if systemctl --user is-active --quiet openexpress-report.service; then
    systemctl --user stop openexpress-report.service
fi
base="$HOME/.local/lib/openexpress-mtp"
mkdir -p "$base/helper" "$base/app" "$HOME/.config/systemd/user"
cp helper/direct.py helper/mass.py helper/watch.py helper/gpx_usb.py helper/gpx_ble.py helper/bluez.py helper/gfdi.py helper/exploresync.py helper/companion.py helper/findphone.py helper/weather.py helper/weather_auth.py helper/weather_http.py helper/weather_codec.py helper/weather_location.py helper/calls.py helper/notifications.py helper/companion_runtime.py helper/ble.py helper/dependencies.py helper/reports.py "$base/helper/"
cp app/*.py "$base/app/"
cat >"$HOME/.config/systemd/user/openexpress-mtp.service" <<'UNIT'
[Unit]
Description=Read Garmin activities on USB connection
[Service]
EnvironmentFile=-%h/.local/lib/openexpress-mtp/usb.env
ExecStart=/usr/bin/python3 -B %h/.local/lib/openexpress-mtp/helper/watch.py
Restart=on-failure
RestartSec=15
UMask=0077
NoNewPrivileges=yes
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable openexpress-mtp.service
systemctl --user restart openexpress-mtp.service
systemctl --user is-active openexpress-mtp.service
# Separate service keeps USB imports working even if Bluetooth is unavailable.
cat >"$HOME/.config/systemd/user/openexpress-ble.service" <<'UNIT'
[Unit]
Description=Garmin Bluetooth sync and opt-in companion (experimental)
[Service]
EnvironmentFile=-%h/.local/lib/openexpress-mtp/ble.env
ExecStart=/usr/bin/python3 -B %h/.local/lib/openexpress-mtp/helper/ble.py
Restart=on-failure
RestartSec=15
UMask=0077
NoNewPrivileges=yes
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable openexpress-ble.service
systemctl --user restart openexpress-ble.service
systemctl --user is-active openexpress-ble.service
# Separate local report export service (no Bluetooth, USB, or network dependency).
cat >"$HOME/.config/systemd/user/openexpress-report.service" <<'UNIT'
[Unit]
Description=Export openExpress health reports as local PDFs
[Service]
ExecStart=/usr/bin/python3 -B %h/.local/lib/openexpress-mtp/helper/reports.py
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=yes
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable openexpress-report.service
systemctl --user restart openexpress-report.service
systemctl --user is-active openexpress-report.service
