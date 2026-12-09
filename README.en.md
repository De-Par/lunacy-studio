<p align="center"><img src="docs/images/banner.png" alt="Lunacy Studio: keys, macros, lighting and the display of the Lunacy In Space 98 keyboard"></p>

<h3 align="center">Your keyboard. Your way.</h3>

<p align="center">An unofficial companion for the <strong>Lunacy In Space 98</strong>.<br>Remap keys, build macros, tune the lighting and make the little screen your own.</p>

<p align="center">
  <a href="https://github.com/ninezeroshine/lunacy-studio/releases/latest"><strong>Download</strong></a> ·
  <a href="docs/INSTALLATION.md">Installation (RU)</a> ·
  <a href="docs/BUILDING.md">Build from source (RU)</a> ·
  <a href="README.md">Русский</a>
</p>

![Lunacy Studio in action: overview, keys, macros and lighting](docs/images/demo.webp)

## What you can do

| Make it yours | Features |
|---|---|
| Keys | Base and Fn layers, shortcuts, media keys, mouse buttons and macros |
| Macros | Record keystrokes or create from text, edit timing, preview playback |
| Lighting | 20 built-in effects, per-key colors, shortcut hints, layout flashes and Ambilight |
| Display | Videos, GIFs, images, drawing, 12 animated patterns and a saved media library |
| Signals | Focus timer, layout-change cues with custom colors and duration, and a key-press heatmap |
| Profiles | Save, export and move your setup to another computer |

The interface is currently in Russian. Data stays on your computer. The app can check GitHub for a new release every six hours; this check can be disabled.

## Choose a download

Ready-made apps include Python and their dependencies. Available packages are listed on the [release page](https://github.com/ninezeroshine/lunacy-studio/releases/latest).

| System | Package |
|---|---|
| Windows 10/11 x64 | `LunacyStudio-Setup-X.Y.Z.exe` |
| Windows without an installer | `LunacyStudio-X.Y.Z-portable.zip` |
| macOS, Apple Silicon | `LunacyStudio-X.Y.Z-macOS-arm64.zip` |
| macOS, Intel | `LunacyStudio-X.Y.Z-macOS-x86_64.zip` |

Windows is tested with keyboard firmware 1.12. **macOS is a preview:** ARM64 and x86_64 builds pass stub tests and launch checks, with USB detection and color saving also confirmed on ARM64 firmware 1.19. Other hardware operations and privacy permissions still need validation. If a release has no Mac packages yet, see the [build guide](docs/BUILDING.md).

## Install and connect

**Windows:** run the installer. If SmartScreen blocks a file obtained from the trusted release, choose **More info → Run anyway**. No administrator rights are needed. For the portable edition, unpack the entire ZIP and run `LunacyStudio.exe` with its `runtime` and `app` folders beside it.

**macOS:** unpack the matching ZIP and move `Lunacy Studio.app` into Applications before first launch. The app lives under ☾ in the menu bar. Builds use an ad-hoc signature without Apple notarization. Accessibility is needed for global shortcuts and macro playback; Screen Recording is needed for Ambilight. See [installation details](docs/INSTALLATION.md#разрешения-macos).

**Connect by USB**, set the keyboard switch to the middle position and quit the vendor app, including its tray process. Bluetooth cannot configure the keyboard; the 2.4G receiver cannot upload display content.

Key and macro edits stay in a draft until **«Записать в клавиатуру»** is pressed; Ctrl + S and Cmd + S also work. Closing the window leaves the service running. Use the tray or menu bar to quit it completely.

The lighting idle timer turns off the LEDs after 1, 5 or 30 minutes without keyboard input while Studio is running. It works over USB and 2.4G; any keyboard press restores the lighting and reaches the active app. Mouse activity does not reset the timer. Display sleep depends on the keyboard firmware. See the [timer instructions](docs/INSTALLATION.md#выключение-подсветки-при-бездействии).

## Build from source

Install Python 3.12 and Node.js 22+, then run in Terminal or Git Bash:

```bash
./test.sh
./build.sh
```

The scripts create the environment, install dependencies and place packages in `dist/`. See the [build guide](docs/BUILDING.md) for both Mac architectures and Windows installer requirements.

## A closer look

| Keys and the Fn layer | Macro timeline |
|:---:|:---:|
| ![Remapping keys on the keyboard map](docs/images/keys.jpg) | ![Macro editing and playback](docs/images/macros.jpg) |

| Lighting | Display editor |
|:---:|:---:|
| ![Lighting effects and colors](docs/images/light.jpg) | ![Images and animated patterns](docs/images/screen.jpg) |

## Updates and data

There is no update checker or installer inside the app. Quit Studio and install a new version manually: run the Windows installer, replace the entire portable folder, or replace the Mac app. Your data remains in its separate directory.

Data lives in `%APPDATA%\LunacyStudio` on Windows and `~/Library/Application Support/LunacyStudio` on macOS. This includes profiles, the media library and `studio.log`. Before deleting a portable or Mac app, disable autostart in its settings. The Windows uninstaller removes the autostart entry for you.

Uploading to **slot 1** permanently replaces its factory animation. Use slot 2 first. Experimental screen graphics and live numbers are disabled by default because they overwrite factory images in flash memory, with no original backup available.

## Contribute

The Python service shares the protocol and API between platforms. Windows uses the standard library and ctypes; macOS uses HIDAPI, PyObjC, Pillow and psutil. The ES-module interface needs no frontend build step.

See the [build guide](docs/BUILDING.md), [code structure](docs/DEVELOPMENT.md), [protocol](docs/PROTOCOL.md) and [contribution guide](CONTRIBUTING.md).

Not affiliated with or endorsed by the keyboard manufacturer. The protocol was reconstructed for interoperability; no vendor files are included. Code is licensed under [MIT](LICENSE); see [third-party notices](THIRD_PARTY_NOTICES.md).
