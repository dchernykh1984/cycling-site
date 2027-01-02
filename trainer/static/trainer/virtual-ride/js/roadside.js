'use strict';
/* ---------------- What runs along a route's road by its data: its marks, rails, walls and fences, and what grows there ---------------- */
// A route says these by stretches of its own points (js/maps.js): a place on it is a point's number, 12.5 half way from its
// 13th point to the next (js/track.js routeAt), on the first pass of a road ridden out and back. All of it is drawn once, for both ways.

/* "marks": [[from, { lanes, oneway, edge, strip, centre }], ...]: how the road is marked from each place on. lanes and oneway
   are the route's own where it says neither; edge: its edge lines' colour, null for none, or [the left one's, the right one's]; strip: the share of a one-way road's
   width that goes on past its right edge line, its lanes left of it; centre: "dash", "line", "double", null for none; road: its
   asphalt's colour, an old road's paler than a new one's; smooth: true: a racetrack's, of that colour, with its edge lines alone */
const MARK_WHITE = '#e9e9e2';
// each kind of marking on the route once: its texture and which samples it is on
function markedRoad(T, route) {
  const from = route.marks.map(([i]) => routeAt(T, i)), kinds = new Map(), of = new Uint8Array(T.N);
  route.marks.forEach(([, m]) => { const key = JSON.stringify(m); if (!kinds.has(key)) kinds.set(key, { n: kinds.size, m }); });
  // the way back over a road ridden out is marked as its first pass is: that one is drawn
  for (let i = 0, k = 0; i < T.N; i++) { while (k + 1 < from.length && T.D[i] >= from[k + 1]) k++; of[i] = kinds.get(JSON.stringify(route.marks[k][1])).n; }
  return [...kinds.values()].map(({ n, m }) => {
    const tex = roadTexture(m.lanes || route.lanes, m.oneway ?? route.oneway, null, m); tex.wrapS = THREE.ClampToEdgeWrapping; tex.wrapT = THREE.RepeatWrapping;
    return { m, mat: new THREE.MeshLambertMaterial({ map: tex }), on: i => of[clamp(i, 0, T.N - 1)] === n };
  });
}

/* "edges": [{ k, side, from, to, off, ... }, ...]: what runs along the road, side 1 on its right and -1 on its left, off metres
   past its asphalt's edge -- on a dual road's left below nought: so far short of its other half, "past": true: beyond it --
   or, with pts ([[lat, lon], ...]) in place of side, from and to, along a line of its own:
     rail    a guardrail on posts: c its colour, or two it is painted by turns, white and black; stripes: so many metres of each
             (RAIL_STRIPES); post its posts' (grey); beams: so many, one over another from the ground up, as a racetrack's (one,
             at a car's height)
     cut     the face of a slope cut away for the road, h metres high, uneven: c the rock's colour -- on it, its land's own;
             lean: so many metres back for one up (CUT_LEAN), an earth bank's more than a rock's
     blocks  concrete blocks end to end: c its colour, or two, a block's middle and its ends, white or yellow and black
     wall    h metres high -- "rim": up to a cutting's --, thick (.3): c; of: "stone" of rough stones, "ashlar" of blocks in
             rows, "plaster" a village yard's, "cast" of concrete in panels, "tyres" of tyres piled up, "mural" painted all along, c its colours, the ground's first; cap: so many metres of its top standing out a little; taper: rising from nothing over so many metres at its
             ends
     fence   h metres high: c, colours it changes between; of: "sheet" of ribbed steel, "mesh", "bars", "boards";
             bend: its top half metre leaning so many metres in over the road, as a racetrack's
     hedge   h metres high: c; of: "flowers", a low bed of them, c theirs over dark leaves; "blossom", a tall hedge in flower, c its flowers' among green leaves; up: so high over the ground -- in
             boxes hung on a rail; skip: a piece as long as its step ("every", 2 m), then so many steps without it
     pipe    a pipe d thick at h metres on posts w across: c, or two colours it is painted by turns; "arch": true: level over the
             road along its pts, a post at either end alone; one thicker than TANK_M is a tank lying there, closed, on no posts
     screen  a noise screen h metres high on posts: c its panels, its upper third clear, leaning over the road
     vault   a half-round roof of ribbed sheet w metres wide and h high over a way beside the road, a tunnel's ramp: c;
             dark inside, seen into at its ends
     hatch   a band w metres wide painted on its shoulder or its median in slanting stripes: c, their two colours; part, the
             second's share of them (.27: a red island's white stripes; white paint on asphalt is about half); "flat": true:
             on asphalt of its own at the road's level, where a slip road leaves it and it has no shoulder, up to that road;
             "up", with pts: on a square's "tarmac" (js/racetrack.js "grounds"), so high over its land, w its widths evenly along it
     zebra   a walkers' crossing on the asphalt, the whole road across, from "from" to "to" along it: its stripes by turns of
             c's colours (ZEBRA, yellow and white); "of": "lines": two dashed white lines across the road in their place, as at a
             crossroads with lights; "sign": "post": the crossing's sign on its right for each way, "arm": a second one on an
             arm over the road
     posts   h metres high, every so many metres: c; bands: [[so high up, h, c], ...] round each, white on a red post; arm: a street lamp's arm so many metres long toward the road at
             its top, and the lamp's head (it gives no light: a lit road's lamps are the route's "lit", js/maps.js)
     chevrons a sharp bend's boards, end to end on posts, their tops h metres high (1.05): c, their arrows' colour and the
             ground's, red and white on every route; "way": one board across the road, its front to the riders going as the route's points run (1) or
             back (-1), its back grey; "of": "hump": a yellow board before a hump in place of it, a warning over the limit of 30
     path    a path w metres wide behind a kerb (kerb: two colours its stones are painted by turns): c its asphalt's colour, bank its bank's where the ground beside it is not
             bare -- a narrow one of a lawn's colours both is a kerb with the lawn right behind it. "lawn": true: the ground's
             own grass there in place of asphalt, level so far out or to the first road
     layby   a lay-by level with the road, from its asphalt out: of, what it is laid with (js/racetrack.js GROUND_LOOKS), or c
             its own colour; w its widths evenly along it. The road's shoulder goes on round it, and so does what stands by the
             road there, its off from the lay-by's edge: one rail runs along the road and round it
     paint   a band w metres wide painted on its shoulder, or on a racetrack's grounds along a line of its own: c (js/racetrack.js);
             w may be two widths, at its start and at its end; "mid": true: so wide to either side of its line, a hump's white teeth
     kerb    a racetrack's kerb w metres wide in slabs, a few centimetres high: c, their two colours and that of the ribs past them;
             "teeth": true: a row of triangles in place of the ribs
     rubber  tyre marks, a bundle w metres wide along a line of its own; dark: how dark, from 0 to 1 */
