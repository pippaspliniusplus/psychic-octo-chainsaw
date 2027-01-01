# Trusted package signing — 0.52.11

This version **introduces a signing workflow**, not a pre-trusted release
certificate. The GitHub development ZIP is unsigned until the maintainer signs
it with a key under their control. A checksum alone is not publisher
authentication. The signing key is never generated, uploaded, embedded or
stored by the release build scripts. Keep the private key and its backup on
your own secure signing computer; publish only the public key and signatures.

## 1. Create a dedicated key on the signing computer (one time)

Use a trusted Debian-family workstation or an existing Ubuntu Touch Libertine
container. The phone workflow is described below. Install the native tools on
a desktop if missing:

```bash
sudo apt install gnupg gpgv binutils debsig-verify
gpg --quick-generate-key "openExpress UT Release Signing" rsa3072 sign 2y
gpg --list-secret-keys --with-subkey-fingerprint
```

Choose a strong passphrase at the GnuPG prompt and securely back up the key and
revocation certificate. Record the **full 40-character primary fingerprint**
from your own computer, independent of the downloaded archive. A dedicated
signing-only primary key is required; do not reuse your personal/general
package signing key. Do not send the secret key or its passphrase to ChatGPT,
GitHub, or anyone else.

## 2. Sign the release on that computer

Download the unsigned complete release ZIP, review its source and installer,
extract it and run this from its extracted folder (substitute your actual
fingerprint). The destination must be a new directory, separate from the
unsigned bundle.

```bash
python3 package-signing.py sign-release \
  ../openExpress-UT-0.52.11.zip YOUR_FULL_FINGERPRINT ../signed-0.52.11
```

The signing tool creates a binary detached GnuPG signature over
`debian-binary`, `control.tar.gz`, and `data.tar.gz` in that order, then
appends it as `_gpgorigin` using ar. All original Click members must remain
unchanged. It extracts the actual embedded signature and signed bytes and
verifies them with gpgv against the pinned full fingerprint. Native
**debsig-verify** must also succeed using a temporary HTTPS policy and
single-key keyring. Long issuer IDs select the policy, not replace the full
fingerprint pin. Failure emits no signed output; debug verbosity is retained.
The Click marker is checked explicitly and is also covered by the complete ZIP
signature. Direct GnuPG signing passed both verification checks on the phone
([0.52.7 diagnostic](HARDWARE-TEST-0.52.7.md)); debsigs is no longer required.
Both private-key operations use loopback pinentry to request the passphrase
through GnuPG in the foreground terminal. Never enter a passphrase in a command
or environment variable.
The signed Click replaces the original within the output ZIP and the internal
checksum is refreshed. GPG then creates a detached signature for the whole ZIP; gpgv verifies it
against the same pinned public keyring without importing into a new key agent.
The detached signature covers the entire ZIP, authenticating the installer and helper code as well as the
Click. The output folder is created only after verification succeeds.

The folder contains the signed ZIP, Click, ZIP signature (`.zip.asc`),
`openexpress-release-key.gpg`, `SIGNING-FINGERPRINT.txt` and `SHA256SUMS`.
The original development archive remains unchanged. Do not upload the
maintainer's private key or overwrite an immutable published unsigned build.

## Optional: sign on Ubuntu Touch using an existing Libertine key

Keep the original ZIP in `~/Downloads` and extract it under Downloads.
In Libertine, install `gnupg`, `gpgv`, `binutils`, `debsig-verify` and `python3`
using the supported Libertine package manager. Generate and retain a dedicated
passphrase-protected signing key there (do not create a replacement if one
already exists). Check it from the native phone Terminal:

```bash
DISPLAY= libertine-launch -i noble-2 gpg --list-secret-keys --with-subkey-fingerprint
```

From the **native phone Terminal**, in the extracted version folder:

```bash
bash sign-phone.sh noble-2 YOUR_FULL_FINGERPRINT
```

Replace the example container ID with the actual container. The wrapper enters
it for signing, reuses the selected full fingerprint, and creates the signed
output in `~/Downloads/signed-0.52.11` only after embedded, native and ZIP verification.
It does not export the private key, modify the system trust store or bypass
verification. A missing host TLS preload library in the container is already
ignored by the dynamic loader; the wrapper removes only that absent entry
inside the child signing shell, if it is the sole preload.

If the launcher is stopped by shell job control, use an interactive container
shell instead (the phone diagnostic succeeded with this method):

```bash
DISPLAY= libertine-launch -i noble-2 /bin/bash
```

Inside the container, with the original ZIP and extracted source in Downloads:

```bash
export GPG_TTY=$(tty)
cd ~/Downloads
python3 oe-signing-work/openExpress-UT-0.52.11/package-signing.py \
  sign-release openExpress-UT-0.52.11.zip YOUR_FULL_FINGERPRINT signed-0.52.11
```

Only unset LD_PRELOAD if it is exactly the missing host TLS padding library;
do not change the phone OS. No new key is required. The 0.52.7 diagnostic
proved the signing format and policy on the phone, not yet full release
signing or system trust enrollment.

## 3. Verify the complete ZIP before extracting or running any installer

For each received release, confirm the public key fingerprint against the
one you recorded independently, then verify the entire ZIP on your trusted PC:

