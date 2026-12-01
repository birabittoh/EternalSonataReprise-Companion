# Maps

One top-down map per field area, generated from your own game copy. The
images and `areas.json` are gitignored: they are derived from copyrighted
game data and are never committed. Run every extractor once per release; the
output goes to `pack/maps/360/` and `pack/maps/ps3/`.

```bash
pip install numpy pillow
python3 tools/extract_maps.py --game-dir ../EternalSonataReprise/assets-build           # 360
python3 tools/extract_maps.py --game-dir ../EternalSonataReprise/assets/ps3-usa         # ps3
python3 tools/extract_maps.py --release ps3 tnt04 fmt01  # only these, merged into areas.json
```

`--game-dir` is a folder with `index.vmtoc` or one holding `360-pal` /
`360-usa` (or `ps3-*` for the PS3); the release is detected from it, or given
with `--release`. The PS3 install is already converted to the 360 formats, so
the same decoder reads it. The default is `../EternalSonataReprise/assets`
and `--scripts-dir
../EternalSonataReprise/scripts` (decoder and area names; PS3 only areas are listed in `cfdata_names_ps3.txt`,
mostly unnamed, so they fall into the group Other). `--decoded DIR`
reads already decoded files (`DIR/cfdata/<area>.e`).

## What it draws

Each `cfdata/<area>.e` holds the area's model, an NMDL named after the area.
Its NATR chunks are the walk mesh the game moves characters on, so the
parchment shape is exactly where the player can stand. Lighter means higher;
a soft shadow separates a floor from the one beneath it, and higher floors
cover lower ones. Upward faces of the visual model are drawn in grey within
a few metres of the walkable area as landmarks (blue for water). Indoors,
anything more than 2.5 units above the floor is left out so ceilings do not
cover the room.

## Output

`<area>.webp`: transparent background, long edge 1024 to 2048 px (16 px per
world unit where that fits).

`areas.json`:

```json
{ "tnt04": { "title": "Tenuto Village", "width": 844, "height": 1281,
             "transform": { "sx": 16.0015, "ox": 541.491,
                            "sz": 16.0015, "oz": 1075.541 } } }
```

`title` comes from `docs/cfdata_names.txt`. Areas the game never names (event
stages such as `kzf71` or `tnt60`, which keep the previous title on screen) take
the place name their siblings share: same three letter prefix, the part before
the colon, in every language where a sibling's title has a separator. `eve01`
and `prs01` have no siblings and keep the id in capitals.

## Coordinates

The transform takes the position `EternalSonataGetFieldPosition` reports
(world units, x and z on the ground plane) to image pixels, origin top left:

```
pixel_x = sx * x + ox
pixel_y = sz * z + oz
```

x grows to the right and z grows downwards, so -Z is at the top. Almost every
field camera in the game looks towards -Z, so the maps face the way the game
usually frames them, and because the game is right handed they are not
mirrored. `sx` and `sz` are equal and positive. The y coordinate (height) is
not used; on maps with overlapping floors the pin may sit on a floor drawn
underneath another.

The transform was checked against the spawn points stored with each area
(NLC2 `loc_NN` locators): they fall on the walk mesh and at the ends of the
drawn paths.

## Markers

`tools/extract_map_entities.py` (also run per release) writes
`<release>/entities.json`: per area, a list of
`{kind, x, y, z, label, detail?, ...}` in the same world space as the map
transform. Kinds are `chest`, `npc`, `save`, `shop`, `interact`, `passage`
and `enemy`.

An `enemy` is a field enemy where the area's scripts place it; it wanders
from there once the area runs. `label` is the English names of the enemies
its touch can start (several when the encounter mixes types), `detail` the
encounter ids, and the entry also carries `object_id` (the script object id
`EternalSonataGetFieldEnemies` reports for the live enemy), `enemy_type` (the
name id of the field model, as that API reports it) and `encounters`. An area
that sets enemies up differently per chapter lists each placement, so markers
can outnumber the enemies present at once. The names come from the game's
`default.xex` (360) or the decrypted `EBOOT.elf` (PS3, `--eboot`); without it
enemies are labelled `Enemy`.

The PS3 scripts import the same natives, but `lib.e` exports one more symbol
below id 117, so from 117 up to the 20000 block each PS3 id is the 360's plus
one. The extractor maps them back (`ps3_symbol`) before classifying handlers.

`npc` and `shop` entries carry `object_id` too: the script object id
`EternalSonataGetFieldNpcs` reports for the live character.

## Mysterious Unison

`tools/extract_unison.py` (per release) writes `<release>/unison.json`: one
map per room node, keyed `<layout>_<node>` (e.g. `uns15_1011`). The dungeon
reuses a few layouts across floors, so the node entry reuses the layout image
and transform (`image_of` in the generated pack entry); the node code is part
of the map id so the pin and picker can tell the rooms apart. Markers are a
passage per door and stair, with `dest` set to the destination node's map id,
and the chest when the node has one. The game sends the node-qualified id
while the dungeon is active.

## Equipment

