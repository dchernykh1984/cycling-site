import assert from 'node:assert/strict';
import { test } from 'node:test';

import { along, gullies, outline, ribAt, ribDepth } from '../page/volcano.js';

const KNEE = [0.45, 0.38], CONE = [[0.26, 0.7], [0.14, 1], [0.1, 0.93], [0, 0.9]];

test('the cone keeps the web\'s outline: from under the land at its foot to the rim at its height', () => {
  const line = outline(650, 320, 11, KNEE, CONE);
  const near = (got, want) => got.every((v, i) => Math.abs(v - want[i]) < 1e-6);
  assert.ok(near(along(line, 0), [663, -15]), String(along(line, 0)));
  assert.ok(near(along(line, 1), [91, 320]), String(along(line, 1)));
  // narrower all the way up
  let last = Infinity;
  for (let f = 0; f <= 1; f += 0.05) { const [r] = along(line, f); assert.ok(r <= last + 1e-9, `f ${f}`); last = r; }
});

test('its ribs cut no deeper than a fifth of its radius, and close round it', () => {
  const phases = [0.3, 1.7, 4.1];
  for (let a = 0; a < 6.28; a += 0.05) assert.ok(Math.abs(ribAt(a, phases)) <= 1);
  assert.ok(Math.abs(ribAt(0, phases) - ribAt(2 * Math.PI, phases)) < 1e-9);
  for (let f = 0; f <= 1; f += 0.1) assert.ok(ribDepth(f) > 0 && ribDepth(f) <= 0.2, `f ${f}`);
});

test('the lava runs down the deepest gully of each sector round the cone', () => {
  const phases = [0.3, 1.7, 4.1], found = gullies(phases, 6);
  assert.equal(found.length, 6);
  found.forEach((a, k) => {
    assert.ok(a >= k * Math.PI / 3 - 1e-9 && a < (k + 1) * Math.PI / 3 + 1e-9, `sector ${k}`);
    assert.ok(ribAt(a, phases) <= ribAt(a + 0.2, phases) + 1e-9 || ribAt(a, phases) <= ribAt(a - 0.2, phases) + 1e-9);
  });
});
