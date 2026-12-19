import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';

import { hookMaterial } from '../page/farsun.js';
import { GLSL, POOLS, POOL_STOPS, lampLit, nearestPools, poolShare } from '../page/lamplight.js';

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

test('the pools lit are the nearest the camera, nearest first, as many as the shaders take', () => {
  const pools = Array.from({ length: 100 }, (_, k) => ({ x: k * 25, y: 0, z: 0, half: 14 }));
  const near = nearestPools(pools, 1000, 10);
  assert.equal(near.length, POOLS);
  assert.equal(near[0].x, 1000);
  assert.ok(near.every((p, k) => k === 0 || Math.abs(p.x - 1000) >= Math.abs(near[k - 1].x - 1000)));
  assert.deepEqual(nearestPools([], 0, 0), []);
});

test('the shaders\' pool is made from the same stops as the pool here: each stop\'s place and brightness in it', () => {
  for (const [r, a] of POOL_STOPS) assert.ok(GLSL.includes(r.toFixed(3)) && GLSL.includes(a.toFixed(3)), String(r));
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
    assert.ok(f.includes('diffuseColor.rgb * lampPoolLight(vLampAt)') && sh.vertexShader.includes('vLampAt ='), how);
  }
  // the ground's: added to its light, its real lights kept, its own hook run first
  const ground = new THREE.MeshLambertMaterial();
  ground.onBeforeCompile = sh => { sh.marked = true; };
  lampLit(THREE, ground);
  const sh = shader();
  ground.onBeforeCompile(sh, null);
  assert.ok(sh.marked && sh.fragmentShader.includes('outgoingLight += lampPoolLight(vLampAt)') && sh.fragmentShader.includes('#include <lights_fragment_begin>'));
});
