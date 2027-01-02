"""The virtual ride's maps -- a city each, in a folder of the trainer's maps/, nothing but data -- and the objects
their sights are built from, a file each in objects/, shared by every map. The page lists them all."""

import contextlib
import importlib.util
import io
import itertools
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from numbers import Real
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from api.endpoints.virtual_ride import _ROUTE
from tests import trainer_page
from trainer.models import VirtualRide
from trainer.records import REVERSE, route_names_by_language

# The members' saved rides and group races keep the key of the route they were ridden on; Al-Farabi's sprint went on
# purpose (the maintainer, 2026-12-05) -- its rides keep their route's name on the site
RIDDEN = {"center", "medeu", "oldtown", "kyrbaltabay-tuganbay"}  # the last live since 2026-11-26
# What world.js draws along a route
SCENERIES = {"city", "gorge", "steppe", "racetrack"}
OBJECTS = trainer_page.PAGE.parent / "virtual-ride" / "objects"
# The kids' map's plants and animals (js/fairy.js), the ways its animals move and what one does as the rider comes
FAIRY = trainer_page.PAGE.parent / "virtual-ride" / "fairy"
MOVES = {"stand", "sleep", "walk", "hop", "circle", "swim", "fly", "flutter"}
MOVES |= {
    "rest",
    "sway",
    "bob",
    "sail",
    "leap",
    "breach",
    "roll",
    "whirl",
    "cruise",
    "drift",
}  # the sea's and its shores'
REACTIONS = {"look", "wave", "flee", "takeoff", "cross"}
# The empty steppe its routes lie in (scripts/virtual_ride/fairyland.py): no road, track or place on OpenStreetMap
EMPTY_STEPPE = ((45.55, 45.80), (71.28, 71.85))
ALAKOL_BAY = ((46.20, 46.30), (81.35, 81.42))  # the Sea of Monsters', laid by a script of its own
COLOUR = r"^#[0-9a-f]{6}$"
SQUARE = {"tarmac", "lawn", "slabs"}  # what a square or a car park is laid of, the rest a racetrack's
EITHER = {"gravel"}  # a racetrack's, and a car park's where it has no asphalt
RIVER_M = 2  # a river, not a stream, by its width
STREAM_M = 0.6  # a stream's, unless a source tells it wider
CANAL_M = 3  # the narrowest canal told


def _listed() -> list[str]:
    return [path.parent.name for path in trainer_page.local_files() if path.parent.parent == trainer_page.MAPS]


def _km(origin: dict, point) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (origin["lat"], origin["lon"], point[0], point[1]))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def _off(p, a, b) -> float:
    """How far p is from the stretch from a to b, on a plane."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) / (ux * ux + uy * uy or 1)))
    return math.hypot(p[0] - a[0] - ux * t, p[1] - a[1] - uy * t)


def _along(route: dict, place) -> tuple[float, float]:
    """Where a route passes a place, in metres from its start, and how far to its right (left below nought) that is."""
    lat, lon = place
    kx, metre, best = 111320 * math.cos(math.radians(lat)), 0.0, (math.inf, 0.0, 0.0)
    line = [((p[1] - lon) * kx, (p[0] - lat) * 111195) for p in route["pts"]]
    for a, b in itertools.pairwise(line):
        long, off = math.dist(a, b) or 1, _off((0, 0), a, b)
        if off < best[0]:
            side = 1 if b[0] * a[1] > b[1] * a[0] else -1
            best = (off, metre + math.sqrt(max(math.hypot(*a) ** 2 - off**2, 0)), side * off)
        metre += long
    return best[1], best[2]


# What a rider passes on Cyprus, by its English name: metres along its route, metres to the right of its road's middle
# (left below nought) -- off the street photos and the satellite (ticket 812)
CYPRUS = {
    "polis": {
        "the church of Agia Marina": (7_345, 25),
        "the church of Profitis Elias": (9_240, -99),
        "the fishing boat on its stones": (12_734, -9),
        "the awning by the sea": (12_748, -10),
        "the wall of icons": (12_758, 8),
        "the drinking water tap": (14_555, -6),
        "the stone wayside shrine": (18_167, -7),
        "the chapel of Saint George": (19_750, 14),
        "the fountain by the chapel of Saint George": (19_770, -6),
        "the tank-house of Alevga": (23_815, 7),
        "the ruins of Alevga": (23_890, 8),
    },
    "olympus": {
        "the graveyard of Fasoula": (9_572, -13),
        "the church of St Anthony in Kedares": (24_692, -11),
        "the timber pavilion of Troodos square": (52_293, -12),
        "the CyBC television tower": (56_020, -319),
    },
}


def _routes():
    return [route for data in trainer_page.maps().values() for route in data["routes"]]


def _roadside() -> str:
    return (trainer_page.PAGE.parent / "virtual-ride" / "js" / "roadside.js").read_text(encoding="utf-8")


def _racetrack() -> str:
    return (trainer_page.PAGE.parent / "virtual-ride" / "js" / "racetrack.js").read_text(encoding="utf-8")


def _ground_looks() -> set[str]:
    (looks,) = re.findall(r"GROUND_LOOKS = {(.*?)};", _racetrack(), re.S)
    return set(re.findall(r"(\w+): \['#", looks))


def _laid(route) -> set[str]:
    return {ground["of"] for ground in route.get("grounds", [])}


def _grown() -> set[str]:
    """What the page can grow besides its own three kinds of trees."""
    return set(re.findall(r"^  (\w+): { shape:", _roadside(), re.M))


def _origins() -> dict[str, dict]:
    """Where each route is laid out from: its own origin, else its map's."""
    maps = trainer_page.maps().values()
    return {route["id"]: route.get("origin", data.get("origin")) for data in maps for route in data["routes"]}


def _grades(route) -> list[tuple[float, list[float]]]:
    """A route's grade over each 200 m of it, per cent, and the place of its middle, every 10 m."""
    along = [0.0]
    for a, b in itertools.pairwise(route["pts"]):
        along.append(along[-1] + _km({"lat": a[0], "lon": a[1]}, b) * 1000)
    line, k = [], 0
    for s in range(0, int(along[-1]), 10):
        while along[k + 1] < s:
            k += 1
        a, b = route["pts"][k], route["pts"][k + 1]
        share = (s - along[k]) / (along[k + 1] - along[k] or 1)
        line.append([p + (q - p) * share for p, q in zip(a[:3], b[:3], strict=True)])
    return [((line[i + 20][2] - line[i][2]) / 2, line[i + 10][:2]) for i in range(len(line) - 20)]


# What a sight's data says in words nobody reads: what it is, how it is built, its side, its routes; its name has a test
# of its own
_UNWRITTEN = {
    "type",
    "id",
    "icon",
    "kind",
    "figure",
    "door",
    "windows",
    "cap",
    "way",
    "told",
    "vault",
    "quiet",
    "routes",
    "name",
}


def _written(node):
    """Every word sights and plates have written in the world, whatever key it stands under."""
    if isinstance(node, list):
        for item in node:
            yield from _written(item)
    elif isinstance(node, dict) and not {"ru", "kk", "en"} & set(node):
        for key in node.keys() - _UNWRITTEN:
            yield from _written(node[key])
    elif isinstance(node, dict | str):
        yield node


