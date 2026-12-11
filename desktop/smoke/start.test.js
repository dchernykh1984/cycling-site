// The app starts and the trainer reaches its menu as a guest with no site, and keeps to its own page and the site's
// API (issue #618). Run with a display: `npm run smoke` (CI: under xvfb, with software WebGL).
import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { after, before, describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { _electron as electron } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));

describe('the app with no site', () => {
  let app, page;
  const errors = [], away = [];

  before(async () => {
    app = await electron.launch({
      // a Linux runner has no GPU: WebGL in software there
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      // a closed port: the site is unreachable, as offline
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: mkdtempSync(path.join(tmpdir(), 'virtual-ride-')) },
    });
    page = await app.firstWindow();
    page.on('pageerror', error => errors.push(String(error)));
    page.on('request', request => { if (!/^app:/.test(request.url())) away.push(request.url()); });
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
  });

  after(async () => { await app.close(); });

  test('the trainer opens as a guest and draws with three.js r187', async () => {
    const seen = await page.evaluate(() => ({
      address: location.href, three: THREE.REVISION, app: window.desktop.app,
      drawing: !!renderer && renderer.getContext() instanceof WebGL2RenderingContext,
    }));
    assert.match(seen.address, /^app:\/\/trainer\/alatau\.html\?lang=(ru|kk|en)$/);
    assert.deepEqual([seen.three, seen.app, seen.drawing], ['187', true, true]);
    // the trainer's devices: Web Bluetooth there on every system (on Linux behind Chromium's experimental switch)
    assert.equal(await page.evaluate(() => typeof (navigator.bluetooth && navigator.bluetooth.requestDevice)), 'function');
    assert.deepEqual(errors, []);
  });

  test('the page draws its words in the app\'s own fonts and asks no other host for anything', async () => {
    // each face loads from the app, Kazakh letters too
    const fonts = await page.evaluate(() => Promise.all(['400 16px "Golos Text"', '700 16px "Unbounded"']
      .map(face => document.fonts.load(face, 'Қазақша Latin').then(loaded => loaded.length > 0 && document.fonts.check(face, 'Қазақша Latin')))));
    assert.deepEqual(fonts, [true, true]);
    assert.deepEqual(away, []);
  });

  test('the page reaches the site through the app, and only its API', async () => {
    assert.equal(await page.evaluate(() => Site.get('/me').then(() => 'answered', error => error.message)), 'network');
    const refused = await page.evaluate(() => window.desktop.site({ method: 'GET', path: '/api/v1/accounts/' }));
    assert.equal(refused.status, 400);
  });

  test('a link the page builds to the site is the site\'s, and a round trip ends at the cabinet\'s services card', async () => {
    const built = await page.evaluate(() => {
      Records.me = { page_url: '/ru/virtual-ride/' }; Records.accountUrl = '/ru/accounts/profile/';
      return { share: groupLink(7), back: topPath() };
    });
    assert.equal(built.share, 'http://127.0.0.1:9/' + (await page.evaluate(() => LANG)) + '/virtual-ride/?group=7');
    assert.equal(built.back, '/ru/accounts/profile/#services');
  });

  test('what the site does not offer the app yet is held back, and what it offers is not', async () => {
    const held = await page.evaluate(() => {
      const before = siteBehind('gather');
      Records.me = { features: ['gather'] };
      return [before, siteBehind('gather'), siteBehind('something-newer')];
    });
    assert.deepEqual(held, [true, false, true]);
  });

  test('the app draws on high unless the computer chose otherwise, and a choice is kept', async () => {
    assert.equal(await page.evaluate(() => quality()), 'high');
    assert.equal(await page.isVisible('#qualityField'), true);
    await Promise.all([page.waitForEvent('load'), page.evaluate(() => window.desktop.setQuality('medium'))]);
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu');
    assert.equal(await page.evaluate(() => [quality(), document.querySelector('#quality').value].join()), 'medium,medium');
  });

  test('the app\'s sky follows the sun: the day the web\'s own light, the night darker, the moon in its phase', async () => {
    const lit = when => page.evaluate(iso => { appSky.clock.now = () => new Date(iso); appSky.apply(); const l = appSky.light(); return [l.day, l.sun, hemi.intensity / (.72 * Math.PI)]; }, when);
    const [day, sunUp, sky] = await lit('2026-06-21T06:00:00Z'); // Almaty's noon in June
    assert.deepEqual([day, sunUp, Math.round(sky * 100) / 100], [1, 1, 1]);
    const [night, sunDown, dark] = await lit('2026-06-21T19:00:00Z'); // its midnight
    assert.deepEqual([night, sunDown, Math.round(dark * 100) / 100], [0, 0, 0.2]);
  });

  test('the window stays on the app\'s page and opens no other', async () => {
    const opened = await page.evaluate(() => window.open('https://evil.example/') === null);
    await page.evaluate(() => { location.href = 'https://evil.example/'; });
    await page.waitForTimeout(500);
    assert.equal(opened, true);
    assert.match(page.url(), /^app:\/\/trainer\/alatau\.html/);
    assert.equal(app.windows().length, 1);
  });
});
