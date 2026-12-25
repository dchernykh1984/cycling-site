import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { meanColour, startWater } from '../page/water.js';

test('a river\'s own colour is the mean of its painted points', () => {
  const mean = meanColour(new Float32Array([0.4, 0.2, 0.1, 0.6, 0.4, 0.3]));
  assert.ok([0.5, 0.3, 0.2].every((v, k) => Math.abs(mean[k] - v) < 1e-6), String(mean));
  assert.deepEqual(meanColour(new Float32Array([])), [0, 0, 0]);
});

test('the sea near the shore keeps its mesh\'s own colours, the open sea is seen through the haze of far things, and a lake is neither', () => {
  const scenery = new THREE.Group(), water = sea => { const m = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshLambertMaterial()); m.name = 'water'; m.userData = { deep: 0x1c4a5c, sea }; scenery.add(m); return m; };
  const near = water('near'), far = water('far'), lake = water();
  const colour = () => ({ value: new THREE.Color() });
  Object.assign(globalThis, {
    quality: () => 'high', appHooks: { frame: [] }, scenery, window: { THREE }, world: {}, scene: { fog: { color: new THREE.Color(), density: 0 } },
    sky: { material: { uniforms: { top: colour(), hor: colour() } } }, sun: { color: new THREE.Color() }, RANGE_CLEAR_M: 6000, RANGE_HAZE: 0.1,
  });
  startWater({ light: () => null, sunDirection: () => new THREE.Vector3(0, 1, 0) }); appHooks.frame.forEach(f => f());
  assert.deepEqual([near, far, lake].map(m => m.material.vertexColors), [true, false, false]);
  assert.equal(new Set([near, far, lake].map(m => m.material.fragmentShader)).size, 3);
  ['quality', 'appHooks', 'scenery', 'window', 'world', 'scene', 'sky', 'sun', 'RANGE_CLEAR_M', 'RANGE_HAZE'].forEach(k => delete globalThis[k]);
});
