import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { startSurfaces } from '../page/surfaces.js';

// the page's globals surfaces.js reads, as the app's page has them; what it loads and what it asks the app for
function start(preset) {
  const loaded = [], asked = [];
  globalThis.quality = () => preset;
  globalThis.appHooks = { frame: [] };
  globalThis.window = {
    THREE: { TextureLoader: class { load(url) { loaded.push(url); return {}; } }, RepeatWrapping: 1000, NoColorSpace: '' },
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
