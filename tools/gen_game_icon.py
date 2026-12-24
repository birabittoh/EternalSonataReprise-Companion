#!/usr/bin/env python3
"""Writes the app's icons from the game's own title icon (XEX resource) to brand/game-icons/.

That folder is gitignored: game art is copyrighted and must never be committed. The committed
icons are the original ones of gen_icons.py; a private deploy copies these over them.

Usage: python tools/gen_game_icon.py path/to/default.xex  (needs Pillow and the
game repo's scripts/gen-icon.py next to this repo).
"""
import importlib
import io
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "EternalSonataReprise" / "scripts"))
extract = importlib.import_module("gen-icon").extract_icon_png

BG = (11, 14, 38)  # brand background_color #0b0e26


def render(src, size, maskable=False):
    if not maskable:
        return src.resize((size, size), Image.LANCZOS)
    canvas = Image.new("RGB", (size, size), BG)
    inner = int(size * 0.8)
    canvas.paste(src.resize((inner, inner), Image.LANCZOS), ((size - inner) // 2,) * 2)
    return canvas


def main(xex):
    src = Image.open(io.BytesIO(extract(xex))).convert("RGB")
    out = ROOT / "brand" / "game-icons"
    out.mkdir(exist_ok=True)
    for name, size, mask in [("icon-192.png", 192, False), ("icon-512.png", 512, False),
                             ("icon-maskable-192.png", 192, True), ("icon-maskable-512.png", 512, True),
                             ("apple-touch-icon.png", 180, False), ("favicon-32.png", 32, False)]:
        render(src, size, mask).save(out / name)
    render(src, 512).save(out / "pack-icon-512.png")


if __name__ == "__main__":
    main(sys.argv[1])
