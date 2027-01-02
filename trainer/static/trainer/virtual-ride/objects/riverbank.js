'use strict';
/* A river's far bank cast in concrete in two tiers, along lm.line ([[latitude, longitude, the height over the sea of its wall's
   top], ...], the water on its right): from under the water up a slab of big plates, between lm.slab[0] and [1] metres along it --
   past them a slope of earth --, a ledge with a track, an upright wall, and the ground level behind its top. The land comes up to
   that (a fine detail of the route's relief, js/land.js) and is left out under it all. lm.bed: the river's floor beside it, told
   the same way, cut as a trench for the route's own river to lie in; lm.sills: [[latitude, longitude], ...], walls across it, the
   water white under each. */
const RIVERBANK = {
  wall: 4.5, ledge: 5.5, foot: 15.5, under: 1.5, back: 8, cap: .5, step: 5.6, // metres up, and out from the wall's face: to the ledge's edge, to the slab's foot, to the end of the ground behind
  sunk: .5, over: 1, // the slab's foot under the river's floor; how far over that floor the land comes under it
  bed: 7, bend: 1, sill: { thick: 1, wide: 13, white: 7, over: .25, fall: 5 }, // a box of the land left out strays no further from the wall's line
  streaks: 11.2, plates: 12, // how many metres of each a picture holds
  pale: '#b9b09a', brown: '#978b7a', track: '#857860', foam: 0xe6eeee
};
// its stations, a cast panel apart: the wall's top there, metres along it, and the way out across it, from the river
function riverbankRun(T, lm) {
  const q = along(lm.line.map(p => spotOf(T, p)), RIVERBANK.step); let s = 0;
  return q.map((p, i) => {
    const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z);
    if (i) s += Math.hypot(p.x - a.x, p.z - a.z);
    return { ...p, s, rx: (b.z - a.z) / L, rz: (a.x - b.x) / L };
  });
}
const riverbankBed = (T, lm) => along(lm.bed.map(p => spotOf(T, p)), 3);
// cast concrete: panels with a level line half way up, dark where the water runs down from the top; and plates with dark joints, cracked
const RIVERBANK_FACES = {
  wall: () => greys(512, 192, (g, w, h) => {
    const r = rng(61);
    for (const k of [0, 1]) { const v = 236 - 12 * k; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(k * w / 2, 0, w / 2, h); }
    g.fillStyle = 'rgba(0,0,0,.05)'; for (let y = 6; y < h; y += 12) g.fillRect(0, y, w, 1);
    for (let i = 0; i < 150; i++) { const a = r(); g.fillStyle = `rgba(30,26,20,${(.05 + .2 * a * a).toFixed(3)})`; g.fillRect(r() * w, 0, 1 + r() * 4, h * (.15 + .85 * r() * r())); }
    g.fillStyle = 'rgba(0,0,0,.4)'; g.fillRect(0, h / 2, w, 2); for (const x of [0, w / 2]) g.fillRect(x, 0, 2, h);
  }),
  slab: () => greys(512, 512, (g, w, h) => {
    const r = rng(67); g.fillStyle = '#e4e4e4'; g.fillRect(0, 0, w, h);
    stains(g, r, 90, w, h, .08);
    g.fillStyle = '#5c5750'; for (let k = 0; k < 3; k++) g.fillRect(k * w / 3, 0, 3, h); for (let k = 0; k < 4; k++) g.fillRect(0, k * h / 4, w, 3);
    g.strokeStyle = 'rgba(40,36,30,.4)'; g.lineWidth = 1;
    for (let i = 0; i < 14; i++) { let x = r() * w, y = r() * h; const t = r() * 7; g.beginPath(); g.moveTo(x, y); for (let k = 0; k < 9; k++) { const a = t + (r() - .5) * 1.6, l = 6 + r() * 16; x += Math.cos(a) * l; y += Math.sin(a) * l; g.lineTo(x, y); } g.stroke(); }
  }),
  foam: () => greys(128, 256, (g, w, h) => {
    const r = rng(71); g.fillStyle = '#fff'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 120; i++) { g.fillStyle = `rgba(70,100,115,${(.08 + .3 * r() * r()).toFixed(3)})`; g.fillRect(r() * w, r() * h, 1 + r() * 4, h * (.06 + .3 * r())); }
  }),
  ground: () => null,
};
addObject('riverbank', (G, lm, T, { land }) => {
  const B = RIVERBANK, { part } = sightParts(G, lm, T, land), run = riverbankRun(T, lm), bed = riverbankBed(T, lm), own = landColour(T, T.route.land), c = new THREE.Color(), bins = new Map();
  const bin = name => edgeBin(bins, name, () => edgeMat(RIVERBANK_FACES[name]())), pale = new THREE.Color(B.pale), brown = new THREE.Color(B.brown), track = new THREE.Color(B.track);
  const turf = steep => p => { c.copy(track); if (own) own.at(p.x, p.z, p.y, nearest(T, p.x, p.z), steep, c); return c; }; // a sight built without its route's land has no colours of it
  // the foot of it all, on the river's floor there, as metres under the wall's top; the slab's in one line, so that its plates lie in one plane
  run.forEach(p => { const x = p.x - p.rx * B.foot, z = p.z - p.rz * B.foot; p.floor = bed.reduce((a, b) => (Math.hypot(b.x - x, b.z - z) < Math.hypot(a.x - x, a.z - z) ? b : a)).y - p.y; });
  const [from, to] = lm.slab.map(s => run.findIndex(p => p.s >= s)), [f0, f1] = [from, to].map(i => run[i].floor - B.sunk);
  run.slice(from, to + 1).forEach((p, i) => { p.floor = f0 + (f1 - f0) * i / (to - from); });
  const low = -B.wall - .15, slope = p => [[-B.foot - B.under, p.floor - B.under], [-B.foot, p.floor], [-B.ledge, low]];
  edgeBand(bin('wall'), run, [[0, -B.wall], [0, 0]], pale, B.streaks, B.wall); edgeBand(bin('wall'), run, [[0, 0], [B.cap, 0]], pale, B.streaks, B.wall);
  edgeBand(bin('slab'), run.slice(from, to + 1), slope, brown, B.plates, B.plates);
  [run.slice(0, from + 1), run.slice(to)].forEach(r => edgeBand(bin('ground'), r, slope, turf(.4)));
  edgeBand(bin('ground'), run, [[-B.ledge, low], [0, -B.wall]], track); edgeBand(bin('ground'), run, [[B.cap, 0], [B.back - 1, 0], [B.back, -.6]], turf(0));
  // closed at its two ends, from its section down to the slab's foot
  [[run[0], run[1]], [run[run.length - 1], run[run.length - 2]]].forEach(([p, q]) => {
    const section = [...slope(p).slice(1), [0, -B.wall], [0, 0], [B.back, 0]], f = .02 / Math.hypot(q.x - p.x, q.z - p.z), end = { ...p, x: p.x + (q.x - p.x) * f, z: p.z + (q.z - p.z) * f };
    section.slice(1).forEach(([a, h], i) => { const [a0, h0] = section[i]; edgeBand(bin('wall'), [{ ...end, x: end.x + p.rx * a0, z: end.z + p.rz * a0, s: a0, h: h0 }, { ...end, x: end.x + p.rx * a, z: end.z + p.rz * a, s: a, h }], o => [[0, p.floor - B.under], [0, o.h]], pale, B.streaks, B.wall); });
  });
  // the sills, each as high as the water drawn above it, white down to the water below
  lm.sills.map(p => xzOf(T, p)).forEach(p => {
    const i = bed.reduce((k, b, j) => (Math.hypot(b.x - p.x, b.z - p.z) < Math.hypot(bed[k].x - p.x, bed[k].z - p.z) ? j : k), 1), a = bed[i - 1], b = bed[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z), rx = (b.x - a.x) / L, rz = (b.z - a.z) / L, S = B.sill, r = rng(i);
    const wet = u => Math.max(...[-2, 0, 2].map(v => land(p.x + rx * u - rz * v, p.z + rz * u + rx * v))) + RIVER_BED_M + .04, y = wet(-S.thick) + S.over, down = u => wet(u) - y + .08;
    part('sill', { x: p.x - lm.x, y, z: p.z - lm.z }, Math.atan2(-rz, rx), k => k.box(S.thick, 4, S.wide, B.pale, 0, -4, 0), false);
    const white = [...Array(9)].map((_, k) => { const s = (k / 8 - .5) * S.white; return { x: p.x - rz * s, y, z: p.z + rx * s, rx, rz, s, end: S.fall * (k % 8 ? .7 + .5 * r() : .45) }; });
    edgeBand(bin('foam'), white, q => [[-S.thick, -.15], [-.2, .05], [S.thick / 2 + .3, .02], [S.thick + .3, down(2) * .45], [S.thick + .9, down(2)], [q.end, down(q.end)]], new THREE.Color(B.foam), 5, 6);
  });
  const at = new THREE.Group(); at.position.set(-lm.x, 0, -lm.z); G.add(at);
  bins.forEach((b, name) => { const m = edgeMesh(b); m.name = name === 'ground' ? 'lawn' : 'riverbank ' + name; at.add(m); }); // the app lays the land's grain on a 'lawn' (desktop/page/soil.js)
  const middle = run.map(p => unproj(p.x - p.rx * B.foot / 2, p.z - p.rz * B.foot / 2, T.origin));
  (T.roadsDrawn = T.roadsDrawn || []).push({ w: B.foot + 1, pts: middle.map(({ lat, lon }) => [lat, lon]) }); // the app keeps its grass off it, as off a road
}, (lm, T) => {
  const B = RIVERBANK, run = riverbankRun(T, lm), boxes = [], of = lm.of || lm;
  // the land left out from just behind the wall to where the slab comes down to the river's floor, in boxes as long as the wall's line lets them
  const chord = (i, j) => {
    const p = run[i], q = run[j], L = Math.hypot(q.x - p.x, q.z - p.z), ux = (q.x - p.x) / L, uz = (q.z - p.z) / L, off = run.slice(i, j + 1).map(r => (r.z - p.z) * ux - (r.x - p.x) * uz);
    return { p, q, L, ux, uz, j, least: Math.min(...off), most: Math.max(...off) };
  };
  // how far a box goes past a station: where the line bends all over the section there, or a wedge of land stood between two;
  // at the bank's end over none of it, or the land was left out beyond its end wall
  const past = (c, p, way, end) => { const far = [-B.foot, B.cap].map(o => way * o * (p.rx * c.ux + p.rz * c.uz)); return end ? Math.min(...far) - .1 : Math.max(...far) + .1; };
  for (let i = 0; i + 1 < run.length;) {
    let c = chord(i, i + 1); for (let j = i + 2, d; j < run.length && (d = chord(i, j)).most - d.least < B.bend; j++) c = d;
    const back = c.least - B.cap / 2, half = (B.foot - B.over) / 2, off = back + half, e0 = past(c, c.p, -1, !i), e1 = past(c, c.q, 1, c.j + 1 === run.length), mid = (e1 - e0) / 2;
    boxes.push([new THREE.Vector4((c.p.x + c.q.x) / 2 - c.uz * off + c.ux * mid, (c.p.z + c.q.z) / 2 + c.ux * off + c.uz * mid, c.ux, c.uz), new THREE.Vector4((c.L + e0 + e1) / 2, half, c.p.y + 1, c.q.y + 1), 'riverbank']);
    i = c.j;
  }
  return [{ of, boxes }, { of, w: B.bed, steep: true, q: riverbankBed(T, lm), bed: () => riverbankBed(T, lm) }];
});
