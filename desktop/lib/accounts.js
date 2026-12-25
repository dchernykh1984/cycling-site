// The members signed in on this computer, and Guest (issue #618, FR-DSK-012): kept in the app's user data, each
// token encrypted by the operating system (safeStorage) -- never written as it is -- with the installation's own id.
import { randomUUID } from 'node:crypto';
import { chmodSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import path from 'node:path';

export const GUEST = 'guest';
export const ADD = 'add';
// The start's question of who rides, as its rows: the members in the order they were added, then Guest, then a row to
// add an account -- { id, name, last: the one who rode last }. The system's own question laid its buttons out as it
// liked: Guest before the member on a Mac (the maintainer, 2026-12-13).
export const startRows = (list, current, words) => [...list.map(a => ({ id: a.id, name: a.name })), { id: GUEST, name: words.guest }, { id: ADD, name: words.addAccount }]
  .map(row => ({ ...row, last: row.id === current }));
export const partitionOf = id => (id === GUEST ? 'persist:guest' : `persist:account-${id}`);
// a site's own folder for what the app keeps of its members -- rides, copies --, its host and port: member 5 of a local
// site is not member 5 of the site the app rides on
export const siteFolder = site => (site ? new URL(site).host.replace(/[^A-Za-z0-9.-]/g, '_') : '');

export class Accounts {
  // vault: { available(), encrypt(text) -> Buffer, decrypt(Buffer) -> text } -- Electron's safeStorage, or a test's.
  // site: the address the app talks to. Each account is the site's that issued its token and is seen, and its token
  // sent, only while the app talks to that site: an app started with another address (VIRTUAL_RIDE_SITE) -- a test's,
  // or a process of the same user's -- never sends a member's token anywhere else
  constructor(folder, vault, site = '') {
    this.file = path.join(folder, 'accounts.json');
    this.vault = vault;
    this.site = site;
    this.inMemory = new Map(); // tokens kept for this run alone: the system cannot keep them, or the member said not to
    this.revokeThisRun = new Map(); // tokenId -> such a token signed out offline: waits here alone, never on disk
    try { this.data = JSON.parse(readFileSync(this.file, 'utf8')); } catch { this.data = {}; }
    if (!this.data || typeof this.data !== 'object') this.data = {};
    this.data.installation ||= randomUUID();
    this.data.accounts = Array.isArray(this.data.accounts) ? this.data.accounts : [];
    this.data.current ??= GUEST;
    this.data.revoke = Array.isArray(this.data.revoke) ? this.data.revoke : [];
    this.save();
  }

  get installation() { return this.data.installation; }
  get current() { return this.list().some(a => a.id === this.data.current) ? this.data.current : GUEST; }
  mine(entry) { return entry.site === this.site; }
  list() { return this.data.accounts.filter(a => this.mine(a)).map(({ id, name, tokenId }) => ({ id, name, tokenId })); }

  // the member's token, decrypted for a request to the site, or null (Guest, or a token the system no longer opens)
  token(id = this.current) {
    if (this.inMemory.has(id)) return this.inMemory.get(id);
    const kept = this.data.accounts.find(a => a.id === id && this.mine(a));
    if (!kept || !kept.token) return null;
    try { return this.vault.decrypt(Buffer.from(kept.token, 'base64')); } catch { return null; }
  }

  // remember: false -- or a system that cannot encrypt -- keeps the token for this run alone: the account stays listed,
  // and at the next start its member signs in again (US2.4)
  add({ id, name, token, tokenId }, { remember = true } = {}) {
    const stored = remember && this.vault.available();
    if (stored) this.inMemory.delete(id); else this.inMemory.set(id, token);
    const entry = { id, name, tokenId, site: this.site, token: stored ? this.vault.encrypt(token).toString('base64') : null };
    // in the order they were added: a member signing in again keeps their place among the others
    const at = this.data.accounts.findIndex(a => a.id === id && this.mine(a));
    this.data.accounts = at < 0 ? [...this.data.accounts, entry] : this.data.accounts.map((a, i) => (i === at ? entry : a));
    this.data.current = id;
    this.save();
  }

  // who rides already is not written: Guest chosen at another site's address, with no member there, leaves the usual
  // site's last rider kept
  use(id) {
    if (id === this.current) return;
    this.data.current = this.list().some(a => a.id === id) ? id : GUEST;
    this.save();
  }

  remove(id) {
    this.inMemory.delete(id);
    this.data.accounts = this.data.accounts.filter(a => !(a.id === id && this.mine(a)));
    if (this.data.current === id) this.data.current = GUEST;
    this.save();
  }

  // signed out on this computer (FR-DSK-012): the revocation queued while the token is still here to queue, then the
  // account forgotten -- the other way round nothing would be left to tell the site. What cannot be written down (a
  // scanner's hold on the file, on Windows) leaves all as it was, to be tried again
  leave(id) {
    const data = { ...this.data }, token = this.inMemory.get(id), revokeThisRun = new Map(this.revokeThisRun);
    try { this.queueRevoke(id); this.remove(id); } catch (error) {
      Object.assign(this, { data, revokeThisRun });
      if (token !== undefined) this.inMemory.set(id, token);
      throw error;
    }
  }

  // a member signed out while the site could not be reached: the token kept as it was, encrypted, only until the site
  // revokes it -- tried again with the rides waiting (FR-DSK-012)
  queueRevoke(id) {
    const kept = this.data.accounts.find(a => a.id === id && this.mine(a));
    if (!kept) return;
    if (!kept.token) { if (this.inMemory.has(id)) this.revokeThisRun.set(kept.tokenId, this.inMemory.get(id)); return; }
    this.data.revoke = [...this.data.revoke.filter(r => !(r.tokenId === kept.tokenId && this.mine(r))), { tokenId: kept.tokenId, site: this.site, token: kept.token }];
    this.save();
  }

  // what waits to be revoked: { tokenId, token } -- the token null when the system no longer opens it
  revocations() {
    return [...this.data.revoke.filter(r => this.mine(r)).map(r => {
      try { return { tokenId: r.tokenId, token: this.vault.decrypt(Buffer.from(r.token, 'base64')) }; } catch { return { tokenId: r.tokenId, token: null }; }
    }), ...[...this.revokeThisRun].map(([tokenId, token]) => ({ tokenId, token }))];
  }

  revoked(tokenId) { this.revokeThisRun.delete(tokenId); this.data.revoke = this.data.revoke.filter(r => !(r.tokenId === tokenId && this.mine(r))); this.save(); }

  save() {
    mkdirSync(path.dirname(this.file), { recursive: true });
    // the member's alone to read (an earlier one, written before this, put right too)
    writeFileSync(this.file + '.tmp', JSON.stringify(this.data, null, 1), { mode: 0o600 });
    renameSync(this.file + '.tmp', this.file);
    chmodSync(this.file, 0o600);
  }
}
