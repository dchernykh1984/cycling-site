// The app's own sounds (the maintainer, 2026-12-19, tmp/tasks.txt task 25): what the web does not hear. The page
// plays a ride's zones by day (trainer/.../audio/sound.js); here a zone's night beds come in by the sky's clock, and
// each thing on the map sounds where it stands -- a kids' map's animals by their kinds, a dragon's wings and its
// fire as it breathes it, a geyser as it bursts, a windmill, lava pools and fumaroles, a pond, a river and the
// volcano, a real map's rivers along their OpenStreetMap ways -- and the trees rustle as loud as the wind and as
// many of them as stand round the camera; a dragon's or a butterfly's wings and a windmill's sails beat by beat as
// they are drawn; and the rider's own tyres roll as fast as the wheels turn, each bike's own. What each says is the
// page's table (audio/zones.js "animals", "things" and "tyres"); the files come in the sounds pack, asked for each
// ride with the volume up: a thing whose sound has not come yet is silent, as on the web.
import { lookOf, SEA_FROM_M } from './streams.js';

const TREES_CELL_M = 20, TREES_NEAR_M = 40, TREES_FULL = 25; // the trees counted round the camera, as many as rustle fully
const RIVER_EVERY_M = 4; // a river's nearest point found again once the camera has moved this far
const POND_FROM_M = 10; // a pond as small as a geyser's foot is no pond
const WAYS_MEET_M = 1; // two ways of a river whose ends are this close meet there
// A movement's beats as it is drawn (the maintainer, 2026-12-19: a dragon's wings and their sound out of step): a wing
// turned over once it is back BEAT_TURN of its swing from its turn; its swing forgotten by BEAT_FORGET a stroke as it
// beats smaller; the BEATS_NEAR loudest beating things heard at once -- four dragons' wings, each in its own step,
// beat as none of them did (review, 2026-12-19) --, each coming in and going out over HEAR_S as it gains or loses its
// place: cut at full loudness, a flock's wings came and went in jumps (the maintainer, 2026-12-19)
const BEAT_TURN = 0.15, BEAT_FORGET = 0.9, BEATS_NEAR = 2, HEAR_S = 2;
const SAILS = 4; // a windmill's

// How much of the night it is, 0 by day and 1 at night, by the sky's light (sky.js lightOf): the dusk's glow counts as
// some day, so that the day's birds fall quiet and the night's crickets come in as the light goes
export function nightOf(light) {
  return light ? Math.min(1, Math.max(0, 1 - Math.max(light.day, light.dusk * 0.4))) : 0;
}

// The trees' rustle's share: as the wind blows (a breath of it when none is set) and as many trees stand near
export function leavesShare(windMs, trees) {
  const wind = Math.min(1, Math.max(0.15, (windMs || 0) / 8));
  return wind * Math.min(1, trees / TREES_FULL);
}

// The point of a line ([[x, z], ...]) nearest to (x, z): { x, z, d }
export function nearestOnLine(line, x, z) {
  let best = { x: line[0][0], z: line[0][1], d: Infinity };
  for (let i = 0; i + 1 < line.length; i++) {
    const [ax, az] = line[i], [bx, bz] = line[i + 1], dx = bx - ax, dz = bz - az, l2 = dx * dx + dz * dz;
    const t = l2 ? Math.min(1, Math.max(0, ((x - ax) * dx + (z - az) * dz) / l2)) : 0, px = ax + dx * t, pz = az + dz * t;
    const d = Math.hypot(x - px, z - pz);
    if (d < best.d) best = { x: px, z: pz, d };
  }
  return best;
}

