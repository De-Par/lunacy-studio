"""Сквозная проверка запущенного Lunacy Studio через API. Меняет состояние клавиатуры и возвращает его;
сброс к заводскому оставляет пустые раскладку и макросы, а готовый фон (если есть manifest) заливает в слот 2
Запуск против заглушки (tests/stub_server.py): STUDIO_URL=http://127.0.0.1:47801 python -I tests/test_api.py
На настоящей клавиатуре - только сознательно: STUDIO_URL=http://127.0.0.1:47800 и LUNACY_ALLOW_REAL=1"""

import json
import os
import re
import sys
import time
import urllib.request
import urllib.parse
import urllib.error

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.environ.get("STUDIO_URL")
if not BASE or (BASE.endswith(":47800") and os.environ.get("LUNACY_ALLOW_REAL") != "1"):
    sys.exit(
        "тест сбрасывает клавиатуру к заводским: задай STUDIO_URL заглушки (tests/stub_server.py)"
    )
TOKEN = re.search(
    r'STUDIO_TOKEN = "([^"]+)"', urllib.request.urlopen(BASE + "/").read().decode()
).group(1)


def call(path, body=None):
    req = urllib.request.Request(
        BASE + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"X-Studio-Token": TOKEN, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def overlay():
    return call("/api/status")["live"]


ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("OK   " if cond else "FAIL ") + name + (f" — {info}" if info else ""))


ORIG = call("/api/state")["profile"]  # подсветку и экран вернем в конце
st = call("/api/status")
check("клавиатура подключена", st["connected"], st.get("error") or "")
check(
    "состояние без настроек обновлений", "updates" not in call("/api/state") and "update" not in st
)
for path, body in (
    ("/api/update", None),
    ("/api/update/check", {}),
    ("/api/update/install", {}),
    ("/api/update/settings", {"auto": True}),
):
    try:
        call(path, body)
        check(f"удаленный маршрут {path}", False)
    except urllib.error.HTTPError as error:
        check(f"удаленный маршрут {path}", error.code == 404)


def ctrl(down):
    if os.environ.get("LUNACY_ALLOW_REAL") == "1":
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from studio.combos import send, _key

        send([_key(0xA2, up=not down)])
    else:
        call("/api/test/key", {"vk": 0xA2, "down": down})


ctrl(True)
time.sleep(0.8)
lv = overlay()
ctrl(False)
check("подсказчик при зажатом Ctrl", (lv["overlay"] or "").startswith("подсказки ctrl"), str(lv))
time.sleep(0.4)
check("подсказчик гаснет при отпускании", not (overlay()["overlay"] or "").startswith("подсказки"))

call("/api/smart", {"software": "solid"})
time.sleep(0.3)
check("сплошной фон перед сменой эффекта", overlay()["overlay"] == "сплошной цвет")
r = call("/api/lighting/effect", {"mode": 11, "brightness": 5, "speed": 3})
check("эффект 11 через API", r.get("ok"))
time.sleep(0.3)
check(
    "эффект отключает программный фон",
    call("/api/state")["profile"]["smart"]["software"] is None and overlay()["overlay"] is None,
)
call("/api/smart", {"software": "solid"})
call("/api/lighting/preview", {"colors": {"1": [255, 0, 0]}, "seconds": 5})
r = call("/api/lighting/user", {"colors": {"1": [0, 255, 0]}, "brightness": 3})
time.sleep(0.3)
check(
    "свои цвета отключают фон и временный показ",
    r.get("ok")
    and call("/api/state")["profile"]["smart"]["software"] is None
    and overlay()["overlay"] is None,
)
r = call("/api/screen/display", {"display": "clock", "slot": 2})
check("экран: часы на фоне слота 2", r.get("ok"))
r = call("/api/screen/time", {})
check("синхронизация времени", r.get("ok"), r.get("message", ""))

r = call("/api/keymap/commit", {"keymap": {"base": {"55": {"type": "key", "hid": 0x29}}, "fn": {}}})
check("раскладка Caps→Esc записана", r.get("ok"))
r = call("/api/keymap/commit", {"keymap": {"base": {}, "fn": {}}})
check("раскладка сброшена к заводской", r.get("ok"))
state = call("/api/state")
check("профиль: раскладка пустая", state["profile"]["keymap"] == {"base": {}, "fn": {}})

