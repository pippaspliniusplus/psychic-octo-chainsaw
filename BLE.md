# Bluetooth implementation notes · 0.4.3 experimental

## Scope

**0.23.0:** GPSMAP Bluetooth GPX import and capability diagnostics reuse this helper. Direct original GPX requires advertised OBEX FTP; a separate FIT-to-GPX mode uses the legacy GFDI protocol above. Neither profile is verified on a physical GPSMAP 66i. See [GPX-BLUETOOTH.md](GPX-BLUETOOTH.md).

**Implemented:** paired Garmin candidate listing via the BlueZ system bus; explicit watch selection; read-only legacy GFDI activity / Health Snapshot / wellness / blood pressure directory and file downloads via direct or ordinary Multi-Link BLE; chunk CRC and size enforcement; FIT validation; atomic local publication; per-entry checkpoint and deduplication; opt-in periodic import. The existing viewer and USB helper use the same local inbox and SQLite database. BLE has separate state, requests, last result, service and temporary-file prefix, so it does not overwrite USB progress. Use only your own paired device. No account credentials, telemetry or network requests by either helper. Bluetooth directory filtering allows activity 4, blood pressure 14, HSA 70, monitoring 15/28/32, relevant metrics 44, sleep 49 and HRV 68. Files are validated locally; unsupported metrics are rejected. Type 14 BP files are routed to the private BloodPressure subfolder and counted separately. Index BPM candidate recognition and simulated GFDI transfer are implemented in 0.19.0; actual Index BPM service/handshake compatibility is unverified. Direct Wi-Fi is not implemented. Only attempt secure pairing with your own device; the existing protocol does not bypass extra authentication. The BLE helper also handles explicit FIT export of a selected local workout (not Health Snapshots or daily wellness files) into Downloads for manual browser upload; nothing is exported by default.

**Not implemented:** in-app PIN entry or pairing agent, modern FileAccess/Sync2, MLR, Garmin's application-layer auth, automatic cloud uploads, background operation during phone suspend, historical wellness data, notifications, courses, settings and updates. Ordinary Multi-Link may be unavailable even on devices showing its service UUID. A current Garmin watch can require a newer protocol; this is intentionally a limited compatibility preview, not a full Garmin Connect replacement.

**Protocol references (facts only, independent implementation):**

- <https://freeyourgadget.codeberg.page/gadgetbridge_org/internals/specifics/garmin-protocol/> — Multi-Link, GFDI framing, message responses.
- <https://michidk.github.io/divecomputer-rs/spec/families/garmin-descent.html> — legacy GFDI request/response layouts, directory, rolling CRC, reference test vectors.
- <https://github.com/seofernando25/garmin-proto-lab/blob/main/spec/PROTOCOL.md> — legacy/modern capability distinctions, limited host capability announcements.
- <https://github.com/bluez/bluez/blob/master/doc/org.bluez.Device.rst> — BlueZ device API.
- <https://support.garmin.com/en-CA/?faq=Ht3ZP52Kju075uKvqTqu99> — Garmin's manual FIT activity upload flow.
- <https://developer.garmin.com/gc-developer-program/enterprise/activity-api/> — official Activity API consumes data already synchronized to Garmin Connect; it is not the watch upload protocol.

## Physical verification checklist (not yet run)

1. Install using the README; check both user services and ensure the old package data persists.
2. On Ubuntu Touch, pair the watch in Bluetooth settings. Verify the app lists the paired device by name; try Bluetooth off, missing dependencies and permission denial.
3. Disconnect the watch from other phone companions. Record a small test activity and manually import. Compare the resulting FIT's checksum and displayed duration/distance with USB. Check the original file is untouched.
4. Repeat sync: no duplicate activity. Force verify: original is re-read. Delete the local copy, then import again. Switch Bluetooth off during transfer: no partial activity is published. Reconnect and repeat.
5. Try a newer watch or protocol variant: unsupported states should not be presented as a completed sync. Check two bonded watches and explicit selection. Test USB independently and concurrently.
6. Enable automatic sync for one watch and observe a subsequent attempt; disable and verify it stops future attempts. Check phone suspend/resume. Do not remove the USB fallback until actual hardware succeeds.
7. For manual cloud upload, select Export FIT for Garmin Connect on a stored activity and choose its exported copy at Garmin Connect Web Import Data. Test export with Bluetooth off; verify hashes and delete the exported copy after testing. No account credentials enter openExpress.

