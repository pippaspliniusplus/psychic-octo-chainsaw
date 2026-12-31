# openExpress UT 0.51.4

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

**Hardware status:** Persistent default-on 15-second message-counter refresh, based on the verified optional behavior. Watch rendering remains firmware-dependent.

# 0.51.4 · Persistent message counter refresh

The 0.51.3 optional counter refresh was confirmed working on the physical
Instinct 2S Solar. This release enables that exact behavior by default, even
after restarting the helper, logging in again or rebooting the phone.
Existing notification-mirroring preferences still apply. The original
two-second inventory checks and immediate changes are unchanged. Each
changed nonempty category gets one quiet same-token count refresh after
10 seconds, with a 15-second deadline; actual changes take priority.
The watch's display redraw time remains firmware-dependent.

No app startup logic, Bluetooth transport scheduling, music, calls, weather,
or diagnostics schema changes beyond version identifiers. No temporary
systemd environment variable is needed. An explicit
`OPENEXPRESS_COUNTER_REFRESH=0` remains a troubleshooting override.
See [HARDWARE-TEST-0.51.4.md](HARDWARE-TEST-0.51.4.md) for installation,
persistence verification and the override commands.

