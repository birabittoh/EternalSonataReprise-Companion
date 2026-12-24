"""Builds the pack's `maps` list and the per-map marker files from the data
tools/extract_maps.py and tools/extract_map_entities.py leave in
pack/maps/<release>/ (one folder per release, 360 and ps3). Called by
gen_pack.py with --with-maps. Everything it reads or writes here is game
derived and gitignored.

A map id present in both releases becomes one entry when the two agree and one
entry per release (`variants`) when they differ. Images that only differ by a
few pixels of float noise count as the same; markers that differ inside an
otherwise shared map carry their own `variants`."""
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

import i18n_ui
import l10n

try:
    import numpy as np
    from PIL import Image
except ImportError:  # only the pixel tolerance needs them
    np = Image = None

OTHER = "Other"
RELEASES = ("360", "ps3")        # the first one is the default variant
RAW_ITEM = re.compile(r"^item \d+$")  # the label already carries the item name
HASHED = re.compile(r"^[a-z0-9]+(\.[0-9a-f]{8})?\.(webp|json)$")
# Re-exported meshes drift by a float or two; this much of a difference is not a change.
NOISE_LEVEL, NOISE_SHARE = 90, 0.0005


def group_of(area_id, title):
    # Unnamed areas get their id in capitals as the title.
    if title.upper() == area_id.upper() or not title:
        return OTHER
    return title.split(":")[0].strip() or OTHER


def load_areas(d):
    """A release's areas.json without the stages only cutscenes enter: outside
    Mysterious Unison, a map with no passage cannot be walked to."""
    areas = json.loads((d / "areas.json").read_text(encoding="utf-8"))
    ents_f = d / "entities.json"
    if not ents_f.is_file():
        return areas
    ents = json.loads(ents_f.read_text(encoding="utf-8"))
    return {i: a for i, a in areas.items()
            if i.startswith("uns") or any(e.get("kind") == "passage" for e in ents.get(i, []))}


def same_image(a, b):
    if a.read_bytes() == b.read_bytes():
        return True
    if np is None:
        return False
    ia, ib = Image.open(a).convert("RGBA"), Image.open(b).convert("RGBA")
    if ia.size != ib.size:
        return False
    d = np.abs(np.asarray(ia, int) - np.asarray(ib, int)).max(axis=2)
    return (d > NOISE_LEVEL).mean() <= NOISE_SHARE


def write_hashed(maps_dir, area_id, data, ext, keep):
    name = f"{area_id}.{hashlib.sha1(data).hexdigest()[:8]}.{ext}"
    if not (maps_dir / name).exists():
        (maps_dir / name).write_bytes(data)
    keep.add(name)
    return name


# --- score piece sessions ---------------------------------------------------

HELD_FIRST = 2048           # flag 2048 + n: the loaded save holds score piece n
PIECE_ITEMS = range(350, 382)


def piece_id(n):
    return f"score_piece_{n:02d}"


def load_sessions(rel_dir):
    f = rel_dir / "sessions.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def session_name(s):
    return l10n.L(s["name"], s.get("name_tr")) if s.get("name") else l10n.L(f"Session {s['session']}")


def session_label(s):
    return l10n.fmt("session_named", session_name(s)) if s.get("name") else "Score piece session"


def session_flags(s):
    return sorted({r["flag"] for r in s["rewards"] if r.get("flag")})


def session_spots(sessions, area_id):
    """[(session, marker)] of the sessions held in an area."""
    return [(s, m) for s in sessions.values() for m in s["markers"] if m["map"] == area_id and "px" in m]


def markers_of(area_id, a, entities, have, sessions=None, rel="360"):
    t = a["transform"]
    out = []
    spots = session_spots(sessions or {}, area_id)
    by_obj = {m.get("obj"): s for s, m in spots if m.get("obj") is not None}
    tagged = set()
    for e in entities.get(area_id, []):
        m = {"x": round(t["sx"] * e["x"] + t["ox"]), "y": round(t["sz"] * e["z"] + t["oz"]),
             "kind": e["kind"], "title": e["label"]}
        detail = e.get("detail")
        if detail and not RAW_ITEM.match(detail):
            m["detail"] = detail
        if e.get("dest") in have:
            m["dest"] = e["dest"]
        if e.get("flag"):
            m["flag"] = e["flag"]
        icon = item_icon(rel, e.get("item")) if e["kind"] == "chest" else None
        if icon:
            m["icon"] = icon
        if e.get("object_id") is not None:
            m["object_id"] = e["object_id"]
        s = by_obj.get(e.get("object_id")) if e["kind"] == "npc" else None
        if s and session_flags(s):
            m["flags"] = session_flags(s)
            m["focus"] = f"session_{s['session']:02d}"
            tagged.add(s["session"])
        out.append(m)
    # Sessions held across a counter are examine spots, not NPC markers.
    for s, sm in spots:
        if s["session"] in tagged or not session_flags(s):
            continue
        out.append({"x": round(sm["px"]), "y": round(sm["py"]), "kind": "npc", "title": str(session_label(s)),
                    "flags": session_flags(s), "focus": f"session_{s['session']:02d}"})
    return out


# The game's item names, as its menus show them, keyed by item id - 1 (the
# game repo's guest data; the PS3 release has its own table).
GAME = Path(os.environ.get("ES_REPO") or Path(__file__).resolve().parent.parent.parent / "EternalSonataReprise")
ITEM_TABLES = {"360": GAME / "src" / "guest_data" / "text" / "items.txt",
               "ps3": GAME / "src" / "guest_data" / "ps3" / "text" / "items.txt"}
ITEM_LANGS = {"USA": "en", "ITA": "it", "FRA": "fr", "DEU": "de", "ESP": "es", "JPN": "ja"}
_item_cache = {}


