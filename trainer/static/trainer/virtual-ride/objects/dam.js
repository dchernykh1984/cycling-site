'use strict';
/* An earth dam across a gorge, along its crest as OpenStreetMap draws it (lm.crest, [[latitude, longitude], ...]),
   lm.h metres over the ground at its place: a crest lm.wide metres wide (DAM_CREST unless given), its faces falling
   at two to one to the gorge's floor and running lm.into metres into its walls (DAM_INTO_WALLS unless given) --
   drawn only where it stands over the land -- a road along the crest between parapets, and a stair up the middle of the face towards the route, in flights between
   landings: lm.stair, [so many metres off the crest its foot is, so many along it from its middle], none where it is false (Medeu's
   has one, Big Almaty Lake's none); lm.terraces: benches along that face, [metres off the crest, from, to along it] each. A dam the land's heights know already (Medeu's, in
   SRTM) is a few metres high over them, its stair and its terraces on the land: 150 m high over its own slope in the relief, it
   hung there as a sheet with a black underside (the maintainer's ride, #802). Its faces fall at lm.slope to one
   (DAM_SLOPE unless given), drawn every lm.step metres (DAM_STEP). lm.c: its faces'
   colour, a rockfill's (grassed earth unless given). The dam below Ayusai, which the route climbs in hairpins, is the
   land's own: objects/spillway.js. */
const TERRACE_M = 7, DAM_SLOPE = 2, DAM_CREST = 50, DAM_STEP = 8, DAM_INTO_WALLS = 160;
addObject('dam', (G, lm, T, { lam, box, land }) => {
  G.userData.spread = true; // it lies on the land it crosses, its surface a metre under it wherever it is not over it
  const ends = [lm.crest[0], lm.crest[lm.crest.length - 1]].map(p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; });
  let ux = ends[1][0] - ends[0][0], uz = ends[1][1] - ends[0][1]; const len = Math.hypot(ux, uz) || 1; ux /= len; uz /= len;
  // the face towards the route's end, where the stair climbs
  const o = sampleAt(T, T.L, {}), nx0 = -uz, nz0 = ux, toward = (o.x - lm.x) * nx0 + (o.z - lm.z) * nz0 > 0 ? 1 : -1, nx = nx0 * toward, nz = nz0 * toward;
  const mx = (ends[0][0] + ends[1][0]) / 2, mz = (ends[0][1] + ends[1][1]) / 2, H = lm.h || 150, y0 = G.position.y, CREST = lm.wide || DAM_CREST;
  const put = (a, b) => [mx + ux * a + nx * b, mz + uz * a + nz * b]; // a along the crest, b out towards the route
  const ground = (a, b) => { const [x, z] = put(a, b); return land(lm.x + x, lm.z + z) - y0; };
  const SLOPE = lm.slope || DAM_SLOPE, STEP = lm.step || DAM_STEP;
  const face = b => H - Math.max(0, Math.abs(b) - CREST / 2) / SLOPE;
  // the dam as a surface over the land: its height where it stands over the ground, a metre under the ground elsewhere
  const half = len / 2 + (lm.into != null ? lm.into : DAM_INTO_WALLS), wide = CREST / 2 + SLOPE * H + 40, na = Math.ceil(2 * half / STEP), nb = Math.ceil(2 * wide / STEP);
  const pos = [], col = [], idx = [], c = new THREE.Color(), earth = new THREE.Color(lm.c || 0x7d8456), top = new THREE.Color(0xa9a48a);
  for (let i = 0; i <= na; i++) for (let j = 0; j <= nb; j++) {
    const a = -half + 2 * half * i / na, b = -wide + 2 * wide * j / nb, g = ground(a, b), y = face(b), [x, z] = put(a, b);
    pos.push(x, y > g ? y : g - 1, z); c.copy(Math.abs(b) <= CREST / 2 ? top : earth); col.push(c.r, c.g, c.b);
  }
  // wound to face up whichever face is towards the route: turned the other way, Ayusai's lay dark, lit from beneath
  for (let i = 0; i < na; i++) for (let j = 0; j < nb; j++) { const p = i * (nb + 1) + j, q = p + nb + 1; if (toward > 0) idx.push(p, p + 1, q, q, p + 1, q + 1); else idx.push(p, q, p + 1, q, q + 1, p + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.setIndex(idx); g.computeVertexNormals(); G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })));
  const along = Math.atan2(ux, uz), crestY = H + .5;
  // the crest's road between its parapets, as long as the crest OpenStreetMap draws
  [[0, 14, 1, 0x8f8c84], [-7.5, 1, 1.2, 0xe6e3dc], [7.5, 1, 1.2, 0xe6e3dc]].forEach(([b, w, h, cl]) => {
    const [x, z] = put(0, b), m = box(w, h, len, cl, x, crestY, z); m.rotation.y = along;
  });
  if (!lm.stair) return;
  const over = (a, b) => Math.max(face(b), ground(a, b)), P = [];
  // a terrace is level across, its outer edge a bank down to the slope
  (lm.terraces || []).forEach(([b, from, to]) => {
    for (let a = from; a < to; a += 12) {
      const [q, r] = [a, a + 12].map(a => { const y = over(a, b - TERRACE_M / 2) + .2; return [[b - TERRACE_M / 2, y], [b + TERRACE_M / 2, y], [b + TERRACE_M / 2 + 1.5, over(a, b + TERRACE_M / 2 + 1.5) - .5]].map(([b, y]) => { const [x, z] = put(a, b); return [x, y, z]; }); });
      for (let k = 0; k < 2; k++) P.push(q[k], q[k + 1], r[k], r[k], q[k + 1], r[k + 1]);
    }
  });
  if (P.length) {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P.flat(), 3)); g.computeVertexNormals();
    G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: 0xa39d8e, side: THREE.DoubleSide })));
  }
  // the stair: flights up the face to the crest, a landing between each two
  const [from, beside] = lm.stair, FLIGHTS = 12, run = (from - CREST / 2) / FLIGHTS, steps = lam(0xb9b5aa), pale = lam(0xe6e3dc), turn = Math.atan2(nx, nz);
  for (let k = 0; k < FLIGHTS; k++) {
    const b0 = from - k * run, b1 = b0 - run + 6, ya = over(beside, b0), yb = over(beside, b1), span = Math.hypot(b0 - b1, yb - ya);
    [[0, 8, steps, .8], [-6, 2.5, pale, 1], [6, 2.5, pale, 1]].forEach(([side, w, mat, lift]) => {
      const [x, z] = put(beside + side, (b0 + b1) / 2), m = new THREE.Mesh(new THREE.BoxGeometry(w, 1.2, span), mat);
      m.position.set(x, (ya + yb) / 2 + lift, z); m.rotation.order = 'YXZ'; m.rotation.y = turn; m.rotation.x = Math.atan2(yb - ya, b0 - b1); G.add(m);
    });
    const [lx, lz] = put(beside, b1 - 3), landing = box(12, 1, 6, steps, lx, over(beside, b1 - 3), lz); landing.rotation.y = turn;
  }
});
