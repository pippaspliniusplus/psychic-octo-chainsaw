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

## 0.24.0 GPSMAP pairing-screen and handshake diagnostics

A physical GPSMAP 66i running 0.23.0 service discovery reported the Garmin
Multi-Link service 6a4e2800, legacy service 6a4e8022, and other service UUIDs,
but not standard FTP. USB GPX import worked. The owner reported a persistent
pairing PIN screen. A bond alone is not proof of a successful Garmin
application registration.

After accepting the normal Bluetooth passkey, test **Multi-Link handshake (RX)**
first. This sends the Multi-Link registration request to the writable 281x
notification characteristic (if available); data still uses the 282x write
characteristic. This routing is documented on another Garmin device and is a
candidate fix, not confirmed GPSMAP behavior. Then test **Multi-Link handshake
(TX)** and **legacy GFDI handshake** individually if needed. No directory or
file downloads take place. There is no automatic retry of another protocol
after authentication failure.

The status reports the last completed/attempted stage, chosen characteristic
UUIDs, registration status, last GFDI message ID/size, protocol version,
modern protocol flag, authentication message ID if present, and response to
the legacy file-type query (including explicit GPX types if decodable).
The capability check now also reports recognized characteristic UUIDs and
read/write/notify flags. It never reports characteristic values, device serial
numbers, PINs, payloads, coordinates or Bluetooth addresses.

A completed probe means we received a response to the file-type query, not
that the handheld's UI paired successfully or that GPX download works.
An authentication or modern-protocol result remains unsupported. Do not force
dismiss an active PIN screen or bypass device authentication. USB remains
the confirmed method for original GPX on this device. Physical validation of
0.24.0 is pending.


## 0.25.0: physical GPSMAP 66i characteristic layout and corrected writes

The previous tests stopped at service resolution. Physical capability-check
screenshots from 0.24.0 showed these characteristic properties:

| Garmin UUID short suffix | Service | Flags |
| --- | --- | --- |
| 2803 | 2800 | read, write, write-without-response |
| 2810, 2811, 2812 | 2800 | notify, read, write, write-without-response |
| 2820, 2821, 2822 | 2800 | write-without-response |
| CD28 | 8022 | notify, read |
| 4C80 | 8022 | write-without-response |

0.24.0 rejected all of these data channels because it required acknowledged
write. 0.25.0 uses the characteristic's advertised flags to select
BlueZ WriteValue type=command (write-without-response) or type=request
(acknowledged write). RX registration uses 2810 with request; TX registration
uses 2820 with command; legacy GFDI uses 4C80 with command and CD28 to receive.
Command writes are briefly paced; this does not add transport-level ACKs.
Existing application-level response and integrity checks still apply.

Install the complete release, rerun **Test Multi-Link handshake (RX)**, and
inspect the last stage and Data write mode / Registration write mode. If
authentication is requested or the connection otherwise fails, retain the
details. Try TX or legacy individually if RX fails. A successful GATT write
does not by itself prove pairing completion. No original GPX download is
performed by the diagnostic modes, and application authentication remains
unsupported. The actual GPSMAP handshake and Bluetooth file transfer still
require testing on the handheld.

BlueZ API: https://manpages.ubuntu.com/manpages/noble/man5/org.bluez.GattCharacteristic.5.html


## 0.26.0: verified Multi-Link and remaining companion setup

The owner physically tested GPSMAP 66i with 0.25.0: both Multi-Link RX and TX
returned accepted registration (0), GFDI protocol 150, and a successful
5031 file-type response with three entries. No explicit GPX label was found.
The handheld did not leave its pairing screen. The short probe closes the
GFDI handle immediately after obtaining its response, so this is not evidence
of completed companion pairing.

1. Install the entire 0.26.0 ZIP. Keep the existing accepted OS-level bond.
2. Select **Observe companion connection (60 s)**. Watch the GPSMAP while
   the countdown runs; the app holds its subscribed Multi-Link RX session and
   processes incoming GFDI requests using the supported subset. It checks
   the real BlueZ Connected and Paired properties. Silence for the duration
   is a completed observation, not proof of companion registration. Authentication
   or link loss stops it early. The test does not send time/settings, fabricated
   authentication, a sync-complete command or download files.
