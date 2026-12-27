'use strict';
/* A boiler house's or a power station's chimneys: lm.stacks, [latitude, longitude, height, metres across at its foot]
   each, banded by turns in the colours of lm.bands, the first on top, lm.band metres each, over a shaft of lm.c. With
   lm.smoke -- the wind that carries it, [east, south] metres a second -- they smoke, by the site's time, the same for
   every rider (userData.tick, js/loop.js; the maintainer, 2026-12-27): puffs out of each mouth that rise, bend over with
   the wind, swell and thin; the desktop app's own on high (userData.smoke, desktop/page/puffs.js). */
// at once over each chimney; how long one lasts; how high over the mouth it ends; its size at first and at last, in
// parts of the mouth's half width
const STACK_SMOKE = { puffs: 14, life: 45, up: 45, size: [1.1, 9], c: 0xe9e5dc };
addObject('chimneys', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), mouths = [];
  lm.stacks.forEach(([lat, lon, h, d]) => {
    const p = at([lat, lon]), wide = y => d / 2 * (1 - .42 * y / h); // narrower upwards
    mouths.push([p.x, p.y + h, p.z, wide(h)]);
    part('chimney', p, 0, (k, root) => {
      const cuts = [h]; lm.bands.forEach(() => cuts.push(cuts[cuts.length - 1] - lm.band));
      const from = Math.max(0, cuts[cuts.length - 1]);
      k.cyl(wide(0), wide(from), from + root, lm.c, 0, -root, 0, 14);
      lm.bands.forEach((c, i) => { const y = Math.max(0, cuts[i + 1]); if (cuts[i] > y) k.cyl(wide(y), wide(cuts[i]), cuts[i] - y, c, 0, y, 0, 14); });
      cuts.slice(1).filter(y => y > 0).forEach(y => k.cyl(wide(y) + .9, wide(y) + .9, .25, 0x55585a, 0, y, 0, 14)); k.cyl(wide(h) + .15, wide(h) + .15, .8, 0x4c4644, 0, h - .5, 0, 14); // the galleries round it, its lip
    });
  });
  if (!lm.smoke) return;
  const S = STACK_SMOKE, [east, south] = lm.smoke, ball = new THREE.IcosahedronGeometry(1, 1), M = new THREE.Matrix4();
  // one mesh of a ball over each chimney for each puff: as many to draw for three chimneys as for one
  const puffs = Array.from({ length: S.puffs }, () => {
    const m = new THREE.InstancedMesh(ball, new THREE.MeshLambertMaterial({ color: S.c, transparent: true, depthWrite: false }), mouths.length);
    m.name = 'smoke'; m.frustumCulled = false; G.add(m); return m;
  });
  G.userData.smoke = { mouths, wind: lm.smoke, ...S };
  G.userData.tick = t => puffs.forEach((m, i) => {
    mouths.forEach(([x, y, z, r], k) => {
      const f = ((t / S.life + (i + k * .37) / S.puffs) % 1 + 1) % 1, on = S.life * f ** 1.5, s = r * (S.size[0] + (S.size[1] - S.size[0]) * f); // up at first, ever more with the wind
      m.setMatrixAt(k, M.makeScale(s, s * .8, s).setPosition(x + east * on, y + S.up * f ** .6, z + south * on));
      if (!k) m.material.opacity = .62 * (1 - f) * Math.min(1, f * 12);
    });
    m.instanceMatrix.needsUpdate = true;
  });
  G.userData.tick(0);
});
