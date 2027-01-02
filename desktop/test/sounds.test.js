import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { animalSource, beatsDue, fireHow, joinedWays, leavesShare, nearestOnLine, nightOf, packAsker, riverPlace, sailBeat, scaled, shotsDue, soundingChunk, treeCells, treesNear, tyreAt, wingBeat, wingUp } from '../page/sounds.js';

// the page's own rule (audio/sound.js), a script with no module of its own
const page = readFileSync(new URL('../../trainer/static/trainer/virtual-ride/audio/sound.js', import.meta.url), 'utf8');
const bySize = new Function(`${page.match(/^function soundBySize[^]*?^}/m)[0]} return soundBySize;`)();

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
  assert.equal(animalSource({ move: 'sleep', g }, { flap: 'flap', up: 0.35 }), null); // a sleeping dragon: silent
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
  const wood = (array, userData = {}, name = 'trunks') => ({ isInstancedMesh: true, name, count: at.length, instanceMatrix: { array }, userData });
  const cells = treeCells(wood(shown, { plain }));
  assert.equal(cells.get('5,10'), 2);
  assert.equal(cells.get('45,45'), 1);
  assert.equal(cells.get('0,0'), undefined); // none of them counted at the map's origin
  assert.ok(Math.abs(treesNear(cells, 110, 206) - 2 * Math.PI * 40 * 40 / 100 ** 2) < 1e-9);
  assert.equal(treesNear(cells, 0, 0), 0);
  // no copy kept -- the lower presets, the web's own trunks -- the matrices are where they stand
  assert.equal(treeCells(wood(plain)).get('5,10'), 2);
  // a route's trees stand in several pieces: each adds its own to the same cells
  assert.equal(treeCells(wood(plain), cells).get('5,10'), 4);
  // the kinds a route's data plants as the web's own woods, their crowns not again
  assert.equal(treeCells(wood(plain, {}, 'stems'), cells).get('5,10'), 6);
  assert.equal(treeCells(wood(plain, {}, 'grown'), cells).get('5,10'), 6);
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
  const hows = []; // a geyser's burst as it was: its own reach and pace, none of a fire's
  geyser.geyser.userData.burst = 0; shotsDue([geyser], cam, true, () => {}); geyser.geyser.userData.burst = 0.5;
  shotsDue([{ ...geyser, rate: 0.8 }], cam, true, (s, name, p, how) => hows.push(how));
  assert.deepEqual(hows, [{ ref: undefined, range: 80, rate: 0.8, d: 50 }]); // its own ref, the panner's 8 when none
  geyser.geyser.userData.burst = 0; frame();
  fire.visible = false; frame(); fire.visible = true; frame(false); // the sound asleep: none, and that breath spent
  frame();
  assert.equal(shots.length, 3);
  // a breath begun out of range, the rider come near while it lasts: not heard, its start was not
  fire.visible = false; frame(); g.position = { x: 500, y: 0, z: 0 }; fire.visible = true; frame();
  g.position = { x: 30, y: 10, z: 0 }; frame();
  assert.equal(shots.length, 3);
});

test('a dolphin is heard as it falls back into the sea and a whale as its spout rises, once each time, near the camera alone', () => {
  const cam = { x: 0, y: 2, z: 0 }, spout = { visible: false }, shots = [];
  const dolphin = { splash: 'splash', range: 160, ref: 10, animal: { g: { visible: true, position: { x: 30, y: -1, z: 0 } } } };
  const whale = { blow: 'blow', range: 500, ref: 35, rate: .9, animal: { g: { visible: true, position: { x: 0, y: -1, z: 200 }, userData: { parts: { spout } } } } };
  const frame = (y, up, awake = true) => { dolphin.animal.g.position.y = y; spout.visible = up; shotsDue([dolphin, whale], cam, awake, (s, name, p, how) => shots.push([name, how.ref, how.rate])); };
  frame(-1, false); frame(1, false); frame(2, true); frame(-.5, true); frame(-1, true); // one leap, one breath
  assert.deepEqual(shots, [['blow', 35, .9], ['splash', 10, 1]]);
  frame(1, false, false); frame(-1, true, false); // the sound asleep
  dolphin.animal.g.position.x = 300; frame(1, false); frame(-1, false); // too far
  assert.equal(shots.length, 2);
});

