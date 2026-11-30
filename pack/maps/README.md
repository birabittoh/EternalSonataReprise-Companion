# Maps

One top-down map per field area, generated from your own game copy. The
images and `areas.json` are gitignored: they are derived from copyrighted
game data and are never committed.

```bash
pip install numpy pillow
python3 tools/extract_maps.py            # all areas, well under a minute
python3 tools/extract_maps.py tnt04 fmt01  # only these, merged into areas.json
```

Defaults match `tools/extract_assets.py`: `--game-dir
../EternalSonataReprise/assets` (the Xbox 360 data, `360-pal` or `360-usa`
inside it is found on its own) and `--scripts-dir
../EternalSonataReprise/scripts` (decoder and area names). `--decoded DIR`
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

`title` comes from `docs/cfdata_names.txt`; areas without a name there use
the id in capitals.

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

`tools/extract_map_entities.py` writes `entities.json`: per area, a list of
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
`default.xex`; without it enemies are labelled `Enemy`.

`npc` and `shop` entries carry `object_id` too: the script object id
`EternalSonataGetFieldNpcs` reports for the live character.

## Using a map in the pack

`python3 tools/gen_pack.py --with-maps` registers every map with an image in
`pack.json` (group, image, transform, `markers_src`) and writes the marker
files `pack/maps/<id>.json` from `entities.json`; see the README Maps section
for why this stays out of the committed `pack.json`. The game sends
`rcomp_set_location(area_id, world_x, world_z, label)` and the app applies
the transform. Run `python scripts/validate_pack.py`; it checks the images,
the marker files and that every `dest` is a defined map.

## Skipped

`zzz01` and `zzz02` are debug rooms. Cutscene files (`e*.e`) and `lib.e`
hold no field area and are not considered.
