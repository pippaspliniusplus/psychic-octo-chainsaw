#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run only from a complete, independently signature-verified release ZIP.
# This does not install a Click, touch system trust or request root privileges.
set -euo pipefail
cd "$(dirname "$0")"
[[ $(id -u) != 0 ]] || { echo 'Run as the normal phone user, not sudo.' >&2; exit 1; }
[[ $# -le 1 && ( $# == 0 || ${1:-} == --offline ) ]] || { echo 'Usage: bash install-store-helpers.sh [--offline]' >&2; exit 2; }
command -v click >/dev/null
python3 -B store-preflight.py
printf '\nThe optional services run as your phone user, outside Click confinement.\n'
printf 'Use only a ZIP whose detached release signature and full key fingerprint you have independently verified.\n'
printf 'This starts/updates USB/MTP, experimental Bluetooth and local PDF services; existing data is retained.\n'
[[ -t 0 ]] || { echo 'An interactive Terminal confirmation is required.' >&2; exit 1; }
read -r -p 'Install these optional services? Type INSTALL to proceed: ' answer
[[ "$answer" == INSTALL ]] || { echo 'Cancelled; no services changed.'; exit 1; }
bash install-helper.sh "$@"
