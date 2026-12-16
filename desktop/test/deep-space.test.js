// A kids' map's night sky as deep space (the maintainer, 2026-12-16; FR-DSK-068)
import { test } from 'node:test';
import assert from 'node:assert/strict';

test('deep space comes out as night falls, as the stars do, and a high full moon pales it only a little', async () => {
  const { deepShown } = await import('../page/deep-space.js');
  const night = { sun: { alt: -30 }, moon: { alt: -10, lit: 0 } };
  assert.equal(deepShown(night), 1);
  assert.equal(deepShown({ ...night, sun: { alt: 5 } }), 0); // by day none
  const dusk = deepShown({ ...night, sun: { alt: -8 } });
  assert.ok(dusk > 0 && dusk < 1, String(dusk));
  const moon = deepShown({ sun: { alt: -30 }, moon: { alt: 40, lit: 1 } });
  assert.ok(moon >= 0.7 && moon < 1, String(moon));
});

test('its stars are the same on every computer, half of them in the galaxy\'s band, some five in a hundred large', async () => {
  const { deepStars, POLE } = await import('../page/deep-space.js');
  const a = deepStars(1000);
  assert.deepEqual(a, deepStars(1000));
  let band = 0, large = 0;
  for (let i = 0; i < 1000; i++) {
    const [x, y, z, size] = a.subarray(i * 5, i * 5 + 4);
    assert.ok(Math.abs(Math.hypot(x, y, z) - 1) < 1e-6);
    if (Math.abs(x * POLE[0] + y * POLE[1] + z * POLE[2]) < 0.15) band++;
    if (size > 7) large++; // a halo and rays
  }
  assert.ok(band > 450, String(band));
  assert.ok(large > 20 && large < 80, String(large));
});

test('the picture is worked out from numbers alone: its galaxies and the band\'s pole written into its shader', async () => {
  const { pictureShader } = await import('../page/deep-space.js');
  const shader = pictureShader();
  assert.equal((shader.match(/col \+= galaxy\(d, /g) || []).length, 9);
  assert.doesNotMatch(shader, /NaN|Infinity|undefined/);
});
