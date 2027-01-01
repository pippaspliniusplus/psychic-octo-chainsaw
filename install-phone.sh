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
while (( $# )); do
    case "$1" in
        --offline) helper_opts=(--offline); shift ;;
        --allow-unsigned)
            (( ${#click_opts[@]} == 0 )) || { echo "Conflicting trust options" >&2; exit 2; }
            click_opts=(--allow-unsigned); shift ;;
        --temporary-trust)
            [[ $# -ge 3 && ${#click_opts[@]} == 0 ]] || { echo "Temporary trust needs a public key and full fingerprint; no unsigned option" >&2; exit 2; }
            click_opts=(--temporary-trust "$2" "$3"); shift 3 ;;
        *) echo "Usage: bash install-phone.sh [--offline] [--allow-unsigned | --temporary-trust PUBLIC_KEY FULL_FINGERPRINT]" >&2; exit 2 ;;
    esac
done
command -v click >/dev/null || { echo "Ubuntu Touch click command is required." >&2; exit 1; }
pkg=openexpress.private_0.52.10_all.click
test -f "$pkg" || { echo "Extract the complete release ZIP including the Click file." >&2; exit 1; }
click framework list | grep -F ubuntu-touch-24.04-1.x >/dev/null || {
    echo "This release requires the Ubuntu Touch 24.04-1.x framework." >&2
    exit 1
}
bash install-click.sh "./$pkg" "${click_opts[@]}"
bash install-helper.sh "${helper_opts[@]}"
