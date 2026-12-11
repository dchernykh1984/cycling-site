import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';

import { Prefs, systemLanguage } from '../lib/prefs.js';

test('the system\'s language when the page has it, else English', () => {
  assert.equal(systemLanguage(['kk-KZ', 'ru-RU']), 'kk');
  assert.equal(systemLanguage(['de-DE', 'ru']), 'ru');
  assert.equal(systemLanguage(['de-DE', 'fr']), 'en');
  assert.equal(systemLanguage([]), 'en');
});

test('a choice is kept for its owner across starts, and a broken file is a fresh start', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'prefs-'));
  new Prefs(folder).set('guest', 'lang', 'kk');
  assert.equal(new Prefs(folder).get('guest', 'lang'), 'kk');
  assert.equal(new Prefs(folder).get('account-7', 'lang'), undefined);
  writeFileSync(path.join(folder, 'prefs.json'), '{ not json');
  assert.equal(new Prefs(folder).get('guest', 'lang'), undefined);
});
