import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { after, test } from 'node:test';

import { BROUGHT, PROGRAM, atWork, bring, drop, gone, newest, placeOf, putInPlace, starting, unpackedIn, zipFor } from '../lib/updates.js';

const { build, scripts } = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
const scratch = mkdtempSync(path.join(tmpdir(), 'virtual-ride-updates-'));
after(() => rmSync(scratch, { recursive: true, force: true }));
const folder = (...at) => { const to = path.join(scratch, ...at); mkdirSync(to, { recursive: true }); return to; };
const root = name => mkdtempSync(path.join(folder(name), BROUGHT));
// writes { name: words or { ... } } into a folder, and reads it back so
function lay(at, tree) {
  mkdirSync(at, { recursive: true });
  for (const [name, what] of Object.entries(tree)) if (typeof what === 'string') writeFileSync(path.join(at, name), what); else lay(path.join(at, name), what);
}
const seen = at => Object.fromEntries(readdirSync(at, { withFileTypes: true }).map(e => [e.name, e.isDirectory() ? seen(path.join(at, e.name)) : readFileSync(path.join(at, e.name), 'utf8')]));

const r = (tag, more = {}) => ({ tag_name: tag, html_url: `https://example.com/${tag}`, draft: false, prerelease: false, assets: [], ...more });

test('the newest of the app\'s own releases after this one, never a pack\'s, a draft or a pre-release', () => {
  const list = [r('desktop-v0.2.0'), r('desktop-v0.10.1'), r('packs-v5'), r('desktop-v1.0.0', { draft: true }), r('desktop-v0.11.0', { prerelease: true })];
  assert.deepEqual(newest(list, '0.9.9'), { version: '0.10.1', url: 'https://example.com/desktop-v0.10.1', assets: [] });
  assert.equal(newest(list, '0.10.1'), null);
  assert.equal(newest('not a list', '0.1.0'), null);
});

test('a release\'s zip for this computer, named as the build names it, with the hash GitHub gives', () => {
  const sha256 = 'a'.repeat(64);
  for (const [platform, os] of [['darwin', 'mac'], ['win32', 'win'], ['linux', 'linux']]) for (const arch of ['x64', 'arm64']) {
    assert.ok(build[os].target[0].arch.includes(arch));
    const name = build.artifactName.replace('${version}', '1.2.3').replace('${os}', os).replace('${arch}', arch).replace('${ext}', build[os].target[0].target);
    const asset = { name, size: 7, digest: `sha256:${sha256}`, browser_download_url: `https://example.com/${name}` };
    const release = { version: '1.2.3', assets: [{ ...asset, name: `other-${name}` }, asset] };
    assert.deepEqual(zipFor(release, platform, arch), { url: asset.browser_download_url, size: 7, sha256 });
    assert.equal(zipFor(release, platform, 'riscv64'), null);
    assert.equal(zipFor({ ...release, assets: [{ ...asset, digest: null }] }, platform, arch), null, 'no hash, nothing to check it against');
  }
  assert.equal(zipFor({ version: '1.2.3' }, 'linux', 'x64'), null);
});

test('a Mac whose macOS the app\'s engine no longer takes gets the file made for it, and the usual one once its macOS is newer', () => {
  const asset = name => ({ name, size: 7, digest: `sha256:${'a'.repeat(64)}`, browser_download_url: name });
  const old = /'-c\.artifactName=(.+)'$/.exec(scripts['dist:old-macos'])[1].replace('${version}', '1.2.3').replace('${os}', 'mac').replace('${arch}', 'x64').replace('${ext}', 'zip');
  const release = { version: '1.2.3', assets: ['virtual-ride-1.2.3-mac-x64.zip', old, 'virtual-ride-1.2.3-mac-arm64.zip', 'virtual-ride-1.2.3-linux-x64.zip'].map(asset) };
  const file = (...computer) => (zipFor(release, ...computer) || {}).url;
  for (const macOS of ['10.15.7', '11.7.10', '12.7.6']) assert.equal(file('darwin', 'x64', macOS), old, macOS);
  for (const macOS of ['13.0', '15.7.1', '27.3.1']) assert.equal(file('darwin', 'x64', macOS), 'virtual-ride-1.2.3-mac-x64.zip', macOS);
  assert.equal(file('darwin', 'arm64', '13.0'), 'virtual-ride-1.2.3-mac-arm64.zip');
  assert.equal(file('linux', 'x64', '6.8.0'), 'virtual-ride-1.2.3-linux-x64.zip', 'another system\'s number is no macOS');
  assert.equal(zipFor({ ...release, assets: release.assets.slice(0, 1) }, 'darwin', 'x64', '12.7.6'), null, 'never the usual file, which does not start there');
  process.getSystemVersion = () => '12.7.6'; // Electron's own, which the app goes by
  try { assert.equal(file('darwin', 'x64'), old); } finally { delete process.getSystemVersion; }
});

