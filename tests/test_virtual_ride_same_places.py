"""Where two of the virtual ride's routes ride one street, it is one (scripts/virtual_ride/same_places.py)."""

import importlib.util
import itertools
import json
import math
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from tests import trainer_page

MAPS = trainer_page.PAGE.parent / "virtual-ride" / "maps"
RACE_MARKS = {"sprint-start", "sprint-finish"}  # Granfondo's race's own, no sights of the street


def _tool():
    path = trainer_page.PAGE.parents[3] / "scripts" / "virtual_ride" / "same_places.py"
    spec = importlib.util.spec_from_file_location("same_places", path)
    assert spec is not None and spec.loader is not None
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


tool = _tool()


def _real_maps():
    """every map of real places with two routes or more: (its folder's name, the map)"""
    for path in sorted(MAPS.glob("*/map.js")):
        if '"origin"' in path.read_text(encoding="utf-8"):
            the_map = tool.Map(path)
            if len(the_map.routes) > 1:
                yield path.parent.name, the_map


class SamePlacesTests(SimpleTestCase):
    def test_a_street_two_routes_ride_is_one_on_both(self):
        # the Compass station and the road by it looked one way on Shirokaya Shchel, another on the Small Ring (the
        # maintainer, 2026-12-26). A route or its surroundings changed: run scripts/virtual_ride/same_places.py on
        # its map
        for folder, pairs in tool.SHARED.items():
            the_map = tool.Map(MAPS / folder / "map.js")
            before = tool.dump([the_map.data, the_map.apart])
            with mock.patch.object(tool, "print", create=True):
                tool.settle(the_map, pairs)
            self.assertTrue(tool.dump([the_map.data, the_map.apart]) == before, folder)

    def test_nothing_is_planted_twice_on_one_place(self):
        # Abay's median had its bushes and elms twice on the Central loop and on Old Town (PR #789's review)
        for folder, the_map in _real_maps():
            for rid in the_map.routes:
                road = tool.Road(the_map, rid)
                rows = [p for p in the_map.get(rid, "plants") or [] if "from" in p]
                for a, b in itertools.combinations(rows, 2):
                    if any(a.get(k) != b.get(k) for k in ("side", "median", "grow")):
                        continue
                    start, end = (road.metres(f(a[k], b[k])) for f, k in ((max, "from"), (min, "to")))
                    self.assertLess(end - start, 1, (folder, rid, round(start), round(end)))

    def test_every_two_routes_on_one_street_are_named_as_sharing_it(self):
        with mock.patch.object(tool, "STEP_M", 25):
            for folder, the_map in _real_maps():
                joined = {rid: {rid} for rid in the_map.routes}
                for a, b in tool.SHARED.get(folder, ()):
                    both = joined[a] | joined[b]
                    joined.update(dict.fromkeys(both, both))
                roads = {rid: tool.Road(the_map, rid) for rid in the_map.routes}
                for a, b in itertools.permutations(roads, 2):
                    if b not in joined[a]:
                        self.assertEqual(tool.runs(roads[a], roads[b]), [], (folder, a, b))

    def test_a_sight_by_a_street_two_routes_ride_is_on_both(self):
        for folder, the_map in _real_maps():
            lines = {rid: tool.Road(the_map, rid).line for rid in the_map.routes}
            for sight in the_map.data.get("landmarks", []):
                if "lat" not in sight or sight.get("id") in RACE_MARKS:
                    continue
                on = sight.get("routes") or list(the_map.routes)
                place = the_map.xy((sight["lat"], sight["lon"]))
                near = {rid: q for rid in on if (q := lines[rid].near(place, reach=900))}
                if not near:
                    continue
                rid = min(near, key=lambda r, near=near: near[r][0])
                foot, way = lines[rid].at(near[rid][1])
                for other in set(the_map.routes) - set(on):
                    q = lines[other].near(foot, reach=40)
                    along = q and abs(q[3][0] * way[0] + q[3][1] * way[1]) > 0.9
                    self.assertFalse(along, (folder, sight.get("id"), sight["type"], "not on", other))

    def test_no_gap_is_left_where_two_routes_give_one_its_street_in_turn(self):
        # the Central loop comes off Granfondo's frontage road onto the Small Ring's avenue: five metres between the
        # two stretches had the loop's own marks, a dark patch with a double line across Al-Farabi
        the_map = tool.Map(MAPS / "almaty" / "map.js")
        road = tool.Road(the_map, "center")
        given = [w for r in ("small-ring", "granfondo") for w in tool.runs(road, tool.Road(the_map, r))]
        first, last = min(r[1] for r in given), max(r[2] for r in given)
        looks = [look for at, look in the_map.get("center", "marks") if first - 1 < road.metres(at) < last - 1]
        self.assertGreaterEqual(len(looks), 2)
        self.assertTrue(all("road" in look for look in looks), looks)


