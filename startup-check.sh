#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Read local service status and exercise the Python startup entry point.
# No data or raw notification contents are printed. No services are changed.
set -u
cd "$(dirname "$0")"
case "${1:-}" in
    ""|--scan) ;;
    *) echo "Usage: bash startup-check.sh [--scan]" >&2; exit 2 ;;
esac
test "$#" -le 1 || exit 2
if [ "$(id -u)" -eq 0 ]; then
    echo "Run as the normal phone user, not sudo."; exit 1
fi
printf 'openExpress startup check\n'
for service in openexpress-mtp.service openexpress-ble.service openexpress-report.service; do
    printf '%s: ' "$service"
    systemctl --user is-active "$service" || true
done
# Show the actual registered Click version. A fallback is not proof of registration.
if manifest=$(click info openexpress.private 2>/dev/null) && 
    printf '%s' "$manifest" | python3 -c 'import json,sys; print("Registered Click:",json.load(sys.stdin)["version"])'; then
    :
else
    echo "Registered Click: not reported for this user; inspecting installed files separately."
fi
# Prefer installed Click or use the known release sources as a local comparator.
appdir="$(click pkgdir openexpress.private 2>/dev/null || true)"
if [ ! -f "$appdir/mobile.py" ]; then appdir=/opt/click.ubuntu.com/openexpress.private/current; fi
if [ ! -f "$appdir/mobile.py" ]; then appdir="$PWD/app"; echo "Testing extracted app sources (installed app directory not found)."; else echo "Testing installed app sources."; fi
if [ ! -f "$appdir/mobile.py" ]; then echo "Python app sources not found."; exit 1; fi
# Use a fresh interpreter, just as the real GUI does. A blocked DB call exits.
timeout 30s env PYTHONPATH="$appdir" OE_STARTUP_SCAN="${1:-}" python3 -B - <<'PY'
import os,time
start=time.monotonic()
print("Python import: starting",flush=True)
import mobile
print("Python import: OK (%.2f s)"%(time.monotonic()-start),flush=True)
start=time.monotonic()
print("mobile.state(): starting",flush=True)
state=mobile.state()
assert isinstance(state,dict) and isinstance(state.get('live'),dict)
print("mobile.state(): OK (%.2f s)"%(time.monotonic()-start),flush=True)
if os.environ.get('OE_STARTUP_SCAN')=='--scan':
    start=time.monotonic()
    print("mobile.scan(): starting",flush=True)
    data=mobile.scan()
    assert isinstance(data,dict) and isinstance(data.get('rows'),list)
    print("mobile.scan(): OK (%.2f s)"%(time.monotonic()-start),flush=True)
PY
rc=$?
if [ "$rc" -eq 124 ]; then echo "Startup check timed out after 30 seconds."; fi
if [ "$rc" -ne 0 ]; then echo "Startup check exited with status $rc. Review any traceback for private data before sharing."; fi
exit "$rc"
