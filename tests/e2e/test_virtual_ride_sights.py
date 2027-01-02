"""The sights of the routes round Almaty (#741, objects/): the devil by the checkpoint that ends Ushkonyr's road and the
gate beside him, the filling station the city's cyclists meet at, its footbridges by their kinds, a sight that is drawn
and told nobody of, and what moves in life: a lift's cabins, a Ferris wheel, a chimney's smoke."""

import math
import re

import pytest
from playwright.sync_api import Page

from tests import trainer_page
from tests.e2e.test_virtual_ride import _STILL, _trainer_in_its_menu

pytestmark = pytest.mark.scenes

# lowOver(T, o, mid): what of o hangs over the route's road under the 4.5 m a lorry takes, or stands within half a metre
# of its edge, but for `mid` metres either side of its middle
OPENED = """() => {
  if (!scene) { // a browser without 3D still builds the scene
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
  window.lowOver = (T, o, mid = 0) => {
    const v = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3(), o1 = {}; let low = null;
    o.updateMatrixWorld(true);
    o.traverse(m => {
      const g = m.geometry, p = g && g.attributes.position, count = p ? (g.index || p).count : 0;
      const corner = (i, to) => to.fromBufferAttribute(p, g.index ? g.index.getX(i) : i).applyMatrix4(m.matrixWorld);
      // along each side of its triangles, a metre at a step: a deck that is one long bar has no corner over the road
      for (let i = 0; !low && i < count; i++) {
        corner(i, a); corner(i % 3 === 2 ? i - 2 : i + 1, b);
        for (let j = 0, steps = Math.ceil(a.distanceTo(b)); !low && j < steps; j++) {
          v.lerpVectors(a, b, j / steps);
          const n = routeNearest(T, v.x, v.z), up = v.y - n.y;
          if (n.d >= halfAt(T, n.s) + .5 || up >= 4.5) continue;
          sampleAt(T, n.s, o1); if (Math.abs((v.x - o1.x) * o1.rx + (v.z - o1.z) * o1.rz) < mid) continue;
          low = up.toFixed(1) + ' m up, ' + n.d.toFixed(1) + ' m aside';
        }
      }
    });
    return low;
  };
}"""

# Every route that passes a sight of the type, built with what stands round it, and what a check finds wrong with that
# sight: `check` is the body of a function of (T, lm, G, out) -- lm the sight's data, G its group as drawn, out the
# faults, a list to push to; it returns false of a sight that is not what it checks.
SIGHTS = """async ([type, check]) => {
  const f = new Function('T', 'lm', 'G', 'out', check), out = [], passed = [];
  for (const r of ROUTES) {
    if (!nearLandmarks(buildTrack(r)).some(l => l.type === type)) continue;
    await surroundingsOf(r);
    const { T, lms } = buildWorld(r);
    scenery.updateMatrixWorld(true);
    lms.filter(l => l.type === type && !l.of).forEach(lm => {
      const G = scenery.children.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z), faults = [];
      if (!G) faults.push('not drawn'); else if (f(T, lm, G, faults) !== false) passed.push(r.id);
      faults.forEach(x => out.push(r.id + ', ' + lm.name + ': ' + x));
    });
  }
  return [passed, out];
}"""


def _opened(page: Page, live_server, lang: str = "en") -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang={lang}")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(OPENED)


def _check(page: Page, live_server, type_: str, check: str) -> None:
    _opened(page, live_server)
    passed, faults = page.evaluate(SIGHTS, [type_, check])
    assert not faults, faults
    assert passed, "no route has what this checks"


@pytest.mark.django_db(transaction=True)
def test_the_devil_by_the_checkpoint_is_seen_by_whoever_rides_up_to_the_turn(page: Page, live_server):
    """(the maintainer, 2026-12-25) a devil by the booth where Ushkonyr's road is shut, plain to see and not huge: a
    man's height, in the grass off the road, and nothing between him and a rider's eyes over the last 60 m to the turn,
    where the rider looks ahead."""
    check = """
    const devil = G.children.find(o => o.name === 'devil'), foot = devil.getWorldPosition(new THREE.Vector3());
    const tall = new THREE.Box3().setFromObject(devil.userData.parts.head).max.y - foot.y;
    if (Math.abs(tall - 1.9) > .05) out.push('the devil is ' + tall.toFixed(2) + ' m tall');
    const near = routeNearest(T, foot.x, foot.z), off = near.d - halfAt(T, near.s);
    if (off < 1 || off > 25) out.push('the devil ' + off.toFixed(1) + ' m off the road');
    const others = scenery.children.filter(o => o !== G).concat(G.children.filter(o => o !== devil));
    const ray = new THREE.Raycaster(), eye = new THREE.Vector3(), face = foot.clone(), turn = turnPoints(T)[0];
    ray.camera = camera; face.y += 1.6;
    for (let s = turn - 60; s <= turn; s += 6) {
      const o = sampleAt(T, s, {}), way = face.clone().sub(eye.set(o.x + o.rx * 2, o.y + 1.75, o.z + o.rz * 2));
      ray.set(eye, way.clone().normalize()); ray.far = way.length() - .3;
      const hit = ray.intersectObjects(others, true)[0];
      if (hit) out.push('the devil is hidden ' + Math.round(turn - s) + ' m before the turn');
      const aside = Math.acos((o.tx * way.x + o.tz * way.z) / Math.hypot(way.x, way.z)) * 180 / Math.PI;
      if (turn - s > 27 && aside > 45) out.push('the devil ' + Math.round(aside) + ' degrees aside');
    }
    """
    _check(page, live_server, "checkpoint", check)


