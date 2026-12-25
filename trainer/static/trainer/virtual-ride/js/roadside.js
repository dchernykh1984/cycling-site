'use strict';
/* ---------------- What runs along a route's road by its data: its marks, rails, walls and fences, and what grows there ---------------- */
// A route says these by stretches of its own points (js/maps.js): a place on it is a point's number, 12.5 half way from its
// 13th point to the next, on the first pass of a road ridden out and back. All of it is drawn once, for both ways.
const routeAt = (T, i) => { const k = Math.min(Math.floor(i), T.ptS.length - 1), a = T.ptS[k], b = k + 1 < T.ptS.length ? T.ptS[k + 1] : T.L; return a + (b - a) * (i - k); };

/* "marks": [[from, { lanes, oneway, edge, centre }], ...]: how the road is marked from each place on. lanes and oneway are the
   route's own where it says neither; edge: its edge lines' colour, null for none; centre: "dash", "line", "double", null for
   none; road: its asphalt's colour, an old road's paler than a new one's */
const MARK_WHITE = '#e9e9e2';
// each kind of marking on the route once: its texture and which samples it is on
function markedRoad(T, route) {
  const from = route.marks.map(([i]) => routeAt(T, i)), kinds = new Map(), of = new Uint8Array(T.N);
  route.marks.forEach(([, m]) => { const key = JSON.stringify(m); if (!kinds.has(key)) kinds.set(key, { n: kinds.size, m }); });
  // the way back over a road ridden out is marked as its first pass is: that one is drawn
  for (let i = 0, k = 0; i < T.N; i++) { while (k + 1 < from.length && T.D[i] >= from[k + 1]) k++; of[i] = kinds.get(JSON.stringify(route.marks[k][1])).n; }
  return [...kinds.values()].map(({ n, m }) => {
    const tex = roadTexture(m.lanes || route.lanes, m.oneway ?? route.oneway, null, m); tex.wrapS = THREE.ClampToEdgeWrapping; tex.wrapT = THREE.RepeatWrapping;
    return { mat: new THREE.MeshLambertMaterial({ map: tex }), on: i => of[clamp(i, 0, T.N - 1)] === n };
  });
}

/* "edges": [{ k, side, from, to, off, ... }, ...]: what runs along the road, side 1 on its right and -1 on its left, off metres
   past its asphalt's edge -- or, with pts ([[lat, lon], ...]) in place of side, from and to, along a line of its own:
     rail    a guardrail on posts: c its colour, or two it is painted by turns; post its posts' (grey)
     cut     the face of a slope cut away for the road, h metres high, uneven: c the rock's colour, top the ground's on it
     blocks  concrete blocks end to end: c its colour, or two, a block's middle and its ends
     wall    h metres high, thick (.3): c
     fence   h metres high: c, colours it changes between; of: "sheet" of ribbed steel, "mesh", "bars", "boards"
     hedge   h metres high: c
     pipe    a pipe d thick at h metres on posts: c
     posts   h metres high, every so many metres: c; arm: a street lamp's arm so many metres long toward the road at
             its top, and the lamp's head (it gives no light: a lit road's lamps are the route's "lit", js/maps.js)
     chevrons a sharp bend's boards, end to end on low posts: c, their arrows' colour and the ground's
     path    a path w metres wide behind a kerb: c its asphalt's colour */
