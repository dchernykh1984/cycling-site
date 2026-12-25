'use strict';
/* Wild sheep kept behind a fence on a wooded slope: a fence of steel tubes and mesh round lm.pts, [[latitude, longitude], ...],
   lm.h metres high and lm.c (js/roadside.js addEdges), a hut lm.hut, { at, size [w, h, d], rot, c }, and mouflons at
   lm.herd, [[latitude, longitude, bearing], ...], lm.coat their coat: every other one a ram with his curved horns. */
addObject('enclosure', (G, lm, T, { figure, land }) => {
  G.userData.spread = true; // all of it stands on the slope as it falls
  const y0 = G.position.y, fence = new THREE.Group(); fence.position.set(-lm.x, -y0, -lm.z); G.add(fence);
  addEdges(fence, T, [{ k: 'fence', of: 'mesh', c: lm.c, h: lm.h, pts: [...lm.pts, lm.pts[0]] }], land, () => false);
  // on the lowest of the land under all of it, a sheep's head too
  const put = (at, turn, lay) => {
    const { x, z } = xzOf(T, at), f = figure(lay);
    f.position.set(x, 0, z); f.rotation.y = turn; f.userData.stands = true;
    f.position.set(x - lm.x, lowestUnder(land, new THREE.Box3().setFromObject(f)) - y0, z - lm.z);
  };
  if (lm.hut) { const [w, h, d] = lm.hut.size; put(lm.hut.at, lm.hut.rot || 0, k => { k.box(w, h + .5, d, lm.hut.c, 0, -.5, 0); k.box(w + .4, .12, d + .4, '#7d8a84', 0, h, 0, 0, .08); }); }
  // .7 m at the shoulder, facing +z: a light belly and legs, a darker neck, a short tail
  lm.herd.forEach(([lat, lon, bearing], i) => put([lat, lon], Math.PI - bearing * Math.PI / 180, k => {
    const pale = '#d9cbb4', dark = '#5a3a26';
    k.ball(.24, lm.coat, 0, .56, 0, .85, .95, 1.9, 6); k.ball(.2, pale, 0, .47, 0, .8, .7, 1.8, 6);
    [[-.11, .3], [.11, .3], [-.11, -.3], [.11, -.3]].forEach(([x, z]) => k.box(.07, .45, .07, pale, x, -.02, z));
    k.cyl(.13, .08, .36, dark, 0, .62, .34, 5, .7); k.ball(.095, lm.coat, 0, .93, .62, .9, .95, 1.7, 6); k.cone(.03, .12, dark, 0, .62, -.46, 4, -2.2);
    if (i % 2 === 0) [-1, 1].forEach(s => k.torus(.17, .035, '#8d7c5e', s * .13, .93, .46, Math.PI * 1.35, 0, Math.PI / 2 + s * .35, 0, 6));
  }));
});
