"""Свой набор графики экрана Lunacy In Space в стиле Lunacy Studio («Обсерватория»)

Адреса и размеры - карта S98 Pro, подтвержденная на нашей клавиатуре диагностикой 2026-10-16
(диагностическим набором). Смысл каждого ресурса - по заводским картинкам AULA F108 Pro по тем же адресам
Неизвестные участки 0…0x740000 - темный фон с тусклым адресом: если прошивка покажет что-то не из карты,
по снимку будет видно, откуда она читала

python -I tools/build_pack.py  →  studio/assets/graphics/pack.bin.gz, live_head.bin.gz (первые 16 блоков набора
с фоном живого экрана: подписи полей часов) и preview/*.png. Нужны Pillow и numpy (только для сборки, не для Studio)
"""

import colorsys
import gzip
import json
import math
import pathlib
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]  # корень репозитория
SIZE = 0x740000
SS = 4  # запас при рисовании, потом сжатие со сглаживанием

INK0, INK1, INK2, INK3, INK4 = "#05080f", "#0a1020", "#0f172b", "#16203a", "#1e2a48"
LINE, LINE_STRONG = (
    "#1f2638",
    "#4a5470",
)  # --line / --line-strong, сведенные с --ink-1 (рамки ярче: экран смотрят мельком)
SILVER, SILVER_BRIGHT, SILVER_DIM, SILVER_FAINT = (
    "#c4cfe8",
    "#e6ebf7",
    "#8590ad",
    "#6b7590",
)  # FAINT ≈ 3.9:1 к фону
GOLD, GOLD_BRIGHT, GOLD_DIM = "#d8bd84", "#ecd6a6", "#5e5440"
OK, WARN, DANGER = "#8fd3b5", "#e6b56e", "#e2877a"
BAHN = "C:/Windows/Fonts/bahnschrift.ttf"
INTER = str(ROOT / "studio" / "ui" / "fonts" / "Inter-SemiBold.otf")


def rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))


def font(px, path=BAHN, wght=None):
    f = ImageFont.truetype(path, px)
    if wght and path == BAHN:
        try:
            f.set_variation_by_axes([wght, 100])
        except Exception:
            pass
    return f


def rgb565(img):
    a = np.asarray(img.convert("RGB"), dtype=np.uint16)
    v = ((a[..., 0] & 0xF8) << 8) | ((a[..., 1] & 0xFC) << 3) | (a[..., 2] >> 3)
    return v.astype("<u2").tobytes()


