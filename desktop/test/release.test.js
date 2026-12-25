import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = file => readFileSync(new URL(file, import.meta.url), 'utf8');

test('the notes of a release name, in each language, every kind of computer it is built for', () => {
  const built = [...read('../../.github/workflows/desktop-release.yml').matchAll(/target: --(mac|win|linux) zip((?: --\w+)+)/g)]
    .flatMap(([, system, kinds]) => kinds.trim().split(' ').map(kind => [system, kind.slice(2)]));
  assert.deepEqual(built.map(one => one.join('-')).sort(), ['linux-arm64', 'linux-x64', 'mac-arm64', 'mac-x64', 'win-arm64', 'win-x64']);
  const languages = read('../release-notes.txt').split(/^## /m).slice(1);
  assert.equal(languages.length, 3);
  for (const notes of languages) {
    for (const [system, kind] of built) {
      const line = notes.split('\n').find(one => one.startsWith(`- **${{ mac: 'macOS', win: 'Windows', linux: 'Linux' }[system]} `));
      // a Mac's two files are told apart by name: which Mac is whose is not in the words "arm64" and "x64"
      assert.ok(line.includes(system === 'mac' ? `\`mac-${kind}\`` : kind), `${system} ${kind}: ${line}`);
    }
  }
});