class MapsTests(SimpleTestCase):
    def test_the_page_loads_every_map_folder_once(self):
        folders = sorted(path.name for path in trainer_page.MAPS.iterdir() if path.is_dir())
        self.assertTrue(folders)
        self.assertEqual(sorted(_listed()), folders)

    def test_a_word_written_in_the_world_is_in_every_language(self):
        """A sign, a canopy, a pylon, whatever its data calls it, is given in ru, kk and en, each in its own letters,
        whatever language the place has it in: a rider in English read the eco-post's roof in Russian, one in Russian
        the Alpen Rose's and Kato Platres' boards in English and the avalanche's in both (#804). Of several inscriptions
        one may stay in another language, the arch's Kazakh wing. One string serves every language only as a logo -- or
        as a colour."""
        foreign = {"ru": "[A-Za-z]", "kk": "[A-Za-z]", "en": "[\u0400-\u04ff]"}

        for folder, data in trainer_page.maps().items():
            plates = [biome.get("plates", []) for route in data["routes"] for biome in route.get("biomes", [])]
            for word in _written([data["landmarks"], plates]):
                with self.subTest(folder, word=word):
                    if isinstance(word, str):
                        self.assertTrue(
                            word in trainer_page.LOGOS or re.fullmatch("#[0-9a-f]{6}", word),
                            "one language's word for all three",
                        )
                        continue
                    self.assertEqual(set(word), set(foreign))
                    for language, text in word.items():
                        lines = text if isinstance(text, list) else [text]
                        self.assertTrue(lines and all(line.strip() for line in lines), language)
                        self.assertFalse(all(re.search(foreign[language], line) for line in lines), (language, text))

    def test_the_maps_load_after_their_registry_and_before_the_route_is_picked(self):
        files, code = trainer_page.local_files(), trainer_page.PAGE.parent / "virtual-ride" / "js"
        listed = [files.index(path) for path in files if path.parent.parent == trainer_page.MAPS]
        # addMap is js/maps.js's; js/race.js picks the route out of ROUTES as it loads
        self.assertLess(files.index(code / "maps.js"), min(listed))
        self.assertLess(max(listed), files.index(code / "race.js"))

    def test_a_map_is_named_after_its_folder(self):
        for folder, data in trainer_page.maps().items():
            self.assertEqual(data["id"], folder)

    def test_a_file_beside_a_map_s_is_the_surroundings_of_a_route_that_keeps_them_apart(self):
        """The page fetches such a file as a ride on its route starts (js/maps.js surroundingsOf); one no route asks
        for would never be read, and a part given in both places would be the file's alone."""
        for folder in _listed():
            path = trainer_page.MAPS / folder
            text = (path / "map.js").read_text(encoding="utf-8")
            routes = json.loads(text[text.index("addMap(") + len("addMap(") : text.rindex(");")])["routes"]
            apart = {route["id"]: route for route in routes if "apart" in route}
            self.assertEqual({file.stem for file in path.glob("*.js")} - {"map"}, set(apart), folder)
            for key, route in apart.items():
                self.assertIs(route["apart"], True, key)
                parts = trainer_page.surroundings(path / f"{key}.js")
                if "light" in route:  # a phone draws it without trouble: js/race.js heavyRoute says nothing of it
                    self.assertLess(len(parts.get("buildings", [])) + len(parts.get("roads", [])), 400, key)
                self.assertTrue(parts, key)
                self.assertFalse(set(parts) & set(route), key)

    def test_a_map_its_routes_and_its_sights_are_named_in_every_language(self):
        for folder, data in trainer_page.maps().items():
            names = [data["name"]]
            names += [route[key] for route in data["routes"] for key in ("name", "desc")]
            names += [sight["name"] for sight in data.get("landmarks", [])]
            for name in names:
                self.assertEqual(set(name), {"ru", "kk", "en"}, folder)
                self.assertTrue(all(isinstance(text, str) and text.strip() for text in name.values()), name)

    def test_a_route_is_a_line_of_points_with_their_heights(self):
        routes = _routes()
        self.assertTrue(routes)
        for route in routes:
            self.assertGreaterEqual(len(route["pts"]), 2, route["id"])
            # a fourth value only where the rider leaves the lane they keep, round a turn on the road or by a corner's
            # apex: how much of the way out to it they ride there
            own = [point[3] for point in route["pts"] if len(point) > 3]
            self.assertTrue(all(-1 <= share < 1 for share in own), route["id"])
            self.assertLess(len(own), len(route["pts"]) / 4, route["id"])
            for point in route["pts"] + route.get("extend", []):
                lat, lon = point[:2]
                self.assertTrue(all(isinstance(n, Real) for n in point), route["id"])
                self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180, route["id"])
                self.assertIn(len(point), (3, 4), route["id"])
            self.assertIsInstance(route.get("oneway", False), bool)
            self.assertIsInstance(route["loop"], bool)
            self.assertIn(route["scenery"], SCENERIES)
            self.assertTrue(route["width"] > 0 and route["lanes"] > 0, route["id"])

    def test_a_route_with_a_climb_has_its_points_close_enough_to_tell_it(self):
        # a street said by its two ends rises evenly between them, whatever it does: the centre and the old town had
        # streets of 1.5 km so. The flat steppe's road to Tuganbay needs no more points than it has
        for route in _routes():
            gaps = [_km({"lat": a[0], "lon": a[1]}, b) * 1000 for a, b in itertools.pairwise(route["pts"])]
            if max(abs(grade) for grade, _ in _grades(route)) > 2:
                self.assertLess(max(gaps), 45, route["id"])

    def test_a_long_climb_is_as_steep_as_its_road_and_not_as_a_relief_s_noise(self):
        # Heights read off a satellite's relief alone hump a road by some metres, and a trainer gives every hump:
        # Medeu had 1.2 km over 10 per cent where there are 90 m, and 12.3 per cent over 200 m of a road of 10.6;
        # Olympus, laid from a track with some relief's heights in it, 5.2 km and 16.2 per cent
        routes = {route["id"]: route for route in _routes()}
        for route, steepest, over_ten_m in (("medeu", 11, 200), ("olympus", 13, 2500)):
            grades = [abs(grade) for grade, _ in _grades(routes[route])]
            self.assertLess(max(grades), steepest, route)
            self.assertLess(sum(grade > 10 for grade in grades) * 10, over_ten_m, route)
        # and it was level there where every relief has the road climb, or climbed where it goes down
        for route, place, low, high in (
            ("olympus", (34.89398, 32.86721), 6, 8),
            ("polis", (35.00227, 32.50594), -7, -5),
        ):
            grade, _ = min(_grades(routes[route]), key=lambda row: _km({"lat": place[0], "lon": place[1]}, row[1]))
            self.assertTrue(low < grade < high, (route, grade))

    def test_every_map_has_routes(self):
        """(the maintainer, 2026-12-14) a city with nothing to ride is not in the menu: Astana and Shymkent stood
        there as "coming soon", and left it until they have routes."""
        for folder, data in trainer_page.maps().items():
            self.assertTrue(data.get("routes"), folder)

    def test_a_route_and_a_sight_are_laid_out_from_a_point_near_them(self):
        # the scene is flat: 50 km north or south of its origin a map's east-west metres are about 1 % off; a route
        # far from its map's others -- a region's lie tens of kilometres apart -- carries its own origin
        for folder, data in trainer_page.maps().items():
            routes = data["routes"]
            for route in routes:
                origin = route.get("origin", data.get("origin"))
                self.assertIsNotNone(origin, f"{route['id']} has no origin, nor has its map")
                self.assertLess(max(_km(origin, point) for point in route["pts"]), 50, route["id"])
            # a sight is drawn from the origin of the route it stands by
            origins = [route.get("origin", data.get("origin")) for route in routes]
            for sight in data.get("landmarks", []):
                self.assertLess(min(_km(origin, (sight["lat"], sight["lon"])) for origin in origins), 50, folder)

    def test_a_map_s_and_a_route_s_mountains_say_how_far_south_they_rise(self):
        ranges = {folder: data["mountains"] for folder, data in trainer_page.maps().items() if "mountains" in data}
        ranges |= {route["id"]: route["mountains"] for route in _routes() if "mountains" in route}
        self.assertTrue(ranges)
        for where, mountains in ranges.items():
            self.assertEqual(set(mountains), {"south"}, where)
            self.assertGreater(mountains["south"], 0, where)

    def test_a_route_s_own_buildings_and_trees_have_their_shape(self):
        # a route's scenery from OpenStreetMap (js/world.js): footprints with a height, rows and woods of trees -- every
        # point a place near the route's origin
        owned = [route for route in _routes() if {"buildings", "trees"} & set(route)]
        self.assertTrue(owned)
        origins = _origins()
        for route in owned:
            for building in route.get("buildings", []):
                self.assertGreater(building["h"], 0, route["id"])
                for part in {"c", "roof"} & set(building):  # its walls' colour, its pitched roof's
                    self.assertRegex(building[part], COLOUR, route["id"])
                kinds = (None, "hall", "home", "stone", "ruin", "greenhouse", "bows", "canopy")
                self.assertIn(building.get("kind"), kinds, route["id"])
                if building.get("kind") in kinds[2:]:  # js/homes.js: one to three floors, or bays of film
                    self.assertTrue(2.5 <= building["h"] <= 9.3, (route["id"], building["h"], building["pts"][0]))
            trees = route.get("trees", {})
            # woods by their leaves where OpenStreetMap gives them, or by what grows there (js/roadside.js GROWS)
            woods = ("woods", "firs", "broad", "leaf", "mixed", *_grown())
            self.assertIn(route.get("broad", "elm"), _grown(), route["id"])  # what its mapped broadleaved trees are
            self.assertLessEqual(set(trees), {"rows", "pts", *woods}, route["id"])
            lines = [(row, 2) for row in trees.get("rows", [])]
            lines += [(wood, 3) for key in woods for wood in trees.get(key, [])]
            lines += [([tree], 1) for tree in trees.get("pts", [])]
            lines += [(building["pts"], 3) for building in route.get("buildings", [])]
            for line, least in lines:
                self.assertGreaterEqual(len(line), least, route["id"])
                for point in line:
                    self.assertEqual(len(point), 2, route["id"])
                    self.assertLess(_km(origins[route["id"]], point), 50, route["id"])

    def test_a_racetrack_says_what_is_laid_on_it_and_what_stands_beside_it(self):
        # js/racetrack.js: rings of ground of a kind it draws, and each thing on a spot of its own by the circuit
        looks = _ground_looks() - SQUARE
        self.assertLessEqual({"asphalt", "gravel"}, looks)
        circuits = [route for route in _routes() if "track" in route or _laid(route) - SQUARE - EITHER]
        self.assertTrue(circuits)
        for route in circuits:
            what, track = route["id"], route.get("track", {})
            self.assertEqual(route["scenery"], "racetrack", what)  # its land is levelled for them (js/world.js)
            self.assertIn("fine", route, what)  # its cells small enough for what is laid on them
            self.assertLessEqual({ground["of"] for ground in route.get("grounds", [])}, looks, what)
            places = [ground["pts"] for ground in route.get("grounds", [])]
            self.assertTrue(all(len(ring) > 2 for ring in places), what)
            named = {"stands", "pits", "gantries", "posts", "boards", "masts", "slopes", "mounds"}
            self.assertLessEqual(set(track), named, what)
            lines = [part["line"] for key in ("stands", "gantries", "mounds") for part in track.get(key, [])]
            lines += [track["pits"]["line"]] if "pits" in track else []
            self.assertTrue(all(len(line) == 2 for line in lines), what)
            places += [*lines, track.get("posts", []), track.get("masts", [])]
            places += [[board[:2] for board in track.get("boards", [])]]
            places += [[corner[:2] for corner in fan] for fan in track.get("slopes", [])]
            origin = _origins()[what]
            self.assertLess(max(_km(origin, place) for place in itertools.chain.from_iterable(places)), 3, what)
            self._stands_and_pits(what, track)
            self.assertTrue(all(gantry["h"] > 5 for gantry in track.get("gantries", [])), what)
            self.assertTrue(all(min(heap["h"], heap["w"]) > 0 for heap in track.get("mounds", [])), what)
            self.assertTrue(all(text and 0 <= bearing < 360 for *_, text, bearing in track.get("boards", [])), what)
            self.assertTrue(all(len(fan) > 2 for fan in track.get("slopes", [])), what)

    def test_a_square_is_one_level_ground_by_the_road_with_its_islands_on_it(self):
        # js/racetrack.js: a square's or a car park's asphalt, and the grass and the paving on it, on any road's land;
        # the ribbons Medeu's were drawn of stood in steps by the road (the maintainer, 2026-12-28)
        self.assertLessEqual(SQUARE, _ground_looks())
        squares = [route for route in _routes() if _laid(route) & SQUARE]
        self.assertTrue(squares)
        for route in squares:
            what, rings = route["id"], [ground["pts"] for ground in route["grounds"]]
            self.assertLessEqual(_laid(route), SQUARE | EITHER, what)
            self.assertNotEqual(route["scenery"], "racetrack", what)  # whose land is level already
            self.assertIn("fine", route, what)  # its cells small enough for what is laid on them
            self.assertTrue(all(len(ring) > 2 for ring in rings), what)
            starts = [{"lat": ring[0][0], "lon": ring[0][1]} for ring in rings]
            self.assertLess(max(min(_km(start, point) for point in route["pts"]) for start in starts), 0.2, what)

    def _stands_and_pits(self, what, track):
        for stand in track.get("stands", []):
            self.assertTrue(stand["base"] > 0 and stand["rows"] > 0 and min(stand["step"]) > 0, what)
            self.assertTrue(stand["section"] > 5 and all(re.fullmatch(COLOUR, c) for c in stand["seats"]), what)
            self.assertEqual(len({"roof", "bank"} & set(stand)), 1, what)  # covered, or before a bank of earth
            self.assertEqual("rooms" in stand, "roof" in stand, what)  # a covered one's, at either end of its back
        blocks = sorted(track.get("pits", {}).get("blocks", []), key=lambda block: block["from"])
        self.assertLessEqual({block["look"] for block in blocks}, {"wing", "tall", "decks", "tower", "corner"}, what)
        self.assertTrue(all(a["to"] <= b["from"] for a, b in itertools.pairwise(blocks)), what)  # none in another
        self.assertTrue(all(b["from"] < b["to"] and b["deep"] > 0 and b["h"] > 4 for b in blocks), what)

    def test_what_stands_round_a_route_has_its_shape(self):
        # roads round it, bridges over it and roads under it, power lines and railways, water (js/surroundings.js):
        # lines of places near the route's origin, each as wide as a road or a river is; its own bridges and tunnels
        # stretches between two of its points, a tunnel's between the ends of its ramps
        routes = [route for route in _routes() if {"roads", "over", "under", "lines", "water"} & set(route)]
        self.assertTrue(routes)
        origins = _origins()
        for route in routes:
            near = origins[route["id"]]
            lines = [(item["pts"], item["w"]) for key in ("roads", "over", "under") for item in route.get(key, [])]
            lines += [(item["pts"], item["w"]) for item in route.get("water", []) if "pts" in item]
            lines += [(item["pts"], 1) for item in route.get("lines", [])]
            alone = [item["pts"] for item in route.get("lines", []) if item["k"] == "power"]  # a tower by itself
            for line, wide in lines:
                self.assertGreaterEqual(len(line), 1 if line in alone else 2, route["id"])
                self.assertTrue(0 < wide <= 60, route["id"])
                for point in line:
                    self.assertLess(_km(near, point), 50, route["id"])
            self.assertLessEqual(
                {item["k"] for item in route.get("lines", [])}, {"power", "minor", "rail"}, route["id"]
            )
            for lake in [item["area"] for item in route.get("water", []) if "area" in item]:
                self.assertGreaterEqual(len(lake), 3, route["id"])
            last = len(route["pts"]) - 1
            for i0, i1 in route.get("bridges", []):
                self.assertTrue(0 <= i0 <= i1 <= last, route["id"])
            for r0, i0, i1, r1, *rest in route.get("tunnels", []):
                # one roof, or more of them over the same cutting, one after another; the ground's rise over it, metres
                more, rise = rest[0] if rest else [], rest[1] if len(rest) > 1 else 0
                roofs = [[i0, i1], *more]
                self.assertTrue(isinstance(r0, int) and isinstance(r1, int) and 0 <= rise <= 20, (route["id"], r0))
                self.assertTrue(0 <= r0 < i0 and roofs[-1][1] < r1 <= last, (route["id"], r0))
                self.assertTrue(all(a <= b for a, b in roofs), (route["id"], roofs))
                self.assertTrue(all(a[1] < b[0] for a, b in itertools.pairwise(roofs)), (route["id"], roofs))
            for r0, r1 in route.get("flyovers", []):  # the land goes on under a bridge of its own within
                self.assertTrue(0 <= r0 < r1 <= last, route["id"])
                self.assertTrue(any(r0 < i0 <= i1 < r1 for i0, i1 in route["bridges"]), (route["id"], r0))
            for key in {"concrete", "kerb"} & set(route):
                self.assertRegex(route[key], COLOUR, route["id"])
            self.assertTrue(0 <= route.get("parapet", 0) <= 3, route["id"])

    def test_a_road_s_place_says_a_third_number_only_where_its_height_is_told(self):
        # a road under the route may say at each of its points how many metres under the land it lies there; a street's
        # flyover the route turns under, and a road going on to its foot, their heights above the sea
        for route in _routes():
            deep = [road["pts"] for road in route.get("under", []) if len(road["pts"][0]) == 3]
            high = [road["pts"] for road in route.get("over", []) if len(road["pts"][0]) == 3]
            high += [road["pts"] for road in route.get("roads", []) if road.get("ahead") and len(road["pts"][0]) == 3]
            heights = [point[2] for point in route["pts"]]
            for told, (low, top) in ((deep, (0, 10)), (high, (min(heights) - 20, max(heights) + 20))):
                self.assertTrue(all(len(p) == 3 and low <= p[2] <= top for pts in told for p in pts), route["id"])
            lines = [item["pts"] for key in ("roads", "over", "under", "lines") for item in route.get(key, [])]
            lines += [item["pts"] for item in route.get("water", []) if "pts" in item]
            plain = {len(point) for line in lines if line not in deep and line not in high for point in line}
            self.assertLessEqual(plain, {2}, route["id"])

    def _stretch(self, route: dict, item: dict) -> None:
        """A stretch's two places are numbers of the route's points (js/roadside.js), the first before the second: one
        the wrong way round or past the last point would stand along the whole route."""
        places = (item["from"], item["to"])
        self.assertTrue(all(isinstance(place, Real) for place in places), (route["id"], item))
        last = len(route["pts"]) - (0 if route["loop"] else 1)  # a loop closes past its last point
        self.assertTrue(0 <= places[0] < places[1] <= last, (route["id"], item))

    def test_a_road_s_marks_and_shoulders_are_said_from_its_start_on(self):
        for route in _routes():
            for key, wide in (("marks", {2}), ("sides", {3, 4})):
                rows = route.get(key, [])
                starts = [row[0] for row in rows]
                self.assertLessEqual({len(row) for row in rows}, wide, (route["id"], key))
                self.assertEqual(starts, sorted(set(starts)), (route["id"], key))
                self.assertTrue(not rows or (starts[0] == 0 and starts[-1] < len(route["pts"])), (route["id"], key))
            for _, look in route.get("marks", []):
                known = {"lanes", "oneway", "edge", "strip", "centre", "road", "smooth"}
                self.assertLessEqual(set(look), known, route["id"])
                self.assertTrue("smooth" not in look or "road" in look, route["id"])  # drawn of its own colour
                one_way = look.get("oneway", route.get("oneway"))
                self.assertTrue("strip" not in look or (one_way and 0 < look["strip"] < 0.5), route["id"])
                self.assertIn(look.get("centre"), (None, "dash", "line", "double"), route["id"])
            for row in route.get("sides", []):
                self.assertTrue(all(0 <= wide <= 8 for wide in row[1:3]), (route["id"], row))
                self.assertRegex(row[3] if len(row) > 3 else "#000000", COLOUR, (route["id"], row))
            # what a land of its own is cut finer on, and coloured by (js/land.js), under its woods too
            # (a racetrack's own ground is level: no relief of its own)
            relief = {"land"} if route["scenery"] == "racetrack" else {"land", "relief"}
            self.assertTrue("fine" not in route or relief <= set(route), route["id"])
            under = route.get("land", {}).get("woods", {})
            self.assertLessEqual(set(under), set(route.get("trees", {})) - {"rows", "pts"}, route["id"])
            fields = route.get("land", {}).get("fields", [])
            colours = [*under.values(), *(colour for colour, _ in fields)]
            self.assertTrue(all(re.fullmatch(COLOUR, colour) for colour in colours), route["id"])
            self.assertTrue(all(len(ring) > 2 for _, ring in fields), route["id"])

    def test_what_covers_a_land_fills_its_cells(self):
        """Away from the road a land has the colours of what covers it (js/land.js landCover): a row short of a cell
        would draw every hill under it askew."""
        covered = [(route["id"], route["land"]["cover"]) for route in _routes() if "cover" in route.get("land", {})]
        self.assertTrue(covered)
        for name, cover in covered:
            rows = [re.findall(r"(\d*)([.a-z])", row) for row in cover["runs"]]
            self.assertEqual(len(rows), cover["lat"][2], name)
            self.assertEqual({sum(int(n or 1) for n, _ in row) for row in rows}, {cover["lon"][2]}, name)
            self.assertTrue(all(re.fullmatch(COLOUR, colour) for colour in cover["c"]), name)
            used = {ord(kind) - ord("a") for row in rows for _, kind in row if kind != "."}
            self.assertEqual(used, set(range(len(cover["c"]))), name)

    def test_the_other_half_of_a_dual_road_is_said_from_place_to_place(self):
        # js/roadside.js "other": on the left of a one-way route, so many metres past its edge and so wide, or apart
        dual = [route for route in _routes() if "other" in route]
        self.assertTrue(dual)
        for route in dual:
            rows = route["other"]
            starts = [row[0] for row in rows]
            marks = [[0, {}], *route.get("marks", [])]
            for at, gap, *_ in rows:  # the whole route one way, or the road as it is marked there
                mark = [look for start, look in marks if start <= at][-1]
                self.assertTrue(gap is None or mark.get("oneway", route.get("oneway")), (route["id"], at))
            self.assertEqual(starts, sorted(set(starts)), route["id"])
            self.assertTrue(starts[0] >= 0 and starts[-1] <= len(route["pts"]) - 1, route["id"])
            self.assertTrue(rows[0][1] is None or rows[0][3]["lanes"], route["id"])  # the later looks go on from it
            for _, gap, *rest in rows:
                if gap is None:
                    self.assertEqual(rest, [], route["id"])
                    continue
                wide, look, up = rest[0], rest[1] if len(rest) > 1 else None, rest[2] if len(rest) > 2 else 0
                self.assertTrue(0 <= gap <= 60 and 3 <= wide <= 30 and 0 <= up <= 12, (route["id"], rest))
                self.assertLessEqual(
                    set(look or {}), {"lanes", "edge", "strip", "centre", "road", "c", "by"}, route["id"]
                )

    def test_what_runs_along_a_route_s_road_is_of_a_kind_the_page_draws(self):
        lists = re.findall(r"EDGES(?: = |, ){(.*)}", _roadside() + _racetrack())
        kinds = {kind for each in lists for kind in re.findall(r"(\w+): edge", each)}
        self.assertLessEqual({"rail", "cut", "blocks", "fence", "path", "paint", "kerb", "zebra"}, kinds)
        origins = _origins()
        for route in _routes():
            for edge in route.get("edges", []):
                self.assertIn(edge["k"], kinds, route["id"])
                if "pts" in edge:  # along a line of its own
                    self.assertFalse({"side", "from", "to"} & set(edge), (route["id"], edge["k"]))
                    self.assertTrue(all(_km(origins[route["id"]], point) < 50 for point in edge["pts"]), route["id"])
                else:
                    self._stretch(route, edge)
                    self.assertTrue(edge["side"] in (1, -1) and isinstance(edge["off"], Real), (route["id"], edge))
                    if edge["off"] < 0 or edge.get("past"):  # short of a dual road's other half, or beyond it
                        self.assertTrue(edge["side"] == -1 and "other" in route, (route["id"], edge))

    def test_no_wall_fence_or_post_along_a_line_of_its_own_stands_on_a_route_s_asphalt(self):
        # the churchyard's wall of Agia Marina began on the road's axis, in the lane of one riding the other way (#812)
        stood = 0
        for route in _routes():
            for edge in route.get("edges", []):
                if "pts" not in edge or edge["k"] not in ("wall", "fence", "hedge", "posts", "rail"):
                    continue
                (lat, lon), stood = edge["pts"][0], stood + 1
                kx = 111320 * math.cos(math.radians(lat))
                line, road = ([((p[1] - lon) * kx, (p[0] - lat) * 111195) for p in row["pts"]] for row in (edge, route))
                reach = sum(math.dist(a, b) for a, b in itertools.pairwise(line)) + 60
                near = [(k, a, b) for k, (a, b) in enumerate(itertools.pairwise(road)) if math.hypot(*a) < reach]
                for a, b in itertools.pairwise(line):
                    n = math.ceil(math.dist(a, b)) or 1
                    for x, y in ((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)):
                        off, k = min(((_off((x, y), c, d), k) for k, c, d in near), default=(math.inf, 0))
                        wide = next((w for r0, r1, w, *_ in route.get("narrow", []) if r0 <= k <= r1), route["width"])
                        self.assertGreater(off, wide / 2, (route["id"], edge["k"], edge["pts"][0]))
        self.assertGreater(stood, 100)

    def test_an_edge_says_what_its_kind_is_drawn_by(self):
        def named(what: str) -> set[str]:
            body = re.findall(rf"\b{what} = {{\n(.*?)^}};", _roadside(), re.M | re.S)[0]
            return set(re.findall(r"^  (\w+): (?:\(\)|\w+) =>", body, re.M))

        faces = {
            "wall": named("WALL_FACES"),
            "fence": named("FENCES"),
            "hedge": {"flowers", "blossom"} & named("WALL_FACES"),
        }
        faces["layby"] = _ground_looks()
        faces["chevrons"] = {"hump"}  # a board before a hump
        faces["zebra"] = {"lines"}  # two dashed lines, at a crossroads with lights
        self.assertLessEqual({"stone", "ashlar", "flowers", "tyres", "mural", "cast"}, faces["wall"])
        self.assertLessEqual({"sheet", "mesh", "bars", "boards"}, faces["fence"])
        for route in _routes():
            for edge in route.get("edges", []):
                what = (route["id"], edge)
                self.assertIn(edge.get("of"), {None, *faces.get(edge["k"], ())}, what)
                if edge.get("h") == "rim":  # up to the rim of the cutting it stands in
                    cuttings = [(row[0], row[3]) for row in route["tunnels"]]
                    self.assertTrue(any(r0 <= edge["from"] < edge["to"] <= r1 for r0, r1 in cuttings), what)
                if edge["k"] == "hatch":
                    wide = edge["w"] if isinstance(edge["w"], list) else [edge["w"]]  # or a list of them along it
                    self.assertTrue(len(edge["c"]) == 2 and min(wide) > 0, what)
                    first, second = (int(c[1:3], 16) for c in edge["c"])
                    if first > 180 > 130 > second:  # white paint on asphalt: half of it at most, as on film
                        self.assertGreaterEqual(edge.get("part", 0.27), 0.5, what)
                if edge.get("of") == "mural":  # its ground's colour and at least one more
                    self.assertTrue(isinstance(edge["c"], list) and len(edge["c"]) > 1, what)
                if edge["k"] in ("paint", "kerb", "rubber", "layby"):
                    self._band(edge, what)
                if edge["k"] == "vault":
                    self.assertTrue(edge["w"] > 0 and edge["h"] > 0, what)

    def test_each_way_s_traffic_light_stands_alone_before_its_own_crossing(self):
        # OpenStreetMap has a point for each way of one crossing, and a pair of poles stood at every one: on the climb
        # to Medeu two and three in a row, and no zebra by any (the maintainer, #802). Each light is one way's, its
        # crossing -- a zebra, or a crossroads' two dashed lines -- within 50 m ahead of it, the next such light far on
        lit = 0
        for route in [route for route in _routes() if route.get("signals")]:
            (lat, lon), pts = route["signals"][0][:2], route["pts"]
            kx = 111195 * math.cos(math.radians(lat))

            def flat(p, lat=lat, lon=lon, kx=kx):
                return (p[1] - lon) * kx, (p[0] - lat) * 111195

            def place(number, pts=pts):
                (a, b), part = (flat(p) for p in pts[int(number) : int(number) + 2]), number % 1
                return a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part

            zebras = [place((e["from"] + e["to"]) / 2) for e in route["edges"] if e["k"] == "zebra"]
            for at, light in enumerate(route["signals"]):
                self.assertGreaterEqual(len(light), 3, (route["id"], light, "one way's or both's? Look at the place"))
                self.assertIn(light[3] if len(light) > 3 else None, {None, "walkers", "main"}, (route["id"], light))
                here, way = flat(light), (math.sin(math.radians(light[2])), math.cos(math.radians(light[2])))

                def ahead(p, here=here, way=way):
                    return (p[0] - here[0]) * way[0] + (p[1] - here[1]) * way[1]

                on = here[0] + 30 * way[0], here[1] + 30 * way[1]
                if min(_off(on, flat(a), flat(b)) for a, b in itertools.pairwise(pts)) < 8:  # else the route turns off
                    there = [p for p in zebras if 0 < ahead(p) < 50 and math.dist(p, here) < 52]
                    self.assertTrue(there, (route["id"], light, "no crossing ahead"))
                for other in route["signals"][at + 1 :]:
                    same = abs((light[2] - other[2] + 180) % 360 - 180) < 60
                    self.assertTrue(not same or math.dist(here, flat(other)) > 60, (route["id"], light, other))
                lit += 1
        self.assertGreater(lit, 40)

    def test_a_bend_s_boards_of_arrows_are_red_and_white_on_every_route(self):
        # as the traffic rules have them, whatever a film shows: above Big Almaty Lake they had gone black on yellow
        # (the maintainer, 2026-12-28)
        (usual,) = re.findall(r"function edgeChevrons.*\n.*concat\(e\.c \|\| \['(#\w+)', '(#\w+)'\]\)", _roadside())
        boards = [("the usual", usual)]
        for route in _routes():
            self.assertNotIn("boards", route.get("rails", {}), route["id"])
            boards += [(route["id"], e["c"]) for e in route.get("edges", []) if e["k"] == "chevrons" and "c" in e]
        self.assertGreater(len(boards), 20)
        for what in boards:
            red, white = sorted(([int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in what[1]), key=min)
            self.assertTrue(red[0] > 160 and max(red[1:]) < red[0] / 2 and min(white) > 200, what)

    def test_a_road_s_rails_are_black_and_white_and_its_concrete_blocks_as_they_are_in_life(self):
        # a steel rail as the traffic rules have it, whatever a film shows: black paint fades to yellow and white does
        # not, so some on the way to the Cosmostation were drawn yellow and white (the maintainer, 2026-12-31). Concrete
        # blocks as the film has them: the ones by the mudflow dam there are yellow and black, and were made black and
        # white with the rails (the maintainer, 2027-01-01). A rail and a block have more of their first colour
        white, yellows = 0, Counter()
        for route in _routes():
            for edge in [e for road in (route, *route.get("roads", [])) for e in road.get("edges", [])]:
                banded = edge["k"] == "pipe" and isinstance(edge.get("c"), list)  # a barrier of pipes, in two colours
                if not (banded or edge["k"] in ("rail", "blocks")) or "c" not in edge:
                    continue
                what, told = (route["id"], edge), edge["c"] if isinstance(edge["c"], list) else [edge["c"]]
                colours, concrete = [[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in told], edge["k"] == "blocks"
                yellow = [green - blue >= 60 for _, green, blue in colours]  # bare steel and brown wood are not
                self.assertTrue(not any(yellow) or (concrete and yellow == [True, False]), what)
                if banded:
                    continue
                if len(colours) == 1 or max(abs(a - b) for a, b in zip(*colours, strict=True)) < 20:
                    # bare, a block's ends a shade darker; a rail whitewashed on a film is no bare one, but painted
                    self.assertTrue(concrete or min(map(max, colours)) < 190, what)
                    continue
                first, second = colours
                if first[0] > 2 * max(first[1:]):  # a railing in red and white, so much of each
                    self.assertTrue(min(second) > 200 and edge["stripes"] == [1, 1], what)
                    continue
                self.assertTrue((yellow[0] or min(first) > 200) and max(second) < 60, what)
                white += not yellow[0]
                yellows[route["id"]] += yellow[0]
        self.assertGreater(white, 20)
        # the yellow ones of the dam's road and of the Eastern Bypass, which three routes ride
        for route, rows in {"kosmostantsiya": 16, "granfondo-big": 7, "shirokaya-shchel": 7, "small-ring": 7}.items():
            self.assertGreaterEqual(yellows[route], rows, route)

    def _band(self, edge, what):
        # a racetrack's: paint and a kerb on the road's shoulder, never on the road itself, or, as its tyre marks do,
        # along a line of their own; paint may widen or narrow from its start to its end, to a point too: a hump's teeth
        wide = edge["w"] if isinstance(edge["w"], list) else [edge["w"]]
        if edge["k"] == "layby":  # laid out of the road's edge and back to it
            self.assertTrue("of" in edge and len(wide) > 2 and edge["off"] == wide[0] == wide[-1] == 0, what)
            self.assertGreater(min(wide[1:-1]), 0, what)
            return
        self.assertTrue(min(wide) >= 0 < max(wide) and edge.get("off", 0) >= 0, what)
        self.assertTrue(len(wide) == 1 or edge["k"] == "paint", what)
        if edge["k"] == "rubber":
            self.assertTrue(0 < edge.get("dark", 1) <= 1 and "pts" in edge, what)
        else:  # a kerb's slabs of two colours by turns, and the paint behind them
            self.assertEqual(len(edge["c"]) if isinstance(edge["c"], list) else 1, 3 if edge["k"] == "kerb" else 1)

    def test_what_stands_by_the_other_half_begins_where_there_is_one(self):
        # or, for what grows on a median, where the route rides both halves: a left shoulder of the median's colour
        for route in _routes():
            for item in [*route.get("edges", []), *route.get("plants", [])]:
                if item.get("past") or item.get("off", 0) < 0 or item.get("median"):
                    key = "other" if "other" in route or not item.get("median") else "sides"
                    row = [row for row in route[key] if row[0] <= item["from"]][-1]
                    self.assertIsNotNone(row[1] if key == "other" else row[3], (route["id"], item))

    def test_what_grows_by_a_route_s_road_is_of_a_kind_the_page_grows(self):
        grows = _grown() | {"p", "d", "s"}
        self.assertLessEqual({"pine", "olive", "bush"}, grows)
        origins = _origins()
        for route in _routes():
            for stretch in route.get("plants", []):
                self._stretch(route, stretch)
                self.assertIn(stretch.get("side"), (None, 1, -1), route["id"])
                self.assertFalse(stretch.get("median") and "side" in stretch, route["id"])
                for kind, many, near, far, *_ in stretch["grow"]:
                    self.assertTrue(kind in grows and many > 0 and 0 <= near <= far, (route["id"], stretch))
            for grove in route.get("groves", []):
                self.assertTrue(grove["k"] in grows and len(grove["pts"]) > 2, (route["id"], grove["k"]))
                self.assertRegex(grove.get("ground", "#000000"), COLOUR, route["id"])
                self.assertIn(grove.get("wild"), (None, True), route["id"])
            for lat, lon, kind, *_ in route.get("lone", []):
                self.assertTrue(kind in grows and _km(origins[route["id"]], (lat, lon)) < 50, (route["id"], kind))

    def test_a_map_s_relief_is_a_whole_grid_of_heights_round_its_routes(self):
        # SRTM heights by latitude and longitude (js/maps.js): rows from the north, every one there, each a height a
        # place on land can have, and the grid wide enough to hold every route of the map with 20 km to spare
        reliefs = {folder: data for folder, data in trainer_page.maps().items() if "relief" in data}
        self.assertTrue(reliefs)
        for folder, data in reliefs.items():
            (north, dlat, rows), (west, dlon, cols) = data["relief"]["lat"], data["relief"]["lon"]
            heights = data["relief"]["h"]
            self.assertTrue(dlat < 0 < dlon, folder)
            self.assertEqual(len(heights), rows * cols, folder)
            self.assertTrue(all(isinstance(h, Real) and -430 <= h <= 8849 for h in heights), folder)
            south, east = north + dlat * (rows - 1), west + dlon * (cols - 1)
            for route in data["routes"]:
                for lat, lon, *_ in route["pts"]:
                    self.assertTrue(south + 0.18 < lat < north - 0.18 and west + 0.25 < lon < east - 0.25, route["id"])
            # a detail grid: whole, on a finer step, inside the map's own
            for grid in data["relief"].get("detail", []):
                (n, dla, nr), (w, dlo, nc) = grid["lat"], grid["lon"]
                self.assertEqual(len(grid["h"]), nr * nc, folder)
                self.assertTrue(all(isinstance(h, int) and -430 <= h <= 8849 for h in grid["h"]), folder)
                self.assertTrue(dla < 0 < dlo and abs(dla) < abs(dlat) and dlo < dlon, folder)
                self.assertTrue(south < n + dla * (nr - 1) < n < north and west < w < w + dlo * (nc - 1) < east, folder)

    def test_a_route_s_own_relief_lies_within_its_map_s_and_round_its_road(self):
        """js/land.js: the land a route is ridden through, on a finer step; a detail of it gives the ground along the
        road alone, by "spans": a row, a column, a height, then how much each next one differs."""
        for data in trainer_page.maps().values():
            for route in data["routes"]:
                if "relief" not in route:
                    continue
                grids = [route["relief"], *route["relief"].get("detail", [])]
                # what the far land beyond it goes on as: its map's, or a made-up route's own, out to the haze
                if "relief" not in data:
                    self.assertIn("biomes", route, route["id"])
                    self.assertGreater(_least_reach_km(route), 9, route["id"])
                for finer, grid in enumerate(grids):
                    (north, dlat, rows), (west, dlon, cols) = grid["lat"], grid["lon"]
                    outer = grids[0] if finer else data.get("relief", grid)
                    self.assertTrue(dlat < 0 < dlon and (outer is grid or dlon < outer["lon"][1]), route["id"])
                    self.assertLessEqual(north, outer["lat"][0], route["id"])
                    self.assertGreaterEqual(west, outer["lon"][0], route["id"])
                    heights = grid.get("h") or []
                    self.assertIn(len(heights), (0, rows * cols), route["id"])
                    for row, column, first, *steps in grid.get("spans", []):
                        self.assertTrue(0 <= row < rows and 0 <= column and column + len(steps) < cols, route["id"])
                        heights += itertools.accumulate(steps, initial=first)
                    self.assertTrue(heights and all(-430 <= h <= 8849 for h in heights), route["id"])
                (north, dlat, rows), (west, dlon, cols) = route["relief"]["lat"], route["relief"]["lon"]
                for lat, lon, *_ in route["pts"]:
                    self.assertTrue(north + dlat * (rows - 1) < lat < north, route["id"])
                    self.assertTrue(west < lon < west + dlon * (cols - 1), route["id"])

    def test_a_sight_stands_at_a_place(self):
        for folder, data in trainer_page.maps().items():
            for sight in data.get("landmarks", []):
                self.assertIsInstance(sight["type"], str, folder)
                self.assertTrue(-90 <= sight["lat"] <= 90 and -180 <= sight["lon"] <= 180, sight["type"])
                self.assertGreater(sight["r"], 0, sight["type"])

    def test_a_building_of_parts_has_each_part_s_outline_height_and_colours(self):
        # the Almaty Museum of Arts on Granfondo: OpenStreetMap's building:part, limestone and aluminium, 3 to 12 m
        parts = [
            sight
            for data in trainer_page.maps().values()
            for sight in data.get("landmarks", [])
            if sight["type"] == "building" and "parts" in sight
        ]
        self.assertIn("Almaty Museum of Arts", [s["name"]["en"].removeprefix("the ") for s in parts])
        for sight in parts:
            for part in sight["parts"]:
                self.assertGreaterEqual(len(part["outline"]), 3)
                self.assertGreater(part["h"], 0)
                self.assertRegex(part["c"], r"^#[0-9a-f]{6}$")

    def test_every_route_is_a_loop(self):
        # (the maintainer, 2026-12-05) no route from one place to another: each is ridden round, or there and back,
        # lap after lap -- the page knows no other kind
        self.assertEqual([route["id"] for route in _routes() if route.get("loop") is not True], [])

    def test_a_ring_ridden_either_way_is_one_road_both_ways_and_says_its_order_in_every_language(self):
        """(the maintainer, 2026-12-27) A ring "both_ways" (js/maps.js) is the same road ridden either way round: none
        that goes out and back, by a one-way road or a dual one's half, whose way back runs elsewhere. Its words for the
        other way, where its own tell an order, are as whole: every language, its length and climb put in."""
        both = {route["id"]: route for route in _routes() if route.get("both_ways")}
        self.assertEqual(
            set(both),
            {r["id"] for r in _kids()} | {"polis", "sokol"},
            "a ring more: its crossings looked at either way?",
        )
        for key, route in both.items():
            with self.subTest(route=key):
                self.assertIs(route["loop"], True)
                self.assertFalse(route.get("oneway") or route.get("other"))
                self.assertFalse([look for _, look in route.get("marks", []) if look.get("oneway")])
                self.assertFalse([point for point in route.get("points", []) if point.get("way")])
                other = route.get("other_way", {})
                self.assertLessEqual(set(other), {"desc", "event"})
                said = [(other.get("desc"), route["desc"]), (other.get("event", {}).get("way"), route["event"]["way"])]
                for text, own in [pair for pair in said if pair[0]]:
                    self.assertEqual(set(text), {"ru", "kk", "en"})
                    for lang, words in text.items():
                        self.assertNotEqual(words, own[lang])
                        self.assertEqual(set(re.findall(r"\{(\w+)\}", words)), set(re.findall(r"\{(\w+)\}", own[lang])))

    def test_a_route_s_key_is_its_own_across_every_map_and_one_the_site_takes(self):
        keys = [key for r in _routes() for key in ([r["id"], r["id"] + REVERSE] if r.get("both_ways") else [r["id"]])]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertLessEqual(RIDDEN, set(keys), "a route already ridden lost its key, and its records with it")
        # the API saves a ride, a group race and a position only under a key like these
        self.assertEqual([key for key in keys if not re.fullmatch(_ROUTE, key)], [])

    def test_every_route_carries_its_way_and_finish_for_an_event_on_it(self):
        # "Add event" writes a ride's or a race's words round them in every language: the way, the route's length and
        # climb put in, and where it finishes
        for route in _routes():
            event = route["event"]
            self.assertEqual(set(event), {"way", "finish"}, route["id"])
            for part in ("way", "finish"):
                self.assertEqual(set(event[part]), {"ru", "kk", "en"}, route["id"])
                self.assertTrue(all(text.strip() for text in event[part].values()), route["id"])
            for text in event["way"].values():
                self.assertLessEqual(set(re.findall(r"\{(\w+)\}", text)), {"km", "climb"}, (route["id"], text))
            self.assertFalse(any("{" in text for text in event["finish"].values()), route["id"])

    def test_the_lead_names_the_buttons_that_start_a_ride_alone_and_one_together(self):
        # it said only "Start", while a ride together or a race is ridden from its card's "Go to the start"
        texts = trainer_page.texts()
        for lang in ("ru", "kk", "en"):
            for button in ("start", "mp.toStart"):
                self.assertIn(texts[lang][button], texts[lang]["lead"], (lang, button))

    def test_a_ride_s_and_a_race_s_event_carry_the_route_and_no_start_of_their_own(self):
        """The start is the event's schedule's, read from its rides when shown (issue #614): the words name none."""
        texts = trainer_page.texts()
        for lang in ("ru", "kk", "en"):
            for kind in ("ride", "race"):
                text = texts[lang][f"ev.{kind}Text"]
                for part in ("{name}", "{way}", "{finish}", "{wind}", "{join}"):
                    self.assertIn(part, text, (lang, kind))
                for part in ("{time}", "{link}"):
                    self.assertNotIn(part, text, (lang, kind))
                self.assertIn("{name}", texts[lang][f"ev.{kind}Title"], (lang, kind))
            # a race says how it starts and, on a loop, whose laps
            self.assertIn("{how}", texts[lang]["ev.raceText"], lang)
            self.assertIn("{laps}", texts[lang]["ev.raceText"], lang)

    def test_kyrbaltabay_turns_round_on_its_road_and_the_road_goes_on_past_each_turn(self):
        # it turned round a loop twice the road's width, drawn as a ring where the road goes straight on
        route = next(r for r in _routes() if r["id"] == "kyrbaltabay-tuganbay")
        # the rider keeps their lane but round its two turns, where they come to the route's own line and back
        turning = [i for i, p in enumerate(route["pts"]) if len(p) > 3]
        runs = sum(1 for i in turning if i - 1 not in turning)
        self.assertEqual((min(route["pts"][i][3] for i in turning), runs), (0, 2))
        onward = [r for r in route["roads"] if r.get("onward")]
        self.assertEqual([(r["w"], r["lanes"]) for r in onward], [(route["width"], route["lanes"])] * 2)
        kx = 111320 * math.cos(math.radians(route["pts"][0][0]))
        for road in onward:
            length = sum(
                math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 111195) for a, b in itertools.pairwise(road["pts"])
            )
            self.assertGreater(length, 1000)

    def test_the_cosmostation_turns_round_a_circle_where_its_road_ends(self):
        # its road, drawn along a turn from edge to edge of its 7 m, broke into triangles at the top: a turning circle
        # there, its asphalt round the rider's way, and no road on past it
        route = next(r for r in _routes() if r["id"] == "kosmostantsiya")
        ((lat, lon, radius),) = route["circles"]
        kx = 111320 * math.cos(math.radians(lat))
        off = [math.hypot((p[1] - lon) * kx, (p[0] - lat) * 111195) for p in route["pts"]]
        inside = [i for i, d in enumerate(off) if d < radius - route["width"] / 2]
        # one run of points round it, the rider on the right lane all the way, the asphalt beyond the road's edge
        self.assertEqual(sum(1 for i in inside if i - 1 not in inside), 1)
        self.assertEqual({len(route["pts"][i]) for i in inside}, {3})
        self.assertGreater(len(inside), 50)
        onward = [r for r in route["roads"] if r.get("onward")]
        self.assertEqual(len(onward), 1)  # past its start only
        far = [math.hypot((q[1] - lon) * kx, (q[0] - lat) * 111195) for q in onward[0]["pts"]]
        self.assertGreater(min(far), 1000)

    def test_level_places_by_the_way_to_the_cosmostation_lie_level_with_its_road(self):
        # its relief had the height of the trees' tops there: where the maintainer's films have the visitor centre's car
        # park (13.1 km) and a yard with wooden houses round it (16.4 km) stood a mound 4 m high and a bank of 12
        # (review, 2026-12-27)
        route = next(r for r in _routes() if r["id"] == "kosmostantsiya")
        pts, spans = route["pts"], [(grid, span) for grid in route["relief"]["detail"] for span in grid["spans"]]
        kx = 111320 * math.cos(math.radians(pts[0][0]))
        for lat, lon in ((43.10205, 76.94442), (43.0831, 76.9736)):
            over = []
            for grid, (row, column, *steps) in spans:
                for k, height in enumerate(itertools.accumulate(steps)):
                    at = grid["lat"][0] + row * grid["lat"][1], grid["lon"][0] + (column + k) * grid["lon"][1]
                    if math.hypot((at[1] - lon) * kx, (at[0] - lat) * 111195) < 41:
                        road = min(pts, key=lambda p: math.hypot((p[1] - at[1]) * kx, (p[0] - at[0]) * 111195))
                        over.append(height - road[2])
            with self.subTest(at=(lat, lon)):
                self.assertGreater(len(over), 1)
                self.assertLess(max(over), 6, over)  # 9 by the car park and 17 in the yard before

    def test_no_house_stands_for_the_pipeline_s_tower_by_the_lake_s_dam(self):
        # the water pipeline's tower at 23.7 km, a grey box on a narrower shaft in the maintainer's films, stood as a
        # block of flats with windows (review, 2026-12-27)
        route = next(r for r in _routes() if r["id"] == "kosmostantsiya")
        tower = next(s for s in trainer_page.maps()["almaty"]["landmarks"] if s["type"] == "watertower")
        self.assertTrue(tower["square"])
        self.assertTrue(route["buildings"])
        self.assertFalse(self._within(20, tower, (p for b in route["buildings"] if b["h"] > 10 for p in b["pts"])))

    def test_no_track_the_films_do_not_show_ends_on_the_bank_by_the_mudflow_dam_s_road(self):
        # the way down to the dam's bowl from the road of before the dam ended in the bank by the hairpin at 12.26 km:
        # the end of its fill stood out of the grass, a brown patch. The new dam's own way to its intake alone goes off
        # there, from the road itself (#802)
        route = next(r for r in _routes() if r["id"] == "kosmostantsiya")
        bend, line = {"lat": 43.10115, "lon": 76.93451}, [p[:2] for p in route["pts"]]
        ways = [r["pts"] for r in route["roads"] if self._within(30, bend, r["pts"])]
        self.assertEqual([pts[-1] for pts in ways], [[43.10175, 76.934404]])
        self.assertLess(min(_off(ways[0][0], a, b) for a, b in itertools.pairwise(line)), 1e-5)

    def test_the_cosmostation_s_road_lies_where_the_picture_from_above_has_it(self):
        # 3 to 7 m off there, what the map sets by the road stood apart from it or on it: the viewpoint by the Big
        # Almaty Lake, the park checkpoint's booth, the walls above Kommunalnik; its bend turned in one point (#809)
        seen = [(43.117771, 76.911649), (43.117591, 76.911764), (43.089094, 76.96173), (43.083179, 76.974337)]
        seen += [(43.083219, 76.974706), (43.081071, 76.989769), (43.05659, 76.979258), (43.056535, 76.97895)]
        seen += [(43.056495, 76.978876), (43.055889, 76.969515)]
        route = next(r for r in _routes() if r["id"] == "kosmostantsiya")
        kx, half = 111320 * math.cos(math.radians(route["pts"][0][0])), len(route["pts"]) // 2
        line = [(p[1] * kx, p[0] * 111195) for p in route["pts"]]
        for lat, lon in seen:
            for way in (line[:half], line[half:]):
                with self.subTest(at=(lat, lon), back=way[0] != line[0]):
                    off = min(_off((lon * kx, lat * 111195), a, b) for a, b in itertools.pairwise(way))
                    self.assertLess(off, 1.5)
        # what turned off it there still does: a track was left 7 m short of the asphalt, its end a raw block (review)
        turnings = [(43.124327, 76.907764), (43.118349, 76.911247), (43.11654, 76.91243), (43.11516, 76.913332)]
        turnings += [(43.114646, 76.913709), (43.083192, 76.974253), (43.056586, 76.979187), (43.0562, 76.966882)]
        # and three that ended 10 to 13 m beside the asphalt they join (#802)
        turnings += [(43.084766, 76.971778), (43.094709, 76.953432), (43.141009, 76.902403)]
        ends = [p for road in route["roads"] for p in (road["pts"][0], road["pts"][-1])]
        for lat, lon in turnings:
            with self.subTest(turning=(lat, lon)):
                self.assertLess(min(math.hypot((p[1] - lon) * kx, (p[0] - lat) * 111195) for p in ends), 1)
        # nor does the bend on to the bridge at 19.4 km turn by 31 degrees in one point, nor by 63 the track by the
        # viewpoint over the lake: the gravel of its one leg lay across the other (review)
        x, y = 76.992285 * kx, 43.0806 * 111195
        bend = [p for p in line[:half] if math.hypot(p[0] - x, p[1] - y) < 16]
        track = next(road["pts"] for road in route["roads"] if road["pts"][0] == [43.056586, 76.979187])
        for pts in (bend, [(p[1] * kx, p[0] * 111195) for p in track]):
            ways = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in itertools.pairwise(pts)]
            self.assertGreater(len(ways), 5)
            self.assertLess(max(abs(math.degrees(b - a)) for a, b in itertools.pairwise(ways)), 25)

    def test_the_plain_of_polis_by_the_sea_has_its_villages_greenhouses_and_orchards(self):
        # the road's 25 km by the sea ran through bare straw, 316 houses within 300 m of it: the open outlines and the
        # satellite show 2470 there, and green on more than half of the land (the maintainer's ticket 812)
        route = next(r for r in _routes() if r["id"] == "polis")
        kx, metre, sea = 111320 * math.cos(math.radians(route["pts"][0][0])), 0.0, []
        for i, (a, b) in enumerate(itertools.pairwise(route["pts"])):
            if i % 5 == 0 and (metre < 19_500 or metre > 82_000):
                sea.append(a)
            metre += math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 111195)

        def near(place):
            return any(math.hypot((p[1] - place[1]) * kx, (p[0] - place[0]) * 111195) < 300 for p in sea)

        stand = Counter(b.get("kind") for b in route["buildings"] if near(b["pts"][0]))
        self.assertTrue(stand["home"] > 2100 and stand["greenhouse"] > 45, stand)
        self.assertGreater(sum(near(grove["pts"][0]) for grove in route["groves"]), 700)

    def test_what_a_rider_passes_on_cyprus_stands_where_its_photos_show_it(self):
        """The chapel of Polis' first climb stood 6 m too near the road, the wall of icons 5.4 km from its place,
        and nothing stood of the abandoned Alevga."""
        sights = {sight["name"]["en"]: sight for sight in trainer_page.maps()["cyprus"]["landmarks"]}
        routes = {route["id"]: route for route in _routes() if route["id"] in CYPRUS}
        for name, passed in CYPRUS.items():
            for what, (metre, off) in passed.items():
                with self.subTest(what):
                    place = sights[what]["lat"], sights[what]["lon"]
                    at, aside = _along(routes[name], place)
                    self.assertTrue(abs(at - metre) < 25 and abs(aside - off) < 2.5, (at, aside))
                    on = [road for road in routes[name]["roads"] if abs(_along(road, place)[1]) < road["w"] / 2]
                    self.assertFalse(on, "it stands on a road that meets the route")
        olympus, street = routes["olympus"], []  # Kedares', narrow between its stone houses
        for house in (b["pts"] for b in olympus["buildings"] if b.get("kind") == "stone"):
            if 24_200 < _along(olympus, house[0])[0] < 26_000:
                street.append(min((_along(olympus, p)[1] for p in house), key=abs))
        self.assertTrue(sum(0 < off < 12 for off in street) > 4 and sum(-12 < off < 0 for off in street) > 4, street)
        ruins = [b["pts"][0] for b in routes["polis"]["buildings"] if b.get("kind") == "ruin"]
        ruins = [_along(routes["polis"], place)[0] for place in ruins]
        self.assertTrue(len(ruins) >= 10 and 23_600 < min(ruins) and max(ruins) < 24_200, ruins)

    def test_no_village_house_of_cyprus_stands_in_a_ruin_or_on_a_side_road(self):
        # six whole houses stood in Alevga's ruins, and side roads ran through 110 of both routes' (review, 2027-01-02)
        def cell(place):
            return [round(place[k] / 20) for k in (0, 1)]

        for route in (r for r in _routes() if r["id"] in CYPRUS):
            # a place a metre along every side road, with half its width, by the cell it lies in
            kx, passed = 111320 * math.cos(math.radians(route["pts"][0][0])), {}
            for road in route["roads"]:
                for a, b in itertools.pairwise([(p[0] * 111320, p[1] * kx) for p in road["pts"]]):
                    n = math.ceil(math.dist(a, b)) or 1
                    for i in range(n + 1):
                        place = [p + (q - p) * i / n for p, q in zip(a, b, strict=True)]
                        passed.setdefault(tuple(cell(place)), []).append((*place, road["w"] / 2))
            rings = [(b.get("kind"), [(p[0] * 111320, p[1] * kx) for p in b["pts"]]) for b in route["buildings"]]
            ruins = [ring for kind, ring in rings if kind == "ruin"]
            for house in (ring for kind, ring in rings if kind not in (None, "ruin")):
                low, high = (cell([f(p[k] for p in house) for k in (0, 1)]) for f in (min, max))
                near = itertools.product(range(low[0] - 1, high[0] + 2), range(low[1] - 1, high[1] + 2))
                self.assertFalse([p for at in near for p in passed.get(at, ()) if _reaches(house, *p)], route["id"])
                middle = [sum(p[k] for p in house) / len(house) for k in (0, 1)]
                self.assertFalse([ruin for ruin in ruins if _within(middle, ruin)], route["id"])

    def test_the_way_up_dulati_street_has_the_film_s_elms_private_houses_and_stops(self):
        # the maintainer's film of a ride down it (2026-12-27): it ran between bare lawns and flat-roofed boxes
        route, below = next(r for r in _routes() if r["id"] == "kosmostantsiya"), 300  # its first 300 points, 5.7 km
        elms = [p for p in route["plants"] if p["from"] < below and any(g[0] == "elm" for g in p["grow"])]
        self.assertEqual({-1, 1}, {p.get("side") for p in elms} - {None})
        self.assertGreater(sum(p["to"] - p["from"] for p in elms), 200)
        kx, street = 111320 * math.cos(math.radians(route["pts"][0][0])), route["pts"][:below]

        def off(place):
            return min(math.hypot((p[1] - place[1]) * kx, (p[0] - place[0]) * 111195) for p in street)

        low = [b for b in route["buildings"] if b["h"] <= 7 and off(b["pts"][0]) < 60]
        self.assertGreater(len(low), 100)
        self.assertGreater(sum("roof" in b for b in low), 0.6 * len(low))
        stops = [s for s in trainer_page.maps()["almaty"]["landmarks"] if s["type"] == "busstop"]
        self.assertGreaterEqual(sum(off(p) < 20 for s in stops for p in s["stops"]), 7)

    def test_the_gorge_s_houses_are_low_and_its_yurts_round(self):
        # the map tells neither floors nor a height for most houses past the lower mudflow dam, and each hut, cafe and
        # round yurt stood as a block of two storeys; the films show one storey under a pitched roof (issue #802)
        route = next(r for r in _routes() if r["id"] == "kosmostantsiya")
        gorge, kx = route["pts"][345:1800:3], 111195 * math.cos(math.radians(route["pts"][345][0]))

        def off(place):
            return min(math.hypot((p[1] - place[1]) * kx, (p[0] - place[0]) * 111195) for p in gorge)

        near = [b for b in route["buildings"] if b["pts"][0][0] < gorge[0][0] and off(b["pts"][0]) < 80]
        self.assertGreater(len(near), 120)
        self.assertGreater(sum(b["h"] <= 4.5 for b in near), 0.95 * len(near))
        self.assertGreater(sum("roof" in b for b in near), 0.6 * len(near))
        felt = [b for b in near if b.get("kind") == "hall" and len(b["pts"]) >= 8]
        self.assertGreaterEqual(len(felt), 15)
        self.assertEqual({b["h"] < 2.5 and "roof" in b for b in felt}, {True})

    def test_a_street_sunk_under_a_route_comes_up_onto_the_streets_it_goes_on_as(self):
        # Rozybakiev Street under Al-Farabi ran on straight in its cutting, the loop it comes up by ending in the grass
        # (2026-12-27). A branch may leave another street down in its cutting, as deep as that lies: Khaliullin Street's
        # under the big lap's turn
        curled = set()
        for route in _routes():
            sunk = [street["pts"] for street in route.get("under") or [] if len(street["pts"][0]) == 3]
            for line in sunk:
                curled.add(route["id"])
                others = [p for other in sunk if other is not line for p in other]
                for end in (line[0], line[-1]):
                    near = {"lat": end[0], "lon": end[1]}
                    if end[2] and any(abs(p[2] - end[2]) < 0.5 and _km(near, p) < 0.012 for p in others):
                        continue
                    with self.subTest(route=route["id"], end=end):
                        self.assertEqual(end[2], 0)
                        self.assertTrue(self._within(20, near, (p for r in route["roads"] for p in r["pts"])))
        self.assertLessEqual({"granfondo", "small-ring"}, curled)

    def test_an_unpaved_road_is_told_and_is_one_on_every_route_that_draws_it(self):
        # every track and dirt road but the Cosmostation's stood as asphalt with edge lines (2026-12-27)
        told = set()
        for data in trainer_page.maps().values():
            colours = {}
            for route in data["routes"]:
                for road in route.get("roads") or []:
                    if "c" in road:
                        self.assertRegex(road["c"], COLOUR)
                        told.add(route["id"])
                    for a, b in itertools.pairwise(tuple(p[:2]) for p in road["pts"]):
                        colours.setdefault(frozenset((a, b)), {})[route["id"]] = road.get("c")
            self.assertEqual([at for at in colours.values() if len(set(at.values())) > 1], [])
        rural = {"medeu", "kosmostantsiya", "shirokaya-shchel", "ushkonyr", "polis", "olympus"}
        self.assertLessEqual(rural | {"small-ring", "institute", "kyrbaltabay-tuganbay"}, told)

    def test_a_stream_is_as_narrow_as_it_is_in_life_unless_a_source_tells_it_wider(self):
        # every mountain stream lay 2.5 m wide, half a river to the eye, where the maintainer's films, the satellite and
        # street photos show a thread of water or none (the maintainer, 2026-12-30, issue #807)
        told = {  # the Abylgazy by the map's own width, and the Shubaroy by Ushkonyr's road, a river mostly dry
            "granfondo-big": [2.0],
            "shirokaya-shchel": [2.0],
            "small-ring": [2.0] * 3,
            "ushkonyr": [2.0] * 13,
        }
        for route in _routes():
            widths = [line["w"] for line in route.get("water", []) if "pts" in line]
            self.assertEqual([w for w in widths if STREAM_M < w < CANAL_M], told.get(route["id"], []), route["id"])

    def test_a_river_crosses_a_route_s_road_under_a_bridge(self):
        # the page takes a river down under the bridges a route tells alone: Ushkonyr's first lay level with the road,
        # the map marking the river's culvert there and no bridge (the maintainer, 2026-12-27). A stream under RIVER_M
        # wide goes through a pipe
        crossed = set()
        for route in _routes():
            lat, lon = route["pts"][0][:2]
            kx = 111320 * math.cos(math.radians(lat))
            road = [((p[1] - lon) * kx, (p[0] - lat) * 111195) for p in route["pts"]]
            deck = [i for i0, i1 in route.get("bridges", []) for i in range(i0, i1)]
            cells = {}
            for i, (a, b) in enumerate(itertools.pairwise(road)):
                for cell in self._cells(a, b):
                    cells.setdefault(cell, []).append(i)
            for river in [w["pts"] for w in route.get("water", []) if w.get("w", 0) >= RIVER_M]:
                for c, d in itertools.pairwise(((p[1] - lon) * kx, (p[0] - lat) * 111195) for p in river):
                    for i in sorted({i for cell in self._cells(c, d) for i in cells.get(cell, [])}):
                        at = self._crossing(road[i], road[i + 1], c, d)
                        if at:
                            crossed.add(route["id"])
                            # as far from the deck as the page looks for it (js/world.js underBridge)
                            off = min((_off(at, road[k], road[k + 1]) for k in deck), default=math.inf)
                            self.assertLess(off, route["width"] / 2 + 4, (route["id"], "no bridge over a river", i))
        self.assertLessEqual({"kosmostantsiya", "medeu", "granfondo", "small-ring", "ushkonyr", "olympus"}, crossed)

    def _cells(self, a, b, size=100):
        """The squares of a grid the box round a stretch lies on."""
        (x0, x1), (y0, y1) = (sorted(int(v // size) for v in pair) for pair in zip(a, b, strict=True))
        return itertools.product(range(x0, x1 + 1), range(y0, y1 + 1))

    def _crossing(self, a, b, c, d):
        """Where a stretch from a to b and one from c to d cross, if they do."""
        ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
        turn = ux * vy - uy * vx
        if not turn:
            return None
        t = ((c[0] - a[0]) * vy - (c[1] - a[1]) * vx) / turn
        u = ((c[0] - a[0]) * uy - (c[1] - a[1]) * ux) / turn
        return (a[0] + ux * t, a[1] + uy * t) if 0 <= t <= 1 and 0 <= u <= 1 else None

    def _within(self, reach, at, places):
        kx = 111320 * math.cos(math.radians(at["lat"]))
        return [p for p in places if math.hypot((p[1] - at["lon"]) * kx, (p[0] - at["lat"]) * 111195) < reach]

    def test_granfondo_s_al_farabi_goes_on_ahead_past_its_turns(self):
        # past its far turn, across the median, the avenue went on as pieces of grey road: the turn read as a loop
        route = next(r for r in _routes() if r["id"] == "granfondo")
        ahead = [r for r in route["roads"] if r.get("ahead")]
        self.assertGreaterEqual(len(ahead), 2)
        kx = 111320 * math.cos(math.radians(route["pts"][0][0]))
        for road in ahead:
            length = sum(
                math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 111195) for a, b in itertools.pairwise(road["pts"])
            )
            # as wide as the avenue is by that turn, which widens there by half a metre in a few dozen
            away = [
                math.hypot((p[1] - road["pts"][0][1]) * kx, (p[0] - road["pts"][0][0]) * 111195) for p in route["pts"]
            ]
            wide = {
                (w, lanes)
                for i0, i1, w, lanes in route["narrow"]
                if min(away[round(i0)], away[round(i1)]) < 30 or i0 <= away.index(min(away)) <= i1
            }
            self.assertTrue(road["onward"])
            self.assertTrue(any(abs(road["w"] - w) <= 0.5 and road["lanes"] == lanes for w, lanes in wide), wide)
            self.assertGreater(length, 300)  # on to where OpenStreetMap's way with its name ends

    def test_an_avenue_goes_on_past_where_a_route_turns_off_it_both_its_halves(self):
        # the Eastern Bypass ended in the grass at Shirokaya Shchel's turn off it (the maintainer, 2026-12-26);
        # the small ring's Ryskulov meets an interchange 165 m on, its streets going on from there
        for name, roads, metres in (("shirokaya-shchel", 3, 1000), ("center", 4, 590), ("small-ring", 1, 150)):
            route = next(r for r in _routes() if r["id"] == name)
            ahead = [r for r in route["roads"] if r.get("ahead")]
            self.assertEqual(len(ahead), roads)
            kx = 111320 * math.cos(math.radians(route["pts"][0][0]))
            for road in ahead:
                (lat, lon), end = road["pts"][0], road["pts"][-1]
                self.assertTrue(road["onward"] and road["lanes"] >= 3, name)
                self.assertGreater(math.hypot((end[1] - lon) * kx, (end[0] - lat) * 111195), metres)

    def test_the_industrial_zone_rides_momyshuly_both_ways_on_one_line_and_its_streets_go_on(self):
        # ridden down and up again, the street is one road on the page only where the way back has the way out's own
        # points and widths: up to 15 m out of step, its lines bent and its junctions stood apart (2026-12-27). Its
        # heights, as the page evens them out, are tests/e2e/test_virtual_ride.py's
        route = next(r for r in _routes() if r["id"] == "industrialka")
        passes = {}
        for i, p in enumerate(route["pts"]):
            passes.setdefault(tuple(p[:2]), []).append(i)
        twice = [at for at in passes.values() if len(at) == 2]
        back = twice[0][1]
        self.assertEqual([at[1] for at in twice], [back - k for k in range(len(twice))])
        out = [route["pts"][at[0]] for at in twice]
        self.assertGreater(sum(_km({"lat": a[0], "lon": a[1]}, b) for a, b in itertools.pairwise(out)), 2.4)
        wide = {i: row[2:4] for row in route["narrow"] for i in range(round(row[0]), round(row[1]) + 1)}
        self.assertEqual([wide.get(a) for a, _ in twice], [wide.get(b) for _, b in twice])
        # every street it turns off goes on past the turn, none the length of a yard's drive
        ahead = [r for r in route["roads"] if r.get("ahead")]
        self.assertEqual(len(ahead), 6)
        for road in ahead:
            self.assertGreater(_km({"lat": road["pts"][0][0], "lon": road["pts"][0][1]}, road["pts"][-1]), 0.2)
            # lit by the ridden street's own pale posts, not by the dark ones a post is without a colour
            posts = [{row["post"] for row in rows if "every" in row} for rows in (road["lit"], route["lit"])]
            self.assertEqual(*posts)

    def test_nothing_stands_over_the_central_loop_s_descent(self):
        # (the maintainer, 2026-12-15) a road bridge and its two footbridges over Seyfullin Avenue, in the cutting's
        # walls, read from the saddle as a block across the road; surroundings.py brings them back on a rebuild
        # But over Al-Farabi going on past the loop's turn off it
        route = next(r for r in _routes() if r["id"] == "center")
        kx = 111320 * math.cos(math.radians(route["pts"][0][0]))
        for p in (p for bridge in route.get("over", []) for p in bridge["pts"]):
            away = min(math.hypot((p[1] - q[1]) * kx, (p[0] - q[0]) * 111195) for q in route["pts"])
            self.assertGreater(away, 300)

    def test_granfondo_turns_by_its_two_lane_frontage_roads_at_its_near_turn(self):
        # its frontage roads and their crossing over Al-Farabi were drawn as wide as the avenue, three lanes a way: the
        # turn read as the avenue's own; the avenue goes on ahead into its tunnel
        route = next(r for r in _routes() if r["id"] == "granfondo")
        self.assertEqual(sum((width, lanes) == (7.5, 2) for *_, width, lanes in route["narrow"]), 1)
        self.assertEqual(len([r for r in route["roads"] if r.get("ahead")]), 4)

    def test_granfondo_s_big_lap_rides_the_ring_road_down_and_back_and_turns_under_its_flyover(self):
        # the race's first lap (the maintainer, 2026-12-27), 29.4 km by its film: Al-Farabi's small lap and, once, the
        # ring road down to the turn under the flyover the Small Ring rides over
        routes = {route["id"]: route for route in _routes()}
        small, big, ring = routes["granfondo"], routes["granfondo-big"], routes["small-ring"]
        self.assertTrue(big["loop"] and big["apart"])
        kx = 111320 * math.cos(math.radians(big["pts"][0][0]))

        def line(route):
            return [(p[1] * kx, p[0] * 111195, p[2]) for p in route["pts"]]

        way, theirs, over = line(big), line(small), line(ring)
        self.assertAlmostEqual(sum(math.dist(a[:2], b[:2]) for a, b in itertools.pairwise(way)) / 1000, 29.4, delta=0.2)
        near = [min(math.dist(p[:2], q[:2]) for q in theirs) < 20 for p in way]
        self.assertGreater(sum(near) / len(near), 0.4)
        self.assertGreater(min(p[1] for p in theirs) - min(p[1] for p in way), -1)  # both keep north of the mountains
        self.assertGreater(max(p[1] for p in way) - max(p[1] for p in theirs), 4000)  # and it goes down to the flyover
        below = [(p, q) for p in way for q in over if math.dist(p[:2], q[:2]) < 8 and q[2] - p[2] > 5]
        self.assertTrue(below)

    def test_the_small_ring_s_flyover_over_zhansugurov_is_as_the_maintainer_s_photos_show_it(self):
        # the street under it lay on the land and its road had no line by its right edge (the maintainer, 2026-12-26)
        route = next(r for r in _routes() if r["id"] == "small-ring")
        cum = [0.0]
        for a, b in itertools.pairwise(route["pts"]):
            cum.append(cum[-1] + _km({"lat": a[0], "lon": a[1]}, b))
        for km in (37.1, 37.25, 37.4, 37.9):
            i = next(k for k, along in enumerate(cum) if along > km)
            look = [look for start, look in route["marks"] if start < i][-1]
            wide = next(row[2] for row in route["narrow"] if row[0] <= i <= row[1])
            self.assertRegex(look["edge"], COLOUR)
            self.assertTrue(1.5 < look["strip"] * wide < 2, (km, look))  # metres from the kerb to its edge line
        # the street lies between walls 5-6 m under the roundabout on the land, whose two bridges cross it there
        here = {"lat": route["pts"][i][0], "lon": route["pts"][i][1]}
        (sunk,) = [u["pts"] for u in route["under"] if len(u["pts"][0]) == 3 and _km(here, u["pts"][0]) < 1]
        foot = [point for point in sunk if point[2] == max(p[2] for p in sunk)]
        self.assertTrue(5 < foot[0][2] < 6, foot)
        over = next(k for k, along in enumerate(cum) if along > 37.36)
        middle = {"lat": foot[1][0], "lon": foot[1][1]}
        self.assertLess(min(_km(middle, point) for point in route["pts"][over - 1 : over + 3]), 0.03)

        def side(a, b, p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 0

        def crosses(road):
            a, b = foot[0], foot[-1]
            pairs = itertools.pairwise(road["pts"])
            return any(side(a, b, p) != side(a, b, q) and side(p, q, a) != side(p, q, b) for p, q in pairs)

        self.assertEqual(len([road for road in route["roads"] if crosses(road)]), 2)

    def test_medeu_turns_round_on_the_square_by_the_rink_where_its_carriageways_come_together(self):
        # (the maintainer, 2026-12-04) at the top, where Medeu's carriageways come together at the island's tip, the
        # route turns round, and the serpentine goes on up to Shymbulak as the route's own road, of its width and
        # lanes: round a circle at the junction it read as a pedestal, the serpentine running into the hill. The
        # satellite shows a square's level asphalt there, the lanes parted by paint (2026-12-28), and the route turns on
        # it, a lane all the way round; the turn had lain on the serpentine's first 45 m, past the square
        route, top = _medeu_top()
        self.assertNotIn("circles", route)
        turn = [i for i in top["near"] if top["apart"](route["pts"][i], top["junction"]) < 12]
        self.assertIn(top["turn"], turn)
        self.assertEqual(turn, list(range(turn[0], turn[-1] + 1)))  # once
        asphalt = [ground["pts"] for ground in route["grounds"] if ground["of"] == "tarmac"]
        for i in turn:
            self.assertTrue(any(_within(route["pts"][i], ring) for ring in asphalt), i)
        self.assertTrue([1 for a, b, _, lanes in route["narrow"] if a <= turn[0] < turn[-1] <= b and lanes == 1])
        serpentine = top["serpentine"]
        self.assertLess(top["apart"](serpentine["pts"][0], top["junction"]), 8)
        length = sum(top["apart"](a, b) for a, b in itertools.pairwise(serpentine["pts"]))
        self.assertEqual((serpentine["lanes"], serpentine["w"], length > 1000), (route["lanes"], route["width"], True))

    def test_medeu_comes_down_its_other_carriageways(self):
        # (the maintainer, 2026-12-03) Medeu is ridden up and back as the Cosmostation is. Where OpenStreetMap draws
        # its road as two one-way carriageways -- below the mosaic, below the cable car, round the traffic island at the
        # rink -- it goes down the other one, as traffic does (scripts/virtual_ride/carriageways.py)
        route, top = _medeu_top()
        self.assertTrue(route["loop"])
        self.assertNotIn("extend", route)  # a valley past a finish, which a loop has not
        apart, kx, dostyk = top["apart"], top["kx"], top["dostyk"]
        there, back = route["pts"][: top["turn"]], route["pts"][top["turn"] :]
        # each carriageway's middle: at the rink the lanes' own on the satellite -- OpenStreetMap's way up lies in the
        # paint between them --, below it a node of OpenStreetMap's ways 437949895/171504557, 238131937/38
        for up, down in (
            ([43.1589047, 77.0583144], [43.1589047, 77.0584044]),
            ([43.1606854, 77.0547256], [43.16202, 77.053458]),
            ([43.173532, 77.0251964], [43.1736038, 77.0238336]),
        ):
            near = [round(min(apart(p, q) for p in way)) for way in (there, back) for q in (up, down)]
            self.assertLess(max(near[0], near[3]), 3, near)  # up the one, down the other
            self.assertGreater(min(near[1], near[2]), 4, near)
        # (the maintainer, 2026-12-04) at the start the route turns round on Dostyk Avenue, which goes on into the
        # distance as Kyrbaltabay's road does -- not a road ending in a block past the turn
        self.assertLess(apart(dostyk["pts"][0], route["pts"][0]), 10)
        self.assertGreater(sum(apart(a, b) for a, b in itertools.pairwise(dostyk["pts"])), 1000)
        # one lane each way where the road parts: every carriageway a lane of the road, half its width; and in the city
        # it is Dostyk Avenue, as wide as Shirokaya Shchel rides it
        parts = [row for row in route["narrow"] if row[3] == 1]
        self.assertTrue(parts)
        self.assertEqual({(w, lanes) for _, _, w, lanes in parts}, {(route["width"] / 2, 1)})
        self.assertEqual({(w, lanes) for _, _, w, lanes in route["narrow"] if lanes > 1}, {(14, 4)})

        # and beside the way there, the way back at its height: their lanes side by side stood up to a metre apart
        def xy(p):
            return ((p[1] - route["pts"][0][1]) * kx, (p[0] - route["pts"][0][0]) * 111195)

        def beside(p):
            """How far p is from the way there, and the way there's height where it passes nearest."""
            best = (math.inf, 0.0)
            (px, py) = xy(p)
            for a, b in itertools.pairwise(there):
                (ax, ay), (bx, by) = xy(a), xy(b)
                dx, dy = bx - ax, by - ay
                f = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1)))
                d = math.hypot(ax + dx * f - px, ay + dy * f - py)
                if d < best[0]:
                    best = (d, a[2] + (b[2] - a[2]) * f)
            return best

        checked = 0
        for i0, i1, _, _ in parts:
            for p in route["pts"][max(i0, top["turn"]) : i1 + 1]:
                d, y = beside(p)
                if d < 6:
                    self.assertAlmostEqual(p[2], y, delta=0.06, msg=p)
                    checked += 1
        self.assertGreater(checked, 20)

    def test_the_institute_s_figure_eight_never_crosses_itself(self):
        # its loops meet on the Alatau road's two carriageways, each ridden one way on its left one, as the ride it is
        # built from went: no crossroads -- matched to the carriageways by traffic's way, it crossed itself twice
        route = next(r for r in _routes() if r["id"] == "institute")
        kx = 111320 * math.cos(math.radians(route["pts"][0][0]))
        line = [(p[1] * kx, p[0] * 111195) for p in route["pts"]]
        segments = list(itertools.pairwise([*line, line[0]]))

        def side(p, q, r):
            return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

        def cross(a, b):
            return (side(*a, b[0]) > 0) != (side(*a, b[1]) > 0) and (side(*b, a[0]) > 0) != (side(*b, a[1]) > 0)

        last = len(segments) - 1
        crossings = [
            (i, j)
            for i in range(len(segments))
            for j in range(i + 2, len(segments))
            if (i, j) != (0, last) and cross(segments[i], segments[j])
        ]
        self.assertEqual(crossings, [])

    def test_a_route_s_name_fits_the_site_in_every_language(self):
        # the page sends the name it shows with a saved ride and a group race, as it is
        longest = VirtualRide._meta.get_field("route_name").max_length
        names = [text for names in route_names_by_language().values() for text in names.values()]
        self.assertGreater(len(names), 3 * len(_routes()))  # a ring's other way round among them
        self.assertEqual([name for name in names if len(name) > longest], [])


