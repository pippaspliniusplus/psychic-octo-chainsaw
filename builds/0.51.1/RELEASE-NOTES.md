# openExpress UT 0.51.1

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

**Hardware status:** SMS arrival fallback, calendar reminders and foreground alerts. Calendar reminders appeared on the watch, but its count did not initially reflect them.

# 0.51.1 · Live SMS fallback, calendar reminders and foreground alerts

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

