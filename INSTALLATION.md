# Installation and verification (0.52.8)

For the owner-signed complete release, first verify its detached ZIP signature
and enroll the independently confirmed public release key on Ubuntu Touch.
See [SIGNING.md](SIGNING.md). The default installer verifies a native Click
origin signature and does not use `--allow-unauthenticated`.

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

Expected: registration for version 0.52.8 and all three services active.
If user D-Bus is unavailable, the installer stops before making changes.
Open the Terminal from the logged-in Lomiri session and retry. Do not start a
second D-Bus session, install dbus-launch, or remount the root filesystem.
Native system-hook warnings remain visible; the installer never deletes
AppArmor caches or weakens AppArmor. If registration fails or the installer
exits nonzero, helpers are not upgraded.

[0.52.5 hardware test](HARDWARE-TEST-0.52.5.md): successful physical installation
and startup on 2027-01-01. The former D-Bus and stale AppArmor-cache warnings
were absent. The [0.52.7 device diagnostic](HARDWARE-TEST-0.52.7.md) passed both independent and native package verification using direct GnuPG signing. Full 0.52.8 signing, trust enrollment and native installation still require a device retest.
