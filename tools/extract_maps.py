#!/usr/bin/env python3
"""Renders a top-down map of every field area from your own Eternal Sonata copy.

    python3 tools/extract_maps.py [--release 360|ps3] [--game-dir DIR] [--scripts-dir DIR]
                                  [--out DIR] [--decoded DIR] [--jobs N] [AREA ...]

Writes pack/maps/<release>/<area>.webp and pack/maps/<release>/areas.json. Run
it once per release (360 and ps3); tools/gen_pack.py --with-maps combines the
two. All of it is gitignored: it is derived from copyrighted game data.
Requires numpy and Pillow. The release is detected from --game-dir when not
given. The PS3 install is already converted to the 360 formats (scripts and
meshes keep their big endian layout), so one decoder serves both.

Each area is cfdata/<area>.e. Its map model is the NMDL named after the area;
its walk meshes (NATR chunks) are what the map shows. Every character walks
on one of them, so only the party leader's are drawn: the rest are enemy and
NPC routes (leader_meshes). Visual meshes (NSHP) facing up are drawn faintly
underneath for landmarks.
Formats: EternalSonataReprise/docs/asset-formats.md, "Field maps".

Orientation: X grows to the right and Z grows downwards, so the map is the
view from above with -Z at the top. Nearly every field camera looks towards
-Z, so this matches how the game frames its areas, and the game is right
handed (sub_82108180 builds a right handed projection), so it is not mirrored.

areas.json maps world coordinates, as EternalSonataGetFieldPosition reports
them, to image pixels (origin top left, y down):

    pixel_x = sx * x + ox        pixel_y = sz * z + oz

Decoding uses the C decoder (scripts/unpack_e.exe) when present: the whole
game takes well under a minute. The pure Python fallback needs a few
seconds per area. --decoded reads already decoded files (DIR/cfdata/<area>.e).
"""
import argparse
import bisect
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("numpy and Pillow are required: pip install numpy pillow")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import l10n  # noqa: E402
import time_of_day  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

FIXED = 64.0            # NATR, NLC2 and bounding spheres are i16 in 1/64 units
LONG_EDGE = (1024, 2048)
PX_PER_UNIT = 16        # before clamping the long edge into LONG_EDGE
SS = 2                  # supersampling, for antialiased edges
WEBP_QUALITY = 88
# Debug and test rooms: zzz01 is the developer warp menu's empty stage.
SKIP_PREFIXES = ("zzz",)

# Colours.
FLOOR_LOW = np.array([206, 186, 146], float)
FLOOR_HIGH = np.array([251, 242, 218], float)
OUTLINE = (92, 64, 38, 255)
SHADOW = (40, 28, 18, 90)
UNDER_LOW = np.array([88, 90, 96], float)
UNDER_HIGH = np.array([168, 166, 160], float)
WATER = np.array([96, 140, 178], float)
UNDER_ALPHA = 140
HALO = 7.0              # world units of surroundings kept around the walk mesh
# Visual faces higher than this above the nearby floor are left out: ceilings
# and rafters indoors, canopies and roofs (kept outdoors as landmarks).
CLEARANCE_INDOOR = 2.5
CLEARANCE_OUTDOOR = 10.0
LIGHT = np.array([-0.45, 1.0, -0.6])
LIGHT /= np.linalg.norm(LIGHT)


def fail(msg):
    sys.exit(f"extract_maps: {msg}")


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------

def detect_release(game_dir):
    """`ps3` when game_dir is a PS3 install (or holds only ps3-* folders), else `360`."""
    for p in (game_dir, *([x for x in game_dir.iterdir()] if game_dir.is_dir() else [])):
        if p.name.lower().startswith("ps3") or (p / "ps3-converted.txt").is_file():
            if (p / "index.vmtoc").is_file():
                return "ps3"
    return "360"


