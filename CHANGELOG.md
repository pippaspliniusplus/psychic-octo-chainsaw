# 0.43.0 · Activity-link sync, ExploreSync history and additional Firstbeat mappings

The 30 December 2026 12:00 CET diagnostic from 0.42.0 confirms active Bluetooth imports 93 unique files (3 snapshots, 86 wellness, 4 metrics), with no ordinary activity. Device XML declares activity and summary data types, and the device-originated 5037 mask indicates activity summaries (bit 21), not ordinary activities (bit 5). A declaration or flag is not an available file. USB still recognizes the three historical hiking summaries. Do not write a guessed 5037 synchronization bitmask: the community implementation marks that message as device-to-host only.

- **Sync activities on this connection:** explicit manual action, legacy system foreground event 6, documented Core SyncRequest field 1 (`use_this_connection=true`), then sync-ready event 8. Read pending/default/unfiltered activity catalogs and accept watch-originated FILE_AVAILABLE (5009) events independently of the directory, including announced readable, unencrypted FIT 4/20/33 files. Observe for up to 60 seconds after catalog checks if no new recording arrived. Classify FIT contents, not filenames or directory subtype alone. Unique activity/snapshot counts and notification dispositions are reported separately from normal health sync.
- **Recover activity summaries (ExploreSync):** independent GDI Smart service 22, explicitly request a full read using a private per-installation application identity, not Garmin Connect credentials. Follow activity-only line digests and bounded, paginated point/summary/stat/sport reads. Ignore tracks, routes, waypoints, deleted references, and active recordings. Require valid first/last recorded point timestamps, sport, and actual timer duration; keep only available reported totals. The local generated summary FIT is marked as a derived ExploreSync summary (development manufacturer/product marker, prefixed filename). No route, time-series, guessed start time, or original FIT is fabricated. Identical generated files are deduplicated; native summaries and derived summaries without proven same-device identity remain separate, so overlapping activity counts are possible. Up to 128 distinct lines, 128 pages per line, 1024 total pages and 64 MiB of GDI service content; four-minute session deadline. No remote file write/delete/archive commands, no activity deletion reconciliation. A watch can decline or ignore the service, and an empty catalog does not prove history is absent.
- **Additional Firstbeat archive mappings:** user metrics (79) activity-score code, timezone offset, sport code; physiological metrics (140) MET-max minutes, average temperature, humidity raw stored value, primary benefit code, 5/10 km, half and full marathon prediction seconds; daily sleep (384) actual start/end timezone offsets. The actual 0.42.0 diagnostic includes 79 fields 5 and 23 and 384 fields 10 and 12 with matching definitions. Other fields are decoded only if they occur with the exact documented size and base type. No inferred physiological units for 383, 385, 386, 391 or undocumented respiration/VO2 scaling; retain the raw local FIT structural inspection. No historical health samples are synthesized or substituted.
- Diagnostics (additive schema 5) independently save the new action status, message IDs/type counts, notification dispositions, ExploreSync numeric service statuses/method counts, page/line counts and accepted/failed summaries. No coordinates, raw data, UUIDs, workout names, FIT sample times/values or account identifiers. The normal USB, BLE health, GPX, and prior recovery actions remain unchanged.

**Phone test:** extract the complete 0.43.0 ZIP, run `bash install-phone.sh` as normal user (Click alone does not upgrade the helper). With USB unplugged, save a short real activity on the Instinct 2S Solar, then select **Sync activities on this connection** in Devices → Watches → Bluetooth. Wait until it finishes. Next choose **Recover activity summaries (ExploreSync)**, then export diagnostics, even if both actions return zero activities. Check Activities for original FITs and labelled derived summaries. The new paths are tested with simulated peers, native Qt 5 QML parsing and Click verification; real watch operation remains unverified. Garmin Connect acceptance of generated FIT summaries is not established.

Protocol references: [ExploreSync schema](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/GBProtobufGenerator/src/main/proto/garmin/gdi_explore_sync.proto), [ExploreSync handler](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/ExploreSyncHandler.java), [Core schema](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/GBProtobufGenerator/src/main/proto/garmin/gdi_core.proto), [community FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). Community interoperability evidence, not official Garmin support guarantees.

# 0.42.0 • Activity transfer test and additional Firstbeat inspection

