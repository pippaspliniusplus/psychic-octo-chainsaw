# Garmin USB Mass Storage · 0.4.3

A Garmin showing USB interface class `08` is a Mass Storage device. The device is not a candidate for legacy MTP file operations. openExpress now detects class 08 using the system USB device descriptors and finds its block volumes using the exact physical USB device ancestry in sysfs. It matches mounts by the kernel's block device number (or a verified FUSE block source) in /proc/self/mountinfo, not by drive label or vendor-sounding filenames.

**0.22.0 GPX addition:** Explicit GPX writes to a verified GPSMAP 66i are supported separately; FIT import remains read-only. See [GPX.md](GPX.md) for the opt-in read-write mounting procedure.

## Mount workflow

1. Attach a single Garmin watch in data-transfer mode. In Devices, the USB section should show USB Mass Storage.
2. Select Sync now. Existing readable mounts are reused; the importer never writes files to the watch. An existing OS-managed writable mount is not remounted or changed.
3. For an unmounted FAT/exFAT volume, the helper attempts a read-only mount with `udisksctl` when available and authorized by the OS. It does not request sudo, modify udev rules, or use interactive authorization from the service. It verifies the actual mount from kernel information.
4. If automatic mounting is unavailable, run `bash mount-garmin.sh --list` in the extracted archive to see the exact Garmin block device, then `bash mount-garmin.sh` for manual mounting. The script runs as the normal user and prompts via sudo only for blkid and mount of the verified Garmin block volume. It accepts FAT/MS-DOS FAT/exFAT, mounts with ro,nosuid,nodev,noexec and the normal user's read access, and uses an app-local mount directory. It does not change the root filesystem or grant broad USB permissions.
5. Sync again. The helper looks for Activity, Activities, HSA, Monitor, Monitoring, Sleep, HRVStatus and Metrics under Garmin, Primary/Garmin or root (case insensitive); it copies only regular activity or wellness FIT candidates, rejects symlinks and unrelated mounted disks, checks FIT integrity and uses the existing local deduplication mechanism.
6. Close the sync and use `bash mount-garmin.sh --unmount` before disconnecting if the manual script mounted the storage. The script does not forcibly unmount OS-managed volumes; use the OS eject action for those.

## Diagnostics

- *No block device exposed:* USB class 08 is detected but the kernel has not exposed a block node. Check cable, power, port's USB storage kernel support and watch mode.
- *Mount required / failed:* the volume exists but there is no verified readable filesystem. Use the manual script, or the system file manager if it has authorized mounting support.
- *Activity directory missing:* a Garmin-backed mount exists but has no known activity folder.
- *Not readable:* the filesystem is mounted but the helper cannot read it.
- *No serial number:* still manual sync only. Content hash deduplication works with or without a stable serial.
- *MTP errors:* these remain relevant for non-class-08 devices, not mass storage.

Installing this release does not install a USB storage kernel driver or UDisks daemon. Actual phone hardware support is not verified. Simulation tests exercise sysfs ancestry, partitions and whole-disk FAT, mount identity, escaped paths, rejection of unrelated disks/submounts, FAT import/deduplication, read-only mount options, mount disappearance, and dispatch away from MTP.

## References

- Garmin support: <https://support.garmin.com/en-US/?faq=Wkf9e0fPST0gP0KoM63DK9>
- UDisks manual: <https://manpages.ubuntu.com/manpages/jammy/man1/udisksctl.1.html>


## 0.38.0 historical activity recovery

Normal mass-storage and GVfs scans now include known Archive and History folders (and activity-tree children) and readable FIT paths supplied by the device XML. **Verify all files** additionally searches the selected Garmin directory and its subfolders, regardless of folder name, with an eight-level / 512-directory / 30,000-entry traversal limit. It does not recursively search unrelated drives, follow links, or cross filesystem boundaries. Direct MTP applies the equivalent bounded traversal under its Garmin folder. No device file is written, renamed or removed. Files found during recovery still pass FIT integrity and content classification before local import.

Last import includes new/known counts by content, per-folder counts and structured rejected-file metadata. Valid but unsupported files are not treated as damaged or imported as fake activities. Successful original activity summaries and multisport FITs require a recorded session. Repeating Verify may report known files; the local activity list is content-deduplicated.


## 0.39.0: confirmed summary activities and compact diagnostics

Normal read-only imports now include Garmin/Summary, MltSport, Totals and Records. The user confirmed three older Hiking summaries on firmware 17.22. The expanded recovery scan distinguishes expected configuration exclusions, unrecognized valid FITs, archived supplemental files and genuine errors. No writes or resets of the watch, no invented GPS data. See HISTORY-RECOVERY.md.
