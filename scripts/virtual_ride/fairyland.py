"""The kids' map's routes (maps/fairyland; the maintainer's task 5 of 2026-12-06): imaginary loops laid in the empty
steppe of Betpak-Dala, so that a ride's track lands there on Strava, on nobody's road.

    python scripts/virtual_ride/fairyland.py

For each route of SHAPES it lays the loop round its origin through the control points of its outline -- a volcano, a
cat's head, a lily pad, two hemispheres, a heart: each its own, told apart at a glance on the mini-map (the
maintainer: the five loops looked alike, 2026-12-06) -- a closed centripetal Catmull-Rom curve through them pushed a
little left and right of its way, as long as asked, a point every STEP_M metres; its heights are the steppe's own at
its origin (SRTM 30 m through OpenTopoData, at the origin alone) with gentle hills of its own: made up, as the whole
map is. Round it the land rises into hills, ridges and hollows of its own, written as the route's "hills" (the
maintainer: the routes lay on a plain, 2026-12-06) -- made up too, at random from the route's id, so that a rerun lays
the same: none on the road, its tops off it, so that it runs across their slopes; none within reach of a flat biome's
land, 180 m to each side of its road (a savanna, the steppe, a river), nor round a pond or a humpbacked bridge; none
under a sight that stands on the land, and none whose foot runs past the land the page lays round the route. Each
biome's sign is written where the biome begins, on the right of the way, named as the biome is; every other sight with
an "at" ([metres along its route, metres right of the road's middle]) where that puts it. Everything else in the map's
file -- the names, the biomes, what grows and lives in them -- is kept as written. Rerun route_points.py after it: the
signs' points move with them.

Rerun on the same file, it gives the same file byte for byte.
"""

import json
import math
import random
import re
from pathlib import Path
from typing import Any

MAP = (
    Path(__file__).resolve().parents[2]
    / "trainer"
    / "static"
    / "trainer"
    / "virtual-ride"
    / "maps"
    / "fairyland"
    / "map.js"
)
R = 6371000.0  # the page's own Earth (js/track.js proj)
STEP_M = 12.0  # between a route's points: the page draws its curve through them, a sample every 4 m
SIGN_M = 10.0  # a biome's sign this far into it, the first one's past the start line (20 m)
SIGN_OFF_M = 5.5  # and this far beyond the edge of the road's shoulder, 2.5 m of gravel
# the hills: tried at random this many times, this many at most -- and then a few more, a biome left with none tried
# for one (_cover) --, each its mean radius between these metres
HILLS_TRIES, HILLS_MOST, HILL_R_M = 1500, 46, (160.0, 620.0)
HILL_TOP = (0.12, 0.26)  # a hill's height, a share of its mean radius
HILL_TOP_OFF = 0.65  # its top this many of its radii (along each of its axes) off the road at least
HILL_REACH = 2.2  # radii: past this a hill is under 1 % of its height
SLOPE_MOST = 0.42  # the land's fall across the road at most where its biome's hills are whole
RISE_MOST_M = 40.0  # and how far the hills may lift the land under the road off the base round it
FLAT_M = (
    180.0  # a flat biome's land as far to each side of its road: no hill reaches it (300 m left its neighbours flat)
)
BRIDGE_FLAT_M = 90.0  # and a bridge's place as far round it
POND_FLAT_M = 60.0  # and a pond's land as far round its shore
SLOPE_LEAST = 0.06  # a hilly biome's road along a slope this steep somewhere, where its hills are whole (_cover)
LAND_MARGIN_M = 1600.0  # js/world.js: the land laid this far round a route's box, the hills' feet within it


def at(bearing: float, r: float = 1.0) -> tuple[float, float]:
    """A point r from the middle on a bearing, degrees clockwise from north: x east, y north."""
    a = math.radians(bearing)
    return r * math.sin(a), r * math.cos(a)


def heart(n: int = 26) -> list[tuple[float, float]]:
    """A heart's outline, clockwise from its notch: the classic curve's points with its notch and its tip rounded --
    a cusp would be a turn on the spot."""
    out = []
    for i in range(n):
        if i in (1, n - 1):
            continue  # the lobes' sides falling into the notch, as steep as a cusp
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        if i == 0:
            x, y = 0.0, 4.8  # the notch
        if i == n // 2:
            y = -16.2  # the tip
        out.append((x / 16, y / 16))
    return out


