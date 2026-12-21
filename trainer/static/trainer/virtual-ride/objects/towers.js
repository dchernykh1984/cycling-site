'use strict';
/* A business centre of glass blocks as Nurly Tau's stands (its photos on Wikimedia Commons, 2026-12-21): two towers
   stepped in at their tops under steep pyramids of dark metal, lower blocks round them under glass hip roofs, all of
   light blue mirror glass on one podium; the lower blocks to the south, the towers behind. */
addObject('towers', (G, lm, T, { box }) => {
  // a hip roof w by d, h high, standing on y; a pyramid where w and d are one
  const roof = (w, h, d, c, x, y, z) => {
    const g = new THREE.ConeGeometry(Math.SQRT1_2, 1, 4); g.rotateY(Math.PI / 4); g.translate(0, .5, 0);
    const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: c })); m.scale.set(w, h, d); m.position.set(x, y, z); G.add(m);
  };
  box(120, 6, 80, 0x7f96a8, 0, -1);
  // the towers: x, z, side, height, the setback and the pyramid's height
  [[-30, -18, 26, 96, 24], [30, -14, 24, 84, 21]].forEach(([x, z, w, h, p]) => {
    box(w, h, w, 0x6a8cab, x, 0, z); box(w - 6, 8, w - 6, 0x7798b6, x, h, z); roof(w - 6, p, w - 6, 0x4c5866, x, h + 8, z);
  });
  // the lower blocks: x, z, w, d, height, the roof's
  [[-8, -4, 22, 22, 62, 10], [14, 0, 20, 20, 50, 9], [-28, 22, 34, 20, 28, 9], [26, 24, 30, 18, 24, 8]].forEach(([x, z, w, d, h, r]) => {
    box(w, h, d, 0x80a1bd, x, 0, z); roof(w, r, d, 0x93b2ca, x, h, z);
  });
});
