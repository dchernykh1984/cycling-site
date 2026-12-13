import assert from 'node:assert/strict';
import { test } from 'node:test';

import { BANK_MAX_M, BANK_MIN_M, BANK_SLOPE, BANK_UNDER_M, VERGE_M, bankOf } from '../page/sideroads.js';

test('a road\'s edge over the land gets a bank down to it: further out the higher it stands, its foot under the land', () => {
  // level land at 100, the edge 3 m over it
  const flat = () => 100, { verge, foot } = bankOf({ x: 10, y: 103, z: 5 }, [1, 0], flat);
  assert.ok(Math.abs(verge.x - 10 - VERGE_M) < 1e-9 && verge.y < 103 && verge.y > 102.9 && verge.z === 5);
  assert.ok(Math.abs(foot.x - verge.x - (verge.y - 100) * BANK_SLOPE) < 1e-6);
  assert.equal(foot.y, 100 - BANK_UNDER_M);
  // an edge lying on the land: a short bank, its foot under the land all the same
  const low = bankOf({ x: 0, y: 100.02, z: 0 }, [0, 1], flat);
  assert.ok(Math.abs(low.foot.z - low.verge.z - BANK_MIN_M) < 1e-9 && low.foot.y < 100);
});

test('across a slope the bank runs on until it meets the falling land, and no further than its longest', () => {
  // the land falls 0.4 m a metre the way out: a bank of 1 in 1.6 meets it further out than on the level
  const slope = x => 100 - 0.4 * x, { verge, foot } = bankOf({ x: 0, y: 101, z: 0 }, [1, 0], slope);
  assert.ok(foot.x - verge.x > (verge.y - slope(verge.x)) * BANK_SLOPE);
  assert.ok(foot.y <= slope(foot.x) - BANK_UNDER_M + 1e-9 || foot.x - verge.x === BANK_MAX_M);
  // a cliff: the bank stops at its longest
  const cliff = bankOf({ x: 0, y: 200, z: 0 }, [1, 0], () => 0);
  assert.equal(cliff.foot.x - cliff.verge.x, BANK_MAX_M);
  // an edge under the land (a road cut into it): the foot no higher than the verge
  const cut = bankOf({ x: 0, y: 99, z: 0 }, [1, 0], () => 100);
  assert.ok(cut.foot.y <= cut.verge.y);
});
