"""Builds the pack's `maps` list and the per-map marker files from the data
tools/extract_maps.py and tools/extract_map_entities.py leave in
pack/maps/<release>/ (one folder per release, 360 and ps3). Called by
gen_pack.py with --with-maps. Everything it reads or writes here is game
derived and gitignored.

A map id present in both releases becomes one entry when the two agree and one
entry per release (`variants`) when they differ. Images that only differ by a
few pixels of float noise count as the same; markers that differ inside an
otherwise shared map carry their own `variants`."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import l10n

try:
    import numpy as np
    from PIL import Image
except ImportError:  # only the pixel tolerance needs them
    np = Image = None

OTHER = "Other"
RELEASES = ("360", "ps3")        # the first one is the default variant
RAW_ITEM = re.compile(r"^item \d+$")  # the label already carries the item name
HASHED = re.compile(r"^[a-z0-9]+(\.[0-9a-f]{8})?\.(webp|json)$")
# Re-exported meshes drift by a float or two; this much of a difference is not a change.
NOISE_LEVEL, NOISE_SHARE = 90, 0.0005


def group_of(area_id, title):
    # Unnamed areas get their id in capitals as the title.
    if title.upper() == area_id.upper() or not title:
        return OTHER
    return title.split(":")[0].strip() or OTHER


def same_image(a, b):
    if a.read_bytes() == b.read_bytes():
        return True
    if np is None:
        return False
    ia, ib = Image.open(a).convert("RGBA"), Image.open(b).convert("RGBA")
    if ia.size != ib.size:
        return False
    d = np.abs(np.asarray(ia, int) - np.asarray(ib, int)).max(axis=2)
    return (d > NOISE_LEVEL).mean() <= NOISE_SHARE


def write_hashed(maps_dir, area_id, data, ext, keep):
    name = f"{area_id}.{hashlib.sha1(data).hexdigest()[:8]}.{ext}"
    if not (maps_dir / name).exists():
        (maps_dir / name).write_bytes(data)
    keep.add(name)
    return name


def markers_of(area_id, a, entities, have):
    t = a["transform"]
    out = []
    for e in entities.get(area_id, []):
        m = {"x": round(t["sx"] * e["x"] + t["ox"]), "y": round(t["sz"] * e["z"] + t["oz"]),
             "kind": e["kind"], "title": e["label"]}
        detail = e.get("detail")
        if detail and not RAW_ITEM.match(detail):
            m["detail"] = detail
        if e.get("dest") in have:
            m["dest"] = e["dest"]
        if e.get("flag"):
            m["flag"] = e["flag"]
        if e.get("object_id") is not None:
            m["object_id"] = e["object_id"]
        out.append(m)
    return out


def unison_specs(d):
    f = d / "unison.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def image_name(areas, area_id):
    return areas[area_id].get("image_of", area_id)


def merged_areas(d, areas):
    """areas.json plus one entry per Mysterious Unison node, reusing the layout
    image and transform."""
    out = dict(areas)
    for nid, spec in unison_specs(d).items():
        lid = spec.get("layout")
        base = areas.get(lid)
        if not base or not (d / f"{lid}.webp").is_file():
            continue
        out[nid] = {"title": spec.get("title") or nid.upper(),
                    "width": base["width"], "height": base["height"],
                    "transform": base["transform"], "image_of": lid}
    return out


def merged_entities(d, ents):
    out = dict(ents)
    for nid, spec in unison_specs(d).items():
        lid = spec.get("layout")
        if lid and (d / f"{lid}.webp").is_file():
            out[nid] = spec.get("markers", [])
    return out


def key(m):
    return json.dumps(m, sort_keys=True)


def merge_markers(per_release):
    """per_release: {release: [marker]}. Markers every given release has stay as
    they are; the others get the variants that have them. Identical markers
    are counted, not collapsed."""
    rels = list(per_release)
    counts = {r: {} for r in rels}
    for r, ms in per_release.items():
        for m in ms:
            counts[r][key(m)] = counts[r].get(key(m), 0) + 1
    out, first = [], {}
    for r in rels:
        for m in per_release[r]:
            first.setdefault(key(m), m)
    for k, m in first.items():
        for n in range(1, max(c.get(k, 0) for c in counts.values()) + 1):
            has = [x for x in rels if counts[x].get(k, 0) >= n]
            out.append(m if len(has) == len(rels) else {**m, "variants": has})
    return out


def build(maps_dir):
    """Writes maps_dir/<id>.<hash>.{webp,json} files and returns the list of pack
    maps, or None when no release has an areas.json."""
    data = {}
    for rel in RELEASES:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        areas = merged_areas(d, json.loads((d / "areas.json").read_text(encoding="utf-8")))
        ents_file = d / "entities.json"
        ents = merged_entities(d, json.loads(ents_file.read_text(encoding="utf-8"))
                               if ents_file.is_file() else {})
        have = {i for i in areas if (d / f"{image_name(areas, i)}.webp").is_file()}
        data[rel] = (d, {i: areas[i] for i in have}, ents, have)
    if not data:
        return None
    rels = list(data)
    ids = sorted({i for _d, a, _e, _h in data.values() for i in a})

    out, keep = [], set()
    for area_id in ids:
        present = [r for r in rels if area_id in data[r][1]]
        markers = {r: markers_of(area_id, data[r][1][area_id], data[r][2], data[r][3]) for r in present}
        # Group the releases that can share one image and transform.
        groups = []
        for r in present:
            d, areas, _e, _h = data[r]
            a = areas[area_id]
            for g in groups:
                gd, ga = g[0]
                if (ga["transform"] == a["transform"] and ga["title"] == a["title"]
                        and same_image(gd / f"{image_name(data[r][1], area_id)}.webp",
                                       d / f"{image_name(areas, area_id)}.webp")):
                    g.append((d, a))
                    break
            else:
                groups.append([(d, a)])
        for g in groups:
            d0, a0 = g[0]
            members = [r for r in present if data[r][0] in [x[0] for x in g]]
            mk = merge_markers({r: markers[r] for r in members})
            img = a0.get("image_of", area_id)
            entry = {"id": area_id, "title": a0["title"] or area_id.upper(),
                     "image": "maps/" + write_hashed(maps_dir, img, (d0 / f"{img}.webp").read_bytes(),
                                                     "webp", keep),
                     "width": a0["width"], "height": a0["height"],
                     "group": group_of(area_id, a0["title"]), "transform": a0["transform"]}
            if len(present) < len(rels) or len(groups) > 1:
                entry["variants"] = members
            if mk:
                body = json.dumps(mk, ensure_ascii=False, separators=(",", ":"))
                entry["markers_src"] = "maps/" + write_hashed(maps_dir, area_id, body.encode(), "json", keep)
            out.append(entry)
    # Pack files are served with a one hour max-age, so changed content needs a
    # new name; drop the files no entry uses any more (and the old flat layout).
    for p in maps_dir.iterdir():
        if p.is_file() and HASHED.match(p.name) and p.name not in keep:
            p.unlink()
    out.sort(key=lambda m: (m["group"] == OTHER, m["group"].lower(), m["id"], m.get("variants", [])))
    return out


def located_items(rel_dir):
    """(milestone id, entry) from a release's score_pieces.json and costumes.json."""
    for name in ("score_pieces.json", "costumes.json"):
        f = rel_dir / name
        if f.is_file():
            yield from json.loads(f.read_text(encoding="utf-8")).items()


