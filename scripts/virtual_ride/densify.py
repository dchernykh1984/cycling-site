"""A route's points no further apart than a step, put into its map entry where it stands:

python -I densify.py map.js route_id metres

A route made before the tools (Medeu's) had points up to 800 m apart on a straight. The page measures its curve over
the whole route at two steps a metre, spread evenly over the points (three.js's arc-length table): on a stretch of
hundreds of metres a step was 8 m, and samples meant to lie 4 m apart came 3.4 to 4.6 m apart where it met a short
one. Points go in on each stretch longer than `metres`, evenly, on the line between its two ends -- their heights and
the rider's share of their lane too --, and every field that counts the route's points (bridges, flyovers, tunnels,
narrow, streets) is moved on with them. Nothing else changes: the curve runs through the same points and is as
straight between them.
A route whose surroundings lie in a file of their own ("apart") is refused: they count its points too.
"""

import itertools
import json
import math
import sys
from pathlib import Path

map_path, rid, step = sys.argv[1], sys.argv[2], float(sys.argv[3])
src = Path(map_path).read_text(encoding="utf-8")
data = json.loads(src[src.index("addMap(") + 7 : src.rindex(")")])
entry = next((r for r in data["routes"] if r["id"] == rid), None)
if entry is None:
    raise SystemExit(f"{map_path} has no route {rid!r}")
if entry.get("apart"):
    raise SystemExit(f"{rid}: its surroundings count its points in a file of their own, which this leaves as it is")
pts = entry["pts"]
KX, KY = 111320 * math.cos(math.radians(pts[0][0])), 111195


def apart(a, b):
    return math.hypot((b[1] - a[1]) * KX, (b[0] - a[0]) * KY)


def share(p):
    return p[3] if len(p) > 3 else 1  # of the way out to the lane a rider keeps (js/maps.js)


out, moved = [pts[0]], [0]  # moved[i]: where point i is now
for a, b in itertools.pairwise(pts):
    n = math.ceil(apart(a, b) / step)
    for k in range(1, n):
        f = k / n
        p = [round(a[0] + (b[0] - a[0]) * f, 6), round(a[1] + (b[1] - a[1]) * f, 6)]
        p += [round(a[2] + (b[2] - a[2]) * f, 2)]
        own = round(share(a) + (share(b) - share(a)) * f, 2)
        p += [own] if own < 1 else []
        out.append(p)
    out.append(b)
    moved.append(len(out) - 1)
entry["pts"] = out


def now(i):
    """Where a place among the old points is among the new ones; a tunnel's portal may stand between two."""
    k = int(i)
    return moved[k] + (round((i - k) * (moved[k + 1] - moved[k]), 2) if i > k else 0)


counted = {"bridges": (0, 1), "flyovers": (0, 1), "tunnels": (0, 1, 2, 3), "narrow": (0, 1), "streets": (0,)}
for key, at in counted.items():
    for item in entry.get(key, []):
        for j in at:
            item[j] = now(item[j])
for row in entry.get("tunnels", []):
    for roof in (row[4] if len(row) > 4 else None) or []:  # the other roofs over the same cutting
        roof[:] = map(now, roof)
print(f"{rid}: {len(pts)} points, {len(out)} now", file=sys.stderr)


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


# the entry's text in its place, its keys in their order, every other text as it is (as turn_on_road.py writes one)
text = "{" + ",\n     ".join(f'"{k}": {dump(v)}' for k, v in entry.items()) + "}"
dec = json.JSONDecoder()
start = src.index('"routes": [') + len('"routes": ')
arr, _end = dec.raw_decode(src, start)
pos, new = start + 1, src
for _ in arr:
    while src[pos] in " \n,":
        pos += 1
    obj, nxt = dec.raw_decode(src, pos)
    if obj.get("id") == rid:
        new = src[:pos] + text + src[nxt:]
        break
    pos = nxt
json.loads(new[new.index("addMap(") + 7 : new.rindex(")")])  # still JSON
Path(map_path).write_text(new, encoding="utf-8")
