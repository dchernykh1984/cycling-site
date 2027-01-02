"""What the maker of a route's surroundings (scripts/virtual_ride/surroundings.py) keeps of the map."""

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "virtual_ride" / "surroundings.py"
LAT, LON = 43.2, 77.0
KX, KY = 111320 * math.cos(math.radians(LAT)), 111195


def _at(x: float, y: float) -> list[float]:
    """A place, metres east and north of the route's start."""
    return [LAT + y / KY, LON + x / KX]


def _made(ways: list[tuple[dict, list[tuple[float, float]]]], width: float = 14) -> dict:
    """The surroundings of a straight road 800 m long, due east, among these ways of the map."""
    route = {"pts": [[*_at(x, 0), 900, 2] for x in range(0, 801, 50)], "width": width, "lanes": 4, "loop": False}
    osm = [{"t": "w", "id": i, "tags": tags, "ll": [_at(*p) for p in line]} for i, (tags, line) in enumerate(ways)]
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / name for name in ("route.json", "osm.json", "out.json")]
        files[0].write_text(json.dumps(route), encoding="utf-8")
        files[1].write_text(json.dumps(osm), encoding="utf-8")
        subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, files)], check=True, capture_output=True)
        return json.loads(files[2].read_text(encoding="utf-8"))


def _house(x: float, off: float) -> tuple[dict, list[tuple[float, float]]]:
    """A house eight metres square, its near wall `off` metres from the route's line."""
    return {"building": "yes"}, [(x, off), (x + 8, off), (x + 8, off + 8), (x, off + 8), (x, off)]


class SurroundingsTests(SimpleTestCase):
    def test_a_house_right_by_the_road_is_kept_though_the_route_is_wider_elsewhere(self):
        # by half the route's own width and two metres a restaurant on a bend and fifty dachas by a lane were left out
        # where the road is five metres wide (the maintainer, 2026-12-26); the page leaves out what stands on the road
        made = _made([_house(100, 1), _house(200, 3.5), _house(300, 12)])
        near = sorted(min(round((p[0] - LAT) * KY, 1) for p in b["pts"]) for b in made["buildings"])
        self.assertEqual(len(near), 2, near)
        self.assertAlmostEqual(near[0], 3.5, delta=0.6)

    def test_a_greenhouse_is_told_as_one_and_not_as_a_house(self):
        # one stood by the sea road of Polis as a long grey house with rows of windows (the maintainer's ticket 812)
        corners = [(100, 12), (160, 12), (160, 30), (100, 30), (100, 12)]
        made = _made([({"building": "greenhouse", "colour": "white"}, corners), _house(200, 12)])["buildings"]
        told = [(b.get("kind"), b["h"], b.get("c")) for b in made]
        self.assertEqual(told, [("greenhouse", 4.5, None), (None, 6, None)])

    def test_a_ruin_is_told_as_one_and_not_left_out(self):
        # an abandoned village by Polis' first climb was not there at all (the maintainer's ticket 812)
        made = _made([({"building": "ruins"}, _house(100, 12)[1]), _house(200, 12)])["buildings"]
        self.assertEqual([(b.get("kind"), b["h"]) for b in made], [("ruin", 3), (None, 6)])

    def test_a_street_mapped_with_too_many_lanes_on_one_piece_is_as_wide_there_as_before_and_after_it(self):
        # Seifullin's two underpasses, seven lanes on the map between pieces of two: their walls stood on the road
        # beside them
        street = [("2", 100, 60), ("7", 60, -60), ("2", -60, -100)]
        made = _made([({"highway": "secondary", "lanes": n}, [(400, a), (400, b)]) for n, a, b in street])
        widths = {road["w"] for road in made["roads"]}
        self.assertEqual(widths, {7.1}, made["roads"])

    def test_a_street_wider_on_one_piece_than_beside_it_stays_so(self):
        street = [("2", 100, 60), ("4", 60, -60), ("2", -60, -100)]
        made = _made([({"highway": "secondary", "lanes": n}, [(400, a), (400, b)]) for n, a, b in street])
        self.assertIn(13.7, {road["w"] for road in made["roads"]})

    def test_a_short_way_between_two_roads_is_kept(self):
        # Ushkonyr's side road at 0.86 km broke off by the junction it comes from, its link of 8 m left out (2026-12-27)
        lines = [[(400, 100), (400, 40)], [(400, 40), (405, 36)], [(405, 36), (500, 36)]]
        self.assertEqual(len(_made([({"highway": "unclassified"}, line) for line in lines])["roads"]), 3)

    def test_an_unpaved_road_has_a_colour_of_its_own_and_a_paved_track_none(self):
        # every track by Polis and Olympus was drawn as asphalt, their edge lines and all (the maintainer, 2026-12-27)
        kinds = [
            ({"highway": "track"}, True),
            ({"highway": "track", "surface": "asphalt"}, False),
            ({"highway": "track", "tracktype": "grade1"}, False),
            ({"highway": "residential", "surface": "gravel"}, True),
            ({"highway": "residential"}, False),
        ]
        made = _made([(tags, [(100 + 100 * i, 60), (100 + 100 * i, 20)]) for i, (tags, _) in enumerate(kinds)])
        told = {round((r["pts"][0][1] - LON) * KX / 100) - 1: r.get("c") for r in made["roads"]}
        self.assertEqual(told, {i: "#75684f" if bare else None for i, (_, bare) in enumerate(kinds)})
