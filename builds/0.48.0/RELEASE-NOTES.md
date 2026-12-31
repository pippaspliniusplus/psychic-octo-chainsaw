# openExpress UT 0.48.0

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.48.0 · Experimental Bluetooth incoming call controls

- New separate opt-in for accepting and declining a single incoming cellular call from the paired Garmin watch.
- Uses legacy GNCS on the existing persistent companion and oFono per-call Answer/Hangup. No caller details, SMS replies, call audio, outgoing calls or active-call hangup.
- Telephony work runs outside the music loop. Existing 0.47.3 MPRIS commands, metadata padding, position normalization and playback updates are unchanged.
- Revocation, stale IDs, multiple calls, non-incoming states and duplicate actions fail closed. No automatic retry of telephony commands.
- Structural diagnostics distinguish notification delivery, subscription, backend availability and queued/dispatched/failed actions. Physical watch/phone compatibility must still be tested.

