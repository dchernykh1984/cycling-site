import assert from 'node:assert/strict';
import { test } from 'node:test';

import { SHADOW, glide, heldSun, shadowMiddle } from '../page/shadows.js';

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

test('shadows are drawn at least three times further the way the rider looks than the 55 m they were', () => {
  assert.ok(SHADOW.reach * (1 + SHADOW.ahead) >= 55 * 3);
  // and no coarser than 9 cm a point of the picture: a rider's own shadow keeps its shape
  assert.ok(2 * SHADOW.reach / SHADOW.size <= 0.09);
});

test('the shadows\' square stands ahead of the rider the way the camera looks, and moves on by whole points of its picture', () => {
  const sun = [0.3, 0.8, 0.52].map(v => v / Math.hypot(0.3, 0.8, 0.52)), point = 2 * SHADOW.reach / SHADOW.size;
  const at = [10.03, 2, -7.01], mid = shadowMiddle(at, [0, 0, 1], sun);
  // ahead of the rider by its share of the reach, give or take a point
  assert.ok(Math.abs(mid[2] - at[2] - SHADOW.reach * SHADOW.ahead) <= 2 * point);
  assert.ok(Math.abs(mid[0] - at[0]) <= 2 * point);
  // a rider 1 cm on: the same square, or one a whole number of points on -- across the light, never a part of one
  const right = [sun[2], 0, -sun[0]].map(v => v / Math.hypot(sun[2], sun[0]));
  for (let step = 0; step < 40; step++) {
    const next = shadowMiddle([at[0] + step * 0.013, at[1], at[2] + step * 0.017], [0, 0, 1], sun);
    const moved = dot(next.map((v, k) => v - mid[k]), right) / point;
    assert.ok(Math.abs(moved - Math.round(moved)) < 1e-6, `step ${step}: ${moved}`);
  }
  // looking the other way, it stands the other way
  assert.ok(shadowMiddle(at, [0, 0, -1], sun)[2] < at[2] - SHADOW.reach * SHADOW.ahead + 2 * point);
  // the sun straight overhead has no across of its own: still a square, still by whole points
  assert.ok(shadowMiddle(at, [1, 0, 0], [0, 1, 0]).every(Number.isFinite));
});

test('the shadows hold the sun till it has turned a degree: the sky setting it every two seconds moves them not', () => {
  const unit = a => { const n = Math.hypot(...a); return a.map(v => v / n); }, turned = deg => unit([Math.sin(deg * Math.PI / 180), 1, 0]);
  const first = heldSun(null, turned(0));
  assert.deepEqual(first, turned(0));
  // two seconds of the sun's own turn, and about three and a half minutes', from the sun straight up
  assert.equal(heldSun(first, unit([0.0003, 1, 0])), first);
  assert.equal(heldSun(first, turned(0.9)), first);
  const moved = heldSun(first, turned(1.1));
  assert.notEqual(moved, first);
  assert.deepEqual(moved, turned(1.1));
});

test('let go, the light glides to the new sun, unit long all the way, never in one frame (review)', () => {
  const from = [0, 1, 0], to = [Math.sin(0.02), Math.cos(0.02), 0];
  assert.deepEqual(glide(from, to, 0), from);
  assert.deepEqual(glide(from, to, 1).map(v => +v.toFixed(12)), to.map(v => +v.toFixed(12)));
  const mid = glide(from, to, 0.5);
  assert.ok(Math.abs(Math.hypot(...mid) - 1) < 1e-12);
  assert.ok(mid[0] > 0 && mid[0] < to[0]);
  assert.ok(glide(from, to, 0.05)[0] < to[0] * 0.05, 'eased at its start');
});

test('the grid is counted from its anchor: the rider and the anchor moved together, the square moves with them (review)', () => {
  const sun = [0.3, 0.9, 0.3].map(v => v / Math.hypot(0.3, 0.9, 0.3)), look = [0, 0, 1], step = [20600.37, 0, -1234.89];
  const near = [1.5, 0, 2.5], moved = near.map((v, k) => v + step[k]);
  const a = shadowMiddle(near, look, sun, SHADOW.reach, SHADOW.ahead, SHADOW.size, near);
  const b = shadowMiddle(moved, look, sun, SHADOW.reach, SHADOW.ahead, SHADOW.size, moved);
  b.forEach((v, k) => assert.ok(Math.abs(v - (a[k] + step[k])) < 1e-6, `axis ${k}: ${v} vs ${a[k] + step[k]}`));
});

test('an anchor moved onto the grid drawn moves no edge: let go, the shadows stand that frame (review)', () => {
  const sun = [0.2, 0.95, 0.24].map(v => v / Math.hypot(0.2, 0.95, 0.24)), look = [0.6, 0, 0.8];
  const old = [11.17, 0, -3.41], rider = [20600.37, 4.2, -1234.89], later = [20610.52, 4.6, -1230.07];
  const anchor = shadowMiddle(rider, [0, 0, 1], sun, SHADOW.reach, 0, SHADOW.size, old);
  const before = shadowMiddle(later, look, sun, SHADOW.reach, SHADOW.ahead, SHADOW.size, old);
  const after = shadowMiddle(later, look, sun, SHADOW.reach, SHADOW.ahead, SHADOW.size, anchor);
  after.forEach((v, k) => assert.ok(Math.abs(v - before[k]) < 1e-6, `axis ${k}: ${v} vs ${before[k]}`));
  assert.ok(Math.hypot(...anchor.map((v, k) => v - rider[k])) < 0.1, 'and it stays by the rider');
});
