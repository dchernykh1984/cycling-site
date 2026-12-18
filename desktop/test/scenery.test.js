import assert from 'node:assert/strict';
import { test } from 'node:test';

import { WIDE, startScenery } from '../page/scenery.js';

test('the scenery stands four times as far on high, twice on medium, as the web on low (2026-12-18)', () => {
  assert.deepEqual(WIDE, { low: 1, medium: 2, high: 4 });
  for (const [preset, wide] of [['low', 1], ['medium', 2], ['high', 4], ['unheard of', 1]]) {
    globalThis.quality = () => preset; globalThis.appHooks = { wide: 1 };
    startScenery();
    assert.equal(appHooks.wide, wide, preset);
  }
  delete globalThis.quality; delete globalThis.appHooks;
});
