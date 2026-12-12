import assert from 'node:assert/strict';
import { test } from 'node:test';

import { headlightLit, nextMode } from '../page/headlight.js';

test('on and off are what they say, whatever the sun', () => {
  assert.equal(headlightLit('on', 40, false), true);
  assert.equal(headlightLit('off', -40, true), false);
});

test('auto lights the lamp under 2 degrees of sun and puts it out over 4, keeping it as it was between', () => {
  assert.equal(headlightLit('auto', 1.9, false), true);
  assert.equal(headlightLit('auto', 4.1, true), false);
  // dusk's gap: a lamp lit stays lit, one out stays out -- no flicker as the sun hangs at 3 degrees
  assert.equal(headlightLit('auto', 3, true), true);
  assert.equal(headlightLit('auto', 3, false), false);
});

test('a press goes round: by itself, on, off, and by itself again', () => {
  assert.deepEqual(['auto', 'on', 'off'].map(nextMode), ['on', 'off', 'auto']);
});
