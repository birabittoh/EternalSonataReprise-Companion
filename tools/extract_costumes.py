#!/usr/bin/env python3
"""Finds where each of the PS3's four costumes is given, for map markers on
the costume_<character>_<variant> milestones.

    python3 tools/extract_costumes.py [--game-dir DIR] [--scripts-dir DIR]
                                      [--extracted DIR] [--out FILE]

PS3 only: the Xbox 360 releases ship no costumes. Writes
pack/maps/ps3/costumes.json (gitignored: it is game derived). Positions are
world x and z, the space of the map transform in areas.json; px and py are
the pixels on that map when areas.json is present.

A costume is an item, 427..430, that lib.e keeps out of the inventory: its
give routine turns it into native 5026 (character, variant), which unlocks
the costume. Every give is a lib.e export 20080 (chest) or 20081 (item handed
over by a script) with a constant item and flag, the same calls the score
pieces use, so the anchoring is extract_score_pieces.py's. See
docs/costumes-notes.md for the method and the results.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_map_entities as X  # noqa: E402
import extract_score_pieces as SP  # noqa: E402
import l10n  # noqa: E402

ROOT = X.ROOT

# item -> (character key, character number of the costume API, PS3 character
# for natives 5026..5028, variant, flag). Item to (character, variant) is
# lib.e's switch at 0x5EBC; the flag is the give's own, also set by Tnt03.e
# for every costume 5027 reports unlocked.
COSTUMES = {
    427: ('allegretto', 1, 0, 2, 1973),
    428: ('polka', 2, 1, 2, 1974),
    429: ('polka', 2, 1, 3, 1975),
    430: ('beat', 3, 2, 2, 1976),
}

# items.txt blocks, in the BTX order, and the pack's language codes
TEXT_LANG = {'USA': 'en', 'ITA': 'it', 'FRA': 'fr', 'DEU': 'de', 'ESP': 'es', 'JPN': 'ja'}

NOTES = {
    427: 'Chest',
    428: 'Chest',
    429: 'Talk to Solfege, Polka\'s mother, in her house; Allegretto then finds it under '
         'the bed ("There\'s something sticking out from under the bed."). Once only: '
         'the talk checks flag 1975',
    430: 'Chest',
}


def milestone(item):
    char, _c, _p, variant, _f = COSTUMES[item]
    return 'costume_%s_%d' % (char, variant)


def item_names(path):
    """item -> L: the EBOOT's item names (string id = item - 1), from the
    game repo's src/guest_data/ps3/text/items.txt."""
    if not path.is_file():
        return {}
    texts, block = {}, None
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'^\[([A-Z]{3})\]$', line)
        if m:
            block = m.group(1)
            continue
        parts = line.split('\t', 1)
        if block in TEXT_LANG and len(parts) == 2 and parts[0].isdigit():
            sid = int(parts[0])
            if sid + 1 in COSTUMES:
                texts.setdefault(sid + 1, {})[TEXT_LANG[block]] = parts[1].strip()
    return {item: l10n.L(t['en'], {c: v for c, v in t.items() if c != 'en'})
            for item, t in texts.items() if 'en' in t}


