import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { crownOf, crowns } from '../page/trees.js';

test('each kind has three crowns, the same on every computer, standing on the ground as the web\'s does', () => {
  const a = crowns(THREE), b = crowns(THREE);
  for (const kind of ['IcosahedronGeometry', 'SphereGeometry', 'ConeGeometry']) {
    assert.equal(a[kind].length, 3, kind);
    a[kind].forEach((crown, n) => {
      assert.deepEqual(Array.from(crown.attributes.position.array), Array.from(b[kind][n].attributes.position.array), `${kind} ${n}`);
      crown.computeBoundingBox();
      assert.ok(crown.boundingBox.min.y > -0.05 && crown.boundingBox.max.y < 2.3, `${kind} ${n}: ${crown.boundingBox.min.y} to ${crown.boundingBox.max.y}`);
    });
    // no two of a kind the same shape
    assert.notEqual(a[kind][0].attributes.position.count + a[kind][0].attributes.position.array[7], a[kind][1].attributes.position.count + a[kind][1].attributes.position.array[7]);
  }
});

test('a tree wears the crown of its place: the same on every pass, all three among a wood\'s trees', () => {
  assert.equal(crownOf(120.5, -340.2, 3), crownOf(120.5, -340.2, 3));
  const worn = new Set();
  for (let i = 0; i < 60; i++) worn.add(crownOf(i * 3.7, i * -5.1, 3));
  assert.deepEqual([...worn].sort(), [0, 1, 2]);
});
