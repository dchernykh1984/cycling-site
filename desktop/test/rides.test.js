import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';

import { Rides } from '../lib/rides.js';

const ride = id => ({ client_id: id, route: 'center', duration_s: 900, distance_m: 7000 });
const fresh = () => new Rides(mkdtempSync(path.join(tmpdir(), 'rides-')));

test('a ride is kept before it is sent, and gone once the site has it -- a new one or the same id', () => {
  const rides = fresh();
  rides.keep(7, ride('ride-0001-aaaa')); rides.keep(7, ride('ride-0002-bbbb'));
  assert.equal(rides.waiting(7).length, 2);
  assert.equal(rides.settle(7, 'ride-0001-aaaa', { status: 201, data: {} }), 'sent');
  assert.equal(rides.settle(7, 'ride-0002-bbbb', { status: 200, data: { ride: { client_id: 'ride-0002-bbbb' } } }), 'sent');
  assert.deepEqual(rides.waiting(7), []);
});

test('a ride sent twice at once is told sent by the answer that finds its file already gone', () => {
  const rides = fresh();
  rides.keep(7, ride('ride-0005-eeee'));
  assert.equal(rides.settle(7, 'ride-0005-eeee', { status: 201, data: {} }), 'sent');
  assert.equal(rides.settle(7, 'ride-0005-eeee', { status: 200, data: { ride: { client_id: 'ride-0005-eeee' } } }), 'sent');
  assert.equal(rides.settle(7, 'ride-0005-eeee', { status: 0 }), 'gone');
});

test('offline, or the site busy, it waits; refused, it is kept aside with the site\'s reason', () => {
  const rides = fresh();
  rides.keep(7, ride('ride-0003-cccc')); rides.keep(7, ride('ride-0004-dddd'));
  assert.equal(rides.settle(7, 'ride-0003-cccc', { status: 0 }), 'kept');
  assert.equal(rides.settle(7, 'ride-0003-cccc', { status: 503 }), 'kept');
  assert.equal(rides.settle(7, 'ride-0003-cccc', { status: 401 }), 'kept'); // a token revoked: a new sign-in sends it
  assert.equal(rides.settle(7, 'ride-0004-dddd', { status: 422, data: { detail: 'Too fast' } }), 'refused');
  assert.deepEqual(rides.waiting(7).map(r => r.client_id), ['ride-0003-cccc']);
  assert.deepEqual(rides.refused(7).map(r => [r.client_id, r.refused]), [['ride-0004-dddd', 'Too fast']]);
});

test('a guest\'s rides go to the member who chose to send them, and an id must be the app\'s own', () => {
  const rides = fresh();
  rides.keep('guest', ride('ride-0005-eeee'));
  assert.equal(rides.handOver('guest', 9), 1);
  assert.deepEqual([rides.waiting('guest'), rides.waiting(9).map(r => r.client_id)], [[], ['ride-0005-eeee']]);
  assert.throws(() => rides.keep(9, ride('../../escape')));
});

test('sending stops at the first ride that finds no network, the rest waiting with it', async () => {
  const rides = fresh(), tried = [];
  ['ride-0006-ffff', 'ride-0007-gggg', 'ride-0008-hhhh'].forEach(id => rides.keep(7, ride(id)));
  const done = await rides.sendAll(7, async body => { tried.push(body.client_id); return tried.length === 1 ? { status: 201 } : { status: 0 }; });
  assert.deepEqual(done, { sent: 1, refused: 0, kept: 1 });
  assert.deepEqual(tried, ['ride-0006-ffff', 'ride-0007-gggg']);
  assert.deepEqual(rides.waiting(7).map(r => r.client_id), ['ride-0007-gggg', 'ride-0008-hhhh']);
});

