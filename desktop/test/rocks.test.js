import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { fieldAt, sharesAt, stoneShape } from '../page/rocks.js';

const limits = { rockFrom: 2600, rockWhole: 2800, snowFrom: 3000, snowWhole: 3200 };

test('stones lie from where the grass thins, fewer through whole snow; snow in patches from under its line', () => {
  assert.deepEqual(sharesAt(2500, limits), { rock: 0, drift: 0 });
  assert.equal(sharesAt(2800, limits).rock, 1);
  assert.ok(sharesAt(2700, limits).rock > 0 && sharesAt(2700, limits).rock < 1);
  // under the snow line already some snow, stones still thick
  const under = sharesAt(2900, limits);
  assert.ok(under.drift > 0 && under.drift < 1 && under.rock === 1, JSON.stringify(under));
  // snow whole: every spot may hold a swell, and stones still stand through it
  const top = sharesAt(3300, limits);
  assert.ok(top.drift === 1 && top.rock > 0.2 && top.rock < 0.5, JSON.stringify(top));
});

test('a stone is the same for the same seed, wider than tall, with no face folded through its middle', () => {
  const seeded = () => { let a = 7; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  const one = stoneShape(THREE, seeded(), 1), again = stoneShape(THREE, seeded(), 1), scree = stoneShape(THREE, seeded(), 0);
  assert.deepEqual(Array.from(one.attributes.position.array), Array.from(again.attributes.position.array));
  assert.deepEqual([one.attributes.position.count, scree.attributes.position.count], [240, 60]); // 80 faces, 20 faces
  one.computeBoundingBox();
  const size = one.boundingBox.getSize(new THREE.Vector3());
  assert.ok(size.y < size.x && size.y < size.z, JSON.stringify(size));
  const p = one.attributes.position;
  for (let i = 0; i < p.count; i++) assert.ok(Math.hypot(p.getX(i), p.getY(i), p.getZ(i)) > 0.4);
});

test('stones lie in fields: thick here, thin there, never none, the same for every rider', () => {
  const seen = [];
  for (let x = 0; x < 600; x += 13) for (let z = 0; z < 600; z += 17) seen.push(fieldAt(x, z));
  assert.ok(Math.min(...seen) >= 0.1 - 1e-9 && Math.max(...seen) <= 1 + 1e-9);
  assert.ok(Math.max(...seen) - Math.min(...seen) > 0.6);
  assert.equal(fieldAt(120, 45), fieldAt(120, 45));
});
