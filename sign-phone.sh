#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run from the native Ubuntu Touch Terminal, not from inside Libertine.
# Sign with a key already held in the named container. No secret export or OS changes.
set -euo pipefail
die() { echo "openExpress phone signer: $*" >&2; exit 1; }
[[ $# -eq 2 ]] || die 'Usage: bash sign-phone.sh CONTAINER_ID FULL_FINGERPRINT'
[[ "$1" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]] || die 'Invalid Libertine container ID.'
fingerprint=${2^^}
[[ "$fingerprint" =~ ^[0-9A-F]{40}$ ]] || die 'Enter the full primary signing fingerprint.'
command -v libertine-launch >/dev/null || die 'Run in the native phone Terminal, not inside Libertine.'
downloads=$(realpath "$HOME/Downloads")
script=$(realpath "$(dirname "$0")/package-signing.py")
[[ -f "$script" && "$script" == "$downloads/"* ]] || die 'Extract the complete release ZIP under Downloads.'
rel=${script#"$downloads/"}
version=0.52.10
[[ -f "$downloads/openExpress-UT-$version.zip" ]] || die "Download openExpress-UT-$version.zip into Downloads."
[[ ! -e "$downloads/signed-$version" ]] || die "Output signed-$version already exists. Keep it separate; do not overwrite."
# Downloads is shared with the container. Always address it from the
# container's own HOME, not by inheriting the host's environment.
DISPLAY= exec libertine-launch -i "$1" /bin/bash -c '
    set -euo pipefail
    # The observed host TLS padding preload is absent in Noble Libertine.
    # It is already ignored by the loader. Remove only this missing entry
    # in the child shell; leave any other preload and the phone OS unchanged.
    if [[ "${LD_PRELOAD:-}" == /usr/lib/aarch64-linux-gnu/libtls-padding.so && ! -e "$LD_PRELOAD" ]]; then
        unset LD_PRELOAD
    fi
    GPG_TTY=$(tty) || { echo "Run the phone signer from an interactive Terminal." >&2; exit 1; }
    export GPG_TTY
    cd "$HOME/Downloads"
    for tool in gpg gpgv ar debsig-verify python3; do
        command -v "$tool" >/dev/null || { echo "Missing in Libertine: $tool" >&2; exit 1; }
    done
    exec python3 "$1" sign-release "openExpress-UT-$2.zip" "$3" "signed-$2"
' bash "$rel" "$version" "$fingerprint"
