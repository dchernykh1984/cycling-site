// A newer release of the app (issue #618, FR-DSK-061): looked for among the app's own releases -- their desktop-v* tags,
// never the packs' --, its zip for this computer brought beside the app, checked, unpacked and put in the app's place.
// The app does it all itself: Electron's own updater takes, on a Mac, only an app signed with Apple's certificate. What
// an app downloads carries no browser's mark, so the system asks nothing as the new version starts.
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import path from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { setTimeout as pause } from 'node:timers/promises';
import { promisify } from 'node:util';

// files as they are: Electron's own fs takes an app.asar for a folder, and would copy and delete it as one -- its
// promises too, so the plain functions are asked
const fs = createRequire(import.meta.url)(process.versions.electron ? 'original-fs' : 'node:fs');
const [copyFile, lstat, mkdir, readdir, rename, rmdir, unlink] = ['copyFile', 'lstat', 'mkdir', 'readdir', 'rename', 'rmdir', 'unlink'].map(name => promisify(fs[name]));

const TAG = /^desktop-v(\d+)\.(\d+)\.(\d+)$/;
const parts = version => String(version).split('.').map(Number);
const later = (a, b) => { for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] > b[i]; return false; };

// the newest published release after `current`, { version, url, assets }, or null
export function newest(releases, current) {
  let best = null;
  for (const r of Array.isArray(releases) ? releases : []) {
    const found = !r.draft && !r.prerelease && TAG.exec(r.tag_name || '');
    if (!found) continue;
    const version = found.slice(1, 4).map(Number);
    if (later(version, parts(current)) && (!best || later(version, best.parts))) best = { parts: version, version: version.join('.'), url: r.html_url, assets: r.assets };
  }
  return best && { version: best.version, url: best.url, assets: best.assets };
}

// the release's zip for this computer, { url, size, sha256 } as GitHub lists it; null where it has none. A Mac whose macOS
// is older than the app's engine takes has one of its own, on the last engine that runs there (package.json's
// dist:old-macos, issue #833), and the usual one once its macOS is newer
const SYSTEM = { darwin: 'mac', win32: 'win', linux: 'linux' };
export const MACOS = 13; // the oldest the app's engine takes
export function zipFor(release, platform = process.platform, arch = process.arch, macOS = process.getSystemVersion?.()) {
  const old = platform === 'darwin' && parseInt(macOS, 10) < MACOS ? '-old-macos' : '';
  const name = `virtual-ride-${release.version}-${SYSTEM[platform]}-${arch}${old}.zip`;
  const asset = (Array.isArray(release.assets) ? release.assets : []).find(a => a.name === name);
  const digest = asset && /^sha256:([0-9a-f]{64})$/.exec(asset.digest || '');
  return digest ? { url: asset.browser_download_url, size: asset.size, sha256: digest[1] } : null;
}

// The app's program as a release's zip holds it (package.json's build names it so)
export const PROGRAM = { darwin: 'VirtualRide.app/Contents/MacOS/VirtualRide', win32: 'VirtualRide.exe', linux: 'virtual-ride' };
// Where the app lies, by its running program: what a newer version takes the place of -- a Mac's whole app, elsewhere the
// things in its folder -- and the folder, on the same disk, the newer one is brought into. None where macOS runs a hidden
// read-only copy: an app opened where the browser put it, never moved by its member
export function placeOf(program, platform = process.platform) {
  if (program.includes('/AppTranslocation/')) return null;
  const app = platform === 'darwin' ? path.resolve(program, '../../..') : path.dirname(program);
  return { app, beside: platform === 'darwin' ? path.dirname(app) : app };
}
// the folder a newer version is brought into, by its name's beginning, and the version unpacked there
export const BROUGHT = '.virtual-ride-';
export const unpackedIn = (root, platform = process.platform) => path.join(root, 'new', platform === 'darwin' ? 'VirtualRide.app' : '');
// how a version is started from where it lies: a Mac's by the system, as the Finder does -- it refuses one made for a
// newer macOS
export const starting = (app, args, platform = process.platform) => (platform === 'darwin' ? ['/usr/bin/open', ['-n', app, '--args', ...args]] : [path.join(app, PROGRAM[platform]), args]);

