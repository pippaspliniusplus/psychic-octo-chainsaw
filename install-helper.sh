#!/bin/sh
set -eu
cd "$(dirname "$0")"
/usr/bin/python3 -c 'import sys,sqlite3,ctypes,fcntl,resource; sys.exit(0 if sys.version_info >= (3,10) else "Python 3.10+ required")'
systemctl --user show-environment >/dev/null
/usr/bin/python3 -c 'import ctypes; ctypes.CDLL("libmtp.so.9")' 2>/dev/null || echo "Direct MTP unavailable. Only mounted GVfs devices can work."
if systemctl --user is-active --quiet openexpress-mtp.service; then
    systemctl --user stop openexpress-mtp.service
fi
base="$HOME/.local/lib/openexpress-mtp"
mkdir -p "$base/helper" "$base/app" "$HOME/.config/systemd/user"
cp helper/direct.py helper/watch.py "$base/helper/"
cp app/fit.py app/oecommon.py app/xmldevice.py "$base/app/"
cat >"$HOME/.config/systemd/user/openexpress-mtp.service" <<'UNIT'
[Unit]
Description=Read Garmin activities on USB connection
[Service]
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