// A river's ways joined where they meet end to end, into one line each: { line: [[x, z], ...], w } -- the widest's
// width. OpenStreetMap splits a river into ways, and each was heard as a river of its own, two voices where they met
// (review, 2026-12-19). A tributary meets it mid-way or a third at a joint: a stream of its own, heard as one
export function joinedWays(ways) {
  const out = ways.map(w => ({ line: w.line.slice(), w: w.w })), last = l => l[l.length - 1];
  const meet = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) <= WAYS_MEET_M;
  for (let joined = true; joined;) {
    joined = false;
    for (let i = 0; i < out.length && !joined; i++) for (let j = i + 1; j < out.length && !joined; j++) {
      const a = out[i].line, b = out[j].line;
      let line = null;
      if (meet(last(a), b[0])) line = a.concat(b.slice(1));
      else if (meet(last(b), a[0])) line = b.concat(a.slice(1));
      else if (meet(last(a), last(b))) line = a.concat(b.slice(0, -1).reverse());
      else if (meet(a[0], b[0])) line = a.slice().reverse().concat(b.slice(1));
      if (line) { out[i] = { line, w: Math.max(out[i].w, out[j].w) }; out.splice(j, 1); joined = true; }
    }
  }
  return out;
}

// Where a kids' biome's river runs past the road at s metres: { s, off } -- its stretch from 30 m into the biome to 30 m
// before its end, on its side till it crosses the road and on the other side after (js/fairy.js fairyInRiver). s is the
// ride's, counting on over its laps, L the loop's length: a lap past the first heard its river 1 km off (review)
export function riverPlace(river, from, to, s, L = Infinity) {
  const at = Math.min(to - 30, Math.max(from + 30, Number.isFinite(L) ? ((s % L) + L) % L : s));
  return { s: at, off: river.cross != null && at >= from + river.cross ? -river.off : river.off };
}

// How high an animal's wing stands as it is drawn: its model's wing tip where the app draws one (dragons.js sets
// a.wing), else the web's figure's left wing, turned up about its body (js/fairy.js fairyPose); null for a figure
// without wings
export function wingUp(a) {
  if (a.wing) return a.wing();
  const parts = a.g.userData.parts, w = parts && parts.wingL;
  return w ? w.rotation.z : null;
}

// A wing's beats from how high it stands, frame by frame (st: its own state, {} at first; dt: seconds since the last
// frame; lead: seconds from its sound's start to its loudest, at its pace): 'down' timed for its whoosh to be loudest
// mid-way down its stroke, where the wing is quickest, 'up' the same on its way up, null between -- told at the turn,
// a slow figure's whoosh came a quarter of a second early and a butterfly's at the bottom (review, 2026-12-19). A
// stroke is told by its turn, once the wing is back BEAT_TURN of its swing (a wiggle within a stroke is none); its
// middle lies half the wing's swing on, reached as fast as the wing goes: its beat starts lead before, or at once if
// that has gone by -- a stroke that turns back short of it, a hitch, is none, and the full stroke after it is still
// heard: judged by the half-stroke before, it was not (review, 2026-12-19). Its swing is learnt from its strokes
export function wingBeat(st, up, dt = 0, lead = 0) {
  if (st.top == null) { Object.assign(st, { top: up, low: up, rising: true, most: 0, was: up, due: null }); return null; }
  const v = dt > 0 ? (up - st.was) / dt : 0;
  st.was = up;
  if (st.rising ? up >= st.top : up <= st.low) { if (st.rising) st.top = up; else st.low = up; }
  else if (st.rising ? up <= st.top - BEAT_TURN * st.most : up >= st.low + BEAT_TURN * st.most) {
    st.most = Math.max(st.top - st.low, st.most * BEAT_FORGET);
    st.due = st.most > 0 ? { beat: st.rising ? 'down' : 'up', mid: st.rising ? st.top - st.most / 2 : st.low + st.most / 2 } : null;
    if (st.rising) { st.rising = false; st.low = up; } else { st.rising = true; st.top = up; }
  }
  if (!st.due) return null;
  const { beat, mid } = st.due, past = beat === 'down' ? mid - up : up - mid, speed = beat === 'down' ? -v : v;
  if (past < 0 && !(speed > 0 && -past / speed <= lead)) return null;
  st.due = null;
  return beat;
}

// A windmill's beats as its sails turn (turned: radians gone round, on and on; speed: radians a second; lead: seconds
// from its whoosh's start to its loudest): 'sail' as one sweeps past the bottom -- its whoosh begun lead before, at its
// loudest as it passes -- and 'creak' once a turn
export function sailBeat(st, turned, speed, lead = 0) {
  const sail = Math.floor((turned + lead * speed) / (2 * Math.PI / SAILS)), round = Math.floor(turned / (2 * Math.PI));
  const out = [];
  if (st.sail != null && sail !== st.sail) out.push('sail');
  if (st.round != null && round !== st.round) out.push('creak');
  st.sail = sail; st.round = round;
  return out;
}