const EDGE_STEP_M = 2, BLOCK_M = 3;
// a painted rail's two metres of white, then one of black, as a road's barriers are marked (GOST R 51256-2018, 2.5) and as
// the maintainer's photos of the way to the Cosmostation show them; a painted block's middle and its ends come to the same
const RAIL_STRIPES = [2, 1];
const railPaint = (c, [first, second]) => (g, w, h) => {
  g.fillStyle = c[0]; g.fillRect(0, 0, w, h); if (c[1]) { g.fillStyle = c[1]; g.fillRect(w * first / (first + second), 0, w, h); }
};
const PASSES_UNDER_M = 3; // the land so far under the road: a street there goes under it
const EDGES = { rail: edgeRail, cut: edgeCut, blocks: edgeBlocks, wall: edgeWall, fence: edgeFence, hedge: edgeWall, pipe: edgePipe, screen: edgeScreen, vault: edgeVault, hatch: edgeHatch, posts: edgePosts, chevrons: edgeChevrons, path: edgePath, zebra: edgeZebra };
// How far past its asphalt's edge the paths beside the road reach at s, on its right (side 1) or its left; from s to s1 where
// that is given, a path that runs on along all of it alone; past: those beyond a dual road's other half
function pathOut(T, side, s, s1 = s, past = false) {
  if (!T.paths) T.paths = (T.route.edges || []).filter(e => e.k === 'path' && e.side).map(e => ({ side: e.side, past: !!e.past, out: e.off + (e.w || 3), s0: routeAt(T, e.from), s1: routeAt(T, e.to) }));
  return Math.max(0, ...T.paths.filter(p => p.side === side && p.past === past && p.s0 <= s && p.s1 >= s1).map(p => p.out));
}
// The line an edge runs along: runs of { x, z, y, s, rx, rz } every EDGE_STEP_M, broken where a road meets the route there and
// where the line would come nearer another stretch of the road than its own, inside a hairpin
function edgeRuns(T, e, ground, onRoad, step = EDGE_STEP_M) {
  if (e.pts) return [lineRun(T, e.pts, ground, step, e.k !== 'blocks' && e.k !== 'posts')]; // set down one by one, those keep their step
  const runs = []; let run = null;
  if (e.by) { // a road's going on past a turn: broken where the route's own comes off it
    alongRoadOn(e.by, e.side, e.off, step, e.from, e.to).forEach(p => { if (inRoad(T, p.x, p.z) > -.2) run = null; else { if (!run) runs.push(run = []); run.push(p); } });
    return runs.filter(r => r.length > 1);
  }
  const s0 = routeAt(T, e.from), s1 = routeAt(T, e.to), n = Math.max(1, Math.round((s1 - s0) / step)), o = {}, away = e.k === 'rail' ? railAway(T, e, s0, s1) : () => e.off;
  for (let k = 0; k <= n; k++) {
    const s = s0 + (s1 - s0) * k / n; sampleAt(T, s, o);
    const i = sampleOf(T, s), O = e.side < 0 && otherOf(T), out = O && O.w[i] ? (e.past ? otherOut(T, i) : e.off < 0 ? O.gap[i] : 0) : 0;
    const edge = T.lane && T.lane[i] ? edgeOn(T, e.side > 0 ? 1 : 0, i) : halfAt(T, s); // a lane split off lies off the route's line
    const own = away(s), off = (edge + out + (e.k === 'layby' ? 0 : laybyAt(T, s, e.side)) + own) * e.side, x = o.x + o.rx * off, z = o.z + o.rz * off, level = o.y + (out ? O.up[i] : 0);
    // a street over a cutting breaks nothing down in it, nor one under a flyover the rail up on it
    if ((onRoad(x, z) && !(T.route.tunnels && cutGround(T, s) != null) && ground(x, z) > level - PASSES_UNDER_M) || routeGap(T, x, z) < Math.abs(off) - 1 || ((e.past || e.off < 0) && !out)) { run = null; continue; } // nor by the other half where there is none
    // on the shoulder, and on a path's far edge, it stands at the road's level -- by the other half at that one's --, past
    // it on the ground: a rail beyond Ushkonyr's bicycle path went down into the river the two cross on a bridge
    const wide = O && O.w[i] ? otherOut(T, i) + Math.max(O.by[i], pathOut(T, e.side, s, s, true) + .3) : Math.max(shoulderAt(T, s, e.side) - laybysOf(T)[e.side > 0 ? 1 : 0][i], pathOut(T, e.side, s) + .3), p = { x, z, y: out + own <= wide + .2 ? level : ground(x, z), s, rx: o.rx * e.side, rz: o.rz * e.side, level: out + own <= wide + .2 };
    if (!run) runs.push(run = []); run.push(p);
  }
  return runs.filter(r => r.length > 1);
}
// how far off the asphalt a rail stands at each metre: where another of its side begins at its end, or ends at its beginning,
// the farther of the two comes in to the nearer's line over its last metres -- at a bridge they met a step apart, a gap
// between them, by thirty places on the way to the Cosmostation (the maintainer, 2027-01-01). Not one RAIL_STEP_M off or
// more: a path comes in between the two
const RAIL_MEET_M = .6, RAIL_EASE_M = 8, RAIL_STEP_M = 1.5;
const railsMeet = (T, a, b) => a !== b && b.k === 'rail' && a.side === b.side && !a.past === !b.past && Math.abs(a.off - b.off) < RAIL_STEP_M && Math.abs(routeAt(T, a.to) - routeAt(T, b.from)) < RAIL_MEET_M;
function railAway(T, e, s0, s1) {
  const step = meets => { const o = T.route.edges.find(meets); return o ? Math.min(0, o.off - e.off) : 0; };
  const a = step(o => o.k === 'rail' && railsMeet(T, o, e)), b = step(o => railsMeet(T, e, o)), ease = Math.min(RAIL_EASE_M, (s1 - s0) / 2) || 1; // a rail between two points that come to one place has no length: 0 / 0 is no number
  return s => e.off + a * smooth(1 - (s - s0) / ease) + b * smooth(1 - (s1 - s) / ease);
}
// toEnd: and at its last point, however near: a crossing's stripes 4 m long came out now 2 m, now 4 (2026-12-28)
function lineRun(T, pts, ground, step, toEnd) {
  const q = pts.map(p => proj(p[0], p[1], T.origin)), run = []; let s = 0, want = 0;
  for (let i = 0; i + 1 < q.length; i++) {
    const dx = q[i + 1].x - q[i].x, dz = q[i + 1].z - q[i].z, L = Math.hypot(dx, dz); if (L < .01) continue;
    const put = at => { const x = q[i].x + dx * (at - s) / L, z = q[i].z + dz * (at - s) / L; run.push({ x, z, y: ground(x, z), s: at, rx: -dz / L, rz: dx / L }); };
    for (; want <= s + L; want += step) put(want);
    if (toEnd && i + 2 === q.length && s + L > want - step + .05) put(s + L);
    s += L;
  }
  return run;
}
// shapes of one material gathered into one mesh: points with their colours and their places on the material's picture
function edgeBin(bins, name, make) {
  if (!bins.has(name)) bins.set(name, { make, P: [], C: [], U: [], I: [] });
  return bins.get(name);
}
// a band along a run: prof its section, [[metres out from the road, metres up], ...], or a point's own, its colour c (a
// colour or a point's own), u metres along and v across it in the picture's measure
function edgeBand(bin, run, prof, c, u = 1, v = 1) {
  const at = typeof prof === 'function' ? prof : () => prof, n = at(run[0]).length; let first = bin.P.length / 3;
  // turned to the road, a wall's every face out: the app moves a point along its face's normal before it asks for its shade,
  // and on the road's right every wall stood in its own (2026-12-27)
  const k = run.findIndex((p, i) => i && Math.hypot(p.x - run[i - 1].x, p.z - run[i - 1].z) > .01), p0 = run[k - 1], p1 = run[k];
  const right = k > 0 && (p1.x - p0.x) * p1.rz - (p1.z - p0.z) * p1.rx > 0;
  run.forEach((p, i) => {
    const col = typeof c === 'function' ? c(p, i) : c, sec = at(p); let w = 0;
    sec.forEach(([a, h], j) => {
      if (j) w += Math.hypot(a - sec[j - 1][0], h - sec[j - 1][1]);
      bin.P.push(p.x + p.rx * a, p.y + h, p.z + p.rz * a); bin.C.push(col.r, col.g, col.b); bin.U.push(p.s / u, w / v);
    });
    if (i) for (let j = 0; j + 1 < n; j++) { const b = first + i * n + j, a = b - n; if (right) bin.I.push(a, a + 1, b, a + 1, b + 1, b); else bin.I.push(a, b, a + 1, a + 1, b, b + 1); }
  });
}
const edgeMat = (map, more) => new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, map: map || null, ...more });
// n soft patches on a picture of concrete, lighter and darker by turns
function stains(g, r, n, w, h, strong) {
  for (let i = 0; i < n; i++) {
    const x = r() * w, y = r() * h, a = h * (.08 + .2 * r()), soft = g.createRadialGradient(x, y, 0, x, y, a), v = i % 2 ? 255 : 0;
    soft.addColorStop(0, `rgba(${v},${v},${v},${strong})`); soft.addColorStop(1, `rgba(${v},${v},${v},0)`); g.fillStyle = soft; g.fillRect(x - a, y - a, 2 * a, 2 * a);
  }
}
const greys = (w, h, draw) => { const t = canvasTex(w, h, draw); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; };
// a sheet's ribs, a mesh's wires, railings' bars, boards laid along: in greys, tinted by the points' colours
const FENCES = {
  sheet: () => edgeMat(greys(64, 8, (g, w, h) => { for (let x = 0; x < w; x++) { const v = 205 + 45 * Math.sin(x / w * 2 * Math.PI) | 0; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x, 0, 1, h); } })),
  mesh: () => edgeMat(greys(64, 64, (g, w, h) => { g.clearRect(0, 0, w, h); g.fillStyle = '#fff'; for (let x = 0; x < w; x += 16) g.fillRect(x, 0, 2, h); g.fillRect(0, 0, w, 3); g.fillRect(0, h / 2, w, 2); }), { alphaTest: .3 }),
  // wires one over another and thin rods across them, seen through: a racetrack's
  wires: () => edgeMat(greys(64, 256, (g, w, h) => { g.clearRect(0, 0, w, h); g.fillStyle = 'rgba(255,255,255,.45)'; for (let x = 0; x < w; x += 16) g.fillRect(x, 0, 1, h); g.fillStyle = 'rgba(255,255,255,.75)'; for (let y = 1; y < h; y += 28) g.fillRect(0, y, w, 2); }), { transparent: true, depthWrite: false }),
  bars: () => edgeMat(greys(64, 64, (g, w, h) => { g.clearRect(0, 0, w, h); g.fillStyle = '#fff'; for (let x = 0; x < w; x += 16) g.fillRect(x, 0, 4, h); g.fillRect(0, 4, w, 4); g.fillRect(0, h - 10, w, 4); }), { alphaTest: .3 }),
  boards: () => edgeMat(greys(8, 64, (g, w, h) => { for (let k = 0; k < 8; k++) { const v = 215 + (k * 53 % 5) * 9; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(0, k * h / 8, w, h / 8 - 1); g.fillStyle = '#777'; g.fillRect(0, (k + 1) * h / 8 - 1, w, 1); } })),
};
// how wide a picture of each lies along the fence, and up it
const FENCE_TILE = { sheet: [.24, 1], mesh: [.8, 1], wires: [.8, 1], bars: [.5, 1], boards: [2, 1] };
function edgeFence(bins, T, e, runs) {
  const of = e.of || 'sheet', bin = edgeBin(bins, 'fence ' + of, FENCES[of]), h = e.h || 2, colours = [].concat(e.c).map(c => new THREE.Color(c));
  // each owner's piece of it, 14 to 34 m long, in one of its colours
  const piece = s => { let a = 0, k = 0; while (a <= s) a += 14 + 20 * hash2(++k, colours.length); return colours[Math.floor(hash2(k, 7) * colours.length)]; };
  const own = colours.length > 1 ? new Map() : null;
  runs.forEach(run => {
    const tile = FENCE_TILE[of], c = own ? p => { const k = Math.round(p.s); if (!own.has(k)) own.set(k, piece(p.s)); return own.get(k); } : colours[0];
    // bend: its top half metre leaning so far in over the road
    edgeBand(bin, run, e.bend ? [[0, -.3], [0, h - .5], [-e.bend, h]] : [[0, -.3], [0, h]], c, tile[0], h + .3);
    const posts = run.filter((_, i) => i % 2 === 0);
    if (of === 'mesh' || of === 'wires' || of === 'bars') bin.posts = (bin.posts || []).concat(posts.map(p => ({ ...p, h: h + (e.bend ? -.5 : .05), w: of === 'wires' ? .1 : .07, c: colours[0] })));
    if (e.bend) posts.forEach(p => edgeBand(edgeBin(bins, 'posts', () => edgeMat()), [p, { ...p, y: p.y - .07 }], [[0, h - .5], [-e.bend, h]], colours[0]));
  });
}
const LEAVES_LIT = 1.5; // the picture of a hedge's leaves is two thirds as light as white: its colour is the hedge's own over all of it
function edgeWall(bins, T, e, runs) {
  const hedge = e.k === 'hedge', mural = e.of === 'mural', own = mural || e.of === 'blossom', thick = (e.thick || (hedge ? 1 : .3)) / 2, h = e.h || 1, colour = new THREE.Color(own ? 0xffffff : e.c), c = new THREE.Color();
  if (hedge && !e.of) colour.multiplyScalar(LEAVES_LIT);
  // a hedge's top is uneven, a wall's level; either a little lighter and darker along it
  const face = WALL_FACES[e.of || (hedge ? 'leaves' : '')], bin = edgeBin(bins, (hedge ? 'hedge' : 'wall') + (face && e.of ? ' ' + e.of : '') + (own ? ' ' + [].concat(e.c).join() : ''), () => {
    const mat = edgeMat(face ? face(e.c) : null, { flatShading: !hedge }); return e.of === 'plaster' ? bounced(mat, HOME_BOUNCE) : mat;
  }), tile = face ? FACE_M : 1; // a wall's top meets its face at an edge
  if (e.skip) runs = runs.flatMap(run => run.slice(1).flatMap((q, i) => (i % (e.skip + 1) ? [] : [[run[i], q]])));
  const uneven = p => c.copy(colour).multiplyScalar(.9 + .2 * vnoise(p.x * .35, p.z * .35));
  const rise = (p, run) => e.h === 'rim' ? Math.max(0, (cutGround(T, p.s) ?? p.y) + 1 - p.y) : e.taper ? h * smooth(Math.min(p.s - run[0].s, run[run.length - 1].s - p.s) / e.taper) : h;
  const foot = e.up || -.6, top0 = e.up || 0;
  // cap: so many metres of its top stand out from the rest
  const head = top => e.cap ? [[-thick, Math.max(0, top - e.cap)], [-thick - CAP_OUT_M, Math.max(0, top - e.cap)], [-thick - CAP_OUT_M, top]] : [[-thick, top]];
  // closed at each end, its section drawn in to its far side there: past a step down to a lower wall one saw into the taller
  // one's hollow, on the way to the Cosmostation at 19.10 and 45.53 km (2026-12-27)
  const end = (p, way) => ({ ...p, s: p.s + way * 2 * thick, of: p });
  runs.forEach(run => {
    const line = hedge ? run.map(p => ({ ...p, y: p.y + .18 * (vnoise(p.x * .7, p.z * .7) - .5) })) : run;
    edgeBand(bin, [end(line[0], -1), ...line, end(line[line.length - 1], 1)], p => {
      const top = top0 + rise(p.of || p, run), section = [[-thick, foot], ...head(top), [thick, top], [thick, foot]];
      return p.of ? section.map(([, up]) => [thick, up]) : section;
    }, mural ? colour : uneven, WHOLE_M[e.of] || tile, WHOLE_M[e.of] ? h + .6 : tile);
  });
}
const CAP_OUT_M = .15, WHOLE_M = { mural: 24, cast: 5 }; // a painted wall's picture and a cast one's are so long, and as high as the wall
// a wall's face, FACE_M metres of it either way, in greys its colour tints: "stone", rough stones of every shape, or
// "ashlar", rough-faced blocks in rows; their joints dark
const FACE_M = 3, WALL_FACES = {
  stone: () => greys(256, 256, (g, w, h) => {
    const r = rng(31), n = 7, at = Array.from({ length: n * n }, () => [.1 + r() * .8, .1 + r() * .8, 196 + r() * 54]), im = g.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const u = x / w * n, v = y / h * n; let near = 9, next = 9, tone = 0; // the nearest stone's middle and the next one's: a joint between them
      for (let i = Math.floor(u) - 1; i <= u + 1; i++) for (let j = Math.floor(v) - 1; j <= v + 1; j++) {
        const p = at[(i + n) % n + (j + n) % n * n], d = Math.hypot(i + p[0] - u, j + p[1] - v);
        if (d < near) { next = near; near = d; tone = p[2]; } else if (d < next) next = d;
      }
      const k = (y * w + x) * 4, t = next - near < .1 ? 112 : tone; im.data[k] = im.data[k + 1] = im.data[k + 2] = t; im.data[k + 3] = 255;
    }
    g.putImageData(im, 0, 0);
  }),
  ashlar: () => greys(256, 256, (g, w, h) => {
    const r = rng(37), rows = 12; g.fillStyle = '#8c8c8a'; g.fillRect(0, 0, w, h);
    for (let j = 0; j < rows; j++) for (let x = 0; x < w;) {
      const rest = w - x, len = rest < 60 ? rest : 26 + r() * 18 | 0, t = 205 + r() * 45 | 0; g.fillStyle = `rgb(${t},${t},${t - 4})`;
      g.fillRect(x + 1, j * h / rows + 1, len - 2, h / rows - 2); x += len;
    }
  }),
  // concrete cast in panels 2.5 m long, three lifts of them one on another: a fine joint between them, the formwork's ties in
  // rows of holes, stains
  cast: () => greys(512, 256, (g, w, h) => {
    const r = rng(47);
    for (const k of [0, 1]) { const v = 240 - 9 * k; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(k * w / 2, 0, w / 2, h); }
    stains(g, r, 40, w, h, .05);
    const low = g.createLinearGradient(0, h * .8, 0, h); low.addColorStop(0, 'rgba(60,54,44,0)'); low.addColorStop(1, 'rgba(60,54,44,.35)'); g.fillStyle = low; g.fillRect(0, 0, w, h);
    g.fillStyle = 'rgba(0,0,0,.4)'; for (const y of [.44, .82]) g.fillRect(0, y * h, w, 2);
    for (const x of [0, w / 2]) { g.fillRect(x, 0, 2, h); for (const y of [.28, .7]) for (const k of [.17, .5, .83]) g.fillRect(x + k * w / 2 - 2, y * h - 2, 5, 5); }
  }),
  // stacks of tyres, a pile .6 m wide
  tyres: () => greys(256, 256, (g, w, h) => {
    const r = rng(43), n = 5, rows = 15; g.fillStyle = '#4d4d4d'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < n; i++) for (let j = 0; j < rows; j++) { const v = 150 + r() * 70 | 0, x = i * w / n, y = j * h / rows; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x + 3, y + 1, w / n - 6, h / rows - 3); g.fillStyle = 'rgba(255,255,255,.35)'; g.fillRect(x + 12, y + 3, w / n - 24, 3); }
  }),
  // patches of its colours one over another, in waves: no real wall's picture is copied
  mural: colours => { const t = canvasTex(1024, 192, (g, w, h) => {
    const r = rng(53); g.fillStyle = colours[0]; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 150; i++) {
      const x = r() * w, y = r() * h, a = 10 + r() * 38, b = a * (.25 + r() * .5), turn = r() * 3; g.fillStyle = colours[1 + i % (colours.length - 1)]; g.globalAlpha = .55 + .45 * r();
      for (const at of [x - w, x, x + w]) { g.beginPath(); g.ellipse(at, y, a, b, turn, 0, 2 * Math.PI); g.fill(); }
    }
    g.globalAlpha = 1;
  }); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; },
  plaster: () => null, // smooth and pale, lit in its own shade by the bright ground as a village's houses are (js/homes.js)
  // a hedge's, clipped: the lighter leaves over the darker
  leaves: () => greys(256, 256, (g, w, h) => {
    const r = rng(59); g.fillStyle = '#6a6a6a'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 7000; i++) { const v = 100 + i / 7000 * 130 + r() * 25 | 0, q = 2 + r() * 4; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(r() * (w - q), r() * (h - q), q, q * .7); }
  }),
  // smooth and of one colour a bed read as a yellow pipe along Dulati Street (review, 2026-12-27)
  flowers: () => greys(256, 256, (g, w, h) => {
    const r = rng(41); g.fillStyle = '#5c7a44'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 1500; i++) { const v = 175 + r() * 80 | 0, q = 3 + r() * 4; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(r() * (w - q), r() * (h - q), q, q * .8); }
  }),
  // a hedge in flower, in its own colours: the bed's picture by a rider's shoulder was of pink squares on brown
  blossom: c => { const t = canvasTex(256, 256, (g, w, h) => {
    const r = rng(61), f = new THREE.Color(c), rgb = (...of) => `rgb(${of.map(v => Math.min(255, v * 255) | 0)})`;
    const strew = (n, size, paint) => { for (let i = 0; i < n; i++) { g.fillStyle = paint(.75 + r() * .5); g.beginPath(); g.ellipse(size + r() * (w - 2 * size), size + r() * (h - 2 * size), size * (.6 + r() * .4), size * (.35 + r() * .4), r() * 3, 0, 2 * Math.PI); g.fill(); } };
    g.fillStyle = '#34481f'; g.fillRect(0, 0, w, h);
    strew(3600, 4, k => rgb(.27 * k, .4 * k, .17 * k)); strew(800, 5, k => rgb(f.r * k, f.g * k, f.b * k));
  }); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; },
};
const TANK_M = 1.5, PIPE_THIN_M = .12; // a thinner one has four faces round it, not six: no eye on the road tells them, a long route has kilometres of it
function edgePipe(bins, T, e, runs) {
  const bin = edgeBin(bins, 'pipe', () => edgeMat()), [c, by = c] = [].concat(e.c).map(x => new THREE.Color(x)), R = (e.d || .1) / 2, h = e.h || 2.2;
  const tank = R * 2 > TANK_M, faces = R * 2 < PIPE_THIN_M ? 4 : tank ? 16 : 6, round = Array.from({ length: faces + 1 }, (_, k) => { const a = 2 * Math.PI * k / faces; return [R * Math.cos(a), h + R * Math.sin(a)]; });
  runs.forEach(run => {
    const last = run.length - 1, top = e.arch ? Math.max(run[0].y, run[last].y) : null; // over the road it goes level
    if (tank) { edgeBand(bin, [{ ...run[0], end: true }, ...run, { ...run[last], end: true }], p => p.end ? round.map(() => [0, h]) : round, c); return; }
    edgeBand(bin, e.arch ? run.map(p => ({ ...p, y: top })) : run, round, by === c ? c : (p, i) => i % 3 ? c : by);
    bin.posts = (bin.posts || []).concat(run.filter((_, i) => e.arch ? i === 0 || i === last : i % 3 === 0).map(p => ({ ...p, h: e.arch ? h + top - p.y : h, w: e.w || .08, c: by === c ? c : by })));
  });
}
// its panels upright to SCREEN_SOLID of its height, the clear sheet over them leaning in over the road by SCREEN_LEAN of what is left
const SCREEN_SOLID = .66, SCREEN_LEAN = .7;
function edgeScreen(bins, T, e, runs) {
  const c = new THREE.Color(e.c), clear = new THREE.Color(0xc4d6dc), dark = new THREE.Color(e.post || 0x33373b), h = e.h || 4.5, up = h * SCREEN_SOLID, lean = (h - up) * SCREEN_LEAN;
  const panels = edgeBin(bins, 'screen', () => edgeMat(greys(32, 32, (g, w, H) => { g.fillStyle = '#fff'; g.fillRect(0, 0, w, H); g.fillStyle = '#b9b9b9'; for (let y = 4; y < H; y += 8) for (let x = 4; x < w; x += 8) g.fillRect(x, y, 3, 3); })));
  const sheet = edgeBin(bins, 'screen clear', () => edgeMat(null, { transparent: true, opacity: .4, depthWrite: false }));
  runs.forEach(run => {
    edgeBand(panels, run, [[0, -.2], [0, up]], c, .5, .5); edgeBand(sheet, run, [[0, up], [-lean, h]], clear);
    edgeBand(panels, run, [[-lean - .05, h - .05], [-lean + .05, h + .05]], dark);
    panels.posts = (panels.posts || []).concat(run.filter((_, i) => i % 2 === 0).map(p => ({ ...p, h: up + .1, w: .18, c: dark })));
  });
}
const VAULT_SIDES = 8, VAULT_RIB_M = 1.2;
function edgeVault(bins, T, e, runs) {
  const bin = edgeBin(bins, 'vault', () => edgeMat(greys(32, 8, (g, w, h) => { g.fillStyle = '#fff'; g.fillRect(0, 0, w, h); g.fillStyle = '#b4b4b4'; g.fillRect(0, 0, 5, h); })));
  const c = new THREE.Color(e.c), dark = new THREE.Color(0x26282a), R = e.w / 2, arch = Array.from({ length: VAULT_SIDES + 1 }, (_, k) => { const a = Math.PI * k / VAULT_SIDES; return [R - R * Math.cos(a), e.h * Math.sin(a)]; });
  // its two ends: the same arch drawn in to a point on the ground, dark there
  runs.forEach(run => edgeBand(bin, [{ ...run[0], end: true }, ...run, { ...run[run.length - 1], end: true }], p => (p.end ? arch.map(() => [R, 0]) : arch), p => (p.end ? dark : c), VAULT_RIB_M));
}
const HATCH_UP_M = .2, HATCH_M = 2.6, HATCH_SQUARE_M = 1.75; // over the shoulder's level; a stripe and the way to the next, along the road; on a square
function edgeHatch(bins, T, e, runs) {
  const c = [].concat(e.c), part = e.part || .27, kind = [...c, part].join(), look = () => edgeMat(greys(64, 64, (g, w, h) => {
    g.fillStyle = c[0]; g.fillRect(0, 0, w, h); g.fillStyle = c[1];
    for (const x of [-w, 0]) { g.beginPath(); [[0, h], [part * w, h], [(1 + part) * w, 0], [w, 0]].forEach(([a, y]) => g.lineTo(x + a, y)); g.fill(); }
  })), white = new THREE.Color(1, 1, 1);
  // "up": on a square's asphalt, so high over its land, as wide along its line as its list of widths says
  if (e.up) {
    const bin = edgeBin(bins, 'hatch over ' + kind, look), w = [].concat(e.w), n = w.length - 1;
    runs.forEach(run => {
      const L = run[run.length - 1].s, at = p => { const k = n * p.s / L, i = Math.min(Math.floor(k), n - 1); return n ? lerp(w[i], w[i + 1], k - i) : w[0]; };
      edgeBand(bin, run, p => [[0, e.up], [at(p), e.up]], white, HATCH_SQUARE_M, HATCH_SQUARE_M);
    });
    return;
  }
  const bin = edgeBin(bins, 'hatch ' + kind, look);
  // "flat": painted on asphalt between the road and a slip road off it, no shoulder there: level with the road, up to the slip
  // road's edge, asphalt under it down to the land: over the bank it hung a metre up (Al-Farabi, review, 2026-12-27)
  runs.forEach(run => {
    const w = e.w || 2; edgeBand(bin, run, e.flat ? p => [[0, FLAT_UP_M], [wideFrom(e, p), FLAT_UP_M]] : [[0, HATCH_UP_M], [w, HATCH_UP_M]], white, HATCH_M, w);
    if (e.flat) edgeLawn(bins, T, { ...e, w, c: 0x55585c, turf: null, lie: FLAT_UP_M - .06 }, run, 'path');
  });
}
const FLAT_UP_M = .1; // over a town road's bank, which begins 8 cm over the asphalt (SHELF_UNDER_M)
function edgePosts(bins, T, e, runs) {
  const bin = edgeBin(bins, 'posts', () => edgeMat()), c = new THREE.Color(e.c); // every: the runs' own step (addEdges)
  bin.posts = (bin.posts || []).concat(runs.flatMap(run => run.map(p => ({ ...p, h: e.h || .8, w: e.w || .14, c }))));
  (e.bands || []).forEach(([up, h, colour]) => { const b = new THREE.Color(colour); runs.flat().forEach(p => bin.posts.push({ ...p, up, h, w: (e.w || .14) * 1.1, c: b })); });
  if (!e.arm) return;
  // flat and upright across the road, as one riding along it sees them
  const across = (p, thick, prof, colour) => edgeBand(bin, [p, { ...p, y: p.y - thick }], prof, colour), head = new THREE.Color(0x6f7679);
  runs.flat().forEach(p => { across(p, .09, [[0, e.h - .3], [-e.arm, e.h + .1]], c); across(p, .16, [[-e.arm, e.h + .16], [-e.arm - .6, e.h + .26]], head); });
}
// a band painted on the road's own asphalt from s0 to s1 along it, from a0 to a1 metres right of its middle
const ON_ASPHALT_M = .03, ZEBRA = ['#d3b46a', '#dcdbd3'], ZEBRA_M = 1, ZEBRA_LINE_M = .4; // from a stripe to the next, each half of it
const paintBin = bins => edgeBin(bins, 'paint', () => edgeMat());
function onAsphalt(bin, T, s0, s1, a0, a1, c, by) { // by: a road going on past a turn, by its own metres
  const at = s => { const o = sampleAt(T, s, {}); return { x: o.x, z: o.z, y: o.y + roadLiftAt(T, s), s, rx: o.rx, rz: o.rz }; }, within = [];
  if (!by) for (let k = sampleOf(T, s0); k < T.N && T.D[k] < s1; k++) if (T.D[k] > s0) within.push(T.D[k]);
  const run = by ? alongRoadOn(by, 1, -by.r.w / 2, s1 - s0, s0, s1 + .01) : [s0, ...within, s1].map(at);
  edgeBand(bin, run, [[a0, ON_ASPHALT_M], [a1, ON_ASPHALT_M]], c);
}
function edgeZebra(bins, T, e) {
  const bin = paintBin(bins), c = [].concat(e.c || ZEBRA).map(x => new THREE.Color(x)), by = e.by, [s0, s1] = by ? [e.from, e.to] : [routeAt(T, e.from), routeAt(T, e.to)];
  const mid = (s0 + s1) / 2, i = sampleOf(T, mid), O = !by && otherOf(T), gap = O && O.w[i] ? O.gap[i] : 0, half = by ? by.r.w / 2 : halfAt(T, mid), wide = 2 * half + (O && O.w[i] ? gap + O.w[i] : 0);
  const n = Math.floor(wide / ZEBRA_M), edge = (wide - (n - .5) * ZEBRA_M) / 2, put = (from, to, a, colour) => onAsphalt(bin, T, from, to, half - a - ZEBRA_M / 2, half - a, colour, by);
  for (let k = 0; k < n; k++) {
    const a = edge + k * ZEBRA_M; // from its right kerb on; a median between a dual road's halves is not painted
    if (a + ZEBRA_M / 2 > 2 * half && a < 2 * half + gap) continue;
    if (e.of === 'lines') [[s0, s0 + ZEBRA_LINE_M], [s1 - ZEBRA_LINE_M, s1]].forEach(([from, to]) => put(from, to, a, new THREE.Color(ZEBRA[1])));
    else put(s0, s1, a, c[k % c.length]);
  }
  if (!e.sign) return;
  // for each way on its own right, before the stripes; where the road is one way, on both its sides
  const one = T.route.oneway ? !gap : (T.route.narrow || []).some(([a, b, , lanes]) => lanes === 1 && routeAt(T, a) <= mid && mid <= routeAt(T, b));
  (one ? [[1, 1], [1, -1]] : [[1, T.hand], [-1, -T.hand]]).forEach(([on, side]) => {
    const at = m => { const s = (on > 0 ? s0 : s1) - on * m, o = sampleAt(T, s, {}), off = ((side > 0 ? halfAt(T, s) : wallAt(T, 0, s)) + MAST_ASIDE_M) * side; return { o, x: o.x + o.rx * off, z: o.z + o.rz * off }; };
    let m = MAST_ASIDE_M; while (m < SIGNAL_ASIDE_M && e.onRoad(at(m).x, at(m).z)) m++; // before a street that comes in there, as a light
    const { o, x, z } = at(m);
    const g = roadMast(e.sign === 'arm' && side === on * T.hand ? Math.min(half, MAST_ARM_M) : 0, 'walkers', false, T.hand);
    g.position.set(x, e.floor(x, z), z); g.rotation.y = Math.atan2(-o.tx * on, -o.tz * on); g.name = 'crossing'; e.grp.add(g);
  });
}
// A post by the road, its foot at nought, those it is for coming from +z, the road on its left -- its right where traffic
// keeps left (hand -1): a light's, yellow below, or a sign's; reach: an arched arm so far out over the road. What it carries
// is at the arm's end, and on the post: a light's head of three, its green one lit, beside it a sign (SIGNS)
const MAST_ASIDE_M = 1, MAST_ARM_M = 6, MAST_TOP_M = 5;
const SIGNS = {
  walkers: [1, 1, (g, w) => { // white on blue, on a board seen from afar
    const u = w / 100, walk = [[50, 40, 50, 58], [50, 58, 42, 74], [50, 58, 58, 74], [50, 45, 41, 54], [50, 45, 59, 53]];
    g.fillStyle = '#cfe13a'; g.fillRect(0, 0, w, w); g.fillStyle = '#1b57a8'; g.fillRect(9 * u, 9 * u, 82 * u, 82 * u);
    g.fillStyle = '#f4f5f1'; g.beginPath(); [[50, 14], [86, 80], [14, 80]].forEach(([x, y]) => g.lineTo(x * u, y * u)); g.fill();
    g.fillStyle = g.strokeStyle = '#17191b'; g.lineWidth = 5 * u; g.lineCap = 'round'; g.beginPath(); g.arc(50 * u, 33 * u, 4.5 * u, 0, 7); g.fill();
    walk.forEach(([a, b, x, y]) => { g.beginPath(); g.moveTo(a * u, b * u); g.lineTo(x * u, y * u); g.stroke(); });
  }],
  main: [2.4, 1, (g, w, h) => { // the main road's, and its lanes'
    const square = (r, c) => { g.fillStyle = c; g.beginPath(); [[0, -r], [r, 0], [0, r], [-r, 0]].forEach(([x, y]) => g.lineTo(h / 2 + x * h, h / 2 + y * h)); g.fill(); };
    g.clearRect(0, 0, w, h); square(.49, '#f4f5f1'); square(.36, '#f0b90e');
    g.fillStyle = '#1b57a8'; g.fillRect(h * 1.1, h * .08, w - h * 1.1, h * .84); g.fillStyle = '#f4f5f1';
    [1.4, 1.85].forEach(x => { g.fillRect(h * (x + .08), h * .38, h * .09, h * .42); g.beginPath(); [[0, .42], [.125, .18], [.25, .42]].forEach(([a, b]) => g.lineTo(h * (x + a), h * b)); g.fill(); });
  }],
};
const signMats = {}, signMat = of => signMats[of] ||= printed(new THREE.MeshBasicMaterial({ map: canvasTex(128 * SIGNS[of][0], 128, SIGNS[of][2]), alphaTest: .5 }));
let goMat = null;
function roadMast(reach, sign, light, hand = 1) {
  const G = new THREE.Group(), parts = [], go = [], top = reach ? MAST_TOP_M : light ? 4.2 : 3.1, GREY = 0x7d8387, V = (x, y) => new THREE.Vector3(x * -hand, y, 0);
  const put = (g, c, x, y, z = 0) => parts.push([g.translate(x, y, z), c]), post = (from, to, c) => put(new THREE.CylinderGeometry(.08, .09, to - from, 8), c, 0, (from + to) / 2);
  if (light) post(-.5, 2.2, 0xd9a520); post(light ? 2.2 : -.5, top, GREY);
  if (reach) put(new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(V(0, top - .3), V(reach * .3, top + 1), V(reach, top + .9)), 8, .06, 5), GREY, 0, 0);
  const head = (x, y) => {
    put(new THREE.BoxGeometry(.4, 1.1, .26), 0x24272a, x, y, .2);
    [[.35, 0x3a1512], [0, 0x3a3112], [-.35]].forEach(([up, c]) => { const lens = new THREE.CircleGeometry(.12, 12); if (c) put(lens, c, x, y + up, .34); else go.push(lens.translate(x, y + up, .34)); });
  };
  const board = (x, y) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(SIGNS[sign][0] * .9, .9), signMat(sign)); m.position.set(x, y, .12); G.add(m); };
  if (light) { head(0, 2.9); if (reach) head(-hand * reach, top + .7); }
  if (sign) { if (reach) board(-hand * (reach - .5 - SIGNS[sign][0] * .45), top + .6); if (sign === 'walkers') board(0, light ? 3.95 : 2.6); }
  G.add(wholeOf(parts));
  if (go.length) G.add(new THREE.Mesh(joined(go), goMat ||= new THREE.MeshBasicMaterial({ color: 0x3dff6e })));
  return G;
}
const ARROW_M = .6, BOARD_SEEN_M = 15; // a board's arrow; how far before a board its riders see it straight on
const HUMP_BOARD = { c: ['#f0b90e', '#c3262e'], w: 1, tall: 1.5, h: 2.5 }; // its colours, metres wide and tall, its top over the ground
function humpPicture(g, w, h) {
  const [ground, red] = HUMP_BOARD.c, shape = (c, pts) => { g.fillStyle = c; g.beginPath(); pts.forEach(([x, y]) => g.lineTo(x * w, y * h)); g.fill(); }, disc = (c, r, a = 0, b = 7, y = .78) => { g.fillStyle = c; g.beginPath(); g.arc(w / 2, h * y, r * w, a, b); g.fill(); };
  g.fillStyle = ground; g.fillRect(0, 0, w, h); shape(red, [[.5, .05], [.94, .53], [.06, .53]]); shape('#f6f4ee', [[.5, .15], [.78, .475], [.22, .475]]);
  disc('#1c1c1c', .15, Math.PI, 2 * Math.PI, .45); disc(red, .27); disc('#f6f4ee', .19);
  g.fillStyle = '#1c1c1c'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 ${h * .17}px Golos Text, sans-serif`; g.fillText('30', w / 2, h * .785);
}
function edgeChevrons(bins, T, e, runs) {
  const hump = e.of === 'hump', c = [].concat(e.c || ['#c3323b', '#f1f1ec']), bin = edgeBin(bins, 'chevrons ' + (hump ? e.of : c.join()), () => edgeMat(hump ? greys(128, 192, humpPicture) : greys(64, 64, (g, w, h) => {
    g.fillStyle = c[1]; g.fillRect(0, 0, w, h); g.fillStyle = c[0]; g.beginPath();
    [[.1, 0], [.5, 0], [.9, .5], [.5, 1], [.1, 1], [.5, .5]].forEach(([x, y]) => g.lineTo(x * w, y * h)); g.fill();
  }))), white = new THREE.Color(1, 1, 1), grey = new THREE.Color(0x8d9296), h = e.h || (hump ? HUMP_BOARD.h : 1.05), tall = hump ? HUMP_BOARD.tall : .5, high = [[0, h - tall], [0, h]], posts = bin.posts = bin.posts || [];
  runs.forEach(run => {
    if (!e.way) { edgeBand(bin, run, high, white, ARROW_M, .5); posts.push(...run.map(p => ({ ...p, h: h - .05, w: .07, c: grey, out: .06 }))); return; }
    // square to its riders BOARD_SEEN_M before it, from off out, its arrows towards the road: the boards along the road
    // pointed against the turn on the way back from the lake (review, 2026-12-27)
    const p = run[0], q = run[run.length - 1], x = (p.x + q.x) / 2, z = (p.z + q.z) / 2, w = hump ? HUMP_BOARD.w : ARROW_M * Math.max(1, Math.round((q.s - p.s) / ARROW_M));
    const eye = sampleAt(T, clamp((p.s + q.s) / 2 - e.way * BOARD_SEEN_M, 0, T.L), {}), L = Math.hypot(x - eye.x, z - eye.z), dx = (x - eye.x) / L, dz = (z - eye.z) / L;
    const out = -dz * p.rx + dx * p.rz < 0 ? -1 : 1; // on their right, or on their left
    const at = (a, back) => ({ x: x - dz * a * out + dx * back, z: z + dx * a * out + dz * back, y: p.y, rx: 0, rz: 0, s: hump && out > 0 ? a : w - a }), ends = back => [at(0, back), at(w, back)];
    const [front, behind] = out > 0 ? [ends(0), ends(.03).reverse()] : [ends(0).reverse(), ends(.03)]; // each turned out (js/surroundings.js wallOf)
    edgeBand(bin, front, high, white, hump ? w : ARROW_M, tall); edgeBand(edgeBin(bins, 'posts', () => edgeMat()), behind, high, grey);
    (w > ARROW_M ? [.1, w - .1] : [w / 2]).map(a => at(a, .07)).forEach(o => { const y = Math.min(o.y, e.floor(o.x, o.z)); posts.push({ ...o, y, h: o.y + h - .05 - y, w: .07, c: grey }); });
  });
}
// the rails and their posts named as a mountain road's are (js/world.js addRails): the desktop app shades both (rails.js)
function edgeRail(bins, T, e, runs) {
  const c = [].concat(e.c || '#b9bec2'), stripes = e.stripes || RAIL_STRIPES, shines = e.beams > 1 || c.length > 1, sky = shines ? litFromAbove : m => m;
  const bin = edgeBin(bins, 'rails ' + [...c, ...stripes, e.beams > 1].join(), () => sky(edgeMat(greys(256, 32, railPaint(c, stripes)))));
  const white = new THREE.Color(1, 1, 1), grey = new THREE.Color(e.post || 0x8d9296);
  bin.name = 'rails'; bin.rail = { rail: c, stripes };
  runs.forEach(run => {
    const n = e.beams || 1, foot = n > 1 ? .1 : .46; // one beam, or so many from the ground up
    for (let k = 0; k < n; k++) {
      edgeBand(bin, run, [[0, foot + .34 * k], [0, foot + .34 * k + .32]], white, stripes[0] + stripes[1], .32);
      if (shines) run.forEach(p => { for (let j = 0; j < 2; j++) (bin.N = bin.N || []).push(-.3 * p.rx, .95, -.3 * p.rz); }); // a beam's ridges shine with the sky: a flat strip's shaded side was black, its white paint grey
    }
    bin.posts = (bin.posts || []).concat(run.filter((_, i) => i % 2 === 0).map(p => ({ ...p, h: foot + .34 * n - .08, w: .12, c: grey, out: .1 }))); // behind it by more than half its corners' way across: no post is turned with the road
  });
}
// a face of broken rock: its foot under the shoulder, stepping back as it climbs, each corner pushed in and out by the
// place it stands at; its crest uneven, and its top back from it to the slope it is cut from. A piece left between two side
// roads' mouths shorter than CUT_LONG of its heights is left out: Olympus had one 4 m long and 7 m high, a spike of rock
// alone by the road
const CUT_LONG = 3;
// The face at each point of its run: how far back its foot stands (foot, metres), how high it is over the run (H), and how
// far back of its crest its top goes (top). Where the slope behind stands as high within CUT_BACK of its heights, no road in
// between, the top runs on to it and each end of the face turns back into it, over CUT_END_M or CUT_TURN of the way there:
// laid down to the ground behind it and ending in a point, the first crags on the way up to Ushkonyr stood before their
// mountain like a wall (the maintainer, 2026-12-26). By a valley the top goes down behind it and the ends down to the ground:
// cut off there, its hollow back showed as a black flap, and as long there as behind the face the top hung in the air over
// the land beside it -- CUT_SINK_M under the road's height, for the land falls away beside it: laid at that height, an end
// stood open like a pipe's (review, 2026-12-27). No top goes farther back than the one beside it by CUT_SPREAD of
// the way between them: past that it hung over the hollow its neighbour went down in, and at three metres for one its side
// stood as a dark wall between three of Olympus's rocks and the slope behind them; at .8 Ushkonyr's first crags stopped short
// of their mountain again (review, 2026-12-27)
const CUT_BACK = 3.5, CUT_END_M = 18, CUT_TURN = .7, CUT_SPREAD = 1.5, CUT_SINK_M = 1;
const CUT_LEAN = .42, cutCrest = (H, lean) => H * lean + 1.2; // lean: so many metres back for one up
// Under another stretch of the road a face has the room left before it, CUT_CLEAR_M off its asphalt, and stands no higher than
// it: leaning back as far as it would, a face's green crest lay on the middle of the road above, in the Cosmostation's hairpin
// at 17.85 km (2026-12-27). Its height at p, how it leans and the room behind its foot
const CUT_TOP = 1.3, CUT_CLEAR_M = 1.5; // its top as far back as so many of its heights
function cutRoom(T, e, p) {
  const H = e.h * (.72 + .56 * vnoise(p.x * .06, p.z * .06)), lean = e.lean || CUT_LEAN;
  for (let d = 2, past; d < cutCrest(H, lean) + H * CUT_TOP; d += Math.max(.5, past - CUT_CLEAR_M)) { // as far on as no road can be
    const x = p.x + p.rx * d, z = p.z + p.rz * d;
    past = -inRoad(T, x, z);
    if (past > CUT_CLEAR_M) continue;
    const h = clamp(routeNearest(T, x, z).y - p.y, .5, H);
    return { H: h, lean: Math.min(lean, Math.max(0, d - 1.2) / h), room: d };
  }
  return { H, lean, room: Infinity };
}
function cutFace(T, e, run) {
  const len = run[run.length - 1].s - run[0].s, slope = run.map(p => { // where the slope behind stands as high as the face
    const face = cutRoom(T, e, p), { H, lean } = face;
    for (let d = cutCrest(H, lean); d < cutCrest(H, lean) + H * CUT_BACK; d += 2) {
      const x = p.x + p.rx * d, z = p.z + p.rz * d;
      if (routeGap(T, x, z) < 8 || e.onRoad(x, z)) break;
      if (e.floor(x, z) > p.y + H) return { ...face, d };
    }
    return { ...face, d: null };
  });
  const from = p => p.s - run[0].s, to = p => len - from(p);
  const [first, last] = [from, to].map(way => { // each end: over how many metres, and whether it turns back into the slope
    const near = slope.filter((_, i) => way(run[i]) <= CUT_END_M), back = near.every(({ d }) => d != null);
    return { way, back, over: Math.min(back ? Math.max(CUT_END_M, near[0].d * CUT_TURN) : CUT_END_M, len / 2 || 1) };
  });
  const tops = run.map((p, i) => {
    const { H, lean, room, d } = slope[i], end = from(p) < to(p) ? first : last, k = smooth(end.way(p) / end.over), foot = end.back && d != null ? d * (1 - k) : 0, h = end.back ? H : (H + CUT_SINK_M) * k - CUT_SINK_M;
    const crest = foot + cutCrest(h, lean), top = Math.max(h * CUT_TOP, d == null ? 0 : (d - crest) * (end.back ? 1 : k));
    return { foot, H: h, lean, top: Math.min(top, Math.max(0, room - crest)) };
  });
  const within = (i, j) => { tops[i].top = Math.min(tops[i].top, tops[j].top + CUT_SPREAD * Math.abs(run[i].s - run[j].s)); };
  for (let i = 1; i < tops.length; i++) within(i, i - 1);
  for (let i = tops.length - 2; i >= 0; i--) within(i, i + 1);
  return tops;
}
function edgeCut(bins, T, e, runs) {
  const bin = edgeBin(bins, 'cut', () => edgeMat()), rock = new THREE.Color(e.c || '#8b857a'), grass = new THREE.Color('#7c8a58'), green = new THREE.Color(), c = new THREE.Color(), rows = [0, .12, .3, .5, .72, .9, 1];
  runs.filter(run => run[run.length - 1].s - run[0].s >= CUT_LONG * e.h).forEach(run => {
    const start = bin.P.length / 3, n = rows.length + 2, face = cutFace(T, e, run), was = []; let along = 0;
    run.forEach((p, i) => {
      const { foot, H, lean, top } = face[i], crest = cutCrest(H, lean), tx = p.rz * (e.side || 1), tz = -p.rx * (e.side || 1), before = was[0];
      // row j's corner, a metres back of the foot: on the inside of a bend the lines back meet, and none goes back past
      // the one before -- the face folded under itself there
      const at = (j, a) => { const x = p.x + p.rx * (foot + a), z = p.z + p.rz * (foot + a), b = was[j]; return was[j] = b && (x - b[0]) * tx + (z - b[1]) * tz < 0 ? b : [x, z]; };
      // the ground on it, the land's own there: a colour given for a whole face stood out of its slope as a slab, on the way
      // to the Cosmostation and on Ushkonyr's first crags (review, 2026-12-27)
      const turf = ([x, z], y) => { green.copy(grass); if (e.turf) e.turf(x, z, y, green); return green; };
      const put = ([x, z], y, col) => { bin.P.push(x, y, z); bin.C.push(col.r, col.g, col.b); bin.U.push(along / 2, (y - p.y) / 2); }, [x, z] = at(0, 0);
      if (before) along += Math.hypot(x - before[0], z - before[1]);
      rows.forEach((v, j) => {
        const out = H * v * lean + (j ? (vnoise(x * .5 + j * 5.3, z * .5 - j * 3.1) - .5) * Math.min(2.2, H * .3) : 0);
        const spot = at(j, out), y = p.y - .5 + (H + .5) * v; c.copy(rock).multiplyScalar(.72 + .5 * vnoise(x * .8 + j * 2.7, z * .8 + j * 1.9));
        put(spot, y, v > .85 ? c.lerp(turf(spot, y), .55) : c);
      });
      const edge = at(n - 2, crest), h = p.y + H + .15 * Math.min(1, H), back = at(n - 1, crest + top), low = e.floor(...back) - .4;
      put(edge, h, turf(edge, h)); put(back, low, turf(back, low));
      // turned out on either side of the road, as a wall (js/surroundings.js wallOf): on its right the app's shadows striped the rock (review, 2026-12-27)
      if (i) for (let j = 0; j + 1 < n; j++) { const b = start + i * n + j, a = b - n; bin.I.push(...((e.side || 1) > 0 ? [a, a + 1, b, a + 1, b + 1, b] : [a, b, a + 1, a + 1, b, b + 1])); }
    });
  });
}
// paths lie PATH_UP_M over the road, and over a town's pavement where that is higher (e.lie, addEdges): under it Al-Farabi's
// lawns and paths showed as one light pavement (2026-12-27)
const PATH_UP_M = .1, PATH_OVER_M = .02, PATH_END_M = .6, KERB_STONE_M = .75;
// a run's two ends, each with the point PATH_END_M past it
const endsOf = run => [[run[0], run[1]], [run[run.length - 1], run[run.length - 2]]].map(([p, q]) => {
  const L = Math.hypot(p.x - q.x, p.z - q.z) || 1; return [p, { ...p, x: p.x + (p.x - q.x) / L * PATH_END_M, z: p.z + (p.z - q.z) / L * PATH_END_M }];
});
function edgePath(bins, T, e, runs) {
  const w = e.w || 3, up = e.lie, bank = new THREE.Color(e.bank || 0x8b8574), bin = edgeBin(bins, 'path', () => edgeMat()), kerb = new THREE.Color(0xb4b2ab), asphalt = new THREE.Color(e.c || 0x55585c), line = new THREE.Color(MARK_WHITE), c = new THREE.Color();
  runs.forEach(run => {
    const stones = e.kerb ? edgeBin(bins, 'path ' + e.kerb.join(), () => edgeMat(greys(64, 8, railPaint(e.kerb, [1, 1])))) : bin;
    edgeBand(stones, run, [[-.15, -.25], [-.15, up + .03], [0, up + .03]], e.kerb ? new THREE.Color(1, 1, 1) : kerb, 2 * KERB_STONE_M);
    if (e.lawn) { edgeLawn(bins, T, e, run); return; }
    // one with a lawn before it, a bank down to the ground under the lawn: where that ends at a side street its kerb stood bare, a wall half a metre high
    if (e.off > 1) edgeBand(bin, run, [[-1.05, up - .7], [-.15, up - .1]], bank);
    edgeBand(bin, run, [[0, up], [w, up]], p => c.copy(asphalt).multiplyScalar(.95 + .1 * vnoise(p.x * .2, p.z * .2)));
    if (e.line) edgeBand(bin, run, [[w - e.line - .06, up + .012], [w - e.line + .06, up + .012]], line);
    // its bank, but on a bridge, which carries it
    let on = []; const bankTo = () => { if (on.length > 1) edgeBand(bin, on, [[w, up], [w + 1.2, up - 1]], bank); on = []; };
    run.forEach(p => onBridge(T, p.s) ? bankTo() : on.push(p)); bankTo();
    // and at its ends: one left open at a side street's mouth showed dark under its corner (review, 2026-12-27)
    endsOf(run).forEach(([p, end], k) => { if (!onBridge(T, p.s)) edgeBand(bin, k ? [p, end] : [end, p], q => [[0, up], [w, up]].map(([a, h]) => [a, q === end ? h - PATH_END_M : h]).concat([[w + 1.2, up - 1]]), bank); });
  });
}
// the grass behind a kerb: level as far as it goes, short of any road there, then down to the ground as a road's bank is, at
// its ends too
const LAWN_STEP_M = .5;
const wideFrom = (e, p) => { let a = 0; while (a < e.w && !e.onRoad(p.x + p.rx * (a + LAWN_STEP_M), p.z + p.rz * (a + LAWN_STEP_M))) a += LAWN_STEP_M; return Math.min(a, e.w); };
function edgeLawn(bins, T, e, run, name = 'lawn') {
  const bin = edgeBin(bins, name, () => edgeMat()), grass = new THREE.Color(e.c || 0x6f7f3f), c = new THREE.Color();
  const under = (p, a) => e.floor(p.x + p.rx * a, p.z + p.rz * a) - p.y - .1;
  const across = p => { const a = wideFrom(e, p), low = Math.min(e.lie, under(p, a + LAWN_STEP_M)); return [[0, e.lie], [a, e.lie], [a + (a < e.w ? .1 : Math.max(.1, (e.lie - low) / FILL_SLOPE)), low]]; };
  const colour = p => { c.copy(grass); if (e.turf) e.turf(p.x + p.rx, p.z + p.rz, p.y, c); return c; };
  edgeBand(bin, run, across, colour);
  // an end down to the ground by the metre: the road's bank falls away under it in two, and by one line to the lawn's far
  // edge it hung half a metre over the land along Al-Farabi (review, 2026-12-27)
  endsOf(run).forEach(([p, end], k) => {
    const [, [a], [out, low]] = across(p), at = [...Array.from({ length: Math.ceil(a) }, (_, i) => i), a, out];
    edgeBand(bin, k ? [p, end] : [end, p], s => at.map(x => { const h = x > a ? low : e.lie; return [x, s === end ? Math.min(h, under(s, x)) : h]; }), colour);
  });
}
// a block's own shape, a metre long along z, its section a road's concrete barrier's: a foot, a slope, a wall
function blockShape(colours) {
  const half = [[.3, 0], [.3, .08], [.16, .34], [.1, .8]], ring = [...half.map(([a, h]) => [-a, h]), ...half.slice().reverse()], P = [], C = [];
  const mid = new THREE.Color(colours[0]), end = new THREE.Color(colours[1] || colours[0]), L = BLOCK_M - .04, cuts = [-L / 2, -L / 2 + .45, L / 2 - .45, L / 2];
  const put = (c, ...q) => q.forEach(p => { P.push(p[0], p[1], p[2]); C.push(c.r, c.g, c.b); });
  for (let k = 0; k < 3; k++) for (let j = 0; j + 1 < ring.length; j++) {
    const [a, h] = ring[j], [b, g] = ring[j + 1], z0 = cuts[k], z1 = cuts[k + 1], c = k === 1 ? mid : end;
    put(c, [a, h, z0], [a, h, z1], [b, g, z0], [b, g, z0], [a, h, z1], [b, g, z1]);
  }
  for (const z of [-L / 2, L / 2]) for (let j = 1; j + 1 < ring.length; j++) put(end, ...(z < 0 ? [0, j, j + 1] : [0, j + 1, j]).map(i => [ring[i][0], ring[i][1], z]));
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals();
  return g;
}
function edgeBlocks(bins, T, e, runs) {
  const c = [].concat(e.c || '#c9c9c4'), bin = edgeBin(bins, 'blocks ' + c.join(), null);
  bin.shape = c; bin.at = (bin.at || []).concat(runs.flatMap(run => run.slice(1).map((q, i) => [run[i], q]))); // the runs' step is a block's
}
function edgeMesh(b) {
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(b.P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(b.C, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(b.U, 2)); g.setIndex(b.I);
  if (b.N) g.setAttribute('normal', new THREE.Float32BufferAttribute(b.N, 3)); else g.computeVertexNormals();
  return new THREE.Mesh(g, b.make());
}
function addEdges(grp, T, edges, ground, onRoad, turf, shoulderUp = 0) {
  const bins = new Map(), M = new THREE.Matrix4(), box = new THREE.BoxGeometry(1, 1, 1); box.translate(0, .5, 0);
  box.setIndex([...box.index.array].filter((_, i) => i < 18 || i > 23)); // a post without its lower end, in the ground
  const lie = Math.max(PATH_UP_M, shoulderUp + PATH_OVER_M);
  edges.forEach(e => EDGES[e.k](bins, T, { ...e, floor: ground, onRoad, turf, lie, grp }, edgeRuns(T, e, ground, onRoad, e.k === 'blocks' ? BLOCK_M : e.every)));
  bins.forEach((b, name) => {
    if (b.I.length) { const m = edgeMesh(b); m.name = b.name || name.split(' ')[0]; if (b.rail) Object.assign(m.userData, b.rail, { sky: !!b.N }); if (b.of) m.userData.of = b.of; grp.add(m); }
    if (b.posts) {
      const im = new THREE.InstancedMesh(box, new THREE.MeshLambertMaterial(), b.posts.length);
      b.posts.forEach((p, i) => { const a = p.out || 0; const low = p.up || -.4; im.setMatrixAt(i, M.makeScale(p.w, p.h + (p.up ? 0 : .4), p.w).setPosition(p.x + p.rx * a, p.y + low, p.z + p.rz * a)); im.setColorAt(i, p.c); });
      im.name = b.name === 'rails' ? 'railPosts' : 'edgePosts'; im.computeBoundingSphere(); grp.add(im);
    }
    if (b.at) {
      const im = new THREE.InstancedMesh(blockShape(b.shape), new THREE.MeshLambertMaterial({ vertexColors: true }), b.at.length), way = new THREE.Vector3(), Q = new THREE.Quaternion(), turn = new THREE.Euler(0, 0, 0, 'YXZ'), one = new THREE.Vector3(1, 1, 1);
      b.at.forEach(([p, q], i) => {
        way.set(q.x - p.x, q.y - p.y, q.z - p.z); one.z = way.length() / BLOCK_M; // on a bend's inside a little shorter, end to end still
        way.normalize(); Q.setFromEuler(turn.set(-Math.asin(way.y), Math.atan2(way.x, way.z), 0)); // upright: the shortest turn onto a road climbing north laid it on its head
        im.setMatrixAt(i, M.compose(new THREE.Vector3((p.x + q.x) / 2, (p.y + q.y) / 2 - .02, (p.z + q.z) / 2), Q, one));
      });
      im.name = 'blocks'; im.computeBoundingSphere(); grp.add(im);
    }
  });
}
// how far past the road's edge its shoulder and a path beside it reach at each sample, on its left [0] and its right [1]:
// the land's bench goes on under both (js/land.js), and grass grows from there (desktop/page/grass.js); fences: out to a
// fence as well, for the bench alone, and CUT_BENCH_M on under a rock face's foot: the slope behind came out through the face
// in teeth of grass up to 5 m high, by 15 places on the way to the Cosmostation (2026-12-27). Not under Ushkonyr's crags, 34 m off
const CUT_BENCH_M = 2.5, CUT_BY_M = 8;
function besideRoad(T, fences) {
  const paths = (T.route.edges || []).filter(e => e.k === 'path' || (fences && (e.k === 'fence' || (e.k === 'cut' && e.off < CUT_BY_M)) && e.side)), out = shouldersOf(T).map(a => a.slice()), O = otherOf(T);
  if (O) for (let i = 0; i < T.N; i++) if (O.w[i]) out[0][i] = otherOut(T, i) + O.by[i];
  paths.forEach(e => {
    const s0 = routeAt(T, e.from) - 8, s1 = routeAt(T, e.to) + 8;
    for (let i = 0; i < T.N; i++) if (T.D[i] >= s0 && T.D[i] <= s1 && !T.again[i]) { const k = e.side > 0 ? 1 : 0; out[k][i] = Math.max(out[k][i], (e.past ? otherOut(T, i) : 0) + e.off + (e.lawn && !fences ? 0 : e.k === 'path' ? e.w || 3 : e.k === 'cut' ? CUT_BENCH_M : 0)); }
  });
  return paths.length ? bothWays(T, out) : out;
}
// what a list says of the first pass of a road, on the way back over it too, its sides changed round
function bothWays(T, out) {
  T.passes = T.passes || Int32Array.from(T.again, (again, i) => (again ? firstPassAt(T, T.X[i], T.Z[i]) : i)); // found once for all its lists: each place is a look through the whole route
  for (let i = 0; i < T.N; i++) {
    if (!T.again[i]) continue;
    const j = T.passes[i], along = T.TX[i] * T.TX[j] + T.TZ[i] * T.TZ[j] > 0;
    [0, 1].forEach(k => { out[k][i] = out[along ? k : 1 - k][j]; });
  }
  return out;
}
/* "sides": [[from, left, right, c], ...]: how wide the road's shoulders are from each place on, metres, SHOULDER_MOST_M at most,
   easing from one width to the next over SHOULDER_EASE_M; c: the left one's colour where it is no pavement -- the median of a
   dual road ridden on both its halves, which either lays up to its middle */
const SHOULDER_MOST_M = 8, SHOULDER_EASE_M = 8;
const shoulderAt = (T, s, side) => shouldersOf(T)[side > 0 ? 1 : 0][sampleOf(T, s)];
// -- and past a lay-by there
function shouldersOf(T) {
  if (!T.shoulders) T.shoulders = ownShoulders(T).map((own, k) => own.map((w, i) => w + laybysOf(T)[k][i]));
  return T.shoulders;
}
function ownShoulders(T) {
  const route = T.route; if (!route.sides) return [new Float32Array(T.N).fill(2.5), new Float32Array(T.N).fill(2.5)];
  const from = route.sides.map(([i]) => routeAt(T, i)), out = [new Float32Array(T.N), new Float32Array(T.N)];
  for (let i = 0, k = 0; i < T.N; i++) {
    while (k + 1 < from.length && T.D[i] >= from[k + 1]) k++;
    const f = k ? Math.min(1, (T.D[i] - from[k]) / SHOULDER_EASE_M) : 1;
    [0, 1].forEach(j => { out[j][i] = Math.min(SHOULDER_MOST_M, f < 1 ? route.sides[k - 1][j + 1] * (1 - f) + route.sides[k][j + 1] * f : route.sides[k][j + 1]); });
  }
  return bothWays(T, out);
}
// how far past the road's asphalt a lay-by beside it ("edges") reaches at each sample, on its left [0] and its right [1], on
// the way back over it too; and at s metres, between two samples as its edge is drawn. The shoulder goes on LAYBY_OVER_M in under that
const LAYBY_OVER_M = .15;
function laybysOf(T) {
  if (T.laybys) return T.laybys;
  const out = [new Float32Array(T.N), new Float32Array(T.N)], all = (T.route.edges || []).filter(e => e.k === 'layby');
  all.forEach(e => {
    const s0 = routeAt(T, e.from), s1 = routeAt(T, e.to), n = e.w.length - 1;
    for (let i = 0; i < T.N; i++) if (T.D[i] > s0 && T.D[i] < s1) { const f = (T.D[i] - s0) / (s1 - s0) * n, j = Math.min(Math.floor(f), n - 1); out[e.side > 0 ? 1 : 0][i] = lerp(e.w[j], e.w[j + 1], f - j); }
  });
  return T.laybys = all.length ? bothWays(T, out) : out;
}
const laybyAt = (T, s, side) => { const w = laybysOf(T)[side > 0 ? 1 : 0], { lo, hi, f } = sampleBetween(T, s); return lerp(w[lo], w[hi], f); };
// the left shoulder's own colour at each sample ("sides"), null for a route with none
function medianOf(T) {
  const rows = T.route.sides; if (!rows || !rows.some(r => r[3])) return null;
  const from = rows.map(([i]) => routeAt(T, i)), colours = rows.map(r => r[3] && new THREE.Color(r[3])), out = new Array(T.N);
  for (let i = 0, k = 0; i < T.N; i++) { while (k + 1 < from.length && T.D[i] >= from[k + 1]) k++; out[i] = colours[k]; }
  return out;
}

/* "other": [[at, gap, w, look, up] | [at, null], ...]: the other half of a dual road, on the left of a one-way route: at each
   place its gap past the route's own edge -- the median -- and its width, metres, going evenly to the next place's; null where
   it runs apart from there on. look (null or none: the last one's): how it is marked ("marks"), as
   its own riders see it: its left edge line by the median, its strip on its far side; c its median's colour, by its far
   shoulder's width. It lies at the route's height, down its tunnels and over its bridges with it: they are as wide as
   both; up: so many metres over it, evenly to the next place's too, on a flyover of its own (js/surroundings.js) */
function otherOf(T) {
  if (T.other !== undefined) return T.other;
  const rows = T.route.other; if (!rows) return T.other = null;
  const from = rows.map(([i]) => routeAt(T, i)), of = new Map(), O = { gap: new Float32Array(T.N), w: new Float32Array(T.N), by: new Float32Array(T.N), up: new Float32Array(T.N), look: new Int16Array(T.N).fill(-1), looks: [] };
  let last = {};
  const looks = rows.map(r => { last = { ...last, ...r[3] }; const key = JSON.stringify(last); if (!of.has(key)) { of.set(key, O.looks.length); O.looks.push(last); } return of.get(key); });
  for (let i = 0, k = 0; i < T.N; i++) {
    while (k + 1 < rows.length && T.D[i] >= from[k + 1]) k++;
    if (T.D[i] < from[0] || rows[k][1] == null) continue;
    const next = rows[k + 1] && rows[k + 1][1] != null ? rows[k + 1] : rows[k], f = next === rows[k] ? 0 : (T.D[i] - from[k]) / (from[k + 1] - from[k] || 1);
    O.gap[i] = rows[k][1] + (next[1] - rows[k][1]) * f; O.w[i] = rows[k][2] + (next[2] - rows[k][2]) * f; O.up[i] = (rows[k][4] || 0) * (1 - f) + (next[4] || 0) * f;
    O.look[i] = looks[k]; O.by[i] = O.looks[looks[k]].by || 0;
  }
  return T.other = O;
}
// how far past the route's own left edge the other half reaches at sample i, nought where there is none; and how far from
// the route's line its whole road reaches on side k, both halves of a dual one
const otherOut = (T, i) => { const O = otherOf(T); return O && O.w[i] ? O.gap[i] + O.w[i] : 0; };
const wholeEdge = (T, k, i) => edgeOn(T, k, i) + (k ? 0 : otherOut(T, i));
// metres from (x, z) to the whole road's edge on its side, below nought on it: s along the route of its nearest point, d from it
function pastRoad(T, x, z, n) {
  if (!otherOf(T)) return n.d - wideHalf(T, n.s);
  const i = sampleOf(T, n.s);
  return n.d - ((x - T.X[i]) * -T.TZ[i] + (z - T.Z[i]) * T.TX[i] >= 0 ? wideHalf(T, n.s) : wholeEdge(T, 0, i));
}
// whether (x, z) lies on the other half, m metres to spare, by: or on its far shoulder; its median is no part of it. As
// it is drawn, between two samples that both have it, and up to OTHER_ENDS_M short of its ends where m asks to be well on
// it: past its last one its road going on stood off for it, a hole (the Central loop's)
const OTHER_ENDS_M = .5;
function onOther(T, x, z, m = 0, by = false) {
  const O = otherOf(T); if (!O) return false;
  const i = sampleOf(T, routeNearest(T, x, z).s), along = (x - T.X[i]) * T.TX[i] + (z - T.Z[i]) * T.TZ[i];
  if ([-1, 1].some(k => !O.w[i + k] && along * k > (m < 0 ? -OTHER_ENDS_M : 0))) return false;
  const left = (x - T.X[i]) * T.TZ[i] - (z - T.Z[i]) * T.TX[i] - edgeOn(T, 0, i);
  return O.w[i] > 0 && left > O.gap[i] - m && left < O.gap[i] + O.w[i] + (by ? Math.max(m, O.by[i]) : m);
}
// on a dual road's median, by its middle, where it is wide enough for a bridge's pier
const MEDIAN_PIER_M = 2;
function inMedian(T, x, z, n) {
  const O = otherOf(T); if (!O) return false;
  const i = sampleOf(T, n.s), left = (x - T.X[i]) * T.TZ[i] - (z - T.Z[i]) * T.TX[i] - edgeOn(T, 0, i);
  return O.gap[i] >= MEDIAN_PIER_M && Math.abs(left - O.gap[i] / 2) <= 1;
}
// drawn as the route's own road is (ribbon, js/world.js): each look's road, the median -- laid down to the road where a
// street crosses it (across) -- and the far shoulder, open where a street comes in and where it is on no land: on a
// bridge it hung over the street below, past the parapet
function addOther(T, ribbon, across, lift, sideMat, verge, kerb) {
  const O = otherOf(T), on = i => O.look[i] >= 0, own = i => on(i) && on(i + 1), edge = i => -edgeOn(T, 0, i), near = i => edge(i) - O.gap[i], far = i => near(i) - O.w[i];
  const onWay = roadsNear(T, T.onwardLines.map(l => ({ w: l.r.w, q: l.q })));
  const colours = O.looks.map(l => new THREE.Color(l.c || 0xa7a59c)), street = new Uint8Array(T.N), into = new Uint8Array(T.N), o = {};
  for (let i = 0; i < T.N; i++) if (on(i) && !overStreets(T, T.D[i])) {
    sampleAt(T, T.D[i], o);
    const at = off => across(o.x + o.rx * off, o.z + o.rz * off);
    street[i] = at(edge(i) - O.gap[i] / 2) ? 1 : 0;
    // nor where its own road going on lies half a metre and more further out than it, over the metres they share
    into[i] = at(far(i) - Math.max(.6, O.by[i] / 2)) || onWay(o.x + o.rx * (far(i) - .5), o.z + o.rz * (far(i) - .5), 0) ? 1 : 0;
    // and half way to the next: a channel aslant ran between two samples
    for (const s of [T.D[i], (T.D[i] + T.D[Math.min(i + 1, T.N - 1)]) / 2]) {
      sampleAt(T, s, o); if ([0, .5, 1].some(f => overHole(T, o.x + o.rx * (far(i) - O.by[i] * f), o.z + o.rz * (far(i) - O.by[i] * f)))) into[i] = 1;
    }
  }
  O.looks.forEach((look, n) => {
    const tex = roadTexture(look.lanes || T.route.lanes, true, null, look); tex.wrapS = THREE.ClampToEdgeWrapping; tex.wrapT = THREE.RepeatWrapping;
    tex.center.set(.5, .5); tex.rotation = Math.PI; // as those who ride it see it: its strip past the lanes' end lay along the median
    ribbon(far, near, i => ROAD_LIFT_M + O.up[i], new THREE.MeshLambertMaterial({ map: tex }), 9, null, i => own(i) && O.look[i] === n).name = 'road';
  });
  const strip = new THREE.MeshLambertMaterial({ vertexColors: true });
  const whole = i => own(i) && !street[i] && !street[i + 1];
  ribbon(near, edge, lift, strip, 1, null, whole, i => colours[Math.max(0, O.look[i])]).name = 'median';
  if (kerb) [near, edge].forEach(at => { ribbon(at, at, [ROAD_LIFT_M - .1, lift], kerb, 1, null, whole).name = 'kerbs'; });
  ribbon(near, edge, ROAD_LIFT_M - .01, new THREE.MeshLambertMaterial({ color: 0x3f4144 }), 1, null, i => own(i) && !!(street[i] || street[i + 1])).name = 'median';
  ribbon(i => far(i) - O.by[i], far, i => lift + O.up[i], sideMat, 1, null, i => own(i) && O.by[i] > 0 && !into[i] && !into[i + 1], verge).name = 'shoulders';
}

/* ---------------- What grows by the road and round it ---------------- */
// What a route's data may plant besides the web's own three kinds (js/world.js addTrees: "p" a poplar, "d" a broadleaf, "s" a
// spruce), at size 1: its crown metres across (half) and up, how high over the ground it begins, its trunk's height, its colour
const GROWS = {
  pine: { shape: 'pine', across: 3, up: 6, foot: 3.6, trunk: 6, c: '#5f6f38' }, // a Calabrian pine: light green, its trunk bare
  blackpine: { shape: 'pine', across: 3, up: 7.5, foot: 5, trunk: 8, c: '#34452f' }, // a mountain's black pine
  cypress: { shape: 'column', across: .95, up: 10, foot: .3, trunk: 1, c: '#2f3f2a' },
  elm: { shape: 'round', across: 3.6, up: 9.4, foot: 3.3, trunk: 5, c: '#4d6730' }, // a street's tall tree, its trunk bare to over a rider's head
  olive: { shape: 'round', across: 2.3, up: 3.2, foot: 1.2, trunk: 1.6, c: '#7f8a68' },
  citrus: { shape: 'round', across: 1.8, up: 2.7, foot: .4, trunk: .8, c: '#35501f' },
  palm: { shape: 'palm', across: 2.6, up: 2.4, foot: 6, trunk: 6.6, c: '#5c6f3a' },
  bush: { shape: 'shrub', across: 1.1, up: 1.2, foot: -.15, trunk: 0, c: '#5d6638' },
  vine: { shape: 'row', across: .45, up: 1.25, foot: 0, trunk: 0, c: '#5f7a30' }, // a piece of a vineyard's row, VINE_M long
  rock: { shape: 'rock', across: .8, up: 1, foot: -.3, trunk: 0, c: '#8b857a' },
  stone: { shape: 'stone', across: .8, up: .9, foot: -.4, trunk: 0, c: '#8b857a' }, // half out of the ground, in an earth bank's face too, where no rock lies
};
const VINE_M = 3;
// the crowns of all of them, the web's own three too (js/world.js addTrees), and how far out from its stem one's leaves come
// lower than h metres over its ground: an egg's widest half way up it, a spruce's at its foot -- as wide as the app draws
// them, up to a third wider than the web (desktop/page/trees.js WIDEST), and one that leans four fifths to its side
const CROWNS = { ...GROWS, p: { across: 1.7, up: 17, foot: 2.2 }, d: { across: 3.4, up: 6, foot: 2 }, s: { across: 2.6, up: 15, foot: 1.2 } };
const HEAD_ROOM_M = 3, CROWN_WIDEST = 1.3, CROWN_LEANS = 1.8; // over the asphalt no leaf hangs lower
function leavesTo(k, s, h) {
  const { across, up, foot } = CROWNS[k], u = (h / s - foot) / up;
  if (u <= 0) return 0;
  return across * s * (u >= .5 ? CROWN_LEANS : CROWN_WIDEST * (k === 's' ? 1 : 2 * Math.sqrt(u * (1 - u))));
}
const GROW_SHAPES = { // each a unit across either way from its middle, and one up from nought
  pine() { // three lumps, the widest above the middle
    const at = [[0, .62, 0, .8, .36], [.34, .34, .2, .62, .3], [-.36, .4, -.16, .6, .3]];
    return joined(at.map(([x, y, z, r, h]) => { const g = new THREE.IcosahedronGeometry(1, 0); g.scale(r, h, r); g.translate(x, y, z); return g; }));
  },
  column() { const g = new THREE.SphereGeometry(1, 6, 5); g.scale(1, .5, 1); g.translate(0, .5, 0); return g; },
  round() { const g = new THREE.IcosahedronGeometry(1, 0); g.scale(1, .55, 1); g.translate(0, .5, 0); return g; },
  shrub() { // two lumps lit as one soft heap, no underside: of a ball's flat faces a bush read as a boulder
    const P = [], N = [], ball = new THREE.IcosahedronGeometry(1, 0).attributes.position, n = new THREE.Vector3();
    for (const [x, y, z, r, h] of [[-.18, .42, .12, .82, .56], [.42, .34, -.24, .58, .42]]) for (let i = 0; i < ball.count; i += 3) {
      const face = [i, i + 1, i + 2].map(j => [ball.getX(j), ball.getY(j), ball.getZ(j)]); if (face[0][1] + face[1][1] + face[2][1] < -1.3) continue;
      face.forEach(([a, b, c]) => { const k = .84 + .32 * hash2(a * 3 + x, c * 5 + b); P.push(x + a * r * k, y + b * h * k, z + c * r * k); n.set(a, b + .45, c).normalize(); N.push(n.x, n.y, n.z); });
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); return g;
  },
  rock() { const g = new THREE.DodecahedronGeometry(1, 0); g.scale(1, .55, .8); g.translate(0, .45, 0); return g; },
  stone() { const g = new THREE.IcosahedronGeometry(1, 0); g.scale(1, .55, .8); g.translate(0, .45, 0); return g; }, // of 20 faces, not 36: a scree has thousands
  row() { const g = new THREE.BoxGeometry(2, 1, VINE_M / GROWS.vine.across); g.translate(0, .5, 0); return g; },
  palm() { // nine leaves arched out of the top, each two quads
    const P = [];
    for (let k = 0; k < 9; k++) {
      const a = k * 2 * Math.PI / 9 + (k % 2) * .2, c = Math.cos(a), s = Math.sin(a), w = .13, lift = k % 2 ? .75 : 1, q = (r, h, side) => [c * r - s * w * side, h, s * r + c * w * side];
      const A = [q(0, .55, 1), q(0, .55, -1)], B = [q(.55, lift, 1), q(.55, lift, -1)], D = q(1, .1 + .2 * (k % 2), 0);
      P.push(...A[0], ...B[0], ...A[1], ...A[1], ...B[0], ...B[1], ...B[0], ...D, ...B[1]);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.computeVertexNormals(); return g;
  },
};
function joined(parts) {
  const P = parts.flatMap(g => Array.from((g.index ? g.toNonIndexed() : g).attributes.position.array)), g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.computeVertexNormals(); return g;
}
// shapes of several colours as one mesh: [[geometry, colour], ...]
function wholeOf(parts) {
  const C = parts.flatMap(([g, c]) => { const k = new THREE.Color(c); return Array.from({ length: (g.index || g.attributes.position).count }, () => [k.r, k.g, k.b]).flat(); });
  const g = joined(parts.map(p => p[0])); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
  return new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true }));
}
// a building's block by its plan, a ring of [x, z], from y0 to y1; and a wall or a slab w thick from a to b, its foot at y0, its
// top at ya over a and at yb over b
const blockOf = (ring, y0, y1) => new THREE.ExtrudeGeometry(new THREE.Shape(ring.map(([x, z]) => new THREE.Vector2(x, -z))), { depth: y1 - y0, bevelEnabled: false }).rotateX(-Math.PI / 2).translate(0, y0, 0);
function slabOf([ax, az], [bx, bz], w, y0, ya, yb) {
  const L = Math.hypot(bx - ax, bz - az), side = new THREE.Shape([[0, y0], [L, y0], [L, yb], [0, ya]].map(([x, y]) => new THREE.Vector2(x, y)));
  return new THREE.ExtrudeGeometry(side, { depth: w, bevelEnabled: false }).translate(0, 0, -w / 2).rotateY(Math.atan2(az - bz, bx - ax)).translate(ax, 0, az);
}
// one further from the road than this is a single lump down to the ground, no trunk: a forest's tens of thousands
const FAR_TREE_M = 150;
function farShape(g) {
  const foot = Math.max(0, g.foot / g.up), s = new THREE.IcosahedronGeometry(1, 0);
  s.scale(1, .588 * (1 + foot), 1); s.translate(0, .5 - foot / 2, 0); return s; // its corners stand .85 of its radius up
}
// a palm's leaves are seen from both sides; every other shape is closed and drawn from without alone: with both, a third of a
// frame among the orchards went to the insides of crowns (2027-01-02)
const growMats = {}, growMat = k => { const side = GROWS[k].shape === 'palm' ? THREE.DoubleSide : THREE.FrontSide; return growMats[side] ||= new THREE.MeshLambertMaterial({ side }); };
const growShapes = {}; // each made once, for every cell and every world
const growShape = (k, far) => growShapes[far ? k + ' far' : k] ||= far ? farShape(GROWS[k]) : GROW_SHAPES[GROWS[k].shape]();
// the trees of these kinds in a list of { x, y, z, k, s, c: a colour of its own, rot }: a mesh a kind, and their trunks
function addGrown(grp, list) {
  const kinds = new Map(), M = new THREE.Matrix4(), P = new THREE.Vector3(), S = new THREE.Vector3(), Q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), c = new THREE.Color();
  const bare = t => t.far && GROWS[t.k].trunk; // a far tree, drawn without its trunk
  list.forEach(t => { if (GROWS[t.k]) { const k = t.k + (bare(t) ? ' far' : ''); (kinds.get(k) || kinds.set(k, []).get(k)).push(t); } });
  const place = (im, all, name) => { im.name = name; im.computeBoundingSphere(); grp.add(im); return im; };
  kinds.forEach(all => {
    const k = all[0].k, g = GROWS[k], far = !!bare(all[0]), im = new THREE.InstancedMesh(growShape(k, far), growMat(k), all.length);
    all.forEach((t, i) => {
      im.setMatrixAt(i, M.compose(P.set(t.x, t.y + g.foot * t.s, t.z), Q.setFromAxisAngle(up, t.rot ?? hash2(t.x, t.z) * 6.283), S.set(g.across * t.s, g.up * t.s, g.across * t.s)));
      im.setColorAt(i, c.set(t.c || g.c).multiplyScalar(.86 + .28 * hash2(t.z, t.x)));
    });
    Object.assign(place(im, all, 'grown').userData, { grows: k, far });
  });
  const stems = list.filter(t => GROWS[t.k] && GROWS[t.k].trunk && !t.far); if (!stems.length) return;
  const stem = new THREE.CylinderGeometry(.14, .22, 1, 5, 1, true); stem.translate(0, .5, 0);
  const im = new THREE.InstancedMesh(stem, new THREE.MeshLambertMaterial({ color: 0x6b5b4a }), stems.length);
  stems.forEach((t, i) => im.setMatrixAt(i, M.makeScale(t.s, GROWS[t.k].trunk * t.s, t.s).setPosition(t.x, t.y, t.z)));
  place(im, stems, 'stems').userData.small = true;
}
/* "plants": [{ from, to, side, grow: [[kind, how many to 100 m of a side, nearest and farthest metres off the road's edge, times
   its size, in a row, its colour], ...] }, ...]: what stands along a stretch of the road, on one side of it or (no side) on
   both -- of a dual road, the left past its other half; "median": true: on its median, so far off its middle. A road going on
   past where the route turns off it has "plants" of its own, from and to metres of it */
const MEDIAN_TREE_M = 1.6, MEDIAN_ROOM_M = .5; // no tree on a median narrower, nor nearer than that to either road
// a tree so near the asphalt on a median: its crown no wider than that, nor its leaves, as wide as the app draws them, half a metre over it
function medianSize(k, size, near, head) {
  const s = Math.min(size, near / CROWNS[k].across);
  return leavesTo(k, s, head) > near + .4 ? Math.min(s, (near + .4) / CROWNS[k].across / CROWN_LEANS) : s;
}
function roadPlants(T, route, tooClose, ground, trees, room) {
  const rr = rng(baseId(route).length * 977 + 4217), o = {}, ridden = medianOf(T);
  // the median's width at a sample: up to the dual road's other half, or up to the route's own way back where it rides both
  const median = i => { const O = otherOf(T); return O ? (O.w[i] ? O.gap[i] : 0) : !ridden || !ridden[i] ? 0 : room[0][i] < Infinity ? room[0][i] : 2 * shouldersOf(T)[0][i]; };
  // no leaves come through a wall, a hedge, a fence of boards or of sheets: a bush by one stands clear of it, on its own side
  // where there is room, else behind it (review, 2026-12-27)
  const solid = (route.edges || []).filter(e => e.side && e.from != null && (e.k === 'wall' || e.k === 'hedge' || e.k === 'fence' && (e.of === 'boards' || e.of === 'sheet')))
    .map(e => ({ side: e.side, from: routeAt(T, e.from), to: routeAt(T, e.to), off: e.off || 0, by: e.k === 'fence' ? 0 : (e.thick || (e.k === 'hedge' ? 1 : .3)) / 2 }));
  const clearOf = (s, side, off, leaves) => {
    const f = solid.find(f => f.side === side && s > f.from - leaves && s < f.to + leaves && Math.abs(off - f.off) < leaves + f.by);
    if (!f || !leaves) return off;
    const reach = leaves + f.by; return off < f.off && f.off > 2 * reach ? f.off - reach : f.off + reach;
  };
  (route.plants || []).forEach(p => {
    const s0 = routeAt(T, p.from), s1 = routeAt(T, p.to);
    const O = otherOf(T);
    for (const side of p.median ? [-1] : p.side ? [p.side] : [-1, 1]) for (const [k, n, near, far, size = 1, row, c] of p.grow) {
      const want = Math.max(1, Math.round((s1 - s0) / 100 * n));
      for (let i = 0; i < want; i++) {
        const s = s0 + (s1 - s0) * (row ? (i + .5) / want : rr()); sampleAt(T, s, o);
        const half = halfAt(T, s) + (p.median ? 0 : laybyAt(T, s, side)), j = side < 0 ? sampleOf(T, s) : -1, gap = p.median ? median(j) : 0, out = p.median ? gap / 2 : j < 0 || !O ? 0 : otherOut(T, j);
        const stands = Math.min(near + rr() * (far - near), p.median ? gap / 2 - MEDIAN_ROOM_M : Infinity), any = size * (row ? .92 + rr() * .16 : .75 + rr() * .5);
        const reach = !p.median && GROWS[k] && !GROWS[k].trunk ? GROWS[k].across * any : 0; // a bush's leaves end where the asphalt does, however near its middle may stand
        const off = (half + out + clearOf(s, side, Math.max(stands, reach), reach)) * side, x = o.x + o.rx * off, z = o.z + o.rz * off;
        if (p.median ? gap < MEDIAN_TREE_M || onRoadOf(T, x, z) || overHole(T, x, z) : tooClose(x, z, half + Math.max(Math.min(near, 3), reach) - .4)) continue;
        const y = ground(x, z) - ROOT_M;
        trees.push({ x, z, y, k, s: p.median ? medianSize(k, any, gap / 2 - stands, HEAD_ROOM_M + o.y - y) : any, c, far: stands > FAR_TREE_M });
      }
    }
  });
  for (const l of T.onwardLines) for (const p of l.r.plants || []) for (const [k, n, near, far, size = 1, row, c] of p.grow) {
    const want = Math.round((p.to - p.from) / 100 * n);
    for (let i = 0; i < want; i++) {
      const [{ x, z }] = alongRoadOn(l, p.side, near + rr() * (far - near), 1, p.from + (p.to - p.from) * (row ? (i + .5) / want : rr()));
      if (!tooClose(x, z, 0) && inRoad(T, x, z) < -Math.min(near, 3)) trees.push({ x, z, y: ground(x, z) - ROOT_M, k, s: size * (.75 + rr() * .5), c });
    }
  }
}
// A tree set down on the road's shoulder -- by its place in the data a metre or two off, or by a stretch's nearest metres
// where the shoulder is wider -- moved out to its far edge and up to a metre on; of a dual road, off either half's. And
// one whose leaves would hang low over the asphalt, its stem down a slope beside it, out until they do not: two crowns
// stood in the rider's own lane on Shirokaya Shchel (review, 2026-12-26). One that comes to a house or a street is left
// out, and one whose leaves hang low over any other stretch near it, a serpentine's next leg above it or below
function offShoulders(T, trees, ground, noTree) {
  const O = otherOf(T), sides = shouldersOf(T), ridden = medianOf(T);
  // the road's side at sample i a tree stands on, d off its middle: its asphalt's edge as drawn, on a road ridden again
  // as the first way drew it, and its shoulder; null on a median
  const sideOf = (t, i, d) => {
    const k = (t.x - T.X[i]) * -T.TZ[i] + (t.z - T.Z[i]) * T.TX[i] >= 0 ? 1 : 0;
    if (!k && ridden && ridden[i]) return null;
    if (k || !O || !(O.w[i] > 0)) { const { lo, hi } = roadSpan(T, T.D[i]); return { edge: k ? hi : -lo, by: sides[k][i] }; }
    return d < edgeOn(T, 0, i) + O.gap[i] ? null : { edge: wholeEdge(T, 0, i), by: O.by[i] };
  };
  const clear = (t, i, edge) => edge + leavesTo(t.k, t.s, HEAD_ROOM_M + T.Y[i] - t.y); // so far off, none hangs low there
  const hangs = t => nearSamples(T, t.x, t.z).some(i => {
    const d = Math.hypot(T.X[i] - t.x, T.Z[i] - t.z), at = sideOf(t, i, d); return at && d < clear(t, i, at.edge) - .3;
  });
  const gone = new Set(trees.filter(t => {
    if (GROWS[t.k] && !GROWS[t.k].trunk) return false;
    const n = routeNearest(T, t.x, t.z), i = sampleOf(T, n.s), at = n.d && sideOf(t, i, n.d); let d = n.d, moved = false;
    const out = to => {
      const x = T.X[i] + (t.x - T.X[i]) * to / d, z = T.Z[i] + (t.z - T.Z[i]) * to / d;
      t.y += ground(x, z) - ground(t.x, t.z); t.x = x; t.z = z; d = to; moved = true;
    };
    if (!at) { // on a dual road's median: off both its roads, in the middle of one too narrow for that
      const gap = n.d && O && O.w[i] ? O.gap[i] : 0, room = Math.min(gap / 2, MEDIAN_ROOM_M), to = clamp(d, edgeOn(T, 0, i) + room, edgeOn(T, 0, i) + gap - room);
      if (gap && to !== d) out(to);
      return false;
    }
    if (d < at.edge + at.by + .3) out(at.edge + at.by + .3 + hash2(t.x, t.z));
    // the farther down the slope, the wider its leaves hang at that height: asked again where it came to
    for (let again = 3; again-- && d < clear(t, i, at.edge);) out(clear(t, i, at.edge));
    return (moved && noTree(t.x, t.z, 0)) || (d < 2 * ROUTE_CELL && hangs(t));
  }));
  for (let j = trees.length; j--;) if (gone.has(trees[j])) trees.splice(j, 1);
}
/* "groves": [{ k, pts, rows, each, way, c, s, ground, wild }, ...]: an orchard or a vineyard planted in rows: its ring, metres between its rows and
   between two trees of one, its rows' bearing; "wild": true: a wood or a scrub, as thick and in no rows; "lone": [[lat, lon, kind, size, colour], ...]: trees and rocks standing alone where
   they do, by a sight and on its paving too: a sight's own room kept 22 of Medeu's by the rink undrawn (2026-12-28); on a
   street, in a house or in the water none. ground: its ground's colour (js/land.js groundPatches). Behind its first rows one tree stands for four,
   farther off for nine (GROVE_DEEP: from how many metres off the road, which row and which tree in it), GROVE_DEEP_SIZE times as big:
   a plain of orchards has a hundred thousand. A route of GROVES_FEW or fewer has every tree of them */
const GROVE_REACH_M = 700, GROVE_MOST = 900, GROVE_DEEP = [[100, 3], [30, 2], [0, 1]], GROVE_DEEP_SIZE = 1.5, GROVES_FEW = 20;
function plantGroves(T, route, tooClose, barred, ground, trees) {
  const few = (route.groves || []).length <= GROVES_FEW;
  (route.lone || []).forEach(([lat, lon, k, s = 1, c]) => {
    const q = proj(lat, lon, T.origin); if (inRoad(T, q.x, q.z) < -.5 && !barred(q.x, q.z)) trees.push({ x: q.x, z: q.z, y: ground(q.x, q.z) - ROOT_M, k, s, c });
  });
  (route.groves || []).forEach(v => {
    const ring = v.pts.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), a = (v.way || 0) * Math.PI / 180, ux = Math.sin(a), uz = -Math.cos(a);
    const along = ring.map(p => p[0] * ux + p[1] * uz), across = ring.map(p => p[0] * -uz + p[1] * ux), rows = v.rows || 6, each = v.k === 'vine' ? VINE_M : v.each || 6, at = [];
    for (let r = Math.min(...across) + rows / 2, i = 0; r < Math.max(...across); r += rows, i++) for (let s = Math.min(...along) + each / 2, j = 0; s < Math.max(...along); s += each, j++) {
      const x = s * ux - r * uz, z = s * uz + r * ux; if (!insideRing(ring, x, z)) continue;
      const d = routeGap(T, x, z), n = few || v.k === 'vine' ? 1 : GROVE_DEEP.find(([m]) => d >= m)[1]; if (d >= GROVE_REACH_M || i % n || j % n) continue;
      // a wood's out of its row by up to half of the way to the next one standing
      const off = v.wild ? each * n * (hash2(s, r) - .5) : 0, aside = v.wild ? rows * n * (hash2(r, s) - .5) : 0;
      at.push([d, x + off * ux - aside * uz, z + off * uz + aside * ux, n > 1 ? GROVE_DEEP_SIZE : 1]);
    }
    at.sort((p, q) => p[0] - q[0]).slice(0, GROVE_MOST).forEach(([d, x, z, big]) => {
      if (!tooClose(x, z, T.route.width / 2 + 3)) trees.push({ x, z, y: ground(x, z) - (v.k === 'vine' ? .1 : ROOT_M), k: v.k, s: (v.s || 1) * big * (.88 + .24 * hash2(x, z)), c: v.c, rot: v.k === 'vine' ? Math.atan2(ux, uz) : undefined, far: d > FAR_TREE_M });
    });
  });
}

// a boulder lies on no bank steeper than this, a metre up to a metre along: on one, it hung on the wall by Ushkonyr's road
// like a ball on a string (2026-12-26)
const ROCK_LIES = 1;
const lies = (t, ground) => t.k !== 'rock' || Math.hypot(ground(t.x + 1, t.z) - ground(t.x - 1, t.z), ground(t.x, t.z + 1) - ground(t.x, t.z - 1)) < 2 * ROCK_LIES;

/* ---------------- A long route's scenery in cells ---------------- */
// A route of 87 km has its trees in cells CELL_M across, each drawn only while it is in view and within CELL_SEEN_M of the
// camera: all of them in one mesh were drawn wherever the rider looked. What has no trunk -- a bush, a vine, a rock -- is lost to
// the eye sooner, LOW_SEEN_M off, and whatever preset draws it ("wide", the desktop app's) so are a trunk and what is small on a
// village's houses (js/homes.js): from there on a tree is one lump, as those far from the road are; and an orchard's, lower than
// LOW_TREE_M, is not seen past LOW_TREE_SEEN_M
const CELL_M = 1500, CELL_SEEN_M = 4500, LOW_SEEN_M = 900, LOW_TREE_M = 5, LOW_TREE_SEEN_M = 1500, CELL_EVERY_MS = 500;
function inCells(grp, list, add) {
  const cells = new Map();
  list.forEach(t => { const k = Math.floor(t.x / CELL_M) + ',' + Math.floor(t.z / CELL_M); (cells.get(k) || cells.set(k, []).get(k)).push(t); });
  cells.forEach((all, k) => {
    const [i, j] = k.split(',').map(Number), cell = new THREE.Group(); cell.name = 'cell'; cell.userData.at = [(i + .5) * CELL_M, (j + .5) * CELL_M];
    add(cell, all); grp.add(cell);
    cell.traverse(o => { if (o.isInstancedMesh) { o.frustumCulled = true; o.computeBoundingSphere(); } });
  });
}
let cellsSeen = 0;
function showCells(now) {
  if (!scenery || now - cellsSeen < CELL_EVERY_MS) return;
  cellsSeen = now;
  const wide = appHooks.wide || 1, p = camera.position;
  scenery.children.forEach(o => {
    if (o.name !== 'cell') return;
    const d = Math.hypot(o.userData.at[0] - p.x, o.userData.at[1] - p.z) - CELL_M * .7;
    o.visible = d < CELL_SEEN_M * wide;
    if (o.visible) o.children.forEach(m => {
      const g = GROWS[m.userData.grows], near = d < LOW_SEEN_M;
      if (!g) { if (m.userData.small) m.visible = near; return; }
      if (!g.trunk) m.visible = d < LOW_SEEN_M * wide;
      else { m.geometry = growShape(m.userData.grows, m.userData.far || !near); m.visible = g.foot + g.up > LOW_TREE_M || d < LOW_TREE_SEEN_M; }
    });
  });
}
