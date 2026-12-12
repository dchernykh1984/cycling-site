import assert from 'node:assert/strict';
import { test } from 'node:test';

import { bump } from '../scripts/next-version.mjs';

test('a feature moves the minor, a breaking change the major, anything else the patch', () => {
  assert.equal(bump('1.4.2', ['fix(desktop): a', 'feat(trainer): b']), '1.5.0');
  assert.equal(bump('1.4.2', ['feat(desktop)!: c']), '2.0.0');
  assert.equal(bump('1.4.2', ['refactor(trainer): d', 'chore: e', 'build(desktop): f']), '1.4.3');
  assert.equal(bump('1.4.2', []), '1.4.3');
});
