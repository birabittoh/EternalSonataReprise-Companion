#!/usr/bin/env python3
"""Extracts the companion app's artwork from your own Eternal Sonata copy.

    python3 tools/extract_assets.py [--game-dir DIR] [--scripts-dir DIR] [--out DIR]

Reads the Xbox 360 data (decoded with EternalSonataReprise's unpack_e.py) and
writes web-ready files to pack/assets/. That folder is gitignored: game art is
copyrighted and must never be committed. Output is deterministic and the run
is idempotent. Requires Pillow (pip install pillow); decoding takes about a
minute because the codec is pure Python.

Sources (texture ordinals are positions of NTEX chunks in file order):
  title.bmd    #14 night sky (background)
  PS3 title.bmd  #20 the logo, "Eternal Sonata" or, in the Japanese release,
               "Trusty Bell" (LOGO; the 360 has smaller or older ones)
  AppKeep.bmd  #63..66 frame and parchment art, menu icons (see ICONS):
               #106 Beat's camera (album)
               #104 three figures (party), #88 red book (daily progress)
  AppKeep.bmd  #190..199 party face portraits, in game character order (PORTRAITS)
  AppKeep.bmd  #113..122 the status screen's waist up portraits (512 px tall,
               some 1024 wide), cropped to the figure: portraits/<id>_big.webp
  PS3 appkeep.bmd  #175 Crescendo, #176 Serenade faces (PS3_PORTRAITS, optional),
               #120 Crescendo, #121 Serenade status portraits (PS3_BIG_PORTRAITS)
               #259 costume on a stand, #253 scrapbook (PS3_ICONS)
  src/images/icon_trophies.png  the game repo's trophy icon (trophies tile and
               the default achievement icon)
  AppKeep.bmd  item icons: an item's record in default.xex (100 bytes, u8 icon
               id at +2, 1 based) picks an entry of the 68 word icon table, a
               slot whose texture is AppKeep entry slot - 1 (sub_821E8F58 reads
               the entry array one word early). Written to assets/items/<icon
               id>.png, with items/icons.json mapping item ids to icon files
               per release.
  PS3 appkeep.bmd  PS3 item icons: same record layout in EBOOT.elf, with its
               own icon table (0x468CDC, read by sub_1D6438 through sub_80610)
               whose slots are the PS3 file's (entry slot - 1). An icon whose
               image differs from the 360's is written as ps3_<icon id>.png.
"""
import argparse
import importlib.util
import io
import json
import re
import struct
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageDraw, ImageStat
except ImportError:
    sys.exit("Pillow is required: pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Icon key -> (AppKeep.bmd NTEX ordinal, expected size).
ICONS = {
    "overview": (274, (128, 64)),
    "scorepieces": (105, (64, 64)),
    "music": (107, (64, 64)),
    "sessions": (108, (64, 64)),
    "party": (104, (64, 64)),
    "daily": (88, (48, 48)),
    "battle": (258, (64, 64)),
    "photos": (237, (64, 64)),
    "album": (106, (64, 64)),
    "stats": (103, (64, 64)),
    "settings": (109, (64, 64)),
    "equipment": (264, (64, 64)),
    "gold": (147, (64, 64)),
    "cutscenes": (237, (64, 64)),
    "items": (102, (64, 64)),
}
# Face textures (96x96, framed) in the game's character order; ids match the
# companion's party answer. Written to assets/portraits/<id>.webp.
PORTRAITS = ["allegretto", "polka", "beat", "frederic", "viola",
             "salsa", "jazz", "falsetto", "claves", "march"]
PORTRAIT_FIRST = 190
# The PS3 release adds two characters; their faces are in its own AppKeep.
PS3_PORTRAITS = {"crescendo": 175, "serenade": 176}
# The status screen's portraits, same order; the largest clean character art
# (the 256 px busts at #127 have no PS3 counterpart). Ordinal, size.
BIG_PORTRAIT_FIRST = 113
BIG_PORTRAIT_SIZES = [(512, 512)] * 4 + [(1024, 512), (512, 512), (1024, 512)] + [(512, 512)] * 3
PS3_BIG_PORTRAITS = {"crescendo": (120, (1024, 512)), "serenade": (121, (512, 512))}
BIG_MARGIN = 8
# PS3 only menu icons, same style as ICONS.
PS3_ICONS = {"costumes": (259, (64, 64)), "screenshots": (253, (64, 64))}
# PS3 costume status portraits (camp_char.bmd), by the pack's costume milestone id suffix.
PS3_COSTUMES = {"allegretto_2": 21, "polka_2": 22, "polka_3": 27, "beat_2": 23}
FRAME_ART = {"frame": 65, "parchment": 66, "pattern": 64}
TITLE_SKY = 14
# The PS3 title screen's logo, the same place in every release.
LOGO = 20
LOGO_SIZE = (1024, 512)
# The project's own trophy art, read from the game repo (not in the game data).
TROPHY_SRC = Path("src") / "images" / "icon_trophies.png"

ICON_SIZE = 192
ICON_FIT = 152          # content box inside the icon canvas
FRAME_SIZE = 256        # 2x the game's 128 art; corners stay under 64 px
BG_SIZE = (1080, 1920)
BG_CROP_X = 560         # left edge of the 405 px wide slice of the 1280x720 sky
BG_BUDGET = 250_000


def fail(msg):
    sys.exit(f"extract_assets: {msg}")


def load_unpacker(scripts_dir):
    path = scripts_dir / "unpack_e.py"
    if not path.is_file():
        fail(f"{path} not found; pass --scripts-dir (EternalSonataReprise/scripts)")
    spec = importlib.util.spec_from_file_location("unpack_e", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_data_root(game_dir):
    for cand in (game_dir, game_dir / "360-pal"):
        if (cand / "index.vmtoc").is_file():
            return cand
    fail(f"no index.vmtoc in {game_dir} or {game_dir / '360-pal'}; "
         "pass --game-dir pointing at the Xbox 360 data (EternalSonataReprise/assets)")


def decode_file(unpack_e, data_root, name):
    src = data_root / name
    if not src.is_file():
        fail(f"{src} missing")
    toc = unpack_e.load_toc(str(data_root))
    key = name.lower().replace("\\", "/")
    if key not in toc:
        fail(f"{name} is not in index.vmtoc")
    data, _, _ = unpack_e.unpack_file(name, str(data_root), toc)
    return data


def decode_textures(unpack_e, data_root, name, data=None):
    if data is None:
        data = decode_file(unpack_e, data_root, name)
    out = []
    for m in re.finditer(b"NTEX", data):
        o = m.start()
        (size,) = struct.unpack(">I", data[o + 4:o + 8])
        dds = data[o + 8:o + size]
        if dds[:4] == b"DDS ":
            out.append(dds)
    if not out:
        fail(f"no textures found in {name}")
    return out


def tex(textures, name, idx, size=None):
    try:
        im = Image.open(io.BytesIO(textures[idx]))
        im.load()
    except (IndexError, OSError) as e:
        fail(f"{name} texture {idx} unreadable: {e}")
    im = im.convert("RGBA")
    if size and im.size != size:
        fail(f"{name} texture {idx} is {im.size}, expected {size}; wrong game version?")
    return im


def save_png(im, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG", optimize=True)


def make_background(sky):
    w, h = sky.size
    crop_w = round(h * BG_SIZE[0] / BG_SIZE[1])
    im = sky.crop((BG_CROP_X, 0, BG_CROP_X + crop_w, h)).convert("RGB")
    im = im.resize(BG_SIZE, Image.LANCZOS)
    for q in (82, 74, 66, 58, 50):
        buf = io.BytesIO()
        im.save(buf, format="WEBP", quality=q, method=6)
        if buf.tell() <= BG_BUDGET:
            return buf.getvalue()
    fail("background does not fit the size budget")


def save_logo(unpack_e, data_root, path):
    """The title screen's logo of a PS3 release, without its empty border."""
    if not (data_root / "index.vmtoc").is_file():
        print(f"no PS3 data at {data_root}; {path.name} not written")
        return
    im = tex(decode_textures(unpack_e, data_root, "title.bmd"), "PS3 title.bmd", LOGO, LOGO_SIZE)
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="WEBP", quality=92, method=6)


def interior_mask(frame):
    """Filled silhouette of the frame: everything the outside cannot reach."""
    solid = frame.getchannel("A").point(lambda v: 255 if v > 8 else 0)
    outside = solid.copy()
    for corner in ((0, 0), (outside.width - 1, 0), (0, outside.height - 1),
                   (outside.width - 1, outside.height - 1)):
        if outside.getpixel(corner) == 0:
            ImageDraw.floodfill(outside, corner, 128)
    return outside.point(lambda v: 0 if v == 128 else 255)


def make_frames(frame, parchment, pattern):
    size = (FRAME_SIZE, FRAME_SIZE)
    mask = interior_mask(frame).resize(size, Image.LANCZOS)
    frame_big = frame.resize(size, Image.LANCZOS)

    light = Image.new("RGBA", size, (0, 0, 0, 0))
    light.paste(parchment.resize(size, Image.LANCZOS), (0, 0), mask)
    light.alpha_composite(frame_big)

    tint = Image.new("RGBA", size, (30, 34, 72, 255))
    dark_bg = ImageChops.multiply(pattern.resize(size, Image.LANCZOS), tint)
    dark_bg = ImageChops.add(dark_bg, Image.new("RGBA", size, (8, 8, 16, 0)))
    dark = Image.new("RGBA", size, (0, 0, 0, 0))
    dark.paste(dark_bg, (0, 0), mask)
    dark.alpha_composite(frame_big)
    return light, dark


def save_big_portrait(im, path):
    """The figure cropped out of its mostly empty texture, alpha kept."""
    l, t, r, b = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    im = im.crop((max(0, l - BIG_MARGIN), max(0, t - BIG_MARGIN),
                  min(im.width, r + BIG_MARGIN), min(im.height, b + BIG_MARGIN)))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="WEBP", quality=90, method=6)


def make_icon(im):
    bbox = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        im = im.crop(bbox)
    scale = ICON_FIT / max(im.size)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))),
                   Image.LANCZOS)
    canvas = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    canvas.alpha_composite(im, ((ICON_SIZE - im.width) // 2, (ICON_SIZE - im.height) // 2))
    return canvas


ITEM_STRIDE = 100
ICON_COUNT = 68
# The icon table's first slots on the PAL 360; found by content, not address.
ICON_TABLE_HEAD = bytes.fromhex("008100830082009b00b6009c")
# The same slots in the PS3's reordered appkeep.bmd, at 0x468CDC in EBOOT.elf.
PS3_ICON_TABLE_HEAD = bytes.fromhex("008000820081009a00b5009b")


def item_table(d):
    """Offset of the item records: 100 byte records whose u16 +0 counts 1, 2, ..."""
    o = d.find(b"\x00\x01")
    while o >= 0:
        if o % 2 == 0 and all(struct.unpack_from(">H", d, o + ITEM_STRIDE * k)[0] == k + 1 for k in range(400)):
            return o
        o = d.find(b"\x00\x01", o + 1)
    return None


def item_icon_ids(d):
    """{item id: icon id} from an executable image, or {}."""
    o = item_table(d)
    if o is None:
        return {}
    out, n = {}, 0
    while o + ITEM_STRIDE * (n + 1) <= len(d) and struct.unpack_from(">H", d, o + ITEM_STRIDE * n)[0] == n + 1:
        icon = d[o + ITEM_STRIDE * n + 2]
        if icon:
            out[n + 1] = icon
        n += 1
    return out


def bmd_texture(bmd, slot):
    """RGBA image of a .bmd icon table slot (entry slot - 1), or None."""
    count = struct.unpack_from(">I", bmd, 8)[0]
    if not 0 < slot <= count:
        return None
    o = struct.unpack_from(">I", bmd, 12 + 4 * (slot - 1))[0]
    if bmd[o:o + 4] != b"NTEX":
        return None       # two 360 slots hold an effect and a nested container
    size = struct.unpack_from(">I", bmd, o + 4)[0]
    try:
        im = Image.open(io.BytesIO(bmd[o + 8:o + size]))
        im.load()
    except OSError:
        return None
    return im.convert("RGBA")


def same_art(a, b):
    """True when two decodes are one image: the PS3 recompressed its DXT
    textures, so shared art differs by a fraction of a level on average."""
    if a.size != b.size:
        return False
    return max(ImageStat.Stat(ImageChops.difference(a, b)).mean) < 2


def item_icons(keep_bmd, keep3_bmd, args, out):
    """assets/items/<icon>.png and items/icons.json."""
    import extract_sessions as E
    xex = args.xex or next((c / "default.xex" for c in (args.data_root, args.game_dir, args.game_dir.parent)
                            if (c / "default.xex").is_file()), None)
    if not xex or not xex.is_file():
        print("no default.xex (--xex); skipping item icons")
        return
    x = E.xex_data(xex, args.scripts_dir.resolve())
    t = x.find(ICON_TABLE_HEAD)
    if t < 0:
        print(f"no item icon table in {xex}; skipping item icons")
        return
    images = {}
    for icon, slot in enumerate(struct.unpack_from(">%dH" % ICON_COUNT, x, t), 1):
        im = bmd_texture(keep_bmd, slot)
        if im:
            images[icon] = im
            save_png(im, out / "items" / f"{icon}.png")
    maps = {"360": {i: c for i, c in item_icon_ids(x).items() if c in images}}
    files = len(images)
    if args.eboot.is_file() and keep3_bmd:
        d = E.flat_elf(args.eboot)
        t = d.find(PS3_ICON_TABLE_HEAD)
        ps3 = item_icon_ids(d) if t >= 0 else {}
        if t < 0:
            print(f"no item icon table in {args.eboot}; skipping PS3 item icons")
        names = {}
        for icon in sorted(set(ps3.values())):
            im = bmd_texture(keep3_bmd, struct.unpack_from(">H", d, t + 2 * (icon - 1))[0])
            if not im:
                continue
            # Art the 360 has keeps its file (PS3 icons 51 and 52 reuse 13's);
            # restyled or PS3 only art gets its own.
            same = next((c for c in [icon] + sorted(images) if c in images and same_art(images[c], im)), None)
            names[icon] = same or f"ps3_{icon}"
            if not same:
                save_png(im, out / "items" / f"ps3_{icon}.png")
                files += 1
        maps["ps3"] = {i: names[c] for i, c in ps3.items() if c in names}
    (out / "items" / "icons.json").write_text(json.dumps(maps, separators=(",", ":")), encoding="utf-8")
    print(f"item icons: {files} images, " + ", ".join(f"{r} {len(m)} items" for r, m in maps.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--ps3-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets" / "ps3-usa",
                    help="PS3 data folder (optional) for the Crescendo and Serenade portraits and PS3 item icons")
    ap.add_argument("--ps3-jp-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets" / "ps3-jp",
                    help="Japanese PS3 data folder (optional) for the Japanese logo")
    ap.add_argument("--out", type=Path, default=ROOT / "pack" / "assets")
    ap.add_argument("--xex", type=Path, help="360 default.xex for item icons (default: next to the game data)")
    ap.add_argument("--eboot", type=Path, default=ROOT.parent / "EternalSonataReprise-Assets" / "EBOOT.elf",
                    help="decrypted PS3 EBOOT.elf, for the PS3 item icon ids")
    args = ap.parse_args()

    unpack_e = load_unpacker(args.scripts_dir.resolve())
    data_root = args.data_root = find_data_root(args.game_dir.resolve())
    out = args.out

    print("decoding title.bmd ...")
    title = decode_textures(unpack_e, data_root, "title.bmd")
    sky = tex(title, "title.bmd", TITLE_SKY, (1280, 720))
    del title

    print("decoding AppKeep.bmd ...")
    keep_bmd = decode_file(unpack_e, data_root, "AppKeep.bmd")
    keep = decode_textures(unpack_e, data_root, "AppKeep.bmd", keep_bmd)

    out.mkdir(parents=True, exist_ok=True)
    (out / "home_bg.webp").write_bytes(make_background(sky))
    save_logo(unpack_e, args.ps3_dir.resolve(), out / "logo_en.webp")
    save_logo(unpack_e, args.ps3_jp_dir.resolve(), out / "logo_ja.webp")

    light, dark = make_frames(*(tex(keep, "AppKeep.bmd", FRAME_ART[k], (128, 128))
                                for k in ("frame", "parchment", "pattern")))
    save_png(light, out / "frame_light.png")
    save_png(dark, out / "frame_dark.png")

    for key, (idx, size) in ICONS.items():
        save_png(make_icon(tex(keep, "AppKeep.bmd", idx, size)), out / "icons" / f"{key}.png")

    for n, cid in enumerate(PORTRAITS):
        p = out / "portraits" / f"{cid}.webp"
        p.parent.mkdir(parents=True, exist_ok=True)
        tex(keep, "AppKeep.bmd", PORTRAIT_FIRST + n, (96, 96)).save(p, format="WEBP", quality=92, method=6)
        save_big_portrait(tex(keep, "AppKeep.bmd", BIG_PORTRAIT_FIRST + n, BIG_PORTRAIT_SIZES[n]),
                          out / "portraits" / f"{cid}_big.webp")

    ps3 = args.ps3_dir.resolve()
    keep3_bmd = None
    if (ps3 / "index.vmtoc").is_file():
        print("decoding PS3 appkeep.bmd ...")
        keep3_bmd = decode_file(unpack_e, ps3, "appkeep.bmd")
        keep3 = decode_textures(unpack_e, ps3, "appkeep.bmd", keep3_bmd)
        for cid, idx in PS3_PORTRAITS.items():
            tex(keep3, "PS3 appkeep.bmd", idx, (96, 96)).save(
                out / "portraits" / f"{cid}.webp", format="WEBP", quality=92, method=6)
        for cid, (idx, size) in PS3_BIG_PORTRAITS.items():
            save_big_portrait(tex(keep3, "PS3 appkeep.bmd", idx, size), out / "portraits" / f"{cid}_big.webp")
        for key, (idx, size) in PS3_ICONS.items():
            save_png(make_icon(tex(keep3, "PS3 appkeep.bmd", idx, size)), out / "icons" / f"{key}.png")
        camp3 = decode_textures(unpack_e, ps3, "campdata/camp_char.bmd")
        for cid, idx in PS3_COSTUMES.items():
            save_big_portrait(tex(camp3, "PS3 camp_char.bmd", idx), out / "costumes" / f"{cid}.webp")
    else:
        print(f"no PS3 data at {ps3}; skipping Crescendo and Serenade portraits and PS3 item icons")

    item_icons(keep_bmd, keep3_bmd, args, out)

    trophy = args.scripts_dir.resolve().parent / TROPHY_SRC
    if not trophy.is_file():
        fail(f"{trophy} not found; pass --scripts-dir (EternalSonataReprise/scripts)")
    save_png(make_icon(Image.open(trophy).convert("RGBA")), out / "icons" / "trophies.png")

    print(f"wrote {out}")


if __name__ == "__main__":
    main()
