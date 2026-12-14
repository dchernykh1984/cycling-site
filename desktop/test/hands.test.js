import assert from 'node:assert/strict';
import { test } from 'node:test';

import { GRIPS, armWay, fist, handFrame, unit } from '../page/hands.js';
import { BIKES } from '../page/riders.js';

const dot = (a, b) => a.reduce((sum, v, k) => sum + v * b[k], 0);
// how far a point is from the bar's axis (x, through 0, in the hand's own frame)
const fromAxis = p => Math.hypot(p[1], p[2]);

test('every seat a bike asks has a way its hands hold the bar', () => {
  for (const [kind, [, seat]] of Object.entries(BIKES)) assert.ok(GRIPS[seat], `${kind}: ${seat}`);
});

test('a hand closes round its bar: its fingers lie on it, none through it, and go round under it', () => {
  for (const [seat, grip] of Object.entries(GRIPS)) {
    const frame = handFrame(seat), out = armWay(frame), pieces = fist(grip.r, grip.wrist, [frame.x, frame.y, frame.z].map(axis => dot(axis, out)));
    const limbs = pieces.filter(p => p.a);
    // where the hand holds -- within its own breadth along the bar, which runs on as it will beyond it (a hood's
    // turns in behind the wrist) -- a limb's surface stays out of the bar, a hair's breadth allowed where it lies on it
    for (const p of limbs.filter(l => l.part !== 'arm')) {
      for (const [at, r] of [[p.a, p.r], [p.b, p.r2]]) if (Math.abs(at[0]) <= 0.05) assert.ok(fromAxis(at) - r > grip.r - 0.0015, `${seat} ${p.part}: ${at}`);
    }
    // the bare fingertips reach under the bar, past its far side from the back of the hand
    const tips = limbs.filter(l => l.part === 'skin');
    assert.ok(tips.length >= 5 && tips.some(t => t.b[1] < -grip.r * 0.5), seat);
  }
});

test('the forearm goes on from the hand as a wrist bends, not square to it (the maintainer, 2026-12-14)', () => {
  for (const seat of Object.keys(GRIPS)) {
    const frame = handFrame(seat), { x, y, z, grip } = frame, knuckle = [0, grip.r + 0.02, 0];
    const line = unit(grip.wrist.map((v, k) => v - knuckle[k])), straight = [0, 1, 2].map(k => x[k] * line[0] + y[k] * line[1] + z[k] * line[2]);
    const bend = Math.acos(dot(straight, armWay(frame))) * 180 / Math.PI;
    assert.ok(bend < 35, `${seat}: the wrist bent ${bend.toFixed(0)} degrees`);
    // and toward the eyes, down out of the frame, the right arm to the right
    const arm = armWay(frame);
    assert.ok(arm[2] > 0.5 && arm[1] < 0 && arm[0] > 0, `${seat}: ${arm}`);
  }
});

test('a hand\'s frame is square: along the bar, the back of the hand, the fingers\' way', () => {
  for (const seat of Object.keys(GRIPS)) {
    const { x, y, z } = handFrame(seat);
    for (const [a, b] of [[x, y], [y, z], [x, z]]) assert.ok(Math.abs(dot(a, b)) < 1e-9, seat);
    for (const v of [x, y, z]) assert.ok(Math.abs(Math.hypot(...v) - 1) < 1e-9, seat);
  }
});
