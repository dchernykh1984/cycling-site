"""Where two routes of a map ride one street, the street is one: the same road, trees, fences, ground and houses on both
(the maintainer, 2026-12-26). One route's look of it -- the giver's, made from photos of the street -- is given to the
other, the taker, and what OpenStreetMap maps round it is put together from both:

python -I same_places.py maps/almaty/map.js

- who gives to whom is SHARED: every two routes of a map that ride one street for STRETCH_M or more, in turn; where
  two give a route the same stretch, the first of them does
- found by the routes' own lines: a stretch of STRETCH_M or more where the taker rides the giver's line ("own"), that
  line the other way ("back"), or the other half of its dual road ("half", js/maps.js "other")
- the taker gets there the giver's marks, width, shoulders, edges, plants, lamps, cuttings, ground colours and, where it
  has no half of its own on that side, the other half too; elsewhere it keeps what it had, and so do its points: its
  records are ridden on the same line
- a taker that rides the whole of the giver's street, both halves of it (WHOLE of its length), takes its land's
  tones as well; any other has the land's colours of its own on the shared stretches alone (js/land.js landColour).
  So with the kerb's, concrete's and parapet's, one for a whole route: any other takes those it has none of
- both routes get the houses, streets, trees, bridges, footbridges and traffic lights either has within ROUND_M of the
  shared road, a house both have with the giver's roof, colour and height; and round a road going on past where one
  turns off it (roads_ahead.py) that the other rides or draws on too, SEEN_M of it
- a road going on past a turn that another route rides, or has as its other half, gets its look there: its width, its
  median, rails, trees and lamps, SEEN_M of it; one that none rides is lit as its route is by the turn (seen_ahead)

Run again after either route is built anew: what an earlier run gave is taken out by its place first.
"""

import bisect
import itertools
import json
import math
import re
import sys
from pathlib import Path

STEP_M, STRETCH_M, GAP_M = 5, 250, 90  # along the taker; the shortest stretch shared, the longest break within one
SAME_LINE_M, ON_LINE_M, HALF_SLACK_M = 6, 1, 5
DRIFT_M = 2  # farther off the giver's middle at a stretch's end the taker is on a slip road of its own
# a road going on past a turn takes over 6 m from its beginning (js/surroundings.js ONWARD_LEAD_M), and an other half is
# drawn from a sample of the route to a sample, 4 m apart: ended at the 6, land showed across it in a strip
LEAD_M = 6 + 4
ROUND_M, SEEN_M = 230, 1000  # round the shared road, both routes have the same; so far on past where one turns off it
BESIDE_M = 30  # a planting that begins farther from the road is the town's, not the road's
SAME_HOUSE_M, SAME_ROAD_M, ALONG_M = 6, 7, 25
WHOLE = 0.8
ROUNDS = 8
SHARED = {  # a map's folder: (taker, giver), ...
    "almaty": (
        ("shirokaya-shchel", "medeu"),  # Dostyk, as two films of its descent show it
        ("small-ring", "shirokaya-shchel"),
        ("granfondo", "small-ring"),
        ("center", "oldtown"),  # Abay Avenue, a half each
        ("center", "small-ring"),
        ("center", "granfondo"),
        ("granfondo-big", "granfondo"),  # Al-Farabi both ways; the ring road down and up is its other two givers'
        ("granfondo-big", "shirokaya-shchel"),
        ("granfondo-big", "small-ring"),
    ),
}
SHORT_M, TURN_M = 5, 30  # no width, marks or shoulders for less; so near an end the giver turns off the shared road
LATLON = 5
APART = re.compile(r"addSurroundings\(\"[a-z0-9-]+\", (\{.*\})\);\n$", re.DOTALL)


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


class Map:
    def __init__(self, path):
        self.path = Path(path)
        self.src = self.path.read_text(encoding="utf-8")
        self.data = json.loads(self.src[self.src.index("addMap(") + 7 : self.src.rindex(")")])
        self.routes = {r["id"]: r for r in self.data["routes"]}
        o = self.data["origin"]
        self.o, self.kx, self.ky = o, 111195 * math.cos(math.radians(o["lat"])), 111195
        self.apart = {}
        for rid, r in self.routes.items():
            if r.get("apart"):
                text = self.path.with_name(f"{rid}.js").read_text(encoding="utf-8")
                self.apart[rid] = json.loads(APART.search(text).group(1))

    def get(self, rid, key, default=None):
        return self.apart.get(rid, {}).get(key, self.routes[rid].get(key, default))

    def set(self, rid, key, value):
        (self.apart[rid] if key in self.apart.get(rid, {}) else self.routes[rid])[key] = value

    def xy(self, p):
        return (p[1] - self.o["lon"]) * self.kx, (p[0] - self.o["lat"]) * self.ky

    def write(self):
        first = ("id", "apart", "light", "name", "loop", "width", "lanes", "oneway", "scenery", "origin", "mountains")
        src, decoder = self.src, json.JSONDecoder()
        for rid, entry in self.routes.items():
            start = src.index(f'{{"id": "{rid}"')
            _, end = decoder.raw_decode(src, start)
            text = [", ".join(f"{dump(k)}: {dump(entry[k])}" for k in first if k in entry)]
            text += [f"{dump(k)}: {dump(v)}" for k, v in entry.items() if k not in first]
            src = src[:start] + "{" + ",\n     ".join(text) + "}" + src[end:]
            if rid in self.apart:
                beside = self.path.with_name(f"{rid}.js")
                head = beside.read_text(encoding="utf-8").split("addSurroundings(")[0]
                lines = ",\n".join(f"  {dump(k)}: {dump(v)}" for k, v in self.apart[rid].items())
                beside.write_text(f'{head}addSurroundings("{rid}", {{\n{lines}\n}});\n', encoding="utf-8")
        self.path.write_text(src, encoding="utf-8")


