import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import * as THREE from '../../trainer/static/trainer/vendor/three/0.187.0/three.module.min.js';
import { BLOOMS } from '../page/blooms.js';
import { PROPS, TALLER, fitOf, shown } from '../page/props.js';

test('a model stands in the web\'s figure\'s place: as large as its largest measure, its middle over the figure\'s, on its ground', () => {
  // a figure 2 wide, 6 tall, standing on 0.5; a model 1 by 3 by 1 about its own middle
  const figure = { min: [-1, 0.5, -1], max: [1, 6.5, 1] }, model = { min: [-0.5, -1.5, -0.5], max: [0.5, 1.5, 0.5] };
  const { scale, shift } = fitOf(figure, model);
  assert.equal(scale, 2);
  assert.deepEqual(shift, [0, 3.5, 0]); // the model's foot, -1.5 * 2, lifted onto 0.5
  // a model lying where the figure stands: by the largest measure of each, whichever way it lies
  assert.equal(fitOf(figure, { min: [0, 0, 0], max: [12, 1, 3] }).scale, 0.5);
  // a heap of small things in the place of one large one: as many times larger as it is told
  assert.equal(fitOf(figure, model, 2.5).scale, 5);
  // off its own middle: brought over the figure's
  const off = fitOf({ min: [4, 0, 4], max: [6, 2, 6] }, { min: [10, 0, 10], max: [12, 2, 12] });
  assert.deepEqual(off, { scale: 1, shift: [-6, 0, -6] });
});

test('a model\'s linear colour is shown as the page shows its own: lighter, black and white as they are', () => {
  assert.deepEqual(shown([0, 1]), [0, 1]);
  assert.ok(Math.abs(shown([0.37])[0] - 0.636) < 0.005);
});

test('every thing plays a model the creatures pack ships', () => {
  const sources = JSON.parse(readFileSync(new URL('../packs/sources.json', import.meta.url), 'utf8'));
  const models = new Set(sources.packs.creatures.files.map(f => f.name));
  assert.deepEqual(Object.keys(TALLER).filter(kind => !PROPS[kind] || !(TALLER[kind] > 1)), []); // and one told taller is there
  for (const [kind, specs] of Object.entries(PROPS)) for (const spec of specs) {
    // one made in the app has its maker; every other, its file in the pack
    if (spec.made) assert.equal(typeof BLOOMS[spec.made], 'function', `${kind}: ${spec.made}`);
    else assert.ok(models.has(spec.file), `${kind}: ${spec.file}`);
  }
});

test('a flower made in the app stands on its foot, has a part the web paints its own colour, and stays light', () => {
  for (const [name, make] of Object.entries(BLOOMS)) {
    const pieces = make(THREE), box = new THREE.Box3();
    let triangles = 0;
    for (const [g] of pieces) { g.computeBoundingBox(); box.union(g.boundingBox); triangles += (g.index ? g.index.count : g.attributes.position.count) / 3; }
    assert.ok(Math.abs(box.min.y) < 0.02 && box.max.y > 0.3, `${name}: from ${box.min.y} to ${box.max.y}`);
    // a dandelion's clock is white and a bamboo green whatever the web says
    assert.ok(pieces.some(([, colour]) => colour === null) || ['puff', 'bamboo'].includes(name), name);
    assert.ok(triangles <= 1200, `${name}: ${triangles} triangles`); // thousands of them stand near the rider
  }
});

test('a crystal\'s model is painted each its own colour and glows by night: its shape alone is taken, its painted part gives off light', () => {
  const [crystal] = PROPS.crystal;
  assert.ok(crystal.glow && crystal.plain && crystal.tint, JSON.stringify(crystal));
  // and nothing else glows: a lollipop painted its own colour is no lamp
  for (const [kind, specs] of Object.entries(PROPS)) if (kind !== 'crystal') assert.ok(specs.every(spec => !spec.glow), kind);
});
