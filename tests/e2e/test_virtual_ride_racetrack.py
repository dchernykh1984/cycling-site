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
    // how far past the road's own edge there
    const past = p => { const n = routeNearest(T, p.x, p.z); return n.d - halfAt(T, n.s); };
    return { T, named, corners, land, gap, over, past };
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
        assert way["kinds"] == ["asphalt", "blue", "concrete", "gravel", "green", "paving", "runoff"], seen
        assert way["places"] > 1000 and -0.4 < way["low"] and way["high"] < 0, seen
        assert way["pieces"] > 5000 and way["under"] > 0.01 and way["over"] < 0.12, seen


@pytest.mark.django_db(transaction=True)
def test_nothing_stands_on_a_racetrack_s_road_or_on_its_links(page: Page, live_server):
    """What stands beside the circuit -- its rails, fences and tyres, its stands, pits, posts and boards -- leaves the
    road and a strip past its edge clear, as high as a rider is -- the wall by the pits stands right at the asphalt --,
    and no barrier runs across the links between two of its stretches: Sokol's posts once stood in the middle of their
    asphalt."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return ['sokol', 'sokol-reverse'].map(id => {{
            const {{ T, named, corners, past, over }} = circuit(id), CLEAR_M = 2.5, out = {{}};
            const parts = ['rails', 'railPosts', 'fence', 'edgePosts', 'posts', 'wall', 'stand', 'pits', 'gantry',
                           'post', 'board', 'mast', 'mound', 'slopes'];
            const rings = T.route.grounds.filter(g => g.of === 'asphalt').map(g => g.pts.map(p => {{
                const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }}));
            // but for the pit lane's asphalt, whose wall divides it from the road: the ring by the pits' front
            const pits = T.route.track.pits.line.map(p => proj(p[0], p[1], T.origin));
            const [px, pz] = [(pits[0].x + pits[1].x) / 2, (pits[0].z + pits[1].z) / 2];
            const links = rings.filter(ring => !insideRing(ring, px, pz) && ringGap(ring, px, pz) > 25);
            const onLink = (x, z) => links.some(ring => insideRing(ring, x, z) && ringGap(ring, x, z) > 1.5);
            for (const name of parts) {{
                const all = named(name).flatMap(corners), low = all.filter(p => over(p) < CLEAR_M);
                out[name] = {{ corners: all.length, nearest: Math.min(...low.map(past)),
                              onLink: low.filter(p => onLink(p.x, p.z)).length }};
            }}
            return {{ links: links.length, out }};
        }}); }}"""
    )
    for way in seen:
        parts = way["out"].values()
        assert way["links"] == 2 and all(part["corners"] for part in parts), seen
        assert min(part["nearest"] for part in parts) > 0.4, seen
        assert sum(part["onLink"] for part in parts) == 0, seen


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_is_straights_and_even_bends(page: Page, live_server):
    """A circuit runs straight or turns, all of it evenly (the maintainer, 2026-12-28): its straights waved by up to
    three and a half metres, and the road's borders, the pits' wall and the rails along them waved with the road. The
    rail along one of them has no hole."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        const {{ T, named, corners }} = circuit('sokol'), at = s => sampleAt(T, s, {{}});
        const across = s => {{ // to the right of the road there, a metre long
            const a = at(s - 1), b = at(s + 1), n = Math.hypot(b.x - a.x, b.z - a.z);
            return [-(b.z - a.z) / n, (b.x - a.x) / n]; }};
        const edge = side => s => {{ const p = at(s), [x, z] = across(s), h = side * halfAt(T, s);
            return {{ x: p.x + x * h, z: p.z + z * h }}; }};
        const bow = list => {{ // how far they stray from the straight line between the first and the last
            const a = list[0], b = list.at(-1), n = Math.hypot(b.x - a.x, b.z - a.z);
            return Math.max(...list.map(p => Math.abs((p.x - a.x) * (b.z - a.z) - (p.z - a.z) * (b.x - a.x)) / n)); }};
        const spans = [[T.L - 400, T.L + 215], [1010, 1215], [1310, 1830], [2125, 3080], [3290, 3575], [3655, 3710]];
        const straights = spans.map(([a, b]) => [at, edge(-1), edge(1)].map(line =>
            bow(Array.from({{ length: Math.floor((b - a) / 5) + 1 }}, (_, i) => line(a + i * 5)))));
        // the pits' wall on the left and the stand's rail on the right of the straight by them, from end to end
        const by = (name, side, a, b, most) => named(name).flatMap(corners).map(p => [p, routeNearest(T, p.x, p.z)])
            .filter(([p, n]) => n.d < most && (a < b ? n.s > a && n.s < b : n.s > a || n.s < b)
                && Math.sign((p.x - at(n.s).x) * across(n.s)[0] + (p.z - at(n.s).z) * across(n.s)[1]) === side)
            .map(([, n]) => n);
        const beside = (...where) => {{
            const far = by(...where).map(n => n.d);
            return {{ corners: far.length, stray: Math.max(...far) - Math.min(...far) }}; }};
        const hole = (a, b) => {{ // the longest way between one post and the next of the rail on the right
            const s = [a, ...by('railPosts', 1, a, b, 16).map(n => n.s).sort((u, w) => u - w), b];
            return Math.max(...s.slice(1).map((v, i) => v - s[i])); }};
        const sides = []; // the sides it turns to, one after another
        for (let s = 0; s < T.L; s += 3) {{
            const [a, b] = [s - 6, s + 6].map(across), turn = Math.asin(a[0] * b[1] - a[1] * b[0]) / 12;
            if (Math.abs(turn) > 1 / 250 && sides.at(-1) !== Math.sign(turn)) sides.push(Math.sign(turn));
        }}
        return {{ straights, sides, wall: beside('wall', -1, T.L - 280, 85, 12),
                 rail: beside('rails', 1, T.L - 250, 210, 22), holes: [hole(1310, 1565), hole(3290, 3555)] }}; }}"""
    )
    assert max(max(lines) for lines in seen["straights"]) < 0.15, seen
    assert max(seen["holes"]) < 6, seen
    assert seen["sides"] == [-1, 1, -1, 1, -1, 1, -1], seen  # left first; none on a straight, none within a bend
    for line in (seen["wall"], seen["rail"]):
        assert line["corners"] > 20 and line["stray"] < 0.6, seen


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


