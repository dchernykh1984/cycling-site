"""The land of a route cut finer by its road, on a relief of its own (js/land.js, js/world.js gridsOf): it lies as that
relief says, meets the coarser land and the map's relief round it with no step, and never stands through the road."""

import pytest
from playwright.sync_api import Page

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
      const T = buildWorld(ROUTES.find(x => x.id === 'hill-test')).T;
      const land = scenery.children.find(o => o.name === 'land'), ground = land.userData.ground;
      const near = scenery.children.find(o => o.name === 'land near'), b = near.geometry.attributes.position;
      const out = { edges: 0, gap: 0, over: -Infinity, off: 0 };
      // the coarse cells cut finer are left out of the coarse land, no others: 6 indexes a cell
      const { widthSegments: nx, heightSegments: nz } = land.geometry.parameters, left = land.geometry.index.count / 6;
      const k = Math.sqrt(near.geometry.index.count / 6 / (nx * nz - left));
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
    assert found["edges"] > 20, found
    assert found["gap"] < 0.02, found
    assert found["off"] < 0.02, found
    assert found["over"] < 0, found
