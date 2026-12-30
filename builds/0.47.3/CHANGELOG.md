# Release history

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

# 0.38.0 • Historical activity recovery and FIT diagnosis

- USB normal discovery now includes named archive/history paths and readable FIT directories advertised by GarminDevice.xml; explicitly verifying also enumerates subdirectories of the identified Garmin storage, including previously omitted FIT locations. GVfs/libmtp support historical nested paths; direct MTP verification walks the Garmin object tree. Guard against symlinks, cross-device boundaries, cycles, and excessive enumeration. Existing USB checkpoint paths can be re-read after upgrade. Immutable content hashes prevent duplicate copies.
- USB results now classify known as well as added files, with per-folder counts, validated candidate details, and structured diagnoses for rejected payloads. Validate local checkpoint content instead of trusting file size alone.
- Legacy GFDI now selects activity summary (20) and multisport (33) candidates. Accept those file containers only when actual dated, timed activity sessions are present, excluding workout/course payloads and correctly routing snapshots. On Instinct 2S Solar explicit verification, inspect documented active pending/default/all and standard original/default/pending/all catalogs; do not skip activity references across selectors based solely on metadata. Unfiltered views can also inspect up to 32 references (32 MiB catalog-size budget) from the previously unselected types 58, 72 and 74. They are not assumed to be activities. An optional probe transfer error closes that stream without losing saved imports or preventing the independent standard session. Regular automatic sync does not probe these types.
- FIT rejection details show actual file type, size, integrity and message IDs without values, coordinates or timestamps. No unsupported payload is retained or uploaded. The physical skipped filenames example-metrics-a.fit and example-metrics-b.fit remain unidentified until new diagnostic output is received.
- Index cache version advanced so existing local FITs are reclassified. Summary-file rows are identified as such; no invented track, time or health readings. Device grouping, GPS scroll behavior and existing health workflow preserved.

# 0.37.0 • Diagnose health-only sync and inspect newer activity catalog

- Check all three documented active legacy selectors when actual activities are absent even if health categories are present. Retain the proven pending-first health path, standard original check, validation, checkpoint rules and read-only safety.
- New explicit watch action **Inspect newer activity catalog** queries GDI Core FeatureCapabilities for FileAccess; if the extension is advertised, request a single bounded page (maximum 128 references) of FIT_TYPE_4 catalog metadata. Validate GDI chunk lengths, offsets, totals and ACKs; report response, status, candidate counts, unknown items and whether more pages exist. No file download, modern transport-pipe/MLR support, user identifiers, authentication bypass, remote writes or archive. Empty/refused/unanswered responses are inconclusive. The separate probe result never overwrites the last normal import.
- USB Mass Storage, GVfs, libmtp and local scans include the immediate Activity/PendingHD or Activities/PendingHD folder without arbitrary recursive scanning. Existing FIT validation, deduplication and read-only import apply. No files moved or deleted on the watch.
- Distinguish a health-only completion from a successful activity import. Empty Activities shows actionable watch-history, USB and newer-catalog guidance rather than a misleading filter result. Existing GPSMAP, BP, scale and other health workflows retained.
- New simulated tests cover health-only results, GDI capability/one-page response framing and chunk ACKs, missing or rejected capability, auth refusal, malformed catalogs, USB PendingHD, and UI actions. Physical Bluetooth activity recovery is NOT yet confirmed; modern catalog diagnostics are experimental.

# 0.36.0 • Instinct 2S Solar activity catalog recovery

- Keep the active pending-first health synchronization on the Instinct 2S Solar. Continue to the unfiltered active catalog even when all health categories have been found, then perform one independent ordinary session with the untouched original directory selector. This additional activity catalog check is no longer conditional on the active catalog being empty. Other watch models and USB, GPSMAP, blood pressure and scale workflows keep their previous protocol paths.
- On the tested model, separate automatic activity transfer checkpoints by session mode; do not reuse ambiguous older unscoped type-4 checkpoints. Re-read all available activity/possible-snapshot candidates during manual synchronization, even when metadata matches. Validate full FIT and use SHA-256 content deduplication; previously imported files, health cache, settings and bonds remain intact. Automatic repeats may use verified session-specific checkpoints.
- Show actual new and known activities separately from snapshots, catalog candidate counts, and per-catalog activity results. If neither view adds an activity, explicitly report this rather than suggesting that health-only success imported new recordings. A fatal error still stops the operation; already validated imports are retained.
- Simulated regression covers a known active candidate with a distinct standard activity using identical catalog metadata, manual re-read of changed bytes, automatic checkpoint reuse, snapshots encoded as type 4, active health preservation, and failed second pass. Hardware validation of the new dual-catalog path is pending. The additional session can lengthen synchronization.

# 0.35.0 • Instinct 2S Solar active synchronization default

