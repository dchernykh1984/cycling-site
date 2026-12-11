"""Street lamps for a map, from OpenStreetMap (issue #618, FR-DSK-032): the desktop app lights them at night.

python -I lamps.py kazakhstan.osm.pbf map.js [dark-route-id,...]

Within REACH_M of the map's routes: every node OpenStreetMap tags highway=street_lamp, and where a street is tagged
lit=yes but its lamps are not mapped, one every LIT_STEP_M along it, LIT_SIDE_M to its right. A route the maintainer
knows to be dark (Kyrbaltabay -- Tuganbay) keeps none along it. The map file gains "lamps", [[lat, lon], ...] to five
decimals (a metre), sorted; nothing else in it changes. Rerun on the same extract, it writes the same file.
"""

import itertools
import json
import math
import sys
from pathlib import Path

import osmium

REACH_M = 60
LIT_STEP_M = 35
LIT_SIDE_M = 6
NEAR_MAPPED_M = 25  # a lit street's lamp this near a mapped one is that one
CELL = 0.002  # degrees: the grid the routes' points are looked up in


def metres(a, b):
    """The distance between two (lat, lon), in metres: flat at a map's scale."""
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((a[0] - b[0]) * 111_195, (a[1] - b[1]) * 111_195 * k)


class Grid:
    """Points by grid cell, for 'is any within r' over a few cells."""

    def __init__(self, points):
        self.cells = {}
        for p in points:
            self.cells.setdefault((int(p[0] // CELL), int(p[1] // CELL)), []).append(p)

    def near(self, p, r):
        i, j = int(p[0] // CELL), int(p[1] // CELL)
        return any(
            metres(p, q) <= r for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in self.cells.get((i + di, j + dj), ())
        )


def along(line, step):
    """Points every `step` metres along a line of (lat, lon), each with the line's direction there (unit, in metres)."""
    out, carry = [], 0.0
    for a, b in itertools.pairwise(line):
        d = metres(a, b)
        if d == 0:
            continue
        k = math.cos(math.radians(a[0]))
        east, north = (b[1] - a[1]) * 111_195 * k / d, (b[0] - a[0]) * 111_195 / d
        s = step - carry
        while s <= d:
            t = s / d
            out.append(((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), east, north))
            s += step
        carry = (carry + d) % step
    return out


class Lamps(osmium.SimpleHandler):
    def __init__(self, box):
        super().__init__()
        self.box, self.lamps, self.lit = box, [], []

    def inside(self, lat, lon):
        return self.box[0] <= lat <= self.box[2] and self.box[1] <= lon <= self.box[3]

    def node(self, n):
        if n.tags.get("highway") == "street_lamp" and self.inside(n.location.lat, n.location.lon):
            self.lamps.append((n.location.lat, n.location.lon))

    def way(self, w):
        if w.tags.get("lit") != "yes" or "highway" not in w.tags:
            return
        try:
            line = [(nd.location.lat, nd.location.lon) for nd in w.nodes]
        except osmium.InvalidLocationError:
            return
        if any(self.inside(*p) for p in line):
            self.lit.append(line)


def main(pbf, map_path, dark=()):
    src = Path(map_path).read_text(encoding="utf-8")
    start, end = src.index("addMap(") + 7, src.rindex(")")
    data = json.loads(src[start:end])
    lit_routes = [r for r in data["routes"] if r["id"] not in dark]
    near = Grid([(p[0], p[1]) for r in lit_routes for p in r["pts"]])
    shade = Grid([(p[0], p[1]) for r in data["routes"] if r["id"] in dark for p in r["pts"]])
    pts = [p for r in data["routes"] for p in r["pts"]]
    pad = 0.01
    box = (
        min(p[0] for p in pts) - pad,
        min(p[1] for p in pts) - pad,
        max(p[0] for p in pts) + pad,
        max(p[1] for p in pts) + pad,
    )
    found = Lamps(box)
    found.apply_file(pbf, locations=True, filters=[osmium.filter.KeyFilter("highway", "lit")])

    def wanted(p):
        return near.near(p, REACH_M) and not shade.near(p, REACH_M)

    mapped = [p for p in found.lamps if wanted(p)]
    taken = Grid(mapped)
    made = []
    for line in found.lit:
        for (lat, lon), east, north in along(line, LIT_STEP_M):
            # to the street's right: its direction turned a quarter clockwise
            k = math.cos(math.radians(lat))
            p = (lat - east * LIT_SIDE_M / 111_195, lon + north * LIT_SIDE_M / (111_195 * k))
            if wanted(p) and not taken.near(p, NEAR_MAPPED_M):
                made.append(p)
    lamps = sorted({(round(p[0], 5), round(p[1], 5)) for p in mapped + made})
    text = json.dumps([list(p) for p in lamps], separators=(", ", ": "))
    key = '  "lamps": '
    if key in src:
        a = src.index(key)
        b = src.index("\n", a)
        new = src[:a] + key + text + src[b:]
    else:
        close = src.rindex("\n});")
        new = src[:close] + ",\n" + key + text + src[close:]
    json.loads(new[new.index("addMap(") + 7 : new.rindex(")")])  # still JSON

    # nothing but the lamps changed: every route, building and tree where it stood (FR-DSK-004)
    def bare(text):
        lines = [line for line in text.split("\n") if not line.startswith(key)]
        return "\n".join(lines).replace(",\n});", "\n});")

    if bare(new) != bare(src):
        raise SystemExit(f"{map_path}: the map changed beyond its lamps")
    Path(map_path).write_text(new, encoding="utf-8")
    sizes = f"{len(src) // 1024} KB -> {len(new) // 1024} KB"
    print(f"{map_path}: {len(mapped)} mapped lamps, {len(made)} on lit streets, {sizes}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], set(sys.argv[3].split(",")) if len(sys.argv) > 3 else ())
