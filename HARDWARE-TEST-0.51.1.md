# Instinct 2S Solar — 0.51.1 hardware test

## Install
Close openExpress and unplug USB. Extract the full 0.51.1 release ZIP. Run in the
normal phone terminal (not sudo):

    cd ~/Downloads/openExpress-UT-0.51.1
    bash install-phone.sh

Enter the actual extracted folder if it is nested. Start the app, check 0.51.1,
and reconnect the same paired watch. Preserve Music, Calls, Resume music after
calls and Weather settings from the working test. Do not reset the watch or
delete any data.

## Watch vibration
Hold MENU > Phone > Smart Notifications > Status On. In General Use, select
the Texts/SMS and Apps notification types and enable vibration (and status).
Check During Activity separately if desired. Disable Do Not Disturb during
this test and wear the watch. The Garmin manual describes these choices;
openExpress uses GNCS foreground notification flags and does not override them.
Existing missed notifications are intentionally quiet on reconnection.

## A — New SMS (highest priority)
1. In Devices > Watches > Bluetooth > Companion, leave Notification sync
   enabled and enable **SMS arrival fallback**. It is separate from music
   resumption, disabled by default, and will briefly reconnect.
2. Wait until Connected, Watch subscribed, and SMS fallback status is listening.
3. With the phone's messaging app closed and the phone screen locked, send one
   harmless SMS from another phone (no secrets or personal content).
4. Wait 15 seconds. Note whether the phone shows a banner, whether the SMS is
   in its messaging indicator or only in the Messaging app, whether the watch
   vibrates, whether the watch shows the sender/text, and the watch count.
   Fallback waits four seconds for a matching actual menu item. The fallback
   is a temporary notification, not an unread record.
5. Export diagnostics while the SMS is visible, even if the watch shows 0.
   Expected: SMS signals +1, either matched menu +1 or fallback sent +1,
   foreground requests +1, GNCS UPDATE ACK and possibly DATA ACK if the watch
   requests attributes. ACKs do not guarantee display or vibration.
6. If it was a fallback-only notification, wait 2 minutes and verify count
   returns to the preceding value; if a real phone menu item appeared, dismiss
   it on the phone and verify count decreases. The fallback cannot track
   handset read status if the menu never exposes the SMS.

## B — Missed calendar reminder
Create a harmless calendar event a few minutes ahead with an enabled reminder.
Wait for the reminder without acknowledging it, including when its popup times
out. Check the phone's messaging indicator for a missed reminder. Once present,
expect a Calendar notification on the watch (category SCHEDULE), a foreground
alert for a newly observed item, and count +1. A previously existing reminder
syncs quietly. Acknowledge it on the phone; the watch count should decrease.
Export diagnostics (record whether the phone menu showed the reminder).
If Ubuntu Touch does not expose a missed reminder, the watch cannot obtain it
from the messaging indicator; do not grant new permissions or reset anything.

## C — Regression
Repeat one missed-call notification and acknowledge it on the phone. Check that
existing old notifications and dismissals still work. Play music, try Next,
Previous, remaining time and title changes. Make a real test call and reject or
answer it; verify music resumption as before, including after a mailbox SMS.
Disable only SMS arrival fallback if any music/call behavior regresses and
repeat the operation. Export diagnostics.

Please report A and B in particular, including actual vibration yes/no. The
software cannot verify physical vibration. Weather and history recovery are
unchanged. No personal notification contents are included in exported diagnostics.
