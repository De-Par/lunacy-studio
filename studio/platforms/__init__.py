"""Выбирает системные реализации API, датчиков и рабочего стола"""

from ..paths import IS_MACOS, IS_WINDOWS

__all__ = ["api", "desktop", "stats"]

if IS_MACOS:
    from .macos import api, desktop, stats
elif IS_WINDOWS:
    from .windows import api, desktop, stats
else:
    raise RuntimeError("Lunacy Studio поддерживает Windows и macOS")
