'use strict';
/* A wooden fishing boat drawn ashore as a show, lm.size [long, wide, high amidships], its bow to +x and its side (+z) to the
   road: its bottom, its sides and the stripe along them of lm.colours, its cabin aft; it lies on a bed of stones behind a low
   wall of them, lm.bed [long, wide, high, [colours], joint]. */
const BOAT_RIBS = 16, BOAT_BANDS = [[0, 0], [.3, .66], [.5, .88], [.78, .97], [.88, 1], [1, 1]], BOAT_PAINT = [0, 0, 1, 2, 1]; // a rib's [height, half breadth], in shares of its own, and the band's colour between two
addObject('boat', (G, lm, T, { figure, stone }) => {
  const [L, W, H] = lm.size, [long, wide, up, stones, joint] = lm.bed, colours = lm.colours.map(c => new THREE.Color(c)), P = [], C = [];
  stone(long, up, wide, stones, joint, 0, 0, 0);
  const rib = i => {
    const u = i / BOAT_RIBS, half = W / 2 * (u < .45 ? .74 + .26 * Math.sin(u / .9 * Math.PI) : Math.cos((u - .45) / 1.1 * Math.PI) ** .7), keel = up + H * .55 * Math.max(0, (u - .78) / .22) ** 2, top = up + H * (1 + .5 * Math.max(0, (u - .35) / .65) ** 2);
    return BOAT_BANDS.map(([y, b]) => [L * (u - .5) + .5 * y * Math.max(0, (u - .7) / .3), keel + (top - keel) * y, half * b]);
  };
  const tri = (c, ...pts) => pts.forEach(p => { P.push(...p); C.push(c.r, c.g, c.b); }), ribs = Array.from({ length: BOAT_RIBS + 1 }, (_, i) => rib(i)), side = ([x, y, z], s) => [x, y, z * s], deck = new THREE.Color('#b9a88a');
  const quad = (c, s, a, b, d, e) => { const q = [a, b, d, e].map(p => side(p, s)); if (s > 0) tri(c, q[0], q[1], q[2], q[0], q[2], q[3]); else tri(c, q[0], q[2], q[1], q[0], q[3], q[2]); };
  for (let i = 0; i < BOAT_RIBS; i++) for (const s of [-1, 1]) {
    BOAT_PAINT.forEach((n, j) => quad(colours[n], s, ribs[i][j], ribs[i + 1][j], ribs[i + 1][j + 1], ribs[i][j + 1]));
    const [a, b] = [ribs[i][4], ribs[i + 1][4]]; quad(deck, s, a, b, [b[0], b[1], 0], [a[0], a[1], 0]);
  }
  BOAT_PAINT.forEach((n, j) => { const [a, b] = [ribs[0][j], ribs[0][j + 1]]; tri(colours[n], side(a, -1), a, b, side(a, -1), b, side(b, -1)); }); // its stern
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })));
  figure(k => {
    const [, sides, stripe] = lm.colours, floor = up + H * .88, bow = ribs[BOAT_RIBS][5];
    k.box(L * .2, 1.25, W * .5, sides, -L * .16, floor, 0); k.box(L * .22, .1, W * .56, stripe, -L * .16, floor + 1.25, 0); k.box(.03, .45, W * .36, '#33414a', -L * .06 + .01, floor + .6, 0);
    k.box(.14, .6, .14, sides, bow[0], bow[1] - .2, 0);
    k.bar([L * .1, floor + .75, 0], [bow[0] - .1, bow[1] + .3, 0], .05, .05, lm.colours[0]); k.box(.05, .8, .05, lm.colours[0], L * .1, floor, 0);
  });
});
