"""The points a ride may start, finish or be timed at along each route: the sights it passes (the maintainer,
2026-11-30).

    python scripts/virtual_ride/route_points.py [page URL]

Opens the virtual ride page (the local site's, by default) and, on each route's own track as the page lays it out,
finds the sights its map has within NEAR_M of the road -- all but those marked "point": false or "quiet" there, and of
a sight of some routes alone ("routes") on those only: where the road passes closest to each -- on a road ridden there
and back, once each way, labelled "there" and "back", or the way there alone for one marked "way": "there" -- in metres
past the route's start line, as a ride's start is kept. Writes them into the maps' files as each route's "points", and
an "id" onto each sight they name; the other entries' text stays as it is. Rerun after a route or a sight changes:
tests/e2e/test_virtual_ride_points.py checks the points still lie where the page finds them.
"""

import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MAPS = Path(__file__).resolve().parents[2] / "trainer" / "static" / "trainer" / "virtual-ride" / "maps"
PAGE = "http://127.0.0.1:8000/static/trainer/virtual-ride.html?lang=en"

# On the page: each route's passes of each sight of its map. A pass is where the road comes closest, within NEAR_M;
# one further than CLOSEST_PLUS_M beyond the sight's closest is the road's other side of a hairpin, not a pass; two
# within MERGE_M of each other are one, the closer -- the loop at the top of a climb passes its sign twice.
FIND = """() => {
  const NEAR_M = 250, CLOSEST_PLUS_M = 60, MERGE_M = 1000;
  // a ring's other way round has its points of its own way's (js/reverse.js)
  return ROUTES.filter(r => !r.of).map(r => {
    const T = buildTrack(r), end = T.L;
    const points = [];
    const told = lm => lm.point !== false && !quietOn(lm, r.id);
    const its = lm => lm.city === r.city && told(lm) && (!lm.routes || lm.routes.includes(r.id));
    LANDMARKS.filter(its).forEach(lm => {
      const q = proj(lm.lat, lm.lon, T.origin), d = i => Math.hypot(T.X[i] - q.x, T.Z[i] - q.z);
      let passes = [];
      for (let i = 1; i + 1 < T.N; i++) {
        const v = d(i);
        if (v <= NEAR_M && v <= d(i - 1) && v < d(i + 1)) passes.push({ s: T.D[i], d: v });
      }
      if (!passes.length) return;
      const closest = Math.min(...passes.map(p => p.d));
      passes = passes.filter(p => p.d <= closest + CLOSEST_PLUS_M);
      const kept = [];
      passes.forEach(p => {
        const last = kept[kept.length - 1];
        if (last && p.s - last.s < MERGE_M) { if (p.d < last.d) Object.assign(last, p); } else kept.push(p);
      });
      let at = kept.map(p => Math.round(p.s - COURSE_S0)).filter(m => m >= 0 && m <= end);
      // a sight of the way there alone, its first pass: the sprint's start and finish on Granfondo's way west, which
      // its way back passes on the avenue's other side
      if (lm.way === 'there') at = at.slice(0, 1);
      // the page opened in English (PAGE): a sight's name is its English one, which its id is made of
      at.forEach((m, k) => points.push({
        id: lm.id || '', name: lm.name, m, way: at.length === 2 ? (k ? 'back' : 'there') : ''
      }));
    });
    return { id: r.id, city: r.city, points: points.sort((a, b) => a.m - b.m) };
  });
}"""


def slug(name: str) -> str:
    """A sight's id from its English name: "the Cosmostation sign" is cosmostation-sign."""
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"^the ", "", name.lower())).strip("-")


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else PAGE
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url)
        page.wait_for_function("typeof ROUTES !== 'undefined' && ROUTES.length", polling=100)
        found = page.evaluate(FIND)
        browser.close()
    by_map: dict[str, list[dict]] = {}
    for route in found:
        by_map.setdefault(route["city"], []).append(route)
    for city, routes in by_map.items():
        write(MAPS / city / "map.js", routes)


def write(path: Path, routes: list[dict]) -> None:
    text = path.read_text(encoding="utf-8")
    # a sight's own id names its points; one with none gets one made from its English name (the Medeu road's bus
    # stops, given theirs by hand, were named another way by their points, which then named no sight -- 2026-12-08)
    named = {point["name"] for route in routes for point in route["points"] if not point.get("id")}
    for name in sorted(named):
        text = _give_id(text, name)
    for route in routes:
        points = [
            {"id": p.get("id") or slug(p["name"]), "m": p["m"], **({"way": p["way"]} if p["way"] else {})}
            for p in route["points"]
        ]
        text = _set_points(text, route["id"], points)
    path.write_text(text, encoding="utf-8")
    print(path.parent.name, {r["id"]: len(r["points"]) for r in routes})


def _give_id(text: str, english: str) -> str:
    """The sight named `english` gets an id, once; one that has it keeps it."""
    at = text.find(f'"en": {json.dumps(english, ensure_ascii=False)}')
    if at < 0:
        raise SystemExit(f"no sight named {english!r}")
    # each sight on a line of its own: its entry opens at the line's first brace
    start = text.find("{", text.rfind("\n", 0, at) + 1)
    head = text[start : text.find('"name"', start)]
    if not head.startswith(('{"type": ', '{"id": ')):
        raise SystemExit(f"the sight {english!r} is not on a line of its own")
    if '"id": ' in head:
        return text
    return text[:start] + '{"id": ' + json.dumps(slug(english)) + ", " + text[start + 1 :]


def _set_points(text: str, route: str, points: list[dict]) -> str:
    """The route's points written just after its id, in place of any it had wherever its entry has them: one
    turn_on_road.py wrote further on stayed, and the entry's later points were the ones read (Medeu, 2026-12-03)."""
    key = '{"id": ' + json.dumps(route) + ", "
    at = text.find(key)
    if at < 0:
        raise SystemExit(f"no route {route!r}")
    rest = at + len(key)
    _, end = json.JSONDecoder().raw_decode(text, at)
    entry = text[rest:end]
    while old := re.search(r'"points": \[[^\]]*\],\s*|,\s*"points": \[[^\]]*\]', entry):
        entry = entry[: old.start()] + entry[old.end() :]
    text = text[:rest] + entry + text[end:]
    if not points:
        return text
    return text[:rest] + '"points": ' + json.dumps(points, ensure_ascii=False) + ", " + text[rest:]


if __name__ == "__main__":
    main()
