// The members signed in on this computer, and Guest (issue #618, FR-DSK-012): kept in the app's user data, each
// token encrypted by the operating system (safeStorage) -- never written as it is -- with the installation's own id.
import { randomUUID } from 'node:crypto';
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import path from 'node:path';

export const GUEST = 'guest';
export const partitionOf = id => (id === GUEST ? 'persist:guest' : `persist:account-${id}`);

export class Accounts {
  // vault: { available(), encrypt(text) -> Buffer, decrypt(Buffer) -> text } -- Electron's safeStorage, or a test's
  constructor(folder, vault) {
    this.file = path.join(folder, 'accounts.json');
    this.vault = vault;
    try { this.data = JSON.parse(readFileSync(this.file, 'utf8')); } catch { this.data = {}; }
    if (!this.data || typeof this.data !== 'object') this.data = {};
    this.data.installation ||= randomUUID();
    this.data.accounts = Array.isArray(this.data.accounts) ? this.data.accounts : [];
    this.data.current ??= GUEST;
    this.save();
  }

  get installation() { return this.data.installation; }
  get current() { return this.list().some(a => a.id === this.data.current) ? this.data.current : GUEST; }
  list() { return this.data.accounts.map(({ id, name, tokenId }) => ({ id, name, tokenId })); }

  // the member's token, decrypted for a request to the site, or null (Guest, or a token the system no longer opens)
  token(id = this.current) {
    const kept = this.data.accounts.find(a => a.id === id);
    if (!kept) return null;
    try { return this.vault.decrypt(Buffer.from(kept.token, 'base64')); } catch { return null; }
  }

  add({ id, name, token, tokenId }) {
    if (!this.vault.available()) throw new Error('no-vault');
    const entry = { id, name, tokenId, token: this.vault.encrypt(token).toString('base64') };
    this.data.accounts = [...this.data.accounts.filter(a => a.id !== id), entry];
    this.data.current = id;
    this.save();
  }

  use(id) { this.data.current = id === GUEST || this.data.accounts.some(a => a.id === id) ? id : GUEST; this.save(); }

  remove(id) {
    this.data.accounts = this.data.accounts.filter(a => a.id !== id);
    if (this.data.current === id) this.data.current = GUEST;
    this.save();
  }

  save() {
    mkdirSync(path.dirname(this.file), { recursive: true });
    writeFileSync(this.file + '.tmp', JSON.stringify(this.data, null, 1));
    renameSync(this.file + '.tmp', this.file);
  }
}
