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
  globalThis.window = {
    // a picture that has come at once
    THREE: { TextureLoader: class { load(url, done) { loaded.push(url); if (done) done(); return {}; } }, RepeatWrapping: 1000, NoColorSpace: '' },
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

test('a town\'s shoulders are its pavement\'s paving stones, a racetrack\'s a fine even grain but for its pebbles and yards, every other road\'s gravel (2026-12-18, 2026-12-28)', () => {
  assert.deepEqual(['gorge', 'steppe', 'racetrack', 'city', undefined].map(s => detailOf(s)), ['gravel', 'gravel', 'fine', 'pavers', 'pavers']);
  assert.deepEqual(['gravel', 'paving', 'runoff', 'concrete'].map(of => detailOf('racetrack', of)), ['gravel', 'gravel', 'fine', 'fine']);
  // a square's asphalt is a road's, its paving a pavement's, by a gorge's road too (Medeu's by the rink)
  assert.deepEqual(['tarmac', 'slabs'].map(of => detailOf('gorge', of)), ['fine', 'pavers']);
});

test('a shoulder\'s grain lies by the ground\'s metres and keeps its colour, a biome\'s verge too', () => {
  const vertex = 'void main() {\n#include <begin_vertex>\n}', fragment = 'void main() {\n#include <color_fragment>\n}';
  const { vertex: v, fragment: f } = withDetail(vertex, fragment, 2);
  // its place on the ground, not its texture coordinates: the roads going on have none
  assert.ok(v.startsWith('varying vec2 vDetailAt;') && v.includes('vDetailAt = (modelMatrix * vec4(transformed, 1.0)).xz / 2.000;'), v);
  // after the colour, vertex colours and all, times the shade over its mean: the web's colour on average
  assert.ok(f.includes(`#include <color_fragment>\n  diffuseColor.rgb *= mix(1.0, texture2D(detailMap, vDetailAt).r / ${DETAIL_MEAN.toFixed(3)}, 1.000);`), f);
  assert.ok(withDetail(vertex, fragment, 2, .3).fragment.includes(', 0.300);')); // a part of the shade, where the grain is faint
  assert.ok(f.startsWith('uniform sampler2D detailMap;\nvarying vec2 vDetailAt;'));
  // a shader with nowhere to put it is left as it is -- the shoulder the web's colour -- rather than failing each frame
  assert.equal(withDetail('void main() {}', fragment, 2), null);
});

test('the shoulders\' grain has its place in three\'s own Lambert shader, the one the app carries', () => {
  const { vertexShader, fragmentShader } = THREE.ShaderLib.lambert;
  assert.ok(withDetail(vertexShader, fragmentShader, 2));
});

test('every shoulder -- the roads\' going on too -- draws with a copy of its material, a town\'s paving stones, a racetrack\'s fine grain, else gravel', () => {
  const lambert = () => ({ isMeshLambertMaterial: true, clone() { return { ...this, copy: true }; } });
  for (const [scenery, kind] of [['city', 'pavers'], ['steppe', 'gravel'], ['racetrack', 'fine']]) {
    start('high');
    const shared = lambert(), mapped = { ...lambert(), map: {} }, several = [lambert()];
    const meshes = [
      { name: 'shoulders', material: shared }, { name: 'onward shoulders', material: shared }, { name: 'shoulders', material: mapped }, { name: 'shoulders', material: several },
      { name: 'land', material: lambert() }, { name: 'grounds', userData: { of: 'gravel' }, material: lambert() }, { name: 'grounds', userData: { of: 'blue' }, material: lambert() },
    ].map(mesh => ({ isMesh: true, userData: {}, ...mesh }));
    globalThis.world = { T: { route: { scenery, width: 8 } } };
    globalThis.scenery = { traverse: f => meshes.forEach(f) };
    appHooks.frame.forEach(hook => hook());
    const [a, b, c, d, land, bed, painted] = meshes.map(m => m.material);
    assert.ok(bed.copy && !painted.copy, scenery); // a racetrack's gravel has the grain, what is painted on its run-off none
    // the two sharing one material share one copy; the web's own is left as it was
    assert.ok(a.copy && a === b && !shared.copy && shared.onBeforeCompile === undefined, scenery);
    assert.equal(a.customProgramCacheKey(), `shoulder:${kind}`, scenery);
    // one with a picture of its own, or several materials, and what is no shoulder: as the web draws them
    assert.ok(c === mapped && d === several && !land.copy, scenery);
    // the copy's shader takes the picture: three's own Lambert shader, as it hands it over
    const shader = { uniforms: {}, vertexShader: THREE.ShaderLib.lambert.vertexShader, fragmentShader: THREE.ShaderLib.lambert.fragmentShader };
    a.onBeforeCompile(shader);
    assert.ok(shader.uniforms.detailMap && shader.vertexShader.includes('vDetailAt') && shader.fragmentShader.includes('detailMap'), scenery);
  }
  delete globalThis.world; delete globalThis.scenery;
});

test('the shoulders\' pictures are credited: Poly Haven\'s, under CC0', () => {
  const credits = readFileSync(new URL('../CREDITS.txt', import.meta.url), 'utf8');
  for (const source of ['https://polyhaven.com/a/gravel_road', 'https://polyhaven.com/a/patterned_concrete_pavers']) assert.ok(credits.includes(source), source);
});
