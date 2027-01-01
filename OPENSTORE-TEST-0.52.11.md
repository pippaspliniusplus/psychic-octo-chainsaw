# OpenStore candidate test report — 0.52.11

Date: 2027-01-01. Build-host validation and a subsequent owner-reported physical phone installation. The detailed owner report is [HARDWARE-TEST-0.52.11.md](HARDWARE-TEST-0.52.11.md).

| Test | Result |
|---|---|
| Complete `bash build.sh` | Pass |
| Python regression suite | 670 tests executed successfully; one GPG-agent integration class skipped (unavailable on host) |
| JavaScript calendar/insights/search/keyboard lifecycle | Pass (mocked UI) |
| Qt 5.15.15 syntax parser | Pass for all QML files; does not prove Lomiri runtime behavior |
| Click structure, version, relative paths, data checksums | Pass |
| Matching store helper preflight (including wrong version and modified source rejection) | Pass in tests |
| Private backup, source preserved, checksum verification, symlink rejection | Pass in tests |
| Synthetic demo | Pass, 6 activities, 4 snapshots, 12 calendar days; isolated home |
| Actual visual demo screenshot capture | Pending on Ubuntu Touch/Lomiri |
| `review-openstore.sh` | Structural check passed; official `click-review` unavailable (exit 2) |
| Owner signing and trusted installation | Pass — owner confirmed on physical Ubuntu Touch phone; individual startup outputs not supplied |
| OpenStore manual reviewer and upload | Pending |
| Clean store installation, optional helper setup on phone | Pending |

## Physical test checklist

- Back up existing data using MIGRATION.md. Verify the signed ZIP and full
  independently pinned public key, then install through the approved route.
- Confirm `click info openexpress.private` reports version 0.52.11; existing
  imported data/manual entries intact, calendar rollover and keyboard rotation
  still correct. Check Settings and Devices search.
- With optional helpers stopped, confirm the local viewer and manual entries
  still work; no unexpected installation activity. Check pending helper status.
- Use only the approved helper installation design. Verify that cancelling
  the explicit prompt changes nothing. After consent, run `startup-check.sh`
  and verify expected individual service states. Exercise USB, Bluetooth and
  offline PDF export with hardware if available. Do not infer success solely
  from service `active` state.
- Generate synthetic demo data and capture actual portrait screenshots; inspect
  for sensitive status/notification banners before publishing.
- Confirm the official `click-review` result and manual reviewer decision,
  package identity and accepted signing procedure before store publication.