class Tile:
    """Холст w×h в SS раз крупнее; координаты рисования - в пикселях экрана"""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.img = (
            bg.resize((w * SS, h * SS), Image.NEAREST)
            if isinstance(bg, Image.Image)
            else Image.new("RGB", (w * SS, h * SS), rgb(bg))
        )
        self.d = ImageDraw.Draw(self.img)

    def S(self, v):
        return [round(x * SS) for x in v] if isinstance(v, (list, tuple)) else round(v * SS)

    def rect(self, box, outline=None, fill=None, r=0, width=1.25):
        self.d.rounded_rectangle(
            self.S(box),
            radius=self.S(r),
            outline=rgb(outline) if outline else None,
            fill=rgb(fill) if fill else None,
            width=max(1, self.S(width)),
        )

    def line(self, pts, color, width=1.25):
        self.d.line(
            self.S([c for p in pts for c in p]),
            fill=rgb(color),
            width=max(1, self.S(width)),
            joint="curve",
        )

    def arc(self, box, a0, a1, color, width=1.25):
        self.d.arc(self.S(box), a0, a1, fill=rgb(color), width=max(1, self.S(width)))

    def dot(self, x, y, r, color):
        self.d.ellipse(self.S([x - r, y - r, x + r, y + r]), fill=rgb(color))

    def text(self, xy, s, size, color, anchor="mm", path=BAHN, wght=None, spacing=0.0):
        f = font(self.S(size), path, wght)
        if spacing:
            x, y = self.S(xy)
            total = sum(f.getlength(ch) for ch in s) + self.S(size * spacing) * (len(s) - 1)
            x -= total / 2 if anchor[0] == "m" else 0
            for ch in s:
                self.d.text((x, y), ch, font=f, fill=rgb(color), anchor="l" + anchor[1])
                x += f.getlength(ch) + self.S(size * spacing)
        else:
            self.d.text(self.S(xy), s, font=f, fill=rgb(color), anchor=anchor)

    def done(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


# фон экрана статуса (адрес 0, 240×135)
# Строки 77-88 в байтах фона - это еще и значок C1 (0x913c, 94×28), поэтому они однотонные
FLAT_ROWS = (76, 90)
LIVE_BLOCKS = 16  # фон 0…0xFD20 целиком в первых 16 секторах

# Живой экран (Studio, находка 50): вместо времени прошивка показывает числа, подписи - в фоне
# Координаты текста прошивки - из кода S98 (FUN_000125f2/12636): дата на y=7 (год с левого края, «/» на x=46 и 77,
# месяц с 57, день с 88), большие часы на y=45 (часы ≈44, «:» на 84 и 145, минуты с 105, секунды с 165)
# Камера 2026-10-16: цифры даты занимают строки 6-21, большие цифры - 47-72; подписи - в полосе 23-44 между ними
LIVE_LABELS = [
    ((25, 28), "GPU %"),
    ((97, 28), "RAM, ГБ"),
    ((62, 39), "VRAM, ГБ"),
    ((123, 39), "CPU %"),
]


def status_background(live=False):
    t = Tile(240, 135, INK1)
    # легкое затемнение к краям сверху и снизу, кроме однотонной полосы
    for y in range(135):
        if FLAT_ROWS[0] <= y <= FLAT_ROWS[1]:
            continue
        k = min(abs(y - 83) / 60, 1) ** 1.6
        c = tuple(round(a + (b - a) * k) for a, b in zip(rgb(INK1), rgb(INK0)))
        t.d.rectangle(t.S([0, y, 240, y + 1]), fill=c)
    # гравировка: шкала координат по верхнему краю и линия над нижним рядом
    for x in range(10, 240, 20):
        t.line([(x, 0), (x, 2 if x % 40 else 3.5)], LINE_STRONG, 1)
    t.line([(6, 95.5), (234, 95.5)], LINE, 1)
    # звезды атласа: только по краям, мимо даты, процентов, часов и значков
    stars = [
        (6, 24, 0.9, SILVER_DIM),
        (232, 32, 0.8, SILVER_FAINT),
        (14, 60, 0.7, SILVER_FAINT),
        (226, 64, 1.1, GOLD),
        (118, 92, 0.7, SILVER_FAINT),
        (200, 92, 0.8, SILVER_DIM),
        (64, 26, 0.6, SILVER_FAINT),
        (172, 27, 0.7, SILVER_FAINT),
        (36, 92, 0.6, SILVER_DIM),
    ]
    for x, y, r, c in stars:
        if not (live and y < 45):  # подписи живого экрана занимают полосу 23-44
            t.dot(x, y, r, c)
    if live:
        for (x, y), s in LIVE_LABELS:
            t.text((x, y), s, 8, GOLD, wght=600, spacing=0.04)
    # тонкий серп у правого края - знак Lunacy
    t.dot(225, 49, 9, GOLD_DIM)
    t.dot(229, 46.5, 8.6, INK1)
    img = t.done()
    a = np.asarray(img).copy()
    a[FLAT_ROWS[0] : FLAT_ROWS[1] + 1] = rgb(INK1)
    return Image.fromarray(a)


# значки


def battery(level, charging=False, bg=INK1):
    t = Tile(35, 18, bg)
    t.rect([2, 3, 30, 15], outline=SILVER, r=2.5, width=1.25)
    t.rect([30.6, 7, 32.6, 11], fill=SILVER, r=0.6)
    if charging:
        t.d.polygon(
            t.S([18, 4.5, 11.5, 9.6, 15.6, 9.6, 13.5, 13.5, 20.5, 8.2, 16.4, 8.2]), fill=rgb(GOLD)
        )
    else:
        color = DANGER if level <= 1 else WARN if level == 2 else OK
        for i in range(level):
            x = 4.6 + i * 4.9
            t.rect([x, 5.6, x + 3.6, 12.4], fill=color, r=0.8)
        if level == 0:
            t.line([(5, 9), (8, 9)], DANGER, 1.4)
    return t.done()


def g_usb(t, cx, cy, c):
    t.line([(cx, cy - 7), (cx, cy + 7)], c)
    t.d.polygon(t.S([cx - 2.2, cy - 6, cx + 2.2, cy - 6, cx, cy - 9]), fill=rgb(c))
    t.line([(cx, cy + 2), (cx - 4, cy - 1), (cx - 4, cy - 3)], c)
    t.line([(cx, cy), (cx + 4, cy - 3), (cx + 4, cy - 4.5)], c)
    t.dot(cx - 4, cy - 3.6, 1.1, c)
    t.rect([cx + 3, cy - 6, cx + 5, cy - 4], fill=c)
    t.dot(cx, cy + 7.6, 1.6, c)


def g_dongle(t, cx, cy, c):
    t.rect([cx - 4, cy - 2, cx + 4, cy + 8], outline=c, r=1.5)
    t.rect([cx - 2.6, cy - 7, cx + 2.6, cy - 2], outline=c, r=0.6)
    t.arc([cx - 5.5, cy - 12, cx + 5.5, cy - 1], 220, 320, c, 1.1)


def connection(active, bt, bg):
    """Три ячейки: [USB][2.4G][BT n]; active: 'usb' | '24g' | 'bt'"""
    t = Tile(94, 28, bg)
    cells = [(1, 29), (32, 60), (63, 93)]
    for (x0, x1), kind in zip(cells, ("usb", "24g", "bt")):
        on = kind == active
        edge = GOLD if on else LINE_STRONG
        ink = SILVER_BRIGHT if on else SILVER_FAINT
        t.rect(
            [x0 + 0.5, 1.5, x1 - 0.5, 26.5],
            outline=edge,
            fill=INK3 if on else None,
            r=6,
            width=1.25,
        )
        cx = (x0 + x1) / 2
        if kind == "usb":
            g_usb(t, cx, 14, ink)
        elif kind == "24g":
            t.text((cx, 14.5), "2.4G", 10, ink, wght=600)
        else:
            t.text((cx - 0.5, 14.5), f"BT{bt}", 11, ink, wght=600)
    return t.done()


def badge(label, on, bg, size=10.5):
    t = Tile(29, 28, bg)
    t.rect(
        [1.5, 1.5, 27.5, 26.5], outline=GOLD if on else LINE_STRONG, fill=INK3 if on else None, r=6
    )
    t.text((14.5, 14.5), label, size, SILVER_BRIGHT if on else SILVER_FAINT, wght=600)
    return t.done()


def os_badge(name, bg):
    t = Tile(29, 28, bg)
    t.rect([1.5, 1.5, 27.5, 26.5], outline=LINE_STRONG, r=6)
    t.text((14.5, 15), name, 9.5 if len(name) > 3 else 10.5, SILVER, wght=600)
    t.dot(14.5, 5.2, 0.8, GOLD)
    return t.done()


def os_selector():
    """Экран выбора ОС (Fn-сочетание Win/Mac), 240×135, по адресу 0x2EECAE (английский вариант, как у F108 Pro)
    Курсор 20×2 (0x21bd00) прошивка рисует сама под пунктом: x = 65 (Win)
    и x = 158 (Mac), y = 108, и перерисовывает строки 30…134 из этой же картинки, поэтому под пунктами - чистый фон"""
    t = Tile(240, 135, INK1)
    for y in range(135):
        k = min(abs(y - 70) / 70, 1) ** 1.6
        c = tuple(round(a + (b - a) * k) for a, b in zip(rgb(INK1), rgb(INK0)))
        t.d.rectangle(t.S([0, y, 240, y + 1]), fill=c)
    t.text((12, 13), "Система", 12, SILVER_BRIGHT, anchor="lm", path=INTER)
    t.line([(12, 24.5), (228, 24.5)], LINE, 1)
    t.dot(12, 24.5, 1.2, GOLD)
    for cx, name, sub in [(75, "WIN", "Windows"), (168, "MAC", "macOS")]:
        t.rect([cx - 33, 35.5, cx + 33, 95.5], outline=LINE_STRONG, fill=INK2, r=9)
        t.text((cx, 58), name, 20, SILVER_BRIGHT, wght=700)
        t.text((cx, 81), sub, 10.5, SILVER_DIM, path=INTER)
        t.dot(cx, 42.5, 1, GOLD)
    t.line([(40, 108.5), (200, 108.5)], LINE, 1)  # дорожка курсора: сам курсор рисует прошивка
    return t.done()


# экраны меню (Fn+Ctrl+→ - меню, Fn+Enter - выбор, Fn+←/→ - навигация, Fn+Shift_R - домой)
# Адреса - карта F108 Pro (aula-spi_blocks.h), разметка - заводские картинки F108 по этим адресам. Курсоры поверх
# рисует прошивка (выводы картинок в прошивке S98): 59×2 (0x1cca74) под пунктами меню на y=112, x=38/144;
# 15×2 (0xe0a60) под эффектами на y=67/110, x=58/169; 15×2 (0x15f3ec) под связью на y=71/122, x=45/113/182;
# 20×2 (0x21bd00) под языком на y=108, x=65/158. Пункты стоят ровно над этими местами
EFFECT_SHORT = [
    "Выключить",
    "Статичный",
    "Нажатие",
    "Затухание",
    "Звёзды",
    "Дождь",
    "Разноцветный",
    "Дыхание",
    "Цикл",
    "Рябь",
    "Верт. радуга",
    "Гориз. радуга",
    "Вихрь радуги",
    "Взрывы",
    "Разряды",
    "Рябь 2",
    "Поток",
    "Волна",
    "Косая волна",
    "Курсирующий",
]  # studio/services/lighting.py EFFECTS, сокращенно


def menu_bg(title=None):
    t = Tile(240, 135, INK1)
    for y in range(135):
        k = min(abs(y - 70) / 70, 1) ** 1.6
        c = tuple(round(a + (b - a) * k) for a, b in zip(rgb(INK1), rgb(INK0)))
        t.d.rectangle(t.S([0, y, 240, y + 1]), fill=c)
    if title:
        t.text((12, 13), title, 12, SILVER_BRIGHT, anchor="lm", path=INTER)
        t.line([(12, 24.5), (228, 24.5)], LINE, 1)
        t.dot(12, 24.5, 1.2, GOLD)
    return t


def page_dots(t, n, i, y=127):
    for k in range(n):
        t.dot(
            120 + (k - (n - 1) / 2) * 9, y, 1.6 if k == i else 1.2, GOLD if k == i else LINE_STRONG
        )


def g_sun(t, cx, cy, r, c, width=1.2):
    t.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, c, width)
    for k in range(8):
        a = k * math.pi / 4
        t.line(
            [
                (cx + math.cos(a) * (r + 2.2), cy + math.sin(a) * (r + 2.2)),
                (cx + math.cos(a) * (r + 4.6), cy + math.sin(a) * (r + 4.6)),
            ],
            c,
            width,
        )