test('a wing\'s whoosh is loudest mid-way down its stroke, where it is quickest, once a stroke, and so on its way up', () => {
  const run = lead => {
    const st = {}, beats = [], f = 1.2, fps = 60;
    for (let i = 0; i < 5 * fps; i++) {
      const t = i / fps, wiggle = 0.02 * Math.sin(2 * Math.PI * 9 * t); // a model's small shake within its stroke
      const b = wingBeat(st, Math.sin(2 * Math.PI * f * t) + wiggle, 1 / fps, lead);
      if (b) beats.push([b, ((t * f - 0.25) % 1 + 1) % 1]); // how far past its top, in strokes
    }
    return beats;
  };
  const at = run(0), downs = at.filter(([b]) => b === 'down').map(([, x]) => x), ups = at.filter(([b]) => b === 'up').map(([, x]) => x);
  assert.equal(downs.length, 6); // its six strokes down in five seconds, the first one too
  assert.equal(ups.length, 5); // the sixth up comes as the five seconds end
  downs.slice(1).forEach(x => assert.ok(Math.abs(x - 0.25) < 0.03, String(x))); // the middle of its way down
  ups.forEach(x => assert.ok(Math.abs(x - 0.75) < 0.03, String(x))); // and of its way up
  // its sound's loudest a tenth of a second in: begun that much before the middle
  run(0.1).filter(([b]) => b === 'down').slice(1).forEach(([, x]) => assert.ok(x > 0.1 && x < 0.2, String(x)));
});

test('a windmill\'s sails are heard as each sweeps past the bottom, a creak once a turn, at the windmill\'s own pace', () => {
  for (const speed of [0.5, 1]) {
    const st = {}, heard = [];
    for (let i = 0; i <= 60 * 2 * Math.PI / speed + 2; i++) heard.push(...sailBeat(st, speed * i / 60 + 1e-6, speed, 0.39)); // a turn and a little
    assert.equal(heard.filter(k => k === 'sail').length, 4, String(speed));
    assert.equal(heard.filter(k => k === 'creak').length, 1, String(speed));
  }
});

test('the beats of the two loudest beating things are heard, none past a range nor while the sound sleeps', () => {
  const cam = { x: 0, y: 0, z: 0 }, at = d => () => ({ x: d, y: 0, z: 0 });
  let up = 0;
  const wings = [10, 20, 30, 40, 50].map(d => ({ wing: () => up, flap: 'flap', up: 0.35, range: 100, at: at(d), d }));
  const far = { wing: () => up, flap: 'flap', range: 100, at: at(150), d: 150 };
  const mill = { sails: { turned: () => up * 10, speed: 1 }, sail: 'sail', creak: 'creak', range: 100, at: at(5), d: 5 };
  const shots = [];
  const run = (awake = true) => {
    for (let i = 0; i < 120; i++) { up = Math.sin(i / 60 * 2 * Math.PI); beatsDue([...wings, far, mill], cam, awake, (s, name, share) => shots.push([s.d, name, share])); }
  };
  run();
  const who = new Set(shots.map(([d]) => d));
  assert.deepEqual([...who].sort((a, b) => a - b), [5, 10]); // the loudest two: the windmill and the nearest wing
  assert.ok(shots.some(([d, name, share]) => d === 10 && name === 'flap' && share === 0.35)); // its upstroke, softer
  assert.ok(shots.some(([d, name]) => d === 5 && name === 'sail'));
  shots.length = 0; run(false);
  assert.equal(shots.length, 0);
  assert.equal(far.beat, null); // out of range: starts over as it comes back
});

test('a wing\'s height is its model\'s where the app draws one, else the web figure\'s left wing, none without wings', () => {
  const g = { userData: { parts: { wingL: { rotation: { z: 0.4 } } } } };
  assert.equal(wingUp({ g }), 0.4);
  assert.equal(wingUp({ g, wing: () => 7 }), 7);
  assert.equal(wingUp({ g: { userData: { parts: { head: {} } } } }), null);
  assert.equal(animalSource({ g, move: 'fly' }, { flap: 'flap', range: 80 }).wing(), 0.4);
  assert.equal(animalSource({ g, move: 'fly' }, { loop: 'buzz', range: 12 }).wing, undefined);
});

test('a beat is told how far off it is, for its range\'s edge', () => {
  const shots = [];
  let up = 0;
  const s = { wing: () => up, flap: 'flap', range: 100, at: () => ({ x: 70, y: 0, z: 0 }) };
  for (let i = 0; i < 120; i++) { up = Math.sin(i / 60 * 2 * Math.PI); beatsDue([s], { x: 0, y: 0, z: 0 }, true, (src, name, share, d) => shots.push(d)); }
  assert.ok(shots.length >= 1 && shots.every(d => d === 70));
});

