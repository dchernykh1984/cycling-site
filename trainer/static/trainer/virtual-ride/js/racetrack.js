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
   lane's, "paving" a paddock's or a car park's, "gravel" a bed's or a beaten track's, "concrete" an apron's, "green" and
   "blue" painted asphalt. Asphalt and paving lie under the others. Each ring is cut along the land's own cells and laid GROUND_UP_M over it, so that no
   corner of the land comes through; on a land with no fine cells (js/land.js) it is cut along its wide ones */
const GROUND_LOOKS = { asphalt: ['#80756b', 0], paving: ['#a69686', 0], concrete: ['#c2b8a4', 1], gravel: ['#988c7a', 1], green: ['#2c8f72', 2], blue: ['#6497b2', 2] };
const GROUND_UP_M = .03, GROUND_LAYER_M = .02;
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
    const P = kinds.get(of), up = GROUND_UP_M + GROUND_LAYER_M * GROUND_LOOKS[of][1];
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

// Kinds of edges a racetrack has (js/roadside.js "edges"): paint and kerbs, flat on its shoulder or, along a line of their
// own, on its grounds
Object.assign(EDGES, { paint: edgePaint, kerb: edgeKerb });
const PAINT_ON_ROAD_M = .045, PAINT_ON_GROUND_M = .09, KERB_UP_M = .05, KERB_BLOCK_M = 2.2;
const paintUp = p => (p.level ? PAINT_ON_ROAD_M : PAINT_ON_GROUND_M);
function edgePaint(bins, T, e, runs) {
  const bin = edgeBin(bins, 'paint', () => laidOver(edgeMat(), 3)), c = new THREE.Color(e.c);
  runs.forEach(run => edgeBand(bin, run, p => [[0, paintUp(p)], [e.w, paintUp(p)]], c));
}
function edgeKerb(bins, T, e, runs) {
  const bin = edgeBin(bins, 'kerb ' + e.c.join(), () => laidOver(edgeMat(greys(256, 32, (g, w, h) => {
    e.c.forEach((c, k) => { g.fillStyle = c; g.fillRect(k * w / 2, 0, w / 2, h); });
    const r = rng(23); // worn by the tyres, and a joint between two blocks
    for (let i = 0; i < 260; i++) { g.fillStyle = `rgba(90,84,78,${.08 + .22 * r()})`; g.fillRect(r() * w, r() * h, 6 + r() * 40, 1 + r() * 2); }
    g.fillStyle = 'rgba(60,56,52,.5)'; g.fillRect(0, 0, 2, h); g.fillRect(w / 2, 0, 2, h);
  })), 4)), white = new THREE.Color(1, 1, 1), w = e.w;
  runs.forEach(run => edgeBand(bin, run, p => { const y = paintUp(p); return [[0, y], [w * .25, y + KERB_UP_M], [w * .85, y + KERB_UP_M], [w, y]]; }, white, 2 * KERB_BLOCK_M, w * 1.05));
}

/* "track": what a racetrack has beside its road, each thing on a spot of its own:
     stands   [{ line, base, rows, step, seats, section, stair, roof, bank }]   a grandstand along its line -- the foot of its
              front, [[lat, lon], [lat, lon]], the seats rising to the right of it --: a wall `base` metres high, then so many
              rows, each step[0] metres deep and step[1] higher; its sections, `section` metres long, in the colours of
              `seats` by turns, a stair `stair` metres wide between them; roof: a covered one's, the colour of its front;
              bank: an open one stands before an earth bank of that colour, as high
     pits     { line, blocks: [{ from, to, deep, h, look }] }   the pit building along its line, its front to the left of it:
              blocks from and to so many metres along it, their looks pitsFigure's
     gantries [{ line, h }]    a truss over the road or half way over it, on a tower at its line's start and, "both", at its end
     posts    [[lat, lon], ...]             marshals' posts: a roofed platform, its front to the road
     boards   [[lat, lon, text, bearing], ...] braking boards, read by who rides on that bearing
     masts    [[lat, lon], ...]             floodlight masts (they give no light)
     slopes   [[[lat, lon, up], ...], ...]  a bridge's paved banks: a fan of its corners, so many metres over the ground */