// The beats of what sounds as it moves -- a flier's wings, a windmill's sails --, as they are drawn this frame: the
// BEATS_NEAR loudest within their ranges heard -- by how loud each would be, at its gain within its ref and quieter
// past it as far again --, each one's share coming in or going out over HEAR_S as it gains or loses its place, none
// while the sound sleeps (awake false); shoot(source, sound, share, metres off). dt: the frame's seconds; each source's lead its sound's start to its loudest; late the seconds the
// sound's way out adds -- a Bluetooth headset's tenth or quarter of a second, heard after the wing it marks (review);
// a stroke's beat comes no earlier than its turn is told, a quick wing's delay made up only in part.
// One out of range or not drawn starts over as it comes back, and so does a wing whose model has come in place of its
// figure: its swing was learnt in another measure (review, 2026-12-19)
export function beatsDue(sources, cam, awake, shoot, dt = 0, late = 0) {
  const heard = [];
  for (const s of sources) {
    if (!s.wing && !s.sails) continue;
    const p = s.at({}), d = p ? Math.hypot(p.x - cam.x, p.y - cam.y, p.z - cam.z) : Infinity;
    const from = s.animal ? s.animal.wing : undefined;
    if (!(d < s.range)) { s.beat = null; s.hear = undefined; continue; }
    if (s.beat && s.beat.from !== from) s.beat = null;
    s.beat ||= { from };
    let got = [];
    if (s.sails) got = sailBeat(s.beat, s.sails.turned(), s.sails.speed, (s.lead || 0) + late).map(k => [s[k], 1]);
    else {
      const up = s.wing(), beat = up == null ? null : wingBeat(s.beat, up, dt, (s.lead || 0) + late);
      if (beat === 'down') got = [[s.flap, 1]];
      else if (beat === 'up' && s.up) got = [[s.flap, s.up]];
    }
    const ref = s.ref || 8;
    heard.push({ s, d, got, level: (s.gain ?? 1) * ref / Math.max(d, ref) });
  }
  // the loudest beating things, whether or not each beats this very frame: a quieter one waits its turn among them,
  // one come into range taking its place at once -- its range's edge brings it in softly
  heard.sort((x, y) => y.level - x.level).forEach(({ s, d, got }, k) => {
    const want = k < BEATS_NEAR ? 1 : 0, was = s.hear ?? want;
    s.hear = want > was ? Math.min(want, was + dt / HEAR_S) : Math.max(want, was - dt / HEAR_S);
    if (awake && s.hear > 0.02) got.forEach(([name, share]) => shoot(s, name, share * s.hear, d));
  });
}

// A thing's sound at a route's scale (audio/zones.js "routes"; the maintainer, 2026-12-19): on Thumbelina's, a rider a
// thumb tall hears a bee as a big thing -- lower and slower by the scale, heard from as many times as far
export function scaled(def, scale = 1) {
  if (scale === 1) return def;
  return { ...def, rate: (def.rate || 1) * scale, range: def.range / scale, ref: (def.ref || 8) / scale, ...(def.fireRate ? { fireRate: def.fireRate * scale } : {}) };
}

// An animal heard by its size (the maintainer, 2026-12-19: a dragon "a little more than an eagle", and the volcano's
// giants and their leader, four and nine times a dragon, heard nowhere from the road): its sounds carry as much
// further as the square root of how many times its kind's middle size it is, and are as much lower -- a giant's wings
// deep and slow, its roar and its fire heard from the road
export function bySize(def, a) {
  const size = a.def && a.def.size, kind = size ? (size[0] + size[1]) / 2 : 0, big = kind && a.sc ? a.sc / kind : 1;
  if (!def || Math.abs(big - 1) < 0.05) return def;
  const far = Math.sqrt(big);
  // its fire lowered half as much: a giant's still roars as a fire (fireHow)
  return { ...def, range: def.range * far, ref: (def.ref || 8) * far, rate: (def.rate || 1) / far ** 0.7, fireRate: (def.rate || 1) / far ** 0.35 };
}

