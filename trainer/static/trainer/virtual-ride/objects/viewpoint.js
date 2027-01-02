'use strict';
/* What stands at a viewpoint beside the road's lay-by there (js/roadside.js "edges"): a concrete slab level with the road where
   the path down begins (lm.slab, its four corners, clockwise from above), a steel handrail from it (lm.handrail: its two posts, then the place its
   bar comes down to), the path of trodden earth (lm.path, a line), gazebos (lm.gazebos, [latitude, longitude, metres square,
   the roof's colour] each, open to the road), what is left of an old building's footings (lm.footings, a line each) and
   bins (lm.bins). */
const VIEWPOINT = { path: 1.5, step: .75, up: .05, bar: .07, concrete: 0x9c978c, earth: 0x8d8069, dark: 0x35383a, wood: 0x6d5a44, bin: 0x1f7d6b, lid: 0x17574c };
addObject('viewpoint', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), V = VIEWPOINT, zero = { x: 0, y: 0, z: 0 }, high = (x, z) => land(lm.x + x, lm.z + z);
  // the turn of a front to the road, and the highest land under a floor of w by w metres
  const facing = p => { const o = sampleAt(T, routeNearest(T, lm.x + p.x, lm.z + p.z).s, {}); return Math.atan2(o.x - lm.x - p.x, o.z - lm.z - p.z); };
  const over = (p, w) => Math.max(...[-.5, 0, .5].flatMap(i => [-.5, 0, .5].map(j => high(p.x + i * w, p.z + j * w))));
  // the slab lies in the road's own plane, its body down in the bank
  const P = [], I = [], road = p => routeAcross(T, lm.x + p.x, lm.z + p.z).y + ROAD_LIFT_M + V.up, slab = lm.slab.map(at).map(p => ({ ...p, y: road(p), foot: Math.min(p.y, road(p)) - SIGHT_ROOT_M }));
  slab.forEach((p, i) => { const q = slab[(i + 1) % 4], n = P.length / 3; P.push(p.x, p.y, p.z, q.x, q.y, q.z, q.x, q.foot, q.z, p.x, p.foot, p.z); I.push(n, n + 1, n + 2, n, n + 2, n + 3); });
  // its top turned up: turned down, it shaded itself in stripes in the app
  const n = P.length / 3; slab.forEach(p => P.push(p.x, p.y, p.z)); I.push(n, n + 2, n + 1, n, n + 3, n + 2);
  meshOf(G, P, I, new THREE.MeshLambertMaterial({ color: V.concrete, side: THREE.DoubleSide }), 'slab');
  // the path on the land, its middle a row of its own; the app keeps its grass off it as off a road
  const Q = [], J = []; band(Q, J, along(lm.path.map(at), V.step), V.path / 2, p => high(p.x, p.z) + V.up, p => high(p.x, p.z) + V.up); faceUp(Q, J);
  meshOf(G, Q, J, laidOver(new THREE.MeshLambertMaterial({ color: V.earth }), 1), 'grounds').userData.of = 'gravel';
  (T.roadsDrawn = T.roadsDrawn || []).push({ w: V.path, pts: lm.path });
  const [a, b, end] = lm.handrail.map(at).map((p, i) => ({ ...p, y: i < 2 ? road(p) : p.y }));
  part('handrail', zero, 0, k => {
    [[a, 1], [b, 1], [end, .3]].forEach(([p, h]) => k.box(V.bar, h + SIGHT_ROOT_M, V.bar, V.dark, p.x, p.y - SIGHT_ROOT_M, p.z));
    k.bar([a.x, a.y + 1, a.z], [b.x, b.y + 1, b.z], V.bar, V.bar, V.dark); k.bar([b.x, b.y + 1, b.z], [end.x, end.y + .3, end.z], V.bar, V.bar, V.dark);
  }, false);
  lm.gazebos.forEach(([lat, lon, w, roof]) => { const p = at([lat, lon]); part('gazebo', { ...p, y: over(p, w) }, facing(p), (k, root) => gazeboShapes(k, root, w, roof)); });
  lm.footings.forEach(line => {
    const [p, q] = line.map(at), L = Math.hypot(q.x - p.x, q.z - p.z), mid = { x: (p.x + q.x) / 2, z: (p.z + q.z) / 2 };
    part('footing', { ...mid, y: Math.max(p.y, q.y) }, Math.atan2(p.z - q.z, q.x - p.x), (k, root) => {
      k.box(L, .14 + root, 1.1, V.concrete, 0, -root, 0); k.box(L, .36 + root, .18, V.concrete, 0, -root, -.46); [-1, 1].forEach(s => k.box(.45, .48 + root, 1.1, V.concrete, s * (L / 2 - .22), -root, 0));
    });
  });
  lm.bins.forEach(place => { const p = at(place); part('bin', p, facing(p), (k, root) => { k.box(.8, .9 + root, .7, V.bin, 0, -root, 0); k.box(.92, .2, .8, V.bin, 0, .78, 0); k.box(.96, .05, .84, V.lid, 0, .98, 0); }); });
});
// a gazebo w metres square: a floor, four posts under a low roof of four slopes, a bench and a rail along all its sides but
// the front (+z)
function gazeboShapes(k, root, w, roof) {
  const V = VIEWPOINT, half = w / 2, out = half + .45, up = .75, slope = Math.hypot(out, up);
  k.box(w + .3, .12 + root, w + .3, V.concrete, 0, -root, 0);
  for (let n = 0; n < 4; n++) {
    const a = n * Math.PI / 2, x = Math.sin(a), z = Math.cos(a), side = (off, y, wide, h, d, c) => k.box(wide, h, d, c, x * off, y, z * off, a);
    k.box(.12, 2.25, .12, V.dark, half * (x + z), 0, half * (z - x));
    k.slab([[-out, 0], [out, 0], [0, slope]], .06, roof, x * out, 2.25, z * out, a, -Math.asin(out / slope)); side(half, 2.15, w, .12, .1, V.dark);
    if (n) { side(half - .25, .42, w - .2, .06, .4, V.wood); side(half, .55, w, .09, .05, V.wood); side(half, .85, w, .09, .05, V.wood); }
  }
}
