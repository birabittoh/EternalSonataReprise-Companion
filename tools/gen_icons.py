#!/usr/bin/env python3
"""Draws the pack and brand icons: a gold moon over a few piano keys on night blue.

Original artwork only. Usage: python tools/gen_icons.py (needs Pillow).
Writes pack/icon-512.png and brand/icons/*.png.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
NIGHT_TOP = (22, 28, 74)
NIGHT_BOT = (9, 11, 32)
GOLD = (233, 188, 92)
GOLD_SOFT = (255, 226, 150)
IVORY = (246, 240, 225)
EBONY = (18, 20, 40)
S = 1024  # supersampled canvas


def background(size):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        t = y / (size - 1)
        row = tuple(int(NIGHT_TOP[i] + (NIGHT_BOT[i] - NIGHT_TOP[i]) * t) for i in range(3))
        for x in range(size):
            px[x, y] = row
    return img


def artwork(scale):
    """Transparent layer; `scale` shrinks the motif toward the centre (maskable)."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def sc(v):
        return S / 2 + (v - S / 2) * scale

    # Crescent moon with a soft halo.
    cx, cy, r = sc(512), sc(360), 150 * scale
    halo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse([cx - r * 1.7, cy - r * 1.7, cx + r * 1.7, cy + r * 1.7],
                                 fill=GOLD + (90,))
    halo = halo.filter(ImageFilter.GaussianBlur(60 * scale))
    layer.alpha_composite(halo)
    moon = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(moon)
    md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    md.ellipse([cx - r * 0.55, cy - r * 1.1, cx + r * 1.45, cy + r * 0.9], fill=0)
    layer.paste(Image.new("RGBA", (S, S), GOLD + (255,)), (0, 0), moon)

    # Keys: five ivory keys with two ebony keys between them.
    kw, kh, gap = 110 * scale, 270 * scale, 14 * scale
    total = 5 * kw + 4 * gap
    x0, y0 = sc(512) - total / 2, sc(600)
    for i in range(5):
        x = x0 + i * (kw + gap)
        d.rounded_rectangle([x, y0, x + kw, y0 + kh], radius=18 * scale, fill=IVORY)
    for i in (0, 1, 3):
        x = x0 + (i + 1) * (kw + gap) - gap / 2 - 36 * scale
        d.rounded_rectangle([x, y0 - 6 * scale, x + 72 * scale, y0 + kh * 0.58],
                            radius=12 * scale, fill=EBONY)
    # A thin gold rule above the keys, like a stave line.
    d.rounded_rectangle([x0, y0 - 40 * scale, x0 + total, y0 - 30 * scale],
                        radius=5 * scale, fill=GOLD_SOFT)
    return layer


def make(size, maskable):
    bg = background(S).convert("RGBA")
    bg.alpha_composite(artwork(0.78 if maskable else 1.0))
    if not maskable:
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=S // 5, fill=255)
        bg.putalpha(mask)
    return bg.resize((size, size), Image.LANCZOS)


def main():
    (ROOT / "brand" / "icons").mkdir(parents=True, exist_ok=True)
    make(512, False).save(ROOT / "pack" / "icon-512.png", optimize=True)
    for size in (192, 512):
        make(size, False).save(ROOT / "brand" / "icons" / f"icon-{size}.png", optimize=True)
        make(size, True).save(ROOT / "brand" / "icons" / f"icon-maskable-{size}.png", optimize=True)
    make(180, True).convert("RGB").save(ROOT / "brand" / "icons" / "apple-touch-icon.png", optimize=True)
    make(32, False).save(ROOT / "brand" / "icons" / "favicon-32.png", optimize=True)


if __name__ == "__main__":
    main()