def find_data_root(game_dir, release="360"):
    prefix = release + "-"
    rank = {release + "-pal": 0, release + "-usa": 1}
    cands = [game_dir, game_dir / (release + "-pal")]
    if game_dir.is_dir():
        cands += sorted((p for p in game_dir.iterdir() if p.name.lower().startswith(prefix)),
                        key=lambda p: (rank.get(p.name.lower(), 2), p.name))
    for cand in cands:
        if (cand / "index.vmtoc").is_file():
            return cand
    fail(f"no index.vmtoc in {game_dir} or its {prefix}* folders; "
         "pass --game-dir pointing at the data of that release (EternalSonataReprise/assets)")


def toc_areas(data_root):
    d = (data_root / "index.vmtoc").read_bytes()
    out = []
    for i in range(len(d) // 48):
        name = d[i * 48:i * 48 + 32].split(b"\0")[0].decode("latin1").lower()
        m = re.fullmatch(r"cfdata\\([a-z]{3}\d{2})\.e", name)
        if m:
            out.append(m.group(1))
    return sorted(out)


def load_names(scripts_dir, release="360"):
    """Area titles; the PS3 only areas live in cfdata_names_ps3.txt (mostly unnamed)."""
    names = {}
    files = ["cfdata_names.txt"] + (["cfdata_names_ps3.txt"] if release == "ps3" else [])
    for name in files:
        path = scripts_dir.parent / "docs" / name
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                parts = line.split("	")
                if parts[0] and (parts[0] not in names or len(parts) > 1 and parts[1].strip()):
                    names[parts[0]] = parts[1].strip() if len(parts) > 1 else ""
    return names


_SEP = re.compile(r"\s*[:：・]\s*")


def family_titles(index):
    """Areas the game never names (event stages entered from cutscenes, which
    keep the previous area's title on screen) take the place name their
    siblings share: same three letter prefix, text before the separator."""
    for area, meta in index.items():
        if meta["title"] != area.upper():
            continue
        sibs = [m for a, m in index.items() if a[:3] == area[:3] and m["title"] != a.upper()]
        fams = Counter(m["title"].split(":")[0] for m in sibs)
        if not fams:
            continue
        fam = fams.most_common(1)[0][0]
        sibs = sorted((m for m in sibs if m["title"].split(":")[0] == fam),
                      key=lambda m: (m["title"] != fam, len(m["title"])))
        tr = {}
        for m in sibs:
            for code, t in m.get("title_tr", {}).items():
                if code in tr:
                    continue
                if m["title"] == fam:
                    tr[code] = t
                elif _SEP.search(t):
                    tr[code] = _SEP.split(t, 1)[0]
        meta["title"] = fam
        meta.pop("title_tr", None)
        if tr:
            meta["title_tr"] = tr


class Decoder:
    def __init__(self, data_root, scripts_dir, decoded):
        self.root, self.decoded = data_root, decoded
        exe = scripts_dir / ("unpack_e.exe" if os.name == "nt" else "unpack_e")
        self.exe = exe if exe.is_file() else None
        self.py = scripts_dir / "unpack_e.py"
        self._mod = self._toc = None

    def read(self, area):
        if self.decoded:
            return (self.decoded / "cfdata" / f"{area}.e").read_bytes()
        if self.exe:
            tmp = tempfile.mkdtemp(prefix="esmap_")
            try:
                subprocess.run([str(self.exe), str(self.root), tmp, f"cfdata\\{area}.e"],
                               check=True, stdout=subprocess.DEVNULL)
                return (Path(tmp) / "cfdata" / f"{area}.e").read_bytes()
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        if self._mod is None:
            spec = importlib.util.spec_from_file_location("unpack_e", self.py)
            self._mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self._mod)
            self._toc = self._mod.load_toc(str(self.root))
        data, _, _ = self._mod.unpack_file(f"cfdata/{area}.e", str(self.root), self._toc)
        return data


# ---------------------------------------------------------------------------
# Chunks
# ---------------------------------------------------------------------------

def be32(d, o):
    return struct.unpack_from(">I", d, o)[0]


def be16(d, o):
    return struct.unpack_from(">H", d, o)[0]


def find_area_model(d, area):
    """(start, end) of the NMDL named after the area."""
    want = area.encode()
    for m in re.finditer(b"NMDL", d):
        s = m.start()
        size = be32(d, s + 4)
        if size >= 64 and s + size <= len(d) and d[s + 0x10:s + 0x30].split(b"\0")[0] == want:
            return s, s + size
    return None