- Use the exact same active initialization and pending-first catalog sequence as the successful 0.34.0 experiment for **Sync over Bluetooth**, **Verify all Bluetooth files** and previously enabled automatic sync on the Instinct 2S Solar only. Prefer the actual advertised model name over its alias. No protocol/authentication changes, no pairing reset, no writes/deletes/uploads/archive messages. Active sync can answer a legitimate device clock request, as before.
- Normal and automatic sync still reuse validated existing file checkpoints and re-read mutable recent wellness files; verify forces a read. No full health-history re-download at each automatic attempt. If the active catalogs expose no supported files, retry the original standard session once, unchanged from 0.34.0.
- Expose an explicit **Sync using standard session** compatibility action for the tested model. Other watches retain their normal standard path and explicit active health recovery option. GPSMAP, blood pressure devices and scale behavior are unchanged.
- Move the most recent Bluetooth import counts and health/snapshot/sleep file results above action buttons; correct the original-filter label when the runtime omits null properties. Maintain stable Devices rows and GPS diagnostics viewport behavior.

# 0.34.0 • Watch directory fallback after empty Multi-Link result

- Preserve the standard 0.32.0 handshake and original directory request before sending any filter. If overnight sleep, monitoring and snapshot files have not all been imported/recognized, try documented pending-upload (3) and unfiltered (0) catalogs, each bounded and read in the current session. Never discard an earlier successful import because a later catalog is empty.
- Explicit active watch recovery tries pending (3), default (1), then unfiltered (0) views; if all yield no supported entries, try one new ordinary session with the untouched original directory selector. Stop on fatal protocol, integrity, authentication or link errors. An explicit pre-transfer directory not-ready/not-readable/not-found response allows trying the next view. No fabricated sync completion, uploads, flags, deletions or changes to the bond.
- Import within each current catalog before selecting another; repeated identical references within one job are processed once. Keep 0.33.0 recent-wellness rereads and complete FIT validation and digest deduplication.
- Directly beneath watch sync status, display bounded **Watch directory attempts** with helper version, session, filter/ACK, byte length, non-reserved entry count, FIT count, supported count and aggregate non-FIT type pairs. Distinguish zero bytes, reserved-only, unrecognized types and rejected requests. Previously unknown FIT subtypes are still listed in the detailed catalog; no raw payload, personal measurement data, full addresses or PINs in diagnostic rows.
- Simulated regression tests cover an original working catalog followed by empty filtered catalogs, pending-upload health recovery, explicit directory refusal, non-FIT/unknown FIT type counts, active-to-standard recovery and stable UI. Physical success remains unverified. GPSMAP-specific protocol, pairing and scroll behavior are unchanged.

# 0.33.0 • Overnight health and Health Snapshot synchronization

- Prefer Health Snapshot and wellness files (monitoring, sleep, metrics, HRV) before activities. Continue importing other entries after explicit file-not-found/not-readable/not-ready responses; retain strict integrity/size bounds and stop on protocol, authentication, CRC or link failures.
- Recheck wellness files dated within the last three days despite unchanged catalog metadata. Allow a valid wellness file to grow between catalog and transfer; validate actual response size, CRC and complete FIT. A confirmed revision of the same logical file takes precedence for overlapping daily readings, with historical originals retained. Exact duplicates remain deduplicated.
- Rename the one-off active-session recovery action **Sync health data (active session)**. It requests all files, re-reads older wellness and snapshot files and no longer requires optional file-type metadata before reading the watch catalog. No change to GPSMAP active-session metadata requirements or pairing.
- Display watch catalog counts by subtype, imported/known/rejected counts and the full-catalog request result, including unknown FIT subtypes. Differentiate absent files from rejected files; snapshots may also be encoded as activities. No raw health samples, full addresses or PINs in diagnostics.

# 0.32.0 • Watch sync recovery and organized Devices

- Devices now lists Watches, Blood pressure devices, Scales and Handheld GPS in that order, each with USB before Bluetooth. Direct scale USB/Bluetooth/Wi-Fi sync remains unavailable. Existing local report navigation and all GPSMAP GPX actions remain.
- Keep a stable incremental Devices list model rather than resetting it at each poll. Preserve the visible diagnostic row and offset through status changes; defer visual updates during a drag or flick. No automatic navigation to the top during Bluetooth diagnostics.
- Separate paired watch/BPM FIT requests from GPSMAP and scale identities in both the UI and helper; old GPSMAP auto-sync selections are ignored/cleared when detected. Show queued/running state, last sync stage and file/activity counts. Avoid stale GPSMAP status in the watch section.
- A generic explicit pre-transfer file rejection now records the failed FIT and continues to the next catalog entry. Integrity, protocol, authentication and link failures still stop the session. Empty catalogs no longer report an unqualified successful import.
- New explicit watch recovery action starts the active Garmin session, requests the all-files filter and downloads supported FITs with original CRC/size validation and deduplication. Standard watch sync still uses its existing handshake. This is experimental and may answer a legitimate device clock request; no file upload/delete/archive or fake sync-complete.
- Simulated regression coverage for two GPS identities, request exclusion, empty/rejected files, recovery import, group order, stable diagnostic rows and scroll offset. Physical Garmin Instinct 2S Solar and native Lomiri layout still require testing.

