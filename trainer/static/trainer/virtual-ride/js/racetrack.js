'use strict';
/* ---------------- A racetrack's ground: levelled land, what is laid on it, and the kerbs and the paint along the road ---------------- */
// A racetrack lies on levelled ground, its run-off flush with it (the maintainer, 2026-12-27, of the Sokol racetrack): the
// land goes LEVEL_UNDER_M under the road out to LEVEL_FROM_M from its middle, and further off eases over LEVEL_OVER_M into
// a mean of all the stretches round the place, the nearer the more -- between two of them, metres apart in height, it slopes
// and never steps. On from there it is the map's relief (js/world.js routeLand).
const LEVEL_UNDER_M = .1, LEVEL_FROM_M = 16, LEVEL_OVER_M = 45, LEVEL_REACH_M = 400;
function trackLevel(T, x, z, n) {
  const k = smooth((n.d - LEVEL_FROM_M) / LEVEL_OVER_M); let sum = 0, all = 0;
  if (k) coarseWithin(T, x, z, LEVEL_REACH_M, (i, d) => { const w = (1 - d / LEVEL_REACH_M) ** 2 / (d * d + 100); sum += w * T.C.y[i]; all += w; });
  return n.y + (all ? (sum / all - n.y) * k : 0) - LEVEL_UNDER_M;
}

/* "grounds": [{ of, pts }, ...]: what is laid on the land, each a ring of [latitude, longitude] with no hole in it: "asphalt" a
   lane's, "paving" a paddock's or a car park's, "gravel" the pebbles inside a racetrack's barriers, "runoff" the smooth
   asphalt past its kerbs, on the pebbles, "concrete" an apron's, "green" and "blue" painted asphalt; and on any road's land:
   "tarmac" a square's or a car park's, of the road's own colour, with "lawn" and "slabs" on it, its islands' grass and paving; the
   kinds lie one on another by the number they have here. Each ring is cut along the land's own cells and laid GROUND_UP_M over it,
   so that no corner of the land comes through; on a land with no fine cells (js/land.js) it is cut along its wide ones */
const GROUND_LOOKS = { asphalt: ['#807870', 0], paving: ['#a69686', 0], concrete: ['#c2b8a4', 1], gravel: ['#8c8279', 1], runoff: ['#968a7e', 2], green: ['#389a78', 3], blue: ['#66a2c2', 3],
  tarmac: ['#6c6a67', 0], lawn: ['#54722f', 2], slabs: ['#94867a', 3] };
