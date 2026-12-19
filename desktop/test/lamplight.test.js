import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';

import { hookMaterial } from '../page/farsun.js';
import { POOLS, REAL_LIGHTS, STOPS_GLSL, lampLit, nearestPools, poolShare } from '../page/lamplight.js';

test('a lamp\'s pool is brightest under it, a third of that by half way out and nothing at its rim, with no step anywhere', () => {
  assert.equal(poolShare(0), 0.9);
  assert.ok(Math.abs(poolShare(0.45) - 0.35) < 1e-9);
  assert.equal(poolShare(1), 0);
  assert.equal(poolShare(1.5), 0);
  let last = poolShare(0);
  for (let r = 0.01; r <= 1.0001; r += 0.01) { // ever dimmer outward, never by a jump: no edge drawn in the light
    const v = poolShare(r);
    assert.ok(v <= last + 1e-12 && last - v < 0.02, `${r}: ${last} -> ${v}`);
    last = v;
  }
});

test('the pools lit are the nearest a place, nearest first, as many as the shaders take', () => {
  const pools = Array.from({ length: 100 }, (_, k) => ({ x: k * 25, y: 0, z: 0, half: 14 }));
  const near = nearestPools(pools, 1000, 10);
  assert.equal(near.length, POOLS);
  assert.equal(near[0].x, 1000);
  assert.ok(near.every((p, k) => k === 0 || Math.abs(p.x - 1000) >= Math.abs(near[k - 1].x - 1000)));
  assert.deepEqual(nearestPools([], 0, 0), []);
});

test('the shaders\' pool between its stops is the pool here: their own code run at every hundredth of the way out', () => {
  const mix = (x, y, t) => (Array.isArray(x) ? x.map((v, i) => v + (y[i] - v) * t) : x + (y - x) * t), vec3 = (...v) => v;
  const run = new Function('r', 'mix', 'vec3', `let a = 0, c = [0, 0, 0]; ${STOPS_GLSL.replace(/float t/g, 'let t')}; return a;`);
  for (let r = 0; r < 1; r += 0.01) assert.ok(Math.abs(run(r, mix, vec3) - poolShare(r)) < 1e-9, String(r));
});

test('three\'s lighting text has the lines a tree\'s real lights are left out by: a newer three moving them fails here', () => {
  for (const line of REAL_LIGHTS) assert.equal(THREE.ShaderChunk.lights_fragment_begin.split(line).length - 1, 1, line);
});

test('a baked tree keeps the far ridge\'s shade and loses its real lights, whichever of the two patches comes first', () => {
  const shader = () => ({ uniforms: {}, vertexShader: THREE.ShaderLib.lambert.vertexShader, fragmentShader: THREE.ShaderLib.lambert.fragmentShader });
  for (const lampsFirst of [true, false]) {
    const m = new THREE.MeshLambertMaterial(), hooked = new WeakSet();
    if (lampsFirst) { lampLit(THREE, m, { albedo: true }); hookMaterial(m, THREE, hooked); }
    else { hookMaterial(m, THREE, hooked); lampLit(THREE, m, { albedo: true }); }
    const sh = shader();
    m.onBeforeCompile(sh, null);
    const f = sh.fragmentShader, how = lampsFirst ? 'the lamps first' : 'the ridge first';
    assert.ok(f.includes('directLight.color *= farSunAt( vFarSunXZ );'), how); // the ridge's shade kept
    assert.ok(!f.includes('NUM_POINT_LIGHTS > 0 ) && defined( RE_Direct )') && !f.includes('NUM_SPOT_LIGHTS > 0 ) && defined( RE_Direct )'), how);
    // its pools kept near the tree's foot, not each pixel's own height: a crown over 6 m up took none (review)
    assert.ok(f.includes('diffuseColor.rgb * lampPoolLight(vLampAt, vLampFoot)') && sh.vertexShader.includes('vLampFoot ='), how);
    // its foot its shape's own (trees.js lampFootY): a real map's crown stands over its origin, its foot under it
    assert.ok(sh.vertexShader.includes('attribute float lampFootY;') && sh.vertexShader.includes('lampFoot = vec4(0.0, lampFootY, 0.0, 1.0)'), how);
  }
  // the ground's: added to its light, its real lights kept, its own hook run first
  const ground = new THREE.MeshLambertMaterial();
  ground.onBeforeCompile = sh => { sh.marked = true; };
  lampLit(THREE, ground);
  const sh = shader();
  ground.onBeforeCompile(sh, null);
  assert.ok(sh.marked && sh.fragmentShader.includes('outgoingLight += lampPoolLight(vLampAt, vLampAt.y)') && sh.fragmentShader.includes('#include <lights_fragment_begin>'));
});
