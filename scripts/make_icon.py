"""Generate the Vnipaste app icon (PNG + multi-size ICO).

Usage: python scripts/make_icon.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SCALE = 4
SIZE = 1024 * SCALE


def rounded_linear_gradient(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    top = (30, 38, 54)
    bottom = (10, 13, 20)
    gradient = Image.new("RGBA", (1, size))
    for y in range(size):
        t = y / max(1, size - 1)
        gradient.putpixel(
            (0, y),
            (
                round(top[0] + (bottom[0] - top[0]) * t),
                round(top[1] + (bottom[1] - top[1]) * t),
                round(top[2] + (bottom[2] - top[2]) * t),
                255,
            ),
        )
    gradient = gradient.resize((size, size))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=218 * SCALE, fill=255)
    image.paste(gradient, (0, 0), mask)
    return image


def corner_brackets(draw: ImageDraw.ImageDraw, left: int, top: int, right: int, bottom: int) -> None:
    width = 46 * SCALE
    arm = 120 * SCALE
    radius = width // 2
    color = (244, 246, 250, 255)
    # Top-left, top-right, bottom-left, bottom-right.
    for x, y, dx, dy in (
        (left, top, 1, 1),
        (right, top, -1, 1),
        (left, bottom, 1, -1),
        (right, bottom, -1, -1),
    ):
        draw.rounded_rectangle(
            [min(x, x + dx * arm), min(y, y + dy * width), max(x, x + dx * arm), max(y, y + dy * width)],
            radius=radius,
            fill=color,
        )
        draw.rounded_rectangle(
            [min(x, x + dx * width), min(y, y + dy * arm), max(x, x + dx * width), max(y, y + dy * arm)],
            radius=radius,
            fill=color,
        )


def build() -> None:
    image = rounded_linear_gradient(SIZE)
    draw = ImageDraw.Draw(image)

    # Subtle inner border.
    draw.rounded_rectangle(
        [6 * SCALE, 6 * SCALE, SIZE - 6 * SCALE, SIZE - 6 * SCALE],
        radius=212 * SCALE,
        outline=(255, 255, 255, 26),
        width=3 * SCALE,
    )

    # Selection frame.
    corner_brackets(draw, 238 * SCALE, 238 * SCALE, 786 * SCALE, 786 * SCALE)

    # Red record dot.
    cx, cy, radius = 512 * SCALE, 512 * SCALE, 128 * SCALE
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(255, 77, 79, 255))

    image = image.resize((1024, 1024), Image.LANCZOS)
    ASSETS.mkdir(parents=True, exist_ok=True)
    image.save(ASSETS / "vnipaste.png")
    image.save(
        ASSETS / "vnipaste.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Wrote {ASSETS / 'vnipaste.png'} and {ASSETS / 'vnipaste.ico'}")


if __name__ == "__main__":
    build()