# 0.31.0 • Live discovery-to-track import

- New **Discover and import recorded tracks** action allows explicit selection of a cached bonded GPSMAP even before an advertisement arrives. Wait for up to the 90-second discovery window for that exact selected identity, without trying a different same-name identity. Alternatively explicitly select a newly discovered unpaired GPSMAP to pair and import in the same workflow. Pair-only discovery is unchanged, and no existing bond is removed or repeated.
- Start Garmin sync and FIT-to-GPX conversion immediately after the selected identity is available/paired. Keep the private discovery client alive through the whole operation, release its scan session after a freshly verified connected/services-resolved link and before GATT access, revalidate the link, and avoid a second scan or manual reconnect gap. If the pairing identity changes, refresh the list rather than transferring from a replacement device. Only explicit track imports download user files; no native GPX/route/waypoint transfer claimed.
- Record selected address suffix, catalog bytes and aggregate file type/count/readability metadata for GPSMAP FIT imports. Distinguish no compatible activities, unavailable selected identity, and connection failures. Original USB GPX and watch workflows unchanged. Hardware import and companion pairing completion remain unverified.

# 0.30.0 • Live GPSMAP discovery and pairing of separate Bluetooth identities

- Discover and pair GPSMAP scans LE for up to 90 seconds, displays recently observed GPSMAP entries including unpaired devices, keeps the scan active through explicit pairing selection, and lists same-name entries by distinct adapter/address-derived IDs and address suffix. No bystander details published. Repeat discovery to pair another identity.
- Pair uses BlueZ Device1.Pair asynchronously on the explicitly selected, revalidated live device via the private discovery client. Uses the system default agent for matching PIN or confirmation; does not collect/store PINs, register a default agent, set trust, remove bonds or auto-pair. Only fresh unpaired unblocked entries from the active scan can be selected. Pair reply and actual paired/bonded state are checked; stale selection never redirects to a different device. Bounded timeout cancels only the helper's pending pairing; existing pairing is reused, not repeated.
- Pairing is distinct from Garmin application setup. The previous RX/TX, legacy, active-catalog and GPX paths are unchanged and individually selectable per bonded GPSMAP identity. Actual multi-identity Garmin companion setup and GPX transfer are not verified; no claim that both addresses belong to one physical device or need simultaneous links.

# 0.29.0 • Scan-assisted GPSMAP Bluetooth connection

- When the selected, still-bonded GPSMAP has no connection, request a temporary LE-only discovery session through an independent D-Bus client. Allow up to eight seconds to observe a fresh target-specific discovery-property update and keep the scan session during the one asynchronous Connect and service discovery. Never request pair, remove, trust, or change bearer. Stop/release only our own scan session before Garmin communication. Other Garmin models and already-connected devices do not scan.
- Show a fresh GPSMAP discovery update, optional RSSI, scan status and recognized BlueZ failure reasons. Report 'unclassified' for unknown controller text and never store the raw error message, advertisements or other devices' data. No observed update is inconclusive; still allow one normal connection attempt. If the LE discovery request fails, report it and fall back to the existing single connection attempt.
- Revalidate the bond after scanning and the link after releasing discovery. No new Garmin protocol changes. Bluetooth pairing completion and file transfer remain hardware-unverified; USB GPX is unchanged.

# 0.28.0 • BlueZ asynchronous link recovery

- Replace 18-second blocking BlueZ Connect with one nonblocking request and separate bounded polling of the real paired, device identity, connected and service-resolved properties. Keep heartbeats active and allow 60 seconds for the radio link, then 30 seconds for discovery. A reply timeout or existing connection-in-progress is not by itself a link failure. Explicit rejection or authentication failure still stops the operation.
- Add an explicit **Connect GPSMAP (keep connected)** action that opens and verifies only the OS-level link, leaves it connected on success and allows starting Garmin sync separately. The user can disconnect in system Bluetooth settings.
- Report link, discovery and reply status, elapsed time and property-read errors. Retain the prior cleanup behavior for helper-owned temporary connections, never disconnect an already-connected or externally connecting device.
- Simulated regression tests cover delayed link after NoReply, timeout, service failure, external connection, authentication rejection and device identity mismatch. No new Garmin protocol changes or claimed physical pairing fix.

# 0.27.0 • Active GPSMAP companion sync startup

