#!/usr/bin/env python3
"""Builds per-node maps for Mysterious Unison.

    python3 tools/extract_unison.py [--game-dir DIR] [--scripts-dir DIR]
                                    [--extracted DIR] [--release 360|ps3]
                                    [--out FILE] [--report]

Writes pack/maps/<release>/unison.json (gitignored: it is game derived), one
entry per room node keyed "<layout>_<node>" (e.g. "uns15_1011"). Each entry
names the layout image it reuses, the banner title and the markers: a passage
per door and stair (with the destination node's map id) and the chest, if the
node has one.

The dungeon is one room graph shared by every unsNN.e script. The graph lives
in uns01.e: per floor a pointer to 52 byte room records {seq, node, layout,
four (neighbour, destination door) pairs, (stair node, stair id)}. Door hit
volumes are 0x9001..0x9004 and the source stair is the first stair hit
(0x9015); the hit volume's key in the NCLS model is its low byte.

The chest records are 16 byte {node, flag, item, text} rows: 30 on the 360,
34 on the PS3 (Power Staff, Mirror Shield and two more). The table and its
row count come from the lookup loop over it (`i < N`, `table + i * 16`); if
that is not found, from the longest run of rows whose node is in the graph
and whose layout is a Unison dead end, anchored on the three score piece
rows (flag == 1080 + item). See docs/score-pieces-notes.md and the map README.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_map_entities as X  # noqa: E402
import extract_score_pieces as SP  # noqa: E402

ROOT = X.ROOT
UNISON_FLOORS = 14
FINAL_FLOOR = 13
CHEST_OBJECT = SP.UNISON_CHEST
CHEST_COUNT = 30
DEAD_ENDS = ("uns14", "uns15", "uns16", "uns17")


def room_graph(area, d):
    """{node: {layout, doors [(source door, neighbour, dest door)], stair}}."""
    rooms = {}
    for addr, v in area.stores.items():
        if v[0] != "p":
            continue
        ptrs = []
        for f in range(UNISON_FLOORS):
            p = area.stores.get(addr + 4 * f)
            if not p or p[0] != "p":
                break
            ptrs.append(p[1])
        if len(ptrs) < UNISON_FLOORS:
            continue
        if not all(struct.unpack_from(">I", d, p + 4)[0] // 1000 == f
                   for f, p in enumerate(ptrs)):
            continue
        counts = struct.unpack_from(">%dI" % UNISON_FLOORS, d, addr + 4 * UNISON_FLOORS)
        for f, p in enumerate(ptrs):
            for k in range(min(counts[f], 64)):
                r = struct.unpack_from(">13i", d, p + 52 * k)
                if not r[1]:
                    continue
                doors = [(i + 1, r[3 + 2 * i], r[4 + 2 * i])
                         for i in range(4) if r[3 + 2 * i]]
                stair = (r[11], r[12]) if r[11] else (0, 0)
                rooms[r[1]] = {"layout": r[2], "doors": doors, "stair": stair}
        return rooms, counts
    raise SystemExit("room pointer table not found in uns01.e")


def layout_names(d):
    """Layout index to lowercase area id, from the 76 byte name records."""
    base = d.find(b"NIS03.e\0")
    if base < 0:
        raise SystemExit("layout name table not found in uns01.e")
    out = {}
    for idx in range(24):
        raw = d[base + 76 * idx:base + 76 * idx + 16].split(b"\0")[0].decode("latin1")
        if raw.lower().endswith(".e"):
            out[idx] = raw.lower()[:-2]
    return out


def chest_loop(sc):
    """(table, rows) of the loop `for i < N: table + i * 16`, every (table, N)."""
    ins, out = sc.insns, []
    for k in range(2, len(ins) - 5):
        if ins[k][1:] == (0x01, 16) and ins[k - 4][1] == 0x07 and ins[k - 4][2][0] in ("p", "b"):
            # acc=N; acc=pop<acc; jz end, just before the row address
            j = k - 7
            if j >= 0 and ins[j][1] == 0x01 and 0x5d <= ins[j + 1][1] <= 0x72 and 0x74 <= ins[j + 2][1] <= 0x79:
                out.append((ins[k - 4][2][1], ins[j][2]))
    return out


def chest_table(d, rooms, layouts, sc=None):
    """{node: (item, flag, text)} for the Unison chests."""
    def rec(o):
        key, flag, item, txt = struct.unpack_from(">4I", d, o)
        if key not in rooms or not (1000 <= flag <= 2100):
            return None
        if not (1 <= item <= 1000 and txt < 100):
            return None
        if layouts.get(rooms[key]["layout"]) not in DEAD_ENDS:
            return None
        return (key, flag, item, txt)

    for table, n in chest_loop(sc) if sc else []:
        run = [rec(table + 16 * i) if table + 16 * (i + 1) <= len(d) else None for i in range(n)]
        if n >= CHEST_COUNT and None not in run:
            return {r[0]: (r[2], r[1], r[3]) for r in run}

    best, o = (0, 0), 0
    while o + 16 <= len(d):
        if rec(o) is None:
            o += 4
            continue
        start, n = o, 0
        while o + 16 <= len(d) and rec(o) is not None:
            n += 1
            o += 16
        if n > best[1]:
            best = (start, n)
    start, n = best
    if n < CHEST_COUNT:
        return {}
    run = [rec(start + 16 * i) for i in range(n)]
    score = [i for i, r in enumerate(run) if SP.piece_of(r[2]) and r[1] == 1080 + r[2]]
    # The game table is 30 rows. The ps3 file has rows of neighbouring tables
    # on both sides; the last 30 window that still holds every score piece is
    # the table (the 360 file's run is already exactly 30).
    s = min(score[0], n - CHEST_COUNT) if score else 0
    if s < 0 or (score and not (s <= score[0] and score[-1] < s + CHEST_COUNT)):
        s = 0
    return {r[0]: (r[2], r[1], r[3]) for r in run[s:s + CHEST_COUNT]}


def item_names(btx, d, chests):
    """Chest table text ids to item names, from the BTX that holds them."""
    ids = {txt for _item, _flag, txt in chests.values()}
    for _off, langs in btx.find_btx(d):
        table = langs.get("USA ") or langs.get("GBR ") or {}
        if ids and ids <= set(table):
            return {txt: X.clean(X.l10n.decode(btx, table[txt], "USA ")) for txt in ids}
    return {}


def layout_info(read, lid, release):
    data = read(f"{lid}.e")
    if data is None:
        return None
    area = X.Area(lid, data, None, None, release == "ps3")
    hits, _locs, origin = area.map_model(area.objects())
    chest = None
    for site, (tgt, args) in area.calls.items():
        if tgt != ("s", X.SYM_POS) or not args or args[0] != ("c", CHEST_OBJECT):
            continue
        i = area.sc.at[site]
        ps = [area.sc.insns[k][2][1] for k in range(i - 8, i)
              if area.sc.insns[k][1] == 0x0c and area.sc.insns[k][2][0] == "p"]
        if len(ps) == 3:
            x, y, z = (struct.unpack_from(">f", data, p)[0] for p in reversed(ps))
            chest = (round(x, 3), round(y, 3), round(z, 3))
    return {"hits": hits, "origin": origin, "chest": chest}


def short_node(node):
    if node == 1:
        return "Entrance"
    if node == 2:
        return "Relay Station"
    floor, room = divmod(node, 1000)
    if floor == FINAL_FLOOR:
        return "Final Floor"
    return "Level %d Room %d" % (floor, room)


def node_title(node):
    if node == 1:
        return "Mysterious Unison: Entrance"
    if node == 2:
        return "Mysterious Unison: Relay Station"
    floor, room = divmod(node, 1000)
    if floor == FINAL_FLOOR:
        return "Mysterious Unison: Final Floor"
    return "Mysterious Unison: Basement Level %d Room %d" % (floor, room)


def build(args):
    release = args.release or X.detect_release(args.game_dir.resolve())
    unpack_e = X.load_module(args.scripts_dir, "unpack_e")
    btx = X.load_module(args.scripts_dir, "btx")
    tree, temporary = X.decoded_tree(args, unpack_e, release)
    toc = None
    if temporary is None and (tree / "index.vmtoc").is_file():
        toc = unpack_e.load_toc(str(tree))

    def read(name):
        return X.read_area(tree, temporary, unpack_e, toc, name)

    d = read("uns01.e")
    if d is None:
        raise SystemExit("uns01.e not found in %s" % tree)
    rooms, counts = room_graph(X.Area("uns01", d, None, None, release == "ps3"), d)
    layouts = layout_names(d)
    chests = chest_table(d, rooms, layouts, X.Script(d, release == "ps3"))
    names = item_names(btx, d, chests)

    cache = {}
    out = {}
    for node in sorted(rooms):
        rec = rooms[node]
        lid = layouts.get(rec["layout"])
        if not lid:
            continue
        if lid not in cache:
            cache[lid] = layout_info(read, lid, release)
        info = cache[lid]
        if info is None:
            continue
        hits, origin = info["hits"], info["origin"]
        markers = []
        for door, nbr, _dest_door in rec["doors"]:
            pts = hits.get(door)
            nbr_lid = layouts.get(rooms[nbr]["layout"]) if nbr in rooms else None
            if not pts or not nbr_lid:
                continue
            markers.append(X.entity("passage", X.centre(pts), "To " + short_node(nbr),
                                    origin, dest="%s_%d" % (nbr_lid, nbr)))
        stair_node, _stair_id = rec["stair"]
        if stair_node in rooms:
            stair_hits = sorted(k for k in hits if 0x15 <= k <= 0x18)
            nbr_lid = layouts.get(rooms[stair_node]["layout"])
            if stair_hits and nbr_lid:
                markers.append(X.entity("passage", X.centre(hits[stair_hits[0]]),
                                        "Stairs to " + short_node(stair_node), origin,
                                        dest="%s_%d" % (nbr_lid, stair_node)))
        if node in chests and info["chest"]:
            item, flag, txt = chests[node]
            label = X.l10n.fmt("chest_named", names[txt]) if txt in names else "Chest"
            markers.append(X.entity("chest", info["chest"], label,
                                    detail="item %d" % item, item=item, flag=flag))
        out["%s_%d" % (lid, node)] = {"layout": lid, "title": node_title(node),
                                      "markers": markers}

    if args.report:
        print("%s: %d rooms, floors %s, %d chests, %d node maps"
              % (release, len(rooms), counts, len(chests), len(out)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8")
    print("wrote %s" % args.out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--extracted", type=Path, help="already decoded .e tree (holds cfdata/)")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/unison.json")
    ap.add_argument("--report", action="store_true", help="print counts")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()
    release = args.release or X.detect_release(args.game_dir.resolve())
    if args.out is None:
        args.out = ROOT / "pack" / "maps" / release / "unison.json"
    build(args)


if __name__ == "__main__":
    main()