def item_names(rel):
    """{item id: L name} for a release, from the game's own item table. The
    scripts' text does not always match it (some chests and sessions name
    item 212 differently in Italian), so this wins wherever an id is known."""
    if rel in _item_cache:
        return _item_cache[rel]
    f = ITEM_TABLES.get(rel)
    by_lang = {}
    if f and f.is_file():
        lang = None
        for line in f.read_text(encoding="utf-8").splitlines():
            head = re.fullmatch(r"\[(\w+)\]", line)
            if head:
                lang = ITEM_LANGS.get(head.group(1))
                continue
            idx, sep, name = line.partition("\t")
            if lang and sep and idx.isdigit() and name.strip():
                name = re.sub(r"<#(\d+)>", lambda m: chr(int(m.group(1))), name).strip()
                by_lang.setdefault(lang, {})[int(idx) + 1] = name
    en = by_lang.get("en", {})
    out = {i: l10n.L(n, {c: t[i] for c, t in by_lang.items() if c != "en" and i in t}) for i, n in en.items()}
    _item_cache[rel] = out
    return out


def rename_items(ents, names):
    """Chest and hidden item labels with the game's item name, in place."""
    for items in ents.values():
        for e in items:
            name = names.get(e.get("item")) if isinstance(e.get("item"), int) else None
            if not name:
                continue
            for tpl in ("chest_named", "hidden_named"):
                if unwrap(l10n.TPL[tpl]["en"], e["label"]):
                    label = l10n.fmt(tpl, name)
                    e["label"] = str(label)
                    e["tr"] = {**e.get("tr", {}), **{c: {**e.get("tr", {}).get(c, {}), "label": v["label"]}
                                                      for c, v in l10n.tr_of(label).items()}}
                    break
    return ents


ICONS = Path(__file__).resolve().parent.parent / "pack" / "assets" / "items"
_icon_cache = {}


def item_icon(rel, item):
    """Pack relative icon of an item in a release (tools/extract_assets.py), or None."""
    if rel not in _icon_cache:
        f = ICONS / "icons.json"
        _icon_cache[rel] = json.loads(f.read_text(encoding="utf-8")).get(rel, {}) if f.is_file() else {}
    icon = _icon_cache[rel].get(str(item))
    return f"assets/items/{icon}.png" if icon and (ICONS / f"{icon}.png").is_file() else None


def unwrap(tpl, text):
    """The {0} of a one placeholder template, or None when text does not fit it."""
    pre, post = tpl.split("{0}")
    if text.startswith(pre) and text.endswith(post) and len(text) > len(pre) + len(post):
        return text[len(pre):len(text) - len(post)]
    return None


def reward_name(g, names):
    """A reward's item name: the game's name for that item, else the session's own text."""
    if g.get("item") in names:
        return names[g["item"]]
    if g.get("name"):
        return l10n.L(g["name"], g.get("tr"))
    return None


def session_entry(s, have, names=None, rel="360"):
    """One challenges entry for a release's session record."""
    names = names or {}
    rewards = []
    for r in s["rewards"]:
        if not r.get("item") and not r.get("gold"):
            continue
        out = {"tier": r["grade"], "items": [piece_id(n) for n in r["pieces"]]}
        if r.get("item") in PIECE_ITEMS:
            out["milestone"] = piece_id(r["item"] - 349)
        else:
            name = reward_name(r, names)
            out["title"] = str(name) if name else (f"{r['gold']} G" if r.get("gold") else f"Item {r.get('item')}")
        instead = reward_name(r.get("instead") or {}, names)
        if instead:
            out["instead"] = str(instead)
        if r.get("flag"):
            out["flag"] = r["flag"]
        icon = item_icon(rel, r.get("item"))
        if icon:
            out["icon"] = icon
        rewards.append(out)
    markers = [{"map_id": m["map"], "x": round(m["px"]), "y": round(m["py"])}
               for m in s["markers"] if "px" in m and m["map"] in have]
    e = {"id": f"session_{s['session']:02d}", "title": str(session_name(s))}
    if s["markers"]:
        e["subtitle"] = s["markers"][0]["title"]
    if markers:
        e["markers"] = markers
    e["rewards"] = rewards
    return e


def challenges(maps_dir):
    """The pack's `challenges` block from each release's sessions.json, or None.
    Markers and rewards one release lacks carry their own `variants`."""
    per = {}
    for rel in RELEASES:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        have = {i for i in load_areas(d) if (d / f"{i}.webp").is_file()}
        for s in load_sessions(d).values():
            e = session_entry(s, have, item_names(rel), rel)
            per.setdefault(e["id"], {})[rel] = e
    if not per:
        return None
    rels = [r for r in RELEASES if any(r in v for v in per.values())]
    entries = []
    for sid in sorted(per):
        by_rel = per[sid]
        first = by_rel[next(r for r in rels if r in by_rel)]
        e = {k: v for k, v in first.items() if k not in ("markers", "rewards")}
        mk = merge_markers({r: by_rel[r].get("markers", []) for r in rels if r in by_rel})
        if mk:
            e["markers"] = mk
        e["rewards"] = merge_markers({r: by_rel[r]["rewards"] for r in rels if r in by_rel})
        if len(by_rel) < len(rels):
            e["variants"] = [r for r in rels if r in by_rel]
        entries.append(e)
    return {
        "title": "Score piece sessions",
        "description": SESSIONS_TEXT,
        "items_title": "Score Pieces",
        "labels": {piece_id(n): str(n) for n in range(1, 33)},
        "held": {piece_id(n): HELD_FIRST + n for n in range(1, 33)},
        "entries": entries,
    }


