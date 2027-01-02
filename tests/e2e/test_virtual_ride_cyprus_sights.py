"""The sights Cyprus's two routes brought (objects/church.js, rockgate.js, pier.js, harbour.js, radome.js and what the
older objects learned for them): each is built by its data, stands on its land and leaves the road free."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride_roadside import _road

pytestmark = pytest.mark.scenes

# A sight by its data beside the test's road, `off` metres to the right of its middle at `s`: how high over its foot
# something of it stands at a place of its own frame (null: the sky), and whether the way between two such places is
# free. Its data may be made of places on the map: `at` a place metres east and south of it, `ring` an oblong there
SIGHT = """() => {
  const ray = new THREE.Raycaster();
  const all = window.meshes = G => { const m = []; G.traverse(o => { if (o.isMesh) m.push(o); }); return m; };
  window.sight = (more, s = 600, off = 60) => {
    const o = sampleAt(T, s, {}), x = o.x + o.rx * off, z = o.z + o.rz * off;
    const at = (u, v) => { const { lat, lon } = unproj(x + u, z + v, T.origin); return [lat, lon]; };
    const ring = (L, W, u = 0, v = 0) =>
      [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => at(u + a * L / 2, v + b * W / 2));
    const [lat, lon] = at(0, 0), own = typeof more === 'function' ? more(ring, at) : more;
    const lm = { lat, lon, x, z, s, dist: Math.abs(off), r: 5, ...own };
    const G = addLandmark(new THREE.Group(), lm, T, null, null); G.updateMatrixWorld(true);
    const cast = (from, to) => {
      const a = G.localToWorld(new THREE.Vector3(...from)), way = G.localToWorld(new THREE.Vector3(...to)).sub(a);
      ray.far = way.length(); ray.set(a, way.normalize()); return ray.intersectObjects(all(G))[0];
    };
    const over = (u, v) => {
      const hit = cast([u, 500, v], [u, -500, v]); return hit ? +(hit.point.y - G.position.y).toFixed(2) : null;
    };
    return { G, lm, over, free: (from, to) => !cast(from, to) };
  };
}"""


def _sights(page: Page, live_server, more: str = "() => ({})") -> None:
    _road(page, live_server, more)
    page.evaluate(SIGHT)


@pytest.mark.django_db(transaction=True)
def test_a_church_is_built_by_its_data(page: Page, live_server):
    _sights(page, live_server)
    got = page.evaluate(
        """() => {
          const bare = { type: 'church', size: [12, 8], h: 4, c: '#dddddd', roof: '#aa4433' };
          const plain = sight(bare), vault = sight({ ...bare, roof: null, vault: true });
          const aisled = sight({ ...bare, nave: [4, 6.5], up: 1 });
          const domed = sight({ ...bare, dome: { r: 2.5, h: 9, up: 2 }, apse: [2, 3.5, 1] });
          const tower = { at: [-4, 7], w: 3, h: 12, tiers: 3, open: 1 }, bells = { w: 3, top: 9 };
          const rich = sight({ ...bare, door: 's', porch: [5, 3, 3.5, .8], bells, tower });
          return {
            ridge: plain.over(0, 0), slope: plain.over(0, 2), past: [plain.over(0, 5), plain.over(7.2, 0)],
            vault: vault.over(0, 2), aisled: [aisled.over(0, 0), aisled.over(0, 3)],
            dome: [domed.over(0, 0), domed.over(1.5, 0), domed.over(4, 0)], apse: domed.over(7.2, 0),
            // the sky through the tower's open tier over its bell, not through a closed one; through the bells' wall
            tower: rich.over(-4, 7),
            tiers: [10.95, 6].map(y => rich.free([-4, y, 12], [-4, y, 2])),
            bells: [0, 1.2].map(z => rich.free([-9, 7.3, z], [-2, 7.3, z])),
            // under the porch's middle arch to the door, a column beside it
            porch: rich.over(0, 5.5), arch: [0, 1.17].map(x => rich.free([x, 1.5, 9], [x, 1.5, 4.2])),
          };
        }"""
    )
    assert got["ridge"] == pytest.approx(6.2, abs=0.05) and got["slope"] == pytest.approx(5.2, abs=0.05), got
    assert got["past"] == [None, None], got  # nothing past its eaves
    assert got["vault"] == pytest.approx(5.7, abs=0.1), got  # a barrel is fuller than a gable
    assert got["aisled"][0] == pytest.approx(7.7, abs=0.05) and 4 < got["aisled"][1] < 5, got
    assert got["dome"][0] == pytest.approx(12, abs=0.05) and 10 < got["dome"][1] < 11 and got["dome"][2] < 6.3, got
    assert 3.5 < got["apse"] < 4.6 and got["tower"] > 13 and got["porch"] > 3.5, got
    assert got["tiers"] == got["bells"] == got["arch"] == [True, False], got


@pytest.mark.django_db(transaction=True)
def test_a_chapel_has_its_barrel_of_tiles_its_flat_porch_and_what_its_south_wall_has(page: Page, live_server):
    """The chapel by the first climb of Polis was drawn as the village churches: a gable, a belfry and a gabled porch it
    does not have (ticket 812)."""
    _sights(page, live_server)
    got = page.evaluate(
        """() => {
          const bare = { type: 'church', size: [10, 6], h: 4, up: 2, c: '#dddddd', roof: '#aa4433' };
          const south = [[-2, .6, 1, 2, '#654321', 3]], more = { band: '#886655', south };
          const chapel = sight({ ...bare, ...more, vault: 'tiles', porch: [5, 2, 3] });
          const fronted = sight({ ...bare, front: [3, .5, 6, 1] }), step = [1, 2, 3].map(i => 3 + .5 + i * .3 - .1);
          return {
            roof: [0, 2.9].map(z => chapel.over(0, z)), porch: [0, 2].map(z => chapel.over(-6, z)),
            // into the porch by its middle arch and by a side one, its piers beside them
            arches: [0, .84].map(z => chapel.free([-9, 1.5, z], [-5.3, 1.5, z])),
            side: [-6, -5.1].map(x => chapel.free([x, 1.5, 6], [x, 1.5, 0])), steps: step.map(z => chapel.over(-2, z)),
            front: [fronted.over(-5.45, 0), fronted.over(-5.45, 2), fronted.over(-4, 0), fronted.over(0, 0)],
          };
        }"""
    )
    assert got["roof"][0] == pytest.approx(6.2, abs=0.05) and 4 < got["roof"][1] < 5.2, got  # fuller than a gable
    assert got["porch"] == [pytest.approx(3.04, abs=0.03)] * 2, got  # flat
    assert got["arches"] == got["side"] == [True, False], got
    assert got["steps"] == sorted(got["steps"], reverse=True) and got["steps"][0] == pytest.approx(0.6, abs=0.02), got
    assert got["front"][0] == pytest.approx(7.25, abs=0.05) and got["front"][1] is None, got
    assert got["front"][2] == pytest.approx(6.2, abs=0.05) and got["front"][3] < 6.3, got


@pytest.mark.django_db(transaction=True)
def test_a_thing_of_blocks_and_a_ruin_are_built_by_their_data(page: Page, live_server):
    _sights(page, live_server)
    got = page.evaluate(
        """() => {
          const blocks = [[2, 1, 1, 0, 0, 0, '#cccccc'], [1, .5, .5, 0, 2, 0, ['#998877', '#887766', '#554433']]];
          const rounds = [[.4, .3, 1.2, 3, 0, 0, '#aa6644']], gable = [[-1, 0], [1, 0], [0, 1]];
          const thing = sight({ type: 'blocks', blocks, rounds, slabs: [[.4, -3, 2, 0, '#dddddd', gable]] });
          const wall = { pts: [[-4, 0], [4, 0]], tops: [2, 3, 1], gaps: [[4, 1, 1, 1]] };
          const white = { ...wall, pts: [[-4, 0], [-4, 6]], c: '#eeeeee' };
          const ruin = sight({ type: 'ruin', up: .5, walls: [wall, white] });
          const low = new THREE.Box3().setFromObject(thing.G).min.y - thing.G.position.y;
          return {
            thing: [thing.over(0, 0), thing.over(.9, 0), thing.over(3, 0), thing.over(-3, 0), thing.over(-2.2, 0)], low,
            under: [1.5, .5].map(y => thing.free([0, y, 3], [0, y, -3])),
            ruin: [ruin.over(0, 0), ruin.over(3.9, 0), ruin.over(0, 3)],
            gap: [0, 2].map(x => ruin.free([x, 2, 2], [x, 2, -2])),
          };
        }"""
    )
    assert got["thing"] == pytest.approx([2.5, 1, 1.2, 3, 2.2], abs=0.05) and got["low"] < 0, got
    assert got["under"] == [True, False], got  # the air under the one that stands higher
    assert 3.1 < got["ruin"][0] < 3.9 and 1.2 < got["ruin"][1] < 2 and got["ruin"][2] is None, got
    assert got["gap"] == [True, False], got  # through its window


@pytest.mark.django_db(transaction=True)
def test_a_boat_lies_whole_on_its_bed_of_stones(page: Page, live_server):
    # opposite the wall of icons on Polis's sea road (ticket 812)
    _sights(page, live_server)
    got = page.evaluate(
        """() => {
          const bed = [10.6, 3.6, .8, ['#8b7d68', '#a3937a'], '#4f4a44'], colours = ['#2f6fae', '#f2f0e8', '#e2b23c'];
          const boat = sight({ type: 'boat', size: [8, 2.6, 1.2], colours, bed }), c = new THREE.Color();
          const both = m => m.geometry.attributes.color && m.material.side === THREE.DoubleSide;
          const [hull] = meshes(boat.G).filter(both);
          const { position: p, color } = hull.geometry.attributes, wide = [0, 0], tones = new Set();
          for (let i = 0; i < p.count; i++) {
            const end = Math.abs(p.getX(i)) > 3.4 ? +(p.getX(i) > 0) : -1;
            tones.add(c.fromArray(color.array, 3 * i).getHexString());
            if (end >= 0) wide[end] = Math.max(wide[end], Math.abs(p.getZ(i)));
          }
          const low = new THREE.Box3().setFromObject(hull), deck = [-3, -1, 1, 3].map(x => boat.over(x, 0));
          return { low: low.min.y - boat.G.position.y, bed: boat.over(0, 1.7), deck, wide, tones: [...tones] };
        }"""
    )
    assert got["low"] == pytest.approx(0.8, abs=0.02) and got["bed"] == pytest.approx(0.8, abs=0.1), got
    assert all(1.8 < y < 4 for y in got["deck"]), got  # no hole in it
    assert got["wide"][0] > 0.9 > 0.7 > got["wide"][1], got  # its stern broad, its bow sharp
    assert {"2f6fae", "f2f0e8", "e2b23c"} <= set(got["tones"]), got


@pytest.mark.django_db(transaction=True)
def test_a_church_s_yard_lies_over_the_land_of_a_slope(page: Page, live_server):
    # the land's cells are tens of metres across: under a yard laid level on a slope the land came up through its paving
    _sights(
        page,
        live_server,
        """line => {
          const [lat, lon] = line([600, 130])[0], pts = [[-22, -16], [22, -16], [22, 16], [-22, 16]];
          const yard = { pts, c: '#bbbbbb' }, own = { type: 'church', size: [12, 8], h: 4, c: '#dddddd', yard };
          LANDMARKS.push({ ...own, city: 'almaty', name: 'yard', lat, lon, r: 10 });
          return { fine: null };
        }""",
    )
    found = page.evaluate(
        """() => {
          const l = world.lms.find(l => l.name === 'yard'), ray = new THREE.Raycaster(), high = [];
          const G = scenery.children.find(o => o.isGroup && o.position.x === l.x && o.position.z === l.z);
          scenery.updateMatrixWorld(true);
          for (let x = -20; x <= 20; x += 2) for (let z = -14; z <= 14; z += 2) {
            ray.set(new THREE.Vector3(l.x + x, 5e3, l.z + z), new THREE.Vector3(0, -1, 0));
            high.push(ray.intersectObjects([...named('land'), ...named('land near')])[0].point.y - G.position.y);
          }
          return { most: Math.max(...high), falls: terrainH(T, l.x, l.z + 16) - terrainH(T, l.x, l.z - 16) };
        }"""
    )
    # the land would rise over a metre from one side of it to the other
    assert found["falls"] > 1 and found["most"] < 0.1, found


@pytest.mark.django_db(transaction=True)
def test_a_rock_gate_leaves_the_road_free(page: Page, live_server):
    # an outline drawn a metre over the road's middle: its rock stands up right beside the road, none of it over it
    _sights(page, live_server)
    found = page.evaluate(
        """() => {
          const at = (s, off) => {
            const o = sampleAt(T, s, {}), { lat, lon } = unproj(o.x + o.rx * off, o.z + o.rz * off, T.origin);
            return [lat, lon];
          };
          const rock = { pts: [at(380, -1), at(420, -1), at(425, 25), at(375, 25)], h: 20, c: '#999999' };
          const { G } = sight({ type: 'rockgate', rocks: [rock], stain: '#887766', bush: '#556622' }, 400, 14);
          const { x, y, z } = G.position, all = meshes(G).flatMap(corners).map(p => by([p[0] + x, p[1] + y, p[2] + z]));
          const beside = Math.max(...all.filter(p => p.off < 3).map(p => p.up));
          return { off: range(all, 'off'), side: range(all, 'side'), beside };
        }"""
    )
    assert found["off"][0] > 0.8 and found["side"] == [1, 1] and found["beside"] > 8, found


@pytest.mark.django_db(transaction=True)
def test_a_pier_is_whole_and_a_harbour_s_water_is_sheltered(page: Page, live_server):
    _sights(page, live_server)
    found = page.evaluate(
        """() => {
          const tones = { deck: '#c2b2ae', rail: '#e2dfd8', beam: '#8a4a2c', pile: '#5a3a2c', sheet: '#c28d5d' };
          const ways = at => ({ line: [at(0, 0), at(0, 60)], head: [at(-10, 60), at(10, 60)] });
          const pier = sight((ring, at) => ({ type: 'pier', ...ways(at), wide: 3, headWide: 5, up: 3, ...tones }));
          const deck = [], mole = [];
          for (let z = 1; z < 62; z++) deck.push(pier.over(0, z));
          for (let x = -9; x < 10; x++) deck.push(pier.over(x, 61));
          const pool = sight((ring, at) => ({
            type: 'harbour', moles: [{ pts: [at(0, 0), at(60, 0)], w: 12, h: 3 }], quay: [ring(20, 6, 0, 30)],
            basin: ring(60, 20, 30, 18), moor: [[at(10, 15), at(40, 15), 4]],
            rock: ['#ac9d84', '#8f8169'], concrete: '#a9a69c', boats: ['#f2f2ee', '#3f7fa6'],
          }));
          for (let x = 6; x < 55; x++) mole.push(pool.over(x, 0));
          const { ring, level, y } = PADS.harbour(pool.lm, T), low = new THREE.Box3().setFromObject(pier.G).min.y;
          return {
            deck: [Math.min(...deck), Math.max(...deck)], foot: [pier.G.position.y, low],
            mole: Math.min(...mole), quay: pool.over(0, 30), pad: [ring.length, level, y],
          };
        }"""
    )
    assert found["deck"] == [3, 3], found  # not a gap in it from its root to its head
    assert found["foot"] == [0, -4], found  # over the sea's own level, down to its bed
    assert found["mole"] > 1 and found["quay"] == pytest.approx(1.2, abs=0.01), found
    ring, level, deep = found["pad"]  # the land there is laid under the sea
    assert ring == 4 and level < 0 and deep < 0, found


@pytest.mark.django_db(transaction=True)
def test_a_village_s_house_and_mosque_have_roofs_of_tiles(page: Page, live_server):
    _sights(page, live_server)
    found = page.evaluate(
        """() => {
          const part = { h: 4, c: '#cccccc', roof: '#aa4433' };
          const parts = (ring, more) => [{ ...part, outline: ring(12, 6), ...more }];
          const house = more => sight(ring => ({ type: 'building', parts: parts(ring, more) }));
          const flat = house({}), gable = house({ gable: true }), band = house({ from: 3 });
          const { normal, color } = meshes(gable.G)[1].geometry.attributes, tones = new Set(), c = new THREE.Color();
          for (let i = 0; i < normal.count; i++) {
            const what = Math.abs(normal.getY(i)) < .05 ? 'wall ' : 'roof ';
            tones.add(what + c.fromArray(color.array, 3 * i).getHexString());
          }
          const small = sight((ring, at) => ({
            type: 'mosque', outline: ring(10, 6), ...part, shutters: '#334433', minaret: 13, minaretAt: at(6, 0),
          }));
          const free = b => [1, 3.5].map(y => b.free([0, y, 9], [0, y, 2]));
          return {
            house: [flat.over(0, 0), gable.over(0, 0), gable.over(6.2, 0)], tones: [...tones].sort(),
            walls: free(flat), band: free(band), small: [small.over(0, 0), small.over(6, 0)],
          };
        }"""
    )
    ridge = pytest.approx(5.47, abs=0.02)
    assert found["house"] == [4, ridge, ridge], found
    assert found["tones"] == ["roof aa4433", "wall cccccc"], found  # a gable's end is the wall's, not of tiles
    assert found["walls"] == [False, False] and found["band"] == [True, False], found  # the air under a band
    assert found["small"][0] == ridge and 13 < found["small"][1] < 15, found  # its minaret where the map has it


@pytest.mark.django_db(transaction=True)
def test_a_great_mosque_is_whole_from_every_side(page: Page, live_server):
    # its drum hung over a notch of its plan and its dome over the drum: one looked up into it from the road up to the
    # Cosmostation (the maintainer, 2026-12-27)
    _sights(page, live_server)
    found = page.evaluate(
        """() => {
          const { lat, lon, rot, ...own } = LANDMARKS.find(l => l.id === 'bakytkeldy-mosque'), { G } = sight(own);
          const all = meshes(G), foot = G.position.y, mid = new THREE.Vector3();
          new THREE.Box3().setFromObject(G).getCenter(mid);
          const ray = new THREE.Raycaster(), n = new THREE.Vector3(), out = { hits: 0, inside: [] };
          all.forEach(m => { m.material.side = THREE.DoubleSide; });
          for (let a = 0; a < 16; a++) for (const far of [32, 60]) {
            const c = Math.cos(a * Math.PI / 8), s = Math.sin(a * Math.PI / 8);
            const eye = new THREE.Vector3(mid.x + far * c, foot + 1.7, mid.z + far * s);
            for (let u = -24; u <= 24; u += 1.7) for (let y = .5; y < 29; y += .75) {
              ray.set(eye, new THREE.Vector3(mid.x - s * u, foot + y, mid.z + c * u).sub(eye).normalize());
              const hit = ray.intersectObjects(all)[0]; if (!hit) continue;
              out.hits++; // a face's back met first: one looks inside
              n.copy(hit.face.normal).transformDirection(hit.object.matrixWorld);
              if (n.dot(ray.ray.direction) > .01) out.inside.push([a, far, u, y]);
            }
          }
          return out;
        }"""
    )
    # a ray along an edge may slip in between two faces
    assert found["hits"] > 5000 and len(found["inside"]) < found["hits"] / 1000, (found["hits"], found["inside"][:9])


@pytest.mark.django_db(transaction=True)
def test_a_summit_s_lift_tower_and_radome_are_built_by_their_data(page: Page, live_server):
    _sights(page, live_server)
    found = page.evaluate(
        """() => {
          const tones = { steel: '#2f4a3a', seat: '#7d3b2c', box: '#c9ccd0' }, c = new THREE.Color(), seats = [];
          const lift = sight((ring, at) => ({
            type: 'cablecar', line: [0, 40, 120, 160].map(d => at(0, d)), chairs: 10, pylon: 8, ...tones,
          }));
          const { x, y, z } = lift.G.position;
          meshes(lift.G).filter(m => m.geometry.attributes.color).forEach(m => {
            const { position: p, color } = m.geometry.attributes;
            for (let i = 0; i < p.count; i++) {
              if ('#' + c.fromArray(color.array, 3 * i).getHexString() !== tones.seat) continue;
              seats.push(p.getY(i) + y - terrainH(T, x + p.getX(i), z + p.getZ(i)));
            }
          });
          const tower = sight({ type: 'mast', h: 80, foot: 4.5, tube: { from: .5, r: 1, c: ['#aa4433', '#eeeeee'] } });
          const ball = sight({ type: 'radome', d: 30, c: '#e4e2da', wall: [2, '#b9b1a2'] });
          const box = new THREE.Box3().setFromObject(ball.G);
          return {
            chairs: seats.length / 72, low: Math.min(...seats), tower: tower.over(0, 0), parts: meshes(tower.G).length,
            ball: [ball.over(0, 0), box.max.x - box.min.x, box.min.y - ball.G.position.y],
          };
        }"""
    )
    assert found["chairs"] == 10 and found["low"] > 1, found  # as many as its data says, over the ground
    # its lattice, the platform over that and two bands; no compound of a phone mast's
    assert found["tower"] == pytest.approx(80, abs=0.05) and found["parts"] == 4, found
    top, wide, low = found["ball"]
    assert top == pytest.approx(2 + 0.73 * 30, abs=0.3) and wide == pytest.approx(30, abs=0.5), found
    assert low == pytest.approx(0, abs=0.01), found  # its wall goes into the ground, not the ball inside it


@pytest.mark.django_db(transaction=True)
def test_a_great_mast_is_of_thick_bars_in_bands_narrowing_to_its_top(page: Page, live_server):
    """The red and white lattice mast on the top of Olympus was a thin grey needle from the road (ticket 812)."""
    _sights(page, live_server)
    found = page.evaluate(
        """() => {
          const mast = sight({ type: 'mast', h: 60, wide: [6, 2], bands: ['#b5382d', '#eceae4', '#b5382d'] });
          const tones = {}, c = new THREE.Color(), wide = [0, 0];
          meshes(mast.G).forEach(m => {
            const { position: p, color } = m.geometry.attributes;
            for (let i = 0; i < p.count; i++) {
              const y = p.getY(i), key = c.fromArray(color.array, 3 * i).getHexString();
              (tones[key] = tones[key] || []).push(y);
              if (Math.abs(y - 1) < 4) wide[0] = Math.max(wide[0], Math.abs(p.getX(i)));
              if (Math.abs(y - 59) < 4) wide[1] = Math.max(wide[1], Math.abs(p.getX(i)));
            }
          });
          return { high: new THREE.Box3().setFromObject(mast.G).max.y - mast.G.position.y, wide,
            tones: Object.fromEntries(Object.entries(tones).map(([k, y]) => [k, [Math.min(...y), Math.max(...y)]])) };
        }"""
    )
    assert found["high"] == pytest.approx(60, abs=0.5), found
    assert found["wide"][0] == pytest.approx(3.1, abs=0.3) and found["wide"][1] < 1.6, found
    low, high = found["tones"]["eceae4"]
    # a band ends where a panel of the lattice does
    assert set(found["tones"]) == {"b5382d", "eceae4"} and 18 < low < 22 and 38 < high < 43, found


@pytest.mark.django_db(transaction=True)
def test_no_sight_of_cyprus_stands_over_the_asphalt_and_no_two_are_told_together(page: Page, live_server):
    """Every sight of Cyprus's routes as the map has it: none of it over the route's asphalt at any height, the
    turning circle's at its end too, and no two told of closer than 250 m to each other along the road."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    page.evaluate(
        """() => {
          if (scene) return; // a browser that draws no 3D builds the sights as well
          scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
        }"""
    )
    found = page.evaluate(
        """() => ROUTES.filter(r => r.city === 'cyprus').map(r => {
          const { T, lms } = buildCourse(r), first = lms.filter(l => !l.of), over = [], o = {};
          const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), v = new THREE.Vector3();
          const round = s => ((s % T.L) + T.L) % T.L;
          const blocks = (lm, G) => { // the first place along the road that something of it stands over
            const all = [], b = new THREE.Box3().setFromObject(G), long = b.getSize(v).length();
            G.updateMatrixWorld(true); G.traverse(m => { if (m.isMesh) all.push(m); });
            for (let s = lm.s - long; all.length && s <= lm.s + long; s++) {
              const half = halfAt(T, round(s)); sampleAt(T, round(s), o); ray.far = b.max.y + .9 - o.y;
              for (let a = -half; ray.far > 0 && a <= half; a += .5) {
                const x = o.x + o.rx * a, z = o.z + o.rz * a;
                if (x < b.min.x || x > b.max.x || z < b.min.z || z > b.max.z) continue;
                ray.set(v.set(x, b.max.y + 1, z), down); if (ray.intersectObjects(all).length) return Math.round(s);
              }
            }
            // the turning circle at the road's end is its asphalt too; by the sight's own points: a sign's post is
            // thinner than the rays are apart
            for (const c of turningCircles(T, r)) for (const m of all) {
              const p = m.geometry.attributes.position;
              for (let i = 0; i < p.count; i++) {
                v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld);
                if (Math.hypot(v.x - c.x, v.z - c.z) < c.r) return 'the turning circle';
              }
            }
            return null;
          };
          first.forEach(lm => {
            const at = blocks(lm, addLandmark(new THREE.Group(), lm, T, null, null));
            if (at != null) over.push((lm.id || lm.name) + ' at ' + at);
          });
          const told = first.filter(l => l.dist <= 700 && !quietOn(l, r.id)).sort((a, b) => a.s - b.s);
          const close = told.slice(1).filter((l, i) => l.s - told[i].s < 250).map(l => l.id);
          return { id: r.id, told: told.length, over, close };
        })"""
    )
    assert sorted(route["id"] for route in found) == ["olympus", "polis", "polis-reverse"], found
    for route in found:
        assert route["over"] == [] and route["close"] == [] and route["told"] >= 14, route
