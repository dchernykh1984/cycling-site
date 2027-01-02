import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { LANTERNS, LANTERN_LOOKS, facing, lampGlow, lampPlaces, lanternOf, lanternsAlong, litAlong, startLamps } from '../page/lamps.js';

globalThis.onSquare = () => false; // the page's: no square by these tests' roads but where one says so
globalThis.inRoad = () => -Infinity; // nor the route's other way by them

test('a kids\' route\'s lanterns stand every 45 m, side to side, none past its end', () => {
  const lanterns = lanternsAlong(200);
  assert.deepEqual(lanterns.map(l => l.s), [22.5, 67.5, 112.5, 157.5]);
  assert.deepEqual(lanterns.map(l => l.side), [1, -1, 1, -1]);
  assert.deepEqual(lanternsAlong(10), []);
});

test('no lamp stands on a square\'s asphalt, but across the road from it: a post stood in the middle of a yard\'s mouth on Medeu (2026-12-28)', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.terrainH = () => 2;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.roadsNear = () => () => false;
  const none = globalThis.onSquare;
  globalThis.onSquare = (T, x, z, m, hard) => hard && x >= 30 && x <= 45 && z > 0; // a yard on its right
  const lamps = lampPlaces({ T: { L: 75, ptS: [0, 75], route: { lit: [{ every: 25, side: 1 }] } } });
  globalThis.onSquare = none;
  assert.deepEqual(lamps.map(l => [l.x, Math.sign(l.z)]), [[12.5, 1], [37.5, -1], [62.5, 1]]);
});

