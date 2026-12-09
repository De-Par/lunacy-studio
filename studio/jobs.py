"""Одна фоновая операция с прогрессом и запретом старта во время обновления"""

import logging
import threading
import time
from lunacy import Refused
from .device import refused_text

log = logging.getLogger(__name__)


class BackgroundJob:
    def __init__(self):
        self.lock = threading.Lock()
        self.blocked = lambda: False  # идет обновление: Studio вот-вот закроется
        self.state = {"name": None, "progress": 0, "total": 0, "status": "idle", "message": ""}

    def start(self, name, fn, kind=None):
        """kind - для интерфейса: какой раздел показывает прогресс сам (slot - заливка слота, gfx - графика экрана)"""
        with self.lock:
            if self.state["status"] == "running":
                raise RuntimeError(f"уже идёт: {self.state['name']}")
            if self.blocked():
                raise RuntimeError(
                    "идёт обновление программы: Studio скоро перезапустится, повтори после этого"
                )
            self.state = {
                "name": name,
                "kind": kind,
                "progress": 0,
                "total": 0,
                "status": "running",
                "message": "",
                "step": None,
                "started": time.time(),
            }

        def run():
            try:
                msg = fn(self)
                self.state.update(status="done", message=msg or "готово")
            except Refused as e:
                log.warning("задача %s: %s", name, e)
                self.state.update(status="error", message=refused_text(e))
            except Exception as e:
                log.exception("задача %s", name)
                self.state.update(status="error", message=str(e))

        threading.Thread(target=run, daemon=True).start()