const EDGE_STEP_M = 2, BLOCK_M = 3;
const EDGES = { rail: edgeRail, cut: edgeCut, blocks: edgeBlocks, wall: edgeWall, fence: edgeFence, hedge: edgeWall, pipe: edgePipe, posts: edgePosts, chevrons: edgeChevrons, path: edgePath };
// The line an edge runs along: runs of { x, z, y, s, rx, rz } every EDGE_STEP_M, broken where a road meets the route there and
// where the line would come nearer another stretch of the road than its own, inside a hairpin
function edgeRuns(T, e, ground, onRoad, step = EDGE_STEP_M) {
  if (e.pts) return [lineRun(T, e.pts, ground, step)];
  const s0 = routeAt(T, e.from), s1 = routeAt(T, e.to), n = Math.max(1, Math.round((s1 - s0) / step)), runs = [], o = {}; let run = null;
  for (let k = 0; k <= n; k++) {
    const s = s0 + (s1 - s0) * k / n; sampleAt(T, s, o);
    const off = (halfAt(T, s) + e.off) * e.side, x = o.x + o.rx * off, z = o.z + o.rz * off;
    if (onRoad(x, z) || routeGap(T, x, z) < Math.abs(off) - 1) { run = null; continue; }
    // on the shoulder it stands at the road's level, past it on the ground
    const p = { x, z, y: e.off <= shoulderAt(T, s, e.side) + .2 ? o.y : ground(x, z), s, rx: o.rx * e.side, rz: o.rz * e.side };
    if (!run) runs.push(run = []); run.push(p);
  }
  return runs.filter(r => r.length > 1);
}
function lineRun(T, pts, ground, step) {
  const q = pts.map(p => proj(p[0], p[1], T.origin)), run = []; let s = 0, want = 0;
  for (let i = 0; i + 1 < q.length; i++) {
    const dx = q[i + 1].x - q[i].x, dz = q[i + 1].z - q[i].z, L = Math.hypot(dx, dz); if (L < .01) continue;
    for (; want <= s + L; want += step) { const x = q[i].x + dx * (want - s) / L, z = q[i].z + dz * (want - s) / L; run.push({ x, z, y: ground(x, z), s: want, rx: -dz / L, rz: dx / L }); }
    s += L;
  }
  return run;
}
// shapes of one material gathered into one mesh: points with their colours and their places on the material's picture
function edgeBin(bins, name, make) {
  if (!bins.has(name)) bins.set(name, { make, P: [], C: [], U: [], I: [] });
  return bins.get(name);
}
// a band along a run: prof its section, [[metres out from the road, metres up], ...], its colour c (a colour or a point's
// own), u metres along and v across it in the picture's measure
function edgeBand(bin, run, prof, c, u = 1, v = 1) {
  const n = prof.length; let first = bin.P.length / 3;
  run.forEach((p, i) => {
    const col = typeof c === 'function' ? c(p, i) : c; let w = 0;
    prof.forEach(([a, h], j) => {
      if (j) w += Math.hypot(a - prof[j - 1][0], h - prof[j - 1][1]);
      bin.P.push(p.x + p.rx * a, p.y + h, p.z + p.rz * a); bin.C.push(col.r, col.g, col.b); bin.U.push(p.s / u, w / v);
    });
    if (i) for (let j = 0; j + 1 < n; j++) { const b = first + i * n + j, a = b - n; bin.I.push(a, b, a + 1, a + 1, b, b + 1); }
  });
}
const edgeMat = (map, more) => new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, map: map || null, ...more });
const greys = (w, h, draw) => { const t = canvasTex(w, h, draw); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; };
// a sheet's ribs, a mesh's wires, railings' bars, boards laid along: in greys, tinted by the points' colours
const FENCES = {
  sheet: () => edgeMat(greys(64, 8, (g, w, h) => { for (let x = 0; x < w; x++) { const v = 205 + 45 * Math.sin(x / w * 2 * Math.PI) | 0; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(x, 0, 1, h); } })),
  mesh: () => edgeMat(greys(64, 64, (g, w, h) => { g.clearRect(0, 0, w, h); g.fillStyle = '#fff'; for (let x = 0; x < w; x += 16) g.fillRect(x, 0, 2, h); g.fillRect(0, 0, w, 3); g.fillRect(0, h / 2, w, 2); }), { alphaTest: .3 }),
  bars: () => edgeMat(greys(64, 64, (g, w, h) => { g.clearRect(0, 0, w, h); g.fillStyle = '#fff'; for (let x = 0; x < w; x += 16) g.fillRect(x, 0, 4, h); g.fillRect(0, 4, w, 4); g.fillRect(0, h - 10, w, 4); }), { alphaTest: .3 }),
  boards: () => edgeMat(greys(8, 64, (g, w, h) => { for (let k = 0; k < 8; k++) { const v = 215 + (k * 53 % 5) * 9; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(0, k * h / 8, w, h / 8 - 1); g.fillStyle = '#777'; g.fillRect(0, (k + 1) * h / 8 - 1, w, 1); } })),
};
// how wide a picture of each lies along the fence, and up it
const FENCE_TILE = { sheet: [.24, 1], mesh: [.8, 1], bars: [.5, 1], boards: [2, 1] };
function edgeFence(bins, T, e, runs) {
  const of = e.of || 'sheet', bin = edgeBin(bins, 'fence ' + of, FENCES[of]), h = e.h || 2, colours = [].concat(e.c).map(c => new THREE.Color(c));
  // each owner's piece of it, 14 to 34 m long, in one of its colours
  const piece = s => { let a = 0, k = 0; while (a <= s) a += 14 + 20 * hash2(++k, colours.length); return colours[Math.floor(hash2(k, 7) * colours.length)]; };
  const own = colours.length > 1 ? new Map() : null;
  runs.forEach(run => {
    const tile = FENCE_TILE[of], c = own ? p => { const k = Math.round(p.s); if (!own.has(k)) own.set(k, piece(p.s)); return own.get(k); } : colours[0];
    edgeBand(bin, run, [[0, -.3], [0, h]], c, tile[0], h + .3);
    if (of === 'mesh' || of === 'bars') bin.posts = (bin.posts || []).concat(run.filter((_, i) => i % 2 === 0).map(p => ({ ...p, h: h + .05, w: .07, c: colours[0] })));
  });
}
function edgeWall(bins, T, e, runs) {
  const hedge = e.k === 'hedge', thick = (e.thick || (hedge ? 1 : .3)) / 2, h = e.h || 1, colour = new THREE.Color(e.c), c = new THREE.Color();
  // a hedge's top is uneven, a wall's level; either a little lighter and darker along it
  const bin = edgeBin(bins, hedge ? 'hedge' : 'wall', () => edgeMat(null, { flatShading: !hedge })); // a wall's top meets its face at an edge
  const uneven = p => c.copy(colour).multiplyScalar(.9 + .2 * vnoise(p.x * .35, p.z * .35));
  runs.forEach(run => {
    const line = hedge ? run.map(p => ({ ...p, y: p.y + .18 * (vnoise(p.x * .7, p.z * .7) - .5) })) : run;
    edgeBand(bin, line, [[-thick, -.6], [-thick, h], [thick, h], [thick, -.6]], uneven);
  });
}
function edgePipe(bins, T, e, runs) {
  const bin = edgeBin(bins, 'pipe', () => edgeMat()), c = new THREE.Color(e.c), R = (e.d || .1) / 2, h = e.h || 2.2;
  runs.forEach(run => {
    edgeBand(bin, run, [0, 1, 2, 3, 4, 5, 6].map(k => [R * Math.cos(k * Math.PI / 3), h + R * Math.sin(k * Math.PI / 3)]), c);
    bin.posts = (bin.posts || []).concat(run.filter((_, i) => i % 3 === 0).map(p => ({ ...p, h, w: .08, c })));
  });
}
function edgePosts(bins, T, e, runs) {
  const bin = edgeBin(bins, 'posts', () => edgeMat()), c = new THREE.Color(e.c); // every: the runs' own step (addEdges)
  bin.posts = (bin.posts || []).concat(runs.flatMap(run => run.map(p => ({ ...p, h: e.h || .8, w: e.w || .14, c }))));
  if (!e.arm) return;
  // flat and upright across the road, as one riding along it sees them
  const across = (p, thick, prof, colour) => edgeBand(bin, [p, { ...p, y: p.y - thick }], prof, colour), head = new THREE.Color(0x6f7679);
  runs.flat().forEach(p => { across(p, .09, [[0, e.h - .3], [-e.arm, e.h + .1]], c); across(p, .16, [[-e.arm, e.h + .16], [-e.arm - .6, e.h + .26]], head); });
}
function edgeChevrons(bins, T, e, runs) {
  const c = [].concat(e.c || ['#c3323b', '#f1f1ec']), bin = edgeBin(bins, 'chevrons ' + c.join(), () => edgeMat(greys(64, 64, (g, w, h) => {
    g.fillStyle = c[1]; g.fillRect(0, 0, w, h); g.fillStyle = c[0]; g.beginPath();
    [[.1, 0], [.5, 0], [.9, .5], [.5, 1], [.1, 1], [.5, .5]].forEach(([x, y]) => g.lineTo(x * w, y * h)); g.fill();
  }))), white = new THREE.Color(1, 1, 1), grey = new THREE.Color(0x8d9296);
  runs.forEach(run => {
    edgeBand(bin, run, [[0, .55], [0, 1.05]], white, .6, .5);
    bin.posts = (bin.posts || []).concat(run.map(p => ({ ...p, h: 1, w: .07, c: grey, out: .06 })));
  });
}
// the rails and their posts named as a mountain road's are (js/world.js addRails): the desktop app shades both (rails.js)
function edgeRail(bins, T, e, runs) {
  const c = [].concat(e.c || '#b9bec2'), bin = edgeBin(bins, 'rails ' + c.join(), () => edgeMat(greys(256, 32, (g, w, h) => {
    g.fillStyle = c[0]; g.fillRect(0, 0, w, h); if (c[1]) { g.fillStyle = c[1]; g.fillRect(w / 2, 0, w / 2, h); }
  }))), white = new THREE.Color(1, 1, 1), grey = new THREE.Color(e.post || 0x8d9296);
  bin.name = 'rails'; bin.rail = c;
  runs.forEach(run => {
    edgeBand(bin, run, [[0, .46], [0, .78]], white, 2, .32);
    bin.posts = (bin.posts || []).concat(run.filter((_, i) => i % 2 === 0).map(p => ({ ...p, h: .72, w: .12, c: grey, out: .08 })));
  });
}
// a face of broken rock: its foot under the shoulder, stepping back as it climbs, each corner pushed in and out by the
// place it stands at; its crest uneven, down to the ground at the cutting's ends -- cut off there, its hollow back showed
// as a black flap --, and from it the ground back down behind it
function edgeCut(bins, T, e, runs) {
  const bin = edgeBin(bins, 'cut', () => edgeMat()), rock = new THREE.Color(e.c || '#8b857a'), grass = new THREE.Color(e.top || (T.route.land ? '#6f7748' : '#7c8a58')), c = new THREE.Color(), rows = [0, .12, .3, .5, .72, .9, 1];
  runs.forEach(run => {
    const first = bin.P.length / 3, n = rows.length + 2, len = run[run.length - 1].s - run[0].s;
    run.forEach((p, i) => {
      const end = Math.min(1, Math.min(p.s - run[0].s, run[run.length - 1].s - p.s) / Math.min(18, len / 2 || 1)), H = e.h * smooth(end) * (.72 + .56 * vnoise(p.x * .06, p.z * .06));
      const put = (a, y, col) => { const x = p.x + p.rx * a, z = p.z + p.rz * a; bin.P.push(x, y, z); bin.C.push(col.r, col.g, col.b); bin.U.push(p.s / 2, (y - p.y) / 2); return [x, z]; };
      rows.forEach((v, j) => {
        const out = H * v * .42 + (j ? (vnoise(p.x * .5 + j * 5.3, p.z * .5 - j * 3.1) - .5) * Math.min(2.2, H * .3) : 0);
        put(out, p.y - .5 + (H + .5) * v, c.copy(rock).multiplyScalar(.72 + .5 * vnoise(p.x * .8 + j * 2.7, p.z * .8 + j * 1.9)).lerp(grass, v > .85 ? .55 : 0));
      });
      const crest = H * .42 + 1.2; put(crest, p.y + H + .15 * Math.min(1, H), c.copy(grass));
      const far = crest + H * 1.3, x = p.x + p.rx * far, z = p.z + p.rz * far; put(far, e.floor(x, z) - .4, c.copy(grass));
      if (i) for (let j = 0; j + 1 < n; j++) { const b = first + i * n + j, a = b - n; bin.I.push(a, b, a + 1, a + 1, b, b + 1); }
    });
  });
}
function edgePath(bins, T, e, runs) {
  const w = e.w || 3, bin = edgeBin(bins, 'path', () => edgeMat()), kerb = new THREE.Color(0xb4b2ab), asphalt = new THREE.Color(e.c || 0x55585c), line = new THREE.Color(MARK_WHITE), c = new THREE.Color();
  runs.forEach(run => {
    edgeBand(bin, run, [[-.15, -.25], [-.15, .13], [0, .13]], kerb);
    edgeBand(bin, run, [[0, .1], [w, .1]], p => c.copy(asphalt).multiplyScalar(.95 + .1 * vnoise(p.x * .2, p.z * .2)));
    if (e.line) edgeBand(bin, run, [[w - e.line - .06, .112], [w - e.line + .06, .112]], line);
    edgeBand(bin, run, [[w, .1], [w + 1.2, -.9]], new THREE.Color(0x8b8574));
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
function addEdges(grp, T, edges, ground, onRoad) {
  const bins = new Map(), M = new THREE.Matrix4(), box = new THREE.BoxGeometry(1, 1, 1); box.translate(0, .5, 0);
  edges.forEach(e => EDGES[e.k](bins, T, e.k === 'cut' ? { ...e, floor: ground } : e, edgeRuns(T, e, ground, onRoad, e.k === 'blocks' ? BLOCK_M : e.every)));
  bins.forEach((b, name) => {
    if (b.I.length) {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(b.P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(b.C, 3));
      g.setAttribute('uv', new THREE.Float32BufferAttribute(b.U, 2)); g.setIndex(b.I); g.computeVertexNormals();
      const m = new THREE.Mesh(g, b.make()); m.name = b.name || name.split(' ')[0]; if (b.rail) m.userData.rail = b.rail; grp.add(m);
    }
    if (b.posts) {
      const im = new THREE.InstancedMesh(box, new THREE.MeshLambertMaterial(), b.posts.length);
      b.posts.forEach((p, i) => { const a = p.out || 0; im.setMatrixAt(i, M.makeScale(p.w, p.h + .4, p.w).setPosition(p.x + p.rx * a, p.y - .4, p.z + p.rz * a)); im.setColorAt(i, p.c); });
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
// the land's bench goes on under both (js/land.js), and grass grows from there (desktop/page/grass.js)
function besideRoad(T) {
  const paths = (T.route.edges || []).filter(e => e.k === 'path'), out = shouldersOf(T).map(a => a.slice());
  paths.forEach(e => {
    const s0 = routeAt(T, e.from) - 8, s1 = routeAt(T, e.to) + 8;
    for (let i = 0; i < T.N; i++) if (T.D[i] >= s0 && T.D[i] <= s1 && !T.again[i]) { const k = e.side > 0 ? 1 : 0; out[k][i] = Math.max(out[k][i], e.off + (e.w || 3)); }
  });
  return paths.length ? bothWays(T, out) : out;
}
// what a list says of the first pass of a road, on the way back over it too, its sides changed round
function bothWays(T, out) {
  for (let i = 0; i < T.N; i++) {
    if (!T.again[i]) continue;
    const j = firstPassAt(T, T.X[i], T.Z[i]), along = T.TX[i] * T.TX[j] + T.TZ[i] * T.TZ[j] > 0;
    [0, 1].forEach(k => { out[k][i] = out[along ? k : 1 - k][j]; });
  }
  return out;
}
/* "sides": [[from, left, right], ...]: how wide the road's shoulders are from each place on, metres, SHOULDER_MOST_M at most,
   easing from one width to the next over SHOULDER_EASE_M */
const SHOULDER_MOST_M = 8, SHOULDER_EASE_M = 8;
const shoulderAt = (T, s, side) => (T.route.sides ? shouldersOf(T)[side > 0 ? 1 : 0][sampleOf(T, s)] : 2.5);
function shouldersOf(T) {
  if (T.shoulders) return T.shoulders;
  const route = T.route; if (!route.sides) return T.shoulders = [new Float32Array(T.N).fill(2.5), new Float32Array(T.N).fill(2.5)];
  const from = route.sides.map(([i]) => routeAt(T, i)), out = [new Float32Array(T.N), new Float32Array(T.N)];
  for (let i = 0, k = 0; i < T.N; i++) {
    while (k + 1 < from.length && T.D[i] >= from[k + 1]) k++;
    const f = k ? Math.min(1, (T.D[i] - from[k]) / SHOULDER_EASE_M) : 1;
    [0, 1].forEach(j => { out[j][i] = Math.min(SHOULDER_MOST_M, f < 1 ? route.sides[k - 1][j + 1] * (1 - f) + route.sides[k][j + 1] * f : route.sides[k][j + 1]); });
  }
  return T.shoulders = bothWays(T, out);
}

/* ---------------- What grows by the road and round it ---------------- */
// What a route's data may plant besides the web's own three kinds (js/world.js addTrees: "p" a poplar, "d" a broadleaf, "s" a
// spruce), at size 1: its crown metres across (half) and up, how high over the ground it begins, its trunk's height, its colour
const GROWS = {
  pine: { shape: 'pine', across: 3, up: 6, foot: 3.6, trunk: 6, c: '#5f6f38' }, // a Calabrian pine: light green, its trunk bare
  blackpine: { shape: 'pine', across: 3, up: 7.5, foot: 5, trunk: 8, c: '#34452f' }, // a mountain's black pine
  cypress: { shape: 'column', across: .95, up: 10, foot: .3, trunk: 1, c: '#2f3f2a' },
  olive: { shape: 'round', across: 2.3, up: 3.2, foot: 1.2, trunk: 1.6, c: '#7f8a68' },
  citrus: { shape: 'round', across: 1.8, up: 2.7, foot: .4, trunk: .8, c: '#35501f' },
  palm: { shape: 'palm', across: 2.6, up: 2.4, foot: 6, trunk: 6.6, c: '#5c6f3a' },
  bush: { shape: 'round', across: 1.1, up: 1.2, foot: -.15, trunk: 0, c: '#5d6638' },
  vine: { shape: 'row', across: .45, up: 1.25, foot: 0, trunk: 0, c: '#5f7a30' }, // a piece of a vineyard's row, VINE_M long
  rock: { shape: 'rock', across: .8, up: 1, foot: -.3, trunk: 0, c: '#8b857a' },
};
const VINE_M = 3;
const GROW_SHAPES = { // each a unit across either way from its middle, and one up from nought
  pine() { // three lumps, the widest above the middle
    const at = [[0, .62, 0, .8, .36], [.34, .34, .2, .62, .3], [-.36, .4, -.16, .6, .3]];
    return joined(at.map(([x, y, z, r, h]) => { const g = new THREE.IcosahedronGeometry(1, 0); g.scale(r, h, r); g.translate(x, y, z); return g; }));
  },
  column() { const g = new THREE.SphereGeometry(1, 6, 5); g.scale(1, .5, 1); g.translate(0, .5, 0); return g; },
  round() { const g = new THREE.IcosahedronGeometry(1, 0); g.scale(1, .55, 1); g.translate(0, .5, 0); return g; },
  rock() { const g = new THREE.DodecahedronGeometry(1, 0); g.scale(1, .55, .8); g.translate(0, .45, 0); return g; },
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
// one further from the road than this is a single lump down to the ground, no trunk: a forest's tens of thousands
const FAR_TREE_M = 150;
function farShape(g) {
  const foot = Math.max(0, g.foot / g.up), s = new THREE.IcosahedronGeometry(1, 0);
  s.scale(1, .588 * (1 + foot), 1); s.translate(0, .5 - foot / 2, 0); return s; // its corners stand .85 of its radius up
}
let growMat = null;
// the trees of these kinds in a list of { x, y, z, k, s, c: a colour of its own, rot }: a mesh a kind, and their trunks
function addGrown(grp, list) {
  const kinds = new Map(), M = new THREE.Matrix4(), P = new THREE.Vector3(), S = new THREE.Vector3(), Q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), c = new THREE.Color();
  const bare = t => t.far && GROWS[t.k].trunk; // a far tree, drawn without its trunk
  list.forEach(t => { if (GROWS[t.k]) { const k = t.k + (bare(t) ? ' far' : ''); (kinds.get(k) || kinds.set(k, []).get(k)).push(t); } });
  growMat = growMat || new THREE.MeshLambertMaterial({ side: THREE.DoubleSide });
  const place = (im, all, name) => { im.name = name; im.computeBoundingSphere(); grp.add(im); return im; };
  kinds.forEach(all => {
    const k = all[0].k, g = GROWS[k], im = new THREE.InstancedMesh(bare(all[0]) ? farShape(g) : GROW_SHAPES[g.shape](), growMat, all.length);
    all.forEach((t, i) => {
      im.setMatrixAt(i, M.compose(P.set(t.x, t.y + g.foot * t.s, t.z), Q.setFromAxisAngle(up, t.rot ?? hash2(t.x, t.z) * 6.283), S.set(g.across * t.s, g.up * t.s, g.across * t.s)));
      im.setColorAt(i, c.set(t.c || g.c).multiplyScalar(.86 + .28 * hash2(t.z, t.x)));
    });
    place(im, all, 'grown').userData.grows = k;
  });
  const stems = list.filter(t => GROWS[t.k] && GROWS[t.k].trunk && !t.far); if (!stems.length) return;
  const stem = new THREE.CylinderGeometry(.14, .22, 1, 5, 1, true); stem.translate(0, .5, 0);
  const im = new THREE.InstancedMesh(stem, new THREE.MeshLambertMaterial({ color: 0x6b5b4a }), stems.length);
  stems.forEach((t, i) => im.setMatrixAt(i, M.makeScale(t.s, GROWS[t.k].trunk * t.s, t.s).setPosition(t.x, t.y, t.z)));
  place(im, stems, 'stems');
}
/* "plants": [{ from, to, side, grow: [[kind, how many to 100 m of a side, nearest and farthest metres off the road's edge, times
   its size, in a row, its colour], ...] }, ...]: what stands along a stretch of the road, on one side of it or (no side) on both */
function roadPlants(T, route, tooClose, ground, trees) {
  const rr = rng(route.id.length * 977 + 4217), o = {};
  route.plants.forEach(p => {
    const s0 = routeAt(T, p.from), s1 = routeAt(T, p.to);
    for (const side of p.side ? [p.side] : [-1, 1]) for (const [k, n, near, far, size = 1, row, c] of p.grow) {
      const want = Math.max(1, Math.round((s1 - s0) / 100 * n));
      for (let i = 0; i < want; i++) {
        const s = s0 + (s1 - s0) * (row ? (i + .5) / want : rr()); sampleAt(T, s, o);
        const half = halfAt(T, s), off = (half + near + rr() * (far - near)) * side, x = o.x + o.rx * off, z = o.z + o.rz * off, sz = size * (row ? .92 + rr() * .16 : .75 + rr() * .5);
        if (tooClose(x, z, half + Math.min(near, 3) - .4)) continue;
        trees.push({ x, z, y: ground(x, z) - ROOT_M, k, s: sz, c });
      }
    }
  });
}
/* "groves": [{ k, pts, rows, each, way, c, s }, ...]: an orchard or a vineyard planted in rows: its ring, metres between its rows and
   between two trees of one, its rows' bearing; "lone": [[lat, lon, kind, size, colour], ...]: trees standing alone where they do */
const GROVE_REACH_M = 700, GROVE_MOST = 900;
function plantGroves(T, route, tooClose, ground, trees) {
  (route.lone || []).forEach(([lat, lon, k, s = 1, c]) => {
    const q = proj(lat, lon, T.origin); if (!tooClose(q.x, q.z, T.route.width / 2 + .5)) trees.push({ x: q.x, z: q.z, y: ground(q.x, q.z) - ROOT_M, k, s, c });
  });
  (route.groves || []).forEach(v => {
    const ring = v.pts.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), a = (v.way || 0) * Math.PI / 180, ux = Math.sin(a), uz = -Math.cos(a);
    const along = ring.map(p => p[0] * ux + p[1] * uz), across = ring.map(p => p[0] * -uz + p[1] * ux), rows = v.rows || 6, each = v.k === 'vine' ? VINE_M : v.each || 6, at = [];
    for (let r = Math.min(...across) + rows / 2; r < Math.max(...across); r += rows) for (let s = Math.min(...along) + each / 2; s < Math.max(...along); s += each) {
      const x = s * ux - r * uz, z = s * uz + r * ux;
      if (insideRing(ring, x, z)) { const d = routeGap(T, x, z); if (d < GROVE_REACH_M) at.push([d, x, z]); }
    }
    at.sort((p, q) => p[0] - q[0]).slice(0, GROVE_MOST).forEach(([, x, z]) => {
      if (!tooClose(x, z, T.route.width / 2 + 3)) trees.push({ x, z, y: ground(x, z) - (v.k === 'vine' ? .1 : ROOT_M), k: v.k, s: (v.s || 1) * (.88 + .24 * hash2(x, z)), c: v.c, rot: v.k === 'vine' ? Math.atan2(ux, uz) : undefined });
    });
  });
}

/* ---------------- A long route's scenery in cells ---------------- */
// A route of 87 km has its trees in cells CELL_M across, each drawn only while it is in view and within CELL_SEEN_M of the
// camera: all of them in one mesh were drawn wherever the rider looked. What has no trunk -- a bush, a vine, a rock -- is
// lost to the eye sooner, LOW_SEEN_M off
const CELL_M = 1500, CELL_SEEN_M = 4500, LOW_SEEN_M = 900, CELL_EVERY_MS = 500;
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
    if (o.visible) o.children.forEach(m => { const g = GROWS[m.userData.grows]; if (g && !g.trunk) m.visible = d < LOW_SEEN_M * wide; });
  });
}
