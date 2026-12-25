import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';

import { Copies } from '../lib/copies.js';

test('an account\'s last answers are kept for offline -- the reads the page rides with, and nothing else', () => {
  const copies = new Copies(mkdtempSync(path.join(tmpdir(), 'copies-')));
  copies.set(7, '/api/v1/virtual-ride/me', { user_id: 7 });
  copies.set(7, '/api/v1/virtual-ride/rides?limit=30', [{ id: 1 }]);
  copies.set(7, '/api/v1/virtual-ride/groups', [{ id: 2 }]); // a ride together is never offline
  assert.deepEqual(copies.get(7, '/api/v1/virtual-ride/me'), { user_id: 7 });
  assert.deepEqual(copies.get(7, '/api/v1/virtual-ride/rides?limit=30'), [{ id: 1 }]);
  assert.equal(copies.get(7, '/api/v1/virtual-ride/groups'), null);
  assert.equal(copies.get(8, '/api/v1/virtual-ride/me'), null);
  writeFileSync(copies.file(7) + '.tmp', '{ cut sh'); // a write cut short
  copies.forget(7);
  assert.deepEqual([copies.file(7), copies.file(7) + '.tmp'].map(existsSync), [false, false]);
  assert.equal(copies.get(7, '/api/v1/virtual-ride/me'), null);
});

test('Training\'s reads are kept too, so a workout listed rides offline -- a workout\'s one copy by its id', () => {
  const copies = new Copies(mkdtempSync(path.join(tmpdir(), 'copies-')));
  copies.set(7, '/api/v1/virtual-ride/training/workouts', [{ id: 3, steps: [{ min: 5, w: 150 }] }]);
  copies.set(7, '/api/v1/virtual-ride/training/ready', [{ id: 1 }]);
  copies.set(7, '/api/v1/virtual-ride/training/ftp', { ftp_w: 250 });
  copies.set(7, '/api/v1/virtual-ride/training/workouts/3', { id: 3 }); // one workout's own read is not kept
  assert.deepEqual(copies.get(7, '/api/v1/virtual-ride/training/workouts'), [{ id: 3, steps: [{ min: 5, w: 150 }] }]);
  assert.deepEqual(copies.get(7, '/api/v1/virtual-ride/training/ready'), [{ id: 1 }]);
  assert.deepEqual(copies.get(7, '/api/v1/virtual-ride/training/ftp'), { ftp_w: 250 });
  assert.equal(copies.get(7, '/api/v1/virtual-ride/training/workouts/3'), null);
});
