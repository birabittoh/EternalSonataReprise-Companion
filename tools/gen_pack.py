#!/usr/bin/env python3
"""Generates pack/pack.json. Every id here is backed by a call or event listed
in docs/mapping.md; keep the two in step.

Native achievements come from tools/achievements.json, extracted from the
game's xlast.generated.h (title, description, gamerscore, secret).

It also writes pack/strings/<lang>.json (committed translations of the
catalogue, tools/i18n_ui.py) and, with --with-maps, <lang>.game.json (game
derived: achievements, map and marker text). Copy pack/strings to the server.
"""
import argparse
import json
import os
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_maps_pack
import i18n_ui
import l10n
import overview

# The Windows console code page cannot print Japanese names.
sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
GAME = Path(os.environ.get("ES_REPO") or ROOT.parent / "EternalSonataReprise")
AREA_HEADER = GAME / "src" / "area_names.generated.h"
XLAST = GAME / "src" / "xlast.generated.h"
XLAST_JA = GAME / "src" / "engine" / "achievement_text_jp.toml"
STRINGS = ROOT / "pack" / "strings"
LOCALES = {"it": "it-IT", "fr": "fr-FR", "de": "de-DE", "es": "es-ES"}  # PAL locales of the XLast


def area_slug(name):
    """Area key: the place name before the first colon, lowercased, apostrophes
    dropped, other runs of non-alphanumerics as one underscore. The game
    implements the same rule (companion_system.cpp); keep them identical."""
    place = name.split(":")[0].strip().lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "_", place).strip("_")


def load_areas(header):
    """slug -> display label from the game's English area table. Sub areas
    ("Forte City: Inn") fold into their place; unnamed event areas are skipped."""
    if not header.is_file():
        raise SystemExit(f"gen_pack: {header} not found; pass --area-header")
    text = header.read_text(encoding="utf-8")
    labels = {}
    for _, name in re.findall(r'\{"([^"]+)", "((?:[^"\\]|\\.)*)"\}', text):
        if not name:
            continue
        slug = area_slug(name)
        label = name.split(":")[0].strip()
        if labels.setdefault(slug, label) != label:
            raise SystemExit(f"gen_pack: area slug {slug!r} collides: {labels[slug]!r} vs {label!r}")
    return dict(sorted(labels.items(), key=lambda kv: kv[1].lower()))


_ap = argparse.ArgumentParser()
_ap.add_argument("--area-header", type=Path, default=AREA_HEADER)
_ap.add_argument("--with-maps", action="store_true",
                 help="add the generated maps (game derived) to pack.json; for deploying, never commit the result")
ARGS = _ap.parse_args()
AREAS = load_areas(ARGS.area_header)

CHARACTERS = [  # (id, name, secret)
    ("allegretto", "Allegretto", False), ("polka", "Polka", False), ("beat", "Beat", False),
    ("frederic", "Frederic", False), ("viola", "Viola", False), ("salsa", "Salsa", False),
    ("jazz", "Jazz", False), ("falsetto", "Falsetto", True), ("claves", "Claves", True),
    ("march", "March", False),
]
PS3_CHARACTERS = [  # only on PS3 data, hidden for the 360 release
    ("crescendo", "Crescendo", True), ("serenade", "Serenade", True),
]

categories = [
    ("party", "Party", 1), ("magic", "Magic", 5), ("scorepieces", "Score Pieces", 2),
    ("music", "Music and Piano", 3), ("photos", "Photography", 4),
    ("encore", "Encore", 6), ("general", "Journey", 7), ("costumes", "Costumes", 8),
]

ms = []


def m(id, title, desc, cat, total=0, secret=False, variants=None, image=None):
    ms.append({"id": id, "title": title, "description": desc, "category": cat,
               "total": total, "secret": secret, "order": len(ms) * 10,
               **({"variants": variants} if variants else {}),
               **({"image": image} if image else {})})


for cid, name, sec in CHARACTERS:
    m(f"joined_{cid}", f"{name} joins the party", f"Recruit {name} into the party.", "party", 0, sec)
for cid, name, sec in PS3_CHARACTERS:
    m(f"joined_{cid}", f"{name} joins the party", f"Recruit {name} into the party.", "party", 0, sec, ["ps3"])
# The total differs per release, so each has its own milestone.
m("party_roster", "The full ensemble", "Recruit all ten playable characters.", "party", 10, variants=["360"])
m("party_roster_ps3", "The full ensemble", "Recruit all twelve playable characters.", "party", 12, variants=["ps3"])

