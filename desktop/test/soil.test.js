import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { GROUNDS, startSoil, withSoil } from '../page/soil.js';

// the page's globals soil.js reads; its pictures come at once
function start(preset) {
  const loaded = [];
  globalThis.quality = () => preset;
  globalThis.appHooks = { frame: [] };
  globalThis.window = { THREE: { TextureLoader: class { load(url, done) { loaded.push(url); setImmediate(done); return {}; } }, RepeatWrapping: 1000, NoColorSpace: '' } };
  return { loaded, soil: startSoil() };
}
const lambert = () => ({ isMeshLambertMaterial: true });

test('grass and rock get their grain on medium and high from pictures the app carries; low loads none', () => {
  for (const preset of ['medium', 'high']) {
    const { loaded } = start(preset);
    assert.equal(loaded.length, 2, preset);
    loaded.forEach(url => assert.ok(readFileSync(fileURLToPath(url)).length > 100000, url));
  }
  const { loaded, soil } = start('low');
  assert.deepEqual([loaded, soil.on()], [[], false]);
});

test('the grain has its place in three\'s own Lambert shader, by the ground\'s metres; a shader without it is left alone', () => {
  const { vertexShader, fragmentShader } = THREE.ShaderLib.lambert, { vertex, fragment } = withSoil(vertexShader, fragmentShader, false);
  assert.ok(vertex.includes('vSoilAt = (modelMatrix * vec4(transformed, 1.0)).xyz;'));
  // after the colour, vertex colours and all: the land keeps the web's
  assert.ok(fragment.indexOf('diffuseColor.rgb *= grain;') > fragment.indexOf('#include <color_fragment>'));
  assert.ok(fragment.includes('smoothstep') && withSoil(vertexShader, fragmentShader, true).fragment.includes('float rock = 1.0;'));
  assert.equal(withSoil('void main() {}', fragmentShader, false), null);
});

test('only a route with a land in its own colours is dressed: its ground, its banks and its cuttings, each material once', async () => {
  const { soil } = start('high'), ground = lambert(), cut = lambert(), road = lambert(), stone = lambert(), bank = lambert();
  soil.rock(stone); soil.ground(bank); // a rock that stands on the land and a side road's bank, dressed whatever the route: their own parts give them
  await new Promise(done => setImmediate(() => setImmediate(done)));
  const meshes = [['land', ground], ['land near', ground], ['cut', cut], ['road', road]].map(([name, material]) => ({ isMesh: true, name, material }));
  globalThis.scenery = { traverse: f => meshes.forEach(f) };
  globalThis.world = { T: { route: {} } };
  appHooks.frame.forEach(f => f());
  assert.deepEqual([soil.on(), ground.onBeforeCompile], [false, undefined], 'another route\'s land keeps the web\'s look');
  globalThis.world = { T: { route: { land: {} } } };
  appHooks.frame.forEach(f => f());
  assert.ok(soil.on() && ground.onBeforeCompile && cut.onBeforeCompile && !road.onBeforeCompile);
  assert.notEqual(ground.customProgramCacheKey(), cut.customProgramCacheKey(), 'a cutting is rock whichever way it faces');
  assert.deepEqual([stone, bank].map(m => m.customProgramCacheKey()), [cut, ground].map(m => m.customProgramCacheKey()));
  const shader = { uniforms: {}, vertexShader: THREE.ShaderLib.lambert.vertexShader, fragmentShader: THREE.ShaderLib.lambert.fragmentShader };
  ground.onBeforeCompile(shader);
  assert.ok(shader.uniforms.soilGrass && shader.uniforms.soilRock && shader.fragmentShader.includes('soilRock'));
  assert.deepEqual([...GROUNDS], ['land', 'land near', 'fills', 'cut', 'lawn']);
});

