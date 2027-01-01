#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Install and verify the development Click for the logged-in user.
# No app-data removal, package-manager repair, AppArmor bypass or OS changes.
set -euo pipefail

die() { echo "openExpress installer: $*" >&2; exit 1; }
[[ $# -ge 1 && $# -le 2 ]] || die 'Usage: bash install-click.sh PATH_TO_CLICK [--allow-unsigned]'
allow_unsigned=0
if [[ $# -eq 2 ]]; then
    [[ "$2" == --allow-unsigned ]] || die 'Unknown installer option.'
    allow_unsigned=1
fi
script_dir=$(cd "$(dirname "$0")" && pwd)
[[ $(id -u) -ne 0 ]] || die 'Run as the normal Ubuntu Touch user, not root.'
command -v click >/dev/null || die 'Click is required.'
command -v python3 >/dev/null || die 'Python 3 is required.'
pkg=$(realpath -- "$1")
base=$(basename -- "$pkg")
[[ "$base" =~ ^openexpress\.private_([0-9]+\.[0-9]+\.[0-9]+)_all\.click$ ]] || die 'Unexpected Click filename.'
version=${BASH_REMATCH[1]}
user=$(id -un)
uid=$(id -u)
[[ -f "$pkg" && -f "$(dirname "$pkg")/CLICK-SHA256SUMS" ]] || die 'Extract the complete ZIP (including CLICK-SHA256SUMS).'
# Read only the checksum of this exact filename. Never execute another line from the checksum file.
expected=$(awk -v name="$base" '$2==name {print $1; n++} END {if(n!=1) exit 1}' "$(dirname "$pkg")/CLICK-SHA256SUMS") || die 'Missing or duplicate Click checksum.'
[[ "$expected" =~ ^[0-9a-fA-F]{64}$ ]] || die 'Invalid Click checksum.'
actual=$(sha256sum "$pkg" | cut -d' ' -f1)
[[ "$actual" == "${expected,,}" ]] || die 'Click checksum mismatch; download the ZIP again.'
echo "Click SHA-256 verified: $version (integrity only, not a trusted signature)."
signature_state=$(python3 "$script_dir/package-signing.py" inspect "$pkg") || die 'Invalid Click signature layout.'
auth=()
case "$signature_state" in
    signed)
        command -v debsig-verify >/dev/null || die 'Native debsig-verify is required; no installation attempted.'
        debsig-verify "$pkg" || die 'Native signature verification failed. Check your trusted public key; no installation attempted.'
        echo "Native Click signature verified."
        ;;
    unsigned)
        [[ "$allow_unsigned" -eq 1 ]] || die 'Unsigned development Click. Sign the release first (SIGNING.md), or explicitly use --allow-unsigned for development.'
        echo 'Unsigned development Click explicitly accepted. The native signature warning is expected.'
        auth=(--allow-unauthenticated)
        ;;
    *) die 'Unexpected Click signature state.' ;;
esac
click framework list | grep -F ubuntu-touch-24.04-1.x >/dev/null || die 'Ubuntu Touch 24.04-1.x framework is required.'
manifest_matches() {
    click info "$1" | python3 -c 'import json,sys; m=json.load(sys.stdin); sys.exit(0 if m.get("name")=="openexpress.private" and m.get("version")==sys.argv[1] else 1)' "$version"
}
# Verify the archive metadata itself before making privileged changes.
manifest_matches "$pkg" || die 'Unexpected Click manifest.'
runtime=${XDG_RUNTIME_DIR:-/run/user/$uid}
export XDG_RUNTIME_DIR="$runtime"
# Prefer the existing session bus. Do not start a second bus or install dbus-launch.
if [[ -z "${DBUS_SESSION_BUS_ADDRESS:-}" && -S "$runtime/bus" ]]; then
    export DBUS_SESSION_BUS_ADDRESS="unix:path=$runtime/bus"
fi
bus_ok() {
    [[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]] || return 1
    if command -v busctl >/dev/null; then
        busctl --address="$DBUS_SESSION_BUS_ADDRESS" --no-pager list >/dev/null 2>&1
    elif command -v dbus-send >/dev/null; then
        dbus-send --bus="$DBUS_SESSION_BUS_ADDRESS" --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ListNames >/dev/null 2>&1
    else
        return 1
    fi
}
# Recover from a stale inherited address using the standard socket if it exists.
if ! bus_ok; then
    if [[ -S "$runtime/bus" ]]; then
        export DBUS_SESSION_BUS_ADDRESS="unix:path=$runtime/bus"
    fi
    bus_ok || die 'No reachable user D-Bus session. Open Terminal in the logged-in Lomiri session and retry; no installation attempted.'
fi
echo "User session bus reachable; installing for $user."
log=$(mktemp)
trap 'rm -f "$log"' EXIT
# Only pass the two required session variables through sudo, not the whole environment.
priv_click() {
    sudo env "XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR" "DBUS_SESSION_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS" click "$@"
}
# Keep root installer output visible. A nonzero exit is not treated as success.
if ! priv_click install --user="$user" "${auth[@]}" "$pkg" 2>&1 | tee "$log"; then
    die 'Click installation failed. Helpers were not updated.'
fi
if ! manifest_matches openexpress.private 2>/dev/null; then
    echo "Click did not report registration for $user; repairing registration for this package only."
    priv_click register --user="$user" openexpress.private "$version" || die 'Click registration failed; helpers were not updated.'
fi
manifest_matches openexpress.private || die 'Could not verify the registered version; helpers were not updated.'
appdir=$(click pkgdir openexpress.private) || die 'Could not resolve the registered application directory.'
[[ -f "$appdir/Main.qml" && -f "$appdir/mobile.py" ]] || die 'Registered application files missing.'
if grep -Fq 'Unable to connect to user bus' "$log"; then
    echo 'System user-bus hook still reported an error. Registration verified; restart Lomiri/phone if the launcher does not update.' >&2
fi
if grep -Fq 'Error removing' "$log" && grep -Fq '/var/cache/apparmor/' "$log"; then
    echo 'System reported a stale AppArmor cache cleanup error. No cache or policy was deleted or disabled by this installer.' >&2
fi
echo "Registered and verified openExpress $version for $user."
