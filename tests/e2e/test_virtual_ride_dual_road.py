"""A one-way route on one half of a dual road (js/roadside.js "other"): its other half past the median, up on a flyover
of its own or down the route's cuttings with it; the route's own flyovers and its cuttings under several roofs
(js/surroundings.js); and what stands by such a road: rails, walls, trees, houses, traffic lights."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride_roadside import _road

pytestmark = pytest.mark.scenes

# A ring 2.5 km round, ridden clockwise: 800 m east along its north side, half a circle, back along its south side, half
# a circle; a point every 20 m, so a place on the north side is a point's number times 20 m. Its road lies a metre over
# the land's slope and, `up` metres at each point, over that. Its other half is outside it, on the rider's left
RING = """line => {
  const pts = [], R = 150, half = (x, a0) => {
    for (let k = 0; k < 24; k++) {
      const a = a0 + Math.PI * k / 24; pts.push([x + R * Math.cos(a), R * Math.sin(a)]);
    }
  };
  for (let x = 0; x < 800; x += 20) pts.push([x, -R]);
  half(800, -Math.PI / 2);
  for (let x = 800; x > 0; x -= 20) pts.push([x, R]);
  half(0, Math.PI / 2);
  const up = %(up)s, where = line(...pts);
  // the corners a mesh is drawn by: a ribbon keeps those of the samples it is not drawn at too
  window.drawnOf = name => named(name).flatMap(m => {
    const all = corners(m); return [...new Set(m.geometry.index.array)].map(i => all[i]);
  });
  // what of them lies between two places along the road, by the road there; and how far they reach
  window.between = (all, s0, s1) => all.map(by).filter(p => p.s > s0 && p.s < s1);
  window.reachOf = all => ['off', 'up'].map(k => range(all, k).map(v => Math.round(v * 100) / 100));
  // how far the ground so many metres right of the road's edge lies over the land's own slope: a metre, by its road
  window.overSlope = (s, off) => {
    const { ground } = named('land')[0].userData, o = sampleAt(T, s, {}), a = halfAt(T, s) + off;
    const x = o.x + o.rx * a, z = o.z + o.rz * a; return ground(x, z) - (900 + x * .02 + z * .05);
  };
  return {
    oneway: true, width: 14, lanes: 4, sides: [[0, 2, 3]],
    pts: pts.map(([x, z], i) => [...where[i], 901 + x * .02 + z * .05 + up(i)]), ...(%(more)s)(line),
  };
}"""
LOOK = "{ lanes: 4, c: '#667744', by: 2 }"


def _ring(page: Page, live_server, more: str, up: str = "() => 0") -> None:
    _road(page, live_server, RING % {"more": more, "up": up})


def _near(value, within=0.12):
    return pytest.approx(value, abs=within)


@pytest.mark.django_db(transaction=True)
def test_the_other_half_lies_past_the_median_as_wide_as_its_places_say_and_nowhere_it_runs_apart(
    page: Page, live_server
):
    _ring(page, live_server, f"() => ({{ other: [[0, 2, 14, {LOOK}], [20, 10, 10], [28, null], [34, 2, 12]] }})")
    found = page.evaluate("""() => {
      const left = name => drawnOf(name).map(by).filter(p => p.side < 0 && p.off > -1), out = {};
      const near = (all, s) => all.filter(p => Math.abs(p.s - s) < 3);
      for (const s of [200, 500, 620, 740]) {
        out[s] = ['road', 'median', 'shoulders'].map(name => near(left(name), s))
          .map((all, k) => (k === 1 ? all : all.filter(p => p.off > .5))) // the route's own road ends at nought
          .map(all => (all.length ? reachOf(all) : null));
      }
      out.across = Math.max(...named('fills').flatMap(m => {
        const all = corners(m).map(by), three = m.geometry.index.array;
        return Array.from({ length: three.length / 3 }, (_, k) => [0, 1, 2].map(j => all[three[k * 3 + j]]))
          .filter(t => t.every(p => p.side < 0 && p.s > 400 && p.s < 740))
          .map(t => range(t, 'off')[1] - range(t, 'off')[0]);
      }));
      return out;
    }""")
    road, median, shoulders = found["200"]  # half way between its first two places
    assert road[0] == [_near(6), _near(18)] and road[1] == [_near(0.06, 0.02)] * 2, found["200"]
    assert median[0] == [_near(0), _near(6)] and shoulders[0] == [_near(18), _near(20)], found["200"]
    assert found["500"][0][0] == [_near(10), _near(20)], found["500"]  # as wide as said on to where it runs apart
    road, median, shoulders = found["620"]
    assert road is None and median is None and shoulders[0] == [_near(2)] * 2, found["620"]  # its own again
    assert found["740"][0][0] == [_near(2), _near(14)], found["740"]
    assert 0.5 < found["across"] < 7, found["across"]  # no bank across its lanes where it goes its own way


@pytest.mark.django_db(transaction=True)
def test_a_ring_s_road_is_as_wide_on_both_sides_of_its_line(page: Page, live_server):
    # 14 m wide, 10 m for 200 m from its line and from 120 on to its last point, a stretch short of the line
    _ring(page, live_server, "() => ({ narrow: [[0, 10, 10, 2], [120, 127, 10, 2]] })")
    assert page.evaluate("T.route.pts.length") == 128
    halves = page.evaluate("[-30, -16, -8, -2, 0, 2, 8, 30, 230].map(s => halfAt(T, (s + T.L) % T.L))")
    assert halves == [5] * 8 + [7]


@pytest.mark.django_db(transaction=True)
def test_what_runs_by_the_other_half_stands_short_of_it_or_beyond_it_and_grows_on_the_median(page: Page, live_server):
    _ring(
        page,
        live_server,
        f"""() => ({{ other: [[0, 4, 12, {LOOK}], [28, null], [32, 1, 12]],
          edges: [
            {{ k: 'posts', side: -1, from: 4, to: 36, off: -.4, every: 5, c: '#ffffff' }},
            {{ k: 'fence', side: -1, from: 4, to: 31, off: 1, past: true, h: 2, c: '#777777' }},
            {{ k: 'wall', side: -1, from: 4, to: 12, off: .5, h: 1, c: '#777777' }},
          ],
          plants: [
            {{ from: 2, to: 38, median: true, grow: [['bush', 20, 0, .4]] }},
            {{ from: 2, to: 26, side: -1, grow: [['cypress', 12, 2.5, 5]] }},
          ],
        }})""",
    )
    found = page.evaluate("""() => {
      const grown = k => named('grown').filter(m => m.userData.grows === k).flatMap(corners).map(by), all = {
        posts: named('edgePosts').flatMap(corners).map(by), fence: named('fence').flatMap(corners).map(by),
        wall: named('wall').flatMap(corners).map(by), bush: grown('bush'), cypress: grown('cypress'),
      };
      return Object.fromEntries(Object.entries(all).map(([k, ps]) => [k, {
        n: ps.length, sides: [...new Set(ps.map(p => p.side))], off: range(ps, 'off'), s: range(ps, 's'),
        apart: ps.filter(p => p.s > 565 && p.s < 635).length, narrow: ps.filter(p => p.s > 645).length,
      }]));
    }""")
    assert all(one["sides"] == [-1] and one["n"] > 5 for one in found.values()), found
    assert found["posts"]["off"][1] == _near(3.6), found["posts"]  # .4 m short of the other half, where it is
    assert found["posts"]["off"][0] == _near(0.6) and found["posts"]["narrow"], found["posts"]
    assert found["fence"]["off"] == [_near(17), _near(17)], found["fence"]  # a metre past its far edge
    assert [found[k]["apart"] for k in ("posts", "fence", "bush")] == [0, 0, 0], found  # nothing by what is not there
    assert found["wall"]["off"] == [_near(0.35), _near(0.65)], found["wall"]  # past the route's own edge, on the median
    # on the middle of a median wide enough for them, on a narrower one none; the others past its other half
    assert 1.4 < found["bush"]["off"][0] and found["bush"]["off"][1] < 2.6 and not found["bush"]["narrow"], found
    assert 18.3 < found["cypress"]["off"][0] and found["cypress"]["off"][1] < 21.2, found["cypress"]


@pytest.mark.django_db(transaction=True)
def test_the_other_half_goes_up_onto_a_flyover_of_its_own(page: Page, live_server):
    rows = f"[[0, 6, 12, {LOOK}], [8, 6, 12], [14, 6, 12, null, 6], [22, 6, 12, null, 6], [28, 6, 12], [39, 6, 12]]"
    rail = "{ k: 'rail', side: -1, from: 15, to: 21, off: -.3 }"
    _ring(page, live_server, f"() => ({{ other: {rows}, edges: [{rail}], parapet: .4 }})")
    found = page.evaluate("""() => {
      const road = s => between(drawnOf('road'), s - 4, s + 4), far = s => road(s).filter(p => p.side < 0 && p.off > 5);
      const { ground } = named('land')[0].userData, o = sampleAt(T, 360, {}), at = off => {
        const a = -(halfAt(T, 360) + off); return ground(o.x + o.rx * a, o.z + o.rz * a) - o.y;
      };
      const columns = named('columns').flatMap(corners);
      return {
        up: [100, 220, 360, 500, 700].map(s => range(far(s), 'up')),
        own: range(road(360).filter(p => p.off < .1), 'up'),
        built: [170, 260, 360].map(s => reachOf(between(drawnOf('structures'), s - 3, s + 3))),
        rail: range(between(drawnOf('rails'), 0, 800), 'up'), under: [8, 12, 16].map(at),
        columns: columns.map(by), feet: columns.map(([x, y, z]) => y - ground(x, z)),
      };
    }""")
    assert [up[0] for up in found["up"]] == [_near(v, 0.25) for v in (0.06, 3.06, 6.06, 3.06, 0.06)], found["up"]
    assert found["own"] == [_near(0.06, 0.02)] * 2, found["own"]
    # its sides stand on the ground as far as it is low, and hang under its deck over the open land past that
    low, _, high = found["built"]
    assert low[1][0] < -0.5 and low[0] == [_near(5.8, 0.3), _near(20.2, 0.3)], found["built"]
    assert high[1] == [_near(5.4), _near(6.4)] and high[0] == low[0], found["built"]
    assert all(-0.9 < under < 0.1 for under in found["under"]), found["under"]  # the ground goes on level under it
    assert found["rail"][0] > 6.4, found["rail"]  # what runs by its edge is up there with it
    assert len(found["columns"]) >= 6, found["columns"]
    assert all(c["side"] == -1 and 6 < c["off"] < 20 and 205 < c["s"] < 515 for c in found["columns"]), found["columns"]
    assert all(-0.5 < foot < 0.1 for foot in found["feet"]), found["feet"]


UP = "i => 6 * Math.max(0, Math.min(1, Math.min(i - 8, 28 - i) / 6))"  # from point 8 up to 14, down again from 22 to 28


@pytest.mark.django_db(transaction=True)
def test_under_a_flyover_of_the_route_s_own_the_land_and_its_streets_go_on_as_they_were(page: Page, live_server):
    # the second goes through its bank, 3 m under the road before the bridge begins
    street = "roads: [360, 225].map(x => ({ w: 8, lanes: 2, pts: line([x, -60], [x, -260]) }))"
    more = f"line => ({{ other: [[0, 2, 12, {LOOK}]], bridges: [[12, 24]], FLY {street} }})"
    ask = """() => {
      const { ground } = named('land')[0].userData, beside = (s, off) => {
        const o = sampleAt(T, s, {}), a = halfAt(T, s) + off; return ground(o.x + o.rx * a, o.z + o.rz * a) - o.y;
      };
      const columns = named('columns').flatMap(corners).map(by);
      return {
        land: [100, 360, 700].map(s => beside(s, 6)), slope: [16, 45, 80].map(off => overSlope(360, off)),
        sides: reachOf(between(drawnOf('structures'), 300, 420)),
        // the street where it goes under both halves
        street: range(between(drawnOf('roads'), 300, 420).filter(p => (p.side < 0 ? p.off < 14 : p.off < 0)), 'up'),
        columns: columns.length && [range(columns, 's'), [...new Set(columns.map(p => p.side))].sort()],
        // over the streets, 8 m wide
        shoulders: [360, 225].flatMap(s => [-1, 1].map(k =>
          between(drawnOf('shoulders'), s - 3, s + 3).filter(p => p.side === k).length)),
        median: [360, 225].map(s => range(between(drawnOf('median'), s - 3, s + 3), 'up')),
      };
    }"""
    _ring(page, live_server, more.replace("FLY", "flyovers: [[8, 28]],"), UP)
    found = page.evaluate(ask)
    assert found["land"][1] < -5 and all(-1.5 < found["land"][k] < 0.1 for k in (0, 2)), found["land"]
    assert found["slope"] == [_near(1, 0.3)] * 3, found["slope"]  # nor raised after it further off
    assert found["sides"][0] == [_near(0.1, 0.4), _near(14.3, 0.4)], found["sides"]  # its bridge as wide as both halves
    assert found["street"][1] < -5, found["street"]  # on the land it lay on, not up onto the bridge
    (s0, s1), sides = found["columns"]
    assert 240 < s0 < s1 < 480 and sides == [-1, 1], found["columns"]
    # what runs along it up there goes on over both streets, its shoulders and its median broken at none
    assert all(found["shoulders"]) and found["median"] == [[_near(0.02, 0.01)] * 2] * 2, found
    # a bridge alone has the land and the street up at its road, as every route's before had
    _ring(page, live_server, more.replace("FLY", ""), UP)
    plain = page.evaluate(ask)
    assert plain["land"][1] > -2 and plain["street"][1] > -1 and plain["columns"] == 0, plain
    assert plain["shoulders"] == [0] * 4, plain  # which meet its road there


@pytest.mark.django_db(transaction=True)
def test_a_street_sunk_under_a_flyover_lies_between_walls_as_deep_as_its_data_says(page: Page, live_server):
    """As Zhansugurov by the small ring: the route 6 m up, a street on the land under it, another sunk under both."""
    more = f"""line => ({{
      other: [[0, 2, 12, {LOOK}]], bridges: [[12, 24]], flyovers: [[8, 28]],
      under: [{{ w: 22, pts: line([360, -34], [360, -58], [360.7, -120], [360.7, -180], [360, -242], [360, -266])
        .map((p, i) => [...p, [0, 0, 5.6, 5.6, 0, 0][i]]) }}],
      roads: [{{ w: 22, pts: line([360, -242], [360, -330]) }}, {{ w: 7, pts: line([300, -190], [420, -190]) }},
        {{ w: 7, pts: line([420, -130], [372.2, -130]) }}], // the last ends by its wall
    }})"""
    _ring(page, live_server, more, UP)
    found = page.evaluate("""() => {
      const { ground } = named('land')[0].userData, over = ([x, y, z]) => ({ x, z, up: y - ground(x, z) });
      const [road, street, deck] = ['underpasses', 'roads', 'ramps'].map(name => drawnOf(name).map(over));
      const high = all => range(all, 'up');
      const crossing = all => high(all.filter(p => Math.hypot(p.x - 360, p.z + 190) < 11));
      const { deep } = T.underCuts[0], by = name => between(drawnOf(name), 350, 370);
      const off = ([x, z]) => Math.min(...deep.slice(1).map((p, i) => segDist(x, z, deep[i].x, deep[i].z, p.x, p.z)));
      // the sides of the boxes the land leaves out: their two ends and the middle between them
      const sides = holesOf(T, T.route.width).filter(h => h[2] === 'under').flatMap(([a, b]) => [-1, 0, 1].flatMap(u =>
        [-1, 1].map(v => [a.x + a.z * u * b.x - a.w * v * b.y, a.y + a.w * u * b.x + a.z * v * b.y])));
      return {
        depths: [-89, -120, -150, -180, -250].map(z => high(road.filter(p => Math.abs(p.z - z) < 1.6))),
        open: [0, -10.8, 10.8, 13].map(x => overHole(T, 360.5 + x, -150)), past: Math.max(...sides.map(off)) - 11,
        wide: Math.max(...road.filter(p => Math.abs(p.z + 150) < 1.6).map(p => Math.abs(p.x - 360.7))),
        // the street going on begins on its asphalt, no land between the two
        gap: Math.min(...street.filter(p => p.z < -243).map(p => -p.z)) - Math.max(...road.map(p => -p.z)),
        across: crossing(street), deck: crossing(deck), median: high(by('median')),
        // the tops of its walls under that street, 7 m wide, and beside it
        walls: [[0, 3.4], [4.5, 10]].map(([a, b]) => high(drawnOf('cuttings').map(over)
          .filter(p => Math.abs(p.z + 190) >= a && Math.abs(p.z + 190) < b))[1]),
        end: high(drawnOf('cuttings').map(over).filter(p => p.x > 366 && Math.abs(p.z + 130) < 4 && p.up > -3)),
        shoulders: [-1, 1].map(k => by('shoulders').filter(p => p.side === k).length),
      };
    }""")
    half, *foot, end = found["depths"]
    assert half == [_near(-2.8, 0.4)] * 2 and foot == [[_near(-5.6, 0.25)] * 2] * 3, found["depths"]
    assert end == [_near(0.04)] * 2, found["depths"]  # up on the land again
    assert found["open"] == [True, True, True, False] and found["past"] < 0.475, found  # up to its walls' outer faces
    assert found["wide"] == _near(11.3), found["wide"]  # and its asphalt under their feet: no slit along them
    assert found["gap"] <= 0, found["gap"]
    assert found["across"] == [_near(0.1, 0.2)] * 2, found["across"]  # the street over it on the land, on a deck
    assert found["deck"] == [_near(-0.6, 0.25), _near(1.1, 0.25)], found["deck"]  # and between parapets
    assert found["walls"] == [_near(-0.3, 0.1), _near(0.9, 0.1)], found["walls"]  # none stands across its asphalt
    assert found["end"] == [_near(0.9, 0.1)] * 2, found["end"]  # nor is one let down where a street only ends by it
    # what runs along the route up there goes on over both
    assert all(found["shoulders"]) and found["median"] == [_near(0.02, 0.01)] * 2, found


DOWN = "i => -6.5 * Math.max(0, Math.min(1, Math.min(i - 6, 30 - i) / 5))"  # from point 6 down to 11, up from 25 to 30


@pytest.mark.django_db(transaction=True)
def test_a_cutting_goes_under_several_roofs_open_between_them_and_as_wide_as_both_halves(page: Page, live_server):
    more = f"() => ({{ other: [[0, 2, 12, {LOOK}]], tunnels: [[6, 13, 15, 30, [[20, 22.5]]]] }})"
    _ring(page, live_server, more, DOWN)
    found = page.evaluate("""() => {
      const up = s => sampleAt(T, s, {}).y, roof = s => overTunnel(T, s), spot = (s, off) => {
        const o = sampleAt(T, s, {}); return [o.x + o.rx * off, o.z + o.rz * off];
      };
      // what a rider looking straight up sees over the road, over either half
      const over = (s, off) => {
        const [x, z] = spot(s, off), eye = new THREE.Vector3(x, up(s) + 1, z);
        return new THREE.Raycaster(eye, new THREE.Vector3(0, 1, 0), 0, 20).intersectObjects(named('structures')).length;
      };
      return {
        roofs: [220, 280, 350, 425, 480].map(s => (roof(s) == null ? null : roof(s) - up(s))),
        over: [280, 350, 425].map(s => [over(s, 0) > 0, over(s, -15) > 0]),
        walls: reachOf(between(drawnOf('structures'), 340, 360)),
        // its land is left out over both halves and stands past their walls
        holes: [0, -9, -20, -22.5, 8.5].map(off => overHole(T, ...spot(350, off))),
        beside: [16, 45, 80].map(off => overSlope(350, off)),
        // by the wall it lies on the ground line itself, as the streets on the roofs do
        bench: [280, 350].map(s => named('land')[0].userData.ground(...spot(s, 10)) - cutGround(T, s)),
      };
    }""")
    assert found["roofs"] == [None, _near(6.5), None, _near(6.5), None], found["roofs"]
    assert found["over"] == [[True, True], [False, False], [True, True]], found["over"]
    assert found["walls"][0] == [_near(0.35, 0.3), _near(14.35, 0.3)], found["walls"]
    assert found["walls"][1] == [_near(-0.3, 0.2), _near(7.5, 0.4)], found["walls"]  # from the road up over the rim
    assert found["holes"] == [True, True, True, False, False], found["holes"]
    assert found["beside"] == [_near(1, 0.3)] * 3, found["beside"]  # not let down after the road
    assert found["bench"] == [_near(0)] * 2, found["bench"]


# out 700 m east, a half circle and back along the other half, `apart` metres north of it: a dual road ridden on both
# its halves, 12 m wide each; `up` metres over the land's slope at each point
BOTH = """line => {
  const apart = %(apart)s, pts = [], R = apart / 2;
  for (let x = 0; x < 700; x += 20) pts.push([x, 0]);
  for (let k = 0; k < 8; k++) {
    const a = Math.PI / 2 - Math.PI * k / 8; pts.push([700 + R * Math.cos(a), R * Math.sin(a) - R]);
  }
  for (let x = 700; x >= 0; x -= 20) pts.push([x, -apart]);
  pts.push([-300, -apart], [-300, -300], [-600, -300], [-600, 0], [-300, 0]);
  // down from 200 to 260 m, 6 m deep to 340 and up by 400
  const deep = x => -6 * Math.min(1, Math.max(0, Math.min((x - 200) / 60, (400 - x) / 60)));
  const up = %(up)s, where = line(...pts);
  return {
    oneway: true, width: 12, lanes: 3, sides: [[0, .5, 2]], tunnels: %(tunnels)s,
    pts: pts.map(([x, z], i) => [...where[i], 901 + x * .02 + z * .05 + up(i)]),
  };
}"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("way", ["back along its other half", "one half, the other told"])
def test_two_halves_go_down_one_cutting_with_piers_between_them_and_no_wall(page: Page, live_server, way):
    # Al-Farabi's underpass at Dostyk by the race's film (2026-12-28): a wall stood between its halves up to the street
    if way.startswith("back"):
        up = "i => deep((i < 43 ? i : 78 - i) * 20)"
        _road(page, live_server, BOTH % {"apart": 16, "up": up, "tunnels": "[[10, 13, 17, 20], [58, 61, 65, 68]]"})
        at = {"roof": 300, "open": [230, 370]}
    else:
        _ring(page, live_server, f"() => ({{ other: [[0, 4, 12, {LOOK}]], tunnels: [[6, 13, 17, 30]] }})", DOWN)
        at = {"roof": 300, "open": [240, 370]}
    found = page.evaluate(
        """({ roof, open }) => {
      const eye = new THREE.Raycaster(), all = named('structures');
      // what a rider meets looking across the median, so high over their road, towards the other half
      const seen = (s, up) => {
        const o = sampleAt(T, s, {});
        eye.set(new THREE.Vector3(o.x, o.y + up, o.z), new THREE.Vector3(-o.rx, 0, -o.rz));
        eye.far = halfAt(T, s) + 4;
        return eye.intersectObjects(all).length > 0;
      };
      const share = (s0, s1, up) => {
        const at = Array.from({ length: (s1 - s0) * 2 }, (_, k) => seen(s0 + k / 2, up));
        return at.filter(Boolean).length / at.length;
      };
      const right = open.map(s => {
        const o = sampleAt(T, s, {}); eye.far = 12;
        eye.set(new THREE.Vector3(o.x, o.y + 1, o.z), new THREE.Vector3(o.rx, 0, o.rz));
        return eye.intersectObjects(all).length > 0;
      });
      return { roof: share(roof - 24, roof + 24, 2), open: open.map(s => share(s - 5, s + 5, 2)), right };
    }""",
        at,
    )
    assert found["open"] == [0, 0] and found["right"] == [True, True], found  # a wall on the outer side alone
    assert 0.2 < found["roof"] < 0.5, found  # piers 4 m long, twice as far apart


