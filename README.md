# openExpress for Ubuntu Touch · 0.52.11

# 0.52.11 · OpenStore review candidate

- Retain `openexpress.private` and the existing private data directory; public project maintainer identity and support through GitHub Issues (noreply address is not a support mailbox).
- Keep the Click confined with unchanged empty policy groups. Optional USB/MTP, experimental Bluetooth and report helpers remain separate user services; the OpenStore path requires administrator review, not a confinement workaround.
- `install-store-helpers.sh` explicitly prompts the user and verifies the registered Click metadata and application source against the matching, separately signature-verified complete release before installing services. It never reinstalls the Click or changes system trust.
- Add [OpenStore submission guide](OPENSTORE.md), [privacy notice](PRIVACY.md), [backup and migration plan](MIGRATION.md), and [synthetic screenshot capture](SCREENSHOTS.md). The demo fixture runs in a fresh temporary home and never uses personal FIT data. Official review and actual device screenshots remain pending. See [candidate tests](OPENSTORE-TEST-0.52.11.md).
- Add automated local packaging/preflight, demo and backup tests. `review-openstore.sh` runs the official `click-review` when installed; unavailable tooling is a visible failure, not approval.
- 0.52.10 trusted installation and keyboard fix remain confirmed by the owner. On 2027-01-01, the owner confirmed signing and trusted installation of 0.52.11 on the phone: [hardware test](HARDWARE-TEST-0.52.11.md). Individual startup/service/feature tests and OpenStore review remain pending. No new Garmin protocol changes.

# 0.52.10 · Dismiss search keyboard on rotation

- Fix the reported search-field focus/keyboard lifecycle: tapping an empty
  Settings, Devices/status or FIT archive search field and turning the phone
  could leave the on-screen keyboard visible after rotation.
- Subscribe to Qt Screen orientation changes and use view-width changes as a
  fallback. Release the search field to a non-text focus target and request
  keyboard hide immediately, then once more after the rotation settles.
  A newly focused search cancels the delayed request. On resume, finish a
  pending dismissal; do not hide an unrelated page's keyboard.
- Keep the sticky search bar, entered text, matching results and per-page
  search queries unchanged. Height-only keyboard layout changes do not
  dismiss the keyboard. Existing Enter, Escape, page navigation and action
  handling share the same focus cleanup.
- Add a [search keyboard regression and phone test checklist](SEARCH-KEYBOARD.md).
  The Qt syntax parser and mock lifecycle tests pass. On 2027-01-01, the
  device owner confirmed successful signing, trusted installation and the
  original keyboard rotation bug fixed: [hardware test](HARDWARE-TEST-0.52.10.md).
- No changes to Garmin sync, watch configuration, health data or the
  temporary-trust signing/install protocol.

# 0.52.9 · Trusted installation on a read-only phone

- [0.52.8 physical test](HARDWARE-TEST-0.52.8.md): owner reported full signing
  success; native policy and cryptographic verification passed inside a private
  mount namespace, Click registered as 0.52.8 and all three services, Python
  import and mobile.state() passed. The system user-bus and old AppArmor
  cleanup warnings recurred; they were not signature failures.
- Add an explicit --temporary-trust PUBLIC_KEY FULL_FINGERPRINT mode to the
  phone installer for signed releases. Validate the full key pin before
  privilege, stage a root-owned copy and policy, preserve existing trust
  files, require a different private mount namespace and read-only binds,
  require native debsig verification and invoke Click without any bypass.
  Clean up the temporary mounts and verify registration before helper updates.
- Retain the normal session-bus probe and visible system-hook diagnostics.
  No cache deletion, system remount, permanent trust enrollment or
  unauthenticated fallback. Hook warning root causes remain unconfirmed.
- No changes to Garmin sync, watch configuration, health data or AppArmor.
  The integrated 0.52.9 signing and temporary-trust install need device testing.

# 0.52.8 · Direct GnuPG signing verified on phone

- 0.52.7 on-device test: policy selection passed, but the debsigs-generated
  signature failed native verification (exit 13). A diagnostic using direct
  GnuPG signing over the three Debian archive members then passed both gpgv
  and debsig-verify 0.29 in Noble Libertine on 2027-01-01.
- Replace debsigs with direct binary OpenPGP signing and ar insertion;
  keep all original Click member bytes and forbid unexpected layout.
  Verify the embedded signature with the pinned public key, then require
  the native policy verifier and full detached ZIP signature as before.
- Use terminal loopback passphrase prompts for both signatures; correct
  debug verbosity on native failure. The private key remains on the phone.
- See [the device test](HARDWARE-TEST-0.52.7.md) and [signing instructions](SIGNING.md).
  The full 0.52.8 signing and trusted installation still need testing.
  No Garmin, watch configuration, health data or AppArmor changes.

# 0.52.7 · Correct native verification policy

- 0.52.6 phone test: Libertine and the owner-controlled signing key worked;
  the embedded origin signature was generated, but debsig-verify 0.29 returned
  exit 12 (no applicable policy). The failed release was not published.
- Generate the current HTTPS policy namespace and consistent long issuer key
  IDs for Origin, Selection and Verification; use a simple policy name. The
  public keyring is still restricted to the independently validated full
  fingerprint. Native verification remains mandatory.
- Show a verbose native verifier trace, plus detailed debug output on
  failure. Verify the detached ZIP using gpgv with the same pinned public
  keyring, without starting an additional GPG agent.
- Add sign-phone.sh to sign directly from the native phone Terminal through
  the selected Libertine container, using the existing signing key.
- No changes to Garmin sync, watch configuration, health data or AppArmor.
  The development ZIP remains unsigned until the maintainer signs it.
  See [SIGNING.md](SIGNING.md).

# 0.52.6 · Owner-controlled native Click signing workflow

- Introduces a maintainer-held OpenPGP key workflow using debsigs origin signatures
  and native debsig-verify. The signer verifies the package in an isolated policy
  and keyring before emitting signed output. The entire signed-release ZIP also
  receives a detached OpenPGP signature to authenticate helper code and installers.
- Adds explicit public-key/fingerprint enrollment, with no silent trust-store
  changes, no automatic system remount and no security-policy bypass.
- Phone and ADB installation now reject unsigned Clicks by default; only the
  explicit --allow-unsigned development option permits genuinely unsigned builds.
  A signed Click with unknown/invalid signature never falls back to unsigned.
- No release private key is held by this build environment. The GitHub 0.52.6 ZIP
  is signing-ready, not a trusted signed package; the owner must sign it on a
  secure workstation and verify phone enrollment. See [SIGNING.md](SIGNING.md).
- [0.52.5 phone installation and startup passed](HARDWARE-TEST-0.52.5.md).
  No watch configuration or sync changes in this version.

# 0.52.5 · User-session Click installation and verification

- Both phone and ADB installers target the logged-in user instead of all users.
  Resolve and test the existing D-Bus session; pass just its address and runtime
  directory through sudo, without starting a replacement D-Bus daemon.
- Verify the packaged Click SHA-256 and manifest before privilege escalation;
  verify the registered version and app directory before updating helpers.
  If registration is missing, retry registration for this package and user only.
  Nonzero install/registration failures stop the upgrade.
- The development Click is still unsigned: signature warnings remain expected.
  An integrity checksum is not a trusted signature. Unresolved system D-Bus
  and AppArmor cleanup warnings remain visible; no security policy, cache,
  system package or activity data is removed or bypassed by the installer.
