"""Собирает приложение для текущей системы через общий интерфейс командной строки"""

import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target", choices=("windows", "macos"), help="Цель сборки, по умолчанию текущая система"
    )
    parser.add_argument(
        "--no-installer", action="store_true", help="Windows: собрать ZIP без Inno Setup"
    )
    parser.add_argument(
        "--arch", choices=("arm64", "x86_64"), help="macOS: архитектура текущего Python"
    )
    parser.add_argument("--notary-profile", help="macOS: профиль notarytool в Keychain")
    args = parser.parse_args(argv)
    host = {"win32": "windows", "darwin": "macos"}.get(sys.platform)
    target = args.target or host
    if target is None:
        parser.error("Сборка поддерживается на Windows и macOS")
    if target != host:
        parser.error(f"Для цели {target} нужен компьютер и Python этой системы")
    remaining = []
    if target == "windows":
        if args.arch or args.notary_profile:
            parser.error("Параметры --arch и --notary-profile предназначены для macOS")
        if args.no_installer:
            remaining.append("--no-installer")
        from build_windows import main as build
    else:
        if args.no_installer:
            parser.error("Параметр --no-installer предназначен для Windows")
        if args.arch:
            remaining.extend(["--arch", args.arch])
        if args.notary_profile:
            remaining.extend(["--notary-profile", args.notary_profile])
        from build_macos import main as build
    build(remaining)


if __name__ == "__main__":
    main()
