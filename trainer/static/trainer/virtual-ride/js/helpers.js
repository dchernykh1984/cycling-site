'use strict';
/* ---------------- Хранилище браузера, шум для рельефа, запись времени ---------------- */
// The page's keys in the browser's storage begin with its name. Until 2026-12-15 they began with 'alatau:', the name of
// one range of mountains it then rode: a member's settings, devices, records and a ride to resume move to the new
// names once, on the first visit after, a key already under its new name keeping its own value. Each moves on its own:
// its old copy goes first, which makes room for the new one even in a full storage; one that still cannot be written
// goes back where it was, and moves at a later visit, the others moving now. One another tab moved meanwhile is gone.
const STORE_PREFIX = 'virtual-ride:', OLD_STORE_PREFIX = 'alatau:';
(function moveOldKeys() {
  const old = [];
  try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k && k.startsWith(OLD_STORE_PREFIX)) old.push(k); } } catch (e) { return; }
  for (const k of old) {
    try {
      const v = localStorage.getItem(k), to = STORE_PREFIX + k.slice(OLD_STORE_PREFIX.length);
      localStorage.removeItem(k);
      if (v == null || localStorage.getItem(to) != null) continue;
      try { localStorage.setItem(to, v); } catch (e) { localStorage.setItem(k, v); }
    } catch (e) {}
  }
})();
const store = {
  get(k, d) { try { const v = localStorage.getItem(STORE_PREFIX + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(STORE_PREFIX + k, JSON.stringify(v)); } catch (e) {} }
};
// three.js drawing as r128 did (issue #618): no colour management (js/boot.js), linear output, and lights times PI,
// the factor r155 took out of its shaders
const LEGACY_LIGHT = Math.PI;
// Where the desktop app's own scripts (desktop/page/) hook into the page: each frame's, with its seconds. The web adds
// none, so it draws as it always has (issue #618)
// frame(dt): before the riders are moved; placed(): once they and the camera stand where the frame draws them;
// render(u): the frame drawn in its place; filled(): the setup page's fields filled from the settings anew -- another
// copy of them, an account's, taking this one's place; detail: the kids' creatures' cut; wide: how many times as far
// off the road as the web's the scenery stands (desktop/page/scenery.js); taller: how many times as tall as the web's
// figure the app's model of what grows there stands, by its kind (desktop/page/props.js); samples: how many points of the scene
// each point of the picture is smoothed from (desktop/page/pace.js)
const appHooks = { frame: [], placed: [], filled: [], render: null, detail: 1, wide: 1, taller: {}, samples: 4 };
// past the web's band the scenery stands a third as thick as in it: as thick, a kids' jungle drew 36 frames a second
// for 115 (2026-12-19)
const OUTER_THICK = 1 / 3;
// A face printed with words or a sign, drawn unlit like a poster in daylight: the desktop app dims it at night, a glow
// (a signal's lens, a screen, fire) it leaves alight
const printed = material => { material.userData.printed = true; return material; };
function newRenderer(opts) { const r = new THREE.WebGLRenderer(opts); r.outputColorSpace = THREE.LinearSRGBColorSpace; return r; }
function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function hash2(x, z) { const s = Math.sin(x * 127.1 + z * 311.7) * 43758.5453; return s - Math.floor(s); }
function vnoise(x, z) { const xi = Math.floor(x), zi = Math.floor(z), xf = x - xi, zf = z - zi; const u = xf * xf * (3 - 2 * xf), v = zf * zf * (3 - 2 * zf); const a = hash2(xi, zi), b = hash2(xi + 1, zi), c = hash2(xi, zi + 1), d = hash2(xi + 1, zi + 1); return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v; }
function fbm(x, z, o = 4) { let s = 0, a = .5, f = 1; for (let i = 0; i < o; i++) { s += a * vnoise(x * f, z * f); f *= 2.03; a *= .5; } return s; }
function fmtTime(sec) { sec = Math.max(0, Math.floor(sec)); const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60; return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0'); }
// a reason inside a sentence that goes on after it: without the full stop a whole sentence brings
const inSentence = why => String(why).replace(/\.$/, '');
