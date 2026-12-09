"""Хранилище профиля без клавиатуры и без сервиса: все во временной папке
profile.json - единственная копия раскладки и макросов (клавиатура их не отдает), поэтому проверяем восстановление
Запуск: python -I tests/test_profile_store.py"""

import json
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from studio.store import Store  # noqa: E402

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("OK  " if cond else "FAIL") + f" {name}" + ("" if cond else f" {extra}"))


def fresh():
    d = tempfile.mkdtemp()
    return os.path.join(d, "profile.json")


p = fresh()
s = Store(p)
s.data["macros"] = [{"name": "A", "actions": []}]
s.save()
s.data["macros"].append({"name": "B", "actions": []})
s.save()
check(
    "целый файл читается без ошибки", len(Store(p).data["macros"]) == 2 and Store(p).error is None
)

legacy = fresh()
with open(legacy, "w", encoding="utf-8") as output:
    json.dump({"updates": {"auto": True}, "macros": [{"name": "A", "actions": []}]}, output)
current = Store(legacy)
current.save()
with open(legacy, encoding="utf-8") as source:
    saved = json.load(source)
check(
    "устаревшие настройки не возвращаются после сохранения",
    "updates" not in current.data and "updates" not in saved and len(saved["macros"]) == 1,
)

open(p, "w", encoding="utf-8").write("{битый")
s = Store(p)
check(
    "битый файл → резервная копия",
    [m["name"] for m in s.data["macros"]] == ["A"] and "резервной" in (s.error or ""),
    s.error,
)
check("битый файл отложен", os.path.exists(p + ".broken"))
open(p, "w", encoding="utf-8").write("{снова битый")
Store(p)
check(
    "второй сбой не затирает первый .broken",
    len([f for f in os.listdir(os.path.dirname(p)) if f.endswith(".broken")]) == 2,
)

p = fresh()
json.dump([1, 2], open(p, "w", encoding="utf-8"))
s = Store(p)
check(
    "список вместо объекта без копии → чистый лист с объяснением",
    s.data["macros"] == [] and "нет" in (s.error or ""),
    s.error,
)

p = fresh()
json.dump(
    {"macros": [{"name": "X", "actions": []}], "smart": None, "lighting": "x"},
    open(p, "w", encoding="utf-8"),
)
s = Store(p)
check(
    "испорченные поля → умолчания только для них",
    s.data["macros"][0]["name"] == "X"
    and s.data["smart"]["hints"] is True
    and "smart" in (s.error or "")
    and "lighting" in (s.error or ""),
    s.error,
)

p = fresh()
json.dump(
    {"keymap": {"base": {"55": {"type": "key", "hid": 41}}}, "macros": []},
    open(p, "w", encoding="utf-8"),
)
s = Store(p)
check(
    "раскладка без слоя fn не выкидывает файл",
    s.data["keymap"]["base"].get("55", {}).get("hid") == 41 and s.data["keymap"]["fn"] == {},
)

p = fresh()
s = Store(p)
s.data["macros"] = [{"name": "K", "actions": []}]
s.save()
s.save()
os.remove(p)
s = Store(p)
check(
    "файл пропал, копия есть → копия",
    [m["name"] for m in s.data["macros"]] == ["K"] and s.error,
    s.error,
)

p = fresh()
s = Store(p)
s.data["macros"] = [{"name": "M", "actions": []}]
s.save()
check("после сохранения есть и файл, и копия", os.path.exists(p) and not os.path.exists(p + ".tmp"))

s = Store(os.path.join(tempfile.mkdtemp(), "profile.json"))
s.set("старое", "active_profile")
try:
    s.set("\ud800", "active_profile")
    check("запись суррогата падает", False)
except Exception:
    check(
        "сбой записи не оставляет новое значение в памяти",
        s.data["active_profile"] == "старое",
        s.data["active_profile"],
    )
s.set("новое", "active_profile")
check("после сбоя запись снова работает", s.get("active_profile") == "новое")

p = fresh()
original = {
    "keymap": {"base": {"55": {"type": "key", "hid": 41}}, "fn": {}},
    "macros": [{"name": "Текст", "actions": []}],
    "lighting": {"kind": "user", "user_colors": {"1": [10, 20, 30]}},
    "smart": {"hints": False, "layout_flash": False, "software": None, "retired_signal": True},
}
with open(p, "w", encoding="utf-8") as f:
    json.dump(original, f)
s = Store(p)
check("устаревший сигнал исключен из настройки", "retired_signal" not in s.get("smart"))
check(
    "очистка сигналов сохраняет остальные настройки",
    s.get("keymap") == original["keymap"]
    and s.get("macros") == original["macros"]
    and s.get("lighting", "user_colors") == original["lighting"]["user_colors"]
    and s.get("smart", "hints") is False
    and s.get("smart", "layout_flash") is False
    and s.get("smart", "software") is None,
)
s.save()
with open(p, encoding="utf-8") as f:
    saved = json.load(f)
check("устаревший сигнал не возвращается после сохранения", "retired_signal" not in saved["smart"])
with open(s.bak, encoding="utf-8") as f:
    backup = json.load(f)
check("очистка сохраняет исходный файл в резервной копии", backup == original)

p = fresh()
with open(p, "w", encoding="utf-8") as f:
    json.dump({"smart": {"layout_colors": {"ru": [1, 200, 3]}, "layout_flash_seconds": 2.5}}, f)
s = Store(p)
check(
    "свои цвета языка читаются",
    s.get("smart", "layout_colors", "ru") == [1, 200, 3] and s.error is None,
)
check(
    "недостающие языки получают цвета по умолчанию",
    s.get("smart", "layout_colors", "en") == [30, 110, 255]
    and "other" in s.get("smart", "layout_colors"),
)
check("длительность читается из файла", s.get("smart", "layout_flash_seconds") == 2.5)
with open(p, "w", encoding="utf-8") as f:
    json.dump(
        {
            "macros": [{"name": "Текст", "actions": []}],
            "smart": {"layout_colors": {"ru": [1, 2]}, "layout_flash_seconds": 90},
        },
        f,
    )
s = Store(p)
check(
    "поврежденные параметры сигнала восстановлены",
    s.get("smart", "layout_colors", "ru") == [255, 70, 30]
    and s.get("smart", "layout_flash_seconds") == 1.2
    and "smart.layout_colors" in s.error
    and "smart.layout_flash_seconds" in s.error,
)
check("ошибка сигнала не стирает макросы", s.get("macros")[0]["name"] == "Текст")

print(f"\nитог: {ok} ок, {fail} провалов")
sys.exit(1 if fail else 0)