const TRACK = { concrete: 0xbfb8aa, step: 0xa3a4a2, dark: 0x3b414c, door: 0x33363a, glass: 0x3c4a57, steel: 0xaab0b4, panel: 0x26335a };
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
  if (track.slopes) {
    const P = [], I = []; track.slopes.forEach(s => { const from = P.length / 3; s.forEach(q => { const p = at(q); P.push(p.x, p.y + q[2], p.z); }); for (let i = 1; i + 1 < s.length; i++) I.push(from, from + i, from + i + 1); });
    faceUp(P, I); meshOf(G, P, I, litFromAbove(new THREE.MeshLambertMaterial({ color: 0xb9b09c, side: THREE.DoubleSide })), 'slopes');
  }
}
const MAST_M = 20;
// a stand's concrete: its front wall, its ends and back, its stairs, its roof on columns over the upper rows
const standTop = s => s.base + s.rows * s.step[1], standDeep = s => s.rows * s.step[0], ROOFED_M = 14; // a roof's depth past the rows' end
function standFigure(s, L) {
  return (k, root) => {
    const top = standTop(s), deep = standDeep(s), C = TRACK; k.box(L, s.base + root, .3, C.concrete, 0, -root, .15);
    [-1, 1].forEach(e => { for (let i = 0; i < s.rows; i += 3) { const d = Math.min(3, s.rows - i) * s.step[0]; k.box(.3, s.base + i * s.step[1] + root, d, C.concrete, e * (L / 2 - .15), -root, i * s.step[0] + d / 2); } });
    if (s.bank) { k.slab([[0, -1], [0, top], [5, top + .4], [8, top - .2], [8 + top * 1.7, -1]], L + 6, s.bank, 0, 0, deep, -Math.PI / 2); return; }
    if (!s.roof) return;
    const back = deep + ROOFED_M, over = top + 4.6, from = deep * .62; // the roof begins over the rows' upper third
    k.box(L, 2.3, .5, s.roof, 0, over - .6, from); k.box(L, .3, back - from, s.roof, 0, over + .5, (from + back) / 2); k.box(L, .5, back - from - .6, C.dark, 0, over - .1, (from + back) / 2);
    k.box(L, over + root, .3, 0xddd7ca, 0, -root, back - .3); k.box(L, 1.1, .2, C.concrete, 0, top, deep + .2);
    for (let x = -L / 2 + 3; x < L / 2; x += 12.5) { k.box(.8, over - top, .8, 0xe3ddd0, x, top, deep + 1.6); k.box(.7, over + root, .7, C.dark, x, -root, back); k.box(9, 2.6, .1, C.dark, x + 6.2, 1.4, back - .1); k.box(9, 2.6, .1, C.dark, x + 6.2, 6.4, back - .1); }
    [-1, 1].forEach(e => k.box(.3, over + root, ROOFED_M, C.concrete, e * (L / 2 - .15), -root, back - ROOFED_M / 2));
  };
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
// The pit building's blocks, as it stands by the Sokol racetrack: `doors`, garages under a pale deck; over them `wing` a floor of
// windows in pale concrete, `tall` one of windows two floors high, `decks` dark ribbed metal with a deck to every floor,
// or `tower` dark metal without a window
const PIT_BAY_M = 6.2, PIT_DECK_M = 4.4;
function pitsFigure(pits, L) {
  return (k, root) => pits.blocks.forEach(b => {
    const C = TRACK, w = b.to - b.from, x = (b.from + b.to) / 2 - L / 2, back = b.back || 0, dark = b.look === 'decks' || b.look === 'tower', wall = dark ? C.dark : 0xcfc9bc, mid = back + b.deep / 2; // z grows to the right of its line, away from the road
    k.box(w, b.h + root, b.deep, wall, x, -root, mid); k.box(w + .3, .5, b.deep + .3, dark ? 0x7c7d74 : 0x8b8e88, x, b.h - .2, mid);
    if (b.look === 'tower') return;
    k.box(w, PIT_DECK_M + root, .1, 0xb9b2a4, x, -root, back - .06); // the ground floor: concrete between the garages' dark doors, a small white door in each
    const n = Math.max(1, Math.floor(w / PIT_BAY_M)), bay = w / n, X = i => x - w / 2 + (i + .5) * bay;
    for (let i = 0; i < n; i++) { k.box(bay * .74, 3.4, .1, C.door, X(i), 0, back - .14); k.box(.1, 2, .06, 0xdfe2e4, X(i) - .3, .1, back - .2); k.box(.1, 2, .06, 0xdfe2e4, X(i) - 1.2, .1, back - .2); k.box(1, .1, .06, 0xdfe2e4, X(i) - .75, 2.1, back - .2); }
    if (b.look !== 'decks') { // a wing's ledge over the doors, then its windows
      const y = PIT_DECK_M + 1.2, tall = b.h - y - 1; k.box(w, .9, 1.4, 0xe4dfd3, x, PIT_DECK_M - .3, back - .7);
      for (let i = 0; i < n; i++) (b.look === 'tall' ? [0] : [-.25, .25]).forEach(f => k.box(bay * (b.look === 'tall' ? .7 : .32), tall, .1, C.glass, X(i) + f * bay, y, back - .08));
      return;
    }
    k.box(w + .4, 1.5, 3.6, 0xe4dfd3, x, PIT_DECK_M - .2, back - 1.8); // the pale deck, then a dark one to a floor, each on brackets, with its rail
    for (let y = PIT_DECK_M + 1.3 + 3.2; y < b.h - 1; y += 4.2) {
      k.box(w + .4, 1.3, 3.2, C.dark, x, y, back - 1.6); [.45, .9].forEach(r => k.box(w, .05, .05, C.steel, x, y + 1.3 + r, back - 3.1));
      for (let i = 0; i <= n; i++) k.box(.3, .5, 2.6, 0xb9b2a4, x - w / 2 + i * bay, y - .5, back - 1.4);
    }
    for (let y = PIT_DECK_M + 1.5; y < b.h - 2; y += 4.2) for (let i = 0; i < n; i++) k.box(bay * .8, 2.2, .1, C.glass, X(i), y, back - .08);
  });
}
// a truss gantry: a lattice tower at its line's start, one at its end where it has "both", a beam between with dark boards on it
function gantryFigure(g, L) {
  return (k, root) => {
    const c = TRACK.steel, h = g.h || 7.2, S = .55, rod = (a, b, t = .07) => k.bar(a, b, t, t, c);
    const tower = x => { [-S, S].forEach(u => [-S, S].forEach(v => k.box(.12, h + 1.2 + root, .12, c, x + u, -root, v))); for (let y = 0; y < h; y += 1.1) [-S, S].forEach(v => { rod([x - S, y, v], [x + S, y + 1.1, v]); rod([x + v, y + 1.1, -S], [x + v, y, S]); }); };
    tower(0); if (g.both) tower(L);
    [[h, -S], [h, S], [h + 1.2, -S], [h + 1.2, S]].forEach(([y, z]) => k.bar([0, y, z], [L, y, z], .12, .12, c));
    for (let x = 0, up = 0; x + 1.2 <= L; x += 1.2, up ^= 1) [-S, S].forEach(z => rod([x, h + (up ? 1.2 : 0), z], [x + 1.2, h + (up ? 0 : 1.2), z]));
    [.28, .72].forEach(f => k.box(L * .26, 1.5, 1.4, TRACK.panel, L * f, h - .1, 0));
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