- Explicit **Start Garmin sync and inspect files** initiates documented SYSTEM_EVENT SYNC_READY (5030, event 8/value 0), retries the older one-byte layout only on explicit length rejection, acknowledges Synchronization (5037), optionally requests legacy GDI Core synchronization (5043), and requests the no-filter directory (5007). Holds the session for 30 seconds after the catalog response.
- Active setup uses the documented neutral phone DEVICE_INFORMATION reserved fields with independent openExpress identity; answers valid explicit phone-time requests with device-local current time, offset and DST transitions. No account impersonation, credential fabrication, notification subscription, settings update, archive, file upload or sync-complete.
- Show each new response status, synchronization-event receipt, catalog byte count and file type metadata. GPSMAP recorded-FIT-to-GPX action now uses the same active initialization. Other Garmin and USB operations retain existing paths.
- Regression tests cover the active sequence, fallback framing, response ACKs, clock response and authentication rejection. Actual pairing-screen completion and Bluetooth FIT/GPX transfer remain unverified.

# 0.26.0 • GPSMAP companion-session observation and catalog diagnostics

- Separate 60-second companion observation keeps the verified Multi-Link session subscribed and checks the BlueZ connection/bond, reporting received and unsupported message IDs and last response status. No authentication bypass, settings updates, fake sync-complete or user file downloads.
- Read-only Garmin directory catalog inspection requests only index 0 and reports aggregate type/subtype counts and the advertised readable/unencrypted flags; no filenames, GPS positions, timestamps, account credentials or individual file contents are reported.
- Show bounded safe file-type description labels, not raw payloads. Improved running-state text, localization and regression coverage for late authentication, link loss, quiet observation, file catalog and UI.
- Existing USB GPX and experimental recorded FIT to GPX remain unchanged. Actual pairing-screen completion and Bluetooth GPX remain unverified.

# 0.25.0 • GPSMAP write-without-response transport compatibility

- Select BlueZ type=command for command-only channels; retain type=request wherever acknowledged write is advertised. Registration and data use the selected modes independently. Pace unacknowledged writes briefly; retain protocol-level registration response, download size/CRC and timeout checks.
- Handshake details show both data and registration write modes. The regression fixture reproduces the observed characteristics and verifies RX, TX, legacy, automatic selection, preservation of request mode, and rejection of invalid pairs.
- No new application authentication handling or original GPX transfer protocol. Physical confirmation of the corrected handshake remains pending.

# 0.24.0 • GPSMAP Garmin BLE handshake diagnostics

- GPSMAP-specific Multi-Link registration routing through a writable notification characteristic where available; separate TX and legacy tests.
- Read-only handshake tests expose the stage, registration status, message IDs, protocol version, and file-type response; capability check lists characteristic UUIDs and flags. No file downloads or authentication bypass in the probes.
- Simulated control-channel, handshake, timeout, authentication rejection and UI tests.

# 0.23.0 • Experimental GPSMAP Bluetooth GPX imports

- Recognize bonded GPSMAP handhelds in BlueZ and list profile capabilities.
- Explicit original GPX download using the standard OBEX FTP protocol when advertised by the selected device; validate and preserve raw bytes.
- Independent experimental recorded FIT activity → GPX conversion using the existing Garmin legacy GFDI BLE transport, preserving recorded positions, timestamps and available elevation. No original route/waypoint reconstruction from FIT.
- Read-only operations, bounded requests and transfers, no automatic GPX sync, restart handling and separate English/German progress UI. USB transfer remains unchanged.
- GPSMAP 66i Bluetooth protocol compatibility is unverified. No Garmin Explore emulation, ANT+ or Bluetooth upload. See GPX-BLUETOOTH.md.

# 0.22.0 • Garmin GPSMAP 66i and GPX USB transfer

- GPSMAP device model/firmware detection and read-only FIT import from Garmin/Activities.
- GPX download from verified Garmin/GPX directories, including archived tracks, and selected staged GPX upload to a verified GPSMAP 66i.
- English/German Devices controls, explicit upload confirmation, local file staging and outcome counts, non-overwriting transfers, validation and disconnect/restart handling.
- Explicit manual read-write mount option; default FIT and GPX download mounts remain read-only.
- New GPX regression tests and dedicated setup notes. No physical handheld testing yet; no Bluetooth GPX, maps, inReach or cloud sync.

# 0.21.0 • Offline PDF health report export

- Export daily, weekly, monthly and annual health reports directly from Daily Health and Statistics, including the selected period, recorded values, vector graphs, missing-data gaps and available manual and imported health measurements.
- A4 portrait documents in English or German, standardized metric units, observed sleep timelines, paired pressure charts, discrete categories and monthly trends, with summary values and page numbers. Period reports include aggregated imported workouts, not GPS/location data.
- Independent Python standard-library PDF helper saves private files to Downloads/openExpress-UT/HealthReports with unique filenames, explicit request queue and visible success/error feedback. No Garmin connection, new packages, internet or cloud upload required.
- Existing report aggregation and original recording dates preserved. Added report rendering, queue, expiry/restart, file collision, symlink, localization, no-data and all-period UI action regressions. Real phone launch and file-manager opening still need physical-device testing.

# 0.20.0 • Manual blood pressure, pulse and weight

