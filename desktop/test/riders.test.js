import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { BACK_BONES, BIKE_PARTS, crankAt, paints, turnOf } from '../page/riders.js';

// a model's own list of what it holds: the JSON at the head of its file
const holds = file => {
  const data = readFileSync(new URL(`../page/models/${file}.glb`, import.meta.url)), long = data.readUInt32LE(12);
  return JSON.parse(data.subarray(20, 20 + long).toString('utf8'));
};

test('the models the app carries hold what the code asks of them by name: the parts that turn, the bones, the kit\'s materials, a turn of the cranks', () => {
  const dressed = Object.keys(paints({ a: 1, bike: 2, skin: 3, helmet: 4, shoe: 5 }));
  const bike = holds('bike'), names = new Set(bike.nodes.map(n => n.name));
  for (const part of [BIKE_PARTS.crank, ...BIKE_PARTS.pedals, ...BIKE_PARTS.wheels]) assert.ok(names.has(part), `the bike's ${part}`);
  for (const m of bike.materials) assert.ok(dressed.includes(m.name), `the bike's material ${m.name} has a colour`);
  for (const file of ['rider_m', 'rider_f']) {
    const rider = holds(file), bones = rider.nodes.map(n => (n.name || '').replace(/_\d+$/, ''));
    for (const bone of BACK_BONES) assert.ok(bones.includes(bone), `${file}'s ${bone}`);
    assert.equal(rider.animations.length, 1, `${file}: its one turn of the cranks`);
    assert.equal(rider.skins.length, 1);
    for (const m of rider.materials) assert.ok(dressed.includes(m.name), `${file}'s material ${m.name} has a colour`);
    // the kit's pictures have their places on the figure
    for (const part of ['jersey', 'sleeve', 'thigh', 'shin']) assert.ok(rider.materials.some(m => m.name === part), `${file}'s ${part}`);
  }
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
