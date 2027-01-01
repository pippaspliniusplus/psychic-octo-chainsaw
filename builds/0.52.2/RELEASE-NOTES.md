# openExpress UT 0.52.2

Experimental, unsigned Ubuntu Touch development build. Download the complete source/installer ZIP, including documentation, and verify both public assets against SHA256SUMS. Public historical documentation and fixture names are privacy-reviewed; the embedded Click is byte-identical to the tested build. Physical device verification of new behavior is pending.

# 0.52.2 · Automatic calendar date rollover

- On a change of the phone's local calendar date, automatically select today
  and update the calendar month/year heading, grid, date summary and date-specific
  actions. This includes midnight, month/year rollover, and resuming after sleep.
- Historical selections remain available until the next local date change; the
  Today button continues to work. A rollover does not change an open measurement
  draft, health detail or statistics page. Background scans cannot restore the old
  calendar date.
- Tested via the calendar JavaScript regressions and Qt 5 syntax check; physical
  Ubuntu Touch overnight testing remains pending. No changes to Garmin sync or
  stored recordings.