def g_chevrons(t, cx, cy, n, c, width=1.4):
    x0 = cx - (n - 1) * 3
    for k in range(n):
        x = x0 + k * 6
        t.line([(x - 2.5, cy - 5), (x + 2.5, cy), (x - 2.5, cy + 5)], c, width)


def g_speaker(t, cx, cy, c, waves=2):
    t.d.polygon(
        t.S(
            [
                cx - 9,
                cy - 3.5,
                cx - 5,
                cy - 3.5,
                cx - 1,
                cy - 7.5,
                cx - 1,
                cy + 7.5,
                cx - 5,
                cy + 3.5,
                cx - 9,
                cy + 3.5,
            ]
        ),
        outline=rgb(c),
        width=max(1, round(1.25 * SS)),
    )
    for k in range(waves):
        r = 4.5 + k * 4
        t.arc([cx - 1 - r, cy - r, cx - 1 + r, cy + r], -45, 45, c, 1.25)


def g_icon(t, kind, cx, cy, c):
    """Значки пунктов главного меню, ~24×24"""
    if kind == "connect":
        g_usb(t, cx - 6, cy, c)
        t.text((cx + 6, cy + 0.5), "BT", 8.5, c, wght=600)
    elif kind == "system":
        t.rect([cx - 10, cy - 8, cx + 10, cy + 5], outline=c, r=2)
        t.line([(cx, cy + 5), (cx, cy + 9)], c)
        t.line([(cx - 5, cy + 9.5), (cx + 5, cy + 9.5)], c)
    elif kind == "effect":
        for dx, dy, r in [(-3, -1, 7), (7, -7, 3.5), (7, 7, 2.5)]:
            x, y = cx + dx, cy + dy
            t.d.polygon(
                t.S(
                    [
                        x,
                        y - r,
                        x + r * 0.28,
                        y - r * 0.28,
                        x + r,
                        y,
                        x + r * 0.28,
                        y + r * 0.28,
                        x,
                        y + r,
                        x - r * 0.28,
                        y + r * 0.28,
                        x - r,
                        y,
                        x - r * 0.28,
                        y - r * 0.28,
                    ]
                ),
                fill=rgb(c),
            )
    elif kind == "colour":
        for dx, dy, col in [(-4, -3, "#e2877a"), (4, -3, "#8fd3b5"), (0, 4, "#8aa6e6")]:
            t.arc([cx + dx - 6, cy + dy - 6, cx + dx + 6, cy + dy + 6], 0, 360, col, 1.4)
    elif kind == "brightness":
        t.dot(cx, cy, 4.5, c)
        g_sun(t, cx, cy, 6, c)
    elif kind == "speed":
        t.arc([cx - 10, cy - 8, cx + 10, cy + 12], 180, 360, c, 1.4)
        t.line([(cx, cy + 2), (cx + 6, cy - 5)], GOLD, 1.6)
        t.dot(cx, cy + 2, 1.8, c)
    elif kind == "volume":
        g_speaker(t, cx + 2, cy, c)
    elif kind == "language":
        t.text((cx, cy + 0.5), "Аа", 14, c, path=INTER)


