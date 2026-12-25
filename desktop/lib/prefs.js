// The app's own choices, kept in its user-data folder as one JSON file (issue #618): per account, Guest's under "guest"
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import path from 'node:path';

export const LANGUAGES = ['ru', 'kk', 'en'];

// The system's language when the page has it, else English (FR-DSK-009)
export function systemLanguage(preferred) {
  return preferred.map(tag => String(tag).slice(0, 2).toLowerCase()).find(code => LANGUAGES.includes(code)) || 'en';
}

// The graphics a computer draws with until another is chosen (FR-DSK-003): high; low on an Intel Mac, most of whose graphics are
// the processor's own and years older than what high was made for
export const startQuality = (platform, arch) => (platform === 'darwin' && arch === 'x64' ? 'low' : 'high');

export class Prefs {
  constructor(folder) {
    this.file = path.join(folder, 'prefs.json');
    try { this.data = JSON.parse(readFileSync(this.file, 'utf8')); } catch { this.data = {}; }
    if (typeof this.data !== 'object' || this.data === null || Array.isArray(this.data)) this.data = {};
  }

  get(who, key) { return (this.data[who] || {})[key]; }

  set(who, key, value) {
    this.data[who] = { ...(this.data[who] || {}), [key]: value };
    this.save();
  }

  // everything chosen by an account deleted from this computer
  forget(who) { delete this.data[who]; this.save(); }

  save() {
    mkdirSync(path.dirname(this.file), { recursive: true });
    // written aside and moved into place: a crash mid-write leaves the old file whole
    writeFileSync(this.file + '.tmp', JSON.stringify(this.data, null, 1));
    renameSync(this.file + '.tmp', this.file);
  }
}
