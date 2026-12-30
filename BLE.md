# Bluetooth implementation notes · 0.42.0 experimental

## 0.42.0: activity transfer test, remaining Bluetooth types, Firstbeat metrics

Physical 0.41.0 reports (30 December 2026): active Bluetooth exposed 93 distinct files (3 snapshots, 86 wellness, 4 metrics), with no activity payload. The GDI-first sequence received a sync response and synchronization event, but six directory views contained only two reserved index records (32 bytes). USB Verify completed: 564 scanned, 361 recognized unique files, 203 exclusions, 0 failed or unrecognized; three type-20 hiking summaries remain the only confirmed exercise recordings on USB. This does not establish that the watch can expose these recordings over Bluetooth, nor that older files still exist on the watch.

- **Test activity transfer / recover history** is a separate manual, read-only action. Start with the proven active SYSTEM_EVENT session, query types after each of the 3/1/0 selectors, prefer real recorded activity references (types 4, 20, 33), validate and deduplicate content. A type-4 candidate may be a Health Snapshot; it remains a snapshot, not an exercise. When no activity is found, open a fresh session and wait up to 15 seconds for the watch to initiate synchronization, then query the same catalogs if it does. The application stores these results separately from ordinary sync and legacy history results. Distinct recorded activities are counted as within the last 24 hours, older, or time unknown based on the validated FIT session start time. The 24-hour bucket is not proof that a particular test recording was retrieved.
- The legacy read-only virtual Device XML index 0xfffd is requested after the active catalogs in this explicit test. Bounded XML is parsed for allowlisted file capabilities, never saved as raw XML or exported. An unavailable or malformed XML response does not erase accepted FITs. Device XML declarations are capabilities, not proof that any files exist. Authentication failures are not bypassed.
- Remaining advertised pairs: 128/38 scorecard, 128/41 change log, 255/245 shutdown reports, 255/247 ULF logs, 255/248 KPI logs. They were advertised, not present in the tested catalogs. On explicit full Verify, valid type-38/41 FITs with non-activity payloads may be retained privately as auxiliary data. No non-FIT diagnostic logs are downloaded. The diagnostic export displays numeric pairs, specific allowlisted labels/categories and maximum number of matching entries in any catalog (not summed duplicate views). Sync message 5037 is decoded only for the documented 4/8-byte flags structure; it now reports flags 5 (activities) and 21 (activity summaries) independently of file subtype numbers. Missing/invalid flags remain undecoded.
- **Additional Firstbeat archive fields:** type 79 heart-rate extrema, monthly load (raw), starting Body Battery, running/cycling maximum distance, stamina potential, recovery minutes and sleep need; type 140 additional heart rates, ending Body Battery/stamina, performance condition (raw), recorded energy expenditure rate/total, average altitude, duration/distance, ascent time/elevation and average power; type 384 previous sleep-end Body Battery, awake duration, sleep component scores and pressure (raw); type 282 altitude storage value with unknown unit. These mappings are community-documented, not official Garmin medical/metric specifications. Exact field sizes/base types, invalid sentinels, signed values, scales, and reasonable percent/duration limits are checked. Fields that are absent, ambiguous, or not documented remain unknown. The reported messages 383, 385, 386 and 391 have layouts but no verified field meanings in the pinned community profile; retain their original FIT and raw structural inspection, not invented health values. No derived daily health samples or double counting.
- Diagnostic schema 5 preserves prior data plus activity test, bounded 5037 flag summaries, Device XML allowlisted capabilities and type evidence. No patient values, sample timestamps, private labels, paths, filenames, hashes or device identifiers are exposed.

**Test on phone:** extract the complete 0.42.0 ZIP, run `bash install-phone.sh` as the normal user. The Click alone does not replace the Bluetooth helper. Unplug USB; save a short real walk on the watch (not a Health Snapshot). In Devices → Watches → Bluetooth select **Test activity transfer / recover history**. If the stage is waiting for watch sync, initiate sync from the watch if that menu is available. Export diagnostics after completion. If no activities appear, leave watch history intact and continue using USB for the three confirmed summaries. No hardware was available for release testing.

References: [pinned community FileType table](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/FileType.java), [SynchronizationMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/SynchronizationMessage.java), [community FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). These are independent interoperability references, not official Garmin support guarantees.


## Scope

**0.23.0:** GPSMAP Bluetooth GPX import and capability diagnostics reuse this helper. Direct original GPX requires advertised OBEX FTP; a separate FIT-to-GPX mode uses the legacy GFDI protocol above. Neither profile is verified on a physical GPSMAP 66i. See [GPX-BLUETOOTH.md](GPX-BLUETOOTH.md).

