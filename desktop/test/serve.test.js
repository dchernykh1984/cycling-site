import assert from 'node:assert/strict';
import path from 'node:path';
import { test } from 'node:test';

import { fileFor, typeOf } from '../lib/serve.js';

const root = path.resolve('/bundle/trainer');

test('an app address names a file inside the bundle', () => {
  assert.equal(fileFor(root, 'app://trainer/alatau.html?lang=kk'), path.join(root, 'alatau.html'));
  assert.equal(fileFor(root, 'app://trainer/alatau/js/boot.js'), path.join(root, 'alatau', 'js', 'boot.js'));
  assert.equal(fileFor(root, 'app://trainer/alatau/a%20b.js'), path.join(root, 'alatau', 'a b.js'));
});

test('dot segments resolve inside the address, at its root at most', () => {
  for (const address of ['app://trainer/../alatau.html', 'app://trainer/%2e%2e/alatau.html', 'app://trainer/x/%2E%2E/alatau.html'])
    assert.equal(fileFor(root, address), path.join(root, 'alatau.html'), address);
});

test('nothing outside the bundle, in any spelling', () => {
  for (const address of [
    'app://trainer/alatau/..%2f..%2fsecret', 'app://trainer/alatau/%2e%2e%2f%2e%2e%2fsecret', 'app://trainer/alatau%5c..%5c..%5csecret', 'app://trainer/a%00.js',
    'app://trainer/', 'app://other/alatau.html', 'file:///etc/passwd', 'app://trainer/%E0%A4%A', 'not an address',
  ]) assert.equal(fileFor(root, address), null, address);
});

test('a module is served as JavaScript and a page as HTML', () => {
  assert.match(typeOf('/x/boot.js'), /^text\/javascript/);
  assert.match(typeOf('/x/alatau.html'), /^text\/html/);
  assert.equal(typeOf('/x/unknown.bin'), 'application/octet-stream');
});
