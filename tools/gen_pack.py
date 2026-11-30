#!/usr/bin/env python3
"""Generates pack/pack.json. Every id here is backed by a call or event listed
in docs/mapping.md; keep the two in step.

Native achievements come from tools/achievements.json, extracted from the
game's xlast.generated.h (title, description, gamerscore, secret).
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_maps_pack

ROOT = Path(__file__).resolve().parent.parent
AREA_HEADER = ROOT.parent / "EternalSonataReprise" / "src" / "area_names.generated.h"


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

CHAPTERS = [
    ("Raindrops", False), ("Revolution", False), ("Fantaisie-Impromptu", False),
    ("Grande Valse Brillante", True), ("Nocturne", True), ("Tristesse", True),
    ("Heroic", True), ("Heaven's Mirror", True),
]

CHARACTERS = [  # (id, name, secret)
    ("allegretto", "Allegretto", False), ("polka", "Polka", False), ("beat", "Beat", False),
    ("frederic", "Frederic", False), ("viola", "Viola", False), ("salsa", "Salsa", False),
    ("jazz", "Jazz", False), ("falsetto", "Falsetto", True), ("claves", "Claves", True),
    ("march", "March", False),
]
PS3_CHARACTERS = [  # only on PS3 data, hidden for the 360 release
    ("crescendo", "Crescendo", True), ("serenade", "Serenade", True),
]

PIANO = [  # by flag id 80..86
    ("raindrops", "Raindrops"), ("revolution", "Revolution"),
    ("fantaisie_impromptu", "Fantaisie-Impromptu"), ("grande_valse_brillante", "Grande Valse Brillante"),
    ("nocturne", "Nocturne"), ("tristesse", "Tristesse"), ("heroic", "Heroic"),
]

categories = [
    ("story", "Story", 0), ("party", "Party", 1), ("scorepieces", "Score Pieces", 2),
    ("music", "Music and Piano", 3), ("photos", "Photography", 4), ("battle", "Battle", 5),
    ("encore", "Encore", 6), ("general", "Journey", 7),
]

ms = []


def m(id, title, desc, cat, total=0, secret=False, variants=None):
    ms.append({"id": id, "title": title, "description": desc, "category": cat,
               "total": total, "secret": secret, "order": len(ms) * 10,
               **({"variants": variants} if variants else {})})


for i, (name, sec) in enumerate(CHAPTERS, 1):
    label = "Final Chapter" if i == 8 else f"Chapter {i}"
    m(f"chapter_{i}", f"{label}: {name}", f"Reach {label} ({name}) in the story.", "story", 0, sec)
m("game_clear", "The Curtain Falls", "See the story through to its ending.", "story", 0, True)
m("level_99", "Virtuoso", "Raise a party member to level 99.", "story")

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

for pid, name in PIANO:
    m(f"piano_{pid}", f"Piano: {name}", f"Unlock {name} in the Piano Music menu.", "music")
m("piano_all", "Recital hall", "Unlock all seven Piano Music pieces.", "music", 7)
m("music_event", "OST: Event themes", "Unlock every track on the Event tab of the Music menu.", "music", 22)
m("music_field", "OST: Field themes", "Unlock every track on the Field tab of the Music menu.", "music", 31)
m("music_battle", "OST: Battle themes", "Unlock every track on the Battle tab of the Music menu.", "music", 9)

m("first_battle", "First encounter", "Start a battle.", "battle")
m("first_victory", "First victory", "Win a battle.", "battle")
m("battles_won_100", "Seasoned performer", "Win 100 battles.", "battle", 100)
m("first_harmony_chain", "In harmony", "Land a Harmony Chain in battle.", "battle")
m("first_parry", "Well timed", "Parry an enemy attack in battle.", "battle")
m("first_critical", "Striking a chord", "Land a critical hit in battle.", "battle")
m("first_counterattack", "Answering back", "Counterattack an enemy.", "battle")
m("photo_best", "Best in show", "Take a photograph that earns the top quality rank.", "battle")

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
    "battles_won": [10, 50, 100, 250, 500, 1000],
    "enemies_defeated": [50, 250, 1000, 2500, 5000],
    "party_knockouts": [10, 50, 100, 250],
    "criticals": [10, 50, 100, 500, 1000],
    "parries": [10, 50, 100, 250, 500],
    "harmony_chains": [10, 50, 100, 250],
    "counterattacks": [10, 50, 100, 250],
    "items_used": [10, 25, 50, 100, 250],
    "score_pieces_found": [8, 16, 24, 32],
    "piano_unlocked": [1, 3, 5, 7],
    "music_unlocked": [10, 25, 40, 62],
    "photos_taken": [5, 10, 25, 50, 100],
    "photos_developed": [5, 10, 25],
}


def s(id, title, unit, cat, **extra):  # extra may hold variants
    stat = {"id": id, "title": title, "unit": unit, "category": cat, "order": len(stats) * 10}
    if id in TIERS:
        stat["tiers"] = TIERS.pop(id)
    stat.update(extra)
    stats.append(stat)


s("play_time", "Play time", "seconds", "general")
s("chapter", "Current chapter", "raw", "general")
s("scenario", "Scenario counter", "raw", "general")
s("area_time", "Time in each area", "seconds", "general",
  breakdown={"labels": "areas", "groups": {"first": "First play", "encore": "Encore"}})
s("gold", "Gold", "currency", "general")
s("gamerscore", "Gamerscore", "count", "general")
s("areas_visited", "Areas entered", "count", "general")
s("cutscenes_watched", "Cutscenes watched", "count", "general")
s("saves_made", "Saves made", "count", "general")
s("party_level", "Party Level", "raw", "party")
s("highest_level", "Highest character level", "raw", "party")
for cid, name, _ in CHARACTERS:
    s(f"level_{cid}", f"{name} level", "raw", "party")
for cid, name, _ in PS3_CHARACTERS:
    s(f"level_{cid}", f"{name} level", "raw", "party", variants=["ps3"])
s("battles_started", "Battles started", "count", "battle")
s("battles_won", "Battles won", "count", "battle")
s("battles_lost", "Defeats", "count", "battle")
s("battles_fled", "Battles escaped", "count", "battle")
s("enemies_defeated", "Enemies defeated", "count", "battle")
s("party_knockouts", "Party members knocked out", "count", "battle")
s("criticals", "Critical hits", "count", "battle")
s("parries", "Parries", "count", "battle")
s("harmony_chains", "Harmony Chains", "count", "battle")
s("counterattacks", "Counterattacks", "count", "battle")
s("items_used", "Items used in battle", "count", "battle")
s("score_pieces_found", "Score Pieces found", "count", "scorepieces")
s("piano_unlocked", "Piano pieces unlocked", "count", "music")
s("music_unlocked", "Music tracks unlocked", "count", "music")
s("photos_in_album", "Photos in the album", "count", "photos")
s("photos_taken", "Photos taken", "count", "photos")
s("photos_developed", "Photos developed", "count", "photos")
s("items_distinct", "Distinct items owned", "count", "general")
s("encore_count", "Encore count", "count", "encore")

assert not TIERS, f"tiers for unknown stats: {sorted(TIERS)}"

ach = []
for a in json.load(open(ROOT / "tools" / "achievements.json")):
    ach.append({"id": a["id"], "title": a["t"], "description": a["d"],
                "gamerscore": int(a["c"]), "secret": a["sec"] == "false",
                "icon": "assets/icons/trophies.png"})
ach.sort(key=lambda a: int(a["id"]))

# Art comes from tools/extract_assets.py into pack/assets/ (gitignored).
def tile(view, title, icon, style, category=None):
    t = {"view": view, "title": title, "icon": f"assets/icons/{icon}.png", "style": style}
    if category:
        t["params"] = {"category": category}
    return t


home = {
    "background": "assets/home_bg.webp",
    "logo": "assets/logo.png",
    "tile_frame": {"light": "assets/frame_light.png", "dark": "assets/frame_dark.png"},
    "tiles": [
        tile("overview", "Overview", "overview", "dark"),
        tile("timeline", "Daily progress", "daily", "light"),
        tile("goals", "Story", "goals", "light", "story"),
        tile("party", "Party", "party", "dark"),
        tile("map", "Maps", "map", "dark"),
        tile("goals", "Score Pieces", "scorepieces", "dark", "scorepieces"),
        tile("goals", "Music", "music", "light", "music"),
        tile("goals", "Battle", "battle", "light", "battle"),
        tile("photos", "Photos", "photos", "light"),
        tile("trophies", "Trophies", "trophies", "dark"),
        tile("stats", "Stats", "stats", "light"),
        tile("community", "Community", "community", "dark"),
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
    "default_variant": "360",
    "screenshot_variants": ["full"],
    "icon": "icon-512.png",
    "theme": {"primary": "#4a5cc0", "accent": "#e9bc5c", "background": "#0b0e26",
              "surface": "#151a40", "text": "#f6f0e1", "font": "Cormorant Garamond"},
    "categories": [{"id": i, "title": t, "order": o} for i, t, o in categories],
    "labels": {"areas": AREAS},
    "milestones": ms,
    "stats": stats,
    "achievements": ach,
    "maps": [],
    "home": home,
}
if ARGS.with_maps:
    game_maps = gen_maps_pack.build(ROOT / "pack" / "maps")
    if game_maps is None:
        print("warning: pack/maps/<release>/areas.json missing, no maps (run tools/extract_maps.py per release)")
    else:
        pack["maps"] = game_maps
        # Piece locations are game derived too: only the deploy form has them.
        located = gen_maps_pack.piece_markers(ROOT / "pack" / "maps")
        for mile in pack["milestones"]:
            if mile["id"] in located:
                mile["markers"] = located[mile["id"]]
elif any((ROOT / "pack" / "maps" / r / "areas.json").is_file() for r in gen_maps_pack.RELEASES):
    print("note: maps left out of the committed form of pack.json; pass --with-maps to deploy them")
(ROOT / "pack" / "pack.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(pack["maps"]), "maps,", len(ms), "milestones,", len(stats), "stats,", len(ach), "achievements,", len(AREAS), "areas")