# --- trading quests -----------------------------------------------------------

TRADES_TEXT = ("Two chains of trades, each step needing the item from the one before. "
               "The ticks follow the loaded save, so a new Encore run starts over.")
TRADE_TEXT = {"photos": "20 monster photos", "accepted": "Photo request accepted",
              "rested": "Rested at the hotel", "seal": "Seal opened"}


def trade_text(v):
    """An authored string of i18n_ui.TEXT with its translations."""
    en = TRADE_TEXT[v]
    return l10n.L(en, dict(zip(l10n.CODES, i18n_ui.TEXT[en])))


def load_trades(rel_dir):
    f = rel_dir / "trades.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []


def trade_place(t):
    """`Quest 1, <area>` of a trade."""
    m = t["markers"][0]
    tr = {c: v["label"] for c, v in m.get("tr", {}).items()}
    # A name that is the same in a language has no translation; the English stands in.
    return l10n.fmt("trade_place", t["quest"], l10n.L(m["title"], {c: tr.get(c, m["title"]) for c in l10n.CODES}))


def trade_pins(t, have):
    return [{"map_id": m["map"], "x": round(m["px"]), "y": round(m["py"])}
            for m in t["markers"] if "px" in m and m["map"] in have]


def trade_entry(t, have, rel, texts, source):
    """One checklist entry: the item needed (ticked by the trade in `source` that
    gives it), the steps in order, the item received last."""
    names = item_names(rel)

    def name(v):
        return trade_text(v) if v in TRADE_TEXT else names.get(v) or f"Item {v}"

    def step(title, flag, item=None):
        texts.append(title)
        r = {"title": str(title), "flag": flag, "tier": len(rewards) + 1, "items": []}
        icon = item_icon(rel, item) if isinstance(item, int) else None
        if icon:
            r["icon"] = icon
        if isinstance(item, int):
            r["item"] = str(item)      # build_pages turns it into a link
        rewards.append(r)

    rewards = []
    handed_over = {s["item"] for s in t["steps"]}
    for v in t["take"]:
        if isinstance(v, int) and v not in handed_over:
            step(l10n.fmt("trade_needs", name(v)), source.get(v, t["flag"]), v)
    for s in t["steps"]:
        handed = s["kind"] == "handed"
        step(l10n.fmt("trade_handed", name(s["item"])) if handed else trade_text(s["kind"]), s["flag"], s["item"])
    step(name(t["give"]), t["flag"], t["give"])
    title = l10n.changed(l10n.join(name(v) for v in t["take"]), name(t["give"]))
    subtitle = trade_place(t)
    texts += [title, subtitle]
    e = {"id": t["id"], "title": str(title), "subtitle": str(subtitle)}
    markers = trade_pins(t, have)
    if markers:
        e["markers"] = markers
    e["rewards"] = rewards
    return e


def trades(maps_dir, texts=None):
    """The `trades` checklist page from each release's trades.json, or None."""
    texts = texts if texts is not None else []
    per = {}
    for rel in RELEASES:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        have = {i for i in load_areas(d) if (d / f"{i}.webp").is_file()}
        rows = load_trades(d)
        source = {t["give"]: t["flag"] for t in rows}
        for t in rows:
            per.setdefault(t["id"], {})[rel] = trade_entry(t, have, rel, texts, source)
    if not per:
        return None
    rels = [r for r in RELEASES if any(r in v for v in per.values())]
    entries = []
    for tid in sorted(per):
        by_rel = per[tid]
        e = dict(by_rel[next(r for r in rels if r in by_rel)])
        mk = merge_markers({r: v.get("markers", []) for r, v in by_rel.items()})
        if mk:
            e["markers"] = mk
        e["rewards"] = merge_markers({r: v["rewards"] for r, v in by_rel.items()})
        if len(by_rel) < len(rels):
            e["variants"] = [r for r in rels if r in by_rel]
        entries.append(e)
    return {"title": "Trading quests", "description": TRADES_TEXT, "entries": entries}


def trade_items(maps_dir, texts=None):
    """The `trade_items` items page: every traded item that is not equipment,
    with the trade that gives it or the enemy that drops it, or None."""
    texts = texts if texts is not None else []
    per = {}
    for rel in RELEASES:
        d = maps_dir / rel
        rows = load_trades(d)
        if not rows or not (d / "areas.json").is_file() or not (d / "equipment.json").is_file():
            continue
        have = {i for i in load_areas(d) if (d / f"{i}.webp").is_file()}
        quest = {}
        for t in rows:
            for v in t["take"] + [t["give"]]:
                if isinstance(v, int):
                    quest.setdefault(v, t["quest"])
        eq, found = equipment_sources(d, set(quest))
        gear = {i["id"] for i in eq["items"]}
        for order, (item, q) in enumerate(quest.items(), 1):
            if item in gear:
                continue
            title = item_names(rel).get(item) or f"Item {item}"
            sources = []
            for t in rows:
                if t["give"] == item:
                    where = trade_place(t)
                    texts.append(where)
                    sources.append({"kind": "trade", "title": str(where), "flag": t["flag"],
                                    "link": {"page": "trades", "id": t["id"]}, "markers": trade_pins(t, have)})
            for s in found.get(item, []):
                if s["kind"] != "give":        # the trade itself, seen as an NPC give
                    texts.append(s["title"])
                    sources.append({**s, "title": str(s["title"])})
            texts.append(title)
            e = {"id": str(item), "title": str(title), "group": f"quest_{q}", "order": order, "sources": sources}
            icon = item_icon(rel, item)
            if icon:
                e["icon"] = icon
            per.setdefault(item, {})[rel] = e
    if not per:
        return None
    rels = [r for r in RELEASES if any(r in v for v in per.values())]
    entries = []
    for by_rel in per.values():
        e = dict(by_rel[next(r for r in rels if r in by_rel)])
        e["sources"] = merge_markers({r: v["sources"] for r, v in by_rel.items()})
        if len(by_rel) < len(rels):
            e["variants"] = [r for r in rels if r in by_rel]
        entries.append(e)
    return {"title": "Trade items", "groups": [{"id": f"quest_{q}", "title": f"Quest {q}"} for q in (1, 2)],
            "entries": entries}


