import assert from 'node:assert/strict';
import { test } from 'node:test';

import { meanColour } from '../page/water.js';

test('a river\'s own colour is the mean of its painted points', () => {
  const mean = meanColour(new Float32Array([0.4, 0.2, 0.1, 0.6, 0.4, 0.3]));
  assert.ok([0.5, 0.3, 0.2].every((v, k) => Math.abs(mean[k] - v) < 1e-6), String(mean));
  assert.deepEqual(meanColour(new Float32Array([])), [0, 0, 0]);
});
