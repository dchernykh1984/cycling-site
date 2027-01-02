"""The kids' route "Sea of Monsters" (maps/fairyland; issue #814): a loop round an empty bay of Alakol, over its mouth
by a suspension bridge and back under the water in a tunnel of glass.

    python scripts/virtual_ride/sea_of_monsters.py

Lays the loop in metres round ORIGIN -- the beach on the northern cape, the bridge, the wasteland and the serpentine
down the rocks on the southern one, the tunnel over the bay's floor and its rift -- and writes into the map's file the
route's points with their heights, the metres its biomes begin at, the stretches whose road hangs over land of its own
("hung"), what the road runs through ("through") and each biome's sign; and beside it, in sea-of-monsters.js, the land
and the sea's floor as the route's own relief. The coast is made up, laid over the real bay's; so are all its heights:
the real shore is flat. Everything else of the route in the map's file -- its words, what grows and lives there -- is
kept as written. Rerun on the same files, it writes the same bytes. Then route_points.py and route_shapes.mjs, as after
fairyland.py, which leaves this route alone.
"""

import itertools
import json
import math
import random
import sys
from collections import defaultdict
from collections.abc import Iterator
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fairyland as kids

ID = "sea-of-monsters"
ORIGIN = (46.2660, 81.3900)
Point = tuple[float, float]

# ---- the loop: control points, metres east and north of ORIGIN; a curve's first and last point only lead it in and out
BRIDGE: list[Point] = [(-404.0, 650.0), (-262.0, -1330.0)]  # its ends on the two capes, straight
# fmt: off
BEACH: list[Point] = [
    (-150, 880), (-312, 1120), (-355, 1380), (-465, 1590), (-630, 1520), (-760, 1270), (-930, 1190), (-1160, 1250),
    (-1330, 1190), (-1320, 1010), (-1090, 890), (-790, 870), (-560, 890), (-432, 790), BRIDGE[0], (-380, 500),
]
WASTE: list[Point] = [
    (-276.3, -1130.5), BRIDGE[1], (-252.7, -1459.7), (-340, -1760), (-490, -2130), (-520, -2520), (-360, -2890),
    (-20, -3080), (300, -3030), (500, -2820), (520, -2560), (465, -2400),
]
# the serpentine from the plateau's edge down to the water: straights, metres, and arcs, (radius, degrees to the right)
TOP, TOP_BEARING = WASTE[-2], 340.0
TURNS: list[float | Point] = [
    120, (240, -12), 130, (210, 20), 90, (15, 180), 60, (210, -16), 150, (240, 12), 60, (15, -180),
    70, (240, -10), 140, (210, 18), 50, (15, 180), 50, (210, -16), 140, (240, 10), 50, (15, -180),
    80, (220, -12), 140, (220, 14), 150,
]
TUNNEL: list[Point] = [(505, -900), (520, -380), (400, 130), (130, 560), (-150, 880), (-312, 1120), (-352, 1300)]
# the road's height over the water, metres, at so many metres past where each part begins; the last one counts back
HEIGHTS: dict[str, list[Point]] = {
    "beach": [(0, 3), (350, 6), (800, 4), (1250, 9), (1750, 5), (2250, 7), (2769, 12)],
    "bridge": [(0, 14), (1000, 29)],
    "waste": [(0, 44), (400, 50), (900, 48), (1500, 58), (2000, 60), (2500, 66), (2869, 66)],
    "rocks": [(60, 65), (1000, 33), (1959, 7), (2189, 3)],
    "tunnel": [(200, -3.5), (700, -23), (900, -27), (1700, -30), (1950, -28), (-1150, -24), (-110, -0.4)],
}
# the bridge's, metres from its northern end: where the plateau takes the road over, and its towers, none in the rift
SPAN_M, TOWERS = 1855, (375, 1640)
# the tunnels through the rock, metres from the serpentine's top; the one of glass, from the serpentine's foot to so far
# short of the start line, and its tube over the rift
ROCK, GLASS, TUBE = ((440, 660), (800, 960), (1180, 1420), (1760, 1980)), (40, 60), (905, 1745)
# a parapet of stones where the land falls away beside the serpentine: from, to, on which side
PARAPETS = ((42, 250, 1), (964, 1176, 1), (1424, 1470, -1))
PARAPET = {"k": "wall", "of": "stone", "c": "#cbb598", "off": 1.3, "h": 0.8, "thick": 0.4}

