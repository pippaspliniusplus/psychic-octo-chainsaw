# Garmin GPSMAP 66i — USB GPX transfer (0.22.0)

This release adds an offline, explicit two-way GPX file transfer workflow under **Devices → Handheld GPS · GPX**. GPX files are copied unchanged (including extensions), not converted to fitness activities. It supports GPX 1.0/1.1 containing tracks, routes, waypoints or geocaches represented as waypoints. The Garmin manual lists these file types and documents USB file copying. GPSMAP recorded FIT activities under Garmin/Activities (plural) are also supported through the normal USB Sync now workflow. The existing FIT, health, Bluetooth and report features remain separate.

## Setup

1. Install the complete ZIP (not just the Click) as described in README.md; both the app and updated USB helper are needed.
2. Connect one GPSMAP 66i via a USB OTG adapter and its data cable, with the Garmin in USB mass-storage mode. Keep the phone awake and disconnect other Garmin USB devices.
3. In Devices, the USB status should identify mass storage. The GPX section identifies the supported handheld model from GarminDevice.xml when available; the USB product name can also identify the 66i. A generic product label is possible until a transfer reads the storage.

## Receive GPX from the handheld

Tap **Copy GPX files from Garmin**. The helper uses the verified Garmin USB block volumes only, and finds the case-insensitive Garmin/GPX folder, including its Current and Archive subfolders when present. It copies valid regular GPX files to:

    ~/Downloads/openExpress-UT/GPX/FromDevice/

The phone may mount the Garmin read-only automatically; a manual read-only mount is also possible with `bash mount-garmin.sh --mount`. Identical files with the same destination filename are skipped. A different file with a colliding filename gets a numbered suffix. Filenames are sanitized for portability; source content stays byte-for-byte unchanged. No source file is removed.

## Send GPX to the handheld

1. Use the phone file manager (or ADB) to copy GPX files into:

       ~/Downloads/openExpress-UT/GPX/ToDevice/

   The helper creates these folders and lists up to 200 staged files. Files must be regular files, nonempty, and at most 16 MiB. A malformed GPX or a changed file is refused.
2. Mount the intended GPSMAP storage **read-write** using the OS file manager, if supported. The usual automatic/manual importer mounts read-only. For manually managed storage, after all transfers have finished:

       bash mount-garmin.sh --unmount
       bash mount-garmin.sh --mount-rw

   Run this from the extracted release as the normal phone user. It requests sudo only for verified Garmin FAT/exFAT block-device access. If an OS-managed read-only mount exists, eject/unmount it using the OS first; the script never remounts existing volumes. Writable mode is an explicit choice, not a requirement for FIT or GPX downloads.
3. Under **Handheld GPS · GPX**, tap the staged file, then tap it again to confirm sending. The helper verifies the connected device and mount, requires the GPSMAP 66i identity via GarminDevice.xml (or the matching USB product name when exactly one eligible volume exists), and writes only to an existing Garmin/GPX directory. It prefers the unique internal volume identifying itself as the 66i. If the destination is ambiguous, temporarily remove the microSD card or disable the other mount safely.
4. The upload uses a temporary non-GPX filename, flushes the file, and performs a non-overwriting atomic rename. If the filesystem/kernel cannot provide that operation, it fails safely rather than overwriting. Identical destination names/content are skipped; conflicting names receive a suffix. The original staged file remains on the phone.
5. Finish transfers and safely unmount/eject all Garmin volumes before disconnecting. For manually mounted volumes run:

       bash mount-garmin.sh --unmount

   After the handheld returns to normal operation, verify the imported track, route or waypoint in its relevant manager. Garmin firmware limits may affect how many items and points can be loaded; successful copying does not guarantee every item is accepted by firmware.

## Scope, safety, and troubleshooting

- GPSMAP 66i USB file transfer is implemented; actual USB enumeration, mount permissions, FAT/exFAT atomic rename and firmware import have not been tested on a physical 66i or Ubuntu Touch phone.
- This page documents USB. Version 0.23.0 additionally introduces experimental read-only Bluetooth import via compatible profiles; see [GPX-BLUETOOTH.md](GPX-BLUETOOTH.md). MTP, Wi-Fi, Garmin Explore cloud sync, maps, firmware, inReach messaging/SOS and live tracking are not implemented for GPX transfer. If the handheld appears as MTP rather than mass storage, use USB mass storage where available.
- No automatic GPX transfer on connection, including trusted devices. Uploads require explicit individual confirmation. No delete/overwrite actions are available.
- GPX validation accepts UTF-8 GPX 1.0/1.1, checks the root/version and point coordinate bounds, and rejects DTDs/entities. This is not a full GPX schema validator or Garmin firmware capacity check. The download scans up to 4,000 GPX candidates per volume with a nesting depth limit. Malformed files are counted as rejected. Interrupted multi-file transfers may have completed some files; retry manually.
- GPX files can reveal exact locations. They are stored unencrypted in the phone's user-accessible Downloads directory. The app does not upload to servers. Delete files yourself using the file manager if no longer needed.
- Consult USB diagnostics in MASS-STORAGE.md if no block device or mount is accessible. After an interrupted upload a hidden `.openexpress-*.tmp` file may remain on the device; it is not a GPX file. Do not remove any other Garmin files.

## References

- Garmin GPSMAP 66i Owner's Manual, device information / transferring files: https://www8.garmin.com/manuals/webhelp/gpsmap66i/EN-US/GUID-7E9B2540-FC7A-4233-97E3-8703987AD8E5.html
- Garmin GPSMAP handheld user data limitations: https://support.garmin.com/et-EE/?faq=rFMnK0E1GOAC7SG3rGhV0A