def give_sites(area):
    """[(site, item, flag, name)] for every constant costume give."""
    out = []
    for site, (tgt, args) in sorted(area.calls.items()):
        if tgt == ('s', X.GIVE_ITEM) and len(args) >= 3:
            item, name, flag = area.const(args[0]), args[1], area.const(args[2])
        elif tgt == ('s', X.OPEN_CHEST) and len(args) >= 4:
            item, name, flag = area.const(args[1]), args[2], area.const(args[3])
        else:
            continue
        if item in COSTUMES:
            out.append((site, item, flag, area.text(name)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path,
                    default=ROOT.parent / "EternalSonataReprise" / "assets" / "ps3-usa")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--extracted", type=Path, help="already decoded .e tree (holds cfdata/)")
    ap.add_argument("--items-text", type=Path, help="default: <game repo>/src/guest_data/ps3/text/items.txt")
    ap.add_argument("--areas-json", type=Path, help="map transforms (default: pack/maps/ps3/areas.json)")
    ap.add_argument("--out", type=Path, help="default: pack/maps/ps3/costumes.json")
    ap.add_argument("--lang", default="USA")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()

    unpack_e = X.load_module(args.scripts_dir, "unpack_e")
    btx = X.load_module(args.scripts_dir, "btx")
    names = X.area_names(args.scripts_dir)
    lang = args.lang.upper().ljust(4)[:4]
    maps_dir = ROOT / "pack" / "maps"
    args.out = args.out or maps_dir / "ps3" / "costumes.json"
    args.areas_json = args.areas_json or maps_dir / "ps3" / "areas.json"
    args.items_text = args.items_text or (args.scripts_dir.parent / "src" / "guest_data" / "ps3"
                                          / "text" / "items.txt")
    maps = {}
    if args.areas_json.is_file():
        maps = json.loads(args.areas_json.read_text(encoding="utf-8"))
    titles_by_item = item_names(args.items_text)

    tree, temporary = X.decoded_tree(args, unpack_e, "ps3")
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
                area = X.Area(f[:-2], data, btx, lang, True)
                sites = give_sites(area)
                if not sites:
                    continue
                objs = area.objects()
                hits, _locs, origin = area.map_model(objs)
                sparkles = SP.sparkle_hits(area)
            except Exception as exc:  # one bad file must not stop the rest
                print(f"{f}: {exc!r}", file=sys.stderr)
                continue
            for site, item, flag, name in sites:
                anc = (SP.chest_by_object(area, objs, site)
                       or SP.anchors(area, objs, hits, origin, site, sparkles)
                       or SP.sparkle_by_flag(hits, origin, flag, sparkles))
                if not anc:
                    anc = [{'source': 'event', 'pos': [], 'origin': (0, 0, 0)}]
                for a in anc:
                    found.append(dict(a, item=item, flag=flag, area=area.id, item_name=name))
    except BaseException:
        if temporary:
            shutil.rmtree(tree, ignore_errors=True)
        raise

    result = {}
    for item, (char, api_char, ps3_char, variant, flag) in COSTUMES.items():
        mid = milestone(item)
        title = titles_by_item.get(item)
        entry = {'milestone': mid, 'character': char, 'item': item, 'text_id': item - 1,
                 'title': str(title) if title else None, 'flag': None,
                 'costume_id': 'ps3/%d' % variant, 'api_character': api_char,
                 'native_5026': [ps3_char, variant], 'markers': []}
        if title is not None:
            tr = {c: v for c, v in title.tr.items() if v != str(title)}
            if tr:
                entry['title_tr'] = tr
        for h in (h for h in found if h['item'] == item):
            if h['flag'] != flag:
                print(f"{mid}: {h['area']} gives it with flag {h['flag']}, expected {flag}",
                      file=sys.stderr)
            entry['flag'] = entry['flag'] or h['flag']
            if entry['title'] is None and h.get('item_name'):
                entry['title'] = str(h['item_name'])
            ox, oy, oz = h['origin']
            for p in h['pos'] or [None]:
                area_title = titles.get(h['area']) or h['area'].upper()
                m = {'map': h['area'], 'title': str(area_title), 'source': h['source']}
                if p:
                    m.update(x=round(p[0] + ox, 3), y=round(p[1] + oy, 3), z=round(p[2] + oz, 3))
                    t = maps.get(h['area'], {}).get('transform')
                    if t:
                        m['px'] = round(t['sx'] * m['x'] + t['ox'], 1)
                        m['py'] = round(t['sz'] * m['z'] + t['oz'], 1)
                if h['source'] == 'npc' and h.get('obj') is not None:
                    m['obj'] = h['obj']
                if h['source'] == 'npc' and item == 429:
                    m['name'] = 'Solfege'
                detail = NOTES.get(item)
                if detail and detail != 'Chest':
                    m['detail'] = detail
                tr = l10n.tr_of(area_title, None)
                if tr:
                    m['tr'] = tr
                if not any(o['map'] == m['map'] and o['source'] == m['source'] and
                           abs(o.get('x', 0) - m.get('x', 0)) + abs(o.get('z', 0) - m.get('z', 0)) < 1.0
                           for o in entry['markers']):
                    entry['markers'].append(m)
        result[mid] = entry

    if temporary:  # titles above still read the decoded tree
        shutil.rmtree(tree, ignore_errors=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    missing = [k for k, v in result.items() if not v['markers']]
    unplaced = [k for k, v in result.items() if v['markers'] and not any('px' in m for m in v['markers'])]
    print(f"wrote {args.out}: {len(result) - len(missing)} of {len(result)} costumes located"
          + (f"; no source: {missing}" if missing else "")
          + (f"; no map position: {unplaced}" if unplaced else ""))


if __name__ == "__main__":
    main()
