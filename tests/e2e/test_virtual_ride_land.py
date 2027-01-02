"""The land of a route cut finer by its road, on a relief of its own (js/land.js, js/world.js gridsOf): it lies as that
relief says, meets the coarser land and the map's relief round it with no step, and never stands through the road."""

import pytest
from playwright.sync_api import Page

pytestmark = pytest.mark.scenes

# A loop on a hill of its own, on Almaty's map: its relief a grid 300 m fine whose heights the function `hill` gives,
# with a detail 60 m fine along the road alone, a metre and a half over it so that a height read off it shows
HILL = """() => {
  const lat0 = 43.3, lon0 = 76.75, KY = 111195, KX = 81000;
  const waves = (lat, lon) => Math.sin((lat - lat0) * 150) * Math.cos((lon - lon0) * 110);
  window.hill = (lat, lon) => 900 + 150 * waves(lat, lon) + 4000 * (lon - lon0);
  const grid = (la, dla, nr, lo, dlo, nc) => ({ lat: [la, dla, nr], lon: [lo, dlo, nc] });
  const at = k => {
    const a = k / 40 * Math.PI, lat = 43.29 + .006 * Math.sin(a), lon = 76.79 + .009 * Math.cos(a);
    return [lat, lon, hill(lat, lon) + 2];
  };
  const pts = Array.from({ length: 80 }, (_, k) => at(k));
  const relief = grid(43.34, -.0027, 38, 76.73, .0037, 34);
  const fine = grid(43.302, -.00054, 45, 76.773, .00074, 47);
  const node = k => hill(43.34 - Math.floor(k / 34) * .0027, 76.73 + k % 34 * .0037);
  relief.h = Array.from({ length: 38 * 34 }, (_, k) => node(k));
  fine.spans = [];
  for (let i = 0; i < 45; i++) {
    let run = null, last = 0;
    for (let j = 0; j < 47; j++) {
      const lat = 43.302 - i * .00054, lon = 76.773 + j * .00074, h = hill(lat, lon) + 1.5;
      if (!pts.some(p => Math.hypot((p[0] - lat) * KY, (p[1] - lon) * KX) < 330)) { run = null; continue; }
      if (run) run.push(h - last); else fine.spans.push(run = [i, j, h]);
      last = h;
    }
  }
  relief.detail = [fine];
  ROUTES.push({
    id: 'hill-test', city: 'almaty', name: 'hill', names: { en: 'hill' }, desc: '', loop: true, width: 7, lanes: 2,
    scenery: 'gorge', origin: { lat: 43.29, lon: 76.79 }, pts, trees: { firs: [] }, relief, fine: 6,
    land: { tones: [[600, '#a39a66'], [1200, '#7c8650']], by: [[0, '#a0965f', '#93866a', '#a79a7a']] },
  });
  if (!scene) {
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
}"""


def _page(page: Page, live_server) -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")


