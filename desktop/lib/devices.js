// Choosing a device for the page (issue #618, T070, T071): Electron shows no chooser of its own. The app remembers the
// devices each rider connected, so a remembered one asked for again on its own is taken without asking.

// which device to take at once: on a reconnect the page announced (expected: the device's name, as the page asks for it
// by name), the only one listed by that name when the app remembers it; else none -- the member chooses. A search
// for any sensor is never answered at once: its first list may hold a remembered device alone, found first, while
// the member came to add another (review, 2026-12-12)
export function chosenAtOnce(list, remembered, expected) {
  return expected && list.length === 1 && list[0].name === expected && remembered.includes(list[0].id) ? list[0].id : null;
}

// an ANT+ stick: the page asks for its own makes and models, and a single one is taken at once
export function stickAtOnce(list) { return list.length === 1 ? list[0].deviceId : null; }

// The app's own search for a rider's remembered devices that are away (the page names them; no window is shown): the
// one to take of those found so far -- for the first name asked for that is in reach, the only device of that name,
// or of several of one name (a neighbour's too) the one the app remembers -- else none yet. The others asked for
// come in with the searches after it.
// A name is the same a space or a letter's case apart, as the page holds two names of one device to be (js/bluetooth.js
// sameName): the account's spelling of it came from another browser's reading.
const plain = name => String(name || '').trim().replace(/\s+/g, ' ').toLowerCase();
export function foundQuietly(list, remembered, names) {
  for (const name of names) {
    const same = list.filter(d => plain(d.name) === plain(name));
    if (same.length === 1) return same[0].id;
    const known = same.find(d => remembered.includes(d.id));
    if (known) return known.id;
  }
  return null;
}
// what the page may ask a search for: up to eight names, each a string of a name's length
export function searchNames(names) {
  return Array.isArray(names) ? names.filter(n => typeof n === 'string' && n && n.length <= 100).slice(0, 8) : [];
}

// One quiet search at a time, and whose it is (main.js): the page that asked, the names it asked for, the answer the
// browser waits for. A request is the search's only when it comes from that page; once answered, a request still
// coming from it is refused, never shown a chooser; let go of when its page asks, loads anew or the search ends.
export class QuietSearch {
  constructor() { this.now = null; }
  get busy() { return !!this.now; }
  // begins one for a page; null while another runs
  start(from, names) { return this.now ? null : (this.now = { from, names, callback: null, over: false }); }
  // answers a search once: with the device taken, or with none
  end(search, id) {
    if (!search || search.over) return;
    search.over = true;
    // its page may be gone, its answer with it
    try { if (search.callback) search.callback(id || ''); } catch { /* nothing waits for it */ }
  }
  // a search let go of: the one named, if it is still the one running
  free(search) { if (this.now === search) this.now = null; }
  // the page's own search, or its loading anew: its quiet one answered and let go of at once
  drop(from) { if (this.now && this.now.from === from) { const search = this.now; this.end(search, ''); this.free(search); } }
  // A request for a device from a page: false when it is not this search's (another page's, or no search runs);
  // else true, the request answered -- with the device found (found(id) remembers it), with none if the search is
  // over -- or kept waiting while the search goes on looking.
  request(from, list, remembered, callback, found) {
    const search = this.now;
    if (!search || search.from !== from) return false;
    if (search.over) { callback(''); return true; }
    search.callback = callback;
    const id = foundQuietly(list, remembered, search.names);
    if (id) { if (found) found(id); this.end(search, id); }
    return true;
  }
}