def children(d, start, end):
    # The NMDL header is 64 bytes, 96 when bit 2 of its +0x20 flags is set.
    o = start + (96 if be16(d, start + 32) & 2 else 64)
    while o + 8 <= end:
        size = be32(d, o + 4)
        if size < 8 or o + size > end:
            break
        yield d[o:o + 4], o, size
        o += size


def parse_natr(d, o):
    """Walk mesh: (vertices (n, 3) in world units, triangles (m, 3))."""
    nn, nl, nt, nv = struct.unpack_from(">4H", d, o + 0x10)
    p = o + 0x20 + nn * 8                         # skip the quadtree nodes
    tris = np.frombuffer(d, ">u2", nt * 6, p).reshape(nt, 6)[:, :3].astype(np.int64)
    p += nt * 12
    verts = np.frombuffer(d, ">i2", nv * 3, p).reshape(nv, 3).astype(np.float64) / FIXED
    return verts, tris


def _strip(raw):
    out, seg = [], []

    def flush():
        for i in range(len(seg) - 2):
            a, b, c = seg[i], seg[i + 1], seg[i + 2]
            if a != b and b != c and a != c:
                out.append((a, c, b) if i & 1 else (a, b, c))
        seg.clear()
    for v in raw:
        if v == 0xFFFF:
            flush()
        else:
            seg.append(v)
    flush()
    return out


def _sections(d, end, fs, vc, fc):
    """Face sections (offset, count): records then strips, or interleaved."""
    secs, cur = [], fs + fc * 16
    for s in range(fc):
        n = be16(d, fs + s * 16 + 14)
        if n < 3 or n > vc * 8:
            secs = None
            break
        secs.append((cur, n))
        cur += n * 2
    if secs is not None and cur <= end and end - cur <= 4:
        return secs
    secs, cur = [], fs
    for _ in range(fc):
        if cur + 16 > end:
            return None
        n = be16(d, cur + 14)
        if n < 3 or n > vc * 8:
            return None
        secs.append((cur + 16, n))
        cur += 16 + n * 2
        if cur > end:
            return None
    return secs if end - cur <= 4 else None


def parse_nshp(d, o):
    """Static mesh: (name, positions, triangles, radius) or None. The vertex
    stride is not stored, so it is found by which one makes the face sections
    land exactly on the chunk end (as eternal-sonata-studio does)."""
    end = o + be32(d, o + 4)
    name = d[o + 8:o + 0x18].split(b"\0")[0].decode("latin1").lower()
    vc, fc, bones = be16(d, o + 0x1A), be16(d, o + 0x1E), d[o + 0x20]
    if bones or vc < 3:
        return None
    radius = struct.unpack_from(">h", d, o + 0x2A)[0] / FIXED
    base = o + 0x38
    for vs in (base, base + 32):
        for st in (24, 28, 32, 20, 16):
            fs = vs + vc * st
            if fs + fc * 16 > end:
                continue
            x = np.frombuffer(d, ">f4", 1, vs)[0]
            if not np.isfinite(x) or abs(x) > 10000:
                continue
            secs = _sections(d, end, fs, vc, fc)
            if not secs:
                continue
            tris = []
            ok = True
            for off, n in secs:
                raw = struct.unpack_from(">%dH" % n, d, off)
                if max((v for v in raw if v != 0xFFFF), default=0) >= vc:
                    ok = False
                    break
                tris += _strip(raw)
            if not ok or not tris:
                continue
            raw = np.frombuffer(d, np.uint8, vc * st, vs).reshape(vc, st)
            pos = raw[:, :12].copy().view(">f4").astype(np.float64)
            if not np.isfinite(pos).all():
                continue
            return name, pos, np.array(tris, np.int64), radius
        # Draw-array meshes: a 12 byte footer after the vertices, no strips.
        for st in (48, 24):
            ft = vs + vc * st
            if ft + 12 == end and be16(d, ft + 4) == vc:
                raw = np.frombuffer(d, np.uint8, vc * st, vs).reshape(vc, st)
                pos = raw[:, :12].copy().view(">f4").astype(np.float64)
                n = vc // 3 * 3
                return name, pos, np.arange(n).reshape(-1, 3), radius
    return None


