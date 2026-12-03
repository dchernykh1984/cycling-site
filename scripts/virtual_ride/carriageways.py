"""An out-and-back route's way back on its road's other carriageway, where OpenStreetMap draws the road as two one-way
ways apart, and its far turn from the one onto the other -- Medeu's round the traffic island at the skating rink, and
its two carriageways below the cable car and below the mosaic, ridden down as traffic goes (the maintainer,
2026-12-03):

python -I carriageways.py map.js osm.json route_id spec.json

spec.json: {"turn": {"up": [way ids], "from": [lat, lon], "down": [way ids], "to": [lat, lon]},
            "splits": [{"up": [way ids], "down": [way ids], "from": [lat, lon], "to": [lat, lon]}, ...]}

- each way of a chain is ridden from where the chain reaches it to the node it shares with the next, the last to the
  node nearest "to"; one way alone, or the last of "turn"'s "up", as its one-way traffic goes, to its end
- the far turn: the way there leaves its points at "from", a node of "up"'s first way, and rides "up" to its end -- a
  junction --; there it turns round as a car turns round an island's tip: bearing right off its line round BEND_R_M,
  round a circle of BULB_R_M to the left, and right again onto "down"'s first way, the circle's middle PAST_M past the
  junction; the circle's asphalt is drawn over the junction (the route's "circles", js/world.js). Then "down" to "to",
  a node the way there passed, and the way back as it was
- a split: the way back leaves its points at "from" -- the upper end of the two carriageways --, rides "down" and comes
  back onto them at "to"; the way there keeps its points on "up"
- corners: a new stretch's corners rounded to CORNER_R_M at most, as far as half its sides allow, points every STEP_M
  on its sides and every ARC_STEP_M round a corner
- heights: the way up's as the way there's nearest; the turn's at its junction's, and down from there evenly to where
  it rejoins; a split's way down at each point's share of its length as the stretch of the way back it stands in for --
  the two carriageways climb one valley between the same two junctions
- each carriageway's width from its ways' lanes as surroundings.py has it (3.3 m a lane and 0.5 m), written as the
  route's "narrow" over the way there's and the way back's alike, its riders' line kept to its right lane
  (js/track.js keepLane); the turn's as its "up"'s last way's. Where the road narrows or widens (EASE_M either side of a
  narrower stretch, as js/track.js eases it) its points come every NARROW_STEP_M and the riders' line keeps within the
  narrowest road LAG_M either side
- the side roads the way back now rides are the route's own and no longer drawn apart -- a slip road or a bay
  alongside it too, its edge on the route's road --; the road on past the far turn
  (turn_on_road.py's "onward") begins at its junction
- the route's fields that count its points ("streets", "bridges", "narrow") follow their points; its "points" are
  route_points.py's to write again

osm.json: extract_boxes.py's ways, [{"t": "w", "id", "tags", "ll": [[lat, lon], ...]}]. Medeu's spec is
medeu_carriageways.json beside this file, its ways OpenStreetMap's of 2026-12-03.
"""

import itertools
import json
import math
import sys
from pathlib import Path

map_path, osm_path, rid, spec_path = sys.argv[1:5]
BULB_R_M = 5.0  # the circle a turn goes round: a car's turning circle
BEND_R_M = 6.0  # the bends off the line into it and out of it
PAST_M = 2.0  # the circle's middle so far past the junction
CORNER_R_M = 12.0
STEP_M = 10.0
ARC_STEP_M = 1.0
SAME_NODE_M = 0.3
APART_M = 0.6  # no two points closer: the page takes two within half a metre for a knot
COVER_M = 2.5  # a side road this far past its half width from the way back's new stretch is under it
COVERED = 0.6  # ... over this share of its length: the route's own road now
CIRCLE_MARGIN_M = 0.5  # the circle's asphalt past the road's edge ridden round it
EASE_M = 20.0  # js/track.js NARROW_EASE_M: a narrower stretch's road narrows over this either side of it
NARROW_STEP_M = 2.0  # the points' spacing there
LAG_M = 8.0  # the riders' line there kept within the narrowest road so far either side

