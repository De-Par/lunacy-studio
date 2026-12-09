"""Живые сигналы, таймер и статистика"""

import datetime
from .. import profiles, keys, layout_flash
from .lighting import LIGHT_INDICES


class SignalService:
    def __init__(self, store, engine):
        self.store = store
        self.engine = engine

    def flash(self, payload):
        lit = [int(i) for i in payload["keys"]]
        bad = [i for i in lit if i not in LIGHT_INDICES]
        if bad or not lit:
            raise ValueError(
                f"нет клавиш с номерами подсветки {bad}" if bad else "не выбрано ни одной клавиши"
            )
        rgb = tuple(int(c) for c in payload["rgb"])
        if len(rgb) != 3 or not all(0 <= c <= 255 for c in rgb):
            raise ValueError("rgb — три числа 0–255")
        seconds = float(payload.get("seconds", 0.9))
        if not 0.1 <= seconds <= 10:
            raise ValueError("seconds — от 0.1 до 10")
        frame = {k.light_index: (6, 6, 10) for k in keys.KEYS}
        frame.update({i: rgb for i in lit})
        self.engine.show_preview(frame, seconds, "вспышка")
        return {"ok": True}

    def timer(self, payload):
        if payload.get("cancel"):
            self.engine.timer_cancel()
        else:
            m = int(payload["minutes"])
            if not 1 <= m <= 180:
                raise ValueError("таймер — от 1 до 180 минут")
            self.engine.timer_start(m)
        return {"ok": True, "timer": self.engine.timer_status()}

    def preview_layout(self, payload):
        language = payload.get("language")
        if not isinstance(language, str) or language not in layout_flash.COLORS:
            raise ValueError("язык: ru, en или other")
        self.engine.flash_layout(language)
        return {"ok": True}

    def frame(self, q=None):
        return {"overlay": self.engine.overlay, "frame": self.engine.frame_now()}

    def stats(self, q=None):
        out = self.engine.stats.get()
        if q and q.get("history"):
            out["history"] = self.engine.stats.series()
        return out

    def configure(self, payload):
        with self.store.lock:
            result = self._configure(payload)
        if "layout_flash" in payload and not self.store.get("smart", "layout_flash"):
            self.engine.cancel_layout_flash()
        self.engine.reset_idle()
        return result

    def _configure(self, payload):
        s = self.store.get("smart")
        for k in ("hints", "layout_flash", "heatmap_count"):
            if k in payload:
                s[k] = bool(payload[k])
        if "hint_delay_ms" in payload:
            s["hint_delay_ms"] = profiles.bounded_int(
                payload["hint_delay_ms"], 0, 2000, "задержка подсказки"
            )
        if "layout_colors" in payload:
            s["layout_colors"].update(layout_flash.validate_colors(payload["layout_colors"]))
        if "layout_flash_seconds" in payload:
            s["layout_flash_seconds"] = layout_flash.validate_seconds(
                payload["layout_flash_seconds"]
            )
        if "software" in payload:
            if payload["software"] not in (None, "heatmap", "ambilight", "load", "solid"):
                raise ValueError("неизвестный режим живой подсветки")
            s["software"] = payload["software"]
        if "solid_rgb" in payload:
            if (
                not isinstance(payload["solid_rgb"], (list, tuple))
                or len(payload["solid_rgb"]) != 3
            ):
                raise ValueError("цвет — три числа 0–255")
            s["solid_rgb"] = [profiles.bounded_int(c, 0, 255, "цвет") for c in payload["solid_rgb"]]
        if "brightness" in payload:
            k = float(payload["brightness"])
            if not 0.05 <= k <= 1:
                raise ValueError("яркость живых слоёв — от 5 до 100 %")
            s["brightness"] = k
        self.store.set(s, "smart")
        if s.get("heatmap_count") and not self.store.data["heatmap_since"]:
            self.store.set(datetime.date.today().isoformat(), "heatmap_since")
        return {"ok": True}

    def reset_heatmap(self, payload):
        with self.store.lock:
            self.store.data["heatmap"] = {}
            self.store.data["heatmap_since"] = datetime.date.today().isoformat()
            self.store.save()
        return {"ok": True}
