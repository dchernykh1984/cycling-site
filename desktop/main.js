// The virtual ride as a desktop app (issue #618): the web trainer's own files, served over app://, in a window.
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { mkdtemp, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { setTimeout as pause } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';

import { app, BrowserWindow, Menu, dialog, ipcMain, net, protocol, safeStorage, session, shell } from 'electron';

import { ADD, Accounts, GUEST, partitionOf, startRows } from './lib/accounts.js';

import { WAYS, wayKept } from './lib/card.js';
import { Copies } from './lib/copies.js';
import { QuietSearch, chosenAtOnce, searchNames, stickAtOnce } from './lib/devices.js';
import { Rides } from './lib/rides.js';
import { numbered, shotsToSave } from './lib/shots.js';
import { BROUGHT, atWork, bring, drop, gone, newest, placeOf, putInPlace, starting, unpackedIn, zipFor } from './lib/updates.js';
import { refresh as refreshPacks } from './lib/packs.js';
import { callbackOf, signIn } from './lib/signin.js';
import { siteCaller } from './lib/site.js';
import { CSP, DEVICES, allowPermission, asMember, externalFor, isOwn, isOwnPage, siteOrigin } from './lib/rules.js';
import { reconcile } from './lib/language.js';
import { LANGUAGES, Prefs, startQuality, systemLanguage } from './lib/prefs.js';
import { HOST, locate, typeOf } from './lib/serve.js';
import { byProcessor } from './page/card.js';
import { LANGUAGE_NAMES, TEXT } from './text.js';

const here = path.dirname(fileURLToPath(import.meta.url));
// The shared files: the site's trainer folder in a working tree, the release's own copy of it when packaged
const BUNDLE = app.isPackaged ? path.join(process.resourcesPath, 'trainer') : path.resolve(here, '../trainer/static/trainer');
const ROOTS = { bundle: BUNDLE, page: path.join(here, 'page') };
// The asset packs: those downloaded into user data, else -- in a working tree -- what packs/build.mjs built
const downloadedPacks = () => path.join(app.getPath('userData'), 'packs');
function packsRoot() {
  const downloaded = downloadedPacks();
  return existsSync(downloaded) && readdirSync(downloaded).some(name => !/\.(new|old)$/.test(name)) ? downloaded : path.join(here, 'packs', 'build');
}
// The packs' manifest (FR-DSK-062): a setting; a pack the computer lacks, or an older one, is downloaded while the ride
// goes on medium, and the next ride draws with it
const PACKS = process.env.VIRTUAL_RIDE_PACKS || 'https://github.com/dchernykh1984/cycling-site/releases/download/desktop-packs/manifest.json';
// one after another: packs asked for while others download wait for them, rather than being dropped
let fetchingPacks = Promise.resolve();
function fetchPacks(ids) {
  fetchingPacks = fetchingPacks.then(async () => {
    try {
      const answer = await net.fetch(PACKS, { credentials: 'omit' });
      if (!answer.ok) return;
      await refreshPacks(downloadedPacks(), await answer.json(), ids, async url => Buffer.from(await (await net.fetch(url, { credentials: 'omit' })).arrayBuffer()));
    } catch { /* offline, or a pack that failed its check: the next ride tries again */ }
  });
  return fetchingPacks;
}
ipcMain.handle('desktop:fetch-packs', (event, ids) => (isOwn(event.senderFrame && event.senderFrame.url) && Array.isArray(ids) ? fetchPacks(ids.filter(id => /^[a-z0-9-]{1,40}$/.test(id))) : null));
// what each pack holds, by its pack.json: { pack: [file, ...] }; none when there are none
function packList() {
  const root = packsRoot(), list = {};
  if (!existsSync(root)) return list;
  for (const id of readdirSync(root)) {
    try { list[id] = JSON.parse(readFileSync(path.join(root, id, 'pack.json'), 'utf8')).files.map(f => f.name); } catch { /* not a pack */ }
  }
  return list;
}
// The site the app rides with; another (a developer's own, a test's closed port) through VIRTUAL_RIDE_SITE
const SITE = siteOrigin(process.env.VIRTUAL_RIDE_SITE || 'https://universalbicycle.team');

// Chromium offers Web Bluetooth on Linux (BlueZ) only behind its experimental switch; Windows and macOS have it as is
if (process.platform === 'linux') app.commandLine.appendSwitch('enable-experimental-web-platform-features');
// its name, whatever its files are called (VirtualRide.app, VirtualRide.exe: no space in a file's name): the folder of
// its user data and its keychain item are named by it, and stay where the first release put them
app.setName('Virtual Ride');
const ICON = path.join(here, 'icons', 'icon.png');
// a folder of its own for a test's run: its choices and its pages' storage start empty and stay apart
if (process.env.VIRTUAL_RIDE_USER_DATA) app.setPath('userData', process.env.VIRTUAL_RIDE_USER_DATA);
// what one version of the app says to another as it starts it, an update being put in place (FR-DSK-061): every later
// version understands it, for an older one says it. The newer one keeps out of the members' data, in a folder of its own
const FINISH = '--finish-update', FAILED = '--update-failed';
const told = name => (process.argv.includes(name) ? process.argv.slice(process.argv.indexOf(name) + 1) : null);
const finishing = told(FINISH);
if (finishing) app.setPath('userData', finishing[0]);
// a Mac's way to its card (lib/card.js), as kept for the computer: the engine takes its switches before it starts
const ENGINE = process.versions.chrome, LAST_WAY = WAYS.length - 1;
const cardWay = process.platform === 'darwin' ? wayKept(new Prefs(app.getPath('userData')).get('computer', 'card'), ENGINE) : LAST_WAY;
for (const [name, value] of Object.entries(WAYS[cardWay])) app.commandLine.appendSwitch(name, value);
// a card's process that fails is begun anew and the ride's picture goes on: after two failures in two minutes the engine left it
// standing for good, as it does with a web page it does not trust. After the third the processor draws
app.disableDomainBlockingFor3DAPIs();

// a standard, secure scheme: the page's localStorage and IndexedDB work as on a site, and its modules load
protocol.registerSchemesAsPrivileged([
  { scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
]);

async function serve(request) {
  const file = locate({ ...ROOTS, packs: packsRoot() }, request.url);
  if (!file) return new Response('Not found', { status: 404 });
  try {
    const body = await readFile(file);
    return new Response(body, { headers: { 'Content-Type': typeOf(file), 'Content-Security-Policy': CSP } });
  } catch {
    return new Response('Not found', { status: 404 });
  }
}

// Each session -- Guest's, and an account's later -- gets the scheme when it is first used
const prepared = new Set();
function prepare(partition) {
  if (prepared.has(partition)) return;
  prepared.add(partition);
  const ses = session.fromPartition(partition);
  ses.protocol.handle('app', serve);
  // Electron grants every permission unless told otherwise: the trainer's devices and little else, to its own page
  ses.setPermissionRequestHandler((_contents, permission, callback, details) => callback(allowPermission(permission, details.requestingUrl)));
  ses.setPermissionCheckHandler((_contents, permission, origin) => allowPermission(permission, origin));
  ses.setDevicePermissionHandler(details => isOwn(details.origin) && DEVICES.has(details.deviceType));
  // an ANT+ stick asked for (WebUSB): a single one taken at once, else the member chooses (T071)
  ses.on('select-usb-device', (event, details, callback) => {
    event.preventDefault();
    const at = stickAtOnce(details.deviceList);
    if (at) callback(at);
    else chooseDevice(riders()[0], details.deviceList.map(d => ({ deviceId: d.deviceId, deviceName: d.productName })), id => callback(id || undefined));
  });
}

// The app's device chooser (T070): Electron shows none of its own. A remembered device asked for alone is taken at
// once; otherwise a small window lists the devices found, growing as more are found, until one is chosen or Cancel.
let chooser = null, pending = null, listed = [], choosingFor = GUEST, expecting = null;
// a reconnect the page announces, by the device's name, before it asks (window.desktop.expectDevice)
// -- good for the one request that follows it: a request that never comes leaves it stale for no later search
const EXPECT_MS = 30 * 1000;
ipcMain.on('desktop:expect-device', (event, name) => {
  if (isOwn(event.senderFrame && event.senderFrame.url)) expecting = typeof name === 'string' && name ? { name: name.slice(0, 100), at: Date.now() } : null;
});
// The app's own search (the page: Sensors.appSearch): for SEARCH_MS the devices found are looked through for one of the
// names asked for, no window shown; none found, the search ends as a chooser closed does. The page's search needs a
// gesture, which the app gives it: its own page's own function, called as if pressed.
const SEARCH_MS = 9 * 1000, SEARCH_GRACE_MS = 4 * 1000;
// One such search at a time, its page's Bluetooth request alone: an ANT+ stick's chooser, or another window's, is
// never taken for it (review, 2026-12-13: a stick asked for during a search got no chooser, and its request never
// ended). lib/devices.js QuietSearch holds whose it is and answers it.
const quiet = new QuietSearch();
ipcMain.handle('desktop:search-devices', async (event, asked) => {
  // with no names it only searches: the page's own devices asleep are reached while it does
  const names = searchNames(asked);
  if (!isOwn(event.senderFrame && event.senderFrame.url) || !Array.isArray(asked) || quiet.busy || chooser) return false;
  const mine = quiet.start(event.sender, names);
  const timer = setTimeout(() => quiet.end(mine, ''), SEARCH_MS);
  // a search that never answers must not keep the member's own chooser, nor the page's next search, from starting (issue
  // #839): let go of after a little more
  let last; const over = new Promise(done => { last = setTimeout(done, SEARCH_MS + SEARCH_GRACE_MS); });
  await Promise.race([over, event.sender.executeJavaScript(`Sensors.searched(${JSON.stringify(names)})`, true).catch(() => {})]); // .catch: the page went
  clearTimeout(timer); clearTimeout(last);
  quiet.free(mine);
  return true;
});
// the member's own search: the page's quiet one answered and let go of at once
ipcMain.handle('desktop:stop-search', event => { if (isOwn(event.senderFrame && event.senderFrame.url)) quiet.drop(event.sender); });
// A page's Bluetooth request while its quiet search runs: the one found taken and remembered, as one chosen is; else
// the search goes on looking, unseen. True when the request was the search's.
function searchedQuietly(contents, list, callback) {
  const owner = owners.get(contents) ?? GUEST;
  return quiet.request(contents, list.map(d => ({ id: d.deviceId, name: d.deviceName })), remembered(owner), callback,
    found => prefs.set(String(owner), 'devices', [found, ...remembered(owner).filter(x => x !== found)].slice(0, 16)));
}
// the devices remembered for an account (or Guest): the window's that asks, whatever is current later
const remembered = owner => prefs.get(String(owner), 'devices') || [];
function chooseDevice(parent, list, callback) {
  choosingFor = owners.get(parent.webContents) ?? GUEST;
  listed = list.map(d => ({ id: d.deviceId, name: d.deviceName }));
  const at = chosenAtOnce(listed, remembered(choosingFor), expecting && Date.now() - expecting.at < EXPECT_MS ? expecting.name : null);
  if (at) { pending = null; expecting = null; callback(at); if (chooser) chooser.close(); return; }
  pending = callback;
  if (chooser) { chooser.webContents.send('chooser:list', listed); return; }
  chooser = new BrowserWindow({
    parent, modal: true, width: 420, height: 480, resizable: false, minimizable: false, backgroundColor: '#10161f', show: false,
    webPreferences: { preload: path.join(here, 'chooser.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  chooser.once('ready-to-show', () => chooser && chooser.show());
  chooser.webContents.on('did-finish-load', () => chooser && chooser.webContents.send('chooser:list', listed));
  chooser.on('closed', () => { chooser = null; expecting = null; if (pending) { const cb = pending; pending = null; cb(''); } });
  chooser.loadFile(path.join(here, 'chooser.html'));
}
// A newer release (FR-DSK-061): the app's own releases looked at a little after the start and then daily; named once in a
// window of the app's own, then kept in the menu. At the member's word it is brought beside the app while a ride goes
// on, and at their next one it takes the app's place.
const RELEASES = process.env.VIRTUAL_RIDE_RELEASES || 'https://api.github.com/repos/dchernykh1984/cycling-site/releases?per_page=30';
// the newest release's page: the one a window names may be deleted by the time its button is pressed (issue #835)
const DOWNLOAD = 'https://github.com/dchernykh1984/cycling-site/releases/latest';
// the app's own place, none in a working tree; a test names a program of its own
const PLACE = process.env.VIRTUAL_RIDE_PROGRAM || app.isPackaged ? placeOf(process.env.VIRTUAL_RIDE_PROGRAM || process.execPath) : null;
let newer = null, updating = null, brought = null, failed = (told(FAILED) || [])[0];
async function lookForNewer() {
  try {
    const answer = await net.fetch(RELEASES, { headers: { Accept: 'application/vnd.github+json' }, credentials: 'omit' });
    newer = answer.ok ? newest(await answer.json(), app.getVersion()) : newer;
  } catch { return; }
  if (!newer) return;
  setMenu();
  if (updating || (!failed && prefs.get('computer', 'toldVersion') === newer.version)) return;
  prefs.set('computer', 'toldVersion', newer.version);
  update(failed);
  failed = '';
}
// The update's window: say() what it shows, and hear which of its buttons is pressed
function updateWindow() {
  const win = new BrowserWindow({
    width: 420, height: 230, useContentSize: true, resizable: false, maximizable: false, fullscreenable: false, backgroundColor: '#10161f', show: false, icon: ICON,
    webPreferences: { preload: path.join(here, 'update.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  let said = {}, heard = () => {};
  const send = () => { if (!win.isDestroyed()) win.webContents.send('update:said', said); };
  win.setMenuBarVisibility(false);
  win.once('ready-to-show', () => win.show());
  win.webContents.on('did-finish-load', send);
  // one of the buttons shown now alone: the second of two quick presses is another state's
  win.webContents.ipc.on('update:pressed', (_event, name) => { if (said.buttons && Object.hasOwn(said.buttons, name)) heard(name); });
  win.loadFile(path.join(here, 'update.html'));
  return { win, say: what => new Promise(done => { said = what; heard = done; send(); }) };
}
async function update(why) {
  if (updating) { updating.restore(); updating.show(); return; }
  const release = newer, words = TEXT[language()], stop = new AbortController(), { win, say } = updateWindow();
  const named = text => text.replace('{v}', release.version), mb = bytes => Math.round(bytes / 1024 / 1024);
  updating = win;
  win.once('closed', () => { updating = null; stop.abort(); });
  try {
    if (why) throw new Error(why);
    if (!brought || brought.version !== release.version) {
      const zip = PLACE && zipFor(release);
      const text = zip ? words.updateWhat.replace('{now}', app.getVersion()).replace('{mb}', mb(zip.size)) : app.isPackaged && !PLACE ? words.updateMove : '';
      const answer = await say({ title: named(words.updateAsk), text, buttons: { ...(zip ? { update: words.updateGo } : { page: words.download }), later: words.later } });
      if (answer === 'page') shell.openExternal(DOWNLOAD);
      if (answer !== 'update') return win.close();
      const loading = done => say({
        title: named(words.updateLoading), text: done === null ? words.updateCheck : words.updateDone.replace('{done}', mb(done)).replace('{all}', mb(zip.size)),
        done: done === null ? null : done / zip.size, buttons: { cancel: words.chooser.cancel },
      }).then(() => win.close());
      loading(0);
      await dropLeft();
      stop.signal.throwIfAborted(); // cancelled meanwhile: another may be under way by now
      const root = await mkdtemp(path.join(PLACE.beside, BROUGHT)); // a folder the app may not write in is known before the download
      prefs.set('computer', 'updateLeft', root);
      prefs.set('computer', 'toldVersion', null); // wanted: told of anew at the next start, should it not come to it in this one
      let shown = 0;
      await bring(root, zip, {
        signal: stop.signal, fetch: (url, options) => net.fetch(url, { ...options, credentials: 'omit' }),
        progress: done => { if (done === null || mb(done) !== shown) { shown = mb(done); loading(done); } },
      });
      brought = { version: release.version, root };
    }
    while (!handing) { // opened anew while the new version is being started, it shows that one going on
      if (await say({ title: named(words.updateReady), text: words.updateRestart, buttons: { restart: words.restart, later: words.later } }) !== 'restart') return win.close();
      if (await rideMayStop()) break;
    }
    say({ title: named(words.updateReady), text: words.updateStarts, done: null });
    await handOver(brought.root);
    if (!win.isDestroyed()) win.close(); // the app not gone: its page holds a ride not yet kept
  } catch (error) {
    brought = null; dropLeft();
    if (win.isDestroyed()) return; // cancelled
    if (await say({ title: words.updateFailed, text: words.updateByHand.replace('{why}', words.whyNot[error.message] || error.message), buttons: { page: words.download, later: words.later } }) === 'page') shell.openExternal(DOWNLOAD);
    win.close();
  }
}
// The new version is started from where it was unpacked and says it runs on this computer; only then does this one go,
// and the new one takes its place: a version that does not start here never replaces one that does, and Windows moves
// no file of a running program. It says so with a file; that file taken away, it goes as it came
const STARTS_MS = 2 * 60 * 1000;
let up = null, handing = null;
// one at a time: asked for again from its window opened anew, it is the same one going on
const handOver = root => (handing ??= startNewer(root).finally(() => { handing = null; }));
async function startNewer(root) {
  if (up) rmSync(up, { force: true }); // asked before, and this one did not go: that new version is no longer waited for
  const profile = await mkdtemp(path.join(root, 'profile-')), until = Date.now() + STARTS_MS;
  up = path.join(profile, 'up');
  // Ubuntu's AppArmor lets a sandbox run in the app's own folder alone (FR-DSK-065): none for this moment, with the app's
  // own window and nothing from outside in it
  const alone = process.platform === 'linux' ? ['--no-sandbox'] : [];
  const [program, args] = starting(unpackedIn(root), [...alone, FINISH, profile, String(process.pid), PLACE.app, language()]);
  const child = spawn(program, args, { detached: true, stdio: 'ignore', cwd: root });
  await once(child, 'spawn');
  child.unref();
  while (!existsSync(up)) {
    if (child.exitCode || child.signalCode || Date.now() > until) { child.kill(); throw new Error('start'); }
    await pause(200);
  }
  app.quit();
}
async function finishUpdate([profile, pid, place, lang]) {
  const words = TEXT[LANGUAGES.includes(lang) ? lang : 'en'], root = path.dirname(profile), running = path.join(profile, 'up');
  app.on('window-all-closed', () => {}); // its window closed, the work goes on: half a version in place is none
  await app.whenReady();
  // the older one gone by itself, closed by its member: nobody waits for this one, and its folder may be being dropped
  if (await gone(Number(pid), 0)) return;
  updateWindow().say({ title: words.updatePuts.replace('{v}', app.getVersion()), text: words.updateSoon, done: null });
  writeFileSync(running, String(process.pid));
  if (await gone(Number(pid), STARTS_MS, () => existsSync(running))) {
    let said = [];
    try { await putInPlace(root, place); } catch (error) { said = [FAILED, error.message]; }
    try { rmSync(running); } catch { /* held for a moment: this process is gone before the app looks */ }
    const [program, args] = starting(place, said);
    await once(spawn(program, args, { detached: true, stdio: 'ignore', cwd: path.dirname(root) }), 'spawn');
  }
}
// What an update left beside the app -- the older version, a download broken off --, noted before it was begun: dropped
// at the next start, or the one after if something still holds it
let dropping = Promise.resolve();
function dropLeft() {
  dropping = dropping.then(async () => {
    const left = prefs.get('computer', 'updateLeft');
    if (left && await drop(left)) prefs.set('computer', 'updateLeft', null);
  }).catch(() => {});
  return dropping;
}

ipcMain.on('chooser:words', event => { event.returnValue = asking && event.sender === asking.webContents ? { title: TEXT[language()].whoRides } : TEXT[language()].chooser; });
ipcMain.on('chooser:remove', (event, id) => { if (asking && event.sender === asking.webContents) asking.basket(id); });
ipcMain.on('chooser:choose', (event, id) => {
  if (asking && event.sender === asking.webContents) { asking.picked(id); return; }
  expecting = null;
  if (pending) {
    const cb = pending; pending = null;
    if (id) prefs.set(String(choosingFor), 'devices', [id, ...remembered(choosingFor).filter(x => x !== id)].slice(0, 16));
    cb(id);
  }
  if (chooser) chooser.close();
});

// The page's calls to the site, made here (lib/site.js): only the virtual ride's API, as the account of the window that
// made them, its token never reaching the page
const callSite = siteCaller({ site: SITE, fetch: (url, options) => net.fetch(url, options), accounts: () => accounts, copies: () => copies, refused: owner => signInAgain(owner) });
// A member whose token the site refuses or the system no longer opens (US2.3): asked once to sign in again, their rides
// held meanwhile; the others are not affected. A new sign-in of theirs clears it.
const stale = new Set();
function signInAgain(owner) {
  const kept = accounts.list().find(a => a.id === owner);
  if (!kept || stale.has(owner)) return;
  stale.add(owner);
  const words = TEXT[language()];
  dialog.showMessageBox({ type: 'warning', message: words.signInAgain.replace('{name}', kept.name), buttons: [words.signIn, words.later], defaultId: 0, cancelId: 1 })
    .then(({ response }) => { if (response === 0) startSignIn(); });
}
// whose each window is, as it was opened: its calls, rides and copies are that account's, whatever is current later
const owners = new WeakMap();
const riders = () => BrowserWindow.getAllWindows().filter(win => owners.has(win.webContents)); // the windows ridden in, none of the app's small ones
const ownerOf = event => (isOwn(event.senderFrame && event.senderFrame.url) ? owners.get(event.sender) : undefined);
ipcMain.handle('desktop:site', (event, request) => {
  const owner = ownerOf(event);
  if (owner === undefined || !request || typeof request !== 'object') return { status: 403, data: null };
  const { method, path, body, language, timeoutMs } = request;
  const answer = callSite({ method, path, body, language, timeoutMs, owner });
  const asked = Date.now();
  if (owner !== GUEST && path === ME_PATH && String(method || 'GET').toUpperCase() === 'GET') answer.then(got => { if (got.status === 200 && !got.copy && got.data) followAccount(owner, got.data.language, event.sender, asked); });
  return answer;
});
// The member's language (lib/language.js): the app speaks the account's, and a choice made in the app's menu is the
// account's too. Told by /me as the page starts and comes back into view; the page is loaded again in the account's
// language only while it stands in its menu -- a ride is never interrupted for it
const ME_PATH = '/api/v1/virtual-ride/me', LANGUAGE_PATH = '/api/v1/virtual-ride/me/language';
// when each member's language was last said here -- chosen in the menu, or taken by the site: an answer of /me asked
// before that names the account's older one, and is not followed
const languageSaid = new Map();
async function sendLanguage(owner) {
  const code = prefs.get(String(owner), 'langToSite');
  if (!LANGUAGES.includes(code)) return;
  const got = await callSite({ method: 'PUT', path: LANGUAGE_PATH, body: { language: code }, owner });
  // still the one to send: another chosen meanwhile goes with its own call
  if (got.status === 204 && prefs.get(String(owner), 'langToSite') === code) { prefs.set(String(owner), 'langToSite', null); languageSaid.set(String(owner), Date.now()); }
}
async function followAccount(owner, account, contents, asked) {
  const key = String(owner);
  if (asked < (languageSaid.get(key) || 0)) return;
  const now = contents.isDestroyed() ? '' : await contents.executeJavaScript("typeof phase === 'undefined' ? '' : phase").catch(() => '');
  const step = reconcile({ kept: prefs.get(key, 'lang'), toSend: prefs.get(key, 'langToSite'), account, languages: LANGUAGES, riding: now !== 'menu' });
  if (step.sent) prefs.set(key, 'langToSite', null);
  if (step.send) sendLanguage(owner);
  if (!step.adopt) return;
  prefs.set(key, 'lang', step.adopt);
  if (key !== who() || contents.isDestroyed()) return;
  setMenu();
  contents.loadURL(pageAddress());
}
ipcMain.on('desktop:site-address', event => { event.returnValue = SITE; });
ipcMain.on('desktop:version', event => { event.returnValue = app.getVersion(); });
ipcMain.on('desktop:packs', event => { event.returnValue = packList(); });
// the graphics, per computer (Guest's and every account's alike): the one chosen, else the one it starts with (FR-DSK-003)
const QUALITIES = ['low', 'medium', 'high'];
const quality = () => (QUALITIES.includes(prefs.get('computer', 'quality')) ? prefs.get('computer', 'quality') : startQuality(process.platform, process.arch));
ipcMain.on('desktop:quality', event => { event.returnValue = quality(); });
// a double click where the page has no control turns the window full screen or back, as a video player's does (the
// maintainer, 2026-12-16): the window's own full screen, the View menu's item's
ipcMain.on('desktop:toggle-full-screen', event => {
  const win = isOwn(event.senderFrame && event.senderFrame.url) && BrowserWindow.fromWebContents(event.sender);
  if (win) win.setFullScreen(!win.isFullScreen());
});
// a snapshot (the maintainer, 2026-12-16): the window as it is -- the scene and everything over it in the ride -- a JPEG
ipcMain.handle('desktop:capture', async event => (isOwn(event.senderFrame && event.senderFrame.url) ? (await event.sender.capturePage()).toJPEG(92) : null));
// a ride's snapshots into a folder the member chooses in the system's window: JPEGs under the page's own names alone
// (lib/shots.js), none written over a file the folder has
ipcMain.handle('desktop:save-shots', async (event, files) => {
  const win = isOwn(event.senderFrame && event.senderFrame.url) && BrowserWindow.fromWebContents(event.sender), shots = win && shotsToSave(files);
  if (!shots) return { saved: 0, error: 'refused' };
  const chosen = await dialog.showOpenDialog(win, { title: TEXT[language()].shotsFolder, properties: ['openDirectory', 'createDirectory'] });
  if (chosen.canceled || !chosen.filePaths[0]) return { cancelled: true };
  let saved = 0;
  for (const { name, bytes } of shots) {
    for (let k = 1; ; k++) {
      try { await writeFile(path.join(chosen.filePaths[0], numbered(name, k)), bytes, { flag: 'wx' }); saved++; break; } catch (e) { if (e.code !== 'EEXIST' || k > 999) return { saved, error: e.code || String(e) }; }
    }
  }
  return { saved };
});
ipcMain.handle('desktop:set-quality', (event, value) => {
  if (!isOwn(event.senderFrame && event.senderFrame.url) || !QUALITIES.includes(value)) return;
  prefs.set('computer', 'quality', value);
  event.sender.reload();
});

// a link opened as the account's member goes through the site's check of the browser's session, where the site offers
// it (its /me's features, as last read); Guest's, and any site page not acting as a member, as they are
function forMember(address, owner) {
  if (!accounts || owner === undefined || owner === GUEST) return address;
  const me = copies.get(owner, '/api/v1/virtual-ride/me');
  return me && Array.isArray(me.features) && me.features.includes('open') ? asMember(address, SITE, owner) : address;
}

// No page but the app's own in its windows: a link elsewhere opens in the system browser if it is the site's or an
// allowed host's, else nowhere; no new windows, no embedded views
app.on('web-contents-created', (_event, contents) => {
  const away = (event, address) => {
    if (isOwnPage(address)) return;
    event.preventDefault();
    const out = externalFor(address, SITE);
    if (out) shell.openExternal(forMember(out, owners.get(contents)));
  };
  contents.on('will-navigate', away);
  contents.on('will-redirect', away);
  contents.on('will-attach-webview', event => event.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    const out = externalFor(url, SITE);
    if (out) shell.openExternal(forMember(out, owners.get(contents)));
    return { action: 'deny' };
  });
});

let prefs, accounts, rides, copies;
// whose the window is: an account's, or Guest's -- each with its own language, its own storage (FR-DSK-012)
const who = () => (accounts ? String(accounts.current) : GUEST);
function language() {
  const chosen = prefs.get(who(), 'lang');
  return LANGUAGES.includes(chosen) ? chosen : systemLanguage(app.getPreferredSystemLanguages());
}
function pageAddress() { return `app://${HOST}/virtual-ride.html?lang=${language()}`; }

// The menu: the language, the view; on a Mac the application's and the editing menus a Mac app has
function setMenu() {
  const words = TEXT[language()];
  const choose = code => async () => {
    if (!(await rideMayStop())) return setMenu();
    prefs.set(who(), 'lang', code);
    // a member's choice is their account's too: told now, or as soon as the site answers
    if (who() !== GUEST) { prefs.set(who(), 'langToSite', code); languageSaid.set(who(), Date.now()); sendLanguage(accounts.current); }
    setMenu();
    for (const win of riders()) win.loadURL(pageAddress());
  };
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    ...(process.platform === 'darwin' ? [{ role: 'appMenu' }, { role: 'editMenu' }] : []),
    { label: words.account, submenu: [
      // as the start asks who rides: the members in the order they were added, then Guest
      ...accounts.list().map(a => ({ label: a.name, type: 'radio', checked: accounts.current === a.id, click: () => switchWhenAsked(a.id) })),
      { label: words.guest, type: 'radio', checked: accounts.current === GUEST, click: () => switchWhenAsked(GUEST) },
      { type: 'separator' },
      { label: words.signIn, click: () => startSignIn() },
      { label: words.signOut, enabled: accounts.current !== GUEST, click: async () => { if (await rideMayStop()) signOut(accounts.current); } },
      // here, not in the bar itself, where a Mac takes submenus alone (Electron's own words on its menu)
      ...(newer ? [{ type: 'separator' }, { label: words.update.replace('{v}', newer.version), click: () => update() }] : []),
    ] },
    { label: words.language, submenu: LANGUAGES.map(code => ({ label: LANGUAGE_NAMES[code], type: 'radio', checked: code === language(), click: choose(code) })) },
    { label: words.view, submenu: [
      { label: words.reload, role: 'reload' }, { label: words.fullscreen, role: 'togglefullscreen' },
      // what the app is made with, and whose (FR-DSK-041)
      { label: words.credits, click: () => shell.openPath(app.isPackaged ? path.join(process.resourcesPath, 'CREDITS.txt') : path.join(here, 'CREDITS.txt')) },
      ...(process.platform === 'darwin' ? [] : [{ type: 'separator' }, { label: words.quit, role: 'quit' }]),
    ] },
  ]));
}

// Another account, or Guest: its own window on its own storage (a window's storage is set when it is made); the old
// one closed, not destroyed, so its page keeps where a ride ended and sends its settings as it goes
function switchTo(id) {
  accounts.use(id);
  const old = riders();
  open(accounts.current);
  old.forEach(win => win.close());
  setMenu();
}
// A ride under way ends unkept when its window goes or loads again: the member is asked first -- another account, the
// language, signing out, a sign-in finished in the browser meanwhile. A page that does not answer within a second
// rides nothing.
async function rideMayStop() {
  for (const win of riders()) {
    const asked = win.webContents.executeJavaScript("typeof phase === 'undefined' ? '' : phase").catch(() => '');
    const now = await Promise.race([asked, new Promise(done => setTimeout(() => done(''), 1000))]);
    if (now === 'countdown' || now === 'race') {
      const words = TEXT[language()];
      return ask({ type: 'question', message: words.rideStops, buttons: [words.stopRide, words.keepRiding], defaultId: 1, cancelId: 1 }) === 0;
    }
  }
  return true;
}
const switchWhenAsked = async id => { if (await rideMayStop()) switchTo(id); else setMenu(); };

// A question the sign-in asks, answered by its button's index; a test names the answers in turn instead
// (VIRTUAL_RIDE_ANSWERS, "0,1"), as VIRTUAL_RIDE_OPEN_FILE stands for the browser
const answers = (process.env.VIRTUAL_RIDE_ANSWERS || '').split(',').filter(Boolean).map(Number);
const ask = options => (answers.length ? answers.shift() : dialog.showMessageBoxSync(options));

// The sign-in through the site, in the system browser; the member's token kept encrypted -- or, on a computer
// without a keychain, only if the member agrees (FR-DSK-012)
// A second press while a round is open shows its allow page again -- a tab closed, the wrong account in the browser --
// instead of nothing until the round's hour is out (review, 2026-12-12)
let signingIn = false, allowPage = null;
let away = false; // whether its rider has left the app since the page was last opened
const notSignedIn = why => { const words = TEXT[language()]; dialog.showMessageBox({ type: 'warning', message: words.failed.replace('{why}', words.whyNot[why] || why) }); };
const openAllow = url => {
  away = false;
  // a test names a file to write the address to instead of opening a browser
  if (process.env.VIRTUAL_RIDE_OPEN_FILE) { writeFileSync(process.env.VIRTUAL_RIDE_OPEN_FILE, url); return; }
  shell.openExternal(url).catch(() => notSignedIn('browser'));
};
// A member back in the app with the browser's part not over is told what is left to do there (the maintainer, 2027-01-02):
// signed in on the site alone, they found a Guest in the app, and nothing spoke of the button still to press
const BACK_MS = 1000; // its own address brings the app to the front a moment before the answer in it is read
let saying = null, later = false; // "Later": not told again in this round, which "Allow" in the browser still ends (#861 review)
function sayWaiting(win) {
  if (saying || later || !allowPage || !away || win.isDestroyed() || !win.isFocused()) return;
  const words = TEXT[language()], box = saying = new AbortController();
  dialog.showMessageBox(win, { type: 'info', message: words.waiting, detail: words.waitingHow, buttons: [words.openAgain, words.later], defaultId: 0, cancelId: 1, noLink: true, signal: box.signal }).then(({ response }) => {
    saying = null;
    if (box.signal.aborted) return;
    if (response === 0) startSignIn(); else later = true;
  });
}
// Safari brings a sign-in back by the app's own address (lib/signin.js APP_SCHEME), which a Mac hands over as an event
let cameBack = () => {}, endedWell = ''; // the state of the round that signed its member in: its page's button pressed again has nothing to say
app.on('open-url', (event, address) => {
  event.preventDefault(); cameBack(address);
  // nobody waits for it -- the app opened anew, its hour out -- and it is a Guest's: it came up without a word (#861 review)
  if (callbackOf(address, endedWell).error === 'state') app.whenReady().then(() => { if (accounts && accounts.current === GUEST && !signingIn) notSignedIn('state'); });
});
async function startSignIn() {
  later = false;
  if (signingIn) { if (allowPage) openAllow(allowPage); return; }
  signingIn = true; allowPage = null;
  const words = TEXT[language()];
  let state = '';
  const page = text => `<!doctype html><meta charset="utf-8"><title>Virtual Ride</title><p style="font:16px sans-serif;margin:2em">${text}</p>`;
  try {
    const got = await signIn({
      site: SITE, lang: language(), installation: accounts.installation, name: `Virtual Ride, ${process.platform}`,
      open: url => { allowPage = url; state = new URL(url).searchParams.get('state'); openAllow(url); },
      // in the language of the site's page it follows
      answered: (error, lang) => { const said = TEXT[LANGUAGES.includes(lang) ? lang : language()]; return page(error ? said.refused : said.back); },
      // a built app alone: one run from its folder is Electron to the Mac, and has no address of its own
      byLink: process.platform === 'darwin' && app.isPackaged ? take => { cameBack = take; } : null,
      heard: () => { allowPage = null; if (saying) saying.abort(); },
      // the exchange through Chromium's network, as every other call: the system's proxy and certificates (review)
      post: async (url, body) => {
        const answer = await net.fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(body), redirect: 'error', credentials: 'omit' });
        return answer.ok ? answer.json() : null;
      },
    });
    endedWell = state;
    const weak = process.platform === 'linux' && safeStorage.getSelectedStorageBackend() === 'basic_text';
    // not kept with weak protection: kept for this run alone, the member signing in again at the next start (US2.4)
    const remember = !weak || ask({ type: 'question', message: words.weak, buttons: [words.keep, words.notKeep], defaultId: 1, cancelId: 1 }) === 0;
    const riding = accounts.current; // whose window rides on if the member says so, below
    // the app speaks its member's account's language; an account that follows its pages' keeps the sign-in's own
    prefs.set(String(got.user_id), 'lang', LANGUAGES.includes(got.language) ? got.language : language());
    prefs.set(String(got.user_id), 'langToSite', null); // a choice an earlier sign-in never got to the site is not this one's
    accounts.add({ id: got.user_id, name: got.name, token: got.token, tokenId: got.id }, { remember });
    stale.delete(got.user_id);
    // the rides ridden as Guest: sent to this member's account only if they say so (FR-DSK-021)
    const guests = rides.waiting(GUEST).length;
    if (guests && ask({ type: 'question', message: words.guestRides.replace('{n}', guests).replace('{name}', got.name), buttons: [words.send, words.notSend], defaultId: 0, cancelId: 1 }) === 0) {
      rides.handOver(GUEST, got.user_id);
    }
    await offerGuestSetup(got, words);
    // a ride under way ridden on: its rider stays the one the menu names, the new member a choice in it
    if (await rideMayStop()) switchTo(got.user_id); else { accounts.use(riding); setMenu(); }
    sendWaiting();
  } catch (error) {
    if (error.message !== 'access_denied' && !(later && error.message === 'timeout')) notSignedIn(error.message);
  } finally {
    signingIn = false; allowPage = null;
  }
}

// A token revoked on the site: true once it is done or nothing is left to do (already revoked or gone: 401, 404); false
// while the site cannot be reached or cannot answer now (offline, 429, 5xx)
async function revoke(tokenId, token) {
  try {
    const answer = await net.fetch(`${SITE}/api/v1/virtual-ride/app/tokens/${tokenId}`, { method: 'DELETE', headers: { Authorization: `Bearer ${token}` }, redirect: 'error', credentials: 'omit' });
    return answer.status < 500 && answer.status !== 429;
  } catch {
    return false;
  }
}
// what a sign-out offline left to revoke, tried again with the rides waiting; a token the system no longer opens dropped
async function revokeWaiting() {
  for (const r of accounts.revocations()) if (!r.token || await revoke(r.tokenId, r.token)) accounts.revoked(r.tokenId);
}

// A new account still empty on the site, signed in from Guest's window: Guest's settings and remembered devices offered
// to it (FR-DSK-021). The settings wait here for the account's page to ask for them, once; the devices go at once.
let carried = null;
async function offerGuestSetup(got, words) {
  const win = BrowserWindow.getAllWindows().find(w => w.webContents.session === session.fromPartition(partitionOf(GUEST)));
  if (!win) return;
  let settings = null;
  try { settings = JSON.parse(await win.webContents.executeJavaScript("localStorage.getItem('virtual-ride:settings')")); } catch { settings = null; }
  if (!settings || typeof settings !== 'object' || Array.isArray(settings)) settings = null;
  const devices = prefs.get(GUEST, 'devices') || [], own = prefs.get(String(got.user_id), 'devices') || [];
  if (!settings && (!devices.length || own.length)) return;
  const kept = await callSite({ path: '/api/v1/virtual-ride/settings', owner: got.user_id });
  if (kept.status !== 200 || !kept.data || kept.data.saved_at) return; // the site unreachable, or the account has its own
  if (ask({ type: 'question', message: words.guestSetup.replace('{name}', got.name), buttons: [words.carry, words.notCarry], defaultId: 0, cancelId: 1 }) !== 0) return;
  if (settings) { const { owner, synced, unsent, adoptedKg, ...theirs } = settings; carried = { owner: got.user_id, settings: theirs }; }
  if (devices.length && !own.length) prefs.set(String(got.user_id), 'devices', devices);
}
ipcMain.handle('desktop:guest-settings', event => {
  if (!carried || ownerOf(event) !== carried.owner) return null;
  const { settings } = carried;
  carried = null;
  return settings;
});

// Sign out on this computer (FR-DSK-012): its unsent rides first -- sent now, kept for the next sign-in, or deleted, as
// the member says --; then the revocation queued, the account, its copies and its storage forgotten at once, Guest
// after it; the site told in the background -- the network never holds the window -- and, offline, the member told so
const SIGN_OUT_SEND_MS = 20 * 1000;
const forgetAnswers = () => session.defaultSession.clearCache(); // the site's, about a member too, as 0.35 and before let them be kept (lib/site.js)
async function signOut(id) {
  const kept = accounts.list().find(a => a.id === id);
  if (!kept) return;
  const words = TEXT[language()], unsent = rides.waiting(id).length, runOnly = accounts.inMemory.get(id);
  if (unsent) {
    const pick = ask({ type: 'question', message: words.signOutRides.replace('{n}', unsent).replace('{name}', kept.name), buttons: [words.sendNow, words.keepRides, words.deleteRides], defaultId: 0, cancelId: 1 });
    if (pick === 0) await rides.sendAll(id, sendRide(id, SIGN_OUT_SEND_MS), rid => inFlight.has(rid));
    else if (pick === 2) rides.forget(id);
  }
  accounts.leave(id);
  copies.forget(id);
  switchTo(GUEST);
  await session.fromPartition(partitionOf(id)).clearStorageData();
  forgetAnswers();
  await revokeWaiting();
  // a token kept for this run alone waits in memory alone, tried again while the app is open: the member is told so
  if (accounts.revocations().some(r => r.tokenId === kept.tokenId)) dialog.showMessageBox({ type: 'info', message: runOnly ? words.revokeWhileOpen : words.revokeLater });
}
// An account deleted from this computer by its basket in the start's list (the maintainer, 2026-12-25), its member asked
// first and told what goes for good. Everything the app keeps of an account is deleted here: a thing newly kept per
// account is added. Its storage is a folder no window has opened yet in this run; the account goes last, so a deletion
// cut short leaves it in the list to be deleted again. The site is told to revoke its token, as at a sign-out.
function removeAccount(id, list, words) {
  const kept = accounts.list().find(a => a.id === id);
  if (!kept) return false;
  try {
    const unsent = rides.waiting(id).length + rides.refused(id).length;
    const said = dialog.showMessageBoxSync(list, {
      type: 'warning', message: words.removeAsk.replace('{name}', kept.name),
      detail: [...(unsent ? [words.removeRides.replace('{n}', unsent)] : []), words.removeWhat, ...(accounts.token(id) ? [words.removeTold] : []), words.removeSure].join('\n\n'),
      buttons: [words.remove, words.chooser.cancel], defaultId: 1, cancelId: 1,
    });
    if (said !== 0) return false;
    rmSync(path.join(app.getPath('userData'), 'Partitions', partitionOf(id).replace('persist:', '')), { recursive: true, force: true, maxRetries: 5 });
    rides.forget(id);
    copies.forget(id);
    prefs.forget(String(id));
    accounts.leave(id);
  } catch (error) { // a file in use, or out of reach
    dialog.showMessageBoxSync(list, { type: 'error', message: words.removeFailed.replace('{name}', kept.name), detail: String(error.message) });
    return false;
  }
  forgetAnswers();
  revokeWaiting();
  return true;
}
ipcMain.handle('desktop:sign-in', event => (isOwn(event.senderFrame && event.senderFrame.url) ? startSignIn() : null));

// A finished ride: written to a file first, then -- a member's -- sent; a guest's waits for a member's choice
// (FR-DSK-021). The page gets the site's answer, or { kept } when it waits, or { refused } with the site's reason.
const RIDES_PATH = '/api/v1/virtual-ride/rides';
const inFlight = new Set(); // the client ids being sent at this moment
const RIDE_SEND_MS = 2 * 60 * 1000; // a connection that stalls gives the ride back to the minute's round
const sendRide = (owner, timeoutMs) => body => callSite({ method: 'POST', path: RIDES_PATH, body, owner, timeoutMs });
ipcMain.handle('desktop:keep-ride', async (event, body) => {
  const owner = ownerOf(event);
  if (owner === undefined) return { status: 403 };
  rides.keep(owner, body);
  if (owner === GUEST) return { kept: 'guest' };
  inFlight.add(body.client_id); // the minute's round leaves it to this first try: one ride, one upload at a time
  let answer;
  try { answer = await sendRide(owner, RIDE_SEND_MS)(body); } finally { inFlight.delete(body.client_id); }
  const how = rides.settle(owner, body.client_id, answer);
  return how === 'sent' ? answer : how === 'refused' ? { ...answer, refused: true } : { kept: 'offline' };
});
// the rides still on this computer for the page's history (FR-DSK-021): waiting to be sent, or refused with the site's
// reason -- their fields the history shows, as the site's rides carry them
const HISTORY_FIELDS = ['client_id', 'finished_at', 'route', 'kind', 'duration_s', 'avg_speed_kmh', 'avg_power_w', 'place', 'field_size', 'power_source', 'wind_ms', 'wind_from_deg', 'start_m', 'finish_m', 'cooldown_m', 'refused'];
const slim = body => Object.fromEntries(HISTORY_FIELDS.filter(k => body[k] !== undefined).map(k => [k, body[k]]));
ipcMain.handle('desktop:waiting-rides', event => {
  const owner = ownerOf(event);
  if (owner === undefined) return null;
  return { waiting: rides.waiting(owner).map(slim), refused: rides.refused(owner).map(slim) };
});
// what waits is tried again every minute while the app runs, and as an account is opened
const RETRY_MS = 60 * 1000;
let sending = false;
async function sendWaiting() {
  const owner = accounts.current; // whose rides these are, fixed for the round
  if (sending || owner === GUEST || stale.has(owner)) return; // held while their sign-in is to be renewed
  sending = true;
  try { rides.retryRefused(owner); await rides.sendAll(owner, sendRide(owner, RIDE_SEND_MS), id => inFlight.has(id)); } finally { sending = false; }
}

// A Mac's card (issue #864). This way has the processor draw: the next one is kept, for whenever the app next starts
const keepNextWay = () => prefs.set('computer', 'card', { engine: ENGINE, way: cardWay + 1 });
// what draws in a window, by the name WebGL gives it; none where WebGL2 does not start
const DRAWN_BY = `(gl => gl ? gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL) : 'none')(document.createElement('canvas').getContext('webgl2'))`;
const DRAWN_MS = 10 * 1000;
// starts the app anew on the next way where the processor draws in its window: once a way for each engine. Answers whether it does;
// a window that does not say in time what draws in it holds nobody up
async function startedAnew(win) {
  if (cardWay === LAST_WAY) return false;
  const name = await Promise.race([win.webContents.executeJavaScript(DRAWN_BY), pause(DRAWN_MS, '')]);
  if (name !== 'none' && !byProcessor(name)) return false;
  keepNextWay(); app.relaunch(); app.exit();
  return true;
}

// Who rides (US2): the app starts on a choice of the members signed in on this computer, Guest and adding an account, in
// that order (lib/accounts.js startRows) -- a child does not ride as the parent who rode last --, with nobody signed in
// yet too: Guest and adding an account alone (the maintainer, 2026-12-25). The app's own list, the one who rode last
// under the hand; closed without a choice, the app quits as with any last window closed.
// A row chosen, the app goes on: then(true) when an account is to be added -- as Guest until its member has signed in
// on the site.
let asking = null;
function pickAtStart(then) {
  const words = TEXT[language()], height = () => 80 + Math.min(300, 50 * rows.length);
  let rows = startRows(accounts.list(), accounts.current, words);
  const picked = row => { accounts.use(row.id === ADD ? GUEST : row.id); then(row.id === ADD); };
  if (answers.length) return picked(rows[answers.shift()] || rows.find(row => row.last)); // a test's answer: the row's place
  // no rider yet, so no menu of theirs: the system's own alone on a Mac, none elsewhere -- not Electron's default one
  Menu.setApplicationMenu(process.platform === 'darwin' ? Menu.buildFromTemplate([{ role: 'appMenu' }, { role: 'editMenu' }]) : null);
  asking = new BrowserWindow({
    width: 420, height: height(), useContentSize: true, resizable: false, minimizable: false, maximizable: false, backgroundColor: '#10161f', show: false, icon: ICON,
    webPreferences: { preload: path.join(here, 'chooser.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  asking.setMenuBarVisibility(false);
  asking.once('ready-to-show', async () => { if (!await startedAnew(asking).catch(() => false) && asking) asking.show(); });
  // by its account, not its place: a second press of one basket, come while the first was asked about, named the next one
  const rowOf = id => rows.find(row => String(row.id) === id);
  const show = () => asking && asking.webContents.send('chooser:list', rows.map(row => ({
    id: String(row.id), name: row.name, last: row.last, remove: row.id === GUEST || row.id === ADD ? '' : words.removeAccount.replace('{name}', row.name),
  })));
  asking.webContents.on('did-finish-load', show);
  // the rider's window is opened before this one goes: an app with no window left quits. Nothing is opened as it
  // closes -- a list closed by the app quitting opened the rider's window and kept the app from quitting
  asking.picked = id => { const list = asking, row = rowOf(id); if (!row) return; asking = null; picked(row); list.close(); };
  asking.basket = id => {
    const row = rowOf(id);
    if (!row || !removeAccount(row.id, asking, words)) return;
    rows = startRows(accounts.list(), accounts.current, words);
    asking.setContentSize(420, height()); show();
  };
  asking.once('closed', () => { asking = null; });
  asking.loadFile(path.join(here, 'chooser.html'));
}

function open(owner) {
  const partition = partitionOf(owner);
  prepare(partition);
  const win = new BrowserWindow({
    width: 1280, height: 800, backgroundColor: '#0b1220', show: false, icon: ICON,
    webPreferences: { partition, preload: path.join(here, 'preload.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  owners.set(win.webContents, owner);
  // the menu in sight on Windows and Linux, as a Mac's is: behind Alt nobody learnt of the language, the accounts or an
  // update put off (the maintainer, 2026-12-26). Electron hides it in a full screen and brings it back by itself: hidden
  // by the app too, it stayed hidden after the first one (review)
  win.once('ready-to-show', () => win.show());
  // a Bluetooth device the page asks for: the app's chooser (T070); asked again as more are found, the list grows
  win.webContents.on('select-bluetooth-device', (event, list, callback) => { event.preventDefault(); if (!searchedQuietly(win.webContents, list, callback)) chooseDevice(win, list, callback); });
  // a page loaded anew, or gone, has no search under way: its quiet one let go of, so its next request is its own
  const contents = win.webContents; // held: a window gone has none to ask for
  contents.on('did-start-navigation', ({ isMainFrame, isSameDocument }) => { if (isMainFrame && !isSameDocument) quiet.drop(contents); }); // a frame of the page's own is no page anew
  contents.on('destroyed', () => quiet.drop(contents));
  win.on('focus', () => { win.webContents.send('desktop:focus'); setTimeout(() => sayWaiting(win), BACK_MS); });
  win.on('blur', () => { away = true; });
  win.loadURL(pageAddress());
  return win;
}

if (finishing) finishUpdate(finishing).catch(error => console.error(error)).finally(() => app.exit());
// opened by its member while a newer version takes its place -- or another copy's, for they share what is noted --, its files
// are in that one's way: it goes, and that one opens the app once it is done. By the note alone: a look into the folder the
// app lies in, and macOS asks its member about Downloads at every start
else if (atWork(new Prefs(app.getPath('userData')).get('computer', 'updateLeft')) || !app.requestSingleInstanceLock()) app.quit();
else {
  // the app opened again with the update's window alone on the screen: one to ride in is opened beside it
  const rideAgain = () => (updating && !riders().length ? open(accounts.current) : null);
  app.on('activate', rideAgain); // a Mac's word for it
  app.on('second-instance', () => {
    const win = riders()[0] || rideAgain() || BrowserWindow.getAllWindows()[0];
    if (win) { if (win.isMinimized()) win.restore(); win.focus(); }
  });
  app.on('window-all-closed', () => app.quit());
  app.whenReady().then(() => {
    // from the working tree a Mac shows Electron's own icon in the Dock: the app's in its stead (a built app carries its own)
    if (!app.isPackaged && app.dock) app.dock.setIcon(ICON);
    prefs = new Prefs(app.getPath('userData'));
    accounts = new Accounts(app.getPath('userData'), {
      available: () => safeStorage.isEncryptionAvailable(),
      encrypt: text => safeStorage.encryptString(text),
      decrypt: buffer => safeStorage.decryptString(buffer),
    }, SITE);
    rides = new Rides(app.getPath('userData'), SITE);
    copies = new Copies(app.getPath('userData'), SITE);
    dropLeft();
    // a card's process failing on and on, the engine has the processor draw till the app is started anew, which then asks for a Mac's
    // card the other way. That way is kept whatever fails on it: where it was needed, the engine's own has no card to give
    app.on('child-process-gone', (_event, { type }) => { if (type === 'GPU' && !cardWay && app.getGPUFeatureStatus().gpu_compositing !== 'enabled') keepNextWay(); });
    pickAtStart(add => {
      setMenu();
      const rider = open(accounts.current);
      const retry = () => { sendWaiting(); revokeWaiting(); };
      retry(); setInterval(retry, RETRY_MS);
      // the browser after the app's window: shown over a browser already open, it hid the page to sign in on (Windows, 2026-12-25)
      if (add) rider.once('ready-to-show', startSignIn);
      // a newer release is looked for once a rider's window is up: its word would open over the list of who rides,
      // and its menu would offer riders past the list's own way on (review, 2026-12-13)
      // -- none in a test, unless it names releases of its own
      const own = process.env.VIRTUAL_RIDE_RELEASES;
      if (own || !process.env.VIRTUAL_RIDE_USER_DATA) { setTimeout(lookForNewer, own ? 0 : 10 * 1000); setInterval(lookForNewer, 24 * 3600 * 1000); }
    });
  });
}
