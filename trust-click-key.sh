#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Explicit one-time native debsig trust enrollment. No remounts or security bypass.
set -euo pipefail
die() { echo "openExpress trust: $*" >&2; exit 1; }
[[ $# -eq 2 ]] || die 'Usage: bash trust-click-key.sh PUBLIC_KEY FULL_FINGERPRINT'
[[ $(id -u) -ne 0 ]] || die 'Run as the normal phone user.'
command -v debsig-verify >/dev/null || die 'debsig-verify not available on this phone.'
command -v gpg >/dev/null || die 'GnuPG not available on this phone.'
[[ -f "$1" ]] || die 'Public key not found.'
script_dir=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
id=$(python3 "$script_dir/package-signing.py" prepare-trust "$1" "$2" "$tmp/trust")
[[ "$id" =~ ^[0-9A-F]{16}$ ]] || die 'Invalid signing key ID.'
keydir="/usr/share/debsig/keyrings/$id"
policydir="/etc/debsig/policies/$id"
key="$keydir/openexpress.gpg"
policy="$policydir/openexpress.pol"
keysource="$tmp/trust/keyrings/$id/openexpress.gpg"
policysource="$tmp/trust/policies/$id/openexpress.pol"
echo "Public key fingerprint verified: ${2^^}"
echo 'This authorizes native verification of packages signed with this key, not only openExpress.'
echo 'Use a dedicated release key and never enter a fingerprint from an unverified download.'
read -r -p 'Enroll this key in the system debsig policy? Type YES: ' answer
[[ "$answer" == YES ]] || die 'No system trust changes made.'
# Do not overwrite or extend an existing conflicting policy directory.
for dir in "$keydir" "$policydir"; do
    [[ ! -L "$dir" ]] || die "Unexpected symbolic link: $dir"
done
for pair in "$keysource|$key" "$policysource|$policy"; do
    src=${pair%%|*}; dst=${pair#*|}
    [[ ! -L "$dst" ]] || die "Unexpected symbolic link: $dst"
    if [[ -e "$dst" ]]; then cmp -s "$src" "$dst" || die "Conflicting existing file: $dst"; fi
done
# No mount changes: if a device has a read-only system, the write fails visibly.
sudo install -d -m 0755 "$keydir" "$policydir" || die 'System trust paths not writable; do not remount automatically. Use a supported trust provisioning method.'
if [[ ! -e "$key" ]]; then sudo install -m 0644 "$keysource" "$key"; fi
if [[ ! -e "$policy" ]]; then sudo install -m 0644 "$policysource" "$policy"; fi
cmp -s "$keysource" "$key" && cmp -s "$policysource" "$policy" || die 'Trust files could not be verified.'
echo "Native trust enrolled for $id. Verify the signed Click using debsig-verify before installing."