test('a ride file that does not read is put aside, and the others are still sent', async () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'rides-'));
  const rides = new Rides(folder);
  rides.keep(7, { client_id: 'aaaaaaaa-1', route: 'center' });
  rides.keep(7, { client_id: 'cccccccc-3', route: 'center' });
  writeFileSync(path.join(rides.folder(7), 'bbbbbbbb-2.json'), '{"client_id": "bbbb');
  const sent = [];
  const done = await rides.sendAll(7, async body => { sent.push(body.client_id); return { status: 201, data: {} }; });
  assert.deepEqual([sent, done.sent], [['aaaaaaaa-1', 'cccccccc-3'], 2]);
  assert.ok(existsSync(path.join(rides.folder(7), 'broken', 'bbbbbbbb-2.json')));
  assert.deepEqual(rides.waiting(7), []);
});

test('an owner\'s rides forgotten whole, refused ones too, others\' kept', () => {
  const rides = new Rides(mkdtempSync(path.join(tmpdir(), 'rides-')));
  rides.keep(7, { client_id: 'aaaaaaaa-1', route: 'center' });
  rides.keep(7, { client_id: 'bbbbbbbb-2', route: 'center' });
  rides.settle(7, 'bbbbbbbb-2', { status: 422, data: { detail: 'no' } });
  rides.keep(8, { client_id: 'cccccccc-3', route: 'center' });
  rides.forget(7);
  assert.deepEqual([rides.waiting(7), rides.refused(7), rides.waiting(8).length], [[], [], 1]);
});

test('a token the site refuses holds the rest of the rides, all kept', async () => {
  const rides = new Rides(mkdtempSync(path.join(tmpdir(), 'rides-')));
  rides.keep(7, { client_id: 'aaaaaaaa-1', route: 'center' });
  rides.keep(7, { client_id: 'bbbbbbbb-2', route: 'center' });
  let calls = 0;
  const done = await rides.sendAll(7, async () => { calls++; return { status: 401, data: { detail: 'Unauthorized' } }; });
  assert.deepEqual([calls, done.kept, rides.waiting(7).length], [1, 1, 2]);
});

test('a ride being sent elsewhere at the moment is left to that upload', async () => {
  const rides = new Rides(mkdtempSync(path.join(tmpdir(), 'rides-')));
  rides.keep(7, { client_id: 'aaaaaaaa-1', route: 'center' });
  rides.keep(7, { client_id: 'bbbbbbbb-2', route: 'center' });
  const sent = [];
  await rides.sendAll(7, async body => { sent.push(body.client_id); return { status: 201, data: {} }; }, id => id === 'aaaaaaaa-1');
  assert.deepEqual([sent, rides.waiting(7).map(b => b.client_id)], [['bbbbbbbb-2'], ['aaaaaaaa-1']]);
});

test('a refused ride is tried again a day later, seven times at most, and never sends what the app keeps beside it', async () => {
  const rides = new Rides(mkdtempSync(path.join(tmpdir(), 'rides-')));
  rides.keep(7, { client_id: 'aaaaaaaa-1', route: 'center' });
  rides.settle(7, 'aaaaaaaa-1', { status: 422, data: { detail: 'Unknown route' } });
  assert.equal(rides.retryRefused(7), 0); // not a day yet
  const day = Date.now() + 25 * 3600 * 1000;
  assert.equal(rides.retryRefused(7, day), 1);
  const sent = [];
  await rides.sendAll(7, async body => { sent.push(body); return { status: 201, data: {} }; });
  assert.deepEqual(sent, [{ client_id: 'aaaaaaaa-1', route: 'center' }]);
  rides.keep(7, { client_id: 'bbbbbbbb-2', route: 'center', tries: 6 });
  rides.settle(7, 'bbbbbbbb-2', { status: 422, data: { detail: 'still no' } });
  assert.deepEqual([rides.retryRefused(7, day), rides.refused(7)[0].tries], [0, 7]);
});

test('a member\'s rides are kept for the site they ride on: the same id on a local site sees none of them', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'rides-'));
  new Rides(folder, 'https://universalbicycle.team').keep(5, ride('ride-0006-ffff'));
  assert.deepEqual(new Rides(folder, 'http://127.0.0.1:8000').waiting(5), []);
  assert.equal(new Rides(folder, 'https://universalbicycle.team').waiting(5).length, 1);
});
