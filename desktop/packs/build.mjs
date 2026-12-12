// Builds the app's asset packs from packs/sources.json (issue #618, FR-DSK-041, T065): every file fetched from its
// source, its licence one the list allows, its SHA-256 the one pinned -- else nothing is built. Each pack is a folder
// with its files and pack.json (its id, version, format, files with sizes and SHA-256, and their credits).
//   node packs/build.mjs [out-folder]      (default: packs/build; the app reads it in a working tree)
// With PACKS_URL_BASE set (the release's download address) it also writes <out>/publish/: every file named
// <pack>-v<version>--<file>, and manifest.json listing the versions, merged into PACKS_MANIFEST_BEFORE's when given --
// an older pack stays listed for an older app (FR-DSK-062).
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const sources = JSON.parse(readFileSync(path.join(here, 'sources.json'), 'utf8'));
const out = path.resolve(process.argv[2] || path.join(here, 'build')), cache = path.join(here, '.cache');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const SAFE = /^[a-z0-9][a-z0-9._-]*$/; // a file's name, never a path

export async function fetchPinned(file) {
  if (!sources.licences.includes(file.licence)) throw new Error(`${file.name}: licence ${file.licence} is not one the app may ship`);
  if (!SAFE.test(file.name)) throw new Error(`${file.name}: not a plain file name`);
  mkdirSync(cache, { recursive: true });
  const kept = path.join(cache, file.sha256 || file.name);
  let bytes = existsSync(kept) ? readFileSync(kept) : null;
  if (!bytes) {
    const answer = await fetch(file.url);
    if (!answer.ok) throw new Error(`${file.name}: ${answer.status} from ${file.url}`);
    bytes = Buffer.from(await answer.arrayBuffer());
  }
  const got = sha(bytes);
  if (got !== file.sha256) throw new Error(`${file.name}: SHA-256 ${got}, pinned ${file.sha256 || 'none'}`);
  writeFileSync(kept, bytes);
  return bytes;
}

for (const [id, pack] of Object.entries(sources.packs)) {
  const folder = path.join(out, id), files = [], credits = new Set();
  mkdirSync(folder, { recursive: true });
  for (const file of pack.files) {
    const bytes = await fetchPinned(file);
    writeFileSync(path.join(folder, file.name), bytes);
    files.push({ name: file.name, size: bytes.length, sha256: file.sha256 });
    credits.add(`${file.credit} (${file.licence}, ${file.source})`);
  }
  writeFileSync(path.join(folder, 'pack.json'), JSON.stringify({ id, version: pack.version, format: sources.format, files, credits: [...credits] }, null, 1) + '\n');
  console.log(`${id}: ${files.length} files, ${(files.reduce((n, f) => n + f.size, 0) / 1e6).toFixed(1)} MB`);
}

const base = process.env.PACKS_URL_BASE;
if (base) {
  const publish = path.join(out, 'publish'), before = process.env.PACKS_MANIFEST_BEFORE;
  mkdirSync(publish, { recursive: true });
  const manifest = before && existsSync(before) ? JSON.parse(readFileSync(before, 'utf8')) : { packs: {} };
  for (const [id, pack] of Object.entries(sources.packs)) {
    const listed = [];
    for (const file of pack.files) {
      const name = `${id}-v${pack.version}--${file.name}`, bytes = readFileSync(path.join(out, id, file.name));
      writeFileSync(path.join(publish, name), bytes);
      listed.push({ name: file.name, size: bytes.length, sha256: file.sha256, url: `${base.replace(/\/$/, '')}/${name}` });
    }
    const versions = (manifest.packs[id] || []).filter(v => v.version !== pack.version);
    manifest.packs[id] = [...versions, { version: pack.version, format: sources.format, files: listed }];
  }
  writeFileSync(path.join(publish, 'manifest.json'), JSON.stringify(manifest, null, 1) + '\n');
  console.log(`publish: ${Object.keys(manifest.packs).length} packs listed`);
}
