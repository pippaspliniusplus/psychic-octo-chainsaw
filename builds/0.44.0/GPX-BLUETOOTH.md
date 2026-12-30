# Garmin GPSMAP Bluetooth GPX import — 0.32.0 experimental

USB GPX transfer from 0.22.0 is unchanged. Install the **complete ZIP**, because both the Click and the independently installed Bluetooth helper are updated.

## Pair and test

1. On the GPSMAP 66i, enable Bluetooth from the status page and put it into phone pairing mode. Disconnect its original companion app while testing. Pair it in Ubuntu Touch's system Bluetooth settings and accept any legitimate pairing prompt on the handheld. openExpress never requests a Garmin password or bypasses pairing/authentication.
2. Open **Devices → GPSMAP Bluetooth · Experimental**. A bonded GPSMAP should appear by its actual Bluetooth device name. If it does not, check the pairing and the Bluetooth service:

       systemctl --user status openexpress-ble.service
       bluetoothctl devices Paired

   On older BlueZ, use `bluetoothctl paired-devices`. Avoid sharing device MAC addresses, serials or coordinates.
3. Select **Check Bluetooth capabilities**. The app attempts standard service discovery and displays service UUIDs, whether the standard Bluetooth File Transfer profile (FTP) is advertised, and whether a known Garmin BLE file service is present. It does not read characteristic data or download user files. Service availability is not proof of protocol compatibility.
4. Choose one of the following import modes. All files are local; no cloud requests are made.

## Import original GPX over Bluetooth

Requires the selected bonded device to advertise the **Bluetooth File Transfer Profile** (OBEX FTP, UUID 00001106-0000-1000-8000-00805f9b34fb) and the Ubuntu Touch user session to expose BlueZ's `org.bluez.obex` D-Bus service. The helper uses that standard protocol, not an undocumented Garmin Explore emulation.

If available, the importer searches the remote `Garmin/GPX` (or exposed `GPX` root) folder and its subfolders and copies valid GPX tracks, routes and waypoints byte-for-byte into:

    ~/Downloads/openExpress-UT/GPX/FromDevice/

Identical filenames/content are skipped and conflicts receive a suffix. The importer refuses missing/oversize files and unsafe remote filenames; no remote writes, deletes or renames are performed. Partial or unconfirmed OBEX transfers are not published. If **No standard Bluetooth file transfer (FTP) advertised** appears, the device does not advertise the required profile. It is not a successful sync, and pairing alone cannot make this mode work. If the OBEX daemon is missing or inaccessible, the app reports that fact; the installer does not install a system daemon or modify Bluetooth policies.

**Important:** Garmin has not documented standard Bluetooth FTP for GPSMAP 66i; availability on the specific firmware is unknown and may be absent. Garmin's documented Share Wirelessly function transfers tracks, routes and waypoints using ANT+ between compatible Garmin devices, not ordinary phone Bluetooth file sharing. Garmin Explore's phone synchronization is a separate proprietary protocol that this version does not implement.

## Import recorded tracks as GPX (FIT conversion)

This explicit alternative uses the already implemented experimental legacy Garmin GFDI file download transport, after secure OS pairing. It reads only recorded FIT activity entries (file type 4) and converts their stored GPS coordinates, UTC timestamps and available elevations to GPX tracks. These are **new GPX files**, not original GPX files from the Garmin storage. It does not fetch stored GPX routes, standalone waypoints, geocaches or collections. Missing GPS samples and gaps longer than five minutes split the track; no locations are fabricated. Activities without GPS are counted separately.

Result files are named `ble-fit-<FIT SHA-256>.gpx` and saved in the same FromDevice directory. The downloaded FIT content is not changed on the handheld and this GPX-only operation does not insert it into the activity inbox. Use regular Bluetooth sync if you also want to import activities into the FIT viewer.

Modern Garmin GFDI FileAccess/Sync2, proprietary Explore synchronization, or application-layer authentication may be required instead. Unsupported or unauthorized sessions are refused instead of being reported as successful. The GPSMAP 66i's compatibility with the legacy protocol remains physically unverified.

## Limits and safety

- GPX imports start only on a user action, never automatically when paired. The existing Bluetooth helper serializes GPX and regular FIT sync; USB continues independently.
- 16 MiB per file, up to 300 candidates per invocation, 10-minute overall timeout (checked between protocol operations), 8-level GPX folder recursion limit. Longer jobs can finish partially; previously completed files are retained.
- Source paths, health data, credentials and location payloads are not sent to any external service. Local GPX files reveal location history and are not encrypted by openExpress.
- No Bluetooth upload to the handheld, inReach services, cloud sync, Garmin Explore collections, ANT+ implementation, map transfer or firmware updates.
- The Bluetooth profile check, original-byte transfers with a simulated FTP server, FIT track conversion using synthetic coordinates, legacy GFDI simulated transport, integrity/restart handling and UI request routing are tested. Actual device pairing, BlueZ session permissions, and GPSMAP 66i profile compatibility are not verified.

## References

- Garmin GPSMAP 66i Owner's Manual: https://www8.garmin.com/manuals/webhelp/gpsmap66i/EN-US/GUID-5EFEE8C1-557C-4DBD-BA3A-064E00B4EFEC.html
- Garmin Explore synchronization: https://support.garmin.com/en-GB/marine/faq/Y63hLEfu4l7tkNvK8w6jFA/
- BlueZ OBEX FTP API (Ubuntu Noble): https://manpages.ubuntu.com/manpages/noble/man5/org.bluez.obex.FileTransfer.5.html
- BlueZ OBEX transfer status API: https://manpages.ubuntu.com/manpages/noble/man5/org.bluez.obex.Transfer.5.html
- Garmin legacy GFDI references: see BLE.md.

## Additional pairing and transport options

The GPSMAP Bluetooth modes include explicit discovery, OS pairing, Multi-Link RX/TX and legacy handshake, bounded observation, scan-assisted retry, and active catalog probing. Attempt secure system pairing before Garmin application synchronization. Do not assume multiple Bluetooth identities are the same device. Original Bluetooth GPX and historical FIT activity transfer remain experimental.

