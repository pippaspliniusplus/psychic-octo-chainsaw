#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run in a normal phablet terminal on the Ubuntu Touch phone.
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" -eq 0 ]; then
    echo "Run without sudo. The script invokes sudo only to install the Click." >&2
    exit 1
fi
case "${1:-}" in
    ""|--offline) ;;
    *) echo "Usage: bash install-phone.sh [--offline]" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
command -v click >/dev/null || { echo "Ubuntu Touch click command is required." >&2; exit 1; }
pkg=openexpress.private_0.47.3_all.click
test -f "$pkg" || { echo "Extract the complete release ZIP including the Click file." >&2; exit 1; }
click framework list | grep -F ubuntu-touch-24.04-1.x >/dev/null || {
    echo "This release requires the Ubuntu Touch 24.04-1.x framework." >&2
    exit 1
}
sudo click install --all-users --allow-unauthenticated "./$pkg"
bash install-helper.sh "$@"