# Empty steppe: OpenStreetMap has no road, track or place within the box 71.28-71.85 E, 45.55-45.80 N (its API's map
# call, 2026-12-06), the nearest an unpaved road at 71.15-71.24 E. Base heights: SRTM 30 m at each origin.
# outline: control points about a unit from the middle (x east, y north), clockwise seen from above; start: the one the
# lap starts at; wobble: (k, metres, phase) -- the road pushed right of its way by metres times sin(k laps + phase),
# so that no stretch is ruled straight; hills: (k, metres, phase) -- k hills a lap, sine waves over its length.
SHAPES: dict[str, dict[str, Any]] = {
    "dragon-volcano": {
        "origin": (45.620, 71.400),
        "base": 399,
        "length": 12000,
        # a volcano: its foot, its flanks and its crater's rim, the lap starting on its foot
        # mountains (the maintainer, 2026-12-06): the road a small path along their slopes, cliffs up on one side and
        # the valley down on the other; its own grades as gentle as before
        "land": {"r": (300.0, 650.0), "top": (0.3, 0.55), "slope": 1.0, "rise": 220.0, "most": 30},
        "outline": [
            (0.0, -0.62),
            (-0.5, -0.64),
            (-0.95, -0.6),
            (-0.74, -0.2),
            (-0.5, 0.25),
            (-0.32, 0.62),
            (-0.24, 0.82),
            (-0.1, 0.72),
            (0.1, 0.72),
            (0.24, 0.82),
            (0.32, 0.62),
            (0.5, 0.25),
            (0.74, -0.2),
            (0.95, -0.6),
            (0.5, -0.64),
        ],
        "wobble": [(7, 16, 0.4), (12, 7, 1.3)],
        # the hills of each biome, in its order: 0 none -- flat as such land is --, 1 whole, more for mountains
        "relief": [0.5, 1.0, 1.2, 0.8, 1.2],
        "hills": [(1, 26, -2.4), (2, 10, 0.9), (3, 5, 0.5)],
    },
    "flower-kitties": {
        "origin": (45.620, 71.560),
        "base": 394,
        "length": 11000,
        # a cat's head, from its chin: its cheeks, its ears -- Kitty Town between them
        "outline": [
            (0.0, -1.0),
            (-0.45, -0.92),
            (-0.85, -0.62),
            (-1.08, -0.15),
            (-1.05, 0.35),
            (-0.85, 0.72),
            (-0.72, 1.18),
            (-0.62, 1.42),
            (-0.48, 1.2),
            (-0.32, 0.92),
            (0.0, 0.88),
            (0.32, 0.92),
            (0.48, 1.2),
            (0.62, 1.42),
            (0.72, 1.18),
            (0.85, 0.72),
            (1.05, 0.35),
            (1.08, -0.15),
            (0.85, -0.62),
            (0.45, -0.92),
        ],
        "start": 15,
        "wobble": [(9, 10, 2.1)],
        # gentle rollers: about 2.5 % at most, 58 m a lap -- at first 1.2 %, a flat road (review, 2026-12-06)
        # a summer plain: soft hills, none round the pond
        "relief": [0.8, 0.7, 0.4, 0.8, 0.5, 0.9],
        "hills": [(3, 8, 0.3), (7, 3, 1.7)],
    },
    "thumbelina": {
        "origin": (45.620, 71.720),
        "base": 393,
        "length": 10500,
        # a lily pad, Thumbelina's boat: a round leaf with a notch cut to its middle
        "outline": [
            at(0),
            at(30),
            at(60),
            at(90),
            at(114),
            at(122, 0.64),
            at(128, 0.36),
            at(135, 0.27),
            at(142, 0.36),
            at(148, 0.64),
            at(156),
            at(180),
            at(210),
            at(240),
            at(270),
            at(300),
            at(330),
        ],
        "wobble": [(8, 12, 0.9), (13, 6, 2.2)],
        # none round the pond, nor by the giant pond's shore
        "relief": [0.8, 0.7, 1.0, 0.4, 0.7, 0.8],
        "hills": [(2, 3, 1.0), (4, 1.5, 0.2)],
    },
    "around-the-world": {
        "origin": (45.735, 71.470),
        "base": 409,
        "length": 14000,
        # the world's two halves, joined at their waist
        "outline": [at(b, 1 + 0.42 * math.cos(math.radians(2 * (b - 60)))) for b in range(0, 360, 15)],
        "wobble": [(6, 22, 1.7), (11, 9, 0.2)],
        # the savanna, the tulip fields, the island's beach and the steppe of home flat, as they are
        "relief": [0.0, 0.9, 0.7, 0.0, 0.4, 1.0, 0.8, 0.9, 0.0, 0.8, 0.2, 0.0],
        "hills": [(2, 7, 0.6), (3, 4, 2.4), (6, 1.5, 0.3), (14, 0.8, 0.0)],
    },
    "candy-kingdom": {
        "origin": (45.735, 71.650),
        "base": 416,
        "length": 12500,
        "outline": heart(),
        "start": 3,
        "wobble": [(8, 12, 0.6)],
        # none by the river nor round the lemonade pond; the ice cream mountains higher
        "relief": [0.8, 0.7, 0.0, 0.9, 1.2, 0.8, 0.5, 0.4, 1.6],
        "hills": [(2, 5, 2.0), (4, 3, 0.7), (8, 2.2, 1.1)],
    },
}


