import assert from 'node:assert/strict';
import { test } from 'node:test';

import { chosenAtOnce, foundQuietly, searchNames, stickAtOnce } from '../lib/devices.js';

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

test('the app\'s own search takes the one device of a name asked for; of several, the one it remembers; else it goes on looking', () => {
  const meter = { id: 'm1', name: 'Stages 30183' }, strap = { id: 'h1', name: 'HRM-Pro:123' }, other = { id: 'x', name: 'KICKR 1' };
  assert.equal(foundQuietly([other, meter], [], ['Stages 30183']), 'm1'); // never chosen in the app: by its name, the member's own word
  assert.equal(foundQuietly([other], [], ['Stages 30183']), null);
  // the account's spelling of the name, a space and a letter's case apart: the same device
  assert.equal(foundQuietly([other, meter], [], ['stages  30183 ']), 'm1');
  assert.equal(foundQuietly([{ id: 'n', name: null }], [], ['Stages 30183']), null); // one that tells no name
  assert.equal(foundQuietly([], ['m1'], ['Stages 30183']), null);
  // two of the names asked for in reach: the first asked for now, the other with the next search
  assert.equal(foundQuietly([strap, meter], [], ['Stages 30183', 'HRM-Pro:123']), 'm1');
  assert.equal(foundQuietly([strap], [], ['Stages 30183', 'HRM-Pro:123']), 'h1');
  // two devices of one name (a neighbour's): the remembered one alone; neither remembered, none -- the member chooses
  const twin = { id: 'm2', name: 'Stages 30183' };
  assert.equal(foundQuietly([meter, twin], ['m2'], ['Stages 30183']), 'm2');
  assert.equal(foundQuietly([meter, twin], [], ['Stages 30183']), null);
  assert.equal(foundQuietly([meter, twin, strap], [], ['Stages 30183', 'HRM-Pro:123']), 'h1'); // the next name is plain
});

test('a search is asked for by names alone: up to eight strings of a name\'s length', () => {
  assert.deepEqual(searchNames(['a', '', 7, null, 'b'.repeat(101), 'c']), ['a', 'c']);
  assert.deepEqual(searchNames('Stages'), []);
  assert.equal(searchNames(Array.from({ length: 12 }, (_, i) => `d${i}`)).length, 8);
});
