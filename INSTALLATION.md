# Installation and verification (0.52.5)

Run from the complete version-specific ZIP on a logged-in Ubuntu Touch 24.04
phone, as the normal phone user:

```bash
bash install-phone.sh --offline
bash startup-check.sh
click list | grep -F openexpress.private
```

The offline option reuses existing local/system optional dependencies.
The installer validates the Click and included checksum, checks the existing
user session bus, installs for the logged-in user, and verifies `click info`
and `click pkgdir`. A package-specific registration retry is used if necessary.
Only then are helper services updated. Close the previous app before upgrading.
Keep the existing data and back up the private inbox/database before upgrades.

Expected: registration for version 0.52.5 and all three services active.
The signature warning remains normal because development packages are unsigned.
A SHA-256 checksum detects accidental changes but does not authenticate the
publisher; compare the ZIP and Click with the public release checksums and
install only a trusted release.

If user D-Bus is unavailable, the installer stops before making changes.
Open the Terminal from the logged-in Lomiri session and retry. Do not start a
second D-Bus session, install dbus-launch, or remount the root filesystem.
If a native system hook still reports a user-bus warning or AppArmor stale-cache
removal warning, the installer preserves that output and checks registration.
It never deletes AppArmor cache files or weakens AppArmor. If registration fails
or the installer exits nonzero, helpers are not upgraded. If registration is
verified but the launcher still shows an old version, close and reopen the app
or restart the phone once. Run startup-check.sh to distinguish installed files
from an actual user registration.

The previous 0.52.4 physical test launched correctly and passed Python startup
and service checks despite its installer warnings. On 2027-01-01, the 0.52.5
physical installation and startup retest passed. The former D-Bus and AppArmor
cleanup errors were absent; the unsigned signature warning remained as expected.
See [the installation hardware test](HARDWARE-TEST-0.52.5.md). See Ubuntu Noble's click(1) manual:
https://manpages.ubuntu.com/manpages/noble/man1/click.1.html
