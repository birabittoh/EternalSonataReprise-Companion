#!/usr/bin/env python3
"""Reads the equipment tables out of the executable: every weapon, armor piece
and accessory with the characters who can wear it, the shops' stock and the
gear each character starts with.

    python3 tools/extract_equipment.py [--release 360|ps3] [--game-dir DIR]
                                       [--scripts-dir DIR] [--xex FILE] [--eboot FILE]
                                       [--out FILE]

Writes pack/maps/<release>/equipment.json (gitignored: it is game derived).
tools/gen_maps_pack.py joins it with entities.json, unison.json and
sessions.json into the pack's `equipment` block. Reads no area scripts, so it
runs in seconds.

Tables (360 default.xex image offset, base 0x82000000 / PS3 EBOOT.elf address):
  * item master, 100 byte records from the id 1 row: +3 category (1 weapon,
    2 armor, 3 accessory), +4 u32 flags, bit 2 = equipment and bit 2+c = character c
    may wear it. 360 0x17630, PS3 0x45D2E8;
  * shop stock, 16 records of {u16 shop id, u16 count, u16 items[]}: 360 0x15CE0
    with 68 byte records, PS3 0x47A0F8 with 74 byte records;
  * party template, 136 byte records, u16 character number at +0 and the
    starting weapon, armor and accessories as u16[4] at +0x10: 360 0x16150
    (ten rows), PS3 0x479A98 (twelve rows).
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_assets as A  # noqa: E402
import extract_map_entities as X  # noqa: E402
import extract_sessions as S  # noqa: E402

ROOT = X.ROOT
XEX_BASE = 0x82000000
CATEGORIES = {1: "weapon", 2: "armor", 3: "accessory"}
# Character number (the bit in the item flags, game docs/party-system.md) to
# the name the game shows.
CHARACTERS = {1: "Allegretto", 2: "Polka", 3: "Beat", 4: "Frederic", 5: "Viola", 6: "Salsa",
              7: "Jazz", 8: "Falsetto", 9: "Claves", 10: "March", 11: "Crescendo", 12: "Serenade"}
SHOPS = 16
TEMPLATE_ROW = 136


def elf_base(path):
    """Lowest PT_LOAD address of an EBOOT.elf: the origin of flat_elf's bytes."""
    elf = Path(path).read_bytes()
    phoff = struct.unpack_from('>Q', elf, 0x20)[0]
    phes, phnum = struct.unpack_from('>HH', elf, 0x36)
    segs = [struct.unpack_from('>IIQQQQQQ', elf, phoff + i * phes) for i in range(phnum)]
    return min(s[3] for s in segs if s[0] == 1 and s[5])


def master_rows(d):
    o = A.item_table(d)
    if o is None:
        X.fail("no item table in the executable")
    out = []
    for n in range(512):
        at = o + A.ITEM_STRIDE * n
        if at + A.ITEM_STRIDE > len(d) or struct.unpack_from(">H", d, at)[0] != n + 1:
            break
        cat, flags = d[at + 3], struct.unpack_from(">I", d, at + 4)[0]
        if cat in CATEGORIES and flags & 4:
            out.append({"id": n + 1, "category": cat,
                        "owners": [CHARACTERS[c] for c in CHARACTERS if flags & (4 << c)]})
    return out


def shop_stock(d, off, record):
    cap = (record - 4) // 2
    out = {}
    for shop in range(1, SHOPS + 1):
        at = off + record * (shop - 1)
        sid, count = struct.unpack_from(">HH", d, at)
        if sid != shop:
            X.fail(f"shop table at {off:#x}: record {shop} holds shop {sid}")
        items = []
        for v in struct.unpack_from(">%dH" % cap, d, at + 4)[:count]:
            if not v:
                break
            items.append(v)
        if items:
            out[str(shop)] = items
    return out


def starting_gear(d, off, rows):
    out = []
    for k in range(rows):
        at = off + TEMPLATE_ROW * k
        c = struct.unpack_from(">H", d, at)[0]
        items = [v for v in struct.unpack_from(">4H", d, at + 0x10) if v]
        if c not in CHARACTERS:
            X.fail(f"party template row {k}: character number {c}")
        out.append({"character": c, "name": CHARACTERS[c], "items": items})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--xex", type=Path, help="360 default.xex (default: next to the game data, "
                    "else EternalSonataReprise-Assets/default.xex)")
    ap.add_argument("--eboot", type=Path, default=ROOT.parent / "EternalSonataReprise-Assets" / "EBOOT.elf",
                    help="decrypted PS3 EBOOT.elf (ps3 only)")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/equipment.json")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()
    release = args.release or X.detect_release(args.game_dir.resolve())
    out_file = args.out or ROOT / "pack" / "maps" / release / "equipment.json"

    if release == "ps3":
        if not args.eboot.is_file():
            X.fail(f"{args.eboot} not found (--eboot)")
        d = S.flat_elf(args.eboot)
        base = elf_base(args.eboot)
        stock = shop_stock(d, 0x47A0F8 - base, 74)
        start = starting_gear(d, 0x479A98 - base, 12)
    else:
        xex = args.xex or next((c / "default.xex" for c in X.release_roots(args.game_dir, release)
                                if (c / "default.xex").is_file()),
                               ROOT.parent / "EternalSonataReprise-Assets" / "default.xex")
        d = S.xex_data(xex, args.scripts_dir)
        stock = shop_stock(d, 0x15CE0, 68)
        start = starting_gear(d, 0x16150, 10)

    items = master_rows(d)
    owned = {i["id"]: i for i in items}
    for row in start:
        for it in row["items"]:
            if row["character"] <= 10 and it in owned and row["name"] not in owned[it]["owners"]:
                print(f"note: {row['name']} starts with item {it}, which its flags do not allow", file=sys.stderr)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps({"items": items, "shops": stock, "start": start},
                                   indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = {name: sum(1 for i in items if i["category"] == c) for c, name in CATEGORIES.items()}
    print(f"wrote {out_file} ({release}): {len(items)} equipment {counts}, "
          f"{len(stock)} stocked shops, {len(start)} starting rows")


if __name__ == "__main__":
    main()