m("score_pieces", "Score Piece collection", "Find every Score Piece hidden in the world.", "scorepieces", 32)
for n in range(1, 33):
    m(f"score_piece_{n:02d}", f"Score Piece {n}", f"Find Score Piece number {n} of 32.", "scorepieces")

# PS3 only: the four costumes (no 360 release has any). Where each is found
# comes from pack/maps/ps3/costumes.json at --with-maps time.
for mid, title, desc in [
    ("costume_allegretto_2", "Allegretto's New Costume", "Found in a chest in To Coda Ruins."),
    ("costume_polka_2", "Polka's New Costume", "Found in a chest in Lament."),
    ("costume_polka_3", "Polka's New Costume 2", "Found in Polka's house in Tenuto Village."),
    ("costume_beat_2", "Beat's New Costume", "Found in a chest in Ritardando Sewers."),
]:
    m(mid, title, desc, "costumes", variants=["ps3"], image=f"assets/costumes/{mid[8:]}.webp")


m("encore_1", "Encore", "Start a second playthrough with Encore.", "encore", 0, True)
m("encore_3", "Encore, again", "Reach Encore 3.", "encore", 0, True)

stats = []


# Thresholds the app counts up to ("to the next medal").
HOUR = 3600
TIERS = {
    "play_time": [HOUR, 5 * HOUR, 10 * HOUR, 25 * HOUR, 50 * HOUR, 100 * HOUR],
    "gamerscore": [100, 250, 500, 750, 1000],
    "areas_visited": [10, 25, 50, 100, 200],
    "cutscenes_watched": [10, 25, 50, 100, 250],
    "saves_made": [5, 10, 25, 50, 100],
    "score_pieces_found": [8, 16, 24, 32],
    "piano_unlocked": [1, 3, 5, 7],
    "music_unlocked": [10, 25, 40, 62],
    "photos_taken": [5, 10, 25, 50, 100],
}


# Game art per stat: a character's level shows their face, the rest reuse the menu icons.
STAT_ICONS = {
    "play_time": "daily", "chapter": "overview", "area_time": "map", "gold": "gold",
    "gamerscore": "trophies", "areas_visited": "map", "cutscenes_watched": "cutscenes",
    "saves_made": "settings", "items_distinct": "items", "score_pieces_found": "scorepieces",
    "piano_unlocked": "music", "music_unlocked": "music", "photos_taken": "album", "costumes_found": "costumes",
}


def s(id, title, unit, cat, **extra):  # extra may hold variants
    stat = {"id": id, "title": title, "unit": unit, "category": cat, "order": len(stats) * 10}
    if id.startswith("level_"):
        stat["icon"] = f"assets/portraits/{id[6:]}.webp"
        stat["character"] = id[6:]
    elif id in STAT_ICONS:
        stat["icon"] = f"assets/icons/{STAT_ICONS[id]}.png"
    if id in TIERS:
        stat["tiers"] = TIERS.pop(id)
    # A chapter number or a level is noise as a daily change; the photo count reads as a running total.
    if id == "chapter" or id.startswith("level_"):
        stat["daily"] = False
    if id == "photos_taken":
        stat["daily_total"] = True
    stat.update(extra)
    stats.append(stat)


s("play_time", "Play time", "seconds", "general")
s("chapter", "Current chapter", "raw", "general")
s("area_time", "Time in each area", "seconds", "general",
  breakdown={"labels": "areas", "groups": {"first": "First play", "encore": "Encore"}})
s("gold", "Gold", "currency", "general")
s("gamerscore", "Gamerscore", "count", "general")
s("areas_visited", "Areas entered", "count", "general")
s("cutscenes_watched", "Cutscenes watched", "count", "general")
s("saves_made", "Saves made", "count", "general")
for cid, name, _ in CHARACTERS:
    s(f"level_{cid}", f"{name} level", "raw", "party")
for cid, name, _ in PS3_CHARACTERS:
    s(f"level_{cid}", f"{name} level", "raw", "party", variants=["ps3"])
s("score_pieces_found", "Score Pieces found", "count", "scorepieces", collection=True, total=32)
s("piano_unlocked", "Piano pieces unlocked", "count", "music")
s("music_unlocked", "Music tracks unlocked", "count", "music")
s("photos_taken", "Photos taken", "count", "photos")
s("items_distinct", "Distinct items owned", "count", "general")
s("costumes_found", "Costumes found", "count", "costumes", variants=["ps3"], collection=True, total=4)

