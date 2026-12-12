// The desktop app's next version (issue #618, FR-DSK-060): from the conventional commits since its last release tag
// (desktop-v*) that touched the app or the shared trainer code -- a breaking change moves the major, a feature the
// minor, anything else the patch; a change to the packs alone moves none, the packs being released on their own
// (desktop-packs.yml). With no tag yet, the version package.json names. Prints the version alone.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const TAG = 'desktop-v';
export const PATHS = ['desktop', 'trainer/static/trainer'];

export function bump(version, subjects) {
  const [major, minor, patch] = version.split('.').map(Number);
  if (subjects.some(s => /^[a-z]+(\([^)]*\))?!:/.test(s) || /BREAKING CHANGE/.test(s))) return `${major + 1}.0.0`;
  if (subjects.some(s => /^feat(\([^)]*\))?:/.test(s))) return `${major}.${minor + 1}.0`;
  return `${major}.${minor}.${patch + 1}`;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const git = (...args) => execFileSync('git', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  let last = '';
  try { last = git('describe', '--tags', '--match', `${TAG}*`, '--abbrev=0'); } catch { last = ''; }
  const here = path.dirname(fileURLToPath(import.meta.url));
  if (!last) {
    console.log(JSON.parse(readFileSync(path.join(here, '..', 'package.json'), 'utf8')).version);
  } else {
    const subjects = git('log', '--format=%s', `${last}..HEAD`, '--', ...PATHS.map(p => path.join(here, '..', '..', p)), `:(exclude)${path.join(here, '..', 'packs')}`).split('\n').filter(Boolean);
    console.log(bump(last.slice(TAG.length), subjects));
  }
}
