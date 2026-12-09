"""Библиотека кадров и передача готовых работ на экран"""

import logging
from dataclasses import dataclass
from .. import library, profiles
from ..library import FRAME_BYTES

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FrameSequence:
    body: bytes
    name: str
    source: str
    delays: list[int]

    def __post_init__(self):
        if self.source not in ("file", "bg", "card", "pattern", "paint", "library", "editor"):
            raise ValueError("источник: file, bg, card, pattern, paint, library или editor")
        if not self.body or len(self.body) % FRAME_BYTES:
            raise ValueError(f"тело должно состоять из целых кадров по {FRAME_BYTES} байт")
        count = len(self.body) // FRAME_BYTES
        if not 1 <= count <= 69:
            raise ValueError(f"кадров {count}: клавиатура хранит от 1 до 69")
        if len(self.delays) != count or not all(2 <= delay <= 510 for delay in self.delays):
            raise ValueError(
                f"задержки кадров: нужно {count} шт., каждая от 2 до 510 мс (прошивка хранит задержку как байт × 2 мс)"
            )

    def frames(self):
        return [
            (self.body[index * FRAME_BYTES : (index + 1) * FRAME_BYTES], delay)
            for index, delay in enumerate(self.delays)
        ]


class MediaService:
    def __init__(self, screen):
        self.screen = screen

    def upload_frames(self, sequence, slot=2):
        slot = profiles.bounded_int(slot, 1, 2, "слот")
        self.screen.require_cable()  # до библиотеки: отказ не должен оставлять в ней запись
        lib, note = None, None
        try:
            lib = library.save(sequence.name, sequence.source, sequence.body, sequence.delays)[0][
                "id"
            ]
        except ValueError as e:  # библиотека заполнена - скажем, но зальем
            note = f"в «Мои видео» не сохранено: {e}"
        except Exception:
            log.exception("библиотека: сохранение при заливке")  # заливку это не останавливает
            note = "в «Мои видео» не сохранено — подробности в журнале"
        r = self.screen.upload_frames(
            slot, sequence.name, f"editor:{sequence.source}", sequence.frames, raw=True, lib=lib
        )
        return {**r, "note": note} if note else r

    def list(self, q=None):
        return {"items": library.listing(), "limit": library.LIMIT}

    def save(self, sequence):
        meta, new = library.save(sequence.name, sequence.source, sequence.body, sequence.delays)
        return {
            "ok": True,
            "item": meta,
            "new": new,
            "message": f"«{meta['name']}» в библиотеке"
            if new
            else f"Это видео уже есть в библиотеке: «{meta['name']}»",
        }

    def upload(self, payload):
        slot = profiles.bounded_int(payload.get("slot", 2), 1, 2, "слот")
        meta, body = library.load(payload.get("id"))
        n = meta["frames"]
        frames = [
            (body[i * FRAME_BYTES : (i + 1) * FRAME_BYTES], meta["delays"][i]) for i in range(n)
        ]
        return self.screen.upload_frames(
            slot, meta["name"], "library", lambda: frames, raw=True, lib=meta["id"]
        )

    def rename(self, payload):
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("название не может быть пустым")
        return {"ok": True, "item": library.rename(payload.get("id"), name)}

    def delete(self, payload):
        library.delete(payload.get("id"))
        return {"ok": True}
