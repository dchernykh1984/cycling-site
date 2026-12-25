"""A route's own relief (js/maps.js "relief") from SRTM's tiles: python -I relief.py config.json

config (JSON):
  route    the built route (build_route.py): {"pts": [[lat, lon, h, ...], ...]}
  tiles    the folder of SRTM's 1 arc-second tiles, N43E076.hgt and the like
  far      [north, west, south, east, step of latitude, step of longitude]: the grid drawn past the scenery
  near     [[step, reach], ...]: details along the road, the finest first: a height every `step` metres within `reach`
  coast    optional, the area's OSM features (extract_boxes.py): its natural=coastline ways, the sea on their right
  out      the JSON written: {"relief": {"lat", "lon", "h", "detail": [{"lat", "lon", "spans"}]}}

By a sea (js/maps.js "sea", its surface at nought) the ground goes under it where the map has the coast: SRTM gives
the sea nought, or heights that are not there, and the shore some metres either way. Within COAST_M of the coastline
a height is the ground's or the bed's by its distance from the line, so the ground crosses nought on the line itself.

Heights are SRTM's between its four nearest points, in whole metres. A span of the detail is a row's run of heights,
[row, column, height, each next one less the last]: along 56 km of road a whole grid would be ten times as long.
"""

import array
import itertools
import json
import math
import sys
from pathlib import Path

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
MOST_APART_M = 2000  # between two points of a road
COAST_M, CELL_M = 400, 200
ROUGH_M, ROUGH_REACH_M, WRONG_M = 150, 8000, 120  # SRTM's heights over the open sea: up to 73 m off Pachyammos
BED_SLOPE, BED_M = 0.12, 12.0  # the bed falls so steeply from the coast, down to so deep
SHORE_M, SHORE_SLOPE = 0.3, 0.05  # and the ground stands at least so high by it, rising so
SIDE = 3601  # an arc-second tile's points a side, its edges shared with the next tiles
tiles: dict[tuple[int, int], array.array] = {}


def tenth(h):
    """To a decimetre, a whole metre as a whole number: the data's shorter for it."""
    return int(h) if (h := round(h, 1)) == int(h) else h


def tile(lat, lon):
    if (lat, lon) not in tiles:
        a = array.array("h")
        name = f"{'NS'[lat < 0]}{abs(lat):02d}{'EW'[lon < 0]}{abs(lon):03d}.hgt"
        a.frombytes((Path(cfg["tiles"]) / name).read_bytes())
        if sys.byteorder == "little":
            a.byteswap()
        if len(a) != SIDE * SIDE:
            raise SystemExit(f"{name}: {len(a)} heights, not a 1 arc-second tile's")
        tiles[(lat, lon)] = a
    return tiles[(lat, lon)]


def srtm(lat, lon):
    la, lo = math.floor(lat), math.floor(lon)
    a, r, c = tile(la, lo), (la + 1 - lat) * (SIDE - 1), (lon - lo) * (SIDE - 1)
    i, j = min(int(r), SIDE - 2), min(int(c), SIDE - 2)
    u, v, k = r - i, c - j, i * SIDE + j
    corners = [(a[k], (1 - u) * (1 - v)), (a[k + SIDE], u * (1 - v)), (a[k + 1], (1 - u) * v), (a[k + SIDE + 1], u * v)]
    known = [(h, w) for h, w in corners if h > -1000]  # a void is -32768
    if not sum(w for _, w in known):
        if COAST:
            return 0.0  # the open sea is a void
        raise SystemExit(f"no height at {lat:.5f}, {lon:.5f}")
    return sum(h * w for h, w in known) / sum(w for _, w in known)


