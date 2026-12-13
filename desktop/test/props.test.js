import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { PROPS, fitOf, shown } from '../page/props.js';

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
  for (const [kind, specs] of Object.entries(PROPS)) for (const spec of specs) assert.ok(models.has(spec.file), `${kind}: ${spec.file}`);
});