@pytest.mark.django_db(transaction=True)
def test_no_bank_runs_down_through_a_cutting_s_wall_from_the_half_beside_it(page: Page, live_server):
    # Granfondo at 0.75 km: one half down in the underpass, the other up on the street already, the bank between them
    # stood green along the wall's foot, inside the cutting (2026-12-28)
    up = "i => i > 20 ? 0 : deep(i * 20)"
    _road(page, live_server, BOTH % {"apart": 13.4, "up": up, "tunnels": "[[10, 13, 17, 20]]"})
    found = page.evaluate("""() => {
      const eye = new THREE.Raycaster(), inside = [], level = [];
      for (let s = 205; s < 396; s += 3) {
        const o = sampleAt(T, s, {}), deep = cutGround(T, s) - o.y;
        if (deep < 1 || overTunnel(T, s) != null) continue;
        const over = off => {
          eye.set(new THREE.Vector3(o.x - o.rx * off, o.y + 9, o.z - o.rz * off), new THREE.Vector3(0, -1, 0));
          return eye.intersectObjects(named('fills')).map(h => h.point.y - o.y);
        };
        for (const more of [.05, .2]) if (over(wideHalf(T, s) + more).some(y => y > .3)) inside.push(s);
        level.push(over(wideHalf(T, s) + .6).some(y => y > deep - 1.2));
      }
      return { inside, level: level.filter(Boolean).length / level.length };
    }""")
    assert found["inside"] == [], found
    assert found["level"] > 0.9, found  # the other half's shelf goes on level up to the wall


