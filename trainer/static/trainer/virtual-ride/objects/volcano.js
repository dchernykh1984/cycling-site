'use strict';
/* A kids' map's volcano (maps/fairyland), lm.h metres high and lm.r across its foot: brown lower slopes, a dark cone over
   them, lava running down it and glowing in its crater, smoke rising from it all the time (userData.tick, js/fairy.js)
   -- seen from afar ("far": true). */
const VOLCANO_PUFFS = 10, VOLCANO_RISE_S = 14;
// its outline, from the foot up, in parts of its foot's radius and of its height: the lower slopes to KNEE, the cone
// over them to the crater's rim, and the crater
const VOLCANO_KNEE = [.45, .38], VOLCANO_CONE = [[.26, .7], [.14, 1], [.1, .93], [0, .9]];
addObject('volcano', (G, lm, T, { sink }) => {
  const h = lm.h || 300, r = lm.r || 700, mats = fairyMaterials(), at = ([a, b]) => [a * r, b * h];
  G.userData.volcano = { r, h, sink }; // its size, for the desktop app's own cone (desktop/page/volcano.js)
  G.add(fairyFigure(k => {
    k.lathe([[r * 1.02, -sink - 4], [r, 0], [r * .72, h * .12], at(VOLCANO_KNEE)], 0x5a4a3c, 0, 0, 0, 40);
    k.lathe([at(VOLCANO_KNEE), ...VOLCANO_CONE.map(at)], 0x2c2522, 0, 0, 0, 40);
    k.glow(() => {
      k.disc(r * .1, 0xff6a00, 0, h * .93 + .5, 0, 24); k.disc(r * .06, 0xffc21f, 0, h * .93 + 1, 0, 20);
      // lava down the cone, each stream a run of glowing pieces from the rim, lying on the cone's surface
      const line = [[.146, .985], [.2, .85], [.272, .68], [.367, .52], VOLCANO_KNEE];
      for (let i = 0; i < 6; i++) {
        const a = i * 1.07 + .3, pts = line.slice(0, 3 + i % 3);
        for (let j = 0; j + 1 < pts.length; j++) {
          const [r0, y0] = at(pts[j]), [r1, y1] = at(pts[j + 1]), len = Math.hypot(r1 - r0, y0 - y1);
          k.box(r * .025 * (1 - j * .15), len, 3, j ? 0xff5a00 : 0xff8a1f, Math.sin(a) * r1, y1, Math.cos(a) * r1, a, -Math.atan2(r1 - r0, y0 - y1), 0);
        }
      }
    });
  }, null, mats));
  // smoke: puffs rising from the crater, growing and thinning as they go, one after another
  const puffs = [];
  for (let i = 0; i < VOLCANO_PUFFS; i++) {
    const m = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 1), new THREE.MeshLambertMaterial({ color: 0x8a8580, transparent: true, depthWrite: false }));
    G.add(m); puffs.push(m);
  }
  G.userData.tick = t => puffs.forEach((m, i) => {
    const f = ((t / VOLCANO_RISE_S + i / VOLCANO_PUFFS) % 1 + 1) % 1, s = r * (.05 + f * .22);
    m.position.set(Math.sin(i * 2.1) * r * .03 + f * r * .25, h + f * h * .9, Math.cos(i * 2.1) * r * .03);
    m.scale.setScalar(s); m.material.opacity = .75 * (1 - f) * Math.min(1, f * 8);
  });
  G.userData.tick(0);
});
