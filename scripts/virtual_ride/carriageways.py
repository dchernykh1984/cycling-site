"""An out-and-back route's way back on its road's other carriageway, where OpenStreetMap draws the road as two one-way
ways apart, and its far turn from the one onto the other -- Medeu's round the traffic island at the skating rink, and
its two carriageways below the cable car and below the mosaic, ridden down as traffic goes (the maintainer,
2026-12-03):

python -I carriageways.py map.js osm.json route_id spec.json

spec.json: {"turn": {"up": [way ids], "from": [lat, lon], "down": [way ids], "to": [lat, lon]},
            "splits": [{"up": [way ids], "down": [way ids], "from": [lat, lon], "to": [lat, lon]}, ...]}

- each way of a chain is ridden from where the chain reaches it to the node it shares with the next, the last to the
  node nearest "to"; one way alone, or the last of "turn"'s "up", as its one-way traffic goes, to its end
- the far turn: the way there leaves its points at "from", a node of "up"'s first way, and rides "up" to its end -- the
  island's tip, where the two carriageways come together and the road goes on as one, two lanes, a lane each way --;
  there it turns round on that road as turn_on_road.py turns a route round on its own: on along its middle
  TURN_BEGIN_M, over TURN_SHIFT_M to its right edge, round from edge to edge, and back to the tip (the maintainer,
  2026-12-04: a two-lane road where the carriageways meet, as before they parted -- the circle round the junction read
  as a pedestal, the road on up the serpentine running into the hill). Then "down" to "to", a node the way there
  passed, and the way back as it was; the road going on past the turn (turn_on_road.py's "onward", up the serpentine)
  begins ONWARD_LEAD_M before its turn, the route's width and lanes
- a split: the way back leaves its points at "from" -- the upper end of the two carriageways --, rides "down" and comes
  back onto them at "to"; the way there keeps its points on "up"
- corners: a new stretch's corners rounded to CORNER_R_M at most, as far as half its sides allow, points every STEP_M
  on its sides and every ARC_STEP_M round a corner
- heights: the way up's as the way there's nearest; the turn's at its junction's, and down from there evenly to where
  it rejoins; a split's way down at each point's share of its length as the stretch of the way back it stands in for --
  the two carriageways climb one valley between the same two junctions --; and the way back, its new stretches and
  NEAR_ON points either side, at the way there's height where it runs within NEAR_LO_M of it; between two such places
  the difference runs straight along the way, and past the last one it goes over EASE_M
- each carriageway one lane of the road -- the route's width over its lanes, whatever OpenStreetMap counts there: one
  lane each way, parting where the road does (the maintainer, 2026-12-04) --, written as the route's "narrow" of one
  lane over the way there's and the way back's alike, its riders' line its right lane (js/track.js keepLane); the
  page lays each such lane beside the other way's where the two run close (js/track.js narrowHalves)
- the side roads the way back now rides are the route's own and no longer drawn apart -- a slip road or a bay
  alongside it too, its edge on the route's road --; the road on past the far turn
  (turn_on_road.py's "onward") begins at its junction
- the route's fields that count its points ("streets", "bridges", "narrow") follow their points; its "points" are
  route_points.py's to write again

osm.json: extract_boxes.py's ways, [{"t": "w", "id", "tags", "ll": [[lat, lon], ...]}]. Medeu's spec is
medeu_carriageways.json beside this file, its ways OpenStreetMap's of 2026-12-03.
"""

import bisect
import itertools
import json
import math
import sys
from pathlib import Path

map_path, osm_path, rid, spec_path = sys.argv[1:5]
# the far turn on the road going on past the island's tip, laid as turn_on_road.py lays its turns
TURN_BEGIN_M = 12.0  # on along the road's middle so far past the tip...
TURN_SHIFT_M = 15.0  # ... then over this to its right edge, the rider's line coming to the middle
TURN_STEP_M = 2.5  # the points' spacing there
TURN_RAMP_M = 2.0  # the turn's curvature eases in and out over this, so the rider never swings round at once
TURN_POINT_M = 1.0  # the points' spacing round the turn itself
ONWARD_LEAD_M = 6.0  # the road going on begins so far before the turn (js/surroundings.js)
TURN_AIM_M = 6.0  # the turn laid along the road's way over its first metres past the tip: the way up runs on into it
CORNER_R_M = 12.0
STEP_M = 2.0  # a side's points: as close as a corner's, no long side beside short arcs (a kink where they met)
ARC_STEP_M = 1.0
SAME_NODE_M = 0.3
APART_M = 0.6  # no two points closer: the page takes two within half a metre for a knot
COVER_M = 2.5  # a side road this far past its half width from the way back's new stretch is under it
COVERED = 0.6  # ... over this share of its length: the route's own road now
NEAR_LO_M = 20.0  # the way back this near the way there at its height
EASE_M = 60.0  # ... and where they part for good, back to its own over this much of the way
NEAR_ON = 10  # ... over the new stretches and this many points of the road either side, eased over them
JOIN_M = 15.0  # the old route's points a new stretch leaves and rejoins stand at least this far from its node: nearer,
# its corner there could only be rounded to a few metres -- Medeu's island turned 40 degrees in 5 m (review, 2026-12-04)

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