# ---- the land: the coast's line, the land on its right, and the rift's edge
COAST: list[Point] = [
    (-13000, 8000), (-8000, 6200), (-5200, 3600), (-3700, 2300), (-2500, 2250), (-2150, 1800), (-1850, 1620),
    (-1560, 1420), (-1330, 1385), (-1120, 1400), (-930, 1330), (-830, 1440), (-700, 1660), (-480, 1740), (-290, 1560),
    (-225, 1290), (-262, 1070), (-320, 900), (-345, 735), (-392, 640), (-470, 690), (-560, 790), (-800, 765),
    (-1100, 785), (-1350, 850), (-1500, 690), (-1760, 480), (-2050, 190), (-2240, 20), (-2420, -170), (-2650, -330),
    (-2800, -440), (-2640, -540), (-2400, -600), (-2280, -900), (-1900, -1230), (-1400, -1290), (-1000, -1190),
    (-640, -1230), (-240, -1130), (-60, -1170), (150, -1370), (270, -1560), (355, -1760), (437, -1915), (505, -2060),
    (590, -2320), (680, -2800), (700, -3100), (640, -3700), (400, -5200), (-900, -8200), (-3000, -13000),
    (-13000, -13000),
]
RIFT: list[Point] = [
    (-1750, -560), (-1350, -260), (-850, -60), (-330, 130), (120, 40), (520, -190), (1050, -60),
    (1700, 130), (2700, 330), (3900, 500), (3900, -2300), (2300, -1850), (1500, -1560), (1000, -1290),
    (640, -1120), (300, -1090), (20, -1050), (-290, -1010), (-850, -1050), (-1350, -900),
]
# fmt: on
# hills and hollows of its own: east, north, metres high, its two radii, the long one's bearing (fairyland.py bump)
BUMPS = [(-470, 800, 9, 130, 75, 20)]
CRATERS = 26  # of the wasteland, blown by nobody knows what, off its road by CRATER_OFF_M
CRATER_OFF_M = (52.0, 260.0)
# the grids, metres: the far land drawn past the scenery, the scenery's, and the road's, which reaches so far from it
FAR_M, FAR_REACH_M, NEAR_M, ROAD_M, ROAD_REACH_M = 400.0, 12000.0, 60.0, 12.5, 170.0
SEEN_M = 900.0  # a distance to the coast or the rift's edge is told up to here
MEET_M = (50.0, 260.0)  # the land is wholly the road's so near it, and its own so far from it
UNDER_M = 0.25  # the land under the road's edge (js/land.js BENCH_UNDER_M)
# how a shore brought to the road may slope: at most, at least on land, up to a bank so high, and under water
STEEP, GENTLE, BANK_M = 0.9, (0.06, 0.02), 4.0
# the land as the page draws it (js/maps.js "fine", "land", "sea"): its colours by the height over the water, and along
# the road each part's ground, bare rock and shoulders
FINE_M = 6
# no paler than a picture shows them without the sun, which lifts a colour by a third (tests/test_virtual_ride_maps.py)
TONES = [
    (-180, "#0a1828"), (-70, "#17364a"), (-34, "#64796c"), (-12, "#8f8968"), (0, "#948661"), (1.5, "#b0a077"),
    (12, "#ac9a70"), (22, "#a07d5a"), (45, "#a07452"), (72, "#936c4f"), (110, "#858367"), (200, "#7a8890"),
]  # fmt: skip
GROUNDS = {
    "beach": ("#b0a077", "#9c865c", "#a8966c"),
    "bridge": ("#aa9c74", "#8c7462", "#8f979d"),
    "waste": ("#a4784f", "#7d5a44", "#8f6a4e"),
    "rocks": ("#94806c", "#a38d78", "#8a7d72"),
    "tunnel": ("#9c9270", "#6d7a78", "#58969f"),
}
SEA = {"deep": "#1b6b92", "shallow": "#62c4ca"}
MARKS = {
    "beach": {"road": "#80704f", "centre": "dash"},
    "bridge": {"road": "#747a80", "centre": "dash"},
    "waste": {"road": "#7e6a58", "centre": None, "edge": None},
    "rocks": {"road": "#6f6b69", "centre": "line"},
    "tunnel": {"road": "#467580", "centre": "dash"},
}  # its road's (js/roadside.js)
SIDES = {"beach": 2.5, "bridge": 1.4, "waste": 2.5, "rocks": 1.5, "tunnel": 1.0}  # how wide its shoulders are, metres

