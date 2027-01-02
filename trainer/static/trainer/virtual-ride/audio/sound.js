'use strict';
/* ---------------- Sound: the world a ride is heard in (the maintainer, 2026-12-19, tmp/tasks.txt task 25) ----------------
   One volume, the menu's slider (settings.musicVol, 0 for a new member: a page that sounds unasked is the maintainer's
   bane, and the web and the app keep one value): the menu's music in the menu (js/menu.js playMusic), the world's
   sounds through a ride -- no music in a ride. The slider stands in the pause too, the same one moved there.
   What is heard where is audio/zones.js's, apart from the drawing: a stretch of a route is a zone -- a kids' map's
   biome, a real map's land by its scenery and its buildings -- with its beds, real stereo looped, faded into the next
   zone's over SOUND_BLEND_M either side of where it begins, the one falling as the other rises, and its calls now and
   then, left or right. The desktop app adds its own (desktop/page/sounds.js): a zone's night beds by the sky's clock,
   and what each thing on the map says where it stands -- a river, a geyser, a dragon -- from its sounds pack; an animal
   whose voice the page carries -- Kitty Town's cats, the Sea of Monsters' gulls and whales -- is heard where it is on
   the site too (soundAnimals), and so are that sea's monsters (soundMonster).
   Web Audio plays it on its own thread: a few beds and calls at a time, the loudest of the things. A browser lets a page
   sound only once it is touched, so the page's sound is made on a touch with the volume above 0. */
const SOUND_BLEND_M = 150; // a zone fades into the next over this either side of where it begins, or over its own "blend"
const SOUND_LOOP_S = 3; // a bed's round overlaps the next by this, the one fading out as the other fades in
const SOUND_FIRST_S = .4; // a bed's first round fades in over this, whenever its file comes
const SOUND_FADE_S = .8; // the world's sounds rise as a ride starts and fall as it ends
const SOUND_LOOPS = 10; // things' own loops at a time, the loudest where the camera is
const SOUND_SHOTS = 10; // calls and one-off sounds at a time
const SOUND_KEEP_S = 20; // a bed quiet this long is let go, and a sound not asked for in SOUND_DROP_S its buffer
const SOUND_DROP_S = 90;
const SOUND_SPOT_MIN = .15; // a zone's calls are heard where it is at least this much of what is heard
const SOUND_DIR = 'virtual-ride/audio/sounds/';
const SOUND_RETRY_MS = 30000; // a sound that failed to come -- a phone's network blinking -- is asked for again after this
const SOUND_GONE_S = 2; // a thing's loop out of its range, faded, is let go after this
const SOUND_QUIET_S = 2; // no ride heard and no moment sounding this long: the world's sounds let go, the sound asleep
const SOUND_EVERY = [6, 20]; // seconds between a thing's calls where its table names none
const SOUND_VARY = .06; // a call this much higher or lower than its recording: one recording, and no two calls the same
const SOUND_LATE_S = .1; // a call begun longer ago than this is come in on softly, where it has got to; one begun since, from its own start
const SOUND_ASK_AGAIN_S = 2; // a bed or a thing's loop whose file failed asks for it again this often (soundLoad: 30 s)
// the world heard from a ride's countdown to its finish, quiet over its results (the slider is in neither the results
// nor a pause there)
const SOUND_HEARD = ['countdown', 'race'];
// a zone counts its buildings within this of the road, every SOUND_STEP_M: a town's sounds rise with them
const SOUND_TOWN_R = 150, SOUND_STEP_M = 25, SOUND_TOWN_FROM = 3, SOUND_TOWN_FULL = 25, SOUND_TOWN_SMOOTH_M = 150;

const Sound = {
  ctx: null, out: null, bus: null, ui: null, // the page's context; the volume; the world's sounds, faded in and out with a
  // ride; a ride's moments, heard whenever they come (the menu's calibration too)
  beds: new Map(), spots: new Map(), voices: new Map(), shots: new Set(), buffers: new Map(), urls: new Map(),
  zonesOf: new WeakMap(), world: null, quietAt: 0, volume: -1, riding: null, said: new Map(), count: null, moments: 0,
  moment: null, playing: 0, last: null, // the latest moment told, the moments sounding now, the latest one heard
  scale: 1, // the route's scale (audio/zones.js routes)
  // the desktop app's: how much of the night it is (0 day, 1 night), its pack's file's address, and beds of its own with
  // their gains (the trees' rustle, by the wind and the trees round the camera); sources: the things that sound, on the
  // web its animals alone, those whose voice the page carries (soundAnimals)
  night: () => 0, pack: null, sources: [], layers: new Map(),
  monsters: [], // a kids' route's, heard on the web too (soundMonster)
  // the app's own sounds that follow the ride, step by step -- a hidden page's ticks too --, told whether a ride is heard
  // (its tyres); none on the web
  steps: []
};
const soundVolume = () => Math.min(100, Math.max(0, +settings.musicVol || 0)) / 100;
const soundCurve = up => Float32Array.from({ length: 33 }, (_, i) => up ? Math.sin(i / 32 * Math.PI / 2) : Math.cos(i / 32 * Math.PI / 2));
const SOUND_IN = soundCurve(true), SOUND_OUT = soundCurve(false); // equal power: a bed's loudness holds through its seam
const soundRand = ([a, b]) => a + Math.random() * (b - a);

