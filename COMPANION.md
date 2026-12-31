# Bluetooth companion and historical activity recovery — 0.52.1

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

# Bluetooth companion and historical activity recovery — 0.51.1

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

## 0.51.0 — Notification mirror

Separate opt-in, read-only sharing of the message indicator's existing and new individual notifications. See [NOTIFICATIONS.md](NOTIFICATIONS.md) and [hardware tests](HARDWARE-TEST-0.51.0.md) for limitations, GNCS coexistence and diagnostics.

## 0.50.1 · Delayed mailbox SMS correlation

- Physical 0.50.0 tests: native playback resumed after call rejection but paused again before the mailbox SMS arrived (about 7.7 seconds earlier in the observed scenario). Previous recovery did not recognize eligible playback; neither test issued automatic Play. No unexpected disconnects. Weather transfer ACKs did not prove rendering. The exact pause cause remains unconfirmed.
- Retain the original selected track, unique owner and call inventory epoch only in volatile memory. Within the existing 45-second post-call window, require matched pre-call playback, at least one measured position advance in the preceding three seconds, and a fresh Playing-to-Paused transition. A candidate remains eligible for at most 15 seconds after the observed pause while fresh observations confirm the same paused track, owner and seek/scale evidence. A received SMS timestamp within that interval may correlate the interruption, including after natural-call recovery ended with `interrupted`. No new SMS listener, permission, polling of SMS content, or audio routing changes. Standalone SMS uses the existing narrower rule.
- After correlation wait at least eight seconds from the latest SMS and at least five seconds from the observed pause. Respect the existing 35-second pending-recovery timeout, one distinct post-call SMS attempt per call, fresh complete idle inventory and final exact-owner dispatch gates. Native resumption takes priority; verify at least five seconds of stable playing using the existing position criteria. No repeat Play just because a recovery is interrupted. Expiry, manual watch transport, a new call, disabled settings, stopped playback, stale evidence, seek, track/owner change or a lost link invalidates retained authority. An intentional handset pause close to an SMS cannot always be distinguished from an interruption; the 15-second window is experimental and call recovery remains opt-in.
- Schema 17 adds retained-pause, correlated-SMS, expiry, revocation and native-return events/counters, the monotonic delay between observed pause and SMS, the original observed pause timestamp, and the latest delayed-recovery state. No message content, sender, raw positions, identities or credentials are recorded. Use UTC for comparing independent timelines; the new delay field is measured on the same monotonic clock. Exported event rings and counters survive reconnection; deferred authority does not. The Devices view exposes the delayed SMS status and delay. Automatic history sync and deliberate weather-test reconnects defer while a bounded candidate is retained; ordinary music, call and weather protocols remain unchanged.

### Physical 0.50.1 call and mailbox SMS test

1. Extract the complete release ZIP and run `bash install-phone.sh` as the normal phone user; keep the existing database and watch recordings.
2. Connect the Instinct 2S Solar with Music, Calls and Weather enabled. Enable **Resume music after calls** and leave **Resume music after standalone SMS** off.
3. Play music for several seconds; reject an incoming call on the watch. Wait for the mailbox SMS. Do not manually resume playback or disconnect: observe for at least 60 seconds following the SMS. Export diagnostics after the test. The SMS should be correlated when the original track was advancing and paused for no more than 15 seconds before signal receipt. A native recovery takes priority; otherwise expect at most one call-linked SMS Play after the quiet interval and a stable or explicit failure outcome.
4. Repeat with manual watch pause while the delayed candidate is pending, or call recovery off; there must be no unauthorized Play. Hardware verification remains pending; if the phone pauses music without an SMS there is no delayed recovery.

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

### Physical 0.50.0 call and mailbox SMS test