test('a wing starts over as its model comes in its figure\'s place: its strokes heard at once, in its new measure', () => {
  const a = {}, shots = [];
  let up = 0;
  const s = { animal: a, wing: () => (a.wing ? a.wing() : up), flap: 'flap', range: 100, at: () => ({ x: 70, y: 0, z: 0 }) };
  const frames = (n, value) => { for (let i = 0; i < n; i++) { up = value(i); beatsDue([s], { x: 0, y: 0, z: 0 }, true, () => shots.push(1)); } };
  frames(120, i => 1.4 * Math.sin(i / 60 * 2 * Math.PI)); // the figure's wing, its turn in radians
  a.wing = () => 0.2 * Math.sin(up); // its model come: its wing tip's height, a much smaller measure
  shots.length = 0;
  frames(180, i => i / 60 * 2 * Math.PI);
  assert.ok(shots.length >= 2, String(shots.length)); // its figure's swing would have kept it silent for good
});

test('a dragon larger than its kind is heard further and lower, as the square root of how many times larger', () => {
  const def = { flap: 'flap', range: 300, ref: 30 }, kind = { size: [1.4, 2.2] };
  assert.equal(bySize(def, { def: kind, sc: 1.8 }), def); // its kind's own size: as it is
  const giant = bySize(def, { def: kind, sc: 1.8 * 4 }), leader = bySize(def, { def: kind, sc: 1.8 * 9 });
  assert.deepEqual([giant.range, giant.ref], [600, 60]);
  assert.deepEqual([leader.range, leader.ref], [900, 90]);
  assert.ok(leader.rate < giant.rate && giant.rate < 1);
  assert.equal(bySize(undefined, { def: kind, sc: 7 }), undefined); // a kind that says nothing
  assert.equal(scaled(giant, 0.5).rate, giant.rate * 0.5); // and at a route's scale too
});

test('a beating thing that loses its place goes out softly over two seconds, and one that gains it comes in so', () => {
  const at = d => () => ({ x: d, y: 0, z: 0 }), cam = { x: 0, y: 0, z: 0 }, shares = new Map();
  let up = 0;
  const wings = [20, 40, 60].map((d, k) => ({ wing: () => up, flap: 'flap', range: 300, ref: 30, at: at(d), d, k }));
  const run = (frames, from = 0) => { for (let i = from; i < from + frames; i++) { up = Math.sin(i / 60 * 2 * Math.PI); beatsDue(wings, cam, true, (s, name, share) => shares.set(s.k, [...(shares.get(s.k) || []), share]), 1 / 60); } };
  run(120);
  assert.ok(!shares.has(2)); // the third: not heard
  wings[0].at = at(90); // the first falls behind the other two
  shares.clear(); run(240, 120);
  const fading = shares.get(0) || [], coming = shares.get(2) || [];
  assert.ok(fading.length >= 2 && fading[0] > fading.at(-1), JSON.stringify(fading)); // its beats ever softer
  assert.ok(coming.length >= 2 && coming[0] < coming.at(-1), JSON.stringify(coming)); // the newcomer's ever louder
});

test('a beat is started as much earlier as the sound\'s way out is late, as far as its stroke allows', () => {
  const when = late => {
    const s = { wing: () => up, flap: 'flap', range: 100, lead: 0.05, at: () => ({ x: 10, y: 0, z: 0 }) }, times = [];
    let up = 0;
    for (let i = 0; i < 360; i++) { up = Math.sin(i / 60 * 2 * Math.PI * 0.4); beatsDue([s], { x: 0, y: 0, z: 0 }, true, () => times.push(i / 60), 1 / 60, late); }
    return times;
  };
  const plain = when(0), headset = when(0.2), both = Math.min(plain.length, headset.length);
  assert.ok(both >= 2);
  for (let k = 1; k < both; k++) { const early = plain[k] - headset[k]; assert.ok(early > 0.12 && early < 0.25, String(early)); } // a stroke's beat, the first's apart
});