# --- equipment ---------------------------------------------------------------

EQUIP_GROUPS = (("weapon", "Weapons"), ("armor", "Armor"), ("accessory", "Accessories"))


def char_name(name):
    """A character's name as the game shows it, in every language."""
    row = i18n_ui.CHARACTERS[name.lower()]
    return l10n.L(name, {c: i18n_ui.pick(row, c) for c in l10n.CODES})


def area_title(a):
    return l10n.L(a["title"], a.get("title_tr"))


def entity_name(e):
    """An entity's label with its translations."""
    return l10n.L(e["label"], {c: t["label"] for c, t in e.get("tr", {}).items() if t.get("label")})


def enemy_drops(eq, ents, events, have, add, pin):
    """`drop` sources: each encounter's drops (equipment.json) in every area
    that can start it, pinned on the field enemies that do (entities.json)
    and unpinned where only a story battle does (events.json). A drop no
    area reaches keeps just the enemy name."""
    names = {int(k): entity_name(v) for k, v in eq.get("enemies", {}).items()}
    where = {}          # encounter -> {area: [field enemy]}
    for area_id, items in ents.items():
        if area_id in have:
            for e in items:
                if e["kind"] == "enemy":
                    for n in e.get("encounters") or []:
                        where.setdefault(n, {}).setdefault(area_id, []).append(e)
    for area_id, ev in events.items():
        if area_id in have:
            for n in ev.get("battles", []):
                where.setdefault(n, {}).setdefault(area_id, [])
    placed, loose = set(), []
    for n, enc in eq.get("encounters", {}).items():
        areas = where.get(int(n), {})
        changed = {b: a for a, b in enc.get("changes", [])}
        for dr in enc["drops"]:
            nid = dr.get("enemy")
            if nid in changed and nid in names and str(names.get(changed[nid], names[nid])) != str(names[nid]):
                # only the form alive at the end drops: name the change
                name = l10n.changed(names[changed[nid]], names[nid])
            else:
                who = [nid] if nid else [i for i in enc["enemies"] if i not in changed]
                who = [names[i] for i in dict.fromkeys(who) if i in names]
                if not who:
                    continue
                name = l10n.join(who)
            if not areas:
                loose.append((dr["item"], name))
            for area_id, foes in areas.items():
                title = l10n.join([name, area_title(have[area_id])])
                placed.add((dr["item"], str(name)))
                for e in foes or [None]:
                    add(dr["item"], "drop", title, marker=e and pin(area_id, e))
    for item, name in loose:
        if (item, str(name)) not in placed:
            add(item, "drop", name)


def equipment_sources(d, wanted=None):
    """(equipment.json, {item id: [source]}) of one release, with L titles.
    `wanted` picks the item ids, the equipment by default."""
    eq = json.loads((d / "equipment.json").read_text(encoding="utf-8"))
    areas = merged_areas(d, load_areas(d))
    have = {i: a for i, a in areas.items() if (d / f"{image_name(areas, i)}.webp").is_file()}
    ents_file = d / "entities.json"
    ents = merged_entities(d, json.loads(ents_file.read_text(encoding="utf-8")) if ents_file.is_file() else {})
    unison = unison_specs(d)
    wanted = wanted or {i["id"] for i in eq["items"]}
    out = {}

    def add(item, kind, title, flag=None, challenge=None, marker=None):
        if item not in wanted:
            return
        src = {"kind": kind, "title": title}
        if flag:
            src["flag"] = flag
        if challenge:
            src["challenge"] = challenge
        mine = out.setdefault(item, [])
        same = next((x for x in mine if all(x.get(k) == src.get(k) for k in ("kind", "title", "flag", "challenge"))), None)
        if same is None:
            same = dict(src, markers=[])
            mine.append(same)
        if marker and marker not in same["markers"]:
            same["markers"].append(marker)

    def pin(area_id, e):
        t = have[area_id]["transform"]
        return {"map_id": area_id, "x": round(t["sx"] * e["x"] + t["ox"]), "y": round(t["sz"] * e["z"] + t["oz"])}

    stock = {}
    for shop, items in eq["shops"].items():
        for it in items:
            stock.setdefault(it, set()).add(int(shop))
    listed = set()      # (item, flag) already a chest or session source
    for area_id, items in ents.items():
        if area_id not in have:
            continue
        for e in items:
            if e["kind"] == "chest" and isinstance(e.get("item"), int):
                kind = "unison" if area_id in unison else "hidden" if e.get("detail") == "sparkle" else "chest"
                add(e["item"], kind, area_title(have[area_id]), e.get("flag"), marker=pin(area_id, e))
                listed.add((e["item"], e.get("flag")))
    for s in load_sessions(d).values():
        marks = [{"map_id": m["map"], "x": round(m["px"]), "y": round(m["py"])}
                 for m in s["markers"] if "px" in m and m["map"] in have]
        for r in s["rewards"]:
            for g in (r, r.get("instead") or {}):
                if g.get("item"):
                    for m in marks or [None]:
                        add(g["item"], "session", session_name(s), g.get("flag"),
                            f"session_{s['session']:02d}", m)
                    listed.add((g["item"], g.get("flag")))
    for area_id, items in ents.items():
        if area_id not in have:
            continue
        for e in items:
            ids = set(e.get("shops") or ([e["shop"]] if e.get("shop") else []))
            if ids:
                title = l10n.join([entity_name(e), area_title(have[area_id])])
                for it, shops in stock.items():
                    if shops & ids:
                        add(it, "shop", title, marker=pin(area_id, e))
            for g in e.get("gives", []):
                if g["flag"] and (g["item"], g["flag"]) in listed:
                    continue
                title = (l10n.join([entity_name(e), area_title(have[area_id])]) if e["kind"] in ("npc", "shop")
                         else area_title(have[area_id]))
                add(g["item"], "give", title, g["flag"], marker=pin(area_id, e))
    f = d / "events.json"
    events = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    enemy_drops(eq, ents, events, have, add, pin)
    for area_id, ev in events.items():
        if area_id in have:
            for g in ev.get("gives", []):
                if not (g["flag"] and (g["item"], g["flag"]) in listed):
                    add(g["item"], "give", area_title(have[area_id]), g["flag"])
    for row in eq["start"]:
        for it in row["items"]:
            add(it, "start", l10n.fmt("start_gear", char_name(row["name"])))
    return eq, out


