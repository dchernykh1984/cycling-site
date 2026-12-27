import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { startRails } from '../page/rails.js';

test('a route\'s rail is drawn in the colours its data gives it, a mountain road\'s in its black and white', () => {
  const scenery = new THREE.Group(), drawn = [];
  const rail = colours => { const m = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshLambertMaterial()); m.name = 'rails'; if (colours) m.userData.rail = colours; scenery.add(m); return m; };
  const red = rail(['#a8322a', '#e8e6e0']), steel = rail(['#9aa0a4']), plain = rail();
  const context = { fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, fill() {}, createLinearGradient: () => ({ addColorStop() {} }), set fillStyle(c) { if (typeof c === 'string') drawn.at(-1).push(c); } };
  Object.assign(globalThis, {
    quality: () => 'high', appHooks: { frame: [] }, scenery, window: { THREE }, world: { T: { route: { edges: [{ k: 'rail' }] } } },
    canvasTex: (w, h, draw) => { drawn.push([]); draw(context, w, h); const t = new THREE.Texture(); t.userData.colours = drawn.at(-1).slice(0, 4); return t; },
  });
  startRails(); appHooks.frame.forEach(f => f());
  assert.deepEqual([red, steel, plain].map(m => [...new Set(m.material.map.userData.colours)]), [['#a8322a', '#e8e6e0'], ['#9aa0a4'], ['#f2f2ee', '#1d1f22']]);
  // a racetrack's three beams of steel, their normals turned up to the sky (js/roadside.js), are lit by them from either side
  const sky = rail(['#9aa0a4']); sky.userData.sky = true; globalThis.litFromAbove = m => { m.userData.fromAbove = true; return m; }; globalThis.world = { ...world };
  appHooks.frame.forEach(f => f());
  assert.deepEqual([steel, sky].map(m => !!m.material.userData.fromAbove), [false, true]);
  ['quality', 'appHooks', 'scenery', 'window', 'world', 'canvasTex', 'litFromAbove'].forEach(k => delete globalThis[k]);
});