// the page's sound, made on a touch with the volume above 0; and woken by one, a browser having put it to sleep -- kept
// awake SOUND_QUIET_S, so that keys typed in the menu do not open and shut the speakers at each (review, 2026-12-19)
function soundStart() {
  if (!soundVolume()) return null;
  if (!Sound.ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    try { Sound.ctx = new AC(); } catch (e) { return null; }
    const c = Sound.ctx, limit = c.createDynamicsCompressor();
    // many sounds at once never clip: a gentle limiter over the world's
    limit.threshold.value = -12; limit.knee.value = 12; limit.ratio.value = 6; limit.attack.value = .01; limit.release.value = .3;
    Sound.out = c.createGain(); Sound.out.gain.value = soundVolume(); Sound.volume = soundVolume();
    Sound.bus = c.createGain(); Sound.bus.gain.value = 0; Sound.ui = c.createGain();
    Sound.bus.connect(limit); Sound.ui.connect(limit); limit.connect(Sound.out); Sound.out.connect(c.destination);
  }
  if (Sound.ctx.state === 'suspended') Sound.ctx.resume().catch(() => {});
  Sound.quietAt = Sound.ctx.currentTime;
  return Sound.ctx;
}
// a touch lets a page sound on its release (pointerup, touchend: an iPhone's), a mouse and a key on their press
['pointerdown', 'pointerup', 'touchend', 'keydown'].forEach(type => document.addEventListener(type, () => { if (soundVolume()) soundStart(); }, true));

// A sound's address: the page's own folder, or the desktop app's pack (null till it has the pack, or on the web)
function soundUrl(name) {
  const def = SOUND_TABLE.sounds[name];
  if (!def) return null;
  if (!def.pack) return SOUND_DIR + def.file;
  if (!Sound.pack) return null;
  // the app's answer kept, a file it lacks too, till its pack has come (desktop/page/sounds.js clears them): each asking
  // is a synchronous call into the app, and a missing pack's were asked for every few seconds (review, 2026-12-19)
  if (!Sound.urls.has(name)) Sound.urls.set(name, Sound.pack(def.file));
  return Sound.urls.get(name);
}
// A sound's buffer, fetched and decoded once and kept while it is asked for: a promise of it, or of null
function soundLoad(name) {
  const c = Sound.ctx;
  let e = Sound.buffers.get(name);
  if (e && e.failedAt && performance.now() - e.failedAt > SOUND_RETRY_MS) e = null; // one that failed: asked for again
  if (!e) {
    const url = soundUrl(name);
    if (!url) return Promise.resolve(null);
    const got = { buf: null, used: 0, failedAt: 0 };
    got.p = fetch(url).then(r => r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status))))
      .then(data => new Promise((ok, no) => c.decodeAudioData(data, ok, no)))
      .then(buf => (got.buf = buf), () => { got.failedAt = performance.now(); return null; });
    Sound.buffers.set(name, e = got);
  }
  e.used = c.currentTime;
  return e.p;
}

