# openExpress UT 0.52.7 — native signing policy correction

**Unsigned, signing-ready development release**. Reuse the existing maintainer-held signing key. 0.52.6 on-device signing generated the origin signature but native debsig-verify 0.29 rejected the verification policy (exit 12). 0.52.7 corrects the obsolete HTTP policy namespace to HTTPS, uses a consistent long issuer ID for policy matching, and still validates the full fingerprint and public-only single-key keyring. The native verification remains mandatory. On failure it prints a detailed verifier trace and emits no signed output.

The detached ZIP signature is verified using gpgv with the same pinned public keyring, without starting an additional GPG agent. A new sign-phone.sh wrapper runs signing directly through the selected existing Libertine container. Follow [SIGNING.md](../../SIGNING.md). No secret key is included. Only trust a verified signed release; do not install an unsigned build as a workaround for a signature failure.

**Testing:** 657 executed automated tests passed, including strict namespace/long-ID policy checks, real public-key normalization, mocked signing/verification failures and the phone wrapper; Qt, JavaScript and Click archive checks also passed. Private-key cryptographic integration tests were skipped due to the unavailable GPG agent/native signing tools in the build environment. The actual 0.52.7 signed release and phone trust enrollment still need to be tested. No watch configuration or sync changes.

[0.52.6 signing hardware test](../../HARDWARE-TEST-0.52.6.md) · [0.52.5 successful installation test](../../HARDWARE-TEST-0.52.5.md).
