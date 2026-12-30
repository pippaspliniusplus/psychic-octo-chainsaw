Experimental, unsigned openExpress UT 0.47.0 development build for Ubuntu Touch.

Install using the full source/installer ZIP and `bash install-phone.sh` to upgrade the independent Bluetooth helper. Verify downloads against SHA256SUMS. The ZIP is privacy-redacted (documentation and fixture names); its Click package is unchanged.

## 0.47.0 · Responsive music controls, observed track changes and alternate TRACK recovery

- Music uses MPRIS property/owner change signals to invalidate the player cache, with a one-second fallback refresh; connection polling is shortened and metadata changes are sent promptly. Position-only updates are limited to one every five seconds. Player identity is cached for the lifetime of the media session. Timing metrics distinguish Bluetooth connection/handshake from the first metadata update.
- Each next/previous command is dispatched at most once to the chosen player. The helper observes track identity/metadata and position for up to four seconds, reporting changed, restarted, unchanged, unverified or superseded results. Previous may restart the current track depending on player semantics. These observations do not prove causation; no automatic duplicate skip or fabricated metadata is used.
- A matching TRACK reply to an advertised Activity with missing sport now triggers bounded separate reads of points, summary, statistics and a second sport request. A specific sport, positive timer and valid point times remain mandatory for derived activities. An unresolved reference stays pending; the checkpoint cache and USB imports are preserved.
- Diagnostic schema 9 retains aggregate command counters across companion reconnect/disable in the running helper and the most recent structural test report across helper restarts. Added per-command dispatch and outcome counters, timing metrics, event counters and nested FIT-independent ExploreSync part layouts (field numbers, wire types and byte lengths only). No song titles, media identifiers, location points or raw transfer payloads are exported.
- Physical watch music control was confirmed with the preceding release. The reduced latency, new outcome classifications and historical recovery still require hardware retesting. Use the test sequence in [COMPANION.md](COMPANION.md).

Historical Bluetooth sports activity recovery remains experimental. Call handling is not implemented.