test('the program of a version, where the build puts it, and the place of the one running', () => {
  assert.deepEqual(PROGRAM, { darwin: `${build.productName}.app/Contents/MacOS/${build.productName}`, win32: `${build.productName}.exe`, linux: build.linux.executableName });
  assert.deepEqual(placeOf('/Applications/My Ride.app/Contents/MacOS/VirtualRide', 'darwin'), { app: '/Applications/My Ride.app', beside: '/Applications' });
  assert.deepEqual(placeOf('/home/rider/ride/virtual-ride', 'linux'), { app: '/home/rider/ride', beside: '/home/rider/ride' });
  assert.equal(placeOf('/private/var/folders/x/T/AppTranslocation/1-2/d/VirtualRide.app/Contents/MacOS/VirtualRide', 'darwin'), null, 'macOS runs a copy nobody may write to');
  assert.deepEqual(starting('/Applications/My Ride.app', ['--a', 'b c'], 'darwin'), ['/usr/bin/open', ['-n', '/Applications/My Ride.app', '--args', '--a', 'b c']]);
  assert.deepEqual(starting('/home/rider/ride', ['--a'], 'linux'), ['/home/rider/ride/virtual-ride', ['--a']]);
});

test('a zip is brought, checked and unpacked; one cut short, changed, missing or no longer wanted is not', async () => {
  const made = folder('made');
  lay(made, { 'a file': 'whole', deep: { program: '#!/bin/sh\n' } });
  chmodSync(path.join(made, 'deep', 'program'), 0o755); symlinkSync('a file', path.join(made, 'link'));
  execFileSync('zip', ['-qry', path.join(scratch, 'made.zip'), '.'], { cwd: made });
  const bytes = readFileSync(path.join(scratch, 'made.zip')), sha256 = createHash('sha256').update(bytes).digest('hex');
  const zip = { url: 'https://example.com/a.zip', size: bytes.length, sha256 };
  const chunks = body => new Response(new ReadableStream({ start(c) { for (let i = 0; i < body.length; i += 100) c.enqueue(body.subarray(i, i + 100)); c.close(); } }));

  const good = root('brought'), told = [];
  await bring(good, zip, { fetch: async url => { assert.equal(url, zip.url); return chunks(bytes); }, progress: done => told.push(done) });
  assert.deepEqual(readdirSync(good), ['new'], 'the zip itself is no longer needed');
  assert.equal(readFileSync(path.join(good, 'new', 'link'), 'utf8'), 'whole');
  assert.equal(execFileSync(path.join(good, 'new', 'deep', 'program')).length, 0, 'a program may still be run');
  assert.deepEqual(told.slice(-2), [bytes.length, null]);
  assert.ok(told.slice(0, -1).every((done, k, all) => !k || done > all[k - 1]), told); // in pieces of any size: Node joins them

  const progress = () => {}, changed = Buffer.from(bytes); changed[200] ^= 1;
  for (const body of [bytes.subarray(0, 150), changed]) {
    const at = root('brought');
    await assert.rejects(bring(at, zip, { fetch: async () => chunks(body), progress }), /^Error: file$/);
    assert.ok(!existsSync(path.join(at, 'new')));
  }
  await assert.rejects(bring(root('brought'), zip, { fetch: async () => new Response('', { status: 404 }), progress }), /HTTP 404/);
  if (process.getuid && process.getuid() !== 0) { // the zip held by another program, as a scanner holds it: it stays, and the version is brought all the same
    const held = root('brought'), hold = () => (existsSync(path.join(held, 'new')) ? chmodSync(held, 0o500) : setImmediate(hold));
    await bring(held, zip, { fetch: async () => chunks(bytes), progress: done => { if (done === null) hold(); } });
    chmodSync(held, 0o700);
    assert.deepEqual([readdirSync(held).sort(), readFileSync(path.join(held, 'new', 'a file'), 'utf8')], [['new', 'new.zip'], 'whole']);
  }
  const stop = new AbortController();
  await assert.rejects(bring(root('brought'), zip, { fetch: async () => chunks(bytes), signal: stop.signal, progress: () => stop.abort() }), { name: 'AbortError' });
});

