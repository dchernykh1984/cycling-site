// A member's rides through the app (issue #618, FR-DSK-021): sent at once online, kept as a file offline, sent by
// itself when the site is back. By hand, with a site of this branch running:
//   VIRTUAL_RIDE_SITE=http://127.0.0.1:8018 MEMBER=email PASSWORD=... node smoke/rides-round.mjs
import { existsSync, mkdtempSync, readdirSync, readFileSync } from 'node:fs';
import http from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { _electron as electron, chromium } from 'playwright-core';

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

// the site behind a door of the script's own, shut in step 2: the site's address stays the same -- under another one it
// would be another site, whose accounts these are not, and the app would start as Guest
const TARGET = new URL(process.env.VIRTUAL_RIDE_SITE || 'http://127.0.0.1:8018');
let doorOpen = true;
const door = http.createServer((req, res) => {
  if (!doorOpen) { req.socket.destroy(); return; }
  const out = http.request({ host: TARGET.hostname, port: TARGET.port, path: req.url, method: req.method, headers: req.headers }, back => { res.writeHead(back.statusCode, back.headers); back.pipe(res); });
  out.on('error', () => res.destroy()); req.pipe(out);
});
await new Promise(done => door.listen(0, '127.0.0.1', done));
const SITE = `http://127.0.0.1:${door.address().port}`, data = mkdtempSync(path.join(tmpdir(), 'vr-data-')), opened = path.join(data, 'open.txt');
// after the first, the app starts on a choice of who rides: the member, its first button (VIRTUAL_RIDE_ANSWERS)
const launch = (site, answers = '') => electron.launch({ args: [APP], env: { ...process.env, VIRTUAL_RIDE_SITE: site, VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_OPEN_FILE: opened, VIRTUAL_RIDE_ANSWERS: answers } });
const ready = async app => { const page = await app.firstWindow(); await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 }); return page; };
const ride = page => page.evaluate(() => { Records.add({ route: 'center', time: 905, dist: 6.9, gain: 40, avgSpeed: 27.4, maxSpeed: 41, avgPower: 210, date: Date.now(), kind: 'free' }, []); }); // as a finish does: into the history, then sent
const files = () => { const dir = path.join(data, 'rides'); return existsSync(dir) ? readdirSync(dir, { recursive: true }).filter(f => String(f).endsWith('.json')) : []; };

// 1: sign in, ride online
let app = await launch(SITE), page = await ready(app);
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
await ride(page); await page.waitForTimeout(3000);
console.log('1 online: files left', files().length, '| rides on the site', await page.evaluate(() => Site.get('/rides?limit=30').then(r => r.length)));
await app.close();
// 2: the same account, the site unreachable behind its shut door
doorOpen = false;
app = await launch(SITE, '0'); page = await ready(app);
await ride(page); await page.waitForTimeout(2000);
console.log('2 offline: as', JSON.stringify(await page.evaluate(() => [Records.synced, Records.me && Records.me.name, Records.data.history.length])));
console.log('2 offline: files kept', files().length, '| page says', (await page.textContent('#resRec').catch(() => '')).trim().slice(0, 80));
console.log('2 offline: the history marks it waiting', await page.evaluate(() => Records.data.history[0].waiting === true));
await app.close();
// 3: the site back: the kept ride goes by itself
doorOpen = true;
app = await launch(SITE, '0'); page = await ready(app); await page.waitForTimeout(4000);
console.log('3 back online: files left', files().length, '| rides on the site', await page.evaluate(() => Site.get('/rides?limit=30').then(r => r.length)));
await page.evaluate(() => Records.pull());
console.log('3 back online: nothing marked waiting', await page.evaluate(() => Records.data.history.every(h => !h.waiting)));
await app.close();
door.close();