- 0.52.4 hardware feedback: the app launched with the correct version and
  all three helper services active; Python import and mobile.state passed.
  Click list did not return the application. The 0.52.5 phone installation passed on 2027-01-01; see
  [hardware test](HARDWARE-TEST-0.52.5.md). Existing Health/Calendar and search fixes retained.

# 0.52.4 · Fixed search for Settings and device status

- A search field stays above the scrolling list on Settings, Devices and
  the FIT archive. It filters live cards by titles, descriptions, section
  and device-group names. Case and German diacritics are accepted.
- Search also finds collapsed diagnostic details and displays matching lines;
  the original card can still be opened for full details. Search does not
  reveal raw FIT values unless raw preview was explicitly enabled.
- Per-tab queries are retained until cleared; opening a FIT file clears its
  list search. Matching items keep their original group headings and actions.
  No results shows an actionable instruction to change or clear the query.
- Existing Calendar and Health date refresh, Bluetooth sync and data handling
  retained. Phone keyboard and scrolling behavior require hardware testing.

# 0.52.3 · Health tab date and chart refresh

- Health overview and daily detail now follow the local date at midnight
  and after Ubuntu Touch resumes. Calendar retains the 0.52.2 rollover fix.
- Today's daily view recomputes cached charts on resume and once per minute
  while in the foreground, so the rolling six-hour chart advances even
  without new FIT files. Skip overlapping requests and active scroll gestures.
  Keep stable health rows to preserve the visible position.
- A manual Refresh health data action scans the local inbox; the Today
  action returns from a historical day. Snapshot, statistics and measurement
  editors are not automatically changed by the rollover.
- Hardware feedback (0.52.1, 2027-01-01): 180 solar references selected,
  178 known, 2 newly imported, zero failures or remaining references.
  Phone chart showed zero-only readings; native watch display remained
  unchanged. The native watch display is not controlled by this refresh.
  Solar import and watch protocol behavior are unchanged.

# 0.52.2 · Automatic calendar date rollover

- On a change of the phone's local calendar date, automatically select today
  and update the calendar month/year heading, grid, date summary and date-specific
  actions. This includes midnight, month/year rollover, and resuming after sleep.
- Historical selections remain available until the next local date change; the
  Today button continues to work. A rollover does not change an open measurement
  draft, health detail or statistics page. Background scans cannot restore the old
  calendar date.
- Tested via the calendar JavaScript regressions and Qt 5 syntax check; physical
  Ubuntu Touch overnight testing remains pending. No changes to Garmin sync or
  stored recordings.

[All development builds](builds/README.md) · [0.52.1 complete ZIP](builds/0.52.1/openExpress-UT-0.52.1.zip) · [Click package](builds/0.52.1/openexpress.private_0.52.1_all.click) · [SHA-256](builds/0.52.1/SHA256SUMS) · [Hardware tests](HARDWARE-TEST-0.52.1.md).

**Hardware status:** Bluetooth solar import confirmed on Instinct 2S Solar: 56 available and selected, 20 new, 36 already known, 0 remaining, 0 failures; complete for the exposed references. Current solar intensity on the physical watch is not yet displaying as expected; native watch six-hour graph and daylight comparisons remain pending. Find My Phone implementation is unchanged; 0.52.0 was hardware-validated. Historical sports activity recovery and watch weather rendering remain experimental and unresolved.

# 0.52.1 · Complete exposed solar history

- Instinct 2S Solar: select all type-58 solar references in returned
  catalog views, without the 32-reference exploratory limit. The older
  cap remains for unrelated optional types. Keep per-file size, CRC,
  filesystem and storage checks; completed imports remain checkpointed.
- New structural solar coverage counts and completion status. The
  0.52.0 diagnostics showed 50 references, 32 imported, 18 limited.
- Add a rolling six-hour comparison chart on the phone for today's
  data, including cross-midnight samples, and yearly solar sample
  coverage. No missing samples are substituted with zero.
- Find My Phone Bluetooth/audio implementation unchanged after the
  successful three-request/three-cancel hardware test. Existing
  message counter, music, calls and other settings retained.
- Garmin's native six-hour glance is firmware-managed; no speculative
  writes to the watch. See [HARDWARE-TEST-0.52.1.md](HARDWARE-TEST-0.52.1.md).

# 0.52.0 · Find My Phone and solar intensity

- Experimental, explicit per-watch Find My Phone capability: handle GFDI
  requests/cancellation, capped local PulseAudio alert, stop on cancellation,
  timeout, opt-out or disconnect. If call monitoring is enabled, observed
  calls interrupt the alert. No forced speaker volume or media commands.
- Read Garmin FIT solar-charge message 318 from valid type 58 Device logs
  using timestamp and scaled intensity, preserve FIT files, deduplicate
  timestamped readings, display daily charts and period trends. USB Device
  directory discovery and bounded Bluetooth subtype 58 retrieval on the
  Instinct 2S Solar. Data exposure depends on the device.
- Export structural alert and solar import diagnostics. Existing companion
  features and 0.51.4 persistent message counter refresh retained.
- Real device testing is pending. See [HARDWARE-TEST-0.52.0.md](HARDWARE-TEST-0.52.0.md).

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

## 0.51.0 · Smart notifications (experimental)

Adds an independent opt-in for existing and live phone message-menu notifications on the paired Garmin watch, including phone-side dismissal reconciliation. Retains the 0.50.1 call/SMS music recovery, music controls, call controls and existing experimental weather and history paths. Read-only notification mirroring, at most 16 active items, privacy-filtered diagnostics schema 18. Actual watch rendering and Ubuntu Touch indicator behavior require physical validation.

**Install the complete ZIP**, not the Click alone. See [notification design](NOTIFICATIONS.md) and [Instinct 2S Solar hardware tests](HARDWARE-TEST-0.51.0.md).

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

