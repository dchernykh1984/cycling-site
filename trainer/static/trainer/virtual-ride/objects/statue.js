'use strict';
/* A statue of an animal, lm.figure (fairy/animals.js), of one colour, lm.c, lm.tall metres from its feet up, looking to
   the bearing lm.faces -- on a plinth of lm.stone lm.up metres tall, in the middle of a round paved place lm.paved metres
   across. */
const STATUE_PAVING = 0xa9a49a, STATUE_KERB = 0x8d8880;
addObject('statue', (G, lm, T, { lam, land }) => {
  const { at, part } = sightParts(G, lm, T, land), p = at([lm.lat, lm.lon]), turn = Math.PI - lm.faces * Math.PI / 180;
  p.y += .1; // the paving over the grass
  part('plinth', p, turn, (k, root) => { k.cyl(lm.paved / 2, lm.paved / 2, root, STATUE_PAVING, 0, -root, 0, 16); k.box(1.9, .25, 3.4, STATUE_KERB, 0, 0, 0); k.box(1.5, lm.up, 3, lm.stone, 0, .25, 0); });
  const figure = part('figure', { ...p, y: p.y + .25 + lm.up }, turn, FAIRY_ANIMALS[lm.figure].build, false), one = lam(lm.c); figure.traverse(o => { if (o.isMesh) o.material = one; });
  const box = new THREE.Box3().setFromObject(figure); figure.scale.setScalar(lm.tall / (box.max.y - box.min.y));
});
