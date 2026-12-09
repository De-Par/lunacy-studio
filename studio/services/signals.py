"""Живые сигналы, таймер, статистика и интеграция Claude Code"""

import datetime
import os
from .. import profiles, keys, claude_hooks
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

    def frame(self, q=None):
        return {"overlay": self.engine.overlay, "frame": self.engine.frame_now()}

    def stats(self, q=None):
        out = self.engine.stats.get()
        if q and q.get("history"):
            out["history"] = self.engine.stats.series()
        return out

    def configure(self, payload):
        s = self.store.get("smart")
        for k in ("hints", "layout_flash", "claude", "heatmap_count"):
            if k in payload:
                s[k] = bool(payload[k])
        if "hint_delay_ms" in payload:
            s["hint_delay_ms"] = profiles.bounded_int(
                payload["hint_delay_ms"], 0, 2000, "задержка подсказки"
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

    def claude_event(self, payload):
        """Сырой JSON хука Claude Code ({"hook_event_name": ...}) или старый {"event": ...}
        Неизвестное не ошибка: Claude Code не должен видеть отказов"""
        if not isinstance(payload, dict):
            return {"ok": True, "ignored": True}
        if "hook_event_name" in payload:
            known, state = claude_hooks.state_for(payload)
            if not known:
                return {"ok": True, "ignored": True}
            if state is None:  # например, Notification idle_prompt: состояние не меняем
                self.engine.claude_seen(payload["hook_event_name"])
                return {"ok": True}
            self.engine.claude_event(state, payload["hook_event_name"])
            return {"ok": True}
        try:
            self.engine.claude_event(str(payload.get("event", "")))
        except ValueError:
            return {"ok": True, "ignored": True}
        return {"ok": True}

    def hooks_status(self, q=None):
        return claude_hooks.status()

    def install_hooks(self, payload):
        r = claude_hooks.install()
        r["message"] = ("Подключено к Claude Code" if r["added"] else "Уже подключено") + (
            f"; прежний файл сохранён как {os.path.basename(r['backup'])}" if r["backup"] else ""
        )
        return r

    def uninstall_hooks(self, payload):
        r = claude_hooks.uninstall()
        r["message"] = (
            "Отключено от Claude Code" if r["removed"] else "Хуков Lunacy Studio в настройках нет"
        )
        return r
