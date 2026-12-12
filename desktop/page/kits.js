// The riders' kits on high (issue #618, FR-DSK-040, T049): every texture a rider's model and race number draw (the
// web's jerseyTex, sleeveTex, legTex, shinTex and setBib, js/riders.js) painted on a canvas KIT_SCALE times as many
// pixels each way, the drawing itself the web's -- scaled, so a team's name and pattern stay where the web puts them.
const KIT_SCALE = 2;

export function startKits() {
  if (quality() !== 'high') return;
  for (const name of ['makeRider', 'setBib']) {
    const own = window[name];
    if (typeof own !== 'function') continue;
    window[name] = function (...args) {
      const plain = window.canvasTex;
      window.canvasTex = (w, h, draw) => plain(w * KIT_SCALE, h * KIT_SCALE, g => { g.scale(KIT_SCALE, KIT_SCALE); draw(g, w, h); });
      try { return own.apply(this, args); } finally { window.canvasTex = plain; }
    };
  }
  // the rider's own figure was made as the page loaded, before this and the finer cut (js/race.js): made again
  if (typeof playerAvatar !== 'undefined' && playerAvatar) setPlayerChar(settings.char);
}