assert not TIERS, f"tiers for unknown stats: {sorted(TIERS)}"

ach = []
for a in json.load(open(ROOT / "tools" / "achievements.json")):
    ach.append({"id": a["id"], "title": a["t"], "description": a["d"],
                "gamerscore": int(a["c"]), "secret": a["sec"] == "false",
                "icon": "assets/icons/trophies.png"})
ach.sort(key=lambda a: int(a["id"]))

# Art comes from tools/extract_assets.py into pack/assets/ (gitignored).
def tile(view, title, icon, style, category=None, variants=None):
    t = {"view": view, "title": title, "icon": f"assets/icons/{icon}.png", "style": style}
    if variants:
        t["variants"] = variants
    if category:
        t["params"] = {"category": category}
    return t


home = {
    "background": "assets/home_bg.webp",
    "logo": "assets/logo_en.webp",
    "logos": {"ja": "assets/logo_ja.webp"},
    "tile_frame": {"light": "assets/frame_light.png", "dark": "assets/frame_dark.png"},
    "tiles": [
        tile("overview", "Overview", "overview", "light"),
        tile("timeline", "Daily progress", "daily", "light"),
        tile("party", "Party", "party", "light"),
        tile("map", "Maps", "map", "light"),
        tile("goals", "Score Pieces", "scorepieces", "light", "scorepieces"),
        tile("sessions", "Score piece sessions", "sessions", "light"),
        tile("trades", "Trading quests", "items", "light"),
        tile("equipment", "Equipment", "battle", "light"),
        tile("goals", "Costumes", "costumes", "light", "costumes", ["ps3"]),
        tile("album", "Photos", "album", "light"),
        tile("photos", "Screenshots", "screenshots", "light"),
        tile("trophies", "Trophies", "trophies", "light"),
        tile("stats", "Stats", "stats", "light"),
        tile("settings", "Settings", "settings", "light"),
    ],
}

pack = {
    "schema": 1,
    "id": "eternalsonata",
    "title": "Eternal Sonata",
    "short_title": "Sonata",
    "authoritative": True,
    "play_time_stat": "play_time",
    # The preview is the picture the load menu shows, after the container's and the slot's headers.
    "cloud_save": {"max_bytes": 1048576, "slots": 10, "ext": "zip",
                   "preview": {"file": "savedata.txt", "offset": 40, "width": 320, "height": 160, "format": "argb"}},
    "community": False,
    "default_variant": "360",
    "variant_labels": {"360": "Xbox 360", "ps3": "PlayStation 3"},
    "screenshot_variants": ["full"],
    "icon": "icon-512.png",
    "theme": {"primary": "#4a5cc0", "accent": "#e9bc5c", "background": "#0b0e26",
              "surface": "#151a40", "text": "#f6f0e1", "font": "Cormorant Garamond",
              "radius": 0},
    "categories": [{"id": i, "title": t, "order": o} for i, t, o in categories],
    "labels": {"areas": AREAS},
    "milestones": ms,
    "stats": stats,
    "achievements": ach,
    "maps": [],
    "home": home,
}


def exp_levels():
    """Total EXP at which each level 1..99 starts: the game's curve (sub_821E8308), in float32 like the game."""
    f32 = lambda x: struct.unpack("f", struct.pack("f", x))[0]
    c, inc, step = 200.0, 10.0, 45.0
    out = [0]
    for _ in range(98):
        out.append(min(99_999_999, out[-1] + int(c)))
        c, inc, step = f32(c + inc), f32(inc + step), f32(step + 9)
    return out


# Where a piece of equipment comes from, by the source kinds of tools/gen_maps_pack.py.
SOURCE_KINDS = {"chest": "Chest", "hidden": "Hidden item", "unison": "Mysterious Unison", "session": "Session reward",
                "shop": "Shop", "give": "Gift", "drop": "Enemy drop", "start": "Starting gear", "trade": "Trade"}


