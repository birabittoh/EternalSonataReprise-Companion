# Party screen notes

Where the characters of the pack's `party` page come from. `tools/extract_magic.py`
reads the executable once per release into `pack/maps/<release>/magic.json`;
`tools/gen_pack.py --with-maps` joins the two releases through
`gen_maps_pack.party()` and turns each magic into an ability (`echoes` becomes a
field). Like `maps` and `equipment`, the characters are game derived and only
exist in the deploy form of `pack.json`; the committed form keeps the page
with no characters, which shows the game's live party answer.

## Tables

| What | 360 `default.xex` | PS3 `EBOOT.elf` |
| --- | --- | --- |
| magic records, 12 bytes, id = index + 1 | `0x82015380`, 118 records | `0x47A598`, 132 records |
| display order, `u16[11]` per character | `0x8202C8A8`, 10 rows | `0x468DA8`, 12 rows |
| magic names, BTX by id - 1 | `0x8230F640` | `0x6EABE0` |
| character names, BTX by character - 1 | `0x823857D0` | `0x769848` |

Record: `+0` character, `+2` the id again, `+4` kind (1 not magic, 2 light,
3 dark), `+6` unlock level, `+8` echo cost, `+10` read by nothing on the menu
side. The display order lists every castable entry (light first, then dark);
Allegretto's kind 1 records 1..3 and Beat's 33/34 (level 999, no echo cost)
are not in it. A character has learned every entry of the row at or below
their level (`sub_821E93B0`).

## Release differences

Names agree in every language between the 360 (PAL) and the PS3 (USA). The
PS3 changes 29 unlock levels and one echo cost (Claves' Unicorn Horn, 4 to 18)
and reorders the rows to match; Crescendo (122..125) and Serenade (129..132)
are PS3 only. A changed entry appears twice in the block with disjoint
`variants`; filtering the list by a variant gives that release's own order.

Character names per language match `tools/i18n_ui.py` `CHARACTERS` in both
releases. British English names Frederic "Chopin"; the pack uses the US text.
The 360 USA executable carries English only.

## Art

* `portrait`: the 96 px faces (AppKeep #190..199, PS3 #175/#176).
* `portrait_big`: the status screen's waist up portraits, AppKeep #113..122
  (PS3 #120 Crescendo, #121 Serenade), cropped to the figure, about 425 px
  tall and 320 to 650 px wide. AppKeep also has 256 px busts (#127..136) but
  no PS3 counterpart for the two new characters.
* No magic icons: `sub_82234408` draws the list rows as text only, and
  `sub_82230ED0` / `sub_82234908` show the description (BTX `0x822FF598`) and
  the echo cost as dots ("FDOT"). Entries carry no `icon`.
