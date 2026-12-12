import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { PARTS, partOf, startDragons } from '../page/dragons.js';

test('a dragon plays the leader, the sleeper or a flyer by what it does, a hatchling the baby, any other animal its own figure', () => {
  assert.equal(partOf('dragon', 'fly', true), 'leader');
  assert.equal(partOf('dragon', 'sleep', false), 'sleeper');
  assert.equal(partOf('dragon', 'fly', false), 'flyer');
  assert.equal(partOf('babydragon', 'walk', false), 'baby');
  assert.equal(partOf('babydragon', 'stand', false), 'baby');
  assert.equal(partOf('bird', 'fly', false), null);
});

test('every part plays a model the creatures pack ships', () => {
  const sources = JSON.parse(readFileSync(new URL('../packs/sources.json', import.meta.url), 'utf8'));
  const models = new Set(sources.packs.creatures.files.map(f => f.name));
  for (const [part, choices] of Object.entries(PARTS)) for (const spec of choices) assert.ok(models.has(spec.file), `${part}: ${spec.file}`);
});

test('the creatures pack is asked for on every ride with dragons, kept or not, so an older one is replaced', () => {
  for (const keeps of [false, true]) {
    const asked = [];
    // the page's globals dragons.js reads, as the app's page has them; a kept pack's leader file left out, so nothing loads
    globalThis.quality = () => 'high';
    globalThis.appHooks = { frame: [] };
    globalThis.window = {
      THREE: { MeshBasicMaterial: class {} },
      desktop: { asset: (pack, file) => (keeps && file === PARTS.baby[0].file ? `app://trainer/packs/${pack}/${file}` : null), fetchPacks: ids => asked.push(ids) },
    };
    startDragons();
    globalThis.world = { fair: { animals: [{ g: {}, kind: 'dragon', move: 'fly', leader: true }] } };
    for (const hook of appHooks.frame) hook(0.016);
    assert.deepEqual(asked, [['creatures']], keeps ? 'kept' : 'none kept');
  }
});
