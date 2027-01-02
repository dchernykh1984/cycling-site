'use strict';
/* A mobile phone mast: a three-sided lattice tower lm.h tall (30 m unless given), narrowing to its top -- drawn as
   its lines, which stay a pixel wide however far it stands, as the TV tower's do -- its three antennas and a dish
   there over a platform, and at its foot a fenced compound with its equipment cabinets. A television tower stands on a
   wider foot, lm.foot, and from lm.tube.from of its height up is a tube lm.tube.r metres thick in bands of lm.tube.c, from
   the foot of it up, with none of the rest; lm.bare: its lattice alone; lm.c the lattice's colour. A great one seen from far is four-sided, of bars as
   thick as life's, lm.wide [at its foot, at its top] metres across and painted in bands of lm.bands, its foot's first: by
   lines a pixel wide it was a thin grey needle. */
const MAST_FOOT_R = 1.45, MAST_TOP_R = .45, MAST_COMPOUND = 9, MAST_PANEL_M = 3.5, MAST_LEG_M = .36, MAST_BRACE_M = .17;
addObject('mast', (G, lm, T, { lam, box, cyl, figure, sink }) => {
  const H = lm.h || 30;
  if (lm.bands) {
    const [foot, top] = lm.wide, n = Math.round(H / MAST_PANEL_M), half = y => (foot + (top - foot) * y / H) / 2;
    figure(k => {
      for (let i = 0; i < n; i++) {
        const low = i ? H * i / n : -sink, high = H * (i + 1) / n, a = half(low), b = half(high), c = lm.bands[Math.floor(i * lm.bands.length / n)];
        // a corner and the next one round
        for (const [x, z, u, v] of [[-1, -1, 1, -1], [1, -1, 1, 1], [1, 1, -1, 1], [-1, 1, -1, -1]]) {
          k.bar([x * a, low, z * a], [x * b, high, z * b], MAST_LEG_M, MAST_LEG_M, c);
          for (const [from, to] of [[[x * a, low, z * a], [u * b, high, v * b]], [[u * a, low, v * a], [x * b, high, z * b]], [[x * b, high, z * b], [u * b, high, v * b]]]) k.bar(from, to, MAST_BRACE_M, MAST_BRACE_M, c);
        }
      }
    });
    return;
  }
  const steel = new THREE.MeshLambertMaterial({ color: lm.c || 0x5f666c, wireframe: true }); // dark against the sky
  const lattice = lm.tube ? H * lm.tube.from : H;
  const tower = new THREE.Mesh(new THREE.CylinderGeometry(lm.tube ? lm.tube.r * 1.5 : MAST_TOP_R, lm.foot || MAST_FOOT_R, lattice + sink, lm.tube ? 4 : 3, Math.round(lattice / 2), true), steel);
  tower.position.y = (lattice - sink) / 2; G.add(tower);
  if (lm.tube) {
    const each = (H - lattice) / lm.tube.c.length; cyl(lm.tube.r * 2, lm.tube.r * 2, .4, 0x9aa0a6, 0, lattice - .4, 0, 8);
    lm.tube.c.forEach((c, i) => cyl(lm.tube.r * (i > lm.tube.c.length / 2 ? .6 : 1), lm.tube.r * (i > lm.tube.c.length / 2 ? .6 : 1), each, lam(c), 0, lattice + each * i, 0, 10));
    return;
  }
  if (lm.bare) return;
  // the antennas round its top, each turned out from the tower; the platform under them; a dish below
  for (let k = 0; k < 3; k++) {
    const a = k * 2 * Math.PI / 3, panel = box(.35, 2.2, .14, 0xeeeeea, Math.sin(a) * (MAST_TOP_R + .5), H - 2.6, Math.cos(a) * (MAST_TOP_R + .5));
    panel.rotation.y = a;
  }
  cyl(MAST_TOP_R + .8, MAST_TOP_R + .8, .15, 0x9aa0a6, 0, H - 3, 0, 6);
  cyl(.55, .55, .25, 0xeeeeea, MAST_TOP_R + .3, H - 6.5, 0, 14).rotation.z = Math.PI / 2;
  // the compound: two cabinets and a wire fence round it
  const white = lam(0xe6e6e0);
  box(2.4, 2.3, 1.3, white, -2.6, 0, -2.4); box(2.4, 2.3, 1.3, white, -2.6, 0, -.6);
  const fence = new THREE.MeshLambertMaterial({ color: 0x8d9296, wireframe: true }), half = MAST_COMPOUND / 2;
  [[0, -half, 0], [0, half, 0], [-half, 0, Math.PI / 2], [half, 0, Math.PI / 2]].forEach(([x, z, turn]) => {
    const side = new THREE.Mesh(new THREE.PlaneGeometry(MAST_COMPOUND, 2, 9, 2), fence);
    side.position.set(x, 1, z); side.rotation.y = turn; G.add(side);
  });
});