test('a lamp pushed out past the road\'s edge stands as far off the route\'s other way as off its own: one of Medeu\'s way up stood in the way down\'s shoulder (#778 review)', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.terrainH = () => 2;
  globalThis.roadsNear = () => () => false;
  const none = [globalThis.onSquare, globalThis.inRoad];
  globalThis.onSquare = (T, x, z) => z > 0; // a square all along its right, the way back 0.5 m off its left edge
  globalThis.inRoad = (T, x, z) => Math.max(4 - Math.abs(z), 2.25 - Math.abs(z + 6.75));
  globalThis.onRoadOf = (T, x, z) => inRoad(T, x, z) > 0;
  const lamps = lampPlaces({ T: { L: 25, ptS: [0, 25], route: { lit: [{ every: 25, side: 1 }] } } });
  [globalThis.onSquare, globalThis.inRoad] = none;
  assert.deepEqual(lamps.map(l => [l.z, l.past]), [[-11.5, 6]]); // at -9.5, 4 m further out, it was half a metre off the way back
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

test('no lantern of a kids\' route stands in the rock or the sea it runs through; where its bridge and its tunnels have lamps of their own, their light alone', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.terrainH = () => -30;
  globalThis.rockLamps = p => [p.from + 8, p.to - 8]; globalThis.SEA_LAMP = { every: 24, off: 4.6, up: 1.43 }; // fairy/sea.js
  const through = [{ k: 'bridge', from: 100, to: 300 }, { k: 'rock', from: 400, to: 500 }, { k: 'glass', from: 600, to: 900 }];
  const lamps = lampPlaces({ T: { L: 1000, route: { width: 6, through } }, fair: {} }), on = p => lamps.filter(l => l.x > p.from && l.x < p.to).map(l => !!l.bare);
  assert.deepEqual(through.map(on), [[true, true, true, true, true], [true, true], []]);
  assert.ok(lamps.filter(l => !l.bare).length >= 6, 'posts on the land between them');
  // the bridge's light where its own lamps stand on the rails, not between two of them (review)
  lamps.filter(l => l.x >= 100 && l.x <= 300).forEach(l => assert.deepEqual([(l.x - 100) % 24, Math.abs(l.z), l.tall, l.bare], [0, 4.6, 1.43, true]));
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
  // a dark stretch between two villages
  assert.deepEqual(litAlong({ lit: [{ to: 40, every: 20 }, { to: 200 }, { every: 20 }] }, 240).map(l => l.s), [10, 30, 210, 230]);
  // all on the side a stretch names, behind a path beside the road
  assert.deepEqual(litAlong({ lit: [{ to: 60, every: 20, side: -1, off: 5.3 }] }, 300), [10, 30, 50].map(s => ({ s, side: -1, step: 20, off: 5.3 })));
  // its posts of their own colour, with a second arm
  assert.deepEqual(litAlong({ lit: [{ to: 60, every: 40, side: 1, post: '#8f979c', twin: true }] }, 300), [{ s: 20, side: 1, step: 40, post: '#8f979c', twin: true }]);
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

test('a village\'s lamps hang on the poles of its wires, each facing the road; none on a line that has none, on a pole by no road nor on one that stands on it', () => {
  globalThis.proj = (lat, lon) => ({ x: lat, z: lon });
  globalThis.nearest = (T, x, z) => ({ d: Math.abs(z), s: x });
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.terrainH = () => 1;
  globalThis.roadsNear = () => () => false;
  globalThis.poleStands = (T, x, z) => Math.abs(z) > 4.5;
  const pole = [[10, 7], [50, -5], [90, 60], [130, 4]], lines = [{ k: 'minor', pts: pole, c: '#6f5640', lamp: true }, { k: 'minor', pts: [[30, 9]] }];
  const lamps = lampPlaces({ T: { L: 200, origin: {}, route: { width: 7, lit: [{ to: 200 }], lines } } });
  assert.deepEqual(lamps.map(l => [l.x, l.z, l.y, l.base, l.tx, l.tz, l.post]), [[10, 7, 2, 1, 0, -1, '#6f5640'], [50, -5, 2, 1, 0, 1, '#6f5640']]);
});

// (review, 2026-12-27: a post stood in the mouth of the side road by the small ring's bridge at km 18.2)
test('a bridge\'s lamp stands in no road that comes in at its level, across the road instead, and stays over a street under it', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.roadsNear = () => (x, z) => x >= 30 && x <= 45 && z > 0;
  const T = { L: 75, ptS: [0, 75], route: { lit: [{ every: 25, side: 1 }], bridges: [[0, 1]] } }, sides = land => { globalThis.terrainH = () => land; return lampPlaces({ T }).map(l => l.z); };
  assert.deepEqual(sides(1.8), [4.3, -4.3, 4.3], 'the road comes in at the deck\'s level');
  assert.deepEqual(sides(-6), [4.3, 4.3, 4.3], 'the street lies far below');
});

test('a dual road\'s lamp stands on its median or beyond its other half, never on it; a flyover\'s ramp has its lamps on its parapet, a cutting on its wall\'s top where its stretch says so', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 4;
  globalThis.terrainH = () => -5;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 4;
  globalThis.onOther = (T, x, z, m) => z < -5 + m && z > -13 - m; // its median 1 m wide, its other half 8 m
  globalThis.roadsNear = () => (x, z) => x >= 30 && x <= 45 && z > 0; // a road meets it on its right
  globalThis.flyGround = (T, s) => (s > 100 && s < 200 ? 0 : null);
  globalThis.cutGround = (T, s) => (s > 200 && s < 300 ? 8 : null);
  globalThis.tunnelZones = () => [{ roofs: [[230, 245]] }];
  globalThis.wallAt = (T, k) => (k ? 4 : 13);
  const route = { other: [], flyovers: [[0, 1]], tunnels: [[0, 0, 0, 0]], lit: [{ to: 75, every: 25, side: 1 }, { to: 100, every: 25, side: -1, off: 0.5 }, { to: 400, every: 25, side: 1 }] }, zs = r => lampPlaces({ T: { L: 400, ptS: [], route: r } }).map(l => [l.x, l.z, l.base]);
  assert.deepEqual(zs(route).slice(0, 4), [[12.5, 5.5, -5], [37.5, -13.5, -5], [62.5, 5.5, -5], [87.5, -4.5, -5]], 'where a road meets it: past the other half; on the median');
  assert.deepEqual(zs(route).slice(4, 8), [112.5, 137.5, 162.5, 187.5].map(x => [x, 4.3, 2]), 'up the flyover: on its parapet, from its road');
  assert.deepEqual(zs(route).slice(8).map(l => l[0]), [312.5, 337.5, 362.5, 387.5], 'the cutting is dark');
  const rim = { ...route, lit: route.lit.map(l => ({ ...l, rim: true })) };
  assert.deepEqual(zs(rim).slice(8, 11), [[212.5, 4.8, -5], [262.5, 4.8, -5], [287.5, 4.8, -5]], 'on its wall\'s top, none on its roof');
  globalThis.terrainH = () => 12; // the land by the wall 10 m over the road, higher than a lamp
  assert.deepEqual(lampPlaces({ T: { L: 400, ptS: [], route: rim } }).map(l => l.tall).filter(Boolean), [14, 14, 14], 'its head clears the wall\'s top');
});

test('a lamp keeps off a slip road as it is drawn, led on to the route, where the route\'s land has its shoulders; an older route\'s lamps go by its data alone', () => {
  const asked = [], T = { L: 50, ptS: [], roadsDrawn: ['drawn'], route: { lit: [{ every: 25 }], roads: ['told'], sides: [[0, 1, 1]] } };
  globalThis.roadsNear = (T, roads) => { asked.push(roads); return () => false; };
  lampPlaces({ T }); lampPlaces({ T: { ...T, route: { ...T.route, sides: undefined } } });
  assert.deepEqual(asked, [['told', 'drawn'], ['told']]);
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

// (the maintainer, 2026-12-26: the Eastern Bypass goes on past where the route turns off it, and is lit)
test('the road going on past where a lit route turns off it has its lamps on the side it names, else side to side, none on another road', () => {
  globalThis.roadsNear = () => (x, z) => x >= 1055 && x <= 1065 && z > 0; // a road meets it on its right
  globalThis.alongRoadOn = (l, side, off, step, from, to) => Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, i) => ({ x: 1000 + from + i * step, z: side * (5 + off), y: 7, rx: 0, rz: side }));
  const on = lit => lampPlaces({ T: { L: 10, onwardLines: [{ r: { lit } }, { r: {} }], route: { lit: [] } } }).map(l => [l.x, l.z, l.base, l.tz]);
  assert.deepEqual(on([{ every: 30, side: 1, off: .4, from: 0, to: 90 }]), [[1000, 5.4, 7, -1], [1030, 5.4, 7, -1], [1090, 5.4, 7, -1]]);
  assert.deepEqual(lampPlaces({ T: { L: 10, onwardLines: [{ r: { lit: [{ every: 30, side: 1, from: 0, to: 30, post: '#8f979c', twin: true }] } }], route: { lit: [] } } }).map(l => [l.post, l.twin]), [['#8f979c', true], ['#8f979c', true]]);
  assert.deepEqual(on([{ every: 20, off: 1, from: 0, to: 70 }]).sort((a, b) => a[0] - b[0]).map(l => l.slice(0, 2)), [[1000, 6], [1020, -6], [1040, 6], [1060, -6]]);
});

