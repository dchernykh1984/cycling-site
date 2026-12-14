import assert from 'node:assert/strict';
import { test } from 'node:test';

import { CRYSTAL_HALO, GLOWING, crystalGlow, startCrystals } from '../page/crystals.js';

test('a crystal gives off a trace of its colour by day, hidden by the sun, and most of it by night', () => {
  assert.ok(crystalGlow(0) > 0 && crystalGlow(0) < 0.15, crystalGlow(0));
  assert.ok(crystalGlow(1) > 0.8, crystalGlow(1));
  assert.ok(crystalGlow(0.5) > crystalGlow(0) && crystalGlow(0.5) < crystalGlow(1));
  assert.deepEqual([crystalGlow(-1), crystalGlow(2)], [crystalGlow(0), crystalGlow(1)]);
  assert.ok(GLOWING.has('crystal'));
});

test('a crystal is a light at night: its glow spreads round it then, and not by day (review, 2026-12-14)', () => {
  // the page's globals crystals.js reads, as the app's page has them; a model's material given its glow
  globalThis.appHooks = { frame: [] }; globalThis.world = null; globalThis.scenery = null;
  let light = { day: 1, dusk: 0 };
  const crystals = startCrystals({ light: () => light }), material = crystals.lit({});
  const share = () => { const shader = { uniforms: {}, fragmentShader: '#include <emissivemap_fragment>\n#include <dithering_fragment>' }; material.onBeforeCompile(shader); return shader.uniforms.glowShare.value; };
  appHooks.frame.forEach(hook => hook());
  assert.equal(share(), 0);
  light = { day: 0, dusk: 0 };
  appHooks.frame.forEach(hook => hook());
  assert.equal(share(), CRYSTAL_HALO);
  assert.ok(CRYSTAL_HALO > 0 && CRYSTAL_HALO < 1); // fainter than a lamp's: a field of them is not a blot
  delete globalThis.appHooks; delete globalThis.world; delete globalThis.scenery;
});
