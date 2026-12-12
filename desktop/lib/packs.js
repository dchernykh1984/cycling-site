// The asset packs the high preset draws with (issue #618, FR-DSK-062): published apart from the app's releases, each
// file on its own -- nothing to unpack, so nothing can land outside a pack's folder -- listed in a manifest with its
// size and SHA-256. The app takes the newest version of a pack in a format it reads, checks every file, keeps the pack
// in its user data, and replaces it only when the manifest names another. A pack holds no code.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';

export const FORMAT = 1; // the packs' layout this app reads
export const BUDGET = 500 * 1024 * 1024; // a pack's size at most
const SAFE = /^[a-z0-9][a-z0-9._-]*$/;
const CODE = /\.(js|mjs|cjs|wasm|html|htm|exe|dll|so|dylib|sh|bat|cmd|ps1)$/i;

// the newest version of a pack this app can read, from the manifest's list: { version, format, files: [...] } or null
export function pick(manifest, id) {
  const versions = ((manifest && manifest.packs) || {})[id];
  return (Array.isArray(versions) ? versions : []).filter(v => v.format === FORMAT).sort((a, b) => b.version - a.version)[0] || null;
}

// whether a pack's listing can be taken: plain file names, no code, within the budget
export function sound(pack) {
  if (!pack || !Array.isArray(pack.files) || !pack.files.length) return false;
  const total = pack.files.reduce((n, f) => n + (f.size || 0), 0);
  return total <= BUDGET && pack.files.every(f => SAFE.test(f.name || '') && !CODE.test(f.name) && /^[0-9a-f]{64}$/.test(f.sha256 || '') && /^https:\/\//.test(f.url || ''));
}

// the pack this computer keeps, or null
export function kept(root, id) {
  try { return JSON.parse(readFileSync(path.join(root, id, 'pack.json'), 'utf8')); } catch { return null; }
}

// Downloads a pack beside the one kept, checks every file, and puts it in place at once; fetchBytes(url) -> Buffer
export async function download(root, id, pack, fetchBytes) {
  if (!sound(pack)) throw new Error(`pack ${id}: its listing is not one the app takes`);
  const fresh = path.join(root, `${id}.new`), done = path.join(root, id);
  rmSync(fresh, { recursive: true, force: true });
  mkdirSync(fresh, { recursive: true });
  for (const f of pack.files) {
    const bytes = await fetchBytes(f.url);
    if (bytes.length !== f.size || createHash('sha256').update(bytes).digest('hex') !== f.sha256) {
      rmSync(fresh, { recursive: true, force: true });
      throw new Error(`pack ${id}: ${f.name} is not the file the manifest names`);
    }
    writeFileSync(path.join(fresh, f.name), bytes);
  }
  writeFileSync(path.join(fresh, 'pack.json'), JSON.stringify({ id, version: pack.version, format: pack.format, files: pack.files.map(({ name, size, sha256 }) => ({ name, size, sha256 })) }));
  // the kept one set aside, not deleted, until the new one is in place: a rename Windows refuses (a scanner holding a
  // fresh file) leaves the kept pack where it was
  const aside = path.join(root, `${id}.old`);
  rmSync(aside, { recursive: true, force: true });
  if (existsSync(done)) renameSync(done, aside);
  try { renameSync(fresh, done); } catch (error) { if (existsSync(aside)) renameSync(aside, done); throw error; }
  rmSync(aside, { recursive: true, force: true });
  return pack.version;
}

// Brings the packs named to the manifest's: one the computer lacks, or keeps in another version, is downloaded; one it
// keeps as the manifest names it is left as it is
export async function refresh(root, manifest, ids, fetchBytes) {
  for (const id of ids) {
    const pack = pick(manifest, id), have = kept(root, id);
    if (pack && (!have || have.version !== pack.version)) await download(root, id, pack, fetchBytes);
  }
}