# Sokol's kerbs by a rider's eyes at some places, alone and with the ground laid beside them, each in a flat colour:
# what part of the kerbs' pixels is left
_KERBS_SEEN = """async () => {
    const r = ROUTES.find(r => r.id === 'sokol'), kinds = { kerb: 0xff0000, grounds: 0x0000ff }, laid = [];
    await surroundingsOf(r); const { T } = buildWorld(r), only = new THREE.Scene();
    scenery.updateMatrixWorld(true);
    scenery.traverse(o => { if (o.isMesh && kinds[o.name] !== undefined) laid.push(o); });
    laid.forEach(o => {
        const { polygonOffset, polygonOffsetFactor, polygonOffsetUnits } = o.material; // drawn as near as it is there
        const near = { polygonOffset, polygonOffsetFactor, polygonOffsetUnits, side: THREE.DoubleSide };
        o.material = new THREE.MeshBasicMaterial({ color: kinds[o.name], ...near }); only.attach(o);
    });
    const eye = new THREE.PerspectiveCamera(60, rt.width / rt.height, camera.near, camera.far), o = {};
    const px = new Uint8Array(rt.width * rt.height * 4);
    const reds = grounds => {
        laid.forEach(m => { m.visible = grounds || m.name === 'kerb'; });
        renderer.setRenderTarget(rt); renderer.render(only, eye);
        renderer.readRenderTargetPixels(rt, 0, 0, rt.width, rt.height, px); renderer.setRenderTarget(null);
        let n = 0; for (let i = 0; i < px.length; i += 4) if (px[i] > 128) n++; return n;
    };
    return [300, 1200, 3000].map(s => {
        sampleAt(T, s, o); eye.position.set(o.x, o.y + 1.6, o.z);
        sampleAt(T, s + 40, o); eye.lookAt(o.x, o.y, o.z);
        const alone = reds(false); return [alone, reds(true) / alone];
    });
}"""