@pytest.mark.django_db(transaction=True)
def test_a_route_s_own_relief_is_its_ground_and_meets_the_map_s_round_it(page: Page, live_server):
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test'), T = buildWorld(r).T, own = r.relief;
      const near = [], far = [], step = [];
      const ground = scenery.children.find(o => o.name === 'land').userData.ground;
      // the ground past the road's bench: the detail's along the road, the relief's further off, both the hill's
      for (let k = 0; k < 300; k++) {
        const o = sampleAt(T, T.D[Math.floor(k / 300 * T.N)], {}), a = 30 + k % 10 * 60;
        const x = o.x + o.rx * a, z = o.z + o.rz * a, { lat, lon } = unproj(x, z, T.origin);
        if (nearest(T, x, z).d < a - 1) continue;
        (a <= 90 ? near : a > 330 ? far : []).push(Math.abs(ground(x, z) - hill(lat, lon)));
      }
      for (let j = 1; j < own.lon[2] - 1; j++) { // the far relief across its own edge: the map's there
        const p = proj(own.lat[0], own.lon[0] + (j + .5) * own.lon[1], T.origin);
        step.push(Math.abs(farReliefAt(T, p.x, p.z - .5) - farReliefAt(T, p.x, p.z + .5)));
      }
      const along = Array.from(own.detail[0].h), known = along.filter(h => !Number.isNaN(h)).length;
      return {
        near: Math.max(...near), far: Math.max(...far), step: Math.max(...step), known, all: along.length,
        reliefs: scenery.children.filter(o => o.name === 'relief').length,
      };
    }""")
    assert found["reliefs"] == 2  # its own over the map's
    assert 0 < found["known"] < found["all"]  # the detail is the road's surroundings alone
    assert found["near"] < 3, found
    assert found["far"] < 9, found
    assert found["step"] < 5, found


@pytest.mark.django_db(transaction=True)
def test_the_land_cut_finer_by_the_road_has_no_gap_and_never_stands_through_the_road(page: Page, live_server):
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      // a rink whose level ground reaches out past the fine cells: by Medeu's the land had a slit 21 m high to the sky
      const ice = Array.from({ length: 12 }, (_, k) => k / 6 * Math.PI)
        .map(a => [43.29 + .0004 * Math.sin(a), 76.7972 + .0008 * Math.cos(a)]);
      LANDMARKS.push({ id: 'rink-test', type: 'rink', city: 'almaty', name: 'rink', names: { en: 'rink' }, ice,
        lat: 43.29, lon: 76.7972, r: 70, routes: ['hill-test'] });
      const T = buildWorld(ROUTES.find(x => x.id === 'hill-test')).T;
      const land = scenery.children.find(o => o.name === 'land'), ground = land.userData.ground;
      const near = scenery.children.filter(o => o.name === 'land near');
      const out = { pieces: near.length, edges: 0, gap: 0, over: -Infinity, off: 0 };
      const all = near.flatMap(m => Array.from(m.geometry.attributes.position.array)), of = n => i => all[i * 3 + n];
      const b = { count: all.length / 3, getX: of(0), getY: of(1), getZ: of(2) };
      // the coarse cells cut finer are left out of the coarse land, no others: 6 indexes a cell
      const { widthSegments: nx, heightSegments: nz } = land.geometry.parameters, left = land.geometry.index.count / 6;
      const k = Math.sqrt(near.reduce((sum, m) => sum + m.geometry.index.count, 0) / 6 / (nx * nz - left));
      out.whole = Number.isInteger(k) && k >= 5;
      // every corner of the fine cells on the coarse ones left beside them lies on their plane
      const plain = new THREE.Mesh(land.geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
      const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
      for (let i = 0; i < b.count; i += 7) {
        ray.set(new THREE.Vector3(b.getX(i), 5000, b.getZ(i)), down);
        const hit = ray.intersectObject(plain)[0];
        if (hit) { out.edges++; out.gap = Math.max(out.gap, Math.abs(hit.point.y - b.getY(i))); }
      }
      for (let i = 0; i < b.count; i += 11) { // the ground everything stands on is the land as drawn
        out.off = Math.max(out.off, Math.abs(ground(b.getX(i), b.getZ(i)) - b.getY(i)));
      }
      for (let s = 0, o = {}; s < T.L; s += 3) { // under the road and its shoulders the ground lies below them
        sampleAt(T, s, o);
        for (let a = -6; a <= 6; a++) out.over = Math.max(out.over, ground(o.x + o.rx * a, o.z + o.rz * a) - o.y);
      }
      return out;
    }""")
    assert found["whole"], found
    assert found["pieces"] > 1, found  # each drawn only when in view
    assert found["edges"] > 20, found
    assert found["gap"] < 0.02, found
    assert found["off"] < 0.02, found
    assert found["over"] < 0, found