def catmull_rom(points: list[tuple[float, float]], per: int = 60) -> list[tuple[float, float]]:
    """A closed centripetal Catmull-Rom curve through the points, `per` samples between each two."""
    n, out = len(points), []
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + k) % n] for k in (-1, 0, 1, 2))

        def knot(t, a, b):
            return t + max(math.dist(a, b), 1e-9) ** 0.5

        t0 = 0.0
        t1 = knot(t0, p0, p1)
        t2 = knot(t1, p1, p2)
        t3 = knot(t2, p2, p3)
        for j in range(per):
            t = t1 + (t2 - t1) * j / per

            def lerp(a, b, ta, tb, t=t):
                return tuple(((tb - t) * a[c] + (t - ta) * b[c]) / (tb - ta) for c in (0, 1))

            a1, a2, a3 = lerp(p0, p1, t0, t1), lerp(p1, p2, t1, t2), lerp(p2, p3, t2, t3)
            b1, b2 = lerp(a1, a2, t0, t2), lerp(a2, a3, t1, t3)
            out.append(lerp(b1, b2, t1, t2))
    return out


def wobbled(curve: list[tuple[float, float]], wobble: list) -> list[tuple[float, float]]:
    """The closed curve pushed right of its way (left where negative) by its wobble's sines over its length."""
    along, total = [0.0], 0.0
    for a, b in zip(curve, curve[1:] + curve[:1], strict=True):
        total += math.dist(a, b)
        along.append(total)
    out, n = [], len(curve)
    for i, (x, y) in enumerate(curve):
        a, b = curve[i - 1], curve[(i + 1) % n]
        tx, ty = b[0] - a[0], b[1] - a[1]
        d = math.hypot(tx, ty) or 1.0
        off = sum(m * math.sin(2 * math.pi * k * along[i] / total + ph) for k, m, ph in wobble)
        out.append((x + ty / d * off, y - tx / d * off))
    return out