@pytest.mark.django_db(transaction=True)
def test_the_gate_is_shut_across_the_road_that_goes_on_and_leaves_the_route_s_free(page: Page, live_server):
    """The road goes on past the turn and is shut there: the bar lies level a metre over it from side to side, and
    nothing of the checkpoint stands on the route's own road."""
    check = """
    const xz = p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; };
    const side = (p, q, r) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
    const [a, b] = lm.gate.map(xz), cut = (p, q) => side(a, b, p) !== side(a, b, q) && side(p, q, a) !== side(p, q, b);
    const road = T.route.roads.find(r => r.pts.map(xz).some((p, i, line) => i && cut(line[i - 1], p)));
    if (!road) out.push('the gate is across no road');
    else if (Math.hypot(b[0] - a[0], b[1] - a[1]) < road.w - 2) out.push('the bar is shorter than its road is wide');
    // the bar as drawn, seen from over it at three places between the gate's ends: it is as thin as a bar is
    const gate = G.children.find(o => o.name === 'gate'), down = new THREE.Vector3(0, -1, 0);
    const asphalt = scenery.children.find(m => m.name === 'roads').geometry; // levelled into its slope (#802)
    const top = surfaceOf(asphalt.attributes.position.array, asphalt.index.array);
    const ray = new THREE.Raycaster(), tops = [.25, .5, .75].map(f => {
      const x = a[0] + (b[0] - a[0]) * f, z = a[1] + (b[1] - a[1]) * f, land = top(x, z);
      const hits = [0, .03, -.03].flatMap(o => {
        ray.set(new THREE.Vector3(x + o, land + 4, z + o), down); return ray.intersectObject(gate, true);
      });
      if (!hits.length) return null;
      const up = hits[0].point.y - land;
      if (up < .7 || up > 1.8) out.push('the bar ' + up.toFixed(2) + ' m over the road');
      return hits[0].point.y;
    });
    if (tops.includes(null)) out.push('no bar from side to side');
    else if (Math.abs(tops[0] - tops[2]) > .02) out.push('the bar slopes');
    const low = lowOver(T, G); if (low) out.push(low);
    """
    _check(page, live_server, "checkpoint", check)


@pytest.mark.django_db(transaction=True)
def test_the_station_the_cyclists_meet_at_leaves_the_road_free_and_its_canopy_is_high(page: Page, live_server):
    """Its canopy, its pumps, its prices and the pole bent toward the road: none over the road a rider is on, and a
    lorry passes under the canopy between its frames."""
    check = """
    if (!lm.arches) return false; // another make of station
    const low = lowOver(T, G); if (low) out.push(low);
    const canopy = G.children.find(o => o.name === 'canopy');
    const up = new THREE.Vector3(0, 1, 0), ray = new THREE.Raycaster();
    const ring = lm.outline.map(p => proj(p[0], p[1], T.origin)), at = (f, g) => ['x', 'z'].map(k =>
      (ring[0][k] * (1 - f) + ring[1][k] * f) * (1 - g) + (ring[3][k] * (1 - f) + ring[2][k] * f) * g);
    for (let i = 1; i < lm.arches; i++) for (const g of [.15, .5, .85]) { // between two frames, across its depth
      const [x, z] = at(i / lm.arches, g), hand = .5;
      ray.set(new THREE.Vector3(x, terrainH(T, x, z) + hand, z), up);
      const hit = ray.intersectObject(canopy, true)[0], high = hit ? hit.distance + hand : 0;
      if (high < 4.5) out.push(hit ? 'the canopy ' + high.toFixed(1) + ' m high' : 'no canopy over its ground');
    }
    """
    _check(page, live_server, "fuel", check)


