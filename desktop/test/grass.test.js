import assert from 'node:assert/strict';
import { test } from 'node:test';

// the page's seeded numbers, which the module's tuft is cut with as it loads nothing of the page
import { RINGS, cellRandom, coverOf, gapNear, greenOf, isGrass, reachOf } from '../page/grass.js';

test('a place\'s tuft is the place\'s own: the same number for the same cell, spread evenly over the land', () => {
  assert.equal(cellRandom(12, -7), cellRandom(12, -7));
  assert.notEqual(cellRandom(12, -7), cellRandom(12, -7, 1));
  const seen = [];
  for (let i = -40; i < 40; i++) for (let j = -40; j < 40; j++) seen.push(cellRandom(i, j));
  assert.ok(seen.every(v => v >= 0 && v < 1));
  const mean = seen.reduce((a, b) => a + b, 0) / seen.length, low = seen.filter(v => v < 0.25).length / seen.length;
  assert.ok(Math.abs(mean - 0.5) < 0.03 && Math.abs(low - 0.25) < 0.03, `${mean} ${low}`);
});

test('grass grows as thick as the land is green: whole on a slope\'s green, thinner as it fades, none on rock, snow or sand', () => {
  assert.equal(greenOf(0.24, 0.33, 0.21), 1); // a gorge's slope
  assert.equal(greenOf(0.51, 0.48, 0.42), 0); // rock
  assert.equal(greenOf(0.93, 0.95, 0.96), 0); // snow
  assert.equal(greenOf(0.76, 0.7, 0.5), 0); // sand
  // half-way from the slope's green to rock: some, not all
  const fading = greenOf(0.375, 0.405, 0.315);
  assert.ok(fading > 0 && fading < 1, String(fading));
  assert.deepEqual([isGrass(0.24, 0.33, 0.21), isGrass(0.51, 0.48, 0.42)], [true, false]);
});

test('the road is by a place when one of its points lies within a cell of it; far from it nothing is walked', () => {
  const X = [0, 16, 32], Z = [0, 0, 0], grid = new Map([['0,0', [0]], ['1,0', [1]], ['2,0', [2]]]);
  assert.equal(gapNear(grid, 16, X, Z, 20, 3), 5);
  assert.equal(gapNear(grid, 16, X, Z, 20, 300), Infinity);
});

test('the rings reach far down the road ahead and a little behind: on high a tuft 150 m ahead is drawn, one 100 m behind is not', () => {
  const far = RINGS.high[RINGS.high.length - 1].reach;
  assert.ok(far >= 150);
  assert.ok(reachOf(0, 150, 0, 1) < far); // straight ahead
  assert.ok(reachOf(0, -100, 0, 1) >= far); // behind
  assert.ok(reachOf(60, 0, 0, 1) > 60 && reachOf(60, 0, 0, 1) < reachOf(0, -60, 0, 1)); // beside: between the two
  assert.equal(reachOf(0, 0, 0, 1), 0);
  // each ring's tufts wider than the one's before, its cells larger: the far ones the land's texture, not blades
  for (const rings of Object.values(RINGS)) rings.forEach((ring, n) => { if (n) assert.ok(ring.cell > rings[n - 1].cell && ring.size > rings[n - 1].size && ring.reach > rings[n - 1].reach); });
});

test('what grows by the land: a lawn with flowers on a mountain\'s green, low withered grass on the steppe, a wood\'s floor on a kids\' map', () => {
  const lawn = coverOf('gorge', [0.24, 0.33, 0.21]);
  assert.ok(lawn.grow > 0.8 && lawn.flowers > 0 && lawn.tall[0] >= 0.2);
  assert.equal(coverOf('gorge', [0.51, 0.48, 0.42]), null); // rock
  const steppe = coverOf('steppe', [0.62, 0.58, 0.39]);
  assert.ok(steppe.tall[1] < 0.2 && steppe.tint[0] < 0.62 && steppe.tint[1] < 0.58, JSON.stringify(steppe)); // low, darker than its land
  assert.equal(coverOf('steppe', [0.93, 0.95, 0.96]), null); // snow
  const meadow = coverOf('fair', [0.45, 0.8, 0.3]), wood = coverOf('fair', [0.16, 0.3, 0.14]);
  assert.ok(meadow.flowers > wood.flowers && meadow.tall[1] > wood.tall[1]);
  assert.equal(coverOf('fair', [0.95, 0.7, 0.8]), null); // a candy land's pink
});