def equipment(maps_dir, texts=None):
    """The pack's `equipment` block from each release's equipment.json joined with
    its entities, unison and sessions files, or None. Entries, sources and
    markers one release lacks carry their own `variants`. `texts`, when given,
    collects every translatable L for strings(). Prints the ids no source
    reaches, per release."""
    per, srcs = {}, {}
    for rel in RELEASES:
        d = maps_dir / rel
        if not ((d / "areas.json").is_file() and (d / "equipment.json").is_file()):
            continue
        eq, found = equipment_sources(d)
        names = item_names(rel)
        srcs[rel] = found
        # Rows named "None" are dummies with the equipment bit set; nothing gives them.
        eq["items"] = [r for r in eq["items"] if str(names.get(r["id"])) != "None"]
        for row in eq["items"]:
            e = {"id": str(row["id"]), "title": names.get(row["id"]) or f"Item {row['id']}",
                 "group": EQUIP_GROUPS[row["category"] - 1][0], "order": row["id"]}
            icon = item_icon(rel, row["id"])
            if icon:
                e["icon"] = icon
            if row["owners"]:
                e["owners"] = [char_name(n) for n in row["owners"]]
            per.setdefault(row["id"], {})[rel] = e
        lost = sorted(r["id"] for r in eq["items"] if not found.get(r["id"]))
        if texts is None:
            print(f"equipment without a source ({rel}): {len(lost)}: {' '.join(map(str, lost))}")
    if not per:
        return None
    rels = list(srcs)
    entries = []
    for item in sorted(per):
        by_rel = per[item]
        have_rels = [r for r in rels if r in by_rel]
        e = dict(by_rel[have_rels[0]])
        merged = {}
        for r in have_rels:
            for sc in srcs[r].get(item, []):
                k = key({x: sc[x] for x in ("kind", "title", "flag", "challenge") if x in sc})
                merged.setdefault(k, {})[r] = sc
        sources = []
        for by in merged.values():
            sc = dict(by[next(iter(by))])
            mk = merge_markers({r: v["markers"] for r, v in by.items()})
            sc.pop("markers")
            if mk:
                sc["markers"] = mk
            if len(by) < len(have_rels):
                sc["variants"] = list(by)
            sources.append(sc)
        e["sources"] = sources
        if len(have_rels) < len(rels):
            e["variants"] = have_rels
        diff = {r: by_rel[r].get("owners", []) for r in have_rels if by_rel[r].get("owners", []) != e.get("owners", [])}
        if diff:
            e["variant_owners"] = diff
        entries.append(e)
    if texts is not None:
        for e in entries:
            texts.extend([e["title"]] + e.get("owners", []) + [o for v in e.get("variant_owners", {}).values() for o in v] + [s["title"] for s in e["sources"]])
    block = {"title": "Equipment", "groups": [{"id": g, "title": t} for g, t in EQUIP_GROUPS], "entries": entries}
    return json.loads(json.dumps(block))   # plain str everywhere


# --- party -------------------------------------------------------------------

PORTRAITS = Path(__file__).resolve().parent.parent / "pack" / "assets" / "portraits"


def merge_ordered(per_release):
    """One list from {release: [entry]} whose entries filtered by a release
    give back that release's list in its order: entries equal in every release
    appear once, the rest once per release with their own `variants`."""
    rels = list(per_release)
    if len(rels) == 1:
        return list(per_release[rels[0]])
    a, b = (per_release[r] for r in rels[:2])
    # Longest common subsequence: the shared entries keep one position each.
    lcs = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) - 1, -1, -1):
        for j in range(len(b) - 1, -1, -1):
            lcs[i][j] = lcs[i + 1][j + 1] + 1 if a[i] == b[j] else max(lcs[i + 1][j], lcs[i][j + 1])
    out, i, j = [], 0, 0
    while i < len(a) or j < len(b):
        if i < len(a) and j < len(b) and a[i] == b[j]:
            out.append(a[i])
            i, j = i + 1, j + 1
        elif j >= len(b) or (i < len(a) and lcs[i + 1][j] >= lcs[i][j + 1]):
            out.append({**a[i], "variants": [rels[0]]})
            i += 1
        else:
            out.append({**b[j], "variants": [rels[1]]})
            j += 1
    return out


