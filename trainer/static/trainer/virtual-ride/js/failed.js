'use strict';
// The first of the page's scripts that did not run, for js/start.js to say on the loading screen. One the browser would not
// run, or did not get, leaves its names missing, and the screen told of the first of them another script missed: "Can't
// find variable: AVG_CHOICES" and not a word of why (a rider's iPhone, 2026-12-26). Put there at once as well: the script
// that did not come may be the one that says it. Heard from before the first is asked for until the last has run: a route's
// own file, asked for later, has words of its own (js/race.js)
(() => {
  const heard = e => {
    const lost = e.target.tagName === 'SCRIPT', at = lost ? e.target.src : e.filename;
    // an iPhone's engine names no file for a script refused over a name already taken; a browser's own script is named, and
    // none of ours; another site's says "Script error." alone, its error kept back
    if (window.scriptFailed || !(lost || e.error) || (at && !at.includes('/virtual-ride/'))) return;
    const file = (at || '').split('?')[0].split('/').pop();
    window.scriptFailed = { file, said: lost ? '' : e.message + (file && ' (' + file + ')') };
    const line = document.getElementById('loading'); delete line.dataset.t; // or js/i18n.js writes the page's own words over it
    line.textContent = window.scriptFailed.said || file + ': not loaded';
  };
  addEventListener('error', heard, true);
  addEventListener('DOMContentLoaded', () => removeEventListener('error', heard, true));
})();