class LampsTests(SimpleTestCase):
    """A map's street lamps (issue #618, FR-DSK-032), from OpenStreetMap by scripts/virtual_ride/lamps.py: the desktop
    app lights them at night; the web draws none."""

    # within the tool's reach of a route, and a few metres for its rounding
    REACH_M = 62
    DARK = frozenset({"kyrbaltabay-tuganbay"})  # no lamps along it in life (the maintainer, 2026-12-11)

    @staticmethod
    def _metres(a, b):
        k = math.cos(math.radians((a[0] + b[0]) / 2))
        return math.hypot((a[0] - b[0]) * 111_195, (a[1] - b[1]) * 111_195 * k)

    def test_a_lamp_is_a_point_by_a_route_of_its_map_and_a_dark_route_has_none(self):
        for folder, data in trainer_page.maps().items():
            lamps = data.get("lamps", [])
            for lamp in lamps:
                self.assertEqual(len(lamp), 2, folder)
                self.assertTrue(all(round(v, 5) == v for v in lamp), (folder, lamp))
            points = [p for r in data["routes"] for p in r["pts"]]
            dark = [p for r in data["routes"] if r["id"] in self.DARK for p in r["pts"]]
            far = [lamp for lamp in lamps[::7] if min(self._metres(lamp, p) for p in points) > self.REACH_M]
            self.assertEqual(far, [], folder)
            lit_dark = [lamp for lamp in lamps if dark and min(self._metres(lamp, p) for p in dark) <= 60]
            self.assertEqual(lit_dark, [], folder)

    def test_a_lit_route_names_its_stretches_from_its_start_on(self):
        """A route's "lit" (the maintainer, 2026-12-13): stretches from its start on, each to a point of the route on
        its way there, to a metre of it or -- the last alone -- to its end, with a lamp every so many metres, or from
        so many to so many where the lighting fades; one without lamps lies before one that has them."""
        lit_routes = {}
        for route in _routes():
            if "lit" not in route:
                continue
            ends = []
            for stretch in route["lit"]:
                known = {"to", "every", "side", "off", "rim", "post", "twin", "baskets"}
                self.assertLessEqual(set(stretch), known, route["id"])
                self.assertRegex(stretch.get("post", "#000000"), COLOUR, route["id"])  # its posts' colour
                self.assertIn(stretch.get("twin"), (None, True), route["id"])  # a second head away from the road
                self.assertIn(stretch.get("rim"), (None, True), route["id"])
                self.assertTrue("tunnels" in route or "rim" not in stretch, route["id"])
                self.assertIn(stretch.get("side"), (None, 1, -1), route["id"])
                every = stretch.get("every", [])
                steps = every if isinstance(every, list) else [every]
                self.assertLessEqual(len(steps), 2, route["id"])
                self.assertTrue(all(10 <= step <= 500 for step in steps), route["id"])
                self.assertEqual(steps, sorted(steps), route["id"])
                to = stretch.get("to")
                if isinstance(to, str):
                    there = [p["m"] for p in route["points"] if p["id"] == to and p.get("way") != "back"]
                    self.assertEqual(len(there), 1, (route["id"], to))
                    to = there[0]
                ends.append(to)
            self.assertNotIn(None, ends[:-1], route["id"])
            dark = [i for i, stretch in enumerate(route["lit"]) if "every" not in stretch]
            self.assertFalse(any(i == len(ends) - 1 or i + 1 in dark for i in dark), route["id"])
            metres = [end for end in ends if end is not None]
            self.assertEqual(metres, sorted(set(metres)), route["id"])
            lit_routes[route["id"]] = ends
        # the city's streets are lit from end to end; its two mountain roads at their foot alone
        for route in _routes():
            if route["id"] in ("center", "oldtown", "granfondo"):
                self.assertTrue(all("every" in stretch for stretch in route["lit"]), route["id"])
                self.assertIsNone(lit_routes[route["id"]][-1], route["id"])
        self.assertLess(lit_routes["kosmostantsiya"][-1], 8000)
        self.assertEqual(len(lit_routes["medeu"]), 4)

    def test_a_village_s_ring_is_lit_between_its_houses_and_dark_between_its_fields(self):
        """A road past the houses is dark (the maintainer, 2026-12-25): no lamp of the institute's ring stands further
        from every house than its own gaps between them; the posts its film shows between the fields give no light."""
        ring = next(route for route in _routes() if route["id"] == "institute")
        corners = [corner for house in ring["buildings"] for corner in house["pts"]]
        ends = [stretch.get("to", float("inf")) for stretch in ring["lit"]]
        metre, lit, dark = 0.0, [], []
        for last, point in itertools.pairwise(ring["pts"]):
            metre += self._metres(last, point)
            stretch = ring["lit"][next(i for i, end in enumerate(ends) if metre <= end)]
            (lit if "every" in stretch else dark).append(min(self._metres(point, corner) for corner in corners))
        self.assertLess(max(lit), 200)
        self.assertGreater(max(dark), 400)

    def test_the_city_has_its_lamps_and_its_mountain_road_is_dark_at_the_top(self):
        data = trainer_page.maps()["almaty"]
        self.assertGreater(len(data["lamps"]), 500)
        top = max((p for r in data["routes"] if r["id"] == "kosmostantsiya" for p in r["pts"]), key=lambda p: p[2])
        self.assertFalse(any(self._metres(lamp, top) < 2000 for lamp in data["lamps"]))


