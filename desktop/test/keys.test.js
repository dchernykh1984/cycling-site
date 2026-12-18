import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { DEMO_KEYS, KEYS, LOCK_KEY } from '../page/keys.js';

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');
const page = read('../../trainer/static/trainer/virtual-ride.html');
const events = read('../../trainer/static/trainer/virtual-ride/js/events.js');
const headlight = read('../page/headlight.js');
// how each key is heard: the page's handler, the headlight's
const heard = {
  V: "e.key === 'v'", P: "e.key === 'p'", Space: "e.key === ' '", '[': "e.code === 'BracketLeft'", ']': "e.code === 'BracketRight'",
  '-': "e.code === 'Minus'", '+': "e.code === 'Equal'",
};

test('every key written on a control is the one that works it (2026-12-18)', () => {
  KEYS.forEach(([selector, key]) => {
    assert.ok(page.includes(`id="${selector.slice(1)}"`), selector);
    if (key === 'L') assert.ok(headlight.includes("e.key !== 'l'"), 'L, the headlight');
    else assert.ok(events.includes(heard[key]), key);
  });
  assert.ok(events.includes(`e.code === 'Key${LOCK_KEY}'`), 'the lock');
  // by their place: a Russian or a Kazakh layout types other letters on W and S
  DEMO_KEYS.split('/').forEach(k => assert.ok(events.includes(`e.code === 'Key${k}'`), k));
});