const GROUND_UP_M = .03, GROUND_LAYER_M = .02, SQUARE_UP_M = .07; // a square lies level with the road over it, a racetrack's grounds a little under it
// whether (x, z) lies on a route's grounds, or within m metres of them; hard: on what no grass and no tree grows on -- by the
// uppermost there, a lawn on a square's asphalt grows both
function onGrounds(T, x, z, m = 0, hard = false) {
  if (!T.laidRings) T.laidRings = (T.route.grounds || []).map(({ of, pts }) => {
    const ring = pts.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), xs = ring.map(p => p[0]), zs = ring.map(p => p[1]);
    return { of, ring, x0: Math.min(...xs), x1: Math.max(...xs), z0: Math.min(...zs), z1: Math.max(...zs) };
  });
  const there = T.laidRings.filter(g => x > g.x0 - m && x < g.x1 + m && z > g.z0 - m && z < g.z1 + m && (insideRing(g.ring, x, z) || (m > 0 && ringGap(g.ring, x, z) < m)));
  return there.length > 0 && !(hard && there.reduce((a, b) => (GROUND_LOOKS[b.of][1] > GROUND_LOOKS[a.of][1] ? b : a)).of === 'lawn');
}
// on a square's or a car park's, no racetrack's
const onSquare = (T, x, z, m, hard) => T.route.scenery !== 'racetrack' && onGrounds(T, x, z, m, hard);
// the part of a ring on one side of a line: keep(p) how far a point is past it, on the kept side above nought
function cutRing(ring, keep) {
  const out = [];
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length], a = keep(p), b = keep(q);
    if (a >= 0) out.push(p);
    if ((a > 0 && b < 0) || (a < 0 && b > 0)) { const f = a / (a - b); out.push([p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f]); }
  });
  return out;
}
// a ring in pieces, one to a triangle of the land's cells: rows, then the row's cells, then a cell's two halves, split as
// the land's are (js/world.js groundOf)
function overCells(ring, { x0, z0, cw, ch }, piece) {
  const range = (list, k, from, size) => { const v = list.map(p => (p[k] - from) / size); return [Math.floor(Math.min(...v)), Math.ceil(Math.max(...v))]; };
  const [j0, j1] = range(ring, 1, z0, ch);
  for (let j = j0; j < j1; j++) {
    const z = z0 + j * ch, row = cutRing(cutRing(ring, p => p[1] - z), p => z + ch - p[1]); if (row.length < 3) continue;
    const [i0, i1] = range(row, 0, x0, cw);
    for (let i = i0; i < i1; i++) {
      const x = x0 + i * cw, cell = cutRing(cutRing(row, p => p[0] - x), p => x + cw - p[0]); if (cell.length < 3) continue;
      const past = p => (p[0] - x) / cw + (p[1] - z) / ch - 1; // past the diagonal
      piece(cutRing(cell, p => -past(p))); piece(cutRing(cell, past));
    }
  }
}
function layGrounds(grp, T, grounds, ground, cells) {
  const kinds = new Map();
  grounds.forEach(({ of, pts }) => {
    if (!kinds.has(of)) kinds.set(of, []);
    const P = kinds.get(of), up = GROUND_UP_M + GROUND_LAYER_M * GROUND_LOOKS[of][1] + (T.route.scenery === 'racetrack' ? 0 : SQUARE_UP_M);
    overCells(pts.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), cells, bit => {
      if (bit.length < 3) return;
      THREE.ShapeUtils.triangulateShape(bit.map(p => new THREE.Vector2(p[0], p[1])), []).forEach(t => {
        const [a, b, c] = t.map(k => bit[k]), turn = (b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1]);
        if (Math.abs(turn) > 1e-6) (turn > 0 ? [a, b, c] : [a, c, b]).forEach(p => P.push(p[0], ground(p[0], p[1]) + up, p[1])); // face up
      });
    });
  });
  kinds.forEach((P, of) => {
    const [c, layer] = GROUND_LOOKS[of], g = new THREE.BufferGeometry(), N = new Float32Array(P.length);
    for (let i = 1; i < N.length; i += 3) N[i] = 1; // level: a cell's own slant would show as facets
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3));
    const m = new THREE.Mesh(g, laidOver(new THREE.MeshLambertMaterial({ color: c }), layer)); m.name = 'grounds'; m.userData.of = of; grp.add(m);
  });
}
// A flat thing a few centimetres over another: far off the two are nearer each other than the depth buffer tells apart,
// and they flickered; drawn so much nearer the eye by their layer, they keep their order
const laidOver = (mat, layer) => Object.assign(mat, { polygonOffset: true, polygonOffsetFactor: -layer, polygonOffsetUnits: -4 * layer });

