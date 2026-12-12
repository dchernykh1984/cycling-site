import assert from 'node:assert/strict';
import { test } from 'node:test';

import { startSurfaces } from '../page/surfaces.js';

test('the surfaces pack is asked for at every start on medium and high, kept or not, so an older one is replaced', () => {
  for (const [preset, keeps, want] of [['high', true, [['surfaces']]], ['medium', false, [['surfaces']]], ['low', true, []]]) {
    const asked = [];
    // the page's globals surfaces.js reads, as the app's page has them
    globalThis.quality = () => preset;
    globalThis.appHooks = { frame: [] };
    globalThis.window = {
      THREE: { TextureLoader: class { load() { return {}; } }, RepeatWrapping: 1000, NoColorSpace: '' },
      desktop: { asset: () => (keeps ? 'app://trainer/packs/surfaces/asphalt_nor.jpg' : null), fetchPacks: ids => asked.push(ids) },
    };
    startSurfaces();
    assert.deepEqual(asked, want, `${preset}, ${keeps ? 'kept' : 'none kept'}`);
  }
});
