Experimental, unsigned openExpress UT 0.47.3 development build for Ubuntu Touch.

Install using the full source/installer ZIP and `bash install-phone.sh` to upgrade the independent Bluetooth helper. Verify downloads against SHA256SUMS. The ZIP is privacy-redacted (documentation and fixture names); its Click package is unchanged.

## 0.47.3 · Clear stale watch music metadata suffixes

- The Instinct 2S Solar was physically verified on 0.47.2: both progress and remaining time follow Ubuntu Touch playback without perceptible delay. A subsequent long-to-short track title transition revealed a retained suffix on the watch display.
- When replacing known metadata with shorter text, pad the serialized field with spaces sufficient to overwrite the previous sanitized UTF-8 bytes and, within the protocol limit, characters. Protect title, artist, album and player name, including empty replacements. Track data is still sent before playback state. Numeric entity values and the validated timing conversion remain unchanged. The padding is a receiver compatibility workaround, not a confirmed firmware specification. It uses the last metadata in the current connection; after reconnect, old text on the watch is not known until a track update is sent.
- Diagnostic schema 11 adds optional aggregate counters for padded text fields and padded metadata updates without retaining media content in exported diagnostics. Regression tests simulate the reported prefix-overwrite behavior, UTF-8, empty metadata, length limits and the separate playback-update sequence. Physical testing on an Instinct 2S Solar confirmed that long-to-short title changes now display correctly. Playback progress and remaining time continue to work.

Historical Bluetooth sports activity recovery remains experimental. Call handling is not implemented.

**Physical validation:** Instinct 2S Solar and standard Ubuntu Touch Music app: music controls, metadata, progress, remaining time and long-to-short title change.
