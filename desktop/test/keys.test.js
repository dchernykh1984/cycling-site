import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { DEMO_KEYS, KEYS, LOCK_KEY, SAID } from '../page/keys.js';

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');
const page = read('../../trainer/static/trainer/virtual-ride.html');
const events = read('../../trainer/static/trainer/virtual-ride/js/events.js');
const headlight = read('../page/headlight.js');
// how each key is heard: the page's handler, the headlight's
const heard = {
  V: "e.key === 'v'", P: "e.key === 'p'", Space: "e.key === ' '", '[': "e.code === 'BracketLeft'", ']': "e.code === 'BracketRight'",
  '-': "e.code === 'Minus'", '+': "e.code === 'Equal'",
};

// what each control's key does there: its own button pressed, or the same thing done
const does = {
  '#btnView': "$('#btnView').click()", '#btnPhoto': 'snapshot()', '#btnPause': "$('#btnPause').click()",
  '#gDown': "$('#gDown').click()", '#gUp': "$('#gUp').click()", '#lockDown': 'PowerLock.step(-1)', '#lockUp': 'PowerLock.step(1)',
};
// the page's handler cut at each `if`: a key and what it does stand in one piece -- [ and ] swapped fail
const pieces = events.slice(events.indexOf("window.addEventListener('keydown'")).split(/\bif \(/);
const works = (key, action) => pieces.some(piece => piece.includes(key) && piece.includes(action));

test('every key written on a control is the one that works it (2026-12-18)', () => {
  KEYS.forEach(([selector, key]) => {
    assert.ok(page.includes(`id="${selector.slice(1)}"`), selector);
    if (key === 'L') assert.ok(headlight.includes("e.key !== 'l'"), 'L, the headlight');
    else assert.ok(works(heard[key], does[selector]), `${key} on ${selector}`);
  });
  assert.ok(works(heard.Space, "$('#btnResume').click()"), 'Space, the pause window shut');
  SAID.forEach(([selector]) => assert.ok(page.includes(`id="${selector.slice(1)}"`), selector));
  assert.ok(events.includes(`e.code === 'Key${LOCK_KEY}'`), 'the lock');
  // by their place: a Russian or a Kazakh layout types other letters on W and S
  DEMO_KEYS.split('/').forEach(k => assert.ok(events.includes(`e.code === 'Key${k}'`), k));
});

test('the app starts the hints', () => {
  const app = read('../page/app.js');
  assert.ok(app.includes("import { startKeys } from './keys.js';") && /^startKeys\(\);/m.test(app));
});