1. Install the complete ZIP using `bash install-phone.sh` as the normal phone user. Start the companion with Music and Calls enabled. Both preferences are opt-in. First enable **Resume music after calls** only; leave standalone SMS recovery Off. Check the SMS interruption detection row. `listening` means the D-Bus matches registered, not that signals already arrived.
2. Start a track and let it play for several seconds. Receive and answer a call; converse briefly, then end it on the phone. Expect native recovery first or one Play no sooner than 12 seconds after idle, later if an SMS was recently observed. Keep the companion active and wait 45–60 seconds; if a mailbox SMS arrives, note the time and whether playback continues, naturally resumes, or stays paused. If it stays paused, export diagnostics before touching playback or disconnecting. Note whether the watch was showing music or the call screen.
3. Repeat with a rejected call that actually generates a voicemail SMS. Keep **Resume music after calls** On, standalone SMS Off. Check SMS signals observed and recovery trigger (`call` or `post-call-sms`). A zero SMS count is important evidence: no signal delivered, so no SMS-specific automatic recovery should be attempted.
4. Separately test a normal SMS without a call: turn call recovery Off, turn **Resume music after standalone SMS** On. Start playing, then receive SMS. The native player has priority; it should not receive another Play when it recovers itself. If it stays paused for at least eight seconds after detected SMS, a single eligible recovery attempt is expected. Repeat with playback already paused beforehand: it must stay paused. Repeat with a manual watch pause during the waiting period: no automatic resume.
5. For comparison, turn both recovery options Off, keeping the companion Music and Calls On. Repeat normal SMS and call tests if needed. Export diagnostics while connected. The call and selected playback-state journals remain enabled, but SMS signals are not listened to in this configuration.
6. Check play/pause, next/previous, metadata, progress/remaining time and incoming call acceptance/rejection. Run the existing weather test separately after any pending recovery, so it does not disrupt a call-related experiment. No unpairing or SMS content export is required.

## 0.49.7 · Persistent preferences and controlled weather test

- Manual **Disconnect companion** stops the active lease and reconnect attempts but saves the explicitly enabled music, calls, weather and normal weather-mode preferences for the same paired watch. Starting a different watch restores only that watch's preferences; explicitly disabling a feature still revokes it. A stopped companion does not reconnect on service restart.
- **Test weather synchronization** (weather opt-in required) schedules one fresh companion link, waits for weather activation and SYNC_READY ACKs, sends one opted-in cached phone-location notification when supported, then sends FIT weather definitions/data with real forecast dates even if ordinary mode is request-only. Location rejection or timeout is reported independently; FIT is still attempted with a valid source. No Weather app modification, credential fabrication, GPS acquisition, repeated background push or manual 15-minute wait. Test authorization is transient, never saved as a preference or replayed after helper restart. A ringing call defers the deliberate reconnect, and call/media priority is unchanged. Automatic activity sync waits until the test finishes and the 75-second display-observation window elapses.
- Diagnostic schema 13 adds a separately retained, timestamped latest-test record (queued/running/acknowledged/failed/cancelled, phase, separate location/FIT outcomes, per-test record/ACK counts, activation/readiness/location/FIT stage times). Fixed events are also added to the existing session timeline. No precise location, weather values, device IDs or credentials exported. FIT acknowledgement does not prove display rendering.
- Based on the 0.49.6 hardware diagnostic: 24 valid cache checks, seven activation ACKs, two cached location ACKs, no FIT transfers. Manual disconnect erased the feature/mode choices. This release addresses that test-control flaw, not a proven Garmin display incompatibility.

0.49.6 defaults to request-only FIT weather with selectable automatic mode, daily timestamp compatibility, and separately opted-in one-shot cached-location notification. A bounded timestamped weather protocol timeline is exported. See [WEATHER.md](WEATHER.md) for controlled 60-second timeout tests.

0.49.5 adds experimental Connect IQ binary-JSON weather and cached phone location provisioning, with structural authentication/connection diagnostics. 0.49.4 added local-only raw HTTP weather, with no external network or credentials. The 0.49.3 release separates explicit weather requests from setting confirmation after the 0.49.2 physical test. The 0.49.2 release added a separately acknowledged, opt-in weather activation setting and peer-capability diagnostics. The 0.49.1 release improves the independent current-location weather synchronization added in 0.49.0, including separate FIT forecast definitions, bounded watch requests, and credential-service diagnostics (not Garmin account login). See [WEATHER.md](WEATHER.md) for the weather data source, transport, limits and physical test instructions. Below are the call and music implementation details inherited from 0.48.1.