- Native manual measurement screens from Health, selected Calendar dates, Daily Health, and blood pressure/scale pages. Record original local date/time; enter paired blood pressure with optional pulse, standalone pulse, or metric weight. Edit or delete personal entries without modifying imported originals.
- Private SQLite storage with additive schema migration, exact duplicate rejection, version-checked edits/deletions and format/encoding validation.
- Integrate manual entries into daily charts, calendar markers and weekly/monthly/yearly graphs, including manual-only dates. Preserve imported source selection and deduplication rules; distinguish standalone, paired and watch pulse.
- Weight reports use latest daily reading; pressure and standalone pulse use daily means; yearly charts use monthly means of daily values. Missing dates stay blank. No cloud or new runtime dependencies.
- Added persistence, validation, calendar, aggregation, import coexistence and UI-routing tests. Native physical-phone rendering and input method still require testing.

# 0.19.0 • Garmin Index BPM blood pressure

- Separate Garmin Index BPM screen and local private BloodPressure inbox for English Garmin Connect CSV exports and validated public FIT type 14 / message 51 files. Optional manual Date/Time/Systolic/Diastolic/Pulse CSV import for standalone readings without an account.
- Daily Health: paired systolic/diastolic chart on one mmHg axis with original measurement times, observed ranges and readings; monitor pulse separately graphed when available.
- Calendar: distinct blood pressure marker, latest paired reading and pulse preview, BP-only days in daily health navigation. Weekly/monthly graphs use daily means of paired measurements. Annual graphs use monthly means of daily means, with equal day weighting and gaps for unavailable days/months.
- Separate source inclusion and private cache; file-local profile safety, exact-copy deduplication, complete pairs only, conflicting pulse at identical pair/time omitted. No carried-forward values, medical interpretation, pressure category classification or inferred pulse.
- Experimental legacy GFDI Bluetooth type-14 support with separate import counts and local routing. Physical device compatibility and real monitor exports not yet tested; no direct local Wi-Fi, no cloud credentials/uploads, and no new runtime dependencies.
- Added parser, profile, timestamp, duplicate, aggregation, calendar, dual-series Canvas and simulated Bluetooth transfer regressions. Scale, watch, activity and previous statistics retained.

# 0.18.0 • Integrated scale health and trends

- Integrate weight, BMI, body fat, body water, muscle mass and bone mass into Daily Health with original recording times, observed range, count and discrete intraday charts.
- Calendar scale marker, count and latest daily measurements preview; include scale-only dates in the Health list and calendar navigation.
- Weekly/monthly graphs use each day's latest recorded measurement per metric. Annual charts display monthly means of those daily values, monthly range whiskers, recorded-day coverage, first-to-last change and equally day-weighted annual summaries.
- Persistent, content-ID-bound source/profile inclusion; one identified source selected automatically if unambiguous and warning-free; multiple profiles/reports require explicit selection. Changed exports require reselection. Exact file copies and compatible overlapping timestamps deduplicated; conflicting fields omitted and counted. No extrapolation or mass/percentage sums.
- Private scale cache for unchanged local reports, with stale/deleted files removed from active views. Existing watch imports, activities, calendar and statistics remain intact.
- Synthetic integration tests for CSV/FIT, profile selection, duplicates, replacement/removal, conflicts, timezone/DST, leap year, periods, calendar and graph routing. Direct Wi-Fi synchronization and physical hardware testing remain outstanding; no new cloud calls or dependencies.

# 0.17.0 • Local scale report viewing

- Garmin Index / Index S2 entry in Devices and Scale measurements in Health, explicitly distinguishing file import from direct Wi-Fi synchronization (not implemented).
- Local English Garmin Weight CSV import and CRC-validated weight FIT type 9 / message 30 decoding: weight, BMI, fat, hydration, muscle and bone mass when recorded. Original measurement times retained; no inferred values.
- Separate source/file-local profile histories and graphical 7/30/365-day trends, ending on the latest measurement date. Unassigned user readings not merged. Existing watch calendar/statistics unchanged.
- No new network connection, credentials, background service or runtime dependencies. CSV export from Garmin Connect is optional and requires Garmin Connect; no direct scale-to-phone transfer verified.
- Synthetic FIT/CSV, units, dates, duplicates, profile separation and private file-scope tests. Real scale hardware, actual downloaded reports and phone rendering not tested.

# 0.16.0 • Training readiness

- Dedicated training-readiness card in Training & Recovery, separate from training status, load and recovery.
- Decode dated watch-reported scores 1–100 from community-documented FIT message 369, field 0. Missing/zero/out-of-range scores remain unavailable. Level is labeled using Garmin's documented score bands, not the undocumented enum.
- Daily latest value and original date/time, 30-day history and intraday graph when multiple actual updates exist. Weekly/monthly latest daily scores and period summary. Annual monthly mean and range of latest recorded daily scores; no missing-day carry-forward or averaging of unequal month means.
- Cache rebuilt on scan from original files; readiness-only metrics files are recognized by existing sync helpers. Training readiness is not calculated from other health values. No additional dependencies or cloud access.
- Added parser, scale, timestamp, duplicate, cache, simulated synchronization and chart regressions. Real watch export and on-phone rendering remain unverified.

