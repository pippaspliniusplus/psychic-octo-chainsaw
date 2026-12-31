# Runtime dependency provisioning · openExpress-UT 0.4.3

The complete release contains a user-local dependency installer. It does not contain physical copies of distro library binaries. An internet connection is required the first time a missing package is retrieved; subsequent installations reuse the system or a previously validated app-local generation.

## Installer behavior

- Checks the OS ABI and native package architecture (ARM64 / armhf / amd64; direct libmtp USB remains 64-bit only).
- Checks libmtp's required entry points without opening any USB device. If missing, retrieves `libmtp9t64` and its data companion `libmtp-common`. Downloads `libusb-1.0-0`, `libgcrypt20`, or `libgpg-error0` only if a loader failure identifies that library.
- Tests `dbus`, its GLib main-loop bridge, and `gi.repository.GLib`. When necessary, retrieves the Noble Python 3.12 packages `python3-dbus`, `python3-gi` and associated GI typelibs. Applicable mapped native libraries are downloaded only when the loader reports them missing. Core system ABI, libc, GLib, Qt, BlueZ, and D-Bus daemons are never replaced.
- Uses official signed Ubuntu Noble, Noble updates and Noble security repositories, an isolated temporary APT index/cache, and the existing system Ubuntu archive keyring. Missing keyring, repository authentication error, unsupported OS/architecture, or unresolved native dependency fails safely rather than turning off signature checks.
- Verifies package name and architecture before extracting with `dpkg-deb -x`. No maintainer scripts are executed. Packages' copyright files remain in the user-local extraction.
- Validates loaded libraries before activation, stages in the app directory, and writes distinct MTP and BLE service environment files. A previously manually extracted library at `~/.local/lib/openexpress-mtp/deps/` is also reused if it passes the probe.
- App-local paths: `~/.local/lib/openexpress-mtp/deps-managed/`, `usb.env` and `ble.env`. No system package database, system sources, privileged udev rules, or read-only root filesystem are changed.

## Installation

```bash
bash install-phone.sh
```

For installation without new network downloads, use `bash install-phone.sh --offline`. Missing optional dependencies leave the corresponding backend unavailable; the viewer and other working backend still install. To retry provisioning after connecting to Wi-Fi, run `bash install-helper.sh` from the extracted full source ZIP.

## Diagnostics

```bash
python3 ~/.local/lib/openexpress-mtp/helper/dependencies.py --check
systemctl --user status openexpress-mtp.service openexpress-ble.service
journalctl --user -u openexpress-mtp.service -n 25 --no-pager
```

A successful dependency probe does not imply USB device permissions, host mode, Garmin MTP compatibility, Bluetooth pairing, or protocol support. In particular, libmtp package udev rules in the locally extracted data directory are not activated by the installer. No device permissions are broadened. No actual Ubuntu Touch hardware or live Noble ARM package download was available during development; the tests use simulated download stages and real package identity inspection.

## Package references

- <https://packages.ubuntu.com/noble/libmtp9t64>
- <https://packages.ubuntu.com/noble/python3-dbus>
- <https://packages.ubuntu.com/noble/python3-gi>

Packages are acquired from the configured signed Ubuntu repositories at installation time, not redistributed by this release.

## Optional Find My Phone audio (0.52.0)

The companion uses the Ubuntu Touch PulseAudio client `paplay` for the local
alert. Missing/unavailable audio rejects the request without blocking other
features. No new required package or privileged system changes.
