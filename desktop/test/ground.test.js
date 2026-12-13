import assert from 'node:assert/strict';
import { test } from 'node:test';

import { TILE, surface } from '../page/ground.js';

const seeded = seed => { let h = seed >>> 0; return () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 >>> 0; return h / 4294967296; }; };

test('the land\'s surface is one picture that meets itself at its edges, the same from the same seed', () => {
  const size = 64, a = surface(seeded(5), size, 12), b = surface(seeded(5), size, 12);
  assert.equal(a.length, size * size * 4);
  assert.deepEqual(a, b);
  assert.ok(TILE >= 128);
  // patches and cracks run on across the edge: a point at one edge is like its neighbour across it, as like as two
  // neighbours inside the picture are
  const at = (x, y, k) => a[(y * size + x) * 4 + k];
  for (const k of [1, 2]) {
    let across = 0, inside = 0;
    for (let i = 0; i < size; i++) { across += Math.abs(at(0, i, k) - at(size - 1, i, k)) + Math.abs(at(i, 0, k) - at(i, size - 1, k)); inside += Math.abs(at(20, i, k) - at(21, i, k)) + Math.abs(at(i, 20, k) - at(i, 21, k)); }
    assert.ok(across < inside * 2.5 + size * 4, `channel ${k}: ${across} across the edge, ${inside} inside`);
  }
});

test('its cracks are lines, not fields: most of the picture is whole ground, some of it cracked', () => {
  const size = 96, a = surface(seeded(9), size, 20);
  let cracked = 0;
  for (let i = 2; i < a.length; i += 4) if (a[i] > 140) cracked++;
  const share = cracked / (size * size);
  assert.ok(share > 0.02 && share < 0.35, `${share}`);
  // grain differs from point to point, and uses its whole range
  let lo = 255, hi = 0;
  for (let i = 0; i < a.length; i += 4) { lo = Math.min(lo, a[i]); hi = Math.max(hi, a[i]); }
  assert.ok(lo < 20 && hi > 235);
});
