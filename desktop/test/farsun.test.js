import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';

import { FAR_SUN, FAR_SUN_UNIFORMS, SUN_INFO, hookMaterial, lazyGrid, patchShader, sunSeen } from '../page/farsun.js';

const { ShaderChunk, ShaderLib } = THREE;

// a plain with a ridge across it: 500 m high from x = 2200 to 2800 m, its sides falling 1 in 2
const ridge = x => Math.max(0, Math.min(500, 500 - (Math.abs(x - 2500) - 300) * 0.5));
const plain = (x, z) => ridge(x);
// the way to a sun 5 degrees up, over the ridge (+x)
const deg = Math.PI / 180, low = { x: Math.cos(5 * deg), y: Math.sin(5 * deg), z: 0 };

test("a far ridge between a point and a low sun shades it, a point far enough off sees the sun past it (2026-12-19)", () => {
  assert.equal(sunSeen(plain, 0, 0, low), 0, '2.2 km off, the ridge stands 13 degrees up');
  assert.equal(sunSeen(plain, -12000, 0, low), 1, '14.2 km off, 2 degrees up');
  // where the ridge's top stands as high as the sun: the disc half seen, the edge a band as wide as the sun is
  const edge = 2200 - 500 / Math.tan(5 * deg);
  const half = sunSeen(plain, edge, 0, low);
  assert.ok(half > 0.2 && half < 0.8, `half the disc at the edge: ${half}`);
  assert.ok(sunSeen(plain, edge - 450, 0, low) > half && sunSeen(plain, edge + 450, 0, low) < half, 'more of it further off');
});

test("a sun behind the point or overhead is seen whole, and a point with no ground under it is left lit", () => {
  const behind = { x: -low.x, y: low.y, z: 0 };
  assert.equal(sunSeen(plain, 0, 0, behind), 1);
  assert.equal(sunSeen(plain, 0, 0, { x: 0, y: 1, z: 0 }), 1);
  assert.equal(sunSeen(() => null, 0, 0, low), 1);
  // a ridge past the land looked at, past FAR_SUN.reach, shades nothing
  assert.equal(sunSeen(x => (Math.abs(x - FAR_SUN.reach - 3000) < 1000 ? 9000 : 0), 0, 0, low), 1);
});

test('the heights grid works out a node once, when first asked, and lies between its nodes', () => {
  let asked = 0;
  const at = lazyGrid((x, z) => { asked++; return x + 2 * z; }, 0, 0, 100, 10);
  assert.equal(at(150, 250), 150 + 500);
  assert.equal(asked, 4);
  at(160, 260);
  assert.equal(asked, 4, 'the same four nodes');
  assert.equal(at(-1, 0), null);
  assert.equal(at(950, 0), null, 'past the last node');
  const holed = lazyGrid((x, z) => (x === 100 ? null : 1), 0, 0, 100, 4);
  assert.equal(holed(50, 50), null, 'a node with no ground');
});

test("every lit material's sun is taken as much as the field says, the moon's light left alone", () => {
  // three's chunk names the light once, in its loop over the directional lights: a newer three moving it fails here
  assert.equal(ShaderChunk.lights_fragment_begin.split(SUN_INFO).length - 1, 1);
  for (const kind of ['lambert', 'phong', 'standard']) {
    const sh = { uniforms: {}, vertexShader: ShaderLib[kind].vertexShader, fragmentShader: ShaderLib[kind].fragmentShader };
    patchShader(sh, ShaderChunk.lights_fragment_begin);
    assert.equal(sh.uniforms.farSunMap1, FAR_SUN_UNIFORMS.farSunMap1, 'one field for every material');
    assert.ok(sh.vertexShader.includes('#include <project_vertex>\nvec4 farSunWorld'), kind);
    assert.ok(!sh.fragmentShader.includes('#include <lights_fragment_begin>'), kind);
    const loop = sh.fragmentShader.slice(sh.fragmentShader.indexOf('for ( int i = 0; i < NUM_DIR_LIGHTS'));
    assert.ok(loop.indexOf('#if ( UNROLLED_LOOP_INDEX == 0 )\n\t\tdirectLight.color *= farSunAt( vFarSunXZ );') > loop.indexOf(SUN_INFO), kind);
  }
});

test("a material hooked keeps its own hook, called as itself, and a program of its own (review)", () => {
  const hooked = new WeakSet(), shader = () => ({ uniforms: {}, vertexShader: ShaderLib.lambert.vertexShader, fragmentShader: ShaderLib.lambert.fragmentShader });
  const plain = new THREE.MeshLambertMaterial(), unhooked = new THREE.MeshLambertMaterial();
  const own = new THREE.MeshLambertMaterial();
  own.onBeforeCompile = function (sh) { sh.marked = this; };
  const keyed = new THREE.MeshStandardMaterial();
  keyed.customProgramCacheKey = () => 'its own';
  assert.ok(hookMaterial(plain, THREE, hooked) && hookMaterial(own, THREE, hooked) && hookMaterial(keyed, THREE, hooked));
  assert.equal(hookMaterial(plain, THREE, hooked), false, 'once');
  assert.equal(hookMaterial(new THREE.MeshBasicMaterial(), THREE, hooked), false, 'no light, no shade');
  const sh = shader();
  own.onBeforeCompile(sh);
  assert.equal(sh.marked, own, 'its own hook, with itself for this');
  assert.ok(sh.fragmentShader.includes('farSunAt( vFarSunXZ )'), 'and the shade');
  const keys = [plain, own, keyed, unhooked].map(m => m.customProgramCacheKey());
  assert.equal(new Set(keys).size, 4, keys.join(' / '));
  assert.equal(keys[2], 'its own|farSun');
});

test("a lake's and a river's glint of the sun are taken in a far ridge's shade too (review)", () => {
  for (const file of ['water.js', 'streams.js']) {
    const code = readFileSync(new URL(`../page/${file}`, import.meta.url), 'utf8');
    assert.ok(code.includes('...FAR_SUN_UNIFORMS') && code.includes('FIELD_GLSL') && code.includes('farSunAt(vWP.xz)'), file);
  }
});

test('the app starts the shade with its sky', () => {
  const app = readFileSync(new URL('../page/app.js', import.meta.url), 'utf8');
  assert.ok(app.includes("import { startFarSun } from './farsun.js';") && /^window\.appFarSun = startFarSun\(window\.appSky\);/m.test(app));
});