```bash
gpg --show-keys --with-fingerprint openexpress-release-key.gpg
gpgv --keyring "$PWD/openexpress-release-key.gpg" \
  openExpress-UT-0.52.11.zip.asc openExpress-UT-0.52.11.zip
```

If the fingerprint is different, the key is expired/revoked, or signature
verification fails, **stop**. A key distributed beside a ZIP is not inherently
trusted. A valid Click signature alone does not authenticate separate helper
scripts, which is why the full ZIP signature matters. Never run installer or
trust-enrollment scripts from an unverified signed release. Copy the verified
ZIP and public key to the phone and extract into a fresh directory.

## 4. Install with temporary trust on a read-only Ubuntu Touch phone

The manual private-namespace method was tested successfully on the phone with
0.52.8. See [the hardware test](HARDWARE-TEST-0.52.8.md). The integrated
temporary-trust workflow was then reported successful with 0.52.10 on
2027-01-01: [hardware test](HARDWARE-TEST-0.52.10.md), and the owner subsequently confirmed on-phone signing and trusted installation with [0.52.11](HARDWARE-TEST-0.52.11.md) the same day. First independently pin the public key
and verify the complete signed ZIP as in step 3. Extract the verified ZIP in
a fresh directory; use the **native** phone Terminal, not Libertine.

From the extracted verified release folder:

```bash
bash install-phone.sh --offline --temporary-trust \
  /path/to/openexpress-release-key.gpg YOUR_FULL_FINGERPRINT
bash startup-check.sh
```

This mode requires native debsig-verify, GnuPG, unshare and working private
mount namespace support, and the existing debsig trust directories. The
installer probes the existing user D-Bus session and validates the package
layout, checksum and manifest. It generates an isolated public-only policy,
stages a root-owned Click copy and keyring, checks the full fingerprint again,
generates the strict native policy and preserves existing trust files.
It confirms a different private mount namespace, uses read-only bind mounts
of the staging trees, requires debsig-verify to succeed, and invokes native
Click without the unauthenticated flag. Cleanup removes only its own
temporary mounts and files; no permanent trust is installed. Each signed
upgrade needs this explicit trust option again. Unsigned releases and
conflicting trust options are rejected. No AppArmor changes or root remount.

Do not run this from an unverified ZIP. If the image lacks a verifier, namespace
support or writable staging area, or verification fails, the installer stops.
The 0.52.8 device test reported D-Bus and stale AppArmor cleanup warnings even
though the app registered and startup succeeded. 0.52.9 keeps the bus probe
and warning diagnostics; the causes of the hook warnings are not resolved.

## Alternative: permanent native trust on an intentionally writable system

On the phone, use the normal logged-in user. From the verified extracted
folder (adjust the public-key path), enroll the independently recorded
fingerprint:

```bash
bash trust-click-key.sh ../openexpress-release-key.gpg YOUR_FULL_FINGERPRINT
```

The script verifies the fingerprint, generates an OpenPGP public keyring and
an origin-signature debsig policy, explains the scope, asks for explicit YES,
and uses sudo to install only the new key and policy. It does not overwrite
conflicting files, disable AppArmor or change the system mount state.
**This is system-level trust for packages signed by that key, not an
app-name restriction.** Use a dedicated key. If the Ubuntu Touch image's
trust directories are read-only or required utilities are unavailable, it
stops; do not remount the system automatically or weaken security. Use the
device's supported trust provisioning or an official store distribution.
This enrollment is not equivalent to OpenStore endorsement.

To verify native trust and then install:

```bash
debsig-verify ./openexpress.private_0.52.11_all.click
bash install-phone.sh --offline
bash startup-check.sh
```

A signed Click is verified by `debsig-verify` and passed to native Click
installation **without** `--allow-unauthenticated`. An unknown key, invalid
signature, malformed signature layout or native verification failure stops
installation. Even `--allow-unsigned` cannot downgrade a signed package that
fails verification. Permanent trust enrollment has not been device-tested. Temporary native verification and installation passed manually on 0.52.8.

### Development builds only

If you intentionally choose to install the unsigned 0.52.11 development
bundle, compare its public checksums and review the source first:

```bash
bash install-phone.sh --offline --allow-unsigned
```

The signature warning remains visible. This explicit opt-in is not trusted
signing. The default installation path refuses unsigned packages. The ADB
installer supports the same flag, but requires that the phone already has
the trusted key for signed builds.

### Trust removal and rotation

If you stop trusting the key, remove only the two installed
`openexpress.pol` and `openexpress.gpg` files from their fingerprint-specific
paths in `/etc/debsig/policies/` and `/usr/share/debsig/keyrings/`, after
verifying they belong to the key in question. Never delete unrelated trust
files. For a replacement key, independently confirm its fingerprint and
repeat enrollment; do not accept a replacement key solely from an untrusted
release archive.

References:
- Ubuntu Noble debsig-verify manual: https://manpages.ubuntu.com/manpages/noble/man1/debsig-verify.1.html
- Debian policy syntax: https://sources.debian.org/src/debsig-verify/0.28/doc/policy-syntax.txt
- Ubuntu Touch Click commands: https://manpages.ubuntu.com/manpages/noble/man1/click.1.html

- Debian origin signing implementation: https://sources.debian.org/src/debsigs/0.1.26/debsigs