**Implemented:** paired Garmin candidate listing via the BlueZ system bus; explicit watch selection; read-only legacy GFDI activity / Health Snapshot / wellness / blood pressure directory and file downloads via direct or ordinary Multi-Link BLE; chunk CRC and size enforcement; FIT validation; atomic local publication; per-entry checkpoint and deduplication; opt-in periodic import. The existing viewer and USB helper use the same local inbox and SQLite database. BLE has separate state, requests, last result, service and temporary-file prefix, so it does not overwrite USB progress. Use only your own paired device. No account credentials, telemetry or network requests by either helper. Bluetooth directory filtering allows activity 4, blood pressure 14, HSA 70, monitoring 15/28/32, relevant metrics 44, sleep 49 and HRV 68. Files are validated locally; valid unmapped metrics are archived locally. Type 14 BP files are routed to the private BloodPressure subfolder and counted separately. Index BPM candidate recognition and simulated GFDI transfer are implemented in 0.19.0; actual Index BPM service/handshake compatibility is unverified. Direct Wi-Fi is not implemented. Only attempt secure pairing with your own device; the existing protocol does not bypass extra authentication. The BLE helper also handles explicit FIT export of a selected local workout (not Health Snapshots or daily wellness files) into Downloads for manual browser upload; nothing is exported by default.

**Not implemented:** in-app PIN entry or pairing agent, general modern Sync2 services, Garmin's application-layer auth, automatic cloud uploads, background operation during phone suspend, guaranteed complete historical wellness exposure, notifications, courses, settings and updates. Ordinary Multi-Link may be unavailable even on devices showing its service UUID. A current Garmin watch can require a newer protocol; this is intentionally a limited compatibility preview, not a full Garmin Connect replacement.

**Protocol references (facts only, independent implementation):**

- <https://freeyourgadget.codeberg.page/gadgetbridge_org/internals/specifics/garmin-protocol/> — Multi-Link, GFDI framing, message responses.
- <https://michidk.github.io/divecomputer-rs/spec/families/garmin-descent.html> — legacy GFDI request/response layouts, directory, rolling CRC, reference test vectors.
- <https://github.com/seofernando25/garmin-proto-lab/blob/main/spec/PROTOCOL.md> — legacy/modern capability distinctions, limited host capability announcements.
- <https://github.com/bluez/bluez/blob/master/doc/org.bluez.Device.rst> — BlueZ device API.
- <https://support.garmin.com/en-CA/?faq=Ht3ZP52Kju075uKvqTqu99> — Garmin's manual FIT activity upload flow.
- <https://developer.garmin.com/gc-developer-program/enterprise/activity-api/> — official Activity API consumes data already synchronized to Garmin Connect; it is not the watch upload protocol.

## 0.40.0: separate modern historical FileAccess path

This is an experimental independent implementation of a specific read-only service subset, distinct from legacy GFDI sync. Multi-Link GFDI provides control; FileAccess ItemList (Smart service 43, methods 9/10) returns item references. Query 20/33/4 then all types, up to 20 pages per view with 100 items per page; follow next transaction ID or the highest observed transaction on a full page. Recognize explicit GDXML FIT labels, including shared label keys; never infer type from a filter alone. Up to 2,000 unique references, 128 downloads, 64 MiB total, 16 MiB per file, eight-minute session limit. Request read-only PullItemData (methods 1/2), negotiate reliable Multi-Link service 0x2018 and configure direction 0. Receive in-order MLR fragments and cumulative ACKs, accept completion only on peer close and exact decoded byte length, reject invalid compressed data or explicit transfer failure. Import only matching validated activity/snapshot FIT types. Duplicates are identified by payload hash; no remote archive or file flags, no cloud services, no proprietary authentication bypass. User's normal legacy health and USB sync remain available. Modern optional phone services are not implemented; a watch may require them and refuse this limited session.

