import assert from 'node:assert/strict';
import { test } from 'node:test';

import { STEPS, nextStep, usual } from '../page/pace.js';

test('a frame\'s usual length leaves the longest tenth out: the road ahead built, a picture fetched', () => {
  assert.equal(usual([...Array(18).fill(20), 900, 1500]), 20);
  assert.equal(usual([30, 50, 30, 50, 30, 50, 30, 50, 30, 50]), 350 / 9); // a screen's turns: neither 30 nor 50
  assert.equal(usual([1200, 1200, 9000, 1200, 1200]), 1200); // the processor's, one of them a new thing's first
});

test('a slow picture is made cheaper a step at a time, a step that did not help is taken back, and the last is the last', () => {
  assert.equal(nextStep(0, 30, 0), 0); // 33 frames a second: as it is
  assert.equal(nextStep(0, 90, 0), 1);
  assert.equal(nextStep(1, 60, 90), 2); // helped, and still slow
  assert.equal(nextStep(2, 35, 60), 2); // helped enough
  assert.equal(nextStep(1, 88, 90), 0); // as slow as it was: the card is not what holds it up
  assert.equal(nextStep(STEPS.length - 1, 200, 0), STEPS.length - 1);
  // each step draws fewer points than the one before it
  const points = STEPS.map(s => Math.max(1, s.samples) * s.size ** 2);
  assert.deepEqual(points, [...points].sort((a, b) => b - a));
});
