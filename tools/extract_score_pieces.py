#!/usr/bin/env python3
"""Finds where each of the 32 score pieces is given, for map markers on the
score_piece_NN milestones.

    python3 tools/extract_score_pieces.py [--game-dir DIR] [--scripts-dir DIR]
                                          [--extracted DIR] [--out FILE]

Writes pack/maps/<release>/score_pieces.json (gitignored: it is game derived). Piece
number n is item id 349 + n, the number EternalSonataIsScorePieceUnlocked takes,
so score_piece_NN is item 349 + NN. Positions are world x and z, the space of
the map transform in areas.json; px and py are the pixels on that map when
areas.json is present.

Every give is a lib.e export 20081 (item, name, flag) or 20080 (chest object,
item, name, flag) with a constant item, except the three pieces in the
Mysterious Unison chests, which come from a room table. See
docs/score-pieces-notes.md for the method and the per piece results.

Reuses tools/extract_map_entities.py for decoding and script analysis.
"""
import argparse
import inspect
import json
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_map_entities as X  # noqa: E402
import l10n  # noqa: E402

ROOT = X.ROOT
FIRST_ITEM, COUNT = 350, 32
UNISON_CHEST = 1104          # chest object every Unison dead end room creates
UNISON_FLOORS = 14


def piece_of(item):
    return item - FIRST_ITEM + 1 if FIRST_ITEM <= item < FIRST_ITEM + COUNT else None


def give_sites(area):
    """[(site, item, flag, export)] for every constant score piece give."""
    out = []
    for site, (tgt, args) in sorted(area.calls.items()):
        if tgt == ('s', X.GIVE_ITEM) and len(args) >= 3:
            item, flag = area.const(args[0]), area.const(args[2])
        elif tgt == ('s', X.OPEN_CHEST) and len(args) >= 4:
            item, flag = area.const(args[1]), area.const(args[3])
        else:
            continue
        if item is not None and piece_of(item):
            out.append((site, item, flag, tgt[1]))
    return out


def sparkle_hits(area):
    """flag -> hit volume of each sparkle record (lib.e 143, args (loc,
    radius, 0, flag)), the glint the player walks up to."""
    out = {}
    for rec in area.records():
        if rec['fn'] == ('s', X.SPARKLE) and 0x9000 < rec['lo'] <= 0x90ff:
            out[area.const(rec['args'][3])] = rec['lo'] & 0xff
    return out


def record_hit(area, rec):
    """The hit volume a record is keyed on: its own event id, or a 0x90nn
    argument (examine records, lib.e 153 and 155)."""
    if 0x9000 < rec['lo'] <= 0x90ff:
        return rec['lo'] & 0xff
    for a in rec['args']:
        v = area.const(a)
        if v and 0x9000 < v <= 0x90ff:
            return v & 0xff
    return None


def anchors(area, objs, hits, origin, site, sparkles):
    """Where the player triggers the give at `site`: the records whose
    handlers reach it, resolved to positions. Returns a list of dicts."""
    found = []
    glints = set(sparkles.values())
    for rec in area.records():
        fns = [rec['fn']] + rec['args']
        hs = [f[1] for f in fns if f and f[0] == 'p' and f[1] > 0x18]
        if not any(site in X.reach(area.sc, h, depth=6) for h in hs):
            continue
        hit = record_hit(area, rec)
        if rec['fn'] == ('s', X.CHEST_HANDLER):
            o = objs.get(rec['hi'])
            if o and o['pos']:
                found.append({'source': 'chest', 'pos': o['pos'], 'origin': (0, 0, 0)})
        elif hit is not None:
            pts = hits.get(hit)
            if pts:
                kind = 'sparkle' if hit in glints else ('walk' if rec['type'] == 7 else 'examine')
                found.append({'source': kind, 'pos': [X.centre(pts)], 'origin': origin,
                              'trigger': 'hit volume 0x90%02x' % hit})
        elif rec['flags'] & 1 and rec['hi'] not in (0, 1, 0xffff):
            o = objs.get(rec['hi'])
            if o and o['pos']:
                names = []
                for h in hs:
                    names += area.summarize(h)['names']
                session = any(area.summarize(h)['session'] for h in hs)
                found.append({'source': 'session' if session else 'npc', 'pos': o['pos'],
                              'origin': (0, 0, 0), 'obj': rec['hi'],
                              'name': names[0] if names else None})
    return found


def sparkle_by_flag(hits, origin, flag, sparkles):
    hit = sparkles.get(flag)
    pts = hits.get(hit) if hit is not None else None
    if pts:
        return [{'source': 'sparkle', 'pos': [X.centre(pts)], 'origin': origin,
                 'trigger': 'hit volume 0x90%02x' % hit}]
    return []


def chest_by_object(area, objs, site):
    """A 20080 give names its chest object directly."""
    tgt, args = area.calls[site]
    if tgt != ('s', X.OPEN_CHEST):
        return []
    o = objs.get(area.const(args[0]))
    if o and o['pos']:
        return [{'source': 'chest', 'pos': o['pos'], 'origin': (0, 0, 0)}]
    return []


