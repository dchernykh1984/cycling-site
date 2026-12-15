import assert from 'node:assert/strict';
import { test } from 'node:test';

import { secondLine } from '../page/computer.js';

test('the computer\'s second line is the first the ride has: power, the pulse, the cadence, the ride\'s minutes (the maintainer, 2026-12-15)', () => {
  const ride = { power: '250', hr: '142', cad: '88', seconds: 754 };
  assert.deepEqual(secondLine({ ...ride, mode: 'power' }), ['power', '250']);
  assert.deepEqual(secondLine({ ...ride, mode: 'demo' }), ['demo', '250']); // the demo's power is the ride's own, said as the demo's
  // a wheel's or a crank's sensor alone: its power worked out, not measured -- the pulse before it
  assert.deepEqual(secondLine({ ...ride, mode: 'speed' }), ['hr', '142']);
  assert.deepEqual(secondLine({ ...ride, mode: 'cadence', hr: null }), ['cadence', '88']);
  assert.deepEqual(secondLine({ ...ride, mode: 'speed', hr: null, cad: null }), ['minutes', 12]);
});
