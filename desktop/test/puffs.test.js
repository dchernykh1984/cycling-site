import assert from 'node:assert/strict';
import { test } from 'node:test';

import { ageAt, puffSeeds, shownAt } from '../page/puffs.js';

test('a puff\'s life is a turn of one clock begun at its own moment: born, gone a life later, born again', () => {
  assert.equal(ageAt(0, 10, 0), 0);
  assert.ok(Math.abs(ageAt(5, 10, 0) - 0.5) < 1e-12);
  assert.ok(Math.abs(ageAt(12.5, 10, 0) - 0.25) < 1e-12); // its second life
  assert.ok(Math.abs(ageAt(0, 10, 0.3) - 0.3) < 1e-12); // another's, begun earlier
  assert.ok(ageAt(-3, 10, 0) >= 0 && ageAt(-3, 10, 0) < 1);
});

test('it comes in at once and thins to nothing by its end: no puff is cut off as it is born again', () => {
  assert.equal(shownAt(0), 0);
  assert.equal(shownAt(0.2), 1);
  assert.equal(shownAt(1), 0);
  assert.ok(shownAt(0.7) > 0 && shownAt(0.7) < 1 && shownAt(0.9) < shownAt(0.7));
  // a flame's thinning begins sooner
  assert.ok(shownAt(0.5, 0.3) < shownAt(0.5, 0.45));
});

test('the puffs of a vent are born evenly through a life, each its own size, the same on every computer', () => {
  const seeds = puffSeeds(10, 7), phases = Array.from({ length: 10 }, (_, i) => seeds[i * 4]);
  assert.deepEqual(Array.from(seeds), Array.from(puffSeeds(10, 7)));
  assert.notDeepEqual(Array.from(seeds), Array.from(puffSeeds(10, 8)));
  phases.forEach((phase, i) => assert.ok(phase >= i / 10 && phase < (i + 0.6) / 10 + 1e-9, `puff ${i}: ${phase}`));
  for (let i = 0; i < 10; i++) assert.ok(seeds[i * 4 + 3] >= 0.75 && seeds[i * 4 + 3] <= 1.25);
});
