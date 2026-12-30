# Automatic MTP • Ubuntu Touch 24.04-1.x • private test

Extract the ZIP on your Ubuntu desktop. With one developer-mode phone connected, run from the extracted port directory:

    bash install-adb.sh

This installs the unsigned Click and enables a persistent user service outside the Click sandbox. No root or system image changes. If you only want the viewer, follow the manual Click instructions below. If the Click is already installed, you can instead copy this extracted port directory to the phone and run sh install-helper.sh there.

Disconnect ADB, connect the watch using a USB host/OTG adapter and data cable, choose MTP if prompted, unlock the phone and open the preview. Keep the phone awake. The helper polls for USB vendor 091e every four seconds while running. Any connected Garmin of this vendor can trigger import. It looks for an existing GVfs MTP mount first, then tries libmtp.so.9 directly on 64-bit Linux. Requires a USB host-capable phone, user USB access, Python 3.10+, user systemd and either the library or an accessible GVfs mount. Neither backend is bundled. No automatic permission changes. The UI polls status while active. Device suspend may pause the helper.

On each attachment the helper reads GARMIN/Activity FIT files (up to 16 MiB each) into the app inbox. It reads all matching files again on reconnect, so large histories may take time. Incomplete files and damaged checksums are skipped. Imports are atomic and content-addressed. No watch writes or cloud transfers. Copies can contain GPS and health data and stay on the phone. Removing local files allows reimport. Retry skipped files by reconnecting. A transfer session times out after 15 minutes. Keep at least 80 MiB free. Only attach trusted devices.

Phone terminal diagnostics:

    systemctl --user status openexpress-mtp.service
    journalctl --user -u openexpress-mtp.service -n 25
    python3 -c 'import ctypes; ctypes.CDLL("libmtp.so.9")'
    grep -il '^091e' /sys/bus/usb/devices/*/idVendor

If USB is not visible, check OTG, cable and power. If busy, close other MTP clients. Missing libraries or denied USB access may require device-specific integration. Do not run as root. The helper runs independently of the app and must be stopped separately, including before uninstalling the app:

    systemctl --user disable --now openexpress-mtp.service
    rm -f ~/.config/systemd/user/openexpress-mtp.service
    systemctl --user daemon-reload

Helper code remains in ~/.local/lib/openexpress-mtp. Status file is ~/.local/share/openexpress.private/mtp.json. Private testing only. An OpenStore installation cannot be assumed to provide this service.

Mock direct transport test on 64-bit Linux with libmtp development headers:

    d=$(mktemp -d)
    gcc -shared -fPIC mock.c -o "$d/libmtp.so.9"
    LD_LIBRARY_PATH="$d" MOCK_MTP=1 python3 -B test_mtp.py

The simulated device returns the same fixture as the mounted test, so expect zero additional activities. Never install the mock library. Hardware still needs validation.

# openExpress Preview 0.2.0 • private Ubuntu Touch prototype

Independent adaptation of https://github.com/TomaszBojanowski/openExpress (0.19.0 metadata), Tomasz Bojanowski. Unofficial, unaffiliated with Garmin or upstream. GPL-3.0-or-later, see app/LICENSE. Adapted 2026-12-20. app/fit.py replaces openexpress.i18n with an English fallback. app/xmldevice.py and the renamed project icon come from upstream. New mobile frontend, scanner, packaging and tests. No account, telemetry or network access.

## Try it on Ubuntu Touch 24.04-1.x

Assumes Qt 5 qmlscene, PyOtherSide 1.5 and Python 3.10+ on the phone. Package assembled manually with ar and tar. Device installation, policy compatibility, UI and real hardware remain unverified. Keep your original files. Use trusted data only.

Extract the ZIP on your Ubuntu desktop. From the extracted port directory with one unlocked developer-mode phone connected, run:

    adb devices
    adb shell 'cat /etc/os-release; python3 -V; which qmlscene; click framework list'
    adb push openexpress.private_0.2.0_all.click /home/phablet/Downloads/
    adb shell 'pkcon install-local --allow-untrusted /home/phablet/Downloads/openexpress.private_0.2.0_all.click'
    adb shell 'mkdir -p /home/phablet/.local/share/openexpress.private/inbox'
    adb push sample.fit /home/phablet/.local/share/openexpress.private/inbox/

Launch openExpress Preview and tap Scan again. Expect 5.00 km, 0:30:00 and 83 m ascent. Copy your own exported FIT files the same way, using distinct filenames. The inbox accepts loose FIT files and GarminDevice.xml or a GARMIN/Activity tree. Limit 16 MiB per FIT. Start with a few files. Duplicate content appears once. Data remains in the inbox until removed. Delete sample.fit from the inbox after testing.

## Terminal fallback without installing the Click

    adb push app /home/phablet/openexpress-preview
    adb push sample.fit /home/phablet/openexpress-preview/
    adb shell 'python3 /home/phablet/openexpress-preview/mobile.py /home/phablet/openexpress-preview'

Pass a readable mounted Garmin volume or Activity directory instead of the last path to scan it. With no argument the CLI tries the inbox and existing mounts under /media and /run/media for the current user. The GUI only reads its inbox. This standalone CLI has no MTP support. No Bluetooth, uploads, updates, maps, music or Connect IQ. On desktop run python3 app/mobile.py /path/to/activities.

## Development

Run bash build.sh from this directory on Linux with Python 3.10+, GNU tar, coreutils, binutils and dpkg. It regenerates the synthetic fixture, tests the backend and checks extracted package hashes. Qt syntax check with lupdate app/Main.qml -ts /tmp/preview.ts. For launch diagnostics use journalctl --user -n 100 on the phone and redact private identifiers before sharing.

Before publication use a permanent package namespace (update inbox and migration too), maintainer and distinct branding. Rebuild with Clickable and framework-generated policy, run click-review, verify PyOtherSide and confinement on physical devices, add Content Hub import and test real watch files. Confirm upstream notices, ship matching source and license, document data retention. Validate the separate helper on each USB host and plan a store-compatible transport. Implement account authentication and safe credential storage before any optional cloud sync. No publication or upstream submission has been made.
