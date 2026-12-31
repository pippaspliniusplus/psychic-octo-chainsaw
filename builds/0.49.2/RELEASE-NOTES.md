# openExpress UT 0.49.2

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.49.2 · Garmin weather activation hardware experiment

- Physical 0.49.1 test: 9/9 valid source reads, three completed FIT transfers, no watch-initiated requests or observed account/HTTP messages, but the watch still showed Waiting for data.
- Send only the weather enable flag with GFDI device settings 5026 on explicit weather opt-in, before SYNC_READY when possible. Gate the unchanged 0.49.1 FIT transfer on its generic ACK. Stop weather attempts on rejection, unexpected reply or timeout without blocking media or call processing.
- Expose weather activation, ready acknowledgment and specific peer capability flags in the app and export. Do not advertise unimplemented HTTP/OAuth services, change any credentials, or change auto-upload/alert settings. The weather flag may persist on the watch; opting out stops transmissions, without changing unrelated or pre-existing watch configuration.
- Intended as a controlled hardware test, not a confirmed display fix. See [WEATHER.md](WEATHER.md) for the test plan.

