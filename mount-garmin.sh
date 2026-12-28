#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
    ""|--mount) action=--mount ;;
    --list|--unmount|--mount-rw) action="$1" ;;
    *) echo "Usage: bash mount-garmin.sh [--list|--mount|--mount-rw|--unmount]" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
exec /usr/bin/python3 -B helper/mass.py "$action"