def party(maps_dir, texts=None):
    """The pack's `party` block from each release's magic.json, or None: every
    character with their magic in the game's display order. A magic whose
    level, echo cost or name differs between releases is listed once per
    release. `texts`, when given, collects the names for strings()."""
    per = {}
    for rel in RELEASES:
        f = maps_dir / rel / "magic.json"
        if f.is_file():
            for c in json.loads(f.read_text(encoding="utf-8"))["characters"]:
                per.setdefault(c["character"], {})[rel] = c
    if not per:
        return None
    rels = [r for r in RELEASES if any(r in v for v in per.values())]
    characters = []
    for num in sorted(per):
        by_rel = per[num]
        first = by_rel[next(r for r in rels if r in by_rel)]
        name = l10n.L(first["name"], first["tr"])
        for r, c in by_rel.items():
            if (c["name"], c["tr"]) != (first["name"], first["tr"]):
                print(f"note: character {num} is named differently in {r}: {c['name']} {c['tr']}")
        own = i18n_ui.CHARACTERS.get(first["name"].lower())
        wrong = {c: (i18n_ui.pick(own, c), name.in_lang(c)) for c in l10n.CODES
                 if own and name.in_lang(c) and i18n_ui.pick(own, c) != name.in_lang(c)}
        if not own or wrong:
            print(f"warning: i18n_ui.CHARACTERS disagrees with the game for {first['name']}: {wrong or 'missing'}")
        cid = first["id"]
        e = {"id": cid, "name": str(name), "portrait": f"assets/portraits/{cid}.webp", "joined": f"joined_{cid}"}
        if (PORTRAITS / f"{cid}_big.webp").is_file():
            e["portrait_big"] = f"assets/portraits/{cid}_big.webp"
        if len(by_rel) < len(rels):
            e["variants"] = [r for r in rels if r in by_rel]
        magic = {}
        for r, c in by_rel.items():
            magic[r] = []
            for m in c["magic"]:
                x = {"id": m["id"], "name": m["name"], "kind": m["kind"], "level": m["level"]}
                if m["echoes"]:
                    x["echoes"] = m["echoes"]
                magic[r].append(x)
                if texts is not None:
                    texts.append(l10n.L(m["name"], m.get("tr")))
        e["magic"] = merge_ordered(magic)
        if texts is not None:
            texts.append(name)
        characters.append(e)
    return {"title": "Party", "characters": characters}


SESSIONS_TEXT = ("Pick a score piece to play along with these NPCs. Each result gives its own "
                 "reward once, and you can play again as often as you like.")


def unison_specs(d):
    f = d / "unison.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def image_name(areas, area_id):
    return areas[area_id].get("image_of", area_id)


def merged_areas(d, areas):
    """areas.json plus one entry per Mysterious Unison node, reusing the layout
    image and transform."""
    out = dict(areas)
    for nid, spec in unison_specs(d).items():
        lid = spec.get("layout")
        base = areas.get(lid)
        if not base or not (d / f"{lid}.webp").is_file():
            continue
        out[nid] = {"title": spec.get("title") or nid.upper(),
                    "width": base["width"], "height": base["height"],
                    "transform": base["transform"], "image_of": lid}
    return out


def merged_entities(d, ents):
    out = dict(ents)
    for nid, spec in unison_specs(d).items():
        lid = spec.get("layout")
        if lid and (d / f"{lid}.webp").is_file():
            out[nid] = spec.get("markers", [])
    return out


def key(m):
    return json.dumps(m, sort_keys=True)


ALT = {"day": ("Day", "sun", 0), "evening": ("Evening", "sunset", 1), "night": ("Night", "moon", 2)}
ALT_IOU = 0.9


def world_rect(a):
    t = a["transform"]
    return (-t["ox"] / t["sx"], -t["oz"] / t["sz"],
            (a["width"] - t["ox"]) / t["sx"], (a["height"] - t["oz"]) / t["sz"])


def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


# Places whose layout changes in play, one map per state. Fort Fermata's switches
# slide a room along the central corridor; each half exists once per position, the
# last with the room in the other half.
LAYOUTS = [
    ("fmt02", [("fmt02", "Room at the west end"), ("fmt10", "Room near the center"),
               ("fmt12", "Room in the east half")]),
    ("fmt03", [("fmt03", "Room at the east end"), ("fmt11", "Room near the center"),
               ("fmt13", "Room in the west half")]),
    # Agogo Forest: the 01/02 set is two pockets with no way to the village (the
    # party split on the first trip), the 03/04 set one road from Ritardando.
    ("agn01", [("agn01", "First visit"), ("agn03", "Later visits")]),
    ("agn02", [("agn02", "First visit"), ("agn04", "Later visits")]),
    ("ags01", [("ags01", "First visit"), ("ags03", "Later visits")]),
    ("ags02", [("ags02", "First visit"), ("ags04", "Later visits")]),
]

# Lighting the classifier misreads. Glissando Cliffs 01..04 join the evening
# Forte City (ftm02) and have a peach fog but no orange sun.
TIME_FIX = {"gls01": "evening", "gls02": "evening", "gls03": "evening", "gls04": "evening"}


