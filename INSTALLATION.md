# Installation and verification (0.52.11)

For the owner-signed complete release, first verify its detached ZIP signature
and enroll the independently confirmed public release key on Ubuntu Touch.
See [SIGNING.md](SIGNING.md). The default installer verifies a native Click
origin signature and does not use `--allow-unauthenticated`.

For the standard read-only Ubuntu Touch system, the recommended method is
explicit temporary trust. Verify the complete signed ZIP and pin the public
fingerprint independently before extracting. In the verified extracted
folder, from the normal native phone user:

```bash
bash install-phone.sh --offline --temporary-trust \
  /path/to/openexpress-release-key.gpg YOUR_FULL_FINGERPRINT
bash startup-check.sh
```

The root filesystem is not remounted. Native verification and Click
installation occur inside a private mount namespace with read-only temporary
trust mounts; existing policy files are preserved. No permanent key is
enrolled and no unauthenticated flag is used. See [SIGNING.md](SIGNING.md).

For a previously enrolled key on a deliberately writable system:
Run from the verified, complete version-specific ZIP on a logged-in Ubuntu
Touch 24.04 phone, as the normal phone user:

```bash
bash install-phone.sh --offline
bash startup-check.sh
click list | grep -F openexpress.private
```

For the explicitly **unsigned development** ZIP only:
```bash
bash install-phone.sh --offline --allow-unsigned
bash startup-check.sh
```
The unsigned warning remains expected. A checksum is not a trusted signature.
A signed package that fails native verification is rejected, even if the
unsigned development option was given.

The offline option reuses existing local/system optional dependencies.
The installer validates the Click and included checksum, checks the existing
user session bus, installs for the logged-in user, and verifies `click info`
and `click pkgdir`. A package-specific registration retry is used if necessary.
Only then are helper services updated. Close the previous app before upgrading.
Keep the existing data and back up the private inbox/database before upgrades.

Expected: registration for version 0.52.11 and all three services active.
If user D-Bus is unavailable, the installer stops before making changes.
Open the Terminal from the logged-in Lomiri session and retry. Do not start a
second D-Bus session, install dbus-launch, or remount the root filesystem.
Native system-hook warnings remain visible; the installer never deletes
AppArmor caches or weakens AppArmor. If registration fails or the installer
exits nonzero, helpers are not upgraded.

[0.52.5 hardware test](HARDWARE-TEST-0.52.5.md): successful physical installation
and startup on 2027-01-01. The former D-Bus and stale AppArmor-cache warnings
were absent. The [0.52.7 device diagnostic](HARDWARE-TEST-0.52.7.md) passed both independent and native package verification using direct GnuPG signing. The [0.52.8 physical installation](HARDWARE-TEST-0.52.8.md) passed native temporary trust, package registration and startup, with user-bus and stale AppArmor cache cleanup warnings. The integrated temporary-trust workflow was reported successful with [0.52.10](HARDWARE-TEST-0.52.10.md) on 2027-01-01; no separate system-hook diagnostic log was provided for that follow-up.

0.52.10 retains the same temporary-trust installation procedure; this release fixes search keyboard lifecycle on rotation. See [SEARCH-KEYBOARD.md](SEARCH-KEYBOARD.md).

## OpenStore-installed Click (candidate)

See [OPENSTORE.md](OPENSTORE.md). If the store approves this distribution design, install the Click through OpenStore, verify the independently signed complete release ZIP, extract it, then run `bash install-store-helpers.sh --offline` as the normal user. The matching installed Click is checked before any services change; no Click reinstall or trust enrollment occurs. Use `bash startup-check.sh` afterward. The separate helper design is not yet approved or tested on a store-installed phone.

**0.52.11 hardware follow-up:** the owner confirmed successful on-device signing and trusted installation on 2027-01-01; [hardware test](HARDWARE-TEST-0.52.11.md). Individual startup outputs, earlier system-hook warnings, clean store installation and the separate store-helper installation remain unverified.
