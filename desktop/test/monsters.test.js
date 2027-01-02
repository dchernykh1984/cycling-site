import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { dressed, MODELS, startMonsters } from '../page/monsters.js';

// the page's own files, read as the page reads them (js/page.js, which needs a page, gives two helpers)
const page = ['js/helpers.js', 'js/fairy.js', 'fairy/monsters.js', 'fairy/sea.js'].map(f => readFileSync(new URL(`../../trainer/static/trainer/virtual-ride/${f}`, import.meta.url), 'utf8').replace("'use strict';", '')).join('\n');
// in a function of their own: as the globals of a context their names are looked up ten times as slowly
const ride = { console }; // the page's own globals: its ride's phase, its rider
const { monsterPieces, monsterPivots, monsterFigure, monsterAtLarge, mnAt, mnRoundAt, mnSaid, mnLeap, seaRider, MN_ROUNDS, MONSTERS, fairyMaterials, fairyFlocks, fairyFlocksDraw, fairyStart, seaLend, seaDry, FAIRY_VIEW } = runInNewContext(
  `((THREE, clamp, lerp) => { ${page}\nreturn { monsterPieces, monsterPivots, monsterFigure, monsterAtLarge, mnAt, mnRoundAt, mnSaid, mnLeap, seaRider, MN_ROUNDS, MONSTERS, fairyMaterials, fairyFlocks, fairyFlocksDraw, fairyStart, seaLend, seaDry, FAIRY_VIEW }; })`, ride,
)(THREE, (v, a, b) => Math.max(a, Math.min(b, v)), (a, b, t) => a + (b - a) * t);
const KINDS = ['sea', 'land'], PARTS = ['body', 'legL', 'legR', 'seg1', 'seg2', 'tail'], METRES = { sea: { tall: 30, long: 120 }, land: { tall: 30, long: 74 } };
const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a}, not ${b} give or take ${by}`);

test('every piece of a monster is whole, its skin looking outward, as the web cuts it and as the app\'s model is cut', () => {
  for (const kind of KINDS) {
    for (const finer of [1, 2]) {
      monsterPieces(kind, finer).forEach(({ part, rings, colours }, i) => {
        const what = `${kind} x${finer}, piece ${i}, ${part}`, all = rings.flat();
        assert.ok(PARTS.includes(part) && colours.length, what);
        assert.ok(rings.every(r => r.length === rings[0].length) && all.every(p => p.length === 4 && p.every(Number.isFinite)), what);
        const mid = [0, 1, 2].map(c => all.reduce((s, p) => s + p[c], 0) / all.length), at = p => new THREE.Vector3(...p.slice(0, 3).map((v, c) => v - mid[c]));
        let volume = 0;
        for (let r = 1; r < rings.length; r++) rings[r].forEach((_, k) => { const n = (k + 1) % rings[r].length, [a, b, c, d] = [rings[r - 1][k], rings[r - 1][n], rings[r][n], rings[r][k]].map(at); volume += a.dot(b.clone().cross(c)) + a.dot(c.clone().cross(d)); });
        assert.ok(volume > 0, `${what}: inside out`);
      });
    }
  }
});

test('the web\'s monsters stand 30 m high on the line of their bellies, as long as agreed, each part about its joint', () => {
  const mats = fairyMaterials();
  for (const kind of KINDS) {
    const g = monsterFigure(kind, mats), { parts } = g.userData, box = new THREE.Box3().setFromObject(g, true), at = monsterPivots(kind);
    near(box.max.y, METRES[kind].tall, .7, `${kind}, its top`);
    near(box.min.y, 0, .4, `${kind}, its foot`);
    near(box.max.z - box.min.z, METRES[kind].long, 3, `${kind}, its length`);
    near(box.max.x, -box.min.x, .1, `${kind}, its sides alike`);
    assert.deepEqual(Object.keys(parts).sort(), PARTS);
    for (const name of PARTS) assert.ok(parts[name].getWorldPosition(new THREE.Vector3()).distanceTo(new THREE.Vector3(...at[name])) < 1e-6, `${kind} ${name}`);
    assert.equal(parts.legL.parent, parts.body);
    // light enough for a phone
    let faces = 0; g.traverse(o => { if (o.isMesh) faces += o.geometry.attributes.position.count / 3; });
    assert.ok(faces < 10000, `${kind}: ${faces} triangles`);
  }
});

test('the app\'s models are light, and each part of theirs hangs where the web\'s figure has it, as large', async () => {
  // the app's addons import three.js from where app:// serves it; under node, from the vendored copy these tests use
  const three = new URL('../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js', import.meta.url).href;
  registerHooks({ resolve: (specifier, context, next) => next(specifier.endsWith('/vendor/three/0.187.0/three.module.min.js') ? three : specifier, context) });
  const { GLTFLoader } = await import('../page/vendor/three-addons/0.187.0/loaders/GLTFLoader.js');
  for (const kind of KINDS) {
    const file = new URL(`../page/models/${MODELS[kind].file}`, import.meta.url), data = readFileSync(file);
    assert.ok(data.length < 550e3, `${kind}: ${data.length} bytes`);
    const model = await new Promise((done, fail) => new GLTFLoader().parse(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength), '', gltf => done(gltf.scene), fail));
    const mats = fairyMaterials(), web = monsterFigure(kind, mats), app = dressed(THREE, monsterFigure(kind, mats), model, MODELS[kind]);
    const large = dressed(THREE, monsterAtLarge(kind, PLACES[kind], mats), model, MODELS[kind]);
    assert.ok(large.children.filter(o => o.isInstancedMesh).every(o => o.visible), `${kind}: what it throws up is hidden`);
    web.updateMatrixWorld(true); app.updateMatrixWorld(true);
    for (const name of PARTS) {
      const box = (g, seen) => { const b = new THREE.Box3(); g.userData.parts[name].children.forEach(o => { if (o.isMesh && o.visible === seen) b.expandByObject(o, true); }); return b; };
      const a = box(web, true), b = box(app, true);
      assert.ok(!b.isEmpty(), `${kind} ${name}: nothing of the model in it`);
      for (const end of ['min', 'max']) for (const axis of ['x', 'y', 'z']) near(b[end][axis], a[end][axis], 1.3, `${kind} ${name} ${end} ${axis}`);
    }
  }
});

// two places to go round in: a bridge over water, its deck and cables as the route's are to be, and a road over uneven ground
const ground = (x, z) => 50 - .02 * z + 1.2 * Math.sin(x / 40) * Math.cos(z / 55), deck = m => 29 + .0155 * m, along = y => m => ({ x: 0, y: y(m), z: -m, rx: 1, rz: 0 });
const PLACES = {
  sea: { seed: 814, from: -300, to: 300, line: along(deck), top: m => Math.max(deck(m) + 24, 44 + 84 * (m / 632) ** 2), ground: () => 0, tube: { side: 1, by: m => ({ m, off: 850, h: -30 }) } },
  land: { seed: 814, from: 0, to: 1300, line: along(m => ground(0, -m)), top: m => ground(0, -m) + 20, ground },
};
// a monster in its place, put where it is at a time, and what of it is then over the road: how low and how high, over the road
function atLarge(kind) {
  const g = monsterAtLarge(kind, PLACES[kind], fairyMaterials()), { parts, monster } = g.userData, stirred = g.children.filter(o => o.isInstancedMesh), points = [], v = new THREE.Vector3();
  for (const name of PARTS) for (const o of parts[name].children) if (o.isMesh) for (let i = 0, a = o.geometry.attributes.position; i < a.count; i += 5) points.push([parts[name], new THREE.Vector3().fromBufferAttribute(a, i)]);
  return {
    g, parts, monster, stirred, height: t => mnAt(monster, t, [])[3],
    put(t) { g.userData.tick(t); g.updateMatrixWorld(true); },
    overRoad() { let low = Infinity, high = -Infinity; for (const [part, p] of points) { v.copy(p); part.localToWorld(v); if (Math.abs(v.x) < 6) { const h = v.y - PLACES[kind].line(-v.z).y; low = Math.min(low, h); high = Math.max(high, h); } } return [low, high]; },
  };
}

test('at the same moment a monster is in the same place on every page, whatever moments were asked for before', () => {
  for (const kind of KINDS) {
    const a = atLarge(kind), b = atLarge(kind), { every } = MN_ROUNDS[kind];
    for (const t of [12 * every - .2, 3, 40 * every + 31, 7.77 * every]) a.put(t);
    for (const t of [3, 7.77 * every]) { a.put(t); b.put(t); for (const name of PARTS) assert.deepEqual(a.parts[name].matrixWorld.elements, b.parts[name].matrixWorld.elements, `${kind} ${name} at ${t}`); }
    // and another seed's goes its own rounds
    const other = monsterAtLarge(kind, { ...PLACES[kind], seed: 815 }, fairyMaterials()); other.userData.tick(3);
    assert.ok(other.userData.parts.body.position.distanceTo(a.parts.body.position) > 1);
  }
});

test('a monster\'s parts hang together at every moment, and it goes from place to place without a jump', () => {
  for (const kind of KINDS) {
    const { parts, put } = atLarge(kind), J = MONSTERS[kind].joints, { every } = MN_ROUNDS[kind], step = .05;
    const end = (part, k) => part.localToWorld(new THREE.Vector3(0, J[k][0] - J[k - 1][0], J[k][1] - J[k - 1][1])); // the joint behind a part, as it lies
    let last = null;
    for (let t = 5 * every; t < 8 * every; t += step) {
      put(t);
      for (const [a, b] of [[parts.body.position, parts.seg1.position], [end(parts.seg1, 2), parts.seg2.position], [end(parts.seg2, 3), parts.tail.position]]) assert.ok(a.distanceTo(b) < .05, `${kind} at ${t}: ${a.distanceTo(b)} m apart`);
      const now = PARTS.map(name => ({ at: parts[name].getWorldPosition(new THREE.Vector3()), turn: parts[name].getWorldQuaternion(new THREE.Quaternion()) }));
      if (last) now.forEach((p, i) => {
        assert.ok(p.at.distanceTo(last[i].at) < 60 * step, `${kind} ${PARTS[i]} at ${t}: ${p.at.distanceTo(last[i].at)} m in ${step} s`);
        assert.ok(p.turn.angleTo(last[i].turn) < 5 * step, `${kind} ${PARTS[i]} at ${t}: turned ${p.turn.angleTo(last[i].turn)} in ${step} s`);
      });
      last = now;
    }
  }
});

test('the sea one leaps over the bridge once a round, clear of it, each time elsewhere, swims back under it, and is under water most of the time', () => {
  const { put, overRoad, height, monster } = atLarge('sea'), { every } = MN_ROUNDS.sea, leaps = [];
  let wet = 0, all = 0;
  for (let n = 3; n < 7; n++) {
    const passes = [];
    for (let t = (n - .5) * every; t < (n + .5) * every; t += .2) {
      put(t); all++; if (height(t) < -30) wet++; // its back 30 m over its belly
      const [low, high] = overRoad();
      if (low === Infinity) continue;
      assert.ok(low > 12 || high < -12, `at ${t}: between ${low} and ${high} m over the deck`);
      if (Math.sign(low) !== passes.at(-1)) passes.push(Math.sign(low));
    }
    assert.deepEqual(passes, [-1, 1], `round ${n}: under the bridge, then over it`);
    // it breaks the water twice a round, in on the far side and out on the near one
    const { cross } = mnRoundAt(monster, n);
    assert.deepEqual(Array.from(cross, c => [c.up, c.x > 0]), [[false, true], [true, false]]);
    leaps.push(cross[0].z);
  }
  assert.ok(wet / all > .6, `${wet / all} of the time wholly under water`);
  assert.equal(new Set(leaps.map(z => Math.round(z / 5))).size, leaps.length, `its leaps: ${leaps}`);
});

test('the land one leaps over the road once a round, from either side in turn, and both crawls on the ground and tunnels under it', () => {
  const { put, overRoad, height, parts, monster } = atLarge('land'), { every } = MN_ROUNDS.land, from = [], on = { ground: 0, under: 0, air: 0 }, step = .1;
  let all = 0, feet = null, steps = 0;
  for (let t = 9.5 * every; t < 13.5 * every; t += step) {
    put(t); all++;
    const h = height(t), x = parts.body.position.x, [low] = overRoad();
    if (h > 1) on.air++; else if (h > -1) on.ground++; else if (h < -25) on.under++;
    assert.ok(low > 12, `at ${t}: ${low} m over the road`);
    if (Math.abs(t / every - Math.round(t / every)) < step / every / 2) from.push(Math.sign(x) || 1);
    if (Math.abs(h) < 1) assert.ok(Math.abs(x) > 25, `at ${t}: on the ground ${x} m from the road`);
    // pulling itself along, it always stands on a foot, on the ground and still while the body goes on over it
    const crawls = Math.abs(h) < 1e-4 && Math.abs(t / every - Math.round(t / every)) * every > 6, now = crawls && ['legL', 'legR'].map((name, i) => parts[name].localToWorld(new THREE.Vector3(i ? -2.2 : 2.2, -18.9, 3)));
    if (now && feet) { steps++; assert.ok(now.some((f, i) => f.distanceTo(feet[i]) < 1e-3 && Math.abs(f.y - ground(f.x, f.z)) < 1e-3), `at ${t}: neither foot stands`); }
    feet = now;
  }
  assert.equal(from.length, 4);
  assert.ok(from.every((side, i) => !i || side === -from[i - 1]), `it leaps from ${from}`);
  assert.ok(on.ground / all > .4 && on.under / all > .15 && on.air / all < .1 && steps > 500, JSON.stringify(on));
  // the ground breaks twice a round, as it digs in and as it bursts out
  const { cross, lands } = mnRoundAt(monster, 11);
  assert.deepEqual(Array.from(cross, c => c.up), [false, true]);
  // and as its mouth has come down, all behind it falls to the ground too, and lies there as it crawls on
  for (let t = lands.t + 4; t < lands.t + 12; t += .5) {
    put(t); monster.joints.forEach((q, k) => near(q.y - ground(q.x, q.z), MONSTERS.land.joints[k][0], .7, `at ${t}, ${(t - lands.t).toFixed(1)} s after its landing, the height of its joint ${k}`));
  }
});

test('what a monster does is told for its sounds at its moment, where it is: the surface broken, its cry in the air, each foot of the land one as it comes down', () => {
  for (const kind of KINDS) {
    const { put, parts, height, monster } = atLarge(kind), { every, face } = MN_ROUNDS[kind];
    for (const n of [5, 6]) {
      put(n * every + 1);
      const said = mnSaid(monster), [[into], [out], [cry], [lands], steps] = ['in', 'out', 'cry', 'lands', 'step'].map(say => said.filter(s => s.say === say));
      assert.equal(mnSaid(monster), said); // reckoned once a round
      for (const { t, say, x, z } of said) { const [x1, , z1] = mnAt(monster, t, []); assert.ok(t > n * every && t < (n + 1) * every && Math.hypot(x - x1, z - z1) < (say === 'cry' ? 20 : 4), `${kind}, ${say} at ${t}`); }
      assert.ok(height(into.t - .2) > face && height(into.t + .2) < face && height(out.t - .2) < face && height(out.t + .2) > face && height(cry.t) > 3, `${kind}: ${JSON.stringify([into, out, cry])}`);
      assert.equal(said.length, kind === 'sea' ? 3 : 4 + steps.length);
      if (kind === 'sea') continue;
      assert.ok(height(lands.t - .3) > 1 && height(lands.t + .3) < .5 && steps.length > 10, `${steps.length} steps`);
      const feet = t => { put(t); return ['legL', 'legR'].map((name, i) => { const f = parts[name].localToWorld(new THREE.Vector3(i ? -2.2 : 2.2, -18.9, 3)); return f.y - ground(f.x, f.z); }); };
      for (const { t } of steps.slice(1)) { const before = feet(t - .2), after = feet(t + .1); assert.ok(before.filter(h => h > .4).length === 1 && after.every(h => h < .1), `a step at ${t}: its feet ${before}, then ${after}`); }
    }
  }
});

// where the squares of spray, dust and foam are at a time, as the graphics card reckons it (fairy/monsters.js mnSquares)
function squares(g, t) {
  const out = [];
  for (const o of g.children.filter(c => c.geometry && c.geometry.isInstancedBufferGeometry)) {
    const { from, push, life } = o.geometry.attributes, clock = o.material.uniforms.clock.value;
    near(clock, t - o.userData.round * MN_ROUNDS[g.userData.monster.kind].every, 1e-6, 'the clock of a round');
    for (let i = 0; i < o.geometry.instanceCount; i++) {
      const age = clock - life.getX(i), weight = life.getW(i); if (age < 0 || age > life.getY(i)) continue;
      out.push({ x: from.getX(i) + push.getX(i) * age, y: from.getY(i) + push.getY(i) * age - 9.81 / 2 * Math.max(weight, 0) * age * age, z: from.getZ(i) + push.getZ(i) * age, size: life.getZ(i), shows: push.getW(i), lies: weight < 0 });
    }
  }
  return out;
}
test('breaking the water or the ground a monster throws it up there in little soft squares, the sea one leaves foam behind its back', () => {
  for (const kind of KINDS) {
    const { g, put, height, monster } = atLarge(kind), { cross: [down, up], lands } = mnRoundAt(monster, 5), by = (c, t) => { put(t); return squares(g, t).filter(p => Math.hypot(p.x - c.x, p.z - c.z) < 60); };
    for (const c of kind === 'land' ? [down, up, lands] : [down, up]) {
      const before = by(c, c.t - .5).filter(p => p.y > c.y + .5 && !p.lies).length, thrown = by(c, c.t + 2.5), high = thrown.filter(p => p.y > c.y + .5);
      assert.ok(high.length > before + 20, `${kind}: ${before} squares, then ${high.length}`);
      for (const p of thrown) assert.ok(p.y > c.y - .5 && p.y < c.y + (kind === 'sea' ? 75 : 45), `${kind}: thrown ${p.y - c.y} m high`);
      // none of them a white disc: the drops small, what is large half clear
      assert.ok(thrown.every(p => p.size < .7 || p.shows < .65), `${kind}: a large square that hides what is behind it`);
      if (kind === 'sea') assert.ok(thrown.filter(p => p.size < .7).length > 150 && thrown.some(p => p.lies), 'drops, and foam where they fall');
    }
    assert.ok(by(down, down.t + 32).length < 5, `${kind}: all has fallen back`);
    if (kind === 'land') continue;
    // water runs off it as it is in the air
    const top = 5 * MN_ROUNDS.sea.every; put(top); const [x, y, z] = mnAt(monster, top, []); assert.ok(squares(g, top).filter(p => Math.hypot(p.x - x, p.y - y, p.z - z) < 60).length > 60, 'it leaps dry');
    // on its way back under the bridge its back is out of the water, with foam on the water to both sides of where it has passed
    let t = down.t + 25; for (let u = t; u < up.t - 15; u += .5) if (height(u) > height(t)) t = u;
    put(t); const foam = squares(g, t).filter(p => p.lies), [x1, , z1] = mnAt(monster, t, []);
    assert.ok(height(t) > -22 && foam.length > 40, `${height(t)} m, ${foam.length} flecks of foam`);
    for (const p of foam) assert.ok(Math.abs(p.y) < .5 && Math.hypot(p.x - x1, p.z - z1) < 250, `foam at ${p.x}, ${p.y}, ${p.z}`);
  }
});

test('the land one throws up clods, and the earth heaves over its burrow and sinks again', () => {
  const at = new THREE.Vector3(), m = new THREE.Matrix4(), places = im => Array.from({ length: im.count }, (_, i) => { im.getMatrixAt(i, m); return at.setFromMatrixPosition(m).clone(); });
  const { put, height, monster, stirred: [clods, heaps] } = atLarge('land'), { cross: [down, up], lands } = mnRoundAt(monster, 5), P = PLACES.land;
  for (const c of [down, up, lands]) {
    const here = () => places(clods).filter(p => Math.hypot(p.x - c.x, p.z - c.z) < 45);
    put(c.t - .5); const before = here().length;
    put(c.t + 2.5); const thrown = here();
    assert.ok(!before && thrown.length > 25 && clods.count < clods.instanceMatrix.count, `${before} clods, then ${thrown.length}`);
    for (const p of thrown) assert.ok(p.y >= c.y && p.y < c.y + 35, `thrown ${p.y - c.y} m high`);
  }
  for (let t = down.t + 12; t < up.t - 4; t += 2) {
    put(t); const [x, , z] = mnAt(monster, t, []), now = places(heaps).filter(p => Math.hypot(p.x - x, p.z - z) < 12);
    assert.ok(height(t) < -20 && now.length, `at ${t}, ${height(t)} m under the ground: no earth heaves over it`);
    for (const p of now) near(p.y, P.ground(p.x, p.z), 1, 'a heap on the ground');
  }
  put(up.t + 60); assert.ok(places(heaps).every(p => Math.hypot(p.x - down.x, p.z - down.z) > 30), 'the earth where it dug in has sunk');
});

// a rider on the monster's stretch of road, m metres along it at the time t0 and riding v metres a second, and where the
// leaps are from then on: [the leap's second, where it is, where the rider is then]
function ridden(kind, t0, m, v, alone = true) {
  const { from, to } = PLACES[kind], now = { t: t0 }, rider = () => (alone ? { m: m + v * (now.t - t0), v } : null);
  const g = monsterAtLarge(kind, { ...PLACES[kind], rider }, fairyMaterials()), { monster } = g.userData, { every } = MN_ROUNDS[kind], out = [];
  for (; rider()?.m < to + 1 || now.t < t0 + (to - from) / Math.max(v, 3); now.t += 1) {
    g.userData.tick(now.t); const n = Math.floor(now.t / every) + 1, L = mnLeap(monster, n);
    if (out.at(-1)?.n === n) assert.equal(L.m, out.at(-1).m, `${kind}: the leap ${n} moved once it was chosen`); else out.push({ n, m: L.m, rider: m + v * (n * every - t0) });
    if (now.t > t0 + 3000) break;
  }
  return out;
}
test('a rider alone on its stretch sees a monster leap 60 to 160 m ahead of them', () => {
  for (const kind of KINDS) for (const v of [4, 7, 11]) {
    const { from, to } = PLACES[kind]; let close = 0;
    for (let k = 0; k < 12; k++) for (const L of ridden(kind, 1000 + 37 * k, from - 300, v)) {
      if (L.rider + 60 >= to || L.rider + 160 <= from) continue;
      close++; assert.ok(L.m >= Math.max(from, L.rider + 60 - .01) && L.m <= Math.min(to, L.rider + 160 + .01), `${kind} at ${v} m/s: it leaps at ${L.m}, the rider at ${L.rider}`);
    }
    assert.ok(close > 5, `${kind} at ${v} m/s: ${close} leaps`);
  }
});
const seeded = (kind, n) => mnLeap(monsterAtLarge(kind, PLACES[kind], fairyMaterials()).userData.monster, n).m;
test('with others to see the same monster it leaps where the ride\'s seed has it, whoever rides and how', () => {
  for (const kind of KINDS) for (const L of ridden(kind, 1000, PLACES[kind].from, 7, false)) assert.equal(L.m, seeded(kind, L.n));
});
test('so it does while the rider stands, or is not on its stretch', () => {
  for (const kind of KINDS) {
    const { from, to } = PLACES[kind];
    for (const [m, v] of [[(from + to) / 2, 0], [(from + to) / 2, .5], [to + 10, 7], [from - 9000, 7]]) for (const L of ridden(kind, 1000, m, v).slice(0, 3)) assert.equal(L.m, seeded(kind, L.n), `${kind}, a rider at ${m} riding ${v} m/s`);
  }
});
// (review, 2027-01-02: a shared ride begun within two minutes of one alone had a leap where that one's rider had been)
test('a ride begun on the map of one ridden alone sees the leaps where all who ride it see them', () => {
  const sprayed = g => g.children.filter(o => o.geometry?.attributes.push).map(({ geometry: { attributes, instanceCount } }) => Array.from(attributes.from.array.subarray(0, 3 * instanceCount)));
  ride.$ = () => ({ classList: { toggle() {} }, querySelector: () => ({}) });
  for (const kind of KINDS) {
    const t = 9.5 * MN_ROUNDS[kind].every; let rider = { m: PLACES[kind].from + 20, v: 3 };
    const at = place => { const g = monsterAtLarge(kind, place, fairyMaterials()); g.userData.tick(t); return g; }, g = at({ ...PLACES[kind], rider: () => rider }), { monster } = g.userData, all = at(PLACES[kind]);
    assert.notEqual(mnLeap(monster, 10).m, seeded(kind, 10)); assert.notDeepEqual(sprayed(g), sprayed(all));
    rider = null; fairyStart({ fair: { monsters: [monster] } }); g.userData.tick(t);
    assert.equal(mnLeap(monster, 10).m, seeded(kind, 10)); assert.deepEqual(sprayed(g), sprayed(all));
  }
});
test('the page\'s own rider is told of only where no one else is to see the same: not in a group\'s ride or race, nor as another\'s is watched', () => {
  const lone = { phase: 'race', groupRide: null, Watch: { who: null }, me: { s: 13377 + 250, v: 6 } }, told = (over = {}) => { Object.assign(ride, lone, over); return seaRider({ L: 13377 }); };
  assert.deepEqual({ ...told() }, { m: 250, v: 6 });
  for (const over of [{ phase: 'countdown' }, { groupRide: { kind: 'ride' } }, { groupRide: { kind: 'race' } }, { Watch: { who: {} } }, { me: null }]) assert.equal(told(over), null, JSON.stringify(over));
});

test('however far along the road its next leap is, the land one crawls no faster, and comes up where it leaps', () => {
  const { from, to } = PLACES.land, { every } = MN_ROUNDS.land;
  for (const v of [1.5, 3, 6, 12]) {
    const g = monsterAtLarge('land', { ...PLACES.land, rider: () => ({ m: from + 30 + v * (g.userData.monster.now - 9 * every), v }) }, fairyMaterials()), { monster } = g.userData;
    g.userData.tick(9 * every);
    for (const n of [9, 10]) {
      const R = mnRoundAt(monster, n); let crawled = 0;
      for (let t = R.lands.t + 8; t < R.cross[0].t - 1; t += .5) { const a = mnAt(monster, t, []), b = mnAt(monster, t + .1, []); crawled++; near(Math.hypot(b[0] - a[0], b[2] - a[2]) / .1, 7.5, 1.6, `its crawl, the next leap ${mnLeap(monster, n + 1).m - mnLeap(monster, n).m} m on`); }
      assert.ok(crawled > 20, `${crawled / 2} s on the ground`);
      assert.ok(mnLeap(monster, n + 1).m <= to);
      for (let t = n * every; t < (n + 1) * every; t += .5) { const [x, , z] = mnAt(monster, t, []); assert.ok(Math.abs(x) < 235 && -z > from - 90 && -z < to + 90, `at ${t} it is ${x} m off the road, ${-z} m along it`); }
    }
  }
});

test('a light lent to the sea is given back as it was, or as somebody has set it since', () => {
  const sun = { intensity: 3 }, deeper = own => own / 2;
  seaLend(sun, 'intensity', deeper); seaLend(sun, 'intensity', deeper); // two frames under water: each from its own, not from the one before
  assert.equal(sun.intensity, 1.5);
  seaDry(); assert.equal(sun.intensity, 3);
  seaLend(sun, 'intensity', deeper); sun.intensity = 2; seaLend(sun, 'intensity', deeper); // the app's sky sets it every frame
  assert.equal(sun.intensity, 1);
  seaDry(); assert.equal(sun.intensity, 2);
  sun.intensity = 5; seaDry(); assert.equal(sun.intensity, 5);
});

test('a flock is drawn in one call a shape: each bird in sight where its figure is, its own parts unseen; what is no flock as it was', () => {
  const mats = fairyMaterials(), shape = new THREE.BoxGeometry(), grp = new THREE.Group(), eye = new THREE.PerspectiveCamera(60, 1, .1, 100);
  const one = (flock, x, y, z) => {
    const g = new THREE.Group(); g.position.set(x, y, z); g.userData.kind = 'bird';
    g.add(new THREE.Mesh(shape, mats.inst), new THREE.Mesh(shape, mats.glow)); return { kind: 'bird', tint: 1, def: { flock }, g };
  };
  const birds = [one(true, 0, 3, 0), one(true, 5, 4, 2), one(true, 0, 3, 900)], lone = one(false, 1, 3, 0), fair = { animals: [...birds, lone], mats };
  fairyFlocks(fair, grp);
  eye.position.set(0, 3, -20); eye.lookAt(0, 3, 0); eye.updateMatrixWorld(true);
  FAIRY_VIEW.setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(eye.projectionMatrix, eye.matrixWorldInverse));
  birds[1].g.position.x = 6; // posed anew
  fairyFlocksDraw(fair);
  const at = new THREE.Matrix4();
  assert.deepEqual(grp.children.map(b => [b.count, b.visible, b.material === mats.instGlow]), [[2, true, false], [2, true, true]]);
  grp.children[0].getMatrixAt(1, at); assert.deepEqual(at.elements.slice(12, 15), [6, 4, 2]);
  assert.ok(birds.every(a => a.g.children.every(m => !m.visible)) && lone.g.children.every(m => m.visible));
  birds.forEach(a => { a.g.visible = false; }); fairyFlocksDraw(fair);
  assert.ok(grp.children.every(b => !b.visible), 'a flock far from the rider costs nothing');
});

test('by the sea the bridge and the land cast their shadows from a little behind their sheets: its flags, lit as by the sky, and cliffs the sun skims shaded themselves in teeth', () => {
  const scenery = new THREE.Group(), sheets = ['bridge', 'land', 'land near', 'road'].map(name => { const m = new THREE.Mesh(); m.name = name; scenery.add(m); return m; });
  Object.assign(globalThis, { quality: () => 'high', appHooks: { frame: [] }, scenery, window: { THREE }, world: { fair: {} } });
  const behind = () => sheets.map(m => m.customDepthMaterial?.polygonOffset || false);
  startMonsters(); appHooks.frame.forEach(f => f());
  assert.deepEqual(behind(), [false, false, false, false], 'a kids\' map without monsters is left as it was');
  globalThis.world = { fair: { monsters: [] } }; appHooks.frame.forEach(f => f());
  assert.deepEqual(behind(), [true, true, true, false]);
  ['quality', 'appHooks', 'scenery', 'window', 'world'].forEach(k => delete globalThis[k]);
});
