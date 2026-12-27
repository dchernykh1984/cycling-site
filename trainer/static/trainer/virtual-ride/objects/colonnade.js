'use strict';
/* A park's colonnade along an arc, its front to the arc's middle: lm.centre, lm.R and lm.arc, the bearings from that
   middle its first and its last end stand at. A gate in its midst (lm.gate, metres wide and tall) with a round arch and
   gilded lattice under a cornice that spreads upwards, a flag waving over it; a pavilion of paired columns either side of it and
   at each end (lm.pavilion, metres wide), between them lm.columns free columns a side; one entablature over them all,
   lm.h to its top. Its foot, a wall before the gate and the lamps' posts are of granite (lm.granite, its colour). */
const COLONNADE = { stone: 0xe6e0d0, shade: 0xcfc7b4, gold: 0xc9a24b, niche: 0xd8bf86, dark: 0x4a4136, flag: '#35b5c6', beam: 2.7, deep: 3.6, plinth: .8 };
addObject('colonnade', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), C = COLONNADE, c = at(lm.centre), R = lm.R, half = (lm.arc[1] - lm.arc[0]) / 2 * Math.PI / 180 * R;
  const mid = (lm.arc[0] + lm.arc[1]) / 2 * Math.PI / 180, on = a => { const b = mid + a / R; return { x: c.x + Math.sin(b) * R, z: c.z - Math.cos(b) * R }; }; // a metres along it from its midst, to the right of who looks at its front
  const middle = on(0), ends = Array.from({ length: 25 }, (_, i) => on(half * (i / 12 - 1)));
  const level = Math.max(...ends.map(p => land(lm.x + p.x, lm.z + p.z)));
  // its own metres: x along the chord to the right, z to the front, y over its floor
  const park = part('colonnade', { ...middle, y: level }, Math.atan2(c.x - middle.x, c.z - middle.z), (k, root) => {
    const [gw, gh] = lm.gate, pw = lm.pavilion, H = lm.h, B = H - C.beam, spot = (a, out = 0) => { const f = a / R; return [(R - out) * Math.sin(f), R - (R - out) * Math.cos(f), -f]; };
    const box = (a, out, w, h, d, colour, y) => { const [x, z, ry] = spot(a, out); k.box(w, h, d, colour, x, y, z, ry); };
    const column = (a, out, r, foot, top) => { const [x, z, ry] = spot(a, out); k.cyl(r, r * .84, top - foot - .55, C.stone, x, foot + .25, z, 9); k.box(r * 2.5, .28, r * 2.5, C.shade, x, foot, z, ry); k.cyl(r * .9, r * 1.35, .42, C.gold, x, top - .5, z, 8); };
    // a stretch from a0 to a1, in pieces that follow the arc
    const run = (a0, a1, h, d, colour, y) => { const n = Math.max(1, Math.round((a1 - a0) / 6)), w = (a1 - a0) / n; for (let i = 0; i < n; i++) box(a0 + w * (i + .5), 0, w * (1 + d / 2 / R) + .02, h, d, colour, y); };
    run(-half, half, root, C.deep + 1.2, lm.granite, -root); run(-half, half, C.plinth, C.deep + .8, C.shade, 0); // on a terrace of granite where the land falls away
    [-1, 1].forEach(s => {
      const near = gw / 2 + pw, far = half - pw, step = (far - near) / (lm.columns + 1), [a0, a1] = s < 0 ? [-half, -gw / 2] : [gw / 2, half];
      run(a0, a1, C.beam * .62, C.deep - .6, C.stone, B); run(a0, a1, C.beam * .18, C.deep, C.shade, B + C.beam * .62); run(a0, a1, C.beam * .2, C.deep + .7, C.stone, B + C.beam * .8);
      for (let i = 1; i <= lm.columns; i++) column(s * (near + step * i), 0, .5, C.plinth, B);
      [gw / 2 + pw / 2, half - pw / 2].forEach(a => { // a pavilion: a pair of columns each side of a niche with a round opening and an urn
        box(s * a, 0, pw, C.beam + .5, C.deep + 1.6, C.stone, B); box(s * a, 0, pw + .9, .5, C.deep + 2.6, C.stone, H + .4);
        [-1, 1].forEach(q => [.42, .29].forEach(f => column(s * a + q * pw * f, C.deep / 2, .5, C.plinth, B)));
        box(s * a, -.2, pw * .46, B - C.plinth, .5, C.niche, C.plinth); const [x, z, ry] = spot(s * a, .15); k.cyl(1.15, 1.15, .1, C.dark, x, B - 1.8, z, 14, Math.PI / 2, 0); k.torus(1.2, .1, C.gold, x, B - 1.8, z + .1, Math.PI * 2, 0, ry);
        const [ux, uz] = spot(s * a, 1.6); k.box(.9, 1, .9, lm.granite, ux, C.plinth, uz, ry); k.lathe([[.2, 0], [.5, .45], [.42, .9], [.55, 1.05]], C.shade, ux, C.plinth + 1, uz, 8);
      });
    });
    // the gate: a wall with the arch cut out of it, columns before it, a cornice in four steps
    const r = gw * .18, spring = B - 1.4, top = gh - 3, deep = C.deep + 3, front = deep / 2, arch = Array.from({ length: 13 }, (_, i) => [Math.cos(Math.PI * i / 12) * r, spring + Math.sin(Math.PI * i / 12) * r]);
    k.slab([[-gw / 2, -root], [-gw / 2, top], [gw / 2, top], [gw / 2, -root], [r, -root], ...arch, [-r, -root]], deep, C.stone, 0, 0, 0);
    [0, 1, 2, 3].forEach(i => k.box(gw + .5 + i * .95, (gh - top) / 4 + .01, deep + .5 + i * .95, i === 0 ? C.gold : C.stone, 0, top + (gh - top) / 4 * i, 0));
    k.torus(r + .2, .22, C.gold, 0, spring, front, Math.PI, 0, 0, 0, 18); [-1, 1].forEach(s => { k.box(.4, spring, .4, C.gold, s * (r + .2), 0, front); k.torus(gw * .085, .1, C.gold, s * gw * .33, top - 2.4, front + .02); });
    [-1, 1].forEach(s => [.27, .42].forEach(f => { k.cyl(.55, .46, B - C.plinth - .8, C.stone, s * gw * f, C.plinth + .25, front + .7, 9); k.cyl(.5, .74, .5, C.gold, s * gw * f, B - .55, front + .7, 8); k.box(1.4, .3, 1.4, C.shade, s * gw * f, C.plinth, front + .7); }));
    [-1, 1].forEach(s => k.box(gw * .27, 1.1, 1.7, C.stone, s * gw * .345, B - .05, front + .6)); // what those columns carry
    [r * .96, r * .62, r * .3].forEach(q => k.torus(q, .09, C.gold, 0, spring + .1, 0, Math.PI * 2, 0, 0, 0, 16)); [-2, -1, 0, 1, 2].forEach(i => k.box(.1, spring + Math.sqrt(1 - (i * .36) ** 2) * r, .1, C.gold, i * r * .36, 0, 0)); // the lattice in its arch
    k.torus(1.5, .16, C.gold, 0, gh, 0, Math.PI); [-1, 1].forEach(s => { k.torus(1, .13, C.gold, s * 2.5, gh, 0, Math.PI); k.torus(.6, .1, C.gold, s * 4, gh, 0, Math.PI); }); k.ball(.45, C.gold, 0, gh + 1.7, 0); // scrolls over it
    k.cyl(.07, .05, 5, C.shade, 0, gh, -.6, 5);
    // the granite wall before it, steps either side, lamps with three globes
    k.box(gw + 6, 2.2 + root, .8, lm.granite, 0, -root - .6, front + 7); k.box(gw + 6.6, .25, 1.2, C.dark, 0, 1.6, front + 7);
    [-1, 1].forEach(s => { for (let i = 0; i < 5; i++) k.box(8, .3 + root, 1.1, C.shade, s * (gw / 2 + 8), -root - .3 * (i + 1) + .55, front + 3 + i * 1.1); });
    [-1, 1].forEach(s => [16, 27, 38, 49].forEach(a => { const [x, z] = spot(s * a, 9.5); k.box(.9, 1.6 + root, .9, lm.granite, x, -root - .4, z); k.cyl(.26, .14, 3.4, C.shade, x, 1.2, z, 6); [[0, .55], [-.6, 0], [.6, 0]].forEach(([d, u]) => k.ball(.27, 0xf6f3e4, x + d, 4.7 + u, z, 1, 1, 1, 6)); k.box(1.2, .08, .08, C.dark, x, 4.45, z); }));
  });
  G.userData.tick = sightFlag(park, 3, 1.5, .05, lm.gate[1] + 3.4, -.6, 0, (g, w, h) => { g.fillStyle = C.flag; g.fillRect(0, 0, w, h); });
  G.userData.tick(0);
});