@pytest.mark.django_db(transaction=True)
def test_a_restaurant_on_a_bend_leaves_the_road_free_and_shows_it_its_name(page: Page, live_server):
    """Its walls stand right at the road's edge, level with it; its name is on the wall the riders see, its balcony
    over that wall and its roof over the balcony."""
    check = """
    const low = lowOver(T, G); if (low) out.push(low);
    G.updateMatrixWorld(true);
    let name = null; G.traverse(o => { if (o.isMesh && o.material.userData.printed) name = o; });
    if (!name) { out.push('no name on it'); return true; }
    const at = name.getWorldPosition(new THREE.Vector3()), q = routeNearest(T, at.x, at.z), o = sampleAt(T, q.s, {});
    const face = new THREE.Vector3(0, 0, 1).applyQuaternion(name.getWorldQuaternion(new THREE.Quaternion()));
    if ((face.x * (o.x - at.x) + face.z * (o.z - at.z)) / q.d < .8) out.push('its name looks away from the road');
    if (at.y < o.y + 1 || at.y > o.y + lm.h) out.push('its name ' + (at.y - o.y).toFixed(1) + ' m over the road');
    // seen from the road: a wall, over it the balcony's rails, over them the roof's edge
    const ray = new THREE.Raycaster(), seen = up => {
      ray.set(new THREE.Vector3(o.x, o.y + up, o.z), new THREE.Vector3(at.x - o.x, 0, at.z - o.z).normalize());
      const hit = ray.intersectObject(G, true)[0]; return hit ? hit.distance : Infinity;
    };
    const wall = seen(lm.h / 2), rail = seen(lm.h + .22 + 1), roof = seen(lm.h + .22 + lm.floor.h + .5);
    if (Math.abs(wall - rail) > .5 || roof > wall) out.push(`wall ${wall}, rail ${rail}, roof ${roof} m off`);
    """
    _check(page, live_server, "restaurant", check)


@pytest.mark.django_db(transaction=True)
def test_the_royal_tulip_s_lit_name_stands_whole_on_its_roof_clear_of_its_round_tower(page: Page, live_server):
    check = """
    if (!lm.rotunda) return true;
    const tower = proj(...lm.rotunda.at, T.origin), at = new THREE.Vector3(); G.updateMatrixWorld(true);
    const board = G.children.find(m => m.geometry.type === 'BoxGeometry'), { width } = board.geometry.parameters;
    const roofs = G.children.filter(m => m !== board), ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
    for (let u = -width / 2; u <= width / 2; u += 1) {
      const d = board.localToWorld(at.set(u, 0, 0)), off = Math.hypot(d.x - tower.x, d.z - tower.z) - lm.rotunda.r;
      if (off < 1) { out.push(`its board ${off.toFixed(1)} m off the tower`); return; }
      ray.set(d.clone(), down); // past the block's end it hung 9 m out in the air
      const roof = ray.intersectObjects(roofs, true).some(h => h.distance < 6);
      if (!roof) { out.push(`no roof under its board, ${u}`); return; }
    }
    // the tower's wall is its own all round: the block's rounded corner stood before one half of it
    const p = G.children[0].geometry.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const off = Math.hypot(p.getX(i) + lm.x - tower.x, p.getZ(i) + lm.z - tower.z) - lm.rotunda.r;
      if (off < .5) { out.push(`the block's corner ${off.toFixed(1)} m from the tower`); return; }
    }
    """
    _check(page, live_server, "building", check)


@pytest.mark.django_db(transaction=True)
def test_a_footbridge_that_is_a_sight_leaves_the_road_free(page: Page, live_server):
    _check(page, live_server, "footbridge", "const low = lowOver(T, G); if (low) out.push(low);")


@pytest.mark.django_db(transaction=True)
def test_a_footbridge_of_every_kind_goes_over_the_road_and_leaves_it_free(page: Page, live_server):
    """A bridge of the route's own (route.over) and one that is a sight are drawn by one figure: at the places of
    Granfondo's four footbridges, each kind both ways."""
    _opened(page, live_server)
    drawn, faults = page.evaluate(
        """() => {
        const r = ROUTES.find(r => r.id === 'granfondo'), plain = r.over, W = r.width, track = buildTrack(r);
        const out = [], drawn = {};
        const check = (T, o, what) => {
          const low = lowOver(T, o), mid = new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3());
          drawn[what] = (drawn[what] || 0) + 1;
          if (low) out.push(what + ': ' + low);
          if (routeNearest(T, mid.x, mid.z).d > W) out.push(what + ': not over the road');
        };
        // a mast stands beside the road: how far along its bridge the last place before the road is
        const beside = b => {
          const q = along(b.pts.map(p => xzOf(track, p)), 1);
          return Math.max(0, q.findIndex(p => routeNearest(track, p.x, p.z).d < W / 2 + 2) - 1) / (q.length - 1);
        };
        for (const kind of Object.keys(FOOTBRIDGES)) {
          r.over = plain.map(b => ({ ...b, kind, mast: beside(b) }));
          const { T } = buildWorld(r);
          // the route's own: not a sight's off it, as the cable-stayed one over Al-Farabi where Granfondo has left it
          const middle = b => {
            const [p, q] = b.pts.map(p => xzOf(T, p)); return { x: (p.x + q.x) / 2, z: (p.z + q.z) / 2 };
          };
          const own = []; scenery.traverse(o => {
            if (o.name !== 'footbridge') return;
            const c = new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3());
            if (r.over.map(middle).some(m => Math.hypot(m.x - c.x, m.z - c.z) < 20)) own.push(o);
          });
          own.forEach(o => check(T, o, kind + ", the route's"));
          r.over.forEach(b => {
            const { x, z } = xzOf(T, b.pts[0]), sight = { ...b, type: 'footbridge', x, z };
            check(T, addLandmark(new THREE.Group(), sight, T, null, null), kind + ', a sight');
          });
        }
        r.over = plain;
        return [drawn, out];
    }"""
    )
    assert not faults, faults
    kinds, ways = ("arch", "bow", "cable", "hanging", "truss"), ("a sight", "the route's")
    assert drawn == {f"{kind}, {way}": 4 for kind in kinds for way in ways}, drawn