test('a newer version takes the old one\'s place, thing by thing, and the person\'s own files stay', async () => {
  for (const platform of ['linux', 'win32']) {
    const app = folder(`ride-${platform}`), at = mkdtempSync(path.join(app, BROUGHT));
    lay(app, { program: 'old', 'only old': 'old', resources: { 'app.asar': 'old', gone: 'old' }, 'my ride.tcx': 'mine' });
    lay(unpackedIn(at, platform), { program: 'new', resources: { 'app.asar': 'new' }, added: 'new' });
    await putInPlace(at, app, { platform });
    const { [path.basename(at)]: left, ...now } = seen(app);
    assert.deepEqual(now, { program: 'new', 'only old': 'old', resources: { 'app.asar': 'new' }, added: 'new', 'my ride.tcx': 'mine' }, platform);
    assert.deepEqual(left.old, { program: 'old', resources: { 'app.asar': 'old', gone: 'old' } });
  }
});

test('a Mac\'s app is replaced whole, by the name its member gave it', async () => {
  const beside = folder('Applications'), app = path.join(beside, 'My Ride.app'), at = root('Applications');
  lay(app, { Contents: { a: 'old', b: 'old' } }); lay(unpackedIn(at, 'darwin'), { Contents: { a: 'new' } });
  await putInPlace(at, app, { platform: 'darwin' });
  assert.deepEqual(seen(app), { Contents: { a: 'new' } });
  assert.deepEqual(readdirSync(beside).sort(), [path.basename(at), 'My Ride.app'].sort());
});

test('an update refused half way leaves the old version whole', { skip: process.getuid && process.getuid() === 0 }, async () => {
  const app = folder('half'), at = mkdtempSync(path.join(app, BROUGHT)), old = { a: 'old', b: { c: 'old' }, z: { e: 'old' }, mine: 'mine' };
  lay(app, old); lay(unpackedIn(at, 'linux'), { a: 'new', added: 'new', b: { c: 'new', d: 'new' }, z: { e: 'new' } });
  chmodSync(path.join(at, 'new', 'z'), 0o500); // a folder that may not be moved, the last to be put in place
  await assert.rejects(putInPlace(at, app, { platform: 'linux', tries: 2 }), { code: 'EACCES' });
  chmodSync(path.join(at, 'new', 'z'), 0o700);
  const { [path.basename(at)]: left, ...now } = seen(app);
  assert.deepEqual([now, left.old], [old, {}]);
});

test('on Windows the new version is copied whole before anything of the old one is touched', { skip: process.getuid && process.getuid() === 0 }, async () => {
  const app = folder('copied'), at = mkdtempSync(path.join(app, BROUGHT));
  lay(app, { a: 'old' }); lay(unpackedIn(at, 'win32'), { a: 'new', z: 'new' });
  chmodSync(path.join(at, 'new', 'z'), 0); // one that cannot be read: the copying ends there
  await assert.rejects(putInPlace(at, app, { platform: 'win32', tries: 2 }), { code: 'EACCES' });
  assert.equal(readFileSync(path.join(app, 'a'), 'utf8'), 'old');
  assert.ok(!existsSync(path.join(at, 'old')), 'nothing was moved aside before the copy was whole');
});

test('what an update left is dropped, links not followed, and no other folder ever is', async () => {
  const at = root('left'), mine = folder('left', 'mine');
  lay(at, { new: { deep: { a: 'x' } }, old: {}, 'new.zip': 'x' }); lay(mine, { a: 'mine' }); symlinkSync(mine, path.join(at, 'link'));
  assert.equal(await drop(at), true);
  assert.equal(await drop(at), true, 'gone already');
  assert.equal(await drop(mine), true);
  assert.deepEqual(readdirSync(path.join(scratch, 'left')), ['mine']); assert.deepEqual(seen(mine), { a: 'mine' });
});

test('a program is waited for until it goes, for so long, and no longer than it is wanted', async () => {
  const one = spawn('sleep', ['30']);
  assert.equal(await gone(one.pid, 10), false);
  assert.equal(await gone(one.pid, 60000, () => false), false);
  const wait = gone(one.pid, 60000);
  one.kill(); await once(one, 'exit');
  assert.equal(await wait, true);
  assert.equal(await gone(one.pid, 60000, () => false), false); // gone, but by then nobody wanted it
});

test('a newer version is at work while the process it names is there, and no longer than such work takes', async () => {
  const at = root('work'), one = spawn('sleep', ['30']), up = path.join(at, 'profile-1', 'up');
  assert.deepEqual([undefined, null, path.join(at, 'nowhere'), at].map(atWork), [false, false, false, false]);
  mkdirSync(path.dirname(up)); assert.equal(atWork(at), false);
  writeFileSync(up, ''); assert.equal(atWork(at), false);
  writeFileSync(up, String(one.pid)); assert.equal(atWork(at), true);
  utimesSync(up, new Date(), new Date(Date.now() - 3600 * 1000)); assert.equal(atWork(at), false, 'the number is another\'s by now');
  writeFileSync(up, String(one.pid)); one.kill(); await once(one, 'exit'); assert.equal(atWork(at), false);
});
