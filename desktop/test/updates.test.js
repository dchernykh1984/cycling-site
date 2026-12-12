import assert from 'node:assert/strict';
import { test } from 'node:test';

import { newest } from '../lib/updates.js';

const r = (tag, more = {}) => ({ tag_name: tag, html_url: `https://example.com/${tag}`, draft: false, prerelease: false, ...more });

test('the newest of the app\'s own releases after this one, never a pack\'s, a draft or a pre-release', () => {
  const list = [r('desktop-v0.2.0'), r('desktop-v0.10.1'), r('packs-v5'), r('desktop-v1.0.0', { draft: true }), r('desktop-v0.11.0', { prerelease: true })];
  assert.deepEqual(newest(list, '0.9.9'), { version: '0.10.1', url: 'https://example.com/desktop-v0.10.1' });
  assert.equal(newest(list, '0.10.1'), null);
  assert.equal(newest('not a list', '0.1.0'), null);
});