@pytest.mark.django_db(transaction=True)
def test_the_other_half_s_paved_strip_and_edge_lines_lie_as_its_own_riders_see_them(page: Page, live_server):
    # yellow by the median and white by its right, a paved strip beyond: drawn as the route's own they lay the other way
    # round, the strip along the median (Al-Farabi, 2026-12-28)
    look = "{ lanes: 3, c: '#667744', road: '#101010', edge: ['#ff0000', '#00ff00'], strip: .2 }"
    _ring(page, live_server, f"() => ({{ other: [[0, 2, 14, {look}]] }})")
    found = page.evaluate("""() => {
      const m = named('road').find(r => corners(r).map(by).some(p => p.side < 0 && p.off > 5));
      const map = m.material.map, { position: p, uv } = m.geometry.attributes; map.updateMatrix();
      const pic = map.image, ink = pic.getContext('2d');
      // the picture's colour at each place across it, by how far it lies past the route's edge
      const ends = [m.geometry.index.array[0], m.geometry.index.array[1]].map(i => {
        const v = new THREE.Vector2(uv.getX(i), uv.getY(i)).applyMatrix3(map.matrix);
        return { off: by([p.getX(i), p.getY(i), p.getZ(i)]).off, u: v.x };
      });
      const [a, b] = ends[0].off < ends[1].off ? ends : [ends[1], ends[0]], at = {};
      for (let k = 0; k <= 200; k++) {
        const f = k / 200, x = Math.min(pic.width - 1, Math.max(0, Math.floor((a.u + (b.u - a.u) * f) * pic.width)));
        const [r, g] = ink.getImageData(x, 5, 1, 1).data;
        if (r > 200 && g < 90) at.left = at.left ?? a.off + (b.off - a.off) * f;
        if (g > 200 && r < 90) at.right = at.right ?? a.off + (b.off - a.off) * f;
      }
      return { ...at, from: a.off, to: b.off };
    }""")
    assert (found["from"], found["to"]) == (_near(2), _near(16)), found
    assert found["left"] < 3 and 12 < found["right"] < 14, found  # its strip, a fifth of it, past the white line