@pytest.mark.django_db(transaction=True)
def test_the_strips_of_a_car_park_that_only_touch_lie_at_one_level_by_the_road(page: Page, live_server):
    # by 15.85 km of Medeu the strips of two car parks, each levelled by itself, stood in terraces, the far one 5 m over
    # or under the next behind a green wall: seen from above each is one car park, level with the road beside it (#802)
    _page(page, live_server)
    heights = page.evaluate("""async () => {
      const r = ROUTES.find(x => x.id === 'medeu');
      await surroundingsOf(r);
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const T = buildWorld(r).T, roads = scenery.children.find(m => m.isMesh && m.name === 'roads').geometry;
      const top = surfaceOf(roads.attributes.position.array, roads.index.array);
      // across the one on the right of the way down and the three strips of the one on its left, over the road
      const lots = [[11, 14, 17, 20, 23, 26], [-13, -18, -21, -25, -28, -33]];
      return [15850, 15866].flatMap(s => lots.map(across => {
        const o = sampleAt(T, s, {});
        return across.map(a => top(o.x + o.rx * a, o.z + o.rz * a) - o.y);
      }));
    }""")
    for across in heights:
        assert max(across) - min(across) < 0.3, heights
        assert max(abs(y) for y in across) < 1.6, heights


@pytest.mark.django_db(transaction=True)
def test_a_side_road_between_two_at_heights_of_their_own_is_a_ramp(page: Page, live_server):
    # held to the one it met and a step further to the other, it stood in a cliff: 2.8 m by 8.42 km of the big Granfondo
    # ring, between the two ways of the route, 1.5 m by the start of the Central loop (#802); and no cliff where its end
    # lies just past the road it meets: 1.1 m beside Medeu's road by 8.46 km (#802 review). A ramp of 41 % between two
    # roads stays there by 15.84 km
    _page(page, live_server)
    cliffs = page.evaluate("""async () => {
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const found = [];
      for (const id of ['granfondo-big', 'center', 'medeu']) {
        const r = ROUTES.find(x => x.id === id);
        await surroundingsOf(r);
        const T = buildWorld(r).T;
        for (const { r: road, q, cum, ys, yard } of T.levels.values()) {
          if (!road.c && !yard) ys.forEach((y, i) => {
            const up = i ? Math.abs(y - ys[i - 1]) : 0, n = routeNearest(T, q[i].x, q[i].z);
            if (up > .6 && up / (cum[i] - cum[i - 1]) > .45 && n.d < 60) found.push([id, Math.round(n.s), up]);
          });
        }
      }
      return found;
    }""")
    assert cliffs == []


@pytest.mark.django_db(transaction=True)
def test_a_street_along_a_yard_s_edge_is_level_across(page: Page, live_server):
    # one whose edge touched a petrol station's yard was left on the land as it was, its middle metres off the yard: by
    # 7.8 km of the Small ring it leaned by 39 % across (#802 review). On a yard, by another road and by the route's
    # a street has their tilt
    _page(page, live_server)
    leaning = page.evaluate("""async () => {
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const r = ROUTES.find(x => x.id === 'small-ring');
      await surroundingsOf(r);
      const { T } = buildWorld(r), land = scenery.children.find(m => m.name === 'land').userData.ground;
      const all = [...T.levels.values()], yards = all.filter(l => l.yard), streets = all.filter(l => !l.r.c && !l.yard);
      let metres = 0;
      for (const l of streets) l.q.forEach((p, i) => {
        if (!i || !l.loose[i]) return; // levelled
        const was = l.q[i - 1], L = Math.hypot(p.x - was.x, p.z - was.z), by = l.r.w / 2;
        const x = -(p.z - was.z) / L * by, z = (p.x - was.x) / L * by;
        const near = (m, off) => m !== l && nearestOn(m.q, p.x, p.z)?.d < m.r.w / 2 + off;
        if (Math.abs(land(p.x + x, p.z + z) - land(p.x - x, p.z - z)) < .06 * l.r.w) return;
        if (yards.some(m => near(m, 0)) || streets.some(m => near(m, by + 2))) return;
        if (pastRoad(T, p.x, p.z, routeNearest(T, p.x, p.z)) > l.r.w) metres += L;
      });
      return metres;
    }""")
    assert leaning < 30


