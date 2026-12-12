import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chosenAtOnce, stickAtOnce } from '../lib/devices.js';

test('a remembered device the page reconnects by name is taken at once; anything else is the member\'s choice', () => {
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a'], 'KICKR'), 'a');
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a']), null); // a search for any sensor: never at once
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }], ['a'], 'HRM-Pro'), null);
  assert.equal(chosenAtOnce([{ id: 'a', name: 'KICKR' }, { id: 'b', name: 'KICKR' }], ['a'], 'KICKR'), null);
  assert.equal(chosenAtOnce([{ id: 'c', name: 'KICKR' }], ['a'], 'KICKR'), null);
  assert.equal(chosenAtOnce([], ['a'], 'KICKR'), null);
});

test('a single ANT+ stick is taken at once', () => {
  assert.equal(stickAtOnce([{ deviceId: 'u1' }]), 'u1');
  assert.equal(stickAtOnce([{ deviceId: 'u1' }, { deviceId: 'u2' }]), null);
});