# Gives run by an area's entry script rather than an event record. Found by
# hand (docs/score-pieces-notes.md); the marker goes on the NPC object the
# event centres on.
NOTES = {
    362: 'An unnamed townsperson gives it in thanks ("Take this in thanks."), from chapter 6 '
         '(scenario 6050) once flags 1007, 1008 and 1009 are set; 1008 comes from an '
         'event in Baroque City: Guest Room (bqm41)',
    363: 'Reward for the score piece session with Easygoing Flat',
    375: 'The Merchant at the forest entrance, talked to again after he mentions the '
         'Aria Temple Key ("Oh, by the way, I happened to find this.")',
    380: 'Reward for the score piece session with Disappointed Note',
}

EVENT_HINTS = {
    366: ('bqm40', 1027, 'Plays on entering after the Sharp Mountains: Second Point event '
                         '(bel02, walk in trigger 0x902a, sets flag 984) while flag 918 is clear'),
}


def event_hint(area, objs, item):
    hint = EVENT_HINTS.get(item)
    if not hint or hint[0] != area.id:
        return []
    o = objs.get(hint[1])
    return [{'source': 'event', 'pos': o['pos'][:1] if o else [], 'origin': (0, 0, 0),
             'obj': hint[1], 'detail': hint[2]}]


# --- Mysterious Unison ----------------------------------------------------

def unison(read, names, ps3=False):
    """Pieces in the Unison chest table. Each uns layout script holds the
    same tables: 16 byte chest records {room key, flag, item, text}, room key
    = floor * 1000 + room; per floor a pointer to 52 byte room records whose
    +4 is the room key and +8 the layout index into 76 byte records naming
    NIS03.e, Uns01.e ... The chest itself sits at three float globals the
    dead end layouts pass to export 15 for object 1104."""
    data = read('uns01.e')
    if data is None:
        return []
    area = X.Area('uns01', data, None, None, ps3)
    d = data
    chests = {}
    for o in range(0, len(d) - 16, 4):
        key, flag, item, _txt = struct.unpack_from('>4I', d, o)
        if piece_of(item) and flag == 1080 + item and 1000 <= key < 20000:
            chests[key] = (item, flag)
    # floor pointer table: consecutive stores of image pointers whose first
    # room record is on that floor
    rooms = {}
    for a, v in area.stores.items():
        if v[0] != 'p':
            continue
        ptrs = []
        for f in range(UNISON_FLOORS):
            p = area.stores.get(a + 4 * f)
            if not p or p[0] != 'p':
                break
            ptrs.append(p[1])
        if len(ptrs) < UNISON_FLOORS:
            continue
        if not all(struct.unpack_from('>I', d, p + 4)[0] // 1000 == f
                   for f, p in enumerate(ptrs)):
            continue
        counts = struct.unpack_from('>%dI' % UNISON_FLOORS, d, a + 4 * UNISON_FLOORS)
        for f, p in enumerate(ptrs):
            for k in range(min(counts[f], 64)):
                r = struct.unpack_from('>13i', d, p + 52 * k)
                rooms[r[1]] = r[2]
        break
    base = d.find(b'NIS03.e\0')
    out = []
    for key, (item, flag) in sorted(chests.items()):
        layout = rooms.get(key)
        if layout is None or base < 0:
            continue
        lid = d[base + 76 * layout:base + 76 * layout + 16].split(b'\0')[0].decode('latin1')
        lid = lid.lower()[:-2]
        ld = read(lid + '.e')
        pos = None
        if ld:
            la = X.Area(lid, ld, None, None, ps3)
            for site, (tgt, args) in la.calls.items():
                if tgt == ('s', X.SYM_POS) and args and args[0] == ('c', UNISON_CHEST):
                    i = la.sc.at[site]
                    ps = [la.sc.insns[k][2][1] for k in range(i - 8, i)
                          if la.sc.insns[k][1] == 0x0c and la.sc.insns[k][2][0] == 'p']
                    if len(ps) == 3:
                        x, y, z = (struct.unpack_from('>f', ld, p)[0] for p in reversed(ps))
                        pos = (round(x, 3), round(y, 3), round(z, 3))
        floor, room = divmod(key, 1000)
        out.append({'item': item, 'flag': flag, 'area': lid, 'source': 'chest',
                    'pos': [pos] if pos else [], 'origin': (0, 0, 0),
                    'detail': l10n.fmt('unison_chest', floor, room, lid)})
    return out


