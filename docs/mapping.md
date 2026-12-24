# Mapping: pack ids to game API

Binding contract for the integration. Every id in `pack/pack.json` is listed
here with the call or event that feeds it; the integration must send exactly
these ids and no others for pack entries. Function names are the C exports of
`EternalSonataReprise/src/api/*.h` (resolve with `GetProcAddress` /
`dlsym` on the host executable, null-check each, check the ABI version of the
flag API is at least 3, party at least 2). Events are names on the mod
registry bus (`runtime->mod_registry()->Subscribe(name, ...)`), payload fields
`u64`, `f64`, `bytes`.

## 0. Ground rules

* **Availability.** Before a save is loaded the readers return negative errors
  (`ETERNALSONATA_*_ERR_UNAVAILABLE`, or the system's `Is...Available()` is 0).
  Treat any negative return as "no value": send nothing for that id, and set
  `session.playing = false` while the party, flag and item systems are all
  unavailable.
* **Polling.** One poll tick of 1 Hz for everything under "poll" below (all are
  plain guest memory reads). Events are handled immediately. Achievements poll
  at 2 Hz so the auto screenshot lands while the toast is still up. The
  battle outcome edge detector needs every frame (see section 3).
* **Latching.** A milestone's `done` is sticky: once true the integration
  never sends it false again, even if the player loads an older save, because
  the companion tracks the player, not a save slot. Store the latch set and
  all counted values in `<data_dir>/eternalsonata_counters.json`. `progress`
  of counter milestones is the maximum value ever seen. Plain stats that read
  the loaded save (play time, gold, levels, scenario) are NOT latched; they
  track the current save.
* **Counted** means "counted by the integration" from events and persisted.
  History before the first pairing is unrecoverable, but a new install seeds
  its counts from the server state (see below), so they continue.
* **Authoritative pack.** The pack sets `"authoritative": true`: it is the only
  source of truth about the game, and mods are not supported by design. The
  integration never sends `definitions` (no `rcomp_define_*`, adapter
  `define_achievements` off) and never mirrors custom (mod) achievements
  (`is_custom == 1`; ids above the native range). The game build keeps
  `RCOMP_EXPORT_SYMBOLS` OFF so mods cannot reach `rcomp_*`. An id the pack does
  not list is dropped by the server and counted in the sync reply's `ignored`;
  the integration logs a non-zero `rcomp_get_ignored` at warn, since it means
  a mapping bug.
* **Server state seeding.** Once paired, the integration fetches the catalogue
  (`rcomp_fetch_catalogue`, logged with its version) and the server state
  (`rcomp_fetch_server_state`). It merges the state into the local counters
  file by maximum, never lowering anything: milestones with `done` are
  latched (keeping the server's `at`), `progress` raises `maxes`, and counted
  stats and `area_time` keys take the larger of local and server. This covers
  a missing or older counters file (a new PC). The server's `areas_visited` is
  kept as a floor under the local set size. Plain stats (play time, gold,
  levels, scenario) are not seeded: they follow the loaded save. Until the
  seed has been applied, counted stats and `area_time` are not sent, so a fresh
  install cannot overwrite the server's history with zeros.
* **Time.** Windows FILETIME to Unix seconds: `ft / 10_000_000 - 11644473600`.
  For milestones without a native timestamp, `at` is the wall clock time the
  integration first saw them done.

## 1. Achievements

| Pack ids | Source |
|---|---|
| `1` to `22` (all native) | `EternalSonataGetAchievements(buf, 32)` at 2 Hz, skipping `is_custom`. `unlocked` gives `{unlocked, at}`; `at` = `unlocked_at` converted from FILETIME. The id is `id` stringified. |

There is no unlock event in the achievement API. Detect the AUTO screenshot
trigger as a 0 to 1 edge of `unlocked` between two polls; the first snapshot
after a save loads is a baseline and never triggers (profile unlocks are
restored silently). Native ids: 1 to 7 chapter clears, 8 final chapter, 9 full
party clear, 10 to 14 Party Level unlocks, 15 Hero's Gate, 16 and 17 and 18
Unison and soul releases, 19 and 20 treasures, 21 Score Piece collector, 22
EZI items. All native ones are `secret` in the pack because the game's XLAST
has `showUnachieved="false"` for every one (and the API reports `secret = 1`).

## 2. Milestones

Let `S = EternalSonataGetScenarioCounter()` and `C = S / 1000` (integer
division; the chapter the save slot shows, 0 is the prologue, 8 the final
chapter, `docs/flags.md` 4).

### Story

| Id | API | Done when |
|---|---|---|
| `chapter_1` .. `chapter_8` | `EternalSonataGetScenarioCounter` (poll) and event `eternalsonata.flags.scenario.changed` (`f64` = new counter) | `C >= k` |
| `game_clear` | `EternalSonataGetAchievement(8)`, `EternalSonataGetEncoreCount`, `EternalSonataGetSaveLocation`, `EternalSonataGetSaveSlotEncoreState(slot)` for slots 0..9 (poll once at start and after each `eternalsonata.save.completed`) | achievement 8 unlocked, OR encore count `>= 1`, OR save location `== ETERNALSONATA_SAVE_LOCATION_GAME_CLEAR (1)`, OR any slot reports a nonzero encore state |

### Party

| Id | API | Done when / progress |
|---|---|---|
| `joined_allegretto` .. `joined_march` (ids by `ETERNALSONATA_CHAR_*` 1..10: allegretto, polka, beat, frederic, viola, salsa, jazz, falsetto, claves, march) | `EternalSonataIsCharacterInParty(c)` (poll) | returns 1 (latched; a member who later leaves stays done) |
| `joined_crescendo`, `joined_serenade` (ids 11, 12; `variants: ["ps3"]`) | same | same; only polled when the game runs PS3 data, never sent on the 360 |
| `party_roster` (total 10; `variants: ["360"]`) | same | `progress` = number of `joined_*` latched; sent only on the 360 |
| `party_roster_ps3` (total 12; `variants: ["ps3"]`) | same | `progress` = number of `joined_*` latched, over twelve characters; sent only on PS3 data |
| `magic_<id>` (one per castable magic record; deploy form only, built from `magic.json`) | `EternalSonataHasLearnedMagic(c, id)` (poll, characters with `joined_*` latched) | returns 1 (latched); during a won battle's wrap-up it is checked on that character's completed level-up page instead, and shot there |

### Score Pieces

| Id | API | Done when |
|---|---|---|
| `score_pieces` (total 32) | `EternalSonataGetScorePieceCount()` (poll), event `eternalsonata.item.gained` for fast refresh | `progress = max(latched, count)`; done at 32 |
| `score_piece_01` .. `score_piece_32` | `EternalSonataIsScorePieceUnlocked(n)` | returns 1 (latched) |

### Costumes (PS3 only)

The category, its home tile and its four milestones carry `variants: ["ps3"]`,
so 360 shows no Costumes tile or goals. Each costume is a plain item give that
never reaches the inventory, so the game latches on the flag the give sets
(`docs/costumes-notes.md`). The game reports them only when it runs PS3 data.

| Id | API | Done when |
|---|---|---|
| `costume_allegretto_2` | `EternalSonataGetFlag(1973)` | returns 1 (latched) |
| `costume_polka_2` | `EternalSonataGetFlag(1974)` | returns 1 (latched) |
| `costume_polka_3` | `EternalSonataGetFlag(1975)` | returns 1 (latched) |
| `costume_beat_2` | `EternalSonataGetFlag(1976)` | returns 1 (latched) |

With `--with-maps` each carries `markers` from `pack/maps/ps3/costumes.json`
(`tools/extract_costumes.py`), the same way as score pieces, so the Goals list
shows a Map chip. `costume_polka_3` has one marker on `tnt40` and one on `tnt45`.

### Music and Piano

| Id | API | Done when |
|---|---|---|
| `piano_raindrops`, `piano_revolution`, `piano_fantaisie_impromptu`, `piano_grande_valse_brillante`, `piano_nocturne`, `piano_tristesse`, `piano_heroic` | `EternalSonataGetPianoMusicCount()` then `EternalSonataGetPianoMusic(i, &p)` for each `i`; key by `p.flag_id`, never by index: 80 raindrops, 81 revolution, 82 fantaisie_impromptu, 83 grande_valse_brillante, 84 nocturne, 85 tristesse, 86 heroic. Refresh on `eternalsonata.pianomusic.unlocked` | `p.unlocked_saved == 1` (the session-only bit is not a collected piece). Ignore flag 88 (Little Dog Waltz, PS3 data only) |
| `piano_all` (total 7) | same | `progress` = latched `piano_*` count; done at 7 |
| `music_event` (22), `music_field` (31), `music_battle` (9) | `EternalSonataGetMusicTracks(buf, 66, tab)` for tab 0 (Event), 1 (Field), 2 (Battle); refresh on `eternalsonata.music.unlocked` | `progress = max(latched, count of unlocked in that tab)`; done at total. Unlisted tracks (ids 2, 6, 51, 66) are in no tab and ignored |

### Battle

| Id | API | Done when |
|---|---|---|
| `first_battle` | `EternalSonataIsBattleActive()` rising edge (see "Battle outcome edge detector") | first edge |
| `first_victory` | battle outcome edge (see "Battle outcome edge detector") | first win |
| `battles_won_100` (total 100) | counted `battles_won` | `progress = min(100, battles_won)` |
| `first_harmony_chain` | event `eternalsonata.battle.harmony_chain` (payload `EternalSonataBattleAction`, `actor_kind == ETERNALSONATA_BATTLE_ACTOR_PARTY`) | first event |
| `first_parry` | event `eternalsonata.battle.parry` (payload `EternalSonataBattleEffect`) | `target_kind == PARTY` (the player parried) |
| `first_critical` | event `eternalsonata.battle.critical` | `source_kind == PARTY` |
| `first_counterattack` | event `eternalsonata.battle.counterattack` (payload `EternalSonataBattleAction`) | `actor_kind == PARTY` |
| `photo_best` | `EternalSonataGetPhotos(buf, 12)` (poll) | any `rank == ETERNALSONATA_PHOTO_RANK_BEST` (latched) |

### Encore

| Id | API | Done when |
|---|---|---|
| `encore_1` | `EternalSonataGetEncoreCount()` (poll), event `eternalsonata.flags.encorecount.changed` | `>= 1` |
| `encore_3` | same | `>= 3` |

## 3. Stats

| Id | Unit | API | Computation |
|---|---|---|---|
| `play_time` | seconds | `EternalSonataGetPlayTime()` | direct (whole seconds of the loaded save) |
| `chapter` | raw | `EternalSonataGetScenarioCounter()` | `S / 1000` |
| `scenario` | raw | same | `S` |
| `gold` | currency | `EternalSonataGetGold()` | direct |
| `gamerscore` | count | `EternalSonataGetAchievements` | sum of `gamerscore` over unlocked native entries (max 1000) |
| `areas_visited` | count | event `eternalsonata.overworld.area_entered` (`bytes` = `EternalSonataOverworldEvent`) | counted: size of the persisted set of distinct `area_id` whose `area_name` is non-empty |
| `cutscenes_watched` | count | event `eternalsonata.cutscene.ended` | counted: +1 per event |
| `saves_made` | count | event `eternalsonata.save.completed` | counted: +1 per event |
| `level_crescendo`, `level_serenade` (`variants: ["ps3"]`) | raw | same | same, PS3 data only |
| `level_allegretto` .. `level_march` | raw | `EternalSonataGetCharacterStats(c, &st)` | `st.level` while `IsCharacterInParty(c)` and the call returns `>= 0`; otherwise keep the last value (omit the key if never seen) |
| `battles_started` | count | `EternalSonataIsBattleActive()` | counted: +1 per rising edge |
| `battles_won` | count | `EternalSonataGetBattleState` | counted: +1 when a battle ends with `fsm_state == ETERNALSONATA_BATTLE_FSM_ENDING (18)` |
| `battles_lost` | count | same | counted: `fsm_state == FSM_DEFEAT (15)` |
| `battles_fled` | count | same | counted: `fsm_state == FSM_ESCAPED (16)` |
| `enemies_defeated` | count | event `eternalsonata.battle.down` (`bytes` = `EternalSonataBattleDown`) | counted: `target_kind == ETERNALSONATA_BATTLE_ACTOR_ENEMY`; do not count `revived` back out |
| `party_knockouts` | count | same event | counted: `target_kind == ETERNALSONATA_BATTLE_ACTOR_PARTY` |
| `criticals` | count | event `eternalsonata.battle.critical` | counted: `source_kind == PARTY` |
| `parries` | count | event `eternalsonata.battle.parry` | counted: `target_kind == PARTY` |
| `harmony_chains` | count | event `eternalsonata.battle.harmony_chain` | counted: `actor_kind == PARTY` |
| `counterattacks` | count | event `eternalsonata.battle.counterattack` | counted: `actor_kind == PARTY` |
| `items_used` | count | event `eternalsonata.battle.item` | counted: `actor_kind == PARTY` |
| `score_pieces_found` | count | `EternalSonataGetScorePieceCount()` | direct |
| `piano_unlocked` | count | `EternalSonataGetPianoMusic` | number of pieces with `unlocked_saved` (max 7) |
| `music_unlocked` | count | `EternalSonataGetMusicTracks` | sum over tabs 0, 1, 2 of unlocked tracks (max 62) |
| `photos_in_album` | count | `EternalSonataGetPhotoCount()` | direct (current album; drops when photos are sold) |
| `photos_taken` | count | event `eternalsonata.photo.added` | counted: +1 per event |
| `photos_developed` | count | event `eternalsonata.photo.developed` | counted: +1 per event |
| `items_distinct` | count | `EternalSonataGetOwnedItemCount()` | direct |
| `costumes_found` (`variants: ["ps3"]`) | count | `EternalSonataGetFlag` | number of costume flags 1973..1976 set (PS3 data only) |
| `encore_count` | count | `EternalSonataGetEncoreCount()` | direct |
| `area_time` | seconds (breakdown) | event `eternalsonata.overworld.area_entered`, gameplay state | counted: whole seconds added every tick while in gameplay (battle, cutscene, or a field with the play clock running; never in menus, paused or loading), see "Time in each area" |

### Time in each area

`area_time` is a breakdown stat (spec 8.2): its value is an object of
`"<group>/<area>": seconds`, fed with `rcomp_add_stat_breakdown`. The group is
`first` while `EternalSonataGetEncoreCount() == 0` and `encore` afterwards.
The area is the `area_id` of the last `area_entered` event whose `area_name`
is non-empty (support and event areas keep the previous one), mapped through
the English table in `area_names.generated.h`: the place name before the
first colon, so "Forte City: Inn" counts as Forte City; slug rule (shared by
`tools/gen_pack.py` and the game):

1. Take the text before the first `:`, trimmed.
2. Lowercase it and drop apostrophes.
3. Replace each run of other characters with one `_`; strip leading and
   trailing `_`.

"Andantino's Secret Passage: Cave - North" gives `andantinos_secret_passage`;
"Mt. Rock" gives `mt_rock`. All slugs and their display labels are the pack's
`labels.areas` table (48 places, generated from the header). An area id that
is not in the table (PS3 data, mods) is mapped by slugifying its `area_name`
and sent only if that slug is in the table; otherwise nothing is sent. The
counts are persisted in the counters file (`area_time`) and replayed at start.

### Tiers

Stats with `tiers` show progress to the next medal: `play_time` (1, 5, 10, 25,
50, 100 hours), `gamerscore`, `areas_visited`, `cutscenes_watched`,
`saves_made`, `battles_won`, `enemies_defeated`, `party_knockouts`,
`criticals`, `parries`, `harmony_chains`, `counterattacks`, `items_used`,
`score_pieces_found`, `piano_unlocked`, `music_unlocked`, `photos_taken` and
`photos_developed`. The thresholds are in `tools/gen_pack.py`. Gold is the
current purse, not an earned total, so it has none. `play_time_stat` is
`play_time`.

### Home tiles

The pack's home has a "Daily progress" tile (view `timeline`). Trophies and
achievements use the game repo's own `src/images/icon_trophies.png`; the
Party tile uses the in-game party icon (AppKeep.bmd #104).

### Battle outcome edge detector

Poll `EternalSonataGetBattleState` every frame (a cheap guest read). Keep
`wasActive`, `outcomeSeen`. A rising edge of `active` counts one battle
started and resets `outcomeSeen`. While active, the first time `fsm_state` is
15, 16 or 18, increment lost, fled or won respectively and set `outcomeSeen`.
The game passes through state 14 for a single frame and leaves for exactly one
of those three, so no other state needs inspecting. A battle that ends with no
outcome (forced quit) counts as started only.

## 4. Session and location

* `session.playing`: true while a save is loaded (the readers above succeed).
* `session.label`: `"<area> (Chapter <C>: <title>)"` with the chapter titles
  Raindrops, Revolution, Fantaisie-Impromptu, Grande Valse Brillante,
  Nocturne, Tristesse, Heroic, Heaven's Mirror; `C == 0` is `"Prologue"`.
  Append `", Encore <n>"` inside the parentheses when `encore_count > 0`. While
  a battle is active, prefix `"Battle, "`. Example: `Forte Village (Chapter 1:
  Raindrops)`. Recompute on `area_entered`, scenario change and battle edges.
* `area`: the `area_name` of the last `eternalsonata.overworld.area_entered`
  event with a non-empty name (support and event areas have an empty name; keep
  the previous one).
* `location`: `rcomp_set_location(<area id>, x, z, <area>)` with the lowercase
  cfdata id of the current area (`area_id` of the last `area_entered` event,
  e.g. `tnt04`; it is the map id in the pack) and the world `x` and `z` from
  `EternalSonataGetFieldPosition`. The app turns them into pixels with the
  map's `transform` (`pixel_x = sx * x + ox`, `pixel_y = sz * z + oz`). Sent on
  area change and then at most once a second while the player moved more than
  one world unit. Off the field (battle, menu, transition) the last location
  stays; a new area with no position yet is sent label only
  (`rcomp_set_location("", 0, 0, area)`).

### Releases (variants)

The game calls `rcomp_set_variant("ps3")` when `game_data_root` holds PS3 data
and `"360"` otherwise. Pack entries (milestones, stats, achievements, maps and
markers) may carry `variants: [...]` and only show for a matching release; the
pack's `default_variant` is `"360"`, used by clients that report none. The
roster goal is two milestones because its total differs. State ids of hidden
entries are still accepted by the server.

Maps: when the PS3 maps are extracted they go in as separate `maps[]` entries
with `variants: ["ps3"]`; the 360 entries get `variants: ["360"]`. The same map
id may repeat across entries as long as the variants are disjoint
(`validate_pack.py` checks this). Individual markers may carry `variants` too,
in `markers_src` files as well as inline.

### Maps

`pack.maps` is built by `tools/gen_pack.py --with-maps` from
`pack/maps/areas.json` and `entities.json` (see `pack/maps/README.md`).
Per map: `group` is the part of the title before the colon (`Tenuto Village:
Residence` groups under `Tenuto Village`, unnamed areas under `Other`),
`image` is `maps/<id>.webp`, `transform` is as above and `markers_src` is
`maps/<id>.json`, a list of `{ x, y, kind, title, detail?, dest?, flag? }` with
pixel coordinates. `dest` is kept only when that map exists. Chest titles carry
the item name already, so the raw `item N` detail is dropped. Day, evening and
night versions of one place carry `alt` (`{ group, label, icon, order }`); see
`pack/maps/README.md`, Day and night.

### Flags and score piece sessions

`rcomp_set_flags(512, bits, 197)` on every poll: bits 512..2047 are the loaded
save's flag bank (`EternalSonataCopyFlags`), which ticks chests (marker `flag`)
and session NPCs (marker `flags`, every reward flag of that session). Bits
2049..2080 are not game flags: bit `2048 + n` is
`EternalSonataIsScorePieceUnlocked(n) == 1`, so the app knows which pieces the
loaded save holds right now (the `score_piece_NN` milestones are latched).

The `sessions` checklist page (recomp-companion spec 4.3) lists the score piece sessions,
built by `tools/gen_pack.py --with-maps` from `pack/maps/<release>/sessions.json`
(`tools/extract_sessions.py`, see `docs/sessions-notes.md`). Its `held` maps
`score_piece_NN` to flag `2048 + NN`. A reward that is a piece of equipment
links to its `equipment` page entry, and the page records timeline events of
kind `reward` (labelled "Session reward") that fold in that item's own event
within 120 s.

The `trades` checklist page lists the two trading quests, one entry per trade,
from `pack/maps/<release>/trades.json` (`tools/extract_trades.py`, see
`docs/trades-notes.md`). Each names the item it needs and the one it gives; both link
to `equipment` or to `trade_items`, an items page (no home tile) for the traded items
that are not equipment. Neither page has a `collection`, which keeps them out of
the overall percentage.

### Pages

`tools/gen_pack.py` (`build_pages`) declares everything the companion module
does not know about this game: the `party` roster (request `party`, light and
dark magic kinds, the Echoes field, the EXP table of `sub_821E8308` as
`levels`, an HP gauge with the game's red to green colours), the `sessions`
and `equipment` pages above (source kind labels, `equipment` timeline events),
and the `album` page (fields `score` as a percent and `grade` as A, B or C,
shown once `develop` reaches 0; `develop` drives a white veil over 15 s, and
saving waits for it). The game sends those three album fields from
`UpdateAlbum` in `companion_system.cpp`. The pack also turns community numbers
off and sets square corners (`theme.radius` 0, brand `corner_radius` 0), and
leaves `chapter` and the `level_*` stats out of the daily data
(`daily: false`) while `photos_taken` shows its running total.

### Equipment

The `equipment` items page lists every weapon (item category 1), armor piece (2) and
accessory (3) of the release as three groups. An entry is keyed by the item id
as a string (`"1"` is the Hunting Knife) and carries `owners` (the characters
whose flag bit allows it), its `sources` and `variants` for release only items
(PS3 402 and up). Source kinds:

| kind | from | flag | markers |
|---|---|---|---|
| `chest`, `hidden` | `entities.json` chest `item` (hidden: sparkle) | the chest flag | the chest |
| `unison` | Mysterious Unison chests in `unison.json` | the chest flag | the room map |
| `session` | `sessions.json` rewards (and their `instead` item) | the reward flag, plus `challenge` | the session NPC |
| `shop` | the shop stock tables, matched to NPCs by their `shops` ids | none | the NPC |
| `give` | NPC and examine gives (export 20081), `gives` on the entity; area gives no entity carries (`events.json`) | the give flag (0 left out) | the NPC; none for an area give |
| `drop` | enemy drops (`equipment.json` `encounters`) in each area that can start the encounter (`events.json` `battles`) | none | the field enemies starting it; none for a story battle |
| `start` | the party template's starting gear | none | none |

Gives that repeat a chest or session flag are dropped. Markers use the same
transform and rounding as the map markers, so `map?map=<id>&at=<x>,<y>` lands
on them. `tools/gen_pack.py --with-maps` prints the equipment ids with no
source per release, for triage.

The tables come from `pack/maps/<release>/equipment.json`
(`tools/extract_equipment.py`, reads the executable and the start of each
`btldata/enemy/ep*.bop`): the item master table at 360 `0x17630` / PS3
`0x45D2E8`, the shop stock at 360 `0x15CE0` (68 byte records) / PS3
`0x47A0F8` (74 byte records), the party template at 360 `0x16150` / PS3
`0x479A98` (136 byte rows, starting gear is `u16[4]` at +0x10) and the drops.

**Drops.** A battle rolls up to three items (`sub_8218BA70`): two from the
encounter record and two per enemy from its stat block, each against its
percent chance. Encounter n is the 80 byte record n - 1 at 360 `0x24100` / PS3
`0x51052C`: three enemy slots of two forms as u16 name ids at +28 (the second
form is the light or shadow change; an empty slot ends the list), the i16
`btldata/enemy/ep%03d.bop` number at +40, drop items at +46/+48 and chances at
+50/+51. The battle (`sub_821A0628`, `sub_821A1230`) loads that `.bop` and, for
each name id, copies the part whose stat block carries that id: the `.bop` at
+8 points at {u32 count, u32 part header offsets}, of which the first six are
searched, and a part header holds the name string at +0 and the 168 byte stat
block at +8 (`docs/enemies.md` in the game repo; drops at +52/+54, chances
+56/+57). An encounter whose `.bop` or enemy is missing never loads, so its
drops are left out (on the 360: 17 to 126 and most of 127 to 153). A source is
titled by the dropping enemy (all of the encounter's enemies for a record
drop, first forms only) and the area. Only the form alive at the end of the
battle drops, so a second form's drop is titled `first → second`
(`equipment.json` `changes`); a second form named like its first is not.
Some loadable encounters are started by no area, cutscene or `lib.e` script
and no Unison table (360: 172, 198, 277 to 279; the PS3 adds 300 to 302, 314,
325, 330, 333, 336); the EBOOT's only `li` of 300 to 302 are render state
indices. Their drops keep just the enemy name; 300 to 302 drop what encounter
312 (`sbi04`) also drops.

`events.json` (`tools/extract_map_entities.py`) lists per area what the
script starts: field enemy battles (export 20072), story battles (20073 with a
constant encounter, or 20019 reading a 36 byte table at a constant index, the
encounter at +0) and the Mysterious Unison enemies (20050 fed from a 32 byte
table). Its `gives` are constant gives (20081, native 5003) of items no entity
of the area carries, such as Claves joining with Seraphic Touch and Styx's Veil
at the Mysterious Unison entrance (`uns22`).

Items 253, 261 and 330 are left out: accessories whose name in the item table
is "None" (rows 252, 260 and 329), dummy rows with the equipment bit set. No
script, shop, chest, session or drop gives them.

`state.inventory` comes from `EternalSonataGetOwnedItems` (loose items with
counts, score pieces left out) and `EternalSonataGetEquippedItem(c, slot)` (four
slots per character, keyed by the party id such as `allegretto`). An entry is
held when its id is in either, and done once the server's sticky
`inventory_seen` set has it.

## 5. Auto screenshots

Server budget: 12 auto shots per player per game (oldest evicted), at most 1
per 30 s, 120 KiB each. Native achievements alone are 22, so the ring always
holds the 12 most recent highlights; that is intended.

| Trigger | goal in the `trigger` | `caption` |
|---|---|---|
| Native achievement unlock | `achievement:<id>` | `Unlocked: <title>` |
| Any milestone latched for the first time | `milestone:<id>` | its title (magic by name) |
| Equipment (item category 1 to 3) held for the first time | `equipment:<item id>` | the item's name |
| Session reward flag (1733 to 1809) set for the first time | `reward:<flag>` | `Session reward` |

Goals reached within a second of each other share one shot: the trigger lists
them all separated by `|` (at most 255 characters) and the server attaches the
shot to every matching timeline event; the caption names the first two. During
a won battle's wrap-up the batch waits for the settled results or the level-up
page that shows it. Nothing shoots outside gameplay or within 4 s of a save
load, so restored progress is adopted silently; the first ever read of the
equipment and reward sets is adopted too. Manual shots use the host's own
bind, with trigger `manual`.

## 6. API deliberately not used

* **Individual flags** (`EternalSonataGetFlag`): the game ships no flag name
  table (`docs/flags.md` 6), so no flag is documented as meaningful on its own.
  Only the scenario counter and Encore count are used.
* **Costumes**: Xbox 360 data ships none, so only the four PS3 costumes are
  in the pack (see Costumes above); mod costumes are not catalogued.
* **Enemy API** (`eternalsonata_enemy_api.h`): rebalance overrides only, no
  observation. A per-enemy bestiary could be built at run time from
  `EternalSonataGetBattleEnemyName` plus `battle.down`, but the total is not
  known statically, so it is not in the pack. It can be added later as
  runtime definitions (`defeated_<slug>`).
* **Equipment and magic**: no meaningful "collection" total without a curated
  item list; item names exist but a fixed catalogue would be guesswork.
* **Photos sold**: no sell event exists; `photos_in_album` is the current
  count and `photos_taken` is the counted total.
* **Settings, options, cutscene camera, field position setters**: not
  progression. `EternalSonataGetFieldPosition` is reserved for future map
  support.
* **Custom (mod) achievements and items**: unstable ids.
* **Little Dog Waltz** (piano flag 88) and Crescendo/Serenade (characters 11
  and 12): PS3 data only; the integration ignores them.