src = Path(map_path).read_text(encoding="utf-8")
data = json.loads(src[src.index("addMap(") + 7 : src.rindex(")")])
entry = next((r for r in data["routes"] if r["id"] == rid), None)
if entry is None:
    raise SystemExit(f"{map_path} has no route {rid!r}")
ways = {w["id"]: w for w in json.loads(Path(osm_path).read_text(encoding="utf-8")) if w.get("t") == "w"}
spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
pts = [list(p) for p in entry["pts"]]
LAT0, LON0 = pts[0][0], pts[0][1]
KX, KY = 111320 * math.cos(math.radians(LAT0)), 111195


def xy(p):
    return ((p[1] - LON0) * KX, (p[0] - LAT0) * KY)


def ll(x, y):
    return [round(LAT0 + y / KY, 6), round(LON0 + x / KX, 6)]


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def width_of(way_id):
    lanes = ways[way_id]["tags"].get("lanes", "")
    return round(int(lanes) * 3.3 + 0.5, 1) if lanes.isdigit() else entry["width"]


def lanes_of(way_id):
    lanes = ways[way_id]["tags"].get("lanes", "")
    return int(lanes) if lanes.isdigit() else entry.get("lanes", 2)


def lane_of(width):
    return round(min(3.2, width / 2 - 1.5), 2)  # js/track.js keepLane


def node_at(way_id, p):
    q = [xy(n) for n in ways[way_id]["ll"]]
    k = min(range(len(q)), key=lambda i: dist(q[i], p))
    return k, dist(q[k], p)


def walk(chain, start, end=None):
    """The chain's line from ``start`` (a point, local metres) to ``end`` (or its last way's end, as its traffic goes):
    [(x, y, way id)]."""
    out = []
    k, off = node_at(chain[0], start)
    if off > SAME_NODE_M + 5:
        raise SystemExit(f"way {chain[0]} passes {off:.1f} m from where it should begin")
    for n, wid in enumerate(chain):
        q = [xy(p) for p in ways[wid]["ll"]]
        if n + 1 < len(chain):
            nxt = [xy(p) for p in ways[chain[n + 1]]["ll"]]
            joins = [i for i, p in enumerate(q) if any(dist(p, r) < SAME_NODE_M for r in nxt) and i != k]
            if not joins:
                raise SystemExit(f"ways {wid} and {chain[n + 1]} share no node")
            stop = min(joins, key=lambda i: abs(i - k))
        elif end is not None:
            stop, off = node_at(wid, end)
            if off > SAME_NODE_M + 5:
                raise SystemExit(f"way {wid} passes {off:.1f} m from where it should end")
        else:
            stop = len(q) - 1
        step = 1 if stop >= k else -1
        for i in range(k, stop + step, step):
            if not out or dist(out[-1][:2], q[i]) > SAME_NODE_M:
                out.append((q[i][0], q[i][1], wid))
        if n + 1 < len(chain):
            k = next(i for i, p in enumerate(ways[chain[n + 1]]["ll"]) if dist(xy(p), q[stop]) < SAME_NODE_M)
    return out


