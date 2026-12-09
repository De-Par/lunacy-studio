"""Параметры и снимок сигнала смены языка ввода"""

from dataclasses import dataclass
import math

COLORS = {"ru": [255, 70, 30], "en": [30, 110, 255], "other": [216, 189, 132]}
LABELS = {"ru": "RU", "en": "EN", "other": "другой язык"}
SECONDS = 1.2
MIN_SECONDS, MAX_SECONDS = 0.2, 10.0


def language_key(language_id):
    """Windows LANGID и идентификаторы macOS, включая варианты английского языка"""
    if language_id <= 0xFFFF:
        return {0x19: "ru", 0x09: "en"}.get(language_id & 0x3FF, "other")
    return "other"


def validate_colors(value):
    if not isinstance(value, dict) or not value or value.keys() - COLORS.keys():
        raise ValueError("цвета языков: нужен объект с ru, en или other")
    result = {}
    for language, rgb in value.items():
        if (
            not isinstance(rgb, (list, tuple))
            or len(rgb) != 3
            or any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgb)
        ):
            raise ValueError(f"цвет {LABELS[language]}: три целых числа от 0 до 255")
        result[language] = list(rgb)
    return result


def validate_seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("длительность вспышки: число секунд") from None
    if (
        isinstance(value, bool)
        or not math.isfinite(seconds)
        or not MIN_SECONDS <= seconds <= MAX_SECONDS
    ):
        raise ValueError("длительность вспышки: от 0.2 до 10 секунд")
    return seconds


@dataclass(frozen=True)
class LayoutFlash:
    language: str
    rgb: tuple[int, int, int]
    started: float
    seconds: float

    @property
    def until(self):
        return self.started + self.seconds
