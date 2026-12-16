// A ride's snapshots saved by the app into a folder the member chooses (the maintainer, 2026-12-16)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { SHOTS_MAX, numbered, shotsToSave } from '../lib/shots.js';

const jpeg = (n = 16) => Uint8Array.from({ length: n }, (_, i) => [0xFF, 0xD8, 0xFF, 0xE0][i] ?? i);

test('a ride\'s snapshots are taken as they come, JPEGs under the page\'s own names', () => {
  const saved = shotsToSave([{ name: 'virtual-ride-sokol-20261216-1430-01.jpg', bytes: jpeg() }, { name: 'virtual-ride-dragon-volcano-20261216-1430-02.jpg', bytes: jpeg(40) }]);
  assert.deepEqual(saved.map(s => [s.name, s.bytes.length]), [['virtual-ride-sokol-20261216-1430-01.jpg', 16], ['virtual-ride-dragon-volcano-20261216-1430-02.jpg', 40]]);
  assert.ok(Buffer.isBuffer(saved[0].bytes));
});

test('anything else the page could send is refused whole', () => {
  const good = { name: 'virtual-ride-sokol-20261216-1430-01.jpg', bytes: jpeg() };
  for (const bad of [
    null, [], 'x', [null], [{}],
    [{ ...good, name: '../../.ssh/authorized_keys' }], [{ ...good, name: 'virtual-ride-sokol/../x.jpg' }], [{ ...good, name: 'virtual-ride-sokol.exe' }],
    [{ ...good, name: 'Virtual-Ride-Sokol.jpg' }], [{ ...good, bytes: 'not bytes' }], [{ ...good, bytes: Uint8Array.from([0x89, 0x50, 0x4E, 0x47, 0, 0]) }],
    Array.from({ length: SHOTS_MAX + 1 }, () => good), [good, { ...good, name: 'a.jpg' }],
  ]) assert.equal(shotsToSave(bad), null, JSON.stringify(bad)?.slice(0, 80));
});

test('a name the folder has already is not written over: the next tries are numbered', () => {
  assert.deepEqual([1, 2, 3].map(k => numbered('virtual-ride-sokol-20261216-1430-01.jpg', k)),
    ['virtual-ride-sokol-20261216-1430-01.jpg', 'virtual-ride-sokol-20261216-1430-01-2.jpg', 'virtual-ride-sokol-20261216-1430-01-3.jpg']);
});