@pytest.mark.django_db(transaction=True)
def test_a_quiet_sight_is_drawn_and_told_nobody_of(page: Page, live_server):
    """A billboard, a bridge by a greater sight ("quiet"): it stands by the road, and neither the line under the route
    cards, nor the map in the corner, nor the ride says a word of it -- on every route of its map, or on those it names
    alone."""
    _trainer_in_its_menu(page, live_server, lang="en")
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    seen = page.evaluate(
        f"""() => {{
            phase = 'race'; paused = true;
            const {{ T, lms }} = world, shown = lms.filter(l => l.dist <= 700 && !l.of), lm = shown[0];
            const own = LANDMARKS.find(l => l.lat === lm.lat && l.lon === lm.lon && l.name === lm.name);
            const g = $('#mini').getContext('2d'), fill = g.fillRect, sight = rideHooks.sight;
            const look = quiet => {{
                own.quiet = quiet; lms.forEach(l => {{ if (l.lat === lm.lat && l.lon === lm.lon) l.quiet = quiet; }});
                const told = new Set(); let marks = 0;
                g.fillRect = (...a) => {{ marks++; fill.apply(g, a); }}; drawMini(); g.fillRect = fill;
                rideHooks.sight = l => told.add(l.name); lms.forEach(l => {{ l.toldPass = null; }});
                for (let s = 0; s < T.L; s += 20) {{ me.s = s; me.v = 8; stepRide(1 / 60, {_STILL}, 0); }}
                rideHooks.sight = sight; renderMenu();
                return [$('#routeSights').textContent.includes(lm.name), told.has(lm.name), marks];
            }};
            const drawn = scenery.children.some(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z);
            const plain = look(undefined), quiet = look(true), here = look(['center']), there = look(['medeu']);
            return {{ drawn, plain, quiet, here, there }};
        }}"""
    )
    in_line, in_ride, marks = seen["plain"]
    assert in_line and in_ride and seen["drawn"], seen
    assert seen["quiet"] == seen["here"] == [False, False, marks - 1], seen
    assert seen["there"] == seen["plain"], seen


@pytest.mark.django_db(transaction=True)
def test_a_house_round_a_fountain_or_at_a_named_place_stands(page: Page, live_server):
    """A sight clears the house on its spot, which it is drawn for. A place draws nothing and a fountain plays between
    houses: a block of flats round a yard's fountain was gone, and the cafe and the substation told of by name."""
    _trainer_in_its_menu(page, live_server)
    kept = page.evaluate(
        """() => { const T = buildTrack(ROUTES[0]), x = T.maxX + 2000, z = T.maxZ + 2000; // far from any road
            const ring = [[-20, -20], [20, -20], [20, 20], [-20, 20]].map(([a, b]) => [x + a, z + b]);
            const house = { cx: x, cz: z, r: 28, h: 9, ring };
            return ['building', 'place', 'fountain'].map(type =>
                addOSMBuildings(new THREE.Group(), T, [{ type, x, z, r: 3 }], { list: [house] }, () => 0)); }"""
    )
    assert kept == [0, 1, 1]


