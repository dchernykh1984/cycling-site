import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';

import { ADD, Accounts, GUEST, partitionOf, startRows } from '../lib/accounts.js';
import { APP_SCHEME, callbackOf, pkce, signIn } from '../lib/signin.js';

const vault = { available: () => true, encrypt: text => Buffer.from([...Buffer.from(text)].reverse()), decrypt: buf => Buffer.from([...buf].reverse()).toString() };

test('a member\'s token is kept encrypted, never as it is, and Guest is there from the start', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
  const accounts = new Accounts(folder, vault);
  assert.equal(accounts.current, GUEST);
  accounts.add({ id: 7, name: 'Anna', token: 'secret-token-value', tokenId: 3 });
  assert.equal(accounts.current, 7);
  assert.doesNotMatch(readFileSync(path.join(folder, 'accounts.json'), 'utf8'), /secret-token-value/);
  const again = new Accounts(folder, vault);
  assert.equal(again.token(7), 'secret-token-value');
  assert.equal(again.installation, accounts.installation);
  again.leave(7);
  assert.deepEqual([again.current, again.list()], [GUEST, []]);
  assert.deepEqual([partitionOf(GUEST), partitionOf(7)], ['persist:guest', 'persist:account-7']);
});

test('a token signed out offline waits encrypted to be revoked, and leaves once the site has it', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
  const accounts = new Accounts(folder, vault);
  accounts.add({ id: 7, name: 'Anna', token: 'secret-token-value', tokenId: 3 });
  accounts.leave(7);
  assert.deepEqual(accounts.list(), []);
  assert.doesNotMatch(readFileSync(path.join(folder, 'accounts.json'), 'utf8'), /secret-token-value/);
  const again = new Accounts(folder, vault);
  assert.deepEqual(again.revocations(), [{ tokenId: 3, token: 'secret-token-value' }]);
  again.revoked(3);
  assert.deepEqual(new Accounts(folder, vault).revocations(), []);
});

test('a token kept for this run alone, signed out offline, waits in memory to be revoked and never on disk', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
  const accounts = new Accounts(folder, vault);
  accounts.add({ id: 7, name: 'Anna', token: 'run-only-token', tokenId: 3 }, { remember: false });
  accounts.leave(7);
  assert.deepEqual(accounts.revocations(), [{ tokenId: 3, token: 'run-only-token' }]);
  assert.doesNotMatch(readFileSync(path.join(folder, 'accounts.json'), 'utf8'), /run-only-token/);
  assert.deepEqual(new Accounts(folder, vault).revocations(), []); // gone with the run, as its member is told
  accounts.revoked(3);
  assert.deepEqual(accounts.revocations(), []);
});

test('an account whose leaving cannot be written down stays as it was, and can leave again', () => {
  for (const remember of [true, false]) {
    const folder = mkdtempSync(path.join(tmpdir(), 'accounts-')), accounts = new Accounts(folder, vault), { save } = accounts;
    accounts.add({ id: 7, name: 'Anna', token: 'a', tokenId: 3 }, { remember });
    accounts.save = () => { if (!accounts.data.accounts.length) throw new Error('EPERM'); save.call(accounts); }; // the last write alone fails
    assert.throws(() => accounts.leave(7), /EPERM/);
    assert.deepEqual([accounts.list().length, accounts.current, accounts.token(7), accounts.revocations()], [1, 7, 'a', []]);
    // the file too: with the account in it and its token to be revoked, the next run signed its member out
    const next = new Accounts(folder, vault);
    assert.deepEqual([next.list().length, next.revocations()], [1, []]);
    accounts.save = save;
    accounts.leave(7);
    assert.deepEqual([accounts.list(), accounts.token(7), accounts.revocations()], [[], null, [{ tokenId: 3, token: 'a' }]]);
  }
});

test('a waiting revocation the system can no longer open says so instead of throwing', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
  const accounts = new Accounts(folder, vault);
  accounts.add({ id: 7, name: 'Anna', token: 't', tokenId: 3 });
  accounts.leave(7);
  const locked = new Accounts(folder, { ...vault, decrypt: () => { throw new Error('locked'); } });
  assert.deepEqual(locked.revocations(), [{ tokenId: 3, token: null }]);
});

test('without the system\'s safe storage, or not to be kept, a token lasts this run alone: the next one signs in again', () => {
  for (const [opened, remember] of [[{ ...vault, available: () => false }, true], [vault, false]]) {
    const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
    const accounts = new Accounts(folder, opened);
    accounts.add({ id: 1, name: 'A', token: 'run-only-token', tokenId: 1 }, { remember });
    assert.equal(accounts.token(1), 'run-only-token');
    assert.doesNotMatch(readFileSync(path.join(folder, 'accounts.json'), 'utf8'), /run-only-token/);
    const next = new Accounts(folder, opened);
    assert.deepEqual([next.list().map(a => a.name), next.token(1)], [['A'], null]);
  }
});