class ObjectsTests(SimpleTestCase):
    def test_the_page_loads_every_object_file_once_after_the_registry(self):
        files = trainer_page.local_files()
        listed = [path for path in files if path.parent == OBJECTS]
        self.assertEqual(sorted(path.name for path in listed), sorted(path.name for path in OBJECTS.glob("*.js")))
        registry = files.index(trainer_page.PAGE.parent / "virtual-ride/js/landmarks.js")
        self.assertTrue(all(files.index(path) > registry for path in listed))

    def test_an_object_file_adds_the_one_object_it_is_named_after(self):
        for path in OBJECTS.glob("*.js"):
            added = re.findall(r"^addObject\('([\w-]+)', ", path.read_text(encoding="utf-8"), re.MULTILINE)
            self.assertEqual(added, [path.stem])

    def test_a_sight_of_some_routes_alone_is_shown_on_each_of_them(self):
        """A sight is found by its one place, within its reach of the route (js/track.js nearLandmarks): eight bus stops
        of the Eastern Bypass, in one group with the Small Ring's others, were left out of the Granfondo's big lap."""
        origins, routes = _origins(), {route["id"]: route for route in _routes()}
        unseen = []
        for data in trainer_page.maps().values():
            for sight in data.get("landmarks", []):
                for name in sight.get("routes", []):
                    kx = 111320 * math.cos(math.radians(origins[name]["lat"]))
                    away = min(
                        math.hypot((p[1] - sight["lon"]) * kx, (p[0] - sight["lat"]) * 111195)
                        for p in routes[name]["pts"]
                    )
                    if away > sight.get("reach", 14000 if sight.get("far") else 1300):
                        unseen.append((name, sight["type"], sight["name"]["en"], round(away)))
        self.assertEqual(unseen, [])

    def test_a_route_s_points_name_its_map_s_sights_and_never_one_marked_no_point(self):
        """The mobile phone mast by Kyrbaltabay's line stood among its starts, finishes and checkpoints (the maintainer,
        2026-11-30): drawn still, a sight marked "point": false carries no id for a point to name."""
        marked = 0
        for folder, data in trainer_page.maps().items():
            sights = data.get("landmarks", [])
            named = {point["id"] for route in data["routes"] for point in route.get("points", [])}
            self.assertLessEqual(named, {sight["id"] for sight in sights if "id" in sight}, folder)
            for sight in sights:
                if sight.get("point") is False:
                    marked += 1
                    self.assertNotIn("id", sight, folder)
        self.assertTrue(marked)

    def test_a_sight_of_some_routes_alone_names_routes_of_its_map(self):
        """Granfondo's U-turn sign on Al-Farabi Avenue would be a point of the Central loop as well, which passes it and
        turns nowhere there: it is the Granfondo's alone, "routes": ["granfondo"]."""
        own = 0
        for folder, data in trainer_page.maps().items():
            routes = {route["id"] for route in data["routes"]}
            for sight in data.get("landmarks", []):
                if "routes" in sight:
                    own += 1
                    self.assertTrue(sight["routes"], folder)
                    self.assertLessEqual(set(sight["routes"]), routes, folder)
        self.assertTrue(own)

    def test_a_quiet_sight_is_quiet_on_its_map_s_every_route_or_on_those_it_names(self):
        """A billboard is drawn and nobody is told of it, "quiet": true; a bus stop too near another sight to be told
        of on one route is quiet there alone, "quiet": ["shirokaya-shchel"]. Nor is it a point there: a place a ride may
        start at is told of by its name."""
        quiet = 0
        for data in trainer_page.maps().values():
            points = {route["id"]: {point["id"] for point in route.get("points", [])} for route in data["routes"]}
            for sight in data.get("landmarks", []):
                if "quiet" in sight:
                    quiet += 1
                    named = set(points) if sight["quiet"] is True else set(sight["quiet"])
                    self.assertTrue(named, sight["name"])
                    self.assertLessEqual(named, set(points), sight["name"])
                    self.assertFalse([key for key in named if sight.get("id") in points[key]], sight["name"])
        self.assertTrue(quiet)

    def test_a_lake_told_of_is_drawn_as_one(self):
        """Shirokaya Shchel told of its two lakes beside a bare meadow: they were places, a name and nothing to see
        (review, 2026-12-26)."""
        sights = [sight for data in trainer_page.maps().values() for sight in data.get("landmarks", [])]
        named = [sight for sight in sights if re.search(r"\b(Lake|reservoir)$", sight["name"]["en"])]
        self.assertTrue([sight for sight in named if sight["type"] == "lake"])
        self.assertEqual([sight["name"]["en"] for sight in named if sight["type"] == "place"], [])

    def test_a_penstock_runs_level_or_down_and_has_a_block_wherever_it_turns(self):
        # the pipe from the Big Almaty Lake lay half a metre over the land: it went up 25 m in all and bent every 3 m,
        # where in life it never goes up and turns at its concrete blocks alone (issue #806)
        pipes = [s for m in trainer_page.maps().values() for s in m.get("landmarks", []) if s["type"] == "pipe"]
        self.assertTrue(pipes)
        for pipe in pipes:
            with self.subTest(pipe=pipe["id"]):
                self.assertGreater(pipe["d"], 0)
                self.assertTrue(all(len(p) > 3 and p[3] > 0 for p in pipe["line"]))  # its block's length
                heights = [p[2] for p in pipe["line"]]
                self.assertEqual(sorted(heights, reverse=True), heights)

    def test_a_mosque_s_domes_stand_within_its_walls(self):
        """A drum wider than its hall's notched plan hung over the yard, and one looked up under it from the road (the
        maintainer, 2026-12-27): under a dome's whole foot there is a roof, no lower than under its middle."""
        sights = [sight for data in trainer_page.maps().values() for sight in data.get("landmarks", [])]
        great = [sight for sight in sights if sight["type"] == "mosque" and sight.get("blocks")]
        self.assertTrue(great)
        for sight in great:

            def roof(x: float, z: float, blocks=sight["blocks"]) -> float:
                over = [h for bx, bz, w, d, h in blocks if abs(x - bx) <= w / 2 and abs(z - bz) <= d / 2]
                return max(over, default=0)

            for x, z, r in [[*sight["blocks"][0][:2], sight["dome"]["r"]], *sight["domes"]]:
                ring = [(x + r * math.cos(k * math.pi / 8), z + r * math.sin(k * math.pi / 8)) for k in range(16)]
                self.assertGreater(roof(x, z), 0, (sight["id"], x, z))
                self.assertGreaterEqual(min(roof(*p) for p in ring), roof(x, z), (sight["id"], x, z))

    def test_an_old_road_s_asphalt_is_grey_in_the_sun_not_white(self):
        """The ride's sun lifts a colour by a third in the app at noon: told as pale as a picture shows it, sunlit
        already, Olympus's road came out white (2026-12-26)."""
        told = {
            (route["id"], mark["road"])
            for data in trainer_page.maps().values()
            for route in data["routes"]
            for _, mark in route.get("marks", [])
            if mark.get("road")
        }
        self.assertGreater(len(told), 5)
        self.assertEqual([(name, c) for name, c in sorted(told) if max(bytes.fromhex(c.strip("#"))) > 0x80], [])

    def test_a_pale_ground_is_no_snow_in_the_sun(self):
        """The same sun made snow of Polis's pavements and of the marl over Olympus's valley, told as pale as a picture
        shows them (review, 2026-12-26). A greenhouse's plastic, all but white in life, may be white."""
        told = set()
        for data in trainer_page.maps().values():
            for route in data["routes"]:
                land = route.get("land", {})
                told |= {(route["id"], c) for _, *row in land.get("by", []) for c in row if isinstance(c, str)}
                told |= {(route["id"], field[0]) for field in land.get("fields", [])}
                told |= {(route["id"], grove["ground"]) for grove in route.get("groves", []) if "ground" in grove}
        self.assertGreater(len(told), 50)
        channels = {(name, c): bytes.fromhex(c.strip("#")) for name, c in told}
        self.assertEqual([k for k, v in sorted(channels.items()) if max(v) > 0xB0 and min(v) <= 0xC8], [])

    def test_a_house_in_a_cypriot_village_is_no_tower(self):
        """A house whose floors the map does not give stands as high as its kind does: an Almaty hotel's 30 m made a
        village's two-storey one a tower over the road (review, 2026-12-26)."""
        houses = [house for route in trainer_page.maps()["cyprus"]["routes"] for house in route["buildings"]]
        self.assertTrue(houses)
        self.assertLessEqual(max(house["h"] for house in houses), 15)

    def test_every_sight_is_built_from_an_object_the_page_loads(self):
        used = {sight["type"] for data in trainer_page.maps().values() for sight in data.get("landmarks", [])}
        self.assertTrue(used)
        self.assertLessEqual(used, {path.stem for path in trainer_page.local_files() if path.parent == OBJECTS})


