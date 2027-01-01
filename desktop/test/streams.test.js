import assert from 'node:assert/strict';
import { test } from 'node:test';

import { LOOKS, SEA_FROM_M, bankShare, bedsOf, eased, kidsLine, lookOf, offRoad, resample, rounded } from '../page/streams.js';

test('a river\'s points stand every two metres along it, its ends kept', () => {
  const line = resample([[0, 0], [10, 0], [10, 7]], 2);
  assert.deepEqual(line[0], [0, 0]);
  assert.deepEqual(line[line.length - 1], [10, 7]);
  for (let i = 1; i + 1 < line.length; i++) assert.ok(Math.abs(Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]) - 2) < 1e-9);
  assert.deepEqual(line[5], [10, 0]); // the corner itself is one of them here: 10 m is five steps
});

test('a corner is rounded inside it: the line leaves it a radius before, comes back a radius after, and never passes the corner', () => {
  const line = rounded([[0, 0], [20, 0], [20, 20]], 7);
  assert.deepEqual([line[0], line[line.length - 1]], [[0, 0], [20, 20]]);
  assert.ok(line.some(([x, y]) => Math.abs(x - 13) < 1e-9 && y === 0) && line.some(([x, y]) => x === 20 && Math.abs(y - 7) < 1e-9));
  // every point of the bend lies in the corner's own square, on the inner side of the corner
  for (const [x, y] of line) assert.ok(x <= 20 + 1e-9 && y >= -1e-9 && !(x > 19.99 && y < 0.01 && x !== 20));
  // and no step of it turns by more than a few degrees: a bend, not a corner
  const turn = i => Math.abs(Math.atan2(line[i + 1][1] - line[i][1], line[i + 1][0] - line[i][0]) - Math.atan2(line[i][1] - line[i - 1][1], line[i][0] - line[i - 1][0]));
  for (let i = 1; i + 1 < line.length; i++) assert.ok(turn(i) < 0.3, `${i}: ${turn(i)}`);
});

test('a kids\' river that crosses the road runs beside it, square across under its bridge and on along the other side, inside the web\'s band', () => {
  const river = { off: 26, w: 14, cross: 700 }, at = 3480, line = resample(kidsLine(river, 2810, 4140, at), 2);
  assert.deepEqual(line[0], [2810, 26]);
  assert.deepEqual(line[line.length - 1], [4140, -26]);
  // the web's band (js/fairy.js fairyInRiver): beside the road before the crossing and after it, and the square band across
  const inBand = ([s, d]) => Math.abs(d - (s < at ? 26 : -26)) <= 7 + 1e-9 || (Math.abs(s - at) <= 7 + 1e-9 && Math.abs(d) <= 33 + 1e-9);
  assert.ok(line.every(inBand));
  // it crosses the road's middle at the bridge
  assert.ok(line.some(([s, d]) => Math.abs(s - at) < 1e-6 && Math.abs(d) < 2));
  // one that does not cross keeps its side
  assert.deepEqual(kidsLine({ off: 60, w: 70 }, 100, 900, null), [[100, 60], [900, 60]]);
});

test('a line\'s kinks are eased, its ends kept where they are', () => {
  const line = eased([[0, 0], [2, 0], [4, 3], [6, 0], [8, 0]]);
  assert.deepEqual([line[0], line[4]], [[0, 0], [8, 0]]);
  assert.ok(line[2][1] < 3 && line[2][1] > 0);
});

test('chocolate is known by its colour and runs slow and thick; a river as wide as a sea is left as the web lays it', () => {
  assert.equal(lookOf(0x5d3a1a), 'chocolate');
  assert.equal(lookOf(0x2fa8d8), 'stream');
  assert.ok(LOOKS.chocolate.speed < LOOKS.stream.speed / 2 && LOOKS.chocolate.grain < LOOKS.stream.grain);
  assert.ok(SEA_FROM_M > 14 && SEA_FROM_M < 70);
});

test("a stream on the road's bank goes on down it to its foot, then at its channel's height; one from under a bridge stays there", () => {
  const at = (x, bed) => ({ x, z: 0, bed }), bank = x => (x < 14 ? -1 - x * 0.3 : null);
  assert.deepEqual(bedsOf([at(0, null), at(6, -5.9), at(12, -5.9), at(18, -5.9)], [bank]), [null, null, null, -5.9]);
  assert.deepEqual(bedsOf([at(0, -5.9), at(6, -5.9), at(12, -5.9)], [bank]), [-5.9, -5.9, -5.9]);
  assert.deepEqual(bedsOf([at(20, null), at(26, -0.5)], [bank]), [null, -0.5], 'no bank over it: its channel, at sea level too');
});

test("a brook's bank and stones are as small as it is, a river's as they were", () => {
  const wide = w => w + 2 * 1.45 * LOOKS.stream.bank * bankShare(w / 2); // at its widest, pebbles and all
  assert.ok(wide(0.6) < 1.6, `a brook 0.6 m wide lies in ${wide(0.6)} m of pebbles`);
  for (const w of [2.5, 6, 12]) assert.equal(bankShare(w / 2), 1);
});

test("no stone of a river's bed lies on the road, its edge or the pavement beside it; under a bridge they stay", () => {
  const inside = x => 3 - Math.abs(x), pavement = x => (x > 0 ? 0 : 2), level = () => 10; // a road 6 m wide at 10 m, a pavement of 2 m on its left
  const stone = (x, size, y = 9.9) => ({ x, z: 0, y, size });
  const past = [stone(4, 0.4), stone(-5.6, 0.2)], under = [stone(0, 0.6, 7), stone(-4, 0.6, 7)];
  assert.deepEqual(offRoad([stone(2.8, 0.2), stone(3.4, 0.4), stone(-3.6, 0.2), stone(-4.9, 0.2), ...past, ...under], inside, pavement, level), [...past, ...under]);
});
