#!/usr/bin/env python3
"""Finds every score piece session: the NPC, where it stands, what each grade
gives and which pieces earn each grade.

    python3 tools/extract_sessions.py [--release 360|ps3] [--game-dir DIR]
                                      [--scripts-dir DIR] [--extracted DIR]
                                      [--xex FILE] [--eboot FILE] [--out FILE]

Writes pack/maps/<release>/sessions.json (gitignored: it is game derived).
See docs/sessions-notes.md for the method. In short:
  * an NPC handler calls lib.e export 20085 with a constant session id and
    hands the grade it returns to a local function that switches on it;
  * each case of that switch gives its own item behind its own flag (20081);
  * the grade comes from a 32 x 32 byte table in the executable, indexed
    [piece - 1][session - 1]: 1 best, 2 middle, 3 and 4 nothing.

Reuses tools/extract_map_entities.py for decoding and script analysis and
tools/extract_score_pieces.py for placing the NPC.
"""
import argparse
import json
import re
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_map_entities as X  # noqa: E402
import extract_score_pieces as S  # noqa: E402
import l10n  # noqa: E402

ROOT = X.ROOT
PIECES = 32
# Session 33 replays session 21 once it was perfect; the menu grades it as 21.
ALIASES = {33: 21}
TABLE_RE = re.compile(rb'(?=\x01(?:[\x01-\x04]{32}\x01){31})')


def grade_table(d):
    """The 1024 byte grade table, found by shape: a 1 on every diagonal
    entry, values 1 to 4, and no other 1 anywhere."""
    for m in TABLE_RE.finditer(d):
        t = d[m.start():m.start() + PIECES * PIECES]
        if len(t) == PIECES * PIECES and t.count(1) == PIECES and max(t) <= 4:
            return t
    return None


def flat_elf(path):
    """A PS3 EBOOT.elf's PT_LOAD segments laid out flat."""
    elf = Path(path).read_bytes()
    phoff = struct.unpack_from('>Q', elf, 0x20)[0]
    phes, phnum = struct.unpack_from('>HH', elf, 0x36)
    segs = []
    for i in range(phnum):
        kind, _f, off, va, _pa, fsz, _msz, _al = struct.unpack_from('>IIQQQQQQ', elf, phoff + i * phes)
        if kind == 1 and fsz:
            segs.append((va, off, fsz))
    base = min(s[0] for s in segs)
    d = bytearray(max(va + fsz for va, _o, fsz in segs) - base)
    for va, off, fsz in segs:
        d[va - base:va - base + fsz] = elf[off:off + fsz]
    return bytes(d)


def xex_data(path, scripts_dir):
    sys.path.insert(0, str(scripts_dir.parent / "ext" / "KryptonRecomp"))
    try:
        from xex_image import XexImage
        return XexImage.load(str(path)).data
    finally:
        sys.path.pop(0)


def switch_cases(sc, start):
    """{value: target} and the default target of the switch a reward function
    opens with, or None."""
    i = sc.at.get(start)
    if i is None:
        return None
    # Some first pick a line by the best grade so far; the grade switch
    # is the one on the argument (fp + 8).
    for k in range(i, min(i + 80, len(sc.insns))):
        o, op, arg = sc.insns[k]
        if op in (0x7c, 0x00):
            return None
        if op != 0x89 or sc.insns[k - 1][1:] != (0x18, 8):
            continue
        if arg[0] not in ('b', 'p'):
            return None
        t, base = arg[1], o + 1
        n = sc.u32(t)
        if n > 16:
            return None
        cases = {sc.u32(t + 4 + 8 * k): base + struct.unpack_from('>i', sc.d, t + 8 + 8 * k)[0]
                 for k in range(n)}
        return cases, base + struct.unpack_from('>i', sc.d, t + 4 + 8 * n)[0]
    return None


