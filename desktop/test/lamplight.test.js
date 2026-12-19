import assert from 'node:assert/strict';
import { test } from 'node:test';

import { POOLS, nearestPools, poolShare } from '../page/lamplight.js';

test('a lamp\'s pool is brightest under it, a third of that by half way out and nothing at its rim, with no step anywhere', () => {
  assert.equal(poolShare(0), 0.9);
  assert.ok(Math.abs(poolShare(0.45) - 0.35) < 1e-9);
  assert.equal(poolShare(1), 0);
  assert.equal(poolShare(1.5), 0);
  let last = poolShare(0);
  for (let r = 0.01; r <= 1.0001; r += 0.01) { // ever dimmer outward, never by a jump: no edge drawn in the light
    const v = poolShare(r);
    assert.ok(v <= last + 1e-12 && last - v < 0.02, `${r}: ${last} -> ${v}`);
    last = v;
  }
});

test('the pools lit are the nearest the camera, nearest first, as many as the shaders take', () => {
  const pools = Array.from({ length: 100 }, (_, k) => ({ x: k * 25, y: 0, z: 0, half: 14 }));
  const near = nearestPools(pools, 1000, 10);
  assert.equal(near.length, POOLS);
  assert.equal(near[0].x, 1000);
  assert.ok(near.every((p, k) => k === 0 || Math.abs(p.x - 1000) >= Math.abs(near[k - 1].x - 1000)));
  assert.deepEqual(nearestPools([], 0, 0), []);
});
