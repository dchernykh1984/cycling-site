import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { GRIPS, armWay, handFrame, handPieces, makeHands, unit } from '../page/hands.js';
import { BARS_TILT, BIKES, OWN_SEAT } from '../page/riders.js';

const dot = (a, b) => a.reduce((sum, v, k) => sum + v * b[k], 0);
// how far a point is from the bar's axis (x, through 0, in the hand's own frame)
const fromAxis = p => Math.hypot(p[1], p[2]);

test('every seat a bike asks has a way its hands hold the bar in first person -- drops-high\'s in the drops', () => {
  for (const [kind, [, seat]] of Object.entries(BIKES)) assert.ok(GRIPS[OWN_SEAT[seat] || seat], `${kind}: ${seat}`);
});

// a seat's hand as fist() builds it, the arm's way turned into the hand's frame as makeHands turns it
const built = handPieces;
const along = (p, t) => p.a.map((v, k) => v + (p.b[k] - v) * t);

test('a hand closes round its bar: its fingers lie on it, none through it anywhere along them, and go round under it', () => {
  for (const [seat, grip] of Object.entries(GRIPS)) {
    const limbs = built(seat).filter(p => p.a);
    // where the hand holds -- within its own breadth along the bar, which runs on as it will beyond it (a drop's
    // turns in behind the wrist) -- a limb's surface stays out of the bar, all along it (a straight joint's middle
    // sags toward the bar), a hair's breadth allowed where it lies on it
    for (const p of limbs.filter(l => l.part !== 'arm')) {
      for (let i = 0; i <= 20; i++) {
        const t = i / 20, at = along(p, t), r = p.r + (p.r2 - p.r) * t;
        if (Math.abs(at[0]) <= 0.05) assert.ok(fromAxis(at) - r > grip.r - 0.0015, `${seat} ${p.part} at ${t}: ${at}`);
      }
    }
    // the bare fingertips reach under the bar, past its far side from the back of the hand
    const tips = limbs.filter(l => l.part === 'skin');
    assert.ok(tips.length >= 5 && tips.some(t => t.b[1] < -grip.r * 0.5), seat);
  }
});

test('the forearm goes on from the hand as a wrist bends, not square to it (the maintainer, 2026-12-14)', () => {
  for (const seat of Object.keys(GRIPS)) {
    // the hand as built: its line from the knuckles' padding to the cuff, and the forearm's way
    const pieces = built(seat), pads = pieces.filter(p => p.part === 'pad'), cuff = pieces.find(p => p.cuff);
    const knuckles = [0, 1, 2].map(k => pads.reduce((sum, p) => sum + p.at[k], 0) / pads.length);
    const arm = pieces.find(p => p.part === 'arm'), hand = unit(cuff.a.map((v, k) => v - knuckles[k])), forearm = unit(arm.b.map((v, k) => v - arm.a[k]));
    const bend = Math.acos(dot(hand, forearm)) * 180 / Math.PI;
    assert.ok(bend < 35, `${seat}: the wrist bent ${bend.toFixed(0)} degrees`);
    // before the eyes: toward them, the right arm to the right, and down out of the frame once the deck is tipped
    // toward the eyes (BARS_TILT) -- a time trial's along its pad, a little up before the tip
    const way = armWay(handFrame(seat)), down = way[1] * Math.cos(BARS_TILT) - way[2] * Math.sin(BARS_TILT);
    assert.ok(way[2] > 0.5 && down < 0 && way[0] > 0, `${seat}: ${way}`);
  }
});

test('a hand\'s frame is square: along the bar, the back of the hand, the fingers\' way', () => {
  for (const seat of Object.keys(GRIPS)) {
    const { x, y, z } = handFrame(seat);
    for (const [a, b] of [[x, y], [y, z], [x, z]]) assert.ok(Math.abs(dot(a, b)) < 1e-9, seat);
    for (const v of [x, y, z]) assert.ok(Math.abs(Math.hypot(...v) - 1) < 1e-9, seat);
  }
});

test('a hand faces out: every triangle is turned the way its surface is, the back of a flat bar\'s glove too', () => {
  // (review, 2026-12-15) a ball stretched along a left-handed set of axes kept its normals out and turned its
  // triangles in: the side toward the eyes culled, the inside of the far side drawn dark
  const colours = { glove: 0x222222, skin: 0xd9a066, strap: 0xff6600, arm: 0xd9a066 };
  for (const seat of Object.keys(GRIPS)) {
    const both = makeHands(THREE, seat, [0.2, 0, -0.4], colours), right = both.children[0];
    const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), n = new THREE.Vector3();
    for (const mesh of right.children) {
      const at = mesh.geometry.attributes.position, normal = mesh.geometry.attributes.normal;
      let wrong = 0;
      for (let i = 0; i < at.count; i += 3) {
        a.fromBufferAttribute(at, i); b.fromBufferAttribute(at, i + 1); c.fromBufferAttribute(at, i + 2);
        const face = b.sub(a).cross(c.sub(a));
        if (face.length() < 1e-12) continue; // a ball's pole: no face to speak of
        n.fromBufferAttribute(normal, i).add(c.fromBufferAttribute(normal, i + 1)).add(a.fromBufferAttribute(normal, i + 2));
        if (face.dot(n) < 0) wrong++;
      }
      assert.equal(wrong, 0, `${seat} ${mesh.name}`);
    }
    both.userData.made.forEach(m => m.dispose());
  }
});