Version 0.48.1 improves the experimental incoming-call bridge added in 0.48.0. Acceptance and decline were confirmed on the physical Instinct 2S Solar, but the phone-to-watch alert delay was approximately six seconds. One successful rejection was classified as a failed action by the earlier diagnostic. The 0.47.3 music controls were physically validated by the user, including accurate remaining time and shorter title replacement. This release intentionally preserves that implementation. The read-only USB and historical recovery workflows are unchanged.

## Install on Ubuntu Touch

Keep the existing local database and watch recordings. Extract the full source ZIP onto the phone, enter the extracted directory and run:

```sh
bash install-phone.sh
```

The installer updates the unsigned Click and the user-session helper. Installing only the Click cannot update the Bluetooth helper. Confirm the application and helper are both 0.49.6 in Devices. Disconnect USB before Bluetooth tests.

## Physical watch test sequence

### 0. Incoming call latency and outcome regression (0.48.1)

1. Install the **full ZIP** using the command above. Disconnect USB, enable the persistent companion, and leave **Music controls** enabled if already enabled.
2. Select **Enable call controls** in Devices. The companion reconnects once to advertise GNCS alongside the existing music capabilities.
3. Wait for Connected, Phone service available, and Watch subscribed. Note whether Devices reports the signal listener or polling fallback. If the watch has smart notifications/call notifications disabled, enable incoming calls on the watch. Keep the phone awake and use two phones for testing.
4. Play a song on the Ubuntu Touch music player and verify the preview, remaining time, next and previous buttons. Have the other phone call the Ubuntu Touch number. The watch should show a generic **Incoming call** notification. Measure from when the phone first shows its ringing screen to the first visible watch call screen; write down the approximate seconds.
5. Choose Accept on the watch. Verify on the PHONE that the cellular call is answered. Audio remains with the phone or its normal audio device; this is remote call control, not a headset.
6. End that call on the handset. Make a second incoming call; choose Decline on the watch. Confirm that the phone stops ringing and the caller receives the normal network rejection behavior (which may be voicemail).
7. Make another call and answer on the phone first; any late watch command must not hang up the active call. Then disable call controls and verify music remains enabled and new rings are not forwarded.
8. Repeat the accept and decline tests with music paused or closed. Record approximate notification delays for playing and idle conditions separately. Verify playback resumes normally where the player/phone supports it, including next/previous, progress, remaining time and long-to-short metadata. Export diagnostics after testing. Send the JSON privately with the observed watch and phone outcome. The app deliberately does not collect caller names/numbers, call object paths, call IDs, raw GNCS packets or audio.

**Experimental boundaries:** one ordinary incoming cellular call only; no waiting, active, conference, multiple simultaneous calls, VoIP, SMS replies, outbound dialing or audio routing. The phone must expose oFono's GSM voice-call API to the normal user. If it does not, call service availability will remain false; no system D-Bus policy modifications or privilege escalation are performed. The phone state is reconciled in a separate worker while opted in. System-bus call-added, call-removed, state and owner-change signals wake it, retaining approximately 650 ms between successful fallback checks (slower after backend failure). The companion services bounded GNCS traffic during pending media D-Bus replies and BlueZ device/link queries while preserving non-call message order. The call action is queued once, the exact oFono service owner and call object/state are checked again before the per-call method, and an ambiguous or failed request is never automatically retried. The per-call method timeout is three seconds. Following an attempted action, same-service and same-modem fresh inventory checks for up to eight seconds from dispatch can observe acceptance or termination even after a method reply error. Missing evidence is unverified, not automatically successful. A watch acknowledgement indicates queuing, and a later observed state is not proof of causation; check the handset. No guarantee during phone suspend or while the companion is paused for sync. A small race remains between the oFono state check and its method call, since the API does not expose a conditional Answer/Hangup operation.

