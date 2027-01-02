'use strict';
/* ---------------- Ориентиры маршрута и арки старта и финиша ---------------- */
// The objects the maps' sights are built from, a file each in objects/: addObject('<type>', build) there, and
// build(G, lm, T, kit) adds one sight's meshes to its group G, which stands at the sight's place (lm: the
// sight's data, T: the route's track). The kit, sizes in metres: lam(colour) is a material; box(w, h, d, colour,
// x, y, z) and cyl(r1, r2, h, colour, x, y, z, segments) stand on y and return their mesh; onion(r, colour, x, y,
// z, spire) puts an onion dome on y, under a golden spire that tall when given. A colour is 0xRRGGBB or a material.
// land(x, z) is the height of the land as drawn at a place on the route's metres, for a sight that spreads over it.
// figure(k => ...) lays a sight of many shapes as one mesh, each shape in its own colour, by the kit a kids' map's models
// are laid with (js/fairy.js fairyKit). stone(w, h, d, [colours], joint, x, y, z) is a box of rubble masonry, its stones as
// big on every wall.
// The ground slopes under a sight: what box and cyl stand at or below its base (y <= 0) reaches kit.sink further
// down, so the sight goes into the ground at its lowest, its top where it was; a shape of its own does the same.
const OBJECTS = {}, PADS = {};
// pad(lm, T), for a sight that lies flat on the ground: { ring: [[x, z], ...] on the route's metres, y, margin } --
// the ground under the ring and margin metres round it is laid at y, under the sight (js/world.js). Or for one that goes
// into the ground, once for a sight told on both ways (of: lm.of || lm): { of, q, w, bed }, the land cut along q as a
// river's bed is, w wide, down to bed()'s points (carveRivers; steep: right to the land under the road), and { of, boxes },
// the land left out whole in each (holesOf); several of them as a list
function addObject(type, build, pad) { OBJECTS[type] = build; if (pad) PADS[type] = pad; }
// the lowest ground under a box's floor plan, on a grid of points across it
function lowestUnder(ground, box) {
  let m = Infinity;
  for (let i = 0; i <= 8; i++) for (let j = 0; j <= 8; j++) m = Math.min(m, ground(box.min.x + (box.max.x - box.min.x) * i / 8, box.min.z + (box.max.z - box.min.z) * j / 8));
  return m;
}
// What a sight that spreads over the land is put together from (its group G then stands at the land's zero): at(place) a
// place, [latitude, longitude], as metres from the sight, y its land's height; and part(name, p, turn, build) a figure of
// shapes (js/fairy.js) at one, its front (+z) turned by `turn`. One that stands on the ground, as each does unless told
// not, is built as addLandmark builds a sight, as deep as the ground under it asks: build(kit, root), root metres down
const SIGHT_ROOT_M = .3;
function sightParts(G, lm, T, land) {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z);
  const mats = fairyMaterials(); mats.lit.shadowSide = THREE.BackSide; // its shapes are solid: a wall the sun just grazes threw ripples of shade on itself in the app
  return {
    at: p => { const q = proj(p[0], p[1], T.origin); return { x: q.x - lm.x, z: q.z - lm.z, y: land(q.x, q.z) }; },
    // the turn of a front at a place to the road nearest it, and the highest land under a floor w by w metres there
    facing: p => { const o = sampleAt(T, routeNearest(T, lm.x + p.x, lm.z + p.z).s, {}); return Math.atan2(o.x - lm.x - p.x, o.z - lm.z - p.z); },
    over: (p, w) => Math.max(...[-.5, 0, .5].flatMap(i => [-.5, 0, .5].map(j => land(lm.x + p.x + i * w, lm.z + p.z + j * w)))),
    part(name, p, turn, build, stands = true) {
      const built = root => { const f = fairyFigure(k => build(k, root), null, mats); f.position.set(p.x, p.y, p.z); f.rotation.y = turn; return f; };
      let root = SIGHT_ROOT_M, f = built(root);
      for (let k = 0; stands && k < 4; k++) {
        const box = new THREE.Box3().setFromObject(f).translate(new THREE.Vector3(lm.x, 0, lm.z)), need = box.min.y - lowestUnder(land, box);
        if (need <= 0) break;
        root += need + SIGHT_ROOT_M; f = built(root);
      }
      f.name = name; f.userData.stands = stands; G.add(f); return f;
    }
  };
}
// a plan of four corners (sightParts' places), its first side the front: its middle on the highest of its land, its
// length along the front, its depth and the turn that brings its front to +z
function planOf(o) {
  const mid = k => (o[0][k] + o[1][k] + o[2][k] + o[3][k]) / 4, x = mid('x'), z = mid('z');
  return { x, z, y: Math.max(...o.map(p => p.y)), L: Math.hypot(o[1].x - o[0].x, o[1].z - o[0].z), W: Math.hypot(o[2].x - o[1].x, o[2].z - o[1].z), turn: Math.atan2((o[0].x + o[1].x) / 2 - x, (o[0].z + o[1].z) / 2 - z) };
}
// What moves over and over in life moves in the ride (the maintainer, 2026-12-26 and 2026-12-27): a sight says how in
// G.userData.tick, a function of the site's time in seconds, the same for every rider (js/loop.js) -- with a `near` of its own,
// only while the camera is so many metres from it. Two such things that many sights have, each added to a group and
// answering its tick:
// a flag w by h metres, its hoist's foot at x, y, z of its pole and turned `turn` about it, painted by paint(context,
// width, height): it hangs a little from the hoist and waves
const FLAG = { folds: 8, px: 128, hang: .16, wave: .1, waves: 6, rate: 5 };
function sightFlag(G, w, h, x, y, z, turn, paint) {
  const cloth = new THREE.PlaneGeometry(w, h, FLAG.folds, 1).translate(w / 2, h / 2, 0), p = cloth.attributes.position;
  for (let i = 0; i < p.count; i++) p.setY(i, p.getY(i) - h * FLAG.hang * p.getX(i) / w);
  const m = new THREE.Mesh(cloth, new THREE.MeshLambertMaterial({ map: canvasTex(FLAG.px, Math.round(FLAG.px * h / w), paint), side: THREE.DoubleSide }));
  m.name = 'flag'; m.position.set(x, y, z); m.rotation.y = turn; G.add(m);
  return t => {
    for (let i = 0; i < p.count; i++) { const f = p.getX(i) / w; p.setZ(i, w * FLAG.wave * f * Math.sin(FLAG.waves * f - FLAG.rate * t + x)); }
    p.needsUpdate = true; cloth.computeVertexNormals();
  };
}
// water in jets, { x, y, z, up, out: [x, z], to, wide } each: drops one after another out of its mouth, `up` metres a
// second and `out` to the side, each drop up to `wide` more a way of its own, till it has come down to the height `to` -- a
// fountain's, a spring's from its pipe. The stream itself, whole near its mouth, is the sight's own
const JET = { drops: 16, size: .028, streak: .05, apart: 2.4 };
function sightJets(G, jets, c) {
  const n = JET.drops, M = new THREE.Matrix4(), lasts = jets.map(j => (j.up + Math.sqrt(j.up * j.up + 2 * PHYS.g * (j.y - j.to))) / PHYS.g);
  const m = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), new THREE.MeshLambertMaterial({ color: c }), jets.length * n);
  m.name = 'jets'; G.add(m);
  return t => {
    jets.forEach((j, k) => {
      for (let i = 0; i < n; i++) {
        const on = ((t / lasts[k] + i / n + hash2(k, 1)) % 1) * lasts[k], own = j.wide * hash2(i, k), a = i * JET.apart, r = JET.size * (.7 + .6 * hash2(k, i));
        m.setMatrixAt(k * n + i, M.makeScale(r, Math.max(r, Math.abs(j.up - PHYS.g * on) * JET.streak), r) // a streak as long as it is fast
          .setPosition(j.x + (j.out[0] + own * Math.cos(a)) * on, j.y + j.up * on - PHYS.g * on * on / 2, j.z + (j.out[1] + own * Math.sin(a)) * on));
      }
    });
    m.instanceMatrix.needsUpdate = true;
  };
}
// rubble laid in mortar, STONE_TILE_M of a wall to a picture that goes on round its edges: a pixel is of the stone whose
// middle is nearest, and of the joint where two are as near
const STONE_PX = 128, STONE_TILE_M = 2.4, STONE_COUNT = 30, STONE_JOINT_PX = 1.6, STONE_WALLS = new Map();
function stoneWall(colours, joint) {
  const key = colours.join() + joint; if (STONE_WALLS.has(key)) return STONE_WALLS.get(key);
  const n = STONE_PX, r = rng(7), gap = new THREE.Color(joint);
  const at = Array.from({ length: STONE_COUNT }, (_, i) => [r() * n, r() * n, new THREE.Color(colours[i % colours.length]).multiplyScalar(.82 + .3 * r())]);
  const map = canvasTex(n, n, g => {
    const img = g.createImageData(n, n);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      let a = Infinity, b = Infinity, c = gap;
      at.forEach(([u, v, own]) => { const dx = Math.abs(x - u), dy = Math.abs(y - v), d = Math.hypot(Math.min(dx, n - dx), Math.min(dy, n - dy)); if (d < a) { b = a; a = d; c = own; } else if (d < b) b = d; });
      if (b - a < STONE_JOINT_PX) c = gap;
      img.data.set([c.r * 255, c.g * 255, c.b * 255, 255], (y * n + x) * 4);
    }
    g.putImageData(img, 0, 0);
  });
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  const m = new THREE.MeshLambertMaterial({ map }); STONE_WALLS.set(key, m); return m;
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
    const stone = (w, h, d, colours, joint, x, y, z) => {
      const m = box(w, h, d, stoneWall(colours, joint), x, y, z), p = m.geometry.attributes.position, q = m.geometry.attributes.normal, uv = m.geometry.attributes.uv;
      for (let i = 0; i < p.count; i++) uv.setXY(i, (Math.abs(q.getX(i)) > .5 ? p.getZ(i) : p.getX(i)) / STONE_TILE_M, (Math.abs(q.getY(i)) > .5 ? p.getZ(i) : p.getY(i)) / STONE_TILE_M);
      return m;
    };
    const figure = lay => { const f = fairyFigure(lay, null, fairyMaterials()); G.add(f); return f; };
    if (OBJECTS[lm.type]) OBJECTS[lm.type](G, lm, T, { lam, box, cyl, onion, stone, figure, sink, land: land || ((x, z) => terrainH(T, x, z)) });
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
  return G;
}
// an arch over the road at s: its posts `size.h` metres tall, its banner `size.band` deep -- a checkpoint's smaller
const ARCH = { h: 6.5, band: 1.6 }, CONTROL_ARCH = { h: 4.4, band: 1.1 };
// in a tunnel no arch fits: its words on a board under the crown, as wide as an arch over a road `w` wide (review, 2027-01-03)
const HUNG = { w: 1, band: .8, under: .9 };
// Where an arch at s stands, the way it faces and how wide a road it spans: across the route's road at its line -- and
// where the route turns round on a road going on past the turn (its roads marked "onward") and leaves that road's
// middle for the turn's line, across that road at its middle, facing the way the route runs: a ride started at
// Kyrbaltabay's U-turn stood its arch askew over the turn's line, which crosses the road from edge to edge (the
// maintainer, 2026-12-04). On a lane split off onto its own carriageway, over that lane -- over the two where it still
// leans on the other way's --: started at Medeu's rink, its arch spanned the route's whole width from one carriageway
// and stood a post on the other's island
const ARCH_OFF_M = .5, ARCH_ASKEW = Math.cos(10 * Math.PI / 180), ARCH_POST_M = 1, ARCH_PUSH_M = .5, ARCH_PUSH_N = 12; // a post a metre past the road's edge, pushed 6 m out at most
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
  const i = sampleOf(T, s), dual = otherOf(T);
  if (dual) { // its left post on the median, by the middle of a narrow one: a metre past the lanes it stood on the other half
    const l = edgeOn(T, 0, i) - ARCH_POST_M + (dual.w[i] ? Math.min(ARCH_POST_M, dual.gap[i] / 2) : ARCH_POST_M), r = edgeOn(T, 1, i), off = (r - l) / 2;
    return { ...o, x: o.x + o.rx * off, z: o.z + o.rz * off, w: l + r };
  }
  if (!T.lane || !T.lane[i]) return { ...o, w: 2 * wideHalf(T, s) };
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
// An arch's words stand in the page's heading face (--display: Kazakh has its own). They are drawn once, and a canvas
// waits for no font: theirs is asked for as the page opens
const archFont = px => '700 ' + px + 'px ' + getComputedStyle(document.documentElement).getPropertyValue('--display');
if (document.fonts) document.fonts.load(archFont(76), t('arch.both') + t('arch.control')).catch(() => {});
function archParts(g, w) {
  const { text, roof } = g.userData, size = roof ? { h: roof - HUNG.under, band: HUNG.band } : g.userData.size;
  g.children.slice().forEach(c => { g.remove(c); c.traverse(m => { if (m.geometry) m.geometry.dispose(); if (m.material) [].concat(m.material).forEach(x => { if (x.map) x.map.dispose(); x.dispose(); }); }); });
  if (roof) w = HUNG.w;
  else if (g.userData.portal) return portalParts(g, w);
  const red = new THREE.MeshLambertMaterial({ color: 0xC3323B });
  if (roof) [-1, 1].forEach(k => { const p = new THREE.Mesh(new THREE.BoxGeometry(.06, HUNG.under, .06), red); p.position.set(k, size.h + HUNG.under / 2, 0); g.add(p); });
  else [-1, 1].forEach(k => { const p = new THREE.Mesh(new THREE.BoxGeometry(.8, size.h, .8), red); p.position.set(k * (w / 2 + ARCH_POST_M), size.h / 2, 0); g.add(p); });
  // the canvas as long for its height as the banner, 128 px high -- lower where that would be over 2048 px long, a wide
  // road's checkpoint arch: held at 2048 its words were drawn a fifth wider (review, 2026-12-04)
  const aspect = (w + 3) / size.band, high = Math.round(Math.min(128, 2048 / aspect)), px = 76 * high / 128;
  const tex = canvasTex(Math.round(high * aspect), high, (c, cw, ch) => {
    c.fillStyle = '#C3323B'; c.fillRect(0, 0, cw, ch); c.fillStyle = '#fff';
    c.font = archFont(px);
    // within the posts' inner faces, w + 1.2 m of the banner's w + 3: on a lane's arch its words ran on behind them
    const fit = Math.min(1, cw * (w + (roof ? 2.6 : 1.2)) / (w + 3) / c.measureText(text).width);
    c.font = archFont(Math.floor(px * fit)); c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(text, cw / 2, ch / 2 + 4 * high / 128);
  });
  const ban = new THREE.Mesh(new THREE.BoxGeometry(w + 3, size.band, .5), [red, red, red, red, printed(new THREE.MeshBasicMaterial({ map: tex })), printed(new THREE.MeshBasicMaterial({ map: tex }))]);
  ban.position.y = size.h - .3; g.add(ban);
}
// A kids' map's start and finish (the maintainer's daughter, 2026-12-06): an old abandoned portal -- two pillars of worn
// stone blocks, mossy and askew, a cracked lintel with vines, stones fallen at its feet -- its words carved in runes on
// the lintel's faces, faintly glowing: the letters drawn as runes in straight strokes (PORTAL_RUNES), read as letters
// still -- F as fehu (ᚠ), its arms rising: falling, it was ansuz (ᚨ), review 2026-12-06; one it has no rune for in its
// own type
const PORTAL_STONE = 0x8a8578, PORTAL_MOSS = 0x5f8a3a;
const PORTAL_RUNES = {
  'С': [[[.55, .1], [.15, .1], [.05, .5], [.15, .9], [.55, .9]]], 'C': [[[.55, .1], [.15, .1], [.05, .5], [.15, .9], [.55, .9]]],
  'Т': [[[.03, .08], [.57, .08]], [[.3, .08], [.3, .95]]], 'T': [[[.03, .08], [.57, .08]], [[.3, .08], [.3, .95]]],
  'А': [[[.03, .95], [.3, .05], [.57, .95]], [[.14, .62], [.46, .62]]], 'A': [[[.03, .95], [.3, .05], [.57, .95]], [[.14, .62], [.46, .62]]],
  'Р': [[[.08, .95], [.08, .05], [.52, .25], [.08, .5]]], 'R': [[[.08, .95], [.08, .05], [.52, .25], [.08, .5], [.52, .95]]],
  'Ф': [[[.3, .02], [.3, .98]], [[.3, .2], [.05, .42], [.3, .65], [.55, .42], [.3, .2]]], 'F': [[[.1, .05], [.1, .95]], [[.1, .36], [.5, .1]], [[.1, .64], [.5, .38]]],
  'И': [[[.08, .05], [.08, .95], [.52, .05], [.52, .95]]], 'N': [[[.08, .95], [.08, .05], [.52, .95], [.52, .05]]],
  'Н': [[[.08, .05], [.08, .95]], [[.52, .05], [.52, .95]], [[.08, .58], [.52, .42]]], 'H': [[[.08, .05], [.08, .95]], [[.52, .05], [.52, .95]], [[.08, .58], [.52, .42]]],
  'Ш': [[[.05, .05], [.05, .95], [.55, .95], [.55, .05]], [[.3, .05], [.3, .95]]], 'М': [[[.05, .95], [.05, .05], [.3, .5], [.55, .05], [.55, .95]]],
  'Ә': [[[.1, .2], [.3, .06], [.52, .25], [.52, .7], [.3, .95], [.08, .72], [.08, .55], [.52, .55]]],
  'Е': [[[.52, .05], [.08, .05], [.08, .95], [.52, .95]], [[.08, .5], [.42, .5]]], 'E': [[[.52, .05], [.08, .05], [.08, .95], [.52, .95]], [[.08, .5], [.42, .5]]],
  'S': [[[.52, .12], [.08, .32], [.52, .68], [.08, .88]]], 'I': [[[.15, .05], [.15, .95]]],
  '/': [[[.15, .28], [.21, .35], [.15, .42], [.09, .35], [.15, .28]], [[.15, .63], [.21, .7], [.15, .77], [.09, .7], [.15, .63]]]
};
const PORTAL_NARROW = { 'I': .3, '/': .3, ' ': .3 };
function portalParts(g, w) {
  // its blocks by its width alone: by its words' length too, riders of one ride in two languages saw two portals (review,
  // 2026-12-06)
  const { text, size } = g.userData, mats = fairyMaterials(), r = rng(Math.round(w * 10) + 1);
  // its stone in one mesh, its moss and vines in another, the lintel a third of two faces' kinds -- four draw calls, the
  // banner's seven: a mesh a block, the portal took 16-18 more than the banner (review, 2026-12-06)
  const blocks = [], greens = [];
  // the pillars up to the lintel's foot -- through it, their tops hid its words' ends --, blocks a little askew, one of
  // them chipped; a stone fallen at each one's foot
  const top = size.h - .1 - (size.band + .3) / 2;
  [-1, 1].forEach(k => {
    let y = 0;
    for (let i = 0; i < 5; i++) {
      const bh = top / 5, jx = (r() - .5) * .14, jz = (r() - .5) * .14, chip = i === 2 && k > 0 ? .3 : 0, x = k * (w / 2 + 1.1) + jx;
      blocks.push([1.3 - chip - r() * .12, bh - .04, 1.15 - r() * .1, x, y + .02, jz, (r() - .5) * .12]);
      if (r() < .45 && i < 4) greens.push([.9, .12, .7, x, y + bh - .08, jz + .1, r()]);
      y += bh;
    }
    blocks.push([.8, .5, .7, k * (w / 2 + 2.3) + r() * .3, 0, (r() - .5) * 1.4, r() * 3]);
  });
  for (let i = 0; i < 4; i++) { const len = .8 + r() * 1.4; greens.push([.08, len, .08, (r() - .5) * (w + 2), size.h - .9 - r() * .5 - len / 2, .6, 0]); } // vines
  [['stone', blocks, PORTAL_STONE], ['greenery', greens, PORTAL_MOSS]].forEach(([name, list, colour]) => {
    const f = fairyFigure(k => list.forEach(([bw, bh, bd, x, y, z, turn]) => k.box(bw, bh, bd, colour, x, y, z, turn)), null, mats); f.name = name; g.add(f);
  });
  // the lintel, cracked, its words on its faces
  const tex = portalRunes(text, w + 3.2, size.band + .3), geo = new THREE.BoxGeometry(w + 3.2, size.band + .3, 1.1);
  geo.clearGroups(); geo.addGroup(0, 24, 0); geo.addGroup(24, 12, 1); // its sides and ends of stone, its two faces of words
  const lintel = new THREE.Mesh(geo, [new THREE.MeshLambertMaterial({ color: PORTAL_STONE }), printed(new THREE.MeshBasicMaterial({ map: tex }))]);
  lintel.position.y = size.h - .1; lintel.name = 'lintel'; g.add(lintel); // level on both pillars: tilted, one ran into it
  g.userData.runes = tex.userData.runes;
}
// the lintel's face, m wide and h tall: worn stone, its words carved and glowing in runes; .userData.runes the letters
// drawn as runes, .userData.typed those drawn in type
function portalRunes(text, m, h) {
  const high = 128, wide = Math.round(Math.min(2048, high * m / h)), runes = [], typed = [];
  const tex = canvasTex(wide, high, (c, cw, ch) => {
    const r = rng(7); // the same worn stone whatever the words
    c.fillStyle = '#8a8578'; c.fillRect(0, 0, cw, ch);
    for (let i = 0; i < cw / 3; i++) { c.fillStyle = r() < .5 ? 'rgba(60,55,48,.25)' : 'rgba(200,195,185,.2)'; c.fillRect(r() * cw, r() * ch, 2 + r() * 5, 2 + r() * 4); }
    c.strokeStyle = 'rgba(40,36,32,.7)'; c.lineWidth = 2; c.beginPath(); c.moveTo(cw * .62, 0); c.lineTo(cw * .6, ch * .4); c.lineTo(cw * .64, ch * .7); c.lineTo(cw * .61, ch); c.stroke();
    const chars = [...text], adv = ch => PORTAL_NARROW[ch] || .72, size = ch * .58;
    const total = chars.reduce((a, x) => a + adv(x), 0) * size, scale = Math.min(1, cw * .86 / total), em = size * scale;
    let x = (cw - total * scale) / 2;
    const y0 = (ch - em) / 2;
    chars.forEach(ch0 => {
      const strokes = PORTAL_RUNES[ch0];
      if (strokes) {
        runes.push(ch0);
        // carved: a dark groove, a glow down it -- its corners cut, mitred they ran on in spikes past И's and М's (review,
        // 2026-12-06)
        [['rgba(28,24,20,.95)', .16, 0], ['rgba(140,240,220,.9)', .06, 10]].forEach(([colour, width, blur]) => {
          c.strokeStyle = colour; c.lineWidth = em * width; c.lineJoin = 'bevel'; c.lineCap = 'butt'; c.shadowColor = 'rgba(120,255,220,.9)'; c.shadowBlur = blur;
          strokes.forEach(line => { c.beginPath(); line.forEach(([px, py], i) => (i ? c.lineTo : c.moveTo).call(c, x + px * em, y0 + py * em)); c.stroke(); });
        });
        c.shadowBlur = 0;
      } else if (ch0 !== ' ') {
        typed.push(ch0);
        c.fillStyle = 'rgba(28,24,20,.95)'; c.font = '700 ' + Math.round(em) + 'px Georgia, serif'; c.textBaseline = 'top'; c.fillText(ch0, x, y0);
      }
      x += adv(ch0) * em;
    });
  });
  tex.userData = { runes, typed };
  return tex;
}
// an arch at s, as wide as the road it spans there (archAt)
function putArch(g, T, s) {
  const o = archAt(T, s), roof = T.route.through ? seaCrown(T, s) : 0;
  if (g.userData.w !== o.w || g.userData.roof !== roof) { Object.assign(g.userData, { w: o.w, roof }); archParts(g, o.w); }
  g.position.set(o.x, o.y, o.z); g.rotation.y = Math.atan2(o.tx, o.tz);
}
function addArch(grp, T, s, text, size = ARCH) {
  const g = new THREE.Group();
  // a kids' map's start and finish an old portal (portalParts), any other arch the banner's
  g.userData = { text, size, w: null, portal: size === ARCH && !!T.route.biomes };
  putArch(g, T, s); grp.add(g);
  return g;
}
// The arches where this ride starts and finishes (the maintainer, 2026-11-29): the start's moved to its line, never left
// standing at the route's own start as well, the one arch of both going with it. A finish of the ride's own (the
// maintainer, 2026-11-30; w.finishM, start-at.js) has its arch there, the start its own.
// Where a ride's lines are along its route, metres: its start's, and its finish's where that is another place -- null
// where the finish is the start's own (no finish named, or one within SAME_PLACE_M of it either way): one line, one
// arch. The arches stand by it, and the mini-map marks it (js/hud.js).
function rideLines(w) {
  const T = w.T, own = w.finishM == null ? null : w.S00 + w.finishM;
  const apart = s => Math.min(((s - w.S0) % T.L + T.L) % T.L, ((w.S0 - s) % T.L + T.L) % T.L);
  return { start: w.S0, finish: own != null && apart(own) >= SAME_PLACE_M ? own : null };
}
function placeArches(w) {
  // a finish at its start's own place shares its arch: two would stand in one another
  const a = w.arches, T = w.T, at = w.S0 + 8, fin = rideLines(w).finish;
  const put = (g, s) => { putArch(g, T, s); g.visible = true; };
  placeControls(w);
  if (fin == null) { put(a.both, at); if (a.start) a.start.visible = a.finish.visible = false; return; }
  a.both.visible = false;
  if (!a.start) { a.start = addArch(scenery, T, at, t('arch.start')); a.finish = addArch(scenery, T, fin, t('arch.finish')); }
  put(a.start, at); put(a.finish, fin);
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
