"""A route's own relief (js/maps.js "relief") from SRTM's tiles: python -I relief.py config.json

config (JSON):
  route    the built route (build_route.py): {"pts": [[lat, lon, h, ...], ...]}
  tiles    the folder of SRTM's 1 arc-second tiles, N43E076.hgt and the like
  far      [north, west, south, east, step of latitude, step of longitude]: the grid drawn past the scenery
  near     [[step, reach], ...]: details along the road, the finest first: a height every `step` metres within `reach`
  out      the JSON written: {"relief": {"lat", "lon", "h", "detail": [{"lat", "lon", "spans"}]}}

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
SIDE = 3601  # an arc-second tile's points a side, its edges shared with the next tiles
tiles: dict[tuple[int, int], array.array] = {}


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


def height(lat, lon):
    la, lo = math.floor(lat), math.floor(lon)
    a, r, c = tile(la, lo), (la + 1 - lat) * (SIDE - 1), (lon - lo) * (SIDE - 1)
    i, j = min(int(r), SIDE - 2), min(int(c), SIDE - 2)
    u, v, k = r - i, c - j, i * SIDE + j
    corners = [(a[k], (1 - u) * (1 - v)), (a[k + SIDE], u * (1 - v)), (a[k + 1], (1 - u) * v), (a[k + SIDE + 1], u * v)]
    known = [(h, w) for h, w in corners if h > -1000]  # a void is -32768
    if not sum(w for _, w in known):
        raise SystemExit(f"no height at {lat:.5f}, {lon:.5f}")
    return sum(h * w for h, w in known) / sum(w for _, w in known)


def grid(north, west, south, east, dlat, dlon):
    rows, cols = round((north - south) / dlat) + 1, round((east - west) / dlon) + 1
    return {"lat": [north, -dlat, rows], "lon": [west, dlon, cols]}


pts = json.loads(Path(cfg["route"]).read_text(encoding="utf-8"))["pts"]
relief = grid(*cfg["far"])
relief["h"] = [
    round(height(relief["lat"][0] + i * relief["lat"][1], relief["lon"][0] + j * relief["lon"][1]))
    for i in range(relief["lat"][2])
    for j in range(relief["lon"][2])
]

KX, KY = 111320 * math.cos(math.radians(pts[0][0])), 111195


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
                hs = [round(height(near["lat"][0] - i * dlat, near["lon"][0] + c * dlon)) for c in run]
                near["spans"].append([i, run[0], hs[0], *(b - a for a, b in itertools.pairwise(hs))])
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