def rounded(line):
    """``line`` [(x, y, tag)], its corners rounded and its points spaced: the first and last points stay."""
    out = [line[0]]
    for i in range(1, len(line) - 1):
        a, b, c = line[i - 1], line[i], line[i + 1]
        ux, uy = b[0] - a[0], b[1] - a[1]
        vx, vy = c[0] - b[0], c[1] - b[1]
        la, lc = math.hypot(ux, uy) or 1, math.hypot(vx, vy) or 1
        turn = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        if abs(turn) < math.radians(2):
            out.append(b)
            continue
        cut = min(la, lc) / 2
        r = min(CORNER_R_M, cut / math.tan(abs(turn) / 2))
        t = r * math.tan(abs(turn) / 2)
        p0 = (b[0] - ux / la * t, b[1] - uy / la * t)
        side = 1 if turn > 0 else -1
        cx, cy = p0[0] - uy / la * r * side, p0[1] + ux / la * r * side
        a0 = math.atan2(p0[1] - cy, p0[0] - cx)
        n = max(1, math.ceil(abs(turn) * r / ARC_STEP_M))
        out += [
            (cx + r * math.cos(a0 + turn * j / n), cy + r * math.sin(a0 + turn * j / n), b[2]) for j in range(n + 1)
        ]
    out.append(line[-1])
    spaced = [out[0]]
    for k, p in enumerate(out[1:], 1):
        q = spaced[-1]
        d = dist(p, q)
        n = math.ceil(d / STEP_M)
        tag = q[2] if q[2] is not None else p[2]  # a side between a way's point and the old route's is the way's
        spaced += [(q[0] + (p[0] - q[0]) * j / n, q[1] + (p[1] - q[1]) * j / n, tag) for j in range(1, n)]
        if d > APART_M:
            spaced.append(p)
        elif k == len(out) - 1:
            spaced[-1] = p  # the last point stays where it is
    return spaced


def bulb(j, a, d0):
    """The turn round at junction ``j`` from heading ``a`` onto the line from ``d0`` the other way: [(x, y)]."""
    lx, ly = -a[1], a[0]  # left of the way there
    g = (d0[0] - j[0]) * lx + (d0[1] - j[1]) * ly
    if g <= 0:
        raise SystemExit(f"the way down runs {-g:.1f} m right of the way up at the turn, not left")
    cos_b = (BEND_R_M + g / 2) / (BEND_R_M + BULB_R_M)
    beta = math.acos(min(1.0, cos_b))
    lead = (BEND_R_M + BULB_R_M) * math.sin(beta) - PAST_M
    ax, ay = j[0] - a[0] * lead, j[1] - a[1] * lead
    out = []

    def arc(cx, cy, r, a0, sweep):
        n = max(2, math.ceil(abs(sweep) * r / ARC_STEP_M))
        first = 1 if out else 0  # where one arc meets the next, its point once
        out.extend(
            (cx + r * math.cos(a0 + sweep * k / n), cy + r * math.sin(a0 + sweep * k / n)) for k in range(first, n + 1)
        )

    o1 = (ax - lx * BEND_R_M, ay - ly * BEND_R_M)  # right of the line
    a1 = math.atan2(ay - o1[1], ax - o1[0])
    arc(*o1, BEND_R_M, a1, -beta)
    e = out[-1]
    ux, uy = (e[0] - o1[0]) / BEND_R_M, (e[1] - o1[1]) / BEND_R_M
    o2 = (o1[0] + ux * (BEND_R_M + BULB_R_M), o1[1] + uy * (BEND_R_M + BULB_R_M))
    arc(*o2, BULB_R_M, math.atan2(-uy, -ux), math.pi + 2 * beta)
    e = out[-1]
    vx, vy = (e[0] - o2[0]) / BULB_R_M, (e[1] - o2[1]) / BULB_R_M
    o3 = (e[0] + vx * BEND_R_M, e[1] + vy * BEND_R_M)
    arc(*o3, BEND_R_M, math.atan2(-vy, -vx), -beta)
    return out, o2


# the old route: its way there to its far turn, half way round, and its way back
cum = [0.0]
for p, q in itertools.pairwise(pts):
    cum.append(cum[-1] + dist(xy(p), xy(q)))
mid = min(range(len(pts)), key=lambda i: abs(cum[i] - cum[-1] / 2))
there = [xy(p) for p in pts[: mid + 1]]