// Kinds of edges a racetrack has (js/roadside.js "edges"): paint, kerbs and tyre marks, flat on its shoulder or along a line of
// their own, as high there as by the road: the land by it is LEVEL_UNDER_M under it
Object.assign(EDGES, { paint: edgePaint, kerb: edgeKerb, rubber: edgeRubber, layby: edgeLayby });
const PAINT_UP_M = .045, KERB_UP_M = .05, KERB_END_M = 6, RUBBER_UP_M = .08;
const paintUp = p => PAINT_UP_M + (p.level ? 0 : LEVEL_UNDER_M);
// a line of its own crossing the road lies on that, as high as it is right there -- by its nearest sample a crossing's stripes
// stood 9 cm over it on a climb (2026-12-28) --, not on the land let down under it
const overRoad = (T, e, runs) => (e.pts ? runs.map(run => run.map(p => { const n = routeAcross(T, p.x, p.z); return n.d < LEVEL_FROM_M ? { ...p, y: Math.max(p.y, n.y - LEVEL_UNDER_M) } : p; })) : runs);
function edgePaint(bins, T, e, runs) {
  const bin = edgeBin(bins, 'paint', () => laidOver(edgeMat(), 4)), c = new THREE.Color(e.c);
  const [a, b] = [].concat(e.w, e.w), s0 = e.pts ? 0 : routeAt(T, e.from), s1 = e.pts ? null : routeAt(T, e.to); // one that widens or narrows along its way
  const up = p => e.up || paintUp(p); // "up": so high over the land there, a crossing's stripes on a road's own asphalt
  overRoad(T, e, runs).forEach(run => {
    const L = (s1 ?? run[run.length - 1].s) - s0;
    edgeBand(bin, run, p => { const w = lerp(a, b, (p.s - s0) / L); return [[e.mid ? -w : 0, up(p)], [w, up(p)]]; }, c);
  });
}
// a lay-by's ground, as high as the road's asphalt, going down under its edge: no line of the shoulder is seen between them,
// and the edge is the asphalt's own -- laid over it, the gravel's shorter pieces cut teeth in it round a bend
const LAYBY_IN_M = .5, LAYBY_UNDER_M = .04;
function edgeLayby(bins, T, e, runs) {
  const bin = edgeBin(bins, 'grounds ' + e.of, () => edgeMat()), c = new THREE.Color(e.c || GROUND_LOOKS[e.of][0]); bin.of = e.of;
  runs.forEach(run => edgeBand(bin, run, p => [[-LAYBY_IN_M, ROAD_LIFT_M - LAYBY_UNDER_M], [laybyAt(T, p.s, e.side), ROAD_LIFT_M]], c));
}
// a kerb comes out of nothing over its first metres and goes back into it over its last: its picture is cut there, the line at the asphalt's edge left.
// Not at a ring's join, where the same kerb goes on (js/reverse.js cuts it in two there)
function edgeKerb(bins, T, e, runs) {
  const bin = edgeBin(bins, `kerb ${e.c}${e.teeth ? ' teeth' : ''}`, () => laidOver(edgeMat(kerbPicture(e)), 5)), white = new THREE.Color(1, 1, 1);
  overRoad(T, e, runs).forEach(run => {
    const s0 = run[0].s, s1 = run[run.length - 1].s, a = !e.pts && s0 < 1 ? -KERB_END_M : s0, b = !e.pts && s1 > T.L - 1 ? T.L + KERB_END_M : s1;
    edgeBand(bin, run, p => { const k = Math.min(1, (Math.min(p.s - a, b - p.s) + .5) / KERB_END_M), w = e.w * k, y = paintUp(p); return [[0, y], [w * .15, y + KERB_UP_M * k], [w * .85, y + KERB_UP_M * k], [w, y - .06]]; }, white, KERB_LONG_M, e.w);
  });
}
// KERB_LONG_M of a kerb, the road at the picture's bottom: a pale line at the asphalt's edge, slabs of concrete two of a colour
// by turns, the paint worn off them by the tyres, and past them a ribbed strip of the paint behind -- or, "teeth", a row of
// triangles with their tips to the road, two of the second colour, then three of that paint worn
const KERB_LONG_M = 4.4, KERB_SLAB_M = .55, KERB_LINE_M = .13, TOOTH_M = .44;
function kerbPicture({ c: [one, two, back], w: wide, teeth }) {
  const px = 1024 / KERB_LONG_M, deep = teeth ? .95 : .82, past = KERB_LINE_M + deep;
  return greys(1024, Math.round(wide * px), (g, w, h) => {
    const r = rng(23), box = (c, x, y, a, b) => { g.fillStyle = c; g.fillRect(x, y, a, b); }, tip = (c, ...p) => { g.fillStyle = c; g.beginPath(); p.forEach(q => g.lineTo(...q)); g.fill(); };
    g.setTransform(px, 0, 0, -px, 0, h); // in metres
    box(back, 0, 0, KERB_LONG_M, wide); box('#c9c4bb', 0, 0, KERB_LONG_M, KERB_LINE_M);
    for (let i = 0; i < 8; i++) {
      const x = i * KERB_SLAB_M; box(i % 4 < 2 ? one : two, x, KERB_LINE_M, KERB_SLAB_M, deep);
      for (let k = 0; k < 60; k++) box(`rgba(152,141,129,${.2 + .5 * r()})`, x + r() * .5, KERB_LINE_M + r() * (deep - .06), .01 + .1 * r() * r(), .01 + .05 * r());
      box('rgba(52,46,44,.6)', x, KERB_LINE_M, .015, deep);
    }
    if (!teeth) { for (let x = 0; x < KERB_LONG_M; x += .08) box('rgba(16,34,52,.3)', x, past, .03, wide - past); return; }
    for (let i = 0; i < 10; i++) {
      const x = i * TOOTH_M, up = past + .85; tip(i % 5 < 2 ? two : '#8ba794', [x + .03, up], [x + .41, up], [x + .22, past + .02]); tip('rgba(20,40,34,.22)', [x + .32, up], [x + .41, up], [x + .22, past + .02]);
    }
  });
}
// tyre marks, a bundle of them w metres wide along its line: a dozen thin dark lines, each with a beginning, an end and a way of its own; "dark": how dark they are
function edgeRubber(bins, T, e, runs) {
  const opacity = e.dark || 1, bin = edgeBin(bins, 'rubber ' + opacity, () => laidOver(new THREE.MeshLambertMaterial({ map: rubberPicture(), transparent: true, opacity, depthWrite: false, side: THREE.DoubleSide }), 6));
  // each of its edges over the road there: the road falls along its way, and a wide band lies askew on it
  const up = (p, a) => { const n = routeNearest(T, p.x + p.rx * a, p.z + p.rz * a); return RUBBER_UP_M + (n.d < LEVEL_FROM_M ? n.y - p.y : LEVEL_UNDER_M); };
  runs.forEach(run => edgeBand(bin, run, p => [-e.w / 2, e.w / 2].map(a => [a, up(p, a)]), new THREE.Color(1, 1, 1), run[run.length - 1].s, e.w));
}
function rubberPicture() {
  return canvasTex(1024, 256, (g, w, h) => {
    const r = rng(31);
    for (let i = 0; i < 12; i++) {
      const x0 = w * .35 * r(), x1 = w * (.65 + .35 * r()), y0 = h * (.08 + .84 * r()), y1 = h * (.08 + .84 * r()), bow = h * (.3 * r() - .15), wide = 3 + 3 * r(), dark = .1 + .15 * r();
      for (let x = x0; x < x1; x += 4) { const t = (x - x0) / (x1 - x0); g.fillStyle = `rgba(24,22,22,${dark * Math.min(1, 6 * t, 6 * (1 - t))})`; g.fillRect(x, lerp(y0, y1, t) + bow * Math.sin(Math.PI * t), 4, wide); }
    }
  });
}

