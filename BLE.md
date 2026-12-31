# Bluetooth implementation notes · 0.52.1 experimental

**Hardware status:** Bluetooth solar import confirmed on Instinct 2S Solar: 56 available and selected, 20 new, 36 already known, 0 remaining, 0 failures; complete for the exposed references. Current solar intensity on the physical watch is not yet displaying as expected; native watch six-hour graph and daylight comparisons remain pending. Find My Phone implementation is unchanged; 0.52.0 was hardware-validated. Historical sports activity recovery and watch weather rendering remain experimental and unresolved.

# 0.51.4 · Persistent message counter refresh

The 0.51.3 optional counter refresh was confirmed working on the physical
Instinct 2S Solar. This release enables that exact behavior by default, even
after restarting the helper, logging in again or rebooting the phone.
Existing notification-mirroring preferences still apply. The original
two-second inventory checks and immediate changes are unchanged. Each
changed nonempty category gets one quiet same-token count refresh after
10 seconds, with a 15-second deadline; actual changes take priority.
The watch's display redraw time remains firmware-dependent.

No app startup logic, Bluetooth transport scheduling, music, calls, weather,
or diagnostics schema changes beyond version identifiers. No temporary
systemd environment variable is needed. An explicit
`OPENEXPRESS_COUNTER_REFRESH=0` remains a troubleshooting override.
See [HARDWARE-TEST-0.51.4.md](HARDWARE-TEST-0.51.4.md) for installation,
persistence verification and the override commands.

# 0.51.3 · Startup recovery

Following the hardware report of a blank/hanging 0.51.2 UI, restore the 0.51.1
startup path, notification transport scheduling, and diagnostics schema 19.
Version 0.51.3 ignores the residual 0.51.2 timeline in the GUI state only, without
deleting the stored data. The specific cause is unconfirmed: parser and package
checks passed on 0.51.2, and the complete Lomiri runtime is not present on the
build host. No uninstall, factory reset, database removal, or re-pairing needed.
The separate 10-second quiet same-token refresh experiment is default-off;
the original ~2-second menu checks and immediate updates remain. The isolated
helper opt-in and out-of-app Python startup timing check are documented in
[HARDWARE-TEST-0.51.3.md](HARDWARE-TEST-0.51.3.md). No guarantee of firmware
redraw timing or confirmation that this recovery starts on the physical phone.

## 0.51.1 · Live SMS fallback, calendar reminders and foreground alerts

Physical 0.51.0 hardware test: 146 successful Ayatana
inventory checks, two ADDs and two REMOVEs, four UPDATE ACKs and three DATA
ACKs. The user confirmed old missed calls and phone-side dismissal; one oFono
SMS arrival was observed without an additional ordinary
notification ADD. This identifies a missing/undetected menu item, not a proven
Bluetooth rejection or exact root cause of the phone's missing SMS banner.
The connection had no unexpected failures.

- Separate opt-in **SMS arrival fallback**: subscribe to the normal oFono
  IncomingMessage/ImmediateMessage signals while the selected watch companion
  has both notification settings enabled. After four seconds without an exact
  new/changed matching SMS body in the message menu, send a bounded sender and
  text preview as a foreground GNCS SMS. No message database, new permission,
  reply, phone notification creation or phone-side dismissal. Keep at most eight
  temporary arrivals in memory and expire them after 120 seconds. These previews
  are not unread counts; dismissals are authoritative only for real menu items.
  Exact body matching is approximate: a differently formatted menu or racing
  event can result in two alerts. Contents may be visible on a locked watch.
- Recognize calendar/indicator-datetime menu items as GNCS SCHEDULE (5), using
  the existing read-only menu path. Ayatana indicator-datetime posts expired
  event reminders to the phone messaging menu on supported Lomiri builds.
  No scanning calendars, future event fabrication or alarm changes.
- New items and new content/time within a conversation request a foreground
  alert; initial existing items and removals are background. Actual watch
  vibration depends on watch configuration; no invented motor command or
  override. Matched late SMS menu items replace the temporary preview quietly.
- Diagnostic schema 19 adds calendar/SMS menu counts, fallback listener,
  signal/match/expiry counters and foreground/background update counts. No
  SMS sender, text, menu IDs, or tokens in diagnostic export. Music/call
  handling, 0.50.1 SMS music recovery, weather and activity recovery unchanged.
  Hardware validation required.

