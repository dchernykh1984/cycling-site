'use strict';
/* A penstock as it comes down a valley: a steel tube lm.d metres across in straight runs from one anchor block to the
   next, level or falling, never rising (lm.line: [[latitude, longitude, height of the tube's middle, its block's length
   along it, its block's sides -- four unless given], ...]). lm.d is the one number of its thickness: its rings and their
   legs, its blocks, the trench it lies in where the land is higher than it and the concrete box it goes through under
   the route's road (js/world.js carveRivers, channelsOf) are all worked out from it. */
const PIPE_ROOM_M = 1, PIPE_OVER_M = .5; // beside the tube and under it, in its trench and its boxes
const PIPE_RING_M = 9, PIPE_RING_OUT_M = .15, PIPE_FOOT_M = .35; // from ring to ring; a ring stands so far out of the tube, its legs' feet so far under it
const PIPE_BLOCK_OUT_M = .7, PIPE_BLOCK_OVER_M = .6, PIPE_POUR_M = 6; // a block past the tube either side and over it; a longer one steps down the slope, so long a step
const PIPE_STEP_M = 2, PIPE_BOX_M = 24; // between its trench's points; a box reaches no further from the road's middle than this along the tube
addObject('pipe', (G, lm, T, { land }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z);
  const R = lm.d / 2, steel = 0xb5bcc0, pale = 0xc9cdcd, concrete = 0xa59e92, mats = fairyMaterials();
  mats.lit.shadowSide = mats.inst.shadowSide = THREE.BackSide; // solid: a wall the sun grazes shades itself in ripples else
  const q = lm.line.map(p => ({ ...spotOf(T, p), long: p[3], sides: p[4] || 4 }));
  const runs = q.slice(1).map((b, i) => { const v = new THREE.Vector3(b.x - q[i].x, b.y - q[i].y, b.z - q[i].z); return { from: q[i], L: v.length(), v: v.normalize() }; });
  const mesh = (name, build) => { const m = fairyFigure(build, null, mats).children[0]; m.name = name; G.add(m); };
  mesh('penstock', k => runs.forEach(({ from, L, v }) => k.cyl(R, R, L, steel, from.x - lm.x, from.y, from.z - lm.z, 20, Math.atan2(v.z, v.y), -Math.asin(v.x))));
  mesh('penstock blocks', k => q.forEach((p, i) => {
    const up = runs[Math.max(0, i - 1)].v, down = runs[Math.min(i, runs.length - 1)].v, flat = v => Math.hypot(v.x, v.z), middle = s => p.y + s * (v => v.y / flat(v))(s < 0 ? up : down);
    const n = p.sides > 4 ? 1 : Math.ceil(p.long / PIPE_POUR_M), long = p.long / n, wide = p.sides > 4 ? long : lm.d + 2 * PIPE_BLOCK_OUT_M, r = Math.hypot(long, wide) / 2;
    for (let j = 0; j < n; j++) {
      const s = (j + .5) * long - p.long / 2, v = n === 1 ? up.clone().add(down) : s < 0 ? up : down, x = p.x + v.x / flat(v) * s, z = p.z + v.z / flat(v) * s, turn = Math.atan2(v.x, v.z);
      const top = R + Math.max(middle(s) + PIPE_BLOCK_OVER_M, middle(s - long / 2) + .15), foot = lowestUnder(land, { min: { x: x - r, z: z - r }, max: { x: x + r, z: z + r } }) - .5;
      if (p.sides === 4) { k.box(wide, top - foot, long, concrete, x - lm.x, foot, z - lm.z, turn); continue; }
      for (const [half, y] of [[long / 2, top], [long / 2 + 1, p.y - R - 1]]) { // and a wider step at its foot, a metre under the tube
        const a = Math.PI / p.sides, out = half / Math.cos(a), ring = Array.from({ length: p.sides }, (_, m) => [Math.cos((2 * m + 1) * a) * out, Math.sin((2 * m + 1) * a) * out]);
        k.slab(ring, y - foot, concrete, x - lm.x, (y + foot) / 2, z - lm.z, turn, -Math.PI / 2);
      }
    }
  }));
  // its supports: a ring with a leg down either side to a plate on a concrete foot, PIPE_RING_M apart at most between two
  // blocks; one that would stand in a river the tube goes over stands at its nearer bank
  const river = roadsNear(T, (T.route.water || []).filter(w => w.pts)), aside = Array.from({ length: 120 }, (_, k) => (k % 2 ? -1 : 1) * Math.ceil(k / 2) * .25);
  const stands = runs.flatMap(({ from, L, v }, i) => {
    const s0 = q[i].long / 2, free = L - s0 - q[i + 1].long / 2, n = Math.ceil(free / PIPE_RING_M);
    return Array.from({ length: Math.max(0, n) }, (_, j) => {
      const even = s0 + free * (j + .5) / n, s = even + (aside.find(d => !river(from.x + v.x * (even + d), from.z + v.z * (even + d), R + PIPE_FOOT_M)) || 0);
      return { v, at: new THREE.Vector3(from.x + v.x * s, from.y + v.y * s, from.z + v.z * s) };
    });
  });
  const ring = fairyModel(k => { // lying across the tube: its own length along y, up along z
    k.lathe([[R, -.14], [R + PIPE_RING_OUT_M, -.14], [R + PIPE_RING_OUT_M, .14], [R, .14]], pale, 0, 0, 0, 16);
    for (const a of [-1, 1]) { k.box(.25, .4, R + PIPE_FOOT_M, pale, a * (R + .1), -.2, -(R + PIPE_FOOT_M) / 2); k.box(.6, .7, .1, pale, a * (R + .1), -.35, -R - PIPE_FOOT_M + .05); }
  })[0].lit;
  const rings = new THREE.InstancedMesh(ring, mats.inst, stands.length), feet = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, -.5, 0), new THREE.MeshLambertMaterial({ color: concrete }), 2 * stands.length);
  const M = new THREE.Matrix4(), X = new THREE.Vector3(), Z = new THREE.Vector3(), P = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  stands.forEach(({ v, at }, i) => {
    X.crossVectors(v, up).normalize(); Z.crossVectors(X, v);
    rings.setMatrixAt(i, M.makeBasis(X, v, Z).setPosition(at.x - lm.x, at.y, at.z - lm.z));
    for (const a of [0, 1]) {
      P.copy(at).addScaledVector(X, (a ? 1 : -1) * (R + .1)).addScaledVector(Z, -R - PIPE_FOOT_M);
      const h = P.y - Math.min(land(P.x, P.z), at.y - R - PIPE_OVER_M) + .5;
      feet.setMatrixAt(2 * i + a, M.makeRotationY(Math.atan2(v.x, v.z)).scale(new THREE.Vector3(.8, h, 1)).setPosition(P.x - lm.x, P.y, P.z - lm.z));
    }
  });
  rings.name = 'penstock rings'; feet.name = 'penstock feet'; G.add(rings, feet);
}, (lm, T) => {
  const q = along(lm.line.map(p => spotOf(T, p)), PIPE_STEP_M), under = q.map(p => routeGap(T, p.x, p.z) < T.route.width / 2), near = PIPE_BOX_M / PIPE_STEP_M;
  const bed = q.map((p, i) => ({ ...p, y: p.y - lm.d / 2 - PIPE_OVER_M, byBridge: under.slice(Math.max(0, i - near), i + near).some(Boolean) }));
  return { of: lm.of || lm, w: lm.d + 2 * PIPE_ROOM_M, q, bed: () => Object.assign(bed.map(p => ({ ...p })), { under: true }) };
});
