"""Аппаратные эффекты, цвета клавиш и временное превью"""

from .. import profiles, keys

LIGHT_INDICES = {key.light_index for key in keys.KEYS}
EFFECTS = [
    "Выключить",
    "Статичный",
    "Загорается при нажатии",
    "Затухает при нажатии",
    "Звёзды",
    "Дождь",
    "Разноцветный",
    "Дыхание",
    "Цикл",
    "Рябь",
    "Вертикальная радуга",
    "Горизонтальная радуга",
    "Вращающаяся радуга",
    "Взрывы",
    "Горизонтальные разряды",
    "Рябь 2",
    "Поток",
    "Волна",
    "Наклонённая волна",
    "Курсирующий",
]


class LightingService:
    def __init__(self, store, device_manager, engine, configuration):
        self.store = store
        self.device_manager = device_manager
        self.engine = engine
        self.configuration = configuration

    def apply_effect(self, payload):
        lighting_config = self.store.get("lighting")
        for k in ("mode", "rgb", "colorful", "brightness", "speed", "direction"):
            if k in payload:
                lighting_config[k] = payload[k]
        lighting_config["kind"] = "effect"
        lighting_config = profiles.validate({"lighting": lighting_config})[
            "lighting"
        ]  # режим 0-19, яркость и скорость 0-5, rgb 0-255
        with self.engine.hardware_lighting():
            self.device_manager.run(
                lambda kb: kb.light_mode(
                    int(lighting_config["mode"]),
                    tuple(lighting_config["rgb"]),
                    int(lighting_config["colorful"]),
                    int(lighting_config["brightness"]),
                    int(lighting_config["speed"]),
                    int(lighting_config["direction"]),
                ),
                "подсветка",
            )
            self.store.set(lighting_config, "lighting")
        self.configuration.mark_changed()
        return {"ok": True, "message": "Эффект сохранен в клавиатуре, программный фон выключен"}

    @staticmethod
    def validate_colors(raw):
        """{light_index: [r, g, b]} → проверенный словарь: только существующие клавиши, три числа 0-255"""
        if not isinstance(raw, dict):
            raise ValueError("цвета: нужен объект {номер клавиши: [r, g, b]}")
        out = {}
        for k, v in raw.items():
            i = profiles.bounded_int(k, 0, 143, "номер клавиши подсветки")
            if i not in LIGHT_INDICES:
                raise ValueError(f"клавиши подсветки с номером {i} нет")
            if not isinstance(v, (list, tuple)) or len(v) != 3:
                raise ValueError(f"клавиша {i}: цвет — три числа")
            out[i] = tuple(profiles.bounded_int(c, 0, 255, "цвет") for c in v)
        return out

    def apply_colors(self, payload):
        colors = self.validate_colors(payload["colors"])
        bright = profiles.bounded_int(payload.get("brightness", 5), 0, 5, "яркость")

        def go(kb):
            kb.user_light_mode(brightness=bright)
            kb.write_user_light(colors, save=True)

        with self.engine.hardware_lighting():
            self.device_manager.run(go, "свои цвета")
            lighting_config = self.store.get("lighting")
            lighting_config.update(
                kind="user",
                user_colors={str(k): list(v) for k, v in colors.items()},
                user_brightness=bright,
            )
            self.store.set(lighting_config, "lighting")
        self.configuration.mark_changed()
        return {
            "ok": True,
            "message": "Свои цвета сохранены в клавиатуре, программный фон выключен",
        }

    def preview(self, payload):
        colors = self.validate_colors(payload["colors"])
        seconds = float(payload.get("seconds", 3))
        if not 0.1 <= seconds <= 10:
            raise ValueError(
                "показ — от 0.1 до 10 секунд"
            )  # иначе превью навсегда перекрыло бы все сигналы
        self.engine.show_preview(
            {k.light_index: colors.get(k.light_index, (0, 0, 0)) for k in keys.KEYS}, seconds
        )
        return {"ok": True}

    def rename_effect(self, payload):
        profiles.bounded_int(payload.get("mode"), 0, len(EFFECTS) - 1, "режим")
        if payload.get("name") is not None and not isinstance(payload["name"], str):
            raise ValueError("название — строка")
        with self.store.lock:
            names = self.store.data["effect_names"]
            if payload.get("name"):
                names[str(int(payload["mode"]))] = payload["name"][:40]
            else:
                names.pop(str(int(payload["mode"])), None)
            self.store.save()
        return {"ok": True}