test('the accounts file is the member\'s alone to read', { skip: process.platform === 'win32' }, () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
  new Accounts(folder, vault).add({ id: 7, name: 'Anna', token: 't', tokenId: 3 });
  assert.equal(statSync(path.join(folder, 'accounts.json')).mode & 0o777, 0o600);
});

test('PKCE\'s challenge is the verifier\'s SHA-256, and the callback is ours only for our state', () => {
  const { verifier, challenge } = pkce();
  assert.ok(verifier.length >= 43 && /^[A-Za-z0-9_-]{43}$/.test(challenge));
  assert.deepEqual(callbackOf('/callback?code=abc&state=s1&lang=ru', 's1'), { code: 'abc', lang: 'ru' });
  assert.deepEqual(callbackOf('/callback?code=abc&state=other', 's1'), { error: 'state' });
  assert.deepEqual(callbackOf('/callback?error=access_denied&state=s1&lang=kk', 's1'), { error: 'access_denied', lang: 'kk' });
  assert.deepEqual(callbackOf('/favicon.ico', 's1'), { error: 'bad' });
});

test('the round: the allow page opened with a loopback address, the code exchanged with its verifier', async () => {
  let sent = null, said = null;
  const got = await signIn({
    site: 'https://site.example', lang: 'kk', installation: 'install-1', name: 'Virtual Ride',
    answered: (error, lang) => { said = [error, lang]; return 'ok'; },
    post: async (url, body) => { sent = { url, body }; return { token: 'tok', id: 5, user_id: 9, name: 'Anna' }; },
    open: async address => {
      const asked = new URL(address);
      assert.equal(asked.pathname, '/kk/virtual-ride/app/allow/');
      assert.match(asked.searchParams.get('redirect_uri'), /^http:\/\/127\.0\.0\.1:\d+\/callback$/);
      assert.equal(asked.searchParams.get('code_challenge_method'), 'S256');
      const back = new URL(asked.searchParams.get('redirect_uri'));
      back.searchParams.set('code', 'the-code'); back.searchParams.set('state', asked.searchParams.get('state')); back.searchParams.set('lang', 'ru');
      await fetch(back);
    },
  });
  assert.deepEqual(got, { token: 'tok', id: 5, user_id: 9, name: 'Anna' });
  // the browser's last page speaks the language of the site's page before it, not the app's (#822)
  assert.deepEqual(said, [undefined, 'ru']);
  assert.equal(sent.url, 'https://site.example/api/v1/virtual-ride/app/token');
  assert.equal(sent.body.code, 'the-code');
  assert.equal(sent.body.installation, 'install-1');
});

test('a sign-in cancelled, answered for another request, never answered or refused by the site each says which', async () => {
  // the browser's way back to the app, as the site's allow page sends it
  const back = change => async address => {
    const asked = new URL(address), home = new URL(asked.searchParams.get('redirect_uri'));
    change(home.searchParams, asked.searchParams.get('state'));
    await fetch(home);
  };
  const round = (open, more = {}) => signIn({ site: 'https://site.example', lang: 'en', installation: 'install-1', name: 'Virtual Ride', answered: () => 'ok', post: async () => ({ token: 'tok', id: 5, user_id: 9, name: 'Anna' }), open, ...more });
  await assert.rejects(round(back((q, state) => { q.set('error', 'access_denied'); q.set('state', state); })), /^Error: access_denied$/);
  await assert.rejects(round(back(q => { q.set('code', 'the-code'); q.set('state', 'another'); })), /^Error: state$/);
  await assert.rejects(round(async () => {}, { waitMs: 30 }), /^Error: timeout$/);
  const code = back((q, state) => { q.set('code', 'the-code'); q.set('state', state); });
  await assert.rejects(round(code, { post: async () => ({ detail: 'Invalid code' }) }), /^Error: exchange$/);
  await assert.rejects(round(code, { post: async () => { throw new Error('offline'); } }), /^Error: exchange$/);
});

