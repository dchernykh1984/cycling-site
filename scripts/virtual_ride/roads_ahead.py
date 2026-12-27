"""The road a route turns off going on ahead, drawn as the route's own: on a dual carriageway each half on past where
the route turns back across the median or leaves it for a side road -- Granfondo 2026's Al-Farabi, which went on as
pieces of grey road, so that its turns read as loops:

python -I roads_ahead.py map.js osm.json route_id \
    '[{"from": [lat, lon], "toward": [lat, lon], "highway": kind, "m": metres, "w": metres, "lanes": n, ...}, ...]'

- each road: from the OpenStreetMap way nearest ``from`` that runs toward ``toward`` (either way along it: a one-way
  carriageway coming toward the turn is drawn back from it), of the OpenStreetMap class ``highway`` where given -- a
  side road leaving the avenue from the same point, as the frontage road Granfondo leaves it for at its near turn,
  is not it; a lesser class than a city's through streets, as Industrialka's 8th Line, only where given --,
  AHEAD_M on along it (``m`` where given: Medeu's Dostyk Avenue on 1500 m past the turn at its start, the road going
  off into the distance as Kyrbaltabay's does -- the maintainer, 2026-12-04) and the ways that go on from its end with
  its class and its name, or no name to one of them, the straightest where there are several
- written as the route's roads marked "onward" and "ahead", of the route's width and lanes or its own ("w", "lanes":
  Ryskulov past the Small Ring's turn off it), marked as the route is where they begin (js/surroundings.js draws them
  as its own road); the ones a run before wrote are replaced, and so is an onward road one of them runs over its whole
  length (turn_on_road.py's, where its way ended a few metres past the turn)
- same_places.py after it: a road another route of the map rides gets its width, rails, trees and lamps from that one

osm.json: extract_boxes.py's ways, [{"t": "w", "id", "tags", "ll": [[lat, lon], ...]}].
"""

import itertools
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from same_places import Map

map_path, osm_path, rid, spec = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
AHEAD_M = 600.0  # a block or two in a city, as far as the road shows ahead
SAME_NODE_M = 0.5
SAME_ROAD_M = 3.0  # an onward road this near a new one all along is that road

the_map = Map(map_path)
entry = the_map.routes.get(rid)
if entry is None:
    raise SystemExit(f"{map_path} has no route {rid!r}")
origin = entry["pts"][0]
KX, KY = 111320 * math.cos(math.radians(origin[0])), 111195


def xy(p):
    return (p[1] - origin[1]) * KX, (p[0] - origin[0]) * KY


def ll(x, y):
    return [round(origin[0] + y / KY, 6), round(origin[1] + x / KX, 6)]


THROUGH = {"motorway", "trunk", "primary", "secondary", "tertiary"}
ways = [
    (f["tags"].get("name"), f["tags"]["highway"], [xy(p) for p in f["ll"]])
    for f in json.loads(Path(osm_path).read_text(encoding="utf-8"))
    if f["t"] == "w" and f["tags"].get("highway") in THROUGH | {at.get("highway") for at in spec}
]


def nearest_way(start, toward, highway=None):
    """The way nearest ``start`` that runs toward ``toward``: (its index, its segment's, the fraction along that, and
    whether toward is the way's own direction)."""
    bx, by = xy(start)
    tx, ty = xy(toward)
    ux, uy = tx - bx, ty - by
    best = None
    for k, (_, kind, line) in enumerate(ways):
        if kind not in ({highway} if highway else THROUGH):
            continue
        for i in range(len(line) - 1):
            (sx, sy), (ex, ey) = line[i], line[i + 1]
            dx, dy = ex - sx, ey - sy
            length = math.hypot(dx, dy) or 1
            if abs(dx * ux + dy * uy) / length < 0.7 * math.hypot(ux, uy):  # across the way it should run along
                continue
            g = max(0.0, min(1.0, ((bx - sx) * dx + (by - sy) * dy) / length**2))
            d = math.hypot(bx - sx - dx * g, by - sy - dy * g)
            if best is None or d < best[0]:
                best = (d, k, i, g, dx * ux + dy * uy > 0)
    if best is None:
        raise SystemExit(f"no way near {start} runs toward {toward}")
    return best[1:]


def next_way(road, name, kind, line):
    """The way that goes on from the road's end with this one's class and name -- or one of the two has none --, the
    straightest: (its points from there, the way), or None."""
    (ax, ay), (cx, cy) = road[-2], road[-1]
    options = []
    for n2, k2, l2 in ways:
        if k2 != kind or (name and n2 and n2 != name) or l2 is line:
            continue
        for seq in (l2, l2[::-1]):
            if math.dist(seq[0], (cx, cy)) < SAME_NODE_M and len(seq) > 1:
                turn = (cx - ax) * (seq[1][0] - cx) + (cy - ay) * (seq[1][1] - cy)
                options.append((-turn / (math.dist(seq[0], seq[1]) or 1), seq, l2))
    return min(options, key=lambda o: o[0])[1:] if options else None


def ahead(at):
    """The road from the way nearest the spec's "from" toward its "toward", "m" along it and on into those after it."""
    k, i, g, forward = nearest_way(at["from"], at["toward"], at.get("highway"))
    name, kind, line = ways[k]
    (sx, sy), (ex, ey) = line[i], line[i + 1]
    road = [(sx + (ex - sx) * g, sy + (ey - sy) * g)]
    rest, left = (line[i + 1 :] if forward else line[i::-1]), at.get("m", AHEAD_M)
    while left > 0:
        for px, py in rest:
            qx, qy = road[-1]
            step = math.hypot(px - qx, py - qy)
            if step >= left:
                road.append((qx + (px - qx) * left / step, qy + (py - qy) * left / step))
                left = 0
                break
            road.append((px, py))
            left -= step
        nxt = next_way(road, name, kind, line) if left > 0 else None
        if nxt is None:
            break
        seq, line = nxt
        rest = seq[1:]
    pts = [ll(x, y) for x, y in road]
    w, lanes = at.get("w", entry["width"]), at.get("lanes", entry["lanes"])
    return {"w": w, "pts": pts, "lanes": lanes, "onward": True, "ahead": True}


def runs_over(road, new):
    """Whether every point of ``road`` lies within SAME_ROAD_M of ``new``'s line."""
    line = [xy(p) for p in new["pts"]]

    def gap(p):
        best = math.inf
        for (ax, ay), (bx, by) in itertools.pairwise(line):
            dx, dy = bx - ax, by - ay
            f = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1)))
            best = min(best, math.hypot(ax + dx * f - p[0], ay + dy * f - p[1]))
        return best

    return all(gap(xy(p)) < SAME_ROAD_M for p in road["pts"])


new_roads = [ahead(at) for at in spec]
roads = [
    r
    for r in the_map.get(rid, "roads", [])
    if not r.get("ahead") and not (r.get("onward") and any(runs_over(r, n) for n in new_roads))
]
the_map.set(rid, "roads", [*roads, *new_roads])
print(f"{rid}: {len(spec)} roads ahead, {len(roads) + len(new_roads)} roads", file=sys.stderr)
the_map.write()
