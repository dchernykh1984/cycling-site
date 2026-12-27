"""A racetrack (js/racetrack.js): its ground levelled round its road, what is laid on it and what stands beside it --
the Sokol racetrack as the satellite, the film and the photos of a race there show it (the maintainer, 2026-12-27)."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _surroundings, _trainer_in_its_menu

# The circuit's world, ridden either way: its parts by their names, each one's corners where they stand, how far a
# corner is from the middle of the road and how high over it, and the land under a place. Worlds are built one after
# another, so what is asked of one is asked before the next
_CIRCUIT = """const circuit = id => {
    const T = buildWorld(ROUTES.find(r => r.id === id)).T, v = new THREE.Vector3(), m = new THREE.Matrix4();
    scenery.updateMatrixWorld(true);
    const named = (...names) => {
        const out = []; scenery.traverse(o => { if (names.includes(o.name)) out.push(o); }); return out; };
    const corners = o => { // of a part and all it is made of
        const out = [];
        o.traverse(p => {
            if (!p.isMesh) return;
            const a = p.geometry.attributes.position;
            for (let k = 0; k < (p.isInstancedMesh ? p.count : 1); k++) {
                if (p.isInstancedMesh) p.getMatrixAt(k, m);
                for (let i = 0; i < a.count; i++) {
                    v.fromBufferAttribute(a, i); if (p.isInstancedMesh) v.applyMatrix4(m);
                    out.push(v.applyMatrix4(p.matrixWorld).clone());
                }
            }
        });
        return out;
    };
    const tops = named('land', 'land near').map(o => o.geometry)
        .map(g => surfaceOf(g.attributes.position.array, g.index.array));
    const land = (x, z) => Math.max(...tops.map(top => top(x, z) ?? -Infinity));
    const gap = p => routeNearest(T, p.x, p.z).d, over = p => p.y - routeNearest(T, p.x, p.z).y;
    return { T, named, corners, land, gap, over };
};"""


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_lies_level_and_the_land_comes_through_nothing_laid_on_it(page: Page, live_server):
    """The land lies just under the road out to its run-off's edge, no bank and no ditch beside it; the gravel, the
    asphalt and the paving lie on it everywhere, each a few centimetres over it."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return ['sokol', 'sokol-reverse'].map(id => {{
            const {{ T, named, land }} = circuit(id), beside = [], laid = [];
            for (let s = 0; s < T.L; s += 20) for (const off of [-15, -11, -7, 0, 7, 11, 15]) {{
                const o = sampleAt(T, s, {{}}), x = o.x + o.rx * off, z = o.z + o.rz * off;
                if (routeGap(T, x, z) > Math.abs(off) - .5) beside.push(land(x, z) - o.y); // no other stretch nearer
            }}
            for (const g of named('grounds')) {{
                const P = g.geometry.attributes.position, places = [[1, 1, 1], [3, 1, 1], [1, 3, 1], [1, 1, 3]];
                for (let i = 0; i < P.count; i += 3) for (const w of places) {{ // its middle and by its corners
                    const all = w[0] + w[1] + w[2];
                    const at = k => w.reduce((sum, a, j) => sum + a * P.getComponent(i + j, k), 0) / all;
                    laid.push(at(1) - land(at(0), at(2)));
                }}
            }}
            const kinds = [...new Set(named('grounds').map(g => g.userData.of))].sort();
            return {{ kinds, places: beside.length, low: Math.min(...beside), high: Math.max(...beside),
                     pieces: laid.length / 4, under: Math.min(...laid), over: Math.max(...laid) }};
        }}); }}"""
    )
    for way in seen:
        assert way["kinds"] == ["asphalt", "blue", "concrete", "gravel", "green", "paving"], seen
        assert way["places"] > 1000 and -0.4 < way["low"] and way["high"] < 0, seen
        assert way["pieces"] > 5000 and way["under"] > 0.01 and way["over"] < 0.12, seen


@pytest.mark.django_db(transaction=True)
def test_nothing_stands_on_a_racetrack_s_road_or_on_its_links(page: Page, live_server):
    """What stands beside the circuit -- its rails, fences and tyres, its stands, pits, posts and boards -- leaves the
    road and a strip past its edge clear, as high as a rider goes under it; no barrier runs across the links between two
    of its stretches: Sokol's posts once stood in the middle of their asphalt."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return ['sokol', 'sokol-reverse'].map(id => {{
            const {{ T, named, corners, gap, over }} = circuit(id), CLEAR_M = 4.5, out = {{}};
            const parts = ['rails', 'railPosts', 'fence', 'edgePosts', 'posts', 'wall', 'stand', 'pits', 'gantry',
                           'post', 'board', 'mast', 'slopes'];
            const rings = T.route.grounds.filter(g => g.of === 'asphalt').map(g => g.pts.map(p => {{
                const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }}));
            const onLink = (x, z) => rings.some(ring => insideRing(ring, x, z) && ringGap(ring, x, z) > 1.5);
            for (const name of parts) {{
                const all = named(name).flatMap(corners), low = all.filter(p => over(p) < CLEAR_M);
                out[name] = {{ corners: all.length, nearest: Math.min(...low.map(gap)),
                              onLink: low.filter(p => onLink(p.x, p.z)).length }};
            }}
            return out;
        }}); }}"""
    )
    for way in seen:
        assert all(part["corners"] for part in way.values()), seen
        assert min(part["nearest"] for part in way.values()) > 7.5 + 1.5, seen  # the road is 15 m wide
        assert sum(part["onLink"] for part in way.values()) == 0, seen


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_s_stands_and_pits_face_its_road(page: Page, live_server):
    """The rows of a stand rise away from the road, in sections of two colours, and the doors of the pit building look
    at it; a braking board is read by who comes to the corner, and rails are three beams under a fence leaning in."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        const {{ T, named, corners, gap, over }} = circuit('sokol');
        const mean = list => list.reduce((a, b) => a + b, 0) / list.length, back = list => mean(list.map(gap));
        const stands = named('seats').map(o => {{
            const all = corners(o).sort((a, b) => a.y - b.y), n = Math.floor(all.length / 10);
            const c = o.geometry.attributes.color, red = (_, i) => c.getX(i) > 1.5 * c.getY(i);
            return {{ back: back(all.slice(-n)) - back(all.slice(0, n)), rises: all.at(-1).y - all[0].y,
                     reds: Array.from({{ length: c.count }}, red).filter(Boolean).length / c.count }};
        }});
        const [pits] = named('pits'), far = corners(pits).map(gap), nearest = Math.min(...far);
        const boards = named('board').map(b => {{
            const face = b.children.find(o => o.geometry.type === 'PlaneGeometry');
            const n = new THREE.Vector3(0, 0, 1).transformDirection(face.matrixWorld);
            const p = b.getWorldPosition(new THREE.Vector3()), s = routeNearest(T, p.x, p.z).s;
            const [u, w] = [s - 25, s - 24].map(at => ({{ ...sampleAt(T, at, {{}}) }}));
            return n.x * (w.x - u.x) + n.z * (w.z - u.z);
        }});
        // how high the rails' beams reach over the road, and how much nearer to it a fence's top is than its foot
        const high = named('rails').flatMap(corners).map(over).sort((a, b) => a - b);
        const at = f => high[Math.floor(high.length * f)];
        const mesh = named('fence').flatMap(corners), leans = [];
        for (let i = 0; i + 2 < mesh.length; i += 3) if (gap(mesh[i]) < 40) leans.push(gap(mesh[i]) - gap(mesh[i + 2]));
        return {{ stands, nearest, doors: far.filter(d => d < nearest + 5).length, boards, rails: [at(.5), at(.98)],
                 leans: leans.filter(d => d > .3).length / leans.length }}; }}"""
    )
    assert len(seen["stands"]) == 2, seen
    for stand in seen["stands"]:
        assert stand["back"] > 8 and stand["rises"] > 4 and 0.15 < stand["reds"] < 0.6, seen
    assert 14 < seen["nearest"] < 40 and seen["doors"] > 200, seen
    assert len(seen["boards"]) >= 9 and max(seen["boards"]) < -0.9, seen  # its face against the way they ride
    assert 0.4 < seen["rails"][0] < 0.8 and 0.95 < seen["rails"][1] < 1.4, seen
    assert seen["leans"] > 0.9, seen


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_s_kerbs_and_paint_lie_on_its_edge_and_not_on_its_road(page: Page, live_server):
    """Kerbs and painted bands begin where the asphalt ridden ends, and lie over what is under them: never on the road
    itself, where a rider would cross a step, and never in the ground."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return ['sokol', 'sokol-reverse'].map(id => {{
            const {{ named, corners, land, gap }} = circuit(id);
            const tell = name => {{
                const list = named(name).flatMap(corners), up = list.map(p => p.y - land(p.x, p.z));
                return {{ corners: list.length, nearest: Math.min(...list.map(gap)),
                         up: Math.min(...up), high: Math.max(...up) }};
            }};
            return {{ kerb: tell('kerb'), paint: tell('paint') }};
        }}); }}"""
    )
    for way in seen:
        for part in way.values():
            assert part["corners"] > 1000 and part["nearest"] > 7.5 - 0.15, seen
            assert part["up"] > 0.02 and part["high"] < 0.5, seen


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_s_buildings_are_drawn_and_its_trees_grow_where_mapped(page: Page, live_server):
    """A route's own scenery: the building is drawn from its footprint, and its trees grow along the rows the map gives,
    nowhere else."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
            const named = { ru: 'n', kk: 'n', en: 'n' }, ring = [];
            for (let i = 0; i < 40; i++) {
                const a = i / 40 * 2 * Math.PI;
                ring.push([43.6 + 0.006 * Math.sin(a), 76.5 + 0.008 * Math.cos(a), 650]);
            }
            // a building by the ring's east point, its near wall 12.5 m from the middle of the road, 40 m long
            const m = 1 / (111320 * Math.cos(43.6 * Math.PI / 180)), n = 1 / 111195, e = 76.508;
            const box = [[43.6 - 20 * n, e + 12.5 * m], [43.6 - 20 * n, e + 40 * m], [43.6 + 20 * n, e + 40 * m],
                         [43.6 + 20 * n, e + 12.5 * m]];
            const route = { id: 'lap', name: named, desc: named, loop: true, width: 12, lanes: 1, scenery: 'racetrack',
                            pts: ring, buildings: [{ h: 8, pts: box }],
                            trees: { rows: [[[43.615, 76.49], [43.615, 76.56]]] } }; // on 4 km past the drawn ground
            addMap({ id: 'circuit', name: named, origin: { lat: 43.6, lon: 76.5 }, routes: [route] });
            const T = buildWorld(ROUTES.find(r => r.id === 'lap')).T;
            const trunks = scenery.children.find(o => o.isInstancedMesh && o.geometry.type === 'CylinderGeometry');
            const mx = new THREE.Matrix4(), p = new THREE.Vector3(), row = proj(43.615, 76.5, T.origin).z;
            let offRow = 0, farthest = 0;
            for (let i = 0; i < trunks.count; i++) {
                trunks.getMatrixAt(i, mx); p.setFromMatrixPosition(mx); if (Math.abs(p.z - row) > 1) offRow++;
                farthest = Math.max(farthest, routeGap(T, p.x, p.z));
            }
            return { drawn: world_osmKept, trees: trunks.count, offRow, farthest: Math.round(farthest) };
        }"""
    )
    assert seen["drawn"] == 1, seen
    assert seen["trees"] > 100 and seen["offRow"] == 0 and seen["farthest"] <= 1500, seen
