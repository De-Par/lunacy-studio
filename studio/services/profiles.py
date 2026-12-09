"""Сохранение, перенос и применение именованных профилей"""

from .. import profiles


class ProfileService:
    def __init__(self, store, configuration, jobs):
        self.store = store
        self.configuration = configuration
        self.jobs = jobs

    def _current(self):
        with self.store.lock:
            return {k: self.store.get(k) for k in profiles.FIELDS}

    def list(self, q=None):
        return profiles.listing()

    def save(self, payload):
        doc = profiles.save(payload["name"], self._current())
        self.store.set(doc["name"], "active_profile")
        return {"ok": True, "name": doc["name"], "message": f"Профиль «{doc['name']}» сохранён"}

    def apply(self, payload):
        name = profiles.clean_name(payload["name"])
        content = profiles.validate(profiles.load(name))
        content["keymap"] = self.configuration.validate_keymap(
            content["keymap"], len(content["macros"])
        )

        def work(job):
            self.configuration.apply_profile(job, content, "профиль")
            self.store.set(name, "active_profile")
            return f"Профиль «{name}» записан в клавиатуру"

        self.jobs.start(f"Применение профиля «{name}»", work)
        return {"ok": True}

    def delete(self, payload):
        name = profiles.clean_name(payload["name"])
        profiles.delete(name)
        if self.store.data["active_profile"] == name:
            self.store.set(None, "active_profile")
        return {"ok": True, "message": f"Профиль «{name}» удалён"}

    def rename(self, payload):
        name = profiles.clean_name(payload["name"])
        to = profiles.rename(name, payload["to"])
        if self.store.data["active_profile"] == name:
            self.store.set(to, "active_profile")
        return {"ok": True, "name": to}

    def export(self, q):
        """(имя файла, JSON). Без name - текущая настройка из store"""
        name = (q.get("name") or [""])[0]
        if name:
            return profiles.clean_name(name), profiles.load(name)
        label = self.store.data["active_profile"] or "Текущая настройка"
        return label, profiles.document(label, self._current())

    def import_document(self, payload):
        profiles.check_document(payload)
        content = profiles.validate(payload)
        self.configuration.validate_keymap(content["keymap"], len(content["macros"]))
        name = profiles.free_name(payload.get("name") or "Импорт")
        profiles.save(name, content)
        return {"ok": True, "name": name, "message": f"Профиль «{name}» импортирован"}

    def reset_factory(self, payload):
        content = {
            "keymap": {"base": {}, "fn": {}},
            "macros": [],
            "lighting": {
                **self.store.get("lighting"),
                "kind": "effect",
                "mode": 11,
                "rgb": [255, 255, 255],
                "colorful": 1,
                "brightness": 5,
                "speed": 3,
                "direction": 0,
            },
            "settings": {k: 0 for k in profiles.SETTINGS},
        }

        def work(job):
            self.configuration.apply_profile(job, content, "сброс")
            self.store.set(None, "active_profile")
            return "Клавиатура сброшена к заводским настройкам"

        self.jobs.start("Сброс к заводскому", work)
        return {"ok": True}
