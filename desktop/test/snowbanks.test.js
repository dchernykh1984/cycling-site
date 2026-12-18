import assert from 'node:assert/strict';
import { test } from 'node:test';

import { closedRun } from '../page/snowbanks.js';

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
