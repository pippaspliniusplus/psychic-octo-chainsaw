# OpenStore submission — 0.52.11 review candidate

**Status: owner-signed and trusted installation confirmed on a physical phone; not OpenStore-approved.** The downloadable GitHub build remains unsigned and signing-ready. The owner confirmed successful on-device signing and trusted installation of 0.52.11 on 2027-01-01; see [hardware test](HARDWARE-TEST-0.52.11.md) and [candidate test report](OPENSTORE-TEST-0.52.11.md). Official review, actual screenshots and clean store installation remain pending.

## Developer listing

| Field | Value |
|---|---|
| Title | openExpress UT |
| Package name | `openexpress.private` (retain existing identity pending reviewer feedback) |
| Version / architecture | 0.52.11 / all |
| Framework | ubuntu-touch-24.04-1.x |
| Maintainer | openExpress UT (pippaspliniusplus) |
| Support | https://github.com/pippaspliniusplus/psychic-octo-chainsaw/issues |
| Licence | GPL-3.0-or-later |
| Category | Health & Fitness if available, otherwise suitable utility category |
| Website/source | https://github.com/pippaspliniusplus/psychic-octo-chainsaw |
| Privacy | [PRIVACY.md](PRIVACY.md) |
| Status | Experimental / Beta; not an official Garmin or upstream app |

**Short description:** Local Garmin activity and health viewer for Ubuntu Touch.

**Long description:** Explore supported Garmin FIT activities and health data,
calendar views, daily/weekly/monthly/yearly trends, and manual measurements.
Local data storage, no required Garmin account. Separately installed optional
user services provide experimental Bluetooth and USB/MTP synchronization, GPX
transfer, PDF export and opt-in companion features. A Click installed alone is
a viewer, not a complete sync solution. Device and feature compatibility varies.
Independent GPL-licensed adaptation of Tomasz Bojanowski's openExpress;
unaffiliated with Garmin or upstream. Not a medical device or emergency tool.

**Release notes:** Public maintainer/support metadata, explicit optional helper
setup with version/source matching, synthetic demo and private backup tools,
privacy and review documentation. The previously tested keyboard rotation fix
is retained. No new Garmin protocol feature is claimed.

## Review request (send before publication)

[OpenStore submission rules](https://open-store.io/submit/) describe automated
review and manual review through the [OpenStore group](https://open-store.io/telegram).
This project requests guidance/manual review for its external services; do not
use a store viewer listing to conceal or bypass review of the helpers.

> Hello OpenStore team, I would like to submit openExpress UT 0.52.11, an
> independent GPL-3.0-or-later local Garmin activity and health viewer for
> Ubuntu Touch 24.04. Source and build instructions:
> https://github.com/pippaspliniusplus/psychic-octo-chainsaw
> The owner has successfully signed and performed a trusted installation of this
> version on a physical Ubuntu Touch device. See HARDWARE-TEST-0.52.11.md.
> The Click has an ordinary confined AppArmor policy with no additional policy
> groups. Optional systemd user services installed separately by the user
> provide USB/MTP, experimental BLE, GPX, PDF export and opt-in companion
> notifications/calls/media/phone-weather forwarding. They are outside Click
> confinement. No root privileges are needed for helper setup, no system
> rootfs remount, and no policy changes. The matching complete bundle is
> independently verified and installation requires interactive consent. Can
> this design and its current package ID be approved, or should we restructure
> or remove the helper integration for the store variant? Does the store accept
> owner-signed Clicks, or require its own signing/packaging flow?

## Build and review

From the complete source: `bash build.sh` runs the Python/Node/Qt syntax and
Click structure checks and produces `openexpress.private_0.52.11_all.click`.
Install the official `click-review` tool on a supported developer/reviewer
system, then run:

```bash
bash review-openstore.sh ./openexpress.private_0.52.11_all.click
```

This runs our structural check then the official reviewer. Exit 2 if the
reviewer is absent. Any review failure must be investigated, not suppressed.
The store's own review remains authoritative. See [Clickable review docs](https://clickable-ut.dev/en/latest/getting-started.html#run-automatic-review).

## On-device submission after reviewer guidance

1. The owner has signed the 0.52.11 release; for subsequent signing follow [SIGNING.md](SIGNING.md) to sign the ZIP in the existing
   `noble-2` Libertine container. Keep the private key on the phone.
2. Verify the signed ZIP and package hashes against the independently recorded
   full key fingerprint. If OpenStore requests a different signing flow, use
   only their approved process. Never upload the private key.
3. Capture fresh synthetic screenshots using [SCREENSHOTS.md](SCREENSHOTS.md).
4. Log in at https://open-store.io/submit/ using the maintainership account;
   follow admin instructions, create the listing and add a new revision with
   the approved `.click`. Do not upload the full ZIP as the Click.
5. Test a clean OpenStore installation, including viewer/manual entries,
   calendar rollover, orientation keyboard and status search. A store update
   replaces only the Click; report and sync services need their matching
   separately verified version. Follow [MIGRATION.md](MIGRATION.md) first.

## Optional helpers after approved store installation

Only if OpenStore approves the model: install the Click from the store. On the
phone verify the complete owner-signed release ZIP with your independently
pinned release public key (see SIGNING.md step 3); extract it into a fresh
folder. In the native terminal, not Libertine, from that verified folder:

```bash
bash install-store-helpers.sh --offline
bash startup-check.sh
```

Review and type `INSTALL` when prompted. This refuses wrong package identity,
version, architecture, framework or altered installed app files. It does not
verify the external ZIP itself; verification before extraction is mandatory.
No `sudo`, installation of another Click, AppArmor or permanent trust changes.
The existing installer updates three services under `~/.config/systemd/user`
and helper files under `~/.local/lib/openexpress-mtp/`. Reuses existing system
or local libraries with `--offline`; without it, missing libraries may be
retrieved from authenticated Ubuntu repositories. See DEPENDENCIES.md.

Services stop separately (local viewer data is not deleted):

```bash
systemctl --user disable --now openexpress-mtp.service openexpress-ble.service openexpress-report.service
```

Test the viewer with all three stopped, then test each helper after consent.
If the review requires a bundled/service-managed implementation, stop and
redesign with the admins; do not ship unauthorized background functionality.