def height_at(p):
    best = (math.inf, pts[0][2])
    for i in range(len(there) - 1):
        a, b = there[i], there[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        u = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1)))
        d = math.hypot(a[0] + u * dx - p[0], a[1] + u * dy - p[1])
        if d < best[0]:
            best = (d, pts[i][2] + (pts[i + 1][2] - pts[i][2]) * u)
    return round(best[1], 2)


def heights(line, ys, along=None):
    """Heights for ``line``'s inner points: at each one's share of its length, the heights ``ys`` have at that share
    of theirs -- the stretch it stands in for (``along``, its points), or two ends evenly."""

    def shares(q):
        c = [0.0]
        for a, b in itertools.pairwise(q):
            c.append(c[-1] + dist(a, b))
        return [v / (c[-1] or 1) for v in c]

    mine, theirs = shares(line), shares(along) if along else [0.0, 1.0]
    out = []
    for f in mine[1:-1]:
        k = max(
            0, min(len(theirs) - 2, next((i for i in range(len(theirs) - 1) if theirs[i + 1] >= f), len(theirs) - 2))
        )
        u = (f - theirs[k]) / ((theirs[k + 1] - theirs[k]) or 1)
        out.append(round(ys[k] + (ys[k + 1] - ys[k]) * u, 2))
    return out


def lane_at(p):
    """The riders' line at a new point: its carriageway's right lane, or the old route's at a corner rounded where
    the new stretch leaves or rejoins it."""
    if p[2] is not None:
        return lane_of(width_of(p[2]))
    k = min(range(len(pts)), key=lambda i: dist(xy(pts[i]), p[:2]))
    return pts[k][3] if len(pts[k]) > 3 else lane_of(entry["width"])


def nearest(p, lo, hi):
    return min(range(lo, hi), key=lambda i: dist(xy(pts[i]), p))


turn = spec["turn"]
t_from, t_to = xy(turn["from"]), xy(turn["to"])
i_from = nearest(t_from, 0, mid)
j_to = nearest(t_to, mid, len(pts))
up = walk(turn["up"], t_from)
down = walk(turn["down"], xy(ways[turn["down"][0]]["ll"][0]), t_to)
jx, jy = up[-1][:2]
ax, ay = jx - up[-2][0], jy - up[-2][1]
la = math.hypot(ax, ay)
round_it, centre = bulb((jx, jy), (ax / la, ay / la), down[0][:2])
turn_w = width_of(turn["up"][-1])
turn_y = height_at((jx, jy))
# the way there to the turn's start, the turn, and down onto the way back: corners rounded where it leaves and rejoins
lead_in = rounded([(*xy(pts[i_from - 2]), None), (*xy(pts[i_from - 1]), None), *up])[1:]
# the way up's points before the bulb begins, along the way up from its junction
ahead = (round_it[0][0] - jx) * ax / la + (round_it[0][1] - jy) * ay / la
lead_in = [p for p in lead_in if (p[0] - jx) * ax / la + (p[1] - jy) * ay / la < ahead - 0.5]
lead_out = rounded([*down, (*xy(pts[j_to + 1]), None), (*xy(pts[j_to + 2]), None)])[:-1]
new_pts, tags = [], []  # each new point's way: its width
fresh = []  # the way back's new points: the side roads under them are the route's own now
for p in lead_in:
    new_pts.append([*ll(p[0], p[1]), height_at(p), lane_at(p)])
    tags.append(p[2])
for x, y in round_it:
    new_pts.append([*ll(x, y), turn_y, 0])
    tags.append(turn["up"][-1])
    fresh.append((x, y))
lead_out = [p for p in lead_out if dist(p, round_it[-1]) >= 1]
for p, y in zip(
    lead_out, heights([round_it[-1], *lead_out, xy(pts[j_to + 2])], [turn_y, pts[j_to + 2][2]]), strict=True
):
    new_pts.append([*ll(p[0], p[1]), y, lane_at(p)])
    tags.append(p[2])
    fresh.append(p[:2])

