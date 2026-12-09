"""Детерминированное состояние клавиш для API-тестов без глобальных хуков и разрешений"""

import time

MODS = {
    0xA2: "ctrl",
    0xA3: "ctrl",
    0xA0: "shift",
    0xA1: "shift",
    0xA4: "alt",
    0xA5: "alt",
    0x5B: "win",
    0x5C: "win",
}


class KeyWatcher:
    def __init__(self):
        self.held = set()
        self.mods_since, self.other_pressed = 0.0, False
        self.counting = False
        self.on_key = self.on_combo = None
        self.idle = 0.0

    def mods(self):
        return frozenset(MODS[v] for v in self.held)

    def set_key(self, body):
        self.idle = 0.0
        vk = int(body["vk"])
        if body["down"]:
            if vk in MODS:
                if not self.held:
                    self.mods_since, self.other_pressed = time.monotonic(), False
                self.held.add(vk)
            else:
                self.other_pressed = bool(self.held)
                if self.on_key:
                    self.on_key(vk)
        else:
            self.held.discard(vk)
        return {"ok": True}

    def idle_seconds(self):
        return 0.0 if self.held else self.idle

    def take_counts(self):
        return {}

    def activity(self):
        return {"kpm": [0] * 60, "today": 0, "second": round(time.time() % 60)}
