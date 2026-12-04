'use strict';
/* ---------------- Ориентиры маршрута и арки старта и финиша ---------------- */
// The objects the maps' sights are built from, a file each in objects/: addObject('<type>', build) there, and
// build(G, lm, T, kit) adds one sight's meshes to its group G, which stands at the sight's place (lm: the
// sight's data, T: the route's track). The kit, sizes in metres: lam(colour) is a material; box(w, h, d, colour,
// x, y, z) and cyl(r1, r2, h, colour, x, y, z, segments) stand on y and return their mesh; onion(r, colour, x, y,
// z, spire) puts an onion dome on y, under a golden spire that tall when given. A colour is 0xRRGGBB or a material.
// land(x, z) is the height of the land as drawn at a place on the route's metres, for a sight that spreads over it.
// The ground slopes under a sight: what box and cyl stand at or below its base (y <= 0) reaches kit.sink further
// down, so the sight goes into the ground at its lowest, its top where it was; a shape of its own does the same.
const OBJECTS = {}, PADS = {}, SHAPES = {};
// pad(lm, T), for a sight that lies flat on the ground: { ring: [[x, z], ...] on the route's metres, y, margin } --
// the ground under the ring and margin metres round it is laid at y, under the sight (js/world.js); shape(lm, T), for
// a sight that is the land itself (a dam the route climbs over): a function of (x, z) giving the land's height there,
// or null where it leaves the land be -- the land rises to it, never sinks
function addObject(type, build, pad, shape) { OBJECTS[type] = build; if (pad) PADS[type] = pad; if (shape) SHAPES[type] = shape; }
// the lowest ground under a box's floor plan, on a grid of points across it
function lowestUnder(ground, box) {
  let m = Infinity;
  for (let i = 0; i <= 8; i++) for (let j = 0; j <= 8; j++) m = Math.min(m, ground(box.min.x + (box.max.x - box.min.x) * i / 8, box.min.z + (box.max.z - box.min.z) * j / 8));
  return m;
}
function addLandmark(grp, lm, T, ground, land) {
  const lam = c => new THREE.MeshLambertMaterial({ color: c });
  const M = c => typeof c === 'number' ? lam(c) : c;
  const build = sink => {
    const G = new THREE.Group();
    G.position.set(lm.x, lm.ele != null ? lm.ele : terrainH(T, lm.x, lm.z) + .4, lm.z); // a sight with a height of its own stands at it
    if (lm.rot != null) G.rotation.y = lm.rot;
    const down = y => y <= 0 ? sink : 0;
    const box = (w, h, d, c, x = 0, y = 0, z = 0) => { const k = down(y), m = new THREE.Mesh(new THREE.BoxGeometry(w, h + k, d), M(c)); m.position.set(x, y - k + (h + k) / 2, z); G.add(m); return m; };
    const cyl = (r1, r2, h, c, x = 0, y = 0, z = 0, seg = 16) => { const k = down(y), m = new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h + k, seg), M(c)); m.position.set(x, y - k + (h + k) / 2, z); G.add(m); return m; };
    const onion = (r, c, x, y, z, spire) => {
      const pts = [[.62, 0], [1, .35], [1.06, .7], [.88, 1.1], [.5, 1.5], [.16, 1.85], [.04, 2.1], [0, 2.15]].map(p => new THREE.Vector2(p[0] * r, p[1] * r));
      const m = new THREE.Mesh(new THREE.LatheGeometry(pts, 16), M(c)); m.position.set(x, y, z); G.add(m);
      if (spire) { cyl(.18, .25, spire, 0xe2b23c, x, y + r * 2.1, z, 6); box(.25, .25, spire * .35, 0xe2b23c, x, y + r * 2.1 + spire * .7, z); }
    };
    if (OBJECTS[lm.type]) OBJECTS[lm.type](G, lm, T, { lam, box, cyl, onion, sink, land: land || ((x, z) => terrainH(T, x, z)) });
    return G;
  };
  let G = build(0);
  if (ground && !G.userData.spread) { // a sight that spreads over the land stands each of its parts on it itself // built once to find its floor plan, then again as deep as the ground under it asks -- and again
    // under the new one where going deeper widens it (a dam's foot keeps to its faces' slopes down a gorge)
    let sink = 0;
    for (let k = 0; k < 4; k++) {
      const box = new THREE.Box3().setFromObject(G), need = box.min.y - lowestUnder(ground, box) + ROOT_M;
      if (need <= 1e-3) break;
      sink += need; G = build(sink);
    }
  }
  grp.add(G);
}
// an arch over the road at s: its posts `size.h` metres tall, its banner `size.band` deep -- a checkpoint's smaller
const ARCH = { h: 6.5, band: 1.6 }, CONTROL_ARCH = { h: 4.4, band: 1.1 };
// Where an arch at s stands, the way it faces and how wide a road it spans: across the route's road at its line -- and
// where the route turns round on a road going on past the turn (its roads marked "onward") and leaves that road's
// middle for the turn's line, across that road at its middle, facing the way the route runs: a ride started at
// Kyrbaltabay's U-turn stood its arch askew over the turn's line, which crosses the road from edge to edge (the
// maintainer, 2026-12-04). On a lane split off onto its own carriageway, over that lane -- over the two where it still
// leans on the other way's --: started at Medeu's rink, its arch spanned the route's whole width from one carriageway
// and stood a post on the other's island
const ARCH_OFF_M = .5, ARCH_ASKEW = Math.cos(10 * Math.PI / 180), ARCH_PUSH_M = .5, ARCH_PUSH_N = 12; // posts 6 m out at most
function archAt(T, s) {
  const o = sampleAt(T, s, {}), onward = (T.route.roads || []).filter(r => r.onward);
  // only where the route rides that road (onwardCover): within an onward road's width on the map the route may be
  // crossing over it -- Granfondo's U-turn start stood its arch turned 77 degrees, a post in the rider's way (review,
  // 2026-12-04)
  if (onward.length && !T.onwardOn) T.onwardOn = onwardCover(T, onward, T.route.width);
  let best = null;
  if (onward.length && T.onwardOn[sampleOf(T, s)]) onward.forEach(r => {
    // the road as drawn: under the turn at Kyrbaltabay's start, 3 m off its way, an arch there stood a post in the
    // rider's lane (review, 2026-12-04)
    const q = ((T.onwardLines || []).find(l => l.r === r) || onwardUnder(T, T.route.width, r)).q;
    for (let j = 0; j + 1 < q.length; j++) {
      const a = q[j], b = q[j + 1], dx = b.x - a.x, dz = b.z - a.z, L = Math.hypot(dx, dz) || 1, f = ((o.x - a.x) * dx + (o.z - a.z) * dz) / (L * L);
      if (f < 0 || f > 1) continue; // past either end of that road: not on it
      const x = a.x + dx * f, z = a.z + dz * f, d = Math.hypot(o.x - x, o.z - z);
      if (d < r.w / 2 && (!best || d < best.d)) best = { d, x, z, tx: dx / L, tz: dz / L, w: r.w };
    }
  });
  if (best && !(best.d < ARCH_OFF_M && Math.abs(best.tx * o.tx + best.tz * o.tz) > ARCH_ASKEW)) {
    const k = best.tx * o.tx + best.tz * o.tz < 0 ? -1 : 1;
    return { x: best.x, y: o.y, z: best.z, tx: best.tx * k, tz: best.tz * k, w: best.w };
  }
  const i = sampleOf(T, s);
  if (!T.lane || !T.lane[i]) return { ...o, w: T.route.width };
  // over its own lane, each post pushed out past any road it would stand on -- the other way's lane where the two touch,
  // part or cross its line askew: over its own lane alone a post stood on the other's asphalt, 290 m of Medeu (review,
  // 2026-12-04)
  let lo = T.mid[i] - T.laneW[i] / 2, hi = T.mid[i] + T.laneW[i] / 2;
  const clear = at => [.6, 1, 1.4].every(d => !onRoadOf(T, o.x + o.rx * at(d), o.z + o.rz * at(d)));
  for (let n = 0; n < ARCH_PUSH_N && !clear(d => lo - d); n++) lo -= ARCH_PUSH_M;
  for (let n = 0; n < ARCH_PUSH_N && !clear(d => hi + d); n++) hi += ARCH_PUSH_M;
  const off = (lo + hi) / 2;
  return { ...o, x: o.x + o.rx * off, z: o.z + o.rz * off, w: hi - lo };
}
// an arch's posts and its banner over a road w wide, its words their own shape: the banner's canvas as long for its
// height as the banner (below), the type smaller where they would not fit between the posts
function archParts(g, w) {
  const { text, size } = g.userData;
  g.children.slice().forEach(m => { g.remove(m); m.geometry.dispose(); [].concat(m.material).forEach(x => { if (x.map) x.map.dispose(); x.dispose(); }); });
  const red = new THREE.MeshLambertMaterial({ color: 0xC3323B });
  [-1, 1].forEach(k => { const p = new THREE.Mesh(new THREE.BoxGeometry(.8, size.h, .8), red); p.position.set(k * (w / 2 + 1), size.h / 2, 0); g.add(p); });
  // the canvas as long for its height as the banner, 128 px high -- lower where that would be over 2048 px long, a wide
  // road's checkpoint arch: held at 2048 its words were drawn a fifth wider (review, 2026-12-04)
  const aspect = (w + 3) / size.band, high = Math.round(Math.min(128, 2048 / aspect)), px = 76 * high / 128;
  const tex = canvasTex(Math.round(high * aspect), high, (c, cw, ch) => {
    c.fillStyle = '#C3323B'; c.fillRect(0, 0, cw, ch); c.fillStyle = '#fff';
    c.font = '700 ' + px + 'px Unbounded, sans-serif';
    // within the posts' inner faces, w + 1.2 m of the banner's w + 3: on a lane's arch its words ran on behind them
    const fit = Math.min(1, cw * (w + 1.2) / (w + 3) / c.measureText(text).width);
    c.font = '700 ' + Math.floor(px * fit) + 'px Unbounded, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(text, cw / 2, ch / 2 + 4 * high / 128);
  });
  const ban = new THREE.Mesh(new THREE.BoxGeometry(w + 3, size.band, .5), [red, red, red, red, new THREE.MeshBasicMaterial({ map: tex }), new THREE.MeshBasicMaterial({ map: tex })]);
  ban.position.y = size.h - .3; g.add(ban);
  g.userData.w = w;
}
// an arch at s, as wide as the road it spans there (archAt)
function putArch(g, T, s) {
  const o = archAt(T, s);
  if (g.userData.w !== o.w) archParts(g, o.w);
  g.position.set(o.x, o.y, o.z); g.rotation.y = Math.atan2(o.tx, o.tz);
}
function addArch(grp, T, s, text, size = ARCH) {
  const g = new THREE.Group();
  g.userData = { text, size, w: null };
  putArch(g, T, s); grp.add(g);
  return g;
}
// The arches where this ride starts and finishes (the maintainer, 2026-11-29): the start's moved to its line, never left
// standing at the route's own start as well. A loop's one arch of both goes with it; a route from one place to another
// keeps its finish's; one out and back started further on gets an arch of its own for each, its finish where it ends.
// A finish of the ride's own (the maintainer, 2026-11-30; w.finishM, start-at.js) has its arch there, the start its own.
function placeArches(w) {
  const a = w.arches, T = w.T, at = w.S0 + 8, own = w.finishM == null ? null : w.S00 + w.finishM;
  // a loop's finish at its start's own place (SAME_PLACE_M, either way) shares its arch: two would stand in one another
  const apart = s => Math.min(((s - w.S0) % T.L + T.L) % T.L, ((w.S0 - s) % T.L + T.L) % T.L);
  const fin = own != null && T.loop && apart(own) < SAME_PLACE_M ? null : own;
  const put = (g, s) => { putArch(g, T, s); g.visible = true; };
  placeControls(w);
  if (!T.loop && !w.back) { put(a.start, at); put(a.finish, fin ?? w.FIN1); return; }
  if (fin == null && (T.loop || w.S0 === w.S00)) { put(a.both, at); if (a.start) a.start.visible = a.finish.visible = false; return; }
  a.both.visible = false;
  if (!a.start) { a.start = addArch(scenery, T, at, t('arch.start')); a.finish = addArch(scenery, T, w.FIN1, t('arch.finish')); }
  put(a.start, at); put(a.finish, fin ?? w.FIN1);
}
// The ride's checkpoints (a ride or race together's, its host's; w.controls, metres past the start line): a small arch
// each, saying so, built again for each ride
function placeControls(w) {
  const a = w.arches;
  (a.controls || []).forEach(g => {
    scenery.remove(g);
    g.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) [].concat(o.material).forEach(m => { if (m.map) m.map.dispose(); m.dispose(); }); });
  });
  a.controls = (w.controls || []).map(m => addArch(scenery, w.T, w.S00 + m, t('arch.control'), CONTROL_ARCH));
}
