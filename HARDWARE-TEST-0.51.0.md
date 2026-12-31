# openExpress UT 0.51.0 — Instinct 2S Solar hardware test

## Installation

1. Keep the existing watch pairing, database and settings. Unplug USB.
2. Close openExpress. Extract the complete `openExpress-UT-0.51.0.zip` in
   Downloads, then in the normal Ubuntu Touch terminal:

       cd ~/Downloads/openExpress-UT-0.51.0
       bash install-phone.sh

   If the archive was extracted into a second wrapper folder, enter the
   actual folder containing install-phone.sh. Do not sudo the whole script.
   Installing the Click alone does not replace the companion helper.
3. Start openExpress, confirm version 0.51.0. Select the same paired watch
   in Devices > Watches > Bluetooth. Restore/start the companion if needed.
   Leave the working Music, Calls, Resume music after calls and Weather
   choices as they were in 0.50.1. Keep standalone SMS recovery off if that
   was the successful configuration. Enable smart notifications on the watch.
4. Use harmless test messages; the watch can display contents even when
   the phone is locked. Close Garmin Connect/other companion applications
   if they compete for the same watch. No factory reset or history deletion.

## A — Existing notifications (most important)

- Leave two known notifications unacknowledged in the phone's message menu,
  preferably from two different apps. Keep the message menu closed afterward.
- In Devices, tap Enable notification sync once. Wait for Connected / Watch
  subscribed and the source state; allow 30 seconds for initial sync.
- Note three counts: visible individual phone notifications, "Phone menu /
  sent to watch" in openExpress, and Messages/Notifications on the watch.
- Open the watch notification list. Can it show the test title/body?
- Export diagnostics now even if the watch still shows 0. Do not purposely
  acknowledge the messages until test C.

## B — New notification

- While connected and with a known count, get a new benign SMS from another
  phone. If possible also receive one email/app message. Leave them unread.
- Note how long until the watch increments its count, whether it vibrates,
  and whether title/body can be opened. Wait up to 30 seconds per message.
- Repeat once with the phone screen locked. Record whether the menu and
  watch reflect the new item. Do not send sensitive messages.
- Export diagnostics.

## C — Dismissal

- Dismiss one test notification from the PHONE's messaging indicator.
  Wait up to 15 seconds. The watch list/count should lose only that item.
- Dismiss the remaining test items from the phone; if the phone menu truly
  has no remaining individual messages, openExpress should show 0 rather
  than unknown and the watch should reach 0. Actual watch cache behavior
  must be observed.
- Export diagnostics.

## D — Regression: calls and music (important)

- Play music and check elapsed/remaining time, Next/Previous, and a
  longer-to-shorter title change. Send a test SMS while music plays.
- With music playing, call the phone from a second phone. Answer on
  the watch, end the call on the phone and verify music resumes and keeps
  playing. Make another call and reject it on the watch.
- If a mailbox SMS arrives after a missed/rejected call, check music keeps
  playing or resumes, as in 0.50.1. Report call alert delay (seconds).
- Check that the existing weather test/menu is still accessible; weather
  widget rendering is not a new success criterion.
- Export diagnostics. If a call or music regression appears, disable only
  notification sync and repeat that operation.

## E — Preference and cleanup

- With one harmless notification remaining on the phone, disable
  notification sync. Verify music/calls remain enabled, and phone
  notifications remain untouched. Reconnect if the watch caches the count.
- Re-enable notification sync; new snapshots should reconcile without
  creating repeated copies. Stop and start the same companion once; its
  notification preference should be retained.
- Export final diagnostics.

For each export use the app's existing diagnostics export action. Upload
the JSON, with a short note such as "A: phone 2, app 2/2, watch 0; no list"
or "B: SMS arrived after 4 s". No screenshots with personal message text
are necessary. ACKs are evidence of protocol acceptance, not proof of
display. Stop testing immediately if the known-good music/call behavior
regresses; disable notification sync and send the diagnostic JSON.
