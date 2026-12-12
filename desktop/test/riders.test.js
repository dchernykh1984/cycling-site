import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';

import { crankAt, paints, turnOf } from '../page/riders.js';

test('the models the riders are drawn from are carried by the app', () => {
  for (const file of ['bike', 'rider_m', 'rider_f']) assert.ok(existsSync(new URL(`../page/models/${file}.glb`, import.meta.url)), file);
});

test('the page\'s turn of the cranks is the figure\'s: a share of one turn, the same a whole turn on and for a turn back', () => {
  assert.equal(turnOf(0), 0);
  assert.ok(Math.abs(turnOf(Math.PI) - 0.5) < 1e-12);
  assert.ok(Math.abs(turnOf(Math.PI * 5) - 0.5) < 1e-9);
  assert.ok(Math.abs(turnOf(-Math.PI / 2) - 0.75) < 1e-12);
  // the model's cranks stand with the right pedal forward: at the page's 0, the right foot at the top, a quarter back
  assert.equal(crankAt(Math.PI / 2), 0);
  assert.equal(crankAt(0), -Math.PI / 2);
});

test('a rider\'s colours dress the model as they dress the page\'s figure', () => {
  const plain = paints({ a: 0xff6600, bike: 0x111111, skin: 0xe0b090, helmet: 0xffffff, shoe: 0xeeeeee });
  assert.equal(plain.jersey, 'jerseyTex'); // the page's own picture, whatever the kit
  assert.equal(plain.sleeve, 0xff6600); // a plain sleeve in the jersey's colour
  assert.equal(plain.forearm, 0xe0b090); // short sleeves: the forearm bare
  assert.equal(plain.shin, 0xe0b090); // no socks: the shin bare
  assert.equal(plain.thigh, 0x16191d); // plain shorts
  assert.equal(plain.frame, 0x111111);
  const kit = paints({ a: 0x0000ff, sleeve: 0x00ff00, sleeveTex: true, longSleeve: true, sock: 0xffffff, legBand: 0xff0000, bib: 0x222222, skin: 0xe0b090, rim: 0x333333, hairC: 0x101010 });
  assert.equal(kit.sleeve, 'sleeveTex');
  assert.equal(kit.forearm, 0x00ff00); // a long sleeve down to the glove
  assert.equal(kit.shin, 'shinTex');
  assert.equal(kit.thigh, 'legTex');
  assert.equal(kit.rim, 0x333333); // the rims in the kit's colour, the spokes and cranks metal
  assert.equal(kit.metal, 0xb9bec4);
  assert.equal(kit.hair, 0x101010);
});