def _added(what: str) -> set[str]:
    """The kinds of plant or animal the kids' map's files add: addPlant('<kind>', ...) or addAnimal('<kind>', ...)."""
    pattern = re.compile(rf"^add{what}\('([\w-]+)', ", re.MULTILINE)
    return {kind for path in FAIRY.glob("*.js") for kind in pattern.findall(path.read_text(encoding="utf-8"))}


def _winged() -> set[str]:
    """The kids' animals drawn with wings to beat."""
    pattern = re.compile(r"^addAnimal\('(\w+)'(.*?)(?=^add|\Z)", re.MULTILINE | re.DOTALL)
    files = (path.read_text(encoding="utf-8") for path in FAIRY.glob("*.js"))
    return {kind for text in files for kind, build in pattern.findall(text) if "'wing" in build}


def _kids() -> list[dict]:
    return [route for route in _routes() if "biomes" in route]


def _hilly() -> list[dict]:
    """The kids' routes laid by fairyland.py among its hills; the Sea of Monsters lies on a relief of its own."""
    return [route for route in _kids() if "hills" in route]


def _generator(name: str = "fairyland"):
    """A generator of the kids' map as a module: scripts/virtual_ride/fairyland.py, or sea_of_monsters.py."""
    path = trainer_page.PAGE.parents[3] / "scripts" / "virtual_ride" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def _length_km(route: dict) -> float:
    pts = route["pts"]
    return sum(_km({"lat": a[0], "lon": a[1]}, b) for a, b in itertools.pairwise([*pts, pts[0]]))