# the monsters' (fairy/monsters.js): the stretch each leaps over, metres past where its part begins, and the room it
# needs (js/fairy.js fairyKept): so far past that stretch, and from so far off the road to so far
MONSTERS = {"sea": ("bridge", 707, 1307, (150, 0, 420)), "land": ("waste", 250, 1350, (60, 24, 235))}
# what stands in a place of its own: its kind, its part of the loop, metres past where that begins, metres right of the
# road, its size, and how far its front is turned from facing the road, degrees to the right
Thing = tuple[str, str, float, float, float, float]
VENTS = [
    (845, -10, 1),
    (868, 11, 1.2),
    (884, -17, 1.1),
    (1792, 11, 1),
    (1812, -10, 1.2),
    (1838, 16, 1.1),
    (1850, -14, 1),
]
# the beach past the glass's end, up to the start: what else grows in that land lives under water
BEACH_AGAIN = [
    ("rowboat", 3282, -13, 1, 70), ("driftwood", 3300, 13, 1.1, 20), ("palm", 3294, -19, 1.1, 0),
    ("palm", 3308, -10, 0.9, 130), ("palm", 3314, 15, 1, 60), ("palm", 3326, -30, 1.2, 200),
    ("palm", 3333, 10, 0.9, 300),
    ("palm", 3346, -14, 1.05, 30), ("palm", 3350, 27, 1.15, 90), ("beachhut", 3336, -23, 1.05, 0),
    ("umbrella", 3318, -16, 1.2, 0), ("deckchair", 3316, -14, 1.1, 180), ("deckchair", 3320, -14, 1.1, 170),
    ("umbrella", 3338, 18, 1.1, 0), ("deckchair", 3336, 16, 1, 190), ("sandcastle", 3328, -10, 1.3, 0),
    ("beachball", 3330, 11.5, 1.4, 0), ("surfboard", 3322, 9.5, 1.2, 10), ("surfboard", 3340, -10, 1.1, -20),
    *(("dunegrass", 3302 + 5 * k, (-1) ** k * (9.5 + 5 * k % 13), 1 + k % 3 * 0.25, 40 * k) for k in range(12)),
    *(("starfish", 3296 + 7 * k, (-1) ** k * (8.5 + 3 * k % 5), 1.1, 70 * k) for k in range(9)),
]  # fmt: skip
THINGS: list[Thing] = [
    ("lighthouse", "beach", 2792, 30, 1, 0),
    ("jetty", "beach", 640, 138, 1, 180),
    ("jetty", "beach", 2080, 98, 1, 180),
    ("brokenfountain", "waste", 1905, 17, 1, 0),
    ("clocktower", "waste", 1905, -24, 1, 0),
    ("waterfall", "rocks", 752, 17, 1, 0),
    ("waterfall", "rocks", 1118, -18, 0.9, 0),
    ("piratecave", "rocks", 2047, 14, 1, 0),
    ("shipwreck", "tunnel", 560, 23, 1, 82),
    ("sunkchest", "tunnel", 538, 9.5, 1.3, 20),
    ("anchor", "tunnel", 596, 10, 1.1, 30),
    ("shipwreck", "tunnel", 2460, -25, 1, -70),
    ("sunkchest", "tunnel", 2436, -9.5, 1.3, 0),
    ("sunktemple", "tunnel", 2160, 26, 1.1, 0),
    ("bedarch", "tunnel", 2330, 20, 1, 60),
    ("bedarch", "tunnel", 720, -20, 1, 40),
    *(
        ("sunkcolumn", "tunnel", 2090 + 20 * k, off, 0.8 + k * 3 % 5 * 0.07, 40 * k)
        for k in range(8)
        for off in (-9.5, 9.5)
    ),
    *(("deepvent", "tunnel", m, off, size, 0) for m, off, size in VENTS),
    *((kind, "tunnel", m, off, size, turn) for kind, m, off, size, turn in BEACH_AGAIN),
]
# in the sea off the southern cape: east, north, size
STACKS: list[tuple[float, float, float]] = [
    (690, -2130, 1.3), (752, -2210, 0.9), (770, -2420, 1.6), (845, -2640, 1.2), (900, -2760, 0.8), (650, -1890, 1.1),
    (330, -1330, 1.0), (385, -1395, 0.7), (-520, -1075, 1.5), (-610, -1040, 0.9), (-840, -1040, 1.3), (-60, -1010, 1.1),
]  # fmt: skip
ARCHES: list[tuple[float, float, float, float]] = [(-400, -1030, 1.0, 20), (735, -2000, 1.1, 75)]  # and its bearing
BRIDGE_SIGN_M = 35  # how far back the bridge's sign is moved: on its cape, level with the road
# the wrecked town: metres past where the wasteland begins, its rows of houses so far off the road and so far apart, and
# its square, kept free
TOWN, ROWS, SQUARE = (1480, 2330), ((13.5, 23), (32, 34), (53, 50)), (1862, 1948, 40)


