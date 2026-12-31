# openExpress UT 0.49.1

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.49.1 · Weather forecast layout and authentication diagnostics

- Separate FIT local definitions for current, hourly and daily weather; daily records use the observation timestamp and forecast day-of-week. Do not include location fields in individual forecast records.
- Watch request handling refreshes the current-location cache before responding, bounds hourly forecasts and coalesces repeated requests. Requested transfers use a 10-second minimum interval; unchanged automatic weather is not replayed.
- Detect Garmin credential-service requests, capability queries and generic HTTP service traffic with a bounded GDI observer and aggregate diagnostics. This is authentication investigation, **not an account login**; real device credentials are not issued, stored or modified, and no fake authorization is sent.
- Weather acknowledgment does not establish watch display success. Existing call/music priority and device settings are retained. See [WEATHER.md](WEATHER.md) for physical validation.

