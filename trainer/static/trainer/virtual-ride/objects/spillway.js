'use strict';
/* The spillway of a mudflow dam whose body is the land's own (a fine detail of the route's relief, js/land.js): a stepped
   chute of pale concrete down its face, its middle from lm.top to lm.foot ([latitude, longitude, metres over the sea]), a
   lattice of open boxes -- treads, upright risers, lengthwise walls whose tops slope down in each box -- with a pool at its
   foot; on both sides a band of smaller boxes filled with earth as high as the land beside them, and past it a concrete
   stair up that land. The land is left out under the chute and its bands. lm.platform: the viewing terrace over its top, a ring
   of asphalt level with the route's road, its near side in under that one's edge, lm.railing the line of its railing;
   lm.intake: where the river goes into the ground behind the dam ([the ends of its slot, the dam's first], [the far ends of its
   two wings]). */
const SPILLWAY = {
  steps: 7, bays: 5, bay: 9.12, wall: 1.1, over: [.35, 5], // a lengthwise wall over its tread, at the box's lower end and its upper one
  pool: [2, 4, 3], bed: 1.6, sill: 1, // the bays it takes, from the north, and its steps up; its water over its bed
  bands: [{ side: -1, w: 7.6, open: 0 }, { side: 1, w: 11, open: 4 }], cell: 6.8, out: 15.5, rib: .6, deep: 5, // north, south: wide; the boxes left empty at its foot; further out than the chute
  stair: 1.8, tread: .5, rail: 1.2, terrace: 24, slot: 4, thick: .8, wing: [3, 1], // the terrace's railing and how wide it is; the slot between its walls, they, a wing's height at the slot and at its end
  pale: 0xc4bbaa, step: 0xbcb0a4, earth: 0x80794f, grass: 0x6d7343, water: 0x7f9a92, foam: 0xe9eeee, dark: 0x1d2224, blue: '#4f9db0'
};
// its frame: u up the valley from its foot, s to the right of that, metres
function spillwayFrame(lm, T) {
  const a = spotOf(T, lm.foot), b = spotOf(T, lm.top), L = Math.hypot(b.x - a.x, b.z - a.z), ux = (b.x - a.x) / L, uz = (b.z - a.z) / L, half = SPILLWAY.bays * SPILLWAY.bay / 2;
  return { a, b, L, ux, uz, half, at: (u, s) => [a.x + ux * u - uz * s, a.z + uz * u + ux * s] };
}
addObject('spillway', (G, lm, T, { land }) => {
  const S = SPILLWAY, { a, b, L, ux, uz, half, at } = spillwayFrame(lm, T), { at: placed, part } = sightParts(G, lm, T, land), turn = Math.atan2(-uz, ux), foot = { x: a.x - lm.x, y: 0, z: a.z - lm.z };
  const run = L / S.steps, rise = (b.y - a.y) / S.steps, level = k => a.y + k * rise, base = a.y - 6, [p0, p1, pk] = S.pool, sOf = j => j * S.bay - half, ground = (u, s) => land(...at(u, s));
  part('spillway', foot, turn, k => {
    // the treads and risers, whole across but for the pool's bays; a lengthwise wall in each box
    const stepped = from => [[from * run, base], ...Array.from({ length: S.steps - from }, (_, i) => [[(from + i) * run, level(from + i)], [(from + i + 1) * run, level(from + i)]]).flat(), [L, b.y], [L, base]];
    [[0, p0, 0], [p0, p1, pk], [p1, S.bays, 0]].forEach(([j0, j1, from]) => k.slab(stepped(from), (j1 - j0) * S.bay, S.pale, 0, 0, sOf((j0 + j1) / 2)));
    for (let j = 0; j <= S.bays; j++) for (let i = j > p0 && j < p1 ? pk : 0; i < S.steps; i++) {
      const y = level(i); k.slab([[i * run, y - 1], [(i + 1) * run, y - 1], [(i + 1) * run, y + S.over[1]], [i * run, y + S.over[0]]], S.wall, S.pale, 0, 0, sOf(j));
    }
    // the head wall over its top, as far as the terrace; the pool: its sill, the dark mouth the river comes out of
    k.box(1.6, 3.5, 2 * half - S.wall, S.pale, L + .8, b.y - 1.6, -S.wall);
    const middle = sOf((p0 + p1) / 2), wide = (p1 - p0) * S.bay - S.wall, out = pk * run;
    k.box(S.sill, 5, wide, S.pale, S.sill / 2, a.y - 4.9, middle); k.box(.2, 3, 5, S.dark, out - .05, a.y - .2, middle); k.box(.5, .5, 6, S.pale, out - .2, a.y + 2.8, middle);
    k.box(.1, 1.7, wide - 1, S.foam, -.1, a.y - 1.5, middle);
  }, false);
  const flat = (name, c, rings, more) => { const P = [], I = []; rings.forEach(r => { const n = P.length / 3; r.forEach(p => P.push(...p)); THREE.ShapeUtils.triangulateShape(r.map(p => new THREE.Vector2(p[0], p[2])), []).forEach(t => I.push(...t.map(i => n + i))); }); faceUp(P, I); return meshOf(G, P, I, new THREE.MeshLambertMaterial({ color: c, ...more }), name); };
  const ring = (u0, u1, s0, s1, y) => [[u0, s0], [u1, s0], [u1, s1], [u0, s1]].map(([u, s]) => { const [x, z] = at(u, s); return [x - lm.x, y, z - lm.z]; });
  const poolS = [sOf(p0) + S.wall / 2, sOf(p1) - S.wall / 2], white = (u0, u1, y) => ring(u0, u1, poolS[0] + 2, poolS[1] - 2, y);
  flat('pool', S.water, [ring(.5, pk * run, ...poolS, a.y + .15)]); flat('foam', S.foam, [white(pk * run - 7, pk * run - .2, a.y + .2), white(-7, .3, a.y - 1.35)]);
  // a band's boxes, each level with the land past the lower end of its outer wall, earth or grass in it; its stair of steps up the land
  const earth = [], grass = [];
  part('spillway sides', foot, turn, k => S.bands.forEach(({ side, w, open }) => {
    const cap = side > 0 ? Math.min(...lm.platform.map(p => xzOf(T, p)).map(p => routeAcross(T, p.x, p.z).y)) : Infinity; // the terrace lies over the last of them
    const s0 = side * (half + S.wall / 2), s1 = s0 + side * w, mid = (s0 + s1) / 2, n = Math.round((L + S.out) / S.cell), each = (L + S.out) / n, edge = s1 + side * S.stair / 2;
    const tops = Array.from({ length: n + 1 }, (_, i) => Math.min(cap, ground(i * each - S.out, edge) + .2)); // at its lower end: none stands over the stair
    tops.slice(0, n).forEach((y, i) => {
      const u = i * each - S.out, next = tops[i + 1], fill = y - (u > -each && i < open + Math.round(S.out / each) ? S.deep : .45), below = Math.min(fill, u < 0 ? ground(u, s0) : level(Math.min(S.steps - 1, Math.floor(u / run)))) - 1.5;
      k.slab([[u, below], [u + each, below], [u + each, y], [u, y]], S.rib, S.pale, 0, 0, s0 + side * S.rib / 2);
      k.slab([[u, ground(u, edge) - 3], [u + each, ground(u + each, edge) - 3], [u + each, Math.min(cap, ground(u + each, edge) + .25)], [u, Math.min(cap, ground(u, edge) + .25)]], S.rib, S.pale, 0, 0, s1 - side * S.rib / 2);
      k.box(S.rib, next - below, w, S.pale, u + each, below, mid); if (!i) k.box(S.rib, y - below, w, S.pale, u, below, mid);
      (i % 3 ? earth : grass).push(ring(u, u + each, s0, s1, fill));
    });
  }), false);
  flat('spillway earth', S.earth, earth); flat('spillway grass', S.grass, grass);
  part('spillway stairs', foot, turn, k => S.bands.forEach(({ side, w }) => {
    const s = side * (half + S.wall / 2 + w + S.stair / 2), line = [-S.out, L - 4], n = Math.round((line[1] - line[0]) / S.tread), high = u => Math.max(...[-.5, 0, .5].map(f => ground(u, s + f * S.stair)));
    const Y = Array.from({ length: n }, (_, i) => Math.max(high(line[0] + i * S.tread), high(line[0] + (i + 1) * S.tread)) + .06);
    k.slab([...Y.flatMap((y, i) => [[line[0] + i * S.tread, y], [line[0] + (i + 1) * S.tread, y]]), ...Y.map((y, i) => [line[0] + (i + .5) * S.tread, y - .8]).reverse()], S.stair, S.step, 0, 0, s);
  }), false);
  spillwayTerrace(G, lm, T, part, flat); spillwayIntake(lm, T, part, land);
  // the app keeps its grass off it all, as off a road (desktop/page/grass.js)
  const bare = (w, pts) => (T.roadsDrawn = T.roadsDrawn || []).push({ w, pts }), [north, south] = S.bands, mid = (south.w - north.w) / 2;
  bare(2 * (half + S.stair) + S.wall + north.w + south.w, [-S.out, L + 2].map(u => { const [x, z] = at(u, mid), { lat, lon } = unproj(x, z, T.origin); return [lat, lon]; }));
  bare(S.slot + 2 * S.thick, lm.intake[0]); bare(S.terrace, [lm.platform[2], lm.platform[7]]); // from the road to its far side
}, (lm, T) => {
  const S = SPILLWAY, { b, L, ux, uz, half, at } = spillwayFrame(lm, T), [north, south] = S.bands, all = b.y + 30, [p, q] = lm.intake[0].map(o => xzOf(T, o)), far = Math.hypot(q.x - p.x, q.z - p.z);
  const box = (x, z, dx, dz, along, wide) => [new THREE.Vector4(x, z, dx, dz), new THREE.Vector4(along, wide, all, all), 'spillway'];
  return [{ of: lm.of || lm, boxes: [box(...at(L / 2 - 1, (south.w - north.w) / 2), ux, uz, L / 2 + 1, half + S.wall / 2 + (north.w + south.w) / 2 - S.rib / 2),
    box((p.x + q.x) / 2, (p.z + q.z) / 2, (q.x - p.x) / far, (q.z - p.z) / far, far / 2, (S.slot + S.thick) / 2)] }];
});
// the terrace: its asphalt as high as the route's road right across from there, its near side going down under that one's edge as a
// lay-by's does (js/racetrack.js), on a body of concrete out over the boxes; its railing
function spillwayTerrace(G, lm, T, part, flat) {
  const S = SPILLWAY, high = (x, z) => routeAcross(T, x, z).y + ROAD_LIFT_M, top = lm.platform.map(p => { const { x, z } = xzOf(T, p); return [x - lm.x, high(x, z), z - lm.z]; });
  const under = top.map(([x, y, z]) => { const n = routeNearest(T, x + lm.x, z + lm.z), o = sampleAt(T, n.s, {}), k = LAYBY_IN_M / n.d; return n.d < halfAt(T, n.s) + LAYBY_IN_M && [x + (o.x - lm.x - x) * k, y - LAYBY_UNDER_M, z + (o.z - lm.z - z) * k]; });
  flat('grounds', GROUND_LOOKS.tarmac[0], [top, ...top.slice(1).flatMap((p, i) => (under[i] && under[i + 1] ? [[top[i], p, under[i + 1], under[i]]] : []))]).userData.of = 'tarmac';
  part('spillway terrace', { x: 0, y: Math.min(...top.map(p => p[1])) - .05, z: 0 }, 0, k => k.slab(top.map(([x, , z]) => [x, z]), S.deep, S.pale, 0, -S.deep / 2, 0, 0, Math.PI / 2), false);
  const rails = new THREE.Group(); rails.position.set(-lm.x, 0, -lm.z); G.add(rails);
  addEdges(rails, T, [{ k: 'fence', of: 'bars', h: S.rail, c: S.blue, pts: lm.railing }], high);
}
// the intake: its slot's walls as high as the land beside them, the dark between, beams across, and its wings out to the river
function spillwayIntake(lm, T, part, land) {
  const S = SPILLWAY, [[a, b], ends] = lm.intake.map(l => l.map(p => xzOf(T, p))), L = Math.hypot(b.x - a.x, b.z - a.z), turn = Math.atan2(a.z - b.z, b.x - a.x), off = (S.slot + S.thick) / 2, wide = S.slot + 2 * S.thick;
  const there = (u, v) => land(a.x + Math.cos(turn) * u + Math.sin(turn) * v, a.z - Math.sin(turn) * u + Math.cos(turn) * v) + S.over[0], floor = there(L, 0) - 1.5;
  part('spillway intake', { x: a.x - lm.x, y: 0, z: a.z - lm.z }, turn, k => {
    [-off, off].forEach(v => { const n = Math.round(L / 4), tops = Array.from({ length: n + 1 }, (_, i) => [L * i / n, there(L * i / n, v)]); k.slab([[L, floor - 1], [0, floor - 1], ...tops], S.thick, S.pale, 0, 0, v);
      k.slab([[L, floor], [0, floor], ...tops.map(([u, y]) => [u, Math.max(floor, y - 1)])], .1, S.dark, 0, 0, v - Math.sign(v) * S.thick / 2); });
    k.box(L, .2, wide, S.dark, L / 2, floor, 0); k.box(S.thick, there(0, 0) - floor, wide, S.pale, 0, floor, 0); [.35, .7].forEach(f => k.box(S.thick, .6, wide, S.pale, L * f, there(L * f, 0) - .7, 0));
  }, false);
  ends.forEach((p, i) => {
    const v = i ? off : -off, x = b.x + Math.sin(turn) * v, z = b.z + Math.cos(turn) * v, W = Math.hypot(p.x - x, p.z - z);
    part('spillway intake', { x: x - lm.x, y: Math.min(land(x, z), land(p.x, p.z)), z: z - lm.z }, Math.atan2(z - p.z, p.x - x), k => k.slab([[0, -2], [W, -2], [W, S.wing[1]], [0, S.wing[0]]], S.thick, S.pale), false);
  });
}