**Protocol references:** [Gadgetbridge pinned GNCS handler](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/NotificationsHandler.java), its NotificationUpdateMessage, NotificationControlMessage, NotificationDataMessage, NotificationSubscriptionMessage and GarminCapability definitions; [oFono VoiceCall API](https://github.com/shr-project/ofono/blob/master/doc/voicecall-api.txt). Independently implemented a bounded call-only subset. The documented modern accept/reject actions are supported; message reply and unverified legacy action codes are deliberately refused. Watch behavior and system-bus access in the new release are not proven by simulated tests.

### Call latency diagnostics (0.48.1)

The Devices screen separates observed accept/decline outcomes, method errors and notification delivery. Exported JSON contains a fixed set of relative monotonic durations under `call_latency`. Each stage has `samples`, `total_ms`, `max_ms`, `last_ms`; mean is total divided by samples. Missing stages mean no usable measurement was obtained, not zero delay.

| Stage | Measured interval |
|---|---|
| signal_to_detect | Receipt of a matching incoming-call signal to confirmed inventory detection |
| detect_inventory | Inventory query duration for a newly detected incoming call |
| detect_to_update | Confirmed detection to GNCS ADD transmission start |
| update_write | Duration of GNCS ADD transmission |
| update_to_ack | ADD transmission start to matching protocol acknowledgement |
| update_to_attributes | ADD transmission start to first matching watch attribute request |
| attributes_to_data | Attribute request to data response transmission start |
| data_to_ack | Data transmission start to correlated protocol acknowledgement |
| detect_to_attributes_ack | Confirmed detection to first correlated attribute-data acknowledgement |
| action_queue | Watch action enqueue to worker dispatch |
| action_method | Dispatch, including call revalidation, to method result |
| action_to_observed | Dispatch to subsequent confirmed phone call state |

UPDATE and DATA acknowledgements have no unique notification correlation ID. Ambiguous or overlapping acknowledgements are counted but excluded from latency measurements. `call_signal_detected` and `call_poll_detected` distinguish matched signal-driven discovery from polling. `call_method_errors`, `call_method_timeouts`, observed accept/reject, observed-after-error and unverified outcomes separate method response from subsequent state. These times don't include the interval from the operating system call screen to signal receipt or from the watch acknowledgement to display rendering. Only the physical test can measure that full delay. The measurements do not collect absolute call timestamps or caller identities.

### 1. Historical recovery first

1. Open Devices and find the paired watch in Bluetooth.
2. Select **Recover activity summaries (ExploreSync)**, not **Recheck ExploreSync history**. Allow up to six minutes.
3. Examine **Activity references returned as tracks** and **Alternative TRACK retrieval**. The cached Health Snapshots should not require reclassification unless their versions changed. A missing-sport TRACK triggers independent point, summary, statistics and second sport requests. The successful Activity reply must match the requested reference. Only well-supported activity summaries are imported; generic, incomplete or inconsistent tracks remain deferred. Previously classified snapshots remain cached.
4. Check Activities and export diagnostics. A new summary is a successful recovery only if it corresponds to an actual recorded workout. A TRACK reply alone is not proof of an activity; no route is fabricated.

### 2. Persistent session

1. Select **Enable persistent companion connection** under the paired watch.
2. Wait for Connected. If the watch requests phone pairing, use the normal operating system pairing procedure; do not delete the existing pairing or reset the watch merely to test this feature.
3. Close openExpress UT and verify the link remains available when the phone is awake. Briefly disconnect Bluetooth or move the watch out of range; return and allow reconnect backoff (5 seconds to 5 minutes).
4. With companion enabled, run a standard Bluetooth sync in the app. The companion should release the link for sync and reconnect afterward.

### 3. Music controls

1. Select **Enable music controls** (separate opt-in).
2. Open a phone media player that exposes an MPRIS session. Start playing music. A player that does not advertise an MPRIS interface cannot be controlled by this feature.
3. Open Music Controls on the Garmin watch (usually from its CTRL menu). Note how long the initial metadata takes to appear. Test pause/resume and volume as before.
4. Press Next **once**, check the phone track and watch metadata, then wait at least five seconds. Press Next again and repeat. Press Previous once early in a track, then once after ten seconds of playback. Wait at least five seconds between commands. This allows each outcome to be observed independently.
5. On Devices, read **Music command results**. A dispatched command was accepted by the phone player; changed means a track ID or identifying metadata changed, restarted means the same identifiable track position moved back, unchanged means neither was observed within four seconds, unverified means there was insufficient evidence, and superseded means another command arrived before resolution. These are observational results, not guarantees of causation.
6. Export diagnostics while connected, then disable music controls and disconnect companion. Export a second report to check retained counters.


MPRIS property/owner signals trigger cache refresh, with a one-second polling fallback. Static metadata or playback changes are sent promptly; position-only refreshes are limited to two seconds. A track change command is never automatically repeated. Music actions target the currently selected MPRIS player (playing preferred; then paused). Volume is adjusted in player-level increments, not system or headphone volume. The helper does not start media players or download music. Metadata goes only from the local player to the chosen watch during opt-in use; it is not written to the app data or diagnostic export. Diagnostics contain structural status and counters rather than media content. The live counters are cumulative over the helper instance. The last meaningful structural report survives a helper restart. First metadata timing begins when the Garmin session object is created, not when Bluetooth is first requested; connection timing covers the complete connection and handshake.

### 4. Music preview timing regression

1. Play a local song of known duration in the standard Ubuntu Touch Music app; wait 20–30 seconds before opening the watch's music preview while scrolling glances.
2. Check that the progress indicator advances and the remaining time is nonzero and decreases. Pause for five seconds and check that progress stops; resume, then skip to the next track and check the new duration.
3. If remaining time still reads +0:00, check **Music timing** in Devices (duration and position availability). Export diagnostics while playback is in progress, without sending the music file or private title.
4. The timing report distinguishes a missing length, a zero/stalled position, successful direct and fallback reads, observed position increases, watch update acknowledgments, a confirmed nanosecond position correction and default playback-rate usage. On a nonstandard source, allow several seconds of uninterrupted playback for two timing observations to confirm the unit conversion. In Devices, Music timing should display Nanosecond position corrected. No playback position or duration values are stored in the report.

The community [GarminSupport.java](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/GarminSupport.java) sends track metadata before playback state. The [MPRIS Player interface](https://specifications.freedesktop.org/mpris/latest/Player_Interface.html) defines Position in microseconds and does not guarantee a PropertiesChanged signal for progression. The helper uses separate track and playback updates and directly queries timing. The 0.47.2 compatibility path corrects a verified nanosecond position before submitting it to the watch; duration remains in the standard microsecond units. If Rate is absent, playing defaults to 1x and paused to zero. If a player omits duration or position, unavailable timing is reported instead of synthesizing it.

### 5. Shorter track title regression (0.47.3)

1. Play a song with a long title, then skip to a short title. Open the watch music preview before and after the change.
2. Confirm that no characters from the earlier title remain. Repeat with shorter artist and album names, then return to the longer title. Try an automatic end-of-track transition if convenient.
3. Confirm that the already-verified remaining time and progress are still synchronized. Export diagnostics if a suffix remains; the aggregate metadata_text_padded_fields and metadata_text_padded_updates counts indicate if the compatibility path was used.

The workaround is intentionally scoped to the text fields, using the previous metadata in the current session. It does not alter playback position, duration, refresh intervals or other Bluetooth services. First update after reconnect has no prior field length to use. The user subsequently verified it on the physical watch in 0.47.3.

## Implementation and limitations

Only one Bluetooth lease is maintained by the existing helper. Normal sync requests temporarily release it. Reconnection is automatic while the system allows the user-session helper to run; no suspend inhibitor is used. Recovery remains read-only. Track-derived summaries can lack original FIT samples and GPS tracks; ambiguous data is never converted into workouts. The watch must actually implement the relevant Garmin GFDI media commands and support this handshake. This is not a certified Garmin Connect replacement. Hardware compatibility is still unverified by the automated tests.

Protocol reference: pinned community implementation of [MusicControlMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlMessage.java), [MusicControlCapabilitiesMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlCapabilitiesMessage.java) and [MusicControlEntityUpdateMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlEntityUpdateMessage.java); [MPRIS specification](https://specifications.freedesktop.org/mpris/latest/).

The new regression tests simulate the peer and player; they do not prove on-device behavior. Keep the existing USB route as a fallback.


## Find My Phone (experimental, 0.52.0)

Enable this separately for the selected watch. Capability bit 8 and GFDI
5039/5040 implement start and cancel. The existing audio route and volume
are used; alerts stop after at most 30 seconds. See HARDWARE-TEST-0.52.0.md.