# the Central loop, its cable car and its wheel, and where each cabin of theirs is t seconds on, in metres
MOVING = """() => {
  const { T, lms, ticks } = buildWorld(ROUTES.find(r => r.id === 'center')), M = new THREE.Matrix4();
  const of = type => {
    const lm = lms.find(l => l.type === type);
    return [lm, scenery.children.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z)];
  };
  const [lift, L] = of('cablecar'), [wheel, F] = of('wheel');
  const cabins = L.children.find(m => m.name === 'cabins'), at = L.children.find(m => m.isLineSegments).geometry;
  const wires = [], P = at.attributes.position, end = i => new THREE.Vector3().fromBufferAttribute(P, i);
  for (let i = 0; i < P.count; i += 2) wires.push(new THREE.Line3(end(i), end(i + 1)));
  const boxes = F.children.filter(m => m.geometry && m.geometry.type === 'BoxGeometry' && m.position.y > 1);
  const places = t => {
    ticks.forEach(tick => tick(t));
    return {
      lift: Array.from({ length: cabins.count }, (_, k) => {
        cabins.getMatrixAt(k, M); return new THREE.Vector3().setFromMatrixPosition(M);
      }),
      wheel: boxes.map(m => m.position.clone()), upright: boxes.every(m => !m.rotation.x && !m.rotation.z),
    };
  };
  const off = p => Math.min(...wires.map(w => w.closestPointToPoint(p, true, new THREE.Vector3()).distanceTo(p)));
  const a = places(5000), b = places(5010), went = key => a[key].map((p, i) => p.distanceTo(b[key][i]));
  const turn = places(5000 + 16 * 60 * ((wheel.h || 30) - 2.4) / 60), up = a.lift.map((p, i) => b.lift[i].y - p.y);
  return {
    cabins: [cabins.count, lift.cabins], ten: went('lift'), speed: lift.speed, off: Math.max(...a.lift.map(off)),
    up: up.filter(y => y > 1).length, down: up.filter(y => y < -1).length,
    next: a.lift.slice(1).map((p, i) => p.distanceTo(a.lift[i])), upright: a.upright && b.upright,
    round: Math.max(...went('wheel')), back: Math.max(...a.wheel.map((p, i) => p.distanceTo(turn.wheel[i]))),
  };
}"""


@pytest.mark.django_db(transaction=True)
def test_a_lift_s_cabins_go_round_on_its_cables_and_a_ferris_wheel_turns(page: Page, live_server):
    """They hung still (the maintainer, 2026-12-26). The cabins go up one cable and down the other at the lift's speed,
    as many as it has, as far apart all the way; a wheel turns once in the time its rim takes at MEGA's pace, its
    cabins upright."""
    _opened(page, live_server)
    got = page.evaluate(MOVING)
    assert got["cabins"] == [17, 17], got
    ten = sorted(got["ten"])[4:]  # but for those that turned round at a station or passed a pylon meanwhile
    assert ten == [pytest.approx(10 * got["speed"], abs=0.5)] * len(ten), got
    assert got["off"] < 2.7 and got["up"] >= 7 and got["down"] >= 7, (
        got
    )  # inside a station off the cables' ends by 2.6 m
    assert max(got["next"]) - sorted(got["next"])[4] < 6, got
    assert got["upright"] and 1.5 < got["round"] < 2.5 and got["back"] < 0.1, got


# the power station's chimneys over the Industrial Zone and the smoke out of each: where every puff is t seconds on and
# how large, [x, y, z, half] from its own chimney's mouth, metres
SMOKE = """() => {
  const { lms, ticks } = buildWorld(ROUTES.find(r => r.id === 'industrialka')), M = new THREE.Matrix4();
  const lm = lms.find(l => l.type === 'chimneys' && l.smoke);
  const G = scenery.children.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z);
  const { mouths } = G.userData.smoke, puffs = G.children.filter(m => m.name === 'smoke');
  const at = t => {
    ticks.forEach(tick => tick(t));
    return puffs.map(m => mouths.map(([x, y, z], k) => {
      m.getMatrixAt(k, M); const e = M.elements; return [e[12] - x, e[13] - y, e[14] - z, e[0]];
    }));
  };
  const now = at(5000), then = at(5001);
  return { stacks: lm.stacks.length, wind: lm.smoke, each: puffs.map(m => m.count), now, then, again: at(5000) };
}"""


@pytest.mark.django_db(transaction=True)
def test_a_chimney_s_smoke_rises_and_goes_off_with_the_wind(page: Page, live_server):
    """What moves over and over in life moves in the ride (the maintainer, 2026-12-27: a chimney that smokes). Out of
    every mouth all along, up and with the wind it is told, swelling, by the site's time: the same for every rider."""
    _opened(page, live_server)
    got = page.evaluate(SMOKE)
    assert got["again"] == got["now"] and got["each"] == [got["stacks"]] * len(got["each"]), got
    east, south = got["wind"]
    for k in range(got["stacks"]):
        now, then = ([puff[k] for puff in at] for at in (got["now"], got["then"]))
        assert min(math.hypot(x, y, z) for x, y, z, _ in now) < 12, "a puff by the mouth at any moment"
        far = max(now, key=lambda p: p[0] * east + p[2] * south)
        assert far[1] > 25 and math.hypot(far[0], far[2]) > 40, far
        went = [(a, b) for a, b in zip(now, then, strict=True) if b[1] > a[1]]  # but one born anew meanwhile
        assert len(went) >= len(now) - 1, (now, then)
        for a, b in went:
            assert (b[0] - a[0]) * east + (b[2] - a[2]) * south > 0 and b[3] > a[3], (a, b)


