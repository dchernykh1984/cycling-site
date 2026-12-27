import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { RIM_UNDER_M, STONE_OUT, bands, driftHeight, driftLies, fieldAt, keepOff, rimDrop, sharesAt, startRocks, stoneShape, sunkBy } from '../page/rocks.js';

const limits = { rockFrom: 2600, rockWhole: 2800, snowFrom: 3000, snowWhole: 3200 };

test('stones lie from where the grass thins, fewer through whole snow; snow in patches from under its line', () => {
  assert.deepEqual(sharesAt(2500, limits), { rock: 0, drift: 0 });
  assert.equal(sharesAt(2800, limits).rock, 1);
  assert.ok(sharesAt(2700, limits).rock > 0 && sharesAt(2700, limits).rock < 1);
  // under the snow line already some snow, stones still thick
  const under = sharesAt(2900, limits);
  assert.ok(under.drift > 0 && under.drift < 1 && under.rock === 1, JSON.stringify(under));
  // snow whole: every spot may hold a swell, and stones still stand through it
  const top = sharesAt(3300, limits);
  assert.ok(top.drift === 1 && top.rock > 0.2 && top.rock < 0.5, JSON.stringify(top));
});

test('a stone is the same for the same seed, wider than tall, with no face folded through its middle', () => {
  const seeded = () => { let a = 7; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  const one = stoneShape(THREE, seeded(), 1), again = stoneShape(THREE, seeded(), 1), scree = stoneShape(THREE, seeded(), 0);
  assert.deepEqual(Array.from(one.attributes.position.array), Array.from(again.attributes.position.array));
  assert.deepEqual([one.attributes.position.count, scree.attributes.position.count], [240, 60]); // 80 faces, 20 faces
  one.computeBoundingBox();
  const size = one.boundingBox.getSize(new THREE.Vector3());
  assert.ok(size.y < size.x && size.y < size.z, JSON.stringify(size));
  const p = one.attributes.position;
  for (let i = 0; i < p.count; i++) assert.ok(Math.hypot(p.getX(i), p.getY(i), p.getZ(i)) > 0.4);
});

test('stones lie in fields: thick here, thin there, never none, the same for every rider', () => {
  const seen = [];
  for (let x = 0; x < 600; x += 13) for (let z = 0; z < 600; z += 17) seen.push(fieldAt(x, z));
  assert.ok(Math.min(...seen) >= 0.1 - 1e-9 && Math.max(...seen) <= 1 + 1e-9);
  assert.ok(Math.max(...seen) - Math.min(...seen) > 0.6);
  assert.equal(fieldAt(120, 45), fieldAt(120, 45));
});

test('a thing keeps off the road by its own size: a wide drift further than a pebble, none lapping onto the asphalt', () => {
  // a road 8 m wide: a pebble's middle 8.5 m and more from its middle, a drift of 6.8 m 15.3 m and more
  assert.equal(keepOff(4, 0), 8.5);
  assert.ok(Math.abs(keepOff(4, 6.8) - 15.3) < 1e-9);
  assert.ok(keepOff(4, 6.8) - 6.8 >= 4 + 4.5 - 1e-9); // its edge no nearer than a pebble's middle
  // a stone's reach is its radius by the most its shape stands out
  const seeded = () => { let a = 3; return () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; };
  const p = stoneShape(THREE, seeded(), 1).attributes.position;
  let out = 0;
  for (let i = 0; i < p.count; i++) out = Math.max(out, Math.hypot(p.getX(i), p.getZ(i)));
  assert.ok(out <= STONE_OUT + 1e-9, String(out));
});

test('a drift stands out of the land whatever its width: a wide patch far up the slope no flatter than it is sunk', () => {
  for (const r of [1.8, 6.8, 12, 23, 34]) {
    const high = driftHeight(r);
    assert.ok(high >= 0.3 && high <= 4, `r ${r}: ${high}`);
    assert.ok(high - 0.3 * high > 0.2, `r ${r} shows ${high * 0.7} m`); // what is left above the land after its rim is sunk
  }
});

test('a drift lies low enough for its whole rim to be under the land, or is not laid (review, 2026-12-18)', () => {
  // its rim on land that bends: two points of it stood 0.4 and 1.2 m over the land
  const rim = [-0.3, 0.4, -0.1, 1.2, -0.5];
  const drop = rimDrop(rim, 3);
  assert.ok(Math.abs(drop - (1.2 + RIM_UNDER_M)) < 1e-9);
  assert.ok(rim.every(h => h - drop <= -RIM_UNDER_M + 1e-9), 'every point under the land');
  assert.equal(rimDrop([-0.2, -0.1], 1), 0, 'already under: laid as it was');
  assert.equal(rimDrop([9.3, 0], 3), null, 'a rim 9 m off a spot that bends so: no drift there');
});

test('outcrops up a mountain road stand on past the band of the web, a third as thick, short of the edge of the land (2026-12-18)', () => {
  assert.deepEqual(bands(1, 1 / 3), { far: 480, past: 0 }); // the web's scale: one a spot, to 480 m
  assert.deepEqual(bands(2, 1 / 3), { far: 960, past: 0 }); // medium: none past 480 m -- its stones as the web's scale
  assert.deepEqual(bands(4, 1 / 3), { far: 1500, past: 1 }); // high: to the land's edge, one more past 480 m
  assert.deepEqual(bands(4, 1), { far: 1500, past: 3 }); // as thick, three
});

test('by a serpentine\'s next bend no outcrop and no wide patch of snow stands: they are up the slope (2026-12-28)', () => {
  // two legs of a road at 3,100 m, 300 m apart: what one has up its slope is by the other
  const LONG = 600, APART = 300, W = 6, gap = (x, z) => Math.min(...[0, APART].map(at => Math.hypot(x - at, Math.max(0, -z, z - LONG))));
  let added = null, a = 7;
  Object.assign(globalThis, {
    window: { THREE }, quality: () => 'high', appHooks: { frame: [], wide: 1 }, camera: { position: new THREE.Vector3() },
    ROCK_FROM_M: limits.rockFrom, ROCK_WHOLE_M: limits.rockWhole, SNOW_FROM_M: limits.snowFrom, SNOW_WHOLE_M: limits.snowWhole,
    rng: () => () => { a = (a * 16807) % 2147483647; return a / 2147483647; }, OUTER_THICK: 1 / 3,
    terrainH: () => 3100, roadsNear: () => () => false, wetAt: () => () => false, routeGap: (T, x, z) => gap(x, z),
    sampleAt: (T, s, o) => Object.assign(o, s < LONG ? { x: 0, y: 3100, z: s, rx: 1, rz: 0 } : { x: APART, y: 3100, z: s - LONG, rx: 1, rz: 0 }),
    scenery: { traverse: () => {}, add: group => { added = group; } },
    world: { T: { route: { width: W }, L: 2 * LONG, N: 100 } },
  });
  startRocks();
  appHooks.frame.forEach(f => f());
  const m = new THREE.Matrix4(), at = new THREE.Vector3(), turn = new THREE.Quaternion(), size = new THREE.Vector3(), near = [], big = [];
  added.traverse(o => {
    for (let i = 0; i < (o.count || 0); i++) {
      o.getMatrixAt(i, m); m.decompose(at, turn, size);
      (size.x >= 4 && (o.name === 'stones' || size.x >= 12) ? big : near).push(gap(at.x, at.z) - W / 2);
    }
  });
  assert.ok(big.length > 20 && Math.min(...big) >= 130, `${big.length} large ones, the nearest ${Math.min(...big)} m off a leg`);
  assert.ok(Math.min(...near) < 10, 'the scree lies by the road as before');
});

test('where a route\'s slopes carry their own snow a drift lies by the road on level land alone', () => {
  assert.ok(driftLies(0.7, true, false) && driftLies(0.7, false, false), 'on any other route as before');
  assert.ok(driftLies(0.99, false, true), 'by the road, level');
  assert.ok(!driftLies(0.9, false, true), 'by the road, on a slope of 26 degrees');
  assert.ok(!driftLies(0.99, true, true), 'far up the slope, however level');
});

test('a boulder on a slope is sunk to the ground under its lower side, and lies on no steep one', () => {
  // above Big Almaty Lake they hung in the air over the road, laid by the ground under their middles (review, 2026-12-26)
  const slope = k => x => k * x; // falling k metres a metre toward -x
  assert.equal(sunkBy(slope(0), 10, 0, 0, 2), 0);                              // on the level as deep as before
  for (const k of [.3, .6, .9]) for (const r of [.7, 2, 8]) {
    const sunk = sunkBy(slope(k), 10, k * 10, 0, r);
    // its lower side, .7 of it out, no higher over the ground there than a stone's on the level, a third of it sunk
    assert.ok(k * .7 * r - sunk <= .35 * r + 1e-9, `${k}, ${r}: ${sunk}`);
  }
  assert.equal(sunkBy(slope(1.2), 10, 12, 0, 8), null);                        // steeper than 45 degrees: none
  assert.ok(sunkBy(slope(1.2), 10, 12, 0, .3) > 0);                            // a pebble lies there, sunk
});