def rewards_of(area, start):
    """{grade: [{'item', 'name', 'flag'} or {'gold', 'flag'}]} for the reward
    function at `start`."""
    sw = switch_cases(area.sc, start)
    if not sw:
        return None
    cases, _default = sw
    out = {}
    for grade, target in sorted(cases.items()):
        got = []
        for site in X.reach(area.sc, target, depth=4):
            tgt, args = area.calls.get(site, (None, []))
            if tgt == ('s', X.GIVE_ITEM) and len(args) >= 3:
                got.append({'item': area.const(args[0]), 'name': area.text(args[1]),
                            'flag': area.const(args[2])})
            elif tgt == ('s', X.GIVE_GOLD) and len(args) >= 2:
                got.append({'gold': area.const(args[0]), 'flag': area.const(args[1])})
        out[grade] = got
    return out


def sessions_in(area):
    """[(site, session id, rewards)] for the 20085 calls in an area."""
    calls = [(s, area.const(a[0])) for s, (t, a) in sorted(area.calls.items())
             if t == ('s', X.SESSION) and a and area.const(a[0])]
    if not calls:
        return []
    # The grade travels through a local into the reward function: a call
    # whose argument is the value 20085 returned.
    reward_fn = {}
    for _s, (tgt, args) in area.calls.items():
        if tgt and tgt[0] == 'p' and args and args[0] and args[0][0] == 'ret' and args[0][1] == ('s', X.SESSION):
            sid = area.const(args[0][2][0]) if args[0][2] else None
            reward_fn.setdefault(sid, tgt[1])
    out = []
    for site, sid in calls:
        fn = reward_fn.get(sid) or (next(iter(reward_fn.values())) if len(reward_fn) == 1 else None)
        out.append((site, sid, rewards_of(area, fn) if fn else None))
    return out


