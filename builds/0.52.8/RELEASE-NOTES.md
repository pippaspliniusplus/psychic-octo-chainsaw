# openExpress UT 0.52.8 — direct GnuPG package signing

**Unsigned, signing-ready development release**. Reuse the existing
maintainer-controlled signing key. The 0.52.7 phone test confirmed native
policy selection, but debsigs 0.1.26 generated a signature that failed native
verification. A temporary direct GnuPG signing diagnostic on the same phone
then passed independent gpgv verification and debsig-verify 0.29. The cause of
the original debsigs failure was not independently established.

0.52.8 implements the successful signing method: explicit three-member
origin payload, binary detached signature, append as _gpgorigin, verify
embedded signature with fingerprint-pinned public key, require native
verification, then sign and verify the full ZIP. No signed output is emitted
unless all three checks pass. Both signing operations use loopback pinentry;
debug output is no longer overridden by verbose mode. The recommended
interactive Libertine terminal workflow avoids the previously observed
launcher job-control issue, though the new full workflow needs testing.

**Testing:** 660 executed automated tests passed; the ephemeral GPG-agent
integration class was skipped because the build environment lacks a working
agent/native verifier. JavaScript and Click archive checks passed. Direct
GnuPG signing and native verification were device-tested with a temporary
0.52.7 Click; the complete 0.52.8 signed release and trusted installation
remain to be tested. No watch, Garmin sync, health data or AppArmor changes.

See [SIGNING.md](../../SIGNING.md), [0.52.7 phone test](../../HARDWARE-TEST-0.52.7.md)
and [INSTALLATION.md](../../INSTALLATION.md).