def piece_markers(maps_dir):
    """{milestone id: [marker]} from each release's score_pieces.json and costumes.json. x and y
    are pixels of the map entry that release sees (the transform it was
    extracted with); a marker one release lacks, or places elsewhere, carries
    its own `variants`. Empty when no release has the file."""
    per = {}
    for rel in RELEASES:
        areas = maps_dir / rel / "areas.json"
        if not areas.is_file():
            continue
        have = {i for i in json.loads(areas.read_text(encoding="utf-8")) if (maps_dir / rel / f"{i}.webp").is_file()}
        for mid, p in located_items(maps_dir / rel):
            for mk in p.get("markers", []):
                if mk["map"] not in have:
                    continue
                m = {"map_id": mk["map"], "x": round(mk["px"]), "y": round(mk["py"])}
                if mk.get("detail"):
                    m["detail"] = mk["detail"]
                per.setdefault(mid, {}).setdefault(rel, []).append(m)
    rels = [r for r in RELEASES if any(r in v for v in per.values())]
    out = {}
    for mid, by_rel in sorted(per.items()):
        merged = merge_markers({r: by_rel[r] for r in rels if r in by_rel})
        # merge_markers marks a marker "all variants" relative to the releases
        # given; a piece present in one release only still needs its variant.
        if len(by_rel) < len(rels):
            merged = [{**m, "variants": [r for r in rels if r in by_rel]} for m in merged]
        out[mid] = merged
    return out


def strings(maps_dir):
    """({code: {"maps", "groups", "text"}}, conflicts) from the translations the
    extractors left in pack/maps/<release>/. maps: title by map id; groups: place
    name by the English group; text: translation by exact English marker string.
    The first release (360) wins when two give different text for one string."""
    out = {c: {"maps": {}, "groups": {}, "text": {}} for c in l10n.CODES}
    votes = {c: {} for c in l10n.CODES}   # group -> {"main": Counter, "prefix": Counter}
    conflicts = []

    def put(c, en, text):
        if not text or text == en:
            return
        old = out[c]["text"].setdefault(en, text)
        if old != text:
            conflicts.append((c, en, old, text))

    for rel in RELEASES:
        d = maps_dir / rel
        if not (d / "areas.json").is_file():
            continue
        areas = merged_areas(d, json.loads((d / "areas.json").read_text(encoding="utf-8")))
        have = {i for i in areas if (d / f"{image_name(areas, i)}.webp").is_file()}
        for i in sorted(have):
            a = areas[i]
            group = group_of(i, a["title"])
            for c, t in a.get("title_tr", {}).items():
                out[c]["maps"].setdefault(i, t)
                if group == OTHER:
                    continue
                v = votes[c].setdefault(group, {"main": Counter(), "prefix": Counter()})
                if ":" not in a["title"]:
                    v["main"][t] += 1
                else:
                    head = re.split(r"\s*[:：・]\s*" if c == "ja" else r"\s*[:：]\s*", t, maxsplit=1)
                    if len(head) == 2 and head[0]:
                        v["prefix"][head[0]] += 1
        ents = d / "entities.json"
        raw_ents = json.loads(ents.read_text(encoding="utf-8")) if ents.is_file() else {}
        for area_id, items in merged_entities(d, raw_ents).items():
            if area_id not in have:
                continue
            for e in items:
                for c, t in e.get("tr", {}).items():
                    put(c, e["label"], t.get("label"))
                    if e.get("detail") and not RAW_ITEM.match(e["detail"]):
                        put(c, e["detail"], t.get("detail"))
        for _mid, p in located_items(d):
            for mk in p.get("markers", []):
                for c, t in mk.get("tr", {}).items():
                    if mk.get("detail"):
                        put(c, mk["detail"], t.get("detail"))
    for c in l10n.CODES:
        for group, v in votes[c].items():
            pick = v["main"] or v["prefix"]
            if pick:
                out[c]["groups"][group] = pick.most_common(1)[0][0]
    return out, conflicts