test('where a land says what covers it, its dark colours are crowns seen from afar; no other land and no cutting has them', () => {
  const { vertexShader, fragmentShader } = THREE.ShaderLib.lambert, land = { tones: [[0, '#8d8258']], cover: {} };
  const { fragment } = withSoil(vertexShader, fragmentShader, false, land), at = fragment.indexOf('float wooded = ');
  assert.ok(at > fragment.indexOf('float grain = ') && at < fragment.indexOf('diffuseColor.rgb *= grain;'), 'over the grain the land has');
  const [, high, low] = fragment.match(/wooded = smoothstep\(([\d.]+), ([\d.]+), dot/).map(Number), light = c => new THREE.Color(c).convertLinearToSRGB().toArray().reduce((s, v, i) => s + v * [.3, .59, .11][i], 0);
  assert.ok(light('#4a5a34') < low + .01 && light('#8a7f55') > high, 'scrub and pines, no dry grass'); // the page's colours are the shader's numbers as they are written
  for (const [rock, of] of [[true, land], [false, { tones: land.tones }], [false, undefined]]) assert.ok(!withSoil(vertexShader, fragmentShader, rock, of).fragment.includes('wooded'));
});

test('the pictures\' makers are credited in the app', () => {
  const credits = readFileSync(new URL('../CREDITS.txt', import.meta.url), 'utf8');
  for (const source of ['https://polyhaven.com/a/withered_grass', 'https://polyhaven.com/a/rock_face_03']) assert.ok(credits.includes(source), source);
});

test('mountains with snow get ribs, gullies and snow of their own, the far ones too; a land without snow stays as it was', async () => {
  const { vertexShader, fragmentShader } = THREE.ShaderLib.lambert, land = { tones: [[900, '#6c6a43'], [3400, '#4b4e53']], snow: [2750, 3200, '#eef2f5'] };
  const high = withSoil(vertexShader, fragmentShader, false, land).fragment;
  assert.ok(high.includes('cragAt(') && high.includes('snowFrom = 2750.0000 + 0.0000 * vSnowed.x') && high.includes('/ (3200.0000 - snowFrom)'), 'its snow begins and lies whole where the land says');
  assert.ok(high.indexOf('vec2 cragAt(') < high.indexOf('void main() {'), 'a function is made outside the shader\'s own');
  for (const plain of [{ tones: land.tones }, undefined]) assert.ok(!withSoil(vertexShader, fragmentShader, false, plain).fragment.includes('cragAt('));
  assert.ok(!withSoil(vertexShader, fragmentShader, true, land).fragment.includes('cragAt('), 'a cutting by the road has its own rock');
  // by the road from the fourth height, over the road's own ground: a corner says how near it is (js/land.js own.at)
  const by = withSoil(vertexShader, fragmentShader, false, { ...land, snow: [...land.snow, 3000] });
  assert.ok(by.fragment.includes('snowFrom = 2750.0000 + 250.0000 * vSnowed.x'), 'by the road its snow begins higher');
  assert.ok(by.vertex.startsWith('attribute vec2 snowed;') && by.vertex.includes('vSnowed = snowed;') && by.fragment.startsWith('varying vec2 vSnowed;'));
  // thinner by the road half way up, as thick as anywhere at its whole height: the slopes over the Cosmostation's top went bare
  const [, thick] = by.fragment.match(/float lies = (.+?) - soilUp\.z/), lies = new Function('high', 'vSnowed', 'mix', `return ${thick}`);
  const at = (high, x) => lies(high, { x }, (a, b, k) => a + (b - a) * k);
  assert.ok(at(.5, 1) < .8 * at(.5, 0) && at(1, 1) === at(1, 0), 'whole at its whole height by the road too');
  for (const [rock, of] of [[true, land], [false, { tones: land.tones }]]) {
    const { vertex, fragment } = withSoil(vertexShader, fragmentShader, rock, of);
    assert.ok(!/snowed/i.test(vertex + fragment), 'a corner with no snow told is not asked for it');
  }
  const { soil } = start('high'), far = [lambert(), lambert()], on = [];
  await new Promise(done => setImmediate(() => setImmediate(done)));
  for (const [k, own] of [land, { tones: land.tones }].entries()) {
    globalThis.scenery = { traverse: f => [{ isMesh: true, name: 'relief', material: far[k] }].forEach(f) };
    globalThis.world = { T: { route: { land: own } } };
    appHooks.frame.forEach(f => f());
    on.push(soil.on());
  }
  assert.deepEqual([on, !!far[0].onBeforeCompile, !!far[1].onBeforeCompile], [[true, false], true, false]);
});
