# openExpress UT 0.52.5 — installation hardware test

**Date:** 2027-01-01. **Status:** Passed on the user's Ubuntu Touch device (user-reported terminal output). This is an installation/startup test, not a new watch-sync or health-feature test.

## Procedure

From the complete 0.52.5 release ZIP, in the logged-in phone user's terminal, run:

```bash
bash install-phone.sh --offline
bash startup-check.sh
```

## Observed results

| Check | Result |
| --- | --- |
| SHA-256 integrity | 0.52.5 Click verified |
| User session bus | Reachable |
| Package registration | Registered and verified for the phone user |
| Previous D-Bus / dbus-launch warning | Not present in the new output |
| Previous stale AppArmor-cache removal warning | Not present in the new output |
| USB/MTP dependencies | OK (local) |
| Bluetooth dependencies | OK (system) |
| openexpress-mtp.service | active |
| openexpress-ble.service | active |
| openexpress-report.service | active |
| Registered Click | 0.52.5 |
| Python import | OK (0.17 s) |
| mobile.state() | OK (0.00 s) |

The single remaining warning was expected for this unsigned build: `Signature check failed, but installing anyway as requested`. SHA-256 integrity is not publisher authentication. No AppArmor or operating-system security bypass was introduced to resolve the earlier cleanup warning. A genuine trusted signing workflow is a separate follow-up.

This result confirms the installer/session registration and startup path on the tested device; it does not establish that all devices will exhibit identical behavior. No watch changes were needed for this installation test.

[Installation instructions](INSTALLATION.md) · [0.52.5 build](builds/0.52.5/) 
