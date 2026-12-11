// The virtual ride as a desktop app (issue #618): the web trainer's own files, served over app://, in a window.
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { app, BrowserWindow, Menu, ipcMain, net, protocol, session, shell } from 'electron';

import { CSP, DEVICES, METHODS, allowPermission, bridgePath, externalFor, isOwn, isOwnPage, siteOrigin } from './lib/rules.js';
import { LANGUAGES, Prefs, systemLanguage } from './lib/prefs.js';
import { HOST, locate, typeOf, withOwnFonts } from './lib/serve.js';
import { LANGUAGE_NAMES, TEXT } from './text.js';

const here = path.dirname(fileURLToPath(import.meta.url));
// The shared files: the site's trainer folder in a working tree, the release's own copy of it when packaged
const BUNDLE = app.isPackaged ? path.join(process.resourcesPath, 'trainer') : path.resolve(here, '../trainer/static/trainer');
const ROOTS = { bundle: BUNDLE, fonts: path.join(here, 'fonts'), page: path.join(here, 'page') };
// The asset packs: those downloaded into user data, else -- in a working tree -- what packs/build.mjs built
function packsRoot() {
  const downloaded = path.join(app.getPath('userData'), 'packs');
  return existsSync(downloaded) && readdirSync(downloaded).length ? downloaded : path.join(here, 'packs', 'build');
}
// what each pack holds, by its pack.json: { pack: [file, ...] }; none when there are none
function packList() {
  const root = packsRoot(), list = {};
  if (!existsSync(root)) return list;
  for (const id of readdirSync(root)) {
    try { list[id] = JSON.parse(readFileSync(path.join(root, id, 'pack.json'), 'utf8')).files.map(f => f.name); } catch { /* not a pack */ }
  }
  return list;
}
const GUEST = 'persist:guest';
// The site the app rides with; another (a developer's own, a test's closed port) through VIRTUAL_RIDE_SITE
const SITE = siteOrigin(process.env.VIRTUAL_RIDE_SITE || 'https://universalbicycle.team');

// Chromium offers Web Bluetooth on Linux (BlueZ) only behind its experimental switch; Windows and macOS have it as is
if (process.platform === 'linux') app.commandLine.appendSwitch('enable-experimental-web-platform-features');
// a folder of its own for a test's run: its choices and its pages' storage start empty and stay apart
if (process.env.VIRTUAL_RIDE_USER_DATA) app.setPath('userData', process.env.VIRTUAL_RIDE_USER_DATA);

