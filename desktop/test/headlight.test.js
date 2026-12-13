import assert from 'node:assert/strict';
import { test } from 'node:test';

import { beamAt, beamPicture, dimmedFor, headlightLit, nextMode, roadLit } from '../page/headlight.js';

test('on and off are what they say, whatever the sun', () => {
  assert.equal(headlightLit('on', 40, false), true);
  assert.equal(headlightLit('off', -40, true), false);
});

test('auto lights the lamp under 2 degrees of sun and puts it out over 4, keeping it as it was between', () => {
  assert.equal(headlightLit('auto', 1.9, false), true);
  assert.equal(headlightLit('auto', 4.1, true), false);
  // dusk's gap: a lamp lit stays lit, one out stays out -- no flicker as the sun hangs at 3 degrees
  assert.equal(headlightLit('auto', 3, true), true);
  assert.equal(headlightLit('auto', 3, false), false);
});

test('a press goes round: by itself, on, off, and by itself again', () => {
  assert.deepEqual(['auto', 'on', 'off'].map(nextMode), ['on', 'off', 'auto']);
});

test('the road is lit across its whole width and the verges by the bike, and in a narrower spot far ahead with a low light beside it', () => {
  assert.deepEqual([roadLit(2, 0), roadLit(60, 0)], [1, 1]);
  assert.equal(roadLit(4, 25), 1); // the verge beside the bike, as bright as the road before it
  assert.ok(roadLit(60, 25) < 0.5 && roadLit(60, 25) > 0);
  assert.equal(roadLit(4, 60), 0);
});

test('the beam has a level edge: nothing over it, the far light under it, and nothing behind the front wheel', () => {
  assert.equal(beamAt(0, 0), 0); // level with its source: over the edge
  assert.equal(beamAt(-10, 0), 0); // towards the trees and the sky
  // the far light is the strongest, and no more than six times what goes to the road three metres off: what stands
  // square in its way takes it whole
  const far = beamAt(2.5, 0), near = beamAt(56.3, 0); // 56.3 degrees down from 3 m up: the road 2 m on, 3 m from the lamp
  assert.ok(far > near * 3 && far <= near * 6.01, `${far} ${near}`);
  // by the bike the road takes more light the further it is, evenly lit: twice the distance, about three times the light
  assert.ok(beamAt(26.6, 0) > beamAt(45, 0) * 2);
  assert.equal(beamAt(45, 180), 0); // back towards the bike: the road behind its front wheel
});

test('the beam\'s picture: dark over the edge in every column, lit under it, its brightest point 1', () => {
  const size = 64, data = beamPicture(size);
  assert.equal(data.length, size * size);
  assert.ok(Math.abs(Math.max(...data) - 1) < 1e-6 && Math.min(...data) === 0);
  // the top rows point over the edge: dark; the middle column is lit somewhere below
  for (let i = 0; i < size; i++) assert.equal(data[(size - 1) * size + i], 0);
  assert.ok(Array.from({ length: size }, (_, j) => data[j * size + size / 2]).some(v => v > 0.5));
  // one side as the other
  for (let j = 0; j < size; j += 7) for (let i = 0; i < size / 2; i += 5) assert.ok(Math.abs(data[j * size + i] - data[j * size + size - 1 - i]) < 1e-6);
});

test('the lamp gives less while a bank stands near in its far light: whole over a level road, a third at the nearest', () => {
  assert.equal(dimmedFor(Infinity), 1);
  assert.equal(dimmedFor(34), 1);
  assert.ok(dimmedFor(12) > 0.3 && dimmedFor(12) < 0.6 && dimmedFor(20) > dimmedFor(12));
  assert.equal(dimmedFor(2), 0.3);
});
