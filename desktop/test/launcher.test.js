import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const LAUNCHER = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../linux/virtual-ride.sh');
const run = (restricted, lang) => {
  const file = path.join(mkdtempSync(path.join(tmpdir(), 'userns-')), 'userns');
  writeFileSync(file, restricted ? '1\n' : '0\n');
  return execFileSync('sh', [LAUNCHER], { env: { PATH: process.env.PATH, VIRTUAL_RIDE_DRY: '1', VIRTUAL_RIDE_USERNS_FILE: file, LANG: lang }, encoding: 'utf8' });
};

test('with AppArmor\'s restriction on and no profile the launcher says so, in the system\'s language, and offers one', () => {
  const said = run(true, 'ru_RU.UTF-8');
  assert.match(said, /Этот Linux не даёт приложениям/);
  assert.match(said, /dry: would offer \/etc\/apparmor\.d\/virtual-ride-\d+/);
  assert.match(run(true, 'de_DE.UTF-8'), /This Linux keeps apps/);
  assert.match(run(true, 'kk_KZ.UTF-8'), /Бұл Linux/);
});

test('without the restriction it starts the app at once', () => {
  assert.match(run(false, 'en_US.UTF-8'), /dry: would start .*\/virtual-ride$/m);
});
