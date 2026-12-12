import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs, { existsSync, mkdtempSync, readdirSync } from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';

import { FORMAT, download, kept, pick, refresh, sound } from '../lib/packs.js';

const bytes = Buffer.from('asphalt'), sha = createHash('sha256').update(bytes).digest('hex');
const file = (name, more = {}) => ({ name, size: bytes.length, sha256: sha, url: `https://example.com/${name}`, ...more });

test('the newest version in a format this app reads', () => {
  const manifest = { packs: { surfaces: [{ version: 1, format: FORMAT }, { version: 3, format: FORMAT + 1 }, { version: 2, format: FORMAT }] } };
  assert.equal(pick(manifest, 'surfaces').version, 2);
  assert.equal(pick(manifest, 'trees'), null);
});

test('a listing with a path, code, a bad hash or an http address is not taken', () => {
  assert.equal(sound({ files: [file('asphalt.jpg')] }), true);
  for (const bad of [file('../main.js'), file('model.js'), file('x.jpg', { sha256: 'zz' }), file('x.jpg', { url: 'http://example.com/x' })])
    assert.equal(sound({ files: [bad] }), false, bad.name);
  assert.equal(sound({ files: [] }), false);
});

test('a pack is checked file by file and put in place whole, or not at all', async () => {
  const root = mkdtempSync(path.join(tmpdir(), 'packs-'));
  const pack = { version: 2, format: FORMAT, files: [file('asphalt.jpg')] };
  assert.equal(await download(root, 'surfaces', pack, async () => bytes), 2);
  assert.equal(kept(root, 'surfaces').version, 2);
  await assert.rejects(download(root, 'surfaces', { ...pack, version: 3 }, async () => Buffer.from('tampered')));
  assert.equal(kept(root, 'surfaces').version, 2); // the kept one stays
  assert.deepEqual(readdirSync(root), ['surfaces']);
  assert.equal(existsSync(path.join(root, 'surfaces.new')), false);
});

test('a pack kept in another version is replaced by the manifest\'s, one kept as it names is left, one missing is got', async () => {
  const root = mkdtempSync(path.join(tmpdir(), 'packs-')), listing = version => ({ version, format: FORMAT, files: [file('asphalt.jpg')] });
  let fetched = 0;
  const fetchBytes = async () => { fetched++; return bytes; };
  await refresh(root, { packs: { surfaces: [listing(1)] } }, ['surfaces', 'creatures'], fetchBytes);
  assert.deepEqual([kept(root, 'surfaces').version, fetched], [1, 1]);
  await refresh(root, { packs: { surfaces: [listing(1)] } }, ['surfaces'], fetchBytes);
  assert.equal(fetched, 1);
  await refresh(root, { packs: { surfaces: [listing(1), listing(2)] } }, ['surfaces'], fetchBytes);
  assert.deepEqual([kept(root, 'surfaces').version, fetched], [2, 2]);
});

test('a new pack the system will not put in place leaves the kept one where it was', async () => {
  const root = mkdtempSync(path.join(tmpdir(), 'packs-')), listing = version => ({ version, format: FORMAT, files: [file('asphalt.jpg')] });
  await download(root, 'surfaces', listing(1), async () => bytes);
  // Windows refuses to rename a folder of fresh files a scanner holds open
  const real = fs.renameSync;
  fs.renameSync = (from, to) => { if (from.endsWith('surfaces.new')) throw Object.assign(new Error('EPERM'), { code: 'EPERM' }); return real(from, to); };
  syncBuiltinESMExports();
  try { await assert.rejects(download(root, 'surfaces', listing(2), async () => bytes)); } finally { fs.renameSync = real; syncBuiltinESMExports(); }
  assert.equal(kept(root, 'surfaces').version, 1);
});
