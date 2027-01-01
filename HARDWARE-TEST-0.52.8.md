# Hardware test — 0.52.8 trusted installation

Date: 2027-01-01. Ubuntu Touch 24.04 phone. User-reported terminal output from
the physical device. No key fingerprint, private material or health data is
published here.

| Check | Result |
| --- | --- |
| Complete release signed in Noble Libertine with existing dedicated key | Owner reported success |
| Native debsig-verify 0.29 executable | Found at /usr/bin/debsig-verify |
| Native /usr and /etc before installation | Read-only |
| Private mount namespace capability | Pass |
| Click checksum, original and root-owned staging copy | Pass |
| Native signature selection and verification under private temporary trust | Pass |
| Native Click installation without --allow-unauthenticated | Package registered |
| Registered Click manifest/version | openexpress.private 0.52.8 |
| USB/MTP and Bluetooth dependency checks | OK |
| openexpress-mtp, openexpress-ble, openexpress-report services | All active |
| Installed Python import | OK (0.20 s) |
| mobile.state() | OK (0.00 s) |
| System user-bus cleanup hook | Warning: connection closed |
| Previous version AppArmor cache cleanup | Warning: error removing stale cache |
| Launch via Lomiri independently checked | Not yet reported |
| Permanent trust enrollment / post-install root mount recheck | Not performed/reported |

The native terminal created a separate private mount namespace, staged the
public key and verification policy, bind-mounted the staging trees over the
native debsig directories read-only, verified the Click using debsig-verify,
and invoked native Click installation with the logged-in user and no
unauthenticated flag. The user then verified the registered manifest and
successfully updated and tested the helpers. The temporary trust was not an
OpenStore certificate or permanent system trust enrollment.

The system hook warnings did recur during removal of the prior version.
The manual verification/install sequence did not run the normal installer's
session-bus probe beforehand. The cause of the warnings has not been
established. They did not prevent registration and startup in this test.
Do not delete AppArmor caches or weaken system security to hide them.

0.52.9 integrates the successful namespace design with the existing
session-bus probe, explicit target-user installation, strict native
verification, registered-manifest checks and visible hook diagnostics.
The integrated installer still requires its own phone test. The root
filesystem is not made writable and no permanent trust files are installed.
