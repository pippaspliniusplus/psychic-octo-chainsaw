# Bluetooth companion and historical activity recovery — 0.47.3

This release improves the previously physically validated experimental watch-side music control and opt-in background companion session without changing the existing read-only USB workflow. It does not implement call acceptance, rejection or notification forwarding.

## Install on Ubuntu Touch

Keep the existing local database and watch recordings. Extract the full source ZIP onto the phone, enter the extracted directory and run:

```sh
bash install-phone.sh
```

The installer updates the unsigned Click and the user-session helper. Installing only the Click cannot update the Bluetooth helper. Confirm the application and helper are both 0.47.3 in Devices. Disconnect USB before Bluetooth tests.

## Physical watch test sequence

### 1. Historical recovery first

1. Open Devices and find the paired watch in Bluetooth.
2. Select **Recover activity summaries (ExploreSync)**, not **Recheck ExploreSync history**. Allow up to six minutes.
3. Examine **Activity references returned as tracks** and **Alternative TRACK retrieval**. The cached Health Snapshots should not require reclassification unless their versions changed. A missing-sport TRACK triggers independent point, summary, statistics and second sport requests. The successful Activity reply must match the requested reference. Only well-supported activity summaries are imported; generic, incomplete or inconsistent tracks remain deferred. Previously classified snapshots remain cached.
4. Check Activities and export diagnostics. A new summary is a successful recovery only if it corresponds to an actual recorded workout. A TRACK reply alone is not proof of an activity; no route is fabricated.

### 2. Persistent session

1. Select **Enable persistent companion connection** under the paired watch.
2. Wait for Connected. If the watch requests phone pairing, use the normal operating system pairing procedure; do not delete the existing pairing or reset the watch merely to test this feature.
3. Close openExpress UT and verify the link remains available when the phone is awake. Briefly disconnect Bluetooth or move the watch out of range; return and allow reconnect backoff (5 seconds to 5 minutes).
4. With companion enabled, run a standard Bluetooth sync in the app. The companion should release the link for sync and reconnect afterward.

### 3. Music controls

1. Select **Enable music controls** (separate opt-in).
2. Open a phone media player that exposes an MPRIS session. Start playing music. A player that does not advertise an MPRIS interface cannot be controlled by this feature.
3. Open Music Controls on the Garmin watch (usually from its CTRL menu). Note how long the initial metadata takes to appear. Test pause/resume and volume as before.
4. Press Next **once**, check the phone track and watch metadata, then wait at least five seconds. Press Next again and repeat. Press Previous once early in a track, then once after ten seconds of playback. Wait at least five seconds between commands. This allows each outcome to be observed independently.
5. On Devices, read **Music command results**. A dispatched command was accepted by the phone player; changed means a track ID or identifying metadata changed, restarted means the same identifiable track position moved back, unchanged means neither was observed within four seconds, unverified means there was insufficient evidence, and superseded means another command arrived before resolution. These are observational results, not guarantees of causation.
6. Export diagnostics while connected, then disable music controls and disconnect companion. Export a second report to check retained counters.


MPRIS property/owner signals trigger cache refresh, with a one-second polling fallback. Static metadata or playback changes are sent promptly; position-only refreshes are limited to two seconds. A track change command is never automatically repeated. Music actions target the currently selected MPRIS player (playing preferred; then paused). Volume is adjusted in player-level increments, not system or headphone volume. The helper does not start media players or download music. Metadata goes only from the local player to the chosen watch during opt-in use; it is not written to the app data or diagnostic export. Diagnostics contain structural status and counters rather than media content. The live counters are cumulative over the helper instance. The last meaningful structural report survives a helper restart. First metadata timing begins when the Garmin session object is created, not when Bluetooth is first requested; connection timing covers the complete connection and handshake.

### 4. Music preview timing regression

1. Play a local song of known duration in the standard Ubuntu Touch Music app; wait 20–30 seconds before opening the watch's music preview while scrolling glances.
2. Check that the progress indicator advances and the remaining time is nonzero and decreases. Pause for five seconds and check that progress stops; resume, then skip to the next track and check the new duration.
3. If remaining time still reads +0:00, check **Music timing** in Devices (duration and position availability). Export diagnostics while playback is in progress, without sending the music file or private title.
4. The timing report distinguishes a missing length, a zero/stalled position, successful direct and fallback reads, observed position increases, watch update acknowledgments, a confirmed nanosecond position correction and default playback-rate usage. On a nonstandard source, allow several seconds of uninterrupted playback for two timing observations to confirm the unit conversion. In Devices, Music timing should display Nanosecond position corrected. No playback position or duration values are stored in the report.

The community [GarminSupport.java](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/GarminSupport.java) sends track metadata before playback state. The [MPRIS Player interface](https://specifications.freedesktop.org/mpris/latest/Player_Interface.html) defines Position in microseconds and does not guarantee a PropertiesChanged signal for progression. The helper uses separate track and playback updates and directly queries timing. The 0.47.2 compatibility path corrects a verified nanosecond position before submitting it to the watch; duration remains in the standard microsecond units. If Rate is absent, playing defaults to 1x and paused to zero. If a player omits duration or position, unavailable timing is reported instead of synthesizing it.

### 5. Shorter track title regression (0.47.3)

1. Play a song with a long title, then skip to a short title. Open the watch music preview before and after the change.
2. Confirm that no characters from the earlier title remain. Repeat with shorter artist and album names, then return to the longer title. Try an automatic end-of-track transition if convenient.
3. Confirm that the already-verified remaining time and progress are still synchronized. Export diagnostics if a suffix remains; the aggregate metadata_text_padded_fields and metadata_text_padded_updates counts indicate if the compatibility path was used.

The workaround is intentionally scoped to the text fields, using the previous metadata in the current session. It does not alter playback position, duration, refresh intervals or other Bluetooth services. First update after reconnect has no prior field length to use. A physical test on an Instinct 2S Solar confirmed that shortening a track title now clears the earlier suffix. The playback timing had already been physically validated in 0.47.2.

## Implementation and limitations

Only one Bluetooth lease is maintained by the existing helper. Normal sync requests temporarily release it. Reconnection is automatic while the system allows the user-session helper to run; no suspend inhibitor is used. Recovery remains read-only. Track-derived summaries can lack original FIT samples and GPS tracks; ambiguous data is never converted into workouts. The watch must actually implement the relevant Garmin GFDI media commands and support this handshake. This is not a certified Garmin Connect replacement. Hardware compatibility is still unverified by the automated tests.

Protocol reference: pinned community implementation of [MusicControlMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlMessage.java), [MusicControlCapabilitiesMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlCapabilitiesMessage.java) and [MusicControlEntityUpdateMessage](https://github.com/3AvisD/Gadgetbridge/blob/87c7c32a6a4aa63b61d88aa817d1063eef656ea7/app/src/main/java/nodomain/freeyourgadget/gadgetbridge/service/devices/garmin/messages/MusicControlEntityUpdateMessage.java); [MPRIS specification](https://specifications.freedesktop.org/mpris/latest/).

The new regression tests simulate the peer and player; they do not prove on-device behavior. Keep the existing USB route as a fallback.
