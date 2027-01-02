import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { DEMO_KEYS, KEYS, LOCK_KEY, SAID } from '../../trainer/static/trainer/virtual-ride/js/keys.js';

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');
const page = read('../../trainer/static/trainer/virtual-ride.html');
const events = read('../../trainer/static/trainer/virtual-ride/js/events.js');
const headlight = read('../page/headlight.js');
// how each key is heard: the page's handler (its letter, or its place on another alphabet's layout), the headlight's
const heard = {
  V: "k === 'v'", U: "k === 'u'", P: "k === 'p'", Space: "e.key === ' '", '[': "k === '['", ']': "k === ']'",
  '-': "e.code === 'Minus'", '+': "e.code === 'Equal'", ArrowLeft: "e.key === 'ArrowLeft'",
  ArrowRight: "e.key === 'ArrowRight'",
};
// what each control's key does there: its own button pressed, or the same thing done
const does = {
  '#btnView': "$('#btnView').click()", '#btnTurn': 'askTurn()', '#btnPhoto': 'snapshot()', '#btnPause': "$('#btnPause').click()",
  '#gDown': "$('#gDown').click()", '#gUp': "$('#gUp').click()", '#lockDown': 'PowerLock.step(-1)', '#lockUp': 'PowerLock.step(1)',
  '#stepBack': 'planStepBy(-1)', '#stepNext': 'planStepBy(1)',
};
// the page's keydown handler, to its end, cut at each `if`: a key and what it does stand in one piece -- [ and ]
// swapped, W and S swapped fail
const from = events.indexOf("window.addEventListener('keydown'"), handler = events.slice(from, events.indexOf('\n});', from));
const pieces = handler.split(/\bif \(/);
const works = (key, action) => pieces.some(piece => piece.includes(key) && piece.includes(action));

test('every key written on a control is the one that works it (2026-12-18)', () => {
  KEYS.forEach(([selector, key, written]) => {
    // a key written as a sign: the arrows as arrows
    if (written) assert.ok({ ArrowLeft: '\u2190', ArrowRight: '\u2192' }[key] === written, `${written} for ${key}`);
    assert.ok(page.includes(`id="${selector.slice(1)}"`), selector);
    if (key === 'L') assert.ok(headlight.includes("e.key !== 'l'"), 'L, the headlight');
    else assert.ok(works(heard[key], does[selector]), `${key} on ${selector}`);
  });
  assert.ok(works(heard.Space, "$('#btnResume').click()"), 'Space, the pause window shut');
  SAID.forEach(([selector]) => assert.ok(page.includes(`id="${selector.slice(1)}"`), selector));
  assert.ok(works(`e.code === 'Key${LOCK_KEY}'`, 'PowerLock.toggle()'), 'the lock');
  const [up, down] = DEMO_KEYS.toLowerCase().split('/');
  assert.ok(works(`k === '${up}'`, "setDemo(+$('#demoP').value + 10)"), up);
  assert.ok(works(`k === '${down}'`, "setDemo(+$('#demoP').value - 10)"), down);
});

test('a written letter is found by its place where a layout types another alphabet there', () => {
  // KEY_PLACES in the page's handler: each letter written on a control, and the brackets
  const places = events.slice(events.indexOf('const KEY_PLACES'), events.indexOf('\n', events.indexOf('const KEY_PLACES')));
  [...KEYS.map(([, key]) => key).filter(key => /^[A-Z]$/.test(key) && key !== 'L'), ...DEMO_KEYS.split('/')]
    .forEach(key => assert.ok(places.includes(`Key${key}: '${key.toLowerCase()}'`), key));
  assert.ok(places.includes("BracketLeft: '['") && places.includes("BracketRight: ']'"));
});

test('the page names the hints as a module after its scripts and nothing else starts them (2026-12-19)', () => {
  const boot = read('../../trainer/static/trainer/virtual-ride/js/boot.js'), app = read('../page/app.js');
  const keys = read('../../trainer/static/trainer/virtual-ride/js/keys.js');
  const tag = page.indexOf('<script type="module" src="virtual-ride/js/keys.js"></script>');
  assert.ok(tag > page.lastIndexOf('<script defer src='), 'after the page\'s own scripts');
  assert.ok(/^if \(typeof document !== 'undefined'\) startKeys\(\);$/m.test(keys));
  [boot, app].forEach(code => assert.ok(!code.includes('keys.js') && !code.includes('startKeys')));
});
