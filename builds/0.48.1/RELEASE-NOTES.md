# openExpress UT 0.48.1

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.48.1 · Faster call notifications and outcome verification

**Physical baseline:** The Instinct 2S Solar accepted and declined incoming calls with 0.48.0. The user observed approximately six seconds between the phone's call screen and the watch notification. The diagnostic marked one call action failed even though the phone visibly rejected the call. Neither the source of the delay nor the precise D-Bus failure is established.

- Listen for oFono call-added, removed, state-change and service-owner signals to wake the existing inventory worker immediately. Retain the approximately 650 ms reconciliation interval as a fallback; signals only trigger fresh validation.
- Prioritize bounded GNCS call traffic ahead of media refreshes, including during pending MPRIS and connected-device BlueZ D-Bus replies. Preserve the order of deferred non-call commands. Music-only operation and the validated metadata padding, timing normalization, next/previous, playback updates and volume commands are unchanged.
- Track method replies separately from observed phone states. A fresh same-service, same-modem inventory can confirm that a call is active after acceptance or ended after rejection, including when a method returned an error. Verify for up to eight seconds after dispatch, never repeat a call action automatically, and distinguish unverified from failed actions. A state change is an observation after the attempt, not proof of causation.
- Retain diagnostic schema 11 with additive aggregate latency measurements, signal/fallback counts, ambiguous acknowledgment counts, and explicit method/outcome counters. No caller details, call IDs, raw packets, call timestamps or media metadata are exported. See [COMPANION.md](COMPANION.md) for the latency definitions and physical test sequence.
- Six-second delay reduction is the objective; actual ring-to-display latency remains to be measured on the phone and watch. Active-call hangup is still not implemented.

