import assert from 'node:assert/strict';
import { test } from 'node:test';

import { buildingsOf } from '../page/windows.js';

// a wall as the page packs it: two points at its foot, its top, its foot again, its top twice
const wall = (foot, top) => [[0, foot, 0], [5, foot, 0], [5, top, 0], [0, foot, 0], [5, top, 0], [0, top, 0]];
const roof = top => [[0, top, 0], [5, top, 0], [5, top, 5]];
const packed = parts => {
  const position = [], normal = [];
  parts.forEach(([points, up]) => points.forEach(p => { position.push(...p); normal.push(up ? 0 : 1, up ? 1 : 0, 0); }));
  return [position, normal];
};

test('every point of a map\'s buildings knows its building\'s foot, its roof\'s edge and a number of its own', () => {
  const [position, normal] = packed([[wall(98, 110), false], [wall(98, 110), false], [roof(110), true], [wall(40, 95), false], [roof(95), true]]);
  const b = buildingsOf(position, normal), at = i => Array.from(b.subarray(i * 3, i * 3 + 3));
  for (let i = 0; i < 12; i++) assert.deepEqual(at(i).slice(0, 2), [98, 110], `wall point ${i}`);
  for (let i = 12; i < 15; i++) assert.deepEqual(at(i).slice(0, 2), [110, 110], `roof point ${i}`);
  for (let i = 15; i < 21; i++) assert.deepEqual(at(i).slice(0, 2), [40, 95]);
  // one number for all of a building, its roof too, another for the next; each from 1 up to 2: 0 is no building
  const first = at(0)[2], second = at(15)[2];
  for (let i = 0; i < 15; i++) assert.equal(at(i)[2], first);
  for (let i = 15; i < 24; i++) assert.equal(at(i)[2], second);
  assert.notEqual(first, second);
  assert.ok(first >= 1 && first < 2 && second >= 1 && second < 2);
});

test('points that are no building of the page\'s are left unknown', () => {
  // a slanted face: its normal neither level nor up
  const position = [0, 0, 0, 1, 0, 0, 1, 1, 1], normal = [0, 0.3, 0.9, 0, 0.3, 0.9, 0, 0.3, 0.9];
  assert.deepEqual(Array.from(buildingsOf(position, normal)), new Array(9).fill(0));
});
