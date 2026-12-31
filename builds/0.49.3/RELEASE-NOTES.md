# openExpress UT 0.49.3

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.49.3 · Explicit weather request recovery

- Physical 0.49.2 test (31 December 2026): seven valid cache checks, two device-settings replies of unexpected length, three incoming weather requests refused, and no completed FIT transfers. Legacy weather capability and SYNC_READY acknowledged; no OAuth or HTTP requests observed. The exact reply length/status was not captured.
- Preserve the opt-in weather setting and the exact generic ACK path. An extended, short, rejected or missing settings reply does not authorize automatic weather data, but a valid weather request from the selected watch independently authorizes one bounded, freshness-checked FIT transfer. Keep the setting result distinct from data transfer completion. Never retry the setting within a link; keep strict FIT acknowledgments, opt-out and active call priority.
- Add structural settings-reply shape, accepted request and request-only transfer diagnostics. No raw bytes, credentials, locations or forecast values in export. No new Garmin login, no change to music/call behavior or FIT forecast encoding. Hardware display still requires validation.

