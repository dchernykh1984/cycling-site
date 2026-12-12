import assert from 'node:assert/strict';
import { test } from 'node:test';

// the page's seeded numbers, which the module's tuft is cut with as it loads nothing of the page
import { cellRandom, isGrass } from '../page/grass.js';

test('a place\'s tuft is the place\'s own: the same number for the same cell, spread evenly over the land', () => {
  assert.equal(cellRandom(12, -7), cellRandom(12, -7));
  assert.notEqual(cellRandom(12, -7), cellRandom(12, -7, 1));
  const seen = [];
  for (let i = -40; i < 40; i++) for (let j = -40; j < 40; j++) seen.push(cellRandom(i, j));
  assert.ok(seen.every(v => v >= 0 && v < 1));
  const mean = seen.reduce((a, b) => a + b, 0) / seen.length, low = seen.filter(v => v < 0.25).length / seen.length;
  assert.ok(Math.abs(mean - 0.5) < 0.03 && Math.abs(low - 0.25) < 0.03, `${mean} ${low}`);
});

test('grass grows on the land\'s green, not on its rock, snow, sand or a town\'s grey', () => {
  assert.equal(isGrass(0.24, 0.33, 0.21), true); // a gorge's slope
  assert.equal(isGrass(0.51, 0.48, 0.42), false); // rock
  assert.equal(isGrass(0.93, 0.95, 0.96), false); // snow
  assert.equal(isGrass(0.76, 0.7, 0.5), false); // sand
  assert.equal(isGrass(0.5, 0.5, 0.5), false); // paving
});
