"""Загрузка изображений, режим экрана и запись набора графики"""

import json
import logging
import os
import tempfile
from urllib.parse import quote
from .. import profiles, slots, graphics
from ..device import Offline
from ..paths import BACKGROUNDS_DIR

log = logging.getLogger(__name__)


class ScreenService:
    def __init__(self, store, device_manager, engine, jobs, configuration, system):
        self.store = store
        self.device_manager = device_manager
        self.engine = engine
        self.jobs = jobs
        self.configuration = configuration
        self.system = system

    def require_cable(self):
        kb = self.device_manager.kb
        if self.device_manager.connected and kb and kb.wireless:
            raise ValueError(
                "экран заливается только по кабелю: через ресивер 2.4G и Bluetooth интерфейса экрана нет. Подключи кабель (ползунок в центр)"
            )

    def upload_frames(self, slot, name, source, load_frames, raw=False, lib=None):
        """Общий конвейер заливки: кадры → подготовка → 04 72 → показ как в screen_display → миниатюра слота
        load_frames() -> [(bgra, delay_ms)] выполняется уже в фоновой задаче; raw=True - кадры уже RGB565
        (их собрал редактор в браузере), тогда [(rgb565, delay_ms)]"""
        display = self.store.get("screen")["display"]
        self.require_cable()

        def work(job):
            from lunacy import images

            frames = load_frames()
            if not frames:
                raise ValueError("в файле нет кадров")
            dropped = max(0, getattr(frames, "total", len(frames)) - 69)
            frames = frames[:69]
            data = [b for b, _ in frames] if raw else [images.rgb565(b) for b, _ in frames]
            delays = [d for _, d in frames]
            job.state["total"] = -(-(256 + len(data) * 64800) // 4096)

            def go(kb):
                kb.screen_prepare(slot)
                try:
                    r = kb.upload(
                        slot,
                        data,
                        delays,
                        progress=lambda i, n: job.state.update(progress=i, total=n),
                    )
                except Exception:
                    if job.state[
                        "progress"
                    ]:  # часть блоков уже во флеш: миниатюра прежнего видео стала неправдой
                        slots.clear(slot)
                    raise
                bad = sum(1 for a in r["chunk_acks"] if not a or a[1] != 1)
                if bad:
                    raise RuntimeError(
                        f"клавиатура не подтвердила {bad} блоков из {r['chunks']}; залейте ещё раз"
                    )
                if display == "gif":
                    kb.select_slot(slot)
                else:
                    kb.set_time(slot=slot)
                return r

            r = self.device_manager.run(go, f"заливка экрана, слот {slot}", wait=None)
            s = self.store.get("screen")
            s["slot"] = slot
            s[f"slot{slot}_name"] = name
            self.store.set(s, "screen")
            try:
                slots.save(
                    slot,
                    images.bgra_from_rgb565(data[0]) if raw else frames[0][0],
                    name,
                    len(data),
                    source,
                    lib,
                )
            except Exception:
                log.exception("миниатюра слота %s", slot)  # заливка прошла; без миниатюры переживем
            n = len(data)
            word = (
                "кадр"
                if n % 10 == 1 and n % 100 != 11
                else "кадра"
                if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14
                else "кадров"
            )
            msg = f"{name}: {n} {word} в слот {slot} за {r['seconds']:.0f} с"
            return msg + (f"; {dropped} лишних кадров отброшено (максимум 69)" if dropped else "")

        self.jobs.start(f"Заливка «{name}» в слот {slot}", work, "slot")
        return {"ok": True}

    def upload_file(self, body, filename="image", slot=2, fit="cover"):
        slot = profiles.bounded_int(slot, 1, 2, "слот")
        if fit not in ("cover", "contain", "stretch"):
            raise ValueError("вписывание: cover, contain или stretch")
        name = os.path.basename(filename)[-60:]
        if len(body) > 30 * 1024 * 1024:
            raise ValueError("файл больше 30 МБ")
        fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(name)[1] or ".img")
        os.write(fd, body)
        os.close(fd)

        def load_frames():
            from lunacy import images

            try:
                return images.load(tmp, fit=fit, max_frames=69)
            finally:
                os.remove(tmp)

        try:
            return self.upload_frames(slot, name, "file", load_frames)
        except Exception:
            os.remove(tmp)  # задача не стартовала («уже идет») - временный файл не оставляем
            raise

    @staticmethod
    def backgrounds(q=None):
        try:
            with open(os.path.join(BACKGROUNDS_DIR, "manifest.json"), encoding="utf-8") as f:
                items = json.load(f)
        except (OSError, ValueError):
            return []
        out = []
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict) or not all(
                isinstance(it.get(k), str) for k in ("id", "label", "file")
            ):
                continue
            f = os.path.basename(it["file"])
            if os.path.isfile(os.path.join(BACKGROUNDS_DIR, f)):
                out.append(
                    {
                        "id": it["id"],
                        "label": it["label"],
                        "file": f,
                        "url": f"/assets/backgrounds/{quote(f)}",
                    }
                )
        return out

    def upload_builtin(self, payload):
        slot = int(payload.get("slot", 2))
        if slot not in (1, 2):
            raise ValueError("слот — 1 или 2")
        bg = next((x for x in self.backgrounds() if x["id"] == payload.get("id")), None)
        if not bg:
            raise ValueError(f"фона «{payload.get('id')}» нет — обнови список фонов")

        def load_frames():
            from lunacy import images

            return [
                (images.load(os.path.join(BACKGROUNDS_DIR, bg["file"]), fit="cover")[0][0], 1000)
            ]

        return self.upload_frames(slot, bg["label"], f"builtin:{bg['id']}", load_frames)

    @staticmethod
    def graphics(q=None):
        return graphics.status()

    def write_graphics(self, payload):
        self.system.require_experimental("Запись графики экрана")
        data, blocks, sha = graphics.load()
        if payload.get("sha256") != sha:
            raise ValueError(
                "набор графики пересобран, пока страница была открыта. Обнови страницу и посмотри превью ещё раз"
            )
        if not self.device_manager.connected:
            raise Offline("клавиатура не подключена")
        if self.device_manager.kb.wireless:
            raise ValueError(
                "графика экрана заливается только по кабелю: через ресивер 2.4G интерфейса экрана нет"
            )
        fw = (self.device_manager.info or {}).get("firmware")
        if fw not in graphics.TESTED_FIRMWARE and not payload.get("any_firmware"):
            raise ValueError(
                f"набор проверен только на прошивке {', '.join(graphics.TESTED_FIRMWARE)}, а у этой клавиатуры {fw or 'версия неизвестна'}"
            )

        def work(job):
            job.state["total"] = blocks

            def go(kb):
                r = graphics.write(
                    kb, data, blocks, lambda i, n: job.state.update(progress=i, total=n)
                )
                s = self.store.get(
                    "screen"
                )  # набор несет обычный фон: подписи живого экрана стерты,
                s["live_bg"] = False  # в режиме live фоновый цикл вернет их сам
                self.store.set(s, "screen")
                bad = sum(1 for a in r["acks"] if not a or bytes.fromhex(a)[1] != 1)
                if bad:
                    raise RuntimeError(
                        f"клавиатура не подтвердила {bad} блоков из {blocks}: часть значков может "
                        "быть испорчена. Залей набор ещё раз"
                    )
                s = self.store.get("screen")  # прошивка после записи сама включает экран статуса
                if s["display"] == "gif":
                    kb.select_slot(s["slot"])
                else:
                    kb.set_time(slot=s["slot"])
                return r

            r = self.device_manager.run(
                self.configuration.guard_write("графика экрана", go),
                "запись графики экрана",
                wait=None,
            )
            try:
                graphics.save_run(r, sha, self.device_manager.info)
            except OSError:
                log.exception(
                    "журнал записи графики"
                )  # записано; без строки журнала превью скажет «не знаем»
            return (
                f"Набор графики записан за {r['seconds']:.0f} с, все {blocks} блоков подтверждены"
            )

        self.jobs.start("Запись графики экрана", work, "gfx")
        return {"ok": True}

    def set_display(self, payload):
        """clock - часы и статус, gif - анимация слота, live - нагрузка компьютера вместо часов (live_screen.py)
        Вход в live и выход из него меняют фон экрана статуса во флеш (16 блоков, ≈3 с)"""
        display, slot = (
            payload.get("display"),
            profiles.bounded_int(
                payload.get("slot", self.store.get("screen")["slot"]), 1, 2, "слот"
            ),
        )
        if display == "live":
            self.system.require_experimental("«Живые числа»")
        if display not in ("clock", "gif", "live"):
            raise ValueError("режим экрана: clock, gif или live")
        ls, cur = self.engine.screen, self.store.get("screen")
        if display == "live" or cur.get("live_bg"):
            graphics.head(
                live=display == "live"
            )  # набора нет или он рассогласован - отказ до записи
            if self.device_manager.kb and self.device_manager.kb.wireless:
                raise ValueError(
                    "живой экран переключается только по кабелю: фон меняется через интерфейс "
                    "экрана, которого у ресивера 2.4G нет"
                )
            go = (
                (lambda kb: ls.enter(kb, slot))
                if display == "live"
                else (lambda kb: ls.leave(kb, display, slot))
            )
            self.device_manager.run(
                self.configuration.guard_write("фон экрана статуса", go), "смена фона экрана"
            )
            return {"ok": True}
        self.device_manager.run(
            lambda kb: kb.select_slot(slot) if display == "gif" else kb.set_time(slot=slot), "экран"
        )
        s = self.store.get("screen")
        s.update(display=display, slot=slot)
        self.store.set(s, "screen")
        return {"ok": True}

    def sync_time(self, payload=None, wait=3.0):
        if self.store.get("screen")["display"] == "live":
            # часы сейчас показывают нагрузку; настоящее время вернется при выходе из живого экрана
            return {
                "ok": True,
                "message": "Сейчас на часах живые числа — время вернётся, когда выключишь живой экран",
            }

        def go(kb):
            s = self.store.get("screen")  # слот читаем уже под замком: заливка могла его сменить
            if s["display"] == "live":
                return
            kb.set_time(slot=s["slot"])
            if s["display"] == "gif":
                kb.select_slot(s["slot"])

        self.device_manager.run(go, "часы", wait=wait)
        return {"ok": True, "message": "Время на клавиатуре обновлено"}