def loop(shape: dict) -> list[tuple[float, float]]:
    """The route's loop in metres east and north of its origin, a point every STEP_M, as long as its shape asks."""
    first = shape.get("start", 0)
    ctrl = shape["outline"][first:] + shape["outline"][:first]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ctrl, ctrl[1:] + ctrl[:1], strict=True)) > 0:
        raise ValueError("an outline runs clockwise: its middle on the rider's right")

    def curve(scale):
        return wobbled(catmull_rom([(x * scale, y * scale) for x, y in ctrl], 40), shape.get("wobble", []))

    scale = shape["length"] / (2 * math.pi)  # an outline is about a unit from its middle
    for _ in range(
        5
    ):  # the curve's length grows with its scale, the wobble's a little less: scaled to the length asked
        line = curve(scale)
        scale *= shape["length"] / sum(math.dist(a, b) for a, b in zip(line, line[1:] + line[:1], strict=True))
    line = curve(scale)
    out, carried = [line[0]], 0.0
    for a, b in zip(line, line[1:] + line[:1], strict=True):
        d = math.dist(a, b)
        while carried + d >= STEP_M:
            f = (STEP_M - carried) / d
            a = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            d, carried = math.dist(a, b), 0.0
            out.append(a)
        carried += d
    if math.dist(out[-1], out[0]) < STEP_M / 2:  # the loop closes on its first point
        out.pop()
    return out


def heights(shape: dict, n: int) -> list[float]:
    """Gentle hills over the lap, on the steppe's height at the origin: sine waves, whole ones over a lap."""
    return [
        shape["base"] + sum(h * math.sin(2 * math.pi * k * i / n + ph) for k, h, ph in shape["hills"]) for i in range(n)
    ]


def bump(hill: tuple, x: float, y: float) -> tuple[float, float, float]:
    """A hill's height at (x, y), metres east and north, and its slope there (d/dx, d/dy): h exp(-(along / a)^2 -
    (across / b)^2), a along its long axis, b across it -- the page's own (js/fairy.js fairyHillsAt)."""
    cx, cy, h, a, b, bearing = hill
    t = math.radians(bearing)
    ux, uy = math.sin(t), math.cos(t)
    along, across = (x - cx) * ux + (y - cy) * uy, (x - cx) * uy - (y - cy) * ux
    e = h * math.exp(-((along / a) ** 2) - (across / b) ** 2)
    ga, gc = -2 * along / a**2 * e, -2 * across / b**2 * e
    return e, ga * ux + gc * uy, ga * uy - gc * ux