old_to_new = {}
out: list[list] = []
out_tags: list[int | None] = []
for i in range(i_from - 1):
    old_to_new[i] = len(out)
    out.append(pts[i])
    out_tags.append(None)
out += new_pts
out_tags += tags
# the splits on the way back, in the order ridden
cuts = []
for s in spec.get("splits", []):
    f, t = xy(s["from"]), xy(s["to"])
    a, b = nearest(f, j_to + 1, len(pts)), nearest(t, j_to + 1, len(pts))
    line = walk(s["down"], f, t)
    ends = [(*xy(pts[a - 2]), None), (*xy(pts[a - 1]), None)], [(*xy(pts[b + 1]), None), (*xy(pts[b + 2]), None)]
    cuts.append((a, b, rounded([*ends[0], *line, *ends[1]])[1:-1], s))
cuts.sort()
i = j_to + 2
for a, b, line, _s in cuts:
    while i < a - 1:
        old_to_new[i] = len(out)
        out.append(pts[i])
        out_tags.append(None)
        i += 1
    old = [pts[k][2] for k in range(a - 2, b + 3)], [xy(pts[k]) for k in range(a - 2, b + 3)]
    for p, y in zip(line, heights([xy(pts[a - 2]), *line, xy(pts[b + 2])], *old), strict=True):
        out.append([*ll(p[0], p[1]), y, lane_at(p)])
        out_tags.append(p[2])
        fresh.append(p[:2])
    i = b + 2
while i < len(pts):
    old_to_new[i] = len(out)
    out.append(pts[i])
    out_tags.append(None)
    i += 1

# the way there's own carriageway at each split: its points' widths
for s in spec.get("splits", []):
    upline = []
    for wid in s["up"]:
        upline += [(*xy(p), wid) for p in ways[wid]["ll"]]
    f, t = xy(s["to"]), xy(s["from"])  # on the way there, the lower end first
    a, b = nearest(f, 0, mid), nearest(t, 0, mid)
    for k in range(a, b + 1):
        p = xy(pts[k])
        wid = min(upline, key=lambda q: dist(q[:2], p))[2]
        n = old_to_new[k]
        out[n] = [*out[n][:3], min(out[n][3] if len(out[n]) > 3 else 9, lane_of(width_of(wid)))]
        out_tags[n] = wid


def remap(k):
    while k not in old_to_new and k < len(pts):
        k += 1
    return old_to_new.get(k, len(out) - 1)


# points every NARROW_STEP_M where the road narrows or widens, EASE_M either side of a change of width: 10 m apart, the
# riders' line went straight from one to the next while the road eased on a curve, off its edge and round a kink
cum = [0.0]
for a, b in itertools.pairwise(out):
    cum.append(cum[-1] + dist(xy(a), xy(b)))


def width_at(tag):
    return entry["width"] if tag is None else width_of(tag)


changes = [(cum[k] + cum[k + 1]) / 2 for k in range(len(out) - 1) if width_at(out_tags[k]) != width_at(out_tags[k + 1])]
dense: list[list] = []
dense_tags: list[int | None] = []
moved = {}
for k, q in enumerate(out):
    moved[k] = len(dense)
    dense.append(q)
    dense_tags.append(out_tags[k])
    if k + 1 < len(out) and any(cum[k] < c + EASE_M and cum[k + 1] > c - EASE_M for c in changes):
        a, b, n = q, out[k + 1], math.ceil((cum[k + 1] - cum[k]) / NARROW_STEP_M)
        for j in range(1, n):
            dense.append([round(a[i] + (b[i] - a[i]) * j / n, 6 if i < 2 else 2) for i in range(4)])
            dense_tags.append(out_tags[k])
old_to_new = {i: moved[n] for i, n in old_to_new.items()}
out, out_tags = dense, dense_tags

