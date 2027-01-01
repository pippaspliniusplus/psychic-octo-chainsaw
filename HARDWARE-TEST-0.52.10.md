# Hardware test — 0.52.10 trusted installation and keyboard rotation

Date: 2027-01-01. Physical Ubuntu Touch phone. Results reported directly
by the device owner; no raw terminal log or screen recording was supplied
for this follow-up confirmation.

## Results

| Test | Result |
| --- | --- |
| On-device signing of 0.52.10 with the existing dedicated key | Pass — owner confirmed |
| Trusted installation of 0.52.10 using the temporary-trust workflow | Pass — owner confirmed |
| Original search-bar keyboard issue after rotation with automatic orientation enabled | Pass — owner confirmed the bug is fixed |

The report follows the all-in-one verification and trusted installation
procedure: verify the pinned signing fingerprint, detached ZIP signature
and checksums in Libertine; extract into a fresh directory; then invoke
the native installer with `--temporary-trust`.
This mode requires native signature verification in a private mount
namespace, not unauthenticated installation or permanent system trust
enrollment.

## Scope of verification

The original issue was that tapping the empty search field and turning
the phone left the on-screen keyboard visible until the app was closed.
The owner confirmed that this reported behavior is fixed in 0.52.10.
Individual search screens, both rotation directions, typed-query retention,
reopening behavior, startup-service output and the status of the earlier
D-Bus/AppArmor cleanup warnings were not separately reported for this test.
The broader [search keyboard checklist](SEARCH-KEYBOARD.md) remains available
for additional testing. No new Garmin/watch or health-data test is claimed.

The previous [0.52.8 installation log](HARDWARE-TEST-0.52.8.md) documents
the manual native temporary-trust test, including the unresolved hook
warnings. This confirmation establishes success of the reported 0.52.10
trusted installation and keyboard regression, not resolution of those
system-hook warnings.

Only the test outcome is published. No signing-key fingerprint, private
key, device identifier, personal data or health data is included. The
original published unsigned ZIP and its checksums remain unchanged.
