# Hardware test — 0.52.11 signing and trusted installation

Date: 2027-01-01. Physical Ubuntu Touch phone. Results reported directly by the
device owner; no raw terminal log or screenshot was supplied for the final
successful installation confirmation.

## Results

| Test | Result |
|---|---|
| Reuse existing dedicated signing key inside Noble Libertine | Pass — owner confirmed |
| Sign 0.52.11 and produce the `signed-0.52.11` folder | Pass — owner confirmed after direct Libertine signing |
| Verification and trusted installation of 0.52.11 on physical phone | Pass — owner confirmed |
| Individual startup service outputs and Python/`mobile.state()` output | Not separately reported |
| Clean OpenStore installation, helper-only installation, store reviewer | Pending |
| Garmin synchronization, calendar/health, privacy-safe screenshots, and keyboard regression retest | Not separately reported for 0.52.11 |

## Method and scope

An earlier signing attempt did not produce the signed output directory. The
owner entered the existing Noble Libertine container and ran the release
signer directly with the existing key. This successfully produced the signed
folder; no new signing key or manual creation of the output directory was
needed. The owner then used the on-phone verification/trusted installation
procedure documented in [SIGNING.md](SIGNING.md) and reported success.

The prescribed procedure checks checksums and the independently pinned full
public key fingerprint, verifies the detached signature of the complete ZIP,
extracts a clean copy, compares the standalone signed Click to the ZIP member,
and invokes `install-phone.sh --offline --temporary-trust`. Native verification
in a private mount namespace is required before Click installation. It is not
permanent trust enrollment and uses no unsigned-installation override.

The owner's confirmation records successful signing and trusted installation;
it is not a raw verification transcript, evidence of each service's startup
state, a clean OpenStore installation test, or evidence that prior system-hook
warnings have disappeared. The exact signed bytes remain under the owner's
control on the phone. The original published GitHub ZIP and Click remain
unsigned, signing-ready and unchanged; their checksums remain valid.

## Publication follow-up

Proceed with the [OpenStore manual review request](OPENSTORE.md) for the
separate optional background services, package identity and accepted signing
format. Capture only synthetic screenshots as described in [SCREENSHOTS.md].
The official `click-review` result and a clean store-installation/helper-only
test remain pending. No key fingerprint, private signing key, device identity,
personal health data, or screenshots are included in this report.