@pytest.mark.django_db(transaction=True)
def test_side_roads_meet_at_one_height_and_no_bank_lies_on_another_s_asphalt(page: Page, live_server):
    # a side road ending on another by the route took the route's height: the crossroads by the start of the Central
    # loop lay in two storeys 1 m apart, a bank of grass across its asphalt (#802 review)
    _page(page, live_server)
    faults = page.evaluate("""async () => {
      if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const out = [];
      for (const id of ['center', 'granfondo-big']) {
        const r = ROUTES.find(x => x.id === id);
        await surroundingsOf(r);
        const { T } = buildWorld(r), banks = scenery.children.find(m => m.name === 'side banks').geometry;
        const bank = surfaceOf(banks.attributes.position.array, banks.index.array);
        const asphalt = [...T.levels.values()].filter(l => !l.r.c && !l.yard);
        const cells = new Map(), at = v => Math.floor(v / 16);
        asphalt.forEach(l => l.q.forEach((p, i) => {
          const near = l.q[i + 1] || p;
          for (let x = at(Math.min(p.x, near.x) - 9); x <= at(Math.max(p.x, near.x) + 9); x++) {
            for (let z = at(Math.min(p.z, near.z) - 9); z <= at(Math.max(p.z, near.z) + 9); z++) {
              const key = cellKey(x, z); (cells.get(key) || cells.set(key, new Set()).get(key)).add(l);
            }
          }
        }));
        for (const l of asphalt) l.q.forEach((p, i) => {
          const n = routeNearest(T, p.x, p.z);
          if (n.d > 60 || pastRoad(T, p.x, p.z, n) < 0) return;
          const place = id + ' ' + Math.round(n.s) + ' m', over = bank(p.x, p.z) - l.ys[i];
          if (over > .35) out.push(place + ': a bank ' + over.toFixed(2) + ' m over its asphalt');
          for (const m of cells.get(cellKey(at(p.x), at(p.z))) || []) {
            const k = m !== l && nearestOn(m.q, p.x, p.z);
            if (!k || k.off || k.d > m.r.w / 2) continue; // not past its end
            const a = m.q[k.j], b = m.q[k.j + 1], dx = b.x - a.x, dz = b.z - a.z, along = (u, v) => u + (v - u) * k.f;
            const aside = ((p.z - a.z) * dx - (p.x - a.x) * dz) / Math.hypot(dx, dz) / (m.r.w / 2);
            const y = along(m.ys[k.j], m.ys[k.j + 1]) + along(m.tilt[k.j], m.tilt[k.j + 1]) * aside;
            const gap = Math.abs(y - l.ys[i]);
            if (gap > .5) out.push(place + ': two side roads ' + gap.toFixed(2) + ' m apart');
          }
        });
      }
      return out;
    }""")
    assert faults == []


