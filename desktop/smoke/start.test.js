// The app starts and the trainer reaches its menu as a guest, with no site (issue #618). Run with a display:
// `npm run smoke` (CI: under xvfb, with software WebGL)
import assert from 'node:assert/strict';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { _electron as electron } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));

test('the trainer opens in the app as a guest and draws with three.js r187', async () => {
  const app = await electron.launch({
    // a Linux runner has no GPU: WebGL in software there
    args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
    env: { ...process.env, ELECTRON_ENABLE_LOGGING: '0' },
  });
  try {
    const page = await app.firstWindow();
    const errors = [];
    page.on('pageerror', error => errors.push(String(error)));
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
    const seen = await page.evaluate(() => ({
      address: location.href, three: THREE.REVISION, app: window.desktop && window.desktop.app,
      drawing: !!renderer && renderer.getContext() instanceof WebGL2RenderingContext,
    }));
    assert.match(seen.address, /^app:\/\/trainer\/alatau\.html\?lang=(ru|kk|en)$/);
    assert.deepEqual([seen.three, seen.app, seen.drawing], ['187', true, true]);
    assert.deepEqual(errors, []);
  } finally {
    await app.close();
  }
});
