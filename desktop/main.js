// The virtual ride as a desktop app (issue #618): the web trainer's own files, served over app://, in a window.
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { app, BrowserWindow, protocol, session } from 'electron';

import { HOST, fileFor, typeOf } from './lib/serve.js';

const here = path.dirname(fileURLToPath(import.meta.url));
// The shared files: the site's trainer folder in a working tree, the release's own copy of it when packaged
const BUNDLE = app.isPackaged ? path.join(process.resourcesPath, 'trainer') : path.resolve(here, '../trainer/static/trainer');
const GUEST = 'persist:guest';

// a standard, secure scheme: the page's localStorage and IndexedDB work as on a site, and its modules load
protocol.registerSchemesAsPrivileged([
  { scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
]);

async function serve(request) {
  const file = fileFor(BUNDLE, request.url);
  if (!file) return new Response('Not found', { status: 404 });
  try {
    return new Response(await readFile(file), { headers: { 'Content-Type': typeOf(file) } });
  } catch {
    return new Response('Not found', { status: 404 });
  }
}

// Each session -- Guest's, and an account's later -- gets the scheme when it is first used
const prepared = new Set();
function prepare(partition) {
  if (prepared.has(partition)) return;
  prepared.add(partition);
  session.fromPartition(partition).protocol.handle('app', serve);
}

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