// An animal's sound, or null for one that says nothing -- a sleeper, a kind with no sound in the table. Its loop all
// the while it is seen: a bee's buzz as it flutters, a snail's squelch as it crawls; a flier's wings beat by beat as
// they are drawn (wingUp; a dragon flies or sleeps); its calls now and then
export function animalSource(a, def) {
  if (!def || a.move === 'sleep') return null;
  return { ...def, animal: a, at: () => (a.g.visible ? a.g.position : null), ...(def.flap ? { wing: () => wingUp(a) } : {}) };
}

// The mesh whose instances are where a stretch's plants of a kind that sounds stand, or null: its kind the stretch's own
// (js/fairy.js) -- the app swaps a fire field's lava pools and fumaroles for meshes of its own, which carry none -- and
// its first mesh alone: a plant drawn in parts has a mesh a part, and was heard once a part (review, 2026-12-19)
export function soundingChunk(chunk, kinds) {
  return kinds[chunk.kind] ? chunk.meshes.find(m => m.isInstancedMesh) || null : null;
}

// The sounds pack asked for once a ride with the volume up -- none of its 4 MB for a member who never raises it --,
// again the next ride (one offline, or a download that failed its check, tried then: main.js), and its files asked for
// anew once it has come (done). A ride is its rider: a ride on the same route keeps its world (review, 2026-12-19)
export function packAsker(fetchPack, done) {
  let askedFor = null;
  return (rider, volume) => {
    if (!rider || rider === askedFor || volume <= 0) return;
    askedFor = rider;
    fetchPack().then(done, () => {});
  };
}

// The trees in cells of TREES_CELL_M, by their trunks' places: a Map of 'x,z' cells to counts. On high the app puts
// away the web's trunks near the camera where its own trees stand, zeroed (trees.js), and keeps their places in
// userData.plain: read from the matrices, every tree round a world's first frame was counted at the map's origin, and
// the leaves fell silent near the start (review, 2026-12-19). Both the web's woods' trunks and the planted kinds'
// (js/roadside.js 'stems'); of anything else drawn, none
export function treeCells(trunks, cells = new Map()) {
  if (!trunks.isInstancedMesh || (trunks.name !== 'trunks' && trunks.name !== 'stems')) return cells;
  const a = trunks.userData.plain || trunks.instanceMatrix.array;
  for (let i = 0; i < trunks.count; i++) {
    const key = Math.floor(a[16 * i + 12] / TREES_CELL_M) + ',' + Math.floor(a[16 * i + 14] / TREES_CELL_M);
    cells.set(key, (cells.get(key) || 0) + 1);
  }
  return cells;
}

// How many trees stand within TREES_NEAR_M of (x, z), by the cells round it: the square's count as the circle's
export function treesNear(cells, x, z) {
  const r = Math.ceil(TREES_NEAR_M / TREES_CELL_M), gx = Math.floor(x / TREES_CELL_M), gz = Math.floor(z / TREES_CELL_M);
  let n = 0;
  for (let dx = -r; dx <= r; dx++) for (let dz = -r; dz <= r; dz++) n += cells.get((gx + dx) + ',' + (gz + dz)) || 0;
  return n * Math.PI * TREES_NEAR_M * TREES_NEAR_M / ((2 * r + 1) * TREES_CELL_M) ** 2;
}

// A dragon's fire as it breathes it, a geyser's burst as it rises: each once as it starts, where it is, within its
// range of the camera -- a fire's its own, fireHow --, and none while the sound sleeps (awake false); shoot(source,
// sound, place, { ref: metres within which it is at its gain, range, rate, d: how far it is }) plays it, as handed --
// a ref put together by the caller went untested (review) --, softer toward its range's edge as a call is. A breath
// begun out of range is not heard as the rider comes near: its start was
export function shotsDue(sources, cam, awake, shoot) {
  const away = p => Math.hypot(p.x - cam.x, p.y - cam.y, p.z - cam.z);
  sources.forEach(s => {
    if (s.animal && s.animal.fire) {
      const on = s.animal.fire.visible && s.animal.g.visible;
      if (on && !s.firing && awake) {
        const how = fireHow(s), d = away(s.animal.g.position);
        if (d < how.range) shoot(s, s.fire, s.animal.g.position, { ...how, d });
      }
      s.firing = on;
    } else if (s.geyser) {
      const up = (s.geyser.userData.burst || 0) > 0.05;
      if (up && !s.bursting && awake) {
        const p = s.at(), d = away(p);
        if (d < s.range) shoot(s, s.burst, p, { ref: s.ref, range: s.range, rate: s.rate || 1, d });
      }
      s.bursting = up;
    }
  });
}

