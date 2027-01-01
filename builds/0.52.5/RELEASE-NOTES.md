# openExpress UT 0.52.5

Experimental, unsigned Ubuntu Touch development build. Download the complete source/installer ZIP, including documentation, and verify both public assets against SHA256SUMS. Public historical documentation and fixture names are privacy-reviewed; the embedded Click is byte-identical to the tested build. Physical device verification of new behavior is pending.

# 0.52.5 · User-session Click installation and verification

- Both phone and ADB installers target the logged-in user instead of all users.
  Resolve and test the existing D-Bus session; pass just its address and runtime
  directory through sudo, without starting a replacement D-Bus daemon.
- Verify the packaged Click SHA-256 and manifest before privilege escalation;
  verify the registered version and app directory before updating helpers.
  If registration is missing, retry registration for this package and user only.
  Nonzero install/registration failures stop the upgrade.
- The development Click is still unsigned: signature warnings remain expected.
  An integrity checksum is not a trusted signature. Unresolved system D-Bus
  and AppArmor cleanup warnings remain visible; no security policy, cache,
  system package or activity data is removed or bypassed by the installer.
- 0.52.4 hardware feedback: the app launched with the correct version and
  all three helper services active; Python import and mobile.state passed.
  Click list did not return the application. The 0.52.5 phone installation
  needs physical verification. Existing Health/Calendar and search fixes retained.



**2027-01-01 hardware update:** [Installation and startup retest passed](../../HARDWARE-TEST-0.52.5.md). The previous D-Bus and AppArmor cleanup warnings were absent; unsigned signature warning remained expected. The original archived binaries and checksums are unchanged.
