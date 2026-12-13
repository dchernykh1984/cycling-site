import assert from 'node:assert/strict';
import { test } from 'node:test';

import { LANTERNS, LANTERN_LOOKS, POOL_OVER_M, facing, lampGlow, lampPlaces, lanternOf, lanternsAlong, litAlong, poolGrid } from '../page/lamps.js';

test('a kids\' route\'s lanterns stand every 45 m, side to side, none past its end', () => {
  const lanterns = lanternsAlong(200);
  assert.deepEqual(lanterns.map(l => l.s), [22.5, 67.5, 112.5, 157.5]);
  assert.deepEqual(lanterns.map(l => l.side), [1, -1, 1, -1]);
  assert.deepEqual(lanternsAlong(10), []);
});

test('a map\'s lamps stand where it has them beside the ridden route, facing the road; none on a road, one 70 m off is another route\'s', () => {
  // the page's globals the lamps read: a straight road along x, a lamp's map point its place
  globalThis.mapOf = () => ({ lamps: [[10, 3], [40, 90]] });
  globalThis.proj = (lat, lon) => ({ x: lat, z: lon });
  globalThis.nearest = (T, x, z) => ({ d: Math.abs(z), s: x });
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.terrainH = () => 1;
  // the road: 8 m wide along x, and a road meeting it at x 100 to 110 on its right (+z)
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.roadsNear = () => (x, z) => x >= 100 && x <= 110 && z > 0;
  globalThis.mapOf = () => ({ lamps: [[10, 6], [40, 90], [20, 1], [105, 9]] });
  assert.deepEqual(lampPlaces({ T: { route: {}, origin: {} } }), [{ x: 10, z: 6, y: 2, base: 1, tx: 0, tz: -1, kid: false }], 'one 70 m off, one on the road and one on the road that meets it are left out');
  // a kids' route's lanterns
  assert.equal(lampPlaces({ T: { L: 200, route: { width: 8 } }, fair: {} }).length, 4);
});

test('a lit route has a lamp every so many metres of each stretch, side to side -- on the right of a one-way road --, ever further apart where it fades', () => {
  const route = { points: [{ id: 'hotel', m: 100, way: 'there' }, { id: 'hotel', m: 900, way: 'back' }], lit: [{ to: 'hotel', every: 25 }, { to: 300, every: [25, 100] }] };
  const all = litAlong(route, 1000), good = all.filter(l => l.s < 100), fading = all.filter(l => l.s >= 100);
  assert.deepEqual(good.map(l => [l.s, l.side]), [[12.5, 1], [37.5, -1], [62.5, 1], [87.5, -1]]);
  const gaps = fading.slice(1).map((l, i) => l.s - fading[i].s);
  assert.ok(fading.length >= 3 && fading.length < 8 && fading.every(l => l.s < 300), 'fewer than at 25 m apart, none past the last stretch');
  assert.ok(gaps.every((g, i) => !i || g > gaps[i - 1]), 'each gap wider than the one before');
  assert.ok(litAlong({ oneway: true, lit: [{ every: 30 }] }, 300).every(l => l.side === 1), 'a one-way road: its right');
  assert.equal(litAlong({ oneway: true, lit: [{ every: 30 }] }, 300).length, 10, 'no "to": to the route\'s end');
  assert.deepEqual(litAlong({ lit: [{ to: 'nowhere', every: 25 }] }, 300), [], 'a point the route has not: no stretch');
  assert.deepEqual(litAlong({}, 300), []);
});

test('a lit route\'s lamps stand just past its road\'s edge, facing it: across the road where a road meets it, on a bridge\'s parapet, none in a tunnel or where the road is ridden again', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s <= 200 ? s : 400 - s, y: 2, z: 0, rx: 0, rz: s <= 200 ? 1 : -1 }); // out along x, and back on the same road
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.terrainH = () => 1;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.roadsNear = () => (x, z) => x >= 105 && x <= 120 && z > 0; // a road meets it on its right, out
  globalThis.cutGround = (T, s) => (Math.abs(s - 200) > 30 && Math.abs(s - 200) < 70 ? 0 : null); // a tunnel at x 130 to 170
  const T = { L: 400, ptS: [0, 56, 70], route: { lit: [{ every: 25 }], bridges: [[1, 2]], tunnels: [[0, 0, 0, 0]] } };
  const lamps = lampPlaces({ T }).map(l => ({ ...l, tx: l.tx + 0 })); // -0 as 0
  assert.deepEqual(lamps[0], { x: 12.5, z: 5.5, y: 2, base: 1, tx: 0, tz: -1, kid: false });
  assert.deepEqual(lamps[1], { x: 37.5, z: -5.5, y: 2, base: 1, tx: 0, tz: 1, kid: false });
  assert.deepEqual(lamps[2], { x: 62.5, z: 4.3, y: 2, base: 2, tx: 0, tz: -1, kid: false }, 'on the bridge: its parapet, from the deck');
  assert.ok(lamps.every(l => Math.abs(l.z) > 4), 'none on the road');
  assert.deepEqual(lamps.filter(l => l.x > 105 && l.x < 120).map(l => Math.sign(l.z)), [-1], 'where a road meets it on the right: on the left');
  assert.equal(lamps.filter(l => l.x > 130 && l.x < 170).length, 0, 'none in the tunnel');
  assert.equal(lamps.length, 6, 'the way back adds none: 8 on the way out, less the tunnel\'s two');
});

