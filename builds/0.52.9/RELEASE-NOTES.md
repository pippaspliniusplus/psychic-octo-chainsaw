# openExpress UT 0.52.9 — private temporary trust installation

**Unsigned, signing-ready development release**. Reuse the dedicated release
key already held on the phone. The [0.52.8 device test](../../HARDWARE-TEST-0.52.8.md)
passed signing, native verification in a private mount namespace, Click
registration and all three services, Python import and mobile.state().
The system user-bus cleanup and previous version AppArmor-cache warnings
recurred without blocking registration/startup. Their causes are not confirmed.

After verifying the complete signed ZIP against the independently pinned
fingerprint, the integrated native phone installer now supports:

    bash install-phone.sh --offline --temporary-trust /path/to/openexpress-release-key.gpg YOUR_FULL_FINGERPRINT

Native verification is required. The installer uses a distinct private mount
namespace, stages a root-owned verified copy, checks the fingerprint, generates
a strict native policy, preserves existing trust files, mounts only temporary
read-only trust trees, and never enables unauthenticated installation in this
mode. It uses the existing user-bus probe and verifies registration before
updating helpers; hook warnings remain visible. No root filesystem remount,
permanent trust enrollment, AppArmor bypass or watch change.

**Testing:** 666 executed automated tests passed; the ephemeral GPG-agent
integration class was skipped because the build environment lacks a working
agent/native verifier. JavaScript and Click archive checks passed. The manual
0.52.8 installation passed on the phone. The integrated 0.52.9 installer
still requires an actual phone test. Temporary trust is explicitly repeated for
each signed upgrade and is not store endorsement.

See [SIGNING.md](../../SIGNING.md) and [INSTALLATION.md](../../INSTALLATION.md).
