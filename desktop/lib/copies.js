// The last answers the site gave an account, for the app offline (issue #618, FR-DSK-012): who the member is, their
// records, their rides and their settings, and Training's workouts, ready workouts and FTP (issue #712, FR-712-035,
// their steps expanded so a workout rides offline) -- answered as copies, so the page keeps what it has rather than going back
// to an older state. One file per account in the app's user data.
import { mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';

import { siteFolder } from './accounts.js';

// what is kept: the virtual ride API's reads the page needs to ride as the member offline
export const COPIED = /^\/api\/v1\/virtual-ride\/(?:me|records|settings|rides|training\/(?:workouts|ready|ftp))(?:\?[^#]*)?$/;

export class Copies {
  constructor(folder, site = '') { this.folder = path.join(folder, 'copies', siteFolder(site)); }
  file(owner) { return path.join(this.folder, `${String(owner).replace(/[^A-Za-z0-9-]/g, '')}.json`); }
  read(owner) { try { return JSON.parse(readFileSync(this.file(owner), 'utf8')); } catch { return {}; } }
  get(owner, address) { const kept = this.read(owner)[address]; return kept === undefined ? null : kept; }
  set(owner, address, data) {
    if (!COPIED.test(address)) return;
    const all = { ...this.read(owner), [address]: data };
    mkdirSync(this.folder, { recursive: true });
    writeFileSync(this.file(owner) + '.tmp', JSON.stringify(all)); renameSync(this.file(owner) + '.tmp', this.file(owner));
  }
  forget(owner) { for (const end of ['', '.tmp']) rmSync(this.file(owner) + end, { force: true }); } // and what a write cut short left
}
