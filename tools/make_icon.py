"""Genera assets/phototext.ico (marco de captura sobre una hoja de texto)."""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "phototext.ico"
SIZE = 256
BG = (77, 163, 255, 255)
DARK = (27, 31, 36, 255)
LIGHT = (255, 255, 255, 255)


def _bar(d: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, thick: float) -> None:
    box = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    d.rounded_rectangle(box, radius=thick / 2, fill=DARK)


def draw(size: int = SIZE) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256

    d.rounded_rectangle([8 * s, 8 * s, 248 * s, 248 * s], radius=52 * s, fill=BG)

    # Hoja con lineas de texto
    d.rounded_rectangle([62 * s, 54 * s, 194 * s, 202 * s], radius=14 * s, fill=LIGHT)
    for i, width in enumerate((92, 76, 92, 60)):
        y = 88 + i * 28
        d.rounded_rectangle(
            [82 * s, y * s, (82 + width) * s, (y + 12) * s], radius=6 * s, fill=DARK
        )

    # Esquinas del marco de captura
    arm, thick = 46 * s, 14 * s
    for cx, cy, dx, dy in ((30, 30, 1, 1), (226, 30, -1, 1), (30, 226, 1, -1), (226, 226, -1, -1)):
        x, y = cx * s, cy * s
        _bar(d, x, y, x + dx * arm, y + dy * thick, thick)  # brazo horizontal
        _bar(d, x, y, x + dx * thick, y + dy * arm, thick)  # brazo vertical
    return img


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    base = draw()
    base.save(OUT, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print(f"Icono generado: {OUT}")


if __name__ == "__main__":
    main()