@pytest.mark.django_db(transaction=True)
def test_the_ground_stands_over_a_road_that_goes_on_level_into_a_cutting(page: Page, live_server):
    wall = "{ k: 'wall', side: 1, from: 13, to: 24, off: .1, h: 'rim', of: 'ashlar', c: '#8f8a72' }"
    tunnels = "[[6, 17, 18, 30, [], 5], [70, 72, 90, 96, [], 5]]"
    _ring(page, live_server, f"() => ({{ other: [[0, 2, 12, {LOOK}]], tunnels: {tunnels}, edges: [{wall}] }})")
    found = page.evaluate("""() => {
      const wall = between(drawnOf('wall'), 0, 800), rim = s => cutGround(T, s) - sampleAt(T, s, {}).y;
      const top = s => Math.max(...wall.filter(p => Math.abs(p.s - s) < 2).map(p => p.up));
      return {
        rim: [122, 165, 350, 555, 598].map(rim), short: [70, 71, 72, 90].map(i => rim(T.ptS[i])),
        wall: [300, 440].map(s => top(s) - rim(s)), s: range(wall, 's'),
      };
    }""")
    assert found["rim"] == [_near(v, 0.2) for v in (0, 2.5, 5, 2.5, 0)], found["rim"]  # up over 90 m of either end
    assert found["short"] == [_near(v, 0.2) for v in (0, 2.5, 5, 5)], found["short"]  # or by a portal nearer than that
    assert found["wall"] == [_near(1, 0.1)] * 2, found["wall"]  # its wall goes up to the rim, as the cutting's own do
    assert 255 < found["s"][0] and found["s"][1] < 485, found["s"]


