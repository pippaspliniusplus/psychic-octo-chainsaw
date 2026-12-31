# openExpress UT 0.51.2

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

**Hardware status:** Known startup failure reported on physical hardware (blank/hanging or no launch). Historical archive only; superseded by 0.51.3 and later. Do not install for routine use.

# 0.51.2 · Notification counter refresh (15-second target)

Hardware export from 31 December 2026 18:00:13 CET, app 0.51.1/schema 19:
264 successful menu inventories in 530 connected seconds (~2 seconds each),
four ADDs, four REMOVEs, eight UPDATE ACKs and six DATA ACKs, four calendar
updates, no unexpected disconnect or notification transport failure. At export
both the phone and attempted mirror had zero items. The phone already checked
the menu much faster than 15 seconds; the export could not measure when the
watch face actually redrew its counter.

Continue immediate ADD/MODIFY/REMOVE on observed menu changes. Process
ordinary notifications before weather, after calls and music. For each changed
nonempty category, attempt a single quiet MODIFY with the same real token and
correct category count 10 seconds after the original update, with a 15-second
deadline from observed menu change. Never generate duplicate ADDs, fake unread
items, repeated foreground alerts, or repeat a REMOVE after a category is empty.
Skip stale or expired reassertions; wait for prior ACKs and retain call priority.
A category count of zero is sent immediately via its actual REMOVE. Firmware
may still redraw later or treat a background MODIFY differently; the display
refresh cannot be commanded or guaranteed by these messages.

Diagnostic schema 20 includes a bounded 32-event structural UPDATE timeline
(send attempts, ACK/NAK/timeout/ambiguity), operation, category count, UTC time,
sequence/session, quiet refresh flag, and elapsed time from menu observation
when available. ACK times measure protocol completion, not visible display.
No title/body, token, phone identity or notification content exported. Late
send/ACK counts record times over 15 seconds after source observation.
See [HARDWARE-TEST-0.51.2.md](HARDWARE-TEST-0.51.2.md).

