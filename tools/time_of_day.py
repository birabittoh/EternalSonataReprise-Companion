"""Day, evening or night of each field area, from the lighting in its cfdata/<area>.e.

`classify(e_bytes)` reads the NLIT light records and the NFOG fog colour.
The CLI writes `"time"` into pack/maps/<release>/areas.json in place, without
re-rendering the maps (extract_maps.py also calls `classify` for the areas it
renders):

    python3 tools/time_of_day.py --game-dir ../EternalSonataReprise/assets-build
    python3 tools/time_of_day.py --game-dir ../EternalSonataReprise/assets/ps3-usa
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
TIMES = ("day", "evening", "night")


def lights(d):
    """[(name, argb)] of every NLIT record, and the fog ARGB (None when absent)."""
    out, fog = [], None
    o = 0
    while True:
        o = d.find(b"NLIT", o)
        if o < 0:
            break
        size = struct.unpack_from(">I", d, o + 4)[0]
        if size > 8 and (size - 8) % 48 == 0 and o + size <= len(d):
            for r in range(o + 8, o + size, 48):
                name = d[r:r + 16].split(b"\0")[0].decode("latin1")
                out.append((name, struct.unpack_from(">I", d, r + 20)[0]))
        o += 4
    o = 0
    while True:
        o = d.find(b"NFOG", o)
        if o < 0:
            break
        if struct.unpack_from(">I", d, o + 4)[0] == 24 and o + 24 <= len(d):
            fog = struct.unpack_from(">I", d, o + 12)[0]
            break
        o += 4
    return out, fog


def rgb(c):
    return (c >> 16) & 255, (c >> 8) & 255, c & 255


def lum(c):
    r, g, b = rgb(c)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


def blue(c):
    r, _g, b = rgb(c)
    return b > r


def classify_lights(ls, fog):
    amb = [c for n, c in ls if n.startswith("ambientLight")]
    pts = [c for n, c in ls if n.startswith("pointLight")]
    # The first ambient record is the area's; take it as the reference.
    a = amb[0] if amb else None
    a_blue = a is not None and blue(a)
    if a is not None and a_blue and lum(a) < 0.45:
        return "night"
    if fog is not None and blue(fog):
        if lum(fog) < 0.25 and a_blue:
            return "night"
        if lum(fog) < 0.45 and pts and sum(blue(c) for c in pts) * 2 > len(pts):
            return "night"
    for n, c in ls:
        r, g, b = rgb(c)
        if n.startswith("yuugata") or (n.startswith("directionalLigh") and r >= 0xE0 and g <= 0x80 and b <= 0x40):
            return "evening"
    return "day"


def classify(e_bytes):
    """"day", "evening" or "night"."""
    return classify_lights(*lights(e_bytes))


def main():
    import extract_maps as em
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>")
    ap.add_argument("--decoded", type=Path, help="already decoded data (DIR/cfdata/<area>.e)")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the lights of every area")
    args = ap.parse_args()

    game_dir = args.game_dir.resolve()
    release = args.release or em.detect_release(game_dir)
    out = args.out or ROOT / "pack" / "maps" / release
    f = out / "areas.json"
    if not f.is_file():
        sys.exit(f"time_of_day: {f} not found; run extract_maps.py first")
    areas = json.loads(f.read_text(encoding="utf-8"))
    dec = em.Decoder(em.find_data_root(game_dir, release), args.scripts_dir.resolve(),
                     args.decoded.resolve() if args.decoded else None)
    n = {t: 0 for t in TIMES}
    for aid, a in areas.items():
        if "image_of" in a or "_" in aid:
            continue
        try:
            ls, fog = lights(dec.read(aid))
        except Exception as e:  # noqa: BLE001
            print(f"{aid}: skipped, {e!r}")
            continue
        a["time"] = t = classify_lights(ls, fog)
        n[t] += 1
        if args.verbose:
            print(aid, t, fog if fog is None else f"fog {fog:08x}", [(k, f"{c:08x}") for k, c in ls])
    f.write_text(json.dumps(areas, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"time_of_day {release}: " + ", ".join(f"{v} {k}" for k, v in n.items()))


if __name__ == "__main__":
    main()