def level(route: dict, road: list[tuple], line: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The places no hill may reach: a flat biome's land up to FLAT_M to each side of its road, a humpbacked bridge's
    place, its puddle on level ground, and a pond's land -- its biome may have hills beyond it. road: hills()'s, every
    fourth point of the line."""
    flat = [
        (x + rx * off, y + ry * off)
        for x, y, rx, ry, share, _ in road
        if share == 0
        for off in (-FLAT_M, -FLAT_M / 2, 0, FLAT_M / 2, FLAT_M)
    ]
    for biome in route["biomes"]:
        for bridge in biome.get("bridges", []):
            at = biome["m"] + bridge["m"]
            flat += [
                (x + rx * off, y + ry * off)
                for i, (x, y, rx, ry, *_) in enumerate(road)
                if abs(i * 4 * STEP_M - at) < bridge["len"] / 2 + BRIDGE_FLAT_M
                for off in (-BRIDGE_FLAT_M, -BRIDGE_FLAT_M / 2, 0, BRIDGE_FLAT_M / 2, BRIDGE_FLAT_M)
            ]
        for pond in biome.get("ponds", []):
            x, y, tx, ty = along(line, biome["m"] + pond["m"])
            cx, cy, ring = x + ty * pond["off"], y - tx * pond["off"], pond["r"] + POND_FLAT_M
            flat += [(cx, cy)] + [
                (cx + math.sin(k * math.pi / 4) * ring, cy + math.cos(k * math.pi / 4) * ring) for k in range(8)
            ]
    return flat


class Land:
    """The hills laid so far round a route: its road (x, y, the way's right (x, y), its biome's share of hills, its
    biome), the places none may reach, the sights none may rise under, the box the land is laid round, and what the
    hills do at each road point -- how high they lift it, their slope there."""

    def __init__(self, route: dict, shape: dict, line: list[tuple[float, float]], avoid: list) -> None:
        starts = [biome["m"] for biome in route["biomes"]]
        self.road = []
        for i in range(0, len(line), 4):
            before, after = line[i - 1], line[(i + 1) % len(line)]
            d = math.dist(before, after)
            k = max(j for j, m in enumerate(starts) if m <= i * STEP_M)
            self.road.append((*line[i], (after[1] - before[1]) / d, -(after[0] - before[0]) / d, shape["relief"][k], k))
        self.flat, self.avoid = level(route, self.road, line), avoid
        self.box = (min(x for x, _ in line), max(x for x, _ in line), min(y for _, y in line), max(y for _, y in line))
        self.rise, self.fall = [0.0] * len(self.road), [(0.0, 0.0)] * len(self.road)
        own = shape.get("land", {})
        self.sizes, self.tops = own.get("r", HILL_R_M), own.get("top", HILL_TOP)
        self.slope, self.lift, self.most = (
            own.get("slope", SLOPE_MOST),
            own.get("rise", RISE_MOST_M),
            own.get("most", HILLS_MOST),
        )

    def lay(self, cx: float, cy: float, top: float, a: float, b: float, bearing: float) -> tuple | None:
        """The hill at (cx, cy), its height its biome's share of top, laid if it may be; None if not."""
        x0, x1, y0, y1 = self.box
        room = LAND_MARGIN_M - HILL_REACH * a
        if not (x0 - room < cx < x1 + room and y0 - room < cy < y1 + room):
            return None
        if any(math.dist((cx, cy), at) < radius + 150 + HILL_REACH * a for at, radius in self.avoid):
            return None
        ux, uy = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))

        def reach(x: float, y: float) -> float:
            return ((x - cx) * ux + (y - cy) * uy) ** 2 / a**2 + ((x - cx) * uy - (y - cy) * ux) ** 2 / b**2

        near = [reach(p[0], p[1]) for p in self.road]
        if min(near) < HILL_TOP_OFF**2 or any(reach(x, y) < HILL_REACH**2 for x, y in self.flat):
            return None
        within = [p[4] for p, q in zip(self.road, near, strict=True) if q < HILL_REACH**2]
        hill = (cx, cy, top * (min(within) if within else 1.0), a, b, bearing)
        add = [bump(hill, p[0], p[1]) for p in self.road]
        rise = [f + v[0] for f, v in zip(self.rise, add, strict=True)]
        fall = [(g[0] + v[1], g[1] + v[2]) for g, v in zip(self.fall, add, strict=True)]
        if any(
            abs(g[0] * p[2] + g[1] * p[3]) > self.slope * max(p[4], 0.3) or abs(f) > self.lift * max(p[4], 0.3)
            for p, f, g in zip(self.road, rise, fall, strict=True)
        ):
            return None
        self.rise, self.fall = rise, fall
        return hill


def _size(rnd: random.Random, sizes: tuple) -> tuple[float, float, float]:
    """A hill's mean radius and its two: along its long axis and across it."""
    r = math.exp(rnd.uniform(*map(math.log, sizes)))
    stretch = rnd.uniform(1.0, 2.2)
    return r, r * math.sqrt(stretch), r / math.sqrt(stretch)


def _beside(rnd: random.Random, p: tuple, r: float) -> tuple[float, float, float]:
    """A place one to two of a hill's radii off a road point, and its long axis's bearing."""
    turn, away = rnd.uniform(0, 2 * math.pi), r * rnd.uniform(1.0, 2.0)
    return p[0] + math.cos(turn) * away, p[1] + math.sin(turn) * away, rnd.uniform(0, 180)


