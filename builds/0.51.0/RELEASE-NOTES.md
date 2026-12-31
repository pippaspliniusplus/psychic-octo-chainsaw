# openExpress UT 0.51.0

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

**Hardware status:** Experimental notification mirroring; existing missed calls and phone-side dismissals were observed to work. New SMS alerts required further work.

# 0.51.0 · Read-only phone notification sync (experimental)

- Physical 0.50.1 music resumption was reported working. The watch showed 0 messages while the phone had unacknowledged notifications. A previous subscription/call exchange was observed; ordinary notification inventory and rendering were not established.
- Add a default-off, per-watch notifications switch, an independent bounded worker reading the phone messaging menu, and shared GNCS ADD/MODIFY/REMOVE and attribute replies for up to 16 actual menu items. Existing items background, new items foreground; no phone dismissal, SMS transmission, media data access, replies, or notification attachments.
- Preserve the existing call action path, priority handling, music and recovery behavior, and weather settings. Shared DATA is serialized; ambiguous ordinary transfer stops until reconnect. Read-only menu failures are reported as unknown, not empty.
- Schema 18 adds source state and count gauges, protocol counts and notification preference changes; exported notification diagnostics omit contents and identifiers. See [NOTIFICATIONS.md](NOTIFICATIONS.md) and [HARDWARE-TEST-0.51.0.md](HARDWARE-TEST-0.51.0.md). This is a private hardware-test candidate, not a claim that the watch displays notifications yet.

