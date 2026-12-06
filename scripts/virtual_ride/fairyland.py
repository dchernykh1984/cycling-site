"""The kids' map's routes (maps/fairyland; the maintainer's task 5 of 2026-12-06): imaginary loops laid in the empty
steppe of Betpak-Dala, so that a ride's track lands there on Strava, on nobody's road.

    python scripts/virtual_ride/fairyland.py

For each route of SHAPES it lays the loop through control points round its origin -- a circle pushed in and out by
the shape's waves, a closed centripetal Catmull-Rom curve through them -- as long as asked, a point every STEP_M
metres; its heights are the steppe's own at its origin (SRTM 30 m through OpenTopoData, at the origin alone) with
gentle hills of its own: made up, as the whole map is. Each biome's sign is written where the biome begins, on the
right of the way, named as the biome is; every other sight with an "at" ([metres along its route, metres right of
the road's middle]) where that puts it. Everything else in the map's file -- the names, the biomes, what grows and
lives in them -- is kept as written. Rerun route_points.py after it: the signs' points move with them.

Rerun on the same file, it gives the same file byte for byte.
"""

import json
import math
import re
from pathlib import Path
from typing import Any

MAP = (
    Path(__file__).resolve().parents[2] / "trainer" / "static" / "trainer" / "alatau" / "maps" / "fairyland" / "map.js"
)
R = 6371000.0  # the page's own Earth (js/track.js proj)
STEP_M = 12.0  # between a route's points: the page draws its curve through them, a sample every 4 m
SIGN_M = 10.0  # a biome's sign this far into it, the first one's past the start line (20 m)
SIGN_OFF_M = 5.5  # and this far beyond the edge of the road's shoulder, 2.5 m of gravel
CONTROLS = 360  # a loop's control points: close enough for its bends

