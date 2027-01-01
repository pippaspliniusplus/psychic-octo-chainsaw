# Trusted package signing — 0.52.7

This version **introduces a signing workflow**, not a pre-trusted release
certificate. The GitHub development ZIP is unsigned until the maintainer signs
it with a key under their control. A checksum alone is not publisher
authentication. The signing key is never generated, uploaded, embedded or
stored by the release build scripts. Keep the private key and its backup on
your own secure signing computer; publish only the public key and signatures.

## 1. Create a dedicated key on the signing computer (one time)

Use your Ubuntu desktop or another trusted Debian-family workstation, not the
phone. Install the native tools there if missing:

```bash
sudo apt install gnupg gpgv debsigs debsig-verify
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
  ../openExpress-UT-0.52.7.zip YOUR_FULL_FINGERPRINT ../signed-0.52.7
```

The signing tool calls **debsigs** to add the native origin signature, validates
that original Click members are unchanged, and requires **debsig-verify** to
succeed using a temporary policy and a single-key keyring pinned to the full fingerprint.
The policy uses the HTTPS namespace required by debsig-verify 0.18 and later
(including Ubuntu Noble 0.29), and the long issuer key ID in Origin, Selection
and Verification. The ID is a policy selector, not a substitute for checking
the complete fingerprint. On failure a verbose debug trace is printed; the
release is not emitted.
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
In Libertine, install `gnupg`, `gpgv`, `debsigs`, `debsig-verify` and `python3`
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
output in `~/Downloads/signed-0.52.7` only after both native and ZIP verification.
It does not export the private key, modify the system trust store or bypass
verification. A missing host TLS preload library in the container is already
ignored by the dynamic loader; the wrapper removes only that absent entry
inside the child signing shell, if it is the sole preload.

**0.52.6 device feedback:** signing succeeded but debsig-verify 0.29 returned
exit 12 (no applicable policy). The new policy fixes the obsolete HTTP
namespace and uses the long issuer ID for policy matching. The full
fingerprint remains pinned in the public-only keyring. Actual device signing
and native trust enrollment need to be retested; no new key is required.

## 3. Verify the complete ZIP before extracting or running any installer

For each received release, confirm the public key fingerprint against the
one you recorded independently, then verify the entire ZIP on your trusted PC:

```bash
gpg --show-keys --with-fingerprint openexpress-release-key.gpg
gpgv --keyring "$PWD/openexpress-release-key.gpg" \
  openExpress-UT-0.52.7.zip.asc openExpress-UT-0.52.7.zip
```

If the fingerprint is different, the key is expired/revoked, or signature
verification fails, **stop**. A key distributed beside a ZIP is not inherently
trusted. A valid Click signature alone does not authenticate separate helper
scripts, which is why the full ZIP signature matters. Never run installer or
trust-enrollment scripts from an unverified signed release. Copy the verified
ZIP and public key to the phone and extract into a fresh directory.

## 4. Enroll the public key for native Click verification (once per phone)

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
debsig-verify ./openexpress.private_0.52.7_all.click
bash install-phone.sh --offline
bash startup-check.sh
```

A signed Click is verified by `debsig-verify` and passed to native Click
installation **without** `--allow-unauthenticated`. An unknown key, invalid
signature, malformed signature layout or native verification failure stops
installation. Even `--allow-unsigned` cannot downgrade a signed package that
fails verification. Trust enrollment and native verification on Ubuntu Touch
still require a real-device test.

### Development builds only

If you intentionally choose to install the unsigned 0.52.7 development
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
