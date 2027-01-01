# Search keyboard rotation regression

Reported 2027-01-01 on a physical Ubuntu Touch phone. The exact installed
version was not specified. The search-field focus code was shared with the
previous releases.

Reproduction: use unlocked automatic screen rotation, open a page with the
fixed search bar, tap the field but type nothing, and rotate the phone.
The on-screen keyboard remained visible until the owner closed openExpress
from the application drawer.

0.52.10 fixes the missing rotation/focus lifecycle handling. It tracks the
search keyboard owner, reacts to Qt Screen orientation notifications and
view-width changes, moves focus to an inert non-text Item, requests hide and
retries once (350 ms) after rotation. A fresh search focus cancels the retry.
Height-only resizing caused by the keyboard itself is not used as a rotate
signal. Existing search terms and per-page filtering are not reset.

## Physical device result — PASS

On 2027-01-01, the owner confirmed that 0.52.10 was successfully signed and
installed using the trusted installation workflow, and that the original
keyboard bug is fixed. See [the hardware test](HARDWARE-TEST-0.52.10.md).
No per-case terminal log or separate result for every search screen was
provided.

## Additional device checklist

Use these cases for additional regression coverage; only the originally reported issue was explicitly confirmed fixed.

- Settings: tap an empty search bar, rotate portrait to landscape, verify
  the keyboard closes and the field is still visible.
- Tap again in landscape, rotate back to portrait: keyboard closes.
- Repeat on Devices/status and FIT archive.
- Type a search term before rotation: keyboard closes, term/results remain.
- Re-tap immediately after rotating: keyboard can reopen and stays open
  during ordinary typing, including when keyboard layout changes view height.
- Repeatedly switch between Settings, Devices and another page: no stranded
  keyboard; manual measurement text fields still work.
- Background and resume while a search is focused; verify no stale keyboard.
- Check normal search, clearing, scrolling and opening result cards.

Automated tests: actual QML JavaScript lifecycle with mocked focus signals,
timer and input method, existing search behavior tests, and native Qt 5
syntax parser. The compositor/device orientation event sequence and actual
keyboard hide/reopen behavior cannot be reproduced on the build host.
The device owner has confirmed the original issue fixed; the remaining
individual checklist cases were not separately reported.

Reference: Qt 5.12 Screen attached property documentation:
https://ubports.gitlab.io/docs/api-docs/qtquick/qml-qtquick-window-screen.html
