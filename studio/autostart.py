"""Автозапуск по выбору пользователя через HKCU Run или LaunchAgent"""

import os
import pathlib
import plistlib
import re
import sys

from .paths import IS_MACOS

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LABEL = "app.lunacy.studio"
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


def _read_agent(path):
    try:
        with path.open("rb") as f:
            data = plistlib.load(f)
            return data.get("ProgramArguments") if isinstance(data, dict) else None
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None


def _read():
    if IS_MACOS:
        return _read_agent(AGENT)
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


def _migrate_agent():
    """Переносит прежний идентификатор только для этой копии или уже удаленного пути"""
    if AGENT.exists():
        return
    for path in AGENT.parent.glob("*.lunacy-studio.plist"):
        args = _read_agent(path)
        if not isinstance(args, list) or not args or not isinstance(args[0], str):
            continue
        target = args[0]
        if len(args) > 2 and args[1] == "-I" and isinstance(args[2], str):
            target = args[2]
            if pathlib.Path(target).parts[-2:] != ("studio", "main.py"):
                continue
        elif pathlib.Path(target).name != "LunacyStudio":
            continue
        if args == command() or not os.path.exists(target):
            set_enabled(True)
            path.unlink()
            return


def migrate():
    if IS_MACOS:
        _migrate_agent()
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
