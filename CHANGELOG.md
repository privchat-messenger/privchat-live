# Changelog — PrivChat Live

## 1.28.0 — 2026-12-13

- Updating from inside: from this version on, when a new one comes out, PrivChat downloads it through Tor into the encrypted volume, tells you to restart, and the welcome screen checks the signature and installs it. Another computer is no longer needed.
- Moving to this version from an earlier one still needs the other USB stick, for the last time.
- The welcome screen says so when no wifi card is seen, and what to do if the PC has Windows.
- Carries desktop app 1.28.0.

## 1.27.2 — 2026-12-12

- Carries desktop app 1.27.2: after reopening it, it no longer takes long to come online or fails to.
- On high-resolution screens, the welcome screen and the bar show at a readable size.
- If the image is more than three months old, the welcome screen says it should be updated.
- Built-in bridge list renewed.

## 1.27.1 — 2026-12-08

- Wi-Fi now works: the image was missing a piece that every card needs.
- The PC webcam now works in video calls (it carries desktop app 1.27.1).
- The PrivChat Messenger logo shows when starting and shutting down, with no error messages on screen.
- If the USB stick was not written from the disk image (for example with Rufus in ISO mode), the encrypted volume shows as “Not available”.
- The app knows it runs from the USB stick and marks what does not work there as “Not available”.

## 1.27.0 — 2026-12-07

First release of PrivChat Live: the PC starts from a USB stick straight into PrivChat, without installing anything or touching its disk.
- It carries desktop app 1.27.0 and boots with Secure Boot on.
- Nothing is left when you shut down, except what you keep in the stick's own encrypted volume, if you choose to create it.
- It is updated from another USB stick holding the new image: the signature is checked before anything is touched, and the previous version stays in the boot menu.
- “Make another PrivChat Live” copies the system to another stick, without the encrypted volume.
- There is also an ISO for a DVD or a virtual machine, which keeps nothing.