test('where roads lie against both edges of a lit road, its lamp stands past the nearer of them, not left out; at a crossroads there is none', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.terrainH = () => 1;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.cutGround = () => null;
  // from x 40 to 90 a road 6 m wide lies along its right edge and one 10 m wide along its left; at x 100 to 125 a road crosses it
  globalThis.roadsNear = () => (x, z) => (x >= 40 && x <= 90 && (z > 0 ? z < 10 : z > -14)) || (x >= 100 && x <= 125);
  const lamps = lampPlaces({ T: { L: 150, route: { lit: [{ every: 25 }] } } });
  assert.deepEqual(lamps.map(l => [l.x, l.z]), [[12.5, 5.5], [37.5, -5.5], [62.5, 11.5], [87.5, 11.5], [137.5, -5.5]]);
  assert.deepEqual(lamps.map(l => l.tz), [-1, 1, -1, -1, 1], 'each faces the road');
  assert.deepEqual(lamps.map(l => l.past), [undefined, undefined, 6, 6, undefined], 'and says how far past the edge it stands: its pool of light is that much wider');
});

test('where a lit road\'s lamps thin out none is left out for standing near the one before it: only a lamp of another pass of the road is in the way', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.terrainH = () => 1;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.roadsNear = () => () => false;
  const route = { lit: [{ to: 100, every: 25 }, { to: 1100, every: 250 }] };
  assert.deepEqual(lampPlaces({ T: { L: 2000, route } }).map(l => l.x), litAlong(route, 2000).map(l => l.s));
  assert.deepEqual(litAlong(route, 2000).map(l => l.s), [12.5, 37.5, 62.5, 87.5, 225, 475, 725, 975]);
});

test('a lamp\'s pool of light does not hang down a drop: a cell across the edge of a bridge\'s deck over land far below is left out', () => {
  // a deck at 10 m for x under 3, the land at 0 beyond it
  const { at, index } = poolGrid(0, 0, 6, 10, x => (x < 3 ? 10 : 0), 6);
  assert.equal(index.length, (6 * 6 - 6) * 6, 'the six cells across the edge are gone');
  for (let t = 0; t < index.length; t += 3) {
    const ys = [0, 1, 2].map(n => at[3 * index[t + n] + 1]);
    assert.ok(Math.max(...ys) - Math.min(...ys) < 1e-9, 'each triangle left lies on the deck or on the land');
  }
});

test('the lamps glow by the night on auto, fully when on at noon too, and not at all when off', () => {
  assert.deepEqual([lampGlow('auto', 0), lampGlow('auto', 0.7), lampGlow('on', 0), lampGlow('off', 1)], [0, 0.7, 1, 0]);
});

test('each kids\' route has a lantern of its own, another a globe; every lantern has a body, a light and the place of it', () => {
  const looks = Object.values(LANTERNS);
  assert.equal(new Set(looks).size, looks.length);
  assert.equal(lanternOf('candy-kingdom'), 'candy');
  assert.equal(lanternOf('a-kids-route-to-come'), 'globe');
  for (const name of [...looks, 'globe']) {
    const look = LANTERN_LOOKS[name];
    assert.ok(look.body.length && look.lit.length, name);
    assert.equal(look.glow.length, 2); // its colour by day, and at night
    assert.ok(look.at[0] >= 0 && look.at[1] > 2 && look.at[1] < 3.5, name); // its light over the road's side, above a rider's head
    // every part is a shape the builder knows, and a post goes into the ground
    for (const part of [...look.body, ...look.lit]) assert.ok(['post', 'ball', 'cone', 'box', 'arc'].includes(part[0]), `${name}: ${part[0]}`);
    assert.ok(look.body.some(part => part[0] === 'post' && part[7] < 0), name);
  }
});

test('a lamp is turned so that its light hangs towards the road, whichever way the road runs', () => {
  // three.js turns +x about the upright by a to (cos a, -sin a): that must be the way to the road
  for (const deg of [0, 30, 90, 135, 180, 225, 270, 315]) {
    const tx = Math.sin(deg * Math.PI / 180), tz = Math.cos(deg * Math.PI / 180), a = facing(tx, tz);
    assert.ok(Math.abs(Math.cos(a) - tx) < 1e-9 && Math.abs(-Math.sin(a) - tz) < 1e-9, `${deg}`);
  }
});

test('a lamp\'s pool of light lies on the surface under it, a hand over it, whatever its slope -- and at the lamp\'s own level where nothing lies', () => {
  // a road climbing 1 in 10 along z, the land beside it (x under -2) a metre lower
  const surface = (x, z) => (x < -2 ? -1 : 0) + z * 0.1, { at, uv, index } = poolGrid(10, 40, 6, 99, surface, 6);
  assert.equal(at.length, 7 * 7 * 3);
  assert.equal(index.length, 6 * 6 * 6);
  for (let k = 0; k < at.length; k += 3) assert.ok(Math.abs(at[k + 1] - surface(at[k], at[k + 2]) - POOL_OVER_M) < 1e-9, `point ${k / 3}`);
  // the square is the pool's whole picture, its middle under the lamp
  assert.deepEqual([uv[0], uv[1], uv[uv.length - 2], uv[uv.length - 1]], [0, 0, 1, 1]);
  assert.deepEqual([at[0], at[2], at[at.length - 3], at[at.length - 1]], [4, 34, 16, 46]);
  // every triangle faces up: seen from above, as a flat square was
  for (let t = 0; t < index.length; t += 3) {
    const [a, b, c] = [0, 1, 2].map(n => [at[3 * index[t + n]], at[3 * index[t + n] + 1], at[3 * index[t + n] + 2]]);
    const up = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]);
    assert.ok(up > 0, `triangle ${t / 3}`);
  }
  // off the land: the lamp's own level
  assert.ok(poolGrid(0, 0, 1, 7, () => null, 1).at.every((v, k) => k % 3 !== 1 || v === 7 + POOL_OVER_M));
});
