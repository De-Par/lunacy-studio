"""Декодирование на macOS в непрозрачный BGRA, совместимый с результатом GDI+"""

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ..images import W, H, Frames


def load(path, fit="cover", max_frames=None):
    if fit not in ("cover", "contain", "stretch"):
        raise ValueError("fit: cover, contain или stretch")
    frames = Frames()
    with Image.open(path) as source:
        frames.total = getattr(source, "n_frames", 1)
        for index in range(min(frames.total, max_frames or frames.total)):
            source.seek(index)
            frame = ImageOps.exif_transpose(source).convert("RGBA")
            if fit == "cover":
                frame = ImageOps.fit(frame, (W, H), Image.Resampling.LANCZOS)
            elif fit == "contain":
                frame.thumbnail((W, H), Image.Resampling.LANCZOS)
            else:
                frame = frame.resize((W, H), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
            canvas.alpha_composite(frame, ((W - frame.width) // 2, (H - frame.height) // 2))
            frames.append(
                (canvas.tobytes("raw", "BGRA"), max(20, int(source.info.get("duration", 100))))
            )
    return frames


def labeled_pattern():
    image = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(image)
    colors = (0xC00000, 0x00A000, 0x0000C0, 0x808000, 0x008080, 0x800080, 0x404040, 0xA05000)
    font = ImageFont.load_default(size=26)
    for index, color in enumerate(colors):
        draw.rectangle((index * 30, 0, index * 30 + 29, H - 1), fill=f"#{color:06x}")
        draw.text((index * 30 + 6, 50), str(index), font=font, fill="white")
    draw.rectangle((0, 0, W - 1, 1), fill="white")
    draw.rectangle((0, H - 2, W - 1, H - 1), fill="red")
    return image.convert("RGBA").tobytes("raw", "BGRA")
