# Bluetooth companion and historical activity recovery — 0.46.0

This release adds experimental watch-side music control and an opt-in background companion session without changing the existing read-only USB workflow. It does not implement call acceptance, rejection or notification forwarding.

## Install on Ubuntu Touch

Keep the existing local database and watch recordings. Extract the full source ZIP onto the phone, enter the extracted directory and run:

```sh
bash install-phone.sh
```

The installer updates the unsigned Click and the user-session helper. Installing only the Click cannot update the Bluetooth helper. Confirm the application and helper are both 0.46.0 in Devices. Disconnect USB before Bluetooth tests.

## Physical watch test sequence

### 1. Historical recovery first

1. Open Devices and find the paired watch in Bluetooth.
2. Select **Recover activity summaries (ExploreSync)**, not **Recheck ExploreSync history**. Allow up to six minutes.
3. Examine **Activity references returned as tracks** if a TRACK response appears. The successful Activity reply must match the requested reference. Only well-supported activity summaries are imported; generic, incomplete or inconsistent tracks remain deferred. Previously classified snapshots remain cached.
4. Check Activities and export diagnostics. A new summary is a successful recovery only if it corresponds to an actual recorded workout. A TRACK reply alone is not proof of an activity; no route is fabricated.

### 2. Persistent session

1. Select **Enable persistent companion connection** under the paired watch.
2. Wait for Connected. If the watch requests phone pairing, use the normal operating system pairing procedure; do not delete the existing pairing or reset the watch merely to test this feature.
3. Close openExpress UT and verify the link remains available when the phone is awake. Briefly disconnect Bluetooth or move the watch out of range; return and allow reconnect backoff (5 seconds to 5 minutes).
4. With companion enabled, run a standard Bluetooth sync in the app. The companion should release the link for sync and reconnect afterward.

### 3. Music controls

1. Select **Enable music controls** (separate opt-in).
2. Open a phone media player that exposes an MPRIS session. Start playing music. A player that does not advertise an MPRIS interface cannot be controlled by this feature.
3. Open Music Controls on the Garmin watch (usually from its CTRL menu). Try pause/resume, next, previous and volume up/down if available. Check the displayed track title/artist, if the watch shows this metadata.
4. Look for command counters and media-player availability on the companion card. A failed command does not mean the phone system or headphone volume was changed.
5. Disable music controls and verify they no longer work; select **Disconnect companion** to stop reconnect attempts.
6. Export a diagnostics file for analysis.

Music actions target the currently selected MPRIS player (playing preferred; then paused). Volume is adjusted in player-level increments, not system or headphone volume. The helper does not start media players or download music. Metadata goes only from the local player to the chosen watch during opt-in use; it is not written to the app data or diagnostic export. Diagnostics contain structural status and counters rather than media content.

## Implementation and limitations

Only one Bluetooth lease is maintained by the existing helper. Normal sync requests temporarily release it. Reconnection is automatic while the system allows the user-session helper to run; no suspend inhibitor is used. Recovery remains read-only. Track-derived summaries can lack original FIT samples and GPS tracks; ambiguous data is never converted into workouts. The watch must actually implement the relevant Garmin GFDI media commands and support this handshake. This is not a certified Garmin Connect replacement. Hardware compatibility is still unverified by the automated tests.

Protocol reference: pinned community implementation of [MusicControlMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlMessage.java), [MusicControlCapabilitiesMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlCapabilitiesMessage.java) and [MusicControlEntityUpdateMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlEntityUpdateMessage.java); [MPRIS specification](https://specifications.freedesktop.org/mpris/latest/).

The new regression tests simulate the peer and player; they do not prove on-device behavior. Keep the existing USB route as a fallback.