Physical 0.41.0 reports (30 December 2026): active Bluetooth exposed 93 distinct files (3 snapshots, 86 wellness, 4 metrics), with no activity payload. The GDI-first sequence received a sync response and synchronization event, but six directory views contained only two reserved index records (32 bytes). USB Verify completed: 564 scanned, 361 recognized unique files, 203 exclusions, 0 failed or unrecognized; three type-20 hiking summaries remain the only confirmed exercise recordings on USB. This does not establish that the watch can expose these recordings over Bluetooth, nor that older files still exist on the watch.

- **Test activity transfer / recover history** is a separate manual, read-only action. Start with the proven active SYSTEM_EVENT session, query types after each of the 3/1/0 selectors, prefer real recorded activity references (types 4, 20, 33), validate and deduplicate content. A type-4 candidate may be a Health Snapshot; it remains a snapshot, not an exercise. When no activity is found, open a fresh session and wait up to 15 seconds for the watch to initiate synchronization, then query the same catalogs if it does. The application stores these results separately from ordinary sync and legacy history results. Distinct recorded activities are counted as within the last 24 hours, older, or time unknown based on the validated FIT session start time. The 24-hour bucket is not proof that a particular test recording was retrieved.
- The legacy read-only virtual Device XML index 0xfffd is requested after the active catalogs in this explicit test. Bounded XML is parsed for allowlisted file capabilities, never saved as raw XML or exported. An unavailable or malformed XML response does not erase accepted FITs. Device XML declarations are capabilities, not proof that any files exist. Authentication failures are not bypassed.
- Remaining advertised pairs: 128/38 scorecard, 128/41 change log, 255/245 shutdown reports, 255/247 ULF logs, 255/248 KPI logs. They were advertised, not present in the tested catalogs. On explicit full Verify, valid type-38/41 FITs with non-activity payloads may be retained privately as auxiliary data. No non-FIT diagnostic logs are downloaded. The diagnostic export displays numeric pairs, specific allowlisted labels/categories and maximum number of matching entries in any catalog (not summed duplicate views). Sync message 5037 is decoded only for the documented 4/8-byte flags structure; it now reports flags 5 (activities) and 21 (activity summaries) independently of file subtype numbers. Missing/invalid flags remain undecoded.
- **Additional Firstbeat archive fields:** type 79 heart-rate extrema, monthly load (raw), starting Body Battery, running/cycling maximum distance, stamina potential, recovery minutes and sleep need; type 140 additional heart rates, ending Body Battery/stamina, performance condition (raw), recorded energy expenditure rate/total, average altitude, duration/distance, ascent time/elevation and average power; type 384 previous sleep-end Body Battery, awake duration, sleep component scores and pressure (raw); type 282 altitude storage value with unknown unit. These mappings are community-documented, not official Garmin medical/metric specifications. Exact field sizes/base types, invalid sentinels, signed values, scales, and reasonable percent/duration limits are checked. Fields that are absent, ambiguous, or not documented remain unknown. The reported messages 383, 385, 386 and 391 have layouts but no verified field meanings in the pinned community profile; retain their original FIT and raw structural inspection, not invented health values. No derived daily health samples or double counting.
- Diagnostic schema 5 preserves prior data plus activity test, bounded 5037 flag summaries, Device XML allowlisted capabilities and type evidence. No patient values, sample timestamps, private labels, paths, filenames, hashes or device identifiers are exposed.

**Test on phone:** extract the complete 0.42.0 ZIP, run `bash install-phone.sh` as the normal user. The Click alone does not replace the Bluetooth helper. Unplug USB; save a short real walk on the watch (not a Health Snapshot). In Devices → Watches → Bluetooth select **Test activity transfer / recover history**. If the stage is waiting for watch sync, initiate sync from the watch if that menu is available. Export diagnostics after completion. If no activities appear, leave watch history intact and continue using USB for the three confirmed summaries. No hardware was available for release testing.

References: [pinned community FileType table](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/FileType.java), [SynchronizationMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/SynchronizationMessage.java), [community FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). These are independent interoperability references, not official Garmin support guarantees.


# 0.41.0 • Alternate legacy activity recovery and documented FIT metrics

- Separate manual GDI-first legacy recovery, alternate supported registration channels, read-only catalogs and activity-candidate transfer. Preserve normal watch health sync and modern FileAccess.
- Export advertised file-type descriptors and per-view response shape, registration attempts and unique accepted FIT counts across USB and Bluetooth (no private hashes or samples).
- Decode community-documented race predictions, acclimatization raw altitude fields, backup recovery/threshold estimates, training effect, sleep summaries and HRV arrays when exact field types match. No automatic backup-to-health import or inferred array dates/unknown units.
- Local supplementary FIT inspector shows typed coverage, timestamp ranges, active/elapsed cumulative totals and original unscaled fields.
- Regression tests cover alternate session ordering, mode selection, privacy, deduplication, backup field validity and documented metric mappings. Physical watch validation remains required.

