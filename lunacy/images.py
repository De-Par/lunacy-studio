"""Общие преобразования RGB565 и PNG и декодирование кадров экрана 240×135"""

import struct
import sys
import zlib

W, H = 240, 135


class Frames(list):
    """Кадры в формате BGRA с задержкой и исходным числом кадров в поле total"""

    total = 0


def load(path, fit="cover", max_frames=None):
    if sys.platform == "win32":
        from .image_backends.windows import load as decode
    else:
        from .image_backends.pillow import load as decode
    return decode(path, fit, max_frames)


def labeled_pattern():
    if sys.platform == "win32":
        from .image_backends.windows import labeled_pattern as draw
    else:
        from .image_backends.pillow import labeled_pattern as draw
    return draw()


def rgb565(bgra: bytes, big_endian=False) -> bytes:
    out = bytearray(W * H * 2)
    fmt = ">H" if big_endian else "<H"
    for i in range(W * H):
        b, g, r = bgra[i * 4], bgra[i * 4 + 1], bgra[i * 4 + 2]
        struct.pack_into(fmt, out, i * 2, ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3))
    return bytes(out)


def bgra_from_rgb565(data: bytes, w=W, h=H) -> bytes:
    """RGB565 LE → BGRA (для миниатюры кадра, собранного редактором в браузере)"""
    out = bytearray(w * h * 4)
    for i, (v,) in enumerate(struct.iter_unpack("<H", data[: w * h * 2])):
        r, g, b = v >> 11, (v >> 5) & 63, v & 31
        out[i * 4 : i * 4 + 4] = bytes(
            ((b << 3) | (b >> 2), (g << 2) | (g >> 4), (r << 3) | (r >> 2), 255)
        )
    return bytes(out)


def png(bgra: bytes, w=W, h=H) -> bytes:
    """PNG (RGB, 8 бит) из BGRA без зависимостей: zlib и crc32 из stdlib"""
    rows = bytearray()
    for y in range(h):
        line = bytearray(bgra[y * w * 4 : (y + 1) * w * 4])
        rgb = bytearray(w * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
        rows += b"\0" + rgb  # фильтр 0 у каждой строки

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(rows), 6))
        + chunk(b"IEND", b"")
    )


def test_pattern() -> bytes:
    """BGRA: 4 вертикальные полосы R, G, B, белый; белый квадрат 20x20 в левом верхнем углу
    (ориентация), черная полоса снизу 15 px (обрезка по высоте)"""
    px = bytearray(W * H * 4)
    bars = [(0, 0, 255), (0, 255, 0), (255, 0, 0), (255, 255, 255)]  # Порядок каналов BGR
    for y in range(H):
        for x in range(W):
            c = bars[x * 4 // W]
            if x < 20 and y < 20:
                c = (255, 255, 255)
            elif x < 24 and y < 24:
                c = (0, 0, 0)
            if y >= H - 15:
                c = (0, 0, 0)
            px[(y * W + x) * 4 : (y * W + x) * 4 + 4] = bytes((*c, 255))
    return bytes(px)
