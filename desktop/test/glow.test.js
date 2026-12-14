import assert from 'node:assert/strict';
import { test } from 'node:test';

import { asLight, glowNight } from '../page/glow.js';

test('the lights glow only in the dark: not by day, not while the sunset glows, fully at night', () => {
  assert.equal(glowNight(null), 0);
  assert.equal(glowNight({ day: 1, dusk: 0 }), 0);
  // the sun at the horizon, the sky in its glow: half the sky was blown white (the maintainer, 2026-12-14)
  assert.equal(glowNight({ day: 0.5, dusk: 1 }), 0);
  assert.ok(Math.abs(glowNight({ day: 0, dusk: 0.3 }) - 0.7) < 1e-9);
  assert.equal(glowNight({ day: 0, dusk: 0 }), 1);
});

test('a light marks how much it glows in the frame\'s alpha, after what its material did before', () => {
  const amount = { value: 0.25 }, calls = [];
  const material = asLight({ onBeforeCompile: shader => { calls.push('before'); shader.uniforms.own = 1; } }, amount);
  const shader = { uniforms: {}, fragmentShader: 'void main() {\n\t#include <dithering_fragment>\n}' };
  material.onBeforeCompile(shader);
  assert.deepEqual(calls, ['before']);
  assert.equal(shader.uniforms.glowShare, amount);
  assert.equal(shader.uniforms.own, 1);
  assert.match(shader.fragmentShader, /^uniform float glowShare;\n/);
  // the last thing it writes: nothing after it changes the alpha
  assert.match(shader.fragmentShader, /#include <dithering_fragment>\n\tgl_FragColor\.a = 1\.0 - glowShare;\n}$/);
  // a light over another shader's changes keeps a program of its own
  const plain = asLight({}, amount), other = asLight({ onBeforeCompile: () => {} }, amount);
  assert.equal(new Set([material, plain, other].map(m => m.customProgramCacheKey())).size, 3);
});
