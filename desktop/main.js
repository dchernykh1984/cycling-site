// The virtual ride as a desktop app (issue #618): the web trainer's own files, served over app://, in a window.
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { app, BrowserWindow, ipcMain, net, protocol, session, shell } from 'electron';

import { CSP, DEVICES, METHODS, allowPermission, bridgePath, externalFor, isOwn, isOwnPage, siteOrigin } from './lib/rules.js';
import { HOST, fileFor, typeOf } from './lib/serve.js';

const here = path.dirname(fileURLToPath(import.meta.url));
// The shared files: the site's trainer folder in a working tree, the release's own copy of it when packaged
const BUNDLE = app.isPackaged ? path.join(process.resourcesPath, 'trainer') : path.resolve(here, '../trainer/static/trainer');
const GUEST = 'persist:guest';
// The site the app rides with; another (a developer's own, a test's closed port) through VIRTUAL_RIDE_SITE
const SITE = siteOrigin(process.env.VIRTUAL_RIDE_SITE || 'https://universalbicycle.team');

// a standard, secure scheme: the page's localStorage and IndexedDB work as on a site, and its modules load
protocol.registerSchemesAsPrivileged([
  { scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
]);

async function serve(request) {
  const file = fileFor(BUNDLE, request.url);
  if (!file) return new Response('Not found', { status: 404 });
  try {
    return new Response(await readFile(file), { headers: { 'Content-Type': typeOf(file), 'Content-Security-Policy': CSP } });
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

// the system's language when the page has it, else English
function language() {
  const known = ['ru', 'kk', 'en'];
  return app.getPreferredSystemLanguages().map(tag => tag.slice(0, 2).toLowerCase()).find(code => known.includes(code)) || 'en';
}

function open(partition) {
  prepare(partition);
  const win = new BrowserWindow({
    width: 1280, height: 800, backgroundColor: '#0b1220', show: false,
    webPreferences: { partition, preload: path.join(here, 'preload.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  win.once('ready-to-show', () => win.show());
  win.loadURL(`app://${HOST}/alatau.html?lang=${language()}`);
  return win;
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => {
    const win = BrowserWindow.getAllWindows()[0];
    if (win) { if (win.isMinimized()) win.restore(); win.focus(); }
  });
  app.on('window-all-closed', () => app.quit());
  app.whenReady().then(() => open(GUEST));
}
