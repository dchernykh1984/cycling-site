// Guest's settings carried into an empty account (issue #618, FR-DSK-021): Guest changes a setting, signs in as a member
// whose account on the site is still empty, says yes, and the member's page has the setting -- and the site keeps it.
// By hand, with a site of this branch running and a member who has never saved settings:
//   VIRTUAL_RIDE_SITE=http://127.0.0.1:8018 MEMBER=email PASSWORD=... node smoke/guest-setup-round.mjs
import { existsSync, mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { _electron as electron, chromium } from 'playwright-core';

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SITE = process.env.VIRTUAL_RIDE_SITE || 'http://127.0.0.1:8018', data = mkdtempSync(path.join(tmpdir(), 'vr-data-')), opened = path.join(data, 'open.txt');
// who rides, asked at the start, answered with the list's first row, Guest; then the one question asked -- carry
// Guest's settings? -- with its first button, yes
const app = await electron.launch({ args: [APP], env: { ...process.env, VIRTUAL_RIDE_SITE: SITE, VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_OPEN_FILE: opened, VIRTUAL_RIDE_ANSWERS: '0,0' } });
let page = await app.firstWindow();
await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
await page.evaluate(() => { settings.bikeKg = 9.3; store.set('settings', settings); });
page.evaluate(() => window.desktop.signIn()).catch(() => {});
for (let i = 0; i < 50 && !existsSync(opened); i++) await new Promise(r => setTimeout(r, 200));
const allow = readFileSync(opened, 'utf8'), browser = await chromium.launch(), web = await browser.newPage();
await web.goto(`${SITE}/en/accounts/login/?next=${encodeURIComponent(new URL(allow).pathname + new URL(allow).search)}`);
await web.fill('input[name="login"]', process.env.MEMBER); await web.fill('input[name="password"]', process.env.PASSWORD);
await Promise.all([web.waitForURL(/app\/allow/), web.press('input[name="password"]', 'Enter')]);
await Promise.all([web.waitForURL(/callback/), web.click('button[name="allow"]')]);
await browser.close();
for (let i = 0; i < 50; i++) { const w = app.windows().find(x => !x.isClosed() && x !== page); if (w) { page = w; break; } await new Promise(r => setTimeout(r, 200)); }
await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && Records.synced, null, { timeout: 60000 });
await page.waitForFunction(() => settings.bikeKg === 9.3, null, { timeout: 20000 }).catch(() => {});
console.log('the member\'s page has Guest\'s setting', await page.evaluate(() => settings.bikeKg === 9.3));
await page.waitForTimeout(3000);
console.log('the site keeps it', await page.evaluate(() => Site.get('/settings').then(k => k.saved_at > 0 && k.settings.bikeKg === 9.3)));
await app.close();
