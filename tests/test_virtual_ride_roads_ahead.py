"""The street a route turns off, going on past the turn (scripts/virtual_ride/roads_ahead.py)."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from tests import trainer_page

SCRIPT = trainer_page.PAGE.parents[3] / "scripts" / "virtual_ride" / "roads_ahead.py"
TURN, ON = [43.3, 76.81], [43.3, 76.83]
# from the turn on: a yard's drive nearest it, a street of the least class beside, a greater one 40 m to the north
WAYS = {"service": 43.30001, "unclassified": 43.30005, "tertiary": 43.30036}


class RoadsAheadTests(SimpleTestCase):
    def _ahead(self, *roads):
        route = {"id": "ring", "width": 9, "lanes": 2, "pts": [[43.3, 76.8, 700], [*TURN, 700], [43.31, 76.81, 710]]}
        head = {"id": "town", "origin": {"lat": 43.3, "lon": 76.8}, "routes": [route]}
        ways = [
            {"t": "w", "id": i, "tags": {"highway": kind}, "ll": [[lat, 76.809], [lat, 76.83]]}
            for i, (kind, lat) in enumerate(WAYS.items())
        ]
        with tempfile.TemporaryDirectory() as folder:
            page, osm = Path(folder) / "map.js", Path(folder) / "osm.json"
            page.write_text(f"addMap({json.dumps(head)});\n", encoding="utf-8")
            osm.write_text(json.dumps(ways), encoding="utf-8")
            asked = json.dumps([{"from": TURN, "toward": ON, "m": 300, **road} for road in roads])
            subprocess.run([sys.executable, "-I", SCRIPT, page, osm, "ring", asked], check=True, capture_output=True)
            text = page.read_text(encoding="utf-8")
        return json.loads(text[text.index("(") + 1 : text.rindex(")")])["routes"][0]["roads"]

    def test_a_lesser_street_goes_on_only_where_its_class_is_given(self):
        # Industrialka turns off streets of the least classes: "no way near" them, and with those classes always
        # looked at a yard's drive would go on in an avenue's stead (2026-12-27); named for one road of a call, a class
        # is looked at for that one alone
        lesser, other = self._ahead({"highway": "unclassified", "w": 8.2}, {})
        self.assertEqual({p[0] for p in lesser["pts"]}, {WAYS["unclassified"]})
        self.assertEqual({p[0] for p in other["pts"]}, {WAYS["tertiary"]})
        self.assertEqual((lesser["w"], lesser["lanes"], lesser["onward"], lesser["ahead"]), (8.2, 2, True, True))
