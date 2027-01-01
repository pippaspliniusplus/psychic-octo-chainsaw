# openExpress UT 0.52.3

Experimental, unsigned Ubuntu Touch development build. Download the complete source/installer ZIP, including documentation, and verify both public assets against SHA256SUMS. Public historical documentation and fixture names are privacy-reviewed; the embedded Click is byte-identical to the tested build. Physical device verification of new behavior is pending.

# 0.52.3 · Health tab date and chart refresh

- Health overview and daily detail now follow the local date at midnight
  and after Ubuntu Touch resumes. Calendar retains the 0.52.2 rollover fix.
- Today's daily view recomputes cached charts on resume and once per minute
  while in the foreground, so the rolling six-hour chart advances even
  without new FIT files. Skip overlapping requests and active scroll gestures.
  Keep stable health rows to preserve the visible position.
- A manual Refresh health data action scans the local inbox; the Today
  action returns from a historical day. Snapshot, statistics and measurement
  editors are not automatically changed by the rollover.
- Hardware feedback (0.52.1, 2027-01-01): 180 solar references selected,
  178 known, 2 newly imported, zero failures or remaining references.
  Phone chart showed zero-only readings; native watch display remained
  unchanged. The native watch display is not controlled by this refresh.
  Solar import and watch protocol behavior are unchanged.

