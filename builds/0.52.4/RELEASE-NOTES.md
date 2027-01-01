# openExpress UT 0.52.4

Experimental, unsigned Ubuntu Touch development build. Download the complete source/installer ZIP, including documentation, and verify both public assets against SHA256SUMS. Public historical documentation and fixture names are privacy-reviewed; the embedded Click is byte-identical to the tested build. Physical device verification of new behavior is pending.

# 0.52.4 · Fixed search for Settings and device status

- A search field stays above the scrolling list on Settings, Devices and
  the FIT archive. It filters live cards by titles, descriptions, section
  and device-group names. Case and German diacritics are accepted.
- Search also finds collapsed diagnostic details and displays matching lines;
  the original card can still be opened for full details. Search does not
  reveal raw FIT values unless raw preview was explicitly enabled.
- Per-tab queries are retained until cleared; opening a FIT file clears its
  list search. Matching items keep their original group headings and actions.
  No results shows an actionable instruction to change or clear the query.
- Existing Calendar and Health date refresh, Bluetooth sync and data handling
  retained. Phone keyboard and scrolling behavior require hardware testing.

