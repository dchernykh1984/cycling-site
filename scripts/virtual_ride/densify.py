"""A route's points no further apart than a step, put into its map entry where it stands:

python -I densify.py map.js route_id metres

A route made before the tools (Medeu's) had points up to 800 m apart on a straight. The page measures its curve over
the whole route at two steps a metre, spread evenly over the points (three.js's arc-length table): on a stretch of
hundreds of metres a step was 8 m, and samples meant to lie 4 m apart came 3.4 to 4.6 m apart where it met a short
one. Points go in on each stretch longer than `metres`, evenly, on the line between its two ends -- their heights and
the rider's share of their lane too --, and every field that counts the route's points (bridges, flyovers, tunnels,
narrow, streets, marks, sides, other, edges, plants) is moved on with them. Nothing else changes: the curve runs through
the same points and is as straight between them.
A street's own rise needs them too: the Central and Old Town loops, 1.5 km between two points, climbed it as one ramp.
A route whose surroundings lie in a file of their own ("apart") is refused: they count its points too.
Then run same_places.py on the map: a street the route shares with another is measured anew by the new points.
"""

import itertools
import json
import math
import re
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
    return round(moved[k] + (i - k) * (moved[k + 1] - moved[k]), 3) if i > k else moved[k]


moved.append(len(out))  # a loop closes past its last point
counted: dict[str, tuple] = {"bridges": (0, 1), "flyovers": (0, 1), "tunnels": (0, 1, 2, 3), "narrow": (0, 1)}
counted |= {key: (0,) for key in ("streets", "marks", "sides", "other")}
counted |= {key: ("from", "to") for key in ("edges", "plants")}
for key, at in counted.items():
    for item in entry.get(key, []):
        for j in at:
            if isinstance(item, list) or j in item:  # an edge the whole way along says no ends
                item[j] = now(item[j])
for row in entry.get("tunnels", []):
    for roof in (row[4] if len(row) > 4 else None) or []:  # the other roofs over the same cutting
        roof[:] = map(now, roof)
print(f"{rid}: {len(pts)} points, {len(out)} now", file=sys.stderr)


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


dec = json.JSONDecoder()


def rewritten(text):
    """The entry's text with the values that changed written anew, its lines and every other value as they stand."""
    done, at = "{", 1
    while found := re.compile(r'[\s,]*"(\w+)":\s*').match(text, at):
        value, end = dec.raw_decode(text, found.end())
        done += found[0] + (text[found.end() : end] if value == entry[found[1]] else dump(entry[found[1]]))
        at = end
    return done + text[at:]


start = src.index('"routes": [') + len('"routes": ')
arr, _end = dec.raw_decode(src, start)
pos, new = start + 1, src
for _ in arr:
    while src[pos] in " \n,":
        pos += 1
    obj, nxt = dec.raw_decode(src, pos)
    if obj.get("id") == rid:
        new = src[:pos] + rewritten(src[pos:nxt]) + src[nxt:]
        break
    pos = nxt
json.loads(new[new.index("addMap(") + 7 : new.rindex(")")])  # still JSON
Path(map_path).write_text(new, encoding="utf-8")