Protocol facts consulted (no third-party implementation code copied):
- <https://github.com/naddi96/opengarmin/blob/main/docs/protos/GDIFileAccess.proto> (GDI file access schema).
- <https://github.com/naddi96/opengarmin/blob/main/protocol/src/main/kotlin/dev/opengarmin/protocol/Gdi.kt> (observed GDI message framing and field IDs).
- <https://github.com/naddi96/opengarmin/blob/main/protocol/src/main/kotlin/dev/opengarmin/protocol/Mlr.kt> and <https://github.com/naddi96/opengarmin/blob/main/protocol/src/main/kotlin/dev/opengarmin/protocol/TransportPipe.kt> (reliable transport wire layout and pipe completion).
- <https://github.com/naddi96/opengarmin/blob/main/app/src/main/java/dev/opengarmin/app/sync/SyncCoordinator.kt> (observed cursor behavior and transfer status timing).
- <https://developer.garmin.com/fit/protocol/> and <https://github.com/garmin/fit-python-sdk/blob/main/garmin_fit_sdk/profile.py> (FIT base types and public profile; unknown metric fields are not assigned units).

These observations are from other Garmin models; they are not a hardware compatibility guarantee. The historical action reports capability absence, rejected/empty catalogs, incomplete pages, and failed transfer separately. A completed empty catalog confirms only what was exposed in that session. The earlier one-page inspection action is still useful as a non-download diagnostic.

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


## 0.32.0 watch sync troubleshooting

In Devices → Watches → Bluetooth select the paired Instinct (or other watch).
Try **Sync over Bluetooth** first. Its last result shows the sync stage,
compatible catalog file count and activity count. If no compatible files are
exposed or the normal handshake fails, explicitly try **Recover sync using
active Garmin session**. It uses the active legacy GFDI session described above,
including a requested clock response, an all-files directory filter, and the
same verified read-only FIT importer; it does not bypass authentication,
modify or delete remote files, or export anything to a cloud account.
The recovery request is one-off, not an automatic retry setting.
USB import and GPSMAP-specific discovery/diagnostics remain separate.
The GPSMAP Bluetooth log updates in place while scrolling; report the
last sync stage and error if the watch still fails on physical hardware.


## 0.33.0 watch health import

The Instinct 2S Solar owner confirmed ordinary synchronization in 0.32.0,
but not overnight daily health data or Health Snapshot import. There is no
physical FIT/directory capture confirming the exact cause yet.

Normal watch sync now requests DIRECTORY_FILTER (5007) with value 0
(no filter) after the existing handshake. A response is optional; a
refused or ignored request does not prevent reading the available catalog.
The explicit active session also requests the full catalog, but for watches
the optional file-type response no longer blocks a directory download.
The GPSMAP handshake/catalog behavior is unchanged.

Supported FIT file subtypes remain 4 (activity, including sport-60 snapshots),
14 (blood pressure), 15/28/32 (monitoring), 44 (metrics), 49 (sleep),
68 (HRV) and 70 (HSA). HSA and wellness files are prioritized. Explicit
download-level refusal codes 1/2/3 (missing, unreadable, not ready) are
recoverable for individual non-directory downloads; corrupted or partial
transfers remain failures. Encrypted entries are not transferred. If a
wellness file grows since the catalog snapshot, the actual bounded transfer
length, rolling CRC and full FIT validation control import.

Files with directory timestamps within the last 72 hours are re-read when
they are wellness types, even with unchanged metadata. The explicit active
watch session rechecks all wellness and HSA files. Old activity checkpoints
remain reusable if local content validates. Wellness checkpoints use the
new typed source key; old ones are re-read. Exact content is deduplicated;
revisions of the same logical file are kept, with newer confirmed revisions
winning overlapping daily readings at identical FIT creation timestamps.
The database migration adds one table without deleting old data.

On the phone, install the **complete ZIP**, then try normal Bluetooth sync.
If overnight data remain missing, select **Sync health data (active session)**
under Devices → Watches → Bluetooth. This is a one-off experimental
alternative; it may respond to a legitimate requested clock query.
Check the wake-up date in Daily Health and the separate Health Snapshots
view. The watch file catalog shows what was exposed by type, what was
imported/known/rejected, and whether the no-filter request was accepted.
A separate HSA file count of zero does not rule out sport-60 snapshots in
activity files. If data are missing, report those counts and the last sync
stage. USB is still the fallback. The full catalog is not a guarantee of
access to all historical data; the watch controls what it exposes.

Protocol references: Gadgetbridge Garmin protocol (directory filter 5007),
and divecomputer-rs legacy Garmin protocol (download status and size)
listed above. Simulated tests are not confirmation on physical hardware.


## 0.34.0 response to the physical Instinct 2S Solar result

The user screenshot confirms the bonded Instinct 2S Solar reached
directory-download over ordinary Multi-Link TX with zero new, known or
rejected compatible FIT records. The screenshot does not distinguish an
empty directory response from a directory containing only reserved or
unsupported entries, and does not establish whether the normal or active
session was used.