@pytest.mark.django_db(transaction=True)
def test_a_wood_and_a_field_lie_on_ground_of_their_own_colours_and_a_wood_of_leaves_has_no_poplar(
    page: Page, live_server
):
    """A far wood is a tree to some hundreds of square metres: on a meadow's green it looked a lawn."""
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test');
      const box = (lat, lon) => [[lat, lon], [lat, lon + .004], [lat + .0025, lon + .004], [lat + .0025, lon]];
      // a wood on the north of the loop, across its road, a field inside it, and nothing round them
      const wood = box(43.2945, 76.788), field = box(43.2885, 76.788);
      const mean = (T, lat, lon) => {
        const ground = scenery.children.find(o => o.name === 'land').userData, c = new THREE.Color(), sum = [0, 0, 0];
        for (let k = 0; k < 49; k++) {
          const p = proj(lat + (k % 7 - 3) * .00025, lon + (Math.floor(k / 7) - 3) * .0004, T.origin);
          ground.colour(p.x, p.z, c); [c.r, c.g, c.b].forEach((v, i) => { sum[i] += v / 49; });
        }
        return sum;
      };
      const look = land => {
        r.land = land; r.trees = { leaf: [wood] };
        const T = buildWorld(r).T, byRoad = scenery.children.find(o => o.name === 'land').userData.colour;
        const o = sampleAt(T, T.L * .25, {}), c = byRoad(o.x + o.rx * 6, o.z + o.rz * 6, new THREE.Color());
        const [wooded, sown, bare] = [43.29575, 43.28975, 43.283].map(lat => mean(T, lat, 76.79));
        return { wood: wooded, field: sown, bare, road: [c.r, c.g, c.b] };
      };
      const own = r.land, plain = look(own);
      const patched = look({ ...own, woods: { leaf: '#102010' }, fields: [['#e0c030', field]] }), kinds = [];
      scenery.traverse(o => {
        if (o.isInstancedMesh && /Sphere|Icosa|Cone/.test(o.geometry.type)) kinds.push([o.geometry.type, o.count]);
      });
      return { plain, patched, kinds };
    }""")
    plain, patched = found["plain"], found["patched"]
    assert max(patched["wood"]) < 0.6 * max(plain["wood"]), found  # dark under the wood
    assert patched["field"][2] < patched["field"][0] - 0.3, found  # the field's yellow
    assert patched["bare"] == pytest.approx(plain["bare"]), found
    assert patched["road"] == pytest.approx(plain["road"]), found  # by the road the stretch's own
    assert found["kinds"] and all(kind == "IcosahedronGeometry" for kind, _ in found["kinds"]), found


@pytest.mark.django_db(transaction=True)
def test_a_far_slope_has_the_colour_of_what_covers_it_and_the_verge_its_stretch_s(page: Page, live_server):
    """By its height alone a hill dark with scrub and pine to its skyline was as pale as the plain under it."""
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test'), own = r.land, c = new THREE.Color();
      const look = cover => {
        r.land = cover ? { ...own, cover } : own;
        const T = buildWorld(r).T, ground = scenery.children.find(o => o.name === 'land').userData;
        const at = (x, z) => { ground.colour(x, z, c); return [c.r, c.g, c.b]; };
        const far = (...ll) => { const p = proj(...ll, T.origin); return [...at(p.x, p.z), nearest(T, p.x, p.z).d]; };
        const o = sampleAt(T, T.L * .25, {});
        return { scrub: far(43.3, 76.79), bare: far(43.27, 76.79), road: at(o.x + o.rx * 6, o.z + o.rz * 6) };
      };
      const plain = look(null), rows = Array.from({ length: 30 }, (_, i) => (i < 15 ? '5a10b' : '15.'));
      const cover = { lat: [43.315, -.002, 30], lon: [76.76, .004, 15], c: ['#e0c030', '#102010'], runs: rows };
      return { plain, covered: look(cover) };
    }""")
    plain, covered = found["plain"], found["covered"]
    assert min(covered["scrub"][3], covered["bare"][3]) > 150, found
    assert max(covered["scrub"][:3]) < 0.5 * max(plain["scrub"][:3]), found  # the dark one of the two
    assert covered["bare"][:3] == pytest.approx(plain["bare"][:3]), found  # a cell of none
    assert covered["road"] == pytest.approx(plain["road"]), found


