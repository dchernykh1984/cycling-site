import assert from 'node:assert/strict';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { crownOf, crowns } from '../page/trees.js';

test('each kind has three crowns, the same on every computer, standing on the ground as the web\'s does', () => {
  const a = crowns(THREE), b = crowns(THREE);
  for (const kind of ['IcosahedronGeometry', 'SphereGeometry', 'ConeGeometry']) {
    assert.equal(a[kind].length, 3, kind);
    a[kind].forEach((crown, n) => {
      assert.deepEqual(Array.from(crown.attributes.position.array), Array.from(b[kind][n].attributes.position.array), `${kind} ${n}`);
      crown.computeBoundingBox();
      assert.ok(crown.boundingBox.min.y > -0.05 && crown.boundingBox.max.y < 2.3, `${kind} ${n}: ${crown.boundingBox.min.y} to ${crown.boundingBox.max.y}`);
    });
    // no two of a kind the same shape
    assert.notEqual(a[kind][0].attributes.position.count + a[kind][0].attributes.position.array[7], a[kind][1].attributes.position.count + a[kind][1].attributes.position.array[7]);
  }
});

test('a tree wears the crown of its place: the same on every pass, all three among a wood\'s trees', () => {
  assert.equal(crownOf(120.5, -340.2, 3), crownOf(120.5, -340.2, 3));
  const worn = new Set();
  for (let i = 0; i < 60; i++) worn.add(crownOf(i * 3.7, i * -5.1, 3));
  assert.deepEqual([...worn].sort(), [0, 1, 2]);
});

test('a baked tree stands in the web\'s frame of its crown: on the ground under its trunk, to the crown\'s top, each slab its own part of the sheet', async () => {
  const { FRAMES, SIDES, SLABS, SLICED, leaning, slabs } = await import('../page/trees.js');
  const { existsSync } = await import('node:fs');
  for (const kind of Object.keys(SLICED)) {
    for (const { file, reach } of SLICED[kind]) {
      assert.ok(existsSync(new URL(`../page/textures/trees/${file}.webp`, import.meta.url)), file);
      const s = slabs(kind, reach), f = FRAMES[kind], ys = s.position.filter((_, i) => i % 3 === 1);
      assert.equal(s.position.length / 3, SIDES * SLABS * 4);
      assert.equal(Math.min(...ys), -f.foot / f.up); // the ground: the trunk's foot, under the crown's frame
      assert.equal(Math.max(...ys), f.top);
      assert.ok(s.wide <= 1.3 && s.wide > 0.5, `${file}: ${s.wide} wide`);
      // every corner within the sheet, the slabs' parts apart: side by side across, slab over slab up
      for (let k = 0; k < SIDES * SLABS; k++) {
        const side = Math.floor(k / SLABS), slab = k % SLABS, us = [0, 1, 2, 3].map(c => s.uv[(k * 4 + c) * 2]), vs = [0, 1, 2, 3].map(c => s.uv[(k * 4 + c) * 2 + 1]);
        assert.ok(Math.min(...us) >= side / SIDES - 1e-9 && Math.max(...us) <= (side + 1) / SIDES + 1e-9);
        assert.ok(Math.min(...vs) >= slab / SLABS - 1e-9 && Math.max(...vs) <= (slab + 1) / SLABS + 1e-9);
      }
      // each square drawn from both its faces; every normal a unit, none pointing down
      assert.equal(s.index.length, SIDES * SLABS * 12);
      for (let i = 0; i < s.normal.length; i += 3) {
        assert.ok(Math.abs(Math.hypot(s.normal[i], s.normal[i + 1], s.normal[i + 2]) - 1) < 1e-9);
        assert.ok(s.normal[i + 1] > 0);
      }
    }
    // a turned tree is the same tree turned: as tall, as wide
    const a = slabs(kind, SLICED[kind][0].reach), b = slabs(kind, SLICED[kind][0].reach, 1.3);
    assert.equal(a.wide, b.wide);
    assert.notDeepEqual(a.position, b.position);
  }
  // the web's colour only leans a baked tree's own: a dark green and a light one differ little, a grey leaves it as it is
  const dark = leaning([0.1, 0.2, 0.12]), grey = leaning([0.3, 0.3, 0.3]);
  assert.ok(dark[1] > dark[0] && dark[0] > 0.6 * dark[1]);
  assert.ok(grey[0] === grey[1] && grey[1] === grey[2]);
});

test('a kids\' map\'s fir and oak stand from the ground up as baked trees no wider than their own', async () => {
  const { KIDS, SLICED, slabsOf } = await import('../page/trees.js');
  for (const [kind, k] of Object.entries(KIDS)) {
    assert.ok(SLICED[k.of], kind);
    const s = slabsOf(Math.min(k.wide, k.tall * SLICED[k.of][0].reach), 0, k.tall), ys = s.position.filter((_, i) => i % 3 === 1);
    assert.equal(Math.min(...ys), 0);
    assert.equal(Math.max(...ys), k.tall);
    assert.ok(s.wide <= k.wide);
  }
  // the web's eucalyptus reaches 1.9 m from its trunk (fairy/plants.js): not a poplar's narrow column in its place
  const gum = KIDS.eucalyptus;
  assert.ok(Math.min(gum.wide, gum.tall * SLICED[gum.of][0].reach) >= 1.9);
});

test('on high the baked trees stand to 1200 m, twice the 600 m a tree was seen changing at', async () => {
  const { SLICED_M, NEAR_M } = await import('../page/trees.js');
  assert.ok(SLICED_M >= 1200 && SLICED_M > NEAR_M);
});
