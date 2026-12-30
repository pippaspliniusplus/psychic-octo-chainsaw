# Historical activity recovery and diagnostic export — 0.46.0

Public distribution: private device-test logs, personal recording details and identifying fixture filenames are omitted. The packaged Click is unchanged; code behavior is unchanged.

## 0.46.0 · Historical TRACK recovery and optional Bluetooth companion

- ExploreSync now examines a TRACK reply when it explicitly matches an advertised Activity reference. It imports a derived activity summary only with consistent response types, a specific sport, positive timer and supported timestamp evidence. Health Snapshots stay separate. Ambiguous/generic tracks remain deferred; no invented workouts or GPS recordings. Earlier successful checkpoints are retained.
- A paired Garmin watch can opt into a persistent companion connection, maintained by the existing user-session helper. It reconnects with bounded backoff, temporarily releases its Bluetooth link for file sync, and reconnects afterward. It does not keep the phone awake and is not guaranteed during system suspend.
- Music control is a separate opt-in. The watch can control an existing MPRIS-compatible player: play/pause, previous/next and player volume where supported. Current media metadata is sent locally to the watch only while enabled; it is not saved or exported. Calls and notification forwarding are not implemented.
- Diagnostic schema 8 reports TRACK classification and companion/command counters, not media titles, artists, phone numbers, device identifiers or raw transfers.
- All new protocol paths are covered by simulated tests; actual watch behavior, music support and recovery of the remaining historical activity still require physical validation. See [COMPANION.md](COMPANION.md) for the installation and test sequence.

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

## Supplemental FIT data

Recognize valid configuration/course/device files as expected exclusions rather than corrupt activity recordings. Store compatible supplemental metrics privately. Community-documented messages may be interpreted only with confirmed field definitions; unknown fields remain explicitly unscaled. FIT type 44 and messages 241, 281 and 339 are not themselves proof of a medical measurement.

## Repeatable physical test

1. Back up the private inbox and database. Close the older app and disconnect the watch.
2. Extract the complete ZIP and run bash install-phone.sh as the normal user. The Click alone does not update the helper services.
3. Attach USB and use Devices → Watches → USB → Sync now, then Verify all files. Confirm completion status advances even if no files are new; check Activities with All selected.
4. Inspect Devices → Additional FIT data for file types, sizes and message IDs. Do not interpret undocumented values as established health metrics.
5. Disconnect USB and use the explicitly paired watch's Bluetooth Sync now, Sync activities on this connection, and Recover activity summaries (ExploreSync). If partial, repeat the same recovery action to resume. Never reset or erase the watch for this test.
6. Export sync diagnostics locally from Devices or Settings. Review reports before sharing; never publish raw watch data, device identifiers or sensitive recording history.
7. For missing sports activities, check the device History and compare with authorized original FITs. Use USB as fallback.

Historical Bluetooth activity recovery is unverified. No remote write or automatic upload is intended. Original FIT files are content-hash deduplicated.
