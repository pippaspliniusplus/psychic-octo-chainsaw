# openExpress UT 0.52.11 — OpenStore review candidate

**Unsigned, signing-ready candidate. Not yet signed by the owner or approved
by OpenStore.** Retains `openexpress.private` and all existing app data paths.
The confined viewer and optional separate USB/MTP, Bluetooth and PDF services
are distinguished in the listing and the app. The helper installer checks the
matching registered Click and source bytes, then requires explicit consent.
The public maintainer is the GitHub project account (noreply address); support
uses GitHub Issues. No private contact details or signing key are included.

Includes privacy notice, private backup/migration tooling, synthetic demo-data
launcher and official review runner. Actual on-device screenshots and the
administrator's decision on the external service design are pending. The
package identity is unchanged until the reviewer confirms it. Previous trusted
signing/installation and the keyboard fix were confirmed in 0.52.10, not this
candidate. No new Garmin protocol changes.

**Validation:** 670 Python tests executed successfully, with one GPG-agent
integration class skipped; JavaScript regression tests and Qt 5 syntax parser
passed. Click structure and checksums passed. Official automated review tool
was unavailable, so its status is pending (exit 2). The synthetic fixture
was checked; no real screenshots or phone test are claimed.

- [Submission guide](../../OPENSTORE.md)
- [Privacy](../../PRIVACY.md)
- [Backup and migration](../../MIGRATION.md)
- [Screenshot capture](../../SCREENSHOTS.md)
- [Candidate test report](../../OPENSTORE-TEST-0.52.11.md)
- [Signing](../../SIGNING.md) and [Installation](../../INSTALLATION.md)
