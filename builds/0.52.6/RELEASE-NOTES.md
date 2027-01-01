# openExpress UT 0.52.6 — signing-ready development build

This is an **unsigned** development archive with a new owner-controlled trusted signing workflow. No release private key exists in the build environment. A maintainer signs the reviewed ZIP on a secure workstation using debsigs and GnuPG, verifies the native origin signature with debsig-verify, and authenticates the complete signed ZIP using a detached OpenPGP signature. The phone must explicitly trust the maintainer's independently confirmed public release key. See [SIGNING.md](../../SIGNING.md).

The new installer rejects unsigned packages by default. For development testing only, explicitly use `bash install-phone.sh --offline --allow-unsigned`. A signed package failing native verification is rejected even with that option. No automatic root filesystem remount or AppArmor bypass. No watch/sync changes.

**Tests:** 653 executed automated tests passed (including mocked signing/installation workflows and real public-key normalization with GnuPG), JavaScript checks, Qt syntax and Click archive validation passed. The real private-key/GPG signature tests were skipped because the build environment cannot start gpg-agent; debsigs/debsig-verify are also unavailable here. The owner-signed output and actual Ubuntu Touch trust enrollment and installation remain unverified. Do not treat this unsigned archive as trusted.

[Previous 0.52.5 physical installation test passed](../../HARDWARE-TEST-0.52.5.md); it is safe to keep that installed until signing is set up.


**2027-01-01 on-device signing:** The origin signature was generated, but debsig-verify 0.29 rejected the policy (exit 12). See [hardware report](../../HARDWARE-TEST-0.52.6.md) and retry with [0.52.7](../0.52.7/), which corrects the native policy. The 0.52.6 archived binaries/checksums are unchanged.
