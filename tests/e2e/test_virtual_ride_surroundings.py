"""What stands round a virtual ride's route (js/surroundings.js) and the rider's line through its corners: the
roads it meets lie under its own road where they cross it, a bridge over it clears it and stands beside it, a
tunnel's roof clears the road under it, a dual carriageway's barrier stands between its halves, power lines stand
off the road and hang high over it, and a rider on a route that carries its line rides it within the road."""

import itertools
import math

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _surroundings, _trainer_in_its_menu

pytestmark = pytest.mark.scenes

# Every route the maps carry, its scene built once (a browser without 3D builds it all the same), and what a check
# finds wrong in it: `check` is the body of a function of (r, T, W, kids, out), out a list of faults to push to.
SCENES = """(check) => {
  if (!scene) {
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
  // the land as it is drawn: its grid's corners, or the ground kept of a land cut finer by its road
  // (test_virtual_ride_land.py holds that ground to what is drawn)
  window.drawnLand = kids => {
    const land = kids.find(m => m.name === 'land'), g = land.geometry, q = g.parameters; g.computeBoundingBox();
    const { min, max } = g.boundingBox;
    return land.userData.ground
      || groundOf(g.attributes.position, min.x, min.z, max.x, max.z, q.widthSegments, q.heightSegments);
  };
  const f = new Function('r', 'T', 'W', 'kids', 'out', check);
  return ROUTES.flatMap(r => {
    const w = buildWorld(r), out = [];
    f(r, w.T, r.width, scenery.children, out);
    return out;
  });
}"""