def alt_groups(areas):
    """{map id: alt entry} for the day, evening and night versions of one place:
    same English title, world rectangles overlapping by IoU >= 0.9, a different
    `time` each. Where a set repeats a time, the member of each time that best
    matches the others is kept (the rest stay plain maps)."""
    areas = {i: dict(a, time=TIME_FIX.get(i, a.get("time"))) for i, a in areas.items()}
    cand = {i: a for i, a in areas.items()
            if a.get("time") in ALT and "image_of" not in a and not i.startswith("uns") and a.get("title")}
    rect = {i: world_rect(a) for i, a in cand.items()}
    by_title = {}
    for i in sorted(cand):
        by_title.setdefault(cand[i]["title"], []).append(i)
    out = {}
    for ids in by_title.values():
        left = list(ids)
        while left:
            seed = left.pop(0)
            comp = [seed] + [i for i in left if iou(rect[seed], rect[i]) >= ALT_IOU]
            left = [i for i in left if i not in comp]
            score = lambda i: sum(iou(rect[i], rect[j]) for j in comp if cand[j]["time"] != cand[i]["time"])
            best = {}
            for i in comp:
                t = cand[i]["time"]
                if t not in best or score(i) > score(best[t]):
                    best[t] = i
            mem = sorted(best.values(), key=lambda i: ALT[cand[i]["time"]][2])
            if len(mem) < 2:
                continue
            for i in mem:
                label, icon, order = ALT[cand[i]["time"]]
                out[i] = {"group": mem[0], "label": label, "icon": icon, "order": order}
    for group, members in LAYOUTS:
        have = [(i, label) for i, label in members if i in areas]
        if len(have) < 2:
            continue
        for order, (i, label) in enumerate(have):
            out[i] = {"group": have[0][0], "label": label, "order": order}
    return out


def merge_markers(per_release):
    """per_release: {release: [marker]}. Markers every given release has stay as
    they are; the others get the variants that have them. Identical markers
    are counted, not collapsed."""
    rels = list(per_release)
    counts = {r: {} for r in rels}
    for r, ms in per_release.items():
        for m in ms:
            counts[r][key(m)] = counts[r].get(key(m), 0) + 1
    out, first = [], {}
    for r in rels:
        for m in per_release[r]:
            first.setdefault(key(m), m)
    for k, m in first.items():
        for n in range(1, max(c.get(k, 0) for c in counts.values()) + 1):
            has = [x for x in rels if counts[x].get(k, 0) >= n]
            out.append(m if len(has) == len(rels) else {**m, "variants": has})
    return out


def build(maps_dir):
    """Writes maps_dir/<id>.<hash>.{webp,json} files and returns the list of pack
    maps, or None when no release has an areas.json."""
    data = {}
    for rel in RELEASES:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        areas = merged_areas(d, load_areas(d))
        ents_file = d / "entities.json"
        ents = rename_items(merged_entities(d, json.loads(ents_file.read_text(encoding="utf-8"))
                                            if ents_file.is_file() else {}), item_names(rel))
        have = {i for i in areas if (d / f"{image_name(areas, i)}.webp").is_file()}
        data[rel] = (d, {i: areas[i] for i in have}, ents, have, load_sessions(d))
    if not data:
        return None
    alts = {r: alt_groups(data[r][1]) for r in data}
    rels = list(data)
    ids = sorted({i for _d, a, _e, _h, _s in data.values() for i in a})

    out, keep = [], set()
    for area_id in ids:
        present = [r for r in rels if area_id in data[r][1]]
        markers = {r: markers_of(area_id, data[r][1][area_id], data[r][2], data[r][3], data[r][4], r) for r in present}
        # Group the releases that can share one image and transform.
        groups = []
        for r in present:
            d, areas, _e, _h, _s = data[r]
            a = areas[area_id]
            for g in groups:
                gd, ga, gr = g[0]
                if (ga["transform"] == a["transform"] and ga["title"] == a["title"]
                        and alts[gr].get(area_id) == alts[r].get(area_id)
                        and same_image(gd / f"{image_name(data[r][1], area_id)}.webp",
                                       d / f"{image_name(areas, area_id)}.webp")):
                    g.append((d, a, r))
                    break
            else:
                groups.append([(d, a, r)])
        for g in groups:
            d0, a0, _r0 = g[0]
            members = [r for r in present if r in [x[2] for x in g]]
            mk = merge_markers({r: markers[r] for r in members})
            img = a0.get("image_of", area_id)
            entry = {"id": area_id, "title": a0["title"] or area_id.upper(),
                     "image": "maps/" + write_hashed(maps_dir, img, (d0 / f"{img}.webp").read_bytes(),
                                                     "webp", keep),
                     "width": a0["width"], "height": a0["height"],
                     "group": group_of(area_id, a0["title"]), "transform": a0["transform"]}
            if alts[members[0]].get(area_id):
                entry["alt"] = alts[members[0]][area_id]
            if len(present) < len(rels) or len(groups) > 1:
                entry["variants"] = members
            if mk:
                body = json.dumps(mk, ensure_ascii=False, separators=(",", ":"))
                entry["markers_src"] = "maps/" + write_hashed(maps_dir, area_id, body.encode(), "json", keep)
            out.append(entry)
    # Pack files are served with a one hour max-age, so changed content needs a
    # new name; drop the files no entry uses any more (and the old flat layout).
    for p in maps_dir.iterdir():
        if p.is_file() and HASHED.match(p.name) and p.name not in keep:
            p.unlink()
    out.sort(key=lambda m: (m["group"] == OTHER, m["group"].lower(), m["id"], m.get("variants", [])))
    return out


def located_items(rel_dir):
    """(milestone id, entry) from a release's score_pieces.json and costumes.json."""
    for name in ("score_pieces.json", "costumes.json"):
        f = rel_dir / name
        if f.is_file():
            yield from json.loads(f.read_text(encoding="utf-8")).items()


