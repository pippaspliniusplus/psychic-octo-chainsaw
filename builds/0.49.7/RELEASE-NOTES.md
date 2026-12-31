# openExpress UT 0.49.7

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

**Reported regression:** music/call features stopped working during one hardware test. Use a newer build.

# 0.49.7 · Persistent preferences and controlled weather test

- Manual **Disconnect companion** stops the active lease and reconnect attempts but saves the explicitly enabled music, calls, weather and normal weather-mode preferences for the same paired watch. Starting a different watch restores only that watch's preferences; explicitly disabling a feature still revokes it. A stopped companion does not reconnect on service restart.
- **Test weather synchronization** (weather opt-in required) schedules one fresh companion link, waits for weather activation and SYNC_READY ACKs, sends one opted-in cached phone-location notification when supported, then sends FIT weather definitions/data with real forecast dates even if ordinary mode is request-only. Location rejection or timeout is reported independently; FIT is still attempted with a valid source. No Weather app modification, credential fabrication, GPS acquisition, repeated background push or manual 15-minute wait. Test authorization is transient, never saved as a preference or replayed after helper restart. A ringing call defers the deliberate reconnect, and call/media priority is unchanged. Automatic activity sync waits until the test finishes and the 75-second display-observation window elapses.
- Diagnostic schema 13 adds a separately retained, timestamped latest-test record (queued/running/acknowledged/failed/cancelled, phase, separate location/FIT outcomes, per-test record/ACK counts, activation/readiness/location/FIT stage times). Fixed events are also added to the existing session timeline. No precise location, weather values, device IDs or credentials exported. FIT acknowledgement does not prove display rendering.
- Based on the 0.49.6 hardware diagnostic: 24 valid cache checks, seven activation ACKs, two cached location ACKs, no FIT transfers. Manual disconnect erased the feature/mode choices. This release addresses that test-control flaw, not a proven Garmin display incompatibility.