References: [oFono API](https://kernel.googlesource.com/pub/scm/network/ofono/ofono/+/master/doc/messagemanager-api.txt),
[Ayatana calendar notifications implementation](https://github.com/AyatanaIndicators/ayatana-indicator-datetime/blob/main/src/notifications.cpp),
[Garmin Instinct 2 manual](https://www8.garmin.com/manuals/webhelp/GUID-31D23DBB-57C2-4DF7-A0C9-8D1A00AB4BE7/EN-US/Instinct_2_Series_OM_EN-US.pdf).
[Hardware tests](HARDWARE-TEST-0.51.1.md).

## 0.51.0 · Notification synchronization

See [NOTIFICATIONS.md](NOTIFICATIONS.md) for the read-only, per-watch opt-in, GNCS encoding and new diagnostic counters. [Hardware test instructions](HARDWARE-TEST-0.51.0.md) cover normal notifications and regressions. Historical activity recovery is unchanged.

## 0.50.1 · Delayed mailbox SMS correlation

- Physical 0.50.0 tests: native playback resumed after call rejection but paused again before the mailbox SMS arrived (about 7.7 seconds earlier in the observed scenario). Previous recovery did not recognize eligible playback; neither test issued automatic Play. No unexpected disconnects. Weather transfer ACKs did not prove rendering. The exact pause cause remains unconfirmed.
- Retain the original selected track, unique owner and call inventory epoch only in volatile memory. Within the existing 45-second post-call window, require matched pre-call playback, at least one measured position advance in the preceding three seconds, and a fresh Playing-to-Paused transition. A candidate remains eligible for at most 15 seconds after the observed pause while fresh observations confirm the same paused track, owner and seek/scale evidence. A received SMS timestamp within that interval may correlate the interruption, including after natural-call recovery ended with `interrupted`. No new SMS listener, permission, polling of SMS content, or audio routing changes. Standalone SMS uses the existing narrower rule.
- After correlation wait at least eight seconds from the latest SMS and at least five seconds from the observed pause. Respect the existing 35-second pending-recovery timeout, one distinct post-call SMS attempt per call, fresh complete idle inventory and final exact-owner dispatch gates. Native resumption takes priority; verify at least five seconds of stable playing using the existing position criteria. No repeat Play just because a recovery is interrupted. Expiry, manual watch transport, a new call, disabled settings, stopped playback, stale evidence, seek, track/owner change or a lost link invalidates retained authority. An intentional handset pause close to an SMS cannot always be distinguished from an interruption; the 15-second window is experimental and call recovery remains opt-in.
- Schema 17 adds retained-pause, correlated-SMS, expiry, revocation and native-return events/counters, the monotonic delay between observed pause and SMS, the original observed pause timestamp, and the latest delayed-recovery state. No message content, sender, raw positions, identities or credentials are recorded. Use UTC for comparing independent timelines; the new delay field is measured on the same monotonic clock. Exported event rings and counters survive reconnection; deferred authority does not. The Devices view exposes the delayed SMS status and delay. Automatic history sync and deliberate weather-test reconnects defer while a bounded candidate is retained; ordinary music, call and weather protocols remain unchanged.

## 0.50.0 · Native-first call and SMS-aware music recovery

- Hardware tests indicated native SMS recovery when companion or automatic recovery was disabled. The exact cause was unconfirmed; neither diagnostic captured a timestamped failed mailbox interruption or an unintended Pause command.
- Preserve the existing per-watch call recovery opt-in (default Off). Give native recovery at least 12 seconds after verified call idle, and at least eight seconds after the latest observed SMS before considering Play. The separate **Resume music after standalone SMS** preference is newly opt-in, default Off, requires Music and Calls so complete idle inventory can be verified; disabling either parent revokes both opt-ins. Existing settings are not silently enabled. A standalone normal SMS does not authorize Play when that separate preference is off.
- Subscribe only while either recovery opt-in is active to `org.ofono.MessageManager.IncomingMessage` and `ImmediateMessage` on the existing normal system bus. Discard every signal argument immediately; retain arrival time and sequence only. No SMS contents/senders, carrier timestamps, database queries, notification access grants, external requests or SMS transmission to the watch. A registered match is not proof of actual signal delivery on a particular Ubuntu Touch build. Other app notifications and MMS are not claimed. Source: [oFono MessageManager API](https://kernel.googlesource.com/pub/scm/network/ofono/ofono/+/master/doc/messagemanager-api.txt) and [UBports messaging architecture](https://ubports-docs-dev.readthedocs.io/en/latest/systemdev/mms-infrastructure.html). No PulseAudio/audio-focus API or audio-session manipulation.
- Improve pre-call evidence: preserve the last fresh verified-idle Playing sample and inspect the same original named player/unique owner/track using the already-read MPRIS player inventory, even if a temporary player becomes selected. The watch's selected-player ranking and control actions remain unchanged. No additional unselected-player position read; exact-owner dispatch still requires the original selected and Paused. No recent or matching evidence means no call Play. Report whether pre-call evidence matched, was absent, or original disappeared.
- Associate a distinct SMS with an observed call's 45-second post-idle window. If original playback resumed and a newly observed SMS is followed by Paused within four seconds on the same track, native recovery is given priority. After at least eight seconds since the latest SMS and five seconds of confirmed paused settling, one explicit Play may be attempted for this distinct event, independently of a previous call Play. Accept a recent verified idle Playing sample before SMS (up to three seconds old), never an already-paused baseline. If the call was skipped for missing pre-call evidence, require a separate fresh post-call Playing sample before the SMS. Coalesce SMS bursts, cap the pending wait at 35 seconds, allow at most one call-linked SMS recovery per observed call, and never retry Play solely because playback paused. Standalone SMS follows the same eligibility/quiet checks when separately enabled. If the player resumes itself, only verify. Existing stability verification remains five seconds with fresh advancing position (or separate weaker state-only outcome). New calls, stale/changed inventory, changed player/track, explicit watch transport command, opt-out and disconnect revoke pending authority. A handset pause coinciding with an SMS cannot always be distinguished from notification-driven interruption; this is experimental. SMS timing does not identify voicemail specifically or prove that its audio has finished, and no retry is attempted on ambiguous D-Bus replies. Automatic history sync and deliberate weather-test reconnects wait during bounded pending recovery, as before; no change to ordinary weather transport, notification acceptance/rejection or music commands.
- Schema 16: independently record call lifecycle transitions (32), selected-player playback states (64), SMS arrival timestamps (32, all received signals even if no candidate), and a bounded recovery timeline (64) with call/SMS/post-call-SMS cause, native/companion source, pre-call evidence, separate attempt counts and stability results. Retain the event timelines across reconnects in the running helper. Export only fixed categories, UTC milliseconds, relative elapsed milliseconds and link-session index, not payload, caller/player identities or actual position values. Playback and call lifecycle journals also work with both recovery options disabled; SMS signal subscription is inactive then. Hardware delivery, audio routing and whether a temporal association is causal remain unverified.

## 0.49.9 · Delayed and verified music resumption

- Physical 0.49.8 feedback: the player resumed after the call ended but stopped almost immediately. No corresponding 0.49.8 export was available at build time. An audio-session release race is a hypothesis, not a confirmed root cause.
- Increase the post-call settling interval from 1.5 to 5 seconds after a fresh, complete idle oFono inventory. The opt-in remains off by default; existing per-watch preferences are preserved. No additional Play attempt if the player resumes itself, the selected owner/track changes, a new call starts, the watch sends a manual transport command, the lease ends, or the inventory is stale/unknown. Incoming calls, acceptance/rejection, MPRIS metadata, progress, transport commands and ordinary weather delivery are unchanged.
- One explicit Play on the original unique D-Bus owner only. Observe the first Playing status separately from success. Require at least 5 seconds of fresh Playing observations (at least three samples, no gap greater than 3 seconds); require at least two measured position advances and a recent advance for `stable`. With no position available, `stable-status-only` is a weaker outcome, not proof of movement. Cached observations never count as new samples; seeks and changed tracks cannot be used to confirm progress. A frozen position becomes `unverified-position` after the bounded verification window. A return to Paused/Stopped on the same track before verification completes yields `interrupted`, never another Play. Observe natural resume the same way without dispatching a command. Stop verification on new/lost call inventory or player identity, manual controls, user opt-out, or disconnect. A weather test reconnect and automatic history sync defer during the bounded resume window; manual history sync still takes priority.
- Diagnostic schema 15 adds the source (companion/natural), first Playing, method acknowledgement/error, first position advance, verified stability, interruption and finish times, sample/advance counts, observed stability duration and interruption state/delay. A bounded 64-event timeline records call-idle, pause/playing observations, requested watch transport commands and resume outcomes; each event has UTC and relative monotonic time and link-session index when available. It survives reconnects during the running helper. Per-attempt measurements do not sum across reconnects. No caller/track/player identities, exact playback positions, location or raw packets are included. MPRIS reports state and position, not actual audio routing or audibility; the observed interruption time is not necessarily the exact onset. The 5-second delay is an experimental mitigation requiring hardware validation. No audio-focus API is queried and no automatic second Play is attempted.

## 0.49.8 · Optional music resumption and weather test visibility

- Hardware diagnostics from 0.49.7 (31 December 2026): all three features enabled; 40 acknowledged music updates, 57 position advances, one incoming call and removal, 9 ms signal-to-detection, 1,624 ms detection-to-call-attributes acknowledgement, no unexpected link loss. Playback position was not advancing at export. The watch issued three normal FIT weather requests and acknowledged two transfers; no dedicated weather test was recorded. This does not establish whether the phone paused due to audio focus or whether the widget rendered weather.
- New explicit **Resume music after calls** switch, default Off, requiring both music and call controls. The existing per-watch preference is retained across disconnects; disabling either parent feature revokes the resume opt-in. Track full oFono inventories (incoming, active, held, waiting, outgoing and overlapping calls) independently of the unchanged incoming-only answer/decline action token. Unknown, stale, pending-signal or changed service inventories cannot authorize playback.
- Only arm from a recent verified idle/Playing sample. Observe an interruption while a call is busy. After a successful, fresh idle inventory for at least 1.5 seconds, verify the original MPRIS name, unique owner, track evidence, Paused state and CanPlay; send at most one explicit Play method, never PlayPause or a retry. Observe Playing independently. Skip already-playing or previously paused media, stopped/replaced players, changed tracks, ambiguous inventory, manual watch transport commands, revoked opt-in or link teardown. No phone-side audio-focus API is used: a repeated handset pause of an already-paused track cannot be distinguished from an automatic pause. A transient missing pre-call sample may conservatively skip resume. Hardware verification remains necessary.
- Show a service-status summary and no-features warning, a one-tap weather test near the top of the companion section and a clear no-test-yet/result indicator. The explicit test now adds a bounded 1.5-second location-settling interval after the cached location transport ACK, before FIT delivery; it records location-settled and FIT request event times. This is an experimental compatibility change, not a proven Garmin requirement. Ordinary weather request-only mode, encoder and authentication boundaries remain unchanged. Test reconnects defer while a call is active; automatic history sync waits during calls or pending resume. Manual sync still takes priority.
- Diagnostic schema 14 reports MPRIS playback state, complete-call busy state and start/end counters, resume eligibility/interruption, attempt/dispatch/observed results, skip/cancel reasons, phase times, plus identity-free active/saved feature flags and last 32 configuration changes. No caller identities, device addresses, player identities, track names, location coordinates, credentials or raw packets are exported.

## 0.49.7 · Persistent preferences and controlled weather test

- Manual **Disconnect companion** stops the active lease and reconnect attempts but saves the explicitly enabled music, calls, weather and normal weather-mode preferences for the same paired watch. Starting a different watch restores only that watch's preferences; explicitly disabling a feature still revokes it. A stopped companion does not reconnect on service restart.
- **Test weather synchronization** (weather opt-in required) schedules one fresh companion link, waits for weather activation and SYNC_READY ACKs, sends one opted-in cached phone-location notification when supported, then sends FIT weather definitions/data with real forecast dates even if ordinary mode is request-only. Location rejection or timeout is reported independently; FIT is still attempted with a valid source. No Weather app modification, credential fabrication, GPS acquisition, repeated background push or manual 15-minute wait. Test authorization is transient, never saved as a preference or replayed after helper restart. A ringing call defers the deliberate reconnect, and call/media priority is unchanged. Automatic activity sync waits until the test finishes and the 75-second display-observation window elapses.
- Diagnostic schema 13 adds a separately retained, timestamped latest-test record (queued/running/acknowledged/failed/cancelled, phase, separate location/FIT outcomes, per-test record/ACK counts, activation/readiness/location/FIT stage times). Fixed events are also added to the existing session timeline. No precise location, weather values, device IDs or credentials exported. FIT acknowledgement does not prove display rendering.
- Based on the 0.49.6 hardware diagnostic: 24 valid cache checks, seven activation ACKs, two cached location ACKs, no FIT transfers. Manual disconnect erased the feature/mode choices. This release addresses that test-control flaw, not a proven Garmin display incompatibility.

## 0.49.6 · Weather request and location experiment

- Physical 0.49.5 test: 12/12 fresh cache checks, two automatic FIT transfers acknowledged (2 definitions, 4 data ACKs), zero watch requests, zero GDI or location requests, zero unexpected disconnects and 154 seconds connected at export. The watch returned to its main screen after about 60 seconds of Waiting for data. 0.49.4 had six explicit FIT requests and 15 unsupported GDI messages. This is a controlled comparison, not proof of an authentication or GPS problem.
- Default the opted-in companion to **request-only FIT** after the same weather activation. An explicit watch request still refreshes the cache, constrains forecast hours and authorizes a transfer. Tap Weather delivery mode to restore automatic pushes, which still require the appropriate activation ACK. Existing raw/Connect IQ requests remain supported in either mode.
- FIT profile 128: retain report enum values, units and invalid sentinels. Validate record count, report ID, lengths and timestamps before sending. Send definitions only for selected report types; no empty hourly definition for a current/daily-only request. Daily timestamps now default to the actual forecast-day time supplied by the cache; an optional **Observation time** compatibility mode restores the older behavior. The community sender uses observation time, whereas the official FIT profile describes forecast time. Neither timestamp choice is yet validated on this watch. The reference local FIT handler ends after the final data ACK, so do not invent a completion message.
- Add separate opt-in **Proactive phone location** (off by default). After the watch advertises location updates and acknowledges SYNC_READY, send one GDI request containing Core LocationUpdatedNotification (field 7), with cached Weather current-location coordinates (ScPoint), GENERAL_LOCATION and no invented GPS fix, timestamp, accuracy or motion. No continuous subscription or emergency data. Do not advertise new continuous tracking support. A 5-second transport ACK timeout ends this attempt; no retries on the same connection. No account login, external location queries or location persistence. Location sends remain deferred for calls and serialized with FIT/HTTP. Changing settings briefly reconnects; disabling weather revokes proactive permission.
- Diagnostic schema 12 includes a bounded 128-event timeline (UTC milliseconds, elapsed milliseconds, connection-attempt number, fixed event category), including session start/close, mode, capabilities, readiness, activation, FIT requests/data/ACKs, GDI/auth activity, and proactive location send/ACK/rejection/timeout. Only protocol event times, never raw packets, coordinates, credentials, forecast content, device IDs or FIT sample timestamps. Timeline survives intentional reconnects within the running helper. Music/call implementations unchanged; real hardware weather rendering remains unverified.

## 0.49.5 · Connect IQ weather and cached location

- Physical 0.49.4 extended test: 114/114 valid weather cache checks, six accepted FIT requests, four completed FIT transfers (4 definition and 8 data ACKs; 4 current, 48 hourly and 20 daily records), 15 unsupported HTTP-service GDI messages and no recognized credential requests. Four settings replies had two zero status bytes. This confirmed a request path but not weather display or the identity of the HTTP messages.
- Allow only the observed four-byte zero-extension ACK (plus the existing three-byte generic ACK) to start proactive FIT pushes. Preserve fallback for other extended/failed replies and existing rate, freshness, ACK and opt-in guards.
- Handle the separate Connect IQ web-request RPC with bounded binary JSON responses for the same six local weather URLs, optional binary response headers, plain-text response mode, size checks and explicit unsupported format errors. Raw-resource replies also support optional gzip, and up to three additional queued replies are serialized on the existing GDI transport. No arbitrary HTTP proxy, Internet access, image requests, OAuth result creation or credential changes.
- Answer standard Core GetLocation requests using the validated current-location entry of the Weather app, not the forecast grid or a hard-coded coordinate. Send signed semicircle coordinates as general location; omit unknown GPS timestamp, fix, accuracy, altitude and motion. No continuous tracking, emergency location or live GPS acquisition. No new location permission. The weather opt-in authorizes the location reply to the selected paired watch; disable weather to stop it.
- Advertise local Connect IQ HTTP (10), legacy FIT (26), cached location provider (84), RawResource (88), and feature exchange (95) only with the weather opt-in. Respond to the HTTP feature-capability query, never supply OAuth/credential capabilities or tokens. Location-update subscriptions are explicitly unavailable. Actual firmware support remains to be tested.
- Export structural HTTP RPC type, method, endpoint family and rejection counters, credential/CIQ OAuth and capability observation counters, separate successful Raw/CIQ ACKs, location replies/ACKs, unexpected vs intentional disconnects and relative connection durations. No raw messages, URL, precise coordinates, headers, credentials, device IDs or weather values in diagnostics. A transport ACK does not prove widget rendering or account authentication.
- Music/call implementations, existing FIT content and read-only sync workflow remain intact; all weather sends are deferred for call notifications. No automatic pairing or factory reset.

## 0.49.4 · Alternative local HTTP weather delivery

- Physical 0.49.3 test: three accepted requests, two complete FIT transfers (2 definition and 4 data ACKs), two current readings, 24 hourly and 10 daily forecast records, zero disconnections. A four-byte settings reply had primary ACK status. The display still read Waiting for data. No OAuth or HTTP request was observed with the previous capability mask.
- Advertise RAW_RESOURCE_HTTP capability (88) only on the opted-in weather companion, retaining legacy weather (26) and all previously working music and call bits. Implement exact local GET requests to the six known v1/v2 weather endpoints on the allowlisted hosts. Render validated cached current/hour/day data; missing measurements remain absent. No Internet request, arbitrary web proxy, credentials, authentication response, location lookup, or Connect IQ HTTP (10) capability. Requested units/duration are bounded; the selected phone cache is still the source.
- ACK-driven bounded 220-byte protobuf response fragments, plus optional read-only ephemeral in-memory DataTransferItem for the response body. Max 3 items, 8 KiB each, 90 second expiry, freshness and opt-in guard. No filesystem reads through the GDI download service. Calls retain priority; serialize outgoing FIT and HTTP transfers. Unsupported RPCs receive no fabricated result.
- Add raw weather request/response/download/ACK/failure diagnostics and structural request-format and settings extension zero/nonzero counters. Do not retain URL, query, credential, positions or weather values in exports. This is a new delivery-path experiment, not evidence that authentication is unnecessary or display is fixed. Legacy FIT encoding intentionally unchanged.

## 0.49.3 · Explicit weather request recovery

- Physical 0.49.2 test (31 December 2026): seven valid cache checks, two device-settings replies of unexpected length, three incoming weather requests refused, and no completed FIT transfers. Legacy weather capability and SYNC_READY acknowledged; no OAuth or HTTP requests observed. The exact reply length/status was not captured.
- Preserve the opt-in weather setting and the exact generic ACK path. An extended, short, rejected or missing settings reply does not authorize automatic weather data, but a valid weather request from the selected watch independently authorizes one bounded, freshness-checked FIT transfer. Keep the setting result distinct from data transfer completion. Never retry the setting within a link; keep strict FIT acknowledgments, opt-out and active call priority.
- Add structural settings-reply shape, accepted request and request-only transfer diagnostics. No raw bytes, credentials, locations or forecast values in export. No new Garmin login, no change to music/call behavior or FIT forecast encoding. Hardware display still requires validation.

## 0.49.2 · Garmin weather activation hardware experiment

- Physical 0.49.1 test: 9/9 valid source reads, three completed FIT transfers, no watch-initiated requests or observed account/HTTP messages, but the watch still showed Waiting for data.
- Send only the weather enable flag with GFDI device settings 5026 on explicit weather opt-in, before SYNC_READY when possible. Gate the unchanged 0.49.1 FIT transfer on its generic ACK. Stop weather attempts on rejection, unexpected reply or timeout without blocking media or call processing.
- Expose weather activation, ready acknowledgment and specific peer capability flags in the app and export. Do not advertise unimplemented HTTP/OAuth services, change any credentials, or change auto-upload/alert settings. The weather flag may persist on the watch; opting out stops transmissions, without changing unrelated or pre-existing watch configuration.
- Intended as a controlled hardware test, not a confirmed display fix. See [WEATHER.md](WEATHER.md) for the test plan.

## 0.49.1 · Weather forecast layout and authentication diagnostics

- Separate FIT local definitions for current, hourly and daily weather; daily records use the observation timestamp and forecast day-of-week. Do not include location fields in individual forecast records.
- Watch request handling refreshes the current-location cache before responding, bounds hourly forecasts and coalesces repeated requests. Requested transfers use a 10-second minimum interval; unchanged automatic weather is not replayed.
- Detect Garmin credential-service requests, capability queries and generic HTTP service traffic with a bounded GDI observer and aggregate diagnostics. This is authentication investigation, **not an account login**; real device credentials are not issued, stored or modified, and no fake authorization is sent.
- Weather acknowledgment does not establish watch display success. Existing call/music priority and device settings are retained. See [WEATHER.md](WEATHER.md) for physical validation.

## 0.49.0 · Current-location weather synchronization

- New independent, per-watch opt-in: reuse the UBports/Lomiri Weather app’s current-location forecast via its local read-only cache. No new location or weather API request. Requires a fresh cache from the Weather app.
- Send legacy FIT weather conditions with acknowledged, bounded definition/data messages: current conditions, up to 12 hourly samples and five daily forecasts where present. The existing music and call features retain their own settings and priority; ordinary USB/Bluetooth activity sync is unchanged.
- Export structural weather source/capability/transfer diagnostics without locations or weather values. No authentication changes or remote file writes. Real watch compatibility and the Weather cache layout on the target phone still require testing. See [WEATHER.md](WEATHER.md) for installation, limitations and physical tests.

## 0.48.1 · Faster call notifications and outcome verification

**Physical baseline:** The Instinct 2S Solar accepted and declined incoming calls with 0.48.0. The user observed approximately six seconds between the phone's call screen and the watch notification. The diagnostic marked one call action failed even though the phone visibly rejected the call. Neither the source of the delay nor the precise D-Bus failure is established.

- Listen for oFono call-added, removed, state-change and service-owner signals to wake the existing inventory worker immediately. Retain the approximately 650 ms reconciliation interval as a fallback; signals only trigger fresh validation.
- Prioritize bounded GNCS call traffic ahead of media refreshes, including during pending MPRIS and connected-device BlueZ D-Bus replies. Preserve the order of deferred non-call commands. Music-only operation and the validated metadata padding, timing normalization, next/previous, playback updates and volume commands are unchanged.
- Track method replies separately from observed phone states. A fresh same-service, same-modem inventory can confirm that a call is active after acceptance or ended after rejection, including when a method returned an error. Verify for up to eight seconds after dispatch, never repeat a call action automatically, and distinguish unverified from failed actions. A state change is an observation after the attempt, not proof of causation.
- Retain diagnostic schema 11 with additive aggregate latency measurements, signal/fallback counts, ambiguous acknowledgment counts, and explicit method/outcome counters. No caller details, call IDs, raw packets, call timestamps or media metadata are exported. See [COMPANION.md](COMPANION.md) for the latency definitions and physical test sequence.
- Six-second delay reduction is the objective; actual ring-to-display latency remains to be measured on the phone and watch. Active-call hangup is still not implemented.

## 0.48.0 · Experimental Bluetooth incoming call controls

- New separate opt-in for accepting and declining a single incoming cellular call from the paired Garmin watch.
- Uses legacy GNCS on the existing persistent companion and oFono per-call Answer/Hangup. No caller details, SMS replies, call audio, outgoing calls or active-call hangup.
- Telephony work runs outside the music loop. Existing 0.47.3 MPRIS commands, metadata padding, position normalization and playback updates are unchanged.
- Revocation, stale IDs, multiple calls, non-incoming states and duplicate actions fail closed. No automatic retry of telephony commands.
- Structural diagnostics distinguish notification delivery, subscription, backend availability and queued/dispatched/failed actions. Subsequent physical testing confirmed acceptance and rejection on the Instinct 2S Solar; the approximate six-second notification delay and rejection-report mismatch motivated 0.48.1.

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


## Solar intensity (0.52.0)

Instinct 2S Solar normal Bluetooth sync can read exposed type 58 Device log
references with the same bounded inspection budget as recovery. Only actual
validated solar message 318 samples are decoded. Other device models retain
their previous normal selection. See HARDWARE-TEST-0.52.0.md.

## Complete exposed solar history (0.52.1)

For the tested Instinct 2S Solar, subtype 58 no longer consumes the 32-file
optional inspection budget. Normal manual and Verify sync select the solar
references across their directory views; the other optional types retain
their cap. FIT size/integrity and free-storage safeguards remain. The
completion status refers to observed references, not all firmware history.
No file uploads or archive/delete/mark-completed commands are added.
