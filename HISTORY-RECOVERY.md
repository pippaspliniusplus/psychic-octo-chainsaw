# Historical activity recovery and diagnostic export — 0.47.3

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
