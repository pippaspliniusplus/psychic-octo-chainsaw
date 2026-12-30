Experimental, unsigned openExpress UT 0.47.1 development build for Ubuntu Touch.

Install using the full source/installer ZIP and `bash install-phone.sh` to upgrade the independent Bluetooth helper. Verify downloads against SHA256SUMS. The ZIP is privacy-redacted (documentation and fixture names); its Click package is unchanged.

## 0.47.1 · Watch playback progress and remaining time

- Send track metadata (including integer duration in seconds) before a separate PLAYER playback-state update. Do not resend unchanged TRACK metadata for position-only updates. Send changing position on a two-second interval, and refresh state immediately after a track change, playback control or seek indication.
- For the selected MPRIS player, explicitly read Position, which is not guaranteed to emit property change signals. Fall back to a valid GetAll position if the direct read is unavailable. Re-read Metadata if the duration is absent/invalid; keep the coherent returned metadata record. Convert microseconds to seconds; never infer a duration, fake position progress or guess nonstandard units.
- Diagnostic schema 10 adds duration/position availability, direct/fallback read counts, zero/positive/missing samples, observed progress, separate track/playback send counts and Garmin media update acknowledgment counts. No actual song durations, positions, track IDs, titles or other media content are exported.
- Timing corrections are based on the community Garmin sender's track-info-before-playback sequence and the MPRIS specification; physical display behavior is not yet verified. If the media player does not expose a usable duration, remaining time cannot be computed reliably.

Historical Bluetooth sports activity recovery remains experimental. Call handling is not implemented.