LANE_W = round(entry["width"] / entry.get("lanes", 2), 2)


def width_of(_way_id):
    return LANE_W


def lanes_of(_way_id):
    return 1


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


def round_turn(edge):
    """The rider's way round a turn on the road, from its right edge heading on to its left edge heading back: its
    curvature rising over TURN_RAMP_M, held, falling over TURN_RAMP_M, held as long as edge to edge asks -- [(along,
    aside)] every TURN_POINT_M, aside to the right, from (0, edge); turn_on_road.py's round_the_turn."""
    ds = 0.005

    def trace(hold):
        peak, total, way, along, aside, out = math.pi / (TURN_RAMP_M + hold), 2 * TURN_RAMP_M + hold, 0.0, 0.0, edge, []
        for k in range(round(total / ds) + 1):
            s = k * ds
            if k % round(TURN_POINT_M / ds) == 0:
                out.append((along, aside))
            bend = peak * min(1.0, s / TURN_RAMP_M, (total - s) / TURN_RAMP_M)
            way += bend * ds
            along += math.cos(way) * ds
            aside -= math.sin(way) * ds
        if math.dist(out[-1], (along, aside)) > TURN_POINT_M / 2:  # its end, unless a point stands there already
            out.append((along, aside))
        return out

    low, high = 0.0, 50.0
    for _ in range(60):  # the hold that takes it from edge to edge
        hold = (low + high) / 2
        low, high = (hold, high) if trace(hold)[-1][1] > -edge else (low, hold)
    return trace((low + high) / 2)


def along_line(line, metres):
    """The point ``metres`` along ``line`` [(x, y)] from its first, and the index of the first point past it; on
    straight past its end."""
    left = metres
    for i in range(len(line) - 1):
        step = dist(line[i], line[i + 1])
        if step >= left:
            f = left / (step or 1)
            (ax, ay), (bx, by) = line[i], line[i + 1]
            return (ax + (bx - ax) * f, ay + (by - ay) * f), i + 1
        left -= step
    (ax, ay), (bx, by) = line[-2], line[-1]
    n = dist(line[-2], line[-1]) or 1
    return (bx + (bx - ax) / n * left, by + (by - ay) / n * left), len(line)


def turn_past(j, line):
    """The turn round on the road going on past the island's tip ``j`` along ``line`` (from the tip): on along its
    middle TURN_BEGIN_M, over TURN_SHIFT_M to its right edge, the rider's line coming to the middle, round from edge to
    edge, and back the same way to the tip, laid straight along the road's way at the tip -- [(x, y, the rider's
    line)]: the two ways meet there, each lane its half of the road, as they part at a split's lower end."""
    edge, lane, shape = entry["width"] / 2 - 0.6, lane_of(entry["width"]), round_turn(entry["width"] / 2 - 0.6)
    # along the road's own way at the tip, as the way up runs into it: laid along the chord of the serpentine's bend,
    # the turn met the way up at a corner, and the road going on, straightened along the route, left its edge 1.5 m out
    far, _ = along_line(line, TURN_AIM_M)
    ux, uy = (far[0] - j[0]) / dist(far, j), (far[1] - j[1]) / dist(far, j)
    rx, ry = uy, -ux  # the right of the way there

    def at(along, aside, line_):
        return (j[0] + ux * along + rx * aside, j[1] + uy * along + ry * aside, line_)

    n, shift, into = round(TURN_BEGIN_M / TURN_STEP_M), round(TURN_SHIFT_M / TURN_STEP_M), TURN_BEGIN_M + TURN_SHIFT_M
    out = [at(TURN_BEGIN_M * k / n, 0, lane) for k in range(1, n + 1)]
    out += [
        at(TURN_BEGIN_M + TURN_SHIFT_M * k / shift, edge * k / shift, lane * (1 - k / shift)) for k in range(1, shift)
    ]
    out += [at(into + a, aside, 0) for a, aside in shape]
    out += [at(into - TURN_SHIFT_M * k / shift, -edge * (1 - k / shift), lane * k / shift) for k in range(1, shift + 1)]
    out += [at(TURN_BEGIN_M * (1 - k / n), 0, lane) for k in range(1, n)]
    return out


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


