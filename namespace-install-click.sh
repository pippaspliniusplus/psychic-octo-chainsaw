#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Root stage for install-click.sh --temporary-trust, through private unshare.
# Never invoke without the namespace created by the verified installer.
set -euo pipefail
die() { echo "openExpress namespace: $*" >&2; exit 1; }
[[ $# == 6 && $(id -u) == 0 ]] || die 'Run only through the temporary trust installer.'
pkg=$1
trust=$2
user=$3
sha=${4,,}
fpr=${5^^}
parent_ns=$6
[[ "$sha" =~ ^[0-9a-f]{64}$ && "$fpr" =~ ^[0-9A-F]{40}$ ]] || die 'Invalid checksum or full fingerprint.'
[[ "$user" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]] || die 'Invalid target user.'
target_uid=$(id -u "$user") || die 'Unknown target user.'
[[ "$target_uid" =~ ^[0-9]+$ && "$target_uid" != 0 ]] || die 'Invalid target user.' 
current_ns=$(readlink /proc/self/ns/mnt) || die 'Cannot identify mount namespace.'
[[ "$current_ns" =~ ^mnt:\[[0-9]+\]$ && "$current_ns" != "$parent_ns" && "$parent_ns" =~ ^mnt:\[[0-9]+\]$ ]] || die 'A separate mount namespace is required.'
[[ "$(findmnt -rn -o PROPAGATION -T /)" == private ]] || die 'Mount propagation is not private.'
[[ -d /etc/debsig/policies && -d /usr/share/debsig/keyrings ]] || die 'Native trust directories are absent.'
for cmd in debsig-verify gpg click mount umount; do command -v "$cmd" >/dev/null || die "Missing native command: $cmd"; done
id=${fpr: -16}
base=$(basename "$pkg")
[[ "$base" =~ ^openexpress\.private_[0-9]+\.[0-9]+\.[0-9]+_all\.click$ ]] || die 'Unexpected Click filename.'
stage=$(mktemp -d /tmp/openexpress-trust.XXXXXX)
pol_mounted=0
key_mounted=0
cleanup() {
    local rc=$? failed=0
    trap - EXIT
    if (( key_mounted )); then umount /usr/share/debsig/keyrings || failed=1; fi
    if (( pol_mounted )); then umount /etc/debsig/policies || failed=1; fi
    if (( failed )); then
        echo "Temporary mount cleanup failed; namespace will exit. Root-owned staging: $stage" >&2
        exit 1
    fi
    rm -rf -- "$stage"
    exit "$rc"
}
trap cleanup EXIT
chmod 0755 "$stage"
mkdir -m 0755 "$stage/policies" "$stage/keyrings"
cp -a /etc/debsig/policies/. "$stage/policies/"
cp -a /usr/share/debsig/keyrings/. "$stage/keyrings/"
for d in "$stage/policies/$id" "$stage/keyrings/$id"; do
    [[ ! -e "$d" && ! -L "$d" ]] || die 'Existing trust directory for this key; use normal enrollment or inspect the existing policy.'
    install -d -m 0755 "$d"
done
ring="$stage/keyrings/$id/openexpress.gpg"
install -m 0644 "$trust/keyrings/$id/openexpress.gpg" "$ring"
# Pin the root-owned copy to the independently supplied primary fingerprint.
mkdir -m 0700 "$stage/gpg"
actual=$(gpg --no-options --homedir "$stage/gpg" --batch --no-autostart --with-colons --show-keys "$ring" |
    awk -F: '$1=="pub"{n++; need=1; next} $1=="fpr" && need{print toupper($10); need=0} END{if(n!=1)exit 1}')
[[ "$actual" == "$fpr" ]] || die 'Staged public key fingerprint mismatch.'
# Generate the required policy afresh in the root-owned directory, so no
# user-writable policy copy can relax the verification rule.
cat > "$stage/policies/$id/openexpress.pol" <<POLICY
<?xml version="1.0"?>
<!DOCTYPE Policy SYSTEM "https://www.debian.org/debsig/1.0/policy.dtd">
<Policy xmlns="https://www.debian.org/debsig/1.0/">
  <Origin Name="openExpress-UT" id="$id" Description="Owner-controlled release key"/>
  <Selection>
    <Required Type="origin" File="openexpress.gpg" id="$id"/>
  </Selection>
  <Verification MinOptional="0">
    <Required Type="origin" File="openexpress.gpg" id="$id"/>
  </Verification>
</Policy>
POLICY
chmod 0644 "$stage/policies/$id/openexpress.pol"
package="$stage/$base"
install -m 0644 "$pkg" "$package"
printf '%s  %s\n' "$sha" "$package" | sha256sum -c -
mount -o bind,ro "$stage/policies" /etc/debsig/policies
pol_mounted=1
mount -o bind,ro "$stage/keyrings" /usr/share/debsig/keyrings
key_mounted=1
for d in /etc/debsig/policies /usr/share/debsig/keyrings; do
    opts=$(findmnt -rn -o OPTIONS -M "$d")
    [[ ",$opts," == *,ro,* ]] || die "Temporary trust mount is not read-only: $d"
done
debsig-verify --verbose "$package"
echo 'Native Click signature verified using private temporary trust.'
# Mandatory signature verification by Click as well; no unauthenticated flag.
click install --user="$user" "$package"