Normal watch sync now reads directory zero exactly as before 0.33.0
(without a directory-filter command), then uses the documented 5007
selectors 3 (pending upload) and 0 (unfiltered) if actual sleep, monitoring
and snapshot records have not all been found. The explicit active watch
session performs its existing restricted initialization, then queries
3, 1 (default), 0; if none exposes any supported entry, it makes one new
ordinary session and reads its original directory. GPSMAP active
initialization retains its original ordering and required type metadata.
BPM retains its original single directory request. Filter responses are
optional; a timeout waiting for the optional acknowledgement is distinct
from a transfer timeout. Only a complete, explicitly rejected directory
request can be retried under another selector; protocol and integrity
errors remain fatal. Files are downloaded under the catalog selection that
exposed their index; identical candidate metadata in the same job does
not cause repeated processing. Counts in the combined catalog describe
references seen across directory views, not necessarily unique files on
the watch. Exact FIT contents are still deduplicated.

The new Watch directory attempts row is placed near the watch sync stage,
above the sync buttons. Check its helper build (0.34.0), original/active
session, filter acknowledgement, directory byte length, number of
non-reserved entries, actual FIT entries, supported FIT entries and other
type-pair counts. A zero-byte directory, a 16-byte reserved-only response,
and a directory containing unknown types are different cases. No attempt
to read guessed file indexes, bypass authentication, archive files or
claim successful completion on an empty catalog. If all supported
selectors remain empty, compare with a fresh recorded health snapshot
and the existing USB importer, and report the directory attempt rows.
These changes are exercised with simulated peers; the Instinct 2S Solar
still requires live hardware confirmation.

Reference: Gadgetbridge Garmin protocol, 5007 Directory Filter (0, 1, 3),
and divecomputer-rs GFDI directory/file status description, linked above.


## 0.35.0 confirmed active watch session

Physical Instinct 2S Solar test on 0.34.0: the ordinary session returned
32 B with zero ordinary entries for all tested selectors. The active
session accepted the pending selector and completed at file-download,
Multi-Link TX / GFDI 150, with 304 B, 19 entries, 18 FIT entries, 14
supported and one non-FIT type pair 1/0. User reported that synchronization
seemed to work. A supported catalog count is not a new-import count;
the screenshot did not include new/known/rejected totals or specific
daily records. The one-pass completion is consistent with the previously
implemented early-stop condition for recognized sleep, monitoring and
snapshot files.

Normal, verify and opt-in automatic watch requests on this exact model
now select the proven active pending-first session directly. The same
0.34.0 active handshake, filter order (3,1,0) and one ordinary fallback
if no supported entries are exposed are retained. The model check uses
the advertised name (case/space/trademark normalization), not a mutable
alias if the advertised name exists. Other model defaults are unchanged.
Normal/automatic requests do not force full historic wellness downloads;
recent mutable files still re-read and existing validated snapshots
deduplicate as implemented in 0.33.0. Explicit Verify forces a re-read.
The existing user-controlled automatic schedule stays at every 15 minutes
while the phone is awake. Active sync may reply to a clock request, as
the tested manual path already did; no extra Garmin settings changes,
remote file mutations or authentication bypass.

Use the new **Sync using standard session** action for compatibility if
the active initialization fails, without altering the default for future
attempts or the existing bond. Diagnostics and actual new/known/rejected
sleep/snapshot/wellness file counts are nearer the top of the watch
Bluetooth section. Install the complete ZIP to update both helpers
and app. Verify today's wake-up date in Daily Health and the latest
Health Snapshot. The physical result establishes file discovery and
completion on the active path; actual displayed values and the promoted
default/auto behavior still require confirmation.


## 0.36.0 Instinct 2S Solar: complementary activity catalog

A physical 0.35.0 active sync listed three activity/possible-snapshot
references as known (and imported monitoring data), but the user reported
missing activities. The former empty-catalog-only standard fallback could
miss recordings exposed only by the ordinary session. A type-4 FIT candidate
can contain an actual activity or a Health Snapshot; the directory metadata
cannot by itself distinguish them.

For the Instinct 2S Solar, keep the active pending-first session and check
the all-files view even if health categories are present. Open one ordinary
session and read its original directory before sending any selector. Import
supported files with the existing validation. Activity references and
checkpoints are scoped by session for this model because a directory index
and matching metadata need not identify the same content across sessions.
Manual sync/verify re-reads activity candidates; automatic repeats may reuse
verified scoped checkpoints. Matching SHA-256 files remain deduplicated.
Health transfer rules and database data remain unchanged.

