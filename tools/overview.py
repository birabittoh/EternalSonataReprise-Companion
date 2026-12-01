"""World overview: every map of a release laid out so the passages between them
read, with small thumbnails. Called by gen_pack.py --with-maps; writes
pack/maps/overview/ (gitignored, game derived).

Areas have their own coordinates, so the layout is built from the passages.
A passage near a map's edge puts its destination beside that edge, aligned on
the passage; a passage away from every edge (a door, stairs) is a `door` link
and its destination goes in the nearest free spot instead. Groups of maps the
passages do not connect sit beside the maps that share their id prefix.
Mysterious Unison rooms are left out: they have their own maps.

Day and night versions of a place (`alt` groups) are one node: the group's
primary is laid out, and the other members share its rectangle with their own
thumbnail and transform so the same world point lands on the same spot."""
import collections
import hashlib
import io
import json
import math
import re

import numpy as np
from PIL import Image

from gen_maps_pack import alt_groups, load_areas

EDGE = 7.0       # world units from the walkable edge that still count as on it
GAP = 3.0        # world units between maps
MARGIN = 4.0     # world units around the whole overview; the app adds screen space
THUMB = 2.0      # thumbnail pixels per world unit
FLOOR_COLS = 3   # Mysterious Unison floors per row
OPP = dict(N="S", S="N", E="W", W="E")
HASHED = re.compile(r"^[a-z0-9_]+\.[0-9a-f]{8}\.(webp|json)$")


class Packer:
    """Placed rectangles, with a vectorised overlap test."""

    def __init__(self):
        self.r = np.zeros((0, 4))

    def hits(self, x0, y0, x1, y1):
        if not len(self.r):
            return False
        g = GAP / 2
        r = self.r
        return bool(np.any((x0 < r[:, 2] + g) & (r[:, 0] < x1 + g) & (y0 < r[:, 3] + g) & (r[:, 1] < y1 + g)))

    def hits_any(self, rects):
        if not len(self.r):
            return False
        g = GAP / 2
        a, r = rects[:, None, :], self.r[None, :, :]
        return bool(np.any((a[..., 0] < r[..., 2] + g) & (r[..., 0] < a[..., 2] + g)
                           & (a[..., 1] < r[..., 3] + g) & (r[..., 1] < a[..., 3] + g)))

    def add(self, x0, y0, x1, y1):
        self.r = np.vstack([self.r, [x0, y0, x1, y1]])


def load_maps(d):
    areas = load_areas(d)
    ents_f = d / "entities.json"
    ents = json.loads(ents_f.read_text(encoding="utf-8")) if ents_f.is_file() else {}
    uns_f = d / "unison.json"
    unison = json.loads(uns_f.read_text(encoding="utf-8")) if uns_f.is_file() else {}
    # Mysterious Unison layouts are only drawn as their rooms, which reuse them.
    places = [(aid, aid, ents.get(aid, [])) for aid in areas if not aid.startswith("uns")]
    places += [(nid, spec["layout"], spec.get("markers", [])) for nid, spec in unison.items() if spec.get("layout") in areas]
    maps, boxes = {}, {}
    for aid, lid, marks in places:
        ar = areas[lid]
        img = d / f"{lid}.webp"
        if "image_of" in ar or not img.is_file():
            continue
        if lid not in boxes:
            ys, xs = np.nonzero(np.asarray(Image.open(img).getchannel("A")) > 8)
            boxes[lid] = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1) if len(xs) else None
        if not boxes[lid]:
            continue
        t = ar["transform"]
        s = t["sx"]
        x0, y0, x1, y1 = boxes[lid]
        maps[aid] = dict(img=img, stem=lid, s=s, t=t, marks=marks, crop=(x0, y0, x1, y1), w=(x1 - x0) / s, h=(y1 - y0) / s)
    # Alternates take the primary's world rectangle, cut from their own image.
    alts = alt_groups({i: areas[i] for i in maps if i in areas})
    for i, alt in alts.items():
        p = maps[alt["group"]]
        if i == alt["group"]:
            continue
        m, tp = maps[i], p["t"]
        cx0, cy0, cx1, cy1 = p["crop"]
        wx = [(cx0 - tp["ox"]) / tp["sx"], (cx1 - tp["ox"]) / tp["sx"]]
        wz = [(cy0 - tp["oz"]) / tp["sz"], (cy1 - tp["oz"]) / tp["sz"]]
        t = m["t"]
        m["crop"] = (round(t["sx"] * wx[0] + t["ox"]), round(t["sz"] * wz[0] + t["oz"]),
                     round(t["sx"] * wx[1] + t["ox"]), round(t["sz"] * wz[1] + t["oz"]))
        m["w"], m["h"] = p["w"], p["h"]
    for aid, m in maps.items():
        m["ps"] = []
        m["alt"] = alts.get(aid, {}).get("group", aid)
        t, s, (x0, y0, _x1, _y1) = m["t"], m["s"], m["crop"]
        for e in m["marks"]:
            if e.get("kind") != "passage" or not e.get("dest"):
                continue
            px = (t["sx"] * e["x"] + t["ox"] - x0) / s
            py = (t["sz"] * e["z"] + t["oz"] - y0) / s
            dist = dict(W=px, E=m["w"] - px, N=py, S=m["h"] - py)
            side = min(dist, key=dist.get)
            m["ps"].append(dict(dest=e["dest"], x=px, y=py, side=side, du=dist[side]))
    return maps


