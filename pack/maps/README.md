# Adding a map

The pack ships no maps: the project has no extracted Eternal Sonata map art.
To add one later:

1. Put the image here (WebP or PNG, long edge up to about 2048 px), for
   example `world.webp`.
2. Register it in `tools/gen_pack.py` (and regenerate `pack/pack.json`):

   ```json
   "maps": [{ "id": "world", "title": "World", "image": "maps/world.webp",
              "width": 2048, "height": 2048,
              "markers": [{ "x": 812, "y": 440, "label": "Score Piece 7" }] }]
   ```

   `x` and `y` are pixels in the image, origin top left.
3. Pin a milestone to a spot with `"marker": { "map_id": "world", "x": 812,
   "y": 440 }` on that milestone.
4. In the game integration, send the player's position with
   `rcomp_set_location("world", x, y, label)` after converting field
   coordinates (`EternalSonataGetFieldPosition`, x and z on the ground plane)
   into map pixels. The conversion is per map: measure two known areas and fit
   a scale and offset. See `docs/mapping.md` for the label the integration
   already sends.
5. Run `python scripts/validate_pack.py`; it checks the image exists and that
   markers refer to a defined map.

Field maps in this game are separate areas (cfdata ids such as `tnk01`), so a
practical layout is one map image per region with the area id mapped to a
region in the integration.
