# openExpress UT 0.52.10 — search keyboard rotation fix

**Unsigned, signing-ready development release.** Reuse the existing dedicated
signing key and the 0.52.9 temporary-trust install workflow. The reported bug
occurred after tapping a search field without typing and turning the phone
with automatic rotation enabled; the keyboard remained onscreen until the
app was closed.

This build tracks search focus, dismisses the keyboard on screen orientation
and view-width changes, directs focus to a non-text item, and retries the hide
once after settling (350 ms). Newly focused search cancels the retry, so normal
typing can continue after re-tapping the bar. Pending dismissal is scoped to
search, not unrelated text fields. Search content, filtering and sticky
placement remain unchanged. No watch, health, Bluetooth, security policy,
or installation protocol changes.

**Testing:** 666 executed automated Python tests passed, including the
installation tests; the private-key integration class was skipped because
the build environment lacks a working GPG agent/native verifier. The new
mocked search keyboard lifecycle JavaScript tests and existing keyboard-free
search regression tests passed, as did the Qt 5 QML syntax parser and Click
archive checks. The physical device retest was pending at build time.

See [SEARCH-KEYBOARD.md](../../SEARCH-KEYBOARD.md) for reproduction and
device checklist, [SIGNING.md](../../SIGNING.md) and [INSTALLATION.md](../../INSTALLATION.md).

**Hardware follow-up (2027-01-01): PASS.** The device owner confirmed success
signing 0.52.10, installing with the trusted temporary-namespace workflow,
and resolving the reported stuck keyboard after rotation. See the
[full hardware test](../../HARDWARE-TEST-0.52.10.md). Individual checklist
cases and earlier system-hook warnings were not separately reported.
The original downloadable ZIP and checksums are unchanged.
