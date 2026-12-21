'use strict';
/* A glass tower as Esentai's stands (its photos on Wikimedia Commons and OpenStreetMap's outline, 2026-12-21): a slab
   of dark blue glass, the sight's h tall, under a crown a shade lighter, on a podium of light glass; a line of light up
   one edge and round the crown's top, which shows by night too. Its long side along lm.rot, else 0.3. */
addObject('glass', (G, lm, T, { box }) => {
  if (lm.rot == null) G.rotation.y = .3;
  const H = lm.h, lit = new THREE.MeshLambertMaterial({ color: 0xe8f0f6, emissive: 0x9aa8b4 });
  box(70, 14, 46, 0x9fb1bf, 0, -2);
  box(46, H - 10, 25, 0x3f5163, 0, -2); box(44, 12, 23, 0x5a6d80, 0, H - 12);
  box(.9, H + 2, .9, lit, -23.2, -2, -12.7); box(44.6, .8, 23.6, lit, 0, H - 1.6);
});
