"""Общие пути, версия приложения и контрольные суммы сборок"""

import hashlib
from pathlib import Path
import re

ROOT_DIR = Path(__file__).resolve().parents[1]
PACKAGING_DIR = ROOT_DIR / "packaging"
BUILD_DIR = ROOT_DIR / "build"
DIST_DIR = ROOT_DIR / "dist"


def read_version():
    """Читает версию без импорта приложения и системных библиотек"""
    source = (ROOT_DIR / "studio" / "version.py").read_text(encoding="utf-8")
    match = re.search(r'^VERSION = "(\d+\.\d+\.\d+)"', source, re.MULTILINE)
    if not match:
        raise RuntimeError('В studio/version.py нет строки VERSION = "X.Y.Z"')
    return match.group(1)


def file_sha256(path):
    """Считает SHA-256 по блокам без загрузки всего файла в память"""
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write_checksums(paths, destination):
    """Записывает суммы с переводом строки LF для совместимости с sha256sum"""
    text = "".join(f"{file_sha256(path)}  {path.name}\n" for path in paths)
    with open(destination, "w", encoding="utf-8", newline="\n") as output:
        output.write(text)