@pytest.mark.django_db(transaction=True)
def test_a_river_a_street_and_a_link_leave_its_other_half_s_asphalt_clear(page: Page, live_server):
    # the small ring's seven rivers laid their walls' tops across its other half, a link joining it its parapet, and a
    # street under it came up behind 5 m of grass
    _ring(
        page,
        live_server,
        f"""line => ({{
          other: [[0, 2, 12, {LOOK}]], scenery: 'city', bridges: [[8, 12], [18, 22]],
          water: [{{ w: 10, pts: line([200, -420], [200, 0]) }}],
          under: [{{ w: 8, pts: line([400, -200], [400, -120]) }}],
          over: [{{ w: 8, pts: line([600, -260], [600, -60]) }}],
          roads: [
            {{ w: 8, pts: line([400, -200], [400, -420]) }},
            {{ w: 6, pts: line([600, -260], [640, -250], [700, -200], [720, -165]) }},
          ],
        }})""",
    )
    found = page.evaluate("""() => {
      const top = (name, a, b, own) => range(between(drawnOf(name), 100, 780)
        .filter(p => (p.side < 0 ? p.off > a && p.off < b : p.off < own)), 'up')[1];
      const eye = new THREE.Raycaster(), all = ['underpasses', 'roads', 'land'].flatMap(named), street = [];
      for (let z = -176; z > -410; z--) {
        eye.set(new THREE.Vector3(400, 1000, z), new THREE.Vector3(0, -1, 0));
        const { name } = eye.intersectObjects(all, false)[0].object;
        if (street[street.length - 1] !== name) street.push(name);
      }
      const names = ['channels', 'cuttings', 'ramps'];
      return { on: names.map(n => top(n, 2.3, 13.7, -.3)), past: names.map(n => top(n, 16, 24, -99)), street };
    }""")
    channels, cuttings, ramps = found["on"]
    assert -0.6 < channels < -0.1, found["on"]  # their walls stand under both halves, and end under the asphalt
    assert -0.4 < cuttings < -0.2, found["on"]
    assert ramps is None or ramps < 0, found["on"]
    assert all(top > 0 for top in found["past"]), found["past"]  # past it they come up over the ground
    assert found["street"] == ["underpasses", "roads"], found["street"]


@pytest.mark.django_db(transaction=True)
def test_a_route_says_the_colours_of_its_concrete_and_its_kerbs_and_how_high_its_bridges_sides_are(
    page: Page, live_server
):
    more = """line => ({ bridges: [[12, 14]], tunnels: [[24, 26, 27, 30]], over: [
        { w: 8, pts: line([160, -60], [160, -260]) }, { w: 3, foot: 1, pts: line([400, -60], [400, -260]) },
      ], SAYS })"""
    ask = """() => {
      const colours = name => named(name).map(m => m.material.color.getHexString()), kerbs = drawnOf('kerbs').map(by);
      return {
        structures: colours('structures'), over: colours('overpasses').sort(), piers: colours('piers').length,
        kerbs: [...new Set(colours('kerbs'))], faces: kerbs.length && reachOf(kerbs),
        sides: Math.max(...between(drawnOf('structures'), 245, 275).map(p => p.up)),
      };
    }"""
    _ring(page, live_server, more.replace("SAYS", "concrete: '#747170', kerb: '#c4beb0', parapet: .3"))
    found = page.evaluate(ask)
    assert found["structures"] == ["747170"], found
    assert found["over"] == ["747170", "b9b6ae"] and found["piers"] == 2, found  # a footbridge stays light
    assert found["kerbs"] == ["c4beb0"], found
    # a face up from the road at its edges, from a little under its asphalt to the shoulder's level
    assert found["faces"][0] == [_near(0)] * 2 and found["faces"][1] == [_near(-0.04, 0.02), _near(0.02, 0.02)], found
    assert found["sides"] == _near(0.3), found
    _ring(page, live_server, more.replace("SAYS", ""))
    plain = page.evaluate(ask)
    assert plain["structures"] == ["c2beb4"] and plain["over"] == ["b9b6ae"] and plain["kerbs"] == [], plain
    assert plain["sides"] == _near(1.05), plain


