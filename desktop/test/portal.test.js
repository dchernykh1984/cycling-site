// A kids' map's start and finish, its old portal, aglow round the clock (the maintainer, 2026-12-16; FR-DSK-069)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('the portal glows as a crystal does: a trace by day, plain at night, breathing slowly', async () => {
  const { portalGlow } = await import('../page/portal.js');
  const { crystalGlow } = await import('../page/crystals.js');
  const nights = Array.from({ length: 13 }, (_, i) => portalGlow(1, i / 2));
  assert.ok(Math.max(...nights) <= crystalGlow(1) + 1e-9 && Math.min(...nights) >= crystalGlow(1) * 0.8 - 1e-9);
  assert.ok(Math.max(...nights) - Math.min(...nights) > 0.1); // it breathes
  assert.ok(portalGlow(0, 1.5) > 0 && portalGlow(0, 1.5) < portalGlow(1, 1.5) / 5); // by day a trace
});

test('the portal glows in the colour carved down its runes', async () => {
  const { RUNES } = await import('../page/portal.js');
  const carved = RUNES.map(x => Math.round(x * 255)).join(',');
  assert.match(readFileSync(new URL('../../trainer/static/trainer/virtual-ride/js/landmarks.js', import.meta.url), 'utf8'), new RegExp(`rgba\\(${carved},`));
});
