import assert from 'node:assert/strict';
import path from 'node:path';
import { test } from 'node:test';

import { fileFor, typeOf } from '../lib/serve.js';

const root = path.resolve('/bundle/trainer');

test('an app address names a file inside the bundle', () => {
  assert.equal(fileFor(root, 'app://trainer/virtual-ride.html?lang=kk'), path.join(root, 'virtual-ride.html'));
  assert.equal(fileFor(root, 'app://trainer/virtual-ride/js/boot.js'), path.join(root, 'virtual-ride', 'js', 'boot.js'));
  assert.equal(fileFor(root, 'app://trainer/virtual-ride/a%20b.js'), path.join(root, 'virtual-ride', 'a b.js'));
});

test('dot segments resolve inside the address, at its root at most', () => {
  for (const address of ['app://trainer/../virtual-ride.html', 'app://trainer/%2e%2e/virtual-ride.html', 'app://trainer/x/%2E%2E/virtual-ride.html'])
    assert.equal(fileFor(root, address), path.join(root, 'virtual-ride.html'), address);
});

test('nothing outside the bundle, in any spelling', () => {
  for (const address of [
    'app://trainer/virtual-ride/..%2f..%2fsecret', 'app://trainer/virtual-ride/%2e%2e%2f%2e%2e%2fsecret', 'app://trainer/virtual-ride%5c..%5c..%5csecret', 'app://trainer/a%00.js',
    'app://trainer/', 'app://other/virtual-ride.html', 'file:///etc/passwd', 'app://trainer/%E0%A4%A', 'not an address',
  ]) assert.equal(fileFor(root, address), null, address);
});

test('a module is served as JavaScript and a page as HTML', () => {
  assert.match(typeOf('/x/boot.js'), /^text\/javascript/);
  assert.match(typeOf('/x/virtual-ride.html'), /^text\/html/);
  assert.equal(typeOf('/x/unknown.bin'), 'application/octet-stream');
});
