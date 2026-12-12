import assert from 'node:assert/strict';
import { test } from 'node:test';

import { reconcile } from '../lib/language.js';
import { LANGUAGES as languages } from '../lib/prefs.js';

test('the app takes the account\'s language, and one chosen in the app goes to the account first', () => {
  // the account's, changed on the site since: the app follows
  assert.deepEqual(reconcile({ kept: 'en', account: 'kk', languages }), { adopt: 'kk' });
  assert.deepEqual(reconcile({ kept: 'kk', account: 'kk', languages }), {});
  // an account that follows its pages' language, or a site that does not say: the app keeps its own
  assert.deepEqual(reconcile({ kept: 'en', account: '', languages }), {});
  assert.deepEqual(reconcile({ kept: 'en', account: undefined, languages }), {});
  assert.deepEqual(reconcile({ kept: 'en', account: 'de', languages }), {});
  // chosen in the app while the site could not be told: sent, never overwritten by the account's older one
  assert.deepEqual(reconcile({ kept: 'ru', toSend: 'ru', account: 'kk', languages }), { send: 'ru' });
  assert.deepEqual(reconcile({ kept: 'ru', toSend: 'ru', account: 'ru', languages }), { sent: true });
});