test('a Mac\'s Safari brings the sign-in back by the app\'s own address, the loopback one refused there (2027-01-02)', async () => {
  let take = null, sent = null, heard = 0, asked = null;
  const got = await signIn({
    site: 'https://site.example', lang: 'en', installation: 'install-1', name: 'Virtual Ride', answered: () => 'ok',
    byLink: into => { take = into; }, heard: () => heard++,
    post: async (url, body) => { assert.equal(heard, 1); sent = body; return { token: 'tok', id: 5, user_id: 9, name: 'Anna' }; },
    open: async address => {
      asked = new URL(address).searchParams;
      const state = asked.get('state');
      // any website may open the app so: what does not answer this round is not ours, and does not cut it off
      for (const other of ['code=theirs&state=another', 'error=access_denied', `state=${state}`]) take(`${APP_SCHEME}:/callback?${other}`);
      take(`${APP_SCHEME}:/elsewhere?code=theirs&state=${state}`);
      assert.equal(heard, 0);
      take(`${APP_SCHEME}:/callback?code=the-code&state=${state}&lang=en`);
      take(`${APP_SCHEME}:/callback?code=again&state=${state}&lang=en`);
    },
  });
  assert.equal(got.name, 'Anna');
  assert.equal(asked.get('link'), '1'); // the site's page knows by it that the app can be opened so
  assert.equal(sent.code, 'the-code');
  assert.equal(sent.redirect_uri, asked.get('redirect_uri')); // the code is the loopback address's all the same
  const { build } = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
  assert.deepEqual(build.mac.protocols.flatMap(p => p.schemes), [APP_SCHEME]);
});

test('a sign-in given up in the app ends at once, as one cancelled on the site', async () => {
  const given = new AbortController();
  await assert.rejects(signIn({
    site: 'https://site.example', lang: 'en', installation: 'install-1', name: 'Virtual Ride', answered: () => 'ok', signal: given.signal,
    open: address => { assert.equal(new URL(address).searchParams.has('link'), false); given.abort(); },
  }), /^Error: access_denied$/);
});

test('an account and its token are the site\'s that issued them: an app talking to another sends it nowhere', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-'));
  const here = new Accounts(folder, vault, 'https://universalbicycle.team');
  here.add({ id: 7, name: 'Anna', token: 'site-token', tokenId: 3 });
  here.leave(7); // signed out, not yet revoked, and signed in again
  here.add({ id: 7, name: 'Anna', token: 'site-token', tokenId: 4 });
  const elsewhere = new Accounts(folder, vault, 'https://somewhere.example');
  assert.deepEqual([elsewhere.list(), elsewhere.token(7), elsewhere.current, elsewhere.revocations()], [[], null, GUEST, []]);
  elsewhere.add({ id: 7, name: 'Local Anna', token: 'local-token', tokenId: 1 });
  const back = new Accounts(folder, vault, 'https://universalbicycle.team');
  assert.deepEqual([back.list().map(a => a.name), back.token(7), back.revocations().length], [['Anna'], 'site-token', 1]);
});

test('Guest riding at another site\'s address leaves the one who rode last at the usual one marked', () => {
  const folder = mkdtempSync(path.join(tmpdir(), 'accounts-')), usual = 'https://universalbicycle.team';
  const here = new Accounts(folder, vault, usual);
  here.add({ id: 7, name: 'Parent', token: 'a', tokenId: 1 });
  here.add({ id: 8, name: 'Child', token: 'b', tokenId: 2 });
  new Accounts(folder, vault, 'http://127.0.0.1:8000').use(GUEST); // no member of that site's: the start's list chose Guest
  assert.equal(new Accounts(folder, vault, usual).current, 8);
});

test('the start asks who rides in this order: the members as they were added, Guest, adding an account -- the last one who rode marked', () => {
  const accounts = new Accounts(mkdtempSync(path.join(tmpdir(), 'accounts-')), vault), words = { guest: 'Guest', addAccount: 'Add an account' };
  accounts.add({ id: 7, name: 'Parent', token: 'a', tokenId: 1 });
  accounts.add({ id: 8, name: 'Child', token: 'b', tokenId: 2 });
  const rows = () => startRows(accounts.list(), accounts.current, words);
  assert.deepEqual(rows().map(r => r.name), ['Parent', 'Child', 'Guest', 'Add an account']);
  assert.deepEqual(rows().map(r => r.id), [7, 8, GUEST, ADD]);
  assert.deepEqual(rows().map(r => r.last), [false, true, false, false]);
  accounts.use(GUEST);
  assert.deepEqual(rows().map(r => r.last), [false, false, true, false]);
  // a member signing in again keeps their place: the order is the order they were added in
  accounts.add({ id: 7, name: 'Parent', token: 'c', tokenId: 3 });
  assert.deepEqual(rows().map(r => r.name), ['Parent', 'Child', 'Guest', 'Add an account']);
  assert.deepEqual([accounts.current, accounts.token(7), accounts.list()[0].tokenId], [7, 'c', 3]);
});
