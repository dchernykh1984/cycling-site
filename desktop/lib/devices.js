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