def _least_reach_km(route: dict) -> float:
    """How far past its road a route's own relief goes, at least, north, south, east and west of it."""
    (north, dlat, rows), (west, dlon, cols) = route["relief"]["lat"], route["relief"]["lon"]
    lats, lons = [p[0] for p in route["pts"]], [p[1] for p in route["pts"]]
    km = 111.195 * math.cos(math.radians(lats[0]))
    south, east = north + dlat * (rows - 1), west + dlon * (cols - 1)
    return min(
        (north - max(lats)) * 111.195, (min(lats) - south) * 111.195, (min(lons) - west) * km, (east - max(lons)) * km
    )


def _relief_at(grids: list[dict]):
    """The height at a place, by the finest of a relief's details that has all four corners round it (js/maps.js)."""
    laid = []
    for grid in grids:
        rows: dict[tuple[int, int], float] = {}
        for row, column, first, *steps in grid["spans"]:
            rows |= {(row, column + k): h for k, h in enumerate(itertools.accumulate(steps, initial=first))}
        laid.append((grid["lat"], grid["lon"], rows))

    def height(lat: float, lon: float) -> float:
        for (north, dlat, _), (west, dlon, _), rows in laid:
            y, x = (lat - north) / dlat, (lon - west) / dlon
            i, j, u, v = int(y), int(x), x % 1, y % 1
            four = [rows.get((i + a, j + b)) for a in (0, 1) for b in (0, 1)]
            if None not in four:
                a, b, c, d = four
                return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
        raise AssertionError((lat, lon))

    return height