# Empty steppe: OpenStreetMap has no road, track or place within the box 71.28-71.85 E, 45.55-45.80 N (its API's map
# call, 2026-12-06), the nearest an unpaved road at 71.15-71.24 E. Base heights: SRTM 30 m at each origin.
# The loop runs clockwise seen from above, from the north. waves: (k, a, phase) -- its radius times 1 + a cos(k angle +
# phase); bends: (where, a, width) -- a bend out (a > 0) or in, a times the radius, `where` and `width` parts of the
# lap: the turns a rider feels; hills: (k, metres, phase) -- k hills a lap, sine waves over its length.
SHAPES: dict[str, dict[str, Any]] = {
    "dragon-volcano": {
        "origin": (45.620, 71.400),
        "base": 399,
        "length": 12000,
        "waves": [(2, 0.22, 0.4), (3, 0.08, 1.9), (5, 0.04, 0.7)],
        "bends": [(0.12, 0.07, 0.0081), (0.3, -0.06, 0.009), (0.47, 0.06, 0.0072), (0.85, -0.07, 0.009)],
        "hills": [(1, 26, -2.4), (2, 10, 0.9), (3, 5, 0.5)],
    },
    "flower-kitties": {
        "origin": (45.620, 71.560),
        "base": 394,
        "length": 11000,
        "waves": [(2, 0.18, 1.1), (3, 0.1, 0.2), (4, 0.04, 2.5)],
        "bends": [(0.08, 0.05, 0.0081), (0.29, -0.06, 0.009), (0.55, 0.05, 0.009), (0.78, -0.05, 0.0081)],
        # gentle rollers: 2.7 % at most over 100 m, 58 m a lap -- at first 1.2 %, a flat road (review, 2026-12-06)
        "hills": [(3, 8, 0.3), (7, 3, 1.7)],
    },
    "thumbelina": {
        "origin": (45.620, 71.720),
        "base": 393,
        "length": 10500,
        "waves": [(2, 0.2, 2.2), (3, 0.12, 0.9), (5, 0.05, 1.4), (7, 0.025, 0.3)],
        "bends": [
            (0.06, 0.05, 0.0067),
            (0.2, -0.05, 0.0067),
            (0.38, 0.06, 0.0081),
            (0.58, -0.05, 0.0067),
            (0.72, 0.05, 0.0067),
            (0.9, -0.05, 0.0072),
        ],
        "hills": [(2, 3, 1.0), (4, 1.5, 0.2)],
    },
    "around-the-world": {
        "origin": (45.735, 71.470),
        "base": 409,
        "length": 14000,
        "waves": [(2, 0.25, 0.0), (3, 0.09, 1.2), (4, 0.05, 2.9), (6, 0.02, 0.4)],
        "bends": [
            (0.1, 0.06, 0.0072),
            (0.26, -0.05, 0.0081),
            (0.44, 0.05, 0.0072),
            (0.62, -0.06, 0.009),
            (0.88, 0.05, 0.0072),
        ],
        "hills": [(2, 7, 0.6), (3, 4, 2.4), (6, 1.5, 0.3), (14, 0.8, 0.0)],
    },
    "candy-kingdom": {
        "origin": (45.735, 71.650),
        "base": 416,
        "length": 12500,
        "waves": [(2, 0.16, 2.8), (3, 0.13, 0.6), (5, 0.05, 1.8)],
        "bends": [(0.15, -0.06, 0.0081), (0.33, 0.05, 0.0072), (0.61, -0.05, 0.0081), (0.83, 0.06, 0.0072)],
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


def loop(shape: dict) -> list[tuple[float, float]]:
    """The route's loop in metres east and north of its origin, a point every STEP_M, as long as its shape asks."""

    def bend(f, where, width):
        d = (f - where + 0.5) % 1 - 0.5  # the shortest way round the lap
        return math.exp(-((d / width) ** 2))

    def controls(radius):
        pts = []
        for i in range(CONTROLS):
            a, f = i / CONTROLS * 2 * math.pi, i / CONTROLS
            r = 1 + sum(amp * math.cos(k * a + ph) for k, amp, ph in shape["waves"])
            r += sum(amp * bend(f, where, width) for where, amp, width in shape.get("bends", []))
            pts.append((radius * r * math.sin(a), radius * r * math.cos(a)))
        return pts

    radius = shape["length"] / (2 * math.pi)
    for _ in range(4):  # the curve's length grows with the radius: scaled to the length asked
        curve = catmull_rom(controls(radius))
        length = sum(math.dist(a, b) for a, b in zip(curve, curve[1:] + curve[:1], strict=True))
        radius *= shape["length"] / length
    curve = catmull_rom(controls(radius), 25)
    out, carried = [curve[0]], 0.0
    for a, b in zip(curve, curve[1:] + curve[:1], strict=True):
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


def main() -> None:
    text = MAP.read_text(encoding="utf-8")
    call = re.fullmatch(r"('use strict';\n(?:/\*.*?\*/\n)?)addMap\((\{.*\})\);\n", text, re.DOTALL)
    if call is None:
        raise SystemExit(f"{MAP} is not one addMap() of the map's data")
    head, body = call.groups()
    data = json.loads(body)
    lines, sights = {}, [s for s in data.get("landmarks", []) if s["type"] != "signpost"]
    signs, order = [], {route["id"]: i for i, route in enumerate(data["routes"])}
    for route in data["routes"]:
        shape = SHAPES[route["id"]]
        line = loop(shape)
        lines[route["id"]] = (line, shape["origin"])
        route["origin"] = {"lat": shape["origin"][0], "lon": shape["origin"][1]}
        route["pts"] = [
            [round(c, 6) for c in to_map(shape["origin"], x, y)] + [round(h, 1)]
            for (x, y), h in zip(line, heights(shape, len(line)), strict=True)
        ]
        right = route["width"] / 2 + 2.5 + SIGN_OFF_M  # past the shoulder's gravel
        for biome in route["biomes"]:
            at = max(biome["m"] + SIGN_M, 30.0)  # the first past the start line, 20 m in, or it is no point
            lat, lon = beside(line, shape["origin"], at, right)
            sign = {"id": slug(biome["name"]["en"]), "type": "signpost", "name": biome["name"]}
            sign |= {
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "r": 3,
                "routes": [route["id"]],
                "icon": biome["icon"],
                "c": biome["sign"],
            }
            signs.append(((order[route["id"]], at), sign))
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
    for route in data["routes"]:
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
