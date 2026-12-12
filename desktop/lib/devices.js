// Choosing a device for the page (issue #618, T070, T071): Electron shows no chooser of its own. The app remembers the
// devices each rider connected, so a remembered one asked for again on its own is taken without asking.

// which device to take at once: the only one listed when the app remembers it (a remembered device's reconnect lists
// that one alone), else none -- the member chooses
export function chosenAtOnce(list, remembered) {
  return list.length === 1 && remembered.includes(list[0].id) ? list[0].id : null;
}

// an ANT+ stick: the page asks for its own makes and models, and a single one is taken at once
export function stickAtOnce(list) { return list.length === 1 ? list[0].deviceId : null; }
