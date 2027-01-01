# Privacy — openExpress UT 0.52.11

openExpress UT is an independent open-source local activity/health viewer,
not affiliated with Garmin. No app account is required. The Click does not
include analytics, advertising, or an automatic health/fitness cloud upload.
It is not a medical device; charts reflect recorded data, not a diagnosis.

## Data, purpose and storage

- Imported FIT/CSV and GPX may contain activity timestamps, routes, GPS,
  heart rate, stress, sleep, body battery, training metrics, blood pressure,
  weight and other sensitive information. The app stores imported files,
  parsed caches, manual entries, preferences, paired/trusted device references
  and service/diagnostic state under `~/.local/share/openexpress.private/`.
- The user database and files are not encrypted by the app. Device OS access
  controls and user backups matter. Other apps or users with sufficient access
  may read local files; the separate helpers have the phone user's privileges.
- Explicit FIT, GPX, PDF and diagnostic exports are written locally, commonly
  to Downloads/openExpress-UT. Exports may contain sensitive measurements or
  location information; review before sharing. User-initiated external upload
  via another app or website is governed by that service's privacy policy.
- Removing the helper does not erase the inbox or database. Back up or delete
  private files deliberately, through the phone filesystem with app/services
  stopped. See MIGRATION.md. Files copied into Downloads remain until removed.

## Optional services and communications

The confined Click is a local viewer. The separately consented USB/MTP helper
reads supported files from a connected device; Bluetooth uses the selected
paired device and system Bluetooth services. The helpers run as the normal
phone user outside Click confinement; they do not need root. Standard device
pairing and access permissions still apply. Automatic Bluetooth sync is off
by default. Experimental companion features (if expressly enabled) can access
and forward notifications, incoming call state, media control/state, find-phone
requests and cached phone Weather area/forecast/location over the paired link.
They may access personal content locally in order to forward it; do not opt in
if that disclosure to the watch is unwanted. Phone Weather may independently
use network providers. The app does not fetch its own cloud forecast or require
Garmin credentials. Missing optional system libraries may be downloaded from
authenticated Ubuntu package repositories if the user chooses the non-offline
helper installer; `--offline` prevents this installer network provisioning.

## Support and publication

Report issues at https://github.com/pippaspliniusplus/psychic-octo-chainsaw/issues.
Do not post personal health, GPS, device identifiers, notification contents,
secret signing keys, logs with personal data or production screenshots to the
public issue tracker. Use the documented structural diagnostic export where
appropriate and inspect it first. OpenStore and GitHub have their own account,
store and hosting privacy policies. The project maintainer's GitHub noreply
address is package metadata, not a support email; use the issue tracker for
non-sensitive support.