/* "track": what a racetrack has beside its road, each thing on a spot of its own:
     stands   [{ line, base, rows, step, seats, section, stair, roof, bank }]   a grandstand along its line -- the foot of its
              front, [[lat, lon], [lat, lon]], the seats rising to the right of it --: a wall `base` metres high, then so many
              rows, each step[0] metres deep and step[1] higher; its sections, `section` metres long, in the colours of
              `seats` by turns, a stair `stair` metres wide between them; roof: a covered one's, its colour; rooms: so many
              metres of its back at the line's either end with a floor of rooms; bank: an open one stands before an earth bank of that colour, as high
     pits     { line, blocks: [{ from, to, deep, h, look }] }   the pit building along its line, its front to the left of it:
              blocks from and to so many metres along it, their looks pitsFigure's
     gantries [{ line, h, board, lights }]    a truss arch over the road, a tower at either end of its line, its beam h metres
              over the road; board: a board under it from so many metres along the line to so many; lights: the start's lamps so
              many metres along it, their front to the right of the line
     posts    [[lat, lon], ...]             marshals' posts: a roofed platform, its front to the road
     boards   [[lat, lon, text, bearing], ...] braking boards, read by who rides on that bearing
     masts    [[lat, lon], ...]             floodlight masts (they give no light)
     slopes   [[[lat, lon, up], ...], ...]  a bridge's paved banks: a fan of its corners, so many metres over the ground
     mounds   [{ line, h, w, c }]           a long heap of earth along its ridge, h metres high, each slope w metres wide */
