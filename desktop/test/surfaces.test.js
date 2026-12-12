import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { gravelHeights, normalsOf, startSurfaces } from '../page/surfaces.js';

// the page's globals surfaces.js reads, as the app's page has them; what it loads and what it asks the app for
function start(preset) {
  const loaded = [], asked = [];
  globalThis.quality = () => preset;
  globalThis.appHooks = { frame: [] };
  globalThis.renderer = { capabilities: { getMaxAnisotropy: () => 16 } };
  globalThis.rng = seed => { let a = seed; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  globalThis.window = {
    THREE: { TextureLoader: class { load(url) { loaded.push(url); return {}; } }, DataTexture: class { constructor() { this.repeat = { set() {} }; } }, RepeatWrapping: 1000, NoColorSpace: '' },
    desktop: { asset: () => null, fetchPacks: ids => asked.push(ids) },
  };
  startSurfaces();
  return { loaded, asked };
}

test('the road\'s asphalt on medium and high is the app\'s own picture, no pack asked for; on low none is loaded', () => {
  for (const preset of ['medium', 'high']) {
    const { loaded, asked } = start(preset);
    assert.equal(loaded.length, 1, preset);
    // a file the app carries, there to be read
    assert.ok(readFileSync(fileURLToPath(loaded[0])).length > 100000, preset);
    assert.deepEqual(asked, [], preset);
  }
  assert.deepEqual(start('low'), { loaded: [], asked: [] });
});

test('the app\'s asphalt is the file the surfaces pack pins: Poly Haven\'s, under its licence', () => {
  const sources = JSON.parse(readFileSync(new URL('../packs/sources.json', import.meta.url), 'utf8'));
  const pinned = sources.packs.surfaces.files.find(f => f.name === 'asphalt_nor.jpg');
  const own = createHash('sha256').update(readFileSync(new URL('../page/textures/asphalt_nor.jpg', import.meta.url))).digest('hex');
  assert.deepEqual([own, pinned.licence], [pinned.sha256, 'CC0-1.0']);
});

test('the shoulders\' gravel is made by its seed: pebbles of many heights, meeting itself at its edges, its normals a picture', () => {
  const seeded = () => { let a = 5; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  const h = gravelHeights(seeded(), 64, 200), again = gravelHeights(seeded(), 64, 200);
  assert.deepEqual(Array.from(h), Array.from(again));
  assert.ok(h.every(v => v >= 0 && v <= 1) && h.some(v => v > 0.8) && h.some(v => v === 0));
  const px = normalsOf(h, 64);
  assert.equal(px.length, 64 * 64 * 4);
  // flat ground faces straight up: (0, 0, 1) as (127 or 128, 127 or 128, 255); a pebble's side leans
  const flat = h.findIndex((v, i) => v === 0 && h[(i + 1) % h.length] === 0 && h[(i + h.length - 1) % h.length] === 0 && h[(i + 64) % h.length] === 0 && h[(i + h.length - 64) % h.length] === 0);
  assert.ok(flat >= 0);
  assert.deepEqual([Math.round(px[flat * 4] / 2), Math.round(px[flat * 4 + 1] / 2), px[flat * 4 + 2], px[flat * 4 + 3]], [64, 64, 255, 255]);
  assert.ok(px.some((v, i) => i % 4 === 0 && Math.abs(v - 127.5) > 40));
});
