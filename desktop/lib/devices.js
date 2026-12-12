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
