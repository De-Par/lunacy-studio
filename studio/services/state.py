"""Снимки состояния приложения для интерфейса"""

import os
import platform
import secrets
import time
from .. import actions, profiles, slots, graphics, claude_hooks, keys
from ..live import LOAD_COLS
from ..platforms import api as platform_api
from ..paths import IS_MACOS, SYSTEM_NAME, data_dir
from ..version import VERSION
from .lighting import EFFECTS


class StateService:
    def __init__(self, store, device_manager, engine, jobs, updater, system):
        self.store = store
        self.device_manager = device_manager
        self.engine = engine
        self.jobs = jobs
        self.updater = updater
        self.system = system
        self.instance = secrets.token_hex(4)

    def snapshot(self, q=None):
        p = self.store.data
        return {
            "connected": self.device_manager.connected,
            "wireless": bool(self.device_manager.kb and self.device_manager.kb.wireless),
            "busy": self.device_manager.busy,
            "error": self.device_manager.last_error,
            "store_error": self.store.error,
            "instance": self.instance,
            "unsynced": self.store.data.get("unsynced"),
            "keys": [k.as_dict() for k in keys.KEYS],
            "profile": {
                k: p[k]
                for k in (
                    "keymap",
                    "macros",
                    "triggers",
                    "lighting",
                    "screen",
                    "settings",
                    "smart",
                    "effect_names",
                )
            },
            "experimental": self.system.experimental_enabled(),
            "version": VERSION,
            "platform": {"name": SYSTEM_NAME, "arch": platform.machine(), "data_dir": data_dir()},
            "permissions": platform_api.permissions() if IS_MACOS else None,
            "effects": EFFECTS,
            "media": list(actions.MEDIA),
            "mouse": list(actions.MOUSE),
            "hotkeys": {
                "categories": self.engine.hotkeys.categories,
                "name_hid": keys.NAME_TO_HID,
                "apps": {
                    n: {"label": a["label"], "combos": {c: v for c, v in a["keys"].items()}}
                    for n, a in self.engine.hotkeys.apps.items()
                },
            },
            "live": self.engine.status(),
            "job": self.jobs.state,
            "heatmap": p["heatmap"],
            "heatmap_since": p["heatmap_since"],
            "autostart": self.system.autostart_enabled(),
            "updates": p.get("updates") or {"auto": True},
            "device": self.system.device_info(),
            "profiles": profiles.listing(),
            "active_profile": p["active_profile"],
            "slots": slots.all_slots(),
            "graphics": graphics.status(),
            "timer": self.engine.timer_status(),
            "claude_hooks": claude_hooks.status(),
            "screen_live": self.engine.screen.status(),
            # столбики режима «Нагрузка» снизу вверх, как их рисует live.py: превью берет их отсюда, а не копией
            "load_cols": [[k.light_index for k in col] for col in LOAD_COLS],
        }

    def vendor(self):
        """Запущена ли фирменная программа: проверяем не чаще раза в 3 с (перебор процессов)"""
        now = time.monotonic()
        if now - getattr(self, "_vendor_at", 0) > 3:
            try:
                self._vendor = os.path.basename(platform_api.vendor_app())
            except Exception:
                self._vendor = ""
            self._vendor_at = now
        return self._vendor or None

    def status(self, q=None):
        return {
            "connected": self.device_manager.connected,
            "vendor_app": self.vendor(),
            "wireless": bool(self.device_manager.kb and self.device_manager.kb.wireless),
            "permissions": platform_api.permissions() if IS_MACOS else None,
            "busy": self.device_manager.busy,
            "error": self.device_manager.last_error,
            "live": self.engine.status(),
            "job": self.jobs.state,
            "heatmap": self.store.data["heatmap"],
            "timer": self.engine.timer_status(),
            "instance": self.instance,
            "unsynced": self.store.data.get("unsynced"),
            "screen_live": self.engine.screen.status(),
            "activity": self.engine.watcher.activity(),
            "update": {
                k: self.updater.state[k]
                for k in ("available", "latest", "status", "progress", "total", "error")
            },
        }
