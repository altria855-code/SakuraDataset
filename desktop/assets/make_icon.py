# -*- coding: utf-8 -*-
"""Generate the Sakura Dataset app icon (PNG + multi-size ICO)."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SIZE = 1024
SS = 2
W = SIZE * SS


def lerp(a: int, b: int, t: float) -> int:
    return round(a + (b - a) * t)


def rounded_mask(radius: int) -> Image.Image:
    mask = Image.new("L", (W, W), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, W - 1, W - 1), radius=radius, fill=255)
    return mask


def main() -> None:
    # Pink gradient rounded-square background.
    background = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    pixels = background.load()
    for y in range(W):
        t = y / max(1, W - 1)
        for x in range(W):
            u = (x / W * 0.35 + t * 0.65)
            pixels[x, y] = (
                lerp(255, 232, u),
                lerp(214, 106, u),
                lerp(232, 154, u),
                255,
            )
    mask = rounded_mask(220 * SS)
    canvas = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    canvas.paste(background, (0, 0), mask)

    draw = ImageDraw.Draw(canvas, "RGBA")
    # Soft inner highlight.
    draw.rounded_rectangle(
        (18 * SS, 18 * SS, W - 18 * SS, W - 18 * SS),
        radius=210 * SS,
        outline=(255, 255, 255, 70),
        width=3 * SS,
    )

    cx, cy = W // 2, int(W * 0.39)
    petal_rx, petal_ry = 112 * SS, 190 * SS
    petal_cy = cy - 172 * SS
    for index in range(5):
        petal = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        pd = ImageDraw.Draw(petal)
        pd.ellipse(
            (cx - petal_rx, petal_cy - petal_ry, cx + petal_rx, petal_cy + petal_ry),
            fill=(255, 246, 250, 248),
            outline=(255, 255, 255, 220),
            width=7 * SS,
        )
        # Inner blush.
        pd.ellipse(
            (cx - petal_rx * 0.55, petal_cy - petal_ry * 0.62, cx + petal_rx * 0.55, petal_cy + petal_ry * 0.42),
            fill=(255, 218, 232, 95),
        )
        petal = petal.rotate(index * 72, center=(cx, cy), resample=Image.Resampling.BICUBIC)
        canvas.alpha_composite(petal)

    # Golden stamens.
    draw = ImageDraw.Draw(canvas, "RGBA")
    for index in range(5):
        angle = math.radians(-90 + index * 72)
        sx = cx + math.cos(angle) * 96 * SS
        sy = cy + math.sin(angle) * 96 * SS
        draw.ellipse((sx - 13 * SS, sy - 13 * SS, sx + 13 * SS, sy + 13 * SS), fill=(255, 205, 95, 235))

    # Flower center.
    draw.ellipse((cx - 78 * SS, cy - 78 * SS, cx + 78 * SS, cy + 78 * SS), fill=(247, 184, 77, 255))
    draw.ellipse((cx - 45 * SS, cy - 45 * SS, cx + 45 * SS, cy + 45 * SS), fill=(255, 224, 143, 255))

    # Small audio waveform at the bottom.
    base_y = 820 * SS
    heights = [50, 92, 146, 210, 146, 92, 50]
    widths = 26 * SS
    gap = 28 * SS
    total = len(heights) * widths + (len(heights) - 1) * gap
    start_x = (W - total) // 2
    for index, height in enumerate(heights):
        x0 = start_x + index * (widths + gap)
        y0 = base_y - height * SS
        draw.rounded_rectangle(
            (x0, y0, x0 + widths, base_y),
            radius=widths // 2,
            fill=(255, 255, 255, 205),
        )

    # Faint sparkles.
    for sx, sy, r in ((170, 185, 7), (855, 235, 5), (205, 690, 4), (820, 640, 6)):
        draw.ellipse((sx * SS - r * SS, sy * SS - r * SS, sx * SS + r * SS, sy * SS + r * SS), fill=(255, 255, 255, 120))

    icon = canvas.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    icon.save(HERE / "icon.png", "PNG")
    icon.resize((256, 256), Image.Resampling.LANCZOS).save(HERE / "icon-256.png", "PNG")
    icon.save(HERE / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", HERE / "icon.png", HERE / "icon.ico")


if __name__ == "__main__":
    main()
