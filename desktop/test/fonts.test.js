import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { locate } from '../lib/serve.js';

const TRAINER = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../trainer/static/trainer');
const PAGE = readFileSync(path.join(TRAINER, 'virtual-ride.html'), 'utf8');
const FONTS = path.join(TRAINER, 'virtual-ride/fonts');
const CSS = readFileSync(path.join(FONTS, 'fonts.css'), 'utf8');

test('the page asks nobody for a font: it links those beside it, on the site and in the app', () => {
  assert.doesNotMatch(PAGE, /fonts\.(googleapis|gstatic)\.com/);
  assert.match(PAGE, /<link rel="stylesheet" href="virtual-ride\/fonts\/fonts\.css">/);
});

test('every font the sheet names is there, in the weights the page is drawn with', () => {
  const files = [...CSS.matchAll(/url\(([^)]+)\)/g)].map(([, name]) => name);
  assert.deepEqual(files.filter(name => !existsSync(path.join(FONTS, name))), []);
  const carried = new Set([...CSS.matchAll(/font-family: '([^']+)';[^}]*?font-weight: (\d+);/g)].map(([, family, weight]) => `${family} ${weight}`));
  assert.deepEqual([...carried].sort(), ['Golos Text 400', 'Golos Text 500', 'Golos Text 600', 'Unbounded 500', 'Unbounded 700']);
});

test('the app serves the page\'s files, its own scripts and packs, and nothing beside them', () => {
  const roots = { bundle: '/bundle/trainer', page: '/app/page', packs: '/data/packs' };
  assert.equal(locate(roots, 'app://trainer/packs/surfaces/asphalt_diff.jpg'), path.join('/data/packs', 'surfaces', 'asphalt_diff.jpg'));
  assert.equal(locate(roots, 'app://trainer/packs/..%2f..%2fprefs.json'), null);
  assert.equal(locate(roots, 'app://trainer/app/sky.js'), path.join('/app/page', 'sky.js'));
  assert.equal(locate(roots, 'app://trainer/app/..%2f..%2fmain.js'), null);
  assert.equal(locate(roots, 'app://trainer/virtual-ride.html'), path.join('/bundle/trainer', 'virtual-ride.html'));
  assert.equal(locate(roots, 'app://trainer/virtual-ride/fonts/fonts.css'), path.join('/bundle/trainer', 'virtual-ride', 'fonts', 'fonts.css'));
});
