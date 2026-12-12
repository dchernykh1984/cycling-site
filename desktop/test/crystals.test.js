import assert from 'node:assert/strict';
import { test } from 'node:test';

import { GLOWING, crystalGlow } from '../page/crystals.js';

test('a crystal gives off a trace of its colour by day, hidden by the sun, and most of it by night', () => {
  assert.ok(crystalGlow(0) > 0 && crystalGlow(0) < 0.15, crystalGlow(0));
  assert.ok(crystalGlow(1) > 0.8, crystalGlow(1));
  assert.ok(crystalGlow(0.5) > crystalGlow(0) && crystalGlow(0.5) < crystalGlow(1));
  assert.deepEqual([crystalGlow(-1), crystalGlow(2)], [crystalGlow(0), crystalGlow(1)]);
  assert.ok(GLOWING.has('crystal'));
});
