// The ride's keys written small on its controls in the app (the maintainer, 2026-12-18: in a ride the mouse is not
// always in reach): each control the key that works it, in its corner, and a screen reader told it by
// aria-keyshortcuts. The keys are the page's own (js/events.js) and the headlight's (headlight.js); the web's page
// stays as it was.
export const KEYS = [
  ['#btnView', 'V'], ['#btnLight', 'L'], ['#btnPhoto', 'P'], ['#btnPause', 'Space'],
  ['#gDown', '['], ['#gUp', ']'], ['#lockDown', '-'], ['#lockUp', '+'],
];
// told to a screen reader only: the demo's power and the pause window's way back
export const SAID = [['#demoP', 'W S ArrowUp ArrowDown'], ['#btnResume', 'Space']];
// the power plate's lock (js/lock.js): E, on its padlock
export const LOCK_KEY = 'E';
// the demo's power, its slider: W and S, or the arrows
export const DEMO_KEYS = 'W/S';
const STYLE = `
.ib { position: relative }
.key-hint { position: absolute; left: 5px; top: 4px; font: 600 9px/1 var(--display); letter-spacing: .02em; opacity: .7; pointer-events: none; white-space: nowrap }
#gear button { position: relative }
#gear .key-hint { left: 4px; top: 3px }
.pbox .lki { position: relative }
.pbox .lki .key-hint { left: 4px; top: 3px }
#demo .key-hint { position: static; margin-left: 6px; font-size: 10px }
#lockDown, #lockUp { position: relative }
.ib.light[data-mode="on"] .key-hint { color: #241703; opacity: 1 } /* white on its amber was 2.9:1, this 6:1 (review) */
/* a word for a key -- Space, Probel, Bos oryn -- on one line across the top of its button, small enough for 44 px */
.key-hint.word { left: 0; right: 0; text-align: center; font-size: 7px }
`;

const hint = words => {
  const span = document.createElement('span');
  span.className = 'key-hint'; span.setAttribute('aria-hidden', 'true'); span.textContent = words;
  return span;
};

export function startKeys() {
  const style = document.createElement('style'); style.textContent = STYLE; document.head.appendChild(style);
  KEYS.forEach(([selector, key]) => {
    const control = document.querySelector(selector);
    if (!control) return;
    // ARIA joins a shortcut's keys with a plus: the plus key itself is "Plus" (review)
    control.setAttribute('aria-keyshortcuts', key === '+' ? 'Plus' : key);
    const words = hint(key === 'Space' ? t('keys.space') : key);
    if (key === 'Space') { words.dataset.t = 'keys.space'; words.classList.add('word'); } // a word, in the page's language
    control.appendChild(words);
  });
  const lock = document.querySelector('.pbox .lki'), lockButton = document.getElementById('btnLock');
  if (lock) lock.appendChild(hint(LOCK_KEY));
  if (lockButton) lockButton.setAttribute('aria-keyshortcuts', LOCK_KEY);
  // the demo's keys in its label's line, beside its word: after it, in the row's middle, they read as nobody's (review)
  const demo = document.querySelector('#demo .row span');
  if (demo) demo.appendChild(hint(DEMO_KEYS));
  SAID.forEach(([selector, keys]) => { const control = document.querySelector(selector); if (control) control.setAttribute('aria-keyshortcuts', keys); });
}
