'use strict';
/* A water tower: a steel tank (lm.tank: [diameter, height]) on a thin shaft lm.shaft across, lm.h tall to its roof's tip,
   lm.c its colour, a ladder up it; and a small flat-roofed hut beside it (lm.hut, its place; lm.shed [width, height,
   depth], its walls' and its roof's colours). "square": a pipeline's, a box lm.tank across and high on a narrower square
   shaft, a gallery round the box's foot and an eave over it. */
addObject('watertower', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), p = at([lm.lat, lm.lon]), [d, tall] = lm.tank, c = new THREE.Color(lm.c).getHex(), dark = new THREE.Color(lm.c).multiplyScalar(.8).getHex(), under = lm.h - tall - d * .22;
  if (lm.square) return part('tower', p, lm.turn || 0, (k, root) => {
    k.box(lm.shaft, lm.h - tall + root, lm.shaft, c, 0, -root, 0); k.box(d, tall, d, c, 0, lm.h - tall, 0);
    k.box(d + 1.4, .3, d + 1.4, dark, 0, lm.h - tall - .3, 0); k.box(d + .5, .35, d + .5, dark, 0, lm.h, 0);
  });
  part('tower', p, 0, (k, root) => {
    k.cyl(.9, .9, .4 + root, 0xa5a59f, 0, -root, 0, 10); k.cyl(lm.shaft / 2, lm.shaft / 2, under, c, 0, 0, 0, 10); // its foot and its shaft
    k.cyl(lm.shaft / 2, d / 2, d * .35, dark, 0, under - d * .35, 0, 14); k.cyl(d / 2, d / 2, tall, c, 0, under, 0, 14); k.cone(d / 2 + .06, d * .22, dark, 0, under + tall, 0, 14);
    [.02, tall * .5].forEach(y => k.cyl(d / 2 + .04, d / 2 + .04, .1, dark, 0, under + y, 0, 14)); // the tank's seams
    [-.2, .2].forEach(x => k.box(.05, under + tall, .05, dark, x, 0, d / 2 + .12)); for (let y = .5; y < under + tall; y += .9) k.box(.4, .04, .04, dark, 0, y, d / 2 + .12); // its ladder
  });
  if (!lm.hut) return;
  const h = at(lm.hut), [w, high, deep, walls, roof] = lm.shed;
  part('hut', h, lm.turn || 0, (k, root) => { k.box(w, high + root, deep, walls, 0, -root, 0); k.box(w + .4, .14, deep + .4, roof, 0, high, 0); k.box(.8, 1.9, .06, roof, 0, 0, deep / 2); });
});