@pytest.mark.django_db(transaction=True)
def test_a_kerb_is_seen_whole_over_the_ground_laid_behind_it(page: Page, live_server):
    """A kerb stands higher than the run-off beside it, which can hide none of it from a rider's eyes. Drawn nearer than
    it lay, the run-off's blue showed through the kerb's side all round Sokol (review, 2027-01-02)."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(_KERBS_SEEN)
    assert all(alone > 1000 and left > 0.99 for alone, left in seen), seen


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_s_kerbs_and_paint_lie_on_its_edge_and_not_on_its_road(page: Page, live_server):
    """Kerbs and painted bands begin where the asphalt ridden ends, and lie over what is under them: never on the road
    itself, where a rider would cross a step, and never in the ground."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return ['sokol', 'sokol-reverse'].map(id => {{
            const {{ named, corners, land, past }} = circuit(id);
            const tell = name => {{
                const list = named(name).flatMap(corners), up = list.map(p => p.y - land(p.x, p.z));
                return {{ corners: list.length, nearest: Math.min(...list.map(past)),
                         up: Math.min(...up), high: Math.max(...up) }};
            }};
            return {{ kerb: tell('kerb'), paint: tell('paint') }};
        }}); }}"""
    )
    for way in seen:
        for part in way.values():
            assert part["corners"] > 1000 and part["nearest"] > -0.15, seen
            assert part["up"] > 0.02 and part["high"] < 0.5, seen


@pytest.mark.django_db(transaction=True)
def test_what_runs_along_a_racetrack_goes_on_whole_over_the_place_its_ring_begins(page: Page, live_server):
    """The way back begins inside the main straight's kerb, which shrank to nothing there and grew again 20 m before the
    finish line; and the blue band beside it had a slit across it (review, 2026-12-28)."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return [['sokol', 'paint'], ['sokol-reverse', 'paint'], ['sokol-reverse', 'kerb']].map(([id, name]) => {{
            const {{ T, named }} = circuit(id);
            const arrays = named(name).map(o => [o.geometry.attributes.position.array, o.geometry.index.array]);
            const tops = arrays.map(([P, I]) => surfaceOf(P, I));
            return [-9, -2, -.4, -.1, .1, .4, 2, 9].map(s => {{ // how wide it lies past the asphalt there
                const o = sampleAt(T, (s + T.L) % T.L, {{}}); let wide = 0;
                for (const side of [-1, 1]) for (let a = .1; a < 3; a += .1) {{
                    const off = side * (halfAt(T, 0) + a), x = o.x + o.rx * off, z = o.z + o.rz * off;
                    if (tops.some(top => top(x, z) != null)) wide = Math.max(wide, a);
                }}
                return wide;
            }});
        }}); }}"""
    )
    for wide in seen:
        assert min(wide) > 0.8 and max(wide) - min(wide) < 0.25, seen


@pytest.mark.django_db(transaction=True)
def test_tyre_marks_lie_over_a_racetrack_s_asphalt(page: Page, live_server):
    """Tyre marks go along the line cars take, over the road and over its shoulder: never under the asphalt, and never
    so high that a rider would see them in the air."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        return ['sokol', 'sokol-reverse'].map(id => {{
            const {{ named, corners, over, past }} = circuit(id), all = named('rubber').flatMap(corners);
            const tell = list => ({{ corners: list.length, low: Math.min(...list), high: Math.max(...list) }});
            const on = all.filter(p => past(p) < 0), off = all.filter(p => past(p) >= 0);
            return {{ on: tell(on.map(over)), off: tell(off.map(over)) }};
        }}); }}"""
    )
    for way in seen:
        assert way["on"]["corners"] > 100 and 0.06 < way["on"]["low"] and way["on"]["high"] < 0.12, seen
        assert way["off"]["corners"] == 0 or (0.02 < way["off"]["low"] and way["off"]["high"] < 0.3), seen


@pytest.mark.django_db(transaction=True)
def test_an_arch_over_a_racetrack_stands_on_both_sides_of_its_road(page: Page, live_server):
    """An arch has two towers, one on each side of the road, each standing in the ground and as high as its beam's top,
    and the beam closes square on both: Sokol's stood on one leg, crooked where it met the beam (the maintainer,
    2026-12-28)."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        const {{ T, named, corners, land }} = circuit('sokol');
        return named('gantry').map(arch => {{
            // each corner by the arch's own line: x along it from its first tower, across it z
            const own = corners(arch).map(p => ({{ ...arch.worldToLocal(p.clone()), at: p }}));
            const L = Math.max(...own.map(p => p.x)) - .555, side = p => {{ // its last post's outer face
                const n = routeNearest(T, p.x, p.z), o = sampleAt(T, n.s, {{}});
                return Math.sign((p.x - o.x) * o.rx + (p.z - o.z) * o.rz); }};
            const top = Math.max(...own.map(p => p.y)), towers = [0, L].map(x => {{
                const tower = own.filter(p => Math.abs(p.x - x) < .6 && Math.abs(p.z) < .6);
                const foot = tower.reduce((a, b) => (a.y < b.y ? a : b)), head = Math.max(...tower.map(p => p.y));
                return {{ side: side(foot.at), foot: foot.at.y - land(foot.at.x, foot.at.z), top: top - head,
                         corners: tower.length }};
            }});
            const beam = own.filter(p => p.y > top - .05).map(p => p.x); // the beam's upper rods, from tower to tower
            return {{ towers, beam: [Math.min(...beam), Math.max(...beam) - L] }};
        }}); }}"""
    )
    assert seen, seen
    for arch in seen:
        assert {tower["side"] for tower in arch["towers"]} == {-1, 1}, seen
        for tower in arch["towers"]:
            assert tower["corners"] > 50 and tower["foot"] < 0 and tower["top"] < 0.1, seen
        assert arch["beam"][0] < -0.45 and arch["beam"][1] > 0.45, seen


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


@pytest.mark.django_db(transaction=True)
def test_a_square_lies_level_with_the_road_over_it_and_nothing_grows_on_its_asphalt(page: Page, live_server):
    """The square by Medeu's rink and the car parks between its two ways (the maintainer, 2026-12-28: the road's edges
    were torn there): beside the lanes the asphalt goes on level with them, no bank lies over it, a side road's mouth
    goes down under it, and no tree stands on it."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    seen = page.evaluate(
        f"""() => {{ {_CIRCUIT}
        const {{ T, named, corners, gap }} = circuit('medeu'), hard = (x, z, m = 0) => onSquare(T, x, z, m, true);
        // a tree told alone may stand on paving, as the firs round the fountain do, never on asphalt
        const told = T.route.lone.map(([lat, lon]) => proj(lat, lon, T.origin)), stand = [];
        const alone = q => told.some(t => Math.hypot(t.x - q.x, t.z - q.z) < .3);
        const slabs = q => T.laidRings.some(g => g.of === 'slabs' && insideRing(g.ring, q.x, q.z));
        const tops = named('grounds').map(o => o.geometry.attributes.position.array)
            .map(P => surfaceOf(P, Array.from({{ length: P.length / 3 }}, (_, i) => i)));
        const top = (x, z) => Math.max(...tops.map(t => t(x, z) ?? -Infinity)), beside = [], over = {{}}, trees = [];
        for (let s = 12000; s < 13400; s += 2) for (const k of [-1, 1]) for (const past of [.3, 1, 2]) {{
            const o = sampleAt(T, s, {{}}), off = k * (halfAt(T, s) + past), x = o.x + o.rx * off, z = o.z + o.rz * off;
            if (hard(x, z) && gap({{ x, z }}) > Math.abs(off) - .2) beside.push([top(x, z) - o.y, Math.round(s)]);
        }}
        const A = [], v = new THREE.Vector3(), m = new THREE.Matrix4();
        for (const name of ['fills', 'roads']) for (const o of named(name)) {{
            const P = o.geometry.attributes.position, I = o.geometry.index;
            for (let i = 0; i < (I ? I.count : P.count); i += 3) {{
                const t = [0, 1, 2].map(j => v.fromBufferAttribute(P, I ? I.getX(i + j) : i + j).clone());
                const c = t[0].add(t[1]).add(t[2]).divideScalar(3);
                if (hard(c.x, c.z)) over[name] = Math.max(over[name] ?? -9, c.y - top(c.x, c.z));
            }}
        }}
        for (const o of named('trunks', 'grown')) for (let k = 0; k < o.count; k++) {{
            o.getMatrixAt(k, m); v.setFromMatrixPosition(m);
            const bad = hard(v.x, v.z) && !(alone(v) && slabs(v));
            if (bad) trees.push(o.name + ' ' + Math.round(routeNearest(T, v.x, v.z).s));
            stand.push([v.x, v.z]);
        }}
        // each tree told alone is drawn, and what is painted across the road lies on its asphalt, on a climb too, and
        // goes to its very end: a crossing's stripes came out half as long as told, every second one
        const lost = told.filter(q => !stand.some(([x, z]) => Math.hypot(x - q.x, z - q.z) < .3)).length;
        const laid = named('paint').flatMap(corners);
        const cut = T.route.edges.filter(e => e.k === 'paint' && e.pts).map(e => proj(...e.pts.at(-1), T.origin))
            .filter(q => !laid.some(p => Math.hypot(p.x - q.x, p.z - q.z) < .1)).length;
        const across = laid.map(p => [p.y, routeAcross(T, p.x, p.z)])
            .filter(([, n]) => n.d < halfAt(T, n.s)).map(([y, n]) => y - n.y);
        const painted = {{ corners: across.length, high: Math.max(...across), cut }};
        beside.sort((a, b) => a[0] - b[0]);
        const low = beside[0], most = beside[Math.round(beside.length / 20)]; // lower than all, and than all but a 20th
        const high = beside[beside.length - 1];
        return {{ beside: beside.length, low, most, high, over, trees, lost, painted }};
        }}"""
    )
    # against the middle of the road, whose own asphalt lies 6 cm over it
    assert seen["beside"] > 300 and seen["most"][0] > -0.12 and seen["high"][0] < 0.12, seen
    assert seen["low"][0] > -0.35, seen  # where the other way runs close by, a metre lower
    # no bank's triangle has its middle on it since the climb has a barometer's heights (#787)
    assert seen["over"].get("fills", 0) < 0.075 and seen["over"]["roads"] < 0.25 and not seen["trees"], seen
    painted = seen["painted"]
    assert seen["lost"] == 0 and painted["corners"] > 20 and painted["high"] < 0.12 and painted["cut"] == 0, seen
