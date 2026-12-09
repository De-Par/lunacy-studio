"""Сборка установщика и переносимой версии Windows со встроенным Python

Запуск: python packaging/build.py --target windows
Режим --no-installer создает только переносимый ZIP без Inno Setup
Требования и результаты сборки описаны в docs/BUILDING.md
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile

from build_common import (
    ROOT_DIR,
    PACKAGING_DIR,
    BUILD_DIR,
    DIST_DIR,
    read_version,
    file_sha256,
    write_checksums,
)

STAGE_DIR = BUILD_DIR / "windows" / "stage"
CACHE_DIR = BUILD_DIR / "windows" / "cache"

PYTHON_VERSION = "3.11.9"
PYTHON_ARCHIVE = f"python-{PYTHON_VERSION}-embed-amd64.zip"
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{PYTHON_ARCHIVE}"
PYTHON_SHA256 = "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b"  # закреплено при первой сборке

CSHARP_COMPILER = (
    pathlib.Path(os.environ.get("WINDIR", r"C:\Windows"))
    / "Microsoft.NET"
    / "Framework64"
    / "v4.0.30319"
    / "csc.exe"
)
IGNORED_NAMES = {"__pycache__", ".pytest_cache"}


def download_python_runtime():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    z = CACHE_DIR / PYTHON_ARCHIVE
    if not z.exists():
        print(f"скачиваю {PYTHON_URL}")
        with (
            urllib.request.urlopen(PYTHON_URL, timeout=120) as r,
            open(z.with_suffix(".part"), "wb") as f,
        ):
            shutil.copyfileobj(r, f)
        z.with_suffix(".part").replace(z)
    got = file_sha256(z)
    if got != PYTHON_SHA256:
        z.unlink()
        sys.exit(
            f"{PYTHON_ARCHIVE}: SHA-256 {got} не совпал с закреплённым {PYTHON_SHA256} — сборка остановлена"
        )
    return z


def copy_application_tree(src, dst):
    shutil.copytree(
        src,
        dst,
        ignore=lambda d, names: [n for n in names if n in IGNORED_NAMES or n.endswith(".pyc")],
    )


def build_launcher(ver, out):
    if not CSHARP_COMPILER.exists():
        sys.exit(
            f"нет компилятора C# {CSHARP_COMPILER}: он входит в .NET Framework 4, который есть в Windows 10/11"
        )
    src = (PACKAGING_DIR / "launcher.cs").read_text(encoding="utf-8").replace("0.0.0.0", f"{ver}.0")
    tmp = BUILD_DIR / "launcher.cs"
    tmp.write_text(src, encoding="utf-8")
    subprocess.run(
        [
            str(CSHARP_COMPILER),
            "/nologo",
            "/target:winexe",
            "/optimize+",
            "/codepage:65001",
            f"/win32icon:{PACKAGING_DIR / 'icon.ico'}",
            "/r:System.Windows.Forms.dll",
            f"/out:{out}",
            str(tmp),
        ],
        check=True,
    )


def find_inno_compiler():
    cands = [shutil.which("ISCC"), shutil.which("iscc")]
    for base in (
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("ProgramFiles"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
    ):
        if base:
            cands.append(os.path.join(base, "Inno Setup 6", "ISCC.exe"))
    return next((c for c in cands if c and os.path.isfile(c)), None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-installer", action="store_true")
    a = ap.parse_args(argv)
    if sys.platform != "win32":
        ap.error("Сборка Windows выполняется на Windows")
    ver = read_version()
    print(f"Lunacy Studio {ver}")
    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    STAGE_DIR.mkdir(parents=True)
    DIST_DIR.mkdir(exist_ok=True)

    # встроенный Python
    with zipfile.ZipFile(download_python_runtime()) as z:
        z.extractall(STAGE_DIR / "runtime")
    # программа: сервис, протокол, интерфейс и ресурсы (без тестов и инструментов сборки)
    copy_application_tree(ROOT_DIR / "studio", STAGE_DIR / "app" / "studio")
    copy_application_tree(ROOT_DIR / "lunacy", STAGE_DIR / "app" / "lunacy")
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT_DIR / name, STAGE_DIR / name)
    build_launcher(ver, STAGE_DIR / "LunacyStudio.exe")

    # дымовая проверка: сервис импортируется во встроенном Python (ctypes, ssl, http.server на месте)
    probe = (
        "import sys; sys.path.insert(0, r'%s'); import ssl, ctypes, http.server, zlib, winreg; "
        "import studio.application, studio.http, lunacy.proto; print('runtime ok', sys.version.split()[0])"
    ) % (STAGE_DIR / "app")
    env = dict(os.environ, LUNACY_NO_UPDATE="1", APPDATA=str(BUILD_DIR / "probe-appdata"))
    subprocess.run(
        [str(STAGE_DIR / "runtime" / "python.exe"), "-I", "-c", probe], check=True, env=env
    )

    outs = []
    if not a.no_installer:
        exe = find_inno_compiler()
        if not exe:
            sys.exit(
                "Inno Setup 6 не найден (ISCC.exe). Поставь его с jrsoftware.org или собери с --no-installer"
            )
        subprocess.run(
            [
                exe,
                "/Q",
                f"/DAppVersion={ver}",
                f"/DStage={STAGE_DIR}",
                str(PACKAGING_DIR / "installer.iss"),
            ],
            check=True,
        )
        outs.append(DIST_DIR / f"LunacyStudio-Setup-{ver}.exe")
    portable = DIST_DIR / f"LunacyStudio-{ver}-portable.zip"
    with zipfile.ZipFile(portable, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(STAGE_DIR.rglob("*")):
            if p.is_file():
                z.write(p, pathlib.Path("LunacyStudio") / p.relative_to(STAGE_DIR))
    outs.append(portable)
    sums = DIST_DIR / "SHA256SUMS.txt"
    write_checksums(outs, sums)
    for p in outs + [sums]:
        print(f"  {p.relative_to(ROOT_DIR)}  {p.stat().st_size / 1e6:.1f} МБ")


if __name__ == "__main__":
    main()