class MadeUpStreetTests(SimpleTestCase):
    """an avenue 2 km long, ridden east by one route: two halves of three lanes, 4 m apart, a rail on its right"""

    def setUp(self):
        self.origin = {"lat": 43.2, "lon": 76.9}
        look = {"lanes": 3, "edge": "#ffffff", "c": "#667744"}
        far, near = {"past": True, "off": 0.5}, {"off": 0.35}
        rail, wall = {"k": "rail", "side": 1, "from": 2, "to": 18}, {"k": "wall", "side": -1, "from": 2, "to": 18}
        giver = {
            "pts": self._pts([(x, 0) for x in range(0, 2001, 100)] + [(2000, 900), (0, 900)]),
            "marks": [[0, {"lanes": 3, "oneway": True}]],
            "sides": [[0, 2, 3]],
            "other": [[0, 4, 12, look], [20, None]],
            "edges": [rail | near, wall | far],
            "land": {"tones": ["#111111"], "by": [[0, "#223322"]]},
            "lit": [{"to": 1900, "every": 30, "side": 1}],
        }
        # along it for 1 km and off to the south, the avenue going on ahead from there; and back by its other half
        turns = {"pts": self._pts([(x, 0) for x in range(300, 1301, 50)] + [(1300, -800), (300, -800)])}
        turns["roads"] = [{"pts": self._pts([(1200, 0), (1900, 0)]), "w": 9, "lanes": 2, "onward": True, "ahead": True}]
        back = {"pts": self._pts([(x, 16) for x in range(1500, 299, -50)] + [(300, 700), (1500, 700)])}
        self.routes = {"giver": giver, "turns": turns, "back": back}
        self.map = self._map(self.routes)

    def _pts(self, places):
        lat, lon = self.origin["lat"], self.origin["lon"]
        return [[lat + y / 111195, lon + x / 111195 / math.cos(math.radians(lat))] for x, y in places]

    def _map(self, routes):
        plain = {"width": 12, "lanes": 3, "scenery": "city", "buildings": [], "roads": []}
        rows = [{"id": rid, **plain, **r} for rid, r in routes.items()]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "map.js"
            path.write_text(f"addMap({json.dumps({'id': 'made-up', 'origin': self.origin, 'routes': rows})});\n")
            return tool.Map(path)

    def test_a_shared_stretch_ends_where_a_slip_road_drifts_off_it(self):
        # the big lap's exit leaves the ring road a metre in forty: the lane was given the whole road's width beside it
        slip = (
            [(x, 0) for x in range(300, 901, 50)]
            + [(900 + 40 * k, -k) for k in range(1, 7)]
            + [(1300, -400), (300, -400)]
        )
        the_map = self._map({**self.routes, "slip": {"pts": self._pts(slip)}})
        ((kind, start, end, *_),) = tool.runs(tool.Road(the_map, "slip"), tool.Road(the_map, "giver"))
        self.assertEqual(kind, "own")
        self.assertLess(start, 20)
        self.assertAlmostEqual(end, 600 + 40 * tool.DRIFT_M, delta=30)

    def test_the_other_half_goes_as_far_as_the_road_ahead_takes_over(self):
        tool.give(self.map, "turns", "giver")
        road = tool.Road(self.map, "turns")
        self.assertEqual([(round(at), gap) for at, gap, *_ in road.other], [(0, 4), (900 + tool.LEAD_M, None)])
        self.assertEqual(road.width(500), (12, 3))
        self.assertEqual(self.map.get("turns", "marks")[0][1], {"lanes": 3, "oneway": True})

    def test_a_route_s_own_dual_road_elsewhere_stays_as_it_was(self):
        # given Al-Farabi's other half, the Central loop lost its own ones on Abay and Seyfullin (2026-12-27)
        pts = self._pts([(x, 0) for x in range(300, 1301, 50)] + [(1300, -100 * i) for i in range(1, 11)])
        around = {"pts": pts, "other": [[23, 3, 9, {"lanes": 2, "edge": None}], [27, None]]}
        self.map = self._map({"giver": self.routes["giver"], "around": around})
        tool.give(self.map, "around", "giver")
        rows = self.map.get("around", "other")
        self.assertEqual((rows[-2][:3], rows[-1]), ([23, 3, 9], [27, None]))
        self.assertEqual({k: rows[-2][3][k] for k in ("lanes", "edge")}, {"lanes": 2, "edge": None})
        self.assertEqual(rows[0][1:3], [4, 12])  # and the given one where the two share their road

    def test_a_road_ridden_the_other_way_by_its_other_half_looks_as_the_giver_says(self):
        tool.give(self.map, "back", "giver")
        self.assertEqual(self.map.get("back", "marks")[0][1], {"lanes": 3, "oneway": True, "edge": "#ffffff"})
        self.assertEqual(self.map.get("back", "sides")[0][1:], [2, 0, "#667744"])  # to the median's middle on its left
        self.assertEqual([e["k"] for e in self.map.get("back", "edges")], ["wall"])
        self.assertEqual(self.map.get("back", "edges")[0]["side"], 1)

    def test_the_other_half_has_the_paved_strip_the_giver_tells_and_the_rider_s_own_lamps(self):
        # Al-Farabi by the race's film (2026-12-28): the strip past its last lane was lost on the way, and of the two
        # rows of lamps along Granfondo's half only the one at its middle stayed, the flower baskets on the other gone
        lamps = [{"every": 30, "side": 1, "to": 500}, {"every": 30, "side": 1, "baskets": "#c8507e"}]
        half = [[0, 4, 12, {"lanes": 3, "edge": "#ffffff", "c": "#667744", "strip": 0.1}]]
        routes = {
            "giver": {**self.routes["giver"], "other": half},
            "back": {**self.routes["back"], "lit": lamps},
        }
        self.map = self._map(routes)
        tool.give(self.map, "back", "giver")
        self.assertEqual(self.map.get("back", "marks")[0][1]["strip"], 0.1)
        rows = self.map.get("back", "lit")
        self.assertEqual(
            [(r.get("to"), r.get("baskets")) for r in rows[:2]], [(500, None), (rows[1].get("to"), "#c8507e")]
        )

    def test_of_two_routes_riding_a_half_each_either_tells_the_other_of_its_own(self):
        own = {"lanes": 2, "edge": "#dba23a", "road": "#505355", "strip": 0.1}
        facing = {
            "pts": self._pts([(x, 16) for x in range(1500, 299, -50)] + [(300, 700), (1500, 700)]),
            "marks": [[0, own]],
            "sides": [[0, 1, 2]],
            "other": [[0, 4, 12, {"lanes": 3}], [24, None]],
            "edges": [{"k": "hatch", "side": 1, "from": 4, "to": 10, "off": 0.1}],
        }
        self.map = self._map({"giver": self.routes["giver"], "facing": facing})
        tool.give(self.map, "facing", "giver")
        past = {rid: [e for e in self.map.get(rid, "edges") if e.get("past")] for rid in ("giver", "facing")}
        self.assertEqual([(e["k"], e["side"]) for e in past["facing"]], [("rail", -1)])
        # the giver's own word on the far side, a wall, is left outside the stretch the other rides (300 to 1500 m)
        self.assertEqual([e["k"] for e in past["giver"] if 2.9 < e["from"] and e["to"] < 15.1], ["hatch"])
        self.assertTrue(
            all(e["to"] < 3.1 or e["from"] > 14.9 for e in past["giver"] if e["k"] == "wall"), past["giver"]
        )
        look = next(r[3] for r in self.map.get("giver", "other") if len(r) > 3 and r[3].get("edge") == own["edge"])
        self.assertEqual({k: look[k] for k in own}, own)
        self.assertEqual(look["by"], 2)

    def test_a_median_a_route_has_planted_itself_is_not_planted_again(self):
        # told apart by the points' numbers, a copy ending 17 m further on was a planting of its own where a line has a
        # point every 20 m (PR #789's review)
        grow = [["bush", 24, 0, 0.6, 0.7, 1]]
        facing = {
            "pts": self._pts([(x, 16) for x in range(1500, 299, -20)] + [(300, 700), (1500, 700)]),
            "marks": [[0, {"lanes": 2}]],
            "sides": [[0, 1, 2]],
            "other": [[0, 4, 12, {"lanes": 3}], [60, None]],
            "plants": [{"from": 5, "to": 59.15, "median": True, "grow": grow}],
        }
        giver = {**self.routes["giver"], "plants": [{"from": 3, "to": 14, "median": True, "grow": grow}]}
        self.map = self._map({"giver": giver, "facing": facing})
        tool.give(self.map, "facing", "giver")
        self.assertEqual([(p["from"], p["to"]) for p in self.map.get("facing", "plants")], [(5, 59.15)])

    def test_a_road_going_on_is_lit_by_the_ridden_street_s_own_posts(self):
        row = {"every": 15, "side": 1, "off": 0.4, "post": "#a2a5a6", "twin": True, "to": 900}
        self.assertEqual(tool.lamps_ahead(row, -1, to=300), {**row, "side": -1, "to": 300})

    def test_a_road_going_on_has_what_stands_by_its_half_on_the_side_it_stands(self):
        # its own half ridden the giver's way and against it, and the far one either way
        giver, seen = tool.Road(self.map, "giver"), []
        for y, ends in ((0, (300, 1300)), (0, (1300, 300)), (16, (300, 1300)), (16, (1300, 300))):
            v = {"pts": self._pts([(x, y) for x in ends])}
            look = tool.as_ridden(v, giver)
            seen.append(([(e["k"], e["side"]) for e in look["edges"]], look["w"], look["lanes"], look["median"]))
        same = (12, 3, "#667744")
        rails = [[("rail", 1)], [("rail", -1)], [("wall", -1)], [("wall", 1)]]
        self.assertEqual(seen, [(row, *same) for row in rails])