r = call("/api/macros/from_text", {"text": "Привет, Hi!"})
check("макрос из текста (RU+EN)", len(r["actions"]) > 20, f"{len(r['actions'])} действий")
try:
    call("/api/keymap/commit", {"keymap": {"base": {"55": {"type": "key", "hid": 0x68}}, "fn": {}}})
    check("F13 отклоняется", False)
except urllib.error.HTTPError as e:
    check("F13 отклоняется понятной ошибкой", e.code == 400, json.loads(e.read())["error"])


# дополнения: устройство, профили, вспышка, таймер, нагрузка, сброс
def get(path, token=False):
    req = urllib.request.Request(BASE + path, headers={"X-Studio-Token": TOKEN} if token else {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, dict(r.headers), r.read()


def err(path, body):
    try:
        call(path, body)
        return None
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())["error"]


def wait_job(timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = call("/api/status")["job"]
        if j["status"] != "running":
            return j
        time.sleep(0.3)
    return {"status": "timeout"}


dev = json.loads(get("/api/device")[2])
check(
    "устройство: прошивка и подключение",
    dev["connected"]
    and re.fullmatch(r"\d+\.\d\d", dev["firmware"] or "")
    and dev["connection"] in ("usb", "2.4g"),
    str(dev),
)
st = json.loads(get("/api/stats")[2])
check(
    "нагрузка CPU/RAM/GPU",
    0 <= st["cpu"] <= 100
    and 0 <= st["ram"] <= 100
    and (st["gpu"] is None or 0 <= st["gpu"] <= 100),
    str(st),
)

NAME = "Тест API"
r = call("/api/profiles/save", {"name": NAME})
check(
    "профиль сохранён",
    r.get("name") == NAME and NAME in [p["name"] for p in call("/api/state")["profiles"]],
)
check("имя с / отклоняется", (err("/api/profiles/save", {"name": "a/b"}) or (0,))[0] == 400)
code, hdr, body = get("/api/profiles/export?name=" + urllib.parse.quote(NAME) + "&token=" + TOKEN)
doc = json.loads(body)
check(
    "экспорт по ?token= — файл",
    code == 200 and "attachment" in hdr.get("Content-Disposition", "") and doc["name"] == NAME,
)
try:
    get("/api/profiles/export?name=" + urllib.parse.quote(NAME))
    check("экспорт без токена закрыт", False)
except urllib.error.HTTPError as e:
    check("экспорт без токена закрыт", e.code == 403)
r = call("/api/profiles/import", doc)
check("импорт не затирает: новое имя", r.get("name") == NAME + " (2)", str(r))
bad = dict(doc, keymap={"base": {"55": {"type": "key", "hid": 0x68}}, "fn": {}})
e = err("/api/profiles/import", bad)
check("импорт с F13 отклоняется", e and e[0] == 400, str(e))
r = call("/api/profiles/rename", {"name": NAME + " (2)", "to": NAME + " копия"})
check("переименование", r.get("name") == NAME + " копия")
call("/api/profiles/apply", {"name": NAME})
j = wait_job()
check(
    "применение профиля — задача с шагами",
    j["status"] == "done" and j["progress"] == j["total"] == 4,
    str(j),
)
check("активный профиль", call("/api/state")["active_profile"] == NAME)
for n in (NAME, NAME + " копия"):
    call("/api/profiles/delete", {"name": n})
check(
    "профили удалены",
    not {NAME, NAME + " копия"} & {p["name"] for p in json.loads(get("/api/profiles")[2])},
)

call("/api/live/flash", {"keys": [1, 2, 3], "rgb": [255, 200, 80], "seconds": 1.5})
time.sleep(0.4)
check("вспышка клавиш", overlay()["overlay"] == "вспышка", str(overlay()))
check(
    "вспышка: неверный номер — 400",
    (err("/api/live/flash", {"keys": [999], "rgb": [1, 2, 3]}) or (0,))[0] == 400,
)
time.sleep(1.4)

colors = {"ru": [17, 231, 96], "en": [220, 30, 180], "other": [80, 60, 255]}
call("/api/smart", {"layout_colors": colors, "layout_flash_seconds": 0.6})
smart = call("/api/state")["profile"]["smart"]
check(
    "цвета языков и длительность сохранены",
    smart["layout_colors"] == colors and smart["layout_flash_seconds"] == 0.6,
)
check(
    "неверный цвет языка отклонен",
    (err("/api/smart", {"layout_colors": {"ru": [256, 1, 2]}}) or (0,))[0] == 400,
)
check(
    "длительность больше 10 секунд отклонена",
    (err("/api/smart", {"layout_flash_seconds": 11}) or (0,))[0] == 400,
)
check(
    "неизвестный язык отклонен",
    (err("/api/live/layout", {"language": "unknown"}) or (0,))[0] == 400,
)
call("/api/live/layout", {"language": "ru"})
time.sleep(0.2)
frame = call("/api/live/frame")
letter = next(key["light_index"] for key in call("/api/state")["keys"] if key["hid"] == 0x04)
check(
    "проверка раскладки использует выбранный цвет",
    frame["overlay"] == "раскладка RU" and frame["frame"].get(str(letter)) == colors["ru"],
)
time.sleep(0.5)
check("после заданной длительности сигнал снят", overlay()["overlay"] is None)
call("/api/smart", ORIG["smart"])

r = call("/api/timer", {"minutes": 1})
time.sleep(0.5)
lv = overlay()
check(
    "таймер запущен, F-ряд заполняется",
    r["timer"]["running"] and lv["timer"]["left_s"] <= 60 and lv["overlay"] == "таймер: старт",
    str(lv),
)
call("/api/timer", {"cancel": True})
check("таймер отменён", not call("/api/status")["timer"]["running"])

prev = call("/api/state")["profile"]["smart"]["software"]
call("/api/smart", {"software": "load"})
time.sleep(0.6)
check("режим «Нагрузка»", overlay()["overlay"] == "нагрузка системы", str(overlay()))
call("/api/smart", {"software": prev})

bgs = json.loads(get("/api/screen/backgrounds")[2])
check("список фонов — массив", isinstance(bgs, list), f"{len(bgs)} фонов")
if bgs:
    call("/api/screen/upload_builtin", {"id": bgs[0]["id"], "slot": 2})
    j = wait_job(120)
    code, hdr, _ = get("/api/screen/slot/2.png")
    check(
        "фон залит, миниатюра слота",
        j["status"] == "done" and hdr.get("Content-Type") == "image/png",
        str(j),
    )
else:
    print("SKIP фоны: manifest.json нет — заливку готового фона не проверяем")

call("/api/factory", {})
j = wait_job()
s = call("/api/state")["profile"]
check(
    "сброс к заводскому — задача",
    j["status"] == "done"
    and s["keymap"] == {"base": {}, "fn": {}}
    and s["macros"] == []
    and s["lighting"]["mode"] == 11
    and set(s["settings"].values()) == {0},
    str(j),
)
old = ORIG["lighting"]
if old["kind"] == "effect":  # вернуть эффект и режим экрана, которые были до теста
    call(
        "/api/lighting/effect",
        {k: old[k] for k in ("mode", "rgb", "colorful", "brightness", "speed", "direction")},
    )
call("/api/screen/display", {"display": ORIG["screen"]["display"], "slot": ORIG["screen"]["slot"]})

e = err("/api/profiles/import", {"foo": 1})
check("чужой JSON не импортируется", e and e[0] == 400, str(e))
e = err("/api/profiles/import", {"format": "other", "keymap": {}})
check("файл другого формата не импортируется", e and e[0] == 400, str(e))
e = err("/api/profiles/import", {"lighting": {"kind": "user", "user_colors": {"5": [1, 2]}}})
check("цвет из двух чисел отклоняется при импорте", e and e[0] == 400, str(e))
hdr = get("/")[1]
check(
    "страница не встраивается в чужой сайт",
    hdr.get("X-Frame-Options") == "DENY"
    and "frame-ancestors" in hdr.get("Content-Security-Policy", ""),
)

print(f"\nитог: {ok} ок, {fail} провалов")
sys.exit(1 if fail else 0)
