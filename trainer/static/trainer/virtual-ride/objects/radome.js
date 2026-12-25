'use strict';
/* A radar's ball on a summit (a radome): a globe lm.d metres across of flat panels, lm.cut of its height standing over
   (RADOME_CUT unless given) a round wall lm.wall, [height, colour]; its panels lm.c, one a little lighter than the next. */
const RADOME_CUT = .73, RADOME_PANELS = 3, RADOME_TONES = .1;
addObject('radome', (G, lm, T, { lam, cyl }) => {
  const r = lm.d / 2, up = lm.d * (lm.cut || RADOME_CUT) - r, round = Math.sqrt(r * r - up * up) + .4, c = new THREE.Color(), P = [], C = [];
  const ball = new THREE.IcosahedronGeometry(r, RADOME_PANELS).attributes.position.array;
  for (let i = 0; i < ball.length; i += 9) { // none of a panel under the wall's top, so that the wall alone goes into the ground
    if (Math.max(ball[i + 1], ball[i + 4], ball[i + 7]) < -up) continue;
    c.set(lm.c).multiplyScalar(1 - RADOME_TONES * hash2(i, 3)); for (let k = i; k < i + 9; k += 3) { P.push(ball[k], Math.max(ball[k + 1], -up), ball[k + 2]); C.push(c.r, c.g, c.b); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals();
  const globe = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true })); globe.position.y = lm.wall[0] + up; G.add(globe);
  cyl(round, round, lm.wall[0], lam(lm.wall[1]), 0, 0, 0, 40);
});
