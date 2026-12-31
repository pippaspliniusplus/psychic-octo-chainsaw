# openExpress UT 0.52.0

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

**Hardware status:** Find My Phone validated on the Instinct 2S Solar: three requests, alerts and cancels. Solar retrieval: 32 of 50 exposed references imported; remaining 18 were limited by the old count cap. Daylight display validation pending.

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