// ---- zones: what of each a place on the route hears, [[zone, share], ...], the shares summing to 1 ----
// A kids' biome's zone by its name in English: Knights' Meadow is knights-meadow, as its point is (js/maps.js)
const soundSlug = text => String(text || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
function soundZonesAt(w, s) {
  let at = Sound.zonesOf.get(w);
  if (!at) { at = w.T.route.biomes ? soundBiomeZones(w.T) : soundLandZones(w.T); Sound.zonesOf.set(w, at); }
  return at(s);
}
// What of each zone a place on a loop hears, its zones [[metres where one begins, zone], ...], the first from 0, each to
// the next: as much of each as of the road SOUND_BLEND_M either side of the place lies in it -- half and half where two
// meet, the one falling as the other rises, and a stretch shorter than that never heard whole: a spring passed in
// 100 m comes and goes. Where either of the two has a "blend" of its own, over the shorter: a tunnel's mouth is no border
// of two meadows, and a border of two beside it is faded no further than up to that mouth
function soundStretches(zones, L) {
  const blend = zone => (SOUND_TABLE.zones[zone] || {}).blend || SOUND_BLEND_M, spans = [];
  for (const lap of [-L, 0, L]) zones.forEach(([from, zone], k) => spans.push([from + lap, zone, Math.min(blend(zone), blend(zones[(k || zones.length) - 1][1]))]));
  const fades = spans.map(([from, , wide], i) => [spans[i - 1], spans[i + 1]].reduce((W, by) => (by && by[2] < wide ? Math.min(W, Math.abs(by[0] - from)) : W), wide));
  return s => {
    const at = ((s % L) + L) % L, out = new Map();
    let past = 1; // how much of what is heard lies past where a zone begins: past the next one's beginning never more
    spans.forEach(([, zone], i) => {
      const [from] = spans[i + 1] || [Infinity], W = fades[i + 1] || 1, on = Math.min(past, Math.max(0, (at + W - from) / (2 * W)));
      if (past > on) out.set(zone, (out.get(zone) || 0) + past - on);
      past = on;
    });
    return [...out];
  };
}
// a kids' route: its biomes' zones, and those of the tunnels its road goes through ("through", js/maps.js), from mouth to mouth
function soundBiomeZones({ L, route }) {
  const { biomes, land, through } = SOUND_TABLE;
  let zones = route.biomes.map(b => [b.m, biomes[soundSlug(b.name && b.name.en)] || land.steppe]);
  const lay = (zone, [from, to]) => {
    const [, after] = zones.filter(([m]) => m <= to).pop();
    zones = [...zones.filter(([m]) => m < from), [from, zone], [to, after], ...zones.filter(([m]) => m > to)];
  };
  (route.through || []).forEach(({ k, from, to, tube }) => { if (through[k]) lay(through[k], [from, to]); if (tube) lay(through.tube, tube); });
  return soundStretches(zones, L);
}
// a real route's own zones by its table (audio/zones.js routes "zones"); ridden out and back ("back"), the way back's are
// the way out's from the last to the first
function soundOwnZones({ L, route }, { zones, back }) {
  if (route && route.of) return soundStretches(turnedMetres(L).steps(zones), L); // a ring the other way round (js/reverse.js)
  const home = zones.map(([, zone], k) => [L - (k + 1 < zones.length ? zones[k + 1][0] : L / 2), zone]).reverse();
  return soundStretches(back ? zones.concat(home) : zones, L);
}
// a real route: its own zones where its table has them; else its land by its scenery, and a town's sounds as its
// buildings near the road rise
function soundLandZones(T) {
  const route = T.route, land = SOUND_TABLE.land, base = land[route.scenery] || land.steppe, town = land.built;
  const own = (SOUND_TABLE.routes || {})[baseId(route)];
  if (own && own.zones) return soundOwnZones(T, own);
  const n = Math.max(1, Math.ceil(T.L / SOUND_STEP_M)), counts = new Float32Array(n + 1), o = {}, grid = new Map(), C = 100;
  (route.buildings || []).forEach(b => {
    const c = b.pts.reduce((a, p) => { const q = proj(p[0], p[1], T.origin); a.x += q.x / b.pts.length; a.z += q.z / b.pts.length; return a; }, { x: 0, z: 0 });
    const key = Math.floor(c.x / C) + ',' + Math.floor(c.z / C);
    (grid.get(key) || grid.set(key, []).get(key)).push(c);
  });
  if (grid.size) for (let i = 0; i <= n; i++) {
    sampleAt(T, Math.min(i * SOUND_STEP_M, T.L), o);
    const gx = Math.floor(o.x / C), gz = Math.floor(o.z / C);
    let k = 0;
    for (let dx = -2; dx <= 2; dx++) for (let dz = -2; dz <= 2; dz++) (grid.get((gx + dx) + ',' + (gz + dz)) || []).forEach(c => { if (Math.hypot(c.x - o.x, c.z - o.z) < SOUND_TOWN_R) k++; });
    counts[i] = Math.min(1, Math.max(0, (k - SOUND_TOWN_FROM) / (SOUND_TOWN_FULL - SOUND_TOWN_FROM)));
  }
  // smoothed along the road, so that a house or two coming and going does not stir it
  const half = Math.round(SOUND_TOWN_SMOOTH_M / SOUND_STEP_M), built = new Float32Array(n + 1);
  for (let i = 0; i <= n; i++) { let a = 0, m = 0; for (let j = i - half; j <= i + half; j++) if (j >= 0 && j <= n) { a += counts[j]; m++; } built[i] = a / m; }
  return s => {
    const at = T.L > 0 ? (((s % T.L) + T.L) % T.L) : 0;
    const f = T.L > 0 ? built[Math.min(n, Math.max(0, Math.round(at / SOUND_STEP_M)))] : 0;
    if (!town || f < .01 || town === base) return [[base, 1]];
    return f > .99 ? [[town, 1]] : [[base, 1 - f], [town, f]];
  };
}

// ---- beds: each zone's loops, by day and by night, their gains set as the rider rides ----
// each bed's gain summed by power -- one bed of two zones as loud at their border as inside either, a bed of one zone
// faded at equal power: summed as amplitudes, a bed both zones share came 3 dB up at their border (review, 2026-12-19)
function soundBeds(zones, night, now) {
  const power = new Map(), add = (name, g) => power.set(name, (power.get(name) || 0) + g * g);
  zones.forEach(([z, share]) => {
    const zone = SOUND_TABLE.zones[z];
    if (!zone) return;
    const dark = soundDark(zone, night), g = Math.sqrt(share);
    (zone.day || []).forEach(([name, gain]) => add(name, g * Math.cos(dark * Math.PI / 2) * gain));
    if (dark) zone.night.forEach(([name, gain]) => add(name, g * Math.sin(dark * Math.PI / 2) * gain));
  });
  Sound.layers.forEach((g, name) => add(name, g));
  const want = new Map([...power].map(([name, p]) => [name, Math.sqrt(p)]));
  want.forEach((g, name) => { if (g > .01 && !Sound.beds.has(name) && soundUrl(name)) soundBed(name, now); });
  Sound.beds.forEach((b, name) => {
    const g = want.get(name) || 0;
    if (Math.abs(b.target - g) > .005) { b.gain.gain.setTargetAtTime(g * b.def.gain, now, .5); b.target = g; }
    if (g > .01) b.loud = now;
    else if (now - b.loud > SOUND_KEEP_S) { soundBedStop(b); Sound.beds.delete(name); return; }
    if (b.buf) soundRounds(b, b.gain, now); else soundAskAgain(b, now);
  });
}
// a bed's or a thing's loop's file that failed asked for again while it is wanted: a phone's network blinking as a ride
// started kept the wind out of every zone till its end (review, 2026-12-19)
function soundAskAgain(b, now) {
  if (b.asking || now < (b.askAt || 0)) return;
  b.asking = true;
  soundLoad(b.name).then(buf => { b.buf = buf; b.asking = false; b.askAt = Sound.ctx.currentTime + SOUND_ASK_AGAIN_S; });
}
// a zone's night of its own only where every bed of it can be had (the app's pack come): else the day's round the clock,
// its calls too -- the night's are the pack's
const soundDark = (zone, night) => zone.night && zone.night.every(([name]) => soundUrl(name)) ? night : 0;
function soundBed(name, now) {
  const c = Sound.ctx, b = { name, def: SOUND_TABLE.sounds[name], gain: c.createGain(), buf: null, at: 0, rounds: [], target: 0, loud: now, rate: Sound.scale };
  b.gain.gain.value = 0; b.gain.connect(Sound.bus);
  soundAskAgain(b, now);
  Sound.beds.set(name, b);
}
// A loop's rounds a second ahead, each overlapping the next by SOUND_LOOP_S: the seam faded out as it is faded in, so
// that no codec's padding nor a recording's ends is heard; the first from anywhere in it
// a thing heard at a route's scale plays slower (rate below 1): its rounds as long as it plays, not as its buffer is
function soundRounds(b, out, now) {
  const c = Sound.ctx, pace = b.rate || 1, d = b.buf.duration / pace, x = Math.min(SOUND_LOOP_S, d / 4);
  if (!b.at || b.at < now) b.at = now + .05; // a gap with no tick (a page hidden with no worker): from now, not from then
  b.rounds = b.rounds.filter(r => r.end > now);
  while (b.at < now + 1) {
    const src = c.createBufferSource(), g = c.createGain(), first = !b.rounds.length && !b.started;
    const off = first ? Math.random() * Math.max(0, d - 3 * x) : 0, len = d - off, t0 = b.at;
    src.buffer = b.buf; src.playbackRate.value = pace; src.connect(g); g.connect(out);
    // the first round faded in too: a file come late -- a slow network, one asked for again -- came in at once (review)
    g.gain.setValueCurveAtTime(SOUND_IN, t0, first ? Math.min(SOUND_FIRST_S, x) : x);
    g.gain.setValueCurveAtTime(SOUND_OUT, t0 + len - x, x);
    src.start(t0, off * pace); src.stop(t0 + len + .05);
    src.onended = () => g.disconnect();
    b.rounds.push({ src, end: t0 + len }); b.started = true;
    b.at = t0 + len - x;
  }
}
function soundBedStop(b) {
  b.rounds.forEach(r => { try { r.src.stop(); } catch (e) { /* not started yet, or ended */ } });
  b.rounds = []; b.gain.disconnect();
}

// ---- calls: each zone's now and then, left or right; a flier's crossing from one side to the other ----
function soundSpots(zones, night, now) {
  zones.forEach(([z, share]) => {
    const zone = SOUND_TABLE.zones[z], spots = zone && zone.spots;
    if (!spots || share < SOUND_SPOT_MIN) return;
    const at = Sound.spots.get(z);
    // its first call, and its first again as the rider comes back to it -- a road's villages one after another --, waits:
    // one left over from the last time was called at every village's border
    if (at == null || now - at > spots.every[1]) { Sound.spots.set(z, now + soundRand(spots.every) * Math.random()); return; }
    if (now < at) return;
    Sound.spots.set(z, now + soundRand(spots.every) / share);
    const list = Math.random() < soundDark(zone, night) ? spots.night : spots.day; // none of the day's at night: birds sleep
    if (list && list.length) soundCall(list[Math.floor(Math.random() * list.length)], share);
  });
}
function soundCall(name, share) {
  if (soundCallsFull()) return;
  const def = SOUND_TABLE.sounds[name];
  soundLoad(name).then(buf => {
    const c = Sound.ctx;
    if (!buf || !Sound.riding || soundCallsFull()) return;
    const src = c.createBufferSource(), g = c.createGain(), t0 = c.currentTime + .02, side = Math.random() < .5 ? -1 : 1, pan = side * (.25 + Math.random() * .6);
    const rate = Sound.scale, long = buf.duration / rate; // at the route's scale: Thumbelina's birds as big as a thumb hears them
    src.buffer = buf; src.playbackRate.value = rate; g.gain.value = def.gain * share * (.6 + Math.random() * .4);
    let tail = g;
    if (c.createStereoPanner) {
      const p = c.createStereoPanner(); p.pan.value = pan;
      if (def.fly) { p.pan.setValueAtTime(-pan, t0); p.pan.linearRampToValueAtTime(pan, t0 + long); }
      g.connect(p); tail = p;
    }
    src.connect(g); tail.connect(Sound.bus); src.start(t0);
    const shot = { src, end: t0 + long }; Sound.shots.add(shot);
    src.onended = () => { Sound.shots.delete(shot); tail.disconnect(); if (tail !== g) g.disconnect(); };
  });
}

// ---- things, each where it stands, the loudest there heard: the desktop app's, and the web's animals ----
// A thing (Sound.sources): { at() -> { x, y, z } or null, range: metres it is heard within, ref: metres it is at its
// gain within, gain, loop: a sound it makes all the while, calls: sounds it makes now and then, every: [s, s] between,
// seed: its own, the same on every page }
const SOUND_AT = { x: 0, y: 0, z: 0 }, SOUND_DIR3 = new THREE.Vector3();
function soundPanner(p, ref) {
  const c = Sound.ctx, n = c.createPanner();
  // heard round the head, over it too: by left and right alone (equalpower) a dragon passing over was thrown from one
  // ear to the other at once (the maintainer, 2026-12-19)
  n.panningModel = 'HRTF'; n.distanceModel = 'exponential'; n.refDistance = ref || 8; n.rolloffFactor = SOUND_FALL; n.maxDistance = 20000;
  soundPlace(n, p);
  return n;
}
function soundPlace(n, p) {
  if (n.positionX) { n.positionX.value = p.x; n.positionY.value = p.y; n.positionZ.value = p.z; } else n.setPosition(p.x, p.y, p.z);
}
function soundListen() {
  const l = Sound.ctx.listener, p = camera.position, f = camera.getWorldDirection(SOUND_DIR3);
  if (l.positionX) {
    l.positionX.value = p.x; l.positionY.value = p.y; l.positionZ.value = p.z;
    l.forwardX.value = f.x; l.forwardY.value = f.y; l.forwardZ.value = f.z; l.upX.value = 0; l.upY.value = 1; l.upZ.value = 0;
  } else { l.setPosition(p.x, p.y, p.z); l.setOrientation(f.x, f.y, f.z, 0, 1, 0); }
}
// how loud at d metres of its range: whole within three quarters of it, none at its edge, so none comes in with a jump
const soundEdge = (d, range) => Math.min(1, Math.max(0, (range - d) / (range * .25)));
// How a thing grows louder as the rider comes nearer: 3.9 dB as its distance halves, down to its ref. The open air's own
// 6 dB kept a river under the noise of the rider's own tyres till 20 m off, three seconds away: heard or not heard, not
// growing (the maintainer, 2026-12-24); now it is heard from some 55 m
const SOUND_FALL = .65;
const soundFall = (d, ref) => Math.pow((ref || 8) / Math.max(d, ref || 8), SOUND_FALL);
// The call a thing is in, or was last, at t -- the seconds of the clock every rider shares (js/fairy.js fairySiteNow) --, by
// its seed and by no dice of the page's own: each thing calls in its own time, and riders in one place hear the same of it
// at the same moment, as they see its animal in the same place (the maintainer, 2027-01-02). Call k comes somewhere in the
// first part of its turn, so that two follow each other no sooner than "every"'s least and no later than its most
function soundTurn(s, t) {
  const [least, most] = s.every || SOUND_EVERY, turn = (least + most) / 2, seed = Math.round((s.seed || 0) * 1e6), own = rng(seed)();
  const call = k => { const r = rng(seed ^ Math.imul(k, 0x9E3779B1)); return { k, at: (k + own) * turn + r() * (most - least) / 2, r }; };
  let c = call(Math.floor(t / turn - own));
  if (c.at > t) c = call(c.k - 1);
  return { k: c.k, at: c.at, name: s.calls[Math.floor(c.r() * s.calls.length)], loud: .75 + c.r() * .25, pace: 1 + (c.r() * 2 - 1) * SOUND_VARY };
}
// An animal heard by its size (the maintainer, 2026-12-19: a dragon "a little more than an eagle", and the volcano's
// giants and their leader, four and nine times a dragon, heard nowhere from the road): its sounds carry as much
// further as the square root of how many times its kind's middle size it is, and are as much lower -- a giant's wings
// deep and slow, its roar and its fire heard from the road
function soundBySize(def, a) {
  const size = a.def && a.def.size, kind = size ? (size[0] + size[1]) / 2 : 0, big = kind && a.sc ? a.sc / kind : 1;
  if (!def || Math.abs(big - 1) < .05) return def;
  const far = Math.sqrt(big);
  // its fire lowered half as much: a giant's still roars as a fire (desktop/page/sounds.js fireHow)
  return { ...def, range: def.range * far, ref: (def.ref || 8) * far, rate: (def.rate || 1) / far ** .7, fireRate: (def.rate || 1) / far ** .35 };
}
// A kids' map's animals whose every call is the page's own file -- Kitty Town's cats --, each heard from where it is. On the
// site they were their zone's calls, off to one side of the rider and no cat's (the maintainer, 2027-01-02); the app's
// come with the rest of its things (desktop/page/sounds.js)
function soundAnimals(w) {
  const ours = a => { const def = SOUND_TABLE.animals[a.kind]; return def && def.calls && a.move !== 'sleep' && def.calls.every(soundUrl); };
  return (w.fair ? w.fair.animals : []).filter(ours)
    .map(a => ({ ...soundBySize(SOUND_TABLE.animals[a.kind], a), seed: a.ph, at: () => (a.g.visible ? a.g.position : null) }));
}
const soundAway = p => { const c = camera.position; return Math.hypot(p.x - c.x, p.y - c.y, p.z - c.z); };
// quiet: a hidden page's, whose camera stands where it hid -- its things fade out rather than sound from there
function soundThings(now, quiet) {
  const near = [], t = fairySiteNow() / 1000;
  if (!quiet) Sound.monsters.concat(Sound.sources).forEach(s => {
    const p = s.at(SOUND_AT), d = p ? soundAway(p) : Infinity;
    if (d < s.range) near.push({ d, s, p: { x: p.x, y: p.y, z: p.z }, loud: (s.gain ?? 1) * soundEdge(d, s.range) * soundFall(d, s.ref) });
  });
  near.sort((a, b) => b.loud - a.loud); // by nearness, a volcano's rumble went as ten pools of lava came near
  const kept = new Set();
  let loops = 0;
  near.forEach(({ d, s, p }) => {
    if (s.loop && loops < SOUND_LOOPS && soundUrl(s.loop)) { loops++; kept.add(s); soundLoopAt(s, p, d, now); }
    const call = s.calls && soundTurn(s, t);
    if (!call || call.k <= s.said) return; // each once, whatever the clock is set back by
    s.said = call.k; soundShot(call.name, p, s.gain, s.ref, s, (s.rate || 1) * call.pace, false, call);
  });
  Sound.voices.forEach((v, s) => {
    if (kept.has(s)) return;
    v.gain.gain.setTargetAtTime(0, now, .3);
    if (now - v.heard > SOUND_GONE_S) { soundBedStop(v); v.panner.disconnect(); Sound.voices.delete(s); }
  });
  Sound.shots.forEach(shot => {
    if (!shot.s || !shot.panner) return;
    const p = shot.s.at(SOUND_AT);
    if (p) soundPlace(shot.panner, p);
    // a call as loud as its animal is near all the while: one begun at the range's edge was not heard beside the animal
    if (shot.call) shot.g.gain.setTargetAtTime(p ? shot.loud * soundEdge(soundAway(p), shot.s.range) : 0, now, .05);
  });
}
function soundLoopAt(s, p, d, now) {
  let v = Sound.voices.get(s);
  if (!v) {
    const c = Sound.ctx;
    v = { name: s.loop, def: SOUND_TABLE.sounds[s.loop], gain: c.createGain(), panner: soundPanner(p, s.ref), buf: null, at: 0, rounds: [], heard: now, rate: s.rate || 1 };
    v.gain.gain.value = 0; v.gain.connect(v.panner); v.panner.connect(Sound.bus);
    Sound.voices.set(s, v);
  }
  v.heard = now; soundPlace(v.panner, p);
  v.gain.gain.setTargetAtTime(v.def.gain * (s.gain ?? 1) * soundEdge(d, s.range), now, .3);
  if (v.buf) soundRounds(v, v.gain, now); else soundAskAgain(v, now);
}
// Whether the calls and one-off sounds have all their SOUND_SHOTS playing: a beat of a movement drawn (desktop/page/
// sounds.js beatsDue, bounded by its nearest few) takes none of them -- a dragon's wings filled them, and its beats, a
// roar, a fire or a zone's birds were lost (review, 2026-12-19)
function soundCallsFull() {
  let n = 0;
  Sound.shots.forEach(x => { if (!x.beat) n++; });
  return n >= SOUND_SHOTS;
}
// A sound once, where it is (a dragon's fire, a geyser's burst, an animal's call): heard within its range alone; a beat
// (beat true) whatever the calls are playing; a call (soundTurn's) under way already from where it has got to
function soundShot(name, p, gain, ref, s, rate = 1, beat = false, call = null) {
  const full = () => !beat && soundCallsFull();
  if (!Sound.riding || full() || !soundUrl(name)) return;
  const def = SOUND_TABLE.sounds[name];
  soundLoad(name).then(buf => {
    const c = Sound.ctx, ago = call ? fairySiteNow() / 1000 - call.at : 0, late = ago > SOUND_LATE_S ? ago * rate : 0;
    if (!buf || !Sound.riding || full() || late >= buf.duration) return;
    const src = c.createBufferSource(), g = c.createGain(), panner = soundPanner(p, ref);
    const loud = def.gain * (gain ?? 1) * (call ? call.loud : .75 + Math.random() * .25);
    src.buffer = buf; src.playbackRate.value = rate;
    g.gain.value = !call ? loud : late ? 0 : loud * soundEdge(soundAway(p), s.range);
    src.connect(g); g.connect(panner); panner.connect(Sound.bus); src.start(0, late);
    const shot = { src, g, panner, s, beat, call, loud }; Sound.shots.add(shot);
    src.onended = () => { Sound.shots.delete(shot); g.disconnect(); panner.disconnect(); };
  });
}

// ---- a kids' route's monsters (fairy/monsters.js; audio/zones.js "monsters"), on the web as in the app ----
// What one does is known a round ahead (mnSaid): each moment is heard once, where it is, its sound begun as long before it
// as its file takes to its loudest, by the clock every rider shares as an animal's call is (soundShot), its cry going with
// it. Out of sight, under the ground or the water, it is a thing that sounds where it is ("deep") -- the sea's to a rider
// under the water. From down there all it does is heard lower and quieter
const SOUND_UNDER = { gain: .6, rate: .7 }, SOUND_DEEP_M = 4, SOUND_AHEAD_S = 15; // a moment's file fetched so long before it
const soundUnder = () => camera.position.y < 0;
function soundMonster(M) {
  const def = SOUND_TABLE.monsters[M.kind], a = [], at = p => { [p.x, p.y, p.z] = mnAt(M, M.now, a); return p; };
  const deep = () => M.now && mnAt(M, M.now, a)[3] < -SOUND_DEEP_M && (M.kind === 'land' || soundUnder());
  return { ...def.deep, seed: M.place.seed, M, def, cry: { at, range: def.range }, at: p => (deep() ? at(p) : null) };
}
function soundMoments({ M, def, cry }) {
  const by = soundUnder() ? SOUND_UNDER : { gain: 1, rate: 1 };
  if (M.now) mnSaid(M).forEach(said => {
    const [name, gain, rate] = def[said.say] || [];
    if (!name || said.heard || soundAway(said) >= def.range) return;
    const pace = rate * by.rate, due = said.t - (SOUND_TABLE.sounds[name].peak || 0) / pace;
    if (due > M.now) { if (due < M.now + SOUND_AHEAD_S) soundLoad(name); return; }
    said.heard = true;
    soundShot(name, said, gain * by.gain, def.ref, said.say === 'cry' ? cry : { at: () => said, range: def.range }, pace, true, { at: world.fair.day / 1000 + due, loud: 1 });
  });
}

// ---- a ride's moments: a quiet sound each (audio/zones.js "events"), whenever it comes ----
// A countdown's seconds and the start, a lap, a record, a checkpoint, the finish, a workout's step, a star, a device away
// and back, a snapshot, a calibration's end (js/ride.js rideEvent and the places that tell of the rest): heard over the
// world, never over each other -- one sound once in SOUND_AGAIN_S, a run of stars a sparkle, not a clatter
const SOUND_AGAIN_S = .12;
// moments told together -- in one step of the ride -- are heard as the one that matters most: the finish over its line's
// checkpoint, a lap record over its lap (review, 2026-12-19)
const SOUND_TOGETHER_S = .15;
// a workout's next step over a lap told with it: the one to act on; a ride's start kept over its first step, told a
// frame after it (review, 2026-12-19)
const SOUND_RANK = { finish: 5, planDone: 5, lapRecord: 4, segmentBest: 4, planStep: 4, go: 4, lap: 3, segment: 3, control: 2, crossing: 2, planSoon: 2 };
function soundEvent(type) {
  const name = SOUND_TABLE.events[type], c = Sound.ctx;
  if (!name || !c || !soundVolume()) return;
  c.resume().catch(() => {}); // whatever it reads: a sleep asked for a moment ago reads running till it is done (review)
  const now = c.currentTime, rank = SOUND_RANK[type] || 1, last = Sound.moment;
  Sound.quietAt = now; // woken for it: not put to sleep again under it
  if (now - (Sound.said.get(name) ?? -1) < SOUND_AGAIN_S) return;
  if (last && now - last.at < SOUND_TOGETHER_S) { // told together, in a step or the next
    if (rank <= last.rank) return;
    last.cancelled = true;
    if (last.src) { last.g.gain.setTargetAtTime(0, now, .01); try { last.src.stop(now + .06); } catch (e) { /* ended */ } } // no click
  }
  Sound.said.set(name, now);
  const def = SOUND_TABLE.sounds[name], m = { rank, at: now, src: null, g: null, cancelled: false };
  Sound.moment = m;
  Sound.playing++; // sounding from its asking: its file still coming, the sound is not put to sleep under it
  soundLoad(name).then(buf => {
    if (!buf || !Sound.ctx || m.cancelled) { Sound.playing--; return; }
    const src = c.createBufferSource(), g = c.createGain();
    src.buffer = buf; g.gain.value = def.gain; src.connect(g); g.connect(Sound.ui); src.start();
    m.src = src; m.g = g; Sound.moments++; Sound.last = name;
    src.onended = () => { g.disconnect(); Sound.playing--; };
  });
}
// a ride's moments heard as the ride tells them (js/ride.js rideEvent, through its hooks): each hook kept, the sound after it
// -- but the member's own road's, a lap, a checkpoint, a line crossed, not while another's ride is on the screen: they
// are not said there either (js/watch.js; review)
const WATCHING_UNHEARD = ['lap', 'control', 'crossing'];
Object.keys(SOUND_TABLE.events).forEach(type => {
  const told = rideHooks[type];
  rideHooks[type] = (...args) => { if (told) told(...args); if (!(Watch.who && WATCHING_UNHEARD.includes(type))) soundEvent(type); };
});
// the countdown's last three seconds, a beep each, as its number on the screen changes
function soundCountdown() {
  const k = phase === 'countdown' && typeof cdT === 'number' ? Math.ceil(cdT) : null;
  if (k != null && k !== Sound.count && k >= 1 && k <= 3) soundEvent('count');
  Sound.count = k;
}

// ---- every frame (js/loop.js), and every tick of a hidden page's ----
function soundStopAll() {
  Sound.beds.forEach(soundBedStop); Sound.beds.clear();
  Sound.voices.forEach(v => { soundBedStop(v); v.panner.disconnect(); }); Sound.voices.clear();
  Sound.shots.forEach(shot => { try { shot.src.stop(); } catch (e) { /* ended */ } }); Sound.shots.clear();
  Sound.spots.clear();
}
// The one slider where the member is: in the pause while it is open, else at the bottom right where the screen has room
// for it there -- a computer's --, among a ride's controls (the maintainer, 2026-12-24: in a ride it was the pause's
// alone) and beside Start in the menu (2026-12-25: it jumped from the menu's top corner to a ride's bottom one), else in
// the menu's top corner
function soundSlider() {
  const vol = $('#vol'), low = $('#hud').classList.contains('hidden') ? $('#startVol') : $('#rideVol');
  const slot = !$('#pauseM').classList.contains('hidden') ? $('#pauseVol') : getComputedStyle(low).display !== 'none' ? low : $('#topVol');
  if (vol.parentNode !== slot) slot.appendChild(vol);
}
// the sounds' authors linked from the page's credits line on the web; the app names them in its own Credits (its
// menu), the link leading nowhere there (review, 2026-12-19)
if (window.desktop) $('#attrSounds').classList.add('hidden');
// as the pause and the ride's screen open and shut, whichever way: its button, Space, a ride's end -- and as the window
// is made wider or narrower
['#pauseM', '#hud'].forEach(id => new MutationObserver(soundSlider).observe($(id), { attributes: true, attributeFilter: ['class'] }));
window.addEventListener('resize', soundSlider);
soundSlider();
function soundTick() {
  try { soundStep(); } catch (e) { if (!Sound.fault) { Sound.fault = true; console.warn('sound:', e); } } // the ride drawn on
}
function soundStep() {
  const c = Sound.ctx;
  if (!c) return;
  const v = soundVolume(), now = c.currentTime;
  if (v !== Sound.volume) { Sound.out.gain.setTargetAtTime(v, now, .03); Sound.volume = v; }
  const riding = v > 0 && !!world && SOUND_HEARD.includes(phase);
  if (riding !== Sound.riding) {
    Sound.bus.gain.setTargetAtTime(riding ? 1 : 0, now, SOUND_FADE_S / 3); Sound.riding = riding;
    // the moments' files fetched as a ride starts: the countdown's first beep came a fetch and a decode late (review)
    if (riding) new Set(Object.values(SOUND_TABLE.events)).forEach(soundLoad);
  }
  // a ride heard from its start: the menu's frames put the sound to sleep after Start's touch had woken it (review)
  if (riding && c.state === 'suspended') c.resume().catch(() => {});
  if (world !== Sound.world) { // another ride's world: none of the last one's goes on; heard at its route's scale
    soundStopAll(); Sound.world = world; Sound.monsters = ((world && world.fair && world.fair.monsters) || []).map(soundMonster);
    Sound.scale = world ? ((SOUND_TABLE.routes || {})[baseId(world.T.route)] || {}).scale || 1 : 1;
    if (!Sound.pack) Sound.sources = world ? soundAnimals(world) : [];
  }
  soundCountdown();
  // let go of what nothing has asked for in a while, its memory with it: a bed's and a thing's loop's kept while they play
  const live = new Set([...Sound.voices.values()].map(v => v.name).concat(Object.values(SOUND_TABLE.events))); // a moment's few kept
  Sound.buffers.forEach((e, name) => { if (e.buf && now - e.used > SOUND_DROP_S && !Sound.beds.has(name) && !live.has(name)) Sound.buffers.delete(name); });
  Sound.steps.forEach(step => step(now, riding));
  if (!riding) {
    // no ride heard: its world let go once faded, then no work for the computer -- a moment that comes, a
    // calibration's end in the menu, a touch, wakes it, and it sleeps again SOUND_QUIET_S after
    if (Sound.playing && c.state === 'suspended') c.resume().catch(() => {}); // a moment put to sleep under it, woken
    if (Sound.beds.size || Sound.voices.size) { if (now - Sound.quietAt > SOUND_FADE_S * 2) soundStopAll(); }
    else if (c.state === 'running' && now - Sound.quietAt > SOUND_QUIET_S && !Sound.playing) c.suspend().catch(() => {});
    return;
  }
  Sound.quietAt = now;
  // where the rider in view is (me.s, or the one watched: js/watch.js) -- not their drawn place: a hidden page draws no
  // frame, its rider's drawn place standing where it hid
  const night = Math.min(1, Math.max(0, Sound.night() || 0)), zones = soundZonesAt(world, inView().s);
  soundBeds(zones, night, now);
  soundSpots(zones, night, now);
  if (Sound.monsters.length || Sound.sources.length || Sound.voices.size) {
    if (!document.hidden) { soundListen(); Sound.monsters.forEach(soundMoments); }
    soundThings(now, document.hidden);
  }
}
// what is heard now, for the tests: the beds with their gains, the calls and things sounding
function soundState() {
  const beds = {};
  Sound.beds.forEach((b, name) => { beds[name] = Math.round(b.target * 1000) / 1000; });
  return { ctx: Sound.ctx ? Sound.ctx.state : null, riding: !!Sound.riding, beds, shots: Sound.shots.size, things: Sound.voices.size, moments: Sound.moments, last: Sound.last };
}
