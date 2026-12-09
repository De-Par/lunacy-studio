"""Таймер подсветки по бездействию клавиатуры с отсчетом после смены настройки"""

import time

SLEEP_SECONDS = (0, 60, 300, 1800)


class IdleTimer:
    def __init__(self):
        self._setting = None
        self.reset()

    def reset(self):
        self._reset_at = time.monotonic()

    def expired(self, setting, idle_seconds, now):
        if setting != self._setting:
            self._setting, self._reset_at = setting, now
        timeout = SLEEP_SECONDS[setting]
        elapsed = min(max(0, idle_seconds), max(0, now - self._reset_at))
        return bool(timeout and elapsed >= timeout)
