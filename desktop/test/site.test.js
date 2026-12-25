import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';

import { Accounts, GUEST } from '../lib/accounts.js';
import { Copies } from '../lib/copies.js';
import { siteCaller } from '../lib/site.js';

const SITE = 'https://site.example', ME = '/api/v1/virtual-ride/me', RIDES = '/api/v1/virtual-ride/rides';
const vault = { available: () => true, encrypt: text => Buffer.from([...Buffer.from(text)].reverse()), decrypt: buf => Buffer.from([...buf].reverse()).toString() };
const answer = (status, data) => ({ status, text: async () => (data === undefined ? '' : JSON.stringify(data)) });

// the app with two members signed in, Anna (7) and Boris (8), the site answering as `site` says
function app(site) {
  const folder = mkdtempSync(path.join(tmpdir(), 'site-')), accounts = new Accounts(folder, vault, SITE), copies = new Copies(folder, SITE);
  accounts.add({ id: 7, name: 'Anna', token: 'anna-token', tokenId: 1 });
  accounts.add({ id: 8, name: 'Boris', token: 'boris-token', tokenId: 2 });
  const sent = [], refused = [];
  const fetch = async (url, options) => { sent.push({ url, ...options }); return site(url, options); };
  return { accounts, copies, sent, refused, call: siteCaller({ site: SITE, fetch, accounts: () => accounts, copies: () => copies, refused: owner => refused.push(owner) }) };
}

test('a call rides as the account of the window that made it, whoever is current, and a guest\'s carries no token', async () => {
  const { call, sent } = app(() => answer(200, {}));
  // Boris is current: Anna's window still sends as Anna
  await call({ path: ME, owner: 7 });
  await call({ method: 'POST', path: RIDES, body: { client_id: 'ride-0001-aaaa' }, owner: 8 });
  await call({ path: ME, owner: GUEST });
  assert.deepEqual(sent.map(s => s.headers.Authorization), ['Bearer anna-token', 'Bearer boris-token', undefined]);
  // and leaves no answer in the browser's cache, whose files no sign-out and no basket deletes
  assert.deepEqual(sent.map(s => [s.url, s.method, s.redirect, s.credentials, s.cache]), [
    [SITE + ME, 'GET', 'error', 'omit', 'no-store'], [SITE + RIDES, 'POST', 'error', 'omit', 'no-store'], [SITE + ME, 'GET', 'error', 'omit', 'no-store'],
  ]);
});

test('a member whose token the system no longer opens is asked to sign in again, their call never sent as a guest\'s', async () => {
  const { call, sent, refused, accounts } = app(() => answer(200, {}));
  accounts.vault = { ...vault, decrypt: () => { throw new Error('locked'); } };
  assert.deepEqual(await call({ path: ME, owner: 7 }), { status: 401, data: { detail: 'Sign in again' } });
  assert.deepEqual([sent.length, refused], [0, [7]]);
});

test('a token the site refuses asks its member to sign in again, and leaves the others alone', async () => {
  const { call, refused } = app((url, options) => (options.headers.Authorization === 'Bearer anna-token' ? answer(401, { detail: 'Unauthorized' }) : answer(200, {})));
  assert.equal((await call({ path: ME, owner: 7 })).status, 401);
  assert.equal((await call({ path: ME, owner: 8 })).status, 200);
  assert.equal((await call({ path: ME, owner: GUEST })).status, 200);
  assert.deepEqual(refused, [7]);
});

test('only the virtual ride\'s API is called: another path or method goes nowhere', async () => {
  const { call, sent } = app(() => answer(200, {}));
  assert.equal((await call({ path: '/api/v1/accounts/', owner: 7 })).status, 400);
  assert.equal((await call({ method: 'TRACE', path: ME, owner: 7 })).status, 400);
  assert.equal(sent.length, 0);
});

test('offline, a member\'s reads answer from their own last copy, marked as one; a write and a guest get no answer', async () => {
  let online = true;
  const { call } = app(() => { if (!online) throw new Error('offline'); return answer(200, { name: 'Anna' }); });
  await call({ path: ME, owner: 7 });
  online = false;
  assert.deepEqual(await call({ path: ME, owner: 7 }), { status: 200, data: { name: 'Anna' }, copy: true });
  assert.deepEqual(await call({ path: ME, owner: 8 }), { status: 0, error: 'network' }); // Boris has no copy, and never gets Anna's
  assert.deepEqual(await call({ path: ME, owner: GUEST }), { status: 0, error: 'network' });
  assert.deepEqual(await call({ method: 'POST', path: RIDES, body: {}, owner: 7 }), { status: 0, error: 'network' });
});

test('a site deployed or too busy answers a member\'s reads from their copy as offline, and its writes as it said', async () => {
  // a deploy answers 502 or 503 for a minute (issue #730): the app opened then took its member for none
  let status = 200;
  const { call } = app(() => answer(status, status === 200 ? { name: 'Anna' } : undefined));
  await call({ path: ME, owner: 7 });
  for (status of [502, 503, 429]) {
    assert.deepEqual(await call({ path: ME, owner: 7 }), { status: 200, data: { name: 'Anna' }, copy: true }, String(status));
    assert.deepEqual(await call({ path: ME, owner: 8 }), { status, data: null }); // Boris has no copy
    assert.deepEqual(await call({ method: 'POST', path: RIDES, body: {}, owner: 7 }), { status, data: null });
  }
  status = 404;
  assert.deepEqual(await call({ path: ME, owner: 7 }), { status: 404, data: null }); // the site's own word stands
});

test('an answer cut off half way is no answer, and a member\'s copy stays as it was', async () => {
  let text = JSON.stringify({ name: 'Anna' });
  const { call } = app(() => ({ status: 200, ok: true, text: async () => text }));
  await call({ path: ME, owner: 7 });
  text = text.slice(0, 5);
  for (const _again of [1, 2]) assert.deepEqual(await call({ path: ME, owner: 7 }), { status: 200, data: { name: 'Anna' }, copy: true });
  assert.deepEqual(await call({ path: ME, owner: 8 }), { status: 0, error: 'network' }); // asked again, not taken for nobody
  assert.deepEqual(await call({ method: 'POST', path: RIDES, body: {}, owner: 7 }), { status: 0, error: 'network' });
});

test('a call that outlasts its time is given up and says so', async () => {
  const { call } = app((url, options) => new Promise((_done, fail) => options.signal.addEventListener('abort', () => fail(Object.assign(new Error('aborted'), { name: 'AbortError' })))));
  assert.deepEqual(await call({ path: ME, owner: GUEST, timeoutMs: 20 }), { status: 0, error: 'timeout' });
});
