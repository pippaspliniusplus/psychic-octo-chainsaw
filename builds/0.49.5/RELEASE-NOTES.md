# openExpress UT 0.49.5

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names are privacy-redacted; the Click is unchanged.

Superseded by 0.50.1; archived for reference, not a recommended downgrade. Historical activity recovery and (where present) watch weather are experimental.

# 0.49.5 · Connect IQ weather and cached location

- Physical 0.49.4 extended test: 114/114 valid weather cache checks, six accepted FIT requests, four completed FIT transfers (4 definition and 8 data ACKs; 4 current, 48 hourly and 20 daily records), 15 unsupported HTTP-service GDI messages and no recognized credential requests. Four settings replies had two zero status bytes. This confirmed a request path but not weather display or the identity of the HTTP messages.
- Allow only the observed four-byte zero-extension ACK (plus the existing three-byte generic ACK) to start proactive FIT pushes. Preserve fallback for other extended/failed replies and existing rate, freshness, ACK and opt-in guards.
- Handle the separate Connect IQ web-request RPC with bounded binary JSON responses for the same six local weather URLs, optional binary response headers, plain-text response mode, size checks and explicit unsupported format errors. Raw-resource replies also support optional gzip, and up to three additional queued replies are serialized on the existing GDI transport. No arbitrary HTTP proxy, Internet access, image requests, OAuth result creation or credential changes.
- Answer standard Core GetLocation requests using the validated current-location entry of the Weather app, not the forecast grid or a hard-coded coordinate. Send signed semicircle coordinates as general location; omit unknown GPS timestamp, fix, accuracy, altitude and motion. No continuous tracking, emergency location or live GPS acquisition. No new location permission. The weather opt-in authorizes the location reply to the selected paired watch; disable weather to stop it.
- Advertise local Connect IQ HTTP (10), legacy FIT (26), cached location provider (84), RawResource (88), and feature exchange (95) only with the weather opt-in. Respond to the HTTP feature-capability query, never supply OAuth/credential capabilities or tokens. Location-update subscriptions are explicitly unavailable. Actual firmware support remains to be tested.
- Export structural HTTP RPC type, method, endpoint family and rejection counters, credential/CIQ OAuth and capability observation counters, separate successful Raw/CIQ ACKs, location replies/ACKs, unexpected vs intentional disconnects and relative connection durations. No raw messages, URL, precise coordinates, headers, credentials, device IDs or weather values in diagnostics. A transport ACK does not prove widget rendering or account authentication.
- Music/call implementations, existing FIT content and read-only sync workflow remain intact; all weather sends are deferred for call notifications. No automatic pairing or factory reset.