# 0.40.0 • Historical Bluetooth FileAccess and supplemental metric profiles

- Add manual, bounded, read-only FileAccess historical recovery with paged catalogs, explicit activity/multisport/summary types, reliable Multi-Link download, decompression, validation, and deduplication.
- Keep existing legacy health sync and USB Verify path; prioritize supplemental backups over device logs during full Bluetooth verification.
- Show typed, unscaled field definitions and matching Instinct 2S metric structures locally; never guess physiological units or metric names.
- Export separate privacy-filtered historical catalog and transfer results in diagnostic schema 3.
- Add simulated modern peer/MLR regression tests and keep native Qt 5 QML startup test.
- Physical FileAccess capability and transfer on Instinct 2S Solar remain unconfirmed.

# 0.39.2 • USB Verify request lifecycle and database-write fix

- Preserve manual sync/Verify requests through a brief enumeration gap; never redirect to another USB attachment. Do not lose one to a GPX operation. Claim and set active status atomically.
- Persist requested, started, and finished timestamps, phase and safe failure details independently of the most recent completed import. A completed zero-new-file Verify updates the completion time; a failed Verify preserves the earlier report. Detect failed child exits and exits without a committed result, and recover interrupted attempts when the helper restarts.
- Scope the 16 MiB FIT download limit to payload transfer so an existing SQLite health database larger than 16 MiB can still receive import and progress updates. Retain the per-file transfer cap, read-only watch import, duplicate protection, and prior Bluetooth/health/GPX features.
- Display USB helper version and attempt status in Devices, and include sanitized attempt details in schema-2 diagnostics. Warn when the USB helper was not upgraded. The specific physical cause of the 0.39.1 failure remains unconfirmed; install the complete ZIP and retest.
- New USB lifecycle and large-database regression tests, with native Qt 5 QML parser startup test retained.

# 0.39.1 • Qt 5 startup hotfix

