Experimental, unsigned openExpress UT 0.46.0 development build for Ubuntu Touch.

Install using the full source/installer ZIP and `bash install-phone.sh` to upgrade the independent Bluetooth helper. Verify downloads against SHA256SUMS. The ZIP is privacy-redacted (documentation and fixture names); its Click package is unchanged.

## 0.46.0 · Historical TRACK recovery and optional Bluetooth companion

- ExploreSync now examines a TRACK reply when it explicitly matches an advertised Activity reference. It imports a derived activity summary only with consistent response types, a specific sport, positive timer and supported timestamp evidence. Health Snapshots stay separate. Ambiguous/generic tracks remain deferred; no invented workouts or GPS recordings. Earlier successful checkpoints are retained.
- A paired Garmin watch can opt into a persistent companion connection, maintained by the existing user-session helper. It reconnects with bounded backoff, temporarily releases its Bluetooth link for file sync, and reconnects afterward. It does not keep the phone awake and is not guaranteed during system suspend.
- Music control is a separate opt-in. The watch can control an existing MPRIS-compatible player: play/pause, previous/next and player volume where supported. Current media metadata is sent locally to the watch only while enabled; it is not saved or exported. Calls and notification forwarding are not implemented.
- Diagnostic schema 8 reports TRACK classification and companion/command counters, not media titles, artists, phone numbers, device identifiers or raw transfers.
- All new protocol paths are covered by simulated tests; actual watch behavior, music support and recovery of the remaining historical activity still require physical validation. See [COMPANION.md](COMPANION.md) for the installation and test sequence.

Historical Bluetooth sports activity recovery remains experimental. Call handling is not implemented.