@pytest.mark.django_db(transaction=True)
def test_a_gorge_has_no_poplars_high_up(page: Page, live_server):
    """Poplars narrow as a pillar stood by the Cosmostation's road at 2300 m; in the films the last is at 1560 m."""
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test'), T = buildWorld(r).T, lat = 43.2945, lon = 76.788;
      const wood = [[lat, lon], [lat, lon + .004], [lat + .0025, lon + .004], [lat + .0025, lon]];
      const plant = (scenery, h) => {
        const trees = []; r.scenery = scenery;
        plantOwnTrees(T, { broad: [wood], mixed: [wood] }, rng(7), () => false, () => h, 7, trees);
        return { poplars: trees.filter(t => t.k === 'p').length, places: trees.map(t => [t.x, t.z, t.s]) };
      };
      const [low, high, steppe] = [plant('gorge', 1500), plant('gorge', 1700), plant('steppe', 1700)];
      const same = JSON.stringify(low.places) === JSON.stringify(high.places);
      return { low: low.poplars, high: high.poplars, steppe: steppe.poplars, same };
    }""")
    assert found["low"] == found["steppe"] > 50, found
    assert found["high"] == 0, found
    assert found["same"], found  # every tree keeps its place and size


@pytest.mark.django_db(transaction=True)
def test_snow_lies_by_height_whole_on_a_gentle_slope_and_broken_by_ribs_on_a_steep_one(page: Page, live_server):
    """The Cosmostation's mountains stood bare to their tops, their snow on the map's own far range alone (the
    maintainer's films, 2026-12-26)."""
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test'), snow = new THREE.Color('#eef2f5');
      const T = buildWorld(r).T, white = c => 1 - Math.hypot(c.r - snow.r, c.g - snow.g, c.b - snow.b);
      const own = landColour(T, { ...r.land, snow: [2700, 3200, '#eef2f5'] });
      // the share of its places with more snow on them than stone, as a slope's height and its steepness go
      const share = (h, steep) => {
        let n = 0; const c = new THREE.Color();
        for (let k = 0; k < 400; k++) {
          own.snowy(k % 20 * 90, Math.floor(k / 20) * 90, h, steep, c.set('#57534e')); n += white(c) > .46;
        }
        return n / 400;
      };
      const high = h => { // the far range's corners over h metres, and how white they are
        const o = scenery.children.find(m => m.name === 'relief').geometry.attributes, c = new THREE.Color(), out = [];
        for (let i = 0; i < o.position.count; i++) {
          if (o.position.getY(i) > h) out.push(white(c.fromBufferAttribute(o.color, i)));
        }
        return out.reduce((a, b) => a + b, 0) / out.length;
      };
      const bare = high(1100); r.land = { ...r.land, snow: [900, 1000, '#eef2f5'] }; buildWorld(r);
      return { gentle: [2690, 2950, 3200].map(h => share(h, .2)), steep: [2690, 3200, 3600].map(h => share(h, .7)),
               wall: share(3600, 1.5), far: [bare, high(1100)] };
    }""")
    assert found["gentle"][0] == 0 and found["gentle"][2] == 1, found
    assert found["steep"][0] == 0 and 0.1 < found["steep"][1] < 0.9 and found["steep"][1] == found["steep"][2], found
    assert found["wall"] < 0.1, found
    assert found["far"][1] > found["far"][0] + 0.3, found


@pytest.mark.django_db(transaction=True)
def test_snow_begins_higher_by_the_road_than_up_the_slopes_where_the_route_says_so(page: Page, live_server):
    """On the way to the Cosmostation snow lay on the road's verges 250 m lower than the maintainer's films have it, the
    mountains round it white from where they should be (2026-12-28). Every corner of the ground says how near the road
    it is and how much snow its colour has, by which the desktop app draws its own."""
    _page(page, live_server)
    page.evaluate(HILL)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test'), out = {};
      r.land = { ...r.land, snow: [700, 1500, '#eef2f5', 1400] };
      const { T, scenery: own } = { ...buildWorld(r), scenery }, colour = landColour(T, r.land), c = new THREE.Color();
      own.traverse(m => {
        if (!['land', 'land near', 'fills'].includes(m.name)) return;
        const { position: p, snowed } = m.geometry.attributes;
        const of = out[m.name] = out[m.name] || { told: true, by: 0, away: 0 };
        of.told = of.told && !!snowed && snowed.count === p.count;
        if (of.told) for (let i = 0; i < p.count; i += 7) {
          const d = routeNearest(T, p.getX(i), p.getZ(i)).d;
          if (p.getY(i) > 1390) continue;
          if (d < 80) of.by = Math.max(of.by, snowed.getY(i), 1 - snowed.getX(i));
          else if (d > 560) of.away = Math.max(of.away, snowed.getY(i), snowed.getX(i) ? 9 : 0);
        }
      });
      // how white a gentle slope is by the road and away from it, a hundredth of the way up to whole at a time
      const laid = by => [1390, 1410, 1450, 1500].map(h => +colour.snowy(0, 0, h, .1, c.set('#57534e'), by).toFixed(2));
      // and at its whole height, on slopes ever steeper
      const whole = [.1, .4, .6, .9].map(steep =>
        [1, 0].map(by => colour.snowy(400, 300, 1500, steep, c.set('#57534e'), by)));
      return { ...out, laid: [laid(1), laid(0)], whole };
    }""")
    ground = [found[name] for name in ("land", "land near", "fills")]
    assert all(part["told"] and part["by"] == 0 for part in ground), found
    assert 0.3 < found["land"]["away"] <= 1, found
    by_road, on_slope = found["laid"]
    assert by_road[0] == 0 and 0 < by_road[1] < 0.2 and by_road[2] < 0.6 and by_road[3] == 1, found
    assert on_slope == [1, 1, 1, 1], found
    # whole by the road too: over it the Cosmostation's top showed bare ground on its southern slopes
    assert all(by == away for by, away in found["whole"]) and found["whole"][-1][0] < 1, found