Simulation tests cover the published CRC/COBS test vectors, fragmented input, compact ACK correlation, directory filtering, data integrity, size checks, supported and unsupported handshake paths, Multi-Link registration/fragments, local deduplication, interrupted transfers and UI request validation. They are not live BLE tests.


## GPSMAP 0.24.0

See [GPX Bluetooth](GPX-BLUETOOTH.md) for the explicit Multi-Link RX, TX and
legacy handshake diagnostic modes. GPSMAP auto transport uses writable 281x
for control registration when present. Non-GPSMAP default routing remains
unchanged. No application authentication is impersonated or bypassed.


## 0.25.0 write mode negotiation

Select type=request when a characteristic advertises write; otherwise select
type=command if it advertises write-without-response. The GPSMAP 66i exposes
command-only 282x and 4C80 data channels. RX registration uses the advertised
mode of the notifying characteristic, TX registration uses the data mode.
Commands receive no ATT acknowledgement; application responses, CRC and
timeouts remain required. See GPX-BLUETOOTH.md for the observed layout and
simulated regression fixture.


## 0.26.0 companion observation

Physical GPSMAP 66i tests of 0.25.0 reached a successful GFDI file-type query
using both Multi-Link RX and TX; the pairing UI was still visible. The new
explicit observation holds an authenticated OS-bonded session for 60 seconds,
records numeric GFDI request/response metadata, and stops on link loss or
unsupported auth. Catalog mode requests directory zero only. No raw session
dumps or unsupported authentication data are stored, and full companion
pairing is not claimed.


## 0.27.0 active GPSMAP synchronization

See GPX-BLUETOOTH.md. Wire formats independently implemented from the
OpenGarmin protocol notes, Handshake.kt and GDICore.proto, cross-checked
against the garmin-bridge handshake documentation. The explicit active
path uses SYSTEM_EVENT 5030 event 8, optional Core.SyncRequest 5043,
SYNCHRONIZATION 5037 acknowledgement, filter 5007 value 0, and a requested
time response 5052. The fallback GDI parser accepts only the correlated
Core SyncResponse with bounded contiguous chunks. No account auth success,
sync-complete or file mutation messages are fabricated. Actual phone
pairing remains unverified.


## 0.28.0 link establishment

Connect is asynchronous, one request per attempt, with GLib dispatch and
fresh BlueZ Device1 property checks. Keep the helper heartbeat ticking.
Deferred NoReply/InProgress/AlreadyConnected results do not authorize any
GATT operations until the actual bond, identity, connected and services
resolved state is confirmed. Link and discovery deadlines are separate;
fatal authentication errors terminate. The explicitly selected GPSMAP
link-only mode leaves a successfully established link connected. See
GPX-BLUETOOTH.md.


## 0.29.0 GPSMAP scan assistance

A disconnected GPSMAP receives a scoped LE-only scan before Connect,
with fresh target-specific property updates only. A dedicated private
D-Bus connection owns discovery; StopDiscovery and closing that client
release its session even on timeout/error. Scanning is not required for
already-connected devices or other models. The normal bounded link and
service checks still apply; a scan report alone does not establish a
link. Reasons are normalized to a fixed vocabulary and raw error text
is not logged. See GPX-BLUETOOTH.md.


## 0.30.0 GPSMAP discovery and pairing

The GPX BLE request queue supports discovery without an existing bond.
Only an explicitly selected live discovery row is eligible for Pair. A
private D-Bus client holds discovery through Pair, which uses the existing
system pairing agent. The helper does not request/store a pairing PIN,
change trust or remove an old bond. Each identity is independently keyed
by adapter and address, and only its suffix is shown in local diagnostics.
Other Garmin devices remain on the existing paired-device workflow.


## 0.31.0 live track import

Explicit discovery-import job may wait for a selected paired GPSMAP or
pair a newly observed unpaired identity. It reuses the active discovery
client through the GFDI transfer, with its scan released between verified
link/service resolution and GATT access. A different identity is never
silently chosen, and ordinary pairing-only discovery remains separate.