def _hills_of(route: dict, tool) -> tuple[list, list, list]:
    """A kids' route's road and hills in metres round its origin, and the biome of each road point."""
    o, starts = route["origin"], [b["m"] for b in route["biomes"]]
    k = math.cos(math.radians(o["lat"]))

    def metres(lat, lon):
        return (lon - o["lon"]) * math.pi / 180 * tool.R * k, (lat - o["lat"]) * math.pi / 180 * tool.R

    road = [metres(lat, lon) for lat, lon, *_ in route["pts"]]
    hills = [(*metres(lat, lon), h, a, b, bearing) for lat, lon, h, a, b, bearing in route["hills"]]
    biome = [max(j for j, m in enumerate(starts) if m <= i * tool.STEP_M) for i in range(len(road))]
    return road, hills, biome


def _across(tool, road: list, hills: list, i: int) -> float:
    """How steeply the hills fall across the road at its point i."""
    a, b = road[i - 1], road[(i + 1) % len(road)]
    d, gx, gy = math.dist(a, b), 0.0, 0.0
    for h in hills:
        _, x, y = tool.bump(h, *road[i])
        gx, gy = gx + x, gy + y
    return abs(gx * (b[1] - a[1]) / d - gy * (b[0] - a[0]) / d)


def _reach(route: dict) -> list[float]:
    """A loop as the mini-map draws it, north up: its farthest reach from the middle of its area in each of 36
    directions, as a share of their mean."""
    k = math.cos(math.radians(route["origin"]["lat"]))
    pts = [((lon - route["origin"]["lon"]) * k, lat - route["origin"]["lat"]) for lat, lon, *_ in route["pts"]]
    area = cx = cy = 0.0
    for (x0, y0), (x1, y1) in itertools.pairwise([*pts, pts[0]]):
        cross = x0 * y1 - x1 * y0
        area, cx, cy = area + cross, cx + (x0 + x1) * cross, cy + (y0 + y1) * cross
    cx, cy = cx / (3 * area), cy / (3 * area)
    far = [0.0] * 36
    for x, y in pts:
        way = int(math.degrees(math.atan2(x - cx, y - cy)) % 360 // 10)
        far[way] = max(far[way], math.hypot(x - cx, y - cy))
    mean = sum(far) / len(far)
    return [r / mean for r in far]


class KidsMapTests(SimpleTestCase):
    """The kids' map (the maintainer, 2026-12-06): five imaginary loops of 10 to 15 km in the empty steppe, and a sixth
    round a bay of Alakol (#814), their biomes stretches of them with their own ground, plants and animals, drawn anew
    each day -- and no other map's."""

    def test_only_the_kids_map_grows_and_lives_anew_each_ride(self):
        # "no randomness in the maps there are: leave them as they are"
        for folder, data in trainer_page.maps().items():
            for route in data["routes"]:
                if folder != "fairyland":
                    self.assertFalse({"biomes", "fun", "look"} & set(route), route["id"])
        self.assertEqual(len(_kids()), 6)

    def test_the_page_loads_every_file_of_the_kids_map_after_its_registry(self):
        files = trainer_page.local_files()
        listed = [path for path in files if path.parent == FAIRY]
        self.assertEqual(sorted(path.name for path in listed), sorted(path.name for path in FAIRY.glob("*.js")))
        registry = files.index(trainer_page.PAGE.parent / "virtual-ride/js/fairy.js")
        self.assertTrue(all(files.index(path) > registry for path in listed))

    def test_a_kids_route_is_a_loop_of_10_to_15_km_in_the_empty_steppe_or_by_an_empty_shore(self):
        for route in _kids():
            (south, north), (west, east) = ALAKOL_BAY if route["id"] == "sea-of-monsters" else EMPTY_STEPPE
            pts = route["pts"]
            length = sum(_km({"lat": a[0], "lon": a[1]}, b) for a, b in itertools.pairwise([*pts, pts[0]]))
            self.assertTrue(10 <= length <= 15, (route["id"], length))
            self.assertTrue(all(south < lat < north and west < lon < east for lat, lon, *_ in pts), route["id"])

    def test_each_kids_loop_has_a_shape_of_its_own_on_the_mini_map(self):
        # the five loops looked alike, wobbly rings (the maintainer, 2026-12-06): a volcano, a cat's head, a lily pad,
        # two hemispheres and a heart now. Any two differ in their reach by 0.13 or more (root mean square); the rings
        # came within 0.08
        reach = {route["id"]: _reach(route) for route in _kids()}
        for (a, ra), (b, rb) in itertools.combinations(reach.items(), 2):
            apart = math.sqrt(sum((x - y) ** 2 for x, y in zip(ra, rb, strict=True)) / len(ra))
            self.assertGreater(apart, 0.13, (a, b))

    def test_a_kids_route_s_hilly_land_has_its_road_along_a_slope_and_no_hill_tops_it(self):
        # the routes lay on a plain (the maintainer, 2026-12-06): each biome with hills (its relief in the generator)
        # has its road along a slope somewhere, the hills falling across it by SLOPE_LEAST of its share (ten of Around
        # the World's lands were level by their road, review, 2026-12-06); no hill tops the road -- its top 0.6 of its
        # radii off it at least
        tool = _generator()
        for route in _hilly():
            road, hills, biome = _hills_of(route, tool)
            for j, share in enumerate(tool.SHAPES[route["id"]]["relief"]):
                if share:
                    steepest = max(_across(tool, road, hills, i) for i in range(0, len(road), 4) if biome[i] == j)
                    self.assertGreater(steepest, tool.SLOPE_LEAST * share * 0.9, (route["id"], j))
            for cx, cy, _h, a, b, bearing in hills:
                ux, uy = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))
                q = min(
                    ((x - cx) * ux + (y - cy) * uy) ** 2 / a**2 + ((x - cx) * uy - (y - cy) * ux) ** 2 / b**2
                    for x, y in road
                )
                self.assertGreater(q, 0.6**2, (route["id"], cx, cy))

    def test_a_kids_route_s_flat_land_has_no_hill_near_its_road(self):
        # a savanna, the steppe of home, a river (relief 0 in the generator): the hills come to under 1 m up to FLAT_M
        # to each side of its road
        tool = _generator()
        for route in _hilly():
            road, hills, biome = _hills_of(route, tool)
            flat = [j for j, share in enumerate(tool.SHAPES[route["id"]]["relief"]) if share == 0]
            for i, p in enumerate(road):
                if biome[i] not in flat:
                    continue
                a, b = road[i - 1], road[(i + 1) % len(road)]
                d = math.dist(a, b)
                for off in (-tool.FLAT_M, -tool.FLAT_M / 2, 0, tool.FLAT_M / 2, tool.FLAT_M):
                    x, y = p[0] + (b[1] - a[1]) / d * off, p[1] - (b[0] - a[0]) / d * off
                    self.assertLess(abs(sum(tool.bump(h, x, y)[0] for h in hills)), 1, (route["id"], i, off))

    def test_no_hill_rises_round_a_humpbacked_bridge(self):
        # its puddle lies on level ground (the maintainer's daughter's bridge, 2026-12-06): the hills come to under 1 m
        # on the road 60 m before it, at it and 60 m after
        tool = _generator()
        for route in _hilly():
            o = route["origin"]
            k = math.cos(math.radians(o["lat"]))
            road = [((lon - o["lon"]) * k, lat - o["lat"]) for lat, lon, *_ in route["pts"]]
            road = [(x * math.pi / 180 * tool.R, y * math.pi / 180 * tool.R) for x, y in road]
            hills = [
                ((lon - o["lon"]) * math.pi / 180 * tool.R * k, (lat - o["lat"]) * math.pi / 180 * tool.R, *rest)
                for lat, lon, *rest in route["hills"]
            ]
            for biome in route["biomes"]:
                for bridge in biome.get("bridges", []):
                    i = round((biome["m"] + bridge["m"]) / tool.STEP_M)
                    for x, y in [road[(i + d) % len(road)] for d in (-5, 0, 5)]:
                        self.assertLess(abs(sum(tool.bump(h, x, y)[0] for h in hills)), 1, route["id"])

    def test_around_the_world_s_event_names_as_many_lands_as_it_has(self):
        # its way said "six lands of the world" in all three languages, the route twelve (review, 2026-12-06)
        route = next(route for route in _kids() if route["id"] == "around-the-world")
        self.assertIn({6: "six", 12: "twelve"}[len(route["biomes"])] + " lands", route["event"]["way"]["en"])

    def test_every_kids_route_carries_stars_to_take_and_rainbows(self):
        # the stars the rider takes, first on the site's own two routes, on all five (the maintainer, 2026-12-06):
        # about one to 100 m of road
        for route in _kids():
            per_km = route["fun"]["stars"] / (len(route["pts"]) * 12 / 1000)
            self.assertTrue(9 <= per_km <= 12 and route["fun"]["rainbows"] > 0, (route["id"], per_km))

    def test_a_biome_names_what_the_page_draws(self):
        plants, animals = _added("Plant"), _added("Animal")
        self.assertTrue(plants and animals)
        for route in _kids():
            starts = [biome["m"] for biome in route["biomes"]]
            self.assertEqual((starts[0], starts), (0, sorted(set(starts))), route["id"])
            for value in route["look"].values():
                if isinstance(value, str):
                    self.assertRegex(value, COLOUR, route["id"])
            for biome in route["biomes"]:
                self.assertEqual(set(biome["name"]), {"ru", "kk", "en"}, route["id"])
                self.assertIn(biome["icon"], plants | animals, route["id"])
                for colour in [biome["sign"], *biome["ground"]]:
                    self.assertRegex(colour, COLOUR, route["id"])
                for kind, per100, near, far, *times in biome["plants"]:
                    self.assertIn(kind, plants, route["id"])
                    self.assertTrue(per100 > 0 and 0 <= near < far and all(t > 0 for t in times), (route["id"], kind))
                for animal in biome.get("animals", []):
                    self.assertIn(animal["k"], animals, route["id"])
                    self.assertTrue(animal["move"] and set(animal["move"]) <= MOVES, (route["id"], animal["k"]))
                    self.assertTrue(animal["n"] >= 1 and 0 < animal["p"] <= 1, (route["id"], animal["k"]))
                    self.assertIn(animal.get("react", "look"), REACTIONS, route["id"])
                    if animal.get("react") == "cross":  # it crosses from where it stands, to stand on the other side
                        self.assertEqual(animal["move"], ["stand"], route["id"])
                    self.assertIn(animal.get("in", "pond"), {"pond", "volcano"}, route["id"])
                    self.assertEqual(animal.get("over", "road"), "road", route["id"])  # a flock crosses it, or not
                    low, high = animal.get("h", (1, 2))  # how high one flies or swims: the least, the most
                    self.assertLess(low, high, (route["id"], animal["k"]))
                for plate in biome.get("plates", []):
                    self.assertEqual(set(plate["text"]), {"ru", "kk", "en"}, route["id"])
                    self.assertIn(plate.get("way", 1), (1, -1), route["id"])  # one of the two ways round, or both

    def test_what_flies_on_a_kids_route_has_wings(self):
        # a pelican rose into the sky on its legs as the rider came near, lifted as if by a hand (#814)
        animals = [a for route in _kids() for biome in route["biomes"] for a in biome.get("animals", [])]
        flies = {a["k"] for a in animals if a.get("react") == "takeoff" or "fly" in a["move"]}
        self.assertTrue(flies)
        self.assertLessEqual(flies, _winged())

    def test_a_kids_route_s_own_things_are_what_the_page_draws_and_its_monsters_keep_to_their_lands(self):
        """js/maps.js "things", "monsters": a lighthouse or a wrecked tower where it stands; a monster over its own
        biome's road, never over the mouth of a tunnel or beyond the water's edge (#814)."""
        drawn = _added("Plant") | _added("Animal")
        (route,) = [route for route in _kids() if "monsters" in route]
        for kind, lat, lng, size, *_ in route["things"]:
            self.assertIn(kind, drawn)
            self.assertTrue(size > 0 and _km(route["origin"], (lat, lng)) < 4, (kind, lat, lng))
        starts = [(biome["m"], biome["name"]["en"]) for biome in route["biomes"]]
        homes = {"sea": "Bridge over the Abyss", "land": "Land Eater's Waste"}
        self.assertEqual({monster["k"] for monster in route["monsters"]}, set(homes))
        for monster in route["monsters"]:
            over = {[name for m, name in starts if m <= at][-1] for at in (monster["from"], monster["to"])}
            self.assertEqual(over, {homes[monster["k"]]})
            self.assertGreater(monster["to"], monster["from"] + 300)

    def test_a_biome_s_eggs_say_how_many_lie_where_and_what_hatches_from_them(self):
        # Dragon Volcano's lair (the maintainer, 2026-12-07): how many lie at a time, how far past the road's edge, and
        # the animal that hatches from them
        eggs = [(route["id"], biome["eggs"]) for route in _kids() for biome in route["biomes"] if "eggs" in biome]
        animals = _added("Animal")
        self.assertTrue(eggs)
        for route, egg in eggs:
            self.assertIn(egg["k"], animals, route)
            self.assertTrue(egg["n"] >= 1 and 0 <= egg["off"][0] < egg["off"][1], route)

    def test_a_biome_s_pond_lies_clear_of_the_road(self):
        # its own, no sight (review, 2026-12-06): clear of the road, its shoulder and its 1.6 m of sand -- the
        # water-lily pond, Thumbelina's and the Candy Kingdom's lemonade
        ponds = [(route, pond) for route in _kids() for biome in route["biomes"] for pond in biome.get("ponds", [])]
        self.assertEqual(len(ponds), 3)
        for route, pond in ponds:
            self.assertTrue(pond["r"] > 0 and pond["m"] >= 0 and pond.get("lilies", 0) >= 0, route["id"])
            self.assertGreater(abs(pond["off"]), route["width"] / 2 + 2.5 + pond["r"] + 1.6, route["id"])

    def test_the_generator_lays_the_kids_map_as_it_is_byte_for_byte(self):
        # scripts/virtual_ride/fairyland.py, rerun on the map's file, keeps everything written there and lays the same
        # loops and signs again
        tool = _generator()
        kept = trainer_page.MAPS / "fairyland" / "map.js"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "map.js"
            shutil.copy(kept, copy)
            with mock.patch.object(tool, "MAP", copy), contextlib.redirect_stdout(io.StringIO()):
                tool.main()
            self.assertEqual(copy.read_bytes(), kept.read_bytes())

    def test_the_sea_of_monsters_script_lays_its_route_and_its_land_as_they_are_byte_for_byte(self):
        tool, kept = _generator("sea_of_monsters"), trainer_page.MAPS / "fairyland"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "map.js"
            shutil.copy(kept / "map.js", copy)
            with mock.patch.object(tool.kids, "MAP", copy), contextlib.redirect_stdout(io.StringIO()):
                tool.main()
            for name in ("map.js", "sea-of-monsters.js"):
                self.assertEqual((Path(tmp) / name).read_bytes(), (kept / name).read_bytes(), name)

    def test_the_sea_of_monsters_road_lies_on_its_land_and_hangs_only_where_it_is_told_to(self):
        """js/maps.js "hung": over the strait by a bridge and over the rift in a tube; anywhere else the land comes to
        the road, or it would run on a bank or in a cutting metres high."""
        (route,) = [route for route in _kids() if "hung" in route]
        step, heights = _length_km(route) * 1000 / len(route["pts"]), _relief_at(route["relief"]["detail"])
        over = {True: [], False: []}
        for i, (lat, lon, height) in enumerate(route["pts"]):
            hung = any(a + 15 < i * step < b - 15 for a, b in route["hung"])
            if hung or not any(a - 15 < i * step < b + 15 for a, b in route["hung"]):
                over[hung].append((height - heights(lat, lon), i))
        self.assertLess(max(abs(h) for h, _ in over[False]), 4.5, max(over[False]))  # a hairpin between its 12.5 m
        self.assertGreater(min(over[True])[0], 0, min(over[True]))
        self.assertGreater(max(over[True])[0], 150)  # the rift
        for e in route["through"]:
            self.assertTrue(0 <= e["from"] < e["to"] <= step * len(route["pts"]), e)
            self.assertIn(e["k"], {"bridge", "rock", "glass"})

    def test_every_biome_has_a_sign_named_after_it_that_a_ride_may_start_at(self):
        sights = trainer_page.maps()["fairyland"]["landmarks"]
        for route in _kids():
            signs = [sight for sight in sights if sight["type"] == "signpost" and sight["routes"] == [route["id"]]]
            self.assertEqual([sign["name"] for sign in signs], [biome["name"] for biome in route["biomes"]])
            self.assertEqual([point["id"] for point in route["points"]], [sign["id"] for sign in signs])
            # a sign names the land the road goes into: told as ahead, not on the side its post stands on
            self.assertEqual({sign.get("told") for sign in signs}, {"ahead"})


