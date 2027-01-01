import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { startRails } from '../page/rails.js';

test('a route\'s rail is drawn in the colours its data gives it, so many metres of each, a reflector every 4 m on a painted one', () => {
  const scenery = new THREE.Group(), drawn = [];
  const rail = (colours, stripes = [2, 1]) => { const m = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshLambertMaterial()); m.name = 'rails'; m.userData = { rail: colours, stripes }; scenery.add(m); return m; };
  const barrier = rail(['#e6e6e0', '#1d1f22']), red = rail(['#a8322a', '#e8e6e0'], [1, 1]), steel = rail(['#9aa0a4']);
  let fill = null;
  const context = {
    set fillStyle(c) { fill = c; }, fillRect(x, _y, w) { if (typeof fill === 'string') drawn.at(-1).paint.push([fill, x, w]); },
    beginPath() {}, moveTo(x) { drawn.at(-1).reflectors.push(x); }, lineTo() {}, fill() {}, createLinearGradient: () => ({ addColorStop() {} }),
  };
  Object.assign(globalThis, {
    quality: () => 'high', appHooks: { frame: [] }, scenery, window: { THREE }, world: { T: { route: { edges: [{ k: 'rail' }] } } },
    canvasTex: (w, h, draw) => { drawn.push({ w, paint: [], reflectors: [] }); draw(context, w, h); const t = new THREE.Texture(); t.userData.drawn = drawn.at(-1); return t; },
  });
  startRails(); appHooks.frame.forEach(f => f());
  // in metres: the web's u runs one per turn of the paint, so a picture is its two stripes over `repeat` long
  const seen = m => {
    const { w, paint, reflectors } = m.material.map.userData.drawn, long = (m.userData.stripes[0] + m.userData.stripes[1]) / m.material.map.repeat.x, metres = px => Math.round(px / w * long * 1000) / 1000, of = {};
    paint.forEach(([c, x, wide]) => (of[c] = of[c] || []).push([metres(x), metres(wide)])); return { long, of, reflectors: reflectors.map(metres) };
  };
  assert.deepEqual(seen(barrier), { long: 12, of: { '#e6e6e0': [[0, 2], [3, 2], [6, 2], [9, 2]], '#1d1f22': [[2, 1], [5, 1], [8, 1], [11, 1]] }, reflectors: [.5, 4.5, 8.5] });
  assert.deepEqual(Object.values(seen(red).of), [[0, 2, 4, 6, 8, 10].map(x => [x, 1]), [1, 3, 5, 7, 9, 11].map(x => [x, 1])]);
  assert.deepEqual([Object.keys(seen(red).of), Object.keys(seen(steel).of), seen(steel).reflectors], [['#a8322a', '#e8e6e0'], ['#9aa0a4'], []]);
  // a racetrack's three beams of steel, their normals turned up to the sky (js/roadside.js), are lit by them from either side
  const sky = rail(['#9aa0a4']); sky.userData.sky = true; globalThis.litFromAbove = m => { m.userData.fromAbove = true; return m; }; globalThis.world = { ...world };
  appHooks.frame.forEach(f => f());
  assert.deepEqual([steel, sky].map(m => !!m.material.userData.fromAbove), [false, true]);
  // and cast their shadow from a little behind themselves: normals turned up, they shaded themselves in teeth (review)
  assert.deepEqual([steel, sky].map(m => m.customDepthMaterial?.polygonOffset || false), [false, true]);
  assert.deepEqual([barrier, steel].map(m => m.material.specular.getHex() > 0), [false, true]); // paint has no shine: it greyed the black
  ['quality', 'appHooks', 'scenery', 'window', 'world', 'canvasTex', 'litFromAbove'].forEach(k => delete globalThis[k]);
});