def layout(maps, floors=False):
    """{id: (x, y)} top left of each map's walkable box, in world units, and the links."""
    def port(a, b):
        ps = [p for p in maps[a]["ps"] if p["dest"] == b]
        return min(ps, key=lambda p: p["du"]) if ps else None

    links = {}
    for a in maps:
        for p in maps[a]["ps"]:
            b = p["dest"]
            if b in maps and b != a:
                k = tuple(sorted((a, b)))
                ends = (port(*k), port(k[1], k[0]))
                links[k] = "edge" if all(q is None or q["du"] <= EDGE for q in ends) else "door"
    adj = collections.defaultdict(list)
    for (a, b), kind in links.items():
        adj[a].append((b, kind))
        adj[b].append((a, kind))

    pushed = set()  # edge neighbours that could not sit at their passage

    def spiral(pk, cx, cy, w, h):
        for r in range(0, 6000, 3):
            n = max(1, r // 3)
            for k in range(2 * n):
                ang = math.pi * k / n
                x, y = cx + r * math.cos(ang) - w / 2, cy + r * math.sin(ang) - h / 2
                if not pk.hits(x, y, x + w, y + h):
                    return x, y
        raise RuntimeError("no room")

    def beside(pk, pos, a, b):
        pa, pb = port(a, b), port(b, a)
        ax, ay = pos[a]
        A, B = maps[a], maps[b]
        side = pa["side"] if pa else OPP[pb["side"]]
        qx, qy = (ax + pa["x"], ay + pa["y"]) if pa else (ax + A["w"] / 2, ay + A["h"] / 2)
        bx = pb["x"] if pb and pb["side"] in "NS" else B["w"] / 2
        by = pb["y"] if pb and pb["side"] in "EW" else B["h"] / 2
        base, step = {
            "N": ((qx - bx, ay - GAP - B["h"]), (0, -1)),
            "S": ((qx - bx, ay + A["h"] + GAP), (0, 1)),
            "W": ((ax - GAP - B["w"], qy - by), (-1, 0)),
            "E": ((ax + A["w"] + GAP, qy - by), (1, 0)),
        }[side]
        # Slide along the side first, then step outwards.
        for k in range(60):
            for j in range(40):
                sl = (j + 1) // 2 * 3.0 * (1 if j % 2 else -1)
                x = base[0] + step[0] * k * 3.0 + (sl if step[1] else 0)
                y = base[1] + step[1] * k * 3.0 + (sl if step[0] else 0)
                if not pk.hits(x, y, x + B["w"], y + B["h"]):
                    if k or j:
                        pushed.add(tuple(sorted((a, b))))
                    return x, y
        pushed.add(tuple(sorted((a, b))))
        return spiral(pk, base[0] + B["w"] / 2, base[1] + B["h"] / 2, B["w"], B["h"])

    def edge_block(root):
        """Maps joined by edge passages, laid out side by side; it moves as one."""
        pos, pk = {root: (0.0, 0.0)}, Packer()
        pk.add(0, 0, maps[root]["w"], maps[root]["h"])
        q = collections.deque([root])
        while q:
            a = q.popleft()
            for b, kind in sorted(adj[a]):
                if kind == "edge" and b not in pos:
                    pos[b] = beside(pk, pos, a, b)
                    pk.add(*pos[b], pos[b][0] + maps[b]["w"], pos[b][1] + maps[b]["h"])
                    q.append(b)
        return pos

    size = lambda c: (len(c), sum(maps[i]["w"] * maps[i]["h"] for i in c))
    blocks, block_of = [], {}
    for root in sorted(maps, key=lambda i: (-maps[i]["w"] * maps[i]["h"], i)):
        if root not in block_of:
            c = edge_block(root)
            for i in c:
                block_of[i] = len(blocks)
            blocks.append(c)

    world, pk = {}, Packer()

    def drop(c, ax, ay, bx, by):
        """Moves block c so its point (bx, by) is as near (ax, ay) as free space allows."""
        rects = np.array([[p[0], p[1], p[0] + maps[i]["w"], p[1] + maps[i]["h"]] for i, p in c.items()])
        for r in range(0, 12000, 3):
            n = max(1, r // 3)
            for k in range(2 * n):
                dx = ax - bx + r * math.cos(math.pi * k / n)
                dy = ay - by + r * math.sin(math.pi * k / n)
                if not pk.hits_any(rects + [dx, dy, dx, dy]):
                    for i, p in c.items():
                        world[i] = (p[0] + dx, p[1] + dy)
                    pk.r = np.vstack([pk.r, rects + [dx, dy, dx, dy]])
                    return
        raise RuntimeError("no room")

    def door_point(i, j, at):
        p = port(i, j)
        return (at[0] + p["x"], at[1] + p["y"]) if p else (at[0] + maps[i]["w"] / 2, at[1] + maps[i]["h"] / 2)

    def door_order(start, allowed):
        """Blocks reached through doors from start, each after one it opens from."""
        order, q, got = [start], collections.deque([start]), {start}
        while q:
            for i in sorted(blocks[q.popleft()]):
                for j, _kind in sorted(adj[i]):
                    n = block_of[j]
                    if n in allowed and n not in got:
                        got.add(n)
                        order.append(n)
                        q.append(n)
        return order

    def place_group(g, ax, ay):
        first = blocks[g[0]]
        cx = sum(p[0] + maps[i]["w"] / 2 for i, p in first.items()) / len(first)
        cy = sum(p[1] + maps[i]["h"] / 2 for i, p in first.items()) / len(first)
        drop(first, ax, ay, cx, cy)
        for n in g[1:]:
            c = blocks[n]
            a, b = next((a, b) for b in sorted(c) for a, _k in sorted(adj[b]) if a in world)
            drop(c, *door_point(a, b, world[a]), *door_point(b, a, c[b]))

    everything = set(range(len(blocks)))
    if floors:
        # Mysterious Unison: each floor (node id // 1000) a row of rooms in node order,
        # the floors in reading order on a grid that suits a phone.
        node = lambda c: min(int(i.split("_")[1]) for i in c)
        floors_at = {}
        for f in sorted({node(c) // 1000 for c in blocks}):
            local, x = {}, 0.0
            for c in sorted((c for c in blocks if node(c) // 1000 == f), key=node):
                x0 = min(p[0] for p in c.values())
                y0 = min(p[1] for p in c.values())
                for i, p in c.items():
                    local[i] = (p[0] - x0 + x, p[1] - y0)
                x = max(local[i][0] + maps[i]["w"] for i in c) + 4 * GAP
            floors_at[f] = local
        fl = list(floors_at.values())
        span = lambda l, k: max(p[k] + maps[i]["wh"[k]] for i, p in l.items())
        col_w = [max(span(l, 0) for l in fl[c::FLOOR_COLS]) for c in range(FLOOR_COLS)]
        y = 0.0
        for r in range(0, len(fl), FLOOR_COLS):
            x = 0.0
            for c, l in enumerate(fl[r:r + FLOOR_COLS]):
                for i, p in l.items():
                    world[i] = (p[0] + x, p[1] + y)
                x += col_w[c] + 10 * GAP
            y += max(span(l, 1) for l in fl[r:r + FLOOR_COLS]) + 10 * GAP
        comps = blocks
    else:
        groups, seen = [], set()
        for n in sorted(everything, key=lambda n: tuple(-v for v in size(blocks[n])) + (min(blocks[n]),)):
            if n not in seen:
                groups.append(door_order(n, everything))
                seen |= set(groups[-1])
        groups.sort(key=lambda g: -sum(len(blocks[n]) for n in g))
        comps = [{i: None for n in g for i in blocks[n]} for g in groups]
        for g in groups:
            # A group the passages do not reach sits by the maps sharing its prefix.
            pre = {i[:3] for n in g for i in blocks[n]}
            anchors = [j for j in world if j[:3] in pre] or list(world)
            ax = sum(world[j][0] + maps[j]["w"] / 2 for j in anchors) / len(anchors) if anchors else 0.0
            ay = sum(world[j][1] + maps[j]["h"] / 2 for j in anchors) / len(anchors) if anchors else 0.0
            place_group(g, ax, ay)

    out_links = []
    for (a, b), kind in sorted(links.items()):
        pts = []
        for x, y in ((a, b), (b, a)):
            p = port(x, y)
            px, py = (p["x"], p["y"]) if p else (maps[x]["w"] / 2, maps[x]["h"] / 2)
            pts += [world[x][0] + px, world[x][1] + py]
        # An edge neighbour the packer had to push away no longer touches: draw it as a door.
        if kind == "edge" and ((a, b) in pushed or block_of[a] != block_of[b] or math.dist(pts[:2], pts[2:]) > 20):
            kind = "door"
        out_links.append((a, b, kind, pts))
    return world, out_links, comps


def thumb(m):
    im = Image.open(m["img"]).convert("RGBA").crop(m["crop"])  # may reach past the image: transparent
    w, h = max(1, round(m["w"] * THUMB)), max(1, round(m["h"] * THUMB))
    buf = io.BytesIO()
    im.resize((w, h), Image.LANCZOS).save(buf, "WEBP", quality=70, method=4)
    return buf.getvalue()


def write_hashed(out_dir, stem, data, ext, keep):
    name = f"{stem}.{hashlib.sha1(data).hexdigest()[:8]}.{ext}"
    if not (out_dir / name).exists():
        (out_dir / name).write_bytes(data)
    keep.add(name)
    return name


def floor_of(map_id):
    return int(map_id.split("_")[1]) // 1000


def unison_marks(i, m, e):
    """Mysterious Unison chests and the stairs to other floors, in overview units."""
    out = []
    t = m["t"]
    for mk in m["marks"]:
        if mk.get("kind") == "chest":
            extra = {"flag": mk["flag"]} if mk.get("flag") else {}
        elif mk.get("kind") == "passage" and mk.get("dest", "_").count("_") and floor_of(mk["dest"]) != floor_of(i):
            extra = {"dest": mk["dest"]}
        else:
            continue
        px, py = t["sx"] * mk["x"] + t["ox"], t["sz"] * mk["z"] + t["oz"]
        out.append({"x": round(e["ox"] + e["k"] * px, 2), "y": round(e["oy"] + e["k"] * py, 2),
                    "kind": mk["kind"], "title": mk.get("label", ""), "map": i, **extra})
    return out


def full_links(maps, world, placed):
    """Links of every map, alternates included, as (a, b, kind, points). `placed`
    holds the kinds the layout settled on for the primaries."""
    def port(a, b):
        ps = [p for p in maps[a]["ps"] if p["dest"] == b]
        return min(ps, key=lambda p: p["du"]) if ps else None

    out = []
    for k in sorted({tuple(sorted((a, p["dest"]))) for a in maps for p in maps[a]["ps"]
                     if p["dest"] in maps and p["dest"] != a}):
        a, b = k
        ra, rb = maps[a]["alt"], maps[b]["alt"]
        if ra == rb:
            continue
        kind = placed.get(tuple(sorted((ra, rb))))
        if kind is None:
            continue
        pts = []
        for x, y in ((a, b), (b, a)):
            p = port(x, y)
            px, py = (p["x"], p["y"]) if p else (maps[x]["w"] / 2, maps[x]["h"] / 2)
            pts += [world[x][0] + px, world[x][1] + py]
        out.append((a, b, kind, pts))
    return out


def write_part(out_dir, stem, title, icon, maps, floors, keep, thumbs):
    prim = {i: dict(m, ps=[dict(p, dest=maps[p["dest"]]["alt"] if p["dest"] in maps else p["dest"])
                           for p in m["ps"]]) for i, m in maps.items() if m["alt"] == i}
    world, links, comps = layout(prim, floors)
    placed = {(a, b): kind for a, b, kind, _p in links}
    world.update({i: world[m["alt"]] for i, m in maps.items() if m["alt"] != i})
    links = full_links(maps, world, placed)
    x0 = min(p[0] for p in world.values()) - MARGIN
    y0 = min(p[1] for p in world.values()) - MARGIN
    body = {"title": title, "icon": icon, "width": 0, "height": 0, "maps": [], "links": []}
    marks = []
    for i in sorted(world):
        m, (x, y) = maps[i], world[i]
        k = 1 / m["s"]
        if m["stem"] not in thumbs:
            thumbs[m["stem"]] = "maps/overview/" + write_hashed(out_dir, m["stem"], thumb(m), "webp", keep)
        body["maps"].append({
            "id": i, "x": round(x - x0, 2), "y": round(y - y0, 2), "w": round(m["w"], 2), "h": round(m["h"], 2),
            "thumb": thumbs[m["stem"]],
            "k": round(k, 6), "ox": round(x - x0 - m["crop"][0] * k, 3), "oy": round(y - y0 - m["crop"][1] * k, 3)})
        if floors:
            marks += unison_marks(i, m, body["maps"][-1])
    for a, b, kind, (ax, ay, bx, by) in links:
        body["links"].append({"a": a, "b": b, "kind": kind, "x1": round(ax - x0, 2), "y1": round(ay - y0, 2),
                              "x2": round(bx - x0, 2), "y2": round(by - y0, 2)})
    if marks:
        body["markers"] = marks
    body["width"] = round(max(e["x"] + e["w"] for e in body["maps"]) + MARGIN, 1)
    body["height"] = round(max(e["y"] + e["h"] for e in body["maps"]) + MARGIN, 1)
    kinds = collections.Counter(k for _a, _b, k, _p in links)
    alts = len({m["alt"] for i, m in maps.items() if m["alt"] != i})
    print(f"overview {stem}: {len(world)} maps, {alts} alt groups, {kinds['edge']} edge and {kinds['door']} door links, "
          f"{len(comps)} groups, {sum(len(c) == 1 for c in comps)} maps with no link")
    data = json.dumps(body, separators=(",", ":")).encode()
    return "maps/overview/" + write_hashed(out_dir, stem, data, "json", keep)


def build(maps_dir, releases):
    """Pack `overview` entries: per release the world and Mysterious Unison. Writes the files."""
    out_dir = maps_dir / "overview"
    out_dir.mkdir(exist_ok=True)
    keep, srcs = set(), {}
    for rel in releases:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        maps, thumbs = load_maps(d), {}
        for part, title, icon, floors in (("world", "World", "globe", False), ("unison", "Mysterious Unison", "map", True)):
            sub = {i: m for i, m in maps.items() if i.startswith("uns") == floors}
            if sub:
                srcs.setdefault(write_part(out_dir, part, title, icon, sub, floors, keep, thumbs), []).append(rel)
    for p in out_dir.iterdir():
        if p.is_file() and HASHED.match(p.name) and p.name not in keep:
            p.unlink()
    # The same file for every release needs no variants.
    every = [r for r in releases if (maps_dir / r / "areas.json").is_file()]
    return [{"src": s} if rels == every else {"variants": rels, "src": s} for s, rels in srcs.items()] or None