def build_pages(party, sessions, trades, trade_items, gear):
    """recomp-companion pages: the party roster, the score piece sessions, the trading quests, the equipment and the album."""
    pages = []
    p = {"id": "party", "type": "roster", "title": "Party", "request": "party",
         "ability_kinds": [{"id": "light", "title": "Light", "icon": "sun", "shape": "circle", "color": "#e0a82e"},
                           {"id": "dark", "title": "Dark", "icon": "moon", "shape": "diamond", "color": "#8c6bd6"}],
         "ability_fields": [{"id": "echoes", "label": "Echoes"}],
         "milestones_title": "Costumes",
         "levels": exp_levels(),
         "gauges": [{"value": "hp", "max": "hp_max", "label": "HP",
                     "colors": ["#e0301e", "#f08a1c", "#e8c820", "#5fb52a"]}],
         "characters": []}
    for c in (party or {}).get("characters", []):
        ch = {k: v for k, v in c.items() if k != "magic"}
        ch["abilities"] = [{**{k: v for k, v in m.items() if k != "echoes"}, **({"fields": {"echoes": m["echoes"]}} if "echoes" in m else {})}
                           for m in c["magic"]]
        # Costume ids are costume_<character>_<n>; PS3 only, so the 360 page skips them.
        outfits = [x["id"] for x in ms if x["id"].startswith(f"costume_{ch['id']}_")]
        if outfits:
            ch["milestones"] = outfits
        p["characters"].append(ch)
    if gear:
        p["items"] = "equipment"
    pages.append(p)
    if sessions:
        # A reward that is a piece of equipment links to it, which also folds its timeline event in.
        gives = {(s["challenge"], s.get("flag")): e["id"] for e in (gear or {}).get("entries", [])
                 for s in e.get("sources", []) if s.get("kind") == "session" and "challenge" in s}
        entries = []
        for e in sessions["entries"]:
            rewards = []
            for r in e["rewards"]:
                item = gives.get((e["id"], r.get("flag")))
                rewards.append({**r, "link": {"page": "equipment", "id": item}} if item and not r.get("milestone") else r)
            entries.append({**e, "rewards": rewards})
        pages.append({"id": "sessions", "type": "checklist", **{k: v for k, v in sessions.items() if k != "entries"},
                      "events": {"kind": "reward", "label": "Session reward", "merge_s": 120},
                      "collection": {"title": "Session rewards collected", "icon": "assets/icons/sessions.png"},
                      "entries": entries})
    if trades:
        page_of = {e["id"]: page for page, block in (("trade_items", trade_items), ("equipment", gear))
                   for e in (block or {}).get("entries", [])}
        def linked(r):
            item = r.get("item")
            r = {k: v for k, v in r.items() if k != "item"}
            return {**r, "link": {"page": page_of[item], "id": item}} if item in page_of else r
        pages.append({"id": "trades", "type": "checklist", **{k: v for k, v in trades.items() if k != "entries"},
                      "entries": [{**e, "rewards": [linked(r) for r in e["rewards"]]} for e in trades["entries"]]})
        if trade_items:
            pages.append({"id": "trade_items", "type": "items", **trade_items, "kinds": SOURCE_KINDS})
    if gear:
        def source(src):
            if "challenge" not in src:
                return src
            out = {k: v for k, v in src.items() if k != "challenge"}
            if sessions:
                out["link"] = {"page": "sessions", "id": src["challenge"]}
            return out
        pages.append({"id": "equipment", "type": "items", **{k: v for k, v in gear.items() if k != "entries"},
                      "kinds": SOURCE_KINDS, "events": {"label": "Equipment"},
                      "collection": {"title": "Equipment found", "icon": "assets/icons/equipment.png"},
                      "entries": [{**e, **({"sources": [source(x) for x in e["sources"]]} if "sources" in e else {})}
                                  for e in gear["entries"]]})
    # The game sends score, grade and develop per photo; develop 1 is white, 0 developed.
    done = {"field": "develop", "max": 0}
    pages.append({"id": "album", "type": "album", "title": "Photos",
                  "fields": [{"id": "score", "format": "percent", "show_when": done},
                             {"id": "grade", "format": "label", "show_when": done,
                              "labels": {"0": {"name": "A"}, "1": {"name": "B"}, "2": {"name": "C"}}}],
                  "image": {"effects": [{"field": "develop", "kind": "veil", "color": "#ffffff"}],
                            "transition_s": 15, "save_when": done, "pending_label": "Developing"}})
    return pages


