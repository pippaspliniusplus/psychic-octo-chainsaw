# openExpress Preview 0.1.0 • private Ubuntu Touch prototype

Independent adaptation of https://github.com/TomaszBojanowski/openExpress (0.19.0 metadata), Tomasz Bojanowski. Unofficial, unaffiliated with Garmin or upstream. GPL-3.0-or-later, see app/LICENSE. Adapted 2026-12-20. app/fit.py replaces openexpress.i18n with an English fallback. app/xmldevice.py and the renamed project icon come from upstream. New mobile frontend, scanner, packaging and tests. No account, telemetry or network access.

## Try it on Ubuntu Touch 24.04-1.x

Assumes Qt 5 qmlscene, PyOtherSide 1.5 and Python 3.10+ on the phone. Package assembled manually with ar and tar. Device installation, policy compatibility, UI and real hardware remain unverified. Keep your original files. Use trusted data only.

Extract the ZIP on your Ubuntu desktop. From the extracted port directory with one unlocked developer-mode phone connected, run:

    adb devices
    adb shell 'cat /etc/os-release; python3 -V; which qmlscene; click framework list'
    adb push openexpress.private_0.1.0_all.click /home/phablet/Downloads/
    adb shell 'pkcon install-local --allow-untrusted /home/phablet/Downloads/openexpress.private_0.1.0_all.click'
    adb shell 'mkdir -p /home/phablet/.local/share/openexpress.private/inbox'
    adb push sample.fit /home/phablet/.local/share/openexpress.private/inbox/

Launch openExpress Preview and tap Scan again. Expect 5.00 km, 0:30:00 and 83 m ascent. Copy your own exported FIT files the same way, using distinct filenames. The inbox accepts loose FIT files and GarminDevice.xml or a GARMIN/Activity tree. Limit 16 MiB per FIT. Start with a few files. Duplicate content appears once. Data remains in the inbox until removed. Delete sample.fit from the inbox after testing.

## Terminal fallback without installing the Click

    adb push app /home/phablet/openexpress-preview
    adb push sample.fit /home/phablet/openexpress-preview/
    adb shell 'python3 /home/phablet/openexpress-preview/mobile.py /home/phablet/openexpress-preview'

Pass a readable mounted Garmin volume or Activity directory instead of the last path to scan it. With no argument the CLI tries the inbox and existing mounts under /media and /run/media for the current user. The GUI only reads its inbox. No raw USB, MTP, Bluetooth, uploads, updates, maps, music or Connect IQ. On desktop run python3 app/mobile.py /path/to/activities.

## Development

Run bash build.sh from this directory on Linux with Python 3.10+, GNU tar, coreutils, binutils and dpkg. It regenerates the synthetic fixture, tests the backend and checks extracted package hashes. Qt syntax check with lupdate app/Main.qml -ts /tmp/preview.ts. For launch diagnostics use journalctl --user -n 100 on the phone and redact private identifiers before sharing.

Before publication use a permanent package namespace (update inbox and migration too), maintainer and distinct branding. Rebuild with Clickable and framework-generated policy, run click-review, verify PyOtherSide and confinement on physical devices, add Content Hub import and test real watch files. Confirm upstream notices, ship matching source and license, document data retention. Investigate USB host and MTP separately by device. Implement account authentication and safe credential storage before any optional cloud sync. No publication or upstream submission has been made.