def _cover(rnd: random.Random, land: "Land", shape: dict, out: list[tuple]) -> None:
    """Each hilly biome whose road runs along no slope of SLOPE_LEAST (its share of it) is tried for a hill beside its
    road: with one hill of 10 m within 600 m, ten of Around the World's twelve lands were level by their road (review,
    2026-12-06)."""
    for k, share in enumerate(shape["relief"]):
        at = [i for i, p in enumerate(land.road) if p[5] == k]
        for _ in range(HILLS_TRIES // 3 if share and at else 0):
            fall = max(abs(land.fall[i][0] * land.road[i][2] + land.fall[i][1] * land.road[i][3]) for i in at)
            if fall >= SLOPE_LEAST * share:
                break
            r, a, b = _size(rnd, land.sizes)
            cx, cy, bearing = _beside(rnd, land.road[at[rnd.randrange(len(at))]], r)
            hill = land.lay(cx, cy, r * rnd.uniform((land.tops[0] + land.tops[1]) / 2, land.tops[1]), a, b, bearing)
            if hill:
                out.append(hill)


def hills(route: dict, shape: dict, line: list[tuple[float, float]], avoid: list) -> list[tuple]:
    """The route's hills in metres round its origin, (x, y, h, a, b, bearing): tried at random from its id, each kept
    if its top is off the road, no flat biome's road within its reach, no sight of `avoid` ((x, y), radius) under it,
    its foot on the land the page lays, and the land across the road no steeper, nor lifted further, than its biome's
    hills allow. A hollow's h is below. Its height its biome's share, the least of those within its reach; half are
    tried beside a hilly biome's road, and a biome left with no hill of 10 m within 600 m of its road is tried for one
    after (the Land of Ice had none between two flat lands); a ridge goes on from one hill to the next at times."""
    rnd = random.Random(route["id"])  # noqa: S311 -- made-up hills, the same each run, no secret
    land = Land(route, shape, line, avoid)
    hilly = [p for p in land.road if p[4] > 0] or land.road
    x0, x1, y0, y1 = land.box
    out: list[tuple] = []
    ridge = None
    for _ in range(HILLS_TRIES):
        if len(out) >= land.most:
            break
        r, a, b = _size(rnd, land.sizes)
        if ridge and rnd.random() < 0.6:  # on along the last one's line, a little turned
            px, py, axis, pa = ridge
            step = (pa + a) * rnd.uniform(0.55, 0.8)
            spot = (px + math.sin(math.radians(axis)) * step, py + math.cos(math.radians(axis)) * step)
            cx, cy, bearing = *spot, axis + rnd.uniform(-25, 25)
        elif rnd.random() < 0.5:
            cx, cy, bearing = _beside(rnd, hilly[rnd.randrange(len(hilly))], r)
        else:
            cx, cy, bearing = rnd.uniform(x0 - 800, x1 + 800), rnd.uniform(y0 - 800, y1 + 800), rnd.uniform(0, 180)
        top = r * rnd.uniform(*land.tops) * (-0.55 if rnd.random() < 0.15 else 1.0)
        hill = land.lay(cx, cy, top, a, b, bearing)
        ridge = (cx, cy, bearing, a) if hill else None
        if hill:
            out.append(hill)
    _cover(rnd, land, shape, out)
    return out


def to_map(origin: tuple[float, float], x: float, y: float) -> tuple[float, float]:
    """Metres east (x) and north (y) of the origin back to latitude and longitude, as the page's unproj does."""
    lat0, lon0 = origin
    return lat0 + y / R * 180 / math.pi, lon0 + x / (R * math.cos(math.radians(lat0))) * 180 / math.pi


def along(line: list[tuple[float, float]], s: float) -> tuple[float, float, float, float]:
    """The place s metres along the closed line, and the way it runs there (a unit vector)."""
    total = sum(math.dist(a, b) for a, b in zip(line, line[1:] + line[:1], strict=True))
    s %= total
    for a, b in zip(line, line[1:] + line[:1], strict=True):
        d = math.dist(a, b)
        if s <= d:
            f = s / d if d else 0.0
            return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, (b[0] - a[0]) / d, (b[1] - a[1]) / d
        s -= d
    raise ValueError("past the line's end")


def beside(line, origin, s: float, right: float) -> tuple[float, float]:
    """The place `right` metres right of the road's middle, s metres along it, as latitude and longitude."""
    x, y, tx, ty = along(line, s)
    return to_map(origin, x + ty * right, y - tx * right)


def slug(name: str) -> str:
    """A sight's id from its English name, as route_points.py makes it: a biome's sign is named as its biome, and that
    script, finding the biome's name first, would leave the sign without one."""
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"^the ", "", name.lower())).strip("-")