_ENTITIES = None
NAT_SET_WALK = 1064     # (obj, 0x8000 | NATR index)
LEADER = 1


def _entities():
    global _ENTITIES
    if _ENTITIES is None:
        spec = importlib.util.spec_from_file_location(
            "extract_map_entities", Path(__file__).with_name("extract_map_entities.py"))
        _ENTITIES = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_ENTITIES)
    return _ENTITIES


def leader_meshes(d):
    """NATR indices the party leader walks on, or None when the script hides
    it. Each character stands on one NATR, picked by the u16 at object +120
    (sub_820E94E8, sub_820FC890); it starts at 0 and native 1064 changes it.
    The other NATRs confine field enemies and NPCs: drawn as floor they show
    shapes nobody can walk on (kzf60's enemy patrol strips)."""
    me = _entities()
    sc = me.Script(d)
    calls, _ = me.simulate(sc)
    ins = sc.insns
    # Function starts: frame ops and whatever follows a ret.
    starts = sorted({0x18} | {o for o, op, _ in ins if op in (0x7f, 0x80)} |
                    {ins[i + 1][0] for i in range(len(ins) - 1) if ins[i][1] == 0x7c})
    direct = {}
    pointed = set()
    for o, op, arg in ins:
        if isinstance(arg, tuple) and arg[0] == 'p':
            if op == 0x7a:
                direct.setdefault(arg[1], []).append(calls.get(o, (None, []))[1])
            else:
                pointed.add(arg[1])

    def values(v, fn):
        """Constants v can hold: a local at +8 is the function's first argument."""
        if v and v[0] == 'c':
            return {v[1]}
        if v == ('arg', 8) and fn not in pointed:
            out = set()
            for args in direct.get(fn, []):
                if not args or not args[0] or args[0][0] != 'c':
                    return None
                out.add(args[0][1])
            return out
        return None

    keep = {0}
    for site, (tgt, args) in calls.items():
        if tgt != ('n', NAT_SET_WALK) or len(args) < 2:
            continue
        fn = starts[bisect.bisect_right(starts, site) - 1]
        if fn != 0x18 and fn not in direct and fn not in pointed:
            continue                    # dead code shared by many areas
        objs, idx = values(args[0], fn), values(args[1], fn)
        if objs is not None and LEADER not in objs:
            continue
        if idx is None:
            return None
        keep |= {v & 0xFFF for v in idx if v & 0xF000 == 0x8000}
    return keep


def load_area(d, area):
    span = find_area_model(d, area)
    if not span:
        return None
    walk, shapes = [], []
    for tag, off, _ in children(d, *span):
        if tag == b"NATR":
            walk.append(parse_natr(d, off))
        elif tag == b"NSHP":
            try:
                m = parse_nshp(d, off)
            except (struct.error, ValueError):
                m = None
            if m:
                shapes.append(m)
    return walk, shapes


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def components(tris, nverts):
    """Connected pieces of one walk mesh, as lists of triangle indices."""
    parent = list(range(nverts))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in tris:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    groups = {}
    for i, t in enumerate(tris):
        groups.setdefault(find(t[0]), []).append(i)
    return list(groups.values())


def boundary_keys(walk):
    """Edges used by one walk triangle only, keyed by position: pieces that
    abut without sharing vertices then show no seam."""
    count = {}
    for v, t in walk:
        q = np.round(v * FIXED).astype(np.int64)
        for tri in t:
            for i, j in ((0, 1), (1, 2), (2, 0)):
                k = tuple(sorted((tuple(q[tri[i]]), tuple(q[tri[j]]))))
                count[k] = count.get(k, 0) + 1
    return {k for k, n in count.items() if n == 1}


def dilate(grid, steps, fill):
    """Running 3x3 maximum, `steps` times."""
    for _ in range(steps):
        p = np.pad(grid, 1, constant_values=fill)
        grid = np.max([p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx]
                       for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)
    return grid