3. Share handshake details, received message IDs, unsupported request IDs
   and advertised file-type rows (no raw Bluetooth dumps/credentials).
4. Select **Inspect available Garmin files** to request only GFDI directory
   index zero and show aggregate type/subtype counts and readable flags.
   The probe does not fetch any individual file or modify remote state.
5. If recorded activity entries (FIT 128/4) exist, try the explicit **Import
   recorded tracks as GPX** action. It creates GPX tracks from compatible
   recordings, not original GPX routes, stored waypoints or native GPX files.

The documented Garmin companion protocol includes additional setup exchanges
(see https://github.com/naddi96/opengarmin/blob/main/docs/PROTOCOL.md).
No evidence yet identifies which extra request this particular GPSMAP needs
to finish pairing, so this release does not guess settings, time or auth
payloads, impersonate the official app, or falsely declare full pairing.
Garmin Explore's original route/waypoint synchronization remains distinct
from the confirmed GFDI handshake. Original USB GPX import still works.

Directory and file-type descriptions are bounded; the catalog shows at most
64 distinct type pairs and includes the total pair count. Only numeric
message IDs, statuses and safe protocol description labels are retained.

## 0.27.0: active sync, not just observing

Physical 0.26.0 test results: the device accepted the directory request
(5002/0); no catalog-entry rows appeared. It advertised FIT_TYPE_4 (128/4),
ErrorShutdownReports (255/245), and IQErrorReports (255/244). The screen
still showed pairing. No native GPX type was reported.

**Start Garmin sync and inspect files** is a user-initiated test. This uses
the established Multi-Link RX transport and the documented neutral phone
identity response. It sends GFDI SYSTEM_EVENT SYNC_READY (5030, event 8,
value 0), accepts a real synchronization request (5037), and, if necessary,
initiates the documented Core.SyncRequest in GDI 5043. It queries directory
filter 0 (no filter), then the file types and directory index 0. The device's
response statuses are reported independently. A one-byte sync-ready variant
is attempted only if the device explicitly rejects the two-byte length.
The session remains open for 30 seconds after catalog retrieval for
observation. No individual file is downloaded by this test.

An explicit, well-formed current-time request (5052) is answered with the
phone's actual clock, current UTC offset, and next DST transitions, if any.
This may synchronize the Garmin clock. The active path does not send
unsolicited clock updates, weather/notification/device settings, credentials,
file-change requests, archive or sync-complete. A required application-layer
authentication negotiation remains unsupported. A successful response is
not proof that the handheld completed phone pairing.

The GPSMAP **Import recorded tracks as GPX** action uses this startup flow
before requesting recorded FIT activities, still without modifying source
files. Native GPX routes, waypoints and tracks not exposed by the FIT path
are not supported over Bluetooth. Error-report file types are not imported.
The previous passive probes remain available for comparison.

References to independently implemented public protocol documentation:
- https://github.com/naddi96/opengarmin/blob/main/docs/PROTOCOL.md
- https://github.com/naddi96/opengarmin/blob/main/protocol/src/main/kotlin/dev/opengarmin/protocol/Handshake.kt
- https://github.com/naddi96/opengarmin/blob/main/docs/protos/GDICore.proto
- https://github.com/wh1le/garmin-bridge/blob/main/src/protocol/handshake.py

## 0.28.0: repeated BlueZ NoReply during connection

The two physical 0.27.0 attempts failed at `connecting` with
`org.freedesktop.DBus.Error.NoReply`. The active Garmin setup did not run
in either attempt. The earlier helper synchronously waited only 18 seconds
for Connect and canceled its link on any error. BlueZ may still be
establishing a link when the initiating call times out.

Install the full 0.28.0 release, then select **Connect GPSMAP (keep
connected)**. This performs only a Bluetooth connection and service
discovery. A single asynchronous Connect is issued if needed; the helper
continues processing the GLib main context while checking actual BlueZ
properties. It verifies the existing bond/address, allows up to 60 seconds
for the physical link and 30 seconds after connection for service discovery
(in addition to a bounded initial bond-property check). It can succeed with
an acknowledged, timed-out, or still-pending Connect reply only if freshly
read Connected and ServicesResolved are both true. Explicit authentication
or other terminal errors are not ignored or retried. The connection is left
open if the explicit link-only action succeeded. If another app already
established the connection, openExpress does not disconnect it.

On a **GPSMAP Bluetooth link ready** result, select **Start Garmin sync and
inspect files**. It reuses that verified OS link when still connected.
When finished, disconnect the GPSMAP in Ubuntu Touch's Bluetooth settings.
If link setup fails, share the BlueZ Connect reply, link and service status,
and elapsed time. Do not remove the existing pairing solely due to NoReply.

The new link status reflects the most recent check, not a permanent
promise of connectivity. The new connection handling is simulated-tested,
not physically proven. The 0.27.0 active Garmin sync, companion pairing
completion, and recorded-FIT transfer on the GPSMAP remain unverified.

References:
- https://dbus.freedesktop.org/doc/dbus-python/tutorial.html
- https://manpages.ubuntu.com/manpages/noble/man5/org.bluez.Device.5.html

## 0.29.0: scan-assisted connection and BlueZ failure reasons

Physical 0.28.0 returned `org.bluez.Error.Failed` after 38 seconds,
with the link disconnected and services unresolved. This occurred before
Garmin protocol initialization. A possible cause is a missing recent LE
advertisement, not established from the generic error alone.

Install the complete 0.29.0 ZIP. Keep the existing pairing and bring the
GPSMAP close to the phone, with its Bluetooth enabled and pairing screen
visible. Choose **Connect GPSMAP (keep connected)**. If not already
connected, the helper starts an independent LE discovery session, waits
up to eight seconds for a fresh discovery-property update for the chosen
bonded GPSMAP, then keeps that scan session active while the existing
single asynchronous Connect and service discovery are in progress. It
stops/releases its own discovery session and revalidates the link before
Garmin traffic. Another client's scanning is not stopped. It does not
make the phone discoverable, change bearer, unpair or force pairing.

The diagnostic fields include `LE discovery session`, `Fresh GPSMAP
discovery update`, optional RSSI, scan errors and `BlueZ failure reason`.
A Not observed result is inconclusive (BlueZ need not emit a new property
change for every advertisement). A recognized error reason such as
`le-connection-abort-by-local`, `connection-timed-out` or
`pin-or-key-missing` is reported without raw D-Bus messages or other
devices' details. Unclassified means the error text was not recognized.
If LE scanning cannot start, the single normal connection attempt still
runs. Only start active Garmin sync after the link-ready result.

If the link still fails, test outside the application using Ubuntu Touch
Terminal. Close openExpress first, and keep the GPSMAP nearby. Then run
`bluetoothctl`, `devices`, `scan on`, wait for the GPSMAP, and
`connect <GPSMAP address>` in the same interactive session. After the
result, run `scan off` and `quit`. Do not remove the bond yet. The
controller's exact reported connection error and whether it connects
outside the app are useful; redact Bluetooth addresses before sharing.
The device may require a new pairing or OS-level troubleshooting if even
this system test fails. No physical 0.29.0 connection or Garmin pairing
completion is claimed.

References:
- https://bluez.readthedocs.io/en/latest/adapter-api/
- https://github.com/bluez/bluez/blob/master/doc/bluetoothctl.rst

## 0.30.0: live discovery and explicit in-app Bluetooth pairing

Physical scan results showed two GPSMAP 66i address identities with the
same name. A secondary identity disappeared when queried later; whether
it belongs to the same physical receiver or advertises the same services
is still unverified. Previously the app only listed paired devices.

1. Exit any interactive `bluetoothctl` sessions using `quit` (do not
   suspend them with Ctrl+Z). The phone's system Bluetooth pairing agent
   must be available; another CLI agent might otherwise receive the PIN.
2. Install the complete 0.30.0 ZIP, put the handheld in phone pairing mode,
   then open Devices → GPSMAP Bluetooth · Experimental.
3. Tap **Discover and pair GPSMAP**. For 90 seconds the app displays
   distinct GPSMAP identity rows with an address suffix, address type,
   paired/connected state, fresh discovery status and optional RSSI.
   Tap **Pair GPSMAP …** on the desired recently seen unpaired identity.
   Match the code and confirm in the operating system's pairing dialog
   if requested. No PIN is collected or stored by openExpress.
4. The scan remains active through selection and Pair, and is released on
   completion, failure or timeout. If an identity disappears, rescan or
   restart the handheld's pairing mode. Already-paired entries are never
   re-paired automatically. No default-agent replacement, forced trust,
   automatic removal, reset, or file transfer is performed.
5. After a successful Bluetooth pairing, repeat discovery for another
   identity. Each paired identity appears separately under GPSMAP Bluetooth;
   choose **Check Bluetooth capabilities** for each before using **Start
   Garmin sync and inspect files** on the one exposing Garmin BLE services.
   Distinct addresses are intentionally not merged or used interchangeably.

The app invokes BlueZ `Device1.Pair` directly and relies on the system
agent to present any required challenge. If no system agent is available,
Pair fails; this is reported, not bypassed. A verified Bluetooth pairing
does not mean Garmin's companion setup completed or that original GPX
transfer is supported. This version does not claim simultaneous dual
identity Garmin protocol sessions; the identities are individually
selectable. USB GPX is unchanged. The discovery and pairing state machine
is simulated-tested and requires physical verification.

Reference: https://manpages.ubuntu.com/manpages/resolute/man5/org.bluez.Device.5.html

## 0.31.0: live discovery-to-track import

The physical 0.30.0 active Garmin session obtained a 32-byte file catalog
with one entry after GFDI 150 registration, SYNC_READY, GDI request and
all-files directory filter were accepted. Later the manual recorded-track
import was still at LE scan wait with both known GPSMAP identities
disconnected. The catalog entry's actual type and transfer result were
not supplied.

To avoid the gap between pairing/connection and import, install the full
0.31.0 ZIP and use **Discover and import recorded tracks**. Select the
previously successful GPSMAP address suffix if already bonded. This can
be selected even while disconnected: discovery waits for that exact
identity to be recently observed or connected for the remainder of the
90-second scan. If it never appears, the job reports `target-not-seen`.
You can finish discovery before connecting. It does not silently choose
another same-name device. For a recently discovered unpaired identity,
**Pair and import from …** explicitly authorizes both pairing and read-only
activity import; confirm system pairing prompts if requested.

The discovery client stays alive through successful pairing and the normal
Garmin GFDI session. Scan remains active until the selected link and GATT
services are freshly verified, then its own scan is released before GATT
access and the link is rechecked. The same operation requests the FIT
directory and downloads eligible FIT activities (type 128/4), verifies
transfer integrity, converts GPS coordinates to GPX and saves locally
in Downloads/openExpress-UT/GPX/FromDevice, with content deduplication.
An address/object change after Pair requires a new explicit selection.
The workflow does not pretend Garmin companion setup completed or transfer
native GPX routes, waypoints, or unsupported files. Devices lacking a
fresh discovery update may still be tested with the existing explicit
connection/import actions. The catalog-only diagnostic remains read-only
and separate; **Discover and pair GPSMAP** still does not import data.

For this test, first save a short real GPS recording on the handheld.
If the target fails to appear, re-enter its pairing mode without deleting
bonds. If the result is no activities, inspect the aggregate catalog type
rows and FIT activity count; an entry might not be a FIT activity. A live
physical import remains unverified despite simulated tests covering same
session transfer, selected identity waiting and no fallback to another
address.


## 0.32.0 Devices navigation and scrolling

Open Devices → Handheld GPS → Bluetooth to find the same experimental
operations. GPSMAP identities no longer appear as ordinary watch FIT-sync
targets. The diagnostics rows are reconciled in place and the visible
row/offset is retained across updates; updates to the visible list are
deferred during a swipe. This is a UI change, not a new GPSMAP protocol
or a verified fix for the handheld pairing screen.
