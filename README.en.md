<p align="center"><img src="docs/images/banner.png" alt="Lunacy Studio: keys, macros, lighting and the little screen of the Lunacy In Space keyboard in one window"></p>

<h3 align="center"><a href="https://github.com/ninezeroshine/lunacy-studio/releases/latest">Download for Windows</a></h3>

<p align="center"><a href="docs/CASE-STUDY.md">How it was built (RU)</a> · <a href="docs/PROTOCOL.md">Keyboard protocol (RU)</a> · <a href="README.md">Русский</a></p>

Unofficial companion app for the **Lunacy In Space 98** keyboard, a replacement for the vendor driver. No administrator rights, nothing else to install. The interface is in Russian for now.

![The app: Overview, Keys, Lighting and Macros](docs/images/demo.webp)

## Features

- **Keys.** Remap any key on the base and Fn layers: another key, a shortcut, media, a mouse button, a macro, or disable it. Pick a key on the picture or just press it.
- **Macros.** Record from the real keyboard or type text, tune delays, preview playback. Assign to a key, to Fn + key, or to a shortcut like Ctrl + Shift + M (shortcuts are handled by the app, so it must be running).
- **Lighting.** All 20 built-in effects, per-key colours, live modes: shortcut hints, layout switch flash, system load, Ambilight.
- **Screen.** Upload your own video, GIF or picture, trim it, adjust colour, add text or draw on it. Twelve animated patterns. Every upload is kept in “My videos”.
- **Signals.** Focus timer on the F-row, a light cue when Claude Code waits for you, key-press heatmap.
- **Profiles.** Save the whole setup, move it to another PC, restore factory settings.

## Install

1. Open the [latest release](https://github.com/ninezeroshine/lunacy-studio/releases/latest) and download **LunacyStudio-Setup-…exe**.
2. Run it. Windows SmartScreen may warn because the app has no paid code-signing certificate: click **More info → Run anyway**.
3. Connect the keyboard **with a cable**, mode switch in the middle (USB).
4. Quit the vendor app, including from the tray. Two programs at once get in each other's way.

Windows 10 or 11, 64-bit. Tested on the Lunacy In Space 98 with firmware 1.12; other models have not been tested.

There is also a **portable.zip**: unpack and run `LunacyStudio.exe`. It does not update itself, it only tells you about new versions.

The screen cannot be updated through the 2.4G dongle, and the rest has barely been tested there. Configuration does not work over Bluetooth at all: that is a limit of the keyboard.

## Updates

Every 6 hours the app asks GitHub whether a new version is out. If so, an **Update** button appears in the top bar with the release notes. One click downloads the installer, verifies its SHA-256, and restarts into the new version. If installation fails, the previous version starts again. You can turn the check off in the settings. Nothing else is ever sent to the internet.

## Your data

Everything lives in `%APPDATA%\LunacyStudio` and survives updates and uninstall. Uninstalling also removes the autostart entry and the Claude Code hooks if you enabled them.

## Irreversible operations

- Uploading to **slot 1** erases the factory animation for good. The app warns you first.
- **Experimental features** (off by default, Settings → Program): the custom screen graphics and “Live numbers” overwrite the factory graphics in the keyboard's flash memory, and **there is no way to restore them**, because no copy is available. The upload takes about 5 minutes over a cable and cannot be interrupted. If it is cut off, icons stay half-written; connect the cable and upload again. The firmware itself is not changed. The set was tested on firmware 1.12 only, and the app warns you on any other version.

## Unofficial

Not affiliated with or endorsed by the keyboard maker. The protocol was reconstructed for interoperability by analysing the vendor app and the firmware of a related keyboard, and by observing traffic. No vendor files are in this repository. No warranty: see the [MIT license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).

## Development

A local Python service (standard library only, ctypes) plus a build-free ES-module UI. See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) and [docs/RELEASING.md](docs/RELEASING.md).

```bash
powershell -ExecutionPolicy Bypass -File packaging/run-tests.ps1
```