Inspect **Watch directory attempts** for both modes and their actual
new/known activity counts. **Imported content** separates real activities
and snapshots. If zero new activities are reported, use Verify all
Bluetooth files or the existing standard-session action; USB remains an
independent import path. A second session can take longer and may fail even
after valid active imports, which remain saved. No uploads, archive flags,
deletions, bond changes or fabricated completion. Specific hardware recovery
of the missing recording remains unverified.


## 0.37.0 health-only completion and experimental FileAccess inspection

The physical 0.36.0 result had three type-4 candidates, all known snapshots,
and no ordinary activity in active pending/all or standard original views.
Health data transferred successfully. A legacy catalog omitting a recording
is different from an importer rejecting it or a UI filter hiding it.

If no actual activity is decoded, the active session now also checks the
documented default selector. No change to pairing, active initialization,
health import or remote data. The hero reports a health-only completion
and an empty Activities list explains how to verify History > Activities.

An explicit **Inspect newer activity catalog** action opens a fresh bonded
session and asks GDI Core FeatureCapabilities for the FileAccess extension
(16). Only if advertised, it requests one bounded page of FIT_TYPE_4
references using ItemListRequest (Smart service 43, field 9). The reply
(field 10) is reported as counts only, including unresolved type keys and
a continuation indicator. GFDI/protobuf replies are framed, size-bounded
and ACKed by chunk. No GUID overwrite, account/authentication success
fabrication, settings updates, notification service emulation, file pull,
MLR transport pipe, archive flags or writes. A no-response/refusal does
not establish that the watch lacks newer protocol support. A catalog
candidate may itself be a snapshot. The probe does not replace the normal
sync result and is never run automatically.

References (independent wire implementation):
- https://github.com/naddi96/opengarmin/blob/main/docs/PROTOCOL.md (section 10)
- https://github.com/naddi96/opengarmin/blob/main/docs/protos/GDICore.proto
- https://github.com/naddi96/opengarmin/blob/main/docs/protos/GDIFileAccess.proto
- https://gadgetbridge.org/basics/topics/garmin/ (known issues: newer sync and PendingHD)

USB also scans the immediate Activity/PendingHD child, including case
variants. The exact watch-side history and newer protocol still require
physical investigation. Do not factory-reset or erase recordings.


## 0.38.0 historical activity verification

Keep the known-good Instinct 2S Solar pending-first active session for normal synchronization. Explicit **Verify all Bluetooth files** checks active (3,1,0) and independent standard (original,1,3,0) views, with re-reading of candidate references for each selector even when index, size, file number and timestamp are identical. Content hash deduplication remains the authority for local files; counts of known references can exceed the number of unique local files.

FIT types 20 and 33 are selected as possible summary/multisport activities. Only actual dated, timed sessions can qualify; a Health Snapshot remains a snapshot. Unfiltered catalogs additionally allow a bounded, explicit-only inspection of types 58, 72, 74, which were visible but unselected in the user's previous watch catalog. Their subtype alone establishes neither the presence of workouts nor the identity of their payload. Reject unsupported content; do not store it. The limit is 32 candidate references and 32 MiB of announced file lengths. A transport-level failure in this optional probe closes its stream and leaves independent standard-session recovery possible; authentication failures are not bypassed.

The earlier separate FileAccess capability check did not advertise that extension; 0.38.0 therefore provided only legacy downloads. Version 0.40.0 adds a separate experimental FileAccess/MLR read-only path, without assuming the watch supports it. Only documented legacy selectors and catalog-listed file references are used. No file flags, erase, archive, remote upload, guessed indexes, bond changes or account access.

## References

- Garmin FIT activity file guidance: https://developer.garmin.com/fit/file-types/activity
- Gadgetbridge GFDI filter/flags reference: https://gadgetbridge.org/internals/specifics/garmin-protocol/
- Garmin-device notes: https://gadgetbridge.org/basics/topics/garmin/
- ExifTool FIT type table (20 Activity Summary, 33 Multi Sport, 72/74 backup labels): https://exiftool.sourceforge.net/TagNames/Garmin.html


## 0.39.0 historical sync and diagnostics