def _reaches(house, y, x, half) -> bool:
    """Whether a house's walls come more than 20 cm over the edge of a road, half so wide, where it passes (y, x)."""
    if any(k < min(p[i] for p in house) - half or k > max(p[i] for p in house) + half for i, k in enumerate((y, x))):
        return False
    walls = itertools.pairwise([*house, house[0]])
    return _within((y, x), house) or min(_off((y, x), a, b) for a, b in walls) < half - 0.2


def _within(p, ring) -> bool:
    """Whether the point p lies inside a ring of points ([lat, lon] each)."""
    crossed = 0
    for a, b in zip(ring, [*ring[1:], ring[0]], strict=True):
        if (a[0] > p[0]) != (b[0] > p[0]):
            crossed += p[1] < a[1] + (b[1] - a[1]) * (p[0] - a[0]) / (b[0] - a[0])
    return crossed % 2 == 1


def _medeu_top():
    """Medeu, and its top: the island's tip where its carriageways come together, the road going on past it up the
    serpentine (onward roads nearest the tip first), how far along that road a point lies, and the turn's far point."""
    route = next(r for r in _routes() if r["id"] == "medeu")
    kx = 111320 * math.cos(math.radians(route["pts"][0][0]))

    def apart(a, b):
        return math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 111195)

    junction = [43.1585628, 77.057879]  # the island's tip, where the way up ends, by the serpentine's gate
    onward = sorted((r for r in route["roads"] if r.get("onward")), key=lambda r: apart(r["pts"][0], junction))
    serpentine, dostyk = onward
    ux, uy = (serpentine["pts"][0][1] - junction[1]) * kx, (serpentine["pts"][0][0] - junction[0]) * 111195
    n = math.hypot(ux, uy)

    def ahead(p):
        return ((p[1] - junction[1]) * kx * ux + (p[0] - junction[0]) * 111195 * uy) / n

    near = [i for i, p in enumerate(route["pts"]) if apart(p, junction) < 60]
    turn = max(near, key=lambda i: ahead(route["pts"][i]))
    top = {"kx": kx, "apart": apart, "junction": junction, "serpentine": serpentine, "dostyk": dostyk}
    return route, {**top, "ahead": ahead, "near": near, "turn": turn}


class DensifyTests(SimpleTestCase):
    def test_points_are_not_put_into_a_route_whose_surroundings_count_them_elsewhere(self):
        # its rails, walls and plants, in a file of their own, went up to 22 km off their places (review, 2026-12-26)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "map.js"
            shutil.copy(trainer_page.MAPS / "cyprus" / "map.js", copy)
            before = copy.read_bytes()
            run = subprocess.run(
                [sys.executable, "-I", "scripts/virtual_ride/densify.py", str(copy), "olympus", "15"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("surroundings", run.stderr)
            self.assertEqual(copy.read_bytes(), before)

    def test_what_a_route_counts_by_its_points_stays_at_its_metres(self):
        counted = {"tunnels": range(4), "narrow": range(2), "streets": [0], "marks": [0], "sides": [0], "other": [0]}
        counted |= {"edges": ("from", "to"), "plants": ("from", "to")}

        def places(path):
            text = path.read_text(encoding="utf-8")
            routes = json.loads(text[text.index("addMap(") + 7 : text.rindex(")")])["routes"]
            route = next(r for r in routes if r["id"] == "center")
            pts = route["pts"]
            kx = 111320 * math.cos(math.radians(pts[0][0]))
            legs = [
                math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 111195) for a, b in itertools.pairwise([*pts, pts[0]])
            ]
            along = [0, *itertools.accumulate(legs)]
            told = [item[k] for key, at in counted.items() for item in route.get(key, []) for k in at]
            return len(pts), [along[int(i)] + (i - int(i)) * [*legs, 0][int(i)] for i in told]

        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "map.js"
            shutil.copy(trainer_page.MAPS / "almaty" / "map.js", copy)
            points, before = places(copy)
            command = [sys.executable, "-I", "scripts/virtual_ride/densify.py", str(copy), "center", "9"]
            subprocess.run(command, capture_output=True, check=True)
            points_now, after = places(copy)
        self.assertGreater(points_now, 2 * points)
        self.assertGreater(len(before), 100)
        for was, now in zip(before, after, strict=True):
            self.assertAlmostEqual(was, now, delta=0.5)


class NarrowStretchTests(SimpleTestCase):
    def test_a_stretch_of_one_lane_is_refused(self):
        # the page draws a stretch of one lane as a carriageway's lane split off, beside any other way of the route
        # within a lane of it (review, 2026-12-04): carriageways.py writes those
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "map.js"
            shutil.copy(trainer_page.MAPS / "almaty" / "map.js", copy)
            before = copy.read_bytes()
            spec = [{"from": [43.2, 76.9], "to": [43.21, 76.91], "width": 4.5, "lanes": 1}]
            run = subprocess.run(
                [sys.executable, "-I", "scripts/virtual_ride/narrow.py", str(copy), "medeu", json.dumps(spec)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("one lane", run.stderr)
            self.assertEqual(copy.read_bytes(), before)
