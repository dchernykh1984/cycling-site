import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { MACOS } from '../lib/updates.js';

const read = file => readFileSync(new URL(file, import.meta.url), 'utf8');
const workflow = read('../../.github/workflows/desktop-release.yml'), languages = read('../release-notes.txt').split(/^## /m).slice(1);

test('the notes of a release name, in each language, every kind of computer it is built for', () => {
  const built = [...workflow.matchAll(/target: --(mac|win|linux) zip((?: --\w+)+)/g)]
    .flatMap(([, system, kinds]) => kinds.trim().split(' ').map(kind => [system, kind.slice(2)]));
  // a Mac's third, by a command of its own (package.json)
  if (/if: runner\.os == 'macOS'\n +run: npm run dist:old-macos\n/.test(workflow)) built.push(['mac', 'x64-old-macos']);
  assert.deepEqual(built.map(one => one.join('-')).sort(), ['linux-arm64', 'linux-x64', 'mac-arm64', 'mac-x64', 'mac-x64-old-macos', 'win-arm64', 'win-x64']);
  assert.equal(languages.length, 3);
  for (const notes of languages) {
    for (const [system, kind] of built) {
      const line = notes.split('\n').find(one => one.startsWith(`- **${{ mac: 'macOS', win: 'Windows', linux: 'Linux' }[system]} `));
      // a Mac's files are told apart by name: which Mac is whose is not in the words "arm64" and "x64"
      assert.ok(line.includes(system === 'mac' ? `\`mac-${kind}\`` : kind), `${system} ${kind}: ${line}`);
    }
  }
});

test('the oldest macOS of the usual file is the engine\'s own, one number for the updater, the site\'s hint and the notes; the old one\'s engine takes 10.15', () => {
  // Electron's package names it: with an engine that says another here, MACOS is raised everywhere -- a release ahead of
  // that engine, for the app its member has picks the next file by the number it was built with
  assert.match(read('../node_modules/electron/README.md'), /^\* macOS \(Ventura and up\)/m);
  assert.equal(MACOS, 13);
  assert.ok(read('../../trainer/static/trainer/app-platform.js').includes(`MACOS = ${MACOS}, OLDEST = 10.15, OLD = "x64-old-macos"`));
  const { config, scripts } = JSON.parse(read('../package.json'));
  assert.match(config.oldMacosElectron, /^32\./); // the last that does
  assert.ok(scripts['dist:old-macos'].includes(' -c.electronVersion=$npm_package_config_oldMacosElectron '));
  for (const notes of languages) assert.match(notes, new RegExp(`macOS ${MACOS}.*macOS 10\\.15( to |\u2013)${MACOS - 1}\\b.*\`mac-x64-old-macos\``), notes.slice(0, 40));
});

test('the first start on a Mac is told in the open, by the names a Mac gives the button, and the command after it', () => {
  // Apple's Russian for Open Anyway is another before macOS 15, and macOS has no Kazakh: its readers see the Russian or the English
  const russian = ['Все равно открыть', 'Подтвердить вход'], names = [russian, [...russian, 'Open Anyway'], ['Open Anyway']];
  for (const [i, notes] of languages.entries()) {
    const open = notes.split('<details>')[0], command = open.indexOf('xattr -dr com.apple.quarantine "/Applications/VirtualRide.app"');
    for (const name of names[i]) assert.ok(open.includes(name) && open.indexOf(name) < command, `${notes.slice(0, 40)}: ${name}`);
  }
});
