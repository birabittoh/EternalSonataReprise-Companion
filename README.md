# Eternal Sonata Companion

An unofficial, fan-made companion for the
[Eternal Sonata recompilation](https://github.com/birabittoh/EternalSonataReprise).
It is the game pack, branding and deployment for the generic
[recomp-companion](https://github.com/birabittoh/recomp-companion) system: the
game reports your progress, a small server stores it per Discord user, and a
phone app shows what you have done and what is left. Not affiliated with or
endorsed by the game's creators or publisher; no game art is included.

## What is here

| Path | Purpose |
|---|---|
| `pack/` | Game pack (`pack.json`, icon, `maps/` notes), served as `/packs/eternalsonata` |
| `brand/` | PWA build override (name, colours, fonts, icons) |
| `docs/mapping.md` | Contract: every pack id and the game API call or event that feeds it |
| `deploy/` | `docker-compose.yml`, `Dockerfile`, `.env.example` |
| `scripts/validate_pack.py` | Checks `pack.json` against the pack spec |
| `tools/` | Generators for `pack.json` and the icons |
| `ext/recomp-companion` | Submodule: the server, PWA and client library |

The catalogue has 22 native achievements, 78 milestones (story chapters,
party, Score Pieces, piano music and OST, photography, battle firsts,
Encore) and 39 stats. Everything is backed by the game's mod API; see
`docs/mapping.md`.

## Self-hosting

You need Docker with Compose, a public HTTPS URL (a reverse proxy such as Caddy
or nginx in front of port 8787), and a Discord application for login.

```bash
git clone --recurse-submodules <this repo>
cd EternalSonataReprise-Companion
python3 scripts/validate_pack.py
cp deploy/.env.example deploy/.env      # fill in URL, Discord keys, session secret
docker compose -f deploy/docker-compose.yml up -d --build
```

Create the Discord application at the developer portal, add the redirect
`<RCOMP_PUBLIC_URL>/auth/discord/callback` and copy the client id and secret
into `deploy/.env`. Data (SQLite and, by default, screenshots) lives in the
`companion-data` volume; back that up. Edit the catalogue by changing
`tools/gen_pack.py` and running it, then `scripts/validate_pack.py`; the pack
folder is mounted read-only, so a restart is enough to pick up changes.

To regenerate the icons: `pip install pillow && python3 tools/gen_icons.py`.

## How players pair

1. In the game, open the companion pairing screen. It asks your server for a
   code and shows a QR code and an `XXXX-XXXX` code.
2. On a phone, scan the QR code (or open the link). The app asks you to log in
   with Discord, then to confirm pairing the device.
3. On Android, where the game and the browser are on the same device, the game
   offers to open the pairing link directly instead of a QR code.
4. The game stores a device token locally and syncs a small delta every 15
   seconds only when something changed. Unpair from the game or from the app's
   device list.

## Storage budget

Progress data is tiny (a few KiB per player). Screenshots are the only real
cost: each is a JPEG of at most 960 px on its long edge and 120 KiB. The
server keeps at most 12 automatic and 12 manual shots per player per game and
at most 8 MiB per player across games, evicting the oldest. Worst case is
about 3 MiB per player for this game (24 shots at 120 KiB), so 100 players fit
in roughly 300 MiB. Tune with the `RCOMP_SHOT_*` variables in `.env`, or point
`RCOMP_BLOB_DRIVER=s3` at an S3 compatible bucket.

## Notes

The submodule currently tracks the upstream default branch; the Dockerfile in
`deploy/` assumes the upstream layout `server/` and `pwa/` and the `RCOMP_*`
variables used there. If upstream ships its own Dockerfile, switch compose to
it and keep the `brand` additional context.
