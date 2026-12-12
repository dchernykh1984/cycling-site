import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { STONE_OUT, driftHeight, fieldAt, keepOff, sharesAt, stoneShape } from '../page/rocks.js';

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

test('a thing keeps off the road by its own size: a wide drift further than a pebble, none lapping onto the asphalt', () => {
  // a road 8 m wide: a pebble's middle 8.5 m and more from its middle, a drift of 6.8 m 15.3 m and more
  assert.equal(keepOff(4, 0), 8.5);
  assert.ok(Math.abs(keepOff(4, 6.8) - 15.3) < 1e-9);
  assert.ok(keepOff(4, 6.8) - 6.8 >= 4 + 4.5 - 1e-9); // its edge no nearer than a pebble's middle
  // a stone's reach is its radius by the most its shape stands out
  const seeded = () => { let a = 3; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  const p = stoneShape(THREE, seeded(), 1).attributes.position;
  let out = 0;
  for (let i = 0; i < p.count; i++) out = Math.max(out, Math.hypot(p.getX(i), p.getZ(i)));
  assert.ok(out <= STONE_OUT + 1e-9, String(out));
});

test('a drift stands out of the land whatever its width: a wide patch far up the slope no flatter than it is sunk', () => {
  for (const r of [1.8, 6.8, 12, 23, 34]) {
    const high = driftHeight(r);
    assert.ok(high >= 0.3 && high <= 4, `r ${r}: ${high}`);
    assert.ok(high - 0.3 * high > 0.2, `r ${r} shows ${high * 0.7} m`); // what is left above the land after its rim is sunk
  }
});
