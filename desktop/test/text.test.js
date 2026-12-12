import assert from 'node:assert/strict';
import { test } from 'node:test';

import { LANGUAGE_NAMES, TEXT } from '../text.js';

// every language of the app's own words says everything the others say, with the same placeholders
test('the app\'s words are there in every language, their placeholders the same', () => {
  const keys = o => Object.entries(o).flatMap(([k, v]) => (typeof v === 'object' ? keys(v).map(x => k + '.' + x) : [k])).sort();
  const marks = (o, path) => path.split('.').reduce((x, k) => x[k], o).match(/\{[a-z]+\}/g)?.sort() || [];
  assert.deepEqual(Object.keys(TEXT).sort(), Object.keys(LANGUAGE_NAMES).sort());
  for (const lang of Object.keys(TEXT)) {
    assert.deepEqual(keys(TEXT[lang]), keys(TEXT.en), lang);
    for (const k of keys(TEXT.en)) assert.deepEqual(marks(TEXT[lang], k), marks(TEXT.en, k), `${lang} ${k}`);
  }
});