CONFIG_PAGES = [
    [("connect", "Связь"), ("system", "Система")],
    [("effect", "Эффект"), ("colour", "Цвет")],
    [("brightness", "Яркость"), ("speed", "Скорость")],
    [("volume", "Громкость"), ("language", "Язык")],
]


def config_menu(page):
    """Главное меню, 4 страницы по 2 пункта (F108 «Config Menu (English)» 0x2AF82E); курсор 59×2 на y=112"""
    t = menu_bg("Настройки")
    for cx, (kind, label) in zip((67.5, 173.5), CONFIG_PAGES[page]):
        t.rect([cx - 25, 36.5, cx + 25, 84.5], outline=LINE_STRONG, fill=INK2, r=12)
        t.dot(cx, 41.5, 0.9, GOLD)
        g_icon(t, kind, cx, 61, SILVER_BRIGHT)
        t.text((cx, 100), label, 10.5, SILVER, path=INTER)
    page_dots(t, 4, page)
    return t.done()


def effect_menu(page):
    """Выбор эффекта, 5 страниц по 4 (F108 «Effect (English)»): режимы 1…19 и «Выключить» последним"""
    t = menu_bg("Эффект")
    for k in range(4):
        n = page * 4 + k + 1
        mode = 0 if n == 20 else n
        cx, cy = (65.5, 176.5)[k % 2], (51.5, 94.5)[k // 2]
        t.rect([cx - 47, cy - 12, cx + 47, cy + 12], outline=LINE_STRONG, fill=INK2, r=12)
        if mode:
            t.text((cx - 38, cy + 0.5), str(mode), 8.5, GOLD, anchor="lm", wght=600)
        t.text(
            (cx + (4 if mode else 0), cy + 0.5),
            EFFECT_SHORT[mode],
            9.5 if len(EFFECT_SHORT[mode]) < 11 else 8.5,
            SILVER_BRIGHT if mode else SILVER_DIM,
            path=INTER,
        )
    page_dots(t, 5, page)
    return t.done()


COLOURS = [
    ("RGB", None),
    ("R", "#e0584c"),
    ("O", "#e8923f"),
    ("Y", "#e6cc4f"),
    ("G", "#55c06a"),
    ("C", "#4cc4d4"),
    ("B", "#4b72e0"),
    ("P", "#a464e0"),
    ("W", "#e6ebf7"),
]


def colour_menu():
    """Цвет подсветки, 9 кружков 5+4 (F108 «Colors (English)» 0x28FDEE). Курсор прошивки здесь не выяснен"""
    t = menu_bg("Цвет подсветки")
    for k, (name, col) in enumerate(COLOURS):
        cx, cy = (31, 76, 120, 165, 210)[k % 5], (54, 100)[k // 5]
        t.arc([cx - 15, cy - 15, cx + 15, cy + 15], 0, 360, LINE_STRONG, 1)
        if col:
            t.dot(cx, cy, 11.5, col)
        else:  # RGB: кольцо из 12 секторов радуги
            for s in range(12):
                r, g, b = colorsys.hsv_to_rgb(s / 12, 0.55, 0.9)
                t.d.pieslice(
                    t.S([cx - 11.5, cy - 11.5, cx + 11.5, cy + 11.5]),
                    s * 30 - 90,
                    s * 30 - 60,
                    fill=(round(r * 255), round(g * 255), round(b * 255)),
                )
            t.dot(cx, cy, 5.5, INK2)
    return t.done()


def connect_menu():
    """Тип связи, 3×2 (F108 «Conn Type (English)» 0x29FB0E); курсор 15×2 на y=71/122 под ячейками x=52/120/189"""
    t = menu_bg("Связь")
    for k, kind in enumerate(["usb", "24g", "bt1", "bt2", "bt3", "back"]):
        cx, cy = (52.5, 120.5, 189.5)[k % 3], (51.5, 101.5)[k // 3]
        t.rect([cx - 19, cy - 15.5, cx + 19, cy + 15.5], outline=LINE_STRONG, fill=INK2, r=8)
        c = SILVER_BRIGHT
        if kind == "usb":
            g_usb(t, cx, cy, c)
        elif kind == "24g":
            t.text((cx, cy + 0.5), "2.4G", 10, c, wght=600)
        elif kind == "back":
            t.arc([cx - 7, cy - 6, cx + 7, cy + 8], 270, 90 + 360, c, 1.4)
            t.line([(cx, cy - 6), (cx - 7, cy - 6)], c, 1.4)
            t.d.polygon(t.S([cx - 9, cy - 6, cx - 5, cy - 9.5, cx - 5, cy - 2.5]), fill=rgb(c))
        else:
            t.text((cx, cy + 0.5), kind.upper(), 11, c, wght=600)
    return t.done()


def volume_menu():
    """Громкость (F108 «Volume Page (English)» 0x2FE9CE, подтверждено фото). Значки «−» и «+» прошивка кладет сама
    при повороте колеса (кадры - см. VOL_FRAMES в main), поэтому на странице их нет: иначе рядом встают двойники"""
    t = menu_bg("Громкость")
    # полоса 46…96 - сплошной INK1: туда прошивка кладет кадры «−» (x≈41, y 62) и «+» (x≈162, y 57), ±строка и ±5 px
    for y in range(26, 135):
        k = 0 if 46 <= y <= 96 else min((46 - y if y < 46 else y - 96) / 40, 1) ** 1.3 * 0.85
        c = tuple(round(a + (b - a) * k) for a, b in zip(rgb(INK1), rgb(INK0)))
        t.d.rectangle(t.S([0, y, 240, y + 1]), fill=c)
    t.text((119, 72), "тише · громче", 9.5, SILVER_DIM, path=INTER)
    # эквалайзер внизу: неподвижный, но «звучащий»; пики - золотом
    base, n = 124, 34
    for i in range(n):
        x = 18 + i * 6.1
        v = (
            math.sin(i * 0.55) * 0.5
            + math.sin(i * 1.31 + 1.2) * 0.3
            + math.sin(i * 0.23 + 0.4) * 0.35
            + 1.15
        ) / 2.3
        h = 3 + v * 19
        top = base - h
        col = GOLD if v > 0.8 else GOLD_DIM if v > 0.62 else LINE_STRONG
        t.rect([x, top, x + 3, base], fill=col, r=1.2)
    t.line([(14, base + 2.5), (226, base + 2.5)], LINE, 1)
    for x, y, r, c in [
        (28, 36, 0.8, SILVER_FAINT),
        (205, 34, 1, GOLD),
        (150, 40, 0.6, SILVER_FAINT),
        (60, 41, 0.7, SILVER_DIM),
    ]:
        t.dot(x, y, r, c)
    return t.done()


def vol_frame(w, h, plus, waves):
    """Кадр анимации громкости на сплошном INK1 с полями ≥ 6 px: ошибка адреса на строку-другую или несколько
    пикселей только сдвинет значок, а не разорвет его"""
    t = Tile(w, h, INK1)
    cy = h / 2
    sx = 14 if plus else 11
    c = SILVER_BRIGHT
    t.d.polygon(
        t.S(
            [
                sx - 5,
                cy - 3,
                sx - 2,
                cy - 3,
                sx + 2,
                cy - 6.5,
                sx + 2,
                cy + 6.5,
                sx - 2,
                cy + 3,
                sx - 5,
                cy + 3,
            ]
        ),
        outline=rgb(c),
        width=max(1, round(1.2 * SS)),
    )
    for k in range(waves):
        r = 4 + k * 3.2
        t.arc(
            [sx + 2 - r, cy - r, sx + 2 + r, cy + r],
            -50,
            50,
            GOLD if k == waves - 1 else SILVER_DIM,
            1.2,
        )
    x = w - (11 if plus else 8)
    t.line([(x - 3.5, cy), (x + 3.5, cy)], GOLD, 1.6)
    if plus:
        t.line([(x, cy - 3.5), (x, cy + 3.5)], GOLD, 1.6)
    return t.done()


def language_menu():
    """Язык меню (F108 «Language (English)» 0x30E6EE); курсор 20×2 на y=108, x=65/158. Наши картинки русские в
    обоих наборах, поэтому смысл пункта - только какой набор адресов читает прошивка"""
    t = menu_bg("Язык")
    for cx, code, sub in [(75, "KO", "한국어"), (168, "EN", "English")]:
        t.rect([cx - 19, 48.5, cx + 19, 82.5], outline=LINE_STRONG, fill=INK2, r=8)
        t.text((cx, 66), code, 13, SILVER_BRIGHT, wght=600)
        t.text(
            (cx, 97),
            sub,
            10,
            SILVER_DIM,
            path="C:/Windows/Fonts/malgun.ttf" if code == "KO" else INTER,
        )
    return t.done()


def level_screen(kind, level, status_bg):
    """Яркость / скорость подсветки, уровень 0…5 (F108 «Brightness» 0x22C9E, «Speed» 0x81B5E по 6 кадров)
    Верх 99×28 совпадает с подписью T3/T4, которую прошивка S98 кладет в (0,0): так экран одинаков с ней и без нее"""
    t = Tile(240, 135, INK1)
    for y in range(135):  # тот же градиент и шкала, что у фона экрана статуса
        k = min(abs(y - 83) / 60, 1) ** 1.6
        c = tuple(round(a + (b - a) * k) for a, b in zip(rgb(INK1), rgb(INK0)))
        t.d.rectangle(t.S([0, y, 240, y + 1]), fill=c)
    for x in range(10, 240, 20):
        t.line([(x, 0), (x, 2 if x % 40 else 3.5)], LINE_STRONG, 1)
    if kind == "brightness":
        g_sun(t, 22, 67, 3, SILVER_DIM)
        t.dot(218, 67, 4.5, GOLD)
        g_sun(t, 218, 67, 6, GOLD)
    else:
        g_chevrons(t, 22, 67, 1, SILVER_DIM)
        g_chevrons(t, 218, 67, 3, GOLD)
    t.rect([40.5, 59.5, 197.5, 74.5], outline=LINE_STRONG, fill=INK2, r=7.5)
    for k in range(5):
        x0 = 44 + k * 30.2
        if k < level:
            t.rect([x0, 63, x0 + 27, 71], fill=GOLD if k == level - 1 else GOLD_DIM, r=3)
    t.text((119, 94), f"{level * 20}%" if level else "выкл", 13, SILVER_BRIGHT, wght=600)
    img = t.done()
    img.paste(
        caption("Яркость" if kind == "brightness" else "Скорость", status_bg.crop((0, 0, 99, 28))),
        (0, 0),
    )
    return img


def menu_tiles():
    """Все экраны меню: {адрес: картинка}. В набор попадают все, кроме MENUS_OFF"""
    sb = status_background()
    out = {}
    for i in range(6):
        out[0x22C9E + i * 0xFD20] = level_screen("brightness", i, sb)
        out[0x81B5E + i * 0xFD20] = level_screen("speed", i, sb)
    for i in range(5):
        out[0x240C4E + i * 0xFD20] = effect_menu(i)
    for i in range(4):
        out[0x2AF82E + i * 0xFD20] = config_menu(i)
    out[0x28FDEE] = colour_menu()
    out[0x29FB0E] = connect_menu()
    out[0x2FE9CE] = volume_menu()
    out[0x30E6EE] = language_menu()
    return out


# Фото со служебными подписями подтвердило только выбор ОС 0x2EECAE (адрес F108). Остальные адреса - та же карта F108:
# заводская графика F108 по ним ложится без сдвига. Экран, который на фото окажется сдвинутым, - сюда (вернется
# служебная заливка с адресами), адрес пересчитать по подписи на снимке (см. docs/PROTOCOL.md) и поправить в menu_tiles
MENUS_OFF = set()


def lock(on, bg):
    t = Tile(29, 28, bg)
    t.rect(
        [1.5, 1.5, 27.5, 26.5], outline=GOLD if on else LINE_STRONG, fill=INK3 if on else None, r=6
    )
    c = SILVER_BRIGHT if on else SILVER_FAINT
    t.rect([8.5, 12.5, 20.5, 21.5], outline=c, r=1.8)
    if on:
        t.arc([10.6, 6, 18.4, 17], 180, 360, c)
    else:  # дужка открыта
        t.arc([10.6, 4.5, 18.4, 15.5], 180, 300, c)
    t.dot(14.5, 17, 1.1, c)
    return t.done()


def caption(text, bg=INK1):
    t = Tile(99, 28, bg)
    t.line([(4, 22.5), (95, 22.5)], LINE_STRONG, 1)
    t.dot(4, 22.5, 1.2, GOLD)
    t.text((6, 12), text, 12, SILVER_BRIGHT, anchor="lm", path=INTER)
    return t.done()


def speaker(w, h, plus, frame, bg=INK1):
    t = Tile(w, h, bg)
    s = h / 29
    c = SILVER_BRIGHT if frame else SILVER_DIM
    cy = h / 2
    t.d.polygon(
        t.S(
            [
                3 * s,
                cy - 4 * s,
                7 * s,
                cy - 4 * s,
                12 * s,
                cy - 9 * s,
                12 * s,
                cy + 9 * s,
                7 * s,
                cy + 4 * s,
                3 * s,
                cy + 4 * s,
            ]
        ),
        outline=rgb(c),
        width=max(1, round(1.25 * SS)),
    )
    for i in range(2 if frame else 1):
        r = (6 + i * 5) * s
        t.arc([12 * s - r, cy - r, 12 * s + r, cy + r], -45, 45, GOLD if frame else c)
    x = w - 9 * s
    t.line([(x - 4 * s, cy), (x + 4 * s, cy)], GOLD if frame else c, 1.6)
    if plus:
        t.line([(x, cy - 4 * s), (x, cy + 4 * s)], GOLD if frame else c, 1.6)
    return t.done()


def linking(kind, frame):
    """240×88, верх экрана при поиске: kind 'bt' | '24g', frame 0..2 - расходящиеся дуги"""
    t = Tile(240, 88, INK1)
    cx, cy = 120, 36
    t.dot(cx, cy, 15, INK3)
    t.arc([cx - 15, cy - 15, cx + 15, cy + 15], 0, 360, LINE_STRONG, 1)
    if kind == "bt":
        pts = [
            (cx - 5, cy - 5),
            (cx + 5, cy + 5),
            (cx, cy + 10),
            (cx, cy - 10),
            (cx + 5, cy - 5),
            (cx - 5, cy + 5),
        ]
        t.line(pts, SILVER_BRIGHT, 1.6)
    else:
        g_dongle(t, cx, cy + 1, SILVER_BRIGHT)
    for i in range(3):
        r = 20 + i * 7
        on = i <= frame
        col = GOLD if i == frame else (GOLD_DIM if on else LINE)
        t.arc([cx - r, cy - r, cx + r, cy + r], 200, 340, col, 1.4)
        t.arc([cx - r, cy - r, cx + r, cy + r], 20, 160, col, 1.4)
    t.text(
        (cx, 79), "Bluetooth · поиск" if kind == "bt" else "2.4G · поиск", 10, SILVER, path=INTER
    )
    return t.done()


def service_fill():
    """Неизвестные участки: темный фон, тусклый адрес каждые 32 строки"""
    rows = -(-SIZE // 480)
    rows += -rows % 32
    img = Image.new("RGB", (240, rows), rgb(INK0))
    d = ImageDraw.Draw(img)
    f = font(11)
    for r in range(0, rows, 32):
        d.text((6, r + 10), f"{r * 480:06X}", font=f, fill=rgb("#273049"))
    return bytearray(rgb565(img)[:SIZE])


def main():
    buf = service_fill()
    regions = {
        int(p["addr"], 16): p
        for p in json.load(open(ROOT / "tools" / "data" / "diag_regions.json", encoding="utf-8"))
    }
    bg = status_background()

    def crop(x, y, w, h):
        return bg.crop((x, y, x + w, y + h))

    tiles = {0x0: bg}
    # батарея B1..B6 = уровни 0..5, B7 = зарядка (S98: события 0x10..0x15 и 0x0E)
    for i, a in enumerate([0xFD20, 0x1020C, 0x106F8, 0x10BE4, 0x110D0, 0x115BC]):
        tiles[a] = battery(i, bg=crop(197, 6, 35, 18))
    tiles[0x1F4F8] = battery(0, charging=True, bg=crop(197, 6, 35, 18))
    # тип связи (40,100): события 9/10/11 = USB / 2.4G / BT, номер 1→BT1, 2→BT2, 0→BT3
    cb = crop(40, 100, 94, 28)
    for a, act, n in [
        (0x1AA98, "usb", 1),
        (0x1BF28, "usb", 2),
        (0x1D3B8, "usb", 3),
        (0x16CE8, "24g", 1),
        (0x18178, "24g", 2),
        (0x19608, "24g", 3),
        (0x11AA8, "bt", 1),
        (0x12F38, "bt", 2),
        (0x143C8, "bt", 3),
    ]:
        tiles[a] = connection(act, n, cb)
    # нижний ряд: K (8) - ОС, L (138) - блокировка Win, M (171) - Caps, N (204) - Num
    for a, name in [(0x2199C, "WIN"), (0x21344, "MAC"), (0x20CEC, "iOS"), (0x20694, "AND")]:
        tiles[a] = os_badge(name, crop(8, 100, 29, 28))
    # экран выбора ОС (Fn-сочетание Win/Mac): 0x2EECAE - как «OS Type Selector (English)» в карте F108 Pro
    # Подтверждено фото экрана при переключении: служебные подписи 2EE000…2FD000 с x≈65, первая у верхнего края -
    # ровно картинка с 0x2EECAE. (0x260870 из веток меню S98 оказался не тем: экраны меню у Lunacy - как у F108.)
    tiles[0x2EECAE] = os_selector()
    # экраны меню F108 (кроме MENUS_OFF): пишутся первыми, значки S98 при пересечении поверх - у Brightness 0x22C9E
    # первые 3 пикселя заняты концом L2 0x2264c, у Effect 0x240C4E первая строка - концом подписи T4 0x23f888
    menus = {a: im for a, im in menu_tiles().items() if a not in MENUS_OFF}
    tiles.update(menus)
    tiles[0x21FF4] = lock(False, crop(138, 100, 29, 28))
    tiles[0x2264C] = lock(True, crop(138, 100, 29, 28))
    tiles[0x1E848] = badge("A", False, crop(171, 100, 29, 28), 13)
    tiles[0x1EEA0] = badge("A", True, crop(171, 100, 29, 28), 13)
    tiles[0x1F9E4] = badge("1", False, crop(204, 100, 29, 28), 13)
    tiles[0x2003C] = badge("1", True, crop(204, 100, 29, 28), 13)
    # подписи регулировки подсветки 99×28 в (0,0): T1/T2 - корейский набор AULA, T3/T4 - английский
    for a, s in [
        (0x23B790, "Яркость"),
        (0x23CD38, "Скорость"),
        (0x23E2E0, "Яркость"),
        (0x23F888, "Скорость"),
    ]:
        tiles[a] = caption(s, crop(0, 0, 99, 28))
    # громкость: кадры анимации колеса. Lunacy читает иначе, чем S98 (диагностика 2026-10-19,
    # видео владельца): «+» - кадры 49×29 подряд, найдены 0x324B48 и 0x325662 (±строка), «−» - 35×19/20 с 0x326156
    # (адрес S98) и следующий. Вся область - сплошной фон, кадры «+» с 0x32402E (на кадр раньше) и с полями
    VOL_FILL = (0x323000, 0x326C00)
    tiles[VOL_FILL[0]] = Image.new("RGB", (1, (VOL_FILL[1] - VOL_FILL[0]) // 2), rgb(INK1))
    for k, a in enumerate((0x32402E, 0x324B48, 0x325662)):
        tiles[a] = vol_frame(
            49, 28, True, k + 1
        )  # 28 строк: кадр 0x325662 не заходит на «−» с 0x326156
    tiles[0x326156] = vol_frame(35, 19, False, 2)
    tiles[0x326688] = vol_frame(
        35, 20, False, 1
    )  # 35×20 с полями: годится и для шага 1330, и для 1400 (0x3266CE)
    # поиск: 3 кадра BT, 3 кадра 2.4G (F108: «BT Linking Animation», «WiFi Linking Animation»)
    for i, a in enumerate([0x17EE68, 0x189368, 0x193868]):
        tiles[a] = linking("bt", i)
    for i, a in enumerate([0x1ADA88, 0x1B7F88, 0x1C2488]):
        tiles[a] = linking("24g", i)
    # линии-курсоры: золото
    for a, (w, h) in {
        0xE0A60: (15, 2),
        0x15F3EC: (15, 2),
        0x1CCA74: (59, 2),
        0x21BD00: (20, 2),
    }.items():
        tiles[a] = Image.new("RGB", (w, h), rgb(GOLD))

    written = []
    for a in sorted(tiles, key=lambda a: (a not in menus, a)):
        data = rgb565(tiles[a])
        if a in regions:
            p = regions[a]
            assert tiles[a].size == (p["w"], p["h"]), (hex(a), tiles[a].size, p)
        buf[a : a + len(data)] = data
        written.append((a, tiles[a].size))
    # C1 (0x913c) лежит внутри фона: проверяем, что его байты - однотонная полоса фона
    c1 = np.frombuffer(bytes(buf[0x913C : 0x913C + 94 * 28 * 2]), "<u2")
    assert len(set(c1.tolist())) == 1, "полоса C1 в фоне не однотонная"

    out = ROOT / "studio" / "assets" / "graphics"
    prev = out / "preview"
    prev.mkdir(parents=True, exist_ok=True)
    (out / "pack.bin.gz").write_bytes(
        gzip.compress(bytes(buf), 9, mtime=0)
    )  # 7,4 МБ почти пустого фона → ~100 КБ
    # живой экран: те же первые 16 блоков, только фон с подписями
    live_bg = status_background(live=True)
    head = bytearray(buf[: LIVE_BLOCKS * 4096])
    head[: 240 * 135 * 2] = rgb565(live_bg)
    c1 = np.frombuffer(bytes(head[0x913C : 0x913C + 94 * 28 * 2]), "<u2")
    assert len(set(c1.tolist())) == 1, "полоса C1 в фоне живого экрана не однотонная"
    assert head[240 * 135 * 2 :] == buf[240 * 135 * 2 : LIVE_BLOCKS * 4096]
    (out / "live_head.bin.gz").write_bytes(gzip.compress(bytes(head), 9, mtime=0))
    live_bg.resize((960, 540), Image.NEAREST).save(prev / "_live.png")
    for a, im in tiles.items():
        im.resize((im.width * 4, im.height * 4), Image.NEAREST).save(prev / f"{a:06x}.png")
    print(f"{len(written)} ресурсов, {len(buf) // 4096} блоков")


def menus_preview(dst):
    """Лист всех экранов меню (и неподтвержденных) с адресами: python -I tools/build_pack.py --menus out.png"""
    tiles = menu_tiles()
    W, H = 240 * 2 + 8, 135 * 2 + 20
    sheet = Image.new("RGB", (W * 4, H * -(-len(tiles) // 4)), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for k, a in enumerate(sorted(tiles)):
        x, y = (k % 4) * W + 4, (k // 4) * H + 16
        sheet.paste(tiles[a].resize((480, 270), Image.NEAREST), (x, y))
        d.text(
            (x, y - 13),
            f"{a:06X}" + ("  (выключен)" if a in MENUS_OFF else ""),
            fill=(220, 220, 220),
        )
    sheet.save(dst)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--menus":
        menus_preview(sys.argv[2])
    else:
        main()
