import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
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
  copies.forget(7);
  assert.equal(copies.get(7, '/api/v1/virtual-ride/me'), null);
});
