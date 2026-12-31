# 0.51.3 startup recovery — Instinct 2S Solar

The user reported 0.51.2 opens but hangs or stays blank. Root cause is not
confirmed; the build host does not have the full Lomiri/PyOtherSide runtime.
0.51.3 restores the tested 0.51.1 app and helper path by default, drops any
residual 0.51.2 experimental update timeline from the GUI read (not from the
database), and removes new timeline production. The 10-second quiet count
refresh is an opt-in isolated experiment; it is disabled by default.

## First test: startup only

If possible, before updating close the 0.51.2 app, run
`systemctl --user stop openexpress-ble.service`, then reopen 0.51.2. Note
whether the UI opens. This pauses Bluetooth only, preserving settings/data.
If you do not upgrade at once, restart it with
`systemctl --user start openexpress-ble.service`.

Extract the entire 0.51.3 ZIP; install as the regular phone user:

    cd ~/Downloads/openExpress-UT-0.51.3
    bash install-phone.sh --offline

Use the actual extracted folder if nested. If dependency provisioning is
needed, use the normal installer (without --offline). Close the old app
before installing; no uninstall, database removal, re-pairing, or watch reset.
The installer starts the helpers again. Confirm the UI displays 0.51.3 and
ordinary notifications, music and calls work with the same settings.

## If it still hangs

Close the app, stop the BLE helper as above, reopen and observe. From the
extracted new release directory, run:

    bash startup-check.sh

Optionally run `bash startup-check.sh --scan` if state succeeds but the
initial activity scan may be slow. The check prints timing and status rather
than imported health data or message contents. It does not change services.
A traceback can contain local paths; review before sharing. Capture this
before restarting the BLE helper:

    journalctl --user -u openexpress-ble.service -n 40 --no-pager
    ls -t ~/.cache/upstart/application-click-openexpress.private_*.log 2>/dev/null

If the app log exists, use tail to inspect its latest lines. On phones using
the journal, filter user journal entries for openexpress instead. Review logs
for any private details before sending. Log availability depends on the UT
version and whether developer mode keeps logs. Reference:
https://docs.ubports.com/en/latest/appdev/guides/writeable-dirs.html

## Later: isolated counter experiment (only after startup succeeds)

The current default uses the original ~2-second menu checks and immediate
notification updates. Do not enable the new refresh until successful UI and
ordinary notification testing has been confirmed. To enable it temporarily:

    systemctl --user set-environment OPENEXPRESS_COUNTER_REFRESH=1
    systemctl --user restart openexpress-ble.service

This makes one quiet MODIFY attempt after 10 seconds for a changed nonempty
category (expires 15 seconds after the original update), without new telemetry
or UI changes. No repeated remove when the category is empty. The watch
firmware controls its own redraw. The experimental setting is scoped to the
user service manager environment and normally clears on logout/reboot.
Measure 0→1, 1→2, 2→1 and 1→0, and watch for repeated alerts. Disable the
experiment using:

    systemctl --user unset-environment OPENEXPRESS_COUNTER_REFRESH
    systemctl --user restart openexpress-ble.service

Keep normal notification sync enabled; music/call behavior is unchanged by
default. Send 0.51.3 diagnostics if the app opens.
