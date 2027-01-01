# openExpress UT 0.52.6 — phone signing test

**Date:** 2027-01-01. **Status:** Signing command reached native policy verification; no verified signed release was emitted.

Ubuntu Touch user-reported results, inside the Noble Libertine container:

- GnuPG signing key generated and available in the container; no private key
  or signer fingerprint stored in this report.
- debsigs 0.1.26 and debsig-verify 0.29 installed.
- GPG selected the intended primary key and debsigs added the origin signature.
  The signing script reached the native verification call.
- Native debsig-verify reported `No applicable policy found`, exit status 12.
  This indicates a policy-selection failure rather than a demonstrated bad
  cryptographic signature. No signed release directory was created.
- The host's missing TLS preload library generated incidental loader warnings
  within Libertine, but did not stop signing.

0.52.6 used the obsolete HTTP XML policy namespace. 0.52.7 changes it to the
HTTPS namespace expected by debsig-verify >= 0.18, uses the long issuer key ID
in native policy rules, and retains full-fingerprint public-key validation.
The signing key can be reused. Native policy selection and signed ZIP
verification must be retested with 0.52.7 before trust enrollment or signed
installation is attempted. No watch changes were made.

[Previous 0.52.5 successful installation test](HARDWARE-TEST-0.52.5.md).
