import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { ageAt, puffSeeds, shownAt, startPuffs } from '../page/puffs.js';

test('a puff\'s life is a turn of one clock begun at its own moment: born, gone a life later, born again', () => {
  assert.equal(ageAt(0, 10, 0), 0);
  assert.ok(Math.abs(ageAt(5, 10, 0) - 0.5) < 1e-12);
  assert.ok(Math.abs(ageAt(12.5, 10, 0) - 0.25) < 1e-12); // its second life
  assert.ok(Math.abs(ageAt(0, 10, 0.3) - 0.3) < 1e-12); // another's, begun earlier
  assert.ok(ageAt(-3, 10, 0) >= 0 && ageAt(-3, 10, 0) < 1);
});

test('it comes in at once and thins to nothing by its end: no puff is cut off as it is born again', () => {
  assert.equal(shownAt(0), 0);
  assert.equal(shownAt(0.2), 1);
  assert.equal(shownAt(1), 0);
  assert.ok(shownAt(0.7) > 0 && shownAt(0.7) < 1 && shownAt(0.9) < shownAt(0.7));
  // a flame's thinning begins sooner
  assert.ok(shownAt(0.5, 0.3) < shownAt(0.5, 0.45));
});

test('the puffs of a vent are born evenly through a life, each its own size, the same on every computer', () => {
  const seeds = puffSeeds(10, 7), phases = Array.from({ length: 10 }, (_, i) => seeds[i * 4]);
  assert.deepEqual(Array.from(seeds), Array.from(puffSeeds(10, 7)));
  assert.notDeepEqual(Array.from(seeds), Array.from(puffSeeds(10, 8)));
  phases.forEach((phase, i) => assert.ok(phase >= i / 10 && phase < (i + 0.6) / 10 + 1e-9, `puff ${i}: ${phase}`));
  for (let i = 0; i < 10; i++) assert.ok(seeds[i * 4 + 3] >= 0.75 && seeds[i * 4 + 3] <= 1.25);
});

test('a chimney that smokes on the web smokes in puffs here, the web\'s balls put away, once a world', () => {
  const G = new THREE.Group(), ball = new THREE.Mesh(), shaft = new THREE.Mesh(); ball.name = 'smoke'; G.add(ball, shaft);
  G.userData.smoke = { mouths: [[0, 129, 0, 3], [10, 100, 0, 2.5]], wind: [1.5, -.4], life: 45, up: 45, size: [1, 9], c: 0xe9e5dc }; // objects/chimneys.js
  Object.assign(globalThis, { window: { THREE }, quality: () => 'high', appHooks: { frame: [] }, scene: { fog: { color: new THREE.Color(), density: 0.0001 } }, scenery: new THREE.Group().add(G), world: {} });
  startPuffs();
  for (let frame = 0; frame < 3; frame++) appHooks.frame.forEach(f => f());
  const [plume, ...more] = G.children.filter(o => o.name === 'smoke' && o !== ball), { geometry, material } = plume;
  assert.deepEqual([ball.visible, shaft.visible, more.length], [false, true, 0]);
  assert.equal(geometry.instanceCount % 2, 0); // as many over the one mouth as over the other
  assert.deepEqual([0, geometry.instanceCount - 1].map(i => geometry.attributes.origin.getY(i)), [129, 100]);
  assert.deepEqual(material.uniforms.rise.value.toArray(), [1.5, 1, -.4]); // up 45 m in its 45 s, and with the wind
  assert.deepEqual([material.uniforms.size0.value, material.uniforms.size1.value], [3, 27]);
  ['window', 'quality', 'appHooks', 'scene', 'scenery', 'world'].forEach(name => delete globalThis[name]);
});
