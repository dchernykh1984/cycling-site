// The computer on the bars before the eyes shows the ride, as a rider's own does (the maintainer, 2026-12-15): the
// speed on its first line, on its second the first of these the ride has -- the power from a meter (or the demo's),
// else the pulse from a strap, else the cadence from a sensor, else the ride's time in minutes. Its numbers are the
// HUD's own, as the member chose to see them (js/hud.js updateHUD); the web keeps the page's blank screen.

// the second line for what the ride has: [what it is, its value] -- the demo's power said as the demo's, as the HUD
// says it (js/input.js). A wheel's or a cadence sensor's power is worked out, not measured: the pulse goes before it
export function secondLine({ mode, power, hr, cad, seconds }) {
  if (mode === 'power') return ['power', power];
  if (mode === 'demo') return ['demo', power];
  if (hr != null) return ['hr', hr];
  if (cad != null) return ['cadence', cad];
  return ['minutes', Math.floor(seconds / 60)];
}

const SCREEN = '#9fb8a8', INK = '#14191b', W = 180, H = 280; // the page's screen's colour (js/render.js makeBars)

// a screen drawn on a canvas: { material, draw(speed, [what, value]), shown() -- what it shows, 'speed|what|value' },
// drawn anew only when a number has changed
export function makeScreen(THREE, font) {
  const canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H;
  const g = canvas.getContext('2d'), map = new THREE.CanvasTexture(canvas), material = new THREE.MeshBasicMaterial({ map });
  let shown = '';
  const units = { power: () => t('u.w'), demo: () => t('u.wDemo'), hr: () => t('u.bpm'), cadence: () => t('u.rpm'), minutes: () => t('u.min') };
  const line = (value, unit, top, size) => {
    g.font = `700 ${size}px ${font}`; g.fillText(String(value), W / 2, top);
    g.font = `500 ${Math.round(size * 0.3)}px ${font}`; g.fillText(unit, W / 2, top + size * 0.36);
  };
  const draw = (speed, [what, value]) => {
    const now = `${speed}|${what}|${value}`;
    if (now === shown) return;
    shown = now;
    g.fillStyle = SCREEN; g.fillRect(0, 0, W, H);
    g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'alphabetic';
    line(speed, t('u.kmh'), 104, 92);
    g.fillRect(18, 150, W - 36, 3); // a rule between the lines
    line(value, units[what](), 234, 72);
    map.needsUpdate = true;
  };
  return { material, draw, shown: () => shown };
}
