import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { DETAILS, DETAIL_MEAN, detailOf, startSurfaces, withDetail } from '../page/surfaces.js';

// the page's globals surfaces.js reads, as the app's page has them; what it loads and what it asks the app for
function start(preset) {
  const loaded = [], asked = [];
  globalThis.quality = () => preset;
  globalThis.appHooks = { frame: [] };
  globalThis.renderer = { capabilities: { getMaxAnisotropy: () => 16 } };
  globalThis.rng = seed => { let a = seed; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  globalThis.window = {
    THREE: { TextureLoader: class { load(url) { loaded.push(url); return {}; } }, DataTexture: class { constructor() { this.repeat = { set() {} }; } }, RepeatWrapping: 1000, NoColorSpace: '' },
    desktop: { asset: () => null, fetchPacks: ids => asked.push(ids) },
  };
  startSurfaces();
  return { loaded, asked };
}

test('the road\'s asphalt and the shoulders\' grain on medium and high are the app\'s own pictures, no pack asked for; on low none is loaded', () => {
  for (const preset of ['medium', 'high']) {
    const { loaded, asked } = start(preset);
    assert.equal(loaded.length, 1 + Object.keys(DETAILS).length, preset);
    // files the app carries, there to be read
    loaded.forEach(url => assert.ok(readFileSync(fileURLToPath(url)).length > 100000, url));
    assert.deepEqual(asked, [], preset);
  }
  assert.deepEqual(start('low'), { loaded: [], asked: [] });
});

test('the app\'s asphalt is the file the surfaces pack pins: Poly Haven\'s, under its licence', () => {
  const sources = JSON.parse(readFileSync(new URL('../packs/sources.json', import.meta.url), 'utf8'));
  const pinned = sources.packs.surfaces.files.find(f => f.name === 'asphalt_nor.jpg');
  const own = createHash('sha256').update(readFileSync(new URL('../page/textures/asphalt_nor.jpg', import.meta.url))).digest('hex');
  assert.deepEqual([own, pinned.licence], [pinned.sha256, 'CC0-1.0']);
});

test('a town\'s shoulders are its pavement\'s paving stones, every other road\'s gravel (2026-12-18)', () => {
  assert.deepEqual(['gorge', 'steppe', 'racetrack', 'city', undefined].map(detailOf), ['gravel', 'gravel', 'gravel', 'pavers', 'pavers']);
});

test('a shoulder\'s grain lies by the ground\'s metres and keeps its colour, a biome\'s verge too', () => {
  const vertex = 'void main() {\n#include <begin_vertex>\n}', fragment = 'void main() {\n#include <color_fragment>\n}';
  const { vertex: v, fragment: f } = withDetail(vertex, fragment, 2);
  // its place on the ground, not its texture coordinates: the roads going on have none
  assert.ok(v.startsWith('varying vec2 vDetailAt;') && v.includes('vDetailAt = (modelMatrix * vec4(transformed, 1.0)).xz / 2.000;'), v);
  // after the colour, vertex colours and all, times the shade over its mean: the web's colour on average
  assert.ok(f.includes(`#include <color_fragment>\n  diffuseColor.rgb *= texture2D(detailMap, vDetailAt).r / ${DETAIL_MEAN.toFixed(3)};`), f);
  assert.ok(f.startsWith('uniform sampler2D detailMap;\nvarying vec2 vDetailAt;'));
  // a shader with nowhere to put it is left as it is -- the shoulder the web's colour -- rather than failing each frame
  assert.equal(withDetail('void main() {}', fragment, 2), null);
});

test('the shoulders\' grain has its place in three\'s own Lambert shader, the one the app carries', () => {
  const { vertexShader, fragmentShader } = THREE.ShaderLib.lambert;
  assert.ok(withDetail(vertexShader, fragmentShader, 2));
});

test('the shoulders\' pictures are credited: Poly Haven\'s, under CC0', () => {
  const credits = readFileSync(new URL('../CREDITS.txt', import.meta.url), 'utf8');
  for (const source of ['https://polyhaven.com/a/gravel_road', 'https://polyhaven.com/a/patterned_concrete_pavers']) assert.ok(credits.includes(source), source);
});