def piece_places(maps_dir):
    """{score piece milestone id: {"en" and each language code: place name}} from the
    map titles of each release's score_pieces.json. Where the releases place a piece
    in different maps of one area only the part before the colon is kept."""
    seen = {}
    for rel in RELEASES:
        f = maps_dir / rel / "score_pieces.json"
        if f.is_file():
            for mid, p in json.loads(f.read_text(encoding="utf-8")).items():
                if p.get("markers"):
                    seen.setdefault(mid, []).append(p["markers"][0])
    out = {}
    words, _ = strings(maps_dir)
    for mid, marks in seen.items():
        title = marks[0]["title"]
        if not all(m["title"] == title for m in marks):
            title = re.split(r"\s*:", title)[0]
        head = re.split(r"\s*:", title)[0]
        row = {"en": title}
        for code in l10n.CODES:
            text, groups = words[code]["text"], words[code]["groups"]
            full = text.get(title) or groups.get(title) or marks[0].get("tr", {}).get(code, {}).get("label") or title
            first = text.get(head) or groups.get(head)
            # The Japanese sub area names drop the parent: put it back.
            row[code] = f"{first}・{full}" if code == "ja" and head != title and first and not full.startswith(first) else full
        out[mid] = row
    return out


def piece_markers(maps_dir):
    """{milestone id: [marker]} from each release's score_pieces.json and costumes.json. x and y
    are pixels of the map entry that release sees (the transform it was
    extracted with); a marker one release lacks, or places elsewhere, carries
    its own `variants`. Empty when no release has the file."""
    per = {}
    for rel in RELEASES:
        areas = maps_dir / rel / "areas.json"
        if not areas.is_file():
            continue
        have = {i for i in load_areas(maps_dir / rel) if (maps_dir / rel / f"{i}.webp").is_file()}
        for mid, p in located_items(maps_dir / rel):
            for mk in p.get("markers", []):
                if mk["map"] not in have:
                    continue
                m = {"map_id": mk["map"], "x": round(mk["px"]), "y": round(mk["py"])}
                if mk.get("detail"):
                    m["detail"] = mk["detail"]
                per.setdefault(mid, {}).setdefault(rel, []).append(m)
    rels = [r for r in RELEASES if any(r in v for v in per.values())]
    out = {}
    for mid, by_rel in sorted(per.items()):
        merged = merge_markers({r: by_rel[r] for r in rels if r in by_rel})
        # merge_markers marks a marker "all variants" relative to the releases
        # given; a piece present in one release only still needs its variant.
        if len(by_rel) < len(rels):
            merged = [{**m, "variants": [r for r in rels if r in by_rel]} for m in merged]
        out[mid] = merged
    return out


def strings(maps_dir):
    """({code: {"maps", "groups", "text"}}, conflicts) from the translations the
    extractors left in pack/maps/<release>/. maps: title by map id; groups: place
    name by the English group; text: translation by exact English marker string.
    The first release (360) wins when two give different text for one string."""
    out = {c: {"maps": {}, "groups": {}, "text": {}} for c in l10n.CODES}
    votes = {c: {} for c in l10n.CODES}   # group -> {"main": Counter, "prefix": Counter}
    conflicts = []

    def put(c, en, text):
        if not text or text == en:
            return
        old = out[c]["text"].setdefault(en, text)
        if old != text:
            conflicts.append((c, en, old, text))

    for rel in RELEASES:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        # Every area votes on the group names, cutscene stages included.
        areas = merged_areas(d, json.loads((d / "areas.json").read_text(encoding="utf-8")))
        have = {i for i in areas if (d / f"{image_name(areas, i)}.webp").is_file()}
        for i in sorted(have):
            a = areas[i]
            group = group_of(i, a["title"])
            for c, t in a.get("title_tr", {}).items():
                out[c]["maps"].setdefault(i, t)
                if group == OTHER:
                    continue
                v = votes[c].setdefault(group, {"main": Counter(), "prefix": Counter()})
                if ":" not in a["title"]:
                    v["main"][t] += 1
                else:
                    head = re.split(r"\s*[:：・]\s*" if c == "ja" else r"\s*[:：]\s*", t, maxsplit=1)
                    if len(head) == 2 and head[0]:
                        v["prefix"][head[0]] += 1
        ents = d / "entities.json"
        raw_ents = json.loads(ents.read_text(encoding="utf-8")) if ents.is_file() else {}
        for area_id, items in rename_items(merged_entities(d, raw_ents), item_names(rel)).items():
            if area_id not in have:
                continue
            for e in items:
                for c, t in e.get("tr", {}).items():
                    put(c, e["label"], t.get("label"))
                    if e.get("detail") and not RAW_ITEM.match(e["detail"]):
                        put(c, e["detail"], t.get("detail"))
        for s in load_sessions(d).values():
            name, label = session_name(s), session_label(s)
            for c in l10n.CODES:
                put(c, str(name), name.in_lang(c))
                if isinstance(label, l10n.L):
                    put(c, str(label), label.in_lang(c))
            for m in s["markers"]:
                for c, t in m.get("tr", {}).items():
                    put(c, m["title"], t.get("label"))
            for r in s["rewards"]:
                for g in (r, r.get("instead") or {}):
                    name = reward_name(g, item_names(rel))
                    if isinstance(name, l10n.L):
                        for c in l10n.CODES:
                            put(c, str(name), name.in_lang(c))
        for _mid, p in located_items(d):
            for mk in p.get("markers", []):
                for c, t in mk.get("tr", {}).items():
                    if mk.get("detail"):
                        put(c, mk["detail"], t.get("detail"))
    texts = []
    equipment(maps_dir, texts)
    party(maps_dir, texts)
    trades(maps_dir, texts)
    trade_items(maps_dir, texts)
    for t in texts:
        if isinstance(t, l10n.L):
            for c in l10n.CODES:
                put(c, str(t), t.in_lang(c))
    for c in l10n.CODES:
        for group, v in votes[c].items():
            pick = v["main"] or v["prefix"]
            if pick:
                out[c]["groups"][group] = pick.most_common(1)[0][0]
    return out, conflicts
