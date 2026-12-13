# PrivChat Live — system configuration

What PrivChat Live, the bootable USB system of PrivChat Messenger
(<https://privchat.wiki>), adds on top of Debian.

| folder | what it is |
|---|---|
| `live/imagen/config/includes.chroot/` | the files copied into the image: firewall rules, services, scripts |
| `live/imagen/config/package-lists/` | the Debian packages installed |
| `live/imagen/config/hooks/` | the scripts run while the image is assembled |

The app that runs inside the system is `privchat-desktop`.

This snapshot corresponds to **Android 2.36.1 (build 109), desktop 1.28.0, iPhone 1.6.1 (55) and PrivChat Live 1.28.0**.

## The other repositories

- `privchat-core` — the shared core, for every platform: cryptography, protocol, storage, transports
- `privchat-android` — the Android app
- `privchat-desktop` — the desktop app (Windows, Linux, macOS) and the interface, which the iPhone app also uses
- `privchat-ios` — the iPhone app shell (Swift entry point, screen-sharing extension, resources)
- `privchat-bot` — the bot daemon
- `privchat-native` — the native libraries (Tor, cryptography, camera, voice, wallet)

Every repository keeps the paths of the single source tree they come from, so
they can be laid over one another.

## What is not here

These repositories are published so that the code can be **read and
audited**. They contain the code that ends up in the published binaries and
nothing else: no tests, no build or packaging scripts, no signing material, no
internal documents. Each is a snapshot published with every release, without
development history.

Comments are written in Spanish.

## Licence

Copyright © SecureAudit. Developed by David Fdez Segoviano.

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. See [`LICENSE`](LICENSE).

Third-party components keep their own licences; the full notice is shipped
inside each app.

The name "PrivChat Messenger" and the logo are not covered by that licence.

## Security

See [`SECURITY.md`](SECURITY.md).
