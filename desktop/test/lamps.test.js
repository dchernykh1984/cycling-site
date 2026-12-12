import assert from 'node:assert/strict';
import { test } from 'node:test';

import { lampGlow, lampPlaces, lanternsAlong } from '../page/lamps.js';

test('a kids\' route\'s lanterns stand every 45 m, side to side, none past its end', () => {
  const lanterns = lanternsAlong(200);
  assert.deepEqual(lanterns.map(l => l.s), [22.5, 67.5, 112.5, 157.5]);
  assert.deepEqual(lanterns.map(l => l.side), [1, -1, 1, -1]);
  assert.deepEqual(lanternsAlong(10), []);
});

test('a map\'s lamps stand where it has them beside the ridden route, facing the road; one 70 m off is another route\'s', () => {
  // the page's globals the lamps read: a straight road along x, a lamp's map point its place
  globalThis.mapOf = () => ({ lamps: [[10, 3], [40, 90]] });
  globalThis.proj = (lat, lon) => ({ x: lat, z: lon });
  globalThis.nearest = (T, x, z) => ({ d: Math.abs(z), s: x });
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.terrainH = () => 1;
  assert.deepEqual(lampPlaces({ T: { route: {}, origin: {} } }), [{ x: 10, z: 3, y: 2, base: 1, tx: 0, tz: -1, kid: false }]);
  // a kids' route's lanterns
  assert.equal(lampPlaces({ T: { L: 200, route: { width: 8 } }, fair: {} }).length, 4);
});

test('the lamps glow by the night on auto, fully when on at noon too, and not at all when off', () => {
  assert.deepEqual([lampGlow('auto', 0), lampGlow('auto', 0.7), lampGlow('on', 0), lampGlow('off', 1)], [0, 0.7, 1, 0]);
});
