"""Автозапуск по выбору пользователя через HKCU Run или LaunchAgent"""

import os
import pathlib
import plistlib
import re
import sys

from .paths import IS_MACOS

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LABEL = "io.github.ninezeroshine.lunacy-studio"
AGENT = pathlib.Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
APP_DIR = pathlib.Path(__file__).resolve().parent


def command():
    if IS_MACOS:
        return (
            [sys.executable, "--no-browser"]
            if getattr(sys, "frozen", False)
            else [sys.executable, "-I", str(APP_DIR / "main.py"), "--no-browser"]
        )
    return f'"{os.path.join(os.path.dirname(sys.executable), "pythonw.exe")}" -I "{APP_DIR / "main.py"}" --no-browser'


def _read():
    if IS_MACOS:
        try:
            with AGENT.open("rb") as f:
                return plistlib.load(f).get("ProgramArguments")
        except (OSError, ValueError, plistlib.InvalidFileException):
            return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, "LunacyStudio")[0]
    except OSError:
        return None


def enabled():
    return _read() == command()


def set_enabled(on):
    if IS_MACOS:
        if on:
            AGENT.parent.mkdir(parents=True, exist_ok=True)
            tmp = AGENT.with_suffix(".tmp")
            with tmp.open("wb") as f:
                plistlib.dump(
                    {
                        "Label": LABEL,
                        "ProgramArguments": command(),
                        "RunAtLoad": True,
                        "ProcessType": "Interactive",
                    },
                    f,
                )
            os.chmod(tmp, 0o600)
            tmp.replace(AGENT)
        else:
            AGENT.unlink(missing_ok=True)
        # launchd загрузит ~/Library/LaunchAgents при следующем входе пользователя
        # Не запускаем второй процесс рядом с уже работающим сервисом
        return
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, "LunacyStudio", 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, "LunacyStudio")
            except FileNotFoundError:
                pass


def migrate():
    old = _read()
    if not old or old == command():
        return
    if IS_MACOS:
        target = old[0] if isinstance(old, list) and old else None
        # При запуске исходников путь к Python может сохраниться после переноса main.py
        if isinstance(old, list) and "-I" in old and len(old) > 2:
            target = old[2]
    else:
        targets = re.findall(r'"([^\"]+main\.py)"', old)
        target = targets[0] if targets else None
    if target and not os.path.isfile(target):
        set_enabled(True)


def cleanup():
    # Не удаляем автозапуск другой установленной копии приложения
    if enabled():
        set_enabled(False)