@pytest.mark.django_db(transaction=True)
def test_walls_of_stones_screens_roofs_and_painted_stripes_are_drawn_as_their_stretch_says(page: Page, live_server):
    _ring(
        page,
        live_server,
        """() => ({ edges: [
          { k: 'wall', side: 1, from: 2, to: 8, off: 3, h: 2, thick: .4, of: 'stone', cap: .5, taper: 30, c: '#999' },
          { k: 'pipe', side: 1, from: 10, to: 14, off: 2, h: 1, d: .2, w: .3, c: ['#ffffff', '#111111'] },
          { k: 'screen', side: 1, from: 16, to: 20, off: 2.5, h: 4.5, c: '#a5a49e' },
          { k: 'vault', side: 1, from: 22, to: 28, off: 2, w: 9, h: 6, c: '#b9b8b0' },
          { k: 'hatch', side: 1, from: 30, to: 36, off: .2, w: 2, c: ['#a01010', '#f0f0f0'] },
          { k: 'hatch', side: 1, from: 38, to: 40, off: .2, w: 2, c: ['#f0f0f0', '#101010'], part: .6 },
        ] })""",
    )
    found = page.evaluate("""() => {
      const at = (name, s0, s1) => between(drawnOf(name), s0, s1), out = {}, wall = at('wall', 90, 110);
      const top = p => p.up > 1.6, end = range(at('wall', 38, 44), 'up');
      out.wall = { picture: !!named('wall')[0].material.map, up: range(wall, 'up'), end };
      out.wall.cap = [top, p => p.up < 1].map(which => range(wall.filter(which), 'off')[0]);
      const tones = m => { // its corners' own colours, the darkest and the lightest
        const c = m.geometry.attributes.color; return range(Array.from({ length: c.count }, (_, i) => [c.getX(i)]), 0);
      };
      const posts = named('edgePosts').length;
      out.pipe = { up: range(at('pipe', 220, 260), 'up'), tones: tones(named('pipe')[0]), posts };
      out.screen = named('screen').map(m => {
        const all = corners(m).map(by), clear = m.material.transparent;
        return { clear, off: range(all, 'off'), up: range(all, 'up') };
      });
      const vault = at('vault', 446, 550);
      out.vault = { off: range(vault, 'off'), up: range(vault, 'up'), tones: tones(named('vault')[0]) };
      out.hatch = reachOf(at('hatch', 610, 710));
      out.white = named('hatch').map(m => {
        const pic = m.material.map.image, g = pic.getContext('2d').getImageData(0, 0, pic.width, pic.height).data;
        const px = Array.from({ length: g.length / 4 }, (_, i) => g[i * 4 + 1]); // green: 16 or 240
        return px.filter(v => v > 128).length / px.length;
      });
      return out;
    }""")
    wall = found["wall"]
    assert wall["picture"] and wall["up"][1] == _near(2) and wall["end"][1] < 0.3, (
        wall
    )  # from nothing over its first 30 m
    assert wall["cap"] == [_near(2.65), _near(2.8)], wall  # its top half metre stands out by a hand's breadth
    assert found["pipe"]["up"] == [_near(0.9), _near(1.1)], found["pipe"]
    assert found["pipe"]["tones"][0] < 0.1 and found["pipe"]["tones"][1] == 1 and found["pipe"]["posts"], found["pipe"]
    panels, clear = sorted(found["screen"], key=lambda one: one["clear"])
    assert not panels["clear"] and clear["clear"] and panels["off"][1] == _near(2.5, 0.2), found["screen"]
    assert clear["up"] == [_near(2.97), _near(4.5)] and 1.2 < clear["off"][0] < 1.6, clear  # leaning over the road
    assert found["vault"]["off"] == [_near(2, 0.2), _near(11, 0.2)] and found["vault"]["up"][1] == _near(6), found[
        "vault"
    ]
    assert found["vault"]["tones"][0] < 0.2 < 0.6 < found["vault"]["tones"][1], found["vault"]  # dark at its two ends
    assert found["hatch"] == [[_near(0.2), _near(2.2)], [_near(0.2), _near(0.2)]], found["hatch"]
    # the second colour's stripes the narrower, or so much of it all as their stretch says
    assert found["white"] == [_near(0.27, 0.04), _near(0.4, 0.04)], found["white"]


@pytest.mark.django_db(transaction=True)
def test_trees_stand_between_a_long_house_and_the_road_and_none_in_it(page: Page, live_server):
    _ring(
        page,
        live_server,
        """line => ({
          buildings: [{ h: 9, pts: line([200, -127], [320, -127], [320, -115], [200, -115]), c: '#cccccc' }],
          plants: [{ from: 10, to: 16, side: 1, grow: [['cypress', 12, 4, 9], ['olive', 20, 14, 45]] }],
        })""",
    )
    found = page.evaluate("""() => {
      const of = k => named('grown').filter(m => m.userData.grows === k).flatMap(corners);
      const olive = of('olive'), inside = olive.filter(([x, , z]) => x > 200 && x < 320 && z > -127 && z < -115);
      return { row: of('cypress').length, olive: olive.length, inside: inside.length };
    }""")
    # 12 to a hundred metres of its 120: a circle round the house took in the whole row
    assert found["row"] >= 12 and found["olive"] > 5 and found["inside"] == 0, found


@pytest.mark.django_db(transaction=True)
def test_a_house_goes_only_where_it_stands_on_the_road_or_its_pavement_as_wide_as_they_are_there(
    page: Page, live_server
):
    # each 12 m along the north side's road, 10 m deep, its near wall so many metres past the asphalt (its half 7 m)
    more = f"""line => {{
      const house = (x, side, off) => {{
        const z0 = -150 + side * (7 + off), z1 = z0 + side * 10;
        return {{ h: 6, pts: line([x, z0], [x + 12, z0], [x + 12, z1], [x, z1]), c: '#cccccc' }};
      }};
      return {{ other: [[0, 2, 12, {LOOK}]], buildings: [
        house(100, 1, 3.4), house(200, 1, 1), house(300, -1, 6), house(400, -1, 17), house(500, 1, 9),
      ] }};
    }}"""
    ask = """() => {
      const all = scenery.children.filter(m => m.material === osmMat).flatMap(corners);
      return [100, 200, 300, 400, 500].filter(x => all.some(p => p[0] > x - 1 && p[0] < x + 13));
    }"""
    _ring(page, live_server, more)
    # past its pavement of 3 m, though not 5.5 m off; one on it goes, and one on the other half
    assert page.evaluate(ask) == [100, 400, 500]
    _ring(page, live_server, more.replace(f"other: [[0, 2, 12, {LOOK}]],", "sides: undefined,"))
    assert page.evaluate(ask) == [100, 300, 400, 500]  # a road that says nothing of its shoulders has 2.5 m