def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


@cache
def _corner(i: int, j: int) -> float:
    h = (i * 374761393 + j * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) / 0xFFFFFFFF


def noise(x: float, y: float, size: float, octaves: int = 1) -> float:
    """Smooth noise of 0 to 1 about `size` metres from hill to hollow, each octave half as wide and half as high."""
    total, high, share = 0.0, 0.0, 1.0
    for k in range(octaves):
        fx, fy = x / size + 31 * k, y / size - 17 * k
        i, j = math.floor(fx), math.floor(fy)
        u, v = smooth(fx - i), smooth(fy - j)
        low = _corner(i, j) * (1 - u) + _corner(i + 1, j) * u
        total += share * (low * (1 - v) + (_corner(i, j + 1) * (1 - u) + _corner(i + 1, j + 1) * u) * v)
        high, share, size = high + share, share / 2, size / 2
    return total / high


# ---- the loop ----
def curve(points: list[Point], per: int = 60) -> list[Point]:
    """The Catmull-Rom curve from the second point to the last but one."""
    return [*kids.catmull_rom(points, per)[per : per * (len(points) - 2)], points[-2]]


def turned(start: Point, bearing: float, moves: list) -> list[Point]:
    """Straights and arcs one after another from the start, a point every 2 to 4 m."""
    (x, y), b = start, math.radians(bearing)
    out = [(x, y)]
    for move in moves:
        radius, turn = move if isinstance(move, tuple) else (0, 0)
        n = max(3, int(abs(math.radians(turn)) * radius / 2)) if turn else max(1, int(move / 4))
        bend = math.radians(turn) / n
        step = 2 * radius * math.sin(abs(bend) / 2) if turn else move / n
        for _ in range(n):
            b += bend / 2
            x, y = x + math.sin(b) * step, y + math.cos(b) * step
            b += bend / 2
            out.append((x, y))
    return out


def laid() -> tuple[list[Point], dict[str, float], float]:
    """The loop, a point every STEP_M or so, the metres each of its parts begins at, and its length."""
    rocks = turned(TOP, TOP_BEARING, TURNS)
    (x0, y0), (x1, y1) = rocks[-2], rocks[-1]
    lead = [(x1 - (x1 - x0) * 30, y1 - (y1 - y0) * 30), (x1, y1), (x1 + 10, y1 + 260)]
    parts: dict[str, list[Point]] = {
        "beach": curve(BEACH),
        "bridge": BRIDGE,
        "waste": curve(WASTE),
        "rocks": rocks,
        "tunnel": curve(lead + TUNNEL),
    }
    line, starts, far = [parts["beach"][0]], {}, [0.0]
    for name, part in parts.items():
        starts[name] = far[-1]
        for p in part[1:]:
            far.append(far[-1] + math.dist(line[-1], p))
            line.append(p)
    n, out, k = round(far[-1] / kids.STEP_M), [], 0
    for i in range(n):
        s = far[-1] * i / n
        while far[k + 1] < s:
            k += 1
        f = (s - far[k]) / (far[k + 1] - far[k])
        out.append((line[k][0] + (line[k + 1][0] - line[k][0]) * f, line[k][1] + (line[k + 1][1] - line[k][1]) * f))
    return out, starts, far[-1]


def profile(starts: dict[str, float], length: float) -> list[tuple[float, float]]:
    rows = [(starts[part] + m if m >= 0 else length + m, h) for part, own in HEIGHTS.items() for m, h in own]
    return [*rows, (length, HEIGHTS["beach"][0][1])]