- User reported startup crash on 0.39.0. Native Qt 5.15 QQmlComponent reproduced the parse error at Main.qml line 742: Expected token `)'. The diagnostics card function declared the reserved parameter `short`. Rename it to `summaryText`.
- Add native Qt 5 syntax regression checks for all application QML files on supported build hosts, including the exact reserved-token failure case. Native parsing passes; Lomiri runtime and physical Bluetooth import still need confirmation.
- Keep the 0.39.0 synchronization, diagnostic and supplementary FIT behavior, existing database schema, imported files, and timestamps unchanged.

# 0.39.0 • Historical Bluetooth sync, supplemental FIT archive and diagnostics

- Physical 0.38.0 USB recovery: three recorded Hiking summaries (February/March 2025) found in Summary, 198 snapshots, 45 health files, 115 excluded/unrecognized references. Bluetooth link-connect failure observed; physical historical Bluetooth import is unverified.
- Include Summary/MltSport/Totals/Records in normal USB, local and MTP discovery. Retain read-only verification and strong hash deduplication. Hide summary duplicates only when one full recording has a matching positive device identity hash, session start, sport, compatible subtype, duration and distance; ambiguous files remain separate. Existing local FITs are reindexed.
- Explicit Instinct 2S Solar Bluetooth sync checks all legacy directory views in active and standard sessions. One retry of transient link failure before catalog reading, with targeted LE discovery; never re-pair, reset, change remote flags or delete. Opt-in automatic sync retains its previous catalog cadence. No modern FileAccess transfers claimed.
- Archive valid unmapped type-44 metrics in private FitArchive; preserve type-10 totals and type-29 personal records, supported type-72/74 backup structures. Known wellness parsing precedes archive classification. Display decoded cumulative totals separately and unscaled personal record/unknown field previews. Unknown units are not guessed; no new physiological claims or double-counted totals.
- Group expected exclusions, unrecognized valid files, genuine failures and archived supplemental files. Compact expandable catalog/details. Diagnostic JSON export from Devices or Settings with metadata only, bounded numeric field layouts and no personal file names, measurements, routes, sample timestamps, serials or addresses. No automatic upload.
- Synthetic recovery, retry, archive, totals, deduplication, export privacy and navigation regression tests, plus prior suites. Complete ZIP needed to update helper services; native Qt/Lomiri and hardware testing pending.

# 0.38.0 • Historical activity recovery and FIT diagnosis

- Physical 0.37.0 Instinct 2S Solar: active pending/default/all exposed three type-4 candidates, all known snapshots; no ordinary activity imports. Standard/original exposed no FIT entries; separate capability response did not advertise FileAccess. USB Verify: 5 new (3 snapshots and 2 health files), 238 known, 2 skipped, no new activities. User reports activities in watch History. USB and Pulse Ox import confirmed. No timestamp adjustment.
- USB normal discovery now includes named archive/history paths and readable FIT directories advertised by GarminDevice.xml; explicitly verifying also enumerates subdirectories of the identified Garmin storage, including previously omitted FIT locations. GVfs/libmtp support historical nested paths; direct MTP verification walks the Garmin object tree. Guard against symlinks, cross-device boundaries, cycles, and excessive enumeration. Existing USB checkpoint paths can be re-read after upgrade. Immutable content hashes prevent duplicate copies.
- USB results now classify known as well as added files, with per-folder counts, validated candidate details, and structured diagnoses for rejected payloads. Validate local checkpoint content instead of trusting file size alone.
- Legacy GFDI now selects activity summary (20) and multisport (33) candidates. Accept those file containers only when actual dated, timed activity sessions are present, excluding workout/course payloads and correctly routing snapshots. On Instinct 2S Solar explicit verification, inspect documented active pending/default/all and standard original/default/pending/all catalogs; do not skip activity references across selectors based solely on metadata. Unfiltered views can also inspect up to 32 references (32 MiB catalog-size budget) from the previously unselected types 58, 72 and 74. They are not assumed to be activities. An optional probe transfer error closes that stream without losing saved imports or preventing the independent standard session. Regular automatic sync does not probe these types.
- FIT rejection details show actual file type, size, integrity and message IDs without values, coordinates or timestamps. No unsupported payload is retained or uploaded. The physical skipped filenames GCT00509.fit and GCSN5639.fit remain unidentified until new diagnostic output is received.
- Index cache version advanced so existing local FITs are reclassified. Summary-file rows are identified as such; no invented track, time or health readings. Device grouping, GPS scroll behavior and existing health workflow preserved.
- Nine new synthetic history tests plus previous Python and JavaScript suites, with actual Click checksum verification; physical activity recovery remains pending. See HISTORY-RECOVERY.md.

# 0.37.0 • Diagnose health-only sync and inspect newer activity catalog

- Physical 0.36.0 screenshots: active/pending 1200 B, 75 entries, 74 FIT, 42 supported; active/all 1216 B, 76 entries, 75 FIT, 43 supported; both had 3 activity candidates but zero actual activities. The standard/original 32 B directory contained no ordinary entries. Last import: 2 new, 39 known, 2 rejected; the 3 candidates were known Health Snapshots, not ordinary activity recordings. Activities with All selected was empty. These observations do not establish which recordings are actually saved on the watch or whether a newer catalog exposes them.
- Check all three documented active legacy selectors when actual activities are absent even if health categories are present. Retain the proven pending-first health path, standard original check, validation, checkpoint rules and read-only safety.
- New explicit watch action **Inspect newer activity catalog** queries GDI Core FeatureCapabilities for FileAccess; if the extension is advertised, request a single bounded page (maximum 128 references) of FIT_TYPE_4 catalog metadata. Validate GDI chunk lengths, offsets, totals and ACKs; report response, status, candidate counts, unknown items and whether more pages exist. No file download, modern transport-pipe/MLR support, user identifiers, authentication bypass, remote writes or archive. Empty/refused/unanswered responses are inconclusive. The separate probe result never overwrites the last normal import.
- USB Mass Storage, GVfs, libmtp and local scans include the immediate Activity/PendingHD or Activities/PendingHD folder without arbitrary recursive scanning. Existing FIT validation, deduplication and read-only import apply. No files moved or deleted on the watch.
- Distinguish a health-only completion from a successful activity import. Empty Activities shows actionable watch-history, USB and newer-catalog guidance rather than a misleading filter result. Existing GPSMAP, BP, scale and other health workflows retained.
- New simulated tests cover health-only results, GDI capability/one-page response framing and chunk ACKs, missing or rejected capability, auth refusal, malformed catalogs, USB PendingHD, and UI actions. Physical Bluetooth activity recovery is NOT yet confirmed; modern catalog diagnostics are experimental.

# 0.36.0 • Instinct 2S Solar activity catalog recovery

- Physical 0.35.0 report: active sync listed 36 supported FIT references, including three type-4 activity/possible-snapshot candidates, all known; monitoring imported one new file, two health metrics files were rejected. A known type-4 reference is not proof of an ordinary activity: Health Snapshots may also be encoded as type 4. The screenshot does not establish whether the missing recording was ever listed by the watch.
- Keep the active pending-first health synchronization on the Instinct 2S Solar. Continue to the unfiltered active catalog even when all health categories have been found, then perform one independent ordinary session with the untouched original directory selector. This additional activity catalog check is no longer conditional on the active catalog being empty. Other watch models and USB, GPSMAP, blood pressure and scale workflows keep their previous protocol paths.
- On the tested model, separate automatic activity transfer checkpoints by session mode; do not reuse ambiguous older unscoped type-4 checkpoints. Re-read all available activity/possible-snapshot candidates during manual synchronization, even when metadata matches. Validate full FIT and use SHA-256 content deduplication; previously imported files, health cache, settings and bonds remain intact. Automatic repeats may use verified session-specific checkpoints.
- Show actual new and known activities separately from snapshots, catalog candidate counts, and per-catalog activity results. If neither view adds an activity, explicitly report this rather than suggesting that health-only success imported new recordings. A fatal error still stops the operation; already validated imports are retained.
- Simulated regression covers a known active candidate with a distinct standard activity using identical catalog metadata, manual re-read of changed bytes, automatic checkpoint reuse, snapshots encoded as type 4, active health preservation, and failed second pass. Hardware validation of the new dual-catalog path is pending. The additional session can lengthen synchronization.

# 0.35.0 • Instinct 2S Solar active synchronization default

- Physical 0.34.0 test on a paired Instinct 2S Solar completed Bluetooth sync at file-download · ml-tx, GFDI 150, active/pending filter accepted. It returned 304 bytes, 19 directory entries, 18 FIT entries, 14 supported entries and one non-FIT type 1/0. Previous standard attempts returned 32 bytes and zero ordinary entries. The user reported that it seemed to work; exact new/known/rejected totals and particular dates or sensor values were not visible in the screenshot.
- Use the exact same active initialization and pending-first catalog sequence as the successful 0.34.0 experiment for **Sync over Bluetooth**, **Verify all Bluetooth files** and previously enabled automatic sync on the Instinct 2S Solar only. Prefer the actual advertised model name over its alias. No protocol/authentication changes, no pairing reset, no writes/deletes/uploads/archive messages. Active sync can answer a legitimate device clock request, as before.
- Normal and automatic sync still reuse validated existing file checkpoints and re-read mutable recent wellness files; verify forces a read. No full health-history re-download at each automatic attempt. If the active catalogs expose no supported files, retry the original standard session once, unchanged from 0.34.0.
- Expose an explicit **Sync using standard session** compatibility action for the tested model. Other watches retain their normal standard path and explicit active health recovery option. GPSMAP, blood pressure devices and scale behavior are unchanged.
- Move the most recent Bluetooth import counts and health/snapshot/sleep file results above action buttons; correct the original-filter label when the runtime omits null properties. Maintain stable Devices rows and GPS diagnostics viewport behavior.
- Add simulated end-to-end regression for the observed 304-byte/19-entry catalog shape with synthetic valid sleep, monitoring and snapshot FITs, normal and verified repeated imports, model-specific default, explicit compatibility request and UI. Physical active-session success is confirmed for 0.34.0; the new default/automatic path and today's actual health charts remain to be tested on-device.

# 0.34.0 • Watch directory fallback after empty Multi-Link result

- Physical 0.33.0 screenshot shows a paired Instinct 2S Solar, directory-download · ml-tx, zero new/known/rejected files and no compatible FIT files returned. This indicates no supported entries reached the importer; it does not prove the device has no health data. Exact returned bytes and filter response were not visible.
- Preserve the standard 0.32.0 handshake and original directory request before sending any filter. If overnight sleep, monitoring and snapshot files have not all been imported/recognized, try documented pending-upload (3) and unfiltered (0) catalogs, each bounded and read in the current session. Never discard an earlier successful import because a later catalog is empty.
- Explicit active watch recovery tries pending (3), default (1), then unfiltered (0) views; if all yield no supported entries, try one new ordinary session with the untouched original directory selector. Stop on fatal protocol, integrity, authentication or link errors. An explicit pre-transfer directory not-ready/not-readable/not-found response allows trying the next view. No fabricated sync completion, uploads, flags, deletions or changes to the bond.
- Import within each current catalog before selecting another; repeated identical references within one job are processed once. Keep 0.33.0 recent-wellness rereads and complete FIT validation and digest deduplication.
- Directly beneath watch sync status, display bounded **Watch directory attempts** with helper version, session, filter/ACK, byte length, non-reserved entry count, FIT count, supported count and aggregate non-FIT type pairs. Distinguish zero bytes, reserved-only, unrecognized types and rejected requests. Previously unknown FIT subtypes are still listed in the detailed catalog; no raw payload, personal measurement data, full addresses or PINs in diagnostic rows.
- Simulated regression tests cover an original working catalog followed by empty filtered catalogs, pending-upload health recovery, explicit directory refusal, non-FIT/unknown FIT type counts, active-to-standard recovery and stable UI. Physical success remains unverified. GPSMAP-specific protocol, pairing and scroll behavior are unchanged.

# 0.33.0 • Overnight health and Health Snapshot synchronization

- Based on the report that Instinct 2S Solar now syncs with 0.32.0 but nightly health reports and Health Snapshots are missing. Normal watch synchronization keeps the existing handshake and explicitly requests an unfiltered available FIT catalog. If the optional filter is refused or unanswered, use the device's available catalog.
- Prefer Health Snapshot and wellness files (monitoring, sleep, metrics, HRV) before activities. Continue importing other entries after explicit file-not-found/not-readable/not-ready responses; retain strict integrity/size bounds and stop on protocol, authentication, CRC or link failures.
- Recheck wellness files dated within the last three days despite unchanged catalog metadata. Allow a valid wellness file to grow between catalog and transfer; validate actual response size, CRC and complete FIT. A confirmed revision of the same logical file takes precedence for overlapping daily readings, with historical originals retained. Exact duplicates remain deduplicated.
- Rename the one-off active-session recovery action **Sync health data (active session)**. It requests all files, re-reads older wellness and snapshot files and no longer requires optional file-type metadata before reading the watch catalog. No change to GPSMAP active-session metadata requirements or pairing.
- Display watch catalog counts by subtype, imported/known/rejected counts and the full-catalog request result, including unknown FIT subtypes. Differentiate absent files from rejected files; snapshots may also be encoded as activities. No raw health samples, full addresses or PINs in diagnostics.
- New end-to-end simulated tests cover overnight sleep on wake day, separate HSA and monitoring files, per-file rejection, unchanged metadata updates, and catalog UI. Physical Instinct 2S Solar verification still required. Install the complete ZIP to update both app and Bluetooth helper.

# 0.32.0 • Watch sync recovery and organized Devices

- Devices now lists Watches, Blood pressure devices, Scales and Handheld GPS in that order, each with USB before Bluetooth. Direct scale USB/Bluetooth/Wi-Fi sync remains unavailable. Existing local report navigation and all GPSMAP GPX actions remain.
- Keep a stable incremental Devices list model rather than resetting it at each poll. Preserve the visible diagnostic row and offset through status changes; defer visual updates during a drag or flick. No automatic navigation to the top during Bluetooth diagnostics.
- Separate paired watch/BPM FIT requests from GPSMAP and scale identities in both the UI and helper; old GPSMAP auto-sync selections are ignored/cleared when detected. Show queued/running state, last sync stage and file/activity counts. Avoid stale GPSMAP status in the watch section.
- A generic explicit pre-transfer file rejection now records the failed FIT and continues to the next catalog entry. Integrity, protocol, authentication and link failures still stop the session. Empty catalogs no longer report an unqualified successful import.
- New explicit watch recovery action starts the active Garmin session, requests the all-files filter and downloads supported FITs with original CRC/size validation and deduplication. Standard watch sync still uses its existing handshake. This is experimental and may answer a legitimate device clock request; no file upload/delete/archive or fake sync-complete.
- Simulated regression coverage for two GPS identities, request exclusion, empty/rejected files, recovery import, group order, stable diagnostic rows and scroll offset. Physical Garmin Instinct 2S Solar and native Lomiri layout still require testing.

# 0.31.0 • Live discovery-to-track import

- Physical 0.30.0 active-catalog test succeeded on a connected GPSMAP: GFDI 150, active sync and directory filter accepted, 32-byte catalog with one entry. A subsequent manual track import began with both identities disconnected and waiting for LE discovery; no actual file transfer result was supplied.
- New **Discover and import recorded tracks** action allows explicit selection of a cached bonded GPSMAP even before an advertisement arrives. Wait for up to the 90-second discovery window for that exact selected identity, without trying a different same-name identity. Alternatively explicitly select a newly discovered unpaired GPSMAP to pair and import in the same workflow. Pair-only discovery is unchanged, and no existing bond is removed or repeated.
- Start Garmin sync and FIT-to-GPX conversion immediately after the selected identity is available/paired. Keep the private discovery client alive through the whole operation, release its scan session after a freshly verified connected/services-resolved link and before GATT access, revalidate the link, and avoid a second scan or manual reconnect gap. If the pairing identity changes, refresh the list rather than transferring from a replacement device. Only explicit track imports download user files; no native GPX/route/waypoint transfer claimed.
- Record selected address suffix, catalog bytes and aggregate file type/count/readability metadata for GPSMAP FIT imports. Distinguish no compatible activities, unavailable selected identity, and connection failures. Original USB GPX and watch workflows unchanged. Hardware import and companion pairing completion remain unverified.

# 0.30.0 • Live GPSMAP discovery and pairing of separate Bluetooth identities

- Physical user scan reported two same-name GPSMAP 66i addresses; the additional unpaired-looking entry disappeared before a separate terminal pairing attempt. Its services and relation to the bonded address are not yet verified.
- Discover and pair GPSMAP scans LE for up to 90 seconds, displays recently observed GPSMAP entries including unpaired devices, keeps the scan active through explicit pairing selection, and lists same-name entries by distinct adapter/address-derived IDs and address suffix. No bystander details published. Repeat discovery to pair another identity.
- Pair uses BlueZ Device1.Pair asynchronously on the explicitly selected, revalidated live device via the private discovery client. Uses the system default agent for matching PIN or confirmation; does not collect/store PINs, register a default agent, set trust, remove bonds or auto-pair. Only fresh unpaired unblocked entries from the active scan can be selected. Pair reply and actual paired/bonded state are checked; stale selection never redirects to a different device. Bounded timeout cancels only the helper's pending pairing; existing pairing is reused, not repeated.
- Pairing is distinct from Garmin application setup. The previous RX/TX, legacy, active-catalog and GPX paths are unchanged and individually selectable per bonded GPSMAP identity. Actual multi-identity Garmin companion setup and GPX transfer are not verified; no claim that both addresses belong to one physical device or need simultaneous links.

# 0.29.0 • Scan-assisted GPSMAP Bluetooth connection

- Physical 0.28.0 active-catalog test returned org.bluez.Error.Failed after 38 seconds, with no connected link and no resolved services. Garmin initialization was not reached.
- When the selected, still-bonded GPSMAP has no connection, request a temporary LE-only discovery session through an independent D-Bus client. Allow up to eight seconds to observe a fresh target-specific discovery-property update and keep the scan session during the one asynchronous Connect and service discovery. Never request pair, remove, trust, or change bearer. Stop/release only our own scan session before Garmin communication. Other Garmin models and already-connected devices do not scan.
- Show a fresh GPSMAP discovery update, optional RSSI, scan status and recognized BlueZ failure reasons. Report 'unclassified' for unknown controller text and never store the raw error message, advertisements or other devices' data. No observed update is inconclusive; still allow one normal connection attempt. If the LE discovery request fails, report it and fall back to the existing single connection attempt.
- Revalidate the bond after scanning and the link after releasing discovery. No new Garmin protocol changes. Bluetooth pairing completion and file transfer remain hardware-unverified; USB GPX is unchanged.

# 0.28.0 • BlueZ asynchronous link recovery

- Physical 0.27.0 tests twice returned org.freedesktop.DBus.Error.NoReply at the connecting stage before active Garmin sync could start.
- Replace 18-second blocking BlueZ Connect with one nonblocking request and separate bounded polling of the real paired, device identity, connected and service-resolved properties. Keep heartbeats active and allow 60 seconds for the radio link, then 30 seconds for discovery. A reply timeout or existing connection-in-progress is not by itself a link failure. Explicit rejection or authentication failure still stops the operation.
- Add an explicit **Connect GPSMAP (keep connected)** action that opens and verifies only the OS-level link, leaves it connected on success and allows starting Garmin sync separately. The user can disconnect in system Bluetooth settings.
- Report link, discovery and reply status, elapsed time and property-read errors. Retain the prior cleanup behavior for helper-owned temporary connections, never disconnect an already-connected or externally connecting device.
- Simulated regression tests cover delayed link after NoReply, timeout, service failure, external connection, authentication rejection and device identity mismatch. No new Garmin protocol changes or claimed physical pairing fix.

# 0.27.0 • Active GPSMAP companion sync startup

- 0.26.0 physical GPSMAP 66i tests: accepted Multi-Link GFDI registration and 60-second observation, accepted directory download request 5002 status 0, FIT activity type 128/4 plus two error-report types; no original GPX type and no catalog entry rows displayed. Pairing UI still active.
- Explicit **Start Garmin sync and inspect files** initiates documented SYSTEM_EVENT SYNC_READY (5030, event 8/value 0), retries the older one-byte layout only on explicit length rejection, acknowledges Synchronization (5037), optionally requests legacy GDI Core synchronization (5043), and requests the no-filter directory (5007). Holds the session for 30 seconds after the catalog response.
- Active setup uses the documented neutral phone DEVICE_INFORMATION reserved fields with independent openExpress identity; answers valid explicit phone-time requests with device-local current time, offset and DST transitions. No account impersonation, credential fabrication, notification subscription, settings update, archive, file upload or sync-complete.
- Show each new response status, synchronization-event receipt, catalog byte count and file type metadata. GPSMAP recorded-FIT-to-GPX action now uses the same active initialization. Other Garmin and USB operations retain existing paths.
- Regression tests cover the active sequence, fallback framing, response ACKs, clock response and authentication rejection. Actual pairing-screen completion and Bluetooth FIT/GPX transfer remain unverified.

# 0.26.0 • GPSMAP companion-session observation and catalog diagnostics

- Physical test on 0.25.0 confirmed RX and TX Multi-Link registration status 0, GFDI protocol 150, legacy file-types response status 0 and three advertised types; none explicitly labeled GPX. The handheld remained on its pairing screen. Legacy GFDI had entered waiting-for-garmin; no completed legacy handshake was observed.
- Separate 60-second companion observation keeps the verified Multi-Link session subscribed and checks the BlueZ connection/bond, reporting received and unsupported message IDs and last response status. No authentication bypass, settings updates, fake sync-complete or user file downloads.
- Read-only Garmin directory catalog inspection requests only index 0 and reports aggregate type/subtype counts and the advertised readable/unencrypted flags; no filenames, GPS positions, timestamps, account credentials or individual file contents are reported.
- Show bounded safe file-type description labels, not raw payloads. Improved running-state text, localization and regression coverage for late authentication, link loss, quiet observation, file catalog and UI.
- Existing USB GPX and experimental recorded FIT to GPX remain unchanged. Actual pairing-screen completion and Bluetooth GPX remain unverified.

# 0.25.0 • GPSMAP write-without-response transport compatibility

- Correct the GATT selection failure reproduced from physical GPSMAP 66i capability screenshots: Multi-Link 2820–2822 and legacy 4C80 advertise only write-without-response.
- Select BlueZ type=command for command-only channels; retain type=request wherever acknowledged write is advertised. Registration and data use the selected modes independently. Pace unacknowledged writes briefly; retain protocol-level registration response, download size/CRC and timeout checks.
- Handshake details show both data and registration write modes. The regression fixture reproduces the observed characteristics and verifies RX, TX, legacy, automatic selection, preservation of request mode, and rejection of invalid pairs.
- No new application authentication handling or original GPX transfer protocol. Physical confirmation of the corrected handshake remains pending.

# 0.24.0 • GPSMAP Garmin BLE handshake diagnostics

- GPSMAP-specific Multi-Link registration routing through a writable notification characteristic where available; separate TX and legacy tests.
- Read-only handshake tests expose the stage, registration status, message IDs, protocol version, and file-type response; capability check lists characteristic UUIDs and flags. No file downloads or authentication bypass in the probes.
- USB GPX import and service discovery were confirmed on a physical GPSMAP 66i with 0.23.0. Original Bluetooth GPX and the corrected handshake remain unverified; proprietary authentication is not implemented.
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
- Synthetic FIT/transport tests and package checks; physical Instinct 2S Solar and native QML rendering still require validation.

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
