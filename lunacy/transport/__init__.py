"""Выбирает HID-транспорт текущей системы для общего протокола"""

import sys

__all__ = ["HidDevice", "find"]

if sys.platform == "darwin":
    from .macos import HidDevice, find
elif sys.platform == "win32":
    from .windows import HidDevice, find
else:
    raise RuntimeError("HID поддерживается только на Windows и macOS")
