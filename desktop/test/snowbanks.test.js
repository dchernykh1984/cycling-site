import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';

import { BANK_OUT_M, BANK_SEEN_M, bankProfile, bankRuns, banksOf, closedRun, taperAt } from '../page/snowbanks.js';

// a run of three profiles along x, each five points across z, as banksOf makes them: the road's foot first
const ring = (x, h) => [[x, -0.25, 3.6], [x, h * 0.92, 3.9], [x, h, 4.4], [x, h * 0.8, 5.5], [x, -0.4, 6.7]];

test('a run of banks is closed all round: every edge two triangles, none open to look under (2026-12-18)', () => {
  const { P, I, from } = closedRun([ring(0, 0), ring(2, 1.2), ring(4, 0)]);
  assert.equal(P.length / 3, from.length);
  const key = n => [P[3 * n], P[3 * n + 1], P[3 * n + 2]].map(v => v.toFixed(4)).join(',');
  const edges = new Map();
  for (let t = 0; t < I.length; t += 3) {
    const tri = [I[t], I[t + 1], I[t + 2]].map(key);
    for (let e = 0; e < 3; e++) {
      const pair = [tri[e], tri[(e + 1) % 3]].sort().join('|');
      edges.set(pair, (edges.get(pair) || 0) + 1);
    }
  }
  const open = [...edges].filter(([, n]) => n !== 2);
  assert.deepEqual(open, []);
  assert.ok(I.length / 3 > 2 * 4 * 2, 'more than the strip alone');
});

test("a bank's outer foot lies under the ground drawn there, an embankment's fall past the shoulder too (2026-12-19)", () => {
  // the road at 100 m, its half 3.5 m; past the shoulder the fill has fallen 0.7 m under the bank's outer foot: kept at
  // the road's foot, 99.75, it hung a white slab over the fill
  const fallen = bankProfile(3.5, 100, 1.2, 3.85, 99.3), [d, y] = fallen[fallen.length - 1];
  assert.equal(d, 3.5 + BANK_OUT_M);
  assert.ok(y < 99.3, `the outer foot at ${y}, the fill at 99.3`);
  // a cutting's slope over it: the foot no higher than the bank's back
  const cut = bankProfile(3.5, 100, 1.2, 3.85, 102);
  assert.ok(cut[cut.length - 1][1] <= 100 + 1.2 * 0.8 && cut[cut.length - 1][1] < 102);
  // where a run's ends taper to nothing the rest stays at the road's foot at the lowest, the outer foot under the land
  const flat = bankProfile(3.5, 100, 0, 3.85, 95);
  flat.slice(0, -1).forEach(([, at]) => assert.ok(at >= 99.75, at));
  assert.ok(flat[flat.length - 1][1] < 95);
});

test("a run of banks whose crest stays under a hand's height is none: a white sheet on the shoulder (2026-12-19)", () => {
  const at = (...hs) => hs.map(h => (h === null ? null : { h }));
  assert.equal(taperAt(0, 5), 0);
  assert.deepEqual(bankRuns(at(1, 1)), [], 'two spots: both ends, no height');
  assert.deepEqual(bankRuns(at(0.5, 0.5, 0.5, 0.5, 0.5)), [], 'a crest of a quarter metre');
  assert.deepEqual(bankRuns(at(1, 1, 1, 1, 1)), [[0, 4]], `a crest of half a metre, over ${BANK_SEEN_M}`);
  assert.deepEqual(bankRuns(at(1, 1, 1, null, 1, 1, 1, 1, 1, 1, 1, 1, 1)), [[4, 12]], 'the short run left out, the long kept');
});

test("a world's banks stand with their outer foot under its fill where an embankment falls past the shoulder (2026-12-19)", () => {
  // a straight road over the snow line, 7 m wide, the land a metre under it; past a 2.5 m shoulder its embankment's
  // fill falls 1 in 1.5 down to the land. Its feet read off terrainH, or kept at the road's foot, hung over the fill
  const Y = 3150, W = 7, shoulder = W / 2 + 2.5;
  Object.assign(globalThis, {
    window: { THREE },
    sampleAt: (T, s, o) => Object.assign(o, { x: 0, y: Y, z: s, rx: 1, rz: 0 }),
    terrainH: () => Y - 1,
    clamp: (v, a, b) => Math.min(b, Math.max(a, v)),
    SNOW_FROM_M: 3000, SNOW_WHOLE_M: 3200, RAIL_LOOK_M: 6, RAIL_DROP_M: 2.5,
    roadsNear: () => () => false, turningCircles: () => [], firstPassAt: (T, x, z) => Math.round(z),
  });
  const fill = x => (Math.abs(x) <= shoulder ? Y : Math.max(Y - 1, Y - (Math.abs(x) - shoulder) / 1.5));
  const T = { route: { width: W, roads: [] }, L: 200, D: Array.from({ length: 201 }, (_, i) => i) };
  const mesh = banksOf(T, x => fill(x));
  assert.ok(mesh, 'banks stand');
  const P = mesh.geometry.attributes.position, C = mesh.geometry.attributes.color, shade = new THREE.Color(0xe8eef4);
  let feet = 0;
  for (let i = 0; i < P.count; i++) {
    if (Math.abs(C.getX(i) - shade.r) > 1e-3 || Math.abs(C.getY(i) - shade.g) > 1e-3 || Math.abs(C.getZ(i) - shade.b) > 1e-3) continue;
    feet++;
    assert.ok(Math.abs(Math.abs(P.getX(i)) - (W / 2 + BANK_OUT_M)) < 1e-6);
    assert.ok(P.getY(i) < fill(P.getX(i)) - 0.3, `a foot at ${P.getY(i).toFixed(2)} over the fill at ${fill(P.getX(i)).toFixed(2)}`);
  }
  assert.ok(feet > 100, `${feet} feet`);
});

test('no bank of snow stands along a rail the route tells: it buried the barrier (2026-12-28)', () => {
  // the last test's road; a rail on its right from the 60th metre to the 140th
  const T = edges => ({ route: { width: 7, roads: [], edges }, L: 200, D: Array.from({ length: 201 }, (_, i) => i) });
  globalThis.routeAt = (track, i) => i;
  const crest = track => { // the metres of the road with a bank, on its right and on its left
    const P = banksOf(track, () => 3149.5).geometry.attributes.position, on = { 1: new Set(), [-1]: new Set() };
    for (let i = 0; i < P.count; i++) if (P.getY(i) > 3150.1) on[Math.sign(P.getX(i))].add(Math.round(P.getZ(i)));
    return [1, -1].map(side => [...on[side]].filter(z => z > 62 && z < 138).length);
  };
  const [right, left] = crest(T([])), railed = crest(T([{ k: 'rail', side: 1, from: 60, to: 140, off: 0.4 }]));
  assert.ok(right > 10 && left > 10, `${right}, ${left}`);
  assert.deepEqual(railed, [0, left]);
});