def heights(rows: list[tuple[float, float]], metres: list[float]) -> list[float]:
    """The road's height at each of `metres`: a cubic through the rows that never overshoots them (Fritsch, Carlson)."""
    steps = [b[0] - a[0] for a, b in itertools.pairwise(rows)]
    rise = [(b[1] - a[1]) / d for (a, b), d in zip(itertools.pairwise(rows), steps, strict=True)]
    ends = (rise[0] + rise[-1]) / 2
    slope = [ends, *(0 if a * b <= 0 else 2 / (1 / a + 1 / b) for a, b in itertools.pairwise(rise)), ends]
    out, k = [], 0
    for s in metres:
        while k + 1 < len(steps) and rows[k + 1][0] <= s:
            k += 1
        d, t = steps[k], (s - rows[k][0]) / steps[k]
        low, high = rows[k][1], rows[k + 1][1]
        out.append(
            (2 * t**3 - 3 * t**2 + 1) * low
            + (t**3 - 2 * t**2 + t) * d * slope[k]
            + (3 * t**2 - 2 * t**3) * high
            + (t**3 - t**2) * d * slope[k + 1]
        )
    return out


# ---- the land ----
class Ring:
    """A closed line, told how far it is from a place, up to SEEN_M, and whether the place lies within it."""

    CELL_M = 250.0

    def __init__(self, points: list[Point]):
        self.cells: dict[tuple[int, int], list] = defaultdict(list)
        self.rows: dict[int, list] = defaultdict(list)
        for a, b in itertools.pairwise([*points, points[0]]):
            n = max(1, math.ceil(math.dist(a, b) / self.CELL_M * 2))
            spots = [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
            for cell in {(int(x // self.CELL_M), int(y // self.CELL_M)) for x, y in spots}:
                self.cells[cell].append((a, b))
            for row in range(int(min(a[1], b[1]) // self.CELL_M), int(max(a[1], b[1]) // self.CELL_M) + 1):
                self.rows[row].append((a, b))

    def off(self, x: float, y: float) -> float:
        i, j, best = int(x // self.CELL_M), int(y // self.CELL_M), SEEN_M
        for ring in range(5):
            for di, dj in itertools.product(range(-ring, ring + 1), repeat=2):
                if max(abs(di), abs(dj)) == ring:
                    for (ax, ay), (bx, by) in self.cells.get((i + di, j + dj), ()):
                        ux, uy = bx - ax, by - ay
                        t = min(1.0, max(0.0, ((x - ax) * ux + (y - ay) * uy) / (ux * ux + uy * uy or 1.0)))
                        best = min(best, math.hypot(x - ax - ux * t, y - ay - uy * t))
            if best <= ring * self.CELL_M:
                break
        return best

    def within(self, x: float, y: float) -> bool:
        crossed = 0
        for (ax, ay), (bx, by) in self.rows.get(int(y // self.CELL_M), ()):
            if (ay > y) != (by > y):
                crossed += x < ax + (bx - ax) * (y - ay) / (by - ay)
        return crossed % 2 == 1

    def into(self, x: float, y: float) -> float:
        """How far inside the place lies, below nought outside."""
        return self.off(x, y) * (1 if self.within(x, y) else -1)


def craters(coast: Ring, road: "Road") -> list[tuple[float, float, float, float]]:
    """The wasteland's: east, north, radius and depth, at random from the route's id, the same on a rerun."""
    rnd = random.Random(ID)  # noqa: S311 -- the same craters on a rerun
    out: list[tuple[float, float, float, float]] = []
    low, high = road.starts["waste"] + 150, road.starts["rocks"] - 150
    while len(out) < CRATERS:
        x, y, tx, ty = kids.along(road.line, rnd.uniform(low, high))
        off, radius = rnd.choice((-1, 1)) * rnd.uniform(*CRATER_OFF_M), rnd.uniform(14, 34)
        x, y = x + ty * off, y - tx * off
        clear = road.near(x, y)[0] > radius * 1.6 + 14 and coast.into(x, y) > radius * 2 + 40
        if clear and all(math.dist((x, y), c[:2]) > 1.5 * (radius + c[2]) for c in out):
            out.append((x, y, radius, radius * rnd.uniform(0.16, 0.26)))
    return out


class Road:
    """The loop laid: its points, their metres and heights."""

    def __init__(self) -> None:
        self.line, self.starts, self.length = laid()
        self.metres = [self.length * i / len(self.line) for i in range(len(self.line))]
        self.high = heights(profile(self.starts, self.length), self.metres)
        foot = self.starts["tunnel"]
        self.hung = [(self.starts["bridge"], self.starts["bridge"] + SPAN_M), (foot + TUBE[0], foot + TUBE[1])]
        self.cells: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, (x, y) in enumerate(self.line):
            self.cells[(int(x // MEET_M[1]), int(y // MEET_M[1]))].append(i)

    def hangs(self, i: int) -> bool:
        return any(a < self.metres[i] < b for a, b in self.hung)

    def around(self, x: float, y: float) -> Iterator[tuple[float, int]]:
        """The road's points the land there is brought to, and how far each is."""
        i, j = int(x // MEET_M[1]), int(y // MEET_M[1])
        for cell in itertools.product((i - 1, i, i + 1), (j - 1, j, j + 1)):
            for k in self.cells.get(cell, ()):
                if (d := math.dist((x, y), self.line[k])) < MEET_M[1]:
                    yield d, k

    def near(self, x: float, y: float) -> tuple[float, int]:
        return min(self.around(x, y), default=(MEET_M[1], -1))


class Ground:
    """The land and the sea's floor: as they would lie with no road, brought to the road where it runs on them."""

    def __init__(self, road: Road) -> None:
        self.road, self.coast, self.rift = road, Ring(kids.catmull_rom(COAST, 6)), Ring(kids.catmull_rom(RIFT, 6))
        self.craters = craters(self.coast, road)
        self.off = [h - UNDER_M - self.own(*p)[0] for p, h in zip(road.line, road.high, strict=True)]

    def land(self, x: float, y: float, d: float, rocky: float) -> float:
        """d metres in from the water: sand and dunes in the north, a cliff and its plateau in the south."""
        ridge = (1 - abs(2 * noise(0.8 * x + 0.6 * y, 0.5 * y - 0.35 * x, 85, 2) - 1)) ** 2
        sand = 2.6 * (1 - math.exp(-d / 45)) + 3.5 * smooth((d - 120) / 400) + 3.2 * ridge * smooth((d - 35) / 90)
        rock = 40 * (1 - math.exp(-((d / 30) ** 1.5))) + (4 + 22 * smooth((-1500 - y) / 1300)) * smooth(d / 150)
        rock += 3 * (noise(x, y, 110, 2) - 0.5) * smooth(d / 60)
        for cx, cy, radius, deep in self.craters:
            if (q := math.dist((x, y), (cx, cy)) / radius) < 2:
                rock += deep * (0.35 * math.exp(-(((q - 1) / 0.28) ** 2)) - max(0.0, 1 - q * q))
        far = smooth((math.dist((x, y), (-300, -700)) - 4500) / 4500)
        steppe = (12 * noise(x, y, 700, 2) + 170 * noise(x, y, 2600, 3) * far) * smooth((d - 250) / 600)
        high = sum(kids.bump(hill, x, y)[0] for hill in BUMPS) * smooth(d / 40)
        return sand * (1 - rocky) + rock * rocky + steppe + high

    def floor(self, x: float, y: float, d: float, rocky: float) -> float:
        """d metres out from the coast: sand falling away gently in the north, a rocky ledge in the south, the rift."""
        sand = -31 * (1 - math.exp(-d / 620)) + 1.6 * (noise(x, y, 70) - 0.5) * smooth(d / 120)
        rock = -23 * (1 - math.exp(-d / 55)) - 9 * (1 - math.exp(-d / 450))
        rock += 7 * (noise(x, y, 45, 2) - 0.5) * smooth(d / 60)
        into = max(0.0, self.rift.into(x, y))
        into = max(0.0, into + 40 * (noise(x, y, 130, 2) - 0.5) * smooth(into / 40))
        return sand * (1 - rocky) + rock * rocky - 150 * (1 - math.exp(-((into / 70) ** 1.3)))

    def own(self, x: float, y: float) -> tuple[float, float]:
        """The height with no road there, and how far in from the water the place lies."""
        d, rocky = self.coast.into(x, y), smooth((-y - 250) / 700)
        return (self.land(x, y, d, rocky) if d > 0 else self.floor(x, y, -d, rocky)), d

    def height(self, x: float, y: float) -> float:
        h, d = self.own(x, y)
        full, none = MEET_M
        total = weight = 0.0
        least = none
        for far, i in self.road.around(x, y):
            if not self.road.hangs(i) and (self.road.high[i] > 0) == (d > 0):  # a dry road moves no floor of the sea
                w = (1 - far / none) ** 2 / (far * far + 60) ** 2  # a terrace to each of a serpentine's legs
                total, weight, least = total + w * self.off[i], weight + w, min(least, far)
        if not weight:
            return h
        moved = h + total / weight * (1 - smooth((least - full) / (none - full)))
        # the coast stays where it is: from it the shore rises, and the floor falls, no slower and no steeper than so
        low, high = (min(d * GENTLE[0], BANK_M), d * STEEP) if d > 0 else (d * STEEP, d * GENTLE[1])
        return min(max(moved, min(h, low)), max(h, high))


def town(ground: Ground) -> list[Thing]:
    """The wrecked town's houses and towers, at random from its name: the same on a rerun; none in a crater."""
    rnd = random.Random(ID + " town")  # noqa: S311 -- the same town on a rerun
    road, out = ground.road, list[Thing]()
    for (off, step), side in itertools.product(ROWS, (-1, 1)):
        m = TOWN[0] + rnd.uniform(0, step)
        while m < TOWN[1]:
            right, size, turn = side * (off + rnd.uniform(0, 4)), rnd.uniform(0.95, 1.25), rnd.uniform(-14, 14)
            kind = rnd.choice(["brokenhouse"] * 6 + ["brokentower"] * 2 + ["townwall"])
            x, y, tx, ty = kids.along(road.line, road.starts["waste"] + m)
            sunk = any(math.dist((x + ty * right, y - tx * right), c[:2]) < 0.9 * c[2] for c in ground.craters)
            if not sunk and not (SQUARE[0] < m < SQUARE[1] and abs(right) < SQUARE[2]):
                out.append((kind, "waste", m, right + side * (3 if kind == "brokentower" else 0), size, turn))
            m += step * rnd.uniform(0.8, 1.25)
    lamps = range(TOWN[0], TOWN[1], 42)
    out += [("bentlamp", "waste", m, (-1) ** k * 6.6, 1, 180 + 40 * (k % 3 - 1)) for k, m in enumerate(lamps)]
    return out


def things(ground: Ground) -> list[list]:
    """Each thing as the page reads it (js/fairy.js fairyThing): kind, latitude, longitude, size, its front's way."""
    road, out = ground.road, list[list]()
    for kind, part, m, right, size, turn in [*THINGS, *town(ground)]:
        s = road.starts[part] + m
        _, _, tx, ty = kids.along(road.line, s)
        facing = math.degrees(math.atan2(tx, ty)) - math.copysign(90, right) + turn
        out.append([kind, *kids.beside(road.line, ORIGIN, s, right), size, facing])
    out += [["seastack", *kids.to_map(ORIGIN, x, y), size, 40 * k] for k, (x, y, size) in enumerate(STACKS)]
    out += [["seaarch", *kids.to_map(ORIGIN, x, y), size, way] for x, y, size, way in ARCHES]
    return [[kind, round(lat, 6), round(lon, 6), round(size, 2), round(way) % 360] for kind, lat, lon, size, way in out]


# ---- the files ----
def signs(route: dict, road: Road) -> list[dict]:
    """Each land's sign past its beginning, the bridge's before it: on it, one stood 11 m under the road (review)."""
    bridge = route["through"][0]["from"]
    starts = [biome["m"] - (BRIDGE_SIGN_M if biome["m"] == bridge else 0) for biome in route["biomes"]]
    return [
        kids.sign(route, biome | {"m": m}, road.line, ORIGIN)[1]
        for biome, m in zip(route["biomes"], starts, strict=True)
    ]


def short(h: float) -> float | int:
    """To a decimetre, a whole metre as a whole number."""
    return int(h) if (h := round(h, 1)) == int(h) else h


def grid(step: float, west: float, north: float, east: float, south: float) -> dict:
    """An empty one (js/maps.js relief): rows from the north, `step` metres apart."""
    down, across = math.degrees(step / kids.R), math.degrees(step / kids.R / math.cos(math.radians(ORIGIN[0])))
    lat, lon = kids.to_map(ORIGIN, west, north)
    rows, columns = math.ceil((north - south) / step) + 1, math.ceil((east - west) / step) + 1
    return {"lat": [round(lat, 9), round(-down, 9), rows], "lon": [round(lon, 9), round(across, 9), columns]}


def spans(box: dict, step: float, west: float, north: float, height, wanted=lambda x, y: True) -> dict:
    """The grid's heights, a run of wanted places each: [row, column, height, each next one less the last]."""
    out = []
    for i in range(box["lat"][2]):
        run: list[int] = []  # decimetres
        for j in range(box["lon"][2] + 1):
            x, y = west + j * step, north - i * step
            if j < box["lon"][2] and wanted(x, y):
                run.append(round(height(x, y) * 10))
            elif run:
                steps = [b - a for a, b in itertools.pairwise(run)]
                out.append([i, j - len(run), *(short(v / 10) for v in [run[0], *steps])])
                run = []
    return {**box, "spans": out}


def relief(ground: Ground) -> dict:
    """The route's own (js/maps.js): the far land, and the scenery's and the road's finer grids as its details."""
    road = ground.road
    xs, ys = zip(*road.line, strict=True)
    middle = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    wide = [middle[0] - FAR_REACH_M, middle[1] + FAR_REACH_M, middle[0] + FAR_REACH_M, middle[1] - FAR_REACH_M]
    far = grid(FAR_M, *wide)
    far["h"] = [
        short(ground.height(wide[0] + j * FAR_M, wide[1] - i * FAR_M))
        for i, j in itertools.product(range(far["lat"][2]), range(far["lon"][2]))
    ]

    def detail(step: float, reach: float, wanted=lambda x, y: True) -> dict:
        west, north = min(xs) - reach, max(ys) + reach
        box = grid(step, west, north, max(xs) + reach, min(ys) - reach)
        return spans(box, step, west, north, ground.height, wanted)

    def by_the_road(x: float, y: float) -> bool:
        off, i = road.near(x, y)
        return off < ROAD_REACH_M and not (road.hangs(i) and road.high[i] > 0)  # none under the bridge

    return {**far, "detail": [detail(ROAD_M, ROAD_REACH_M, by_the_road), detail(NEAR_M, 1600 + 4 * NEAR_M)]}


def main() -> None:
    text = kids.MAP.read_text(encoding="utf-8")
    start, end = text.index("addMap(") + len("addMap("), text.rindex(");")
    data = json.loads(text[start:end])
    (route,) = [route for route in data["routes"] if route["id"] == ID]
    road = Road()
    ground = Ground(road)
    starts, whole = road.starts, lambda *row: [round(v) for v in row]
    route["origin"] = {"lat": ORIGIN[0], "lon": ORIGIN[1]}
    for biome, m in zip(route["biomes"], starts.values(), strict=True):
        biome["m"] = round(m)
    route["hung"] = [whole(*pair) for pair in road.hung]
    rocks, foot = starts["rocks"], starts["tunnel"]
    route["through"] = [
        {"k": "bridge", "from": route["hung"][0][0], "to": route["hung"][0][1], "towers": list(TOWERS)},
        *({"k": "rock", "from": round(rocks + a), "to": round(rocks + b)} for a, b in ROCK),
        {"k": "glass", "from": round(foot + GLASS[0]), "to": round(road.length - GLASS[1]), "tube": route["hung"][1]},
    ]
    route["monsters"] = [
        {"k": kind, "from": round(starts[part] + a), "to": round(starts[part] + b), "room": list(room)}
        for kind, (part, a, b, room) in MONSTERS.items()
    ]
    route["things"] = things(ground)
    step = road.length / len(road.line)
    route["sides"] = [[round(m / step), SIDES[part], SIDES[part]] for part, m in starts.items()]
    route["marks"] = [[round(m / step), MARKS[part]] for part, m in starts.items()]
    route["edges"] = [
        {**PARAPET, "side": side, "from": round((rocks + a) / step, 1), "to": round((rocks + b) / step, 1)}
        for a, b, side in PARAPETS
    ]
    route["pts"] = [
        [round(c, 6) for c in kids.to_map(ORIGIN, x, y)] + [round(h, 1)]
        for (x, y), h in zip(road.line, road.high, strict=True)
    ]
    data["landmarks"] = [s for s in data["landmarks"] if s.get("routes") != [ID]] + signs(route, road)
    kids.MAP.write_text(text[:start] + kids.dump(data) + text[end:], encoding="utf-8")
    land = {"tones": TONES, "by": [[round(m), *GROUNDS[part]] for part, m in starts.items()]}
    parts = {"fine": FINE_M, "land": land, "sea": SEA, "relief": relief(ground)}
    lines = ",\n".join(f'  "{key}": {json.dumps(part, separators=(",", ":"))}' for key, part in parts.items())
    note = "/* The land and the sea's floor round Sea of Monsters: scripts/virtual_ride/sea_of_monsters.py */"
    beside = kids.MAP.with_name(f"{ID}.js")
    beside.write_text(f"'use strict';\n{note}\naddSurroundings(\"{ID}\", {{\n{lines}\n}});\n", encoding="utf-8")
    print(ID, len(route["pts"]), "points", round(road.length), "m", beside.stat().st_size // 1024, "KB of land")


if __name__ == "__main__":
    main()
