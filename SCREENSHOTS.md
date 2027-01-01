# Privacy-safe OpenStore screenshots

The host does not have the full Lomiri/PyOtherSide QML runtime, so actual
screenshots must be captured on a compatible Ubuntu Touch device. Do not use
old personal screenshots or invented UI mockups to advertise the application.

The included `demo-preview.py` generates all-new synthetic FIT activities,
health snapshots, wellness and manual measurements in a temporary HOME. It
launches the actual release QML from a temporary copy, marks the header
`DEMO · 0.52.11` and uses a separate demo applicationName. It does not touch
the installed database or start live helpers. A fresh data fixture is generated
relative to the device's current date; it contains no GPS, serials, real names,
accounts or user records. This is a private screenshot session, not a supported
second installed Click. Close the demo viewer to remove the temporary folder.

Validate the fixtures from the verified release folder:

```bash
python3 -B demo-preview.py --check
```

On an Ubuntu Touch graphical user session with `qmlscene`, Lomiri.Components
and PyOtherSide installed, close the installed app then run:

```bash
python3 -B demo-preview.py
```

Capture the following real views using the phone's screenshot function:

1. Home: recent synthetic workouts and weekly activity totals.
2. Calendar: activity, snapshot and health markers and selected-date summary.
3. Health: synthetic wellness trend and recorded measurement cards.
4. Settings: show the persistent search bar with a short entered query.

If the native Terminal is confined and graphical launching is denied, use a
clean test profile/device with synthetic data or an approved developer graphical
session; do not disable confinement to capture screenshots. Review the captured
images for notification banners, personal status info, file paths and identifiers
before uploading. Choose portrait screenshots at the device's native resolution;
no health or GPS data from a real person. Actual graphical launch/capture is
pending device testing and these files contain no claimed store screenshots yet.