test('a wing\'s hitch on its way is no beat, and the full stroke after it is still heard', () => {
  const st = {}, beats = [];
  // a full beat, then up to the top, a dip to 0.3 and up again, then the whole way down
  const path = [[0, -1], [1, 1], [2, -1], [3, 1], [3.6, 0.3], [4.2, 1], [5.2, -1]];
  const at = t => { for (let k = 1; k < path.length; k++) if (t <= path[k][0]) { const [t0, y0] = path[k - 1], [t1, y1] = path[k]; return y0 + (y1 - y0) * (t - t0) / (t1 - t0); } return path.at(-1)[1]; };
  for (let i = 0; i <= 5.2 * 60; i++) { const b = wingBeat(st, at(i / 60), 1 / 60, 0); if (b) beats.push([b, Math.round(i / 6) / 10]); }
  const downs = beats.filter(([b]) => b === 'down').map(([, t]) => t);
  assert.ok(downs.some(t => t > 4.4 && t < 5), JSON.stringify(beats)); // the stroke down after the hitch, mid-way
  assert.ok(!downs.some(t => t > 3 && t < 3.6), JSON.stringify(beats)); // the dip itself none
});

test('a dragon\'s fire is at its gain far past the dragon\'s, heard on the volcano\'s side of the loop, not all of it', () => {
  const cam = { x: 0, y: 0, z: 0 }, fire = { visible: true }, g = { visible: true, position: { x: 0, y: 480, z: 1420 } }; // the leader 1.5 km off
  const leader = bySize({ fire: 'fire', range: 300, ref: 30, fireRef: 8, fireRange: 3 }, { def: { size: [1.4, 2.2] }, sc: 1.8 * 9 });
  Object.assign(leader, { animal: { fire, g } });
  const shots = [], breath = () => { fire.visible = false; shotsDue([leader], cam, true, () => {}); fire.visible = true; };
  const play = () => shotsDue([leader], cam, true, (s, name, p, how) => shots.push([name, how.ref, how.rate, how.range, how.d]));
  play();
  assert.equal(shots.length, 1); // past its 900 m, within its fire's 2.7 km
  const [, ref, rate, range, d] = shots[0];
  assert.ok(Math.abs(ref / 1500 - 0.48) < 0.01, String(ref)); // at its gain within 720 m: about half of it from 1.5 km
  assert.equal(range, 2700);
  assert.ok(Math.abs(d - Math.hypot(480, 1420)) < 1e-9); // how far, for its range's soft edge
  g.position.z = 3160; breath(); play(); // the start, some 3.2 km off: not heard -- 8 times the range reached it
  assert.equal(shots.length, 1);
  g.position.z = 1420;
  assert.ok(rate > leader.rate && Math.abs(rate - leader.rate ** 0.5) < 1e-9); // half the lowering of its wings and roar
  assert.equal(scaled(leader, 0.5).fireRate, leader.fireRate * 0.5); // a route's scale on it as on the rest
  const quiet = { animal: { fire: { visible: true }, g }, fire: 'fire', range: 300, ref: 30 }; // no reach of its own
  shotsDue([quiet], cam, true, () => shots.push(['quiet']));
  assert.equal(shots.length, 1);
  assert.deepEqual(fireHow({ rate: 0.7, range: 120, ref: 10 }), { ref: 10, range: 120, rate: 0.7 }); // no reach: as the animal
});

test('a tyre rolls as fast as the wheels turn: its loop played as much faster, louder, the knobs\' buzz quieter still when slow', () => {
  const T = { at: 30, gain: 1.4, louder: 1.2, top: 60, slow: 1 };
  assert.deepEqual(tyreAt(0, T), { rate: 0, rustle: 0, buzz: 0 }); // standing: silent
  assert.deepEqual(tyreAt(-3, T), { rate: 0, rustle: 0, buzz: 0 }); // never backwards
  const at = tyreAt(30, T);
  assert.equal(at.rate, 1);
  assert.ok(Math.abs(at.rustle - 1.4) < 1e-12 && Math.abs(at.buzz - 1.4) < 1e-12); // as it was made, as it was heard
  const slow = tyreAt(15, T), fast = tyreAt(60, T);
  assert.equal(slow.rate, 0.5);
  assert.ok(Math.abs(slow.rustle - 1.4 * 0.5 ** 1.2) < 1e-12); // 7 dB down for half the speed
  assert.ok(Math.abs(slow.buzz - slow.rustle * 0.5) < 1e-12); // the buzz 6 dB further down: at 10 km/h it hummed like a motor
  assert.equal(fast.rate, 2);
  assert.ok(Math.abs(fast.buzz - fast.rustle) < 1e-12); // above "at" the buzz goes with the rustle
  // no louder past "top": a descent's tyres set the world's limiter ducking every other sound (review); its pace goes on
  const down = tyreAt(90, T);
  assert.equal(down.rate, 3);
  assert.deepEqual([down.rustle, down.buzz], [fast.rustle, fast.buzz]);
});
