# Instinct 2S Solar — notification counter, 0.51.2

## Installation

Close openExpress and unplug USB. Extract the complete ZIP (not just Click).
Run in the normal phone terminal:

    cd ~/Downloads/openExpress-UT-0.51.2
    bash install-phone.sh

Use the actual extracted folder if nested. Open the app and confirm 0.51.2.
Keep the paired watch, existing settings and enabled notification sync.
Do not reset or erase any data. Enable watch vibration for texts and apps.

## Counter timing (primary test)

1. Start with a known phone menu and watch count. Create a missed call or a
   calendar reminder, leaving it unacknowledged in the actual phone messages
   indicator. Note when the phone indicator changes, not when a call rings.
2. Watch the normal watch face without opening the Notifications glance.
   Record the time at which its count changes. Target: within 15 seconds.
3. Leave the notification for at least 15 seconds; check for any duplicate
   popup or vibration around 10 seconds after the first alert. No new alert
   is intended. If it repeats, report it.
4. Create a second notification in the same category, then acknowledge one
   on the phone. Measure 2→1. Acknowledge the last, measure 1→0.
5. If the count is stale after 15 seconds, open Notifications on the watch.
   Note whether the list is already correct or whether opening it updates
   the face count. Record how long the count took. Export diagnostics while
   connected (Settings → Export diagnostics).
6. Repeat for calendar reminders if available, noting whether the reminder
   appears on watch and whether the count increases.

The helper already polls every ~2 seconds, sends changes immediately, and
tries one quiet reassertion of a changed nonempty category after 10 seconds
(15-second deadline from observation). A zero count is sent in the final
REMOVE. The exact watch face redraw remains under firmware control. Calls,
pending protocol ACKs or an unexposed phone menu item can delay the target.
No duplicate synthetic messages or forced watch resets are used.

## Regression

Check a music track switch, incoming call and post-call music resumption.
SMS opt-in fallback and calendar recognition from 0.51.1 are unchanged.

Please report approximate times for 0→1, 1→2, 2→1, 1→0, in seconds; whether
vibration or popups repeated; and whether opening the watch notification list
changed the counter. Send the fresh 0.51.2 diagnostics.

## Hardware status at publication

Known startup failure reported on physical hardware (blank/hanging or no launch). Historical archive only; superseded by 0.51.3 and later. Do not install for routine use.