// How a dragon's fire is heard (the maintainer, 2026-12-19: "the flame should be much louder" -- the volcano's leader's
// was not heard, or not told for a flame, from a road 0.7 to 1.7 km off it): at its gain within "fireRef" times the
// dragon's own ref, heard within "fireRange" times its range -- the volcano's side of the loop; as far as its ref, the
// leader's roar every 9 s reached the start and the dark forest, the whole loop (review) --, and lowered by its size
// half as much as its wings and roar (bySize's fireRate, at a route's scale as the rest): lowered as they are, it came
// 1.1 octaves down, 6 s of hum for a 2.6 s flame -- now a fire's roar of some 4 s, its tail still a second past it
export function fireHow(s) {
  return { ref: (s.ref || 8) * (s.fireRef || 1), range: s.range * (s.fireRange || 1), rate: s.fireRate ?? s.rate ?? 1 };
}

// The rider's own tyres at kmh (the maintainer, 2026-12-21; audio/zones.js "tyres"): the loops played as much faster
// as the speed is to the table's "at" -- the road's grain and the knobs' beat come as much faster --, the rustle as
// loud as that to the power "louder" times "gain", no louder past "top" (a descent's tyres set the world's limiter
// ducking every other sound, review), and the knobs' buzz falling faster still below "at" ("slow"): at 10 km/h it
// hummed like a motor, too loud for a tyre that slow. Still, it is silent
export function tyreAt(kmh, T) {
  const v = Math.max(0, kmh || 0) / T.at, loud = T.gain * Math.min(v, T.top / T.at) ** T.louder;
  return { rate: v, rustle: loud, buzz: loud * Math.min(1, v) ** T.slow };
}

