#!/usr/bin/env python3
"""Finds where each trade of the two trading quests happens.

    python3 tools/extract_trades.py [--release 360|ps3] [--game-dir DIR]
                                    [--scripts-dir DIR] [--extracted DIR] [--out FILE]

Writes pack/maps/<release>/trades.json (gitignored: it is game derived).
TRADES lists the items and flags of each step (docs/trades-notes.md); the
script finds the call that sets a step's flag and the NPC whose handler
reaches it. A step whose flag no script sets is an error.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_map_entities as X  # noqa: E402
import extract_score_pieces as S  # noqa: E402
import l10n  # noqa: E402

ROOT = X.ROOT
SET_FLAG = 118

# (quest, items handed over, item received, flag of the trade, steps before it).
# An item is an id or a TEXT key; a step is (kind, item or None, flag).
TRADES = [
    (1, [303], 304, 701, []),
    (1, [304], 305, 702, []),
    (1, [305], 307, 704, []),
    (1, [307], 306, 703, []),
    (1, [306], 308, 705, []),
    (1, [308], 309, 706, []),
    (1, [309], 249, 707, []),
    (1, [249], 310, 708, []),
    (1, [310], 311, 709, []),
    (1, [311], 312, 710, []),
    (1, [312], 247, 711, []),
    (1, [247], 314, 712, []),
    (1, [314], 275, 713, []),
    (1, [275], 302, 714, []),
    (2, [273], 315, 716, []),
    (2, [315], 316, 717, []),
    (2, [316], 317, 718, []),
    (2, [317], 318, 757, []),
    (2, ["photos"], 336, 760, [("accepted", None, 759)]),
    (2, [318, 336], 319, 762, [("handed", 318, 758), ("handed", 336, 761), ("rested", None, 763)]),
    (2, [319], 320, 721, []),
    (2, [320], 321, 722, []),
    (2, [321], "seal", 515, []),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--extracted", type=Path, help="already decoded .e tree (holds cfdata/)")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/trades.json")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()

    release = args.release or X.detect_release(args.game_dir.resolve())
    maps_dir = ROOT / "pack" / "maps" / release
    out = args.out or maps_dir / "trades.json"
    areas_json = maps_dir / "areas.json"
    maps = json.loads(areas_json.read_text(encoding="utf-8")) if areas_json.is_file() else {}

    unpack_e = X.load_module(args.scripts_dir, "unpack_e")
    btx = X.load_module(args.scripts_dir, "btx")
    tree, temporary = X.decoded_tree(args, unpack_e, release)
    toc = None
    if temporary is None:
        toc = unpack_e.load_toc(str(tree))
        files = sorted(k.split("/", 1)[1] for k in toc if k.startswith("cfdata/"))
    else:
        files = sorted(p.name.lower() for p in (tree / "cfdata").iterdir())

    def read(name):
        return X.read_area(tree, temporary, unpack_e, toc, name)

    titles = l10n.Titles(X.area_names(args.scripts_dir), read, btx)
    wanted = {t[3] for t in TRADES} | {s[2] for t in TRADES for s in t[4]}
    markers, setters = {}, {}
    try:
        for f in files:
            # zzz*.e are debug maps that set flags freely.
            if not f.endswith(".e") or f == "lib.e" or f.startswith("zzz"):
                continue
            data = read(f)
            if not data:
                continue
            try:
                area = X.Area(f[:-2], data, btx, "USA ", release == "ps3")
                sites = [(s, area.const(a[0])) for s, (t, a) in sorted(area.calls.items())
                         if t == ("s", SET_FLAG) and a and area.const(a[0]) in wanted]
                if not sites:
                    continue
                objs = area.objects()
                hits, _locs, origin = area.map_model(objs)
            except Exception as exc:  # one bad file must not stop the rest
                print(f"{f}: {exc!r}", file=sys.stderr)
                continue
            for site, flag in sites:
                setters.setdefault(flag, set()).add(area.id)
                title = titles.get(area.id) or area.id.upper()
                spots = [(a, p) for a in S.anchors(area, objs, hits, origin, site, {}) for p in a["pos"]]
                for a, p in spots or [(None, None)]:
                    m = {"map": area.id, "title": str(title)}
                    if p:
                        x, z = p[0] + a["origin"][0], p[2] + a["origin"][2]
                        m.update(x=round(x, 3), z=round(z, 3))
                        t = maps.get(area.id, {}).get("transform")
                        if t:
                            m.update(px=round(t["sx"] * x + t["ox"], 1), py=round(t["sz"] * z + t["oz"], 1))
                    tr = l10n.tr_of(title)
                    if tr:
                        m["tr"] = tr
                    # An NPC placed by several chapter setups lands within a step of itself.
                    if not any(o["map"] == m["map"] and
                               abs(o.get("x", 0) - m.get("x", 0)) + abs(o.get("z", 0) - m.get("z", 0)) < 1.0
                               for o in markers.setdefault(flag, [])):
                        markers[flag].append(m)
    finally:
        if temporary:
            shutil.rmtree(tree, ignore_errors=True)

    missing = sorted(wanted - set(setters))
    if missing:
        X.fail(f"no script sets flags {missing}")
    count, result = {}, []
    for quest, take, give, flag, steps in TRADES:
        count[quest] = count.get(quest, 0) + 1
        result.append({"id": f"trade_{quest}_{count[quest]:02d}", "quest": quest, "take": take, "give": give,
                       "flag": flag, "steps": [{"kind": k, "item": i, "flag": n} for k, i, n in steps],
                       "markers": markers[flag]})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    unplaced = [e["id"] for e in result if not any("px" in m for m in e["markers"])]
    print(f"wrote {out} ({release}): {len(result)} trades" + (f"; not on a map: {unplaced}" if unplaced else ""))


if __name__ == "__main__":
    main()