@pytest.mark.django_db(transaction=True)
def test_a_route_s_leaves_colour_the_trees_that_have_no_colour_of_their_own(page: Page, live_server):
    _page(page, live_server)
    page.evaluate(HILL)
    crowns = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'hill-test'), kinds = { ConeGeometry: 's', IcosahedronGeometry: 'd' };
      const box = [[43.2945, 76.788], [43.2945, 76.792], [43.297, 76.792], [43.297, 76.788]];
      r.trees = { firs: [box] }; r.leaves = { s: ['#141f1a', '#1a2822'], d: ['#8f8a35'] };
      r.lone = [[43.2905, 76.79, 'd', 1, null], [43.2895, 76.79, 'd', 1, '#3b4a33']];
      const T = buildWorld(r).T, own = new THREE.Color(), out = [];
      const at = (lat, lon) => proj(lat, lon, T.origin), [mine] = [at(43.2895, 76.79)];
      const m = new THREE.Matrix4(), p = new THREE.Vector3();
      scenery.traverse(o => {
        const k = o.isInstancedMesh && kinds[o.geometry.type]; if (!k || !o.instanceColor) return;
        for (let i = 0; i < o.count; i++) {
          o.getMatrixAt(i, m); p.setFromMatrixPosition(m); o.getColorAt(i, own);
          out.push([k, '#' + own.getHexString(), Math.hypot(p.x - mine.x, p.z - mine.z) < 1]);
        }
      });
      return out;
    }""")
    seen = {(kind, colour) for kind, colour, mine in crowns if not mine}
    assert {("s", "#141f1a"), ("s", "#1a2822"), ("d", "#8f8a35")} == seen, seen
    assert [colour for _, colour, mine in crowns if mine] == ["#3b4a33"], crowns[:9]


# The same loop by a sea: its hill falls to the west, its foot under the water
SHORE = """() => {
  const w = (lat, lon) => (lon - 76.7845 - .0006 * Math.sin((lat - 43.29) * 2500)) * 4050;
  const at = k => {
    const a = k / 40 * Math.PI, lat = 43.29 + .006 * Math.sin(a), lon = 76.794 + .006 * Math.cos(a);
    return [lat, lon, Math.max(w(lat, lon), 3) + 2];
  };
  const pts = Array.from({ length: 80 }, (_, k) => at(k));
  const lat = [43.34, -.0018, 57], lon = [76.73, .0025, 50];
  const node = k => w(lat[0] + Math.floor(k / 50) * lat[1], lon[0] + k % 50 * lon[1]);
  const relief = { lat, lon, h: Array.from({ length: 57 * 50 }, (_, k) => node(k)) };
  ROUTES.push({
    id: 'sea-test', city: 'almaty', name: 'sea', names: { en: 'sea' }, desc: '', loop: true, width: 7, lanes: 2,
    scenery: 'gorge', origin: { lat: 43.0, lon: 76.79 }, pts, trees: { firs: [] }, relief, fine: 6,
    sea: { deep: '#1c5a85', shallow: '#3fa3b0' },
    land: { tones: [[0, '#b9a77f'], [300, '#8d8a55']], by: [[0, '#ab9c66', '#b8a07c', '#b6a888']] },
  });
  if (!scene) {
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
}"""


@pytest.mark.django_db(transaction=True)
def test_the_sea_covers_what_lies_under_it_and_nothing_else_with_its_surf_along_the_shore(page: Page, live_server):
    _page(page, live_server)
    page.evaluate(SHORE)
    found = page.evaluate("""() => {
      const T = buildWorld(ROUTES.find(x => x.id === 'sea-test')).T, b = T.box;
      const named = name => scenery.children.filter(o => o.name === name);
      const ground = named('land')[0].userData.ground, [near, far] = named('water'), surf = named('surf')[0];
      const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
      const out = { wet: 0, dry: 0, bare: [], road: Infinity };
      const over = (m, x, z) => {
        ray.set(new THREE.Vector3(x, 500, z), down); m.updateMatrixWorld();
        const hit = ray.intersectObject(m)[0]; return hit ? hit.point.y : null;
      };
      for (let k = 0; k < 400; k++) {
        const x = b.x0 + (b.x1 - b.x0) * ((k * .618034) % 1), z = b.z0 + (b.z1 - b.z0) * (k + .5) / 400;
        const g = ground(x, z);
        if (Math.abs(g) < .2) continue;
        const y = over(near, x, z); out[g < 0 ? 'wet' : 'dry']++;
        if (g < 0 && (y == null || Math.abs(y) > 1e-6)) out.bare.push([x, z, g, y]);
      }
      // past the scenery's ground: at its edge as high as the sea in it, then lower by the Earth's curve
      const mid = (b.z0 + b.z1) / 2;
      out.edge = over(far, b.x0 - 1, mid); out.off = over(far, b.x0 - 50000, mid);
      const s = surf.geometry.attributes.position, shore = [];
      for (let i = 0; i < s.count; i += 2) shore.push(Math.abs(ground(s.getX(i), s.getZ(i))));
      out.surf = Math.max(...shore); out.crossings = s.count / 4;
      for (let i = 0, o = {}; i < T.N; i += 3) {
        sampleAt(T, T.D[i], o);
        for (const a of [-4, 0, 4]) out.road = Math.min(out.road, ground(o.x + o.rx * a, o.z + o.rz * a));
      }
      return out;
    }""")
    assert found["wet"] > 80 and found["dry"] > 80, found
    assert found["bare"] == [], found
    assert found["edge"] == pytest.approx(0, abs=0.01), found
    assert -190 < found["off"] < -150, found  # 50 km: d2 / 2R, the air's bending taken off
    assert found["crossings"] > 300 and found["surf"] < 0.3, found
    assert found["road"] > 0, found


@pytest.mark.django_db(transaction=True)
def test_a_coast_road_s_banks_go_down_to_the_land_as_any_other_s(page: Page, live_server):
    """By the Sea of Monsters a bank ends at the verge; told by a map's sea alone, the rule cut short the banks of Polis
    and Olympus too (review, 2027-01-02)."""
    _page(page, live_server)
    page.evaluate(HILL)
    banks = page.evaluate("""() => [null, { deep: '#1c5a85', shallow: '#3a93a0' }].map(sea => {
      const r = ROUTES.find(x => x.id === 'hill-test');
      r.fine = 0; r.sea = sea; buildWorld(r); // on land not cut to the road, where a bank is long
      const P = scenery.children.find(o => o.name === 'fills').geometry.attributes.position;
      const out = Array.from({ length: P.count / 3 }, (_, i) =>
        Math.hypot(P.getX(3 * i + 1) - P.getX(3 * i + 2), P.getZ(3 * i + 1) - P.getZ(3 * i + 2)));
      return [P.count, Math.max(...out)];
    })""")
    assert banks[0] == banks[1] and banks[0][1] > 2, banks


@pytest.mark.django_db(transaction=True)
def test_a_plain_s_fine_spots_fade_far_from_the_road_and_a_slope_s_stay(page: Page, live_server):
    """Seen edge on, the spots of a plain kilometres off are a pixel each: a dashed line lay along the steppe's horizon
    (2026-12-27)."""
    _page(page, live_server)
    near, far, slope = page.evaluate("""() => {
      const grey = '#808080', land = { tones: [[0, grey], [9000, grey]], by: [[0, grey, grey, grey]] };
      const own = landColour(null, land), c = new THREE.Color();
      const rough = (d, steep) => { // how much its colour differs from cell to cell, 40 m apart
        let sum = 0, was = null;
        for (let i = 0; i < 400; i++) {
          own.at(i * 40, 5000, 600, { s: 100, d }, steep, c.set(grey));
          if (was != null) sum += Math.abs(c.r - was);
          was = c.r;
        }
        return sum / 400;
      };
      return [rough(100, 0), rough(3000, 0), rough(3000, .5)];
    }""")
    assert far < near / 4 and slope == pytest.approx(near, rel=0.05), (near, far, slope)