# 0.15.0 • Training status, training load and recovery

- Dedicated Training & Recovery section in daily health and weekly/monthly/yearly statistics. Acute, 7-day and chronic load stay separate; no sum of rolling scores. Numeric trends use actual latest recorded values per day/month.
- Daily latest values carry original dates/times, 30-day history, and recovery intraday chart when multiple readings exist. No live recovery-time prediction. Zero recorded recovery/load is valid; missing dates remain gaps.
- Training status colored timelines and annual stacked recorded-day counts, with codes and asterisk for provisional community labels. Unknown codes remain unknown; absent codes never infer paused status.
- Read timestamped training records from existing metrics, wellness and workout FITs. Verify supported dated values before importing training-only metrics files. Prefer dedicated records over same-time auxiliary values; preserve activity list/creation sorting and add actual measurement dates to calendar.
- Updated helper and package, rebuilt local cache from original FITs. No new runtime dependencies, cloud uploads or proprietary calculations.
- Added parser, cache, source precedence, recovery-zero, simulated Bluetooth and graphical regression tests. Physical watch field availability and on-device rendering remain unverified.

# 0.14.0 • Daily respiration and blood oxygen

- Dedicated Respiration & Blood Oxygen section at the top of daily health and in Week, Month and Year statistics, with separate breathing rate and SpO₂ charts, explicit missing-data rows and localized units.
- Daily clock graphs show mean, observed range, latest value/time and sample count. Periods show recorded-day coverage, equally day-weighted means, the range of daily means, count and observed sample extrema. Annual charts display January–December monthly means and daily-mean ranges.
- Harden the existing public FIT respiration and SpO₂ sample decoders against non-absolute timestamps. Invalid and motion/off-wrist readings remain missing; duplicate timestamps are merged. Preserve Health Snapshot/workout isolation and local date grouping.
- Existing FIT files reprocessed during the first scan. No new dependencies, sync transport changes or cloud access.
- Added parser, period statistics, cache, simulated sync and chart tests. Actual watch export availability and phone runtime rendering remain unverified.

# 0.13.0 • VO₂ max and fitness age

- Daily Health displays the latest recorded fitness estimates with their actual measurement date and a 30-day trend; historical earlier readings are labelled.
- Weekly and monthly trends show the last actual reading per day; annual trends show the last per month, with the period's latest reading date and change. Missing dates stay blank.
- Decode dated max_met_data FIT message 229 (public VO₂ field, community-documented fitness-age extension), including embedded activity records. General and cycling VO₂ max are separate. No inferred fitness age or new health estimates.
- Fitness dates are indexed in the calendar and existing FITs are reprocessed after upgrading; no new dependencies or cloud requests.
- Added parser, history, aggregate, cache and graphical regression checks. Physical watch field availability and on-device rendering remain unverified.

# 0.12.0 • Active and resting calorie breakdown

- Dedicated Calories Burned section in Daily Health and weekly, monthly and yearly statistics: total, active and resting kcal charts with totals, daily means and coverage.
- Resting kcal from compatible same-day and same-timestamp monitoring total/active calorie pairs, grouped by activity type. Partial matches are marked, with matched total and active amounts; independent period sums are never subtracted.
- Read-only support for locally imported TrueUp message 198 snapshots (direct resting kcal and compatible same-snapshot calculations). Do not combine duplicated monitoring and snapshot totals. No Garmin account, TrueUp sync, new file requests or watch writes.
- Distinguish watch-recorded and calculated values/days, keep missing values blank, avoid metabolic-rate or personal-data estimates, and exclude workout calories from daily totals.
- Cache automatically rebuilds on scan; existing raw recordings/settings preserved. Added regression tests for mismatched times/types, reset/invalid values, duplicate files, direct/derived snapshots, source selection, period sums and calendar boundaries. Physical watch readings still need comparison.

# 0.11.0 • Walking distance and estimated floors

- Daily walking distance from walking-tagged FIT monitoring records (full and compressed cumulative distance); km/mi setting respected. Excludes running, cycling, unclassified activity and separate workout distance.
- Estimated floors climbed from community-documented daily total ascent field 35 (whole floors at 3 m per floor). Estimate and source ascent labelled separately from watch-recorded counters; exact Garmin floor credits are not claimed. Missing ascent stays unavailable.
- Daily graphs, weekly/monthly daily bars, monthly bars in annual statistics, period totals and daily means for both metrics. Floor period totals sum daily estimates instead of converting pooled vertical distance.
- Handles duplicate/overlapping FITs, timestamp and date boundaries, compressed distance wrap, partial data, corrections, repeated global ascent and zero versus missing readings. Cache automatically re-decodes old FITs on scan.
- No changes to sync, stored original FIT files, dependencies or cloud privacy. Synthetic tests and UI logic validated; side-by-side testing with the physical watch is still necessary.

