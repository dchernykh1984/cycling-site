import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { crowns } from '../page/trees.js';

test('each kind\'s crown is one shape, the same on every computer, standing on the ground as the web\'s does', () => {
  const a = crowns(THREE), b = crowns(THREE);
  for (const kind of ['IcosahedronGeometry', 'SphereGeometry', 'ConeGeometry']) {
    assert.deepEqual(Array.from(a[kind].attributes.position.array), Array.from(b[kind].attributes.position.array), kind);
    a[kind].computeBoundingBox();
    assert.ok(a[kind].boundingBox.min.y > -0.05 && a[kind].boundingBox.max.y < 2.2, kind);
  }
});