On Instinct 2S Solar manual sync now checks all legacy catalog views across fresh active and standard sessions; verify retains its bounded extra-file inspection. One transient pre-catalog link failure retry uses the selected bonded watch, optional targeted LE discovery and no pairing changes. Automatic opt-in sync retains its previous catalog cadence. Type 10/29 supplemental file types are considered; type 44 unmapped metrics and valid selected backup types 72/74 are privately archived without assigning undocumented meanings. No new FileAccess transfer is implemented. See HISTORY-RECOVERY.md for the physical test and export.

## 0.43.0 · Activity-link sync, ExploreSync history and additional Firstbeat mappings

The 30 December 2026 12:00 CET diagnostic from 0.42.0 confirms active Bluetooth imports 93 unique files (3 snapshots, 86 wellness, 4 metrics), with no ordinary activity. Device XML declares activity and summary data types, and the device-originated 5037 mask indicates activity summaries (bit 21), not ordinary activities (bit 5). A declaration or flag is not an available file. USB still recognizes the three historical hiking summaries. Do not write a guessed 5037 synchronization bitmask: the community implementation marks that message as device-to-host only.

- **Sync activities on this connection:** explicit manual action, legacy system foreground event 6, documented Core SyncRequest field 1 (`use_this_connection=true`), then sync-ready event 8. Read pending/default/unfiltered activity catalogs and accept watch-originated FILE_AVAILABLE (5009) events independently of the directory, including announced readable, unencrypted FIT 4/20/33 files. Observe for up to 60 seconds after catalog checks if no new recording arrived. Classify FIT contents, not filenames or directory subtype alone. Unique activity/snapshot counts and notification dispositions are reported separately from normal health sync.
- **Recover activity summaries (ExploreSync):** independent GDI Smart service 22, explicitly request a full read using a private per-installation application identity, not Garmin Connect credentials. Follow activity-only line digests and bounded, paginated point/summary/stat/sport reads. Ignore tracks, routes, waypoints, deleted references, and active recordings. Require valid first/last recorded point timestamps, sport, and actual timer duration; keep only available reported totals. The local generated summary FIT is marked as a derived ExploreSync summary (development manufacturer/product marker, prefixed filename). No route, time-series, guessed start time, or original FIT is fabricated. Identical generated files are deduplicated; native summaries and derived summaries without proven same-device identity remain separate, so overlapping activity counts are possible. Up to 128 distinct lines, 128 pages per line, 1024 total pages and 64 MiB of GDI service content; four-minute session deadline. No remote file write/delete/archive commands, no activity deletion reconciliation. A watch can decline or ignore the service, and an empty catalog does not prove history is absent.
- **Additional Firstbeat archive mappings:** user metrics (79) activity-score code, timezone offset, sport code; physiological metrics (140) MET-max minutes, average temperature, humidity raw stored value, primary benefit code, 5/10 km, half and full marathon prediction seconds; daily sleep (384) actual start/end timezone offsets. The actual 0.42.0 diagnostic includes 79 fields 5 and 23 and 384 fields 10 and 12 with matching definitions. Other fields are decoded only if they occur with the exact documented size and base type. No inferred physiological units for 383, 385, 386, 391 or undocumented respiration/VO2 scaling; retain the raw local FIT structural inspection. No historical health samples are synthesized or substituted.
- Diagnostics (additive schema 5) independently save the new action status, message IDs/type counts, notification dispositions, ExploreSync numeric service statuses/method counts, page/line counts and accepted/failed summaries. No coordinates, raw data, UUIDs, workout names, FIT sample times/values or account identifiers. The normal USB, BLE health, GPX, and prior recovery actions remain unchanged.

**Phone test:** extract the complete 0.43.0 ZIP, run `bash install-phone.sh` as normal user (Click alone does not upgrade the helper). With USB unplugged, save a short real activity on the Instinct 2S Solar, then select **Sync activities on this connection** in Devices → Watches → Bluetooth. Wait until it finishes. Next choose **Recover activity summaries (ExploreSync)**, then export diagnostics, even if both actions return zero activities. Check Activities for original FITs and labelled derived summaries. The new paths are tested with simulated peers, native Qt 5 QML parsing and Click verification; real watch operation remains unverified. Garmin Connect acceptance of generated FIT summaries is not established.

Protocol references: [ExploreSync schema](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/GBProtobufGenerator/src/main/proto/garmin/gdi_explore_sync.proto), [ExploreSync handler](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/ExploreSyncHandler.java), [Core schema](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/GBProtobufGenerator/src/main/proto/garmin/gdi_core.proto), [community FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). Community interoperability evidence, not official Garmin support guarantees.