`tools/extract_equipment.py` (per release, executable only, runs in seconds)
writes `<release>/equipment.json`: `items` (id, category 1 weapon, 2 armor,
3 accessory, `owners` from flag bits 2 + character), `shops` (shop id to item
ids) and `start` (each character's starting gear). `gen_pack.py --with-maps`
joins it with `entities.json` (`shops`, `gives`, chest `item`), `unison.json`
and `sessions.json` into `pack.equipment`; see `docs/mapping.md`.

```bash
python3 tools/extract_equipment.py --game-dir ../EternalSonataReprise/assets-build
python3 tools/extract_equipment.py --game-dir ../EternalSonataReprise/assets/ps3-usa
```

On NPC entities `extract_map_entities.py` also writes `shops` (every constant
shop id the NPC opens; `shop` keeps the first) and `gives` (`item` and `flag`
of each constant 20081 call; flag 0 is a repeatable give).

## Translations

Every name the extractors resolve from game text is also resolved in the other
six languages by the same BTX string id: `areas.json` carries `title_tr`,
`entities.json` and `score_pieces.json` carry a `tr` object per marker
(`{"it": {"label": ..., "detail": ...}}`). Composed labels ("To <area>", "Chest:
<item>", "Gives: ...") are built from the per language templates in
`tools/l10n.py`. Japanese is decoded as cp932. `gen_pack.py --with-maps`
collects them into `pack/strings/<lang>.game.json`, keyed by the exact English
marker string; see the README, Translations.

## Using a map in the pack

`python3 tools/gen_pack.py --with-maps` registers every map with an image in
`pack.json` (group, image, transform, `markers_src`, and `variants` where the
releases differ) and writes the content hashed marker files
`pack/maps/<id>.<hash>.json` from both `entities.json` files; see the README Maps section
for why this stays out of the committed `pack.json`. The game sends
`rcomp_set_location(map_id, world_x, world_z, label)` and the app applies
the transform; `map_id` is the area id, or `<layout>_<node>` inside Mysterious
Unison. Run `python scripts/validate_pack.py`; it checks the images, the
marker files and that every `dest` is a defined map.

## World overview

`gen_pack.py --with-maps` also runs `tools/overview.py`, which lays every map
of a release out on one plane and writes `pack/maps/overview/`: a layout file
per release (`<release>.<hash>.json`, the pack's `overview` entries) and a
thumbnail per map at 2 px per world unit, cropped to the drawn area. The PWA
opens it when you zoom out past a whole map.

Areas have no shared coordinates, so the layout comes from the passages. A
passage within 7 units of the drawn edge puts its destination beside that edge,
aligned on the passage (an `edge` link); a passage further in (a door, stairs)
is a `door` link and its destination takes the nearest free spot. Maps the
passages do not connect (other chapters, event stages) sit next to the maps
sharing their three letter prefix. Mysterious Unison rooms are placed one by
one, sharing their layout's thumbnail. The
script prints the map, link and group counts per release.

## Day and night

Several areas exist twice or three times with the same title and walk mesh,
differing in lighting (`tnt02`/`tnt03`, `ktm01`/`ktm06`, ...).
`tools/time_of_day.py` (per release, run after `extract_maps.py`, which also
writes it for the areas it renders) reads each area's `NLIT` light records and
`NFOG` fog colour and writes `"time": "day" | "evening" | "night"` into
`areas.json` without re-rendering. With luminance 0.2126 r + 0.7152 g + 0.0722 b
and "blue" meaning b > r, an area is:

* night when the ambient light is blue and darker than 0.45; or the fog is blue,
  darker than 0.25, and the ambient is blue; or the fog is blue, darker than 0.45
  and most point lights are blue;
* else evening when a light is named `yuugata*` or a directional light is
  orange (r >= 0xE0, g <= 0x80, b <= 0x40);
* else day.

`gen_maps_pack.py` treats maps of one release as alternates of one place when
they share the English title, their world rectangles (from width, height and
transform) overlap with IoU >= 0.9 and every member has a different `time`. If
a set repeats a time, the member of each time that best matches the others is
kept and the rest stay plain maps. Groups need at least two members. Each
member's pack entry gets

```json
"alt": { "group": "tnt02", "label": "Day", "icon": "sun", "order": 0 }
```

`group` is the id of the day member (else the first by `order`), `label` and
`icon` are Day/sun (0), Evening/sunset (1), Night/moon (2). Members keep their
own image, transform, markers and passages. `alt` is computed per release; if it
differs between releases the entry splits into `variants` as for any other
difference. The labels are translated in `tools/i18n_ui.py` (`TEXT`).

Layouts that change in play are grouped the same way from the `LAYOUTS` table in
`gen_maps_pack.py`, with a label per state and no icon: Fort Fermata's switches
slide a room along the central corridor, so each half (`fmt02`/`fmt10`/`fmt12`
west, `fmt03`/`fmt11`/`fmt13` east) has a map with the room at the outer end,
one with it near the center and one with it in the other half. Agogo Forest
exists twice with the same walk mesh and chests: the 01/02 areas are two pockets
with no way to the village (the first trip, party split), the 03/04 areas one
road from Ritardando to the village; they are First visit and Later visits.

`TIME_FIX` in `gen_maps_pack.py` corrects the classifier where it misreads:
Glissando Cliffs 01..04 lead to the evening Forte City (`ftm02`) and have a
peach fog but no orange sun, so they are evening.

In the overview an alt group is one node: `overview.py` lays out the primary
(the `group` member; a passage to any member counts as one to the primary) and
gives every other member the same rectangle, its own thumbnail cut from the same
world rectangle and its own `k`, `ox`, `oy`, so a world point lands on the same
spot in each. Links and markers are emitted for every member; the PWA shows one
member per group.

## Skipped

`zzz01` and `zzz02` are debug rooms. Cutscene files (`e*.e`) and `lib.e`
hold no field area and are not considered.