# 0.10.0 • Daily activity tracking

- Daily health charts and recorded totals for steps, calories burned, active calories and intensity minutes, including moderate/vigorous breakdown.
- Daily bars and period sums in Week and Month; monthly sums and annual totals in Year. Daily means weight recorded days equally. Missing values stay missing, not zero.
- Decode monitoring per-type counters (walking/running steps, compressed counters, total/active kcal) and earned interval intensity credits. Vigorous minutes count double. Deduplicate overlapping files, preserve interval-end dates at midnight and flag ambiguous/reset counters. No resting-calorie estimates or workout double counting.
- Rebuild the local cache on scan; old FITs are reused without re-downloading. No changes to sync transport, privacy, or dependencies.
- Added tests for cumulative versus interval data, duplicates, resets/rollover, zero versus absent, irrelevant cycles, compressed timestamps, daylight saving, midnight/year boundaries and cache migration. Physical watch comparison remains pending.

# 0.9.0 • Annual statistics

- New Year period in Statistics with previous/next year, This year and twelve monthly graph bins.
- Annual activity totals, active days, sport breakdown and monthly activity, distance, duration and ascent bars. Missing and partial fields remain explicit.
- Monthly means and ranges of recorded daily health values across the selected year. Annual means weight recorded days equally, not unequal monthly means. Missing months remain gaps.
- Monthly stacked counts of watch-reported HRV status categories, with legend; status codes are never averaged.
- Full calendar boundaries, leap-year handling, original FIT creation dates and actual local health measurement dates, including overnight sleep assigned to its end date.
- Yearly data is read from the validated local cache one month at a time to bound raw-reading memory usage. No new dependencies or cloud requests.
- Added tests for annual date handling, aggregation, data coverage, cross-year sleep, month-by-month loading, annual navigation, and stacked chart rendering logic. Native on-device rendering still requires testing.

# 0.8.0 • Weekly and monthly statistics

- Statistics view from Home, Activities, Health and Calendar, with Monday-first calendar weeks, calendar months, historical navigation and current-period shortcut.
- Activity count, active days, known distance/time/ascent totals, daily bars and sport breakdown. Calendar-compatible FIT creation-date grouping, distinct from the existing Home weekly start-time summary.
- Daily health sample-mean trends and measured min/max ranges; resting heart rate, sleep-stage duration, sleep score, nightly/7-day HRV and categorical watch status. Day coverage is explicit; missing data is not estimated, partial activity metrics are labelled.
- Shared overlapping-file merge and cache validation; deduplicate records, retain phone-local dates/DST and original FITs. No change to cloud privacy or sync protocol, and no new runtime dependencies.
- Period aggregation, stale-cache checks, date boundaries, sleep end dates, duplicate samples, graphical drawing and return navigation have automated test coverage. On-device rendering remains unverified.

# 0.7.0 • Local calendar

- Dedicated monthly Calendar tab with Monday-first grid, previous/next month, Today, selected-day highlighting, and distinct color/shape indicators for activities, daily wellness and snapshots.
- Tap any date to inspect activity/snapshot counts and records or open its health charts. Return from details to the same calendar date.
- Calendar indexes deduplicated local records using original FIT creation dates and existing recording-date fallback; health records remain grouped by actual measurement day. Unknown dates are omitted from the calendar but remain in normal lists.
- English/German labels and dark/light themes. No cloud requests or new runtime dependencies.
- Automated calendar tests cover date boundaries, local time and DST, leap years, duplicate import/deletion, absent timestamps and selection/navigation. Native QML layout and device behavior still require on-phone testing.

# 0.6.1 • Original FIT dates

- Activity, recent activity and Health Snapshot lists use the FIT file_id.time_created timestamp (newest first), not phone filesystem or import dates. Titles reflect that timestamp in the phone's local time zone.
- Missing creation timestamps fall back to recorded FIT time; undated files sort last. Equal dates use a deterministic content-based tie break.
- Existing cache entries are rebuilt from original FITs. Weekly totals still use recording start and daily charts preserve measurement dates.
- No changes to original FIT files, device pairing, or sync protocols.

# 0.6.0 • Daily health history

- Offline daily graphs for heart rate, stress, Body Battery, oxygen saturation, respiration and HRV where recorded; resting heart rate and watch-reported HRV summary/status, baseline and seven-day nightly trend.
- Sleep timelines, recorded stage duration summaries and sleep score; nights indexed by end date. No estimated readings or invented timestamps.
- Bluetooth and USB (mass storage, MTP and GVfs) import daily monitoring, sleep, HRV and supported metrics FITs. Separate file counters; workouts and snapshots retain existing classification.
- Day index and decoded cache preserve original FITs and local history, deduplicate overlapping samples, respect phone-local date and DST. Wellness and snapshots cannot be exported through workout upload. No cloud requests or new dependencies.

# 0.5.0 • Local Health Snapshots