def speaker(area, site):
    """The first speaker named by a record whose handler reaches `site`."""
    for rec in area.records():
        hs = [f[1] for f in [rec['fn']] + rec['args'] if f and f[0] == 'p' and f[1] > 0x18]
        if any(site in X.reach(area.sc, h, depth=6) for h in hs):
            for h in hs:
                names = area.summarize(h)['names']
                if names:
                    return names[0]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--extracted", type=Path, help="already decoded .e tree (holds cfdata/)")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--xex", type=Path, help="360 default.xex (default: next to the game data, "
                    "else EternalSonataReprise-Assets/default.xex)")
    ap.add_argument("--eboot", type=Path, default=ROOT.parent / "EternalSonataReprise-Assets" / "EBOOT.elf",
                    help="decrypted PS3 EBOOT.elf (ps3 only)")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>/sessions.json")
    ap.add_argument("--lang", default="USA")
    args = ap.parse_args()
    args.scripts_dir = args.scripts_dir.resolve()

    release = args.release or X.detect_release(args.game_dir.resolve())
    maps_dir = ROOT / "pack" / "maps"
    if args.out is None:
        args.out = maps_dir / release / "sessions.json"
    areas_json = maps_dir / release / "areas.json"
    maps = json.loads(areas_json.read_text(encoding="utf-8")) if areas_json.is_file() else {}

    if release == "ps3":
        if not args.eboot.is_file():
            X.fail(f"{args.eboot} not found (--eboot)")
        table = grade_table(flat_elf(args.eboot))
    else:
        xex = args.xex or next((c / "default.xex" for c in X.release_roots(args.game_dir, release)
                                if (c / "default.xex").is_file()),
                               ROOT.parent / "EternalSonataReprise-Assets" / "default.xex")
        table = grade_table(xex_data(xex, args.scripts_dir))
    if table is None:
        X.fail("no grade table in the executable")

    unpack_e = X.load_module(args.scripts_dir, "unpack_e")
    btx = X.load_module(args.scripts_dir, "btx")
    names = X.area_names(args.scripts_dir)
    lang = args.lang.upper().ljust(4)[:4]
    tree, temporary = X.decoded_tree(args, unpack_e, release)
    toc = None
    if temporary is None:
        toc = unpack_e.load_toc(str(tree))
        files = sorted(k.split("/", 1)[1] for k in toc if k.startswith("cfdata/"))
    else:
        files = sorted(p.name.lower() for p in (tree / "cfdata").iterdir())

    def read(name):
        return X.read_area(tree, temporary, unpack_e, toc, name)

    titles = l10n.Titles(names, read, btx)
    found = {}
    try:
        for f in files:
            if not f.endswith('.e') or f == 'lib.e':
                continue
            data = read(f)
            if data is None or b'' == data:
                continue
            try:
                area = X.Area(f[:-2], data, btx, lang, release == 'ps3')
                sess = sessions_in(area)
                if not sess:
                    continue
                objs = area.objects()
                hits, _locs, origin = area.map_model(objs)
            except Exception as exc:  # one bad file must not stop the rest
                print(f"{f}: {exc!r}", file=sys.stderr)
                continue
            for site, sid, rewards in sess:
                sid = ALIASES.get(sid, sid)
                # Most are talk records on the NPC; a few NPCs stand behind
                # a counter and are an examine spot instead.
                anc = S.anchors(area, objs, hits, origin, site, {})
                anc = [a for a in anc if a['source'] == 'session'] or anc
                e = found.setdefault(sid, {'session': sid, 'markers': [], 'rewards': None, 'name': None})
                if rewards and not e['rewards']:
                    e['rewards'] = rewards
                for a in anc:
                    e['name'] = e['name'] or a.get('name') or speaker(area, site)
                    ox, oy, oz = a['origin']
                    for p in [(q[0] + ox, q[1] + oy, q[2] + oz) for q in a['pos']]:
                        title = titles.get(area.id) or area.id.upper()
                        m = {'map': area.id, 'title': str(title), 'obj': a.get('obj'),
                             'x': p[0], 'y': p[1], 'z': p[2]}
                        t = maps.get(area.id, {}).get('transform')
                        if t:
                            m['px'] = round(t['sx'] * p[0] + t['ox'], 1)
                            m['py'] = round(t['sz'] * p[2] + t['oz'], 1)
                        tr = l10n.tr_of(title)
                        if tr:
                            m['tr'] = tr
                        if not any(o['map'] == m['map'] and abs(o['x'] - m['x']) + abs(o['z'] - m['z']) < 1.0
                                   for o in e['markers']):
                            e['markers'].append(m)
    finally:
        if temporary:
            shutil.rmtree(tree, ignore_errors=True)

    result = {}
    for sid in sorted(found):
        e = found[sid]
        col = [table[PIECES * p + sid - 1] for p in range(PIECES)] if sid <= PIECES else None
        rewards = []
        for grade, got in sorted((e['rewards'] or {}).items()):
            pieces = [p + 1 for p in range(PIECES) if col and col[p] == grade]
            def give(g):
                r = {'flag': g['flag']}
                if 'item' in g:
                    r['item'] = g['item']
                    if g['name']:
                        r['name'] = str(g['name'])
                        tr = l10n.tr_of(g['name'])
                        if tr:
                            r['tr'] = {c: v['label'] for c, v in tr.items()}
                else:
                    r['gold'] = g['gold']
                return r

            by_flag = {}
            for g in got:
                by_flag.setdefault(g['flag'], []).append(g)
            for _flag, gs in by_flag.items():
                # A piece reward falls back to another item when the
                # player already holds that piece (native 5019).
                r = dict(give(gs[0]), grade=grade, pieces=pieces)
                if len(gs) > 1:
                    r['instead'] = give(gs[1])
                rewards.append(r)
        name = e['name']
        out = {'session': sid, 'name': str(name) if name else None, 'markers': e['markers'],
               'rewards': rewards, 'grades': col}
        if isinstance(name, l10n.L) and name.tr:
            out['name_tr'] = {c: v for c, v in name.tr.items() if v != str(name)}
        result['%02d' % sid] = out

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    no_rewards = [k for k, v in result.items() if not v['rewards']]
    unplaced = [k for k, v in result.items() if not any('px' in m for m in v['markers'])]
    print(f"wrote {args.out} ({release}): {len(result)} sessions"
          + (f"; no rewards: {no_rewards}" if no_rewards else "")
          + (f"; not on a map: {unplaced}" if unplaced else ""))


if __name__ == "__main__":
    main()
