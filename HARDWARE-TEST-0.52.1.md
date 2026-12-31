# openExpress UT 0.52.1 — complete exposed solar history

## Background: actual 0.52.0 hardware test

The Instinct 2S Solar report on 31 December 2026 confirmed three Find My Phone requests, three alerts started and three cancels, without reported audio errors. Bluetooth also reported 50 type-58 FIT references, 32 selected and imported, 18 excluded by the former exploratory count limit and no failed transfers. The user had not yet verified the displayed solar intensities.

## Install

Extract the complete 0.52.1 ZIP. From its extracted directory, as your normal phablet user:

```bash
bash install-phone.sh --offline
```

This updates both the Click and helper. Do not uninstall, reset the database, reset the watch or re-pair. The 0.52.0 Find My Phone implementation is unchanged. The earlier 15-second message-counter refresh remains default.

## Test A — complete Bluetooth solar retrieval (also possible at night)

1. Disconnect USB; ensure the current helper and application both show 0.52.1.
2. On Devices, select your paired Instinct 2S Solar and choose the normal Bluetooth **Sync now** action. Give it time to complete; the companion temporarily releases its connection for file transfers and reconnects afterward as before.
3. Inspect **Solar history sync** under the last Bluetooth import. If the catalog is unchanged, expect 50/50 listed references verified: approximately 18 new and 32 known. Counts may differ if the watch has created, changed or rotated logs in the meantime. Recent files can be re-read but exact payloads are not added twice.
4. Export diagnostics. Check solar_available, solar_selected, solar_added, solar_known, solar_remaining, solar_complete. Completion refers to the readable valid references exposed by the returned directory views, not deleted or hidden historical data on the watch.
5. Sync again. Previously imported payloads should not be duplicated. If any entries remain unresolved, export the report and try Verify all Bluetooth files. It rechecks files rather than relying on cached transfer checkpoints.
6. Re-test Find My Phone after the companion reconnects. Trigger and cancel the sound. Check that the normal music controls and message counter remain working.
7. Open Health, select today and an older date with measurements. Existing historical readings can be tested at night; daytime intensity comparisons can wait until daylight.

## Test B — watch's own native last-six-hours graph

Garmin documents the Solar Intensity glance as displaying six hours of measured solar input and a previous-week average. The graph is local to the watch firmware and sensors. No supported inbound FIT command for populating that native chart from a phone was established. Therefore the sync stays read-only: no upload, overwrite, delete, archive, or mark-completed/mark-uploaded commands. Do not copy downloaded Device logs back to the watch.

Garmin manual: https://www8.garmin.com/manuals/webhelp/GUID-31D23DBB-57C2-4DF7-A0C9-8D1A00AB4BE7/EN-US/GUID-97EA1540-A780-480F-BA4D-9A9E147FB225.html

A similar six-hour chart rendering issue has been reported for an Instinct 2X Solar on firmware 17.08. This is a community report, not confirmation of the cause on Instinct 2S Solar 17.22:
https://forums.garmin.com/outdoor-recreation/outdoor-recreation/f/instinct-2-series/437841/solar-charging-graph-not-rendering-in-last-6-hours-view-instinct-2x-solar-v17-08/2062455

When there is daylight tomorrow:

1. Unplug external power. On the watch, from its face press UP/DOWN to reach the Solar Intensity glance and GPS to enter its detail screen. If the glance is absent, add it via the watch's Glances settings.
2. Temporarily stop the openExpress companion and note the solar glance preview, detailed Last 6 hours screen and previous-week average. Note any crossed-out solar symbol; Garmin says external power, a full battery or out-of-range temperature can inhibit charging.
3. With the watch in normal daylight, wait for the watch to log new readings. Note whether the watch's own six-hour chart appears while disconnected.
4. Enable the companion, synchronize via Bluetooth, and compare the watch's graph before versus after synchronization. On the phone: Health → Today → Solar charging → Solar intensity · last 6 hours. This is an independent timestamped local-data comparison, even across midnight, not a way to control the watch's firmware screen.
5. Report whether the preview is live but the detail is blank, whether the weekly average renders, and whether the graph changes when reconnected. Screenshots of both displays and fresh diagnostics are especially helpful. Do not reset the watch just to test.

Garmin solar support: https://support.garmin.com/en-US/?faq=xsBjBJ8HXNArEo7gH1tR88&identifier=775697&productID=775697

## Implementation boundaries

- On the tested model, subtype 58 is considered in all selected catalog views, including normal and verification sync. The old shared 32-reference/32 MiB exploratory cap remains for other optional types; solar uses the existing bounded protocol directory, maximum per-file size, storage reserve, CRC and FIT validation. References are processed in sequence, persisting each completed file and its checkpoint. Exact payloads and overlapping timestamps deduplicate.
- A directory subtype is not a guaranteed payload identity; status counts only verified type-58 files with valid solar samples. Failed or unavailable references remain unresolved. No promise is made about logs the device does not expose.
- The six-hour phone chart shows recorded samples only and no missing values are converted to zeros. No artificial solar charging gain, device history, or historical lux-hours is generated.
- The firmware glance cannot be remotely forced to render through the researched read-only sync pathway. The comparison test distinguishes a possible watch-side/status/firmware issue from a missing phone import.

## Hardware status at publication

Bluetooth solar import confirmed on Instinct 2S Solar: 56 available and selected, 20 new, 36 already known, 0 remaining, 0 failures; complete for the exposed references. Current solar intensity on the physical watch is not yet displaying as expected; native watch six-hour graph and daylight comparisons remain pending. Find My Phone implementation is unchanged; 0.52.0 was hardware-validated. Historical sports activity recovery and watch weather rendering remain experimental and unresolved.