- Offline Health tab: dated recording list, heart rate, SpO2, respiration, stress, HRV readings and raw beat interval graphs when present, plus recorded RMSSD/SDRR and summary values.
- Recognize community-documented Garmin sport 60 and HSA FIT type 70. Bluetooth now downloads both activity and HSA directory entries with separate snapshot/workout totals and duplicate detection. USB mass storage also scans HSA.
- Reclassify existing imports automatically; snapshots do not appear in workout lists or weekly totals and cannot be exported via the Garmin Connect activity-upload flow. No cloud requests or new dependencies.
- Keep original FITs and missing data explicit. The new HSA parser, simulated BLE transfer, corruption checks, cache migration and privacy restrictions have regression coverage. Physical snapshot transfer and Lomiri rendering still require on-device validation.

# 0.4.4 • Activity sport names

- Displays watch-provided activity profile names and published FIT 21.223 sport and sub-sport names, in English and German where standardized.
- Distinguishes unknown sport codes from known sports rather than guessing; shows raw identifiers and profile name on each activity's detail page.
- Activity filters include all locally imported sport labels.
- Rebuilds stale summary cache entries automatically, retaining existing FIT files, trusted devices, sync history, and preferences.
- USB Mass Storage was confirmed working on the user's actual Ubuntu Touch phone in 0.4.3, with imported activities and sync progress. No USB helper changes in this release.
- The exact meaning of sport 60 on the user's device still requires its FIT metadata; local synthetic tests cover unknown code and profile-name recovery.

# 0.4.3 • USB Mass Storage support

- Detects Garmin USB interface class 08 and routes directly to a mounted-filesystem read-only importer, bypassing libmtp.
- Identifies Garmin-backed volumes using sysfs and kernel mountinfo; matches only the connected watch, not unrelated drives or guessed mount paths.
- Reuses existing mounts, attempts a read-only UDisks mount when supported, and provides an explicitly authorized FAT/exFAT manual mount/unmount script for Ubuntu Touch ports without UDisks.
- Supports Garmin/Activity, Primary/Garmin/Activity and root Activity folder layouts. Retains FIT validation and local deduplication.
- Adds mass-storage mounting/reading diagnostics and specific MTP failure codes; logs actual safe diagnostic error messages.
- Mass storage requires a working kernel block device and OS mount support; physical Garmin/Ubuntu Touch testing is still pending.

# 0.4.2 • User-local dependencies

- Automatically detects, fetches and probes missing libmtp and Bluetooth Python dependencies from authenticated Ubuntu 24.04 repositories on the target device.
- Uses isolated APT metadata and extracts package contents into the app's local helper directory; no system upgrades, mount changes or maintainer scripts.
- Reuses working system libraries and previously installed local libraries. Configures per-service paths automatically and provides offline/check modes.
- Reports missing direct MTP library or 32-bit limitation explicitly in Devices.
- Adds dependency provisioning and package identity regression tests.
- The release includes the installer, not offline copies of architecture-specific Ubuntu packages. Live repository acquisition and physical watch sync remain unverified.

# 0.4.1 • Packaging hotfix

- Correct Click data archive member paths to start with `./`.
- Generate the installed-size field in the packaged manifest and control file.
- Add an archive-format regression test, direct phone installation script, and ADB fallback for systems without pkcon.
- No changes to Bluetooth protocol support; physical installation and watch interoperability remain unverified.

# 0.4.0 • Experimental Bluetooth preview

- Separate BlueZ BLE helper with OS-managed bonding, paired-device selection, on-demand read-only FIT sync and optional 15-minute automatic attempts.
- Legacy GFDI framing, direct/ordinary Multi-Link transport, validated file directory and CRC-checked chunks; local activity imports are atomic and deduplicated.
- New bilingual Bluetooth status, sync, verify and auto-sync controls; explicit selected-FIT export to Downloads and a browser link for manual Garmin Connect uploads.
- Modern FileAccess, reliable Multi-Link, proprietary authentication and automatic Garmin cloud upload remain unsupported. No physical device testing performed.
- Added protocol and importer simulation tests; USB workflow and package ID retained.

# 0.3.0 • Ubuntu Touch preview

- New Lomiri dashboard, weekly totals, sport filters, activity detail pages, device and settings pages. English and German, light and dark palettes, metric and imperial units.
- Shared SQLite cache, persistent device history, per-file checkpoints, manual verification and opt-in automatic USB import.
- Detect ambiguous USB mounts and multiple Garmin devices. Use a 25-second heartbeat threshold and a three-minute inactivity watchdog.
- Read loose and nested files together. Filter FIT types and report rejected imports separately.
- Check mandatory dependencies independently of optional libmtp support. Update the Ubuntu Touch policy version.
- Existing 0.2.0 data directory retained. Upgrade the separate helper before attaching a watch.

Preview limitations include device-dependent USB permissions and unverified physical installation. No watch writes, Bluetooth, maps, file export, account services or cloud sync.
