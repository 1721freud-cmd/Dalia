#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Draws Dalia's logo (a dahlia seen from above) and writes every image made from
it: the .exe's icon and the tray's two states.

    python scripts/build_logo.py
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
LOADER_ICON = ROOT / "vendor" / "PenguLoader-1.1.6" / "loader" / "Resources" / "icon_dalia.png"

DRAWN = 2048
# Each ring of petals, from the outside in: count, reach, width, turn
# (reach and width are parts of the image's half)
RINGS = [(12, 0.98, 0.25, 0.0), (12, 0.76, 0.21, 0.5), (8, 0.54, 0.20, 0.0), (6, 0.34, 0.17, 0.5)]
SMALL_RINGS = [(8, 1.0, 0.36, 0.0), (8, 0.62, 0.26, 0.5)]
READY = [(142, 28, 92), (196, 48, 120), (232, 92, 154), (250, 156, 192)]
STARTING = [(84, 88, 102), (112, 117, 132), (146, 151, 166), (182, 187, 200)]
READY_HEART, STARTING_HEART = (255, 205, 96), (214, 217, 226)


def _petal(angle, reach, width):
    """A pointed petal from the center, *reach* long and *width* wide each side"""
    half = DRAWN / 2
    steps = 40
    sides = ([], [])
    for i in range(steps + 1):
        t = i / steps
        spread = width * (math.sin(math.pi * t ** 1.35) ** 0.8 if 0 < t < 1 else 0)
        for side, sign in zip(sides, (1, -1)):
            x, y = t * reach, sign * spread
            side.append((half + half * (x * math.cos(angle) - y * math.sin(angle)),
                         half + half * (x * math.sin(angle) + y * math.cos(angle))))
    return sides[0] + sides[1][::-1]


def _petals(ring):
    count, reach, width, turn = ring
    for i in range(count):
        yield _petal(2 * math.pi * (i + turn) / count - math.pi / 2, reach, width)


def _circle(draw, radius, fill):
    half = DRAWN / 2
    draw.ellipse([half * (1 - radius), half * (1 - radius), half * (1 + radius), half * (1 + radius)], fill=fill)


def logo(size, colors=READY, heart=READY_HEART):
    """The logo at *size*: fewer, wider petals when small"""
    small = size <= 32
    rings = SMALL_RINGS if small else RINGS
    shades = [colors[1], colors[3]] if small else colors
    image = Image.new("RGBA", (DRAWN, DRAWN), (*colors[0], 0))
    draw = ImageDraw.Draw(image)
    for ring, shade in zip(rings, shades):
        edge = tuple(round(c * 0.72) for c in shade)
        for petal in _petals(ring):
            draw.polygon(petal, fill=shade)
            draw.line(petal + petal[:1], fill=edge, width=0 if small else 14, joint="curve")
    _circle(draw, 0.24 if small else 0.13, heart)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main():
    sizes = [256, 128, 64, 48, 32, 24, 16]
    images = [logo(size) for size in sizes]
    for icon in (ASSETS / "icon.ico", LOADER_ICON.with_name("icon.ico")):
        images[0].save(icon, sizes=[(s, s) for s in sizes], append_images=images[1:])
    logo(300).save(ASSETS / "icon.png")
    logo(256).save(ASSETS / "tray_ready.png")
    logo(256, STARTING, STARTING_HEART).save(ASSETS / "tray_starting.png")
    logo(64).save(LOADER_ICON)


if __name__ == "__main__":
    main()
