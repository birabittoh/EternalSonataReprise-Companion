"""Builds the pack's `maps` list and the per-map marker files from the data
tools/extract_maps.py and tools/extract_map_entities.py leave in pack/maps/.
Called by gen_pack.py with --with-maps. Everything it reads or writes here is
game derived and gitignored."""
import hashlib
import json
import re
from pathlib import Path

OTHER = "Other"
RAW_ITEM = re.compile(r"^item \d+$")  # the label already carries the item name


def group_of(area_id, title):
    # Unnamed areas get their id in capitals as the title.
    if title.upper() == area_id.upper() or not title:
        return OTHER
    return title.split(":")[0].strip() or OTHER


def hashed_image(maps_dir, area_id):
    """Copies <id>.webp to <id>.<hash>.webp, dropping older copies, for the same
    cache reason as the marker files."""
    src = maps_dir / f"{area_id}.webp"
    data = src.read_bytes()
    name = f"{area_id}.{hashlib.sha1(data).hexdigest()[:8]}.webp"
    for stale in maps_dir.glob(f"{area_id}.*.webp"):
        if stale.name != name:
            stale.unlink()
    dest = maps_dir / name
    if not dest.exists():
        dest.write_bytes(data)
    return name


def build(maps_dir):
    """Writes maps_dir/<id>.<hash>.json marker files and returns the list of pack maps,
    or None when areas.json is missing."""
    areas_file = maps_dir / "areas.json"
    if not areas_file.is_file():
        return None
    areas = json.loads(areas_file.read_text(encoding="utf-8"))
    ents_file = maps_dir / "entities.json"
    entities = json.loads(ents_file.read_text(encoding="utf-8")) if ents_file.is_file() else {}
    have = {i for i in areas if (maps_dir / f"{i}.webp").is_file()}

    out = []
    for area_id, a in areas.items():
        if area_id not in have:
            continue
        t = a["transform"]
        markers = []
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
            markers.append(m)
        entry = {"id": area_id, "title": a["title"] or area_id.upper(),
                 "image": f"maps/{hashed_image(maps_dir, area_id)}", "width": a["width"], "height": a["height"],
                 "group": group_of(area_id, a["title"]), "transform": t}
        # Pack files are served with a one hour max-age, so a changed marker
        # file needs a new name to reach browsers that already fetched it.
        for stale in [maps_dir / f"{area_id}.json", *maps_dir.glob(f"{area_id}.*.json")]:
            if stale.exists():
                stale.unlink()
        if markers:
            body = json.dumps(markers, ensure_ascii=False, separators=(",", ":"))
            name = f"{area_id}.{hashlib.sha1(body.encode()).hexdigest()[:8]}.json"
            (maps_dir / name).write_text(body, encoding="utf-8")
            entry["markers_src"] = f"maps/{name}"
        out.append(entry)
    out.sort(key=lambda m: (m["group"] == OTHER, m["group"].lower(), m["id"]))
    return out
