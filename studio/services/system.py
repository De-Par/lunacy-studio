"""Обновление приложения, автозапуск и управление жизненным циклом"""

import threading
from .. import autostart, graphics


class SystemService:
    def __init__(self, store, device_manager, jobs, updater, on_quit):
        self.store = store
        self.device_manager = device_manager
        self.jobs = jobs
        self.updater = updater
        self.on_quit = on_quit

    def experimental_enabled(self):
        v = self.store.get("experimental")
        if v is None:  # не решали: включено только у тех, кто уже заливал свою графику
            return graphics.last_run() is not None
        return bool(v)

    def require_experimental(self, what):
        if not self.experimental_enabled():
            raise ValueError(
                f"{what} — экспериментальная функция, она выключена. Включается в «Настройках» → «Программа»"
            )

    def update(self, q=None):
        return self.updater.status()

    def update_check(self, payload):
        return self.updater.check()

    def update_install(self, payload):
        busy = (
            self.jobs.state.get("name")
            if self.jobs.state.get("status") == "running"
            else self.device_manager.busy
        )
        return self.updater.install(busy=busy)

    def update_settings(self, payload):
        self.updater.set_auto(payload.get("auto", True))
        return self.updater.status()

    def experimental(self, payload):
        self.store.set(bool(payload.get("on")), "experimental")
        return {"ok": True, "experimental": self.experimental_enabled()}

    def device_info(self, q=None):
        info = self.device_manager.info
        out = {
            "model": "Lunacy In Space",
            "manufacturer": None,
            "product": None,
            "firmware": None,
            "vid": None,
            "pid": None,
            "connection": None,
        }
        if info and self.device_manager.connected:
            out.update(info)
        out["connected"] = self.device_manager.connected
        return out

    def autostart_enabled(self):
        return autostart.enabled()

    def set_autostart(self, payload):
        autostart.set_enabled(bool(payload.get("enable")))
        return {"ok": True, "autostart": self.autostart_enabled()}

    def quit(self, payload):
        if self.jobs.state.get("status") == "running":
            raise ValueError(
                f"сейчас идёт «{self.jobs.state['name']}» — выключи сервис, когда она закончится"
            )
        threading.Timer(0.3, self.on_quit).start()
        return {"ok": True}
