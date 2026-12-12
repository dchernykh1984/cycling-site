import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chosenAtOnce, stickAtOnce } from '../lib/devices.js';

test('a remembered device asked for alone is taken at once; anything else is the member\'s choice', () => {
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a']), 'a');
  assert.equal(chosenAtOnce([{ id: 'a' }, { id: 'b' }], ['a']), null);
  assert.equal(chosenAtOnce([{ id: 'c' }], ['a']), null);
  assert.equal(chosenAtOnce([], ['a']), null);
});

test('a single ANT+ stick is taken at once', () => {
  assert.equal(stickAtOnce([{ deviceId: 'u1' }]), 'u1');
  assert.equal(stickAtOnce([{ deviceId: 'u1' }, { deviceId: 'u2' }]), null);
});
