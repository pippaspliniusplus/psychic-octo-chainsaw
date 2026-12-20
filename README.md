# openExpress for Ubuntu Touch · 0.3.0

Offline Garmin activity viewer and optional read-only USB importer. Unofficial preview targeting Ubuntu Touch 24.04-1.x. Independent adaptation of [openExpress](https://github.com/TomaszBojanowski/openExpress) by Tomasz Bojanowski (0.19.0 metadata). Unaffiliated with Garmin and upstream. See [changes](CHANGELOG.md).

## Install or upgrade from 0.2.0

Back up the inbox, disconnect the watch and close the old app. Use an Ubuntu PC with Android platform tools and one unlocked Ubuntu Touch phone in developer mode. In the extracted directory run

```bash
adb devices
bash install-adb.sh
```

This installs an unsigned Click with pkcon, copies the Python USB helper and enables a persistent user systemd service outside Click confinement. It replaces the existing helper and service with the same name. The package ID remains openexpress.private. The installer does not erase the inbox. A source-only checkout builds the package first if missing. No root or system image modification required.

**Viewer only** – if an old helper is installed, disable it first using the removal commands below. Installing the Click alone does not upgrade or stop the old helper. To install just the app, run

```bash
adb push openexpress.private_0.3.0_all.click /home/phablet/Downloads/
adb shell 'pkcon install-local --allow-untrusted /home/phablet/Downloads/openexpress.private_0.3.0_all.click'
adb shell 'mkdir -p /home/phablet/.local/share/openexpress.private/inbox'
adb push sample.fit /home/phablet/.local/share/openexpress.private/inbox/
```

Open Activities and tap Scan inbox. The synthetic example shows 5.00 km, 0:30:00 and 83 m of ascent. Remove sample.fit after testing. Copy personal FIT files with distinct names into the same inbox. The viewer accepts loose FIT files, Activity and GARMIN/Activity trees, with a 16 MiB per-file limit. Tap a row for details. Only recorded fields are shown. Weekly totals use the phone's local Monday and activity start time. Tap Filter to cycle sports. Settings persist automatically.

## USB import

Disconnect the PC, attach one watch via an OTG adapter and data cable, choose MTP and keep the phone awake. Open Devices and use Sync now. Trust this watch enables automatic imports when it reconnects. Remove trust under Trusted devices. Changes are checked about every four seconds. A device without a stable serial requires manual sync. A USB serial identifies a device but cannot prove ownership. Use trusted accessories only.

The helper needs Python 3.10+ with SQLite, a user systemd session, USB host mode and an accessible GVfs MTP mount or 64-bit libmtp.so.9 with user access. These dependencies are not bundled. The app expects Qt 5 qmlscene, Lomiri.Components 1.3 and PyOtherSide 1.5 with Python 3.10+. Access depends on phone and OS build. Test before relying on the importer. Direct USB, confinement and installation still require testing on the target device.

The importer checks bus and address or an unambiguous Garmin mount with matching serial. Multiple connected Garmin devices block import. A three-minute inactivity watchdog restarts stalled trusted imports after a delay. A completed file is the smallest checkpoint. Resume by reconnecting or choosing Sync now. Unchanged files with stable device and timestamp metadata can be skipped. Verify all files forces re-reading if a file changed without a size or timestamp change. Devices missing timestamps may require a full read. Rejected files are counted, with names for the first 100 in the last import. Keep 80 MiB plus space for the activities available.

All data stays local. FIT files may contain GPS and health data. Copies, summary cache, device identifiers, preferences and recent import history live in ~/.local/share/openexpress.private/. Files are not encrypted by the app. Removing the helper does not remove this data. Removing an imported file lets a subsequent sync import it again. The helper does not modify the watch.

## Diagnostics and removal

Run on the phone as the normal user. Redact personal information before sharing logs.

```bash
systemctl --user status openexpress-mtp.service
journalctl --user -u openexpress-mtp.service -n 25
python3 -c 'import sqlite3, ctypes; ctypes.CDLL("libmtp.so.9")'
grep -il '^091e' /sys/bus/usb/devices/*/idVendor
```

For USB errors, check the cable, power, MTP mode and other running MTP clients. Phone suspend can pause the service. To upgrade the helper separately after installing the Click, copy the extracted directory to the phone and run `sh install-helper.sh` there.

Before removing the app, disable the separate helper on the phone

```bash
systemctl --user disable --now openexpress-mtp.service
rm -f ~/.config/systemd/user/openexpress-mtp.service
systemctl --user daemon-reload
```

The inactive helper files remain under ~/.local/lib/openexpress-mtp/.

## Build and test

On Linux with Python 3.10+, GNU tar, coreutils, binutils and dpkg, run `bash build.sh`. This creates sample.fit, runs scanner, mounted MTP and regression tests, then assembles the Click and checks its extracted files. No third-party Python packages are needed for desktop tests. Use `python3 -B app/mobile.py /path/to/activities` for a desktop scan. The CLI writes a local summary cache. Run the optional direct USB mock on 64-bit Linux with libmtp development headers after building

```bash
d=$(mktemp -d)
gcc -shared -fPIC mock.c -o "$d/libmtp.so.9"
LD_LIBRARY_PATH="$d" MOCK_MTP=1 python3 -B test_mtp.py
```

Never install the mock library. Before a stable release, validate Click policies and test installation, GPS, sync, unplug, reconnect, low storage, repeated sync and large histories on real hardware. This build is unsigned and has not been submitted to OpenStore.

## Publish just the source

On a PC with Git and GitHub CLI configured for your account, run `gh auth login`, check `gh auth status`, then run `bash publish-source.sh openExpress-UT`. The script stages an explicit list of source files, commits them, tests the build and pushes to an empty repository or creates a private repository if absent. For a new public repository explicitly use `bash publish-source.sh openExpress-UT --public`. Existing repository visibility is unchanged. Existing repositories containing just a LICENSE file are supported and retain their license. Other existing content stops publication. No Click binaries, archives, user activities, credentials or databases are included in the commit. The tests generate the synthetic FIT fixture locally.

## License

GPL-3.0-or-later. See LICENSE. The FIT parser (with English translation fallback and stricter message bounds), device XML parser and renamed icon originate from upstream. Ubuntu Touch adaptation, user interface, helper, tests and packaging modified 2026-12-20. Keep the license and attribution with redistributions and provide matching source with binaries.
