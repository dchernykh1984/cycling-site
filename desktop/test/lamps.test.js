import assert from 'node:assert/strict';
import { test } from 'node:test';

import { lanternsAlong } from '../page/lamps.js';

test('a kids\' route\'s lanterns stand every 45 m, side to side, none past its end', () => {
  const lanterns = lanternsAlong(200);
  assert.deepEqual(lanterns.map(l => l.s), [22.5, 67.5, 112.5, 157.5]);
  assert.deepEqual(lanterns.map(l => l.side), [1, -1, 1, -1]);
  assert.deepEqual(lanternsAlong(10), []);
});
