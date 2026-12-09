"""Сборка автономного приложения macOS и ZIP для ARM64 или Intel

Запуск: python packaging/build.py --target macos --arch arm64
Подпись задается через LUNACY_CODESIGN_IDENTITY
Нотариализация использует --notary-profile с готовым профилем Keychain
"""

import argparse
import os
import platform
import subprocess
import sys

from build_common import ROOT_DIR, BUILD_DIR, DIST_DIR, read_version, write_checksums

MACOS_BUILD_DIR = BUILD_DIR / "macos"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("arm64", "x86_64"), default=platform.machine())
    parser.add_argument("--notary-profile")
    args = parser.parse_args(argv)
    if sys.platform != "darwin":
        parser.error("Сборка macOS выполняется на macOS")
    if args.arch != platform.machine():
        parser.error("Нужен Python целевой архитектуры или соответствующий исполнитель CI")
    if args.notary_profile and not os.environ.get("LUNACY_CODESIGN_IDENTITY"):
        parser.error("Для нотариализации задайте LUNACY_CODESIGN_IDENTITY")
    version = read_version()
    MACOS_BUILD_DIR.mkdir(parents=True, exist_ok=True)
    DIST_DIR.mkdir(exist_ok=True)
    # Преобразуем существующую иконку без WindowServer и Xcode на CI
    from PIL import Image

    icon = MACOS_BUILD_DIR / "LunacyStudio.icns"
    with Image.open(ROOT_DIR / "packaging/icon.png") as artwork:
        artwork.save(icon, format="ICNS")
    env = dict(
        os.environ,
        LUNACY_BUILD_ARCH=args.arch,
        LUNACY_BUILD_VERSION=version,
        LUNACY_BUILD_ICON=str(icon),
        PYINSTALLER_CONFIG_DIR=str(MACOS_BUILD_DIR / "cache"),
    )
    stage = DIST_DIR / f"macOS-{args.arch}"
    subprocess.run(
        [
            "/usr/bin/arch",
            "-" + args.arch,
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--workpath",
            str(MACOS_BUILD_DIR / args.arch),
            "--distpath",
            str(stage),
            str(ROOT_DIR / "packaging/macos.spec"),
        ],
        check=True,
        cwd=ROOT_DIR,
        env=env,
    )
    app = stage / "Lunacy Studio.app"
    executable = app / "Contents/MacOS/LunacyStudio"
    probe_env = dict(
        os.environ,
        LUNACY_NO_UPDATE="1",
        LUNACY_NO_DEVICE="1",
        LUNACY_DATA_DIR=str(MACOS_BUILD_DIR / "probe-data"),
    )
    subprocess.run([str(executable), "--smoke-test"], check=True, timeout=60, env=probe_env)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    archive = DIST_DIR / f"LunacyStudio-{version}-macOS-{args.arch}.zip"

    def zip_app():
        archive.unlink(missing_ok=True)
        # ditto сохраняет символические ссылки, права запуска и структуру приложения
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app), str(archive)],
            check=True,
        )

    zip_app()
    if args.notary_profile:
        subprocess.run(
            [
                "xcrun",
                "notarytool",
                "submit",
                str(archive),
                "--keychain-profile",
                args.notary_profile,
                "--wait",
            ],
            check=True,
        )
        subprocess.run(["xcrun", "stapler", "staple", str(app)], check=True)
        zip_app()
    sums = DIST_DIR / f"SHA256SUMS-macOS-{args.arch}.txt"
    write_checksums([archive], sums)
    print(f"{archive}\n{archive.stat().st_size / 1e6:.1f} MB; {sums}")


if __name__ == "__main__":
    main()
