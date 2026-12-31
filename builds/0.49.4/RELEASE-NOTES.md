# openExpress UT 0.49.4

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.49.4 · Alternative local HTTP weather delivery

- Physical 0.49.3 test: three accepted requests, two complete FIT transfers (2 definition and 4 data ACKs), two current readings, 24 hourly and 10 daily forecast records, zero disconnections. A four-byte settings reply had primary ACK status. The display still read Waiting for data. No OAuth or HTTP request was observed with the previous capability mask.
- Advertise RAW_RESOURCE_HTTP capability (88) only on the opted-in weather companion, retaining legacy weather (26) and all previously working music and call bits. Implement exact local GET requests to the six known v1/v2 weather endpoints on the allowlisted hosts. Render validated cached current/hour/day data; missing measurements remain absent. No Internet request, arbitrary web proxy, credentials, authentication response, location lookup, or Connect IQ HTTP (10) capability. Requested units/duration are bounded; the selected phone cache is still the source.
- ACK-driven bounded 220-byte protobuf response fragments, plus optional read-only ephemeral in-memory DataTransferItem for the response body. Max 3 items, 8 KiB each, 90 second expiry, freshness and opt-in guard. No filesystem reads through the GDI download service. Calls retain priority; serialize outgoing FIT and HTTP transfers. Unsupported RPCs receive no fabricated result.
- Add raw weather request/response/download/ACK/failure diagnostics and structural request-format and settings extension zero/nonzero counters. Do not retain URL, query, credential, positions or weather values in exports. This is a new delivery-path experiment, not evidence that authentication is unnecessary or display is fixed. Legacy FIT encoding intentionally unchanged.