pack["pages"] = build_pages(None, None, None, None, None)
def magic_goals(party):
    """[(milestone, {code: title})]: one goal per castable magic, magic_<id>, which the game
    latches when the character learns it. Titles are the game's magic names."""
    names = {}
    for rel in gen_maps_pack.RELEASES:
        f = ROOT / "pack" / "maps" / rel / "magic.json"
        if f.is_file():
            for c in json.loads(f.read_text(encoding="utf-8"))["characters"]:
                for x in c["magic"]:
                    names.setdefault(x["id"], x.get("tr", {}))
    secret = {cid: sec for cid, _n, sec in CHARACTERS + PS3_CHARACTERS}
    rels = set(gen_maps_pack.RELEASES)
    by_id = {}
    for c in party["characters"]:
        for x in c["magic"]:
            # A magic whose level differs per release is listed once per release.
            v = set(x.get("variants") or c.get("variants") or rels)
            e = by_id.setdefault(x["id"], {"c": c, "name": x["name"], "v": set()})
            e["v"] |= v
    out = []
    for mid, e in by_id.items():
        c = e["c"]
        g = {"id": f"magic_{mid}", "title": e["name"],
             "description": i18n_ui.MAGIC_LEARNED["en"].format(name=c["name"]), "category": "magic",
             "total": 0, "secret": secret.get(c["id"], False), "order": len(ms) * 10 + len(out) * 10}
        if e["v"] != rels:
            g["variants"] = sorted(e["v"])
        tr = {code: {"title": names.get(mid, {}).get(code) or e["name"],
                     "description": i18n_ui.MAGIC_LEARNED[code].format(name=i18n_ui.pick(i18n_ui.CHARACTERS[c["id"]], code))}
              for code in l10n.CODES}
        out.append((g, tr))
    return out


PLACES = {}
MAGIC = []
if ARGS.with_maps:
    game_maps = gen_maps_pack.build(ROOT / "pack" / "maps")
    if game_maps is None:
        print("warning: pack/maps/<release>/areas.json missing, no maps (run tools/extract_maps.py per release)")
    else:
        pack["maps"] = game_maps
        world = overview.build(ROOT / "pack" / "maps", gen_maps_pack.RELEASES)
        if world:
            pack["overview"] = world
        # Piece locations are game derived too: only the deploy form has them.
        sessions = gen_maps_pack.challenges(ROOT / "pack" / "maps")
        trades = gen_maps_pack.trades(ROOT / "pack" / "maps")
        trade_items = gen_maps_pack.trade_items(ROOT / "pack" / "maps")
        gear = gen_maps_pack.equipment(ROOT / "pack" / "maps")
        members = gen_maps_pack.party(ROOT / "pack" / "maps")
        pack["pages"] = build_pages(members, sessions, trades, trade_items, gear)
        if members:
            MAGIC = magic_goals(members)
            pack["milestones"] = ms + [g for g, _tr in MAGIC]
        located = gen_maps_pack.piece_markers(ROOT / "pack" / "maps")
        for mile in pack["milestones"]:
            if mile["id"] in located:
                mile["markers"] = located[mile["id"]]
        PLACES = gen_maps_pack.piece_places(ROOT / "pack" / "maps")
        for mile in pack["milestones"]:
            if mile["id"] in PLACES:
                mile["description"] = PLACES[mile["id"]]["en"]
elif any((ROOT / "pack" / "maps" / r / "areas.json").is_file() for r in gen_maps_pack.RELEASES):
    print("note: maps left out of the committed form of pack.json; pass --with-maps to deploy them")