def shade(normals, heights, lo, hi, h0, h1):
    # A flat room sits mid ramp; height differences under 6 units stay subtle.
    span = max(h1 - h0, 6.0)
    t = np.clip(0.6 + (heights - (h0 + h1) / 2) / span, 0, 1)[:, None]
    base = lo + (hi - lo) * t
    lam = np.clip(normals @ LIGHT, 0, 1)[:, None]
    return np.clip(base * (0.78 + 0.22 * lam), 0, 255).astype(np.uint8)


def unit_normals(p, t, flip=False):
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    n = np.cross(c - a, b - a) if flip else np.cross(b - a, c - a)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def dedupe(walk):
    """Drops triangles an earlier walk mesh already has: the leader's later
    NATR often repeats the first one, which would hide every outline."""
    seen, out = set(), []
    for v, t in walk:
        q = np.round(v * FIXED).astype(np.int64)
        keep = []
        for i, tri in enumerate(t):
            k = tuple(sorted(tuple(q[x]) for x in tri))
            if k not in seen and len(set(k)) == 3:
                seen.add(k)
                keep.append(i)
        if keep:
            out.append((v, t[keep]))
    return out


def render(walk, shapes):
    walk = dedupe(walk)
    allv = np.concatenate([v[np.unique(t)] for v, t in walk if len(t)])
    lo, hi = allv[:, [0, 2]].min(0), allv[:, [0, 2]].max(0)
    ext = hi - lo
    margin = max(2.0, 0.04 * ext.max())
    lo, hi = lo - margin, hi + margin
    ext = hi - lo
    long_px = int(np.clip(round(ext.max() * PX_PER_UNIT), *LONG_EDGE))
    ppu = long_px / ext.max()
    w, h = max(1, round(ext[0] * ppu)), max(1, round(ext[1] * ppu))
    S = ppu * SS

    def to_px(p):
        return np.stack([(p[:, 0] - lo[0]) * S, (p[:, 2] - lo[1]) * S], 1)

    h0, h1 = np.percentile(allv[:, 1], [2, 98])

    # Coarse grid of the highest floor near each cell: it limits the underlay
    # to the walkable area's surroundings and to what is not overhead.
    cell = max(0.5, ext.max() / 256)
    gw, gh = int(ext[0] / cell) + 1, int(ext[1] / cell) + 1
    floor = np.full((gh, gw), -np.inf)
    for v, t in walk:
        tv = v[t]
        x0 = ((tv[:, :, 0].min(1) - lo[0]) / cell).astype(int)
        x1 = ((tv[:, :, 0].max(1) - lo[0]) / cell).astype(int)
        z0 = ((tv[:, :, 2].min(1) - lo[1]) / cell).astype(int)
        z1 = ((tv[:, :, 2].max(1) - lo[1]) / cell).astype(int)
        ty = tv[:, :, 1].max(1)
        for i in range(len(t)):
            sl = floor[z0[i]:z1[i] + 1, x0[i]:x1[i] + 1]
            np.maximum(sl, ty[i], out=sl)
    reach = max(1, round(HALO / cell))
    near = dilate(floor, reach, -np.inf)
    ring = np.zeros(floor.shape)
    grown = np.isfinite(floor)
    for k in range(reach):
        ring += grown
        grown = dilate(grown, 1, False)
    fade = Image.fromarray(np.clip(ring / max(1, reach - 1) * 255, 0, 255).astype(np.uint8))
    fade = fade.resize((w * SS, h * SS), Image.BILINEAR)

    # Indoors when faces looking down hang over most of the floor: a ceiling.
    usable = [m for m in shapes if "sky" not in m[0] and m[3] <= 1.5 * ext.max()]
    cover = Image.new("1", (gw, gh), 0)
    cd = ImageDraw.Draw(cover)
    for _, pos, tris, _ in usable:
        tv = pos[tris[unit_normals(pos, tris, flip=True)[:, 1] < -0.5]]
        cx = ((tv[:, :, 0].mean(1) - lo[0]) / cell).astype(int)
        cz = ((tv[:, :, 2].mean(1) - lo[1]) / cell).astype(int)
        ok = (cx >= 0) & (cx < gw) & (cz >= 0) & (cz < gh)
        tv, cx, cz = tv[ok], cx[ok], cz[ok]
        tv = tv[tv[:, :, 1].min(1) > near[cz, cx] + 3]
        for tri in tv:
            cd.polygon([((x - lo[0]) / cell, (z - lo[1]) / cell) for x, _, z in tri], fill=1)
    cover = np.asarray(cover, bool)
    walkable = np.isfinite(floor)
    indoor = cover[walkable].mean() > 0.7
    clearance = CLEARANCE_INDOOR if indoor else CLEARANCE_OUTDOOR

    # Underlay: the visual model's upward faces. The stored normals show that
    # front faces wind the other way from the strips' natural order.
    under = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ud = ImageDraw.Draw(under)
    polys = []
    for name, pos, tris, radius in usable:
        n = unit_normals(pos, tris, flip=True)
        keep = n[:, 1] > 0.25
        if not keep.any():
            continue
        t, n = tris[keep], n[keep]
        cen = pos[t].mean(1)
        gx = np.clip(((cen[:, 0] - lo[0]) / cell).astype(int), 0, gw - 1)
        gz = np.clip(((cen[:, 2] - lo[1]) / cell).astype(int), 0, gh - 1)
        inside = ((cen[:, 0] > lo[0]) & (cen[:, 0] < hi[0]) &
                  (cen[:, 2] > lo[1]) & (cen[:, 2] < hi[1]))
        inside &= cen[:, 1] < near[gz, gx] + clearance
        if not inside.any():
            continue
        t, n, cen = t[inside], n[inside], cen[inside]
        if any(k in name for k in ("mizu", "water", "umi")):
            col = np.clip(WATER * (0.85 + 0.15 * (n @ LIGHT))[:, None], 0, 255).astype(np.uint8)
        else:
            col = shade(n, cen[:, 1], UNDER_LOW, UNDER_HIGH, h0 - 4, h1 + 4)
        px = to_px(pos)
        for i in range(len(t)):
            polys.append((cen[i, 1], px[t[i]], tuple(col[i])))
    polys.sort(key=lambda q: q[0])
    for _, pts, col in polys:
        xy = [tuple(p) for p in pts]
        ud.polygon(xy, fill=col + (255,), outline=col + (255,))
    alpha = Image.fromarray((np.asarray(under.getchannel("A"), np.uint32) *
                             np.asarray(fade, np.uint32) * UNDER_ALPHA // (255 * 255))
                            .astype(np.uint8))
    under.putalpha(alpha)

    # Walk mesh, lowest piece first so upper floors cover what lies beneath.
    img = under
    draw = ImageDraw.Draw(img)
    edges = boundary_keys(walk)
    pieces = []
    for v, t in walk:
        for comp in components(t, len(v)):
            ct = t[comp]
            pieces.append((v[ct].reshape(-1, 3)[:, 1].mean(), v, ct))
    pieces.sort(key=lambda q: q[0])
    line = max(2, round(1.6 * SS * (1 + ppu / 40)))
    shadow = max(2, round(0.25 * S))
    for _, v, ct in pieces:
        px = to_px(v)
        q = np.round(v * FIXED).astype(np.int64)
        n = unit_normals(v, ct)
        n[n[:, 1] < 0] *= -1
        ys = v[ct][:, :, 1].mean(1)
        col = shade(n, ys, FLOOR_LOW, FLOOR_HIGH, h0, h1)
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        for tri in ct:
            sd.polygon([tuple(p + shadow) for p in px[tri]], fill=SHADOW)
        img.alpha_composite(sh)
        for i in np.argsort(ys):
            xy = [tuple(p) for p in px[ct[i]]]
            c = tuple(col[i]) + (255,)
            draw.polygon(xy, fill=c, outline=c)
        r = line / 2
        for tri in ct:
            for i, j in ((0, 1), (1, 2), (2, 0)):
                a, b = tri[i], tri[j]
                if tuple(sorted((tuple(q[a]), tuple(q[b])))) not in edges:
                    continue
                draw.line([tuple(px[a]), tuple(px[b])], fill=OUTLINE, width=line)
                for p in (px[a], px[b]):
                    draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=OUTLINE)

    img = img.resize((w, h), Image.LANCZOS)
    transform = {"sx": round(ppu, 6), "ox": round(-lo[0] * ppu, 3),
                 "sz": round(ppu, 6), "oz": round(-lo[1] * ppu, 3)}
    return img, transform, indoor


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def work(job):
    area, data_root, scripts_dir, decoded, out, title = job
    t0 = time.time()
    try:
        d = Decoder(data_root, scripts_dir, decoded).read(area)
        title_tr = l10n.area_title_tr(d, title, l10n.load_btx(scripts_dir))
        tod = time_of_day.classify(d)
        loaded = load_area(d, area)
        if not loaded:
            return area, None, "no map model named after the area"
        walk, shapes = loaded
        keep = leader_meshes(d)
        del d
        if keep is not None:
            walk = [w for i, w in enumerate(walk) if i in keep]
        if not any(len(t) for _, t in walk):
            return area, None, "no walk mesh"
        img, transform, indoor = render(walk, shapes)
        img.save(out / f"{area}.webp", format="WEBP", quality=WEBP_QUALITY, method=4)
        return area, {"width": img.width, "height": img.height, "transform": transform, "time": tod,
                      **({"title_tr": title_tr} if title_tr else {})}, f"{time.time() - t0:.1f}s{' indoor' if indoor else ''}"
    except Exception as e:  # noqa: BLE001  report and keep going
        return area, None, f"failed: {e!r}"


