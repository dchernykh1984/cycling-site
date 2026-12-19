import assert from 'node:assert/strict';
import { test } from 'node:test';

import { animalSource, joinedWays, leavesShare, nearestOnLine, nightOf, packAsker, riverPlace, scaled, shotsDue, soundingChunk, treeCells, treesNear } from '../page/sounds.js';

test('the night\'s sounds come in as the light goes: none by day, all at night, some in the dusk\'s glow', () => {
  assert.equal(nightOf({ day: 1, dusk: 0 }), 0);
  assert.equal(nightOf({ day: 0, dusk: 0 }), 1);
  const dusk = nightOf({ day: 0.1, dusk: 1 });
  assert.ok(dusk > 0.5 && dusk < 0.7, dusk); // the dusk's glow counts as some day: the crickets come in before the dark
  assert.equal(nightOf(null), 0); // no sky yet: day
});

test('the trees rustle as the wind blows and as many trees stand near: a breath of it with no wind set', () => {
  assert.equal(leavesShare(8, 25), 1);
  assert.equal(leavesShare(16, 50), 1); // no louder than whole
  assert.equal(leavesShare(4, 25), 0.5);
  assert.equal(leavesShare(0, 25), 0.15); // no wind set: still a breath
  assert.equal(leavesShare(8, 0), 0); // no trees: no rustle
  assert.ok(Math.abs(leavesShare(8, 5) - 0.2) < 1e-9);
});

test('a river is heard from its point nearest the camera, along its way, never past its ends', () => {
  const line = [[0, 0], [100, 0], [100, 100]];
  assert.deepEqual(nearestOnLine(line, 30, 12), { x: 30, z: 0, d: 12 });
  assert.deepEqual(nearestOnLine(line, 110, 40), { x: 100, z: 40, d: 10 });
  const past = nearestOnLine(line, -50, 0);
  assert.deepEqual([past.x, past.z, past.d], [0, 0, 50]);
});

test('a kids\' river runs past the road within its stretch, on its side till it crosses and on the other after', () => {
  const river = { off: 26, w: 14, cross: 700 }, from = 2780, to = 4170;
  assert.deepEqual(riverPlace(river, from, to, 3000), { s: 3000, off: 26 });
  assert.deepEqual(riverPlace(river, from, to, 3600), { s: 3600, off: -26 }); // past its crossing, 700 m in
  assert.deepEqual(riverPlace(river, from, to, 1000), { s: 2810, off: 26 }); // a rider before its stretch hears its start
  assert.deepEqual(riverPlace(river, from, to, 9000), { s: 4140, off: -26 }); // and after it its end
  assert.deepEqual(riverPlace({ off: -60, w: 20 }, 0, 1000, 500), { s: 500, off: -60 }); // one that never crosses
});

test('on a route of a thumb\'s scale a thing sounds lower and slower and is heard from as many times as far', () => {
  const bee = { loop: 'buzz', range: 12, ref: 1, gain: 0.6 };
  assert.deepEqual(scaled(bee, 0.5), { loop: 'buzz', range: 24, ref: 2, gain: 0.6, rate: 0.5 });
  assert.equal(scaled(bee), bee); // a route at its own size: as it is
  assert.equal(scaled({ calls: ['croak'], range: 35 }, 0.5).ref, 16); // a thing with no ref of its own: the panner's 8
});

test('an animal is heard all the while it is seen -- a bee as it flutters, a snail as it crawls -- and a sleeper not', () => {
  const g = { visible: true, position: { x: 1, y: 2, z: 3 } };
  const bee = animalSource({ move: 'flutter', g }, { loop: 'buzz', range: 12 });
  assert.equal(bee.loop, 'buzz'); // its loop kept: only a flier's was, and no bee was ever heard (review, 2026-12-19)
  assert.deepEqual(bee.at(), { x: 1, y: 2, z: 3 });
  assert.equal(animalSource({ move: 'walk', g }, { loop: 'squelch' }).loop, 'squelch');
  assert.equal(animalSource({ move: 'sleep', g }, { loop: 'wings' }), null);
  assert.equal(animalSource({ move: 'hop', g }, undefined), null); // a bunny: no sound of its own
  assert.equal(animalSource({ move: 'flutter', g: { visible: false } }, { loop: 'buzz' }).at(), null); // out of sight: silent
});

test('a stretch\'s plants that sound are read by its kind, from its first mesh: once a plant, whatever drew them', () => {
  const mesh = (kind, inst = true) => ({ isInstancedMesh: inst, userData: { kind } });
  const rock = mesh('lavapool'), glow = mesh('lavapool'), field = mesh(undefined);
  assert.equal(soundingChunk({ kind: 'lavapool', meshes: [rock, glow] }, { lavapool: {} }), rock);
  // the app's fire field put in its place, carrying no kind of its own: still heard (review, 2026-12-19)
  assert.equal(soundingChunk({ kind: 'fumarole', meshes: [field] }, { fumarole: {} }), field);
  assert.equal(soundingChunk({ kind: 'fern', meshes: [mesh('fern')] }, { lavapool: {} }), null);
  assert.equal(soundingChunk({ kind: 'lavapool', meshes: [mesh('lavapool', false)] }, { lavapool: {} }), null);
});

