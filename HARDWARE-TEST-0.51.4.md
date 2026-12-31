# openExpress UT 0.51.4 — Persistent message count refresh

## Install

Extract the complete 0.51.4 source/release ZIP on the Ubuntu Touch phone.
From the extracted openExpress-UT-0.51.4 directory, in a normal phablet
terminal (not root):

```bash
systemctl --user unset-environment OPENEXPRESS_COUNTER_REFRESH
bash install-phone.sh --offline
```

This installs both the Click and helper. Do not uninstall the existing app,
remove its database, or re-pair the watch. Keep existing preferences and
enable the companion and notification mirroring as before.

If the launcher is temporarily unresponsive, try:

```bash
lomiri-app-launch openexpress.private_openexpress_0.51.4
```

If it still fails, run `bash startup-check.sh` in the extracted directory.

## Hardware test: persistence

1. Reboot the phone. Start openExpress normally, if needed, and reconnect
   the companion. Do not set OPENEXPRESS_COUNTER_REFRESH.
2. Confirm that the watch is connected and notification mirroring is enabled.
3. Produce a new phone notification and leave it unread. Check that the
   watch's message count reflects it, with a target of 15 seconds.
4. Add a second real notification in the same category, and then acknowledge
   each notification separately on the phone. Check that the count follows
   the changes, including returning to zero. There should be no second
   foreground alert from the background refresh.
5. Check calendar reminders, music controls and an incoming call.

The tested 0.51.3 refresh is now the default. It runs once per changed
nonempty category, not continuously every 15 seconds. The helper sends a
quiet same-token update between 10 and 15 seconds after the ADD or REMOVE
when the Bluetooth link and current menu data are available. Zero-count
REMOVEs are sent normally. The watch's actual redraw is firmware-dependent.
A real unread notification remains a prerequisite for the count; temporary
live SMS fallback alerts are not reasserted.

## Optional troubleshooting override

Disable only the extra count refresh:

```bash
systemctl --user set-environment OPENEXPRESS_COUNTER_REFRESH=0
systemctl --user restart openexpress-ble.service
```

Restore the persistent default:

```bash
systemctl --user unset-environment OPENEXPRESS_COUNTER_REFRESH
systemctl --user restart openexpress-ble.service
```

This is not needed for normal use. The normal notification menu inventory
and Bluetooth companion preferences remain unchanged. The environment
override is temporary; the release default is active without it.

The user's hardware confirmation applies to the 0.51.3 opt-in experiment.
The new 0.51.4 release still needs the reboot test above.