(ROOT / "pack" / "pack.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(pack["maps"]), "maps,", len(ms), "milestones,", len(stats), "stats,", len(ach), "achievements,", len(AREAS), "areas")


def authored_strings(code):
    """The committed translation of the catalogue, from tools/i18n_ui.py."""
    cats = {i: i18n_ui.pick(i18n_ui.CATEGORIES[i], code) for i, _t, _o in categories}
    known_chars = {cid for cid, _n, _s in CHARACTERS + PS3_CHARACTERS}
    mil = {}
    for mile in ms:
        t = i18n_ui.milestone_text(code, mile["id"], known_chars)
        if t is None:
            raise SystemExit(f"gen_pack: no {code} text for milestone {mile['id']} (tools/i18n_ui.py)")
        mil[mile["id"]] = {"title": t[0], "description": t[1]}
        if mile["id"] in PLACES:
            mil[mile["id"]]["description"] = PLACES[mile["id"]][code]
    st = {}
    for stat in stats:
        sid = stat["id"]
        if sid.startswith("level_") and sid[6:] in known_chars:
            title = i18n_ui.W[code]["level"].format(name=i18n_ui.pick(i18n_ui.CHARACTERS[sid[6:]], code))
        elif sid in i18n_ui.STATS:
            title = i18n_ui.pick(i18n_ui.STATS[sid], code)
        else:
            raise SystemExit(f"gen_pack: no {code} title for stat {sid} (tools/i18n_ui.py)")
        st[sid] = {"title": title}
    tiles = {}
    for t in home["tiles"]:
        key = f"goals:{t['params']['category']}" if t.get("params") else t["view"]
        if key not in i18n_ui.TILES:
            raise SystemExit(f"gen_pack: no {code} title for tile {key} (tools/i18n_ui.py)")
        tiles[key] = i18n_ui.pick(i18n_ui.TILES[key], code)
    text = {en: row[l10n.CODES.index(code)] for en, row in i18n_ui.TEXT.items()}
    text.update({en: tr[code] for en, tr in l10n.FIXED.items()})
    return {"catalogue": {"milestones": mil, "stats": st, "categories": cats, "tiles": tiles,
                          "groups": {en: tr[code] for en, tr in l10n.GROUPS.items()}},
            "text": text}


def xlast_achievements():
    """{id: {code: {"title", "description"}}} in the game's own words: the PAL
    locales from the XLast metadata, Japanese from the project's toml."""
    if not XLAST.is_file():
        return {}
    text = XLAST.read_text(encoding="utf-8")
    unesc = lambda t: (t.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
                       .replace("&apos;", "'").replace("&amp;", "&"))
    loc = {}
    for m in re.finditer(r'<LocalizedString\b[^>]*\bid="(\d+)"[^>]*>(.*?)</LocalizedString>', text, re.S):
        loc[int(m.group(1))] = {t.group(1): unesc(t.group(2)) for t in
                                re.finditer(r'<Translation\s+locale="([^"]+)">(.*?)</Translation>', m.group(2), re.S)}
    ja = {}
    if XLAST_JA.is_file():
        import tomllib
        ja = {r["id"]: r for r in tomllib.loads(XLAST_JA.read_text(encoding="utf-8"))["achievements"]}
    out = {}
    for m in re.finditer(r"<Achievement\b([^>]*)/>", text):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        e = {}
        for code, locale in LOCALES.items():
            t, d = loc[int(a["titleStringId"])].get(locale), loc[int(a["descriptionStringId"])].get(locale)
            if t and d:
                e[code] = {"title": t, "description": d}
        if int(a["id"]) in ja:
            e["ja"] = {"title": ja[int(a["id"])]["label"], "description": ja[int(a["id"])]["description"]}
        out[a["id"]] = e
    return out


def dump(path, data, **kw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, **kw) + "\n", encoding="utf-8")


counts = {}
for code in l10n.CODES:
    own = authored_strings(code)
    dump(STRINGS / f"{code}.json", own)
    counts[code] = [len(own["catalogue"]["milestones"]), len(own["catalogue"]["stats"]), 0, 0, 0, len(own["text"])]
if ARGS.with_maps:
    game_maps, conflicts = gen_maps_pack.strings(ROOT / "pack" / "maps")
    achievements = xlast_achievements()
    have_ids = {a["id"] for a in ach}
    place = {label for label in AREAS.values()}
    # Areas left out of the pack (cutscene only stages) take their titles with them.
    pack_ids = {m["id"] for m in pack["maps"]}
    for code in l10n.CODES:
        g = game_maps[code]
        # Place names are map groups and the labels of the area time stat.
        g["text"].update({p: g["groups"][p] for p in place if p in g["groups"] and g["groups"][p] != p})
        catalogue = {"achievements": {i: e[code] for i, e in sorted(achievements.items(), key=lambda kv: int(kv[0]))
                                      if code in e and i in have_ids},
                     "milestones": {g["id"]: tr[code] for g, tr in MAGIC},
                     "maps": {i: t for i, t in g["maps"].items() if i in pack_ids}, "groups": g["groups"]}
        dump(STRINGS / f"{code}.game.json", {"catalogue": catalogue, "text": g["text"]}, sort_keys=True)
        counts[code][2:5] = [len(catalogue["achievements"]), len(catalogue["maps"]), len(g["text"])]
    for c, en, old, new in conflicts[:5]:
        print(f"note: {c} has two translations of {en!r}: {old!r} kept, {new!r} dropped")
    if conflicts:
        print(f"note: {len(conflicts)} conflicting translations (the first release wins)")
    for code, (m, st, a, mp, tx, _fx) in counts.items():
        print(f"strings {code}: {m} milestones, {st} stats, {a} achievements, {mp} maps, {tx} game texts")