export function startSounds(sky) {
  if (typeof Sound === 'undefined' || typeof SOUND_TABLE === 'undefined') return null;
  Sound.night = () => nightOf(sky.light());
  Sound.pack = file => window.desktop.asset('sounds', file);
  let built = null, trees = null;
  const askPack = packAsker(() => window.desktop.fetchPacks(['sounds']), () => Sound.urls.clear());
  const things = SOUND_TABLE.things, animals = SOUND_TABLE.animals;
  // a thing standing still: its place once
  const still = (def, x, y, z, extra) => { const p = { x, y, z }; return { ...def, ...extra, at: () => p }; };
  function sourcesOf(w) {
    const out = [], T = w.T, route = T.route, fair = w.fair, o = {}, own = (SOUND_TABLE.routes || {})[baseId(route)] || {};
    const scale = own.scale || 1, heard = { ...animals, ...(own.animals || {}) };
    if (fair) {
      fair.animals.forEach(a => { const s = animalSource(a, bySize(heard[a.kind], a)); if (s) out.push(s); });
      // a pond fizzes as it is drawn, lemonade or water, each its own -- its biome's other pond is not (review)
      fair.ponds.forEach(pd => {
        if (pd.nohome || pd.r < POND_FROM_M) return;
        out.push(still(pd.drink === 'lemonade' ? things.lemonade : things.pond, pd.x, pd.water, pd.z));
      });
      route.biomes.forEach((b, k) => {
        if (!b.river || b.river.w >= SEA_FROM_M) return; // an island's sea is its zone's waves
        // its colour read as the drawing reads it, chocolate where it names none (js/fairy.js, streams.js)
        const from = b.m, to = k + 1 < route.biomes.length ? route.biomes[k + 1].m : T.L, choc = lookOf(new THREE.Color(b.river.c || '#5d3a1a').getHex()) === 'chocolate';
        out.push({ ...(choc ? things.chocolate : things.river), at: p => {
          const r = riverPlace(b.river, from, to, inView().s, T.L); // by the rider in view (js/watch.js)
          sampleAt(T, r.s, o); p.x = o.x + o.rx * r.off; p.y = o.y; p.z = o.z + o.rz * r.off;
          return p;
        } });
      });
      fair.chunks.forEach(c => {
        const m = soundingChunk(c, things), def = things[c.kind], M = new THREE.Matrix4(), P = new THREE.Vector3();
        if (m) for (let i = 0; i < m.count; i++) { m.getMatrixAt(i, M); P.setFromMatrixPosition(M); out.push(still(def, P.x, P.y, P.z)); }
      });
    }
    scenery.traverse(g => {
      const P = new THREE.Vector3();
      if (g.name === 'geyser') { g.getWorldPosition(P); out.push(still(things.geyser, P.x, P.y + 1, P.z, { geyser: g })); }
      else if (g.name === 'windmill') { g.getWorldPosition(P); out.push(still(things.windmill, P.x, P.y + 8, P.z, { sails: g.userData.sails })); }
      else if (g.userData.volcano) { g.getWorldPosition(P); out.push(still(things.volcano, P.x, P.y + g.userData.volcano.h * 0.6, P.z)); }
    });
    // a real map's rivers, along their ways joined: each heard from its point nearest the camera, found again as it
    // moves
    const ways = (route.water || []).filter(wt => !wt.area && wt.pts && wt.pts.length >= 2)
      .map(wt => ({ line: wt.pts.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x, q.z]; }), w: wt.w || 4 }));
    joinedWays(ways).forEach(({ line, w }) => {
      let seen = null, near = null;
      out.push({ ...things.river, gain: things.river.gain * Math.min(1.2, Math.max(0.4, w / 8)), at: p => {
        const c = camera.position;
        if (!seen || Math.hypot(c.x - seen.x, c.z - seen.z) > RIVER_EVERY_M) { seen = { x: c.x, z: c.z }; near = nearestOnLine(line, c.x, c.z); }
        p.x = near.x; p.y = c.y - 3; p.z = near.z;
        return p;
      } });
    });
    // a beat's sound started its lead before the moment it marks: its loudest (audio/zones.js "peak") at its pace
    const peak = name => (SOUND_TABLE.sounds[name] || {}).peak || 0;
    return out.map(s => scaled(s, scale)).map(s => (s.flap || s.sail ? { ...s, lead: peak(s.flap || s.sail) / (s.rate || 1) } : s));
  }
  // the trees in cells, counted round the camera as it goes, in as many pieces as a route's land has
  function treesOf() {
    const cells = new Map();
    if (scenery) scenery.traverse(o => treeCells(o, cells));
    return (x, z) => treesNear(cells, x, z);
  }
  // the tyres of the bike chosen: its loops through its body's filter and the ear's, into the world's sound -- heard as
  // the ride is, faded with it --, each step of the ride's sound, a hidden page's ticks too (a window covered in a group
  // ride rolled on at the speed it had when it was covered, review); each file asked for till it has come, as a bed's
  // is (the pack comes a few seconds into a ride)
  let tyre = null;
  function tyreVoice(kind) {
    const T = SOUND_TABLE.tyres, bike = T.bikes[kind], c = Sound.ctx, body = c.createBiquadFilter(), ear = c.createBiquadFilter();
    body.type = 'peaking'; [body.frequency.value, body.Q.value, body.gain.value] = bike.body;
    ear.type = 'lowpass'; ear.frequency.value = T.ear; ear.Q.value = -3.01; // a lowpass's Q is in dB: Butterworth's
    body.connect(ear); ear.connect(Sound.bus);
    const layers = [['rustle', bike.rustle], ['buzz', bike.buzz]].filter(([, name]) => name)
      // each at its sound's gain in the table, as a bed is (review: the table's gain was read by nothing)
      .map(([part, name]) => ({ part, name, loud: SOUND_TABLE.sounds[name].gain, buf: null, asking: false, askAt: 0, src: null, g: null, rate: -1, gain: -1 }));
    return { kind, body, ear, layers };
  }
  // a layer's loop, from anywhere in it, between its margins (whatever the MP3 adds at its ends); silent till its step
  // fades it in
  function tyreStart(l, T, at) {
    const c = Sound.ctx, src = c.createBufferSource(), g = c.createGain();
    src.buffer = l.buf; src.loop = true; src.loopStart = T.margin; src.loopEnd = T.margin + T.period;
    src.playbackRate.value = Math.max(0.01, at.rate); g.gain.value = 0;
    src.connect(g); g.connect(tyre.body);
    src.start(0, T.margin + Math.random() * T.period);
    l.src = src; l.g = g;
  }
  function tyreStop(v) {
    v.layers.forEach(l => { if (l.src) { try { l.src.stop(); } catch (e) { /* ended */ } l.g.disconnect(); } });
    v.ear.disconnect();
  }
  function tyres(now, heard) {
    const T = SOUND_TABLE.tyres;
    if (!T) return;
    if (!heard) { // no ride heard: silent with the world, faded in again as the next rolls -- a ride ended at speed was
      // heard again for a moment at the next one's countdown (review)
      if (tyre) tyre.layers.forEach(l => { if (l.src && l.gain >= 0) { l.g.gain.setTargetAtTime(0, now, 0.05); l.gain = l.rate = -1; } });
      return;
    }
    const kind = T.bikes[settings.bikeType] ? settings.bikeType : 'road';
    if (!tyre || tyre.kind !== kind) { if (tyre) tyreStop(tyre); Sound.tyre = tyre = tyreVoice(kind); } // told to the smoke test
    // the tyres of the rider in view (js/watch.js): one's own a pause stands still -- rolled on, they were heard (review)
    const rolling = inView(), at = tyre.at = tyreAt(rolling === me && paused ? 0 : rolling.v * 3.6, T);
    tyre.layers.forEach(l => {
      if (!l.src) { // asked for till it comes, then played on whatever its asking says after
        if (!l.buf) { soundAskAgain(l, now); return; }
        tyreStart(l, T, at);
      }
      const gain = at[l.part] * l.loud;
      if (Math.abs(at.rate - l.rate) < 0.003 && Math.abs(gain - l.gain) < 0.003) return; // no news
      // a file come while the bike rolls faded in, as a bed's first round is: it came in at once (review)
      const first = l.gain < 0;
      l.rate = at.rate; l.gain = gain;
      l.src.playbackRate.setTargetAtTime(Math.max(0.01, at.rate), now, 0.05);
      l.g.gain.setTargetAtTime(gain, now, first ? SOUND_FIRST_S / 3 : 0.05);
    });
  }
  Sound.steps.push(tyres);
  let treesAt = 0;
  function frame(dt) {
    if (!world || !scenery) return;
    if (world !== built) {
      built = world; Sound.sources = sourcesOf(world); trees = treesOf();
    }
    askPack(me, soundVolume());
    // a dragon's fire follows it as it flies; a geyser's burst stands where it rose
    shotsDue(Sound.sources, camera.position, !!Sound.ctx, (s, name, p, how) => soundShot(name, p, s.gain * soundEdge(how.d, how.range), how.ref, s.animal ? s : null, how.rate));
    // a wing's beat, a sail's sweep, as they are drawn: following a flier as it flies, softer toward its range's edge
    // as a call is -- coming in with a jump at it (review) --, started as much earlier as the sound's way out is late,
    // a frame of it the picture's own way to the screen
    const late = Math.max(0, ((Sound.ctx && Sound.ctx.outputLatency) || 0) - 1 / 60);
    beatsDue(Sound.sources, camera.position, !!Sound.ctx, (s, name, share, d) => {
      soundShot(name, s.at({}), s.gain * share * soundEdge(d, s.range), s.ref, s.animal ? s : null, s.rate, true);
    }, dt, late);
    // the trees' rustle, its count taken a few times a second
    const leaves = things.leaves;
    if (leaves && trees && ++treesAt % 10 === 0) {
      const c = camera.position, wind = typeof rideWind !== 'undefined' && rideWind ? rideWind.ms : 0;
      Sound.layers.set(leaves.bed, leaves.gain * leavesShare(wind, trees(c.x, c.z)));
    }
  }
  // a fault here never stops the ride drawing, as the page's own sound's never does (soundTick): told once (review)
  appHooks.frame.push(dt => { try { frame(dt); } catch (e) { if (!Sound.fault) { Sound.fault = true; console.warn('sound:', e); } } });
}