# The game's menu art has no map icon, so the home tile uses one of our renders.
TILE_ICON_AREA = "xlp01"


def write_tile_icon(maps_dir, dest, size=192, fit=152):
    src = maps_dir / f"{TILE_ICON_AREA}.webp"
    if not src.is_file():
        return
    im = Image.open(src).convert("RGBA")
    bbox = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        im = im.crop(bbox)
    scale = fit / max(im.size)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "assets")
    ap.add_argument("--scripts-dir", type=Path, default=ROOT.parent / "EternalSonataReprise" / "scripts")
    ap.add_argument("--release", choices=("360", "ps3"), help="default: detected from --game-dir")
    ap.add_argument("--out", type=Path, help="default: pack/maps/<release>")
    ap.add_argument("--decoded", type=Path, help="already decoded data (DIR/cfdata/<area>.e)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("areas", nargs="*", help="only these area ids (default: all)")
    args = ap.parse_args()

    scripts_dir = args.scripts_dir.resolve()
    game_dir = args.game_dir.resolve()
    release = args.release or detect_release(game_dir)
    data_root = find_data_root(game_dir, release)
    names = load_names(scripts_dir, release)
    out = args.out or ROOT / "pack" / "maps" / release
    out.mkdir(parents=True, exist_ok=True)

    areas = toc_areas(data_root)
    if args.areas:
        want = {a.lower() for a in args.areas}
        areas = [a for a in areas if a in want]
    skipped = {a: "debug room" for a in areas if a.startswith(SKIP_PREFIXES)}
    areas = [a for a in areas if a not in skipped]
    decoded = args.decoded.resolve() if args.decoded else None

    index_path = out / "areas.json"
    index = {}
    if args.areas and index_path.is_file():
        index = json.loads(index_path.read_text(encoding="utf-8"))

    t0 = time.time()
    jobs = [(a, data_root, scripts_dir, decoded, out, names.get(a, "")) for a in areas]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for area, meta, note in pool.map(work, jobs):
            if meta is None:
                skipped[area] = note
                print(f"{area}: skipped, {note}")
                continue
            index[area] = {"title": names.get(area) or area.upper(), **meta}
            print(f"{area}: {meta['width']}x{meta['height']} {note}")

    index = dict(sorted(index.items()))
    family_titles(index)
    index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(index)} {release} maps to {out} in {time.time() - t0:.0f}s")
    if release == "360" and args.out is None:
        write_tile_icon(out, ROOT / "pack" / "assets" / "icons" / "map.png")
    for area, why in sorted(skipped.items()):
        print(f"  skipped {area}: {why}")


if __name__ == "__main__":
    main()
