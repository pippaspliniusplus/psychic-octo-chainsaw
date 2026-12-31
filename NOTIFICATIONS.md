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

# 0.51.1 notification update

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

# Notification synchronization (0.51.0, experimental)

The 0.50.1 hardware test confirmed that music resumes after a call and delayed
mailbox SMS. The watch showed a message count of 0 instead of "--"; its
notification subscription and a call notification exchange were observed. This
does not establish that the watch receives ordinary notifications. 0.51.0 adds
a separate, default-off, per-watch **Enable notification sync** preference under
Devices > Watches > Bluetooth > Companion. Music, calls, weather and the
existing music-resumption preferences remain independent.

## Source and transport

The helper polls the existing session-bus phone messaging indicator, using
`org.gtk.Menus.Start` to enumerate menu groups and `End` to release them.
Ayatana, Canonical and Lomiri service/path variants are tried. The first
available endpoint is used; only actual message items with stable per-app
identifiers are mirrored. Group/source counters alone are not fabricated into
messages. The service must actually publish the individual notification items.
A transient banner, silent notification, hidden menu or application-specific
badge may not be exposed. A permission problem or stale snapshot is unknown
rather than an empty inventory. Ordinary messages are never read from the SMS
database and no new system permission or system-filesystem modification is
requested.

After an opted-in watch subscribes to GNCS, the helper sends existing items as
background ADDs. New items are foreground ADDs, changed items MODIFYs and phone
dismissals REMOVEs, with category counts reflecting announced items. The
first 16 items in phone menu order are mirrored; omitted items are counted.
Categories are best-effort based on the app namespace (SMS/messaging, email,
missed call, voicemail, other). A GNCS attribute request receives a bounded
UTF-8 title (64 bytes), subtitle (40 bytes) and body (96 bytes), category app
label and a date if supplied. No action, reply, attachment, or phone-side
dismiss command is offered. Incoming calls retain the existing separate call
token and accept/reject path. Ordinary notification updates wait for prior
UPDATE acknowledgments; when ordinary traffic overlaps a call, call UPDATEs
retain priority. Only one DATA transfer is active at a time; a pending call
attribute request can wait up to the ordinary DATA timeout (3 seconds).
A failed/ambiguous ordinary transfer stops further ordinary updates until a
reconnect; the calls/music/weather paths remain enabled. The new priority
interaction requires physical regression testing.

The local source check runs at approximately two-second intervals when
available, five seconds on errors. Notification contents are held in memory
only by the companion and are sent only to the selected, opted-in watch.
Contents may be visible on a locked watch, and the watch may retain previously
received text; deliberate disconnect/disable sends best-effort REMOVEs, not a
guaranteed remote wipe. A lost connection cannot reliably clear remote data. Notification tokens remain stable within the running helper; a helper restart changes its token seed, so firmware cache reconciliation after a restart is unverified.
No notification content, per-item IDs, source app IDs, or sender names are
included in exported diagnostics. The ability to read notifications while the
phone is locked depends on the system indicator.

## Diagnostics

Schema 18 adds the source type/state, subscription flag, current phone item
count, aggregate source item count, mirrored/omitted counts, inventory and
update counters, UPDATE and DATA acknowledgments/errors, rejected commands and
deferred call count. The current counts are gauges, not totals across
reconnects. "Sent to watch" counts attempted current announcements, not a
verified physical display; compare with UPDATE/DATA ACKs and the watch
itself. An unknown inventory is shown as an em dash rather than 0. A genuine
empty usable inventory is 0. No message content is recorded in these fields.

## References

- [Ayatana Messages Indicator](https://github.com/AyatanaIndicators/ayatana-indicator-messages) (phone menu and message item attributes).
- [Gadgetbridge Garmin NotificationsHandler](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/NotificationsHandler.java) (community GNCS reference, wire behavior).
- [Hardware test instructions](HARDWARE-TEST-0.51.0.md).

Simulated peers verify encoding, reconciliation, failed inventory, privacy,
opt-in and call/music coexistence. Actual Ubuntu Touch indicator exposure,
Garmin rendering, notification counts and audio/resumption behavior remain
hardware tests. Weather rendering and Bluetooth historical activity recovery
are not claimed fixed by this release.