Offline Garmin activity viewer with optional read-only USB Mass Storage and MTP importer and experimental Bluetooth LE synchronization. Unofficial preview targeting Ubuntu Touch 24.04-1.x. Independent adaptation of [openExpress](https://github.com/TomaszBojanowski/openExpress) by Tomasz Bojanowski (0.19.0 metadata). Unaffiliated with Garmin and upstream. See [changes](CHANGELOG.md).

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

## Install or upgrade from an older release

Back up the private inbox and database, disconnect the watch, and close the old app. Use the complete ZIP to update all helper services.

**On the Ubuntu Touch phone:** extract the complete ZIP and open a normal Terminal in the extracted directory, then run

```bash
bash install-phone.sh
```

This verifies the Click checksum and manifest, checks the active user D-Bus session, installs for that user and verifies the registered version before installing USB, Bluetooth and report helpers. Run the script as the normal user, not sudo. The default path requires a native trusted signature. For the unsigned development ZIP, explicitly use `--allow-unsigned`; the signature warning remains expected. Verify the complete signed ZIP first and enroll the independently confirmed public key as described in [SIGNING.md](SIGNING.md). No root-filesystem remount, system APT install, security-policy modification or system package upgrade is performed. When a library is missing, the dependency installer needs an internet connection to retrieve authenticated Ubuntu Noble packages using an isolated APT configuration. See [dependency notes](DEPENDENCIES.md) and [installation troubleshooting](INSTALLATION.md).

**From an Ubuntu PC:** connect one unlocked Ubuntu Touch phone in developer mode and run

```bash
adb devices
bash install-adb.sh
```

The ADB installer stages the complete package, validates its checksum and uses the same user-session Click installer as the phone. Do not run this ADB installer from the phone's terminal. The package ID remains openexpress.private, and the installer does not erase the inbox. Both installation scripts accept `--offline` to skip new network downloads; existing working system or local dependencies are reused.

**Viewer only** – if an old helper is installed, disable both helpers first using the removal commands below. Installing the Click alone does not upgrade or stop existing helpers. On the phone, install just the app using

```bash
bash install-click.sh ./openexpress.private_0.52.11_all.click
mkdir -p ~/.local/share/openexpress.private/inbox
cp sample.fit ~/.local/share/openexpress.private/inbox/
```

Open Activities and tap Scan inbox. The synthetic example shows 5.00 km, 0:30:00 and 83 m of ascent. Remove sample.fit after testing. Copy personal FIT files with distinct names into the same inbox. The viewer accepts loose FIT files and Activity, HSA, Monitor, Monitoring, Sleep, HRVStatus and Metrics directories (also nested under GARMIN), with a 16 MiB per-file limit. Tap a row for details. Only recorded fields are shown. Activity and Health Snapshot lists sort newest first by the original FIT file_id.time_created in the phone's local time zone, never by the phone's file creation, modification or import time. If that field is missing, use the FIT recording start when available; undated files appear last. Weekly totals still use the actual activity start (falling back to the FIT creation time). Daily charts use their measurement timestamps. Tap Filter to cycle sports. Settings persist automatically.

## GPSMAP Bluetooth GPX import and handshake diagnostics (0.31.0)

Open Devices → GPSMAP Bluetooth · Experimental, select **Discover and pair GPSMAP**, then select a freshly observed unpaired identity in the live list. BlueZ uses its existing system pairing agent if a PIN or confirmation is needed. Repeat for a second identity. Each paired identity is independently selectable by address suffix; no addresses are automatically merged or paired, and existing bonds are not removed. You can also pair in Ubuntu Touch settings. Use **Discover and import recorded tracks** to select a bonded GPSMAP (even if it is currently disconnected) and wait for that exact identity to be observed or connected, or explicitly pair and import from a fresh unpaired identity. The helper keeps the discovery client alive through the transfer and releases scanning once services are verified. No automatic switching to another identity. Check Bluetooth capabilities before attempting raw GPX import (requires advertised standard Bluetooth FTP) or recorded-track conversion (requires compatible legacy Garmin BLE GFDI). Both save to Downloads/openExpress-UT/GPX/FromDevice. For a persistent handheld pairing screen, use the new Multi-Link RX, TX and legacy GFDI handshake tests; start with RX. The tests download no files and show the last stage reached. For repeated BlueZ connection timeouts, use Connect GPSMAP (keep connected) first. The helper requests a temporary LE discovery session and shows whether a fresh update for the selected GPSMAP was received, plus recognized BlueZ error reason codes. Absence of such a report does not prove that the handheld is not advertising. Use Start Garmin sync and inspect files to test the phone-initiated setup with a requested clock response and catalog-only inspection. Following successful RX and TX tests, the new Observe companion connection option holds the session for 60 seconds; Inspect available Garmin files requests only the GFDI directory and displays type/count metadata. GPSMAP 66i Bluetooth compatibility is not verified; Garmin Explore synchronization itself is not implemented. See [GPX-BLUETOOTH.md](GPX-BLUETOOTH.md).

## Garmin GPSMAP 66i and GPX transfer (0.22.0)

Open Devices → Handheld GPS · GPX. Copy tracks, routes and waypoints from a verified Garmin USB mass-storage volume to Downloads/openExpress-UT/GPX/FromDevice. Stage your own GPX files under Downloads/openExpress-UT/GPX/ToDevice and confirm each upload individually to the GPSMAP 66i; uploads require an explicitly writable mount. See [GPX.md](GPX.md) for setup, constraints and safe eject. USB GPX import has been confirmed on a physical GPSMAP 66i; upload remains unverified. Bluetooth support is experimental and documented above. Maps and inReach services are not supported.

## Export health reports as PDF (0.21.0)

Open **Health → Today** or choose a date from Calendar, then tap **Export health report as PDF**. For a weekly, monthly or yearly report, open **Statistics**, choose the period and navigate to the desired week, month or year, then use the same export action. The button appears once the report has loaded. The file is generated independently of the USB and Bluetooth import helpers; no connected Garmin device is required.

The report is saved in `~/Downloads/openExpress-UT/HealthReports/`. The filename contains the report type and original inclusive recording dates. The app displays progress, the resulting path or a failure message. Open or share the PDF using the phone's file manager or PDF viewer. Repeat exports get a new numbered filename rather than replacing an earlier report. The generated document uses A4 portrait pages with vector charts, English or German according to the app language, and metric units regardless of the activity-unit preference.

Reports use the same locally validated/cached data as the on-screen Daily Health or Statistics views. All available daily and period health graphs are included: watch metrics, tracking counters, fitness/training/recovery estimates, blood pressure, pulse and body measurements (including manual entries); daily sleep stages and the most recent 20 same-day blood pressure pairs are included when available. Period reports also include aggregate imported-activity graphs, without GPS routes or locations. Individual Health Snapshot detail screens are not a separate PDF export in this release. The report distinguishes actual measurements, mean/total/latest trends and incomplete or calculated counters; missing values are not invented. A period containing no supported data produces a report marked as such. Exported PDFs contain sensitive health information; they remain on the device unless you choose to share them.

Install the complete release ZIP, not just the Click package, to install/update the independent `openexpress-report.service`. It uses only Python's standard library; PDF generation works offline, even if neither Garmin sync service is available. If PDF export says the helper is offline, rerun `bash install-phone.sh --offline` or check:

```bash
systemctl --user status openexpress-report.service --no-pager
journalctl --user -u openexpress-report.service -n 30 --no-pager
```

If needed, restart the service using `systemctl --user restart openexpress-report.service` and retry the export. An interrupted or expired export is not automatically replayed.

## Manual measurements (0.20.0)

Open **Health → Manual measurements**, or select a date in **Calendar** or **Daily health** and choose **Enter / edit measurements**. Choose blood pressure (systolic and diastolic in mmHg, optional pulse in bpm), standalone pulse (bpm), or weight (kg, decimal point or comma). Enter the actual local measurement date and time (24-hour clock, optional seconds); the selected date and current time are filled in for new entries. Save, or tap a saved entry to correct its date, time or values. Delete requires confirmation. Other dates with manual entries are listed below the current day. No Garmin hardware or account is required.

Manual records live in the private SQLite database at `~/.local/share/openexpress.private/openexpress.sqlite`, separate from the original imported FIT/CSV files. They are always included in your personal reports. Exact duplicate manual entries are rejected; matching manual and selected imported measurements are deduplicated by actual recording time and values, with the established conflict rules. Clearing report selections does not remove manual entries. Backup the private app data directory (including the database and inbox) when the app and helper services are stopped.

Daily graphs show actual intraday readings. Weekly and monthly weight graphs use each day's latest weight; blood pressure and pulse graphs use recorded daily means. Annual graphs use monthly means of those daily values, equally weighting each recorded day in the annual summary. Pulse entered alongside blood pressure is kept separate from standalone pulse and watch heart rate; no missing pulse or body composition is inferred. Missing days and months stay blank. Validation checks formatting and supported storage ranges, not medical interpretation. No cloud upload or new dependencies.

## Garmin Index BPM blood pressure monitor (0.19.0)

**Local file import and graphical viewing are supported; direct device synchronization remains experimental.** Garmin documents both Bluetooth (primary owner) and Wi-Fi synchronization through Garmin Connect, and standalone measurements without pairing ([Index BPM FAQ](https://support.garmin.com/en-US/?faq=M5DK0BeC4q0aaOT14V9DE8), [pairing instructions](https://www8.garmin.com/manuals/webhelp/GUID-E72F728A-C9B4-4294-967D-EA17F5462A5C/EN-US/GUID-99CCA2A3-0C1A-4492-B96E-C9878CEDD9D1.html)). Direct local Wi-Fi is not implemented. Bluetooth uses the existing experimental legacy GFDI file transfer; whether Index BPM firmware advertises that protocol and permits independent authentication has **not** been verified on physical hardware. No attempt is made to bypass authentication. Garmin's secure pairing may prevent independent sync.

- Open **Devices → Garmin Index BPM** (also accessible through Health → Blood pressure). Copy a blood pressure report into the private inbox:
  
  ```bash
  mkdir -p ~/.local/share/openexpress.private/inbox/BloodPressure
  ```
  
- **CSV:** Garmin Connect web → Health Stats → Blood Pressure → choose date range → Export CSV (requires a Garmin Connect account only for that optional export; openExpress never logs in). See [Garmin's blood pressure export instructions](https://support.garmin.com/en-GB/?faq=xRPgRYHc2Y8gctwsnqDum5). The parser supports the reported English Garmin format with grouped dates such as year/abbreviated English month/day, Time, Reading (Sys / Dia), Heart Rate, Category, Notes ([reported export layout](https://forums.garmin.com/apps-software/mobile-apps-web/f/garmin-connect-web/387327/csv-export-from-blood-pressure-data-incorrectly-formatted)). Category and notes are ignored. English ISO Date/Time with separate Systolic, Diastolic and optional Pulse columns is also accepted, so you can manually write readings from a standalone monitor into an offline CSV without any cloud account: header `Date,Time,Systolic,Diastolic,Pulse`, then one row per actual measurement with ISO date (YYYY-MM-DD), local time (HH:MM), integer mmHg and optional bpm. Localized and ambiguous formats are not guessed. CSV import was tested with synthetic reports matching the documented/reported format, not a physical monitor's real export.
- **FIT:** validated FIT file type 14, public blood_pressure message 51. Fields 0/1 provide the paired integer mmHg readings, field 6 optional pulse in bpm, #253 absolute measurement timestamp, #9 file-local profile index, and #8 optional status. Explicit error-status records, invalid/partial pairs and missing absolute timestamps are omitted. No pressure or pulse value is inferred, and unavailable pulse stays unavailable. See the [public Garmin FIT SDK profile](https://github.com/garmin/fit-python-sdk).
- **Experimental Bluetooth:** install the complete ZIP (app plus helper); pair your own device securely through system Bluetooth settings if the monitor permits it, and select the bonded device under Devices → Bluetooth. Garmin documents single-phone pairing restrictions; do not remove a working pairing just to test this feature unless you intend to change the paired phone. If it exposes the existing supported GFDI service/directory, type-14 files can be read and saved atomically to the BloodPressure folder. These files are counted separately from activities. An unsupported protocol or additional authentication is reported as an error, not a successful sync. Simulated transfer covered; actual Index BPM Bluetooth support is unverified.
- **Source selection:** after Refresh blood pressure files, the first warning-free, identified single report is included automatically; otherwise open the correct file/profile and select **Include in my health history**. Only include your own readings. New or replaced reports are never automatically added to an established selection. Exact duplicate file copies are listed once; identical pressure pairs at the same time are deduplicated; different pairs at a shared minute are retained as distinct readings (their exact order may be unknown), and conflicting pulse readings for the same pair/time are omitted. Scale and pressure sources have separate selections and private caches.
- **Daily Health:** original local measurement times, paired systolic/diastolic values in mmHg on a common axis, pulse in bpm on its own graph, observed means/ranges and individual recent readings. Missing pulse is not replaced by a watch value.
- **Calendar:** dedicated blood pressure ring marker; selecting a day shows the count and latest pair (or marks a tied time), with pulse when recorded with that pair. Pressure-only dates appear in the Health list and calendar.
- **Weekly/monthly statistics:** paired daily arithmetic means of valid measurements, independent daily means of recorded monitor pulses, preserved gaps, actual measured value ranges, and latest dated readings. **Annual:** monthly means of recorded daily means; overall annual means give each recorded day equal weight. No invented measurements, prognoses, blood pressure categories or medical recommendations.
- **Limits:** 2,048 local pressure files (4 MiB each), 20,000 measurement rows per file, 4,096 listed file-local profiles, 100,000 combined rows. Delete the corresponding original local file to remove its readings from the active history; the next scan discards obsolete cache entries. No new runtime package, new network service, automatic cloud connection or cloud upload.

## Garmin Index and Index S2 scale measurements (0.18.0)

**Direct Wi-Fi synchronization is not implemented.** Garmin documents the Index series as sending measurements over Wi-Fi to a Garmin Connect account ([Wi-Fi setup](https://support.garmin.com/en-US/?faq=elVBxS5Rfb4uEp7plmwPhA)). No verified local scale-to-phone protocol is available. The app does not discover scales, alter network settings, log into Garmin Connect, or send weight data to any server.

Open **Devices → Garmin Index / Index S2** (also accessible through Health → Scale measurements). Copy existing files into the private inbox subdirectory:

```bash
mkdir -p ~/.local/share/openexpress.private/inbox/Scale
```

- **Weight CSV report:** if you already use Garmin Connect with your scale, export through the web interface under Health Stats → Weight → date range → Export. See [Garmin's data export instructions](https://support.garmin.com/en-US/?faq=W1TvTPW8JZ6LfJSfK512Q8). This export requires Garmin Connect and is not an offline scale-sync method. The app supports English Weight reports with explicit kg or lb units, date-heading rows and Date/Time rows (ISO or English abbreviated month dates). Localized/ambiguous formats and unknown mass units are not guessed.
- **Weight FIT:** if you have an authorized local FIT file, the viewer accepts CRC-validated FIT type 9, message 30. The original measurement timestamp and recorded weight, BMI, body fat, hydration, muscle and bone mass are read using the [public FIT SDK profile](https://github.com/garmin/fit-python-sdk). It does not retrieve the file directly from the scale.
- Tap Refresh scale files, then select an individual file/profile. See actual recorded values and 7-, 30-, and 365-day charts ending on the last recorded date in the selected file. The CSV's original local dates/times and FIT's recorded timestamps are used, not import time. Mass values are normalized to kg.
- Each report remains separately viewable. FIT profile indices are file-local; unassigned FIT records are shown individually. Only put exports you are authorized to view in this folder. Open a report/profile and tap **Include in my health history** to combine readings from your own selected sources for Daily Health, Calendar and Statistics. One available, identified source with no import warnings is automatically included on first scan; if several sources or an unassigned FIT reading exist, select your own reports explicitly. Newly added or byte-changed files are never silently added to an established selection. Exact copies have the same identity and are listed once. Use **Remove from my health history** to exclude a source, or **Clear included sources** to reset selections without deleting files.
- **Daily Health:** Body measurements shows the last observed value per metric on the selected day, its original recording date/time, count, actual range for multiple recordings, and discrete intraday chart. Previous days are not filled forward.
- **Calendar:** a blue rounded marker distinguishes scale readings from watch wellness, activities and snapshots. Selecting a date shows scale recording count and latest measured values, including days with no watch recordings. Tap Body measurements to open the corresponding Daily Health view.
- **Weekly/monthly statistics:** daily latest measured value for each of the six metrics, with recorded-day coverage, average and range of daily values, and change between the first and last observed dates in the period.
- **Annual statistics:** 12 month positions; each monthly point is the mean of latest daily measurements in that month, with whiskers spanning the range of those daily values. The yearly summary weights recorded days equally. Months without observations are blank, and no data from outside the chosen period is carried in. Mass and percentages are never summed.
- Overlapping included reports are deduplicated at the same recorded time and field. Complementary fields are retained; contradictory fields at the same recorded time are omitted with a conflict count rather than arbitrarily chosen. Distinct FIT timestamps during a daylight-saving repeated hour remain distinct. CSV times are original wall-clock times without timezone offsets. Approximate timestamp matches are not assumed. Only select sources for the same person; a FIT file-local profile index does not prove identity across reports. All body measurements remain local and use metric units.
- The parser reads at most 64 files (4 MiB each), 20,000 measurement rows per file, and lists at most 256 profiles. The combined history is limited to 100,000 rows; the app asks you to reduce selections if exceeded. A private SQLite cache avoids repeatedly parsing unchanged files. Remove original files to remove them from the active history; the next scan discards obsolete cache entries. No account credentials, new dependencies or network service are required.

Automatic local Wi-Fi sync remains blocked pending a verified, compatible protocol and hardware testing. This is a local import/viewer foundation, not a scale pairing or sync implementation.

## Weekly, monthly and yearly statistics

Open **Statistics** from Home, Activities, Health, or a selected Calendar date. Choose Week (Monday–Sunday), Month (calendar month), or Year (January–December). Use previous/next to browse historical periods, or return to the current period.

**Year view:** charts have 12 month positions (01–12). Activity and activity-tracking bars (steps, distance walked, estimated floors, calories, intensity minutes) show monthly totals, while other health lines show monthly means of the daily values, with whiskers spanning the monthly minimum and maximum daily values. The annual health mean weights every recorded day equally rather than weighting months equally. HRV status stacks count days by category each month instead of averaging status codes. The annual totals and coverage respect leap years. Empty future months and missing health months remain blank; partial distance/time/ascent months are marked. Annual calculations use the local cache one month at a time to limit memory usage on the phone, including the preceding two days for sleep crossing month boundaries.

- **Activities:** total imported workouts and active days, known distance, active time and ascent; daily bar charts and breakdown by sport. Periods use the FIT creation date to match the calendar (recording time if creation is absent). Undated workouts remain in the activity list, not the period totals. Home's existing weekly summary still uses activity start time. A zero-activity day means no *local imported* workout; it is not evidence that no exercise occurred. Distance/time/ascent sums include only recorded fields. Where only some activities have a value, daily bar totals are partial (lighter bars); if all are missing, the bar is omitted. Future unrecorded days are blank.
- **Health:** daily sample means with min/max whiskers for heart rate, stress, Body Battery, oxygen saturation, respiration and timed HRV samples where recorded. Other trend lines show the watch-reported daily resting heart rate, nightly and 7-day HRV averages, sleep scores and recorded light/deep/REM stage time. Categorical dots show the watch-reported HRV status with a count of days in each category, not a computed health assessment. Recorded sleep stages may be incomplete, so their summed duration can undercount sleep. No sleep-duration or status estimates are produced.
- **Activity tracking:** steps, recorded walking distance, estimated floors climbed, total calories, active calories, resting calories and weighted intensity minutes where available. Week and month views show daily bars and the sum of those daily values; year shows monthly sums and the annual sum. Floor bars sum the individually estimated whole-floor totals for recorded days; they do not convert the entire period's cumulative ascent into floors. All three show days with recorded values and the mean per recorded day (not per calendar day). Partial counter days and annual months with missing days have lighter bars; missing dates are blank.
- Health summaries equally weight days with a value, not individual samples across the whole period. Each graph shows data coverage, mean and range of daily values where applicable. Missing dates remain gaps rather than zero values. Overnight sleep is associated with its end date and health samples with their measurement dates in the phone's local time zone.
- Uses the validated local cache and deduplicates FITs and overlapping sample timestamps before aggregation. No remote service or new runtime dependencies. Existing reports update after a scan or synchronization. Native QML rendering and physical device testing are still pending.

## Calendar

Open the **Calendar** tab to see a month of your imported records. Use the left/right arrows to browse months and Today to return to the current date. Weeks begin on Monday.

- An orange circle marks one or more activities.
- A green square marks daily health files indexed for that day.
- A purple diamond marks one or more Health Snapshots.

Tap any date and scroll below the month to see that day's activities and snapshots, counts and the daily health charts shortcut. Open an individual record or the health charts; the Back to calendar link returns to the selected date. The calendar updates after sync or an inbox scan. Colors are accompanied by different marker shapes, with English/German month and weekday labels.

Activity and snapshot calendar dates match their list titles: embedded FIT creation time in the phone's local time zone (fallback to recorded FIT time; undated files remain visible in their normal lists but have no calendar marker). Daily wellness markers use measurement dates, with overnight sleep assigned to its recorded end date. A health marker indicates indexed files, not a guarantee of available readings for every metric. No remote calendar, Garmin cloud connection or new dependencies are needed.

## Daily health (offline)

Open **Health → Today** or choose a recorded date. The daily view shows timed heart rate, stress and Body Battery, resting heart rate, sleep stage timeline and/or recorded stage durations, sleep score, overnight HRV, the recorded HRV status and baseline, and a seven-day nightly HRV chart where available. Pulse oximetry and respiration appear when the device provides supported fields. Use previous/next day to navigate. Overnight sleep is associated with its recorded end date; day boundaries use phone local time. No data are extrapolated to fill missing readings. Sleep score, HRV status and Body Battery are recorded device values, not calculated substitutes. For summary-only sleep files, stage duration bars do not imply stage order.

**Activity tracking:** The daily charts plot day-to-date values based on recorded counters. Steps come from monitoring message 55 walking/running cycle counts (raw step units) or compressed step counters; cycling and swimming cycles are excluded. Total calories come from monitoring field 1 and active calories from field 19, or a supported local calorie snapshot. Active and resting calories are displayed separately from the total; do not add active calories to the total. Intensity minutes are the sum of recorded moderate interval minutes (field 33) plus twice the recorded vigorous interval minutes (field 34), matching Garmin's credit convention. Both components are shown separately. Unknown weekly/proprietary fields 37/38 and movement intensity field 28 are not used as daily earned credits.

**Training readiness (0.16.0):** Readiness is an actual watch-reported score (1–100), distinct from training status. The Daily Health card shows the last recorded score as of the selected date, explicitly dated, the level according to Garmin's documented score bands, and 30 days of real daily updates. If the watch supplies multiple updates on the selected day, a separate intraday graph uses their actual local timestamps and the card reports the number and range of those readings. Weekly/monthly graphs show the last recorded score per day, with coverage, mean and range of those daily scores. Yearly graphs show the monthly mean of those last recorded daily scores, with whiskers for the range of daily scores in each month and the latest actual score/date separately. Period averages weight recorded days equally, not the number of recalculations, and never fill missing days. Zero, invalid, out-of-range and non-absolute timestamps are unavailable. Field 0 of community-documented training_readiness message 369 provides the score; absolute FIT timestamp #253 is required. This is a community extension, not a guarantee of official export availability. The level is labeled based on the published score bands, not an inference from undocumented enum #1. See the [Garmin Instinct 2 training-readiness manual](https://www8.garmin.com/manuals/webhelp/GUID-31D23DBB-57C2-4DF7-A0C9-8D1A00AB4BE7/EN-US/GUID-C21BE0C8-A08E-4DA1-B6C6-2E0E2DDDB372.html) and the [pinned community FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). A readiness score is never approximated from sleep, heart-rate variability, stress, load or recovery. Missing exports remain unavailable. No runtime dependencies or cloud uploads.

**Training & Recovery (0.15.0):** Daily Health shows the last recorded training status, 7-day training load, acute load, chronic load and recovery time as of the selected date, plus 30-day trends. Recovery time shows the original recording date/time and, when there are multiple observations that day, a separate intraday graph. It is not a live countdown or training recommendation. Weekly/monthly graphs show the last actual estimate per recorded day; annual load and recovery graphs show the last actual estimate per month and the range of recorded daily values. The status timeline uses discrete colored date cells; annual stacked bars count recorded days in each status, never numerical averages. The FIT values from different rolling load types stay separate; no sum of rolling loads or inferred status is calculated. No carried-forward values in period counts; daily historical values explicitly state their original date. Explicit zero load or recovery is valid, not missing.

**Training FIT fields:** Garmin-specific field documentation is community-maintained, not a guarantee of official semantics or firmware transfer. From the pinned [Gadgetbridge FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json), load_history (232) #2 = status, #5 = weekly load; training_load (378) #3/#4 = acute/chronic load; training_readiness (369) #22 = acute load, #7 = recovery minutes; metric_recovery (284) #0 = recovery minutes, #1 = recovery start; true_up_recovery (357) #2, physiological_metrics (140) #9, and user_metrics (79) #8 provide timestamped recovery estimates. Require an absolute FIT timestamp (#253 or 284 #1), not import/creation time. Dedicated metrics take precedence over auxiliary readings at the same timestamp; later readings retain their real times. Supported records can be in existing metrics or monitoring files or embedded in workout FITs. Workout exercise-load scores, profile recovery settings, untimed/previous-activity durations, unknown algorithms, and training-readiness scores are not substituted for these values. The [community status-code mapping](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/model/TrainingStatus.kt) labels codes 0, 2, 3 and 6 as unconfirmed: these have an asterisk and an explanatory note. Unknown explicit status codes retain their raw code in the latest reading and share an Unknown category in charts. Missing status does not mean paused or no status. See [Instinct 2 training-status documentation](https://www8.garmin.com/manuals/webhelp/GUID-31D23DBB-57C2-4DF7-A0C9-8D1A00AB4BE7/EN-GB/GUID-44C7BB4B-EFF7-4A42-AC03-8A6AABB94807.html); depending on firmware not all fields may be available. No cloud requests.

**Respiration and blood oxygen (0.14.0):** Daily Health and each statistics period now have a dedicated Respiration & Blood Oxygen section. Daily graphs display recorded respiration (breaths/min) and SpO₂ (%) over the local clock, with the sample mean, measured range, latest reading/time and valid sample count. Weekly/monthly graphs show daily sample means and measured daily min/max whiskers. Annual graphs show monthly means of recorded daily means and the min/max of daily means in the month. Period summaries report the day coverage, equally day-weighted mean, range of daily means, total valid sample count and observed individual sample range. Duplicate measurements at the same timestamp are merged. Invalid, off-wrist, motion, untimed and missing readings are omitted, not converted to zero. Overnight points retain their actual local dates. The daily view uses monitoring/metrics/sleep FIT samples (public messages 269 and 297, timed arrays 305 and 307); separate Health Snapshot and workout readings do not bias monitoring averages. Watch firmware and recording settings determine which fields are available. For your Instinct 2, the [Garmin manual](https://www8.garmin.com/manuals/webhelp/GUID-31D23DBB-57C2-4DF7-A0C9-8D1A00AB4BE7/EN-US/GUID-131DFB7F-0BD1-4AE2-BCBA-98B36A3F96C4.html) describes setting Pulse Ox mode to During Sleep for automatic overnight recordings. The app does not change settings on the watch, diagnose readings, or contact the cloud.

**Fitness estimates (0.13.0):** Daily Health shows the last recorded VO₂ max (mL/kg/min) and fitness age (years) as of the selected date, explicitly dated, together with a 30-day graph of the latest actual update per day. Weekly and monthly statistics show the latest recorded value on each recording date; annual charts show the latest value in each month, with the original date of the period's last reading and change from the first recorded day. Missing dates/months are not populated with carried-forward values. Cycling and general VO₂ max are separate categories. Estimates come from Garmin FIT max_met_data (message 229): update_time #0, VO2 max #2 scaled by 10, category #8 (or sport #5 if absent); fitness age #3 is a community-documented signed-byte extension. See [Garmin's FIT profile](https://github.com/garmin/fit-python-sdk/blob/main/garmin_fit_sdk/profile.py) and [Gadgetbridge's community profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). Only supported, timestamped records in monitoring/metrics files and activity FITs are decoded; no age is reconstructed from VO₂ max, personal profile data or other metrics. The app cannot guarantee which fields a particular watch firmware transfers. Unsupported encodings and fitness age not exported by the watch remain unavailable. Raw FITs never leave the device.

**Calorie breakdown (0.12.0):** The calorie section in each view contains total, active and resting calorie charts with daily-to-date readings, daily/week/month/year sums, daily means and coverage counts. Garmin defines total calories as active plus resting calories ([Garmin calorie terminology](https://support.garmin.com/en-US/?faq=lkl4cwCLlK7ox362uGQEV7)). Resting kcal is calculated as total minus active only when monitoring fields 1 and 19 are both available at the same timestamp, with compatible activity-type streams on the same measurement day. The last matching cumulative pair for each distinct stream is used, not a sum of all cumulative readings. Missing active calories are not assumed to be zero. Unlike simply subtracting independent period totals, this also handles different last recording times and unmatched types. Compatible subsets are shown as partial subtotals with the paired total and active amounts; negative differences, mismatched streams, resets and corrections do not become fabricated values. A mixed typed/untyped fallback uses one compatible untyped pair only, flagged partial; the streams are not added together.

Locally available community-documented TrueUp snapshots (message 198, timestamp field 0, calories field 1, active field 4, resting field 10) provide a second, read-only source. An explicitly recorded resting value is used directly where available. If two consistent components in one snapshot establish the third, it is calculated and labelled. Conflicting snapshots retain only the reported values, flagged partial, without inventing a missing component. The snapshot timestamp, not its generation/import date, determines its date; ordinary monitoring intervals ending at midnight remain on the previous day. The app chooses a compatible reading source for each calorie metric without adding overlapping snapshot and monitoring totals. Coverage can therefore differ among separate charts; the matched values shown on the resting chart use only its own comparable scope. Period bars and annual summaries sum these individual daily values, and show recorded versus calculated days. No workout kcal are added to daily counters. No weight, height, activity, heart-rate or metabolic-rate-based calorie calculation is made (monitoring_info field 5 is kcal/day, not actual resting kcal burned). If only active calories or an RMR value is present, resting calories remain unavailable. Unsupported firmware can likewise leave some components blank.

The [community FIT profile](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json) documents message 198; Garmin's [TrueUp description](https://support.garmin.com/en-US/?faq=g4zagaDmtJ0luYPPvEuwz9) explains its wellness purpose. The app decodes snapshots only if they already occur in supported local wellness FITs; it does not request new TrueUp file types, write to the watch, or use Garmin Connect or the cloud. The community snapshot fields and exact availability of both monitoring counters need validation against a physical Instinct 2S Solar.

**Distance walked:** FIT monitoring message 55 field 2 is a cumulative distance in centimetres; field 8 contains the compressed low 16 bits. Only explicitly walking-tagged monitoring records (activity type 6, including compressed activity-type field 24) are used. Running, cycling, swimming, generic/unclassified movement, and workout-file distances are excluded, so the value may differ from Garmin's all-day combined distance. Full readings anchor the counter; a compressed wrap represents 655.36 m. With compressed-only data or ambiguous gaps the smallest compatible forward increase is shown and marked partial until an absolute value resolves the uncertainty. Implausible jumps are omitted, using a conservative 5 m/s consistency guard; if an absolute counter decreases the highest verified daily counter is retained and marked partial rather than adding potentially duplicate epochs. Distance appears in km or mi per the existing unit setting.

**Floors climbed (estimate):** Community-documented monitoring message 55 field 35 contains daily accumulated ascent in millimetres. This is a global counter, not a per-activity counter, so duplicate copies across activity types are not summed. openExpress shows the whole-floor estimate floor(recorded ascent / 3 m) and the underlying recorded ascent. It sums those daily estimates for longer periods. Garmin describes floor credit as about 3 m (10 ft) of consecutive climbing with sufficient slope and walking/running motion; raw ascent alone cannot verify the watch's exact credited floors, so the estimate may differ, including on hills. Exact daily floor-count fields are not verified on the Instinct 2S Solar; the app does not infer a floor count from workout ascent, descent, ordinary interval ascent field 31, or missing values. If field 35 is not provided, floors are unavailable rather than displayed as zero. A valid ascent below 3 m yields an explicitly estimated zero. Decreasing or conflicting readings are flagged partial. The app does not claim an exact Garmin floor count.

Sources: [Garmin floor credit conditions](https://support.garmin.com/en-US/?faq=LJ6vYF2phv7JUAOlsRRjC8); [FIT monitoring accumulator documentation, sections 15.1–15.2](https://help.locusmap.eu/attachments/7598#page=76); [community description of daily total ascent field 35](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). Field 35 is an extension and its interpretation needs comparison against real watch data. No third-party implementation code was copied.

The monitoring counters accumulate separately by activity type. Repeated readings and overlapping FIT files are merged first, not added repeatedly. The last reading at midnight belongs to the previous day, so the calendar, daily/weekly/monthly/yearly values share the same interval-end convention. Low-16 step wrap is reconstructed when there is a preceding same-day counter near rollover. An unexpected decrease or mixing typed and untyped counter streams is flagged as partial; ambiguous untyped duplicates are not added on top of typed values. The first valid daily counter is treated as day-to-date, per Garmin monitor conventions. Untyped full cycle counts are not assumed to be steps. Data recorded only in unsupported firmware-specific fields remain unavailable. Days can be incomplete because of watch wear, sync timing or recording gaps. Comparisons assume one watch; reconciling several devices' daily activity-tracking counters is not supported. No new dependencies or cloud upload.

Protocol references: [FIT profile](https://github.com/garmin/fit-python-sdk/blob/main/garmin_fit_sdk/profile.py), [Garmin intensity minutes](https://support.garmin.com/en-GB/?faq=pNU9nnDzzGAHmEavp9rpY8), community evidence for [monitoring interval credits and per-type values](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/fit/FitImporter.java) and [midnight interval-end interpretation](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/devices/garmin/GarminActivitySampleProvider.java). The implementation is original and uses protocol facts, not copied third-party implementation code. Actual Instinct 2S Solar totals still need a side-by-side comparison against the watch.

Sync requests FIT types 15/28/32 (monitoring), 44 (relevant metrics), 49 (sleep), 68 (HRV) and existing 4/70 via Bluetooth. USB reads the corresponding existing Garmin folders on the identified device through mass storage, MTP or GVfs. The format is based on the public FIT specification and [community-documented extension fields](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/FitCodeGenerator/src/main/resources/fit_profile.json). Firmware, availability, timestamps, and proprietary variants differ; some downloaded FITs may contain no supported readings. No health data is uploaded or exportable via the activity export button. Original FIT files and decoded cache are retained locally and are not encrypted by the app. No new runtime dependencies.

## Health Snapshots (offline)

Open **Health → Health Snapshots** and tap a dated recording. If present in the original FIT, charts show heart rate, pulse oximetry, respiration and stress over local elapsed time, timed HRV samples and beat-to-beat intervals (by beat index, not an ECG). Device-reported RMSSD, SDRR, averages and ranges are shown separately. If a file contains only a summary, no synthetic graph or missing measurements are invented. Sample means are arithmetic means of available samples, not Garmin's algorithms. For HSA arrays with a processing interval, sample placement starts at the FIT message timestamp and advances by the recorded interval; exact timing of device-specific variants may require verification. Charts preserve gaps and use a dynamic y-axis, with no medical thresholds or interpretation.

Bluetooth requests activity, HSA and wellness directory subtypes; progress counts imported and known files separately from workout totals. USB also looks for HSA and daily wellness folders on the identified watch. Existing cached sport-60 recordings move to Health after the first scan. No health snapshots are uploaded or made available through the existing workout-to-Downloads feature. Original FIT files and their decoded cache remain local and unencrypted by the app.

References (protocol facts only): [Garmin FIT Python SDK profile](https://github.com/garmin/fit-python-sdk/blob/main/garmin_fit_sdk/profile.py), [Garmin Health Snapshot description](https://support.garmin.com/en-US/?faq=PB1duL5p6V64IQwhNvcRK9), community-documented Instinct 2S [file type 70](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/FileType.java) and [sport 60](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/fit/enums/GarminSport.java). No third-party implementation code was copied.

## USB import

Disconnect the PC, attach one watch via an OTG adapter and data cable, select the watch data-transfer mode and keep the phone awake. The device is classified as Mass Storage (USB class 08) or MTP. Class 08 uses the new mounted-filesystem backend; it does not need libmtp or direct USB node permissions. Open Devices and use Sync now. Trust this watch enables automatic imports when it reconnects. Remove trust under Trusted devices. Changes are checked about every four seconds. A device without a stable serial requires manual sync. A USB serial identifies a device but cannot prove ownership. Use trusted accessories only.

The helper needs Python 3.10+ with SQLite, a user systemd session, USB host mode and either kernel USB mass-storage support with a readable mounted filesystem, an accessible GVfs MTP mount, or 64-bit libmtp.so.9 with user access. The installer checks these optional runtime dependencies and downloads missing MTP libraries into the app helper directory when possible. The ZIP does not contain compiled Ubuntu library binaries. USB host access remains a system requirement. The app expects Qt 5 qmlscene, Lomiri.Components 1.3 and PyOtherSide 1.5 with Python 3.10+. Access depends on phone and OS build. Test before relying on the importer. Direct USB, confinement and installation still require testing on the target device.

The importer checks bus and address or an unambiguous Garmin mount with matching serial. Multiple connected Garmin devices block import. A three-minute inactivity watchdog restarts stalled trusted imports after a delay. A completed file is the smallest checkpoint. Resume by reconnecting or choosing Sync now. Unchanged files with stable device and timestamp metadata can be skipped. Verify all files forces re-reading if a file changed without a size or timestamp change. Devices missing timestamps may require a full read. Rejected files are counted, with names for the first 100 in the last import. Keep 80 MiB plus space for the activities available.

No automatic cloud upload. FIT files may contain GPS and health data; enabled companion features can forward selected data to the paired watch, and users can explicitly export/share files. See [PRIVACY.md](PRIVACY.md). Copies, summary cache, device identifiers, preferences and recent import history live in ~/.local/share/openexpress.private/. Files are not encrypted by the app. Removing the helper does not remove this data. Removing an imported file lets a subsequent sync import it again. The helper does not modify the watch.

### USB Mass Storage devices (class 08)

In Devices → USB, select **Sync now**. If the Garmin is already mounted, the importer verifies its block device against the connected watch in sysfs and reads the activity files. Otherwise it attempts a read-only mount via the OS UDisks service if available.

If the app displays “Garmin storage must be mounted” or the mount fails, open a terminal in the extracted ZIP and run

```bash
bash mount-garmin.sh --list
bash mount-garmin.sh
```

The second command verifies the Garmin USB vendor and exact block device, uses sudo only for filesystem detection and a read-only FAT/exFAT mount, and does not change filesystem permissions or remount the system. Return to openExpress and tap Sync now. Before disconnecting, close the sync and run `bash mount-garmin.sh --unmount` for script-mounted volumes (or use the system eject action for system-mounted volumes).

See [mass storage notes](MASS-STORAGE.md) for limitations and the hardware checklist. If no block device is exposed at all, the phone kernel/port must provide USB Mass Storage support. No system daemon or kernel driver is installed by openExpress.

## Bluetooth sync (experimental)

In the watch menu, enable phone pairing and pair in Ubuntu Touch System Settings → Bluetooth. The app does not collect Bluetooth PINs or Garmin credentials. Stop other phone/watch companion connections first. Open Devices and choose the bonded watch under Bluetooth, then Sync over Bluetooth. The helper connects only to a selected bonded device and imports compatible activity, Health Snapshot and daily wellness FIT files into the same local inbox as USB. Verify all Bluetooth files forces re-reading. Automatic sync is **off by default**; enable it for one paired watch to attempt an import every 15 minutes while the phone and service are awake. Disable it in Devices to stop subsequent attempts. The service does not silently pair or remove bonds.

Requires an accessible BlueZ system D-Bus and Python 3 D-Bus/GLib bindings (normally packages python3-dbus and python3-gi). The installer checks the Python bindings and downloads missing Noble-compatible packages locally when possible. If still unavailable, the UI reports the missing dependency; USB continues to work. BlueZ and the system D-Bus service are OS prerequisites, not installed or replaced by this project.

This initial implementation targets legacy GFDI file downloads over direct BLE or ordinary Multi-Link. Newer FileAccess/Sync2, proprietary auth and reliable Multi-Link variants are not supported. The user confirmed pairing and a zero-new-workout Bluetooth sync on Instinct 2S Solar with 0.4.4. HSA and daily health decoding and transfers are tested with synthetic files and a simulated Bluetooth peer; this release has not been tested on a physical watch or Lomiri phone. Keep USB mass storage as a fallback. Notifications, watch settings, firmware and automatic Garmin Connect account sync are not implemented. No file-delete, archive or sync-complete commands are issued to the watch. BLE bonding and connection state are managed by the OS.

To upload an activity to Garmin Connect, open an activity, select Export FIT for Garmin Connect, and wait for confirmation. This copies only that selected workout FIT (snapshots and daily health files are deliberately excluded) to ~/Downloads/openExpress-UT via the helper, even when Bluetooth is off. Open Garmin Connect Web → Import Data and choose the exported file (or copy it to a computer first if the phone browser cannot open it). Delete the exported copy when no longer needed; it contains the original activity and potentially private location/health data. This requires signing into Garmin in the browser, not the app. No upload happens automatically. See [BLE implementation and hardware test plan](BLE.md).

## Diagnostics and removal

Run on the phone as the normal user. Redact personal information before sharing logs.

```bash
systemctl --user status openexpress-mtp.service openexpress-ble.service
journalctl --user -u openexpress-ble.service -n 25
journalctl --user -u openexpress-mtp.service -n 25
python3 ~/.local/lib/openexpress-mtp/helper/dependencies.py --check
systemctl --user show openexpress-mtp.service -p EnvironmentFiles
systemctl --user show openexpress-ble.service -p EnvironmentFiles
grep -il '^091e' /sys/bus/usb/devices/*/idVendor
```

For USB errors, check the cable, power, data-transfer mode and other running MTP clients. For mass-storage devices, run the mount script in list mode to verify the block device and mount state. A system-wide Python ctypes test may still fail after local dependency provisioning: the environment files configure only the openExpress services. Phone suspend can pause the service. To upgrade the helper separately after installing the Click, copy the extracted directory to the phone and run `sh install-helper.sh` there.

Before removing the app, disable the separate helper on the phone

```bash
systemctl --user disable --now openexpress-mtp.service openexpress-ble.service
rm -f ~/.config/systemd/user/openexpress-mtp.service ~/.config/systemd/user/openexpress-ble.service
systemctl --user daemon-reload
```

The inactive helper files remain under ~/.local/lib/openexpress-mtp/.

## Build and test

On Linux with Python 3.10+, GNU tar, coreutils, binutils and dpkg, run `bash build.sh`. This creates sample.fit, runs scanner, mounted MTP, BLE-protocol simulation, dependency provisioning (simulated), mass-storage topology/mount/import tests and regression tests, then assembles the Click and checks its extracted files. No third-party Python packages are needed for desktop tests. Use `python3 -B app/mobile.py /path/to/activities` for a desktop scan. The CLI writes a local summary cache. Run the optional direct USB mock on 64-bit Linux with libmtp development headers after building

```bash
d=$(mktemp -d)
gcc -shared -fPIC mock.c -o "$d/libmtp.so.9"
LD_LIBRARY_PATH="$d" MOCK_MTP=1 python3 -B test_mtp.py
```

Never install the mock library. Before a stable release, validate Click policies and test installation, GPS, sync, unplug, reconnect, low storage, repeated sync and large histories on real hardware. The public development archive is unsigned. Locally signed copies are not an OpenStore submission or endorsement.

## Publish just the source

On a PC with Git and GitHub CLI configured for your account, run `gh auth login`, check `gh auth status`, then run `bash publish-source.sh openExpress-UT`. The script stages an explicit list of source files, commits them, tests the build and pushes to an empty repository or creates a private repository if absent. For a new public repository explicitly use `bash publish-source.sh openExpress-UT --public`. Existing repository visibility is unchanged. Existing repositories containing just a LICENSE file are supported and retain their license. Other existing content stops publication. No Click binaries, archives, user activities, credentials or databases are included in the commit. The tests generate the synthetic FIT fixture locally.

## License

GPL-3.0-or-later. See LICENSE. The FIT parser (with English translation fallback and stricter message bounds), device XML parser and renamed icon originate from upstream. Ubuntu Touch adaptation, user interface, helpers, tests and packaging modified 2026-12-27. Keep the license and attribution with redistributions and provide matching source with binaries.
