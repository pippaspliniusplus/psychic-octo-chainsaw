# 0.3.0 • Ubuntu Touch preview

- New Lomiri dashboard, weekly totals, sport filters, activity detail pages, device and settings pages. English and German, light and dark palettes, metric and imperial units.
- Shared SQLite cache, persistent device history, per-file checkpoints, manual verification and opt-in automatic USB import.
- Detect ambiguous USB mounts and multiple Garmin devices. Use a 25-second heartbeat threshold and a three-minute inactivity watchdog.
- Read loose and nested files together. Filter FIT types and report rejected imports separately.
- Check mandatory dependencies independently of optional libmtp support. Update the Ubuntu Touch policy version.
- Existing 0.2.0 data directory retained. Upgrade the separate helper before attaching a watch.

Preview limitations include device-dependent USB permissions and unverified physical installation. No watch writes, Bluetooth, maps, file export, account services or cloud sync.
