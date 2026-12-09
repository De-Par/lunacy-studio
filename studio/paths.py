"""Названия платформ и каталог данных пользователя с переопределением для тестов"""

import os
import sys

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"
SYSTEM_NAME = "macOS" if IS_MACOS else "Windows"


def data_dir():
    if os.environ.get("LUNACY_DATA_DIR"):
        return os.path.abspath(os.path.expanduser(os.environ["LUNACY_DATA_DIR"]))
    base = (
        os.path.expanduser("~/Library/Application Support")
        if IS_MACOS
        else os.environ.get("APPDATA", os.path.expanduser("~"))
    )
    return os.path.join(base, "LunacyStudio")


APP_DIR = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(APP_DIR, "ui")
BACKGROUNDS_DIR = os.path.join(UI_DIR, "assets", "backgrounds")
