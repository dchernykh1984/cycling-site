import assert from 'node:assert/strict';
import { test } from 'node:test';

import { BANK_OUT_M, BANK_SEEN_M, bankProfile, bankRuns, closedRun, taperAt } from '../page/snowbanks.js';

// a run of three profiles along x, each five points across z, as banksOf makes them: the road's foot first
const ring = (x, h) => [[x, -0.25, 3.6], [x, h * 0.92, 3.9], [x, h, 4.4], [x, h * 0.8, 5.5], [x, -0.4, 6.7]];

test('a run of banks is closed all round: every edge two triangles, none open to look under (2026-12-18)', () => {
  const { P, I, from } = closedRun([ring(0, 0), ring(2, 1.2), ring(4, 0)]);
  assert.equal(P.length / 3, from.length);
  const key = n => [P[3 * n], P[3 * n + 1], P[3 * n + 2]].map(v => v.toFixed(4)).join(',');
  const edges = new Map();
  for (let t = 0; t < I.length; t += 3) {
    const tri = [I[t], I[t + 1], I[t + 2]].map(key);
    for (let e = 0; e < 3; e++) {
      const pair = [tri[e], tri[(e + 1) % 3]].sort().join('|');
      edges.set(pair, (edges.get(pair) || 0) + 1);
    }
  }
  const open = [...edges].filter(([, n]) => n !== 2);
  assert.deepEqual(open, []);
  assert.ok(I.length / 3 > 2 * 4 * 2, 'more than the strip alone');
});

test("a bank's outer foot lies under the ground drawn there, an embankment's fall past the shoulder too (2026-12-19)", () => {
  // the road at 100 m, its half 3.5 m; past the shoulder the fill has fallen 0.7 m under the bank's outer foot: kept at
  // the road's foot, 99.75, it hung a white slab over the fill
  const fallen = bankProfile(3.5, 100, 1.2, 3.85, 99.3), [d, y] = fallen[fallen.length - 1];
  assert.equal(d, 3.5 + BANK_OUT_M);
  assert.ok(y < 99.3, `the outer foot at ${y}, the fill at 99.3`);
  // a cutting's slope over it: the foot no higher than the bank's back
  const cut = bankProfile(3.5, 100, 1.2, 3.85, 102);
  assert.ok(cut[cut.length - 1][1] <= 100 + 1.2 * 0.8 && cut[cut.length - 1][1] < 102);
  // where a run's ends taper to nothing the rest stays at the road's foot at the lowest, the outer foot under the land
  const flat = bankProfile(3.5, 100, 0, 3.85, 95);
  flat.slice(0, -1).forEach(([, at]) => assert.ok(at >= 99.75, at));
  assert.ok(flat[flat.length - 1][1] < 95);
});

test("a run of banks whose crest stays under a hand's height is none: a white sheet on the shoulder (2026-12-19)", () => {
  const at = (...hs) => hs.map(h => (h === null ? null : { h }));
  assert.equal(taperAt(0, 5), 0);
  assert.deepEqual(bankRuns(at(1, 1)), [], 'two spots: both ends, no height');
  assert.deepEqual(bankRuns(at(0.5, 0.5, 0.5, 0.5, 0.5)), [], 'a crest of a quarter metre');
  assert.deepEqual(bankRuns(at(1, 1, 1, 1, 1)), [[0, 4]], `a crest of half a metre, over ${BANK_SEEN_M}`);
  assert.deepEqual(bankRuns(at(1, 1, 1, null, 1, 1, 1, 1, 1, 1, 1, 1, 1)), [[4, 12]], 'the short run left out, the long kept');
});
