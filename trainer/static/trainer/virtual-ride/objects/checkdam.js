'use strict';
/* A mudflow dam of concrete across a valley, the route's road running through it by two openings, a lane to each: along
   its crest (lm.crest, [[latitude, longitude], ...]) lm.thick metres thick at its top (8 unless given), its top level lm.h
   metres over the road where the road passes through (15 unless given), down to the ground -- ending where the valley's
   sides rise over it. Upstream, towards the route's way on, it is upright between buttresses, each a wedge from under its
   cap down to the ground; downstream it slopes out. Over the road an opening GALLERY_M high between upright walls beyond
   its edges, the dam over it, and the middle buttress as a wall between the lanes, through under the dam, with the blue
   sign that sends each rider to their side. On the crest a white railing and floodlights. */
const GALLERY_M = 5, GALLERY_SIDE_M = 1.5, CHECKDAM_STEP = 1.5, CHECKDAM_SLOPE = .35; // the slope: metres out for one down
const WALL_AHEAD_M = 15; // so far before the middle wall a rider moves out from it
const BUTTRESS = { every: 4, thick: 1.4, out: .48, cap: 1.8, brow: .35 }; // each so many steps of the crest; out: for one down
addObject('checkdam', (G, lm, T, { land }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z); // it stands each part on the land itself
  const thick = lm.thick || 8, line = lm.crest.map(p => { const q = proj(p[0], p[1], T.origin); return { x: q.x, z: q.z }; });
  // where the road passes under it: the crest's point nearest the route, the road's height there
  let at = null;
  const pts = along(line, CHECKDAM_STEP);
  pts.forEach((p, i) => { const n = routeNearest(T, p.x, p.z); if (!at || n.d < at.d) at = { d: n.d, y: n.y, s: n.s, i }; });
  const top = at.y + (lm.h || 15), floor = at.y + GALLERY_M, under = top - BUTTRESS.cap, way = sampleAt(T, at.s, {}), half = halfAt(T, at.s);
  const onRoad = (...ps) => ps.some(v => routeGap(T, v.x, v.z) < half + GALLERY_SIDE_M);
  // each step along the crest: its two corners across (downstream, upstream), each down to the ground, the first one's face
  // sloping out (ox, oz: metres for one down); a step whose corners come over the road, or whose sloping face does at the road's level, is the opening; one whose ground
  // rises over the top is in the valley's side
  const cols = pts.map((p, i) => {
    const q = pts[Math.min(i + 1, pts.length - 1)], r = pts[Math.max(i - 1, 0)], dx = q.x - r.x, dz = q.z - r.z, L = Math.hypot(dx, dz) || 1;
    let nx = -dz / L, nz = dx / L; if (nx * way.tx + nz * way.tz < 0) { nx = -nx; nz = -nz; } // n: upstream, the way on
    const c = [-1, 1].map(k => { const x = p.x + nx * thick / 2 * k, z = p.z + nz * thick / 2 * k, out = k < 0 ? CHECKDAM_SLOPE : 0; return { x, z, y: land(x, z) - 1, ox: -nx * out, oz: -nz * out }; });
    c[0].y = Math.min(c[0].y, land(c[0].x + c[0].ox * (top - c[0].y), c[0].z + c[0].oz * (top - c[0].y)) - 1);
    const face = { x: c[0].x + c[0].ox * (top - at.y), z: c[0].z + c[0].oz * (top - at.y) };
    return { p, c, nx, nz, open: onRoad(...c, p, face), gone: c.every(v => v.y >= top - .5) };
  });
  const P = [], I = [], WP = [], WI = [];
  const quadOf = (P, I) => (a, b, c, d) => { const k = P.length / 3; [a, b, c, d].forEach(v => P.push(v[0] - lm.x, v[1], v[2] - lm.z)); I.push(k, k + 1, k + 2, k, k + 2, k + 3); };
  const quad = quadOf(P, I), white = quadOf(WP, WI), corner = (v, y) => [v.x + (v.ox || 0) * (top - y), y, v.z + (v.oz || 0) * (top - y)], foot = v => Math.min(v.y, top);
  // the body in runs of steps between the opening and the valley's sides, each closed at its ends by an upright face
  let run = [];
  const flush = () => {
    if (run.length > 1) {
      for (let i = 0; i + 1 < run.length; i++) {
        const [a0, a1] = run[i].c, [b0, b1] = run[i + 1].c;
        quad(corner(a0, top), corner(a1, top), corner(b1, top), corner(b0, top));
        quad(corner(a0, foot(a0)), corner(a0, top), corner(b0, top), corner(b0, foot(b0)));
        quad(corner(a1, top), corner(a1, foot(a1)), corner(b1, foot(b1)), corner(b1, top));
      }
      [run[0], run[run.length - 1]].forEach(({ c: [a, b] }) => quad(corner(a, foot(a)), corner(b, foot(b)), corner(b, top), corner(a, top)));
    }
    run = [];
  };
  cols.forEach(col => { if (col.open || col.gone) flush(); else run.push(col); });
  flush();
  // over the opening, the dam from the gallery's ceiling to the top, its walls upright at the opening's ends
  const open = cols.map((col, i) => col.open ? i : -1).filter(i => i >= 0), first = Math.max(0, open[0] - 1), last = Math.min(cols.length - 1, open[open.length - 1] + 1);
  if (open.length) {
    const [a0, a1] = cols[first].c, [b0, b1] = cols[last].c;
    quad(corner(a0, top), corner(a1, top), corner(b1, top), corner(b0, top));
    quad(corner(a0, floor), corner(a1, floor), corner(b1, floor), corner(b0, floor));
    quad(corner(a0, floor), corner(a0, top), corner(b0, top), corner(b0, floor));
    quad(corner(a1, top), corner(a1, floor), corner(b1, floor), corner(b1, top));
  }
  // the cap, a brow along its upstream face
  const brow = ({ c: [, v], nx, nz }) => ({ x: v.x + nx * BUTTRESS.brow, z: v.z + nz * BUTTRESS.brow });
  cols.forEach((a, i) => {
    const b = cols[i + 1]; if (!b || a.gone || b.gone) return;
    const [p, q] = [brow(a), brow(b)], [r, s] = [a.c[1], b.c[1]];
    quad(corner(p, top), corner(p, under), corner(q, under), corner(q, top)); quad(corner(r, top), corner(p, top), corner(q, top), corner(s, top)); quad(corner(r, under), corner(s, under), corner(q, under), corner(p, under));
  });
  // a wedge or a wall of rows { x, z, y0, y1 } along its middle, (sx, sz) the unit way across it
  const slab = rows => rows.forEach((a, i) => {
    const b = rows[i + 1], e = (v, k, y) => [v.x + v.sx * BUTTRESS.thick / 2 * k, y, v.z + v.sz * BUTTRESS.thick / 2 * k];
    if (!i || !b) quad(e(a, -1, a.y0), e(a, 1, a.y0), e(a, 1, a.y1), e(a, -1, a.y1));
    if (!b) return;
    [-1, 1].forEach(k => quad(e(a, k, a.y0), e(b, k, b.y0), e(b, k, b.y1), e(a, k, a.y1))); quad(e(a, -1, a.y1), e(a, 1, a.y1), e(b, 1, b.y1), e(b, -1, b.y1));
  });
  const buttress = i => {
    const { c: [, v], nx, nz, gone } = cols[i], high = under - v.y; if (gone || high < 2) return true;
    const out = high * BUTTRESS.out, f = { x: v.x + nx * out, z: v.z + nz * out }, side = { sx: -nz, sz: nx };
    if (onRoad({ x: f.x - nz * BUTTRESS.thick / 2, z: f.z + nx * BUTTRESS.thick / 2 }, { x: f.x + nz * BUTTRESS.thick / 2, z: f.z - nx * BUTTRESS.thick / 2 })) return false;
    const y0 = Math.min(v.y, land(f.x, f.z) - 1); slab([{ ...v, ...side, y0, y1: under }, { ...f, ...side, y0, y1: v.y + 1 }]); return true;
  };
  // on either side of the opening the first one that stands clear of the road, then one every so many steps
  [[last, 1], [first, -1]].forEach(([i, k]) => { while (cols[i] && !buttress(i)) i += k; for (i += k * BUTTRESS.every; cols[i]; i += k * BUTTRESS.every) buttress(i); });
  // the wall between the lanes, along the road's own middle, and its sign
  const before = -thick / 2 - (top - floor) * CHECKDAM_SLOPE, past = thick / 2 + (under - at.y) * BUTTRESS.out, rows = [];
  for (let d = before; d <= past; d += Math.min(CHECKDAM_STEP, Math.max(.1, past - d))) { const o = sampleAt(T, at.s + d, {}); rows.push({ x: o.x, z: o.z, sx: o.rx, sz: o.rz, turn: Math.atan2(o.tx, o.tz), y0: o.y - .3, y1: d < thick / 2 ? floor + .1 : Math.max(o.y + .1, under - (d - thick / 2) / BUTTRESS.out) }); if (d >= past) break; }
  slab(rows);
  (T.walls = T.walls || []).push({ x: way.x, z: way.z, half: BUTTRESS.thick / 2, reach: Math.max(-before, past) + WALL_AHEAD_M }); // riders keep clear of it (js/pack.js)
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex(I); g.computeVertexNormals();
  const body = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: lm.c || 0x8d9093, side: THREE.DoubleSide })); body.name = 'dam'; G.add(body);
  const o = rows[rows.length - 1], sign = new THREE.Group(); sign.name = 'keepRight'; sign.position.set(o.x - lm.x, o.y0 + .3, o.z - lm.z); sign.rotation.y = o.turn;
  const plate = (geo, c, x, y, z, turn = 0) => { const m = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: c, side: THREE.DoubleSide })); m.position.set(x, y, z); m.rotation.z = turn; sign.add(m); };
  plate(new THREE.BoxGeometry(.07, 2.4, .07), 0x9a9c9e, 0, 1.2, .06); plate(new THREE.CircleGeometry(.35, 20), 0x1f56a8, 0, 2, .12); plate(new THREE.PlaneGeometry(.1, .5), 0xf2f2ee, 0, 2, .13, Math.PI / 4); plate(new THREE.PlaneGeometry(.4, .8), 0xe3c21e, 0, 1.15, .12);
  [-.24, 0, .24].forEach(y => plate(new THREE.PlaneGeometry(.4, .11), 0x1b1b1d, 0, 1.15 + y, .13, Math.PI / 9));
  G.add(sign);
  // the railing along both edges of its crest and the floodlights over the upstream one
  const bar = (a, b, w) => { // a square bar from a to b, upright or level
    const dx = b[0] - a[0], dz = b[2] - a[2], L = Math.hypot(dx, dz), u = L > .01 ? [-dz / L * w, 0, dx / L * w] : [w, 0, 0], v = L > .01 ? [0, w, 0] : [0, 0, w];
    const e = (p, j, k) => p.map((q, n) => q + u[n] * j + v[n] * k);
    [[-1, -1, 1, -1], [1, -1, 1, 1], [1, 1, -1, 1], [-1, 1, -1, -1]].forEach(([j, k, l, m]) => white(e(a, j, k), e(b, j, k), e(b, l, m), e(a, l, m)));
  };
  const lamps = [];
  for (let i = 0; i + 2 < cols.length; i += 2) {
    const a = cols[i], b = cols[i + 2]; if (a.gone || b.gone) continue;
    [[a.c[0], b.c[0]], [brow(a), brow(b)]].forEach(([p, q]) => { bar([p.x, top, p.z], [p.x, top + .95, p.z], .04); [.35, .9].forEach(y => bar([p.x, top + y, p.z], [q.x, top + y, q.z], .035)); });
    if ((i - at.i + 400) % 20 < 2) { const p = brow(a); bar([p.x, top, p.z], [p.x, top + 2.8, p.z], .06); lamps.push([p.x - lm.x, top + 2.9, p.z - lm.z]); }
  }
  const rail = new THREE.BufferGeometry(), pale = new THREE.MeshLambertMaterial({ color: 0xe4e4e0, side: THREE.DoubleSide }); rail.setAttribute('position', new THREE.Float32BufferAttribute(WP, 3)); rail.setIndex(WI); rail.computeVertexNormals();
  G.add(new THREE.Mesh(rail, pale));
  const globe = new THREE.SphereGeometry(.34, 10, 8); lamps.forEach(p => { const m = new THREE.Mesh(globe, pale); m.position.set(...p); G.add(m); });
});