def back_from(i, node):
    """The last of the old route's points at or before ``i`` JOIN_M or more from ``node``."""
    while i > 1 and dist(xy(pts[i]), node) < JOIN_M:
        i -= 1
    return i


def on_from(i, node):
    """The first of the old route's points at or after ``i`` JOIN_M or more from ``node``."""
    while i < len(pts) - 2 and dist(xy(pts[i]), node) < JOIN_M:
        i += 1
    return i


turn = spec["turn"]
t_from, t_to = xy(turn["from"]), xy(turn["to"])
i_from = nearest(t_from, 0, mid)
j_to = nearest(t_to, mid, len(pts))
up = walk(turn["up"], t_from)
down = walk(turn["down"], xy(ways[turn["down"][0]]["ll"][0]), t_to)
jx, jy = up[-1][:2]
# the road going on past the tip, two lanes up the serpentine: the route's road on past its far turn (turn_on_road.py's
# "onward"), from the tip
on_road = next((r for r in entry.get("roads", []) if r.get("onward") and dist(xy(r["pts"][0]), (jx, jy)) < 60), None)
if on_road is None:
    raise SystemExit("no road going on past the island's tip to turn round on")
on_q = [xy(p) for p in on_road["pts"]]
on_k = min(range(len(on_q)), key=lambda i: dist(on_q[i], (jx, jy)))
beyond = [(jx, jy), *on_q[on_k + 1 :]]
round_it = turn_past((jx, jy), beyond)
turn_y = height_at((jx, jy))
# the way there to the turn's start, the turn, and down onto the way back: corners rounded where it leaves and rejoins
k_in = back_from(i_from - 1, up[0])  # the old route's last point clear of the node the way up leaves from
lead_in = rounded([(*xy(pts[k_in - 1]), None), (*xy(pts[k_in]), None), *up])[1:]
k_out = on_from(j_to + 1, down[-1])  # and its first clear of the node the way down rejoins it at
# from the tip down its own carriageway, which leaves the road beside the tip -- straight there the way back jumped
# 7.7 m across, 41 degrees off its way -- from the first of its nodes JOIN_M or more from the tip, a lane parting as at
# a split's lower end
turn_pts = round_it
down_on = [p for p in down if dist(p[:2], (jx, jy)) >= JOIN_M]
lead_out = rounded(
    [(*turn_pts[-1][:2], None), (jx, jy, None), *down_on, (*xy(pts[k_out]), None), (*xy(pts[k_out + 1]), None)]
)[1:-1]
new_pts, tags = [], []  # each new point's way: its width
fresh = []  # the way back's new points: the side roads under them are the route's own now
for p in lead_in:
    new_pts.append([*ll(p[0], p[1]), height_at(p), lane_at(p)])
    tags.append(p[2])
for x, y, line in turn_pts:
    new_pts.append([*ll(x, y), turn_y, round(line, 2)])
    tags.append(None)  # the road going on past the tip: two lanes, the route's own width
    fresh.append((x, y))
for p, y in zip(
    lead_out, heights([turn_pts[-1][:2], *lead_out, xy(pts[k_out + 1])], [turn_y, pts[k_out + 1][2]]), strict=True
):
    # on the road at the tip, before its carriageway parts: its right lane, as the turn's last points ride -- the old
    # route's nearest point there was its circle's, its line 0 (review, 2026-12-04)
    at_tip = p[2] is None and dist(p[:2], (jx, jy)) < JOIN_M
    new_pts.append([*ll(p[0], p[1]), y, lane_of(entry["width"]) if at_tip else lane_at(p)])
    tags.append(p[2])
    fresh.append(p[:2])

old_to_new = {}
out: list[list] = []
out_tags: list[int | None] = []
for i in range(k_in):
    old_to_new[i] = len(out)
    out.append(pts[i])
    out_tags.append(None)
