'use strict';
/* A light aeroplane on a stand, as a monument: lm.span and lm.long its wing's and its length, lm.c its colour, lm.nose its
   nose's, lm.up how high it stands, lm.bearing where its nose looks. A propeller, a high wing with its struts, a tail wheel. */
addObject('plane', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), p = at([lm.lat, lm.lon]), dark = 0x2b3238, s = lm.long / 8.4;
  part('stand', p, 0, (k, root) => { k.cyl(1.1, .9, .5 + root, 0xa5a59f, 0, -root, 0, 8); k.cyl(.28, .2, lm.up, 0x8d9296, 0, 0, 0, 8); });
  part('plane', { ...p, y: p.y + lm.up }, Math.PI - lm.bearing * Math.PI / 180, k => {
    // along +z, its nose; its wing across a third of the way back
    k.cyl(.6 * s, .16 * s, 5.4 * s, lm.c, 0, .75 * s, 1.1 * s, 8, -Math.PI / 2 - .03); k.cyl(.6 * s, .52 * s, 1.5 * s, lm.nose, 0, .75 * s, 1.1 * s, 8, Math.PI / 2); // its body, its cowling
    k.cone(.2 * s, .35 * s, dark, 0, .75 * s, 2.6 * s, 6, Math.PI / 2); k.box(2.2 * s, .16 * s, .05, dark, 0, .67 * s, 2.75 * s, 0, 0, .5); // its spinner and propeller
    k.box(1 * s, .62 * s, 1.7 * s, dark, 0, 1.1 * s, .1 * s); // its cabin's glass
    k.box(lm.span, .16 * s, 1.7 * s, lm.c, 0, 1.72 * s, .1 * s); [-1, 1].forEach(q => k.bar([q * .5 * s, .5 * s, .2 * s], [q * lm.span * .27, 1.74 * s, .2 * s], .09, .14, lm.c));
    k.box(3.8 * s, .09 * s, 1 * s, lm.c, 0, .95 * s, -4.4 * s); k.slab([[0, 0], [1.25 * s, 0], [1.1 * s, 1.35 * s], [.5 * s, 1.35 * s]], .1, lm.c, 0, .95 * s, -3.85 * s, Math.PI / 2);
    [-1, 1].forEach(q => { k.bar([q * .35 * s, .45 * s, 1 * s], [q * 1.05 * s, -.35 * s, 1.1 * s], .1, .1, dark); k.cyl(.3 * s, .3 * s, .16 * s, dark, q * (1.05 * s - .08), -.4 * s, 1.1 * s, 10, 0, Math.PI / 2); });
  }, false);
});