@pytest.mark.django_db(transaction=True)
def test_a_ride_s_frames_move_the_lift_s_cabins(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { routeSel = 'center'; startRace(); }")
    page.wait_for_function("() => phase === 'countdown' && world && world.route.id === 'center'", polling=50)
    where = """() => {
      let m = null; scenery.traverse(o => { if (o.name === 'cabins') m = o; });
      return Array.from(m.instanceMatrix.array.slice(12, 15));
    }"""
    first = page.evaluate(where)
    page.wait_for_timeout(500)
    page.evaluate("() => drawFrame(16)")
    then = page.evaluate(where)
    assert sum((a - b) ** 2 for a, b in zip(first, then, strict=True)) ** 0.5 > 1, (first, then)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("type_", ["sign", "memorial"])
def test_a_place_s_sign_is_read_each_time_the_road_goes_by_it(page: Page, live_server, type_):
    """(the maintainer, 2026-12-26) the kumis board on the way up to Ushkonyr showed its back: "it should stand along
    the road, then it is read on the way there and on the way back". A place's sign by the road has its words turned to
    the rider 12 m before it on every pass, not as in a mirror; a U-turn's, the ride's own, is read coming to it."""
    check = """
    if (lm.told === 'ahead' || (lm.type === 'memorial' && !lm.board)) return false;
    const passes = []; let near = 0;
    for (let i = 0; i < T.N; i++) {
      const d = Math.hypot(T.X[i] - lm.x, T.Z[i] - lm.z); if (d > 15) continue;
      const last = passes[passes.length - 1];
      if (!last || T.D[i] - last.to > 200) passes.push({ s: T.D[i], d, to: T.D[i] });
      else { last.to = T.D[i]; if (d < last.d) { last.d = d; last.s = T.D[i]; } }
    }
    if (!passes.length) return false; // told from afar
    const faces = [], corners = [0, 1, 2].map(() => new THREE.Vector3()), [a, b, c] = corners;
    G.traverse(m => {
      if (!m.isMesh) return;
      const many = Array.isArray(m.material), { index, attributes: { position }, groups } = m.geometry;
      (many ? groups : [{ start: 0, materialIndex: 0 }]).forEach(({ start, materialIndex }) => {
        const mat = many ? m.material[materialIndex] : m.material;
        if (!mat.map || !mat.userData.printed) return;
        const corner = k => index ? index.getX(start + k) : start + k;
        corners.forEach((v, k) => v.fromBufferAttribute(position, corner(k)).applyMatrix4(m.matrixWorld));
        faces.push({ at: a.clone(), way: b.clone().sub(a).cross(c.clone().sub(a)).normalize() });
      });
    });
    passes.forEach(({ s }) => {
      const o = sampleAt(T, s - 12, {}), eyes = new THREE.Vector3(o.x, o.y + 1.5, o.z);
      const seen = Math.max(...faces.map(f => eyes.clone().sub(f.at).normalize().dot(f.way)));
      if (!(seen > .3)) out.push('its words are turned away at km ' + (s / 1000).toFixed(2));
    });"""
    _check(page, live_server, type_, check)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_every_word_painted_in_the_world_is_in_the_page_s_language(page: Page, live_server, lang):
    """(#804) the Alpen Rose's board and the pine's were in English for everyone, the arch of a thousand years in Kazakh
    and Russian: whatever language a board has in life, it is drawn in the page's. A logo stands as it is, and so does
    the arch's Kazakh wing."""
    _opened(page, live_server, lang)
    said = page.evaluate(
        """() => {
            const said = new Set(), fill = CanvasRenderingContext2D.prototype.fillText, seen = new Set();
            CanvasRenderingContext2D.prototype.fillText = function (text, ...at) {
                said.add(String(text)); return fill.call(this, text, ...at); };
            // one sight of every type, and each that tells anything but its name by languages, whatever it calls it
            const words = l => (JSON.stringify({ ...l, names: 0 }).match(/{"ru":.*?}/g) || []).join();
            for (const r of ROUTES) {
                const T = buildTrack(r);
                for (const l of nearLandmarks(T)) {
                    const key = l.type + words(l); if (seen.has(key)) continue; seen.add(key);
                    addLandmark(new THREE.Group(), { ...l, ele: 0 }, T, null, () => 0);
                }
            }
            buildWorld(ROUTES.find(r => r.id === 'flower-kitties')); // a kids' map's plates and signposts
            return [...said];
        }"""
    )
    cyrillic, latin = "[\u0400-\u04ff]", "[A-Za-z]"
    own, foreign = (latin, cyrillic) if lang == "en" else (cyrillic, latin)
    assert sum(bool(re.search(own, word)) for word in said) > 20, said
    # a road sign's own word is the same in every country
    kept = {*trainer_page.LOGOS, "STOP", "\u0410\u041b\u041c\u0410\u0422\u042b-1000 \u0416\u042b\u041b"}
    assert [word for word in said if re.search(foreign, word) and word not in kept] == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_village_s_greeting_fills_its_oval_board_and_stays_in_it(page: Page, live_server, lang):
    """(#804, review) Two rows were written at one size whatever stood in them, the Kazakh ones at two thirds of what
    the oval has room for. How far the letters' corners reach: 1 is the oval's own line."""
    _opened(page, live_server, lang)
    reach = page.evaluate(
        """() => {
            const rows = [], fill = CanvasRenderingContext2D.prototype.fillText;
            CanvasRenderingContext2D.prototype.fillText = function (text, x, y, most) {
                const m = this.measureText(text), { width: w, height: h } = this.canvas, down = y - h / 2;
                const tall = Math.max(m.actualBoundingBoxAscent - down, m.actualBoundingBoxDescent + down);
                rows.push(Math.hypot(Math.min(m.width, most) / 2 / (w * .46), tall / (h * .43)));
                return fill.call(this, text, x, y, most); };
            const T = buildTrack(ROUTES.find(r => r.id === 'olympus')), lm = nearLandmarks(T).find(l => l.board?.text);
            addLandmark(new THREE.Group(), { ...lm, ele: 0 }, T, null, () => 0);
            return Math.max(...rows);
        }"""
    )
    assert 0.86 < reach < 0.98


@pytest.mark.django_db(transaction=True)
def test_the_lower_mudflow_dam_lets_a_lane_through_on_either_side_of_its_middle_wall(page: Page, live_server):
    """(the maintainer's film of the way down from the Big Almaty Lake, 2026-12-26) The road goes through the dam by two
    openings, a lane to each: over either nothing hangs lower than a lorry is high, each is as wide as the film shows
    it -- the road was one opening's width for both --, the wall between them stands clear of a rider's line, and the
    sign on its foot faces those who come down."""
    check = """
    const HALF = .9, low = lowOver(T, G, HALF), wall = lowOver(T, G), at = new THREE.Vector3(), o = {};
    if (low) out.push('over a lane: ' + low);
    if (!wall) out.push('no wall between the lanes');
    const [mid] = T.walls, opening = halfAt(T, routeNearest(T, mid.x, mid.z).s) - mid.half;
    const rider = sampleAt(T, routeNearest(T, mid.x, mid.z).s, o).line - HALF;
    if (rider < .8) out.push('a rider ' + rider.toFixed(2) + ' m from the wall');
    if (Math.abs(opening - 6) > .5) out.push('an opening ' + opening.toFixed(1) + ' m wide');
    const sign = G.getObjectByName('keepRight'); sign.getWorldPosition(at);
    sampleAt(T, routeNearest(T, at.x, at.z).s, o);
    const face = new THREE.Vector3(0, 0, 1).applyQuaternion(sign.getWorldQuaternion(new THREE.Quaternion()));
    if (Math.abs(face.x * o.tx + face.z * o.tz) < .95) out.push('the sign stands edgeways');
    const dam = G.getObjectByName('dam'), box = new THREE.Box3().setFromObject(dam);
    if (box.max.y - o.y < 13) out.push('its crest ' + (box.max.y - o.y).toFixed(1) + ' m over the road');
    """
    _check(page, live_server, "checkdam", check)


@pytest.mark.django_db(transaction=True)
def test_a_dam_the_land_s_heights_know_lies_on_them_and_hangs_nowhere(page: Page, live_server):
    """Its faces come down into the land all round. Medeu's stood 150 m over a slope the land's heights had already, and
    its lower edge hung 80 m in the air over the gorge, black from beneath (the maintainer's ride, #802). Its stair and
    terraces lie on them."""
    check = """
    if (!lm.terraces || T.route.id !== 'medeu') return false; // other routes see it past the edge of their land
    G.updateMatrixWorld(true);
    const sheet = G.children.find(o => o.isMesh && o.geometry.index && o.geometry.type === 'BufferGeometry');
    const q = sheet.geometry.attributes.position, sides = new Map(), at = new THREE.Vector3();
    const I = sheet.geometry.index.array;
    const edge = (a, b) => { const k = Math.min(a, b) + ' ' + Math.max(a, b); sides.set(k, (sides.get(k) || 0) + 1); };
    for (let i = 0; i < I.length; i += 3) { edge(I[i], I[i + 1]); edge(I[i + 1], I[i + 2]); edge(I[i + 2], I[i]); }
    const rim = [...sides].filter(([, n]) => n === 1).flatMap(([k]) => k.split(' ').map(Number));
    const place = i => at.fromBufferAttribute(q, i).applyMatrix4(sheet.matrixWorld);
    const { ground } = scenery.children.find(m => m.name === 'land').userData;
    const over = Math.max(...rim.map(i => place(i).y - ground(at.x, at.z)));
    if (over > 1) out.push('its edge hangs ' + over.toFixed(1) + ' m over the land');
    // its crest's road, stair and terraces lie on it
    const face = surfaceOf([...Array(q.count).keys()].flatMap(i => place(i).toArray()), I);
    const stands = G.children.filter(o => o !== sheet).map(o => {
      const v = o.geometry.attributes.position, rows = [...Array(v.count).keys()];
      return Math.max(...rows.map(i => {
        at.fromBufferAttribute(v, i).applyMatrix4(o.matrixWorld);
        return at.y - Math.max(face(at.x, at.z) ?? -Infinity, ground(at.x, at.z));
      }));
    });
    if (stands.length < 10 || Math.max(...stands) > 4) out.push('over it: ' + stands.map(y => y.toFixed(1)).join(' '));
    """
    _check(page, live_server, "dam", check)


@pytest.mark.django_db(transaction=True)
def test_a_cable_car_s_station_stands_in_the_land_clear_of_the_road_and_takes_its_cabins_in(page: Page, live_server):
    """Medeu's (#802): its terrace's walls go down into the land all round and keep off the road, and its cabins turn
    over the terrace, not through it, inside their gallery."""
    check = """
    if (!lm.station || T.route.id !== 'medeu') return false;
    const low = lowOver(T, G); if (low) out.push(low);
    const { ground } = scenery.children.find(m => m.name === 'land').userData, at = new THREE.Vector3();
    const wall = G.children.find(o => o.name === 'terrace'), q = wall.geometry.attributes.position;
    const corners = Array.from({ length: q.count }, (_, i) => wall.localToWorld(at.fromBufferAttribute(q, i)).clone());
    const top = Math.max(...corners.map(p => p.y));
    corners.filter(p => p.y < top - .5 && p.y > ground(p.x, p.z) - .5).slice(0, 2)
      .forEach(p => out.push('its wall ends ' + (p.y - ground(p.x, p.z)).toFixed(1) + ' m over the land'));
    const off = Math.min(...corners.map(p => { const n = routeNearest(T, p.x, p.z); return n.d - halfAt(T, n.s); }));
    if (off < 4) out.push('its wall ' + off.toFixed(1) + ' m off the road');
    const cabins = G.children.find(o => o.name === 'cabins'), M = new THREE.Matrix4(); let seen = 0;
    for (let t = 0; t < 400; t++) {
      G.userData.tick(t);
      for (let i = 0; i < cabins.count; i++) {
        cabins.getMatrixAt(i, M); at.setFromMatrixPosition(M);
        if (Math.hypot(at.x, at.z) > 12) continue;
        seen++; const over = at.y - 4.2 + G.position.y - (top - 1);
        if (over < .5 || over > 6) { out.push('a cabin ' + over.toFixed(1) + ' m over the terrace'); return true; }
      }
    }
    if (!seen) out.push('no cabin comes to it');
    """
    _check(page, live_server, "cablecar", check)


@pytest.mark.django_db(transaction=True)
def test_the_rink_over_medeu_shows_its_front_to_the_riders_coming_up(page: Page, live_server):
    """A plain grey oval before (#802): its tower bears the rink's name to them, over the wall the panel; a gallery
    before it, seven masts round it, all clear of the road and down in the land."""
    check = """
    if (T.route.id !== 'medeu') return false;
    const low = lowOver(T, G); if (low) out.push(low);
    const { ground } = scenery.children.find(m => m.name === 'land').userData, at = new THREE.Vector3();
    const o = sampleAt(T, 12618, {}), names = G.children.filter(m => m.material?.userData.printed);
    const seen = names.some(m => {
      const face = new THREE.Vector3(0, 0, 1).applyQuaternion(m.getWorldQuaternion(new THREE.Quaternion()));
      m.getWorldPosition(at); const d = Math.hypot(o.x - at.x, o.z - at.z);
      return at.y > o.y + 30 && (face.x * (o.x - at.x) + face.z * (o.z - at.z)) / d > .8;
    });
    if (!seen) out.push('its name is not seen from 12618 m');
    const front = G.children.find(m => m.name === 'front'), q = front.geometry.attributes.position, by = new Map();
    for (let i = 0; i < q.count; i++) { // the lowest corner over each place: its foot, or the panel's, on its blocks
      front.localToWorld(at.fromBufferAttribute(q, i)); const k = at.x.toFixed(1) + ' ' + at.z.toFixed(1);
      by.set(k, Math.min(by.get(k) ?? Infinity, at.y - ground(at.x, at.z)));
    }
    const over = [...by.values()].filter(y => y > -.3 && y < 10);
    if (over.length) out.push('its front ends ' + Math.max(...over).toFixed(1) + ' m over the land');
    if (lm.masts.length !== 7) out.push(lm.masts.length + ' masts');
    """
    _check(page, live_server, "rink", check)
