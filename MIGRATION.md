# Private backup and future package namespace migration

0.52.11 deliberately retains `openexpress.private`. Its existing app data,
manual records, preferences and FIT/CSV inbox remain where they are. Changing
the namespace prematurely could make the old data inaccessible under Click
confinement. The OpenStore administrator must confirm whether it can be kept.
Do not uninstall the existing app merely to try the store candidate.

## Before upgrading or migrating (native phone terminal)

Close the app, disconnect the watch, and stop all three helpers:

```bash
systemctl --user stop openexpress-mtp.service openexpress-ble.service openexpress-report.service
python3 backup-app-data.py
```

Run the backup utility from the verified release's extracted directory; type
`BACKUP` after confirming the app is closed. It copies app data, including the
SQLite database, raw inbox, caches and preferences, to a new private folder
in `~/.local/share/openexpress-backups/`. It refuses symbolic links and special
files, checks source and copied hashes, checks copied SQLite integrity, and
writes `SHA256SUMS`. It never overwrites or moves the original. Verify the
printed directory using `sha256sum -c SHA256SUMS` from inside it. The backup
contains sensitive health data and device settings; do not publish it. The
separate exported reports/GPX in Downloads are not included; back those up
privately as needed. Backups are not encrypted by the app.

After an ordinary same-ID upgrade, restart only the helpers you want enabled.
If the newer viewer is not working, stop services and retain the verified
backup before considering a rollback; do not replace a live database.

## If the store requires a new package identity

No automatic migration is enabled. The reviewer-approved new build must update
all namespace references consistently (manifest, QML applicationName, app data
root, installer, startup/diagnostics and helper paths). Test on a synthetic copy
before importing any private data. Close both apps and stop helpers; use a fresh
destination owned by the phone user, with directory mode 0700. Copy the verified
backup into the approved new namespace only after code and confinement tests;
never overwrite an existing destination. Ensure manual entries and raw inbox files
are present; rebuild path-specific parsed caches where necessary, review device
trust/auto-sync and re-enable only the intended services. Keep the original data
and verified backup until the new app has passed on-device checks. Do not copy
system trust policies, notification exports or secret keys into any public build.

The exact namespace and final copy procedure remain pending OpenStore guidance;
this release intentionally performs no rename, migration or deletion.
