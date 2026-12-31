# openExpress UT 0.49.0

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.49.0 · Current-location weather synchronization

- New independent, per-watch opt-in: reuse the UBports/Lomiri Weather app’s current-location forecast via its local read-only cache. No new location or weather API request. Requires a fresh cache from the Weather app.
- Send legacy FIT weather conditions with acknowledged, bounded definition/data messages: current conditions, up to 12 hourly samples and five daily forecasts where present. The existing music and call features retain their own settings and priority; ordinary USB/Bluetooth activity sync is unchanged.
- Export structural weather source/capability/transfer diagnostics without locations or weather values. No authentication changes or remote file writes. Real watch compatibility and the Weather cache layout on the target phone still require testing. See [WEATHER.md](WEATHER.md) for installation, limitations and physical tests.