@pytest.mark.django_db(transaction=True)
def test_traffic_lights_and_a_bridge_s_piers_stand_beside_both_halves_not_between(page: Page, live_server):
    _ring(
        page,
        live_server,
        f"""line => ({{ other: [[0, 3, 12, {LOOK}]], signals: line([200, -150]), over: [
          {{ w: 8, pts: line([500, -60], [500, -260]) }},
        ] }})""",
    )
    found = page.evaluate("""() => {
      const lamp = new Set(); scenery.traverse(o => {
        if (o.geometry && o.geometry.type === 'CircleGeometry' && o.parent.parent) lamp.add(o.parent);
      });
      const at = o => { const e = o.position; return by([e.x, e.y, e.z]); };
      return { lights: [...lamp].map(at), piers: named('piers').flatMap(corners).map(by) };
    }""")
    lights = sorted((light["side"], round(light["off"], 1)) for light in found["lights"])
    assert lights == [(-1, 16.2), (1, 1.2)], lights
    assert {pier["side"] for pier in found["piers"]} == {-1, 1}, found["piers"]
    # on the median by its middle, or past either half; none in the other half's lanes
    assert all(pier["off"] > 0.4 for pier in found["piers"]), found["piers"]
    assert not [pier for pier in found["piers"] if pier["side"] == -1 and 2.6 < pier["off"] < 15.4], found["piers"]
    assert [pier for pier in found["piers"] if pier["side"] == -1 and pier["off"] < 3], found["piers"]


@pytest.mark.django_db(transaction=True)
def test_an_arch_s_left_post_stands_on_the_median_by_the_middle_of_a_narrow_one(page: Page, live_server):
    _ring(page, live_server, f"() => ({{ other: [[0, 1, 12, {LOOK}], [20, 1, 12], [22, 4, 12], [32, null]] }})")
    found = page.evaluate("""() => [200, 560, 720].map(s => {
      const arch = addArch(scenery, T, s, 'x'); arch.updateMatrixWorld(true);
      const posts = arch.children.filter(m => m.geometry.parameters.height === ARCH.h);
      const at = posts.map(m => by(m.getWorldPosition(new THREE.Vector3()).toArray()));
      return at.sort((a, b) => a.side - b.side).map(p => [p.side, p.off]);
    })""")
    # on a metre of median, on 4 m of it, where its other half runs apart: a metre past its lanes but on the narrow one
    assert [posts[0] for posts in found] == [[-1, _near(0.5)], [-1, _near(1)], [-1, _near(1)]], found
    assert [posts[1] for posts in found] == [[1, _near(1)]] * 3, found