class Line:
    """a route's line in metres: its places by their points' numbers (js/roadside.js routeAt) and by metres along it"""

    def __init__(self, places, loop=True):
        self.p = places
        self.d = [0.0]
        for a, b in itertools.pairwise(self.p + self.p[:1] if loop else self.p):
            self.d.append(self.d[-1] + math.dist(a, b))
        self.length = self.d[-1]
        self.cells = {}
        for i in range(len(self.d) - 1):
            for c in self._cells(i):
                self.cells.setdefault(c, set()).add(i)

    def _cells(self, i, size=60):
        (ax, ay), (bx, by) = self.p[i], self.p[(i + 1) % len(self.p)]
        n = int(math.dist((ax, ay), (bx, by)) / size) + 1
        return {(int((ax + (bx - ax) * k / n) // size), int((ay + (by - ay) * k / n) // size)) for k in range(n + 1)}

    def metres(self, number):
        k = min(int(number), len(self.p) - 1)
        return self.d[k] + (self.d[k + 1] - self.d[k]) * (number - k)

    def number(self, s):
        k = min(max(bisect.bisect_right(self.d, s) - 1, 0), len(self.p) - 1)
        return round(min(k + (s - self.d[k]) / ((self.d[k + 1] - self.d[k]) or 1), len(self.p) - 1), 3)

    def at(self, s, off=0.0):
        """the place s metres along it and off metres to its right, and its way there"""
        k = min(max(bisect.bisect_right(self.d, s) - 1, 0), len(self.p) - 1)
        (ax, ay), (bx, by) = self.p[k], self.p[(k + 1) % len(self.p)]
        length = math.dist((ax, ay), (bx, by)) or 1
        tx, ty = (bx - ax) / length, (by - ay) / length
        f = s - self.d[k]
        return (ax + tx * f + ty * off, ay + ty * f - tx * off), (tx, ty)

    def near(self, p, lo=-math.inf, hi=math.inf, reach=90, size=60):
        """how far p is, how many metres along, how far to its right and the way there; None out of reach"""
        best = None
        ci, cj, k = int(p[0] // size), int(p[1] // size), int(reach // size) + 1
        for a in range(ci - k, ci + k + 1):
            for b in range(cj - k, cj + k + 1):
                for i in self.cells.get((a, b), ()):
                    if self.d[i + 1] < lo or self.d[i] > hi:
                        continue
                    (ax, ay), (bx, by) = self.p[i], self.p[(i + 1) % len(self.p)]
                    ux, uy, length = bx - ax, by - ay, math.dist((ax, ay), (bx, by))
                    if not length:
                        continue
                    f = min(1, max(0, ((p[0] - ax) * ux + (p[1] - ay) * uy) / length**2))
                    x, y = p[0] - ax - ux * f, p[1] - ay - uy * f
                    d = math.hypot(x, y)
                    if d <= reach and (best is None or d < best[0]):
                        way = ux / length, uy / length
                        best = (d, self.d[i] + length * f, x * way[1] - y * way[0], way)
        return best


class Road:
    """what a route says of its road: its width, marks, shoulders and other half at any metre of it"""

    def __init__(self, m, rid):
        self.m, self.rid, self.r = m, rid, m.routes[rid]
        self.line = Line([m.xy(p) for p in self.r["pts"]])
        self.narrow = [(self.metres(a), self.metres(b), w, n) for a, b, w, n in m.get(rid, "narrow") or []]
        self.other = []
        look = {}
        for row in m.get(rid, "other") or []:
            at, gap, wide, new, up = [*row, None, None, None][:5]
            look = {**look, **(new or {})}
            self.other.append((self.metres(at), gap, wide, look, up or 0))

    def metres(self, number):
        return self.line.metres(number)

    def width(self, s):
        """the road's width and lanes there"""
        for a, b, w, n in self.narrow:
            if a <= s <= b:
                return w, n
        return self.r["width"], self.r["lanes"]

    def half(self, s):
        """the other half there: its gap, its width, its look and how high over the route's; None where there is none"""
        k = next((k for k in range(len(self.other) - 1, -1, -1) if self.other[k][0] <= s), None)
        if k is None or self.other[k][1] is None:
            return None
        at, gap, w, look, up = self.other[k]
        nxt = self.other[k + 1] if k + 1 < len(self.other) else None
        if nxt and nxt[1] is not None and nxt[0] > at:
            f = (s - at) / (nxt[0] - at)
            gap, w, up = gap + (nxt[1] - gap) * f, w + (nxt[2] - w) * f, up + (nxt[4] - up) * f
        return gap, w, look, up

    def rows(self, key, a, b):
        """a list's rows in force from a to b: (metres, the row's own values), the first at a"""
        rows = [(self.metres(r[0]), r[1:]) for r in self.m.get(self.rid, key) or []]
        before = [v for at, v in rows if at <= a]
        return ([(a, before[-1])] if before else []) + [(at, v) for at, v in rows if a < at < b]


def told_at(road, p):
    """where a place lies by a road: on its first pass where it is ridden out and back, which alone tells its look"""
    near = road.line.near(p)
    before = near and road.line.near(p, hi=near[1] - STRETCH_M)
    return before if before and before[0] <= SAME_LINE_M else near


def runs(taker, giver, given=()):
    """the stretches of the taker on the giver's street: (kind, from, to, the giver's metres at each end); not those
    another has given it"""
    found, s = [], 0.0
    while s < taker.line.length:
        p, way = taker.line.at(s)
        near = None if any(w.a <= s <= w.b for w in given) else told_at(giver, p)
        kind, drift = None, 0.0
        if near:
            _, at, off, theirs = near
            along = way[0] * theirs[0] + way[1] * theirs[1]
            if abs(off) <= SAME_LINE_M and abs(along) > 0.9:
                kind, drift = "own" if along > 0 else "back", off
            elif along < -0.9 and off < 0 and (half := giver.half(at)):
                edge = giver.width(at)[0] / 2 + half[0]
                if edge - HALF_SLACK_M <= -off <= edge + half[1] + HALF_SLACK_M:
                    kind, drift = "half", -off - edge - half[1] / 2
        if kind:
            last = found[-1] if found else None
            if last and last[0] == kind and s - last[2] <= GAP_M and abs(at - last[4]) <= 2 * GAP_M:
                last[2], last[4] = s, at
            else:
                found.append([kind, s, s, at, at, []])
            found[-1][5].append((s, at, drift))
        s += STEP_M
    return [on_the_road(*r) for r in found if r[2] - r[1] >= STRETCH_M]


def on_the_road(kind, a, b, ga, gb, steps):
    """a stretch without its ends where the taker drifts off the giver's middle: the ramp Granfondo's big lap leaves the
    ring road by was drawn as the ring road for 70 m on"""
    kept = [(s, at) for s, at, drift in steps if abs(drift) <= DRIFT_M]
    return [kind, kept[0][0], kept[-1][0], kept[0][1], kept[-1][1]] if kept else [kind, a, b, ga, gb]


class Way:
    """a shared stretch: from the giver's metres to the taker's"""

    def __init__(self, taker, giver, run):
        self.kind, self.a, self.b, ga, gb = run
        self.end = self.b  # as far as the giver goes, where the taker's own turn is a little farther (give)
        self.lo, self.hi = min(ga, gb), max(ga, gb)
        self.taker, self.giver, self.turned = taker, giver, self.kind != "own"

    def over(self, s):
        """the taker's metres abreast of the giver's s"""
        off = 0.0
        if self.kind == "half" and (half := self.giver.half(s)):
            off = -(self.giver.width(s)[0] / 2 + half[0] + half[1] / 2)
        near = self.taker.line.near(self.giver.line.at(s, off)[0], self.a, self.b)
        return min(max(near[1], self.a), self.b) if near else None

    def spans(self, rows):
        """the giver's rows from lo to hi as the taker's, in its order: (from, to, value)"""
        ends = [at for at, _ in rows[1:]] + [self.hi]
        out = []
        for (at, v), end in zip(rows, ends, strict=True):
            a, b = self.over(max(at, self.lo)), self.over(min(end, self.hi))
            if a is not None and b is not None and abs(b - a) > 1:
                out.append((min(a, b), max(a, b), v))
        out.sort(key=lambda x: x[0])
        if out:  # whole, from one end to the other
            out[0], out[-1] = (self.a, *out[0][1:]), (out[-1][0], self.b, out[-1][2])
        return out

    def stretch(self, item):
        """an edge's or a planting's place on the taker, None where it is not on this stretch"""
        a, b = (max(self.lo, min(self.hi, self.giver.metres(item[k]))) for k in ("from", "to"))
        if b - a < 2:
            return None
        a, b = self.over(a), self.over(b)
        if a is None or b is None or abs(b - a) < 2:
            return None
        number = self.taker.line.number
        return {"from": number(min(a, b)), "to": number(max(a, b))}


def spans_of(road, key, plain):
    """a list of rows as what holds from where to where, all along the route: plain where it says nothing"""
    rows = [(road.metres(r[0]), tuple(r[1:])) for r in road.m.get(road.rid, key) or []]
    if not rows or rows[0][0] > 0:
        rows.insert(0, (0.0, plain))
    ends = [at for at, _ in rows[1:]] + [road.line.length]
    return [(a, b, v) for (a, v), b in zip(rows, ends, strict=True) if b - a > 0.05]


def outside(spans, ways):
    """what of the spans lies on none of the ways"""
    for w in ways:
        left = []
        for a, b, v in spans:
            left += [(x, y, v) for x, y in ((a, min(b, w.a)), (max(a, w.b), b)) if y - x > 1.5]
        spans = left
    return spans


def together(spans):
    """in order, those of one value that meet as one"""
    out = []
    for a, b, v in sorted(spans, key=lambda x: x[0]):
        if out and out[-1][2] == v and a - out[-1][1] < 2:
            out[-1] = (out[-1][0], b, v)
        else:
            out.append((a, b, v))
    return out


def rows_of(road, spans):
    return [[road.line.number(a), *v] for a, _, v in together(spans)]


def giver_spans(way, what):
    """what the giver says of its road over a stretch, by its own metres: what(s) at every place it changes"""
    g, m = way.giver, way.giver.m
    cuts = {way.lo, way.hi, *(x for a, b, _, _ in g.narrow for x in (a, b)), *(o[0] for o in g.other)}
    cuts |= {g.metres(r[0]) for key in ("marks", "sides") for r in m.get(g.rid, key) or []}
    cuts = sorted(c for c in cuts if way.lo <= c <= way.hi)
    return [(a, b, what((a + b) / 2)) for a, b in itertools.pairwise(cuts) if b - a > 0.05]


def in_force(road, key, s):
    rows = [r[1:] for r in road.m.get(road.rid, key) or [] if road.metres(r[0]) <= s]
    return rows[-1] if rows else None


def look_at(way, s):
    """the shared road at the giver's metre s as its rider sees it: (marks, (width, lanes), shoulders)"""
    g = way.giver
    half = g.half(s)
    if way.kind == "half":
        gap, w, look, _ = half
        marks = {"lanes": look["lanes"], "oneway": True, **{k: look[k] for k in ("edge", "road") if k in look}}
        if look.get("strip"):
            marks["strip"] = look["strip"]
        return marks, (round(w * 2) / 2, look["lanes"]), (round(gap * 2) / 4, look.get("by", 0), look.get("c"))
    (w, lanes), marks = g.width(s), in_force(g, "marks", s)[0]
    marks = {**({"oneway": True} if g.r.get("oneway") else {}), **marks, "lanes": marks.get("lanes", lanes)}
    left, right, *median = in_force(g, "sides", s)  # its left one's own colour, where the giver rides both halves
    if way.kind == "back":
        left, right, median = right, left, []
    elif half and way.both:  # the taker rides the other half too: each lays the median up to its middle
        return marks, (w, lanes), (round(half[0] * 2) / 4, right, half[2].get("c"))
    return marks, (w, lanes), (left, right, *median)


def looks_given(ways):
    """the shared road's marks, widths and shoulders, each as the taker's spans"""
    marks, widths, sides = [], [], []
    for w in ways:
        for a, b, (mark, wide, side) in giver_spans(w, lambda s, w=w: look_at(w, s)):
            x, y = w.over(a), w.over(b)
            if x is None or y is None or abs(y - x) < SHORT_M:
                continue
            x, y = min(x, y), max(x, y)
            widths.append((x, y, wide))
            if not w.again:
                marks.append((x, y, (mark,)))
                sides.append((x, y, tuple(v for v in side if v is not None)))
    return marks, widths, sides


def take_road(taker, ways, whole, given):
    """the giver's marks, widths, shoulders and, for a taker that rides one half of it, the other half"""
    m, rid, r = taker.m, taker.rid, taker.r
    town = r["scenery"] not in ("gorge", "steppe")
    marks, widths, sides = (stretched(spans, ways) for spans in looks_given(ways))
    # the rest of the taker's road as it was: its own narrow stretches, marked for their lanes
    own = [(a, b, (w, n)) for a, b, w, n in taker.narrow]
    kept = outside(own, ways)
    road = next((v[0]["road"] for _, _, v in marks if "road" in v[0]), None) if whole else None
    plain = {"road": road, "edge": None} if road else {}
    rest = outside(spans_of(taker, "marks", (plain,)), ways)
    if not m.get(rid, "marks"):
        for a, b, (_, n) in kept:
            rest = outside(rest, [Span(a, b)]) + ([(a, b, ({"lanes": n, **plain},))] if n > 1 else [(a, b, (plain,))])
    m.set(rid, "marks", rows_of(taker, marks + rest))
    base = (r["width"], r["lanes"])
    rows = [(a, b, v) for a, b, v in together(widths + kept) if v != base]
    mine = outside(kept, given)
    m.set(rid, "narrow", [[whole_number(taker, a, mine), whole_number(taker, b, mine), *v] for a, b, v in rows])
    m.set(rid, "sides", rows_of(taker, sides + outside(spans_of(taker, "sides", (5, 5) if town else (2.5, 2.5)), ways)))
    halves = [row for w in ways if w.kind == "own" and not w.both for row in half_given(w)]
    if any(gap is not None for _, gap, *_ in halves):  # and its own rows elsewhere, as they were
        elsewhere = [o for o in taker.other if not any(w.a - 1 <= o[0] <= w.b + 1 for w in ways)]
        m.set(rid, "other", half_rows(taker, sorted(halves + elsewhere, key=lambda o: o[0])))


def on_the_line(w):
    """from where to where on a stretch the taker is on the giver's line, and between its own roads going on ahead
    (roads_ahead.py): they draw both halves past where they take over, and the other half would bend with the taker's
    way onto its road and off it"""
    off = lambda s: abs(w.giver.line.near(w.taker.line.at(s)[0])[2])  # noqa: E731
    on = [s for s in range(math.ceil(w.a), int(w.b) + 1) if off(s) <= ON_LINE_M]
    first, last = (on[0], on[-1]) if on else (w.a, w.b)
    for v in w.taker.m.get(w.taker.rid, "roads") or []:
        line = v.get("ahead") and Line([w.taker.m.xy(p) for p in v["pts"]], loop=False)
        near = line and w.taker.line.near(line.p[0], w.a, w.b, reach=ON_LINE_M)
        if near:
            along = sum(a * b for a, b in zip(near[3], line.at(1)[1], strict=True))
            first, last = (first, near[1] + LEAD_M) if along > 0 else (near[1] - LEAD_M, last)
    return first, last


def half_given(w):
    """the other half of the giver's road over a stretch, at the taker's metres"""
    g, out = w.giver, []
    first, last = on_the_line(w)
    for k, (at, *half) in enumerate(g.other):
        nxt = g.other[k + 1][0] if k + 1 < len(g.other) else g.line.length
        if nxt <= w.lo or at >= w.hi:
            continue
        # its first row, as it is where the stretch begins
        row = half if at >= w.lo else g.half(w.lo) or (None, None, {}, 0)
        out.append((max(w.over(max(at, w.lo)), first), *row))
    return [*(o for o in out if o[0] < last - 1), (last if w.b - last > 1 else w.b, None, None, None, 0)]


def take_far_half(taker, ways):
    """a dual road two routes ride a half each: the other half of the taker's looks as the giver's own"""
    m, rows = taker.m, []
    for w in ways:
        g = w.giver

        def there(s, g=g):  # the giver's metre abreast of the taker's
            gap, wide = taker.half(s)[:2]
            near = g.line.near(taker.line.at(s, -(taker.width(s)[0] / 2 + gap + wide / 2))[0])
            return near[1]

        cuts = [w.a, *(o[0] for o in taker.other if w.a + 1 < o[0] < w.b - 1)]
        for _, b, _ in giver_spans(w, lambda s: s):
            c = w.over(b)
            if c is not None and c < w.b - 1 and all(abs(c - x) > SHORT_M for x in cuts):
                cuts.append(c)
        for s in sorted(cuts):
            if not taker.half(s + 0.5):
                rows.append((s, None, None, {}, 0))
                continue
            at = there(s + 0.5)
            (wide, lanes), marks = g.width(at), in_force(g, "marks", at)[0]
            look = {"lanes": marks.get("lanes", lanes), "edge": marks.get("edge"), "road": marks.get("road")}
            look["strip"] = marks.get("strip", 0 if any("strip" in x[1] for x in g.m.get(g.rid, "marks")) else None)
            look |= {"c": (g.half(at) or (0, 0, {}))[2].get("c"), "by": in_force(g, "sides", at)[1]}
            mine = taker.half(s) or taker.half(s + 0.5)
            rows.append((s, mine[0], wide, {k: v for k, v in look.items() if v is not None or k == "edge"}, mine[3]))
    # its rows elsewhere, each with its whole look; then what of a look is new from row to row
    kept = [o for o in taker.other if not any(w.a - 1 <= o[0] < w.b - 1 for w in ways)]
    after = [(w.b, *half) for w in ways if (half := taker.half(w.b)) and not any(abs(o[0] - w.b) < 1 for o in kept)]
    m.set(taker.rid, "other", half_rows(taker, sorted(rows + kept + after, key=lambda x: x[0])))
    taker.other = Road(m, taker.rid).other


def half_rows(road, halves):
    """the other half's rows, a look's keys only where they change"""
    out, last = [], {}
    for at, gap, wide, look, up in halves:
        if gap is None:
            out.append([road.line.number(at), None])
            continue
        new = {k: v for k, v in look.items() if last.get(k, ...) != v}
        last = {**last, **new}
        more = [new or None, round(up, 2)] if up else [new] if new else []
        out.append([road.line.number(at), round(gap, 2), round(wide, 2), *more])
    return out


class Span:
    def __init__(self, a, b):
        self.a, self.b = a, b


def stretched(spans, ways):
    """each stretch's spans from end to end with no break between them, the giver's turns off it left out"""
    out = []
    for w in ways:
        mine = sorted((s for s in spans if w.a - 1 <= s[0] and s[1] <= w.b + 1), key=lambda x: x[0])
        while len(mine) > 1 and mine[0][1] - w.a < TURN_M:
            mine.pop(0)
        while len(mine) > 1 and w.end - mine[-1][0] < TURN_M:
            mine.pop()
        for k, (_, _, v) in enumerate(mine):
            out.append((w.a if k == 0 else mine[k][0], w.b if k + 1 == len(mine) else mine[k + 1][0], v))
    return out


def whole_number(road, s, mine):
    """a point's number: whole for a stretch of the taker's own, as it was"""
    n = road.line.number(s)
    return round(n) if any(abs(s - x) < 0.5 for a, b, _ in mine for x in (a, b)) else n


def far_side(e):
    """whether an edge or a planting stands by the giver's other half rather than by its own"""
    return e.get("side") == -1 and (e.get("past") or e.get("off", 0) < 0)


def edge_as_taken(e, w):
    """a giver's edge as the taker has it on a stretch, None where it is another stretch's"""
    e = {k: v for k, v in e.items() if k not in ("from", "to")}
    if w.kind == "back":
        return None if far_side(e) else {**e, "side": -e["side"]}
    if w.kind == "own":
        return None if far_side(e) and w.both else e
    past = e.pop("past", False)
    if w.exchange:  # each rides its own half and describes that: the giver's right is past the taker's other half
        if past or (e.get("off", 0) < 0 and e["side"] < 0):
            return None
        return {**e, "side": -1, "past": True} if e["side"] > 0 else {**e, "off": -e["off"]}
    if past:
        return {**e, "side": 1}
    return {**e, "off": -e["off"]} if e["side"] < 0 and e["off"] < 0 else None


def plants_as_taken(p, w):
    """a giver's planting as the taker has it: [(side or "median", grow), ...]"""
    side = p.get("side")
    if p.get("median"):
        return [] if w.kind == "half" and not w.exchange else [("median", p["grow"])]
    if w.kind == "back":
        return [(-side if side else None, p["grow"])]
    if w.kind == "half":
        mine = side in (None, 1) if w.exchange else side in (None, -1)
        return [(-1 if w.exchange else 1, p["grow"])] if mine else []
    return [(side if not w.both else 1, p["grow"])] if not w.both or side in (None, 1) else []


def cut_out(items, ways, road, goes):
    """a taker's edges or plantings without what an earlier look gave it on the shared stretches: goes(item, way) says
    which of them go -- all of it, or its left side alone"""
    out = []
    for e in items:
        if "from" not in e:
            out.append(e)
            continue
        spans = [(road.metres(e["from"]), road.metres(e["to"]), None)]
        kept = []
        for w in ways:
            how = goes(e, w)
            if how is False:
                continue
            for a, b, _ in spans:
                x, y = max(a, w.a), min(b, w.b)
                if how == "left" and y - x > 1.5:
                    kept.append({**e, "from": road.line.number(x), "to": road.line.number(y), "side": 1})
            spans = outside(spans, [w])
        n = road.line.number
        same = len(spans) == 1 and n(spans[0][0]) == e["from"] and n(spans[0][1]) == e["to"]
        out += [e] if same else [{**e, "from": n(a), "to": n(b)} for a, b, _ in spans]
        out += kept
    return out


def past_the_end(taker, w, place):
    """whether what is given to the far half begins where the taker's road has none any more: the shared stretch goes on
    past where the taker turns off it"""
    return w.exchange and not taker.half(taker.metres(place["from"]) + 0.5)


def take_edges(taker, ways):
    """the giver's rails, walls and kerbs by the shared road"""
    m, rid, giver = taker.m, taker.rid, ways[0].giver
    edges = cut_out(m.get(rid, "edges") or [], ways, taker, lambda e, w: not w.exchange or far_side(e))
    for e in m.get(giver.rid, "edges") or []:
        if "from" not in e:
            continue
        for w in ways:
            place, taken = w.stretch(e), edge_as_taken(e, w)
            if place and taken and not (far_side(taken) and past_the_end(taker, w, place)):
                edges.append({"k": taken.pop("k"), "side": taken.pop("side"), **place, **taken})
    m.set(rid, "edges", edges)


def planting_goes(p, w):
    """whether a planting an earlier look gave goes from a shared stretch (cut_out)"""
    if not w.exchange or p.get("side") == -1:
        return True
    return False if p.get("side") == 1 or p.get("median") else "left"


def take_plants(taker, ways):
    """the giver's plantings by the shared road"""
    m, rid, giver = taker.m, taker.rid, ways[0].giver
    plants = cut_out(m.get(rid, "plants") or [], ways, taker, planting_goes)
    for p in m.get(giver.rid, "plants") or []:
        for w in ways:
            place = w.stretch(p)
            for side, grow in plants_as_taken(p, w) if place else []:
                if side == -1 and past_the_end(taker, w, place):
                    continue
                where = {"median": True} if side == "median" else {"side": side} if side else {}
                new = {**place, **where, "grow": grow}
                if not (side == "median" and w.exchange and any(same_planting(taker, new, q) for q in plants)):
                    plants.append(new)
    m.set(rid, "plants", plants)


def same_planting(road, new, own):
    """whether the route's own median is planted so there already: most of the new planting lies on it, in metres -- a
    line's points are 20 m apart on one route and 500 on another"""
    if not own.get("median") or new["grow"] != own["grow"]:
        return False
    (a, b), (x, y) = ((road.metres(p["from"]), road.metres(p["to"])) for p in (new, own))
    return min(b, y) - max(a, x) > 0.9 * (b - a)


def lamps_of(road):
    """a route's street lamps as spans"""
    points = {p["id"]: p["m"] for p in road.r.get("points", []) if p.get("way") != "back"}
    out, at = [], 0.0
    for row in road.m.get(road.rid, "lit") or []:
        to = row.get("to", road.line.length)
        end = points.get(to, 0) if isinstance(to, str) else to
        if end > at:
            out.append((at, end, {k: v for k, v in row.items() if k != "to"}))
            at = end
    return out


def take_lamps(taker, ways):
    """where the street lamps stand (js/maps.js "lit")"""
    m, rid = taker.m, taker.rid
    mine = outside(lamps_of(taker), ways)
    for w in ways:
        if w.exchange:
            return
        if w.kind == "half":  # its own half's lamps are not the giver's to tell: as they stood, on its right
            mine += [(max(a, w.a), min(b, w.b), v) for a, b, v in lamps_of(taker) if min(b, w.b) - max(a, w.a) > 1]
            continue
        for a, b, v in lamps_of(w.giver):
            x, y = max(a, w.lo), min(b, w.hi)
            if y - x > 1:
                x, y = sorted((w.over(x), w.over(y)))
                mine.append((x, y, v if w.kind == "own" or "side" not in v else {**v, "side": -v["side"]}))
    rows = together([(a, b, v) for a, b, v in stretched_over(mine, taker.line.length)])
    m.set(rid, "lit", [{**({"to": round(b)} if k + 1 < len(rows) else {}), **v} for k, (_, b, v) in enumerate(rows)])


def stretched_over(spans, length):
    """spans in order with no break: a gap between two goes to the one before"""
    spans = sorted(spans, key=lambda x: x[0])
    return [(a, spans[k + 1][0] if k + 1 < len(spans) else length, v) for k, (a, _, v) in enumerate(spans)]


def take_tunnels(taker, ways):
    """a cutting's roofs where the giver's are, where the taker goes down there too (js/maps.js "tunnels"): down to them
    and up again as its own points go"""
    m, rid = taker.m, taker.rid
    mine = list(m.get(rid, "tunnels") or [])
    for w in ways:
        number = lambda n, w=w: taker.line.number(w.over(w.giver.metres(n)))  # noqa: E731
        for r0, i0, i1, r1, *rest in m.get(w.giver.rid, "tunnels") or []:
            if w.giver.metres(r0) < w.lo or w.giver.metres(r1) > w.hi:
                continue
            roof = sorted(map(number, (i0, i1)))
            same = next((k for k, t in enumerate(mine) if t[0] < roof[1] and t[3] > roof[0]), None)
            if same is not None:
                more = [[sorted(map(number, other)) for other in rest[0]], *rest[1:]] if rest else []
                mine[same] = [mine[same][0], *roof, mine[same][3], *more]
    if mine:
        m.set(rid, "tunnels", mine)


def widen_onward(taker, ways, given):
    """the shared road going on past where the taker turns off it or back on it: as wide as it is there"""
    m, road = taker.m, Road(taker.m, taker.rid)
    for v in m.get(taker.rid, "roads") or []:
        s = v.get("onward") and road.line.near(m.xy(v["pts"][0]))
        w = next((w for w in ways if s and w.a - 2 * TURN_M <= s[1] <= w.b + 2 * TURN_M), None)
        if w and not any(g.a <= s[1] <= g.b for g in given):
            v["w"], v["lanes"] = road.width(min(max(s[1], w.a + 1), w.b - 1))


def take_land(taker, ways, whole, given):
    """the ground's colours by the shared road, and by a taker that rides the giver's street alone its tones too"""
    m, rid, giver = taker.m, taker.rid, ways[0].giver
    theirs, mine = m.get(giver.rid, "land"), m.get(rid, "land")
    spans = []
    for w in ways:
        by = [(b[0], tuple(b[1:])) for b in theirs["by"]]
        ends = [b[0] for b in theirs["by"][1:]] + [giver.line.length]
        for (at, v), end in zip(by, ends, strict=True):
            x, y = max(at, w.lo), min(end, w.hi)
            if y - x > 1:
                spans.append((*sorted((w.over(x), w.over(y))), v))
    spans = stretched(spans, ways)
    if whole:
        spans = [(0.0 if k == 0 else a, b, v) for k, (a, b, v) in enumerate(spans)]
    else:  # elsewhere its own colours, or its map's: those it has there but for what another route gave are old
        at = [(b[0], tuple(b[1:])) for b in (mine or {}).get("by", [[0, None]])]
        ends = [a for a, _ in at[1:]] + [taker.line.length]
        had = outside([(a, b, v) for (a, v), b in zip(at, ends, strict=True)], ways)
        if "tones" not in (mine or {}):
            had = [(max(a, g.a), min(b, g.b), v) for g in given for a, b, v in had if min(b, g.b) - max(a, g.a) > 1.5]
            had += outside([(0.0, taker.line.length, (None,))], [*ways, *given])
        spans += had
    land = {**({"tones": theirs["tones"]} if whole else {k: v for k, v in (mine or {}).items() if k != "by"})}
    m.set(rid, "land", {**land, "by": [[round(a), *v] for a, _, v in together(spans)]})
    for key in ("parapet", "concrete", "kerb"):
        if m.get(giver.rid, key) is not None and (whole or m.get(rid, key) is None):
            m.set(rid, key, m.get(giver.rid, key))


class Near:
    """whether a place lies near any of many"""

    def __init__(self, places, size=40):
        self.size, self.cells = size, {}
        for p in places:
            self.cells.setdefault((int(p[0] // size), int(p[1] // size)), []).append(p)

    def far(self, p, reach):
        k, best = int(reach // self.size) + 1, math.inf
        ci, cj = int(p[0] // self.size), int(p[1] // self.size)
        for a in range(ci - k, ci + k + 1):
            for b in range(cj - k, cj + k + 1):
                for q in self.cells.get((a, b), ()):
                    best = min(best, math.dist(p, q))
        return best


def sampled(q, step=8, ring=False):
    q = q + q[:1] if ring else q
    out = []
    for a, b in itertools.pairwise(q):
        n = max(1, int(math.dist(a, b) // step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    return out + q[-1:]


def places_shared(taker, giver, ways, own):
    """places along the shared road, and along a road going on past a turn off it that the other rides or has too"""
    places = [taker.line.at(w.a + k * 20)[0] for w in ways for k in range(int((w.b - w.a) / 20) + 1)]
    ahead = {r.rid: road_ahead(r) for r in (taker, giver)}
    for r, other in ((taker, giver), (giver, taker)):
        seen = own[other.rid].both, Near(ahead[other.rid])
        places += [p for p in ahead[r.rid] if any(road.far(p, SAME_ROAD_M) <= SAME_ROAD_M for road in seen)]
    return Near(places, 120)


def share_round(taker, ways):
    """what stands round the shared road put together from both routes, the giver's where both have it"""
    m = taker.m
    taker, giver = Road(m, taker.rid), Road(m, ways[0].giver.rid)  # as they are by now
    roads = [taker, giver]
    own = {r.rid: OwnRoad(r) for r in roads}
    shared = places_shared(taker, giver, ways, own)
    by_road = lambda q: any(shared.far(p, ROUND_M) <= ROUND_M for p in q)  # noqa: E731

    def split(rid, key, places):
        """a list's things by the shared road and the rest of it"""
        near, rest = [], []
        for v in m.get(rid, key) or []:
            (near if by_road(places(v)) else rest).append(v)
        return near, rest

    def put(key, together_, places, own=None):
        parts = [split(r.rid, key, places) for r in roads]
        if not parts[0][0] and not parts[1][0]:
            return
        both = sorted(together_(parts[0][0], parts[1][0]), key=dump)
        for r, (_, rest) in zip(roads, parts, strict=True):
            m.set(r.rid, key, rest + [v for v in both if not own or not own[r.rid].has(places(v))])

    line = lambda v: sampled([m.xy(p) for p in v.get("pts") or v["area"]], ring="pts" not in v)  # noqa: E731
    put("buildings", lambda mine, theirs: houses(m, mine, theirs), lambda b: [middle(m, b)])
    streets(m, roads, by_road, line, own)
    for key in ("over", "under"):  # but the route's own road, a bridge or a tunnel for the other
        put(key, lambda mine, theirs: ways_of_both(mine, theirs, line), line, own)
    for key in ("lines", "water"):
        put(key, lambda mine, theirs: ways_of_both(mine, theirs, line), line)
    trees(m, roads, by_road)
    # traffic lights hang over the road they are on: over the other's where it is the same
    lights = {r.rid: m.get(r.rid, "signals") or [] for r in roads}
    for r, o in ((taker, giver), (giver, taker)):
        have = Near([m.xy(p) for p in lights[r.rid]])
        new = [p for p in lights[o.rid] if have.far(m.xy(p), 15) > 15 and (n := r.line.near(m.xy(p))) and n[0] <= 15]
        if new:
            m.set(r.rid, "signals", lights[r.rid] + new)


def middle(m, b):
    q = [m.xy(p) for p in b["pts"]]
    return sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q)


def area(q):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1], strict=True))) / 2


def houses(m, mine, theirs):
    """the houses of both: one both have as the giver has it"""
    at = [(middle(m, b), area([m.xy(p) for p in b["pts"]])) for b in theirs]
    near = {}
    for k, (c, _) in enumerate(at):
        near.setdefault((int(c[0] // 20), int(c[1] // 20)), []).append(k)

    def known(b):
        c, a = middle(m, b), area([m.xy(p) for p in b["pts"]])
        i, j = int(c[0] // 20), int(c[1] // 20)
        return any(
            math.dist(at[k][0], c) < SAME_HOUSE_M and 0.6 < (a + 1) / (at[k][1] + 1) < 1.7
            for x in range(i - 1, i + 2)
            for y in range(j - 1, j + 2)
            for k in near.get((x, y), ())
        )

    return theirs + [b for b in mine if not known(b)]


class OwnRoad:
    """a route's own road, both halves of it: what runs along it is no street of its surroundings"""

    def __init__(self, road):
        self.line, halves, s = road.line, [], 0.0
        while s < road.line.length:
            if half := road.half(s):
                edge = road.width(s)[0] / 2 + half[0]
                halves += [road.line.at(s, -edge - half[1] * f)[0] for f in (0.2, 0.8)]
            s += 6
        self.half = Near(halves)
        self.both = Near([road.line.at(k * 6)[0] for k in range(int(road.line.length / 6) + 1)] + halves)

    def has(self, q, other_half=False):
        """whether a line runs along it (or its other half alone), and most of it that way: one across both its halves
        lies on them too"""
        if not runs_along(q, self.half if other_half else self.both):
            return False
        along = total = 0.0
        for a, b in itertools.pairwise(q):
            length, near = math.dist(a, b), self.line.near(a)
            total += length
            if near and abs((b[0] - a[0]) * near[3][0] + (b[1] - a[1]) * near[3][1]) > 0.9 * length:
                along += length
        return along > total / 2


def road_ahead(road):
    """places on the route's road where it goes on past a turn off it, SEEN_M of it (roads_ahead.py)"""
    m = road.m
    lines = [[m.xy(p) for p in v["pts"]] for v in m.get(road.rid, "roads") or [] if v.get("ahead")]
    return [p for q in lines for p in sampled(q)[: SEEN_M // 8]]


def covered(q, near, reach=SAME_ROAD_M):
    return sum(near.far(p, reach) <= reach for p in q) / len(q)


def runs_along(q, road):
    """on a road for ALONG_M or more, and for half its length: a street that crosses it or joins it is not"""
    share = covered(q, road, 5)
    return share >= 0.5 and share * sum(math.dist(a, b) for a, b in itertools.pairwise(q)) > ALONG_M


def ways_of_both(mine, theirs, line):
    """lines of both: the giver's, and the taker's that none of the giver's runs along"""
    out = list(theirs)
    near = Near([p for v in theirs for p in line(v)])
    out += [v for v in mine if covered(line(v), near) < 0.7]
    return out


def streets(m, roads, by_road, line, own):
    """the streets of both by the shared road: each whole; the longer of two that are one; none along a route's own, nor
    one of its own list along the other half it has been given"""
    lists = []
    for r in roads:
        near, rest = [], []
        for v in m.get(r.rid, "roads") or []:
            (near if not v.get("onward") and by_road(line(v)) else rest).append(v)
        lists.append((near, rest))
    both = list(lists[1][0])
    for v in lists[0][0]:
        if v in both:
            continue
        q = line(v)
        if covered(q, Near([p for u in both for p in line(u)])) >= 0.7:
            continue
        near = Near(q)
        both = [u for u in both if covered(line(u), near) < 0.7] + [v]
    both.sort(key=dump)

    for r, (near, rest) in zip(roads, lists, strict=True):
        kept = Near([p for v in rest if v.get("onward") for p in line(v)])
        its = [v for v in both if not own[r.rid].has(line(v), other_half=v in near)]
        m.set(r.rid, "roads", rest + [v for v in its if v in near or not runs_along(line(v), kept)])


def trees(m, roads, by_road):
    """rows, woods and single trees of both by the shared road"""
    all_ = [m.get(r.rid, "trees") or {} for r in roads]
    kinds = [k for k in (*all_[1], *all_[0]) if k != "pts"]
    kinds = list(dict.fromkeys(kinds))
    of = lambda ring: [m.xy(p) for p in ring]  # noqa: E731
    split = []
    for t in all_:
        near = {k: [w for w in t.get(k, []) if by_road(of(w))] for k in kinds}
        split.append((near, {k: [w for w in t.get(k, []) if not by_road(of(w))] for k in kinds}))
    rings = Near([middle(m, {"pts": w}) for k in kinds if k != "rows" for w in split[1][0][k]])
    rows = Near([p for w in split[1][0].get("rows", []) for p in sampled(of(w))])
    both = {}
    for k in kinds:
        new = [
            w
            for w in split[0][0][k]
            if (covered(sampled(of(w)), rows, 5) < 0.7 if k == "rows" else rings.far(middle(m, {"pts": w}), 9) > 9)
        ]
        both[k] = sorted(split[1][0][k] + new, key=dump)
    points = sorted({tuple(p) for t in all_ for p in t.get("pts", []) if by_road([m.xy(p)])})
    for r, t, (_, rest) in zip(roads, all_, split, strict=True):
        out = {k: rest[k] + both[k] for k in kinds if rest[k] or both[k]}
        out["pts"] = [p for p in t.get("pts", []) if not by_road([m.xy(p)])] + [list(p) for p in points]
        m.set(r.rid, "trees", out)


def abreast(v, g):
    """a road going on past a turn by the giver's: [(metres of it, the giver's metre), ...] as far as it runs along,
    whether it goes the giver's way, and whether it is its other half; None where it is neither half"""
    line, out, said = Line([g.m.xy(p) for p in v["pts"]], loop=False), [], None
    for s in range(0, int(min(line.length, SEEN_M)), STEP_M):
        p, way = line.at(s)
        _, there, off, theirs = g.line.near(p) or (0, 0, math.inf, way)
        along, half = way[0] * theirs[0] + way[1] * theirs[1], g.half(there)
        far = half is not None and abs(g.width(there)[0] / 2 + half[0] + half[1] / 2 + off) <= HALF_SLACK_M
        said = said or (along > 0, far)
        if abs(along) < 0.9 or not (far or abs(off) <= SAME_LINE_M) or said != (along > 0, far):
            break
        out.append((s, there))
    return (out, *said) if len(out) * STEP_M > min(line.length, SEEN_M) / 2 else None


def plants_ahead(p, half, far, outer):
    """a giver's planting as a road going on along its road has it: [(side, grow), ...]"""
    grow = [row for row in p["grow"] if row[2] <= BESIDE_M]
    if p.get("median"):  # off the median's middle, by its own half alone
        gap = half[0] / 2 if half else 0
        grow = [[k, n, round(gap + a, 2), round(gap + b, 2), *more] for k, n, a, b, *more in grow]
        return [(-outer, grow)] if grow and half and not far else []
    mine = (-1,) if far else (1,) if half else (1, -1)
    return [(outer * k * mine[0], grow) for k in mine if grow and p.get("side") in (None, k)]


def as_ridden(v, g):
    """how a road going on past a turn looks where the giver rides it, or has it as its other half; None elsewhere"""
    found = abreast(v, g)
    if not found:
        return None
    m, (at, same, far) = g.m, found
    half = g.half(at[1][1])
    outer = 1 if same != far else -1  # the side of it away from the other half: a half's own right
    stood, grown, lit = [], [], []

    def place(a, b):
        on = [s for s, there in at if a <= there <= b]
        return {"from": on[0], "to": on[-1]} if len(on) > 1 else None

    for e in m.get(g.rid, "edges") or []:
        where = place(g.metres(e["from"]), g.metres(e["to"])) if "from" in e else None
        if where and far_side(e) == far and e.get("h") != "rim" and e["k"] != "cut":
            side = outer if e["side"] == 1 or e.get("past") else -outer
            rest = {k: w for k, w in e.items() if k not in ("k", "side", "from", "to", "off", "past")}
            stood.append({"k": e["k"], "side": side, **where, "off": abs(e.get("off", 0)), **rest})
    for p in m.get(g.rid, "plants") or []:
        where = place(g.metres(p["from"]), g.metres(p["to"]))
        grown += [{**where, "side": side, "grow": grow} for side, grow in plants_ahead(p, half, far, outer) if where]
    for a, b, row in lamps_of(g):
        where = place(a, b)
        if where and "every" in row and not (far and "side" in row):  # those of one side stand by its own half
            side = outer * row["side"] if "side" in row else outer if half else None
            lit.append(lamps_ahead(row, side, **where))
    width, lanes = (half[1], half[2]["lanes"]) if far else g.width(at[1][1])
    look = {"median": half and half[2].get("c"), "edges": stood, "plants": grown, "lit": lit}
    return {"w": round(width, 2), "lanes": lanes, **{k: w for k, w in look.items() if w}}


def lamps_ahead(row, side, **where):
    """a stretch of a route's lamps along a road going on past a turn"""
    look = {k: row[k] for k in ("every", "off", "post", "twin") if k in row}
    return {**look, **({"side": side} if side else {}), **where}


def seen_ahead(m, givers):
    """every road going on past a turn (roads_ahead.py): along another route's as that one has it, else lit as its own
    route is by its start"""
    for rid in m.routes:
        road = Road(m, rid)
        for v in m.get(rid, "roads") or []:
            if not v.get("ahead"):
                continue
            look = next((x for g in givers if g != rid and (x := as_ridden(v, Road(m, g)))), None)
            for key in ("median", "edges", "plants", "lit"):
                v.pop(key, None)
            if not look:
                line = Line([m.xy(p) for p in v["pts"]], loop=False)
                _, s, _, way = road.line.near(line.p[0])
                same = 1 if sum(a * b for a, b in zip(way, line.at(1)[1], strict=True)) > 0 else -1
                rows = [row for a, b, row in lamps_of(road) if a <= s <= b and "every" in row]
                end = round(min(line.length, SEEN_M))
                look = {"lit": [lamps_ahead(row, same * row.get("side", 0), to=end) for row in rows[:1]]}
            v.update({k: x for k, x in look.items() if x})


def give(m, taker_id, giver_id, given=()):
    """the giver's look of every street the two ride but for what others have given the taker: the stretches"""
    taker, giver = Road(m, taker_id), Road(m, giver_id)
    found = runs(taker, giver, given)
    if not found:
        raise SystemExit(f"{taker_id} rides no street of {giver_id}")
    ways = [Way(taker, giver, r) for r in found]
    for w, g in itertools.product(ways, given):  # up to the next another gave: found by steps, a gap lay between
        if 0 < g.a - w.b <= STEP_M:
            w.b = g.a
        if 0 < w.a - g.b <= STEP_M:
            w.a = g.b
    if ways[0].a == 0 and taker.line.length - ways[-1].b < 2 * TURN_M:  # round at its start, on the same road
        ways[-1].b = taker.line.length
    both = {w.kind for w in ways} == {"own", "half"}  # the taker rides both halves of the giver's road
    exchange = all(w.kind == "half" and taker.half((w.a + w.b) / 2) for w in ways)  # each its own half
    first = Near([w.taker.line.at(w.a + k * 20)[0] for w in ways[:1] for k in range(int((w.b - w.a) / 20) + 1)])
    for w in ways:
        w.both, w.exchange = both, exchange
        # a road ridden out and back is told of on its first pass alone (js/roadside.js)
        w.again = w is not ways[0] and first.far(taker.line.at((w.a + w.b) / 2)[0], 15) <= 15
    told = [w for w in ways if not w.again]
    whole = sum(w.b - w.a for w in ways) > WHOLE * taker.line.length
    if exchange:  # either says how its own half looks: the taker's far half first, then the giver's
        take_far_half(taker, ways)
        take_edges(taker, ways)
        take_plants(taker, ways)
        back = [Way(giver, Road(m, taker_id), r) for r in runs(giver, taker)]
        for w in back:
            w.both, w.exchange = False, True
        take_far_half(giver, back)
        take_edges(giver, back)
        take_plants(giver, back)
    else:
        take_road(taker, ways, whole, given)
        take_edges(taker, told)
        take_plants(taker, told)
        take_lamps(taker, told)
        take_tunnels(taker, told)
        widen_onward(taker, ways, given)
    take_land(taker, ways, whole, given)
    share_round(taker, ways)
    return ways


def settle(m, pairs):
    """every pair in turn, again and again until nothing changes: what one gives another may be what a third takes"""
    for turn in range(ROUNDS):
        before, given = dump([m.data, m.apart]), {}
        for taker, giver in pairs:
            ways = give(m, taker, giver, given.get(taker, ()))
            given.setdefault(taker, []).extend(ways)
            told = [(w.kind, round(w.a), round(w.b), round(w.lo), round(w.hi)) for w in ways]
            print(turn, taker, "<-", giver, told, file=sys.stderr)
        seen_ahead(m, dict.fromkeys(giver for _, giver in pairs))
        if dump([m.data, m.apart]) == before:
            return
    raise SystemExit(f"still changing after {ROUNDS} rounds")


if __name__ == "__main__":
    the_map = Map(sys.argv[1])
    settle(the_map, SHARED[the_map.path.resolve().parent.name])
    the_map.write()
