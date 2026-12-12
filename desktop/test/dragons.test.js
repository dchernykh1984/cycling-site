import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { PARTS, partOf } from '../page/dragons.js';

test('a dragon plays the leader, the sleeper or a flyer by what it does, a hatchling the baby, any other animal its own figure', () => {
  assert.equal(partOf('dragon', 'fly', true), 'leader');
  assert.equal(partOf('dragon', 'sleep', false), 'sleeper');
  assert.equal(partOf('dragon', 'fly', false), 'flyer');
  assert.equal(partOf('babydragon', 'walk', false), 'baby');
  assert.equal(partOf('babydragon', 'stand', false), 'baby');
  assert.equal(partOf('bird', 'fly', false), null);
});

test('every part plays a model the creatures pack is built with', () => {
  const builder = readFileSync(new URL('../../scripts/virtual_ride/creatures_pack.py', import.meta.url), 'utf8');
  const models = new Set([...builder.matchAll(/^ {4}"([a-z-]+)": \("/gm)].map(m => `${m[1]}.glb`));
  assert.ok(models.size >= 4, [...models].join());
  for (const [part, choices] of Object.entries(PARTS)) for (const spec of choices) assert.ok(models.has(spec.file), `${part}: ${spec.file}`);
});