@pytest.mark.django_db(transaction=True)
def test_a_long_route_s_land_leaves_out_the_cuttings_nearest_to_the_camera(page: Page, live_server):
    """Each pixel of the land is tried against every box it leaves out, and a phone's shader has room for 90 of them:
    the small ring has more than twice as many."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    found = page.evaluate("""async () => {
      const r = ROUTES.find(r => r.id === 'small-ring'); await surroundingsOf(r);
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const { T } = buildWorld(r), holes = holesOf(T, r.width), land = scenery.children.find(m => m.name === 'land');
      const sh = { uniforms: {}, vertexShader: '', fragmentShader: '' }; land.material.onBeforeCompile(sh);
      const lands = scenery.children.filter(m => m.material === land.material); // and the fine one by the road
      const { holeA, holeB } = sh.uniforms, eye = new THREE.PerspectiveCamera(), missed = [];
      for (const z of tunnelZones(T)) {
        const o = sampleAt(T, (z.s0 + z.s1) / 2, {}); eye.position.set(o.x, o.y + 2, o.z); eye.updateMatrixWorld();
        lands[0].onBeforeRender(null, null, eye);
        for (const [a, b] of holes) {
          const there = holeA.value.includes(a) && holeB.value.includes(b);
          if (Math.hypot(a.x - o.x, a.y - o.z) < 300 && !there) missed.push(z.s0);
        }
      }
      const idle = lands.filter(m => m.onBeforeRender === THREE.Object3D.prototype.onBeforeRender).length;
      const zones = tunnelZones(T).length, room = holeA.value.length;
      return { all: holes.length, room, missed, zones, lands: lands.length, idle };
    }""")
    assert found["all"] > found["room"] == 90, found
    assert found["zones"] > 5 and found["missed"] == [], found
    assert found["lands"] > 1 and found["idle"] == 0, found  # every piece of the land by the road, cut finer, too


def _built(page: Page, live_server, route: str) -> None:
    """One of the site's own routes, its world built as the page builds it: T, and scenery's meshes"""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(
        """async id => {
      const r = ROUTES.find(r => r.id === id); await surroundingsOf(r);
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      window.T = buildWorld(r).T; scenery.updateMatrixWorld(true);
    }""",
        route,
    )


@pytest.mark.parametrize("route", ["center", "shirokaya-shchel"])
@pytest.mark.django_db(transaction=True)
def test_a_far_half_runs_into_the_road_that_goes_on_from_it_with_no_land_between(page: Page, live_server, route: str):
    # a strip of grass lay across Al-Farabi's far half where the Central loop comes onto it and leaves it (2026-12-26):
    # a half is drawn from a sample of the route to a sample, up to 4 m short of its place
    _built(page, live_server, route)
    joints = page.evaluate("""() => {
      const O = otherOf(T), ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), out = {};
      const met = scenery.children.filter(m => m.isMesh && /^(road|onward|median|land|fills|.*shoulders)/.test(m.name));
      const firsts = T.onwardLines.filter(l => l.r.ahead).map(l => l.q[0]);
      for (let i = 1; i + 1 < T.N; i++) {
        const way = O.w[i] > 0 ? (O.w[i + 1] > 0 ? 0 : 1) - (O.w[i - 1] > 0 ? 0 : 1) : 0;
        const at = (a, f) => {
          const off = edgeOn(T, 0, i) + O.gap[i] + O.w[i] * f;
          return { x: T.X[i] + T.TX[i] * a * way + T.TZ[i] * off, z: T.Z[i] + T.TZ[i] * a * way - T.TX[i] * off };
        };
        const end = at(0, .5);
        if (!way || !firsts.some(q => Math.hypot(q.x - end.x, q.z - end.z) < 12)) continue;
        const names = out[Math.round(T.D[i])] = [];
        for (let a = -4; a <= 8; a += .25) for (const f of [.15, .35, .5, .65, .85]) {
          const p = at(a, f);
          ray.set(new THREE.Vector3(p.x, T.Y[i] + O.up[i] + 3, p.z), down);
          const hit = ray.intersectObjects(met, false)[0], name = hit ? hit.object.name : 'nothing';
          if (!/^(road|onward)$/.test(name)) names.push([a, f, name]);
        }
      }
      return out;
    }""")
    assert len(joints) == {"center": 2, "shirokaya-shchel": 1}[route], joints
    assert not any(joints.values()), joints


@pytest.mark.parametrize("route", ["small-ring", "medeu", "granfondo", "center"])
@pytest.mark.django_db(transaction=True)
def test_nothing_that_stands_by_a_road_of_many_widths_stands_on_it(page: Page, live_server, route: str):
    """Walls, parapets, fences, streets, banks, posts, houses, trees: of each piece its corners and its middle. Its land
    goes down its cuttings' walls and is left out over them by its shader (the every-route tests see to that). On either
    half of the small ring; and on Medeu, whose traffic lights and arch stood by a road 9 m wide on Dostyk's 14 (the
    maintainer, 2026-12-26: one street, one look)."""
    _built(page, live_server, route)
    found = page.evaluate("""() => {
      const none = new Float32Array(T.N), v = new THREE.Vector3(), M = new THREE.Matrix4();
      const other = otherOf(T) || { w: none, up: none }, on = {};
      const land = scenery.children.filter(m => m.name.startsWith('land'));
      const own = ['road', 'onward', 'median', 'hatch', 'relief'];
      const look = (m, x, y, z) => {
        const n = routeNearest(T, x, z), far = onOther(T, x, z, -.6), i = sampleOf(T, n.s);
        // a tree by the far half stands past its shoulder
        const by = n.d - wholeEdge(T, 0, i), left = (x - T.X[i]) * T.TZ[i] - (z - T.Z[i]) * T.TX[i] > 0;
        const shoulder = left && other.w[i] && by > 0 && by < other.by[i] - .1;
        if (shoulder && m.name === 'trunks') (on.shoulder ||= []).push(n.s);
        if (!far && n.d > halfAt(T, n.s) - .6) return;
        if (!far && T.onwardOn && T.onwardOn[i] === ON_ONWARD) return; // the road going on is drawn there, not its own
        // a link comes down onto the other half's flyover there, its deck's side with it
        if (/^overpass/.test(m.name) && far && other.up[sampleOf(T, n.s)] > 0) return;
        const up = y - n.y - (far ? other.up[sampleOf(T, n.s)] : 0);
        if (up > .15 && up < 3.5) (on[m.name || m.type] ||= []).push([Math.round(n.s), +up.toFixed(2)]);
      };
      let seen = 0;
      scenery.traverse(m => {
        if (!m.isMesh || land.includes(m) || own.includes(m.name)) return;
        const p = m.geometry.attributes.position, ix = m.geometry.index; seen++;
        if (m.isInstancedMesh) {
          for (let i = 0; i < m.count; i++) {
            m.getMatrixAt(i, M); v.set(0, .5, 0).applyMatrix4(M).applyMatrix4(m.matrixWorld); look(m, v.x, v.y, v.z);
          }
          return;
        }
        for (let k = 0; k + 2 < (ix ? ix.count : p.count); k += 3) {
          const corner = i => v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld).toArray();
          const c = [k, k + 1, k + 2].map(j => corner(ix ? ix.getX(j) : j));
          [...c, [0, 1, 2].map(j => (c[0][j] + c[1][j] + c[2][j]) / 3)].forEach(q => look(m, ...q));
        }
      });
      return { on: Object.fromEntries(Object.entries(on).map(([k, all]) => [k, all.slice(0, 5)])), seen };
    }""")
    assert found["seen"] > 40 and found["on"] == {}, found


@pytest.mark.django_db(transaction=True)
def test_a_dual_road_goes_on_past_where_its_route_turns_off_it_level_with_its_median_rail_and_trees(
    page: Page, live_server
):
    # the Eastern Bypass ended in the grass at Shirokaya Shchel's turn up to the mountains (the maintainer, 2026-12-26).
    # Its halves go straight on where the ring bends away, the far one on land 0.9 m lower
    grow = "{ side: 1, from: 200, to: 500, grow: [['cypress', 10, 4, 9]] }"
    rail = "{ k: 'rail', side: -1, off: .35, c: '#b4b9bd' }"
    ahead = "lanes: 4, onward: true, ahead: true, median: '#667744'"
    more = f"""line => ({{
      other: [[0, 4, 12, {LOOK}], [36, null]],
      roads: [
        {{ w: 14, pts: line([760, -150], [1100, -150], [1500, -150]), {ahead}, edges: [{rail}], plants: [{grow}] }},
        {{ w: 12, pts: line([720, -167], [1100, -167], [1500, -167]), {ahead} }},
      ],
    }})"""
    _ring(page, live_server, more)
    found = page.evaluate("""() => {
      const [own, far] = T.onwardLines, ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), o = {};
      const hit = (x, z, names) => {
        ray.set(new THREE.Vector3(x, 1500, z), down);
        const at = ray.intersectObjects(names.flatMap(named))[0]; return at ? at.point.y : null;
      };
      const roads = ['road', 'onward'], xs = [840, 1000, 1200, 1400], land = named('land')[0];
      const metal = named('rails').flatMap(corners).filter(p => p[0] > 900), road = x => hit(x, -150, roads);
      return {
        apart: xs.map(x => hit(x, -167, roads) - road(x)),
        median: xs.map(x => hit(x, -159, ['onward shoulders']) - road(x)),
        rail: [Math.max(...metal.map(p => p[0])), ...range(metal.map(p => ({ z: p[2] })), 'z'),
          ...range(metal.map(p => ({ up: p[1] - road(p[0]) })), 'up')],
        trees: named('grown').flatMap(corners).map(p => [p[0], p[2] + 143]),
        dashes: [named('onward')[0].geometry.attributes.uv.getY(0) * 9, routeNearest(T, own.q[0].x, own.q[0].z).s],
        holes: Array.from({ length: 90 }, (_, k) => 720 + k)
          .filter(s => { sampleAt(T, s, o); return hit(o.x, o.z, roads) == null; }),
      };
    }""")
    assert found["apart"] == [_near(0, 0.03)] * 4, found
    assert found["median"] == [_near(0.02, 0.05)] * 4, found
    assert found["rail"][0] > 1480 and found["rail"][1:3] == [_near(-157.4, 0.3)] * 2, found
    assert found["rail"][3] > -0.7 and _near(0.75, 0.3) == found["rail"][4], found
    trees = found["trees"]  # thirty of them, from 200 m of it on to 500, four to nine metres off its right edge
    assert len(trees) == pytest.approx(30, abs=3), trees
    assert all(955 < x < 1265 and 3.4 < off < 9.6 for x, off in trees), trees
    assert found["dashes"][0] == _near(found["dashes"][1], 0.05), found  # its dashes go on in step
    assert found["holes"] == [], found
