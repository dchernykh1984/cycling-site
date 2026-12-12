// Rides kept on this computer until the site has them (issue #618, FR-DSK-021): each a file in the app's user data,
// written before the first try to send it and removed only when the site answers that it has it -- a new ride, or the
// same client id. A ride the site refuses is kept aside with the site's reason; a guest's waits for a member's choice.
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const ID = /^[A-Za-z0-9-]{8,64}$/;

export class Rides {
  constructor(folder) { this.root = path.join(folder, 'rides'); }

  folder(owner, refused = false) { return path.join(this.root, String(owner), ...(refused ? ['refused'] : [])); }

  // the ride's body as the page built it, with its client id, written before anything is sent
  keep(owner, body) {
    if (!ID.test(body.client_id || '')) throw new Error('no client id');
    const dir = this.folder(owner);
    mkdirSync(dir, { recursive: true });
    const file = path.join(dir, `${body.client_id}.json`);
    writeFileSync(file + '.tmp', JSON.stringify(body)); renameSync(file + '.tmp', file);
    return file;
  }

  waiting(owner) { return this.read(this.folder(owner)); }

  refused(owner) { return this.read(this.folder(owner, true)); }

  // the rides of a folder; a file that does not read as one -- cut short by a power cut, say -- is put aside in broken/
  // and the others go on: one bad file must not hold every ride after it (review, 2026-12-12)
  read(dir) {
    if (!existsSync(dir)) return [];
    const out = [];
    for (const name of readdirSync(dir).filter(n => n.endsWith('.json')).sort()) {
      try {
        out.push(JSON.parse(readFileSync(path.join(dir, name), 'utf8')));
      } catch {
        mkdirSync(path.join(dir, 'broken'), { recursive: true });
        renameSync(path.join(dir, name), path.join(dir, 'broken', name));
      }
    }
    return out;
  }

  // what the site answered to a ride: kept for good, refused (kept aside with the reason), or nothing yet (kept)
  settle(owner, clientId, answer) {
    const file = path.join(this.folder(owner), `${clientId}.json`);
    if (!existsSync(file)) return 'gone';
    if (answer.status === 201 || (answer.status === 200 && answer.data && answer.data.ride && answer.data.ride.client_id === clientId)) {
      rmSync(file); return 'sent';
    }
    if (answer.status >= 400 && answer.status < 500 && answer.status !== 401 && answer.status !== 408 && answer.status !== 429) {
      const body = JSON.parse(readFileSync(file, 'utf8')), reason = (answer.data && (answer.data.detail || answer.data.message)) || `HTTP ${answer.status}`;
      mkdirSync(this.folder(owner, true), { recursive: true });
      writeFileSync(path.join(this.folder(owner, true), `${clientId}.json`), JSON.stringify({ ...body, refused: typeof reason === 'string' ? reason : JSON.stringify(reason) }));
      rmSync(file); return 'refused';
    }
    return 'kept';
  }

  // every ride of an owner, refused and unreadable ones too: what a member signing out chose to delete
  forget(owner) { rmSync(this.folder(owner), { recursive: true, force: true }); }

  // a guest's rides handed to a member who chose to send them
  handOver(from, to) {
    let moved = 0;
    for (const body of this.waiting(from)) { this.keep(to, body); rmSync(path.join(this.folder(from), `${body.client_id}.json`)); moved++; }
    return moved;
  }

  // every waiting ride of an owner sent, one after another; send(body) -> { status, data } or { status: 0 }; busy(id):
  // a ride being sent elsewhere at this moment (the app's own first try), left to it
  async sendAll(owner, send, busy = () => false) {
    const done = { sent: 0, refused: 0, kept: 0 };
    for (const body of this.waiting(owner)) {
      if (busy(body.client_id)) continue;
      const answer = await send(body);
      const how = this.settle(owner, body.client_id, answer);
      done[how] = (done[how] || 0) + 1;
      if (!answer.status || answer.status === 401) break; // offline, or the token refused: the rest wait as well
    }
    return done;
  }
}
