#!/usr/bin/env python3
"""Reads each character's magic out of the executable: name in every
language, light or dark, the level it is learned at and its echo cost, in the
order the game's magic screen lists it. Also the characters' own names.

    python3 tools/extract_magic.py [--release 360|ps3] [--game-dir DIR]
                                   [--scripts-dir DIR] [--xex FILE] [--eboot FILE]
                                   [--out FILE]

Writes pack/maps/<release>/magic.json (gitignored: it is game derived).
tools/gen_maps_pack.py joins both releases into the pack's `party` block.

Tables (360 default.xex address / PS3 EBOOT.elf address):
  * magic records, 12 bytes, id = index + 1 (360 0x82015380, PS3 0x47A598):
    +0 u16 character 1..12, +2 u16 the id again, +4 u16 kind (1 not magic,
    2 light, 3 dark), +6 u16 unlock level, +8 u16 echo cost (0: not castable),
    +10 u16 unread by the menu code. The 360 has 118 records, the PS3 132.
  * display order, u16[11] per character, zero padded (360 0x8202C8A8, ten
    rows; PS3 0x468DA8, twelve rows). sub_821E93B0 lists a character's magic
    of one kind in this order, keeping the records at or below the character's
    level with a nonzero echo cost: that is all "learned" means.
  * magic names, BTX keyed by id - 1 (360 0x8230F640, PS3 0x6EABE0), read by
    sub_82234408 for the list rows.
  * character names, BTX keyed by character - 1 (360 0x823857D0, PS3 0x769848).

The magic screen draws no per magic icon: the rows are text and the detail
panel shows the description (BTX 0x822FF598) and the echo cost as dots.
"""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_equipment as E  # noqa: E402
import extract_map_entities as X  # noqa: E402
import extract_sessions as S  # noqa: E402
import l10n  # noqa: E402

ROOT = X.ROOT
KINDS = {2: "light", 3: "dark"}
RECORD = 12
ORDER_ROW = 11
IDS = ["allegretto", "polka", "beat", "frederic", "viola", "salsa",
       "jazz", "falsetto", "claves", "march", "crescendo", "serenade"]
# (magic records, display order, magic names, character names, characters)
TABLES = {"360": (0x82015380, 0x8202C8A8, 0x8230F640, 0x823857D0, 10),
          "ps3": (0x47A598, 0x468DA8, 0x6EABE0, 0x769848, 12)}


def text(btx, raw, lang):
    t = re.sub(r"<#(\d+)>", lambda m: chr(int(m.group(1))), l10n.decode(btx, raw, lang))
    return X.clean(t)


def names(btx, d, off, ids, what):
    """{id: L} for BTX string ids - 1, failing on a missing or placeholder string."""
    try:
        block = btx.parse_btx(d, off)
    except Exception as exc:
        X.fail(f"no {what} BTX at {off:#x}: {exc}")
    out = {}
    for i in ids:
        en = block.get("USA ", {}).get(i - 1)
        if not en or b"_UnitedStates" in en:
            X.fail(f"{what} {i} has no English name in the BTX at {off:#x}")
        tr = {c: text(btx, block[lang][i - 1], lang) for c, lang in l10n.LANG.items()
              if block.get(lang, {}).get(i - 1)}
        out[i] = l10n.L(text(btx, en, "USA "), {c: t for c, t in tr.items() if "_Name_" not in t})
    return out


def read(d, base, btx, release):
    rec_va, order_va, name_va, char_va, chars = TABLES[release]
    rec, order = rec_va - base, order_va - base
    records = {}
    while rec + RECORD * (len(records) + 1) <= len(d):
        c, own, kind, level, echoes = struct.unpack_from(">5H", d, rec + RECORD * len(records))
        if not 1 <= c <= chars or own != len(records) + 1:
            break
        records[len(records) + 1] = (c, kind, level, echoes)
    if len(records) < 100:
        X.fail(f"magic table at {rec_va:#x} has {len(records)} records; wrong executable?")
    rows = {}
    for c in range(1, chars + 1):
        row = [i for i in struct.unpack_from(">%dH" % ORDER_ROW, d, order + 2 * ORDER_ROW * (c - 1)) if i]
        for i in row:
            if i not in records or records[i][0] != c or records[i][1] not in KINDS:
                X.fail(f"display order row {c} names magic {i}, which is not one of its light or dark records")
        rows[c] = row
    magic_names = names(btx, d, name_va - base, [i for r in rows.values() for i in r], "magic")
    char_names = names(btx, d, char_va - base, range(1, chars + 1), "character")
    out = []
    for c in range(1, chars + 1):
        entries = []
        for i in rows[c]:
            _c, kind, level, echoes = records[i]
            name = magic_names[i]
            e = {"id": i, "name": str(name), "kind": KINDS[kind], "level": level, "echoes": echoes}
            tr = {k: v for k, v in name.tr.items() if v != str(name)}
            if tr:
                e["tr"] = tr
            entries.append(e)
        name = char_names[c]
        out.append({"character": c, "id": IDS[c - 1], "name": str(name),
                    "tr": dict(name.tr), "magic": entries})
    return {"release": release, "records": len(records), "characters": out}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--xex", type=Path, help="360 default.xex (default: next to the game data, "
                    "else EternalSonataReprise-Assets/default.xex)")
    ap.add_argument("--eboot", type=Path, default=ROOT.parent / "EternalSonataReprise-Assets" / "EBOOT.elf",
                    help="decrypted PS3 EBOOT.elf (ps3 only)")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/magic.json")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()
    release = args.release or X.detect_release(args.game_dir.resolve())
    out_file = args.out or ROOT / "pack" / "maps" / release / "magic.json"
    btx = X.load_module(args.scripts_dir, "btx")

    if release == "ps3":
        if not args.eboot.is_file():
            X.fail(f"{args.eboot} not found (--eboot)")
        d, base = S.flat_elf(args.eboot), E.elf_base(args.eboot)
    else:
        xex = args.xex or next((c / "default.xex" for c in X.release_roots(args.game_dir, release)
                                if (c / "default.xex").is_file()),
                               ROOT.parent / "EternalSonataReprise-Assets" / "default.xex")
        d, base = S.xex_data(xex, args.scripts_dir), E.XEX_BASE

    data = read(d, base, btx, release)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = " ".join(f"{c['name']} {len(c['magic'])}" for c in data["characters"])
    print(f"wrote {out_file} ({release}): {data['records']} records; {counts}")


if __name__ == "__main__":
    main()