# narrow stretches: runs of points on one width
narrow, k = [], 0
while k < len(out):
    if out_tags[k] is None:
        k += 1
        continue
    w, n = width_of(out_tags[k]), lanes_of(out_tags[k])
    e = k
    while (
        e + 1 < len(out)
        and out_tags[e + 1] is not None
        and (width_of(out_tags[e + 1]), lanes_of(out_tags[e + 1])) == (w, n)
    ):
        e += 1
    if w < entry["width"]:
        narrow.append([k, e, w, n])
    k = e + 1
old_narrow = [[remap(a), remap(b), w, n] for a, b, w, n in entry.get("narrow", [])]
entry["narrow"] = sorted(old_narrow + narrow)
# the riders' line within the road as js/track.js narrows it (narrowHalves: over EASE_M either side of a narrower
# stretch, a smoothstep): stepped where the lanes changed, it turned them 17 degrees in half a metre and stood them off
# the road's edge
cum = [0.0]
for a, b in itertools.pairwise(out):
    cum.append(cum[-1] + dist(xy(a), xy(b)))
halves = []
for k in range(len(out)):
    h = entry["width"] / 2
    for i0, i1, w, _n in entry["narrow"]:
        f = (cum[i0] - cum[k]) / EASE_M if cum[k] < cum[i0] else (cum[k] - cum[i1]) / EASE_M if cum[k] > cum[i1] else 0
        if f < 1:
            h = min(h, w / 2 + (entry["width"] - w) / 2 * f * f * (3 - 2 * f))
    halves.append(h)
lo = 0
for k, q in enumerate(out):
    # the narrowest within LAG_M either side: the page lays a point on its nearest 4 m sample, the line and the width
    # a few metres apart there, and it pressed a rider's line wider than the road to the road's edge in steps
    while cum[k] - cum[lo] > LAG_M:
        lo += 1
    hi = k
    while hi + 1 < len(out) and cum[hi + 1] - cum[k] <= LAG_M:
        hi += 1
    h = min(halves[lo : hi + 1])
    if len(q) > 3 and q[3] > lane_of(2 * h):
        out[k] = [*q[:3], lane_of(2 * h)]
if "streets" in entry:
    entry["streets"] = [[remap(k), names] for k, names in entry["streets"]]
if "bridges" in entry:
    entry["bridges"] = [[remap(a), remap(b)] for a, b in entry["bridges"]]

# side roads the new stretches ride: the route's own now


def covered(road):
    q = [xy(p) for p in road["pts"]]
    total = under = 0.0
    for a, b in itertools.pairwise(q):
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        seg = dist(a, b)
        total += seg
        if min(dist(m, f) for f in fresh) < road["w"] / 2 + COVER_M:
            under += seg
    return total > 0 and under / total > COVERED


roads = []
for road in entry.get("roads", []):
    if road.get("onward"):
        q = [xy(p) for p in road["pts"]]
        if dist(q[0], (jx, jy)) < 60:  # the road on past the far turn: from its junction
            k = min(range(len(q)), key=lambda i: dist(q[i], (jx, jy)))
            road = {**road, "pts": road["pts"][k:]}
        roads.append(road)
    elif not covered(road):
        roads.append(road)
dropped = len(entry.get("roads", [])) - len(roads)
entry["roads"] = roads
entry["circles"] = [*entry.get("circles", []), [*ll(*centre), round(BULB_R_M + turn_w / 2 + CIRCLE_MARGIN_M, 1)]]
entry["pts"] = out
print(
    f"{rid}: {len(pts)} -> {len(out)} points, {len(narrow)} narrow stretches, {dropped} side roads its own now",
    file=sys.stderr,
)


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


# the entry's text in its place, every other text as it is (as turn_on_road.py writes one)
FIRST = ("id", "name", "loop", "width", "lanes", "oneway", "scenery", "origin", "mountains")
lines = [", ".join(f'"{k}": {dump(entry[k])}' for k in FIRST if k in entry)]
lines += [f'"{k}": {dump(v)}' for k, v in entry.items() if k not in FIRST]
text = "{" + ",\n     ".join(lines) + "}"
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
