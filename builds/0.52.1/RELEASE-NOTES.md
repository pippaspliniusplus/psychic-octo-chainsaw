# openExpress UT 0.52.1

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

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

