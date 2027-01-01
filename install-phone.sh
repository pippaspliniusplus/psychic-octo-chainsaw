#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run in a normal phablet terminal on the Ubuntu Touch phone.
set -euo pipefail
cd "$(dirname "$0")"
if [ "$(id -u)" -eq 0 ]; then
    echo "Run without sudo. The script invokes sudo only to install the Click." >&2
    exit 1
fi
helper_opts=()
click_opts=()
for arg in "$@"; do
    case "$arg" in
        --offline) helper_opts=(--offline) ;;
        --allow-unsigned) click_opts=(--allow-unsigned) ;;
        *) echo "Usage: bash install-phone.sh [--offline] [--allow-unsigned]" >&2; exit 2 ;;
    esac
done
command -v click >/dev/null || { echo "Ubuntu Touch click command is required." >&2; exit 1; }
pkg=openexpress.private_0.52.6_all.click
test -f "$pkg" || { echo "Extract the complete release ZIP including the Click file." >&2; exit 1; }
click framework list | grep -F ubuntu-touch-24.04-1.x >/dev/null || {
    echo "This release requires the Ubuntu Touch 24.04-1.x framework." >&2
    exit 1
}
bash install-click.sh "./$pkg" "${click_opts[@]}"
bash install-helper.sh "${helper_opts[@]}"
