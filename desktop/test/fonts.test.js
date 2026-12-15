import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { locate, withOwnFonts } from '../lib/serve.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const PAGE = readFileSync(path.resolve(here, '../../trainer/static/trainer/virtual-ride.html'), 'utf8');
const CSS = readFileSync(path.resolve(here, '../fonts/fonts.css'), 'utf8');

test('the page in the app asks Google for no font: it links the app\'s own', () => {
  const html = withOwnFonts(PAGE);
  assert.doesNotMatch(html, /fonts\.(googleapis|gstatic)\.com/);
  assert.match(html, /<link href="app-fonts\/fonts\.css" rel="stylesheet">/);
});

test('the app carries every family and weight the page asks Google for', () => {
  const asked = new Set();
  for (const [, family, weights] of PAGE.matchAll(/family=([A-Za-z+]+):wght@([0-9;]+)/g))
    for (const weight of weights.split(';')) asked.add(`${family.replace(/\+/g, ' ')} ${weight}`);
  const carried = new Set([...CSS.matchAll(/font-family: '([^']+)';[^}]*?font-weight: (\d+);/g)].map(([, family, weight]) => `${family} ${weight}`));
  assert.ok(asked.size > 0);
  assert.deepEqual([...asked].filter(face => !carried.has(face)), []);
});

test('a font is found in the app\'s fonts, and nothing beside them', () => {
  const roots = { bundle: '/bundle/trainer', fonts: '/app/fonts', page: '/app/page', packs: '/data/packs' };
  assert.equal(locate(roots, 'app://trainer/packs/surfaces/asphalt_diff.jpg'), path.join('/data/packs', 'surfaces', 'asphalt_diff.jpg'));
  assert.equal(locate(roots, 'app://trainer/packs/..%2f..%2fprefs.json'), null);
  assert.equal(locate(roots, 'app://trainer/app/sky.js'), path.join('/app/page', 'sky.js'));
  assert.equal(locate(roots, 'app://trainer/app/..%2f..%2fmain.js'), null);
  assert.equal(locate(roots, 'app://trainer/app-fonts/fonts.css'), path.join('/app/fonts', 'fonts.css'));
  assert.equal(locate(roots, 'app://trainer/virtual-ride.html'), path.join('/bundle/trainer', 'virtual-ride.html'));
  assert.equal(locate(roots, 'app://trainer/app-fonts/..%2fmain.js'), null);
});