test('where the lamps of a road going on meet the route\'s own, no two stand within 8 m of each other', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 5;
  globalThis.terrainH = () => 1;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 5;
  globalThis.roadsNear = () => () => false;
  // the road going on begins at 100 m of the route, its first lamp 3 m from the route's at 97 m
  globalThis.alongRoadOn = (l, side, off, step, from, to) => Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, i) => ({ x: 100 + from + i * step, z: side * (5 + off), y: 7, rx: 0, rz: side }));
  const lamps = lampPlaces({ T: { L: 110, onwardLines: [{ r: { lit: [{ every: 30, side: 1, from: 0, to: 60 }] } }], route: { lit: [{ to: 110, every: 194, side: 1 }] } } });
  assert.deepEqual(lamps.map(l => l.x), [97, 130, 160]);
});

test('a lamp told so has a second arm and head away from the road, its post its own colour and flowers hung round it', () => {
  globalThis.sampleAt = (T, s, o) => Object.assign(o, { x: s, y: 2, z: 0, rx: 0, rz: 1 });
  globalThis.sampleOf = (T, s) => Math.round(s);
  globalThis.edgeOn = () => 5;
  globalThis.terrainH = () => 1;
  globalThis.onRoadOf = (T, x, z) => Math.abs(z) < 5;
  globalThis.roadsNear = () => () => false;
  const field = { classList: { toggle() {} }, addEventListener() {} }, scenery = new THREE.Group();
  Object.assign(globalThis, {
    window: { THREE }, $: () => field, settings: {}, quality: () => 'high', appHooks: { filled: [], frame: [] }, scene: new THREE.Scene(), scenery, camera: new THREE.PerspectiveCamera(),
    world: { T: { L: 100, route: { lit: [{ to: 50, every: 50, side: 1 }, { every: 50, side: 1, post: '#8f979c', twin: true, baskets: '#c8507e' }] } } },
  });
  startLamps({ light: () => ({ day: 1, dusk: 0 }) });
  appHooks.frame.forEach(f => f());
  const [poles, heads, arms] = scenery.children.find(o => o.name === 'lamps').children, M = new THREE.Matrix4(), c = new THREE.Color();
  assert.deepEqual([poles.count, heads.count, arms.count], [2, 3, 3]);
  // at 25 m one head, over the road (z under 6.5); at 75 m one over it and one as far the other way
  assert.deepEqual([0, 1, 2].map(i => { heads.getMatrixAt(i, M); return [M.elements[12], M.elements[14]].map(v => Number(v.toFixed(1))); }), [[25, 4.9], [75, 4.9], [75, 8.1]]);
  assert.deepEqual([0, 1].map(i => { poles.getColorAt(i, c); return c.getHexString(); }), ['4a4f55', '8f979c']);
  const hung = scenery.children.find(o => o.name === 'lamps').children.find(o => o.name === 'baskets');
  hung.getMatrixAt(0, M); hung.geometry.computeBoundingBox();
  assert.deepEqual([hung.count, M.elements[12]], [1, 75]); // round the second post alone, over a rider's head
  assert.ok(hung.geometry.boundingBox.min.y > 2.5, hung.geometry.boundingBox.min.y);
  ['window', '$', 'settings', 'quality', 'appHooks', 'scene', 'scenery', 'camera', 'world'].forEach(name => delete globalThis[name]);
});

test('the lamps glow by the night on auto, fully when on at noon too, and not at all when off', () => {
  assert.deepEqual([lampGlow('auto', 0), lampGlow('auto', 0.7), lampGlow('on', 0), lampGlow('off', 1)], [0, 0.7, 1, 0]);
});

test('each kids\' route has a lantern of its own, another a globe; every lantern has a body, a light and the place of it', () => {
  const looks = Object.values(LANTERNS), map = readFileSync(new URL('../../trainer/static/trainer/virtual-ride/maps/fairyland/map.js', import.meta.url), 'utf8');
  assert.deepEqual(Object.keys(LANTERNS).sort(), JSON.parse(map.slice(map.indexOf('addMap(') + 7, map.lastIndexOf(')'))).routes.map(r => r.id).sort());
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