def sign(route: dict, biome: dict, line, origin) -> tuple[float, dict]:
    """A biome's sign, and how many metres along the route it stands."""
    at = max(biome["m"] + SIGN_M, 30.0)  # the first past the start line, 20 m in, or it is no point
    lat, lon = beside(line, origin, at, route["width"] / 2 + 2.5 + SIGN_OFF_M)  # past the shoulder's gravel
    # told as ahead: it names the land the road goes into, not a thing on the side its post stands on
    # (the maintainer, 2026-12-13: "on the right: the Dark Forest", the forest ahead)
    post = {"id": slug(biome["name"]["en"]), "type": "signpost", "told": "ahead", "name": biome["name"]}
    place = {"lat": round(lat, 6), "lon": round(lon, 6), "r": 3, "routes": [route["id"]]}
    return at, post | place | {"icon": biome["icon"], "c": biome["sign"]}


def main() -> None:
    text = MAP.read_text(encoding="utf-8")
    call = re.fullmatch(r"('use strict';\n(?:/\*.*?\*/\n)?)addMap\((\{.*\})\);\n", text, re.DOTALL)
    if call is None:
        raise SystemExit(f"{MAP} is not one addMap() of the map's data")
    head, body = call.groups()
    data = json.loads(body)
    # a route with no shape here is laid by a script of its own, and its signs with it (sea_of_monsters.py)
    routes = [route for route in data["routes"] if route["id"] in SHAPES]
    sights = [s for s in data.get("landmarks", []) if s["type"] != "signpost" or s["routes"][0] not in SHAPES]
    lines, signs, order = {}, [], {route["id"]: i for i, route in enumerate(routes)}
    for route in routes:
        shape = SHAPES[route["id"]]
        line = loop(shape)
        lines[route["id"]] = (line, shape["origin"])
        route["origin"] = {"lat": shape["origin"][0], "lon": shape["origin"][1]}
        route["pts"] = [
            [round(c, 6) for c in to_map(shape["origin"], x, y)] + [round(h, 1)]
            for (x, y), h in zip(line, heights(shape, len(line)), strict=True)
        ]
        # the sights placed beside it that stand on the land over a radius (the volcano): no hill rises under them
        stood = [s for s in sights if "at" in s and s["routes"][0] == route["id"] and s.get("r", 0) >= 100]
        avoid = []
        for sight in stood:
            x, y, tx, ty = along(line, sight["at"][0])
            avoid.append(((x + ty * sight["at"][1], y - tx * sight["at"][1]), sight["r"]))
        route["hills"] = [
            [*(round(c, 6) for c in to_map(shape["origin"], cx, cy)), round(h, 1), round(a), round(b), round(bearing)]
            for cx, cy, h, a, b, bearing in hills(route, shape, line, avoid)
        ]
        for biome in route["biomes"]:
            at, post = sign(route, biome, line, shape["origin"])
            signs.append(((order[route["id"]], at), post))
    placed, rest = [], []
    for sight in sights:
        if "at" in sight:
            line, origin = lines[sight["routes"][0]]
            lat, lon = beside(line, origin, *sight["at"])
            sight["lat"], sight["lon"] = round(lat, 6), round(lon, 6)
            placed.append(((order[sight["routes"][0]], sight["at"][0]), sight))
        else:
            rest.append(sight)
    # each route's sights in the order it passes them, as its menu lists them (js/menu.js): its pond was listed last
    data["landmarks"] = [sight for _, sight in sorted(signs + placed, key=lambda pair: pair[0])] + rest
    MAP.write_text(head + "addMap(" + dump(data) + ");\n", encoding="utf-8")
    for route in routes:
        line = lines[route["id"]][0]
        length = sum(math.dist(a, b) for a, b in zip(line, line[1:] + line[:1], strict=True))
        print(route["id"], len(route["pts"]), "points", round(length), "m")


def one(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def dump(data: dict) -> str:
    """The map's data as its file keeps it: its own keys a line each, a route a line, a sight a line."""
    parts = []
    for key, value in data.items():
        if key in ("routes", "landmarks"):
            parts.append(f'  "{key}": [\n' + ",\n".join("    " + one(item) for item in value) + "\n  ]")
        else:
            parts.append(f'  "{key}": {one(value)}')
    return "{\n" + ",\n".join(parts) + "\n}"


if __name__ == "__main__":
    main()
