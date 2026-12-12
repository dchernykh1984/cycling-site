// The desktop app's whole sign-in against a site of this branch (issue #618): the app opens the allow page, a browser
// signs in and allows, the app exchanges the code and rides as the member. By hand, with the site running:
//   VIRTUAL_RIDE_SITE=http://127.0.0.1:8018 MEMBER=email PASSWORD=... node smoke/signin-round.mjs
import { existsSync, mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { _electron as electron, chromium } from 'playwright-core';

const SITE = process.env.VIRTUAL_RIDE_SITE || 'http://127.0.0.1:8018', opened = path.join(mkdtempSync(path.join(tmpdir(), 'vr-open-')), 'url.txt'), data = mkdtempSync(path.join(tmpdir(), 'vr-data-'));
const app = await electron.launch({ args: [path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')],
  env: { ...process.env, VIRTUAL_RIDE_SITE: SITE, VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_OPEN_FILE: opened } });
let page = await app.firstWindow();
await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
console.log('before:', JSON.stringify(await page.evaluate(() => Site.get('/me').then(me => [me.authenticated, me.user_id]))));
page.evaluate(() => window.desktop.signIn()).catch(() => {});
for (let i = 0; i < 50 && !existsSync(opened); i++) await new Promise(r => setTimeout(r, 200));
const allow = readFileSync(opened, 'utf8');
console.log('allow page:', allow.replace(/code_challenge=[^&]+/, 'code_challenge=...').slice(0, 160));
const browser = await chromium.launch(), web = await browser.newPage();
await web.goto(`${SITE}/en/accounts/login/?next=${encodeURIComponent(new URL(allow).pathname + new URL(allow).search)}`);
await web.fill('input[name="login"]', process.env.MEMBER); await web.fill('input[name="password"]', process.env.PASSWORD);
await Promise.all([web.waitForURL(/app\/allow/), web.press('input[name="password"]', 'Enter')]);
console.log('allow page says:', (await web.textContent('h1')).trim(), '|', (await web.textContent('section p')).trim().slice(0, 60));
await Promise.all([web.waitForURL(/127\.0\.0\.1:\d+\/callback/), web.click('button[name="allow"]')]);
console.log('browser back home:', (await web.textContent('body')).trim());
await browser.close();
// the app's window, now the member's own
for (let i = 0; i < 50; i++) { const w = app.windows().find(x => !x.isClosed()); if (w && w !== page) { page = w; break; } await new Promise(r => setTimeout(r, 200)); }
await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
console.log('after:', JSON.stringify(await page.evaluate(() => Site.get('/me').then(me => [me.authenticated, me.user_id, me.name]))));
// signed out from the app's menu: the account forgotten here and its token revoked on the site, Guest's window after it
await app.evaluate(({ Menu }) => {
  const find = items => items.flatMap(i => [i, ...(i.submenu ? find(i.submenu.items) : [])]);
  find(Menu.getApplicationMenu().items).find(i => i.type === 'normal' && i.enabled && /Sign out|Выйти|шығу/.test(i.label)).click();
});
for (let i = 0; i < 50; i++) { const w = app.windows().find(x => !x.isClosed() && x !== page); if (w) { page = w; break; } await new Promise(r => setTimeout(r, 200)); }
await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
await page.waitForTimeout(2000);
const kept = JSON.parse(readFileSync(path.join(data, 'accounts.json'), 'utf8'));
console.log('signed out:', JSON.stringify([kept.accounts.length, kept.revoke.length, await page.evaluate(() => Site.get('/me').then(me => me.authenticated))]));
await app.close();
