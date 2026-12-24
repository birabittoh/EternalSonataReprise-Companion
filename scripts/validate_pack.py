#!/usr/bin/env python3
"""Validates pack/pack.json against recomp-companion docs/spec.md section 4.

Usage: python scripts/validate_pack.py [pack_dir]
Exits 1 on any error.
"""
import json
import re
import struct
import sys
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9_.:-]{1,64}$")
UNITS = {"count", "seconds", "currency", "percent", "distance", "raw"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
VIEWS = {"overview", "goals", "stats", "trophies", "photos", "map", "community", "settings", "timeline"}
PAGE_TYPES = {"roster", "checklist", "items", "album"}
PAGE_IDS = set()
STYLES = {"light", "dark"}
VARIANT_RE = re.compile(r"^[a-z0-9_-]{1,16}$")
errors = []
warnings = []


def err(msg):
    errors.append(msg)


def check_variants(what, v):
    """`variants`: a non empty list of variant ids; absent means every variant."""
    if v is not None and (not isinstance(v, list) or not v or not all(
            isinstance(x, str) and VARIANT_RE.match(x) for x in v)):
        err(f"{what}: variants must be a non empty list of variant ids")


def check_ids(kind, items, id_re=ID_RE, per_variant=False):
    """per_variant: an id may repeat when the entries name disjoint variants."""
    seen = set()
    by_id = {}
    for it in items:
        i = it.get("id")
        check_variants(f"{kind} {i}", it.get("variants"))
        if not isinstance(i, str) or not id_re.match(i):
            err(f"{kind}: bad id {i!r}")
        elif per_variant and i in seen:
            prev, cur = by_id[i], it.get("variants")
            if prev is None or cur is None or set(prev) & set(cur):
                err(f"{kind}: duplicate id {i!r} without disjoint variants")
            else:
                by_id[i] = prev + cur
        elif i in seen:
            err(f"{kind}: duplicate id {i!r}")
        else:
            by_id[i] = it.get("variants")
        seen.add(i)
        if len(it.get("title", "")) > 128 or not it.get("title"):
            err(f"{kind} {i}: title missing or over 128 chars")
        if len(it.get("description", "")) > 512:
            err(f"{kind} {i}: description over 512 chars")
    return seen


def warn(msg):
    warnings.append(msg)


def check_asset(root, kind, rel):
    """Art is extracted from the game and gitignored, so a missing file only warns."""
    if not isinstance(rel, str) or not rel or rel.startswith("/") or ".." in Path(rel).parts:
        err(f"{kind}: bad asset path {rel!r}")
    elif not (root / rel).is_file():
        warn(f"{kind}: {rel} missing (run tools/extract_assets.py)")


def check_home(root, home, cats):
    if not isinstance(home, dict):
        err("home must be an object")
        return
    for key in ("background", "logo"):
        if key in home:
            check_asset(root, f"home.{key}", home[key])
    for lang, rel in home.get("logos", {}).items():
        check_asset(root, f"home.logos.{lang}", rel)
    frame = home.get("tile_frame", {})
    if not isinstance(frame, dict):
        err("home.tile_frame must be an object")
        frame = {}
    for style, rel in frame.items():
        if style not in STYLES:
            err(f"home.tile_frame: unknown style {style!r}")
        check_asset(root, f"home.tile_frame.{style}", rel)
    tiles = home.get("tiles", [])
    if not isinstance(tiles, list) or len(tiles) > 24:
        err("home.tiles must be a list of at most 24")
        return
    for n, t in enumerate(tiles):
        name = f"home.tiles[{n}]"
        if t.get("view") not in VIEWS | PAGE_IDS:
            err(f"{name}: unknown view {t.get('view')!r}")
        if not t.get("title") or len(t["title"]) > 40:
            err(f"{name}: title missing or over 40 chars")
        if t.get("style", "light") not in STYLES:
            err(f"{name}: unknown style {t.get('style')!r}")
        if "icon" in t:
            check_asset(root, f"{name}.icon", t["icon"])
        cat = t.get("params", {}).get("category")
        if cat is not None and cat not in cats:
            err(f"{name}: unknown category {cat!r}")


MARKER_KINDS = {"chest", "npc", "save", "shop", "interact", "passage", "enemy"}


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_overview(root, ov, map_ids):
    if ov is None:
        return
    for n, e in enumerate(ov):
        src = e.get("src", "")
        if not (root / src).is_file():
            err(f"overview[{n}]: {src!r} missing")
            continue
        body = json.loads((root / src).read_text(encoding="utf-8"))
        for m in body.get("maps", []):
            if m.get("id") not in map_ids:
                err(f"overview[{n}]: {m.get('id')} is not a map of pack.json")
            if not (root / m.get("thumb", "")).is_file():
                err(f"overview[{n}]: thumbnail of {m.get('id')} missing")


ALT_LABELS = {"Day": "sun", "Evening": "sunset", "Night": "moon"}


def check_alts(maps):
    """`alt`: day and night versions or layouts of one place. Per variant, every group has
    at least two members, one of them the group id, with distinct labels."""
    rels = {v for m in maps for v in (m.get("variants") or [])} or {None}
    for m in maps:
        a = m.get("alt")
        if a is None:
            continue
        name = f"map {m.get('id')} alt"
        if not isinstance(a, dict) or not isinstance(a.get("group"), str):
            err(f"{name}: needs a group id")
        elif a.get("label") in ALT_LABELS and ALT_LABELS[a["label"]] != a.get("icon"):
            err(f"{name}: label {a.get('label')!r} and icon {a.get('icon')!r} do not match "
                "(Day sun, Evening sunset, Night moon)")
        if not isinstance(a.get("order"), int) or isinstance(a.get("order"), bool):
            err(f"{name}: order must be an integer")
    for v in rels:
        groups = {}
        for m in maps:
            if m.get("alt") and (v is None or not m.get("variants") or v in m["variants"]):
                groups.setdefault(m["alt"].get("group"), []).append(m)
        for g, ms in groups.items():
            where = f"alt group {g}" + (f" ({v})" if v else "")
            ids = [m["id"] for m in ms]
            if len(ms) < 2:
                err(f"{where}: needs at least 2 members, has {ids}")
            if g not in ids:
                err(f"{where}: group id is not one of its members {ids}")
            labels = [m["alt"].get("label") for m in ms]
            if len(set(labels)) != len(labels):
                err(f"{where}: labels repeat in {ids}")


def check_map(root, mp, map_ids):
    name = f"map {mp.get('id')}"
    if not (root / mp.get("image", "")).is_file():
        err(f"{name}: image missing")
    if not isinstance(mp.get("group", ""), str):
        err(f"{name}: group must be a string")
    tr = mp.get("transform")
    if tr is not None and not (isinstance(tr, dict) and all(is_num(tr.get(k)) for k in ("sx", "ox", "sz", "oz"))):
        err(f"{name}: transform needs numeric sx, ox, sz, oz")
    src = mp.get("markers_src")
    if src is None:
        return
    p = root / src
    if not isinstance(src, str) or src.startswith("/") or ".." in Path(src).parts or not p.is_file():
        err(f"{name}: markers_src {src!r} missing")
        return
    markers = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(markers, list):
        err(f"{name}: {src} must be a list")
        return
    for n, mk in enumerate(markers):
        if not (is_num(mk.get("x")) and is_num(mk.get("y"))):
            err(f"{name} marker {n}: x and y must be numbers")
        if "kind" in mk and mk["kind"] not in MARKER_KINDS:
            err(f"{name} marker {n}: unknown kind {mk['kind']!r}")
        check_variants(f"{name} marker {n}", mk.get("variants"))
        if "dest" in mk and mk["dest"] not in map_ids:
            err(f"{name} marker {n}: dest {mk['dest']!r} is not a map")
        flags = mk.get("flags")
        if flags is not None and not (isinstance(flags, list) and flags and all(is_flag(f) for f in flags)):
            err(f"{name} marker {n}: flags must be a non empty list of flag numbers")
        if "icon" in mk:
            check_asset(root, f"{name} marker {n}", mk["icon"])
        if "focus" in mk and mk["focus"] not in {i for _page, i in ENTRY_IDS}:
            err(f"{name} marker {n}: focus {mk['focus']!r} is not a sessions entry")


ENTRY_IDS = set()       # (page id, entry id) of every page entry


def check_link(name, link):
    if link is not None and (link.get("page"), link.get("id")) not in ENTRY_IDS:
        err(f"{name}: link {link!r} is not an entry of a page")


def is_flag(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 1000000


def check_challenges(ch, ms, maps):
    """The score piece session list (spec 4.3 of recomp-companion)."""
    if ch is None:
        return
    if not isinstance(ch, dict) or not isinstance(ch.get("entries"), list):
        return err("challenges: entries must be a list")
    for k, v in (ch.get("held") or {}).items():
        if k not in ms or not is_flag(v):
            err(f"challenges.held: {k!r} must be a milestone mapped to a flag")
    for k in ch.get("labels") or {}:
        if k not in ms:
            err(f"challenges.labels: {k!r} is not a milestone")
    for e in ch["entries"]:
        name = f"challenge {e.get('id')}"
        if not ID_RE.match(e.get("id", "")) or not e.get("title"):
            err(f"{name}: id and title required")
        check_variants(name, e.get("variants"))
        for n, mk in enumerate(e.get("markers", [])):
            if mk.get("map_id") not in maps or not (is_num(mk.get("x")) and is_num(mk.get("y"))):
                err(f"{name} markers[{n}]: bad marker")
            check_variants(f"{name} markers[{n}]", mk.get("variants"))
        for n, r in enumerate(e.get("rewards", [])):
            if not (r.get("title") or r.get("milestone") in ms):
                err(f"{name} rewards[{n}]: title or a known milestone required")
            if not isinstance(r.get("tier"), int) or r["tier"] < 1:
                err(f"{name} rewards[{n}]: tier must be a positive integer")
            if "flag" in r and not is_flag(r["flag"]):
                err(f"{name} rewards[{n}]: bad flag")
            link = r.get("link")
            check_link(f"{name} rewards[{n}]", link)
            if not all(i in ms for i in r.get("items", [])):
                err(f"{name} rewards[{n}]: items must be milestones")
            check_variants(f"{name} rewards[{n}]", r.get("variants"))


SOURCE_KINDS = {"chest", "hidden", "unison", "session", "shop", "give", "start", "drop", "trade"}


def check_equipment(root, eq, maps):
    """The equipment list: groups, entries by item id and where each is found."""
    if eq is None:
        return
    if not isinstance(eq, dict) or not isinstance(eq.get("entries"), list) or not isinstance(eq.get("groups"), list):
        return err("equipment: groups and entries must be lists")
    groups = {g.get("id") for g in eq["groups"]}
    if "" in groups or None in groups or len(groups) != len(eq["groups"]):
        err("equipment: groups need unique ids")
    seen = set()
    for e in eq["entries"]:
        name = f"equipment {e.get('id')}"
        if not ID_RE.match(str(e.get("id", ""))) or e["id"] in seen or not e.get("title"):
            err(f"{name}: unique id and title required")
        seen.add(e.get("id"))
        if e.get("group") not in groups:
            err(f"{name}: unknown group {e.get('group')!r}")
        if "owners" in e and not (isinstance(e["owners"], list) and all(isinstance(o, str) and o for o in e["owners"])):
            err(f"{name}: owners must be a list of names")
        if "icon" in e:
            check_asset(root, name, e["icon"])
        check_variants(name, e.get("variants"))
        for n, s in enumerate(e.get("sources", [])):
            if s.get("kind") not in SOURCE_KINDS or not s.get("title"):
                err(f"{name} sources[{n}]: known kind and title required")
            if "flag" in s and not is_flag(s["flag"]):
                err(f"{name} sources[{n}]: bad flag")
            link = s.get("link")
            check_link(f"{name} sources[{n}]", link)
            check_variants(f"{name} sources[{n}]", s.get("variants"))
            for k, mk in enumerate(s.get("markers", [])):
                if mk.get("map_id") not in maps or not (is_num(mk.get("x")) and is_num(mk.get("y"))):
                    err(f"{name} sources[{n}] markers[{k}]: bad marker")
                check_variants(f"{name} sources[{n}] markers[{k}]", mk.get("variants"))



MAGIC_KINDS = {"light", "dark"}


def disjoint(seen, key, variants):
    """True when key was not seen yet for any variant `variants` covers; records it."""
    prev = seen.get(key)
    if key in seen and (prev is None or variants is None or set(prev) & set(variants)):
        return False
    seen[key] = None if variants is None else (prev or []) + variants
    return True


def check_party(root, party):
    """Characters with portraits and their magic, in display order."""
    if party is None:
        return
    if not isinstance(party, dict) or not isinstance(party.get("characters"), list):
        return err("party: characters must be a list")
    chars = {}
    for c in party["characters"]:
        name = f"party {c.get('id')}"
        if not isinstance(c.get("id"), str) or not ID_RE.match(c["id"]) or not c.get("name"):
            err(f"{name}: id and name required")
        check_variants(name, c.get("variants"))
        if not disjoint(chars, c.get("id"), c.get("variants")):
            err(f"{name}: duplicate id without disjoint variants")
        for key in ("portrait", "portrait_big"):
            if key in c:
                check_asset(root, f"{name}.{key}", c[key])
        if "portrait" not in c:
            err(f"{name}: portrait required")
        if not isinstance(c.get("abilities"), list):
            err(f"{name}: abilities must be a list")
            continue
        seen = {}
        for n, m in enumerate(c["abilities"]):
            what = f"{name} abilities[{n}]"
            if not isinstance(m.get("id"), int) or m["id"] < 1 or not m.get("name"):
                err(f"{what}: positive integer id and name required")
            if m.get("kind") not in MAGIC_KINDS:
                err(f"{what}: kind must be light or dark")
            if not isinstance(m.get("level"), int) or not 1 <= m["level"] <= 999:
                err(f"{what}: level must be 1..999")
            echoes = (m.get("fields") or {}).get("echoes")
            if echoes is not None and (not isinstance(echoes, int) or echoes < 0):
                err(f"{what}: echoes must be a non negative integer")
            if "icon" in m:
                check_asset(root, what, m["icon"])
            check_variants(what, m.get("variants"))
            if c.get("variants") and m.get("variants") and not set(m["variants"]) <= set(c["variants"]):
                err(f"{what}: variants outside the character's")
            if not disjoint(seen, m.get("id"), m.get("variants")):
                err(f"{what}: magic {m.get('id')} repeated without disjoint variants")

STRING_LANGS = ("en", "it", "fr", "de", "es", "ja")
FIELD_SECTIONS = ("milestones", "stats", "achievements")
MAP_SECTIONS = ("categories", "tiles", "maps", "groups")


def is_text(v):
    return isinstance(v, str) and 0 < len(v) <= 2000


def check_strings(root, pack, cats, ms, st, ac, maps):
    """pack/strings/<lang>.json and <lang>.game.json: the shape of the server's
    PackStrings, and every id they translate must be in pack.json."""
    folder = root / "strings"
    if not folder.is_dir():
        warn("strings/ missing (run tools/gen_pack.py); the app stays in English")
        return
    tile_keys = {f"goals:{t['params']['category']}" if t.get("params", {}).get("category") else t.get("view")
                 for t in pack.get("home", {}).get("tiles", [])}
    known = {"milestones": ms, "stats": st, "achievements": ac, "categories": cats, "tiles": tile_keys}
    for f in sorted(folder.iterdir()):
        name = f"strings/{f.name}"
        m = re.fullmatch(r"([a-z]{2})(\.game)?\.json", f.name)
        if not m or m.group(1) not in STRING_LANGS or m.group(1) == "en":
            err(f"{name}: unexpected file (expected <lang>.json or <lang>.game.json, lang in {STRING_LANGS[1:]})")
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            err(f"{name}: not valid JSON ({e})")
            continue
        if not isinstance(data, dict) or set(data) - {"catalogue", "text"}:
            err(f"{name}: top level must be an object with only catalogue and text")
            continue
        cat = data.get("catalogue", {})
        if not isinstance(cat, dict) or set(cat) - set(FIELD_SECTIONS + MAP_SECTIONS):
            err(f"{name}: catalogue has unknown sections")
            continue
        for sec in FIELD_SECTIONS:
            for i, fields in cat.get(sec, {}).items():
                if sec in known and i not in known[sec]:
                    err(f"{name}: catalogue.{sec}.{i} is not in pack.json")
                if not isinstance(fields, dict) or set(fields) - {"title", "description", "unit"}                         or not all(is_text(v) for v in fields.values()):
                    err(f"{name}: catalogue.{sec}.{i} must hold title, description or unit strings")
                    continue
                if len(fields.get("title", "")) > 128 or len(fields.get("description", "")) > 512:
                    err(f"{name}: catalogue.{sec}.{i} over the title (128) or description (512) limit")
        for sec in MAP_SECTIONS:
            table = cat.get(sec, {})
            if not isinstance(table, dict) or not all(isinstance(k, str) and is_text(v) for k, v in table.items()):
                err(f"{name}: catalogue.{sec} must map strings to non-empty strings")
                continue
            if sec in known:
                for i in table:
                    if i not in known[sec]:
                        err(f"{name}: catalogue.{sec}.{i} is not in pack.json")
            elif sec == "maps":
                if maps:
                    for i in table:
                        if i not in maps:
                            err(f"{name}: catalogue.maps.{i} is not a map of pack.json")
                elif table:
                    warn(f"{name}: maps not checked, pack.json has no maps (deploy form: gen_pack.py --with-maps)")
            if sec == "tiles" and any(len(v) > 40 for v in table.values()):
                err(f"{name}: a tile title is over 40 chars")
        text = data.get("text", {})
        if not isinstance(text, dict) or not all(isinstance(k, str) and k and is_text(v) for k, v in text.items()):
            err(f"{name}: text must map English strings to non-empty strings")


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "pack")
    pack = json.loads((root / "pack.json").read_text(encoding="utf-8"))

    if pack.get("schema") != 1:
        err("schema must be 1")
    if not ID_RE.match(pack.get("id", "")):
        err("pack id invalid")
    if not pack.get("title"):
        err("title missing")
    for k, v in pack.get("theme", {}).items():
        if k == "radius":
            if not isinstance(v, int) or not 0 <= v <= 40:
                err("theme.radius must be 0 to 40")
        elif k != "font" and not HEX.match(v):
            err(f"theme.{k} is not #rrggbb")

    variants = pack.get("screenshot_variants", ["full"])
    if not isinstance(variants, list) or "full" not in variants or not all(v in ("full", "no_ui") for v in variants):
        err("screenshot_variants must be a list containing full, plus optionally no_ui")

    dv = pack.get("default_variant")
    if dv is not None and not (isinstance(dv, str) and VARIANT_RE.match(dv)):
        err("default_variant must be a variant id")
    vl = pack.get("variant_labels", {})
    if not isinstance(vl, dict) or not all(isinstance(k, str) and VARIANT_RE.match(k) and isinstance(v, str) for k, v in vl.items()):
        err("variant_labels must map variant ids to strings")

    cats = check_ids("category", pack.get("categories", []))
    ms = check_ids("milestone", pack.get("milestones", []))
    st = check_ids("stat", pack.get("stats", []))
    # Achievement ids are stringified numbers; the same regex covers them.
    ac = check_ids("achievement", pack.get("achievements", []))
    maps = check_ids("map", pack.get("maps", []), per_variant=True)

    for m in pack.get("milestones", []):
        if m.get("category") not in cats:
            err(f"milestone {m['id']}: unknown category {m.get('category')!r}")
        if not isinstance(m.get("total", 0), int) or m.get("total", 0) < 0:
            err(f"milestone {m['id']}: bad total")
        mk = m.get("marker")
        if mk and mk.get("map_id") not in maps:
            err(f"milestone {m['id']}: marker map {mk.get('map_id')!r} not defined")
        for n, mk in enumerate(m.get("markers", [])):
            if mk.get("map_id") not in maps:
                err(f"milestone {m['id']} markers[{n}]: map {mk.get('map_id')!r} not defined")
            if not all(isinstance(mk.get(k), (int, float)) for k in ("x", "y")):
                err(f"milestone {m['id']} markers[{n}]: x and y must be numbers")
            if "detail" in mk and not isinstance(mk["detail"], str):
                err(f"milestone {m['id']} markers[{n}]: detail must be a string")
            check_variants(f"milestone {m['id']} markers[{n}]", mk.get("variants"))
    tables = pack.get("labels", {})
    for name, table in tables.items():
        if not isinstance(table, dict) or not all(
                ID_RE.match(k) and isinstance(v, str) and v for k, v in table.items()):
            err(f"labels.{name}: must map ids to non-empty strings")
    if pack.get("authoritative") is not True:
        err("authoritative must be true: mods are not supported by the companion")
    if pack.get("play_time_stat") not in st:
        err(f"play_time_stat {pack.get('play_time_stat')!r} is not a stat")
    for s in pack.get("stats", []):
        tiers = s.get("tiers")
        if tiers is not None and (not tiers or any(
                not isinstance(v, (int, float)) or v <= 0 for v in tiers)
                or tiers != sorted(set(tiers))):
            err(f"stat {s['id']}: tiers must be ascending positive numbers")
        bd = s.get("breakdown")
        if bd is not None:
            if bd.get("labels") not in tables:
                err(f"stat {s['id']}: breakdown labels table {bd.get('labels')!r} not found")
            for g in bd.get("groups", {}):
                if not ID_RE.match(g):
                    err(f"stat {s['id']}: bad breakdown group {g!r}")
        if s.get("unit") not in UNITS:
            err(f"stat {s['id']}: bad unit {s.get('unit')!r}")
        if s.get("category") not in cats:
            err(f"stat {s['id']}: unknown category {s.get('category')!r}")
    for a in pack.get("achievements", []):
        if not isinstance(a.get("gamerscore", 0), int):
            err(f"achievement {a['id']}: gamerscore not an int")
        if a.get("icon"):
            check_asset(root, f"achievement {a['id']}", a["icon"])
    pages = {}
    for pg in pack.get("pages", []):
        if pg.get("type") not in PAGE_TYPES or pg.get("id") in pages:
            err(f"page {pg.get('id')!r}: unknown type or duplicate id")
        pages[pg.get("id")] = pg
    PAGE_IDS.update(pages)
    ENTRY_IDS.update((i, e.get("id")) for i, pg in pages.items() for e in pg.get("entries") or [])
    if not pack.get("maps"):
        # Game derived pages exist only in the deploy form; their tiles are dropped until then.
        PAGE_IDS.update({"sessions", "trades", "equipment"})
    by_type = lambda t: next((pg for pg in pages.values() if pg.get("type") == t), None)
    for pg in pages.values():
        if pg.get("type") == "checklist":
            check_challenges(pg, ms, maps)
        elif pg.get("type") == "items":
            check_equipment(root, pg, maps)
    check_party(root, by_type("roster"))
    for mp in pack.get("maps", []):
        check_map(root, mp, maps)
    check_alts(pack.get("maps", []))
    check_overview(root, pack.get("overview"), maps)
    check_strings(root, pack, cats, ms, st, ac, maps)

    if "home" in pack:
        check_home(root, pack["home"], cats)

    icon = pack.get("icon")
    if icon:
        p = root / icon
        if not p.is_file():
            err(f"icon {icon} missing")
        elif png_size(p) is None:
            err(f"icon {icon} is not a PNG")
        elif png_size(p) != (512, 512):
            err(f"icon {icon} is {png_size(p)}, expected 512x512")

    # Mobile limits from spec 3.3.
    if len(ms) > 2000 or len(st) > 500 or len(ac) > 500:
        err("catalogue over server limits")

    for w in warnings:
        print("warning:", w)
    if errors:
        print("INVALID")
        for e in errors:
            print(" -", e)
        return 1
    print(f"OK: {pack['id']}: {len(cats)} categories, {len(ms)} milestones, "
          f"{len(st)} stats, {len(ac)} achievements, {len(maps)} maps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