const TRACK = { concrete: 0xbfb8aa, step: 0xa3a4a2, dark: 0x3b414c, door: 0x33363a, glass: 0x3c4a57, steel: 0xaab0b4, back: 0xa3a29e, shade: 0x5f6469, pale: 0xb9b5ae, panel: 0x6a6763, cream: 0xae9f8f };
function addTrackside(grp, T, track, ground) {
  const G = new THREE.Group(), { at, part } = sightParts(G, { x: 0, z: 0 }, T, ground); grp.add(G);
  // a line's middle, its length and the turn that lays x along it, z to its right
  const along = line => { const [a, b] = line.map(at); return { p: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2 }, L: Math.hypot(b.x - a.x, b.z - a.z), turn: Math.atan2(a.z - b.z, b.x - a.x), a, b }; };
  (track.stands || []).forEach(s => { const { p, L, turn } = along(s.line), m = part('stand', p, turn, standFigure(s, L)); m.add(standSeats(s, L)); });
  if (track.pits) { const { p, L, turn } = along(track.pits.line); part('pits', p, turn, pitsFigure(track.pits, L)); }
  (track.gantries || []).forEach(g => { const { a, L, turn } = along(g.line), y = Math.max(a.y, routeNearest(T, a.x, a.z).y); part('gantry', { ...a, y }, turn, gantryFigure(g, L)); });
  (track.posts || []).forEach(q => { const p = at(q), n = routeNearest(T, p.x, p.z), o = sampleAt(T, n.s, {}); part('post', p, Math.atan2(o.x - p.x, o.z - p.z), marshalFigure); });
  (track.boards || []).forEach(([lat, lon, text, bearing]) => boardFigure(part, at([lat, lon]), text, -bearing * Math.PI / 180));
  (track.masts || []).forEach(q => part('mast', at(q), 0, (k, root) => { k.cyl(.22, .12, MAST_M + root, TRACK.steel, 0, -root, 0, 6); k.box(1.6, .35, .3, TRACK.dark, 0, MAST_M - .2, 0); }));
  (track.mounds || []).forEach(m => moundOf(G, m, at, ground));
  if (track.slopes) {
    const P = [], I = []; track.slopes.forEach(s => { const from = P.length / 3; s.forEach(q => { const p = at(q); P.push(p.x, p.y + q[2], p.z); }); for (let i = 1; i + 1 < s.length; i++) I.push(from, from + i, from + i + 1); });
    faceUp(P, I); meshOf(G, P, I, litFromAbove(new THREE.MeshLambertMaterial({ color: 0xb9b09c, side: THREE.DoubleSide })), 'slopes');
  }
}
const MAST_M = 20;
// a heap of earth under dry grass, its section a bell's, uneven, running out over its last metres at either end
const MOUND_STEP_M = 5, MOUND_END_M = 60, MOUND_ROWS = [-1, -.8, -.6, -.4, -.2, 0, .2, .4, .6, .8, 1];
function moundOf(G, m, at, ground) {
  const P = [], C = [], I = [], c = new THREE.Color(m.c), [a, b] = m.line.map(at), L = Math.hypot(b.x - a.x, b.z - a.z), n = Math.round(L / MOUND_STEP_M), dx = (b.x - a.x) / L, dz = (b.z - a.z) / L, wide = MOUND_ROWS.length;
  for (let i = 0; i <= n; i++) MOUND_ROWS.forEach((v, j) => {
    const s = L * i / n, x = a.x + dx * s - dz * v * m.w, z = a.z + dz * s + dx * v * m.w, bell = .5 + .5 * Math.cos(Math.PI * v), k = .8 + .2 * vnoise(x * .06, z * .06) + .2 * vnoise(x * .7, z * .7), q = P.length / 3;
    P.push(x, ground(x, z) - .1 + m.h * smooth(Math.min(s, L - s) / MOUND_END_M) * bell * (.8 + .4 * vnoise(x * .04, z * .04)), z); C.push(c.r * k, c.g * k, c.b * k);
    if (i && j) I.push(q, q - 1, q - wide, q - 1, q - wide - 1, q - wide);
  });
  faceUp(P, I); meshOf(G, P, I, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), 'mound').geometry.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
}
// a stand's concrete: its front wall and its ends, and behind its rows an earth bank or, under a wedge of a roof, a hall
const standTop = s => s.base + s.rows * s.step[1], standDeep = s => s.rows * s.step[0];
function standFigure(s, L) {
  return (k, root) => {
    if (s.roof) return roofedStand(k, root, s, L);
    const top = standTop(s), deep = standDeep(s), C = TRACK; k.box(L, s.base + root, .3, C.concrete, 0, -root, .15);
    [-1, 1].forEach(e => { for (let i = 0; i < s.rows; i += 3) { const d = Math.min(3, s.rows - i) * s.step[0]; k.box(.3, s.base + i * s.step[1] + root, d, C.concrete, e * (L / 2 - .15), -root, i * s.step[0] + d / 2); } });
    k.slab([[0, -1], [0, top], [5, top + .4], [8, top - .2], [8 + top * 1.7, -1]], L + 6, s.bank, 0, 0, deep, -Math.PI / 2);
  };
}
// The main stand of the Sokol racetrack, as the film of a race there shows it (2025), in metres past its last row and over it:
// a hall behind the rows, a floor of rooms hung out of it at either end, columns under the roof's back edge and the sky
// seen between them over the hall's wall
const ROOF_M = { from: -2.8, to: 16.2, up: 2.9, face: 2.9 }, HALL_M = 8, HANG_M = 11.6, COLUMN_EVERY_M = 6.25;
function roofedStand(k, root, s, L) {
  const C = TRACK, top = standTop(s), deep = standDeep(s), under = top + ROOF_M.up, hall = deep + HALL_M, hang = deep + HANG_M, from = deep + ROOF_M.from, back = deep + ROOF_M.to, rooms = top - 2.3, end = 3.9;
  const across = (outline, d, c, x, y = 0, z = 0) => k.slab(outline, d, c, x, y, z, -Math.PI / 2), wedge = [[0, 0], [0, ROOF_M.face], [back - from, .3], [back - from, 0]];
  k.box(L, s.base - 1.2 + root, .3, 0x4a4b4d, 0, -root, .15); k.box(L, 1.2, .5, 0x9b958e, 0, s.base - 1.2, 0); // dark doors under a parapet
  k.box(L, .3, HALL_M, C.concrete, 0, top - .3, deep + HALL_M / 2); k.box(L, top + .9 + root, .3, C.shade, 0, -root, hall);
  across(wedge, L, s.roof, 0, under, from); k.box(L - .2, .1, back - from - .2, 0x24272b, 0, under - .1, (from + back) / 2);
  k.box(L - 2 * COLUMN_EVERY_M, 1, .5, C.back, 0, under - 3, hang - .4);
  for (let i = 0, n = Math.floor(L / COLUMN_EVERY_M); i < n; i++) { // none behind at either end
    const x = (i + .5 - n / 2) * COLUMN_EVERY_M; k.box(.7, under - top, .7, C.concrete, x, top, deep + .6); if (i && i < n - 1) k.box(.7, under + root, .7, C.back, x, -root, hang - .4);
  }
  [-1, 1].forEach((e, i) => {
    const x = e * (L / 2 - .15), out = e * (L / 2 + .02), w = s.rooms[i], mid = e * (L - w) / 2;
    across([[0, -root], [0, end], [hall, end], [hall, -root]], .3, C.cream, x);
    across([[0, end], [0, s.base], [deep, top], [deep, under], [hang, under], [hang, rooms], [hall, rooms], [hall, end]], .3, C.panel, x); across(wedge, .1, 0xa5a8a1, e * (L / 2 + .06), under, from);
    k.box(.1, 2.3, .9, C.glass, out, top - 1.2, deep + 1.6); [4.4, 6.4].forEach(z => k.box(.1, 1.3, 1, C.glass, out, top - .5, deep + z)); k.box(.1, rooms - end - .1, 4.4, 0x5a5555, out, end + .05, hall - 2.4); // its windows
    k.box(w, under - rooms, HANG_M - HALL_M, 0xbdbcb8, mid, rooms, (hall + hang) / 2); k.box(w * .6, 1, .1, C.glass, mid, under - 2.2, hang + .03);
  });
}
// its rows: each section's seats, a step's face and top in one, a picture of a seat every SEAT_M along them
const SEAT_M = .5;
function standSeats(s, L) {
  const P = [], C = [], U = [], I = [], n = Math.max(1, Math.round(L / s.section)), wide = L / n, stair = s.stair || 1.4, c = new THREE.Color(), step = new THREE.Color(TRACK.step);
  const quad = (x0, x1, a, b, col, seats) => {
    const at = P.length / 3; [[x0, a], [x1, a], [x1, b], [x0, b]].forEach(([x, [z, y]], i) => { P.push(x, y, z); C.push(col.r, col.g, col.b); U.push(seats ? x / SEAT_M / 8 : 0, i < 2 ? 0 : 1); });
    I.push(at, at + 2, at + 1, at, at + 3, at + 2);
  };
  for (let r = 0; r < s.rows; r++) {
    const z = .3 + r * s.step[0], y = s.base + r * s.step[1], lean = Math.min(.34, s.step[1] * .8);
    quad(-L / 2, L / 2, [z, y - s.step[1]], [z, y], step); quad(-L / 2, L / 2, [z, y], [z + s.step[0], y], step);
    for (let i = 0; i < n; i++) { // a section's seats: their fronts and backs over the step
      const x = -L / 2 + i * wide; c.set(s.seats[i % s.seats.length]);
      quad(x + stair / 2, x + wide - stair / 2, [z + s.step[0] * .3, y + lean * .55], [z + s.step[0] * .8, y + lean * .6], c, true); quad(x + stair / 2, x + wide - stair / 2, [z + s.step[0] * .8, y + lean * .5], [z + s.step[0] * .95, y + lean * 1.9], c, true);
    }
  }
  const g = new THREE.BufferGeometry(); [['position', P, 3], ['color', C, 3], ['uv', U, 2]].forEach(([k, a, m]) => g.setAttribute(k, new THREE.Float32BufferAttribute(a, m))); g.setIndex(I); g.computeVertexNormals();
  const map = greys(256, 8, (q, w, h) => { q.fillStyle = '#fff'; q.fillRect(0, 0, w, h); q.fillStyle = '#8f8f8f'; for (let i = 0; i < 8; i++) q.fillRect((i + 1) * w / 8 - 5, 0, 5, h); });
  const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ map, vertexColors: true, side: THREE.DoubleSide })); m.name = 'seats'; return m;
}
// The pit building's blocks, as the film of a race at the Sokol racetrack shows them (2025): garages all along the ground floor, a
// small pale door outlined in each, and over them `wing` a floor of windows in pairs, `tall` one of windows two floors high under a
// glazed terrace, `tower` dark ribbed metal without a window, `decks` a dark deck to every floor; or `corner`, the building's
// last: two floors of windows at its end, to who rides up to it, and a glazed room hung out over its front
const PIT_BAY_M = 6.2, PIT_DECK_M = 4.4, PIT_ROOF = 0x55585b;
function pitsFigure(pits, L) {
  return (k, root) => pits.blocks.forEach(b => {
    const C = TRACK, w = b.to - b.from, x = (b.from + b.to) / 2 - L / 2, back = b.back || 0, mid = back + b.deep / 2, corner = b.look === 'corner', tall = b.look === 'tall'; // z grows to the right of its line, away from the road
    k.box(w, PIT_DECK_M + root, b.deep, corner ? C.cream : C.pale, x, -root, mid); k.box(w, b.h - PIT_DECK_M, b.deep, { tower: C.panel, corner: C.panel, decks: C.dark }[b.look] || C.pale, x, PIT_DECK_M, mid); k.box(w + .3, .4, b.deep + .3, PIT_ROOF, x, b.h - .3, mid);
    if (corner) {
      const room = w - 9, rx = x - 4.5, end = x + w / 2; [[1.1, 4.6], [6, 3.4]].forEach(([y, wide]) => { for (let z = back + 3.6; z < back + b.deep - 2; z += 6.4) k.box(.1, 2.5, wide, C.glass, end, y, z); k.box(3, 2.5, .1, C.glass, end - 4.5, y, back); });
      k.box(room, 4.8, 3.5, 0x4c4e52, rx, PIT_DECK_M + .2, back - 1.75); k.box(room + .1, 2.6, 3.3, C.glass, rx, PIT_DECK_M + 1.2, back - 1.9); return;
    }
    if (b.look === 'tower') { k.box(w, b.h - PIT_DECK_M, .1, 0x3a3c40, x, PIT_DECK_M, back - .06); k.box(1.2, 2.2, .1, C.door, x + 2, 0, back - .06); return; }
    const n = Math.max(1, Math.floor(w / PIT_BAY_M)), bay = w / n, X = i => x - w / 2 + (i + .5) * bay;
    for (let i = 0; i < n; i++) { k.box(bay * .74, 3.4, .1, C.door, X(i), 0, back - .04); [-.3, -1.2].forEach(d => k.box(.06, 2, .06, 0xdfe2e4, X(i) + d, .1, back - .1)); k.box(.96, .06, .06, 0xdfe2e4, X(i) - .75, 2.1, back - .1); }
    if (b.look !== 'decks') {
      const y = PIT_DECK_M + 1, up = tall ? 4 : 2.2, sash = tall ? .66 : .32; for (let i = 0; i < n; i++) (tall ? [0] : [-.22, .22]).forEach(f => k.box(bay * sash, up, .1, C.glass, X(i) + f * bay, y, back - .04));
      if (tall) { k.box(w, b.h - y - up - .5, .4, 0x3a3c40, x, y + up + .5, back - .1); k.box(w - 1, 1.1, .1, 0x8197a3, x, b.h - 1.5, back - .34); }
      return;
    }
    k.box(w + .4, 1.5, 3.6, 0xcfc9bc, x, PIT_DECK_M - .2, back - 1.8); // the pale deck, then a dark one to a floor, each on brackets, with its rail
    for (let y = PIT_DECK_M + 1.3 + 3.2; y < b.h - 1; y += 4.2) {
      k.box(w + .4, 1.3, 3.2, C.dark, x, y, back - 1.6); [.45, .9].forEach(r => k.box(w, .05, .05, C.steel, x, y + 1.3 + r, back - 3.1));
      for (let i = 0; i <= n; i++) k.box(.3, .5, 2.6, 0x2f343c, x - w / 2 + i * bay, y - .5, back - 1.4);
    }
    for (let y = PIT_DECK_M + 1.5; y < b.h - 2; y += 4.2) for (let i = 0; i < n; i++) k.box(bay * .8, 2.2, .1, C.glass, X(i), y, back - .08);
  });
}
// a truss arch over the road: a square lattice beam from one lattice tower to the other, as thick as they are and closed square on
// them, the first on a concrete block; a pipe on hangers under it, a dark board from board[0] to board[1] metres along it, and
// `lights` metres along it a start's five columns of round lamps, dark: four to who rides through as the race goes, two back
const GANTRY_HALF_M = .5, GANTRY_ROD_M = .05, GANTRY_POST_M = .11, START_LAMPS = [.3, .7, 1.1, 1.5];
function gantryFigure(g, L) {
  return (k, root) => {
    const S = GANTRY_HALF_M, c = 0xc3c8ca, h = g.h, top = h + 2 * S, both = f => [-S, S].forEach(f), rod = (a, b) => k.bar(a, b, GANTRY_ROD_M, GANTRY_ROD_M, c);
    [0, L].forEach(x => {
      both(u => both(v => k.box(GANTRY_POST_M, top + root, GANTRY_POST_M, c, x + u, -root, v)));
      for (let y = 0, f = S; y < h; y += 1, f = -f) both(v => { rod([x - f, y, v], [x + f, y + 1, v]); rod([x + v, y, -f], [x + v, y + 1, f]); rod([x - S, y + 1, v], [x + S, y + 1, v]); rod([x + v, y + 1, -S], [x + v, y + 1, S]); });
    });
    k.box(1.7, 1.1 + root, 1.7, TRACK.concrete, 0, -root, 0);
    [h, top].forEach(y => both(z => k.bar([-S, y, z], [L + S, y, z], GANTRY_POST_M, GANTRY_POST_M, c)));
    const n = Math.round(L - 2 * S), step = (L - 2 * S) / n;
    for (let i = 0; i < n; i++) {
      const x = S + i * step, q = x + step, [a, b] = i % 2 ? [h, top] : [top, h];
      both(z => { rod([x, a, z], [q, b, z]); rod([q, h, z], [q, top, z]); }); [h, top].forEach(y => { rod([x, y, i % 2 ? S : -S], [q, y, i % 2 ? -S : S]); rod([q, y, -S], [q, y, S]); });
    }
    k.bar([S, h - .35, 0], [L - S, h - .35, 0], .09, .09, TRACK.dark); for (let x = 2; x < L; x += 3) rod([x, h - .35, 0], [x, h, 0]);
    if (g.board) k.box(g.board[1] - g.board[0], .8, .12, 0x6b6257, (g.board[0] + g.board[1]) / 2, h - .95, .3);
    if (g.lights) for (let i = -2; i <= 2; i++) {
      const x = g.lights + i * .44; k.box(.36, 1.9, .24, 0x17181a, x, h - 2.1, .3);
      START_LAMPS.forEach((y, j) => { k.box(.22, .22, .03, 0xd3d6d2, x, h - 2.1 + y, .43); if (j < 2) k.box(.22, .22, .03, 0xd3d6d2, x, h - 2.1 + y, .17); });
    }
  };
}
function marshalFigure(k, root) {
  const c = 0x7f878c; [-1, 1].forEach(x => [-1, 1].forEach(z => k.box(.1, 4 + root, .1, c, x, -root, z)));
  k.box(2.3, .15, 2.3, 0x8f8d87, 0, 1.5, 0); k.box(2.8, .12, 2.8, 0xc9ced0, 0, 4, 0); [2, 2.5].forEach(y => [-1, 1].forEach(s => { k.box(2.1, .06, .06, c, 0, y, s); k.box(.06, .06, 2.1, c, s, y, 0); }));
}
// a braking board: its number read by who comes
function boardFigure(part, p, text, turn) {
  const f = part('board', p, turn, (k, root) => { [-.7, .7].forEach(x => k.box(.08, .5 + root, .08, TRACK.steel, x, -root, 0)); k.box(1.9, .95, .06, 0xf1f1ec, 0, .45, 0); });
  const face = new THREE.Mesh(new THREE.PlaneGeometry(1.86, .91), new THREE.MeshLambertMaterial({ map: canvasTex(256, 128, (g, w, h) => {
    g.fillStyle = '#f4f4ef'; g.fillRect(0, 0, w, h); g.fillStyle = '#16181a'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `800 ${h * .86}px Golos Text, sans-serif`; g.fillText(text, w / 2, h * .54);
  }) })); face.position.set(0, .925, .04); f.add(face);
}