// the system's own tools, run in the folder itself: Windows' reads no Cyrillic path on every computer. A Mac's keeps the
// links an app's signature counts on
const UNPACK = {
  darwin: ['/usr/bin/ditto', ['-x', '-k', 'new.zip', 'new']],
  win32: [path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'tar.exe'), ['-xf', 'new.zip', '-C', 'new']],
  linux: ['unzip', ['-q', 'new.zip', '-d', 'new']],
};
// Brings the zip into `root`, tells progress(bytes) as it comes and progress(null) once it is all here, checks it against
// its size and hash and unpacks it. Anything wrong, or `signal`, throws; what is in the folder by then is the caller's to drop.
export async function bring(root, zip, { fetch, progress, signal }) {
  const answer = await fetch(zip.url, { signal });
  if (!answer.ok) throw new Error(`HTTP ${answer.status}`);
  const file = path.join(root, 'new.zip'), hash = createHash('sha256');
  let done = 0;
  await pipeline(Readable.fromWeb(answer.body), async function* (chunks) {
    for await (const chunk of chunks) { hash.update(chunk); progress(done += chunk.length); yield chunk; }
  }, fs.createWriteStream(file), { signal });
  progress(null);
  if (done !== zip.size || hash.digest('hex') !== zip.sha256) throw new Error('file'); // text.js whyNot words it
  await mkdir(path.join(root, 'new'));
  const [tool, args] = UNPACK[process.platform];
  await promisify(execFile)(tool, args, { cwd: root, signal, windowsHide: true });
  await unlink(file).catch(() => {}); // still held by a scanner, it goes with the folder
}

// Windows holds a program's files a moment after it has gone, and those being scanned: asked again for a while, 20 s
const BUSY = ['EBUSY', 'EPERM', 'EACCES', 'ENOTEMPTY'], TRIES = 40;
async function patiently(act, tries) {
  for (let k = 1; ; k++) {
    try { return await act(); } catch (error) { if (k >= tries || !BUSY.includes(error.code)) throw error; await pause(500); }
  }
}
const there = at => lstat(at).catch(() => null);
async function copy(from, to) {
  if (!(await lstat(from)).isDirectory()) return copyFile(from, to);
  await mkdir(to, { recursive: true });
  for (const name of await readdir(from)) await copy(path.join(from, name), path.join(to, name));
}
async function remove(at) {
  const what = await there(at);
  if (!what) return;
  if (!what.isDirectory()) return unlink(at);
  for (const name of await readdir(at)) await remove(path.join(at, name));
  await rmdir(at);
}
// what an update leaves behind it -- the older version, or one never put in place; true once it is gone
export async function drop(root, tries = TRIES) {
  if (!path.basename(root).startsWith(BROUGHT)) return true;
  try { await patiently(() => remove(root), tries); return true; } catch { return false; }
}

// Puts the version unpacked in `root` in the app's place, whatever a Mac's app has been renamed to; elsewhere thing by
// thing, the person's own files in the app's folder left where they are. The old one is moved aside first, and back
// again if anything is refused, the error thrown. Windows moves no file of a running program, and the new version does
// this itself from where it was unpacked: there it is copied, whole before the old one is touched -- the seconds that
// takes, the computer may be shut down and the app still stands.
export async function putInPlace(root, app, { platform = process.platform, tries = platform === 'win32' ? TRIES : 1 } = {}) {
  const unpacked = unpackedIn(root, platform), fresh = platform === 'win32' ? path.join(root, 'copy') : unpacked, aside = path.join(root, 'old'), undo = [];
  if (fresh !== unpacked) await patiently(() => copy(unpacked, fresh), tries);
  const pairs = platform === 'darwin' ? [[fresh, app, aside]] : (await readdir(fresh)).map(name => [path.join(fresh, name), path.join(app, name), path.join(aside, name)]);
  if (platform !== 'darwin') await mkdir(aside, { recursive: true });
  try {
    for (const [, to, old] of pairs) {
      if (!await there(to)) continue;
      await patiently(() => rename(to, old), tries);
      undo.unshift(() => rename(old, to));
    }
    for (const [from, to] of pairs) {
      undo.unshift(() => remove(to));
      await patiently(() => rename(from, to), tries);
    }
  } catch (error) {
    for (const back of undo) await patiently(back, tries).catch(() => {});
    throw error;
  }
}

// true once a program has gone; false if it is still there after `ms`, or is no longer waited for
export async function gone(pid, ms, waited = () => true) {
  for (const until = Date.now() + ms; ; await pause(200)) {
    if (!waited()) return false;
    try { process.kill(pid, 0); } catch (error) { if (error.code === 'ESRCH') return true; }
    if (Date.now() > until) return false;
  }
}

// Whether a newer version is taking the app's place right now, in the folder `root` it was brought into: while it does, the
// file `up` there holds its process's number. An older `up` is one a computer was shut down in the middle of, the number
// another's by now
const AT_WORK_MS = 5 * 60 * 1000;
export function atWork(root) {
  let names = [];
  try { names = fs.readdirSync(root); } catch { /* no such folder: nothing is at work */ }
  return names.some(name => {
    const up = path.join(root, name, 'up');
    try {
      const pid = Number(fs.readFileSync(up, 'utf8'));
      return pid > 0 && Date.now() - fs.statSync(up).mtimeMs < AT_WORK_MS && process.kill(pid, 0);
    } catch { return false; } // none there, or its process gone
  });
}