there_end = len(out) + len(lead_in)  # the way there's points before it
back_new = [(there_end + len(turn_pts), len(out) + len(new_pts))]  # the way back's new stretches
out += new_pts
out_tags += tags
# the splits on the way back, in the order ridden
cuts = []
for s in spec.get("splits", []):
    f, t = xy(s["from"]), xy(s["to"])
    a, b = nearest(f, j_to + 1, len(pts)), nearest(t, j_to + 1, len(pts))
    line = walk(s["down"], f, t)
    a, b = back_from(a - 1, line[0]), on_from(b + 1, line[-1])  # the corners, clear of the nodes (JOIN_M)
    ends = [(*xy(pts[a - 1]), None), (*xy(pts[a]), None)], [(*xy(pts[b]), None), (*xy(pts[b + 1]), None)]
    cuts.append((a, b, rounded([*ends[0], *line, *ends[1]])[1:-1], s))
cuts.sort()
i = k_out + 1
for a, b, line, _s in cuts:
    while i < a:
        old_to_new[i] = len(out)
        out.append(pts[i])
        out_tags.append(None)
        i += 1
    old = [pts[k][2] for k in range(a - 1, b + 2)], [xy(pts[k]) for k in range(a - 1, b + 2)]
    back_new.append((len(out), len(out) + len(line)))
    for p, y in zip(line, heights([xy(pts[a - 1]), *line, xy(pts[b + 1])], *old), strict=True):
        out.append([*ll(p[0], p[1]), y, lane_at(p)])
        out_tags.append(p[2])
        fresh.append(p[:2])
    i = b + 1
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


# heights where the way back's new stretches run near the way there, and the road either side of them: the way
# there's within NEAR_LO_M -- side by side, the two carriageways' lanes stood up to a metre apart at the island and
# where they part (the maintainer, 2026-12-04); one road, one height. Between two such places the difference runs
# straight along the way: weighed by how far apart the two stood, the way down round the rink's island was held up at
# a corner of the way up, its nearest, and then fell 17 % (review, 2026-12-04)
there = [xy(q) for q in out[:there_end]]


def there_height(p):
    best = (math.inf, 0.0)
    for k in range(len(there) - 1):
        (ax, ay), (bx, by) = there[k], there[k + 1]
        dx, dy = bx - ax, by - ay
        f = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy or 1)))
        d = math.hypot(ax + dx * f - p[0], ay + dy * f - p[1])
        if d < best[0]:
            best = (d, out[k][2] + (out[k + 1][2] - out[k][2]) * f)
    return best


for lo, hi in back_new:
    ks = range(max(there_end, lo - NEAR_ON), min(len(out), hi + NEAR_ON))
    gone: dict[int, float] = {}  # how far along the way each point is
    apart: dict[int, float] = {}  # the difference where the two run side by side
    for k in ks:
        gone[k] = gone[k - 1] + math.dist(xy(out[k - 1]), xy(out[k])) if k - 1 in gone else 0.0
        d, y = there_height(xy(out[k]))
        if d < NEAR_LO_M:
            apart[k] = y - out[k][2]
    near = sorted(apart)
    for k in ks:
        i = bisect.bisect_left(near, k)
        a, b = (near[i - 1] if i else None), (near[i] if i < len(near) else None)
        if k in apart:
            off = apart[k]
        elif a is not None and b is not None:
            off = apart[a] + (apart[b] - apart[a]) * (gone[k] - gone[a]) / ((gone[b] - gone[a]) or 1)
        elif a is not None:
            off = apart[a] * max(0.0, 1 - (gone[k] - gone[a]) / EASE_M)
        elif b is not None:
            off = apart[b] * max(0.0, 1 - (gone[b] - gone[k]) / EASE_M)
        else:
            off = 0.0
        along = 1 - max(lo - k, k - hi + 1, 0) / NEAR_ON
        if off and along > 0:
            out[k] = [*out[k][:2], round(out[k][2] + off * along, 2), *out[k][3:]]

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
    if road is on_road:  # the road on past the far turn: from ONWARD_LEAD_M before its turn, the route's road
        start, k = along_line(beyond, TURN_BEGIN_M - ONWARD_LEAD_M)
        road = {**road, "w": entry["width"], "lanes": entry["lanes"], "pts": [ll(*start), *road["pts"][on_k + k :]]}
        roads.append(road)
    elif road.get("onward"):
        roads.append(road)
    elif not covered(road):
        roads.append(road)
dropped = len(entry.get("roads", [])) - len(roads)
entry["roads"] = roads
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