class Coast:
    """The mapped coastline, the sea on its right; past where its ways end on no other it is not known."""

    def __init__(self, path):
        osm = json.loads(Path(path).read_text(encoding="utf-8"))
        lines = [f["ll"] for f in osm if f["t"] == "w" and f["tags"].get("natural") == "coastline"]
        ends = [tuple(line[k]) for line in lines for k in (0, -1)]
        self.ends = {(p[1] * KX, p[0] * KY) for p in ends if ends.count(p) == 1}
        self.rough = []  # its shape a node every ROUGH_M: which side of it a place far off lies
        self.near: dict[tuple[int, int], list] = {}  # and its own segments by the CELL_M cells within COAST_M of them
        for line in lines:
            xy = [(p[1] * KX, p[0] * KY) for p in line]
            for a, b in itertools.pairwise(xy):
                xs, ys = (int((min(p) - COAST_M) // CELL_M) for p in zip(a, b, strict=True))
                xe, ye = (int((max(p) + COAST_M) // CELL_M) for p in zip(a, b, strict=True))
                for cell in itertools.product(range(xs, xe + 1), range(ys, ye + 1)):
                    self.near.setdefault(cell, []).append((a, b))
            nodes = [xy[0]]
            nodes += [p for p in xy[1:-1] if math.dist(p, nodes[-1]) > ROUGH_M]
            self.rough += itertools.pairwise([*nodes, xy[-1]])

    def off(self, x, y, segments, best):
        """Metres from the nearest of the segments, below nought at sea; None where none is within `best`."""
        side = None
        for a, b in segments:
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / ((dx * dx + dy * dy) or 1)))
            at = (a[0] + dx * t, a[1] + dy * t)
            d = math.dist((x, y), at)
            # at a corner two segments are as near: the one the place stands more squarely to says the side
            square = ((x - a[0]) * dy - (y - a[1]) * dx) / (math.hypot(dx, dy) or 1)
            if d < best - 1e-6 or (d < best + 1e-6 and side is not None and abs(square) > abs(side)):
                best, side = d, None if at in self.ends else square
        return None if side is None else math.copysign(best, -side)

    def __call__(self, lat, lon, h):
        """The height at a place where SRTM has h: the ground's, or the sea bed's."""
        x, y = lon * KX, lat * KY
        off = self.off(x, y, self.near.get((int(x // CELL_M), int(y // CELL_M)), ()), COAST_M)
        if off is None:  # SRTM's sea is nought, or wrong
            far = self.off(x, y, self.rough, ROUGH_REACH_M) if 0 < h < WRONG_M else None
            return -BED_M if h <= 0 or (far is not None and far < 0) else h
        return max(-BED_M, off * BED_SLOPE - SHORE_M) if off < 0 else max(h, SHORE_M + off * SHORE_SLOPE)


def height(lat, lon):
    h = srtm(lat, lon)
    return COAST(lat, lon, h) if COAST else h


def whole(h):
    """In whole metres; by the sea in tenths."""
    return tenth(h) if COAST and h < 6 else round(h)


def grid(north, west, south, east, dlat, dlon):
    rows, cols = round((north - south) / dlat) + 1, round((east - west) / dlon) + 1
    return {"lat": [north, -dlat, rows], "lon": [west, dlon, cols]}


pts = json.loads(Path(cfg["route"]).read_text(encoding="utf-8"))["pts"]
KX, KY = 111320 * math.cos(math.radians(pts[0][0])), 111195
COAST = Coast(cfg["coast"]) if "coast" in cfg else None
relief = grid(*cfg["far"])
relief["h"] = [
    whole(height(relief["lat"][0] + i * relief["lat"][1], relief["lon"][0] + j * relief["lon"][1]))
    for i in range(relief["lat"][2])
    for j in range(relief["lon"][2])
]


def along(step, reach):
    """The heights within `reach` of the road, one every `step`, as spans of a grid."""
    dlat, dlon = round(step / KY, 6), round(step / KX, 6)
    margin = reach + 2 * step
    north, south = max(p[0] for p in pts) + margin / KY, min(p[0] for p in pts) - margin / KY
    west, east = min(p[1] for p in pts) - margin / KX, max(p[1] for p in pts) + margin / KX
    near = grid(round(north, 6), round(west, 6), south, east, dlat, dlon)
    kept: dict[int, set[int]] = {}
    for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
        far = math.hypot((b[1] - a[1]) * KX, (b[0] - a[0]) * KY)
        n = max(1, math.ceil(far / (step / 2)))
        if far > MOST_APART_M:
            continue  # a way out alone: its last point to its first is no road
        for t in range(n):
            lat, lon = a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n
            first = math.ceil((near["lat"][0] - lat - reach / KY) / dlat)
            for i in range(max(0, first), near["lat"][2]):
                dy = (near["lat"][0] - i * dlat - lat) * KY
                if dy < -reach:
                    break
                wide = math.sqrt(max(0.0, reach * reach - dy * dy)) / KX
                lo, hi = math.ceil((lon - wide - west) / dlon), math.floor((lon + wide - west) / dlon)
                kept.setdefault(i, set()).update(range(max(0, lo), min(near["lon"][2] - 1, hi) + 1))
    near["spans"] = []
    for i, cols in sorted(kept.items()):
        run: list[int] = []
        for j in [*sorted(cols), -1]:
            if run and j != run[-1] + 1:
                hs = [whole(height(near["lat"][0] - i * dlat, near["lon"][0] + c * dlon)) for c in run]
                near["spans"].append([i, run[0], hs[0], *(tenth(b - a) for a, b in itertools.pairwise(hs))])
                run = []
            run.append(j)
    return near


relief["detail"] = [along(step, reach) for step, reach in cfg["near"]]
out = json.dumps({"relief": relief}, separators=(",", ":"))
Path(cfg["out"]).write_text(out, encoding="utf-8")
print(
    f"{cfg['out']}: {len(out) // 1024} KB, the far grid {relief['lat'][2]} x {relief['lon'][2]}, "
    f"along the road {[sum(len(s) - 2 for s in d['spans']) for d in relief['detail']]} heights",
    file=sys.stderr,
)
