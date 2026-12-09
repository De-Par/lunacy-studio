"""Показания CPU и RAM на macOS с явным отсутствием данных GPU"""

import collections
import threading
import time

import psutil


class Stats:
    def __init__(self):
        self.cpu = 0.0
        self.history = collections.deque(maxlen=150)
        threading.Thread(target=self._loop, name="stats", daemon=True).start()

    def _loop(self):
        psutil.cpu_percent()
        while True:
            time.sleep(1)
            self.cpu = psutil.cpu_percent()
            now = time.monotonic()
            if not self.history or now - self.history[-1][0] >= 2:
                self.history.append(
                    (now, round(self.cpu, 1), None, psutil.virtual_memory().percent)
                )

    def get(self):
        m = psutil.virtual_memory()
        return {
            "cpu": round(self.cpu, 1),
            "ram": m.percent,
            "ram_gb": round((m.total - m.available) / 2**30, 1),
            "ram_total_gb": round(m.total / 2**30, 1),
            "gpu": None,
            "vram_gb": None,
            "vram_total_gb": None,
            "gpu_temp": None,
        }

    def series(self):
        now, h = time.monotonic(), list(self.history)
        return {
            "t": [round(now - t) for t, *_ in h],
            "cpu": [c for _, c, _, _ in h],
            "gpu": [g for _, _, g, _ in h],
            "ram": [r for *_, r in h],
        }
