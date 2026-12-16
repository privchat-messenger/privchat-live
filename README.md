# PrivChat Live — system image

PrivChat Live, the bootable USB system of PrivChat Messenger
(<https://privchat.wiki>): what it adds on top of Debian and the scripts that
build the image.

| path | what it is |
|---|---|
| `live/constructora/preparar.sh` | sets up the Debian 13 build environment, checking Debian's signing key |
| `live/constructora/construir.sh` | builds the ISO from the desktop app's `.deb` |
| `live/constructora/hacer-img.sh` | turns it into the USB disk image |
| `live/constructora/arrancar.sh`, `mando.py`… | boot it in QEMU and drive it |
| `live/imagen/auto/config` | the live-build configuration |
| `live/imagen/config/includes.chroot/` | the files copied into the image: firewall rules, services, scripts |
| `live/imagen/config/package-lists/` | the Debian packages installed |
| `live/imagen/config/hooks/` | the scripts run while the image is assembled |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed in each version |

To build the image, as root on Debian or Ubuntu:

```bash
bash live/constructora/preparar.sh
bash live/constructora/construir.sh my-image path/to/privchat-escritorio_VERSION_amd64.deb
bash live/constructora/hacer-img.sh my-image
```

The result is left in `/srv/live-f0/salida/`. The app that runs inside the
system is `privchat-desktop`.

This snapshot corresponds to **Android 2.36.2 (build 110), desktop 1.28.0, iPhone 1.6.1 (55) and PrivChat Live 1.28.0**.

## The other repositories

- `privchat-core` — the shared core for every platform (cryptography, protocol, storage, transports) and the build itself
- `privchat-android` — the Android app
- `privchat-desktop` — the desktop app (Windows, Linux, macOS) and the interface, which the iPhone app also uses
- `privchat-ios` — the iPhone app shell (Swift entry point, screen-sharing extension, resources, Xcode project)
- `privchat-bot` — the bot daemon
- `privchat-native` — the native libraries (Tor, cryptography, camera, voice, wallet)

Every repository gets one snapshot per release. Comments and names in the code
are in Spanish.

## Documentation

- [Architecture](https://codeberg.org/privchat-messenger/privchat-core/src/branch/main/docs/ARCHITECTURE.md)
- [Protocol](https://codeberg.org/privchat-messenger/privchat-core/src/branch/main/docs/PROTOCOL.md)
- [How to contribute](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

## Licence

Copyright © SecureAudit. Developed by David Fdez Segoviano.

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. See [`LICENSE`](LICENSE).

Third-party components keep their own licences; the full notice is shipped
inside each app.

The name "PrivChat Messenger" and the logo are not covered by that licence. If
you distribute a modified version, give it another name and icon.
