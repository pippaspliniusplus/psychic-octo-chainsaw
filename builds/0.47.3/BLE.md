# Bluetooth implementation notes · 0.47.3 experimental

Public distribution: private device-test logs, personal recording details and identifying fixture filenames are omitted. The packaged Click is unchanged; code behavior is unchanged.

## 0.47.3 · Clear stale watch music metadata suffixes

- The Instinct 2S Solar was physically verified on 0.47.2: both progress and remaining time follow Ubuntu Touch playback without perceptible delay. A subsequent long-to-short track title transition revealed a retained suffix on the watch display.
- When replacing known metadata with shorter text, pad the serialized field with spaces sufficient to overwrite the previous sanitized UTF-8 bytes and, within the protocol limit, characters. Protect title, artist, album and player name, including empty replacements. Track data is still sent before playback state. Numeric entity values and the validated timing conversion remain unchanged. The padding is a receiver compatibility workaround, not a confirmed firmware specification. It uses the last metadata in the current connection; after reconnect, old text on the watch is not known until a track update is sent.
- Diagnostic schema 11 adds optional aggregate counters for padded text fields and padded metadata updates without retaining media content in exported diagnostics. Regression tests simulate the reported prefix-overwrite behavior, UTF-8, empty metadata, length limits and the separate playback-update sequence. Physical testing on an Instinct 2S Solar confirmed that long-to-short title changes now display correctly. Playback progress and remaining time continue to work.

## 0.47.2 · Correct mixed playback timing units

- Some Ubuntu Touch media players have been observed to report standard MPRIS track duration in microseconds but playback Position in nanoseconds. Interpreting both as microseconds caused the former range clamp to pin position at track end and remaining time to zero.
- Keep the MPRIS duration conversion unchanged. Detect the nonstandard position scale using two consecutive same-track observations of advancing playback at a plausible nanosecond rate, consistent with the reported duration. Normalize nanoseconds to microseconds before remaining-time calculation and Garmin playback updates. Do not select a scale from one oversized position, fabricate progress, or clamp an inconsistent reading to track end.
- Retain the verified scale for the same player session, reset it on player/owner change, invalidate slope evidence on seeking or track changes, and return to standard microseconds if subsequent observations verify a change of scale. If Rate is missing or invalid while Playing, use the normal 1x playback rate; paused playback reports rate zero.
- Diagnostic schema 11 adds position unit correction status, out-of-range observations, confirmed nanosecond/microsecond scale changes, normalized sample counts, and default-rate counts. No actual timing values or track identifiers are exported.
- The mixed units were identified from physical phone output; physical validation of this correction and the watch preview succeeded on the Instinct 2S Solar. All new timing tests use synthetic values.

## 0.47.1 · Watch playback progress and remaining time

- Send track metadata (including integer duration in seconds) before a separate PLAYER playback-state update. Do not resend unchanged TRACK metadata for position-only updates. Send changing position on a two-second interval, and refresh state immediately after a track change, playback control or seek indication.
- For the selected MPRIS player, explicitly read Position, which is not guaranteed to emit property change signals. Fall back to a valid GetAll position if the direct read is unavailable. Re-read Metadata if the duration is absent/invalid; keep the coherent returned metadata record. Convert microseconds to seconds; never infer a duration, fake position progress or guess nonstandard units.
- Diagnostic schema 10 adds duration/position availability, direct/fallback read counts, zero/positive/missing samples, observed progress, separate track/playback send counts and Garmin media update acknowledgment counts. No actual song durations, positions, track IDs, titles or other media content are exported.
- Timing corrections are based on the community Garmin sender's track-info-before-playback sequence and the MPRIS specification; physical display behavior is not yet verified. If the media player does not expose a usable duration, remaining time cannot be computed reliably.

## 0.47.0 · Responsive music controls, observed track changes and alternate TRACK recovery