def _faults(page: Page, live_server, check: str) -> list[str]:
    """What the check finds wrong on every route; the check marks a route it found something to check on with
    "seen:", and some route has to be one -- a check that finds nothing anywhere checks nothing."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    found = page.evaluate(SCENES, check)
    assert any(line.startswith("seen:") for line in found), "no route has what this checks"
    return [line for line in found if not line.startswith("seen:")]


@pytest.mark.django_db(transaction=True)
def test_riders_keep_to_the_side_their_country_drives_on_and_turn_back_the_same_way_round(page: Page, live_server):
    # on Cyprus traffic keeps left, and so do the riders on every route of it (the maintainer, 2026-12-26): not a metre
    # right of the road's middle, one who passes another nearer that middle, and round the circle at the top of Olympus
    # clockwise, their own side of the road all the way; on the right of it, and round the other way, everywhere else
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    rows = page.evaluate(
        """() => ROUTES.map(r => {
          world = buildCourse(r);
          const T = world.T, keep = keepLane(r.width), o = {}, aside = (lane, s) => {
            riderPos({ lane }, o, s); return (o.px - o.x) * o.rx + (o.pz - o.z) * o.rz; };
          let left = 0, right = 0, inward = 0, n = 0;
          for (let s = 0; s < T.L; s += 10, n++) {
            const at = aside(keep, s), passing = aside(keep - .8, s);
            if (at < -1e-6) left++; else if (at > 1e-6) right++;
            if (Math.abs(passing) < Math.abs(at)) inward++;
          }
          // the way round each circle: the sum of its steps' turns about its middle, east to south above nought
          const round = turningCircles(T, r).map(c => {
            let turn = 0, was = null;
            for (let i = 0; i < T.N; i++) {
              if (Math.hypot(T.X[i] - c.x, T.Z[i] - c.z) > c.r) { was = null; continue; }
              riderPos({ lane: keep }, o, T.D[i]);
              const way = Math.atan2(o.pz - c.z, o.px - c.x);
              if (was != null) turn += ((way - was + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
              was = way;
            }
            return turn;
          });
          return [r.id, r.city, left / n, right / n, inward / n, round];
        })"""
    )
    assert {row[1] == "cyprus" for row in rows if row[5]} == {True, False}, "a circle on each side"
    for route, city, left, right, inward, turns in rows:
        if city == "cyprus":
            assert right == 0 and left > 0.99 and inward > 0.99, (route, left, right, inward)
            assert all(turn > math.pi for turn in turns), (route, turns)
        else:
            assert right > 0.9, (route, left, right)
            assert all(turn < -math.pi for turn in turns), (route, turns)


@pytest.mark.django_db(transaction=True)
def test_nothing_stands_in_the_middle_of_a_turning_circle(page: Page, live_server):
    # what stands along the road by its km follows the route's line, round a circle too: once riders turned the other
    # way about on Olympus, the last of the wall by its road stood in the circle's middle (2026-12-26). A block or a
    # sign may stand on the asphalt's edge, but nothing grows on it (2027-01-02)
    faults = _faults(
        page,
        live_server,
        """
        const circles = turningCircles(T, r);
        if (!circles.length) return;
        out.push('seen:' + r.id);
        const v = new THREE.Vector3(), m = new THREE.Matrix4(), found = new Set();
        const inside = (x, z, room) => circles.find(c => Math.hypot(x - c.x, z - c.z) < c.r + room);
        scenery.updateMatrixWorld(true);
        scenery.traverse(o => {
          const p = o.geometry && o.geometry.attributes.position;
          for (let k = 0; p && k < (o.isInstancedMesh ? o.count : 1); k++) {
            if (o.isInstancedMesh) o.getMatrixAt(k, m); else m.identity();
            m.premultiply(o.matrixWorld);
            if (o.isInstancedMesh && !inside(m.elements[12], m.elements[14], 20)) continue;
            for (let i = 0; i < p.count; i++) {
              v.fromBufferAttribute(p, i).applyMatrix4(m);
              const grown = o.name === 'grown', c = inside(v.x, v.z, grown ? 0 : -2), up = c && v.y - c.y;
              if (c && up > .3 && up < (grown ? 1.5 : 4)) { found.add(o.name || o.geometry.type); break; }
            }
          }
        });
        found.forEach(name => out.push(r.id + ': ' + name));
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rider_rides_the_route_s_line_through_its_corners_and_stays_on_its_road(page: Page, live_server):
    faults = _faults(
        page,
        live_server,
        """
        const o = {}, keep = keepLane(W);
        if (T.share) out.push('seen:' + r.id);
        world = buildCourse(r); // laneOf reads the course being ridden
        for (let s = 0; s < T.L; s += 5) {
          sampleAt(T, s, o); const { lo, hi } = roadSpan(T, s); // the road as wide as it is there
          // the lanes riders keep: the right one, a bunch's narrowest and widest
          for (const lane of [keep, .8, W / 2 - 1]) {
            const at = laneOf({ lane }, o, s);
            if (at < lo + .6 - 1e-6 || at > hi - .6 + 1e-6) {
              out.push(r.id + ': off the road at ' + Math.round(s) + ' m'); return;
            }
          }
          // the rider keeping their lane rides the route's line; where traffic keeps left (T.hand), left of the middle
          if (Math.abs(laneOf({ lane: keep }, o, s) - clamp(T.hand * o.line, lo + .6, hi - .6)) > 1e-6) {
            out.push(r.id + ': off its line at ' + Math.round(s) + ' m'); return;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rider_alone_keeps_along_the_edge_of_the_carriageway(page: Page, live_server):
    # they rode 3.2 m right of the middle at most, whatever the road: by the edge of Medeu's second lane, 3.4 m off its
    # edge (the maintainer, 2026-12-28). By the edge on their country's side on every route, 1.5 m in from it or half a
    # metre from the line of a paved strip, and never nearer -- a lane split off aside, its edges its own --; farther
    # in where the road narrows, round a bend to that side, by a corner's apex and round a turn on the road
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    rows = page.evaluate(
        """() => ROUTES.map(r => {
          world = buildCourse(r); // laneOf reads the course being ridden
          const T = world.T, o = {}, rider = { lane: keepLane(r.width) }, marks = r.marks || [];
          const strip = s => (marks.filter(([k]) => routeAt(T, k) <= s).pop() || [0, {}])[1].strip || 0;
          const from = s => { // metres from the edge on the rider's side, and from where their line would have them
            const { lo, hi } = roadSpan(T, s), at = laneOf(rider, sampleAt(T, s, o), s);
            const edge = T.hand > 0 ? hi - at : at - lo;
            return [edge, edge - Math.max(1.5, T.hand > 0 ? strip(s) * (hi - lo) + .5 : 0)];
          };
          let n = 0, by = 0, near = [9, 0];
          for (let s = 2; s < T.L; s += 5) {
            const i = sampleOf(T, s), [edge, off] = from(s);
            if (T.lane && [-2, -1, 0, 1, 2].some(k => T.lane[clamp(i + k, 0, T.N - 1)])) continue;
            if (edge < near[0]) near = [edge, Math.round(s)];
            if (T.share && T.share[i] < .98) continue; // by an apex, round a turn on the road
            n++; if (off < .7) by++;
          }
          return [r.id, r.city, by / n, ...near, r.id === 'medeu' ? from(2300)[0] : null];
        })"""
    )
    assert {row[1] == "cyprus" for row in rows} == {True, False}, "a route on each side"
    for route, _, by_the_edge, nearest, where, _ in rows:
        assert by_the_edge > 0.85, (route, by_the_edge)
        assert nearest > 1.45, (route, nearest, where)
    assert next(row[-1] for row in rows if row[0] == "medeu") == pytest.approx(1.5, abs=0.05)


@pytest.mark.django_db(transaction=True)
def test_a_road_the_route_meets_lies_under_its_road_where_they_cross(page: Page, live_server):
    faults = _faults(
        page,
        live_server,
        """
        const roads = kids.find(o => o.name === 'roads');
        if (!roads) return;
        out.push('seen:' + r.id);
        const p = roads.geometry.attributes.position;
        for (let i = 0; i < p.count; i++) {
          const n = routeNearest(T, p.getX(i), p.getZ(i));
          if (n.d >= halfAt(T, n.s) - .2) continue; // on the road as wide as it is there
          // against the route's height there, between its samples: its nearest sample's stood up to 28 cm off on
          // Medeu's 14% (2026-12-21)
          const up = p.getY(i) - routeAcross(T, p.getX(i), p.getZ(i)).y;
          // 4.5 m up and more: a road onto a bridge over the route, its end over the road's edge, clear of a rider
          // as the bridge's deck is; the valley drawn on past a finish (past T.L) is no road a rider rides
          if (n.s <= T.L && overTunnel(T, n.s) == null && up > .05 && up < 4.5) {
            out.push(r.id + ': a road ' + up.toFixed(2) + ' m over the route at ' + Math.round(n.s) + ' m');
            return;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_roads_round_the_route_lie_on_the_land_not_under_it(page: Page, live_server):
    # a stretch between two points of a road crossed a fold of the land drawn -- its planes tens of metres wide --
    # and went under it, by up to 6 m on Medeu's slopes; a road beside a tunnel's ramp or by the valley drawn on past
    # Medeu's finish was pulled down to them. Inside every triangle of the roads' mesh: at most half a metre under,
    # at one point in a hundred
    faults = _faults(
        page,
        live_server,
        """
        const roads = kids.find(m => m.isMesh && m.name === 'roads');
        if (!roads) return;
        out.push('seen:' + r.id);
        const drawn = drawnLand(kids);
        const p = roads.geometry.attributes.position, idx = roads.geometry.index.array;
        let all = 0, under = 0, worst = 0;
        for (let t = 0; t < idx.length; t += 3) {
          for (const [u, v] of [[.33, .33], [.6, .2], [.2, .6]]) {
            const w = 1 - u - v, at = k => [p.getX(idx[t + k]), p.getY(idx[t + k]), p.getZ(idx[t + k])];
            const [a, c, d] = [at(0), at(1), at(2)];
            const mix = j => a[j] * w + c[j] * u + d[j] * v, x = mix(0), y = mix(1), z = mix(2);
            if (x <= T.box.x0 || x >= T.box.x1 || z <= T.box.z0 || z >= T.box.z1) continue;
            all++;
            const deep = drawn(x, z) - y;
            if (deep > .02) { under++; worst = Math.max(worst, deep); }
          }
        }
        if (worst > .6 || under > all / 100) {
          out.push(r.id + ': ' + under + ' of ' + all + ', down to ' + worst.toFixed(2) + ' m');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_roads_round_the_route_keep_where_each_road_s_band_lies(page: Page, live_server):
    # for the desktop app, which gives each road its lines, its verge and a bank down to the land: every point of the
    # roads' mesh belongs to one road's band, its points in pairs across the road, as wide as the road at most -- a ramp
    # begins at its deck's own corners, as wide as the deck
    faults = _faults(
        page,
        live_server,
        """
        const roads = kids.find(m => m.isMesh && m.name === 'roads');
        if (!roads) return;
        out.push('seen:' + r.id);
        const strips = roads.userData.strips, p = roads.geometry.attributes.position;
        const deck = Math.max(0, ...(r.over || []).filter(b => !b.foot).map(b => b.w));
        if (!strips || !strips.length) { out.push(r.id + ': no strips'); return; }
        let next = 0, wide = 0;
        for (const strip of strips) {
          if (strip.at !== next || strip.n < 2) { out.push(r.id + ': a band out of its place at ' + strip.at); return; }
          next += 2 * strip.n;
          for (let i = 0; i < strip.n; i++) {
            const a = strip.at + 2 * i, across = Math.hypot(p.getX(a + 1) - p.getX(a), p.getZ(a + 1) - p.getZ(a));
            const end = strip.ramp && (!i || i === strip.n - 1);
            if (across > (end ? Math.max(strip.w, deck) : strip.w) + .01) wide++;
          }
        }
        if (next !== p.count) out.push(r.id + ': ' + next + ' points in bands of ' + p.count);
        if (wide) out.push(r.id + ': ' + wide + ' pairs wider than their road');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_roads_round_the_route_keep_to_the_land_across_a_slope(page: Page, live_server):
    # held up to the land half a road past its upper edge, a road across a slope hung its lower edge 1-2 m over the land
    # drawn, at 351 of Medeu's points (review, 2026-12-04): it keeps the slope across, raised only where a fold of the
    # land rises over it. Every point of the roads 25 m and more from the route -- on a route with no bridge over it,
    # whose roads climb onto its decks --, a metre over the land at most, at one point in a hundred. A dirt road alone:
    # one of asphalt is levelled into the land, a bank under its lower edge (the next test)
    faults = _faults(
        page,
        live_server,
        """
        const roads = kids.find(m => m.isMesh && m.name === 'roads');
        if (!roads || r.over) return;
        out.push('seen:' + r.id);
        const drawn = drawnLand(kids);
        const p = roads.geometry.attributes.position;
        let all = 0, high = 0;
        for (const strip of roads.userData.strips) for (let i = strip.at; i < strip.at + 2 * strip.n; i++) {
          const x = p.getX(i), z = p.getZ(i);
          if (!strip.c || routeGap(T, x, z) < W / 2 + 25) continue;
          all++;
          // on a hillside of 40 % and more a forest track's lower edge hangs by what the land falls over its width
          const falls = Math.hypot(drawn(x + 5, z) - drawn(x - 5, z), drawn(x, z + 5) - drawn(x, z - 5)) / 10;
          if (p.getY(i) - drawn(x, z) > Math.max(1, strip.w * falls)) high++;
        }
        if (high > all / 100) out.push(r.id + ': ' + high + ' of ' + all + ' points over 1 m over the land');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_side_road_of_asphalt_is_levelled_into_the_land_and_one_of_dirt_is_no_wall(page: Page, live_server):
    # every side road lay draped over the relief, up to 127 % across and 73 % along (the maintainer, 2026-12-31, #802:
    # "a road is usually laid by levelling it" -- one of asphalt; a dirt road lies on the land, "but cannot be nearly
    # vertical: better without them than such crooked odd walls"). Asphalt: level across but where it lies on another
    # road; along 20 m no steeper than 12 % or than the land is over 100 m there; never under the land, and a bank
    # wherever its edge stands over it. Dirt: no steeper than 30 % over 20 m along, nor tilted over half, and no piece
    # of a cut one under 30 m, its cut ends on the land and not on edge. A petrol station's yard, strips of plain grey,
    # has no road's banks in it. Nothing over the asphalt: not the land, nor the route's own bank, under which a street
    # along the Small ring lay for a kilometre (#802 review)
    faults = _faults(
        page,
        live_server,
        """
        const roads = kids.find(m => m.isMesh && m.name === 'roads');
        if (!roads) return;
        out.push('seen:' + r.id);
        const land = drawnLand(kids), p = roads.geometry.attributes.position;
        const at = i => [p.getX(i), p.getY(i), p.getZ(i)];
        const sides = kids.find(m => m.name === 'side banks'), index = sides && sides.geometry.index.array;
        const bank = sides ? surfaceOf(sides.geometry.attributes.position.array, index) : () => null;
        const top = surfaceOf(p.array, roads.geometry.index.array); // the uppermost road there
        const slopes = kids.filter(m => m.isMesh && m.name === 'fills').map(({ geometry: g }) => surfaceOf(
          g.attributes.position.array, g.index ? g.index.array : g.attributes.position.array.map((_, i) => i)));
        const walks = kids.filter(m => m.isMesh && m.name === 'shoulders')
          .map(({ geometry: g }) => surfaceOf(g.attributes.position.array, g.index.array));
        const count = { rows: 0, tilted: 0, steep: 0, under: 0, bare: 0, grassy: 0, covered: 0, through: 0 };
        const worst = {}, told = [];
        const note = (key, by, x, z) => {
          count[key]++;
          if (!(worst[key] && worst[key][0] >= by)) {
            const u = unproj(x, z, T.origin);
            worst[key] = [by, by.toFixed(2) + ' at ' + u.lat.toFixed(5) + ', ' + u.lon.toFixed(5)];
          }
        };
        const length = pts => pts.slice(1).reduce((sum, p, i) => sum + Math.hypot(p.x - pts[i].x, p.z - pts[i].z), 0);
        const tips = r.roads.filter(x => x.c).flatMap(x => [x.pts[0], x.pts[x.pts.length - 1]]).map(p => xzOf(T, p));
        const short = r.roads.filter(x => x.c).map(x => x.pts.map(p => xzOf(T, p))).filter(q => length(q) < 45).flat();
        for (const strip of roads.userData.strips) {
          if (strip.ramp) continue;
          const rows = [];
          for (let i = 0; i < strip.n; i++) {
            const a = at(strip.at + 2 * i), b = at(strip.at + 2 * i + 1), x = (a[0] + b[0]) / 2, z = (a[2] + b[2]) / 2;
            const was = rows[i - 1], n = routeNearest(T, x, z);
            rows.push({ a, b, x, z, y: (a[1] + b[1]) / 2,
              cum: was ? was.cum + Math.hypot(x - was.x, z - was.z) : 0,
              off: pastRoad(T, x, z, n), tilt: (b[1] - a[1]) / (Math.hypot(a[0] - b[0], a[2] - b[2]) || 1) });
          }
          const L = rows[rows.length - 1].cum, pick = d => {
            let i = 0; while (i + 2 < rows.length && rows[i + 1].cum < d) i++;
            const u = rows[i], v = rows[i + 1], f = (d - u.cum) / (v.cum - u.cum || 1);
            return { x: u.x + (v.x - u.x) * f, y: u.y + (v.y - u.y) * f, z: u.z + (v.z - u.z) * f }; // past an end too
          };
          if (strip.c && L < 29 && !short.some(q => Math.hypot(q.x - rows[0].x, q.z - rows[0].z) < 45))
            out.push(r.id + ': a piece of a dirt road ' + L.toFixed(0) + ' m long');
          const high = d => { const q = pick(d); return reliefAt(T, q.x, q.z) ?? terrainH(T, q.x, q.z); };
          if (strip.c) for (const q of [rows[0], rows[rows.length - 1]]) {
            if (tips.some(t => Math.hypot(t.x - q.x, t.z - q.z) < .6)) continue; // the track's own end
            const up = q.y - land(q.x, q.z);
            if (up > 1.5 || Math.abs(q.tilt) > .62) told.push([9, `a track is cut ${up.toFixed(1)} m up`, q]);
          }
          rows.forEach((q, i) => {
            if (!strip.c && rows[i + 1]) {
              const c = rows[i + 1], on = (u, f) => [0, 1, 2].map(k => (q.a[k] * (1 - u) + q.b[k] * u) * (1 - f)
                + (c.a[k] * (1 - u) + c.b[k] * u) * f);
              const spots = [.1, .5, .9].flatMap(u => [.25, .5, .75].map(f => on(u, f)))
                .filter(([x, , z]) => pastRoad(T, x, z, routeNearest(T, x, z)) > .5)
                .filter(([x, , z]) => !walks.some(f => f(x, z) != null)); // under the route's pavement, on its shelf
              const over = f => Math.max(-9, ...spots.map(([x, y, z]) => (f(x, z) ?? -Infinity) - y));
              const grass = Math.max(-9, ...slopes.map(over)), soil = over(land);
              if (grass > .15) note('covered', grass, q.x, q.z);
              if (soil > .1) note('through', soil, q.x, q.z);
            }
            if (q.off < strip.w) return; // by the route's own road it has that one's height
            const yard = strip.c && new THREE.Color(strip.c).getHSL({}).s < .04;
            if (yard) for (const [x, , z] of [q.a, [q.x, 0, q.z], q.b]) {
              const grass = bank(x, z); // of a road across the yard, standing in it
              if (grass != null && grass > top(x, z)) note('grassy', grass - top(x, z), x, z);
            }
            const climb = L < 20 || q.cum + 20 > L ? 0 : Math.abs(pick(q.cum + 20).y - q.y) / 20;
            if (strip.c) {
              if (climb > .34) told.push([climb, 'a dirt road climbs ' + climb.toFixed(2), q]);
              let sum = 0, k = 0;
              for (let j = i; j < rows.length && rows[j].cum < q.cum + 20; j++) { sum += rows[j].tilt; k++; }
              const tilt = Math.abs(sum / k);
              if (q.cum + 20 < L && tilt > .62) told.push([tilt, 'a dirt road tilts ' + tilt.toFixed(2), q]);
              return;
            }
            count.rows++;
            if (Math.abs(q.tilt) > .06) note('tilted', Math.abs(q.tilt), q.x, q.z);
            const real = Math.abs(high(q.cum + 50) - high(q.cum - 50)) / 100;
            if (climb > Math.max(.12, real) + .06) note('steep', climb - Math.max(.12, real), q.x, q.z);
            for (const [e, o] of [[q.a, q.b], [q.b, q.a]]) {
              const over = e[1] - land(e[0], e[2]), wide = Math.hypot(e[0] - o[0], e[2] - o[2]) || 1;
              if (over < -.15) note('under', -over, e[0], e[2]);
              if (over < .6 || T.roadsDrawn.length > 1 && onLaid(e, strip)) continue;
              const top = bank(e[0] + (e[0] - o[0]) / wide * .2, e[2] + (e[2] - o[2]) / wide * .2);
              if (top == null || top < e[1] - .5) note('bare', over, e[0], e[2]);
            }
          });
        }
        function onLaid(e, strip) { return roads.userData.strips.some(s => {
          if (s === strip) return false;
          for (let i = 0; i < s.n; i++) {
            const a = at(s.at + 2 * i), b = at(s.at + 2 * i + 1);
            if (Math.hypot((a[0] + b[0]) / 2 - e[0], (a[2] + b[2]) / 2 - e[2]) < s.w / 2 + 4) return true;
          }
          return false;
        }); }
        const most = { tilted: .03, steep: .02, under: .01, bare: .01, grassy: 0, covered: .002, through: .0015 };
        for (const key in most) if (count[key] > most[key] * count.rows)
          out.push(`${r.id}: ${count[key]} of ${count.rows} rows ${key}, the worst by ${worst[key][1]}`);
        if (told.length) {
          const [, what, q] = told.sort((a, b) => b[0] - a[0])[0], u = unproj(q.x, q.z, T.origin);
          out.push(r.id + ': ' + told.length + ' rows: ' + what + ' at ' + u.lat.toFixed(5) + ', ' + u.lon.toFixed(5));
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_side_road_goes_round_its_turn_not_about_one_point(page: Page, live_server):
    # the map makes some 2100 turns of over 45 degrees in one point: the gravel of a track's one leg lay across the
    # other's (#802). Round an arc now, but where a road comes back on itself
    faults = _faults(
        page,
        live_server,
        """
        if (!T.levels) return;
        out.push('seen:' + r.id);
        for (const l of T.levels.values()) {
          const way = l.q.slice(1).map((p, i) => Math.atan2(p.z - l.q[i].z, p.x - l.q[i].x));
          const turns = way.slice(1).map((a, i) => Math.abs(Math.atan2(Math.sin(a - way[i]), Math.cos(a - way[i]))));
          const i = turns.findIndex(a => a > .6 && a < 3);
          if (i < 0) continue;
          const u = unproj(l.q[i + 1].x, l.q[i + 1].z, T.origin), by = (turns[i] * 57.3).toFixed(0);
          out.push(`${r.id}: a side road turns by ${by} in one point at ${u.lat.toFixed(5)}, ${u.lon.toFixed(5)}`);
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_bridge_over_the_route_clears_its_road_and_stands_beside_it(page: Page, live_server):
    faults = _faults(
        page,
        live_server,
        """
        const deck = kids.find(o => o.name === 'overpasses'), piers = kids.find(o => o.name === 'piers');
        if (!deck) return;
        out.push('seen:' + r.id);
        const p = deck.geometry.attributes.position;
        for (let i = 0; i < p.count; i++) {
          const n = routeNearest(T, p.getX(i), p.getZ(i));
          if (n.d < W / 2 && p.getY(i) - n.y < 4.5) {
            out.push(r.id + ': a bridge ' + (p.getY(i) - n.y).toFixed(1) + ' m over the road'); return;
          }
        }
        const m = new THREE.Matrix4(), v = new THREE.Vector3();
        for (let i = 0; i < (piers ? piers.count : 0); i++) {
          piers.getMatrixAt(i, m); v.setFromMatrixPosition(m);
          const n = routeNearest(T, v.x, v.z);
          if (n.d >= halfAt(T, n.s) + .5) continue;
          out.push(r.id + ': a pier ' + n.d.toFixed(1) + ' m from the route'); return;
        }
        // a flyover's bank is whole up to the wall where its deck begins -- by the big Granfondo ring one looked in
        // between its side and that wall: from under the deck to the wall, a step on, to each side --, and its road is
        // not drawn a second time on the land under it (#802 review)
        const land = drawnLand(kids), all = kids.filter(o => o.name === 'overpasses'), ray = new THREE.Raycaster();
        const cast = (x, y, z, ux, uz, far) => {
          ray.set(v.set(x, y, z), new THREE.Vector3(ux, 0, uz)); ray.far = far; return ray.intersectObjects(all)[0];
        };
        for (const { b, q } of overDecks(T, W, r.over || []).filter(d => d.b.pts[0].length > 2)) {
          const open = q.map(e => e.y - land(e.x, e.z) >= FLY_BANK_M);
          for (let i = 1; i < q.length; i++) {
            const from = open[i] !== open[i - 1] && q[i + (open[i] ? 2 : -3)];
            if (!from) continue;
            const e = q[i - 1], L = Math.hypot(q[i].x - e.x, q[i].z - e.z) * (open[i] ? -1 : 1);
            const y = land(from.x, from.z) + 1, ux = (q[i].x - e.x) / L, uz = (q[i].z - e.z) / L;
            const wall = cast(from.x, y, from.z, ux, uz, 12);
            const on = (wall ? wall.distance : 0) + .4, x = from.x + ux * on, z = from.z + uz * on, h = b.w / 2;
            const held = k => cast(x, land(x - uz * k * h, z + ux * k * h) + .5, z, -uz * k, ux * k, h + 1);
            if (!wall || !held(1) || !held(-1)) out.push(`${r.id}: a flyover open by its bank, ${2 * i} m along it`);
          }
          const under = ({ pts }) => along(pts.map(e => xzOf(T, e)), 4).every(e => nearestOn(q, e.x, e.z)?.d < b.w / 2);
          if (r.roads.some(under)) out.push(r.id + ': a road lies under a flyover all its way');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_road_onto_a_bridge_over_the_route_climbs_onto_its_deck(page: Page, live_server):
    # OpenStreetMap draws a bridge apart from the roads that lead to it: at each end of a road bridge's deck the road
    # touching it stands at the deck's height, its ramp going down from there -- not on the ground under the deck
    faults = _faults(
        page,
        live_server,
        """
        const decks = overDecks(T, W, r.over || []).filter(d => !d.b.foot);
        if (!decks.length) return;
        out.push('seen:' + r.id);
        const roads = kids.find(m => m.name === 'roads'), p = roads.geometry.attributes.position;
        for (const d of decks) for (const e of [d.q[0], d.q[d.q.length - 1]]) {
          let on = false, near = false;
          for (let i = 0; i < p.count; i++) {
            if (Math.hypot(p.getX(i) - e.x, p.getZ(i) - e.z) > Math.max(8, d.b.w / 2 + 1)) continue; // a ramp's corners
            near = true;
            if (Math.abs(p.getY(i) - e.y) < .3) on = true;
          }
          if (near && !on) { out.push(r.id + ': a road meets its bridge under the deck'); return; }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_s_bridge_over_the_route_ends_on_a_road_or_the_land_and_hangs_over_no_long_way(page: Page, live_server):
    # the roads that lead on from a bridge were taken no further off than the rest: flyovers ended in the air, 8 m up,
    # and long decks hung over 100-335 m of land with no pier (review, 2026-12-26)
    faults = _faults(
        page,
        live_server,
        """
        const decks = overDecks(T, W, (r.over || []).filter(b => !b.foot && !b.kind));
        if (!decks.length) return;
        out.push('seen:' + r.id);
        const ground = drawnLand(kids), lines = (r.roads || []).map(x => ({ w: x.w, q: roadLine(T, x) }));
        const ends = lines.flatMap(({ q }) => [q[0], q[q.length - 1]]), onRoad = roadsNear(T, lines);
        const m = new THREE.Matrix4(), piers = kids.filter(o => o.name === 'piers').flatMap(im =>
          Array.from({ length: im.count }, (_, i) => {
            im.getMatrixAt(i, m); return new THREE.Vector3().setFromMatrixPosition(m);
          }));
        const off = (p, by) => pastRoad(T, p.x, p.z, routeNearest(T, p.x, p.z)) > by;
        const at = p => r.id + ' km ' + (routeNearest(T, p.x, p.z).s / 1000).toFixed(2) + ': ';
        for (const d of decks) {
          for (const p of [d.q[0], d.q[d.q.length - 1]]) {
            const up = p.y - ground(p.x, p.z);
            if (up > 1.5 && off(p, 3) && !ends.some(e => Math.hypot(e.x - p.x, e.z - p.z) < 2.5))
              out.push(at(p) + 'a bridge ends ' + up.toFixed(1) + ' m up in the air');
          }
          let bare = 0, worst = 0; // the deck's points are 2 m apart
          for (const p of d.q) {
            const banked = d.b.pts[0].length > 2 && p.y - ground(p.x, p.z) < FLY_BANK_M + 1; // up from the land
            // a flyover's stand in rows across it, none in its middle
            const row = d.b.pts[0].length > 2 ? d.b.w / 2 : 1.1;
            const held = banked || !off(p, 8) || onRoad(p.x, p.z, 1)
              || piers.some(v => Math.hypot(v.x - p.x, v.z - p.z) < row);
            bare = held ? 0 : bare + 2; worst = Math.max(worst, bare);
          }
          if (worst > 40) out.push(at(d.q[0]) + 'a bridge hangs over ' + worst + ' m of land');
        }
        // and the ramps down from them come down to the land
        const joined = ends.concat(decks.flatMap(d => [d.q[0], d.q[d.q.length - 1]]));
        rampsOf(T, r.roads || [], decks, ground).forEach((h, k) => h && [0, h.length - 1].forEach(e => {
          const p = lines[k].q[e], up = h[e] - ground(p.x, p.z);
          if (up > 1 && off(p, 3) && !joined.some(v => v !== p && Math.hypot(v.x - p.x, v.z - p.z) < 2.5))
            out.push(at(p) + 'a ramp ends ' + up.toFixed(1) + ' m up in the air');
        }));
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_flyover_the_route_turns_round_under_comes_up_from_the_land_and_clears_it(page: Page, live_server):
    # Granfondo's big lap leaves the ring road before its flyover, turns round under it and comes back up beside it: a
    # deck level from end to end, as a bridge over the route is, stood six metres over the ring road it is part of
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    seen = page.evaluate(
        """() => {
          if (!scene) {
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const { T } = buildWorld(ROUTES.find(r => r.id === 'granfondo-big')), W = T.route.width;
          const kids = scenery.children, land = kids.find(m => m.name === 'land').userData.ground;
          const { b, q } = overDecks(T, W, T.route.over).find(d => d.b.pts[0].length > 2);
          const up = p => p.y - land(p.x, p.z), apart = (a, c) => Math.hypot(a.x - c.x, a.z - c.z);
          const over = q.map(p => ({ p, n: routeNearest(T, p.x, p.z) })).filter(({ n }) => n.d < halfAt(T, n.s));
          const m = new THREE.Matrix4(), v = new THREE.Vector3(), piers = kids.find(o => o.name === 'piers');
          let stood = Infinity;
          for (let i = 0; i < piers.count; i++) {
            piers.getMatrixAt(i, m); v.setFromMatrixPosition(m);
            const n = routeNearest(T, v.x, v.z); stood = Math.min(stood, n.d - halfAt(T, n.s));
          }
          // the ring road's halves going on past the exit and the way back come to its foot at its height
          const near = T.onwardLines.map(l => {
            const e = l.q[l.q.length - 1], f = q.reduce((a, p) => (apart(p, e) < apart(a, e) ? p : a));
            return { off: apart(f, e), step: Math.abs(l.ys[l.q.length - 1] - f.y) };
          });
          const foot = near.filter(({ off }) => off < b.w).map(({ step }) => step);
          // the exit's lane, never whole on the ring road going on, is drawn beside it from where that road begins
          const cover = onwardCover(T, T.route.roads.filter(r => r.onward), W), lane = [];
          for (let i = 0; i < T.N; i++) if (T.D[i] > 8165 && T.D[i] < 8260) lane.push(cover[i]);
          return { clear: Math.min(...over.map(({ p, n }) => p.y - n.y)), ends: [q[0], q[q.length - 1]].map(up),
            high: Math.max(...q.map(up)), stood, foot, gone: lane.filter(c => c === ON_ONWARD).length };
        }"""
    )
    assert seen["clear"] > 5, seen  # a deck 1.2 m deep over a bus
    assert all(end < 2 for end in seen["ends"]) and seen["high"] > 6, seen
    assert seen["stood"] > 0.5, seen  # none of its piers on the route
    assert len(seen["foot"]) == 2 and max(seen["foot"]) < 0.5, seen
    assert seen["gone"] == 0, seen


# A made-up loop, 1 km north on the flat and back 400 m east of it, with road bridges across its way north and roads
# round them, given in metres east and north of its start; what it answers is, for each place asked about, how far the
# road nearest a bridge's deck stands from the deck's height there.
_BRIDGES = """({ over, roads, ends }) => {
  if (!scene) {
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
  const named = { ru: 'n', kk: 'n', en: 'n' }, lat0 = 43.2, lon0 = 76.9;
  const at = ([east, north]) => [lat0 + north / 111195, lon0 + east / (111320 * Math.cos(lat0 * Math.PI / 180))];
  const route = { id: 'bridges-test', name: named, desc: named, loop: true, width: 10, lanes: 2, scenery: 'city',
    pts: [[0, 0], [0, 250], [0, 500], [0, 750], [0, 1000], [400, 1000], [400, 0]].map(p => [...at(p), 800]),
    over: over.map(pts => ({ w: 8, pts: pts.map(at) })), roads: roads.map(pts => ({ w: 6, pts: pts.map(at) })) };
  addMap({ id: 'bridges-test', name: named, origin: { lat: lat0, lon: lon0 }, routes: [route] });
  const T = buildWorld(ROUTES.find(r => r.id === 'bridges-test')).T;
  const deck = overDecks(T, route.width, route.over)[0].deck;
  const p = scenery.children.find(m => m.name === 'roads').geometry.attributes.position;
  return ends.map(e => {
    const q = xzOf(T, at(e));
    let gap = Infinity;
    for (let i = 0; i < p.count; i++) {
      if (Math.hypot(p.getX(i) - q.x, p.getZ(i) - q.z) < 5) gap = Math.min(gap, Math.abs(p.getY(i) - deck));
    }
    return gap;
  });
}"""


def _bridges(page: Page, live_server, **made) -> list[float]:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    return page.evaluate(_BRIDGES, made)


@pytest.mark.django_db(transaction=True)
def test_a_slip_road_from_a_bridge_s_end_into_the_route_starts_at_the_deck_s_height(page: Page, live_server):
    # from the bridge's end, 12 m off the route's middle, a slip road runs on 200 m into the route: only its last
    # metres come down to the route, not its start by the deck
    gaps = _bridges(
        page, live_server, over=[[[-12, 300], [12, 300]]], roads=[[[12, 300], [40, 380], [6, 500]]], ends=[[12, 300]]
    )
    assert gaps[0] < 0.3, gaps


@pytest.mark.django_db(transaction=True)
def test_a_road_between_two_bridges_meets_each_at_its_deck(page: Page, live_server):
    # two bridges 40 m apart and a road between their ends: it takes the ramp of each, not only of the first it met
    gaps = _bridges(
        page,
        live_server,
        over=[[[-12, 300], [12, 300]], [[-12, 340], [12, 340]]],
        roads=[[[12, 300], [12, 340]]],
        ends=[[12, 300], [12, 340]],
    )
    assert max(gaps) < 0.3, gaps


@pytest.mark.django_db(transaction=True)
def test_the_ground_keeps_under_the_road_and_its_sides(page: Page, live_server):
    # between the ground's vertices, tens of metres apart, the drawn ground is a plane: one leaning on Medeu's gorge
    # wall rose over its road by up to 4 m. Outside a tunnel's cutting, it lies 10 cm under the road and a gorge's
    # gravel beside it, every 2 m along the route and every metre across. On a square, whose asphalt lies 10 cm over it,
    # half as deep under the road, whose own asphalt lies over the square's, and under the road's level beside it
    faults = _faults(
        page,
        live_server,
        """
        const drawn = drawnLand(kids), o = {}, wide = W + (r.scenery === 'gorge' ? 5 : 0);
        if (r.scenery === 'gorge') out.push('seen:' + r.id);
        for (let s = 0; s < T.L; s += 2) {
          if (r.tunnels && cutGround(T, s) != null) continue;
          sampleAt(T, s, o);
          for (let off = -wide / 2; off <= wide / 2; off += 1) {
            const x = o.x + o.rx * off, z = o.z + o.rz * off, over = drawn(x, z) - o.y;
            const square = onSquare(T, x, z, 2.5 * (r.fine || 0)); // two cells and a half round it
            if (over > (!square ? -.09 : Math.abs(off) <= halfAt(T, s) ? -.05 : -.02)) {
              const cm = Math.round(Math.abs(over) * 100), where = over > 0 ? ' cm over' : ' cm under';
              out.push(r.id + ': the ground ' + cm + where + ' the road at ' + Math.round(s) + ' m');
              return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_tunnel_s_roof_clears_the_road_under_it_and_the_land_keeps_its_level_beside_it(page: Page, live_server):
    faults = _faults(
        page,
        live_server,
        """
        const zones = tunnelZones(T), o = {};
        if (!zones.length) return;
        out.push('seen:' + r.id);
        for (const z of zones) {
          const mid = (z.p0 + z.p1) / 2;
          sampleAt(T, mid, o);
          // the road down in the cutting, the land beside it at the ground line
          const beside = terrainH(T, o.x + o.rx * (W / 2 + 40), o.z + o.rz * (W / 2 + 40));
          if (beside - o.y < 4) {
            out.push(r.id + ': the land beside its tunnel ' + (beside - o.y).toFixed(1) + ' m over the road');
          }
        }
        // over the road as wide as it is there and over a dual road's other half, by each piece's middle too: a roof
        // over both halves has its corners on their walls, and one 2 m over the small ring's road was not seen
        const g = kids.find(m => m.name === 'structures').geometry, p = g.attributes.position, ix = g.index;
        const at = k => [p.getX(ix.getX(k)), p.getY(ix.getX(k)), p.getZ(ix.getX(k))];
        for (let k = 0; k < ix.count; k += 3) {
          const c = [at(k), at(k + 1), at(k + 2)];
          for (const [x, y, z] of [...c, [0, 1, 2].map(j => (c[0][j] + c[1][j] + c[2][j]) / 3)]) {
            const n = routeNearest(T, x, z);
            if (n.d >= halfAt(T, n.s) - .5 && !onOther(T, x, z, -.5)) continue;
            if (overTunnel(T, n.s) != null && y - n.y < 4.5) {
              out.push(r.id + ': a tunnel ' + (y - n.y).toFixed(1) + ' m high at ' + Math.round(n.s) + ' m'); return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rider_riding_up_to_a_tunnel_sees_its_portal_not_the_street_through_its_roof(page: Page, live_server):
    # the roof was two sheets a metre apart: riding up to it, a bridge drawn as two thin lines with the street beyond
    # showing between them (Granfondo 2026's first, under Al-Farabi)
    faults = _faults(
        page,
        live_server,
        """
        const zones = tunnelZones(T), o = {}, ray = new THREE.Raycaster();
        if (!zones.length) return;
        out.push('seen:' + r.id);
        const roof = kids.find(m => m.name === 'structures');
        for (const z of zones) {
          // from the road's line 15 m before the portal, level with the middle of the roof's thickness
          sampleAt(T, z.p0, o);
          const face = new THREE.Vector3(o.x, cutGround(T, z.p0) - .5, o.z);
          sampleAt(T, z.p0 - 15, o);
          const eye = new THREE.Vector3(o.x, face.y, o.z), d = face.clone().sub(eye);
          ray.set(eye, d.clone().normalize()); ray.far = d.length() + 1;
          if (!ray.intersectObject(roof).length) out.push(r.id + ': a roof at ' + Math.round(z.p0) + ' m, see-through');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_under_the_route_is_seen_down_its_cutting_with_no_street_lying_over_it(page: Page, live_server):
    # under the land a cutting was two walls on the grass, its road hidden, and the street going on from it lay on
    # the land to rise onto the route: Zharokov seemed to cross Al-Farabi on its level (the maintainer, 2026-12-21).
    # Each point of its road, from wall to wall, in a box the land as drawn leaves out, at most 90 boxes to a map; no
    # street over its floor for more than 20 m -- one crossing it at a slant is --, nor more than one and two thirds of
    # its width where that is more: Zhansugurov's two halves are 22 m under the bridges over them
    faults = _faults(
        page,
        live_server,
        """
        // two vectors a box in the land's shader, with its material's own (its light is the vertex shader's) under a
        // phone's 224: every map's, whatever leaves its land out -- a long route's shader has the nearest of more
        const holes = holesOf(T, W), sh = { uniforms: {}, vertexShader: '', fragmentShader: '' };
        if (holes.length) kids.find(m => m.name === 'land').material.onBeforeCompile(sh);
        const room = holes.length ? sh.uniforms.holeA.value.length : 0;
        if (room !== Math.min(90, holes.length)) { out.push(r.id + ': ' + room + ' boxes in its land'); return; }
        const cuts = T.underCuts || [];
        if (!cuts.length) return;
        out.push('seen:' + r.id);
        const drawn = drawnLand(kids);
        // the land as drawn, its cells' planes, as the shader sees it -- not the relief it is drawn from
        const lid = (x, z) => {
          const y = drawn(x, z);
          return holes.every(([a, b]) => {
            const dx = x - a.x, dz = z - a.y, u = dx * a.z + dz * a.w, v = dz * a.z - dx * a.w;
            const top = b.z + (b.w - b.z) * Math.min(1, Math.max(0, u / (2 * b.x) + .5)) + 1.5;
            return Math.abs(u) >= b.x || Math.abs(v) >= b.y || y >= top;
          });
        };
        for (const c of cuts) for (let i = 0; i < c.deep.length; i++) {
          const p = c.deep[i], a = c.deep[Math.max(0, i - 1)], b = c.deep[Math.min(c.deep.length - 1, i + 1)];
          const L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
          for (const k of [-1, 0, 1]) {
            const off = k * (c.u.w / 2 - .2), x = p.x - (b.z - a.z) / L * off, z = p.z + (b.x - a.x) / L * off;
            if (lid(x, z)) {
              out.push(r.id + ': the land over a cutting by ' + Math.round(routeNearest(T, x, z).s) + ' m'); return;
            }
          }
        }
        const gap = (c, x, z) => {
          let best = Infinity;
          for (let i = 0; i + 1 < c.deep.length; i++) {
            const a = c.deep[i], b = c.deep[i + 1], dx = b.x - a.x, dz = b.z - a.z, L2 = dx * dx + dz * dz || 1;
            const f = Math.max(0, Math.min(1, ((x - a.x) * dx + (z - a.z) * dz) / L2));
            best = Math.min(best, Math.hypot(x - a.x - dx * f, z - a.z - dz * f));
          }
          return best;
        };
        const roads = kids.find(m => m.name === 'roads' && m.userData.strips);
        if (!roads) return;
        const pos = roads.geometry.attributes.position;
        for (const st of roads.userData.strips) {
          let run = null, last = null;
          for (let i = 0; i < st.n; i++) {
            const v = st.at + 2 * i, x = (pos.getX(v) + pos.getX(v + 1)) / 2, z = (pos.getZ(v) + pos.getZ(v + 1)) / 2;
            const y = (pos.getY(v) + pos.getY(v + 1)) / 2;
            const c = cuts.find(c => gap(c, x, z) < c.u.w / 2 - .5 && y > c.floor({ x, z }) + 1);
            run = c ? (run ?? 0) + (last ? Math.hypot(x - last.x, z - last.z) : 0) : null; last = c && { x, z };
            if (run > Math.max(20, c?.u.w * 5 / 3)) {
              out.push(r.id + ': a street over a cutting by ' + Math.round(routeNearest(T, x, z).s) + ' m'); return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_route_s_road_lies_over_land_left_out_only_on_a_bridge_or_in_a_tunnel(page: Page, live_server):
    # the route crossing a cutting opened in the land -- an underpass's, a road's going on down its own -- where
    # OpenStreetMap marks no bridge lay on a ribbon over it, nothing under its edges and no parapet; and taken from the
    # cutting's middle line, a wide one's bridge was short of it by up to 6 m (review, 2026-12-21). Wherever the land
    # under its road's middle or edges is left out, the route is on a bridge, in a tunnel, or over a cutting it bridges,
    # that bridge drawn; and no pavement lies over land left out but up on a flyover
    faults = _faults(
        page,
        live_server,
        """
        const holes = holesOf(T, W);
        if (!holes.length) return;
        out.push('seen:' + r.id);
        const drawn = drawnLand(kids);
        const gone = (x, z) => {
          const y = drawn(x, z);
          return holes.some(([a, b]) => {
            const dx = x - a.x, dz = z - a.y, u = dx * a.z + dz * a.w, v = dz * a.z - dx * a.w;
            const top = b.z + (b.w - b.z) * Math.min(1, Math.max(0, u / (2 * b.x) + .5)) + 1.5;
            return Math.abs(u) < b.x && Math.abs(v) < b.y && y < top;
          });
        };
        const o = {}, walled = s => bridgeSides(T).some(([a, b]) => s >= a && s <= b);
        for (let s = 0; s < T.L; s += 2) {
          if (walled(s) || cutGround(T, s, 2) != null || overCut(T, s)) continue;
          sampleAt(T, s, o);
          const i = sampleOf(T, s);
          for (const off of [-edgeOn(T, 0, i), 0, edgeOn(T, 1, i)]) {
            if (gone(o.x + o.rx * off, o.z + o.rz * off)) {
              out.push(r.id + ': its road over land left out at ' + Math.round(s) + ' m'); return;
            }
          }
        }
        // where it crosses one as a bridge, its deck under its road from end to end: a ray down at each edge every
        // metre meets it -- by its parapets' points, 1.5 m apart, a 1 m slit at its end passed (review, 2026-12-21)
        const st = kids.find(m => m.name === 'structures');
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), from = new THREE.Vector3();
        for (const [a, b] of overCuts(T)) for (let s = a + .25; s <= b - .25; s += 1) {
          sampleAt(T, s, o);
          const i = sampleOf(T, s);
          for (const off of [-edgeOn(T, 0, i) + .3, edgeOn(T, 1, i) - .3]) {
            from.set(o.x + o.rx * off, o.y + 5, o.z + o.rz * off);
            ray.set(from, down);
            const hit = st && ray.intersectObject(st, false).find(h => h.point.y < o.y);
            // a road ridden back over its bridge has its own metres, up to one off those its deck is drawn by: that far
            // past the deck's end the land is whole
            const open = [0, Math.sign(off)].some(k => overHole(T, from.x + o.rx * k, from.z + o.rz * k));
            if (open && (!hit || hit.point.y < o.y - 1.5)) {
              out.push(r.id + ': no deck under its road at ' + Math.round(s) + ' m'); return;
            }
          }
        }
        // and no pavement over land left out: by a bridge's parapet it hung over the river's channel
        // (review, 2026-12-21)
        // its triangles drawn, each by its middle: a ribbon keeps its points where it is left out
        for (const m of kids.filter(m => m.name === 'shoulders' || m.name === 'onward shoulders')) {
          const q = m.geometry.attributes.position, ix = m.geometry.index;
          for (let k = 0; ix && k + 2 < ix.count; k += 3) {
            const v = [0, 1, 2].map(j => ix.getX(k + j)), x = v.reduce((t, j) => t + q.getX(j), 0) / 3;
            const z = v.reduce((t, j) => t + q.getZ(j), 0) / 3, at = routeNearest(T, x, z).s;
            const ux = q.getX(v[1]) - q.getX(v[0]), uz = q.getZ(v[1]) - q.getZ(v[0]), wx = q.getX(v[2]) - q.getX(v[0]);
            if (Math.abs(ux * (q.getZ(v[2]) - q.getZ(v[0])) - uz * wx) < 1e-3) continue; // no area
            // a tunnel's walls stand on the land left out up to them; a flyover's shoulders lie on its deck
            if (cutGround(T, at, 2) == null && !overStreets(T, at) && gone(x, z)) {
              out.push(r.id + ': a pavement over land left out by ' + Math.round(at) + ' m'); return;
            }
          }
        }
        // nor one left out where the land is whole: a patch of grass before a cutting's parapet (review, 2026-12-28)
        if (r.id === 'granfondo-big') {
          const laid = kids.filter(m => m.name === 'shoulders').map(m => m.geometry)
            .map(g => surfaceOf(g.attributes.position.array, g.index.array));
          sampleAt(T, 15258, o); const off = halfAt(T, 15258) + 1;
          const bare = laid.every(at => at(o.x + o.rx * off, o.z + o.rz * off) == null);
          if (bare) out.push(r.id + ': no pavement at 15.258 km');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_nothing_beside_the_route_s_road_lies_on_it(page: Page, live_server):
    # a pavement, a bank or a road round the route lay on its asphalt: the shoulder of Al-Farabi going on past the
    # turn onto Granfondo's frontage road, by its middle off the route, 1.2 m on the rider's lane; the inner shoulder
    # of its far U-turn, folded over onto the road; a road meeting Medeu's at a sharp angle, laid by its points 5 m
    # apart, came up to its asphalt between them and showed through it (the maintainer, 2026-12-21). Each triangle's
    # middle, corners and sides' middles, each a tenth of the way in, half a metre and more inside the road's edge
    # -- where two shoulders meet at a median island's tip a corner of theirs reaches it: none over the asphalt under
    # it, and a road round it 2 cm under it at least, where it showed through. Nor on a road going on past a turn,
    # half a metre inside its band where the route's road is not: the route's own pavement lay 1.4-2.3 m over Al-Farabi
    # going on beside Granfondo's frontage road (review, 2026-12-21)
    faults = _faults(
        page,
        live_server,
        """
        const road = kids.filter(m => m.name === 'road' || m.name === 'onward');
        const ways = kids.filter(m => m.name === 'onward');
        if (!road.length) return;
        out.push('seen:' + r.id);
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), from = new THREE.Vector3();
        const surface = (p, on) => {
          ray.set(from.set(p[0], p[1] + 3, p[2]), down);
          const hits = ray.intersectObjects(on, false);
          hits.sort((u, w) => Math.abs(u.point.y - p[1]) - Math.abs(w.point.y - p[1]));
          return hits.length ? hits[0].point.y : null;
        };
        const inWay = (x, z) => (T.onwardLines || []).some(({ q, r: w }) => {
          for (let j = 0; j + 1 < q.length; j++) {
            const a = q[j], b = q[j + 1], dx = b.x - a.x, dz = b.z - a.z, L2 = dx * dx + dz * dz || 1;
            const f = ((x - a.x) * dx + (z - a.z) * dz) / L2;
            const off = Math.abs((x - a.x) * dz - (z - a.z) * dx) / Math.sqrt(L2);
            if (f >= 0 && f <= 1 && off < w.w / 2 - .5) return true;
          }
          return false;
        });
        const beside = ['shoulders', 'onward shoulders', 'fills', 'median', 'roads'];
        for (const m of kids.filter(k => beside.includes(k.name))) {
          const q = m.geometry.attributes.position, ix = m.geometry.index;
          const at = j => [q.getX(j), q.getY(j), q.getZ(j)];
          for (let k = 0; ix && k + 2 < ix.count; k += 3) {
            const [a, b, c] = [0, 1, 2].map(j => at(ix.getX(k + j)));
            const mid = [0, 1, 2].map(n => (a[n] + b[n] + c[n]) / 3);
            if (Math.abs((b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0])) < 1e-3) continue; // a wall
            const pts = [mid, a, b, c, ...[[a, b], [b, c], [c, a]].map(([u, w]) => u.map((x, n) => (x + w[n]) / 2))];
            for (const p of pts.map(e => e.map((x, n) => x + (mid[n] - x) * .1))) {
              const near = routeNearest(T, p[0], p[2]), i = sampleOf(T, near.s);
              if (near.s < 0 || near.s > T.L) continue;
              const half = Math.min(edgeOn(T, 0, i), edgeOn(T, 1, i)), where = Math.round(near.s);
              if (near.d <= half - .5) {
                const y = surface(p, road), up = y == null ? -Infinity : p[1] - y;
                if (up > (m.name === 'roads' ? -.02 : .03) && up < 2.5) {
                  out.push(r.id + ': its ' + m.name + ' ' + up.toFixed(2) + ' m over its road at ' + where + ' m');
                  return;
                }
              } else if (near.d > half + .25 && ways.length && inWay(p[0], p[2])) {
                const y = surface(p, ways), up = y == null ? -Infinity : p[1] - y;
                if (up > .03 && up < 2.5) {
                  const what = r.id + ': its ' + m.name + ' ' + up.toFixed(2) + ' m over a road going on';
                  out.push(what + ' by ' + where + ' m');
                  return;
                }
              }
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_land_is_left_out_of_a_tunnel_and_its_cutting_from_wall_to_wall(page: Page, live_server):
    # the land is drawn in cells 40 m across: over a tunnel and its cutting it would span the road like a lid and cut
    # through the tunnel (Granfondo 2026's, the centre's under Al-Farabi), so its shader leaves it out in boxes along
    # the road -- each point of the road down there, from wall to wall, in one of them and under its top
    faults = _faults(
        page,
        live_server,
        """
        const zones = tunnelZones(T), o = {};
        if (!zones.length) return;
        out.push('seen:' + r.id);
        const land = kids.find(m => m.isMesh && m.geometry.type === 'PlaneGeometry' && m.material.vertexColors);
        if (!land.material.onBeforeCompile) { out.push(r.id + ': its land leaves nothing out'); return; }
        const holes = holesOf(T, W);
        for (const z of zones) for (let s = z.s0; s <= z.s1; s += 2) {
          sampleAt(T, s, o);
          // from wall to wall, a dual road's past its other half: 22 m off, on a bend, a wedge of land lay between two
          // of the boxes
          const left = -wallAt(T, 0, s);
          for (const off of [left, left / 2, 0, wallAt(T, 1, s)]) {
            const x = o.x + o.rx * off, zz = o.z + o.rz * off, y = terrainH(T, x, zz);
            const lid = holes.every(([a, b]) => {
              const dx = x - a.x, dz = zz - a.y, u = dx * a.z + dz * a.w, v = dz * a.z - dx * a.w;
              const top = b.z + (b.w - b.z) * Math.min(1, Math.max(0, u / (2 * b.x) + .5)) + 1.5;
              return Math.abs(u) >= b.x || Math.abs(v) >= b.y || y >= top;
            });
            if (lid) { out.push(r.id + ': the land over its road at ' + Math.round(s) + ' m'); return; }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_barrier_between_a_dual_carriageway_s_halves_stands_off_both(page: Page, live_server):
    faults = _faults(
        page,
        live_server,
        """
        const median = kids.find(o => o.name === 'median');
        if (!median) return;
        out.push('seen:' + r.id);
        const p = median.geometry.attributes.position;
        for (let i = 0; i < p.count; i++) {
          // clear of the road's edge: a narrower stretch's own (halfAt), Medeu's one-lane carriageways'
          const d = routeGap(T, p.getX(i), p.getZ(i)), n = routeNearest(T, p.getX(i), p.getZ(i));
          if (d < halfAt(T, n.s) - .3) {
            out.push(r.id + ': a barrier ' + d.toFixed(1) + ' m from a stretch of the route'); return;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_route_s_own_land_knows_all_of_its_road_through_its_bends(page: Page, live_server):
    # the desktop app's grass keeps off the road by what the land says of a place: measured by a coarse line of the
    # road, 3-4 m off in a bend, it let tufts and flowers onto the asphalt (review, 2026-12-26), and onto the shoulder
    # of a stretch wider than its route that is ridden back too, whose way back was told narrower (review, 2026-12-27).
    # It begins a quarter of a metre past the shoulder (desktop/page/grass.js OWN_CLEAR_M)
    faults = _faults(
        page,
        live_server,
        """
        const land = kids.find(m => m.name === 'land').userData, o = {}; let worst = 0, at = 0;
        if (!land.past) return;
        out.push('seen:' + r.id);
        // on the asphalt and on its shoulder: metres past the edge, and how far off the road the land may say that
        // is -- it goes by the road's nearest sample, a couple of metres along; a lane split off beside the other
        // way's lies right of its line
        for (let s = 0; s < T.L; s += 4) for (const side of [-1, 1]) for (const [by, most] of [[-.3, .25], [.7, .8]]) {
          if (by > shoulderAt(T, s, side)) continue;
          const mid = T.mid ? T.mid[sampleOf(T, s)] : 0, a = mid + (halfAt(T, s) + by) * side; sampleAt(T, s, o);
          const x = o.x + o.rx * a, z = o.z + o.rz * a, past = land.past(x, z);
          if (onSquare(T, x, z, 0, true)) continue; // a square's asphalt keeps the grass off itself (page/grass.js)
          if (past > Math.max(worst, most)) { worst = past; at = s; }
        }
        if (worst) out.push(r.id + ' km ' + (at / 1000).toFixed(2) + ': its road ' + worst.toFixed(1) + ' m off');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_ridden_out_and_back_keeps_its_shoulders(page: Page, live_server):
    # its way back on the same road was taken for a neighbour 7 m inside it: no gravel shoulder along the whole of
    # the Cosmostation or Kyrbaltabay, and no fill under a road on a slope
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof roomBeside === 'function'")
    faults = page.evaluate(
        """() => ROUTES.filter(r => r.id === 'kosmostantsiya' || r.id === 'kyrbaltabay-tuganbay').map(r => {
          const T = buildTrack(r), room = roomBeside(T, r.width);
          let none = 0; for (let i = 0; i < T.N; i++) if (room[0][i] < 1 && room[1][i] < 1) none++;
          return none / T.N > .1 ? r.id + ': no room beside ' + Math.round(none / T.N * 100) + '% of it' : null;
        }).filter(Boolean)"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_guardrail_stands_on_a_post_every_4_m(page: Page, live_server):
    # posts were put where the metre the rail began at counted even: one beginning on an odd metre stood on none --
    # 400 m of rail over a drop on each side, begun a metre apart
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof addRails === 'function'")
    counts = page.evaluate(
        """() => {
          if (!scene) { // a browser without 3D (Firefox headless) makes no renderer, which the rails' texture asks
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const r = ROUTES.find(x => x.rails), T = buildTrack(r), o = {};
          const at = s => { sampleAt(T, s, o); const p = unproj(o.x, o.z, T.origin); return [p.lat, p.lon]; };
          return [10000, 10001].map(s => {
            const grp = new THREE.Group();
            addRails(grp, T, r.width, { from: at(s), to: at(s + 400) }, () => -1e9, () => false);
            const posts = grp.children.find(c => c.name === 'railPosts');
            return posts ? posts.count : 0;
          }); }"""
    )
    assert all(n >= 2 * 400 / 4 * 0.9 for n in counts), counts


@pytest.mark.django_db(transaction=True)
def test_no_mesh_holds_a_broken_number(page: Page, live_server):
    # a rail told between two points that come to one place has no length, and its four corners were no numbers: nothing
    # was seen of it, but every ray sent at the rails met them, whatever way it went (issue #809)
    faults = _faults(
        page,
        live_server,
        """
        out.push('seen:' + r.id);
        scenery.traverse(m => {
          const g = m.geometry; if (!g) return;
          const broken = [g.attributes.position, m.isInstancedMesh && m.instanceMatrix]
            .some(a => a && a.array.some(v => !Number.isFinite(v)));
          if (broken) out.push(r.id + ': ' + (m.name || g.type));
        });
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_rails_that_meet_come_to_one_line_and_a_lay_by_has_one_round_it(page: Page, live_server):
    # each told as far off the asphalt as it stands, two rails met a step apart, a gap between them, by thirty places on
    # the way to the Cosmostation; at its two viewpoints they ended in the air or crossed the gravel (issue #809)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof edgeRuns === 'function'")
    faults, met, bays = page.evaluate(
        """() => {
          const faults = []; let met = 0, bays = 0;
          for (const r of ROUTES) {
            const T = buildTrack(r), rails = (r.edges || []).filter(e => e.k === 'rail' && e.side);
            const lines = rails.map(e => edgeRuns(T, e, () => -1e9, () => false));
            rails.forEach((a, i) => rails.forEach((b, j) => {
              if (!railsMeet(T, a, b)) return;
              const p = (lines[i][lines[i].length - 1] || []).slice(-1)[0], q = (lines[j][0] || [])[0];
              if (!p || !q) return;
              met++;
              const step = Math.abs((p.x - q.x) * q.rx + (p.z - q.z) * q.rz);
              if (!(step <= .05)) faults.push(`${r.id}: rails ${step.toFixed(2)} m apart at ${Math.round(p.s)} m`);
            }));
            for (const e of (r.edges || []).filter(e => e.k === 'layby')) {
              const s0 = routeAt(T, e.from), s1 = routeAt(T, e.to), o = {};
              const round = lines.filter((_, i) => rails[i].side === e.side).flat()
                .map(run => run.filter(p => p.s > s0 && p.s < s1)).filter(run => run.length);
              if (!round.length) continue; // one with no rail at all: a strip of gravel by the road
              bays++;
              const long = round.length === 1 ? round[0][round[0].length - 1].s - round[0][0].s : 0;
              if (long < .85 * (s1 - s0)) faults.push(`${r.id}: no one rail round the lay-by at ${Math.round(s0)} m`);
              for (const p of round.flat()) {
                sampleAt(T, p.s, o);
                const past = Math.hypot(p.x - o.x, p.z - o.z) - halfAt(T, p.s) - laybyAt(T, p.s, e.side);
                if (past < .2 || past > 1.5) faults.push(`${r.id}: a rail ${past.toFixed(1)} m past the lay-by's edge`);
              }
            }
          }
          return [faults, met, bays];
        }"""
    )
    assert not faults, faults
    assert met > 20 and bays > 1, (met, bays)


@pytest.mark.django_db(transaction=True)
def test_a_lay_by_lies_level_with_its_road_and_nothing_comes_up_through_it(page: Page, live_server):
    # the gravel by the Big Almaty Lake was a torn sheet on the land, a strip of grass between it and the road (issue
    # #809); laid level with the road, it had the road's shoulder coming up through it in strips round the bend
    faults = _faults(
        page,
        live_server,
        """
        const bays = (r.edges || []).filter(e => e.k === 'layby');
        if (!bays.length) return;
        const spots = [], cells = new Map(), v = new THREE.Vector3();
        out.push('seen:' + r.id);
        for (const e of bays) for (let s = Math.ceil(routeAt(T, e.from)) + 1; s < routeAt(T, e.to) - 1; s++) {
          const o = sampleAt(T, s, {}), wide = laybyAt(T, s, e.side);
          const climb = Math.abs(sampleAt(T, s + 1, {}).y - sampleAt(T, s - 1, {}).y);
          for (let past = .3; past < wide - .2; past += .5) {
            const off = (halfAt(T, s) + past) * e.side;
            spots.push({ x: o.x + o.rx * off, z: o.z + o.rz * off, level: o.y + ROAD_LIFT_M, climb, s, top: -1e9 });
          }
          // the road's own shoulder goes on past it: it ended 8 m off the asphalt, however wide the lay-by (review)
          if (shoulderAt(T, s, e.side) - wide > .5) {
            const off = (halfAt(T, s) + wide + .25) * e.side, x = o.x + o.rx * off, z = o.z + o.rz * off;
            spots.push({ x, z, level: o.y + ROAD_LIFT_M, s, top: -1e9, past: true });
          }
        }
        const cell = n => Math.floor(n / 4), box = new THREE.Box3();
        for (const q of spots) {
          const key = cell(q.x) + ',' + cell(q.z); if (!cells.has(key)) cells.set(key, []); cells.get(key).push(q);
          box.expandByPoint(v.set(q.x, q.level, q.z));
        }
        // the uppermost there of all that is drawn, each triangle over the places it covers
        scenery.updateMatrixWorld(true);
        scenery.traverse(m => {
          // the far relief is not drawn over the route's own land (js/world.js addRelief)
          if (!m.isMesh || m.isInstancedMesh || m.name === 'relief') return;
          if (!new THREE.Box3().setFromObject(m).intersectsBox(box)) return;
          const at = m.geometry.attributes.position, index = m.geometry.index, n = index ? index.count : at.count;
          const corner = k => v.fromBufferAttribute(at, index ? index.getX(k) : k).applyMatrix4(m.matrixWorld).clone();
          for (let t = 0; t < n; t += 3) {
            const a = corner(t), b = corner(t + 1), c = corner(t + 2);
            const d = (b.z - c.z) * (a.x - c.x) + (c.x - b.x) * (a.z - c.z);
            const x0 = Math.max(box.min.x, Math.min(a.x, b.x, c.x)), x1 = Math.min(box.max.x, Math.max(a.x, b.x, c.x));
            const z0 = Math.max(box.min.z, Math.min(a.z, b.z, c.z)), z1 = Math.min(box.max.z, Math.max(a.z, b.z, c.z));
            if (Math.abs(d) < 1e-9) continue;
            for (let i = cell(x0); i <= cell(x1); i++) for (let j = cell(z0); j <= cell(z1); j++) {
              for (const q of cells.get(i + ',' + j) || []) {
                const f = ((b.z - c.z) * (q.x - c.x) + (c.x - b.x) * (q.z - c.z)) / d;
                const g = ((c.z - a.z) * (q.x - c.x) + (a.x - c.x) * (q.z - c.z)) / d;
                const y = f * a.y + g * b.y + (1 - f - g) * c.y;
                if (f < 0 || g < 0 || f + g > 1 || y < q.top || y > q.level + 1) continue;
                q.top = y; q.of = m.name;
              }
            }
          }
        });
        // level with the road within two metres along it: as far in as a tight bend's middle those come together
        const off = q => q.of !== 'grounds' || Math.abs(q.top - q.level) > .05 + q.climb;
        const bad = spots.filter(q => q.past ? !['shoulders', 'slab'].includes(q.of) : off(q)), [q] = bad;
        if (q) out.push(`${r.id}: ${q.of} ${(q.top - q.level).toFixed(2)} m over it at ${q.s} m, ${bad.length} places`);
        // and a bush planted by the road stands off from its edge, not from the asphalt's
        const bushes = [], grow = [['bush', 90, .5, 3]];
        const plants = bays.map(({ from, to, side }) => ({ from, to, side, grow }));
        roadPlants(T, { ...r, plants }, () => false, () => 0, bushes);
        const inside = b => spots.some(q => !q.past && Math.hypot(q.x - b.x, q.z - b.z) < .5);
        const within = bushes.filter(inside).length;
        if (within || !bushes.length) out.push(`${r.id}: ${within} of ${bushes.length} bushes stand in a lay-by`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_viewpoint_over_the_lake_lies_level_with_its_road_and_clear_of_it(page: Page, live_server):
    # the viewpoint over the Big Almaty Lake stood crooked on its bank (issue #809): its slab is level with the road
    # where the path down begins, the floors of what stands there lie over the land under them, none of it on the road
    faults, parts = _cosmostation(
        page,
        live_server,
        """
        const lm = world.lms.find(l => l.type === 'viewpoint' && l.slab);
        const faults = [], parts = {}, v = new THREE.Vector3();
        const G = kids.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z);
        const ground = kids.find(m => m.name === 'land').userData.ground;
        const say = (...words) => faults.push(words.join(' '));
        const side = roadsNear(T, r.roads), tri = new THREE.Triangle(), n = new THREE.Vector3();
        // how far past the asphalt and its lay-by
        const past = (x, z) => {
          const s = T.D[firstPassAt(T, x, z)]; return routeGap(T, x, z) - halfAt(T, s) - laybyAt(T, s, -1);
        };
        scenery.updateMatrixWorld(true);
        const corners = (m, fn) => {
          const at = m.geometry.attributes.position;
          for (let k = 0; k < at.count; k++) fn(v.fromBufferAttribute(at, k).applyMatrix4(m.matrixWorld));
        };
        for (const m of G.children) {
          const name = m.name || 'nameless'; parts[name] = (parts[name] || 0) + 1;
          if (name === 'slab') {
            const box = new THREE.Box3().setFromObject(m);
            corners(m, ({ x, y, z }) => {
              if (past(x, z) < -.1) say('the slab on the road by', -past(x, z));
              const over = y - routeAcross(T, x, z).y - ROAD_LIFT_M;
              if (y > box.max.y - .5 && Math.abs(over) > .1) say('the slab off its level by', over);
            });
            // each of its faces looks out: one turned in shades itself in stripes in the app (review)
            const at = m.geometry.attributes.position, I = m.geometry.index.array; m.geometry.computeBoundingBox();
            const middle = m.geometry.boundingBox.getCenter(new THREE.Vector3());
            for (let t = 0; t < I.length; t += 3) {
              tri.setFromAttributeAndIndices(at, I[t], I[t + 1], I[t + 2]);
              if (tri.getNormal(n).dot(tri.getMidpoint(v).sub(middle)) <= 0) say('a face of the slab turned in');
            }
          } else if (name === 'grounds') {
            corners(m, ({ x, y, z }) => {
              if (y < ground(x, z)) say('the path in the land by', ground(x, z) - y);
              if (past(x, z) < 0) say('the path on the road by', -past(x, z));
            });
          } else if (m.userData.stands) {
            const box = new THREE.Box3().setFromObject(m), w = box.max.x - box.min.x, d = box.max.z - box.min.z;
            let crossed = false; const foot = ({ x, y, z }) => { crossed ||= y < m.position.y + .5 && side(x, z, 0); };
            m.traverse(c => { if (c.isMesh) corners(c, foot); });
            if (crossed) say(name, 'on a side road');
            for (let i = .1; i < 1; i += .2) for (let j = .1; j < 1; j += .2) {
              const x = box.min.x + w * i, z = box.min.z + d * j, deep = ground(x, z) - m.position.y;
              if (past(x, z) < .1) say(name, 'on the road by', -past(x, z));
              if (deep > .15) say(name, 'in the land by', deep);
            }
          }
        }
        return [faults, parts];
        """,
    )
    assert not faults, faults
    assert parts == {"slab": 1, "grounds": 1, "handrail": 1, "gazebo": 2, "footing": 1, "bin": 3}, parts


@pytest.mark.django_db(transaction=True)
def test_the_small_things_by_the_cosmostation_s_road_stand_on_their_land_with_no_tree_in_them(page: Page, live_server):
    # the checkpoints, the shelters for waste bins, the gazebos, the stairs, the hut and the house the films show by the
    # road (issue #802): none over the asphalt but high -- a checkpoint's arms and its booth stood on it, where the road
    # is wider than its route's --, none hanging or sunk, no tree through one -- a spruce stood in two of the gazebos,
    # which kept trees off one place for all of them --, and a stair goes up over its bank, both its edges: the bank
    # falls across it, and the ends of its steps were inside
    faults, seen = _cosmostation(
        page,
        live_server,
        """
        const OVER_M = 4.5, WALKED = ['gazebo', 'shelter', 'booth'], ROOFED = [...WALKED, 'house'];
        const types = ['gate', 'tollgate', 'binshelter', 'viewpoint', 'mast', 'stairs', 'house'];
        const faults = [], seen = {}, v = new THREE.Vector3();
        const ground = kids.find(m => m.name === 'land').userData.ground, cuts = kids.filter(m => m.name === 'cut');
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        scenery.updateMatrixWorld(true);
        const first = (l, k) => world.lms.findIndex(o => o.x === l.x && o.z === l.z) === k; // a told one is there twice
        for (const lm of world.lms.filter((l, k) => types.includes(l.type) && first(l, k))) {
          const off = o => Math.hypot(o.position.x - lm.x, o.position.z - lm.z);
          const G = kids.filter(o => o.isGroup && o.children.length).reduce((a, o) => off(o) < off(a) ? o : a);
          const say = (...words) => faults.push([lm.type, lm.lat, ...words].join(' '));
          seen[lm.type] = (seen[lm.type] || 0) + 1;
          G.traverse(m => {
            const at = m.isMesh && !m.isInstancedMesh && m.geometry.attributes.position;
            for (let k = 0; at && k < at.count; k++) {
              const { x, y, z } = v.fromBufferAttribute(at, k).applyMatrix4(m.matrixWorld);
              if (inRoad(T, x, z) > .1 && y < routeNearest(T, x, z).y + OVER_M) return say('over the asphalt', x, z);
            }
          });
          for (const part of G.children) {
            const box = new THREE.Box3().setFromObject(part), mid = box.getCenter(new THREE.Vector3());
            const hangs = box.min.y - lowestUnder(ground, box), deep = ground(mid.x, mid.z) - part.position.y;
            if (part.userData.stands && hangs > 0) say(part.name, 'hangs over its land by', hangs);
            if (WALKED.includes(part.name) && deep > .15) say(part.name, 'in the land by', deep);
            box.expandByVector(v.set(1, 9, 1));
            if (ROOFED.includes(part.name) && trunks.some(t => box.containsPoint(t))) say('a tree in a', part.name);
          }
          if (lm.type !== 'stairs') continue;
          const foot = routeNearest(T, lm.x, lm.z).y;
          const line = lm.line.map(([lat, lon, h]) => ({ ...proj(lat, lon, T.origin), h: foot + h }));
          line.slice(1).forEach((b, i) => [0, .25, .5, .75, 1].forEach(u => [-1, 0, 1].forEach(side => {
            const a = line[i], dx = b.x - a.x, dz = b.z - a.z, off = side * STAIRS.w / 2 / Math.hypot(dx, dz);
            const x = a.x + dx * u + dz * off, z = a.z + dz * u - dx * off;
            ray.set(new THREE.Vector3(x, foot + 50, z), down);
            const bank = Math.max(ground(x, z), ...ray.intersectObjects(cuts).slice(0, 1).map(r => r.point.y));
            const over = a.h + (b.h - a.h) * u - bank;
            if (over < -.1 || over > 1.6) say('a stair', over.toFixed(2), 'm over its bank at', i + u, side);
          })));
        }
        // the visitor centre's houses, deck and boards: a tree stood in its wall, bushes on the rest
        const centre = world.lms.find(l => l.type === 'visitorcentre');
        const its = kids.find(o => o.isGroup && o.position.x === centre.x && o.position.z === centre.z);
        for (const p of plants) {
          if (Math.hypot(p.x - centre.x, p.z - centre.z) > 50) continue;
          ray.set(new THREE.Vector3(p.x, p.y + 50, p.z), down);
          if (ray.intersectObject(its, true).length) faults.push(`a plant in the visitor centre at ${p.x}, ${p.z}`);
        }
        return [faults, seen];
        """,
    )
    assert not faults, faults
    assert seen == {
        "gate": 2, "tollgate": 1, "binshelter": 3, "viewpoint": 7, "mast": 1, "stairs": 2, "house": 2
    }, seen  # fmt: skip


@pytest.mark.django_db(transaction=True)
def test_the_rivers_far_bank_above_kommunalnik_stands_whole_in_concrete(page: Page, live_server):
    # over the rail a rider saw a grass slope with the river lying on it, where a slab of concrete plates goes up to a
    # ledge and a wall 690 m long stands behind it (issue #802). Whole and in one line with no land through it or over
    # it, the land level behind its top, the river in its bed along its foot and white under its three sills
    faults, seen = _cosmostation(
        page,
        live_server,
        """
        const lm = world.lms.find(l => l.type === 'riverbank'), run = riverbankRun(T, lm), B = RIVERBANK;
        const faults = new Set(), seen = { places: 0, high: [], sills: 0, wet: 0 };
        const G = kids.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z);
        const ground = kids.find(m => m.name === 'land').userData.ground;
        const river = kids.find(m => m.name === 'water' && m.userData.streams).geometry;
        const water = surfaceOf(river.attributes.position.array, river.index.array);
        scenery.updateMatrixWorld(true);
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        const top = (x, z) => {
          ray.set(new THREE.Vector3(x, lm.line[0][2] + 50, z), down); return ray.intersectObject(G, true)[0];
        };
        run.forEach((p, i) => {
          const say = (...words) => faults.add(words.join(' ') + ' at ' + p.s.toFixed()), q = run[i + 1];
          if (q && !(p.y > q.y && p.y - q.y < .3 * B.step)) say('the top steps by', (p.y - q.y).toFixed(2));
          const road = routeNearest(T, p.x, p.z);
          if (p.s > 385 && p.s < 465) seen.high.push(p.y - road.y);
          if (!q || !i) return;
          // its section from the slab's foot to the ground behind: how high, and nothing of the land over it
          const section = [[-13, null], [-12, null], [-8, null], [-3, -B.wall], [-.4, -B.wall], [.25, 0], [4, 0]];
          for (const f of [0, .3, .6]) for (const [out, h] of section) {
            const x = p.x + (q.x - p.x) * f + p.rx * out, z = p.z + (q.z - p.z) * f + p.rz * out, hit = top(x, z);
            seen.places++; if (!hit) { say('a hole', out, 'm out'); continue; }
            const off = hit.point.y - p.y - (q.y - p.y) * f - h;
            if (h != null && Math.abs(off) > .3) say('its section', off.toFixed(2), 'm off', out, 'm out');
            if (!overHole(T, x, z) && ground(x, z) > hit.point.y) say('land over it', out, 'm out');
          }
          const back = ground(p.x + p.rx * (B.back - .5), p.z + p.rz * (B.back - .5)) - p.y;
          if (back < -.6 || back > .1) say('the land behind it', back.toFixed(2), 'm off its top');
          if (p.s < 60 || p.s > 440) return;
          const x = p.x - p.rx * 18, z = p.z - p.rz * 18, wet = water(x, z);
          if (wet == null || wet < ground(x, z)) say('no river at its foot');
          else if (Math.abs(p.y - wet - 12) > 3) say('the river', (p.y - wet).toFixed(1), 'm under its top');
        });
        for (const [p, q] of [[run[0], run[1]], [run[run.length - 1], run[run.length - 2]]]) {
          const L = Math.hypot(q.x - p.x, q.z - p.z); // its two ends stand against the land: a slit was left beside one
          for (let out = -12; out < 1; out++) {
            const x = p.x + (p.x - q.x) / L * .3 + p.rx * out, z = p.z + (p.z - q.z) / L * .3 + p.rz * out;
            if (overHole(T, x, z)) faults.add(`a slit past its end at ${p.s.toFixed()}, ${out} m out`);
          }
        }
        // the river whole along it: the road's slope, over cells 8 m wide, lay on half its water and once right across
        const bed = riverbankBed(T, lm);
        bed.slice(1).forEach((q, i) => {
          const p = bed[i], L = Math.hypot(q.x - p.x, q.z - p.z);
          for (const out of [-2, -1, 0, 1, 2]) {
            const x = p.x - (q.z - p.z) / L * out, z = p.z + (q.x - p.x) / L * out, wet = water(x, z);
            if (wet == null || overHole(T, x, z)) continue;
            seen.wet++; if (ground(x, z) > wet + .2) faults.add(`land over the river at ${i * 3}, ${out} m out`);
          }
        });
        for (const p of plants) { // a spruce grew through the slab
          const far = q => Math.hypot(q.x - p.x, q.z - p.z), q = run.reduce((a, b) => far(b) < far(a) ? b : a);
          const dx = p.x - q.x, dz = p.z - q.z, out = dx * q.rx + dz * q.rz, along = Math.abs(dx * q.rz - dz * q.rx);
          if (along < B.step && out > -B.foot && out < B.cap) faults.add(`a plant ${out} m out at ${q.s}`);
        }
        G.traverse(o => { if (o.name === 'sill') seen.sills++; });
        return [[...faults], seen];
        """,
    )
    assert not faults, faults
    assert seen["places"] > 2500 and seen["sills"] == 3 and seen["wet"] > 1000, seen
    assert len(seen["high"]) > 10 and min(seen["high"]) > 7 and max(seen["high"]) < 11, seen  # measured on photos


@pytest.mark.django_db(transaction=True)
def test_the_avalanche_walls_above_kommunalnik_are_whole_and_of_one_height(page: Page, live_server):
    # one was nine pieces from 1.3 to 3.4 m high by turns, the rock's face coming over the low ones and before them: to
    # a rider "gnawed in places" (issue #802). From the road a rider sees the wall alone from its foot to its top
    faults, seen = _cosmostation(
        page,
        live_server,
        """
        const faults = new Set(), ray = new THREE.Raycaster();
        const ground = kids.find(m => m.name === 'land').userData.ground;
        // the far relief is not drawn over the route's own land: its shader leaves it out there
        const solid = kids.filter(m => m.isMesh && !m.isInstancedMesh && !/^land|^water|^relief/.test(m.name));
        const walls = r.edges.filter(e => e.of === 'cast'); let seen = 0;
        scenery.updateMatrixWorld(true);
        for (const { from, to, h } of walls) for (let s = routeAt(T, from) + 1; s < routeAt(T, to) - 1; s += 2) {
          const o = sampleAt(T, s, {}), say = (...words) => faults.add(words.join(' ') + ' at ' + s);
          const left = up => {
            ray.set(new THREE.Vector3(o.x, o.y + up, o.z), new THREE.Vector3(-o.rx, 0, -o.rz)); ray.far = 9;
            return ray.intersectObjects(solid, true)[0];
          };
          for (const up of [.3, 1.5, h - .3]) {
            const hit = left(up), of = hit ? hit.object.name : 'nothing', near = hit ? hit.distance - .3 : 0; seen++;
            if (of !== 'wall') say(of, up, 'm up');
            else if (ground(o.x - o.rx * near, o.z - o.rz * near) > o.y + .3) say('land before it');
          }
          const over = left(h + .3); if (over && over.object.name === 'wall') say('higher');
        }
        return [[...faults], [walls.length, seen > 450]];
        """,
    )
    assert not faults, faults
    assert seen == [2, True], seen


@pytest.mark.django_db(transaction=True)
def test_the_new_dam_is_whole_with_its_spillway_stairs_and_terrace(page: Page, live_server):
    # below the Ayusai visitor centre the road climbed green mounds, a dozen grey boxes on them for the dam's spillway
    # and nothing on its top (issue #802). The dam's body is the land's own: a level crest over its two faces; the
    # spillway has no hole in it and no land in it, its stairs lie on the land, and nothing comes up through the terrace
    # over its top
    faults, seen = _cosmostation(
        page,
        live_server,
        """
        const lm = world.lms.find(l => l.type === 'spillway'), faults = new Set(), S = SPILLWAY;
        const { b, L, half, at } = spillwayFrame(lm, T), [north, south] = S.bands;
        const seen = { boxes: 0, stairs: 0, terrace: 0 };
        const G = kids.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z);
        const ground = kids.find(m => m.name === 'land').userData.ground;
        const say = (...words) => faults.add(words.join(' '));
        scenery.updateMatrixWorld(true);
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        const top = (x, z) => {
          ray.set(new THREE.Vector3(x, b.y + 50, z), down); return ray.intersectObject(G, true)[0];
        };
        // the crest north of the spillway, and its two faces down to the valley and the bowl
        for (const s of [-45, -60, -80, -110]) {
          const over = ground(...at(L + 3, s)) - b.y;
          if (over < 0 || over > 3) say('the crest', over.toFixed(1), 'm over the spillway at', s);
          const falls = [L - 45, L + 80].map(u => Math.round(b.y - ground(...at(u, s))));
          if (s > -70 && Math.min(...falls) < 10) say('no dam: its faces fall by', falls, 'at', s);
        }
        for (let u = 1; u < L; u += 3.1) for (let s = -half - north.w + .4; s < half + south.w; s += 2.3) {
          const [x, z] = at(u, s), hit = top(x, z); seen.boxes++;
          if (!overHole(T, x, z)) say('land in the spillway at', u.toFixed(), s.toFixed());
          if (!hit || hit.point.y < lm.foot[2] - 1) say('a hole in the spillway at', u.toFixed(), s.toFixed());
        }
        for (const { side, w } of S.bands) for (let u = -S.out + 1; u < L - 8; u += 1.3) {
          const [x, z] = at(u, side * (half + S.wall / 2 + w + S.stair / 2)), hit = top(x, z);
          const over = hit ? hit.point.y - ground(x, z) : -9; seen.stairs++;
          if (over < .02 || over > .9) say('a stair', over.toFixed(2), 'm over the land at', u.toFixed());
        }
        const ring = lm.platform.map(p => xzOf(T, p)).map(p => [p.x, p.z]), [[x0, z0]] = ring;
        for (let x = x0 - 25; x < x0 + 25; x += .7) for (let z = z0 - 25; z < z0 + 25; z += .7) {
          if (!insideRing(ring, x, z) || ringGap(ring, x, z) < .3) continue;
          const hit = top(x, z), level = routeAcross(T, x, z).y + ROAD_LIFT_M; seen.terrace++;
          const of = hit ? hit.object.name || hit.object.parent.name : 'nothing', off = hit ? hit.point.y - level : 0;
          if (of !== 'grounds') say('on the terrace', of);
          else if (Math.abs(off) > .1) say('the terrace', off.toFixed(2), 'm off the road');
          if (!overHole(T, x, z) && ground(x, z) > level - .02) say('land through the terrace');
        }
        for (const p of plants) if (overHole(T, p.x, p.z) || insideRing(ring, p.x, p.z)) say('a tree in the dam');
        return [[...faults], seen];
        """,
    )
    assert not faults, faults
    assert seen["boxes"] > 500 and seen["stairs"] > 100 and seen["terrace"] > 300, seen


@pytest.mark.django_db(transaction=True)
def test_a_mountain_road_s_boards_are_red_and_its_beams_are_left_to_its_edges(page: Page, live_server):
    # above Big Almaty Lake the barrier stands where the maintainer's film has it, not wherever the land falls away; the
    # chevrons are white on red, black on yellow though that film shows them (the maintainer, 2026-12-28)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof addRails === 'function'")
    drawn = page.evaluate(
        """() => {
          if (!scene) { // a browser without 3D (Firefox headless) makes no renderer, which the rails' texture asks
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const r = ROUTES.find(x => x.rails), T = buildTrack(r), { beam, ...plain } = r.rails;
          const look = rails => {
            const grp = new THREE.Group(); addRails(grp, T, r.width, rails, () => -1e9, () => false);
            const board = grp.children.find(c => c.name === 'chevron'), face = [];
            board.traverse(o => [o.material].flat().forEach(m => { if (m && m.map) face.push(m.map.image); }));
            const px = (x, y) => [...face[0].getContext('2d').getImageData(x, y, 1, 1).data].slice(0, 3);
            return { posts: grp.children.filter(c => c.name === 'railPosts').length, boards: [px(83, 48), px(4, 4)],
                     signs: grp.children.filter(c => c.name === 'chevron').length };
          };
          return [look(plain), look({ ...plain, beam: false })];
        }"""
    )
    usual, told = drawn
    assert (usual["posts"], told["posts"]) == (1, 0), drawn
    assert usual["boards"] == told["boards"] == [[255, 255, 255], [210, 58, 47]], drawn
    assert told["signs"] == usual["signs"] >= 8, drawn


@pytest.mark.django_db(transaction=True)
def test_a_hairpin_s_chevrons_stand_as_the_traffic_rules_place_them(page: Page, live_server):
    """(the maintainer, 2026-12-03) The chevrons on the way to the Cosmostation, signs 1.34.1 and 1.34.2, stand as GOST
    R 52289-2019 places them (5.2.36, 5.1.5, 5.1.7): for the riders coming each way, on the curve's outside, at least
    four, at most 20 m apart, 1.5 to 2.0 m up, their nearest edge 0.5 to 2.5 m off the road, their fronts to those
    riders and their arrows the way they turn -- not two on one post as a cross."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof addRails === 'function'")
    sets = page.evaluate(
        """() => {
          if (!scene) { // a browser without 3D (Firefox headless) makes no renderer, which the rails' texture asks
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const r = ROUTES.find(x => x.rails), T = buildTrack(r), grp = new THREE.Group(), o = {}, e = {};
          addRails(grp, T, r.width, r.rails, () => -1e9, () => false);
          const head = s => { sampleAt(T, s, e); return Math.atan2(e.tx, e.tz); };
          // the road by a point on the way up, the rails' pass: its nearest point about the first pass's, to a tenth of
          // a metre along it -- the route's points a few metres apart, the road 10 % steep there
          const road = (x, z) => {
            const i0 = firstPassAt(T, x, z); let s = 0, best = Infinity;
            for (let i = Math.max(0, i0 - 40); i < Math.min(T.N, i0 + 40); i++) {
              const d = Math.hypot(T.X[i] - x, T.Z[i] - z); if (d < best) { best = d; s = T.D[i]; }
            }
            let at = s; best = Infinity;
            for (let d = -8; d <= 8; d += .1) {
              sampleAt(T, s + d, e); const g = Math.hypot(e.x - x, e.z - z); if (g < best) { best = g; at = s + d; }
            }
            return sampleAt(T, at, {});
          };
          const sets = {};
          grp.children.filter(c => c.name === 'chevron').forEach(b => {
            const { way, from, leave } = b.userData, p = b.position, q = road(p.x, p.z);
            sampleAt(T, from, o); const ax = o.tx * way, az = o.tz * way; // the way its riders come
            sampleAt(T, leave, o); const lx = o.x, lz = o.z;             // where they leave the curve
            // a growing heading turns left, and a left turn's outside is on the right (+r) as the route runs
            const lo = Math.min(from, leave), hi = Math.max(from, leave);
            const turn = ((head(hi) - head(lo) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
            const front = new THREE.Vector3(0, 0, 1).applyQuaternion(b.quaternion);
            const arrows = new THREE.Vector3(1, 0, 0).applyQuaternion(b.quaternion);
            const edges = [-.8, .8].map(d => {
              const c = new THREE.Vector3(d, 0, 0).applyQuaternion(b.quaternion).add(p);
              return routeGap(T, c.x, c.z) - r.width / 2;
            });
            (sets[Math.round(from) + ':' + way] = sets[Math.round(from) + ':' + way] || []).push({
              x: p.x, z: p.z, way,
              outside: ((p.x - q.x) * q.rx + (p.z - q.z) * q.rz) * Math.sign(turn),
              foot: p.y - .3 - q.y, near: Math.min(...edges),
              facing: front.x * ax + front.z * az, onward: arrows.x * (lx - p.x) + arrows.z * (lz - p.z),
            });
          });
          return Object.values(sets);
        }"""
    )
    assert len(sets) >= 2 and len(sets) % 2 == 0, sets
    for signs in sets:
        assert len(signs) >= 4, signs
        gaps = [((b["x"] - a["x"]) ** 2 + (b["z"] - a["z"]) ** 2) ** 0.5 for a, b in itertools.pairwise(signs)]
        assert max(gaps) <= 20, gaps
        for sign in signs:
            assert sign["outside"] > 0, sign
            assert 1.5 <= sign["foot"] <= 2.0 and 0.5 <= sign["near"] <= 2.5, sign
            assert sign["facing"] < -0.99 and sign["onward"] > 0, sign
    # each way's own: never two on one spot
    spots = [(b["x"], b["z"]) for signs in sets for b in signs]
    assert all(
        ((x1 - x2) ** 2 + (z1 - z2) ** 2) ** 0.5 > 1 for i, (x1, z1) in enumerate(spots) for x2, z2 in spots[i + 1 :]
    )


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_ahead_goes_down_only_where_the_route_crosses_over_it(page: Page, live_server):
    # Granfondo's Al-Farabi goes on into its tunnel under the frontage roads' crossing; Medeu's road on past its
    # finish, which the route's nearest point runs on along, went down a cutting 6.5 m deep with it
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof onwardUnder === 'function'")
    _surroundings(page)
    dips = page.evaluate(
        """() => Object.fromEntries(ROUTES.filter(r => (r.roads || []).some(x => x.onward)).map(r => {
          const T = buildTrack(r);
          return [r.id, r.roads.filter(x => x.onward).map(x => {
            const u = onwardUnder(T, r.width, x), k = u.floor.indexOf(Math.min(...u.floor));
            return u.floor[k] === Infinity ? null : Math.round(routeNearest(T, u.q[k].x, u.q[k].z).y - u.floor[k]);
          })];
        }))"""
    )
    assert dips.pop("granfondo") == [None, None, 6, 6], dips
    assert all(d is None for depths in dips.values() for d in depths), dips


@pytest.mark.django_db(transaction=True)
def test_a_stretch_on_a_road_of_another_width_is_drawn_as_wide_as_that_road(page: Page, live_server):
    # Granfondo's frontage roads, two lanes, were drawn as wide as Al-Farabi's three; and Medeu's 14 m of Dostyk avenue
    # as wide as the 9 m of the mountain road it goes on as
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildTrack === 'function'")
    halves = page.evaluate(
        """() => {
          const of = id => { const r = ROUTES.find(x => x.id === id); return [r, buildTrack(r)]; };
          const [r, T] = of('granfondo'), [i0, i1] = r.narrow.find(n => n[2] === 7.5), [m, M] = of('medeu');
          const at = T => i => routeAt(T, i);
          const narrow = halfAt(T, (at(T)(i0) + at(T)(i1)) / 2);
          return [Math.min(...T.half), narrow, halfAt(M, 1000), halfAt(M, 6000), m.width];
        }"""
    )
    assert halves == [3.75, 3.75, 7, 4.5, 9], halves


@pytest.mark.django_db(transaction=True)
def test_a_road_whose_width_changes_eases_its_edges_and_keeps_its_lines_straight(page: Page, live_server):
    # by the Cosmostation's lower dam a wider stretch followed a narrower one, and its edge stepped 1.25 m; and between
    # two samples of unlike widths the centre line, painted as the road's picture, ran up to a metre aside and back, a
    # zigzag, there and on Granfondo and the Central loop (review, 2026-12-26); then the lines of its lanes and edges,
    # by the end of the Central loop's shared street (2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        if (!r.narrow) return;
        out.push('seen:' + r.id);
        // no edge moves faster than the eases there let it: by a smoothstep's steepest, 1.5 times its mean
        const wide = r.narrow.filter(n => n[3] !== 1)
          .map(([a, b, w]) => [routeAt(T, a), routeAt(T, b), Math.abs(w - r.width) / 2]);
        const split = i => T.lane && [i - 2, i - 1, i, i + 1, i + 2].some(j => T.lane[j]);
        const steps = [], bent = [], changed = new Set();
        const lineAt = (u, i) => {
          const o = sampleAt(T, T.D[i], {}), by = (2 * u - 1) * T.half[i];
          return [o.x + o.rx * by, o.z + o.rz * by];
        };
        for (let i = 1; i < T.N; i++) {
          const step = Math.abs(T.half[i] - T.half[i - 1]), run = T.D[i] - T.D[i - 1];
          if (step > .1) [i - 2, i - 1, i, i + 1].forEach(j => changed.add(j));
          const by = wide.filter(([a, b]) => T.D[i] > a - NARROW_EASE_M && T.D[i - 1] < b + NARROW_EASE_M);
          const all = by.reduce((sum, x) => sum + x[2], 0);
          if (!split(i) && step > run * 1.5 / NARROW_EASE_M * all + .01) steps.push(T.D[i] | 0);
        }
        for (const m of kids.filter(k => k.name === 'road' && k.material.map)) {
          const P = m.geometry.attributes.position, U = m.geometry.attributes.uv, I = m.geometry.index.array;
          for (let t = 0; t < I.length; t++) {
            const a = I[t], b = I[t % 3 === 2 ? t - 2 : t + 1], ua = U.getX(a), ub = U.getX(b);
            for (const u of [.25, .5, .75]) {  // so far across the road from its left edge
              if ((ua - u) * (ub - u) > 0 || ua === ub) continue;
              const f = (u - ua) / (ub - ua);
              const x = P.getX(a) + (P.getX(b) - P.getX(a)) * f, z = P.getZ(a) + (P.getZ(b) - P.getZ(a)) * f;
              const i = sampleOf(T, routeNearest(T, x, z).s);
              if (!changed.has(i) || split(i) || Math.abs(edgeOn(T, 0, i) - edgeOn(T, 1, i)) > .01) continue;
              // from where the line runs from a sample to the next; ridden the other way, it is the other side's
              const off = Math.min(...[i - 1, i].filter(j => j >= 0 && j + 1 < T.N)
                .flatMap(j => [u, 1 - u].map(v => segDist(x, z, ...lineAt(v, j), ...lineAt(v, j + 1)))));
              // a lane's line a little aside in the corner of a U-turn; further off, a dual road's other half
              if (off > (u === .5 ? .15 : .25) && off < T.half[i] / 2) bent.push(T.D[i] | 0);
            }
          }
        }
        if (steps.length) out.push(r.id + ': its edge steps at ' + steps.slice(0, 8).join());
        if (bent.length) out.push(r.id + ': its lines bend at ' + [...new Set(bent)].slice(0, 8).join());
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_power_lines_stand_off_the_road_and_hang_high_over_it(page: Page, live_server):
    faults = _faults(
        page,
        live_server,
        """
        const m = new THREE.Matrix4(), v = new THREE.Vector3();
        for (const name of ['towers', 'poles']) {
          const im = kids.find(o => o.name === name);
          for (let i = 0; i < (im ? im.count : 0); i++) {
            im.getMatrixAt(i, m); v.setFromMatrixPosition(m);
            // a pole by the asphalt as it is drawn there, a village's street being narrow
            const half = name === 'towers' ? W / 2 + 3 : halfAt(T, routeNearest(T, v.x, v.z).s) + 1;
            if (routeGap(T, v.x, v.z) < half) {
              out.push(r.id + ': a ' + name.slice(0, -1) + ' on the road'); return;
            }
          }
        }
        const wires = kids.find(o => o.name === 'wires');
        if (!wires) return;
        out.push('seen:' + r.id);
        const p = wires.geometry.attributes.position;
        for (let i = 0; i < p.count; i++) {
          const n = routeNearest(T, p.getX(i), p.getZ(i));
          if (n.d < W / 2 && p.getY(i) - n.y < 5) {
            out.push(r.id + ': a wire ' + (p.getY(i) - n.y).toFixed(1) + ' m over the road'); return;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_bank_closes_the_road_s_edge_where_the_land_lies_under_it(page: Page, live_server):
    # the land lies 1.2 m under the road (terrainH): the road and its shoulders stood over it with nothing under their
    # edges, and a rider looked under the road on every route (the maintainer, 2026-12-01). Where the land a metre out,
    # and past the shoulder or the pull-out there, lies under the road, a bank starts at the road's edge or the road
    # going on past a turning place has its own: on 95 % of such places at least -- none on a bridge or by one passing
    # under the route, whose edges stand open by design -- and on 98 % of the Cosmostation's top, 26.5-32.3 km
    faults = _faults(
        page,
        live_server,
        """
        const fills = kids.find(m => m.name === 'fills'), drawn = drawnLand(kids);
        // the banks' corners on a grid of 2 m cells: one at the road's edge, at about its height, starts a bank there
        const P = fills ? fills.geometry.attributes.position : null, cells = new Map();
        const bank = fills ? surfaceOf(P.array, fills.geometry.index.array) : () => null;
        const key = (x, z) => Math.floor(x / 2) + ',' + Math.floor(z / 2);
        for (let v = 0; P && v < P.count; v++) {
          const k = key(P.getX(v), P.getZ(v)); if (!cells.has(k)) cells.set(k, []); cells.get(k).push(v);
        }
        const banked = (x, z, y) => {
          for (let a = -1; a <= 1; a++) for (let c = -1; c <= 1; c++)
            for (const v of cells.get((Math.floor(x / 2) + a) + ',' + (Math.floor(z / 2) + c)) || [])
              if (Math.hypot(P.getX(v) - x, P.getZ(v) - z) < .6 && Math.abs(P.getY(v) - y) < .25) return true;
          return false;
        };
        // a bridge's and an underpass's edges open by design: the land falls away under them
        const bridges = (r.bridges || []).map(([a, b]) => [T.ptS[a] - 2, T.ptS[b] + 2]);
        bridges.push(...(r.hung || []).map(([a, b]) => [a - 2, b + 2])); // a kids' map's over its sea, by metres
        const going = roadsNear(T, (T.onwardLines || []).map(l => ({ w: l.r.w, q: l.q })));
        const under = roadsNear(T, r.under);
        const o = {}, tally = { all: [0, 0], top: [0, 0] }; let first = null;
        for (let i = 0; i < T.N; i += 2) {
          const s = T.D[i];
          if (T.again[i] || (r.tunnels && cutGround(T, s) != null)) continue;
          if (bridges.some(([p, q]) => s >= p && s <= q)) continue;
          sampleAt(T, s, o);
          for (const k of [-1, 1]) {
            const h = halfAt(T, s) + (k < 0 ? otherOut(T, i) : 0); // a dual road's left edge is its other half's
            const fx = o.x + o.rx * (h + 1) * k, fz = o.z + o.rz * (h + 1) * k;
            const mx = o.x + o.rx * (h + 3) * k, mz = o.z + o.rz * (h + 3) * k;
            // another stretch's road -- a dual carriageway's other half across a median under 3 m -- or land up to it
            if (routeGap(T, fx, fz) < h || routeGap(T, mx, mz) < h) continue;
            if (going(fx, fz, 0)) continue; // the asphalt of the road going on past a turn: a slip road parting from it
            if (under(fx, fz, 3) || drawn(fx, fz) > o.y - .3) continue;
            const past = h + besideAt(T, fx, fz, s) + .5;
            if (drawn(o.x + o.rx * past * k, o.z + o.rz * past * k) > o.y - .3) continue;
            const open = !banked(o.x + o.rx * h * k, o.z + o.rz * h * k, o.y) && bank(fx, fz) == null;
            if (open && first == null) first = Math.round(s);
            tally.all[0]++; tally.all[1] += open;
            if (r.id === 'kosmostantsiya' && s >= 26500 && s <= 32300) {
              tally.top[0]++; tally.top[1] += open;
            }
          }
        }
        if (tally.all[0]) out.push('seen:' + r.id);
        const share = ([n, open]) => n ? open / n : 0;
        const pct = t => Math.round(share(t) * 100) + '%';
        if (share(tally.all) > .05) out.push(r.id + ': ' + pct(tally.all) + ' of its low edge open, at ' + first);
        if (share(tally.top) > .02) out.push(r.id + ': ' + pct(tally.top) + ' of the top open');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_hollow_lies_by_the_road_s_edge_at_a_turn_off_its_own_road(page: Page, live_server):
    # by the Industrial Zone's last turn the avenue's bank ended some metres short of the corner: a dark hollow under
    # the grass (2026-12-27); by the centre's start one three metres long. Something lies within half a metre under
    # the asphalt's edges, all round the lap and there; by that very corner, 1459 m of the lap, within .3 (#806 review)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    hollows = page.evaluate(
        """() => {
          if (!scene) {
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const o = {}, out = [], ground = /^(land|fills|cut|shoulders|lawn|path|road|onward)/;
          for (const [id, to] of [['industrialka', 1e9], ['center', 50]]) {
            const { T } = buildWorld(ROUTES.find(r => r.id === id));
            const tops = scenery.children.filter(m => m.isMesh && !m.isInstancedMesh && ground.test(m.name))
              .map(({ geometry: g }) => surfaceOf(g.attributes.position.array, g.index.array));
            for (let s = 0; s < Math.min(T.L, to); s += 1) for (const k of [0, 1]) {
              sampleAt(T, s, o);
              const d = (edgeOn(T, k, sampleOf(T, s)) + .3) * (k ? 1 : -1), x = o.x + o.rx * d, z = o.z + o.rz * d;
              if (onRoadOf(T, x, z)) continue;
              const deep = o.y - Math.max(...tops.map(f => f(x, z) ?? -1e9));
              const corner = id === 'industrialka' && Math.abs(s - 1459) < 9;
              if (deep > (corner ? .3 : .5)) out.push([id, s, k, +deep.toFixed(2)]);
            }
          }
          return out;
        }"""
    )
    assert not hollows, hollows


@pytest.mark.django_db(transaction=True)
def test_the_shoulder_lies_over_the_shelf_under_it(page: Page, live_server):
    # (the maintainer, 2026-12-19) white sheets lay on the Cosmostation's shoulders: the bank's shelf under them, 2 cm
    # under, crossed them where the road tilts across, and the way back's shelf lay in the first way's shoulders --
    # white over the snow line. From above, a shoulder is what a ray meets first wherever one is drawn -- a lay-by too,
    # which began inside a sharp bend: the bank of the road climbing round it lay over the gravel (review, 2026-12-27);
    # nor does a bank's end hang in the air across the shoulder inside a hairpin (review, 2026-12-27), nor does a corner
    # piece of it lie over the lay-by there (9 cm over the gravel where the road had moved by 2 m: 2027-01-02)
    # built as every scene test builds one, a browser that draws no 3D included (Firefox in CI: review)
    found = _cosmostation(
        page,
        live_server,
        """
        const meshes = kids.filter(m => m.isMesh && (m.name === 'shoulders' || m.name === 'fills'));
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), from = new THREE.Vector3(), o = {};
        let looked = 0; const through = [];
        const parts = [[23450, 23546], [24304, 24336], [29410, 29430], [31210, 31226], [40196, 40222]];
        for (const [a, b] of parts) for (let s = a; s <= b; s++) {
          sampleAt(T, s, o); const h = halfAt(T, s);
          for (const k of [-1, 1]) for (const d of [.6, 1.1, 1.6, 3, 5, 7].map(m => h + m)) {
            if (d > h + shoulderAt(T, s, k) - .1) continue; // past its edge the bank is what one sees
            from.set(o.x + o.rx * d * k, o.y + 5, o.z + o.rz * d * k); ray.set(from, down); ray.far = 10;
            const hits = ray.intersectObjects(meshes, false), lies = hits.find(q => q.object.name === 'shoulders');
            if (!lies) continue;
            looked++;
            if (lies.distance - hits[0].distance > .01) through.push(s + ' ' + k + ' ' + d.toFixed(1));
          }
        }
        return { looked, through };
        """,
    )
    assert found["looked"] > 100 and not found["through"], found


@pytest.mark.django_db(transaction=True)
def test_the_ground_by_the_mudflow_dam_and_the_holiday_huts_below_it_lies_as_in_the_film(page: Page, live_server):
    # the mudflow dam's face was one even slope from its crest down past the lowest road: behind that road's blocks a
    # bank stood 4 to 6 m high, where the maintainer's film has level ground (review, 2026-12-27). And the holiday huts
    # a kilometre below stood half in mounds up to 6 m high (review)
    found = _cosmostation(
        page,
        live_server,
        """
        const land = kids.find(m => m.name === 'land').userData.ground, over = (s, off) => {
          const o = sampleAt(T, s, {}), q = halfAt(T, s) + off;
          return Math.round((land(o.x + o.rx * q, o.z + o.rz * q) - o.y) * 10) / 10;
        };
        const huts = T.route.buildings.filter(b => b.h === 2.6).flatMap(b => b.pts).map(p => {
          const { x, z } = xzOf(T, p), n = routeNearest(T, x, z), s = Math.min(n.s, T.L - n.s); // there or back
          return s > 10300 && s < 10420 ? land(x, z) - n.y : null;
        }).filter(v => v != null);
        return { inside: [11460, 11480, 11500].map(s => over(s, 15)), face: [11600, 11620].map(s => over(s, 20)),
          huts };
        """,
    )
    assert max(map(abs, found["inside"])) < 1.5 and max(found["face"]) < -4, found
    assert len(found["huts"]) >= 8 and max(found["huts"]) < 3.5, found


@pytest.mark.django_db(transaction=True)
def test_a_cutting_running_along_right_by_the_road_has_a_parapet_over_its_asphalt(page: Page, live_server):
    # its wall stood over the land there, a metre under the road: the street under the Central loop at km 5.1 lay open
    # to the riders beside it (review, 2026-12-27)
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate("""() => {
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const { T } = buildWorld(ROUTES.find(r => r.id === 'center')), tops = new Map();
      const P = scenery.children.find(m => m.name === 'cuttings').geometry.attributes.position.array;
      for (let i = 0; i < P.length; i += 3) {
        const [x, y, z] = P.slice(i, i + 3), n = routeNearest(T, x, z), past = pastRoad(T, x, z, n);
        if (n.s < 5085 || n.s > 5120 || past < .8 || past > 2.5) continue;
        const k = x.toFixed(2) + z.toFixed(2); tops.set(k, Math.max(tops.get(k) || -9, y - n.y));
      }
      return [...tops.values()];
    }""")
    assert len(found) > 10 and min(found) > 0.8, found


@pytest.mark.django_db(transaction=True)
def test_a_rider_stands_on_the_road_as_drawn(page: Page, live_server):
    # the road is drawn 6 cm over the route's heights; the rider stood on the route's line, their tyres 7.6 cm into the
    # asphalt everywhere (the maintainer, 2026-12-01)
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { routeSel = 'oldtown'; settings.mode = 'free'; renderMenu(); startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    gaps = page.evaluate(
        """() => {
          const road = scenery.children.filter(m => m.name === 'road'), ray = new THREE.Raycaster(), out = [];
          for (const s of [300, 1200, 2100, 3000, 3900]) {
            me.s = s; me.v = 0; drawFrame(100); drawFrame(100);
            const p = playerAvatar.g.position;
            ray.set(new THREE.Vector3(p.x, p.y + 2, p.z), new THREE.Vector3(0, -1, 0));
            const hit = ray.intersectObjects(road)[0];
            out.push(hit ? +(hit.point.y - p.y).toFixed(3) : null);
          }
          return out;
        }"""
    )
    assert all(gap is not None and abs(gap) < 0.015 for gap in gaps), gaps


@pytest.mark.django_db(transaction=True)
def test_a_rider_turning_round_at_kyrbaltabay_s_start_rides_on_asphalt(page: Page, live_server):
    # OpenStreetMap's way there bends off the route's road: a few points inside the turn lie off the road on past it,
    # and between them and it the rider rode 4 m over the land, 1.2 m under them (the maintainer, 2026-12-01)
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { routeSel = 'kyrbaltabay-tuganbay'; settings.mode = 'free'; renderMenu(); startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    gaps = page.evaluate(
        """() => {
          const asphalt = scenery.children.filter(m => m.name === 'road' || m.name === 'onward');
          const ray = new THREE.Raycaster(), out = [];
          for (let s = world.T.L - 42; s <= world.T.L - 24; s += 2) {
            me.s = s; me.v = 0; drawFrame(100); drawFrame(100);
            const p = playerAvatar.g.position;
            ray.set(new THREE.Vector3(p.x, p.y + 2, p.z), new THREE.Vector3(0, -1, 0));
            const hit = ray.intersectObjects(asphalt)[0];
            out.push([Math.round(s), hit ? +(hit.point.y - p.y).toFixed(2) : null]);
          }
          return out;
        }"""
    )
    assert all(gap is not None and abs(gap) < 0.25 for _s, gap in gaps), gaps


# The Cosmostation built alone, and a check of (r, T, W, kids) on it
_COSMOSTATION = """async (check) => {
  if (!scene) {
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
  const r = ROUTES.find(x => x.id === 'kosmostantsiya'); await surroundingsOf(r); const w = buildWorld(r);
  // the spruces' trunks, each as its place: a long route's stand in cells; and the bushes too, as its plants
  const trunks = [], plants = [], m = new THREE.Matrix4();
  scenery.traverse(o => {
    if (!['trunks', 'grown'].includes(o.name)) return;
    for (let k = 0; k < o.count; k++) {
      o.getMatrixAt(k, m); plants.push(new THREE.Vector3().setFromMatrixPosition(m));
      if (o.name === 'trunks') trunks.push(plants[plants.length - 1]);
    }
  });
  const told = [r, w.T, r.width, scenery.children, trunks, plants];
  return new Function('r', 'T', 'W', 'kids', 'trunks', 'plants', check)(...told);
}"""


def _cosmostation(page: Page, live_server, check: str):
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    return page.evaluate(_COSMOSTATION, check)


@pytest.mark.django_db(transaction=True)
def test_a_bank_ends_on_the_land_and_before_the_nearest_wall_of_a_cutting(page: Page, live_server):
    # a road going on that bends past its own end gave no height there, which was taken for nought: the bank beside it
    # went down 980 m, to the level of the sea (Granfondo at 1.44 km). And a cutting's wall right at the road's edge was
    # taken for none when the next one stood a metre off: a strip of grass lay across the mouth of the U-turn there
    # (review, 2026-12-28). The nearest wall is the same whichever way the cutting's points are gone through
    faults = _faults(
        page,
        live_server,
        """
        const ground = kids.find(m => m.name === 'land')?.userData.ground, deep = [];
        if (!ground) return;
        out.push('seen:' + r.id);
        for (const { geometry } of kids.filter(m => m.name === 'fills')) {
          const P = geometry.attributes.position;
          for (let v = 0; v < P.count; v++) {
            const x = P.getX(v), z = P.getZ(v), down = ground(x, z) - P.getY(v);
            if (down > 1) deep.push(`${Math.round(down)} m by ${Math.round(routeNearest(T, x, z).s)} m`);
          }
        }
        if (deep.length) out.push(`${r.id}: a bank goes down under the land: ${deep.slice(0, 5).join(', ')}`);
        const lines = cuttingLines(T), back = a => Array.from(a).reverse();
        const walls = all => {
          const room = [0, 1].map(() => new Float32Array(T.N).fill(9)); cutBeside(T, all, room); return room.wall;
        };
        const one = walls(lines), other = walls(back(lines).map(l => ({ ...l, q: back(l.q), cut: back(l.cut) })));
        const unlike = [];
        for (const k of [0, 1]) one[k].forEach((d, i) => { if (d !== other[k][i]) unlike.push(Math.round(T.D[i])); });
        if (unlike.length) out.push(`${r.id}: a nearer wall of a cutting is passed over, at ${unlike.slice(0, 5)} m`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_serpentine_s_upper_bank_keeps_off_the_road_and_shoulder_below(page: Page, live_server):
    # the upper loop's bank came down over the shoulder and the road of the loop below on the Cosmostation's
    # serpentines (the maintainer, 2026-12-02): 3280 points of its road and shoulders under a bank, every 4 m and
    # half a metre across. It ends clear of them now, steeper where it must; a wall where two loops all but touch
    over = _cosmostation(
        page,
        live_server,
        """
        const fills = kids.find(m => m.name === 'fills');
        const P = fills.geometry.attributes.position, I = fills.geometry.index;
        const grid = new Map(), key = (x, z) => Math.floor(x / 4) + ',' + Math.floor(z / 4);
        for (let t = 0; t < I.count; t += 3) {
          const v = [I.getX(t), I.getX(t + 1), I.getX(t + 2)].map(k => [P.getX(k), P.getY(k), P.getZ(k)]);
          const xs = v.map(p => p[0]), zs = v.map(p => p[2]);
          for (let gx = Math.floor(Math.min(...xs) / 4); gx <= Math.floor(Math.max(...xs) / 4); gx++)
            for (let gz = Math.floor(Math.min(...zs) / 4); gz <= Math.floor(Math.max(...zs) / 4); gz++) {
              const k = gx + ',' + gz; if (!grid.has(k)) grid.set(k, []); grid.get(k).push(v);
            }
        }
        // the highest bank over (x, z)
        const top = (x, z) => {
          let best = -Infinity;
          for (const [[ax, ay, az], [bx, by, bz], [cx, cy, cz]] of grid.get(key(x, z)) || []) {
            const d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz); if (Math.abs(d) < 1e-12) continue;
            const l1 = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / d;
            const l2 = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / d;
            if (l1 < -1e-6 || l2 < -1e-6 || l1 + l2 > 1 + 1e-6) continue;
            best = Math.max(best, l1 * ay + l2 * by + (1 - l1 - l2) * cy);
          }
          return best;
        };
        const o = {}, wide = shouldersOf(T); let over = 0;
        for (let i = 0; i < T.N; i++) {
          sampleAt(T, T.D[i], o);
          const [left, right] = [0, 1].map(k => edgeOn(T, k, i) + wide[k][i]); // each side's shoulder as wide as it is
          for (let off = -left; off <= right; off += .5)
            if (top(o.x + o.rx * off, o.z + o.rz * off) > o.y + .15) over++;
        }
        return over;
        """,
    )
    assert over <= 20, over


@pytest.mark.django_db(transaction=True)
def test_the_rail_above_the_lake_stands_wherever_the_land_falls_away(page: Page, live_server):
    # once the land by the road was drawn finer, level beside it, a rule that looked 6 m off the road's edge left 150 m
    # of the 3.3 km of black and white rail above Big Almaty Lake (review, 2026-12-26); and the ground under a fence of
    # boards 5 m off the road went up and down like a saw's teeth
    rail, uneven = _cosmostation(
        page,
        live_server,
        """
        const o = {}, land = kids.find(m => m.name === 'land'), ground = land.userData.ground;
        const uneven = [];
        for (const e of r.edges.filter(e => e.k === 'fence' && e.side && e.of !== 'bars')) {
          const s0 = routeAt(T, e.from), s1 = routeAt(T, e.to); let was = null, sum = 0, n = 0;
          for (let s = s0; s <= s1; s += 2, n++) {
            sampleAt(T, s, o);
            const d = (halfAt(T, s) + e.off) * e.side, y = ground(o.x + o.rx * d, o.z + o.rz * d) - o.y;
            sum += was == null ? 0 : Math.abs(y - was); was = y;
          }
          if (sum / n > .1) uneven.push([s0 | 0, +(sum / n).toFixed(2)]);
        }
        return [kids.find(m => m.name === 'railPosts').count * RAIL_POST_M, uneven];
        """,
    )
    assert rail > 2500, rail
    assert not uneven, uneven


@pytest.mark.django_db(transaction=True)
def test_the_pipe_from_the_lake_lies_in_no_land_and_no_road_and_hangs_nowhere(page: Page, live_server):
    # the pipe from the Big Almaty Lake lay on the land and waved as it does, went up, and came through the road's edge
    # (issue #806). It runs straight from block to block: in a trench where the land is higher, in a box under the road
    # at its five crossings, on rings with feet everywhere, whatever its thickness in the map's data
    faults, crossings, rings, spans = _cosmostation(
        page,
        live_server,
        """
        const lm = LANDMARKS.find(l => l.type === 'pipe'), R = lm.d / 2, q = lm.line.map(p => spotOf(T, p)), cum = [0];
        for (let i = 1; i < q.length; i++) cum.push(cum[i - 1] + Math.hypot(q[i].x - q[i - 1].x, q[i].z - q[i - 1].z));
        const ends = q.map((p, i) => [cum[i] - lm.line[i][3] / 2, cum[i] + lm.line[i][3] / 2]); // each block's
        const faults = new Set(), say = (what, s) => faults.add(`${what} ${Math.round(s / 20) * 20} m along it`);
        const ground = kids.find(m => m.name === 'land').userData.ground;
        const over = kids.filter(m => ['fills', 'shoulders', 'road', 'structures'].includes(m.name));
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), PIT = 5; // m under the tube
        let crossings = 0, under = false;
        q.slice(1).forEach((b, i) => {
          const a = q[i], L = cum[i + 1] - cum[i], dx = (b.x - a.x) / L, dz = (b.z - a.z) / L;
          for (let s = ends[i][1]; s < ends[i + 1][0]; s += 1) for (const k of [-1, -.7, 0, .7, 1]) {
            const x = a.x + dx * (s - cum[i]) - dz * R * k, z = a.z + dz * (s - cum[i]) + dx * R * k;
            const y = a.y + (b.y - a.y) * (s - cum[i]) / L, road = routeNearest(T, x, z), open = overHole(T, x, z);
            if (!open && ground(x, z) > y - R * Math.sqrt(1 - k * k) - .1) say('in the land', s);
            if (road.d < W / 2 + .5 && !(open && y + R < road.y - .8)) say('in the road', s); // its deck is .6 m thick
            if (k === 0 && under !== road.d < W / 2) { under = !under; crossings += under; }
            // by a box's mouths: no bank of the road over the tube, and no pit under it
            ray.set(new THREE.Vector3(x, y + 60, z), down); const top = open && ray.intersectObjects(over)[0];
            if (top && top.object.name === 'fills' && top.point.y > y) say('a bank over it', s);
            if (road.d < W / 2 + 25 && ground(x, z) < y - R - PIT) say('a pit under it', s);
          }
        });
        // where (x, z) is by it: how far along it, how far off its middle, and how high that is there
        const by = ({ x, z }) => q.slice(1).map((b, i) => {
          const a = q[i], dx = b.x - a.x, dz = b.z - a.z;
          const f = clamp(((x - a.x) * dx + (z - a.z) * dz) / (dx * dx + dz * dz), 0, 1);
          const d = Math.hypot(x - a.x - dx * f, z - a.z - dz * f);
          return { s: cum[i] + f * (cum[i + 1] - cum[i]), d, y: a.y + (b.y - a.y) * f };
        }).reduce((m, n) => n.d < m.d ? n : m);
        const named = name => { const all = []; scenery.traverse(m => m.name === name && all.push(m)); return all; };
        scenery.updateMatrixWorld(true);
        // each of the many of a name as its point y up from its foot stands
        const M = new THREE.Matrix4(), each = (name, y, fn) => named(name).forEach(m => {
          for (let i = 0; i < m.count; i++) {
            m.getMatrixAt(i, M); fn(new THREE.Vector3(0, y, 0).applyMatrix4(M.premultiply(m.matrixWorld)));
          }
        });
        const rings = [];
        each('penstock rings', 0, v => {
          const n = by(v); rings.push([n.s, n.s]);
          if (n.d > .05 || Math.abs(n.y - v.y) > .05) say('a ring off it', n.s);
        });
        // a support every 9 m, and over the river from bank to bank, none in its water
        const river = roadsNear(T, r.water.filter(w => w.pts)), inRiver = s => {
          const i = Math.max(1, cum.findIndex(c => c > s)), f = (s - cum[i - 1]) / (cum[i] - cum[i - 1]);
          return river(q[i - 1].x + (q[i].x - q[i - 1].x) * f, q[i - 1].z + (q[i].z - q[i - 1].z) * f, 0);
        };
        let spans = 0;
        ends.concat(rings).sort((a, b) => a[0] - b[0]).reduce((last, [from, to]) => {
          let wet = 0; if (from - last > 9.1) for (let s = last; s < from; s += .1) wet += inRiver(s) ? .1 : 0;
          spans += wet > 0; if (from - last - wet > 9.1) say('on no support', from); return to;
        }, 0);
        each('penstock feet', -1, v => {
          if (river(v.x, v.z, 0)) say('a foot in the river', by(v).s);
          if (!overHole(T, v.x, v.z) && v.y > ground(v.x, v.z)) say('a foot in the air', by(v).s);
        });
        for (const name of ['trunks', 'grown', 'edgePosts']) each(name, 0, v => {
          const n = by(v); if (n.d < R + .3 && v.y < n.y + R) say(name + ' in it', n.s);
        });
        // and over it the road has a kerb .3 m high, not a wall before its rail
        const walls = kids.find(m => m.name === 'structures').geometry.attributes.position;
        for (let k = 0; k < walls.count; k++) {
          const v = { x: walls.getX(k), z: walls.getZ(k) }, n = by(v);
          if (n.d < R + 1.5 && walls.getY(k) > routeNearest(T, v.x, v.z).y + .6) say('a wall over the kerb', n.s);
        }
        return [[...faults], crossings, rings.length, spans];
        """,
    )
    assert not faults, faults
    assert crossings == 5, crossings
    assert rings > 300, rings
    assert spans == 1, spans


@pytest.mark.django_db(transaction=True)
def test_no_tree_and_no_pole_stands_in_a_river_or_a_lake(page: Page, live_server):
    # a wood drawn round a valley takes in its river: the Cosmostation's spruces up to the Alpen Rose did, and a pole of
    # a line along the road stood in the middle of a stream there and by Ushkonyr's start (review, 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        const water = r.water || [], things = [];
        kids.forEach(k => k.traverse(o => { // a long route's trees stand in cells
          const low = ['bush', 'rock', 'stone'], tree = o.name === 'trunks'
            || o.name === 'grown' && !low.includes(o.userData.grows);
          if (tree || o.name === 'edgePosts') things.push(o);
        }));
        if (!water.length || !things.length) return;
        out.push('seen:' + r.id);
        const at = q => proj(q[0], q[1], T.origin);
        const rivers = water.filter(w => w.pts).map(w => ({ w: w.w, q: w.pts.map(at) }));
        const lakes = water.filter(w => w.area).map(w => w.area.map(at).map(q => [q.x, q.z]));
        const m = new THREE.Matrix4(), v = new THREE.Vector3(), size = new THREE.Vector3();
        for (const of of things) for (let k = 0; k < of.count; k++) {
          of.getMatrixAt(k, m); v.setFromMatrixPosition(m);
          // a pole 5 m high or more, on the ground beside the road, not up on its bridge
          if (of.name === 'edgePosts' && (size.setFromMatrixScale(m).y < 5
            || v.y > routeNearest(T, v.x, v.z).y - .65)) continue;
          const inRiver = rivers.some(({ w, q }) =>
            q.some((a, i) => i && segDist(v.x, v.z, q[i - 1].x, q[i - 1].z, a.x, a.z) < w / 2));
          if (inRiver || lakes.some(ring => insideRing(ring, v.x, v.z))) {
            out.push(`${r.id}: ${of.name} in the water at ${Math.round(routeNearest(T, v.x, v.z).s)} m`); return;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_tree_grows_through_a_road_s_bridge_over_the_route(page: Page, live_server):
    # the trees kept off the roads, the houses and the water, not off a deck: six on the Small Ring came up through
    # theirs, one crown out of a bridge's face before the rider at 32.6 km (review, 2026-12-26)
    faults = _faults(
        page,
        live_server,
        """
        const trunks = kids.flatMap(m => [m, ...m.children]).filter(m => m.name === 'trunks'); // a cell of them, or all
        const decks = overDecks(T, W, r.over || []).filter(d => !d.b.foot && !d.b.kind);
        if (!decks.length || !trunks.length) return;
        out.push('seen:' + r.id);
        const m = new THREE.Matrix4(), v = new THREE.Vector3();
        for (const some of trunks) for (let k = 0; k < some.count; k++) {
          some.getMatrixAt(k, m); v.setFromMatrixPosition(m);
          if (decks.some(({ b, q }) => q.some((a, i) =>
            i && segDist(v.x, v.z, q[i - 1].x, q[i - 1].z, a.x, a.z) < b.w / 2 + 1))) {
            out.push(r.id + ': a tree under a bridge at ' + Math.round(routeNearest(T, v.x, v.z).s) + ' m');
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_tree_grows_through_a_bus_stop(page: Page, live_server):
    # a street's stops are one sight, and the trees kept off that sight's middle alone: the elms of Almaty's avenues
    # came up through their shelters (2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        const stops = []; scenery.traverse(m => { if (m.userData.platforms) stops.push(...m.userData.platforms); });
        const M = new THREE.Matrix4(), v = new THREE.Vector3(), near = [];
        kids.forEach(k => k.traverse(m => {
          if (m.name !== 'trunks' && !(m.name === 'grown' && GROWS[m.userData.grows].trunk)) return;
          for (let i = 0; i < m.count; i++) {
            m.getMatrixAt(i, M); v.setFromMatrixPosition(M);
            if (!stops.some(p => Math.hypot(p.x - v.x, p.z - v.z) < BUSSTOP_W / 2)) continue;
            near.push(routeNearest(T, v.x, v.z).s);
          }
        }));
        if (stops.length > 5) out.push('seen:' + r.id);
        if (near.length) out.push(r.id + ': trees in a stop at ' + near.map(Math.round).slice(0, 9).join(', ') + ' m');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_crown_hangs_in_the_rider_s_lane(page: Page, live_server):
    # a tree down a slope beside the road has its crown at the riders' heads: two of them hung in the lane of Shirokaya
    # Shchel, and stood there still when only the ground they were moved from was asked, 2 m higher; those on the Small
    # Ring's median were wider than it; one moved off a serpentine's leg came to hang over the next (review, 2026-12-26)
    faults = _faults(
        page,
        live_server,
        """
        if (!window.stood) { // the trees as each route has them, kept: the first one's are planted again for it
          const real = offShoulders; window.stood = []; offShoulders = (...a) => { real(...a); window.stood = a[1]; };
          buildWorld(r);
        }
        // the older routes stand as they stood; a kids' map's plants keep off its road as planted (js/fairy.js)
        if (!r.sides || r.biomes) return;
        const M = new THREE.Matrix4(), v = new THREE.Vector3(), c = [0, 1, 2].map(() => new THREE.Vector3()), over = [];
        // as wide as the app draws a crown, over every stretch near it of a road that is one
        const O = otherOf(T), high = stood.filter(t => !GROWS[t.k] || GROWS[t.k].trunk);
        const hangs = t => nearSamples(T, t.x, t.z).find(i => {
          const right = (t.x - T.X[i]) * -T.TZ[i] + (t.z - T.Z[i]) * T.TX[i] >= 0 ? 1 : 0;
          const leaves = leavesTo(t.k, t.s, HEAD_ROOM_M + T.Y[i] - t.y), d = Math.hypot(T.X[i] - t.x, T.Z[i] - t.z);
          const { lo, hi } = roadSpan(T, T.D[i]); // as drawn: a way back's the first way's
          return !(O && O.w[i] > 0) && d < (right ? hi : -lo) + leaves - .5;
        });
        const low = high.map(hangs).filter(i => i != null).map(i => Math.round(T.D[i]));
        if (!high.length || low.length) out.push(r.id + ': of ' + high.length + ' trees hang low ' + low.join(', '));
        for (let a = 0; a <= 4; a++) for (let b = 0; a + b <= 4; b++) over.push([a / 4, b / 4]); // places over a face
        const crowns = kids.flatMap(m => [m, ...m.children]).filter(m => m.isInstancedMesh && !m.name
          && ['IcosahedronGeometry', 'ConeGeometry', 'SphereGeometry'].includes(m.geometry.type));
        let near = 0;
        for (const m of crowns) for (let n = 0; n < m.count; n++) {
          m.getMatrixAt(n, M); v.setFromMatrixPosition(M);
          if (routeGap(T, v.x, v.z) > 11) continue;
          near++;
          const p = m.geometry.attributes.position, ix = m.geometry.index;
          for (let k = 0; k < (ix || p).count; k += 3) {
            c.forEach((q, j) => q.fromBufferAttribute(p, ix ? ix.getX(k + j) : k + j).applyMatrix4(M));
            for (const [a, b] of over) {
              v.set(0, 0, 0).addScaledVector(c[0], a).addScaledVector(c[1], b).addScaledVector(c[2], 1 - a - b);
              const at = routeNearest(T, v.x, v.z);
              if (at.d > halfAt(T, at.s) - .3 || v.y - at.y > 2.5) continue;
              out.push(r.id + ': leaves in the lane at ' + Math.round(at.s) + ' m'); n = m.count; k = 1e9; break;
            }
          }
        }
        if (near) out.push('seen:' + r.id);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_flyover_s_railing_runs_on_over_a_street_under_it(page: Page, live_server):
    # a railing opens for a street that meets the road; it opened for one 7 to 10 m below as well, fourteen times on the
    # Small Ring's flyovers (review, 2026-12-26). Wherever one is told of, 4 m and more over the land, it is there
    faults = _faults(
        page,
        live_server,
        """
        const rails = e => ['pipe', 'rail', 'fence'].includes(e.k) && !e.pts && !e.past && e.off >= 0;
        const told = (r.edges || []).filter(rails);
        const land = kids.find(m => m.name === 'land'), ground = land && (land.userData.ground || drawnLand(kids));
        const cells = new Set(), at = (x, z) => [Math.round(x / 4), Math.round(z / 4)], o = {};
        kids.filter(m => ['pipe', 'rails', 'fence'].includes(m.name)).forEach(m => {
          const p = m.geometry.attributes.position;
          for (let i = 0; i < p.count; i++) cells.add(at(p.getX(i), p.getZ(i)).join());
        });
        let high = 0;
        for (const e of told) for (let s = routeAt(T, e.from) + 4; s < routeAt(T, e.to) - 4; s += 2) {
          sampleAt(T, s, o);
          const off = (halfAt(T, s) + e.off) * e.side, x = o.x + o.rx * off, z = o.z + o.rz * off;
          if (o.y - ground(x, z) < 4) continue;
          high++;
          const [i, j] = at(x, z), beside = [-1, 0, 1];
          if (!beside.some(a => beside.some(b => cells.has([i + a, j + b].join())))) {
            out.push(r.id + ': no ' + e.k + ' at ' + Math.round(s) + ' m'); break;
          }
        }
        if (high) out.push('seen:' + r.id);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_only_a_route_with_a_lane_split_off_carries_lanes(page: Page, live_server):
    # Granfondo's narrower stretches are roads of their own: it carried an empty set of lanes, drew an empty lane
    # ribbon and counted as checked by the lanes' tests (review, 2026-12-04)
    _trainer_in_its_menu(page, live_server)
    carried = page.evaluate(
        "() => ROUTES.filter(r => r.narrow).map(r => [r.id, !!buildTrack(r).lane, r.narrow.some(n => n[3] === 1)])"
    )
    assert carried and all(lanes == one_lane for _, lanes, one_lane in carried), carried
    assert any(lanes for _, lanes, _ in carried), carried


@pytest.mark.django_db(transaction=True)
def test_a_lane_split_off_is_marked_as_the_half_of_the_road_it_leaves(page: Page, live_server):
    # drawn as a one-lane road, its wheel band and edge line stood elsewhere than the half of the road it leaves: the
    # markings broke off and stepped at each of Medeu's ten lane ends (review, 2026-12-04). On its left, an edge line
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
          const lane = laneTexture().image, road = roadTexture(2, false).image, w = lane.width, h = lane.height;
          const a = lane.getContext('2d').getImageData(8, 0, w - 8, h).data;
          const b = road.getContext('2d').getImageData(w + 8, 0, w - 8, h).data;
          return { same: a.length === b.length && a.every((v, i) => v === b[i]),
                   left: [...lane.getContext('2d').getImageData(5, 10, 1, 1).data.slice(0, 3)] };
        }"""
    )
    assert seen == {"same": True, "left": [233, 233, 226]}, seen


@pytest.mark.django_db(transaction=True)
def test_a_turn_on_the_road_lies_on_the_road_going_on_past_it(page: Page, live_server):
    # Kyrbaltabay's road going on past its start ran 2.8 m off the route's line, as OpenStreetMap's way does there, and
    # the turn laid on the route's road stuck out of it, the route's own road drawn in pieces round it (the maintainer,
    # 2026-12-04): the road going on begins on the route's middle, straight under the whole turn. No point of a turn
    # off it between two that lie on it
    faults = _faults(
        page,
        live_server,
        """
        const onward = (r.roads || []).filter(x => x.onward && !x.ahead);
        if (!onward.length) return;
        out.push('seen:' + r.id);
        // and the road as it runs, within half of it of its way: straightened along the route under a turn laid along
        // its bends, Medeu's serpentine left its way by 26 m (review, 2026-12-04)
        for (const x of onward) {
          const way = along(x.pts.map(p => xzOf(T, p)), 4), q = onwardUnder(T, W, x).q;
          const off = Math.max(...q.map((p, i) => Math.hypot(p.x - way[i].x, p.z - way[i].z)));
          if (off > W / 2) out.push(r.id + ': a road going on ' + Math.round(off) + ' m off its way');
        }
        const cov = onwardCover(T, onward, W), near = (i, d) => [1, 2, 3, 4].some(k => cov[i + d * k]);
        for (let i = 0; i < T.N; i++) {
          if (!cov[i] && near(i, -1) && near(i, 1)) {
            out.push(r.id + ': its turn off the road at ' + Math.round(T.D[i]) + ' m');
            return;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_meeting_the_route_is_not_hidden_under_its_bank(page: Page, live_server):
    # the bank's shelf at the shoulder's height hid the first metres of every road meeting Medeu below its start: a gap
    # in its shoulders with no road in it (the maintainer, 2026-12-04). Each road ending at the route, seen from above
    # 1.5 and 3 m past the route's edge at its mouth: the road, not the bank; and the route's shoulder 12 m either side
    # of it, where one is drawn, on its shelf -- the shelf left out under it hung it 1-1.5 m over the bank (review,
    # 2026-12-04)
    faults = _faults(
        page,
        live_server,
        """
        const fills = kids.filter(m => m.name === 'fills'), roads = kids.filter(m => m.name === 'roads');
        if (!fills.length || !roads.length) return;
        out.push('seen:' + r.id);
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), o = {};
        const byOnward = alongOnward(T, (r.roads || []).filter(x => x.onward));
        const sides = kids.filter(m => m.name === 'shoulders'), room = roomBeside(T, W);
        const most = ['gorge', 'steppe', 'racetrack'].includes(r.scenery) ? 2.5 : 5;
        let all = 0, hid = 0, hung = 0;
        // the route's shoulder at sample i on the side of (x, z): over its bank more than 0.4 m under it, its shelf
        // left out (where the land itself lies under a shoulder, as by a dip in it, no bank was drawn before either)
        const hangs = (i, x, z) => {
          sampleAt(T, T.D[i], o);
          const k = (x - o.x) * o.rx + (z - o.z) * o.rz > 0 ? 1 : 0, side = k ? 1 : -1;
          const shelf = clamp(room[k][i] / 2, 0, most), edge = edgeOn(T, k, i);
          return [.3, .6, .9].some(f => {
            const e = edge + shelf * f;
            ray.set(new THREE.Vector3(o.x + o.rx * e * side, o.y + 30, o.z + o.rz * e * side), down);
            const hits = ray.intersectObjects([...sides, ...fills, ...roads]);
            if (!hits.length || hits[0].object.name !== 'shoulders') return false;
            const under = hits.find(h => h.object.name !== 'shoulders');
            return !!under && hits[0].point.y - under.point.y > .4;
          });
        };
        for (const x of T.roadsDrawn.filter(x => !x.onward && !byOnward(x))) { // none of a track left out (offSteep)
          const q = along(x.pts.map(p => xzOf(T, p)), 1);
          for (const line of [q, [...q].reverse()]) {
            if (routeNearest(T, line[0].x, line[0].z).d > W / 2 + 1) continue; // not ending on the route
            for (const past of [1.5, 3]) {
              // at its mouth: a street running on beside the route keeps the shelf under it (mouthsOf)
              const k = line.findIndex(p => routeGap(T, p.x, p.z) >= W / 2 + past), p = line[k];
              if (k < 0 || k > MOUTH_ALONG_M || routeGap(T, p.x, p.z) > W / 2 + past + 1) continue;
              all++;
              ray.set(new THREE.Vector3(p.x, routeNearest(T, p.x, p.z).y + 30, p.z), down);
              const hit = ray.intersectObjects([...fills, ...roads])[0];
              if (hit && hit.object.name === 'fills') hid++;
              if (past === 1.5) {
                const i = sampleOf(T, routeNearest(T, p.x, p.z).s);
                for (let j = Math.max(0, i - 3); j <= Math.min(T.N - 1, i + 3); j++) if (hangs(j, p.x, p.z)) hung++;
              }
            }
          }
        }
        // one in fifty at most: a narrow road meeting the route at a slant between two of its samples, 4 m apart, can
        // pass under the bank's slope from the one to the next (one of Old Town's; on main, 157 of the Central loop's
        // 163)
        if (hid > all / 50) out.push(r.id + ': a road meeting it under its bank, ' + hid + ' of ' + all + ' places');
        if (hung) out.push(r.id + ': its shoulder over no shelf by a road meeting it, ' + hung + ' samples');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rider_round_a_turn_on_the_road_rides_on_its_road(page: Page, live_server):
    # the road going on past a turn is the road ridden round it, the route's own giving way to it: eased from where it
    # began, it climbed off the turn laid level, and the rider rode up to 24 cm under its asphalt round Medeu's turn at
    # the bottom, 12 cm round the Cosmostation's; round Medeu's at the top, beside its lanes, the lanes' line eased into
    # the turn's put the rider on its shoulder (review, 2026-12-04). Every metre round each turn, the rider in their
    # lane on its asphalt, within 4 cm of it
    faults = _faults(
        page,
        live_server,
        """
        const onward = (r.roads || []).filter(x => x.onward);
        if (!onward.length) return;
        out.push('seen:' + r.id);
        const cov = onwardCover(T, onward, W), ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        const names = ['road', 'onward', 'turning circle', 'shoulders', 'onward shoulders'];
        const road = kids.filter(m => names.includes(m.name)), asphalt = names.slice(0, 3);
        for (let i = 0; i < T.N; i++) {
          if (!cov[i]) continue;
          for (let s = T.D[i] - 2; s < T.D[i] + 2; s++) {
            const o = riderPos({ lane: keepLane(W) }, {}, ((s % T.L) + T.L) % T.L);
            ray.set(new THREE.Vector3(o.px, o.py + 20, o.pz), down);
            const hit = ray.intersectObjects(road)[0];
            if (!hit || !asphalt.includes(hit.object.name) || Math.abs(o.py - hit.point.y) > .04) {
              const off = hit ? Math.round((o.py - hit.point.y) * 100) + ' cm off ' + hit.object.name : 'off the road';
              out.push(r.id + ': the rider ' + off + ' at ' + Math.round(s) + ' m');
              return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_bank_closes_the_road_s_edge_beside_a_street_s_mouth_too(page: Page, live_server):
    """Where a street lies centimetres under the road's very edge and no pavement is drawn, the bank ended at that edge:
    the land stood open a metre under it by the big Granfondo ring's 9070 m (review, 2027-01-03)."""
    _trainer_in_its_menu(page, live_server)
    drops = page.evaluate(
        """async () => {
          const r = ROUTES.find(r => r.id === 'granfondo-big'); await surroundingsOf(r);
          const { T } = buildWorld(r), o = {}, out = [];
          const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
          scenery.updateMatrixWorld(true);
          const ground = ['fills', 'roads', 'road', 'shoulders', 'land', 'land near', 'side banks'];
          const all = scenery.children.filter(m => m.isMesh && ground.includes(m.name));
          for (let i = sampleOf(T, 9070) - 1; i <= sampleOf(T, 9070) + 1; i++) for (const past of [.1, .3]) {
            sampleAt(T, T.D[i], o);
            const d = -edgeOn(T, 0, i) - past;
            ray.set(new THREE.Vector3(o.x + o.rx * d, o.y + 15, o.z + o.rz * d), down);
            out.push([Math.round(T.D[i]), past, +(o.y - ray.intersectObjects(all)[0].point.y).toFixed(2)]);
          }
          return out;
        }"""
    )
    assert all(drop < 0.5 for *_, drop in drops), drops


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_past_a_turn_has_the_shoulders_of_the_route_s_road(page: Page, live_server):
    # the route's shoulders and banks ended square at a turn on the road, and the road going on lay bare beside the
    # land: Medeu's start stood on a pedestal (the maintainer, 2026-12-04). Over its first 200 m, every 8 m, a shoulder
    # either side but where another road meets it, as the route's own road has (nine of Dostyk's 56 points), where the
    # route's own road is drawn (Granfondo's frontage road beside Al-Farabi going on) or on its deck over a road under
    # it, a parapet there; by another road going on, wherever the strip between the two is wider than half a metre
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const side = kids.filter(m => ['onward shoulders', 'shoulders', 'median'].includes(m.name));
        const ray = new THREE.Raycaster(), onward = (r.roads || []).filter(x => x.onward);
        const byOnward = alongOnward(T, onward);
        const other = roadsNear(T, (r.roads || []).filter(x => !x.onward && !byOnward(x)));
        const down = new THREE.Vector3(0, -1, 0), most = ['gorge', 'steppe', 'racetrack'].includes(r.scenery) ? 2.5 : 5;
        for (const l of T.onwardLines) {
          let all = 0, bare = 0;
          const by = roadsNear(T, T.onwardLines.filter(m => m !== l).map(m => ({ w: m.r.w, q: m.q })));
          for (let i = 1; i + 1 < l.q.length && l.cum[i] < 200; i += 2) {
            if (l.cut[i] || l.deck[i]) continue;
            const a = l.q[i - 1], b = l.q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
            const rx = -(b.z - a.z) / L, rz = (b.x - a.x) / L;
            for (const k of [-1, 1]) {
              const at = d => [l.q[i].x + rx * k * (l.r.w / 2 + d), l.q[i].z + rz * k * (l.r.w / 2 + d)];
              if (by(...at(.5), 0)) continue; // another road going on within half a metre: no room for one
              // another road meeting it, or the route's own road where that is drawn
              const met = d => {
                const [x, z] = at(d), n = routeNearest(T, x, z);
                return other(x, z, 0) || (n.d < W / 2 && T.onwardOn[sampleOf(T, n.s)] !== ON_ONWARD);
              };
              if (met(.2) || met(most / 2)) continue;
              const [x, z] = at(.2); // its shoulder at the asphalt's edge
              all++;
              ray.set(new THREE.Vector3(x, l.ys[i] + 5, z), down);
              if (!ray.intersectObjects(side).length) bare++;
            }
          }
          if (bare > all / 10) out.push(r.id + ': no shoulder at ' + bare + ' of ' + all + ' points going on');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_past_a_turn_climbs_and_falls_as_a_road_does(page: Page, live_server):
    # eased from the route's height to the land, the serpentine past Medeu's top climbed 29% and Dostyk going on past
    # its bottom fell 18% (review, 2026-12-04): never steeper than ONWARD_GRADE, but down its own cutting
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        for (const l of T.onwardLines) for (let i = 1; i < l.q.length; i++) {
          if (l.cut[i] || l.cut[i - 1] || l.floor[i] <= l.ys[i]) continue;
          const grade = Math.abs(l.ys[i] - l.ys[i - 1]) / (l.cum[i] - l.cum[i - 1]);
          if (grade > ONWARD_GRADE + 1e-6) {
            out.push(r.id + ': a road going on ' + Math.round(grade * 100) + '% at ' + Math.round(l.cum[i]) + ' m');
            break;
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_past_a_turn_lays_its_shoulder_over_no_other_one(page: Page, live_server):
    # Granfondo's two carriageways of Al-Farabi going on, 3 m apart, each had its 5 m shoulder laid over the other's
    # lane, its edge line hidden (review, 2026-12-04). Over the first 400 m of each, every 4 m, its middle and a third
    # of its width either side: its own asphalt on top, not another's shoulder
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || T.onwardLines.length < 2) return;
        out.push('seen:' + r.id);
        const top = kids.filter(m => m.name === 'onward' || m.name === 'onward shoulders');
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        for (const l of T.onwardLines) for (let i = 1; i + 1 < l.q.length && l.cum[i] < 400; i++) {
          const a = l.q[i - 1], b = l.q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
          for (const off of [-l.r.w / 3, 0, l.r.w / 3]) {
            const x = l.q[i].x - (b.z - a.z) / L * off, z = l.q[i].z + (b.x - a.x) / L * off;
            ray.set(new THREE.Vector3(x, l.ys[i] + 30, z), down);
            const hit = ray.intersectObjects(top)[0];
            if (hit && hit.object.name === 'onward shoulders') {
              out.push(r.id + ': a shoulder over a road going on, ' + Math.round(l.cum[i]) + ' m along it');
              return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_lawn_by_the_road_begins_where_the_one_before_it_ends(page: Page, live_server):
    # one ended at a point of the track and the next begun at the point after it left 2 to 5 m of bare land between two
    # lawns raised over the road, a trench with upright ends (Granfondo's big lap by a footbridge; review, 2026-12-28).
    # But where a road comes in between
    faults = _faults(
        page,
        live_server,
        """
        const lawns = (r.edges || []).filter(e => e.k === 'path' && e.lawn), o = {};
        const roads = roadsNear(T, r.roads || []), end = e => e.off + e.w;
        if (lawns.length) out.push('seen:' + r.id);
        for (const a of lawns) for (const b of lawns) {
          const s0 = routeAt(T, a.to), s1 = routeAt(T, b.from);
          if (a.side !== b.side || s1 - s0 < .1 || s1 - s0 > 6) continue;
          if (Math.max(a.off, b.off) >= Math.min(end(a), end(b))) continue;
          sampleAt(T, (s0 + s1) / 2, o);
          if ([4, 7, 10, 13].some(d => roads(o.x + o.rx * d * a.side, o.z + o.rz * d * a.side, 1))) continue;
          out.push(`${r.id}: ${(s1 - s0).toFixed(1)} m between two lawns at ${s0 | 0}`);
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_bank_lies_over_a_road_going_on_past_a_turn(page: Page, live_server):
    # where two of them cross, the bank of one lay at the other's asphalt, a line of grass through it across the
    # crossroads (the Industrial Zone's 8th Line, 2026-12-27). Every half metre of the first 300 of each, five places
    # across it: its asphalt on top, a bank 5 cm under it at the least -- nearer, it shows through from afar. Nor a wall
    # of a street sunk under it: it stood 0.6 m high across Al-Farabi ahead of the Central loop (review, 2026-12-28)
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const surfaces = name => kids.filter(m => m.name === name)
          .map(m => surfaceOf(m.geometry.attributes.position.array, m.geometry.index.array));
        const banks = ['fills', 'cuttings'].flatMap(surfaces), roads = surfaces('onward');
        const top = (all, x, z) => Math.max(-Infinity, ...all.map(f => f(x, z) ?? -Infinity));
        for (const l of T.onwardLines) {
          const under = new Set();
          for (let s = 1, i = 0; s < Math.min(300, l.cum[l.cum.length - 1]); s += .5) {
            while (i + 2 < l.q.length && l.cum[i + 1] <= s) i++;
            const a = l.q[i], b = l.q[i + 1], L = l.cum[i + 1] - l.cum[i], f = (s - l.cum[i]) / L;
            const dx = (b.x - a.x) / L, dz = (b.z - a.z) / L;
            for (const part of [-.4, -.2, 0, .2, .4]) {
              const off = part * l.r.w, x = a.x + dx * L * f - dz * off, z = a.z + dz * L * f + dx * off;
              const road = top(roads, x, z);
              if (road > -Infinity && top(banks, x, z) > road - .05) under.add(s);
            }
          }
          if (under.size) out.push(`${r.id}: a bank or a wall over a road going on, at ${[...under].join()} m of it`);
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_past_a_turn_has_no_gap_between_its_edge_and_its_bank(page: Page, live_server):
    # where its shoulder was left out, for a road meeting it or another road going on, its bank still began a shoulder
    # out, and a dark gap showed between it and the asphalt (review, 2026-12-04). Over the first 400 m, a quarter of a
    # metre past either edge: its shoulder, its bank or a road, not the land under the road; one in fifty at most. Not
    # on its deck over a road under it, a parapet there. Nor does its bank come out onto the route's asphalt, along it
    # (the Eastern Bypass's median, Shirokaya Shchel at 4.64 km) or by its upright end (Granfondo at 1.85 km; review,
    # 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const names = ['onward shoulders', 'fills', 'roads', 'road', 'onward', 'land'];
        const look = kids.filter(m => names.includes(m.name));
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        for (const l of T.onwardLines) {
          let all = 0, gap = 0;
          for (let i = 1; i + 1 < l.q.length && l.cum[i] < 400; i++) {
            if (l.cut[i] || l.deck[i]) continue;
            const a = l.q[i - 1], b = l.q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
            for (const k of [-1, 1]) {
              const off = k * (l.r.w / 2 + .25);
              const x = l.q[i].x - (b.z - a.z) / L * off, z = l.q[i].z + (b.x - a.x) / L * off;
              ray.set(new THREE.Vector3(x, l.ys[i] + 30, z), down);
              const hit = ray.intersectObjects(look)[0];
              all++;
              if (!hit || (hit.object.name === 'land' && hit.point.y < l.ys[i] - .3)) gap++;
            }
          }
          if (gap > all / 50) out.push(r.id + ': a gap beside a road going on at ' + gap + ' of ' + all + ' points');
        }
        const tops = name => kids.filter(m => m.name === name).map(m => m.geometry)
          .map(g => surfaceOf(g.attributes.position.array, g.index.array));
        const roads = tops('road'), [bank] = tops('fills'), covered = [], o = {};
        const highest = (x, z) => Math.max(...roads.map(top => top(x, z) ?? -1e9));
        const road = (x, z) => highest(x, z) > -1e9 ? highest(x, z) : null;
        const near = T.onwardLines.flatMap(l => l.q).filter(p => routeGap(T, p.x, p.z) < 40);
        for (const s of new Set(near.map(p => Math.round(routeNearest(T, p.x, p.z).s)))) {
          const { lo, hi } = roadSpan(T, s);
          sampleAt(T, s, o);
          for (const off of [lo + .2, lo + .5, hi - .5, hi - .2]) {
            const x = o.x + o.rx * off, z = o.z + o.rz * off;
            if (road(x, z) != null && (bank(x, z) ?? -1e9) > road(x, z) + .01) { covered.push(s); break; }
          }
        }
        if (covered.length > 1) out.push(r.id + ': a bank on the asphalt at ' + covered.join() + ' m');
        const { attributes: { position: at }, index: { array: tri } } = kids.find(m => m.name === 'fills').geometry;
        const v = k => new THREE.Vector3().fromBufferAttribute(at, tri[k]), upright = new Set();
        const inside = [[.1, 0], [-.1, 0], [0, .1], [0, -.1]]; // a tenth of a metre in from the asphalt's edge at least
        for (let t = 0; t < tri.length; t += 3) {
          const [a, b, c] = [v(t), v(t + 1), v(t + 2)], face = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
          if (Math.abs(face.y) > .02 || !(routeGap(T, a.x, a.z) < 40)) continue;
          for (const [p, q] of [[a, b], [b, c], [c, a]]) {
            const over = along([p, q], .05)
              .find(m => inside.every(([x, z]) => m.y > (road(m.x + x, m.z + z) ?? 1e9) + .01));
            if (over) upright.add(Math.round(routeNearest(T, over.x, over.z).s));
          }
        }
        if (upright.size) out.push(r.id + ': a bank ends upright on the asphalt at ' + [...upright].join() + ' m');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_past_a_turn_has_no_hole_at_the_mouth_of_a_road_meeting_it(page: Page, live_server):
    # its shoulder ended square a point before the mouth, a slab in the air over the hole between it and the bank
    # running in to the asphalt (Medeu, Kyrbaltabay), and where it began past a mouth its bank stood open to the rider
    # coming up to it (Granfondo; audit, 2026-12-24). Every metre of it and the four before it, past either edge, but
    # over a road under it, on its deck: a parapet there
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const names = ['onward shoulders', 'shoulders', 'median', 'fills', 'roads', 'road', 'onward'];
        const ground = drawnLand(kids);
        const tops = kids.filter(m => names.includes(m.name))
          .map(m => surfaceOf(m.geometry.attributes.position.array, m.geometry.index.array));
        for (const l of T.onwardLines) {
          const holes = new Set();
          for (let s = -4, i = 0; s < Math.min(400, l.cum[l.cum.length - 1]); s++) {
            while (i + 2 < l.q.length && l.cum[i + 1] <= s) i++;
            if (l.cut[i] || l.cut[i + 1] || l.deck[i] || l.deck[i + 1]) continue;
            const a = l.q[i], b = l.q[i + 1], L = l.cum[i + 1] - l.cum[i], f = (s - l.cum[i]) / L;
            const y = l.ys[i] + (l.ys[i + 1] - l.ys[i]) * f, dx = (b.x - a.x) / L, dz = (b.z - a.z) / L;
            for (const side of [-1, 1]) for (const past of [.25, .75, 1.5]) {
              const off = side * (l.r.w / 2 + past), x = a.x + dx * L * f - dz * off, z = a.z + dz * L * f + dx * off;
              // the land bare, well under the road: no bank, shoulder or road over it there -- and under where a bank
              // from the asphalt's edge has come down to: past a narrow shoulder's bank that met the land it is bare
              const low = ground(x, z), street = T.levels.at(x, z);
              if (street != null && low > street - .3) continue; // a lower street's own, between two strips of it
              if (low < y - Math.max(.6, past / FILL_SLOPE) && !tops.some(top => top(x, z) > low)) holes.add(s);
            }
          }
          if (holes.size) out.push(r.id + ': a hole beside a road going on, at ' + [...holes].join() + ' m of it');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_street_comes_out_onto_a_road_going_on_with_no_pavement_or_bank_over_its_mouth(page: Page, live_server):
    # left on the land, 1.2 m under the avenue it comes out onto, a side street of the Central loop lay half under that
    # avenue's bank and pavement; so did ten by the Eastern Bypass (review, 2026-12-26). Every metre of its first 14
    # past the avenue's edge, within 60 m of the route; nor does its own asphalt lie over either road's
    faults = _faults(
        page,
        live_server,
        """
        const tops = names => {
          const all = kids.filter(m => names.includes(m.name))
            .map(m => surfaceOf(m.geometry.attributes.position.array, m.geometry.index.array));
          return (x, z) => Math.max(...all.map(f => f(x, z) ?? -Infinity));
        };
        if (!T.onwardLines.length) return;
        const over = tops(['onward shoulders', 'fills']), street = tops(['roads']), under = tops(['road', 'onward']);
        for (const x of (r.roads || []).filter(x => !x.onward)) {
          const q = along(x.pts.map(p => xzOf(T, p)), 1);
          for (const line of [q, [...q].reverse()]) for (const l of T.onwardLines) {
            const n = nearestOn(l.q, line[0].x, line[0].z), h = l.r.w / 2;
            if (!n || n.d > h + 3 || l.cut[n.j] || routeGap(T, line[0].x, line[0].z) > 60) continue;
            let hidden = 0, laid = 0;
            for (let k = 0; k < Math.min(line.length - 1, 14); k++) for (const side of [-.35, 0, .35]) {
              const a = line[k], b = line[k + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
              const px = a.x - (b.z - a.z) / L * x.w * side, pz = a.z + (b.x - a.x) / L * x.w * side;
              const y = street(px, pz), m = nearestOn(l.q, px, pz);
              if (y === -Infinity || !m) continue;
              if (m.d < h - .3 && y > under(px, pz)) laid++;
              if (m.d > h + .5 && m.d < h + 8 && inRoad(T, px, pz) < -.5 && over(px, pz) > y + .05) hidden++;
            }
            out.push('seen:' + r.id);
            const at = r.id + ': at ' + (routeNearest(T, line[0].x, line[0].z).s | 0) + ' m a street ';
            if (hidden > 2) out.push(at + 'lies under the bank of the road it comes out onto');
            if (laid) out.push(at + 'lies over the road it comes out onto');
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_road_runs_along_a_road_going_on_past_a_turn_beside_its_edge(page: Page, live_server):
    # the road going on past Kyrbaltabay's start, straightened under its turn, left its street's own OpenStreetMap piece
    # beside it for 50 m, 1-2.3 m out and 10 cm lower, its shoulder dropped for it (review, 2026-12-04). Over its first
    # 200 m, every 4 m, half a metre past either edge: another road there for 20 m at most, but one forking from it or
    # meeting it at a slant, two metres and more nearer its middle over that way (a slip road off Ryskulov, for 50 m)
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const roads = kids.filter(m => m.name === 'roads');
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        const drawnByIt = alongOnward(T, (r.roads || []).filter(x => x.onward));
        const streets = (r.roads || []).filter(x => !x.onward && !drawnByIt(x)).map(x => x.pts.map(p => xzOf(T, p)));
        const apart = (q, p) => Math.min(...q.slice(1).map((b, j) => segDist(p.x, p.z, q[j].x, q[j].z, b.x, b.z)));
        const beside = (...ends) => streets.some(q => {
          const [a, b] = ends.map(p => apart(q, p)); return Math.max(a, b) < 15 && Math.abs(a - b) < 2;
        });
        for (const l of T.onwardLines) for (const k of [-1, 1]) {
          let run = 0;
          for (let i = 2; i + 1 < l.q.length && l.cum[i] < 200; i++) {
            if (l.cut[i]) { run = 0; continue; }
            const a = l.q[i - 1], b = l.q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, off = k * (l.r.w / 2 + .5);
            const x = l.q[i].x - (b.z - a.z) / L * off, z = l.q[i].z + (b.x - a.x) / L * off;
            ray.set(new THREE.Vector3(x, l.ys[i] + 30, z), down);
            run = ray.intersectObjects(roads).length ? run + 1 : 0;
            if (run > 5 && beside(l.q[i - 5], l.q[i])) {
              out.push(r.id + ': a road along one going on, at ' + Math.round(l.cum[i]) + ' m'); break;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_land_lies_over_a_road_going_on_past_a_turn(page: Page, live_server):
    # the road going on past Medeu's top turn climbs the serpentine: its height easing away from the route's, the
    # hillside ran over it, and the road went into the hill (the maintainer, 2026-12-04). Over its first 300 m, its
    # middle and both sides seen from above every 4 m: the road, not the land
    faults = _faults(
        page,
        live_server,
        """
        if (!T.onwardLines || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const land = kids.filter(m => m.name === 'land'), road = kids.filter(m => m.name === 'onward');
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        for (const l of T.onwardLines) for (let i = 1; i + 1 < l.q.length && l.cum[i] < 300; i++) {
          if (l.cut[i]) continue;
          const a = l.q[i - 1], b = l.q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
          const rx = -(b.z - a.z) / L, rz = (b.x - a.x) / L;
          for (const off of [-l.r.w / 2 + .3, 0, l.r.w / 2 - .3]) {
            ray.set(new THREE.Vector3(l.q[i].x + rx * off, l.ys[i] + 50, l.q[i].z + rz * off), down);
            const hit = ray.intersectObjects([...land, ...road])[0];
            if (hit && hit.object.name === 'land') {
              out.push(r.id + ': land over a road going on, ' + Math.round(l.cum[i]) + ' m along it');
              return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_lane_split_off_keeps_its_outer_shoulder_over_the_road_ridden_again(page: Page, live_server):
    # over the road the earlier way drew whole, the later lane's outer shoulder went with the road ridden again, and the
    # earlier way's road stops at its middle there: grass at the asphalt's edge for 10-30 m at each of Medeu's forks
    # (review, 2026-12-04). Half a metre past the later lane's outer edge, between its samples, a shoulder
    faults = _faults(
        page,
        live_server,
        """
        if (!T.lane) return;
        const side = kids.filter(m => ['shoulders', 'roads'].includes(m.name)), ray = new THREE.Raycaster();
        const down = new THREE.Vector3(0, -1, 0), o = {};
        let all = 0, bare = [];
        for (let i = 0; i + 1 < T.N; i++) {
          if (!T.lane[i] || !T.lane[i + 1] || !T.again[i] || !T.again[i + 1]) continue;
          const s = (T.D[i] + T.D[i + 1]) / 2, off = roadSpan(T, s).hi + .5;
          sampleAt(T, s, o); all++;
          ray.set(new THREE.Vector3(o.x + o.rx * off, o.y + 5, o.z + o.rz * off), down);
          if (!ray.intersectObjects(side).length) bare.push(Math.round(s));
        }
        if (all) out.push('seen:' + r.id);
        // a road or a yard meeting the lane takes its shoulder there, as anywhere: its own asphalt lies there, or ends
        if (bare.length > all / 5) {
          out.push(r.id + ': no shoulder at ' + bare.length + ' of ' + all + ': ' + bare.slice(0, 8));
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rider_s_line_runs_on_smoothly_where_the_road_parts_into_lanes(page: Page, live_server):
    # the road's lane was read off the sample nearest by an even spacing the samples do not have -- up a slope they lie
    # evenly along the curve -- up to 1.5 samples off on Medeu: its rider jumped 22 cm sideways within 10 cm where a
    # lane parts (review, 2026-12-04). Every 10 cm along each route with lanes, under 6 cm sideways: a lane leaving the
    # route's line as two carriageways part fast drifts 3 cm
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const T = buildTrack(r);
          if (!T.lane || !T.lane.includes(1) || !T.line) return [];
          world = { T };
          const keep = keepLane(r.width), o = {}, out = ['seen:' + r.id];
          let prev = null;
          for (let s = 0; s < T.L; s += .1) {
            sampleAt(T, s, o);
            const lat = laneOf({ lane: keep, s }, o, s);
            if (prev != null && Math.abs(lat - prev) > .06)
              out.push(r.id + ': ' + Math.abs(lat - prev).toFixed(2) + ' m sideways at ' + s.toFixed(1) + ' m');
            prev = lat;
          }
          return out;
        })"""
    )
    assert any(line.startswith("seen:") for line in found), "no route has a lane split off"
    faults = [line for line in found if not line.startswith("seen:")]
    assert not faults, faults[:12]


@pytest.mark.django_db(transaction=True)
def test_a_rider_turns_into_a_lane_no_sharper_than_the_road_turns(page: Page, live_server):
    # where Medeu's island parts its road the route's line turned 40 degrees in 5 m, and its rider, moving from the
    # road's right lane to their own as it did, turned 52 degrees a metre where the road turned 14 (review,
    # 2026-12-04). Within 60 m of a lane split off, the rider's way turns at most 4 degrees a metre more than the road's
    # -- but round a turn on the road there (T.held), whose line is its own, as every turn on the road keeps it
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const T = buildTrack(r);
          if (!T.lane || !T.lane.includes(1) || !T.line) return [];
          world = { T };
          const keep = keepLane(r.width), out = ['seen:' + r.id], near = new Uint8Array(T.N);
          for (let i = 0; i < T.N; i++) {
            if (T.lane[i]) for (let j = Math.max(0, i - 15); j <= Math.min(T.N - 1, i + 15); j++) near[j] = 1;
          }
          const rider = s => {
            const o = sampleAt(T, s, {}), l = laneOf({ lane: keep, s }, o, s);
            return [o.x + o.rx * l, o.z + o.rz * l];
          };
          const road = s => { const o = sampleAt(T, s, {}); return [o.x, o.z]; };
          const rate = (f, s) => {
            const h = x => { const a = f(x - .25), c = f(x + .25); return Math.atan2(c[1] - a[1], c[0] - a[0]); };
            let d = Math.abs(h(s + .25) - h(s - .25)); if (d > Math.PI) d = 2 * Math.PI - d;
            return d * 180 / Math.PI / .5;
          };
          let worst = 0, at = 0;
          for (let s = 1; s < T.L - 1; s += .5) {
            const b = sampleBetween(T, s);
            if (!near[b.lo] || T.held[b.lo] || T.held[b.hi]) continue;
            const more = rate(rider, s) - rate(road, s);
            if (more > worst) { worst = more; at = s; }
          }
          if (worst > 4) out.push(r.id + ': ' + worst.toFixed(1) + ' deg/m over the road at ' + Math.round(at) + ' m');
          return out;
        })"""
    )
    assert any(line.startswith("seen:") for line in found), "no route has a lane split off"
    faults = [line for line in found if not line.startswith("seen:")]
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_barrier_stands_beside_a_lane_split_off_onto_its_own_carriageway(page: Page, live_server):
    # Medeu's carriageways, one lane each way (the maintainer, 2026-12-04): concrete barriers stood on the grass
    # between them, round the island at the rink like blocks in the middle of the road. None by such a lane
    faults = _faults(
        page,
        live_server,
        """
        if (!T.lane) return;
        out.push('seen:' + r.id);
        const median = kids.find(m => m.name === 'median'), v = new THREE.Vector3();
        const pos = median ? median.geometry.attributes.position : { count: 0 };
        for (let i = 0; i < pos.count; i++) {
          v.fromBufferAttribute(pos, i);
          const s = routeNearest(T, v.x, v.z).s;
          if (T.lane[sampleOf(T, s)]) { out.push(r.id + ': a barrier by its lane at ' + Math.round(s) + ' m'); return; }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_parting_into_a_lane_each_way_leaves_no_gap_and_no_step(page: Page, live_server):
    # (the maintainer, 2026-12-04) where Medeu's road parts into its carriageways, one lane each way, it narrowed on a
    # curve into crooked pieces, its markings sticking out, and the two lanes stood up to a metre apart in height. Each
    # is a lane of the road: across it, over the last 5.5 m of its whole width and the first 2.5 m of its lanes, asphalt
    # every half metre, with no step between two of its points side by side; and where the two lanes run side by
    # side, one height either side of the line between them
    faults = _faults(
        page,
        live_server,
        """
        if (!T.lane) return;
        const road = kids.filter(m => m.name === 'road' || m.name === 'onward'), ray = new THREE.Raycaster();
        const down = new THREE.Vector3(0, -1, 0), o = {};
        const top = (x, z, y) => {
          ray.set(new THREE.Vector3(x, y + 5, z), down);
          const h = ray.intersectObjects(road)[0];
          return h ? h.point.y : null;
        };
        for (let a = 1; a + 1 < T.N; a++) {
          if (T.lane[a] || T.again[a] || !(T.lane[a - 1] || T.lane[a + 1])) continue;
          out.push('seen:' + r.id);
          const dir = T.lane[a + 1] ? 1 : -1; // toward its lanes
          // half a metre off its samples: a ray straight down the seam between two of its quads finds neither
          for (let along = -5.5; along <= 2.5; along++) {
            const ys = [], where = along + ' m from where it parts at ' + Math.round(T.D[a]) + ' m';
            sampleAt(T, T.D[a] + along * dir, o);
            // half a metre in from each edge: a lane turning onto the road cuts its outer corner by a few tens of
            // centimetres between its samples 4 m apart
            for (let off = -(W / 2 - .5); off <= W / 2 - .5 + 1e-6; off += .5) {
              const y = top(o.x + o.rx * off, o.z + o.rz * off, o.y);
              if (y == null) { out.push(r.id + ': no road ' + off.toFixed(1) + ' m from its middle, ' + where); break; }
              ys.push(y);
            }
            // a lane at an angle up a slope leans across the line measured; a step is between two points side by side
            const step = Math.max(0, ...ys.slice(1).map((y, k) => Math.abs(y - ys[k])));
            if (step > .03) out.push(r.id + ': a step of ' + step.toFixed(2) + ' m across it, ' + where);
          }
        }
        // side by side -- its inner edge within a quarter lane of its line, the other way's line within 3 m: at the
        // island's tip, where the two part at an angle, the land shows a metre or two before that -- either side of a
        // lane's inner edge
        for (let i = 0; i < T.N; i += 2) {
          if (!T.lane[i] || T.mid[i] < T.laneW[i] / 4) continue;
          sampleAt(T, T.D[i], o);
          const edge = T.mid[i] - T.half[i], at = d => [o.x + o.rx * (edge + d), o.z + o.rz * (edge + d)];
          const own = top(...at(.3), o.y), theirs = top(...at(-.3), o.y);
          const at2 = ' at ' + Math.round(T.D[i]) + ' m';
          if (own == null || theirs == null) out.push(r.id + ': no road beside the inner edge of its lane' + at2);
          const apart = own == null || theirs == null ? 0 : Math.abs(own - theirs);
          if (apart > .05) out.push(r.id + ': its lanes apart in height by ' + apart.toFixed(2) + at2);
        }
        """,
    )
    assert not faults, faults[:12]


@pytest.mark.django_db(transaction=True)
def test_no_river_s_edge_hangs_over_its_land(page: Page, live_server):
    # a gorge's river ran along its bed, and where a bank lay lower than the bed beside it, its water's edge hung in the
    # air with its dark underside to be seen; 6 m between its points, the land dipped between two by up to 1.5 m (the
    # maintainer, 2026-12-03, at Medeu). Every point of its edges, and half way to the next, on the land
    faults = _faults(
        page,
        live_server,
        """
        const water = kids.find(m => m.name === 'water' && m.userData.streams), ground = drawnLand(kids);
        if (!water || !(r.water || []).some(w => w.pts)) return;
        out.push('seen:' + r.id);
        const pos = water.geometry.attributes.position, a = new THREE.Vector3(), b = new THREE.Vector3();
        let worst = 0, at = null;
        // a river's band runs left, middle, right, left: each point of an edge, and half way to the next on that edge
        for (let i = 0; i < pos.count; i++) {
          a.fromBufferAttribute(pos, i);
          const pts = [a.clone()];
          if (i + 3 < pos.count && a.distanceTo(b.fromBufferAttribute(pos, i + 3)) < 2.5)
            pts.push(a.clone().add(b).multiplyScalar(.5));
          for (const q of pts) {
            const gap = q.y - ground(q.x, q.z);
            if (gap > worst) { worst = gap; at = q; }
          }
        }
        const where = worst > .5 ? Math.round(routeNearest(T, at.x, at.z).s) : null;
        if (where != null) out.push(r.id + ': water ' + worst.toFixed(1) + ' m over its land at ' + where + ' m');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_faces_of_a_wall_and_of_a_bank_are_turned_out_and_a_wall_is_closed_at_its_ends(page: Page, live_server):
    # the app sets a shadow off along a face: a face turned in shaded itself, and stripes ran over every parapet and
    # cutting on high; and a parapet open at its end showed the inside of its far side to a rider coming up to it
    # (audit, 2026-12-24)
    faults = _faults(
        page,
        live_server,
        """
        const P = [], I = [], at = (Q, k) => new THREE.Vector3(Q[3 * k], Q[3 * k + 1], Q[3 * k + 2]);
        const normal = (Q, J, t) => {
          const [a, b, c] = [0, 1, 2].map(k => at(Q, J[t + k]));
          return { n: b.clone().sub(a).cross(c.clone().sub(a)), mid: a.add(b).add(c).multiplyScalar(1 / 3) };
        };
        wallOf(P, I, [{ x: 1, z: 2, y0: 10, y1: 11 }, { x: 7, z: 5, y0: 10, y1: 11 }], .3);
        const middle = new THREE.Vector3(4, 10.5, 3.5), edges = new Map();
        for (let t = 0; t < I.length; t += 3) {
          const { n, mid } = normal(P, I, t), key = k => at(P, I[t + k]).toArray().map(v => v.toFixed(4)).join();
          if (n.dot(mid.sub(middle)) <= 0) out.push('a wall face turned in: ' + t / 3);
          for (let e = 0; e < 3; e++) {
            const pair = [key(e), key((e + 1) % 3)].sort().join('|');
            edges.set(pair, (edges.get(pair) || 0) + 1);
          }
        }
        const open = [...edges].filter(([, n]) => n !== 2).map(([pair]) => pair);
        const grounded = pair => pair.split('|').every(q => q.split(',')[1] === '10.0000');
        if (!open.every(grounded)) out.push('a wall open at its end');
        const fills = kids.find(m => m.name === 'fills');
        if (!fills) return;
        out.push('seen:' + r.id);
        const Q = fills.geometry.attributes.position.array, J = fills.geometry.index.array;
        let down = 0;
        // one a metre long and under a centimetre wide is no face: three corners all but in a row
        for (let t = 0; t < J.length; t += 3) if (normal(Q, J, t).n.y < -.01) down++;
        if (down) out.push(r.id + ': ' + down + ' triangles of its banks face down');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_ramp_begins_at_its_bridge_s_corners_clear_of_the_route_s_road(page: Page, live_server):
    # laid square to its own road, which leaves the bridge at an angle, a ramp at Sokol stood with its wall a metre
    # inside the track's edge, a black gap between it and the bridge on its other side (audit, 2026-12-24)
    faults = _faults(
        page,
        live_server,
        """
        if (!(r.over || []).some(b => !b.foot)) return;
        const pos = kids.find(m => m.name === 'ramps').geometry.attributes.position;
        out.push('seen:' + r.id);
        let near = Infinity, at = 0;
        for (let i = 0; i < pos.count; i++) {
          const n = routeNearest(T, pos.getX(i), pos.getZ(i));
          if (n.d < near) { near = n.d; at = n.s; }
        }
        const inside = W / 2 - near;
        if (inside > 0) out.push(r.id + ': ' + inside.toFixed(2) + ' m inside the edge at ' + Math.round(at) + ' m');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_river_under_the_route_s_bridge_is_seen_beside_it(page: Page, live_server):
    # taken down 4.5 m under the bridge as a city's river is, a gorge's ran under the land kept for the road beside it:
    # the Cosmostation's and the Medeu road's bridges stood with their parapets in a meadow (audit, 2026-12-24). Of the
    # 45 m of the river on either side of a bridge, out to 40 m from the road, its water shows but for a step at its
    # channel's ends. Asked of the bridge's own points: of a road ridden there and back the nearest pass may be the way
    # back's, on no bridge by the map, and two stood in their meadow still (review). In a pipe under the road a stream
    # comes up to it on both sides -- the map leaves its piece in the pipe out, and the Cosmostation's ended in the
    # grass and began again across the road --, right up to its shoulder, not to a square end in the grass some metres
    # short of it, and no run of its water goes on under it (review, 2026-12-27). A gorge's comes down to its bridge
    # with no land across it: between its last point on the land and its channel's first, grass lay up to 2.4 m over it,
    # in wedges, by four of the Cosmostation's bridges, and on one side of it alone below that at 19.44 km (review,
    # 2026-12-27). And a river crosses the route's road nowhere on its level, only well under it: Ushkonyr's first came
    # up to both edges of the asphalt (the maintainer, 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        const water = kids.find(m => m.name === 'water' && m.userData.streams), ground = drawnLand(kids);
        if (!water) return;
        const wet = surfaceOf(water.geometry.attributes.position.array, water.geometry.index.array);
        const rivers = r.water.filter(w => w.pts).map(w => along(w.pts.map(q => xzOf(T, q)), 1));
        const km = p => (routeNearest(T, p.x, p.z).s / 1000).toFixed(2) + ' km';
        const between = (p, q) => along([p, q], 2), far = (p, q) => Math.hypot(q.x - p.x, q.z - p.z);
        wholeRivers(r.water).filter(w => w.pts).map(w => [w.w, xzOf(T, w.pts[0]), xzOf(T, w.pts[w.pts.length - 1])])
          .forEach(([wide, , p], i, all) => all.forEach(([w, q], j) => {
            if (i === j || w !== wide || far(p, q) > 40) return;
            const over = between(p, q);
            if (over.some(m => routeGap(T, m.x, m.z) < 1.5) && !over.some(m => underBridge(T, m.x, m.z)))
              out.push(r.id + ': a stream ends by the road at ' + km(p) + ' and begins again across it');
          }));
        water.userData.streams.forEach(({ pts }) => pts.forEach((p, i) => {
          if (i && Math.hypot(p.x - pts[i - 1].x, p.z - pts[i - 1].z) > 2 * WATER_STEP_M)
            out.push(r.id + ': water goes on under the road at ' + km(p));
        }));
        const piped = rivers.flat().filter(q => inRoad(T, q.x, q.z) > 0 && !underBridge(T, q.x, q.z));
        water.userData.streams.forEach(({ pts }) => [pts[0], pts[pts.length - 1]].forEach(p => {
          const short = T.half ? pastLanes(T, p.x, p.z, () => 0) : -inRoad(T, p.x, p.z); // the asphalt as drawn
          if (short > .7 && piped.some(q => far(p, q) < 8))
            out.push(r.id + ': a stream breaks off ' + short.toFixed(1) + ' m short of the road at ' + km(p));
        }));
        if (r.scenery === 'gorge') T.channels.forEach(c => [c.pts[0], c.pts[c.pts.length - 1]].forEach((p, last) => {
          const river = rivers.map(q => [q, q.findIndex(o => far(p, o) < 1)]).find(([, i]) => i >= 0);
          if (!river) return;
          const [q, i] = river, on = last ? 1 : -1, covers = [];
          for (let k = 1; k <= 20 && q[i + on * k] && q[i + on * (k + 1)]; k++) {
            const o = q[i + on * k], e = q[i + on * (k + 1)], wide = c.half / (far(o, e) || 1);
            for (const side of [-.6, .6]) {
              const x = o.x - (e.z - o.z) * wide * side, z = o.z + (e.x - o.x) * wide * side, top = wet(x, z);
              if (top != null && !overHole(T, x, z)) covers.push(ground(x, z) - top);
            }
          }
          const most = Math.max(...covers).toFixed(1);
          if (most > .6) out.push(r.id + ': ' + most + ' m of land over the river past its channel at ' + km(p));
        }));
        r.water.filter(w => w.pts && w.w >= 2).forEach(w => {
          const all = along(w.pts.map(q => xzOf(T, q)), 1), under = all.filter(q => inRoad(T, q.x, q.z) > 0);
          const by = all.filter(q => inRoad(T, q.x, q.z) < 0 && under.some(p => far(p, q) < 8));
          const high = by.map(q => [wet(q.x, q.z), routeNearest(T, q.x, q.z).y, q]).find(([y, road]) => y > road - 2);
          if (high) out.push(r.id + ': a river crosses the road on its level at ' + km(high[2]));
        });
        for (const [a, b] of bridgeSpans(T)) {
          const at = Math.round((a + b) / 2), deck = [];
          for (let s = a; s <= b; s += 1) deck.push(sampleAt(T, s, {}));
          for (const river of rivers) {
            const gap = q => Math.min(...deck.map(o => Math.hypot(o.x - q.x, o.z - q.z)));
            const mid = river.findIndex(q => Math.hypot(q.x - deck[0].x, q.z - deck[0].z) < 200 && gap(q) < 1);
            if (mid < 0) continue;
            out.push('seen:' + r.id);
            const over = river.slice(Math.max(0, mid - 45), mid + 46).map(q => {
              const d = routeGap(T, q.x, q.z), top = wet(q.x, q.z);
              if (d <= W / 2 + 2 || d >= 40 || top != null && overHole(T, q.x, q.z)) return 0;
              return top == null ? .1 : ground(q.x, q.z) - top;
            });
            const hid = over.filter(y => y > .02).length, most = Math.max(...over);
            if (hid > 30) out.push(r.id + ': ' + hid + ' m of the river under the land, bridge at ' + at + ' m');
            if (r.scenery === 'gorge' && most > .6)
              out.push(r.id + ': land lies ' + most.toFixed(1) + ' m over the river by the bridge at ' + at + ' m');
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_gorge_s_river_beside_the_road_is_seen_over_its_land(page: Page, live_server):
    # the land's cells are 40 m across: each cut to the lowest of the river in it, the river followed the cut land down
    # and lay under the next cell's grass, and the road's own cells were not cut at all -- of 8 km of rivers within 60 m
    # of the Cosmostation's road four fifths were not to be seen, of Medeu's two thirds (the maintainer's word on the
    # stream at 19.4 km, 2026-12-24). Of what lies off the road, a quarter at most
    faults = _faults(
        page,
        live_server,
        """
        if (r.scenery !== 'gorge') return;
        out.push('seen:' + r.id);
        const water = kids.find(m => m.name === 'water' && m.userData.streams), ground = drawnLand(kids);
        const wet = surfaceOf(water.geometry.attributes.position.array, water.geometry.index.array);
        let all = 0, hid = 0;
        r.water.filter(w => w.pts).forEach(w => along(w.pts.map(q => xzOf(T, q)), 2).forEach(q => {
          const d = routeGap(T, q.x, q.z);
          if (d < W / 2 + 2 || d > 60) return;
          const top = wet(q.x, q.z);
          all++;
          if (top == null || !overHole(T, q.x, q.z) && ground(q.x, q.z) - top > .02) hid++;
        }));
        if (hid > all / 4) out.push(r.id + ': ' + 2 * hid + ' of ' + 2 * all + ' m by the road under the land');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_gorge_s_river_comes_down_to_the_route_s_bridge_evenly(page: Page, live_server):
    # as deep under its land by the bridge as the road there asks, it ran level over 70 m of the Cosmostation's and then
    # 9 m down in 12: a wall of water stood in a frame before the bridge at 19.44 km, 5 m over the road, where the films
    # show the river foaming by the road's own height (2026-12-27). Over the 120 m above a bridge no water stands over a
    # line half as steep again as its mean fall there
    faults = _faults(
        page,
        live_server,
        """
        if (r.scenery !== 'gorge') return;
        T.rivers.forEach(river => {
          const cum = [0], far = (p, q) => Math.hypot(q.x - p.x, q.z - p.z);
          river.forEach((q, i) => i && cum.push(cum[i - 1] + far(river[i - 1], q)));
          const at = river.findIndex(q => routeGap(T, q.x, q.z) < W / 2 + 2 && underBridge(T, q.x, q.z));
          const top = cum.findIndex(c => cum[at] - c <= 120);
          if (at < 0 || cum[at] - cum[top] < 60) return;
          out.push('seen:' + r.id);
          const fall = 1.5 * (river[top].y - river[at].y) / (cum[at] - cum[top]);
          const line = i => river[at].y + fall * (cum[at] - cum[i]);
          const over = Math.max(...river.slice(top, at).map((q, i) => q.y - line(top + i))).toFixed(1);
          const km = (routeNearest(T, river[at].x, river[at].z).s / 1000).toFixed(2);
          if (over > 1) out.push(r.id + ': a wall of water, ' + over + ' m, by the bridge at ' + km + ' km');
        });
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_river_told_to_run_under_its_road_does_and_falls_as_evenly(page: Page, live_server):
    # by the map's heights, a point each 100 m, Medeu's stood level 5 m over its road and then fell 7 m in 20 (#802)
    faults = _faults(
        page,
        live_server,
        """
        T.rivers?.forEach((river, w) => {
          if (!w.below) return;
          out.push('seen:' + r.id);
          const beside = river.map(q => routeNearest(T, q.x, q.z));
          const over = Math.max(...river.map((q, i) => beside[i].d < 60 ? q.y - beside[i].y : -Infinity));
          if (over > .05 - w.below) out.push(`${r.id}: its river ${over.toFixed(1)} m over its road`);
          river.slice(5).forEach((q, i) => {
            const fall = river[i].y - q.y;
            if (beside[i + 5].d < 60 && fall > STEEPEST * 30)
              out.push(`${r.id}: its river falls ${fall.toFixed(1)} m in 30 at ${Math.round(beside[i].s)} m`);
          });
        });
        """.replace("STEEPEST", "0.2"),
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_river_in_pieces_on_the_map_runs_as_one(page: Page, live_server):
    # the map cuts Granfondo's Big Almatinka in two at Al-Farabi's bridge, and draws its bed as an outline a kilometre
    # long: the piece under the bridge ran 3 m under the road, the one before it and the flat sheet of the outline level
    # with the bank, a step in the water; the walls of one arm stood across the other's mouth (audit, 2026-12-24)
    faults = _faults(
        page,
        live_server,
        """
        if (r.scenery === 'gorge' || !(T.channels || []).length) return;
        out.push('seen:' + r.id);
        const water = kids.find(m => m.name === 'water');
        const wet = surfaceOf(water.geometry.attributes.position.array, water.geometry.index.array);
        const ways = r.water.filter(w => w.pts);
        const first = w => w.pts[0].join(), last = w => w.pts[w.pts.length - 1].join();
        const near = (w, back) => along((back ? [...w.pts].reverse() : w.pts).map(q => xzOf(T, q)), 1)[4];
        ways.forEach(a => ways.forEach(b => {
          if (a === b || a.w !== b.w || last(a) !== first(b)) return;
          const p = near(a, true), q = near(b, false), at = routeNearest(T, p.x, p.z);
          if (at.d > 200 || routeGap(T, q.x, q.z) < W / 2 + 1) return;
          const step = Math.abs(wet(p.x, p.z) - wet(q.x, q.z));
          if (!(step < .5)) out.push(r.id + ': a step of ' + step.toFixed(1) + ' m by ' + Math.round(at.s) + ' m');
        }));
        const wall = kids.find(m => m.name === 'channels').geometry.attributes.position;
        T.channels.forEach(c => {
          // the arms of a fork meet within a metre of each other
          const near = q => routeGap(T, q.x, q.z) > W / 2 + 2 && routeGap(T, q.x, q.z) < 100;
          const over = c.pts.filter(q => near(q) && wet(q.x, q.z) > q.y + 1).length;
          const at = Math.round(routeNearest(T, c.pts[0].x, c.pts[0].z).s);
          if (over) out.push(r.id + ': water over the channel by ' + at + ' m, at ' + over + ' of its points');
          // a brook's floor lies under its water
          let across = 0;
          for (let i = 0; i < wall.count; i++) if (c.pts.some((q, k) => k && wall.getY(i) > c.pts[k - 1].y && segDist(
            wall.getX(i), wall.getZ(i), c.pts[k - 1].x, c.pts[k - 1].z, q.x, q.z) < c.half - .5)) across++;
          if (across) out.push(r.id + ': a wall in the water of the channel by ' + at + ' m');
        });
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_land_hangs_inside_a_river_s_channel(page: Page, live_server):
    # the land was left out up to its height over the river's middle: across a slope it stands higher by one wall, and
    # 27 m2 of grass hung over the water at Medeu's bridge at 11 km (review).
    faults = _faults(
        page,
        live_server,
        """
        if (!(T.channels || []).length) return;
        out.push('seen:' + r.id);
        const ground = drawnLand(kids);
        const holes = holesOf(T, W); // as landMaterial's shader has them
        const leftOut = (x, z, y) => holes.some(([a, b]) => {
          const dx = x - a.x, dz = z - a.y, u = dx * a.z + dz * a.w, v = dz * a.z - dx * a.w;
          const top = b.z + (b.w - b.z) * clamp(u / (2 * b.x) + .5, 0, 1) + 1.5;
          return Math.abs(u) < b.x && Math.abs(v) < b.y && y < top;
        });
        for (const { pts, half } of T.channels) {
          let hung = 0;
          pts.slice(1).forEach((q, i) => {
            const o = pts[i], L = Math.hypot(q.x - o.x, q.z - o.z) || 1, ux = (q.x - o.x) / L, uz = (q.z - o.z) / L;
            for (let u = .5; u < L; u++) for (let v = .5 - half; v < half; v++) {
              const x = o.x + ux * u - uz * v, z = o.z + uz * u + ux * v, y = ground(x, z);
              if (y > o.y + (q.y - o.y) * u / L + .1 && !leftOut(x, z, y)) hung++;
            }
          });
          const at = Math.round(routeNearest(T, pts[0].x, pts[0].z).s);
          if (hung) out.push(r.id + ': ' + hung + ' m2 of land inside the channel at ' + at + ' m');
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_brook_under_a_bridge_runs_on_the_floor_of_an_opening_wider_than_itself(page: Page, live_server):
    # a stream is as narrow as in life (issue #807), and its bridge's opening is not: walled by the width of its water,
    # Medeu's and the Cosmostation's were slits 85 cm wide and 4 m deep. From wall to wall there is a floor, the water
    # on it, and no hole beside the water
    faults = _faults(
        page,
        live_server,
        """
        const narrow = [...(T.rivers || [])].filter(([w]) => w.w < 2.5);
        const brooks = (T.channels || []).flatMap(({ pts }) =>
          narrow.filter(([, line]) => line.includes(pts[0])).map(([w]) => ({ pts, half: w.w / 2 })));
        if (!brooks.length) return;
        out.push('seen:' + r.id);
        const top = ({ attributes, index }) => surfaceOf(attributes.position.array, index.array);
        const [walls, wet] = ['channels', 'water'].map(name => top(kids.find(m => m.name === name).geometry));
        const past = (p, q) => ({ x: p.x + (p.x - q.x) / 12, z: p.z + (p.z - q.z) / 12, y: p.y }); // half a metre of 6
        brooks.forEach(({ pts, half }) => {
          const ends = [past(pts[0], pts[1]), ...pts, past(pts[pts.length - 1], pts[pts.length - 2])];
          along(ends, .5).forEach((p, i, line) => {
            const a = line[Math.max(0, i - 1)], b = line[Math.min(line.length - 1, i + 1)];
            const L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
            const at = off => [p.x - (b.z - a.z) / L * off, p.z + (b.x - a.x) / L * off];
            const where = r.id + ' at ' + Math.round(routeNearest(T, p.x, p.z).s) + ' m';
            // to both its ends, where the land falls away under it, and across all its water
            [-.9 * half, 0, .9 * half].forEach(off => {
              const water = wet(...at(off)), floor = walls(...at(off));
              if (water != null && floor != null && floor > water) out.push(where + ': the water under its floor');
            });
            [-1.1, -.6, 0, .6, 1.1].forEach(off => {
              const floor = walls(...at(off));
              if (floor == null && overHole(T, ...at(off), false)) out.push(where + ': a hole in the floor');
              if (floor > p.y + .3) out.push(where + ': a wall in the opening');
            });
          });
        });
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_brook_is_not_cut_in_dashes_by_its_land(page: Page, live_server):
    # the land stands a hand over a stream here and there: water 2.5 m wide showed beside such a hump, a brook of 0.6 m
    # (issue #807) was gone across its whole width, in 118 places on the Cosmostation's hillsides. Looked at as far as
    # so narrow a stream is seen
    faults = _faults(
        page,
        live_server,
        """
        const water = kids.find(m => m.name === 'water' && m.userData.streams);
        const brooks = water ? water.userData.streams.filter(s => s.half < 1.25) : [];
        if (!brooks.length) return;
        out.push('seen:' + r.id);
        const top = ({ attributes, index }) => surfaceOf(attributes.position.array, index.array);
        const wet = top(water.geometry), ground = drawnLand(kids);
        let all = 0, gone = 0;
        brooks.forEach(({ pts, half }) => pts.slice(1).forEach((p, i) => {
          const a = pts[i], L = Math.hypot(p.x - a.x, p.z - a.z) || 1, x = (a.x + p.x) / 2, z = (a.z + p.z) / 2;
          if (p.bed != null || a.bed != null || routeGap(T, x, z) > 300) return;
          all++;
          if ([-.9, 0, .9].every(k => {
            const at = [x - (p.z - a.z) / L * half * k, z + (p.x - a.x) / L * half * k], y = wet(...at);
            return y == null || ground(...at) > y;
          })) gone++;
        }));
        if (gone > .03 * all) out.push(r.id + ': ' + Math.round(100 * gone / all) + '% of its brooks under the land');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_piece_of_the_water_is_turned_face_down(page: Page, live_server):
    # round a sharp bend a river's band folds over itself, and the fold's unlit underside was a black patch on the
    # water by the Cosmostation's bridge at 22.6 km (review).
    faults = _faults(
        page,
        live_server,
        """
        const water = kids.find(m => m.name === 'water');
        if (!water) return;
        out.push('seen:' + r.id);
        const p = water.geometry.attributes.position, I = water.geometry.index.array;
        let down = 0;
        for (let t = 0; t < I.length; t += 3) {
          const [a, b, c] = [I[t], I[t + 1], I[t + 2]].map(i => ({ x: p.getX(i), z: p.getZ(i) }));
          if ((b.z - a.z) * (c.x - a.x) - (b.x - a.x) * (c.z - a.z) < -.02) down++;
        }
        if (down) out.push(r.id + ': ' + down + ' triangles of the water face down');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("ground", ["water", "fills"])
def test_water_and_a_bank_seen_from_under_are_lit_as_from_above(page: Page, live_server, ground: str):
    """(review) A fold stands steep: from the road below its other side is seen, and it was black, by the same bridge
    and on the banks inside the bends of the climb."""
    _trainer_in_its_menu(page, live_server)
    above, under = page.evaluate(
        """async ground => {
            const r = ROUTES.find(r => r.id === 'kosmostantsiya'); await surroundingsOf(r); buildWorld(r);
            const mat = scenery.children.find(o => o.name === ground).material;
            const alone = new THREE.Scene(), rt = new THREE.WebGLRenderTarget(32, 32), px = new Uint8Array(4);
            const flat = new THREE.PlaneGeometry(4, 4).rotateX(-Math.PI / 2);
            flat.setAttribute('color', new THREE.Float32BufferAttribute(new Array(12).fill(.5), 3));
            alone.add(new THREE.Mesh(flat, mat));
            alone.add(new THREE.DirectionalLight(0xffffff, 3));  // from straight above
            return [5, -5].map(height => {
                const cam = new THREE.PerspectiveCamera(30, 1, .1, 20);
                cam.position.set(0, height, .01); cam.lookAt(0, 0, 0);
                renderer.setRenderTarget(rt); renderer.render(alone, cam);
                renderer.readRenderTargetPixels(rt, 16, 16, 1, 1, px); renderer.setRenderTarget(null);
                return px[0] + px[1] + px[2];
            });
        }""",
        ground,
    )
    assert above > 150 and under == above, (above, under)


@pytest.mark.django_db(transaction=True)
def test_a_channel_s_wall_stays_under_the_route_s_road(page: Page, live_server):
    # a wall's top stands over the land beside it, and on a climb the land kept for the road lies half a metre under it:
    # the wall came up through the asphalt of the Medeu road's slanting bridge, a pale bar to its middle (audit,
    # 2026-12-24).
    faults = _faults(
        page,
        live_server,
        """
        const walls = kids.find(m => m.name === 'channels'), over = new Set();
        if (!walls) return;
        out.push('seen:' + r.id);
        const p = walls.geometry.attributes.position, I = walls.geometry.index.array;
        for (let t = 0; t < I.length; t += 3) {
          const [a, b, c] = [I[t], I[t + 1], I[t + 2]].map(i => [p.getX(i), p.getY(i), p.getZ(i)]);
          for (let u = 0; u <= 20; u++) for (let v = 0; v <= 20 - u; v++) {
            const [x, y, z] = [0, 1, 2].map(k => a[k] + (b[k] - a[k]) * u / 20 + (c[k] - a[k]) * v / 20);
            const n = routeNearest(T, x, z);
            if (n.d < W / 2 && y > n.y) over.add(Math.round(n.s));
          }
        }
        if (over.size) out.push(r.id + ': a wall over the road at ' + [...over].slice(0, 5).join(', ') + ' m');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_bridge_s_sides_stand_once_and_the_land_is_left_out_no_further_than_by_its_channel(page: Page, live_server):
    # the channels under the bridges drew the sides of seven once more on the way back, some centimetres higher, a dark
    # line along their top, and at a channel's bends the land was left out up to 3.3 m past its wall (audit,
    # 2026-12-24); a mountain river's keeps to its walls: the sky showed through the grass by one (review, 2026-12-27).
    # Nor does a side, going on past its bridge, cross the mouth of a road that comes in there: a kerb lay across one
    # by the Cosmostation's bridge at 24.14 km (review, 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        const lines = (T.channels || []).map(c => [c.pts, c.half]);
        (T.underCuts || []).forEach(c => lines.push([c.deep, c.u.w / 2]));
        if (!lines.length) return;
        out.push('seen:' + r.id);
        // the tops of the sides: a flat quad 35 cm wide, as wallOf lays it
        const g = kids.find(m => m.name === 'structures').geometry, p = g.attributes.position, I = g.index.array;
        const tops = [];
        const at = i => new THREE.Vector3(p.getX(i), p.getY(i), p.getZ(i));
        for (let t = 0; t < I.length; t += 3) {
          const v = I[t];
          if (I[t + 1] !== v + 2 || I[t + 2] !== v + 1 || Math.abs(at(v).distanceTo(at(v + 3)) - .35) > .01) continue;
          const a = at(v).lerp(at(v + 3), .5), b = at(v + 1).lerp(at(v + 2), .5);
          tops.push({ a, b, m: a.clone().lerp(b, .5) });
        }
        const twice = new Set();
        for (const { m } of tops) for (const { a, b, m: n } of tops) {
          const dy = Math.abs(m.y - n.y);
          if (dy < .01 || m.distanceTo(n) > 3 || segDist(m.x, m.z, a.x, a.z, b.x, b.z) > .15) continue;
          twice.add(Math.round(routeNearest(T, m.x, m.z).s));
        }
        if (twice.size) out.push(r.id + ': sides twice at ' + [...twice].slice(0, 5).join(', ') + ' m');
        const comesIn = roadsNear(T, (r.roads || []).filter(q => !q.onward)
          .map(q => ({ w: q.w, q: q.pts.map(p => xzOf(T, p)) })));
        const lies = drawnLand(kids), ends = bridgeSides(T), shut = new Set();
        for (const { a, b, m } of tops) for (const p of [a, m, b]) {
          const n = routeNearest(T, p.x, p.z), past = Math.min(...ends.map(([s0, s1]) =>
            n.s > s0 - .5 && n.s < s1 + .5 ? Math.min(n.s - s0, s1 - n.s) : 1e9));
          if (past > BRIDGE_SIDES_M || n.d > W / 2 + 2 || p.y > n.y + 1.3) continue; // the bridge itself, or another's
          if (comesIn(p.x, p.z, -.2) && lies(p.x, p.z) > n.y - 1) shut.add(Math.round(n.s));
        }
        if (shut.size) out.push(r.id + ': a side across a mouth at ' + [...shut].slice(0, 5).join(', ') + ' m');
        const past = (x, z) => Math.min(...lines.map(([q, half]) => {
          let d = 1e9;
          for (let i = 0; i + 1 < q.length; i++) d = Math.min(d, segDist(x, z, q[i].x, q[i].z, q[i + 1].x, q[i + 1].z));
          return d - half;
        }));
        const far = { channel: 0, under: 0 };
        holesOf(T, W).filter(b => b[2] in far).forEach(([a, b, kind]) => {
          for (let u = -b.x; u <= b.x; u += .5) for (let q = -b.y; q <= b.y; q += .5) {
            far[kind] = Math.max(far[kind], past(a.x + a.z * u - a.w * q, a.y + a.w * u + a.z * q));
          }
        });
        for (const [kind, most] of [['channel', r.scenery === 'gorge' ? 1 : 2.5], ['under', 2.5]])
          if (far[kind] > most) out.push(r.id + ': the land left out ' + far[kind].toFixed(1) + ' m past a wall');
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_woods_by_the_road_take_their_trees_first(page: Page, live_server):
    # thinned evenly with woods kilometres off, the Cosmostation's woods kept 3223 of their 23250 trees within 150 m of
    # its road: a forest beside it stood in scattered trees (the maintainer, 2026-12-02). Those by the road come first
    near, everyone = _cosmostation(
        page,
        live_server,
        """
        return [trunks.filter(v => routeGap(T, v.x, v.z) < 150).length, trunks.length];
        """,
    )
    assert near >= 0.4 * everyone, (near, everyone)


@pytest.mark.django_db(transaction=True)
def test_the_cosmostation_climbs_through_a_spruce_forest_from_its_steep_start_to_the_alpen_rose(
    page: Page, live_server
):
    # past the small descent the climb steepens at 19.75 km, and from there up to the Alpen Rose the road runs through
    # a spruce forest (the maintainer, 2026-12-02): it had none within 150 m of the road
    near = _cosmostation(
        page,
        live_server,
        """
        return trunks.filter(v => {
          const n = routeNearest(T, v.x, v.z), up = n.s > 19800 && n.s < 20900;
          const down = n.s > T.L - 20900 && n.s < T.L - 19800;
          return n.d < 60 && (up || down);
        }).length;
        """,
    )
    assert near >= 600, near


@pytest.mark.django_db(transaction=True)
def test_the_medeu_road_s_mudflow_dam_stands_past_the_turn_to_butakovka_its_rows_clear_of_the_road(
    page: Page, live_server
):
    # (the maintainer, 2026-12-08) "two rows of through-type metal mudflow catchers 6 m high" across the Malaya
    # Almatinka past the turn to Butakovka: steel posts over the land, each with a leg behind it as the satellite and
    # two films show (2026-12-27), none on the road, by its very edges though, a sight the ride passes
    faults = _faults(
        page,
        live_server,
        """
        let mesh = null, built = 0; scenery.traverse(m => { if (m.name === 'catcher') { mesh = m; built++; } });
        if (!mesh) return;
        out.push('seen: ' + r.id);
        if (built !== 1) out.push(r.id + ': the dam built ' + built + ' times'); // once, though passed both ways
        const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3();
        const up = new THREE.Vector3(), at = mesh.parent.position;
        const dams = nearLandmarks(T).find(l => l.type === 'catcher'), tall = dams.h + .5, gaps = [];
        let posts = 0, legs = 0;
        for (let i = 0; i < mesh.count; i++) {
          mesh.getMatrixAt(i, M); M.decompose(P, Q, S); up.set(0, 1, 0).applyQuaternion(Q);
          const x = P.x + at.x, z = P.z + at.z;
          if (up.y < .999) { if (Math.abs(up.y) > .7 && S.y > tall) legs++; continue; } // a rail, a brace or a leg
          posts++; gaps.push(routeGap(T, x, z));
          if (Math.abs(S.y - tall) > .01) out.push(r.id + ': a post ' + S.y.toFixed(1) + ' m long');
          if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => onRoadOf(T, x + a, z + b)))
            out.push(r.id + ': a post on the road');
        }
        if (posts < 40) out.push(r.id + ': ' + posts + ' posts in two rows');
        if (legs < posts) out.push(r.id + ': ' + legs + ' legs behind ' + posts + ' posts');
        const gap = Math.min(...gaps); if (gap > 7) out.push(r.id + ': the rows end ' + gap.toFixed(1) + ' m off');
        const order = (r.points || []).filter(p => p.way !== 'back').map(p => p.id);
        const dam = order.indexOf('steel-lattice-mudflow-dam');
        if (r.id === 'medeu' && !(dam > order.indexOf('turn-to-butakovka') && order.indexOf('turn-to-butakovka') >= 0))
          out.push(r.id + ': the dam is no point past the turn to Butakovka: ' + order.join(', '));
        """,
    )
    assert faults == [], faults


@pytest.mark.django_db(transaction=True)
def test_the_medeu_road_s_bus_stops_above_the_royal_tulip_stand_beside_its_road_open_to_it(page: Page, live_server):
    # (the maintainer, 2026-12-08) every bus stop above the Royal Tulip hotel, OpenStreetMap's platforms: each beside
    # the road, off it, its open side to it, and each stop a sight and a point the ride passes, in order up the road
    faults = _faults(
        page,
        live_server,
        """
        const stops = []; scenery.traverse(m => { if (m.userData.platforms) stops.push(...m.userData.platforms); });
        if (!stops.length) return;
        out.push('seen: ' + r.id);
        stops.forEach(({ x, z, rot }) => {
          const p = { x, z }, n = routeNearest(T, x, z), o = sampleAt(T, n.s, {});
          if (n.d < W / 2 + .5) out.push(r.id + ': a stop on the road at ' + Math.round(n.s));
          const fx = -Math.sin(rot), fz = -Math.cos(rot); // its open side
          if (fx * (o.x - p.x) + fz * (o.z - p.z) <= 0) out.push(r.id + ': a stop turned away at ' + Math.round(n.s));
        });
        // each on the ground as drawn -- the land, the road's shoulders, its fill --, a shelter's platform at its every
        // corner: over the fill a shelter stood on its posts 1.35 m over it (review, 2026-12-08)
        scenery.updateMatrixWorld(true);
        const ground = [], drawn = ['land', 'road', 'shoulders', 'fills'];
        scenery.traverse(m => { if (drawn.includes(m.name)) ground.push(m); });
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), M = new THREE.Matrix4();
        const q = new THREE.Vector3();
        let slabs = 0;
        scenery.traverse(m => {
          if (m.name !== 'busstop' || !['slab', 'pole'].includes(m.userData.kind)) return;
          if (m.userData.kind === 'slab') slabs += m.count;
          m.geometry.computeBoundingBox(); const b = m.geometry.boundingBox;
          for (let i = 0; i < m.count; i++) {
            m.getMatrixAt(i, M); M.premultiply(m.matrixWorld);
            [[b.min.x, b.min.z], [b.min.x, b.max.z], [b.max.x, b.min.z], [b.max.x, b.max.z]].forEach(([x, z]) => {
              q.set(x, b.min.y, z).applyMatrix4(M); const foot = q.y;
              ray.set(q.setY(foot + 60), down); const hit = ray.intersectObjects(ground, false)[0];
              if (hit && foot > hit.point.y + .01) out.push(r.id + ': a ' + m.userData.kind + ' of a stop ' +
                (foot - hit.point.y).toFixed(2) + ' m over the ground at ' + Math.round(routeNearest(T, q.x, q.z).s));
            });
          }
        });
        const shelters = nearLandmarks(T).filter(l => l.type === 'busstop').flatMap(l => l.stops)
          .filter(s => s[2]).length;
        if (slabs !== shelters) out.push(r.id + ': ' + slabs + ' platforms under ' + shelters + ' shelters');
        if (r.id !== 'medeu') return;
        // each platform once, though passed both ways: built for each pass, a shelter's glass was drawn twice as thick
        const want = nearLandmarks(T).filter(l => l.type === 'busstop').reduce((n, l) => n + l.stops.length, 0);
        if (stops.length !== want || want < 19) out.push(r.id + ': ' + stops.length + ' platforms of ' + want);
        // as the page reads them: a point naming no sight of the map is dropped there
        const up = routePoints(r).filter(q => q.way !== 'back').map(q => ({ id: q.key.split('@')[0] }));
        const at = id => up.findIndex(q => q.id === id), named = up.filter(q => q.id.endsWith('-bus-stop'));
        if (named.length !== 12) out.push(r.id + ': ' + named.length + ' bus stops among its points');
        if (named.some(q => at(q.id) < at('royal-tulip-hotel'))) out.push(r.id + ': a stop below the Royal Tulip');
        """,
    )
    assert faults == [], faults


@pytest.mark.django_db(transaction=True)
def test_every_sight_is_built_once_though_passed_both_ways(page: Page, live_server):
    # (the maintainer, 2026-12-08) a sight on a road ridden there and back was built for each pass: the Royal Tulip
    # stood twice, a sign once facing each way, a checkpoint had a booth on each side of the road
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    found = page.evaluate(
        """() => {
        if (!scene) {
          scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
        }
        const build = addLandmark, key = l => l.type + ' ' + (l.id || l.lat + ',' + l.lon), twice = [];
        let seen, passed = 0;
        addLandmark = (grp, lm, ...rest) => {
          (seen[key(lm)] = seen[key(lm)] || []).push(lm); return build(grp, lm, ...rest);
        };
        ROUTES.forEach(r => {
          seen = {}; const w = buildWorld(r), first = {};
          w.lms.forEach(l => { if (!(key(l) in first)) first[key(l)] = l; });
          passed += w.lms.length - Object.keys(first).length; // the passes of a sight passed again
          Object.entries(first).forEach(([k, l]) => {
            const got = seen[k] || [];
            // each once, from the first of its passes the ride tells -- not lost, nor built from another
            if (got.length !== 1 || got[0] !== l) twice.push(r.id + ': ' + k + ' built ' + got.length + ' times');
          });
        });
        addLandmark = build;
        return { twice, passed };
    }"""
    )
    assert found["passed"] > 20, found  # the Medeu road and the Cosmostation's pass theirs both ways
    assert found["twice"] == [], found["twice"]


@pytest.mark.django_db(transaction=True)
def test_a_checkpoint_built_from_its_way_back_keeps_its_arm_on_its_side(page: Page, live_server):
    # (review, 2026-12-08) a sight nearer the start than it is told ahead is built from its way back: a checkpoint so
    # built took that way's side and stood its booth across the road from where its first pass has it
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    gap = page.evaluate(
        """async () => {
        if (!scene) {
          scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
        }
        const r = ROUTES.find(r => r.id === 'kosmostantsiya'); await surroundingsOf(r); const w = buildWorld(r);
        const back = w.lms.find(l => l.type === 'gate' && l.of), first = back && back.of, at = lm => {
          const G = addLandmark(new THREE.Group(), lm, w.T, null, null);
          const b = G.children.find(o => o.name === 'arm').position;
          return [G.position.x + b.x, G.position.z + b.z];
        };
        if (!back) return null;
        const a = at(first), b = at(back);
        return Math.hypot(a[0] - b[0], a[1] - b[1]);
    }"""
    )
    assert gap is not None and gap < 0.01, gap


@pytest.mark.django_db(transaction=True)
def test_a_lake_told_of_is_drawn_once(page: Page, live_server):
    # a lake that is a sight lies among the route's water too, which keeps the trees out of it: drawn from both, its two
    # surfaces would flicker in each other; from neither, as Shirokaya Shchel's two, a rider looks at a meadow (review)
    faults = _faults(
        page,
        live_server,
        """
        const lakes = nearLandmarks(T).filter(l => l.type === 'lake');
        if (!lakes.length) return;
        out.push('seen:' + r.id);
        const waters = [], ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        kids.forEach(k => k.traverse(o => { if (o.isMesh && o.name === 'water') waters.push(o); }));
        waters.forEach(o => o.updateWorldMatrix(true));
        lakes.forEach(l => {
          ray.set(new THREE.Vector3(l.x, 6000, l.z), down);
          const hit = waters.filter(o => ray.intersectObject(o).length).length;
          if (hit !== 1) out.push(r.id + ': ' + l.names.en + ' drawn ' + hit + ' times');
        });
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_lake_s_water_meets_the_land_along_its_outline(page: Page, live_server):
    # the land laid level under a lake inside its outline and left as it was outside cut the water at its 40 m cells'
    # corners: Big Almaty Lake's shore ran in squares seen from the road (the maintainer, 2026-12-18) -- 43 % of its
    # water within 40 m of the shore lay under the land. Inside every lake, a point every 4 m: under 5 % of them near
    # the shore under the land, none further in
    faults = _faults(
        page,
        live_server,
        """
        const land = kids.find(m => m.isMesh && m.geometry.type === 'PlaneGeometry' && m.material.vertexColors);
        const lakes = [];
        // the sea's surface goes on under the land, its shore where the ground comes out: no outline to look inside
        const lake = o => o.isMesh && o.name === 'water' && o.userData.deep && !o.userData.sea;
        kids.forEach(k => k.traverse(o => { if (lake(o)) lakes.push(o); }));
        if (!lakes.length) return;
        out.push('seen:' + r.id);
        const g = land.geometry, drawn = drawnLand(kids); g.computeBoundingBox();
        const b = g.boundingBox;
        lakes.forEach(lake => {
          const at = new THREE.Vector3(); lake.getWorldPosition(at);
          const p = lake.geometry.attributes.position, ring = [];
          for (let i = 0; i < p.count; i++) ring.push([at.x + p.getX(i), at.z + p.getZ(i)]);
          const inside = (x, z) => {
            let c = false;
            for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
              const [xi, zi] = ring[i], [xj, zj] = ring[j];
              if ((zi > z) !== (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi) + xi) c = !c;
            }
            return c;
          };
          const edge = (x, z) => {
            let d = Infinity;
            for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
              d = Math.min(d, segDist(x, z, ring[j][0], ring[j][1], ring[i][0], ring[i][1]));
            }
            return d;
          };
          const xs = ring.map(q => q[0]), zs = ring.map(q => q[1]);
          let near = 0, nearOver = 0, deepOver = 0;
          for (let x = Math.min(...xs); x <= Math.max(...xs); x += 4)
          for (let z = Math.min(...zs); z <= Math.max(...zs); z += 4) {
            if (x <= b.min.x || x >= b.max.x || z <= b.min.z || z >= b.max.z || !inside(x, z)) continue;
            const over = drawn(x, z) > at.y + .01;
            if (edge(x, z) < 40) { near++; if (over) nearOver++; } else if (over) deepOver++;
          }
          if (nearOver > near * .05 || deepOver) {
            out.push(r.id + ': ' + nearOver + ' of ' + near + ' near the shore, ' + deepOver + ' further in');
          }
        });
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_nearest_point_of_a_route_is_the_one_a_look_at_every_point_finds(page: Page, live_server):
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    wrong = page.evaluate("""() => ROUTES.flatMap(r => {
      const T = buildCourse(r).T, out = [], runs = [{ from: 0, to: T.C.x.length, x: 0, z: 0, r: 1e9 }];
      const plain = { ...T, C: { ...T.C, runs, by: null } }; // all its points in one run: the plain look
      for (let k = 0; k < 400; k++) {
        const i = Math.floor(k / 400 * T.N), far = k % 5 * 700, a = k * 2.4;
        const x = T.X[i] + Math.cos(a) * far, z = T.Z[i] + Math.sin(a) * far;
        if (JSON.stringify(nearest(T, x, z)) !== JSON.stringify(nearest(plain, x, z))) out.push(r.id + ' ' + k);
      }
      return out;
    })""")
    assert not wrong, wrong[:5]


@pytest.mark.django_db(transaction=True)
def test_a_group_rides_on_the_asphalt_both_ways_and_clear_of_a_wall_in_its_middle(page: Page, live_server):
    # the way back from the Cosmostation was told as wide as the route all along: a group's outer riders went off its
    # 5.5 m; the innermost rode into the wall between the two openings of the dam at 6.5 km (review, 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        if (!T.half) return;
        out.push('seen:' + r.id);
        const road = kids.filter(m => ['road', 'onward'].includes(m.name)).map(m => m.geometry)
          .map(g => surfaceOf(g.attributes.position.array, g.index.array)), o = {}, off = [], in_ = [];
        const at = (s, lane) => { // a rider drawn on that lane
          riderPos({ lane: onTheRoad(T, s, lane) }, o, s);
          return { a: Math.abs((o.px - o.x) * o.rx + (o.pz - o.z) * o.rz), x: o.px, z: o.pz };
        };
        for (let s = 0; s < T.L; s += 20) {
          const p = at(s, 99); if (!road.some(f => f(p.x, p.z) != null)) off.push(Math.round(s));
        }
        (T.walls || []).forEach(w => {
          for (let s = 0; s < T.L; s += 2) {
            const p = at(s, 0); if (Math.hypot(o.x - w.x, o.z - w.z) < w.reach - 12 && p.a < w.half + .4) in_.push(s);
          }
        });
        // a few places where the route turns, or turns off a road
        if (off.length > 5) out.push(`${r.id}: off the asphalt ${off.length} times, at ${off.slice(0, 6)} m`);
        if (in_.length) out.push(`${r.id}: in the wall at ${in_.slice(0, 6)} m`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_nothing_grows_and_no_house_stands_in_the_sea(page: Page, live_server):
    # the orchards of Polis' coast, told by a satellite's cells 20 m across, ran on into the water, 497 trees down to
    # 12 m under it, and two boats of a harbour stood there as houses (2027-01-02)
    faults = _faults(
        page,
        live_server,
        """
        if (!r.sea) return;
        out.push('seen:' + r.id);
        const land = drawnLand(kids), m = new THREE.Matrix4(), v = new THREE.Vector3(), sunk = [];
        const at = (x, z) => {
          const y = land(x, z); if (y != null && y < 0) sunk.push(Math.round(routeNearest(T, x, z).s));
        };
        scenery.traverse(of => {
          if (['trunks', 'grown'].includes(of.name))
            for (let k = 0; k < of.count; k++) { of.getMatrixAt(k, m); v.setFromMatrixPosition(m); at(v.x, v.z); }
        });
        for (const b of r.buildings || []) {
          const q = b.pts.map(p => proj(p[0], p[1], T.origin)), mid = k => q.reduce((a, p) => a + p[k], 0) / q.length;
          at(mid('x'), mid('z'));
        }
        if (sunk.length) out.push(`${r.id}: ${sunk.length} in the sea, at ${sunk.slice(0, 5)} m`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_plant_stands_in_a_cutting_s_rock(page: Page, live_server):
    # 1326 trees and bushes by the way to the Cosmostation stood on the slope as it was before the rock by the road was
    # cut: crowns came out of the stone; and stones were stuck in the foot of its faces, or hung on them (review,
    # 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        const cut = kids.find(m => m.name === 'cut'); if (!cut) return;
        out.push('seen:' + r.id);
        const top = mesh => surfaceOf(mesh.geometry.attributes.position.array, mesh.geometry.index.array);
        const rock = top(cut), lower = [drawnLand(kids), ...kids.filter(m => m.name === 'fills').map(top)];
        const m = new THREE.Matrix4(), v = new THREE.Vector3(), round = [[1, 0], [-1, 0], [0, 1], [0, -1]];
        const at = [], stuck = [];
        scenery.traverse(of => {
          // a stone is set in a face (test_a_stone_set_in_a_bank_is_half_in_it_and_hangs_nowhere)
          if (!['trunks', 'grown'].includes(of.name) || of.userData.grows === 'stone') return;
          for (let k = 0; k < of.count; k++) {
            of.getMatrixAt(k, m); v.setFromMatrixPosition(m);
            const y = rock(v.x, v.z), s = () => Math.round(routeNearest(T, v.x, v.z).s);
            // a boulder lies partly in the ground
            if (of.userData.grows !== 'rock' && y > v.y + 1) at.push(s());
            // on the rock, not on a bank or land as high as it, and the rock a metre higher a metre away, half a one
            // by a stone
            const up = of.userData.grows === 'rock' ? .51 : 1.01;
            if (round.some(([i, j]) => rock(v.x + i, v.z + j) > y + up) && lower.every(f => y > f(v.x, v.z) + .05))
              stuck.push(s());
          }
        });
        if (at.length) out.push(`${r.id}: ${at.length} plants in the rock, at ${at.slice(0, 5)} m`);
        if (stuck.length)
          out.push(`${r.id}: ${stuck.length} things in a face's foot or hung on it, at ${stuck.slice(0, 5)} m`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rock_face_grows_out_of_the_slope_behind_it_and_no_river_or_road_runs_into_it(page: Page, live_server):
    # the first crags on the way up to Ushkonyr stood "apart from the mountains", a hollow behind them, and the river
    # "goes right into them" (the maintainer, 2026-12-26), and so did a track into the rock at 8.36 km: where the slope
    # behind a face comes up to its crest within two and a half of its heights the face's top runs on to it, nowhere
    # folded under itself, nor in the air at the face's end -- a dark wedge beside the road at 12 places on Polis
    # (review, 2026-12-27) --, and what runs by passes it by. Nor does it lie on the route's road: a face's green crest
    # lay in the middle of the next stretch over it, in the Cosmostation's hairpin at 17.85 km (2026-12-27). A face
    # that lies under its slope but for a piece of it is none: at 18.27 km such a piece was a dark panel on the grass
    # with a hole behind its top; and laid down to the ground, an end goes under it, not open like a pipe's (review).
    # The ground on a face is its land's own colour: one given for the whole face lay on Ushkonyr's slope as a slab. Nor
    # does the land come out through a face's foot: teeth of grass, up to 5 m high, stood before the rock by 15 places
    # on the way to the Cosmostation (2026-12-27). Nor does a top run back faster than the road runs on: its side stood
    # as a dark wall between three of Olympus's rocks and the slope behind them (review, 2026-12-27); nor so slowly
    # that it stops short of the slope, Ushkonyr's first crags apart from their mountain again (review, 2026-12-27)
    faults = _faults(
        page,
        live_server,
        """
        const cut = kids.find(m => m.name === 'cut'); if (!cut) return;
        out.push('seen:' + r.id);
        const { index, attributes: { position } } = cut.geometry, ROWS = 9, QUADS = (ROWS - 1) * 6;
        const at = i => new THREE.Vector3().fromBufferAttribute(position, i), ground = drawnLand(kids), tops = [];
        const near = (x, z) => Math.round(routeNearest(T, x, z).s);
        // twice a triangle's area seen from above, its sign the way round it goes
        const up = (a, b, c) => (b.z - a.z) * (c.x - a.x) - (b.x - a.x) * (c.z - a.z);
        const banks = kids.filter(m => m.name === 'fills').map(m => m.geometry)
          .map(g => surfaceOf(g.attributes.position.array, g.index.array));
        const lies = p => Math.max(ground(p.x, p.z), ...banks.map(b => b(p.x, p.z) ?? -1e9));
        const shows = i => [1, 2, 3, 4, 5, 6].map(j => at(i + j)).filter(p => p.y > lies(p) + .15).length >= 3;
        // a spot behind the crest, on the face's own line back, where the slope stands as high
        const slopeBehind = (crest, back, H) => {
          const dx = back.x - crest.x, dz = back.z - crest.z, L = Math.hypot(dx, dz) || 1;
          for (let d = 0; d < 2.5 * H; d++) {
            const x = crest.x + dx / L * d, z = crest.z + dz / L * d;
            if (routeNearest(T, x, z).d < 8) return false;
            if (ground(x, z) > crest.y) return true;
          }
          return false;
        };
        const own = landColour(T, r.land), green = new THREE.Color(), dyed = [], paint = cut.geometry.attributes.color;
        // how steep the land is there, as the land's own colours take it (js/world.js): bare rock is no grass on a face
        const { x0, z0, x1, z1 } = T.box, m = Math.max(40, Math.sqrt((x1 - x0) * (z1 - z0) / LAND_POINTS));
        const rises = (x, z, i, j) => ground(x + i * m, z + j * m) - ground(x - i * m, z - j * m);
        const steep = (x, z) => Math.hypot(rises(x, z, 1, 0), rises(x, z, 0, 1)) / 2 / m;
        let run = 0, all = 0, straight = 0; const hollow = [], ends = new Set(), walls = [];
        const across = (p, q) => new THREE.Vector2(q.x - p.x, q.z - p.z);
        for (let i = 0, was = -1; i < index.count; i += QUADS) {
          const a = index.getX(i), b = a + ROWS; if (a !== was) { run++; ends.add(was).add(a); } was = b;
          const foot = at(b), crest = at(b + ROWS - 2), back = at(b + ROWS - 1), before = at(a + ROWS - 1);
          const under = [1, 2, 3, 4].map(j => at(b + j)).some(p => {
            const y = ground(p.x, p.z); return y > p.y + .25 && y > foot.y + 1.5;
          });
          tops.push({ run, under, shown: shows(b), s: near(foot.x, foot.z), by: routeNearest(T, foot.x, foot.z).d,
            ring: [at(a), foot, back, before].map(p => [p.x, p.z]),
            turned: [up(at(a + ROWS - 2), crest, before), up(before, crest, back)] });
          const top = b + ROWS - 2, slope = steep(crest.x, crest.z);
          green.set('#7c8a58'); // the grass under a land coloured by its road alone (js/roadside.js edgeCut)
          own.at(crest.x, crest.z, crest.y, routeNearest(T, crest.x, crest.z), slope, green);
          const off = Math.abs(green.r - paint.getX(top)) + Math.abs(green.g - paint.getY(top));
          if (off > .02 && slope < 5) dyed.push(near(foot.x, foot.z)); // 5: over a hole in the land
          const last = at(a + ROWS - 2), step = across(last, crest).length();
          const [u, v] = [across(last, before), across(crest, back)], [U, V] = [u.length(), v.length()];
          if (step > 1.5 && U > .3 && V > .3 && u.dot(v) > .995 * U * V) { // not in a bend, where the lines back meet
            straight++; if (Math.abs(V - U) > 1.8 * step) walls.push(near(foot.x, foot.z));
          }
          const H = crest.y - foot.y; if (!slopeBehind(crest, back, H)) continue;
          all++; if (back.y < crest.y - Math.max(1.5, H * .2)) hollow.push(near(foot.x, foot.z));
        }
        if (dyed.length) out.push(`${r.id}: ${dyed.length} tops of a face not in their land's colour, from ${dyed[0]}`);
        if (hollow.length > all * .025) out.push(`${r.id}: a hollow by ${hollow.length} of ${all}, from ${hollow[0]}`);
        if (walls.length > straight * .005)
          out.push(`${r.id}: a wall by a face's top, ${walls.length} of ${straight}, from ${walls[0]}`);
        // a face's end, seen from its side: its top from the crest back lies on the land or a road's bank, not in air
        ends.add(index.getX(index.count - QUADS) + ROWS); ends.delete(-1);
        const hang = [...ends].map(i => {
          const crest = at(i + ROWS - 2), back = at(i + ROWS - 1), foot = at(i);
          const gaps = [.2, .35, .5, .65, .8, .95].map(f => crest.clone().lerp(back, f)).map(p => p.y - lies(p));
          return [Math.max(...gaps).toFixed(1), near(foot.x, foot.z)];
        }).filter(([gap]) => gap > .8);
        if (hang.length) out.push(`${r.id}: a face's top in the air at its end, ${hang.slice(0, 6).join('; ')}`);
        const open = [...ends].filter(i => routeNearest(T, at(i).x, at(i).z).d < 10).filter(i => {
          let wide = 0; // metres across an end by the road, up to its crest, that stand clear of the land
          for (let j = 1; j < ROWS - 1; j++) for (const f of [.25, .75]) {
            const a = at(i + j - 1), b = at(i + j), p = a.clone().lerp(b, f);
            if (p.y > lies(p) + .25) wide += Math.hypot(b.x - a.x, b.z - a.z) / 2;
          }
          return wide > .5;
        });
        if (open.length)
          out.push(`${r.id}: a face's end open, at ${open.slice(0, 6).map(i => near(at(i).x, at(i).z))}`);
        // along the road, not by its ends, which go back into the slope
        const whole = (t, k) => t.by < 12 && [-8, 8].every(d => tops[k + d] && tops[k + d].run === t.run);
        const teeth = tops.filter((t, k) => t.under && whole(t, k)).map(t => t.s);
        if (teeth.length) out.push(`${r.id}: land through a rock face, ${teeth.length} spots, ${teeth.slice(0, 6)}`);
        for (let k = 1; k <= run; k++) {
          const rows = tops.filter(t => t.run === k), shown = rows.filter(t => t.shown).length / rows.length;
          if (shown < .35) out.push(`${r.id}: a face under its slope but for a piece, at ${rows[0].s} m`);
          const areas = tops.filter(t => t.run === k).flatMap(t => t.turned);
          const way = Math.sign(areas.reduce((a, b) => a + b, 0));
          // four square metres, no more, in a hairpin's crook: three, but for one place on Polis in reverse
          const folded = areas.filter(a => a * way < -8).length;
          if (folded) out.push(`${r.id}: the top of face ${k} of ${run} folded under itself, ${folded} times`);
        }
        const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
        cut.updateMatrixWorld(); cut.material = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide });
        const high = (x, z) => { // how high a face stands over the land there, null where none does
          if (!tops.some(t => insideRing(t.ring, x, z))) return null;
          ray.set(new THREE.Vector3(x, 5000, z), down); const hit = ray.intersectObject(cut)[0];
          return hit ? hit.point.y - ground(x, z) : null;
        };
        const under = (what, line, over) => {
          const q = line.map(p => proj(p[0], p[1], T.origin));
          for (let i = 1; i < q.length; i++) for (let f = 0; f < 1; f += .1) {
            const x = q[i - 1].x + (q[i].x - q[i - 1].x) * f, z = q[i - 1].z + (q[i].z - q[i - 1].z) * f;
            const h = high(x, z); if (h == null || h < over) continue;
            out.push(`${r.id}: a ${what} under a rock face at ${near(x, z)}`); return;
          }
        };
        (r.water || []).filter(w => w.pts).forEach(w => under('river', w.pts, -1e9));
        T.roadsDrawn.forEach(w => under('road', w.pts, 1)); // a face's top may end by one
        // nor does an end hang over a river's channel: one did by Medeu's bridge at 10.895 km (review, 2026-12-28)
        const channels = holesOf(T, W).filter(h => h[2] === 'channel');
        const hung = tops.filter(t => t.ring.some(([x, z]) => inBox(channels, x, z)));
        if (hung.length) out.push(`${r.id}: a rock face over a river's channel at ${hung[0].s} m`);
        const rock = surfaceOf(position.array, index.array), o = {}, over = [];
        for (let s = 0; s < T.L; s += 2) {
          const { lo, hi } = roadSpan(T, s); sampleAt(T, s, o);
          for (let off = lo; off <= hi; off += .5) {
            const y = rock(o.x + o.rx * off, o.z + o.rz * off);
            if (y != null && y > o.y - .3 && y < o.y + 8) { over.push(s); break; }
          }
        }
        if (over.length) out.push(`${r.id}: a rock face on the road at ${over.slice(0, 8).join()} m`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_boulder_hangs_on_a_wall_by_the_road(page: Page, live_server):
    # the boulders strewn by Ushkonyr's road stuck to its steep banks like balls on strings (2026-12-26)
    faults = _faults(
        page,
        live_server,
        """
        const rocks = kids.flatMap(m => [m, ...m.children]).filter(m => m.userData.grows === 'rock');
        if (!rocks.length) return;
        out.push('seen:' + r.id);
        const ground = drawnLand(kids), m = new THREE.Matrix4(), v = new THREE.Vector3(), up = [];
        rocks.forEach(im => {
          for (let i = 0; i < im.count; i++) {
            im.getMatrixAt(i, m); const { x, z } = v.setFromMatrixPosition(m);
            const rise = Math.hypot(ground(x + 1, z) - ground(x - 1, z), ground(x, z + 1) - ground(x, z - 1)) / 2;
            if (rise > 1.3) up.push(Math.round(routeNearest(T, x, z).s));
          }
        });
        if (up.length) out.push(`${r.id}: ${up.length} boulders on a wall, the first at ${up[0]}`);
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_stone_set_in_a_bank_is_half_in_it_and_hangs_nowhere(page: Page, live_server):
    # the stony banks above Big Almaty Lake were bare earth: a rock lies on no face as steep. A stone is set in one --
    # seen, its top out of the ground, its foot in it on the side where the ground falls too (2026-12-28)
    faults = _faults(
        page,
        live_server,
        """
        const stones = kids.flatMap(m => [m, ...m.children]).filter(m => m.userData.grows === 'stone');
        if (!stones.length) return;
        const all = stones.reduce((n, m) => n + m.count, 0);
        out.push('seen:' + r.id);
        const top = mesh => surfaceOf(mesh.geometry.attributes.position.array, mesh.geometry.index.array);
        const over = kids.filter(m => ['cut', 'fills'].includes(m.name)).map(top), land = drawnLand(kids);
        const ground = (x, z) => Math.max(land(x, z), ...over.map(f => f(x, z) ?? -Infinity));
        const { up, across } = GROWS.stone, m = new THREE.Matrix4(), v = new THREE.Vector3();
        const hung = [], lost = [], round = [[1, 0], [-1, 0], [0, 1], [0, -1]];
        stones.forEach(im => {
          for (let i = 0; i < im.count; i++) {
            im.getMatrixAt(i, m); const { x, y, z } = v.setFromMatrixPosition(m);
            const high = m.elements[5], size = high / up;
            const reach = .6 * across * size;
            const low = Math.min(...round.map(([a, b]) => ground(x + a * reach, z + b * reach)));
            // its foot and its top against the ground on its lower side
            if (y > low + .1 * size) hung.push(Math.round(routeNearest(T, x, z).s));
            if (y + high < low + .3 * size) lost.push(Math.round(routeNearest(T, x, z).s));
          }
        });
        const say = (them, how) => `${r.id}: ${them.length} of ${all} stones ${how}, at ${them.slice(0, 5)} m`;
        if (hung.length) out.push(say(hung, 'hang'));
        if (lost.length > all / 1000) out.push(say(lost, 'are lost')); // one in a hollow of its own is
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_traffic_light_and_a_house_stand_off_the_asphalt(page: Page, live_server):
    # both lights of Dostyk at Al-Farabi stood in the middle of it before Medeu's finish, put across from the little
    # turn the route makes there and not by the road going on; a house by a shoulder of half a metre came 0.45 m in over
    # the road's edge on Olympus (review, 2026-12-26); a light of Medeu's stood in the middle of the street that
    # comes in there (review, 2026-12-27). Each light's post, each house's wall every half a metre of it
    faults = _faults(
        page,
        live_server,
        """
        const lights = kids.filter(m => m.name === 'signal' || m.name === 'crossing').map(g => g.position);
        // a light turned to riders on their own side, and a crossing's stripes on the asphalt (#802)
        kids.filter(m => m.name === 'signal').forEach(({ position: p, rotation }) => {
          const s = routeNearest(T, p.x, p.z).s, o = sampleAt(T, s, {});
          const right = (p.x - o.x) * Math.cos(rotation.y) - (p.z - o.z) * Math.sin(rotation.y);
          if (right * T.hand < 0) out.push(`${r.id}: a traffic light on the wrong side at ${Math.round(s)} m`);
        });
        const paint = kids.filter(m => m.name === 'paint').flatMap(m => {
          const q = m.geometry.attributes.position;
          return Array.from({ length: q.count }, (_, i) => [q.getX(i), q.getY(i), q.getZ(i)]);
        });
        (r.edges || []).filter(e => e.k === 'zebra').forEach(e => {
          const s = (routeAt(T, e.from) + routeAt(T, e.to)) / 2, o = sampleAt(T, s, {}), half = halfAt(T, s);
          // on no bend: two of Granfondo's fanned out round its U-turns
          const bend = [e.from, e.to].map(i => sampleAt(T, routeAt(T, i), {})).map(q => o.tx * q.tz - o.tz * q.tx);
          if (bend.some(v => Math.abs(v) > .09)) out.push(`${r.id}: a crossing on a bend at ${Math.round(s)} m`);
          const over = paint.filter(([x, , z]) => Math.hypot(x - o.x, z - o.z) < half + 1)
            .map(([x, y, z]) => y - routeAcross(T, x, z).y - roadLiftAt(T, s));
          if (over.length < 8 * Math.floor(half) || over.some(up => up < .01 || up > .08))
            out.push(`${r.id}: a crossing off the asphalt at ${Math.round(s)} m, ${over.length} corners, `
              + `${Math.min(...over)} to ${Math.max(...over)} m over it`);
          // one of a lane apart from the other way's went on over the grass beside it
          const past = paint.filter(([x, , z]) => Math.abs((x - o.x) * o.tx + (z - o.z) * o.tz) < 3
            && Math.abs(Math.abs((x - o.x) * o.rx + (z - o.z) * o.rz) - half - 1.6) < 1.5);
          if (past.length && !otherOf(T)?.w[sampleOf(T, s)])
            out.push(`${r.id}: a crossing past the road at ${Math.round(s)} m`);
        });
        const by = (l, x, z) => { const n = nearestOn(l.q, x, z); return n && n.d < l.r.w / 2; };
        const onWay = (x, z) => T.onwardLines.some(l => by(l, x, z));
        const roofed = (x, z) => r.tunnels && cutGround(T, routeNearest(T, x, z).s) != null;  // a tunnel's roof
        const lies = (x, z) => inRoad(T, x, z) > .05;
        if (lights.some(p => lies(p.x, p.z) || onWay(p.x, p.z))) out.push(r.id + ': a traffic light on the road');
        const streets = (r.roads || []).filter(x => !x.onward).map(x => [x.w / 2, x.pts.map(q => xzOf(T, q))]);
        lights.filter(p => streets.some(([half, q]) => nearestOn(q, p.x, p.z)?.d < half)).forEach(p =>
          out.push(r.id + ': a traffic light on a street at ' + Math.round(routeNearest(T, p.x, p.z).s) + ' m'));
        const walls = kids.filter(m => m.isMesh && m.material === osmMat);
        if (lights.length || walls.length) out.push('seen:' + r.id);
        for (const m of walls) {
          const p = m.geometry.attributes.position, n = m.geometry.attributes.normal;
          for (let i = 0; i + 1 < p.count; i += 3) {
            const a = [p.getX(i), p.getZ(i)], b = [p.getX(i + 1), p.getZ(i + 1)];
            if (n.getY(i) !== 0 || routeGap(T, a[0], a[1]) > 60) continue;
            const k = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) * 2));
            for (let j = 0; j <= k; j++) {
              const x = a[0] + (b[0] - a[0]) * j / k, z = a[1] + (b[1] - a[1]) * j / k;
              if (!lies(x, z) || roofed(x, z)) continue;
              out.push(r.id + ': a house on the road at ' + Math.round(routeNearest(T, x, z).s) + ' m');
              return;
            }
          }
        }
        """,
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_pavement_of_a_road_going_on_begins_as_wide_as_the_route_s(page: Page, live_server):
    # begun at its whole width, it stood out of Medeu's half a metre wide one as a square step 2.1 m deep with a black
    # end, and short of the small ring's wider one (review, 2026-12-26). On a route that says how wide its shoulders
    # are; none where a street comes in there. It goes on from the end of the route's own, no strip of its bank by the
    # asphalt between the two, and has its kerb's face along its inner edge: Ryskulov's had none past the small ring.
    # Nor does it lie on the asphalt: 9.7 m2 of it stood before the rider at Granfondo's far U-turn
    faults = _faults(
        page,
        live_server,
        """
        if (!r.sides || !T.onwardLines.length) return;
        out.push('seen:' + r.id);
        const O = shouldersOf(T), room = roomBeside(T, W), o = {}, tops = names => {
          const all = kids.filter(m => names.includes(m.name))
            .map(m => surfaceOf(m.geometry.attributes.position.array, m.geometry.index.array));
          return (x, z) => Math.max(...all.map(f => f(x, z) ?? -Infinity));
        };
        const paved = tops(['road', 'onward', 'shoulders', 'onward shoulders']), laid = tops(['onward shoulders']);
        const faces = kids.filter(m => m.name === 'kerbs').map(m => m.geometry.attributes.position);
        const kerbBy = (x, z) => faces.some(P => {
          for (let v = 0; v < P.count; v++) if (Math.hypot(P.getX(v) - x, P.getZ(v) - z) < .3) return true;
          return false;
        });
        for (const l of T.onwardLines) {
          if (r.kerb) [-1, 1].forEach(side => {
            const at = (i, m) => {
              const c = l.q[i - 1], d = l.q[i + 1], L = Math.hypot(d.x - c.x, d.z - c.z), h = (l.r.w / 2 + m) * side;
              return [l.q[i].x - (d.z - c.z) / L * h, l.q[i].z + (d.x - c.x) / L * h];
            };
            let bare = 0, all = 0;
            for (let i = 2; i + 2 < l.q.length; i += 3) {
              if (![i - 1, i, i + 1].every(j => laid(...at(j, .8)) > -Infinity)) continue;
              all++; if (!kerbBy(...at(i, 0))) bare++;
            }
            if (bare > all / 5) out.push(`${r.id}: no kerb by ${bare} of ${all} points of a road going on`);
          });
          const [a, b] = l.q, n = routeNearest(T, a.x, a.z), i = sampleOf(T, n.s);
          if (n.d >= l.r.w / 2) continue;  // a dual road's other half going on: by that half's own shoulder
          sampleAt(T, n.s, o);
          const ahead = (b.x - a.x) * o.tx + (b.z - a.z) * o.tz > 0;
          [0, 1].forEach(k => {
            // as the route's own is drawn: half the room at most to its way back beside it
            const j = ahead ? k : 1 - k, had = Math.min(O[j][i], room[j][i] / 2), has = l.sides[k][0].wide;
            if (has && Math.abs(has - had) > .4) out.push(`${r.id}: ${has.toFixed(1)} m from ${had} at ${n.s | 0}`);
            let strip = 0;
            for (let d = 0; has && had && d <= 5; d += .5) {  // back from there, along the route's own
              const s = n.s + (ahead ? -d : d), side = ahead === (k === 1) ? 1 : -1; sampleAt(T, s, o);
              const [by, out1] = [.15, .15 + had / 2].map(m => {
                const off = (halfAt(T, s) + m) * side; return paved(o.x + o.rx * off, o.z + o.rz * off) > -Infinity;
              });
              if (!by && out1) strip++;
            }
            if (strip > 1) out.push(`${r.id}: ${strip / 2} m of bank by the asphalt where it begins, ${n.s | 0}`);
          });
        }
        const asphalt = tops(['onward']);
        for (const m of kids.filter(m => m.name === 'onward shoulders')) {
          const P = m.geometry.attributes.position, I = m.geometry.index.array;
          for (let t = 0; t < I.length; t += 3) {
            const [a, b, c] = [0, 1, 2].map(k => new THREE.Vector3().fromBufferAttribute(P, I[t + k]));
            const n = routeNearest(T, a.x, a.z); if (n.d > 40) continue;  // by the route, not down the avenue
            let on = 0;
            for (let i = 1; i < 6; i++) for (let j = 1; i + j < 7; j++) {
              const p = a.clone().addScaledVector(b.clone().sub(a), i / 7).addScaledVector(c.clone().sub(a), j / 7);
              if (Math.abs(asphalt(p.x, p.z) - p.y) < .5) on++;
            }
            const lies = on / 15 * b.sub(a).cross(c.sub(a)).length() / 2;
            if (lies > .2) out.push(`${r.id}: ${lies.toFixed(1)} m2 of pavement on the asphalt at ${n.s | 0}`);
          }
        }
        """,
    )
    assert not faults, faults