# --- main ------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--extracted", type=Path, help="already decoded .e tree (holds cfdata/)")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--areas-json", type=Path, help="map transforms (default: "
                    "pack/maps/<release>/areas.json, else pack/maps/areas.json)")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/score_pieces.json")
    ap.add_argument("--lang", default="USA")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()

    unpack_e = X.load_module(args.scripts_dir, "unpack_e")
    btx = X.load_module(args.scripts_dir, "btx")
    names = X.area_names(args.scripts_dir)
    lang = args.lang.upper().ljust(4)[:4]
    maps = {}
    detect = getattr(X, 'detect_release', None)
    release = args.release or (detect(args.game_dir.resolve()) if detect else "360")
    maps_dir = ROOT / "pack" / "maps"
    if args.out is None:
        args.out = maps_dir / release / "score_pieces.json"
    if args.areas_json is None:
        args.areas_json = next((p for p in (maps_dir / release / "areas.json", maps_dir / "areas.json")
                                if p.is_file()), maps_dir / "areas.json")
    if args.areas_json.is_file():
        maps = json.loads(args.areas_json.read_text(encoding="utf-8"))

    if 'release' in inspect.signature(X.decoded_tree).parameters:
        tree, temporary = X.decoded_tree(args, unpack_e, release)
    else:
        tree, temporary = X.decoded_tree(args, unpack_e)
    toc = None
    if temporary is None:
        toc = unpack_e.load_toc(str(tree))
        files = sorted(k.split("/", 1)[1] for k in toc if k.startswith("cfdata/"))
    else:
        files = sorted(p.name.lower() for p in (tree / "cfdata").iterdir())

    def read(name):
        return X.read_area(tree, temporary, unpack_e, toc, name)

    titles = l10n.Titles(names, lambda f: read(f), btx)
    found = []
    try:
        for f in files:
            if not f.endswith('.e') or f == 'lib.e':
                continue
            data = read(f)
            if data is None:
                continue
            try:
                area = X.Area(f[:-2], data, btx, lang, release == 'ps3')
                sites = give_sites(area)
                if not sites:
                    continue
                objs = area.objects()
                hits, _locs, origin = area.map_model(objs)
                sparkles = sparkle_hits(area)
            except Exception as exc:  # one bad file must not stop the rest
                print(f"{f}: {exc!r}", file=sys.stderr)
                continue
            for site, item, flag, _exp in sites:
                anc = (chest_by_object(area, objs, site)
                       or anchors(area, objs, hits, origin, site, sparkles)
                       or sparkle_by_flag(hits, origin, flag, sparkles)
                       or event_hint(area, objs, item))
                if not anc:
                    found.append({'item': item, 'flag': flag, 'area': area.id,
                                  'source': 'event', 'pos': [], 'origin': (0, 0, 0)})
                for a in anc:
                    found.append(dict(a, item=item, flag=flag, area=area.id))
        found += unison(read, titles, release == 'ps3')
    finally:
        if temporary:
            shutil.rmtree(tree, ignore_errors=True)

    result = {}
    for n in range(1, COUNT + 1):
        item = FIRST_ITEM + n - 1
        hits_n = [h for h in found if h['item'] == item]
        entry = {'piece': n, 'item': item, 'milestone': 'score_piece_%02d' % n,
                 'flag': None, 'markers': []}
        for h in hits_n:
            entry['flag'] = entry['flag'] or h['flag']
            ox, oy, oz = h['origin']
            for p in h['pos'] or [None]:
                title = titles.get(h['area']) or h['area'].upper()
                m = {'map': h['area'], 'title': str(title), 'source': h['source']}
                if p:
                    m.update(x=round(p[0] + ox, 3), y=round(p[1] + oy, 3), z=round(p[2] + oz, 3))
                    t = maps.get(h['area'], {}).get('transform')
                    if t:
                        m['px'] = round(t['sx'] * m['x'] + t['ox'], 1)
                        m['py'] = round(t['sz'] * m['z'] + t['oz'], 1)
                if NOTES.get(item) and not h.get('detail'):
                    m['detail'] = NOTES[item]
                for k in ('name', 'trigger', 'detail', 'obj'):
                    if h.get(k) is not None:
                        m[k] = str(h[k]) if isinstance(h[k], str) else h[k]
                detail = h.get('detail') if h.get('detail') else m.get('detail')
                if not isinstance(detail, l10n.L) and detail:
                    detail = l10n.L(detail, l10n.note_tr(detail, titles))
                tr = l10n.tr_of(title, detail)
                for c, e in l10n.tr_of(h.get('name')).items():
                    tr.setdefault(c, {})['name'] = e['label']
                if tr:
                    m['tr'] = tr
                # one marker per spot: an NPC placed by several chapter setups
                # lands within a step of itself
                if not any(o['map'] == m['map'] and o['source'] == m['source'] and
                           abs(o.get('x', 0) - m.get('x', 0)) + abs(o.get('z', 0) - m.get('z', 0)) < 1.0
                           for o in entry['markers']):
                    entry['markers'].append(m)
        result[entry['milestone']] = entry

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    missing = [k for k, v in result.items() if not v['markers']]
    unplaced = [k for k, v in result.items() if v['markers'] and not any('x' in m for m in v['markers'])]
    print(f"wrote {args.out}: {COUNT - len(missing)} of {COUNT} pieces located"
          + (f"; no source: {missing}" if missing else "")
          + (f"; no position: {unplaced}" if unplaced else ""))


if __name__ == "__main__":
    main()