- Music uses MPRIS property/owner change signals to invalidate the player cache, with a one-second fallback refresh; connection polling is shortened and metadata changes are sent promptly. Position-only updates are limited to one every five seconds. Player identity is cached for the lifetime of the media session. Timing metrics distinguish Bluetooth connection/handshake from the first metadata update.
- Each next/previous command is dispatched at most once to the chosen player. The helper observes track identity/metadata and position for up to four seconds, reporting changed, restarted, unchanged, unverified or superseded results. Previous may restart the current track depending on player semantics. These observations do not prove causation; no automatic duplicate skip or fabricated metadata is used.
- A matching TRACK reply to an advertised Activity with missing sport now triggers bounded separate reads of points, summary, statistics and a second sport request. A specific sport, positive timer and valid point times remain mandatory for derived activities. An unresolved reference stays pending; the checkpoint cache and USB imports are preserved.
- Diagnostic schema 9 retains aggregate command counters across companion reconnect/disable in the running helper and the most recent structural test report across helper restarts. Added per-command dispatch and outcome counters, timing metrics, event counters and nested FIT-independent ExploreSync part layouts (field numbers, wire types and byte lengths only). No song titles, media identifiers, location points or raw transfer payloads are exported.
- Physical watch music control was confirmed with the preceding release. The reduced latency, new outcome classifications and historical recovery still require hardware retesting. Use the test sequence in [COMPANION.md](COMPANION.md).

## 0.46.0 · Historical TRACK recovery and optional Bluetooth companion

- ExploreSync now examines a TRACK reply when it explicitly matches an advertised Activity reference. It imports a derived activity summary only with consistent response types, a specific sport, positive timer and supported timestamp evidence. Health Snapshots stay separate. Ambiguous/generic tracks remain deferred; no invented workouts or GPS recordings. Earlier successful checkpoints are retained.
- A paired Garmin watch can opt into a persistent companion connection, maintained by the existing user-session helper. It reconnects with bounded backoff, temporarily releases its Bluetooth link for file sync, and reconnects afterward. It does not keep the phone awake and is not guaranteed during system suspend.
- Music control is a separate opt-in. The watch can control an existing MPRIS-compatible player: play/pause, previous/next and player volume where supported. Current media metadata is sent locally to the watch only while enabled; it is not saved or exported. Calls and notification forwarding are not implemented.
- Diagnostic schema 8 reports TRACK classification and companion/command counters, not media titles, artists, phone numbers, device identifiers or raw transfers.
- All new protocol paths are covered by simulated tests; actual watch behavior, music support and recovery of the remaining historical activity still require physical validation. See [COMPANION.md](COMPANION.md) for the installation and test sequence.

**Physical validation:** standard Ubuntu Touch Music player with Garmin Instinct 2S Solar: metadata, next/previous, playback controls, progress and remaining time, and shorter-title updates. Historical Bluetooth activity retrieval remains experimental and unresolved; call handling is not implemented.

## 0.45.0 · ExploreSync fault isolation

- Accept independently optional response parts and distinguish wire, identity, status, type and offset failures.
- Try points → summary → statistics → sport once if the initial sport request cannot be fulfilled.
- Defer individual incompatible references, preserve verified checkpoints and continue bounded traversal.
- Diagnostic schema 7 reports bounded response structure, part presence, enum statuses and failure categories without raw identifiers or payloads.
- Historical sports activity retrieval remains experimental and unresolved; a line-type discrepancy must not be interpreted as a verified workout.

## 0.44.0 · Resumable ExploreSync history

- Classify explicit Health Snapshots separately from sports activities before downloading points.
- Persist private checkpoints, resume unattempted or deferred references and commit verified summaries atomically.
- Apply catalog, attempt, page, byte and time limits. Derived FITs require explicit sport, timer and actual point timestamps.
- Diagnostic schema 6 adds counts by classification, method and part, rejection categories, resume and finish information.

## Earlier historical synchronization work

- 0.43.0: explicit activity-link synchronization, experimental ExploreSync activity summary recovery, and additional community-documented Firstbeat field mappings.
- 0.42.0: explicit activity transfer test, allowlisted virtual Device XML capability inspection, and additional typed supplemental FIT fields.
- 0.41.0: alternate legacy catalog traversal and supplemental metric inspection.
- 0.40.0: separate experimental modern FileAccess recovery, only when advertised.
- 0.39.2: reliable USB Verify request lifecycle and durable attempt status.
- 0.39.1: startup hotfix; do not install 0.39.0 for new testing.
- 0.39.0: import historical activity summaries and supplemental FIT structures; export diagnostics.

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



## GPSMAP pairing and transfer

See [GPX Bluetooth](GPX-BLUETOOTH.md) for pairing, OBEX capability checks and recorded FIT-to-GPX conversion. USB remains the fallback.
