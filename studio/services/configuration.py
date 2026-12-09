"""Запись раскладки, макросов и настроек с восстановлением состояния после отказа"""

from contextlib import nullcontext
from .. import actions, combos, profiles, keys

KEY_INDICES = {key.key_index for key in keys.KEYS}


class ConfigurationService:
    def __init__(self, store, device_manager, engine):
        self.store = store
        self.device_manager = device_manager
        self.engine = engine

    def commit_keymap(self, payload):
        """Раскладка целиком: сначала в клавиатуру, потом в профиль. Сбой связи оставляет профиль прежним,
        и черновик в интерфейсе не потеряется (раньше профиль сохранялся до записи в устройство)"""
        km = self.validate_keymap(payload["keymap"], len(self.store.get("macros")))
        self.device_manager.run(
            self.guard_write("раскладка", lambda kb: self.write_keymap(kb, km)), "запись раскладки"
        )
        self.store.set(km, "keymap")
        self.mark_changed()
        return {"ok": True, "message": "Раскладка записана в клавиатуру"}

    @staticmethod
    def validate_keymap(km, n_macros):
        """Граница доверия: номера клавиш - только существующие, действия кодируются, макрос - из списка"""
        if not isinstance(km, dict):
            raise ValueError("раскладка: нужен объект с base и fn")
        out = {}
        for layer in ("base", "fn"):
            src = km.get(layer) or {}
            if not isinstance(src, dict):
                raise ValueError(f"раскладка {layer}: нужен объект")
            out[layer] = {}
            for idx, action in src.items():
                i = profiles.bounded_int(idx, 0, 143, "номер клавиши")
                if i not in KEY_INDICES:
                    raise ValueError(f"клавиши с номером {i} нет")
                if not isinstance(action, dict):
                    raise ValueError(f"клавиша {i}: действие должно быть объектом")
                if action.get("type", "default") == "default":
                    continue
                if (
                    action.get("type") == "macro"
                    and not 0 <= int(action.get("index", -1)) < n_macros
                ):
                    raise ValueError(
                        f"клавиша {i}: макроса №{int(action.get('index', -1)) + 1} нет"
                    )
                actions.encode(action)  # валидация до записи
                out[layer][str(i)] = action
        return out

    def guard_write(self, what, fn):
        """Многошаговая запись: если связь оборвется посередине, клавиатура останется в промежуточном состоянии
        Метка стоит на время записи и остается при обрыве - интерфейс показывает баннер. Нет клавиатуры или она
        занята - метки нет: ничего не записано. Прежний обрыв другой записи эта запись не лечит: его метка возвращается"""

        def go(kb):
            kb.wrote = False
            prev = self.store.data.get("unsynced")
            self.store.set(what, "unsynced")
            try:
                r = fn(kb)
            except Exception:
                if not kb.wrote:  # отказ до первых данных: ничего не записано, состояние прежнее
                    self.store.set(prev, "unsynced")
                raise
            self.store.set(None if prev == what else prev, "unsynced")
            return r

        return go

    def mark_changed(self):
        """Клавиатура разошлась с примененным профилем - имя профиля в шапке больше не правда"""
        if self.store.data.get("active_profile"):
            self.store.set(None, "active_profile")

    @staticmethod
    def write_keymap(kb, km):
        kb.write_keymap(actions.keymap_entries(km["base"]))
        kb.write_keymap(actions.keymap_entries(km["fn"]), fn_layer=True)

    def save_macros(self, payload):
        """Макросы и, если передана, раскладка (удаление макроса сдвигает номера на клавишах) - одной операцией:
        сначала клавиатура, потом профиль"""
        macros = payload["macros"]
        actions.check_macros(macros)
        km = (
            self.validate_keymap(payload["keymap"], len(macros))
            if payload.get("keymap") is not None
            else None
        )
        # сочетания ссылаются на номер макроса: удаление сдвигает номера, интерфейс присылает сдвинутые
        trig = (
            combos.check(payload["triggers"], len(macros))
            if payload.get("triggers") is not None
            else None
        )

        def go(kb):
            kb.write_macros(actions.macros_for_device(macros))
            if km is not None:
                self.write_keymap(kb, km)

        self.device_manager.run(
            self.guard_write("макросы и назначения" if km is not None else "макросы", go),
            "запись макросов",
        )
        self.store.set(macros, "macros")
        if km is not None:
            self.store.set(km, "keymap")
        if trig is not None:
            self.store.set(trig, "triggers")
        self.engine.combos.reload()
        self.mark_changed()
        return {
            "ok": True,
            "message": f"Макросов в клавиатуре: {len(macros)}"
            + (" · назначения на клавишах обновлены" if km is not None else ""),
        }

    def set_triggers(self, payload):
        """Макрос на сочетание клавиш: живет в Studio, в клавиатуру не пишется - сохраняем и сразу включаем"""
        trig = combos.check(payload["triggers"], len(self.store.get("macros")))
        self.store.set(trig, "triggers")
        self.engine.combos.reload()
        return {"ok": True, "triggers": trig}

    def from_text(self, payload):
        return {"actions": actions.text_to_actions(payload["text"], int(payload.get("delay", 12)))}

    def apply_settings(self, payload):
        v = {
            k: profiles.bounded_int(payload.get(k, 0), lo, hi, profiles.NAMES_RU.get(k, k))
            for k, (lo, hi) in profiles.SETTINGS.items()
        }
        self.device_manager.run(lambda kb: kb.settings(**v), "настройки")
        self.store.set(v, "settings")
        self.engine.reset_idle()
        self.mark_changed()
        return {"ok": True, "message": "Настройки записаны"}

    def apply_profile(self, job, content, title):
        """Записать в клавиатуру по шагам keymap → macros → lighting → settings (прогресс в job.state.step)
        Store обновляется после каждого удачного шага, чтобы совпадать с тем, что уже в клавиатуре"""
        km, macros, lighting_config, st = (
            content["keymap"],
            content["macros"],
            content["lighting"],
            content["settings"],
        )

        def keymap(kb):
            kb.write_keymap(actions.keymap_entries(km["base"]))
            kb.write_keymap(actions.keymap_entries(km["fn"]), fn_layer=True)

        def lighting(kb):
            if lighting_config["kind"] == "user":
                kb.user_light_mode(brightness=int(lighting_config["user_brightness"]))
                kb.write_user_light(
                    {int(k): tuple(v) for k, v in lighting_config["user_colors"].items()}, save=True
                )
            else:
                kb.light_mode(
                    int(lighting_config["mode"]),
                    tuple(lighting_config["rgb"]),
                    int(lighting_config["colorful"]),
                    int(lighting_config["brightness"]),
                    int(lighting_config["speed"]),
                    int(lighting_config["direction"]),
                )

        steps = [
            ("keymap", keymap, km),
            ("macros", lambda kb: kb.write_macros(actions.macros_for_device(macros)), macros),
            ("lighting", lighting, lighting_config),
            ("settings", (lambda kb: kb.settings(**st)) if st is not None else None, st),
        ]  # None = не трогали
        job.state["total"] = len(steps)
        prev, wrote = self.store.data.get("unsynced"), False

        def marked(fn):
            def go(kb):
                nonlocal wrote
                kb.wrote = False
                self.store.set(title, "unsynced")  # снимется только после последнего шага
                try:
                    return fn(kb)
                finally:
                    wrote = wrote or kb.wrote

            return go

        try:
            for i, (step, fn, value) in enumerate(steps):
                job.state.update(step=step, progress=i)
                if fn:
                    with self.engine.hardware_lighting() if step == "lighting" else nullcontext():
                        self.device_manager.run(marked(fn), f"{title}: {step}", wait=None)
                        self.store.set(value, step)
                job.state["progress"] = i + 1
        except Exception:
            if wrote:
                self.mark_changed()  # часть уже в клавиатуре: прежнее имя профиля больше не правда
            else:
                self.store.set(prev, "unsynced")  # отказ до первых данных: ничего не записано
            raise
        self.store.set(
            content.get("triggers") or [], "triggers"
        )  # сочетания живут в Studio - без записи в клавиатуру
        self.engine.combos.reload()
        self.store.set(None, "unsynced")