// a standard, secure scheme: the page's localStorage and IndexedDB work as on a site, and its modules load
protocol.registerSchemesAsPrivileged([
  { scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
]);

async function serve(request) {
  const file = locate({ ...ROOTS, packs: packsRoot() }, request.url);
  if (!file) return new Response('Not found', { status: 404 });
  try {
    const body = file.endsWith('.html') ? withOwnFonts(await readFile(file, 'utf8')) : await readFile(file);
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
}

// The page's calls to the site, made here: only the virtual ride's API, at the site's address, following no redirect
// (the account's token, added here later, never reaches the page or another host). The page gets the status and the
// answer's JSON, or why there was none.
async function callSite({ method = 'GET', path, body, language, timeoutMs } = {}) {
  const verb = String(method).toUpperCase();
  if (!METHODS.has(verb) || !bridgePath(path)) return { status: 400, data: { detail: 'Refused by the app' } };
  const headers = { Accept: 'application/json', 'X-Page-Language': ['ru', 'kk', 'en'].includes(language) ? language : 'en' };
  if (body != null) headers['Content-Type'] = 'application/json';
  const stop = new AbortController(), timer = timeoutMs ? setTimeout(() => stop.abort(), timeoutMs) : null;
  try {
    const answer = await net.fetch(SITE + path, {
      method: verb, headers, body: body == null ? undefined : JSON.stringify(body), redirect: 'error', credentials: 'omit', signal: stop.signal,
    });
    const text = await answer.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = null; }
    return { status: answer.status, data };
  } catch (error) {
    return { status: 0, error: error.name === 'AbortError' ? 'timeout' : 'network' };
  } finally {
    clearTimeout(timer);
  }
}
ipcMain.handle('desktop:site', (event, request) => (isOwn(event.senderFrame && event.senderFrame.url) ? callSite(request) : { status: 403, data: null }));
ipcMain.on('desktop:site-address', event => { event.returnValue = SITE; });
ipcMain.on('desktop:packs', event => { event.returnValue = packList(); });
// the graphics, per computer (Guest's and every account's alike): high unless chosen otherwise (FR-DSK-003)
const QUALITIES = ['low', 'medium', 'high'];
const quality = () => (QUALITIES.includes(prefs.get('computer', 'quality')) ? prefs.get('computer', 'quality') : 'high');
ipcMain.on('desktop:quality', event => { event.returnValue = quality(); });
ipcMain.handle('desktop:set-quality', (event, value) => {
  if (!isOwn(event.senderFrame && event.senderFrame.url) || !QUALITIES.includes(value)) return;
  prefs.set('computer', 'quality', value);
  event.sender.reload();
});

// No page but the app's own in its windows: a link elsewhere opens in the system browser if it is the site's or an
// allowed host's, else nowhere; no new windows, no embedded views
app.on('web-contents-created', (_event, contents) => {
  const away = (event, address) => {
    if (isOwnPage(address)) return;
    event.preventDefault();
    const out = externalFor(address, SITE);
    if (out) shell.openExternal(out);
  };
  contents.on('will-navigate', away);
  contents.on('will-redirect', away);
  contents.on('will-attach-webview', event => event.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    const out = externalFor(url, SITE);
    if (out) shell.openExternal(out);
    return { action: 'deny' };
  });
});

let prefs;
// Whose the window is: Guest's for now (accounts: phase 6), each with a language of their own
const WHO = 'guest';
function language() {
  const chosen = prefs.get(WHO, 'lang');
  return LANGUAGES.includes(chosen) ? chosen : systemLanguage(app.getPreferredSystemLanguages());
}
function pageAddress() { return `app://${HOST}/alatau.html?lang=${language()}`; }

// The menu: the language, the view; on a Mac the application's and the editing menus a Mac app has
function setMenu() {
  const words = TEXT[language()];
  const choose = code => () => {
    prefs.set(WHO, 'lang', code);
    setMenu();
    for (const win of BrowserWindow.getAllWindows()) win.loadURL(pageAddress());
  };
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    ...(process.platform === 'darwin' ? [{ role: 'appMenu' }, { role: 'editMenu' }] : []),
    { label: words.language, submenu: LANGUAGES.map(code => ({ label: LANGUAGE_NAMES[code], type: 'radio', checked: code === language(), click: choose(code) })) },
    { label: words.view, submenu: [
      { label: words.reload, role: 'reload' }, { label: words.fullscreen, role: 'togglefullscreen' },
      ...(process.platform === 'darwin' ? [] : [{ type: 'separator' }, { label: words.quit, role: 'quit' }]),
    ] },
  ]));
}

function open(partition) {
  prepare(partition);
  const win = new BrowserWindow({
    width: 1280, height: 800, backgroundColor: '#0b1220', show: false, autoHideMenuBar: true,
    webPreferences: { partition, preload: path.join(here, 'preload.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  win.once('ready-to-show', () => win.show());
  win.on('focus', () => win.webContents.send('desktop:focus'));
  win.loadURL(pageAddress());
  return win;
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => {
    const win = BrowserWindow.getAllWindows()[0];
    if (win) { if (win.isMinimized()) win.restore(); win.focus(); }
  });
  app.on('window-all-closed', () => app.quit());
  app.whenReady().then(() => {
    prefs = new Prefs(app.getPath('userData'));
    setMenu();
    open(GUEST);
  });
}