test('a kids\' river is heard where it runs on every lap, not on the first alone: the ride\'s metres counted round the loop', () => {
  const river = { off: 26, w: 14, cross: 700 }, from = 2780, to = 4170, L = 12000;
  assert.deepEqual(riverPlace(river, from, to, 3000 + L, L), { s: 3000, off: 26 }); // lap 2: it was placed 1 km off
  assert.deepEqual(riverPlace(river, from, to, 3600 + 3 * L, L), { s: 3600, off: -26 });
});

test('the sounds pack is asked for once a ride with the volume up, again the next ride, never at volume 0', async () => {
  let asked = 0, done = 0;
  const ask = packAsker(() => { asked++; return Promise.resolve(); }, () => { done++; });
  const first = {}, again = {};
  ask(first, 0); // a member who never raised the volume: none of its 4 MB
  assert.equal(asked, 0);
  ask(first, 0.5); ask(first, 0.5); // once a ride, however many frames
  assert.equal(asked, 1);
  ask(again, 0.5); // the next ride -- on the same route too, its world kept: an offline first ride tried again (review)
  assert.equal(asked, 2);
  await Promise.resolve();
  assert.equal(done, 2); // its files asked for anew once it has come
  const failing = packAsker(() => Promise.reject(new Error('offline')), () => { done++; });
  failing({}, 1);
  await new Promise(r => setTimeout(r, 0));
  assert.equal(done, 2); // a failed fetch leaves the page as it was
});

test('the trees are counted where they stand, also those the app\'s own trees put away near the camera', () => {
  const at = [[105, 205], [115, 208], [900, 900]], plain = new Float32Array(16 * at.length);
  at.forEach(([x, z], i) => { [0, 5, 10, 15].forEach(k => { plain[16 * i + k] = 1; }); plain[16 * i + 12] = x; plain[16 * i + 14] = z; });
  const shown = plain.slice();
  shown.fill(0, 0, 32); // the two near the camera put away, zeroed, as trees.js does on high
  const cells = treeCells({ count: at.length, instanceMatrix: { array: shown }, userData: { plain } });
  assert.equal(cells.get('5,10'), 2);
  assert.equal(cells.get('45,45'), 1);
  assert.equal(cells.get('0,0'), undefined); // none of them counted at the map's origin
  assert.ok(Math.abs(treesNear(cells, 110, 206) - 2 * Math.PI * 40 * 40 / 100 ** 2) < 1e-9);
  assert.equal(treesNear(cells, 0, 0), 0);
  // no copy kept -- the lower presets, the web's own trunks -- the matrices are where they stand
  assert.equal(treeCells({ count: at.length, instanceMatrix: { array: plain }, userData: {} }).get('5,10'), 2);
});

test('a river\'s ways are joined where they meet end to end, heard as one river, a tributary as a stream of its own', () => {
  const ways = [
    { line: [[0, 0], [100, 0]], w: 6 },
    { line: [[200, 0], [100, 0]], w: 10 }, // drawn the other way
    { line: [[200, 0], [300, 50]], w: 4 },
    { line: [[150, 80], [150, 0.4]], w: 3 }, // meets it mid-way, not at an end: a tributary
    { line: [[0, 500], [50, 500]], w: 2 }, // another river
  ];
  const joined = joinedWays(ways);
  assert.equal(joined.length, 3);
  const river = joined.find(j => j.line.length > 2);
  assert.deepEqual(river.line, [[0, 0], [100, 0], [200, 0], [300, 50]]); // in order, each joint once
  assert.equal(river.w, 10); // the widest's width
  assert.deepEqual(ways[1].line, [[200, 0], [100, 0]]); // the ways themselves left as they were
  assert.deepEqual(joinedWays([{ line: [[0, 0], [10, 0]], w: 4 }, { line: [[0.5, 0.5], [-10, 0]], w: 4 }])[0].line, [[10, 0], [0, 0], [-10, 0]]);
});

test('a dragon\'s fire is heard once a breath and a geyser once a burst, near the camera alone and not while asleep', () => {
  const cam = { x: 0, y: 0, z: 0 }, shots = [];
  const fire = { visible: false }, g = { visible: true, position: { x: 30, y: 10, z: 0 } };
  const dragon = { animal: { fire, g }, fire: 'fire', range: 120 };
  const geyser = { geyser: { userData: { burst: 0 } }, burst: 'burst', range: 80, at: () => ({ x: 0, y: 0, z: 50 }) };
  const frame = (awake = true) => shotsDue([dragon, geyser], cam, awake, (s, name) => shots.push(name));
  frame();
  fire.visible = true; frame(); frame(); // a breath: once, not each frame it lasts
  fire.visible = false; frame(); fire.visible = true; frame(); // the next breath
  assert.deepEqual(shots, ['fire', 'fire']);
  geyser.geyser.userData.burst = 0.5; frame(); frame();
  assert.deepEqual(shots, ['fire', 'fire', 'burst']);
  geyser.geyser.userData.burst = 0; frame();
  fire.visible = false; frame(); fire.visible = true; frame(false); // the sound asleep: none, and that breath spent
  frame();
  assert.equal(shots.length, 3);
  // a breath begun out of range, the rider come near while it lasts: not heard, its start was not
  fire.visible = false; frame(); g.position = { x: 500, y: 0, z: 0 }; fire.visible = true; frame();
  g.position = { x: 30, y: 10, z: 0 }; frame();
  assert.equal(shots.length, 3);
});
