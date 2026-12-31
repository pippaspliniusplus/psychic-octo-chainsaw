# openExpress UT 0.51.3

Experimental, unsigned Ubuntu Touch prerelease. Download the complete source/installer ZIP and follow its README to update both app and helper. Verify both assets with SHA256SUMS. Public documentation and example fixture names have been privacy-redacted; original Click is unchanged.

**Hardware status:** Restores the prior startup path. The app opened via Lomiri and subsequently the launcher; the optional counter refresh was then verified in hardware testing.

# 0.51.3 · Startup recovery

Following the hardware report of a blank/hanging 0.51.2 UI, restore the 0.51.1
startup path, notification transport scheduling, and diagnostics schema 19.
Version 0.51.3 ignores the residual 0.51.2 timeline in the GUI state only, without
deleting the stored data. The specific cause is unconfirmed: parser and package
checks passed on 0.51.2, and the complete Lomiri runtime is not present on the
build host. No uninstall, factory reset, database removal, or re-pairing needed.
The separate 10-second quiet same-token refresh experiment is default-off;
the original ~2-second menu checks and immediate updates remain. The isolated
helper opt-in and out-of-app Python startup timing check are documented in
[HARDWARE-TEST-0.51.3.md](HARDWARE-TEST-0.51.3.md). No guarantee of firmware
redraw timing or confirmation that this recovery starts on the physical phone.

