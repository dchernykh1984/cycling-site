// Street lamps at night in the app (issue #618, FR-DSK-032): where the map has them (OpenStreetMap's, the map's
// "lamps"), and lanterns along a kids' route. Lit by themselves at night, or always, or never, as the setup says before
// a ride (the maintainer, 2026-12-12). Drawn on medium and high; low is the web's scenery.
import { asLight } from './glow.js';
import { lampLit, lampPoolUniforms, nearestPools } from './lamplight.js';

export const LAMP_MODES = ['auto', 'on', 'off'];
// how brightly the lamps glow, 0 to 1: by the night on auto, full when on, none when off
export const lampGlow = (mode, night) => (mode === 'on' ? 1 : mode === 'off' ? 0 : night);
// pool: half a street lamp's pool of light across, metres -- wide enough for the lamps of a lit street, 25 m apart
// side to side, to light its whole road with no dark stretch between them. rim: a post past the wall of a cutting; over:
// its head over the land there, at the least
const LAMP = { metal: 0x4a4f55, pole: 8.5, sunk: 1.5, arm: 1.6, pool: 14, near: 6, light: 26, every: 1000, side: 1.5, apart: 0.8, parapet: 0.3, rim: 0.8, over: 4, past: 20, pastStep: 2, meet: 8 };
// flowers in four baskets hung round a post, from the road's level: metres up and out, their colour the lit stretch's own
const basketsOf = colour => [[0.6, 0], [-0.6, 0], [0, 0.6], [0, -0.6]].flatMap(([x, z]) => [['ball', colour, x, 3.55, z, 0.38, 0.75], ['post', 0x53663a, x, 0, z, 0.14, 0.34, 3.15, 3.5]]);
const LANTERN = { step: 45, side: 2.5, pool: 5.4 };
const HEAD_DAY = 0x8a8f94, HEAD_NIGHT = 0xffe0a8;
// what a pool of light lies on besides the land: by the meshes' names (lamplight.js lights them where it falls) -- looked
// for anew each second, as the nearest pools are: the shoulders' and the side roads' materials are put in later, in
// their own hooks (surfaces.js, sideroads.js), and a pool once missed them along the pavement (review, 2026-12-19)
const LIT_GROUND = new Set(['land', 'road', 'shoulders', 'fills', 'onward', 'onward shoulders', 'median', 'roads', 'roadBanks', 'side banks', 'turning circle', 'path', 'lawn', 'grounds']);
// the pools lit: the nearest a point this far ahead of the camera, so that they lie where it looks, not half behind it
const POOLS_AHEAD_M = 300;
// A kids' route's lanterns, each route its own (the maintainer, 2026-12-13: beautiful ones, in the route's style): a
// candy cane with a sweet for its light, a post with an iron cage and a flame in it by the dragons, a flower's bell
// on its stem among the cats' flowers, a toadstool whose cap glows in Thumbelina's grass, a ship's lantern on a post of
// driftwood by the Sea of Monsters, a lamp post with a globe round the world -- and on a kids' route that names none.
export const LANTERNS = { 'candy-kingdom': 'candy', 'dragon-volcano': 'torch', 'flower-kitties': 'flower', thumbelina: 'toadstool', 'sea-of-monsters': 'ship', 'around-the-world': 'globe' };
export const lanternOf = id => LANTERNS[id] || 'globe';
// What a lantern is made of, its foot at 0 on the road's level, the road towards +x, metres. Each part
// [shape, colour, x, y, z, ...] -- 'post' [.., bottom radius, top radius, from, to], 'ball' [.., radius, squash],
// 'cone' [.., radius, height], 'box' [.., wide, tall, deep], 'arc' [.., radius, tube, share of a turn, lying over
// towards the road] -- body lit by the day, glow its own light: its colour by day and at night. at: where its light is.
const POST_DOWN = -3; // a post goes on into the ground: the land beside a road is not at the road's level
const stripes = (from, to, n, r, a, b) => Array.from({ length: n }, (_, i) => ['post', i % 2 ? a : b, 0, 0, 0, r, r, from + (to - from) * i / n, from + (to - from) * (i + 1) / n]);
export const LANTERN_LOOKS = {
  candy: {
    at: [0.5, 2.85], glow: [0xff7ab8, 0xffd0ea],
    body: [['post', 0xffffff, 0, 0, 0, 0.075, 0.075, POST_DOWN, 0], ...stripes(0, 3.2, 10, 0.075, 0xffffff, 0xe53935), ['arc', 0xe53935, 0.25, 3.2, 0, 0.25, 0.075, 0.5]],
    lit: [['ball', 0, 0.5, 2.85, 0, 0.22, 1], ['ball', 0, 0.5, 3.1, 0, 0.07, 1]],
  },
  torch: {
    at: [0.5, 2.7], glow: [0xff9a3c, 0xffc878],
    body: [['post', 0x6b4a2e, 0, 0, 0, 0.1, 0.085, POST_DOWN, 3.1], ['box', 0x5a3c24, 0.27, 3, 0, 0.6, 0.08, 0.08], ['box', 0x5a3c24, 0.16, 2.8, 0, 0.3, 0.06, 0.06, -0.8],
      ['cone', 0x2b2b30, 0.5, 3.0, 0, 0.21, 0.16], ['post', 0x2b2b30, 0.5, 0, 0, 0.17, 0.17, 2.46, 2.5],
      ...[[1, 1], [1, -1], [-1, 1], [-1, -1]].map(([i, j]) => ['box', 0x2b2b30, 0.5 + i * 0.12, 2.71, j * 0.12, 0.025, 0.42, 0.025])],
    lit: [['cone', 0, 0.5, 2.68, 0, 0.09, 0.3], ['ball', 0, 0.5, 2.56, 0, 0.09, 0.8]],
  },
  flower: {
    at: [0.5, 2.78], glow: [0xfff0a0, 0xfff4c0],
    body: [['post', 0x4c9a2a, 0, 0, 0, 0.06, 0.045, POST_DOWN, 2.7], ['arc', 0x4c9a2a, 0.25, 2.7, 0, 0.25, 0.045, 0.5],
      ['ball', 0x5fae36, 0.2, 1.3, 0, 0.26, 0.22], ['ball', 0x5fae36, -0.2, 1.9, 0, 0.24, 0.22],
      ...Array.from({ length: 6 }, (_, i) => ['ball', 0xff7ab2, 0.5 + Math.cos(i * Math.PI / 3) * 0.13, 2.82, Math.sin(i * Math.PI / 3) * 0.13, 0.13, 1.5]), ['ball', 0x4c9a2a, 0.5, 2.98, 0, 0.1, 0.6]],
    lit: [['ball', 0, 0.5, 2.7, 0, 0.12, 1]],
  },
  toadstool: {
    at: [0, 2.3], glow: [0xe5483a, 0xff9a80],
    body: [['post', 0xf2ead8, 0, 0, 0, 0.2, 0.12, POST_DOWN, 2.32], ['post', 0xfff6e6, 0, 0, 0, 0.3, 0.14, 1.95, 2.05],
      ...Array.from({ length: 7 }, (_, i) => { const a = i * 2.4, r = i ? 0.18 + (i % 3) * 0.12 : 0; return ['ball', 0xffffff, Math.cos(a) * r, 2.3 + Math.sqrt(Math.max(0, 0.56 * 0.56 - r * r)) * 0.72, Math.sin(a) * r, 0.065, 0.6]; })],
    lit: [['ball', 0, 0, 2.3, 0, 0.56, 0.72, 0.5]],
  },
  ship: {
    at: [0.55, 2.55], glow: [0xffcf6a, 0xffdf9c],
    body: [['post', 0x9a8163, 0, 0, 0, 0.12, 0.08, POST_DOWN, 3.2], ['box', 0x9a8163, 0.3, 3, 0, 0.8, 0.09, 0.09], ['box', 0x86704f, 0.17, 2.82, 0, 0.42, 0.07, 0.07, 0.8],
      ['post', 0xe8dcc0, 0, 0, 0, 0.11, 0.11, 2.3, 2.42], ['post', 0xe8dcc0, 0.55, 0, 0, 0.012, 0.012, 2.85, 2.97], // ropes: round the post, and the lantern's own
      ['post', 0xc79a3c, 0.55, 0, 0, 0.15, 0.17, 2.3, 2.38], ['cone', 0xc79a3c, 0.55, 2.79, 0, 0.19, 0.15], ['post', 0xc79a3c, 0.55, 0, 0, 0.165, 0.165, 2.53, 2.56],
      ...Array.from({ length: 6 }, (_, i) => ['box', 0xc79a3c, 0.55 + Math.cos(i * Math.PI / 3) * 0.155, 2.55, Math.sin(i * Math.PI / 3) * 0.155, 0.02, 0.36, 0.02])],
    lit: [['ball', 0, 0.55, 2.54, 0, 0.135, 1.2]],
  },
  globe: {
    at: [0, 3.12], glow: [0xf4f1e6, 0xffe6b0],
    body: [['post', 0x2f4a3a, 0, 0, 0, 0.09, 0.06, POST_DOWN, 2.86], ['post', 0x2f4a3a, 0, 0, 0, 0.15, 0.12, 0, 0.5], ['post', 0x2f4a3a, 0, 0, 0, 0.11, 0.11, 1.5, 1.58],
      ['post', 0x2f4a3a, 0, 0, 0, 0.07, 0.13, 2.82, 2.92], ['cone', 0x2f4a3a, 0, 3.4, 0, 0.1, 0.12]],
    lit: [['ball', 0, 0, 3.12, 0, 0.25, 1]],
  },
};

// The turn about the upright that brings a lamp's own +x round to (tx, tz), the way to the road: three.js turns +x
// to (cos a, -sin a). Turned the other way a lantern's light hung away from the road wherever the road did not run
// along z (the maintainer, 2026-12-13: on the Knights' Meadow the posts stood nearer the road than their lanterns).
export const facing = (tx, tz) => Math.atan2(-tz, tx);
// where a kids' route's lanterns stand: every LANTERN.step metres, side to side, just off the road
export function lanternsAlong(length, step = LANTERN.step) {
  const out = [];
  for (let s = step / 2, side = 1; s < length; s += step, side = -side) out.push({ s, side });
  return out;
}

// Where a lit route's lamps stand along it (a route's "lit", js/maps.js): [{ s, side, step }]. Each stretch runs from
// the end of the one before to its "to" -- metres, the id of one of the route's points (on its way there), or the
// route's end -- with a lamp every "every" metres, or, [from, to], ever further apart along it, as many fewer a
// metre at its middle as at its end: side to side on a two-way road, on the right of a one-way one, or all on the side
// the stretch names (1 right, -1 left), its "off" metres past the road's edge -- behind a path beside it. A stretch
// with no "every" is dark, between a village and the next. "rim": down a cutting too, on its wall's top. "post": its posts'
// colour, where they are no dark ones; "twin": an arm and a head away from the road too; "baskets": flowers of this
// colour hung round each post.
export function litAlong(route, length) {
  const out = [], metres = to => (to == null ? length : typeof to === 'number' ? to : ((route.points || []).find(p => p.id === to && p.way !== 'back') || {}).m);
  let from = 0, side = 1;
  for (const { to, every, side: own, off, rim, post, twin, baskets } of route.lit || []) {
    const end = Math.min(metres(to) ?? from, length), [a, b] = Array.isArray(every) ? every : [every, every];
    for (let s = from + a / 2, step = a; every && s < end; s += step) {
      step = 1 / (1 / a + (1 / b - 1 / a) * (s - from) / (end - from)); // the lamps a metre thin out evenly along it
      out.push({ s, side: own || side, step, ...(off ? { off } : null), ...(rim ? { rim } : null), ...(post ? { post } : null), ...(twin ? { twin } : null), ...(baskets ? { baskets } : null) });
      if (!route.oneway) side = -side;
    }
    from = Math.max(from, end);
  }
  return out;
}

// the lamps' places in the scene: { x, y (the road's), z, tx, tz (towards the road), base (the ground's), kid, past
// (how far past the road's edge it had to stand, where not at it), tall (its head over the road, where not as high as its
// kind's: on a cutting's wall, on a bridge's rail), bare (its light alone: the lamp is the route's own) } -- a kids' route's lanterns; a lit route's lamps (its "lit") at its road's
// edge; else the map's own lamps beside the ridden route (the page's sampleAt, sampleOf, edgeOn, nearest, onRoadOf,
// roadsNear, inRoad, cutGround, terrainH, mapOf, proj, poleStands; of a dual road's onOther, of a flyover's flyGround, of a cutting's walls
// tunnelZones and wallAt; of a road going on past a turn alongRoadOn; of a square's asphalt onSquare)
export function lampPlaces(w) {
  const T = w.T, o = {}, out = [];
  if (w.fair) {
    for (const { s, side } of lanternsAlong(T.L)) {
      // no post stands in the sea or the rock; a bridge's own lamps stand on its rails (fairy/sea.js), the light alone is
      // theirs, at the nearest: between two of them it burnt a flag white and lit a tower's wall with no lamp by it (review)
      const own = (T.route.through || []).find(p => s > p.from - 3 && s < p.to + 3);
      if (own && own.k !== 'bridge') continue;
      sampleAt(T, own ? own.from + Math.round((s - own.from) / SEA_LAMP.every) * SEA_LAMP.every : s, o);
      const off = own ? SEA_LAMP.off : T.route.width / 2 + LANTERN.side, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side;
      out.push({ x, z, y: o.y, base: terrainH(T, x, z), tx: -o.rx * side, tz: -o.rz * side, kid: true, ...(own && { bare: true, tall: SEA_LAMP.up }) });
    }
    // and the light of the lamps in its tunnels' rock
    for (const p of T.route.through || []) if (p.k === 'rock') for (const s of rockLamps(p)) { sampleAt(T, s, o); out.push({ x: o.x, y: o.y, z: o.z, base: o.y, tx: o.rx, tz: o.rz, kid: true, bare: true }); }
    return out;
  }
  // no lamp on a road: the route's own, either way's, and the roads that meet it or pass under it (the maintainer,
  // 2026-12-13: a post stood in the middle of the Central loop's road at its start -- a boulevard's own, mapped
  // between its two ways) -- nor on a dual road's other half: where a street met the small ring on its right, 37 posts
  // stood across it in the oncoming lanes
  // a slip road as it is drawn, led on to the route, on the routes whose land came with its roads' widths and shoulders:
  // 24 posts of the small ring stood in slip roads. The older routes' lamps stand where they did
  const drawn = (T.route.sides && T.roadsDrawn) || [];
  const beside = roadsNear(T, [...(T.route.roads || []), ...drawn, ...(T.route.under || [])]), free = (x, z) => !onRoadOf(T, x, z) && !beside(x, z, 0.5) && !onSquare(T, x, z, 0.5, true) && !(T.route.other && onOther(T, x, z, 0.3));
  if (T.route.lit) {
    const spans = (T.route.bridges || []).map(([a, b]) => [T.ptS[a] - 6, T.ptS[b] + 6]), along = [];
    for (const { s, side, step, off: past0 = LAMP.side, rim, post, twin, baskets } of litAlong(T.route, T.L)) {
      // a tunnel and its ramps: walls where the posts would be. Dark, but where the stretch has them on the walls' tops
      // ("rim"): on the wall by the route's own half, its head LAMP.over over the land there at the least -- the small
      // ring's wall is 10 m high at km 20.3 --, its light on the road below; none on a roof
      const cut = T.route.tunnels && cutGround(T, s) != null;
      if (cut && !(rim && !tunnelZones(T).some(z => z.roofs.some(([a, b]) => s >= a && s <= b)))) continue;
      sampleAt(T, s, o);
      // a flyover's ramps as its bridge: the land beside them lies metres below
      const deck = spans.some(([a, b]) => s >= a && s <= b) || (T.route.flyovers && flyGround(T, s) != null), i = sampleOf(T, s);
      // on a bridge the post stands on its parapet, from the deck; elsewhere just past the road's edge, from the land:
      // this side, else across the road where a road meets it here, else -- roads lying against both its edges, the
      // Central loop's for hundreds of metres (review, 2026-12-13) -- past them, the nearest free place first, no nearer
      // to the route's other way than a lamp stands to its own: one of Medeu's way up stood in the way down's shoulder
      const top = cut ? wallAt(T, 1, s) + LAMP.rim : 0;
      let at = cut ? { x: o.x + o.rx * top, z: o.z + o.rz * top, k: 1, past: 0 } : null;
      for (let past = 0; !at && past <= LAMP.past; past += LAMP.pastStep) for (const k of [side, -side]) {
        const off = edgeOn(T, k > 0 ? 1 : 0, i) + (deck ? LAMP.parapet : past0 + past), x = o.x + o.rx * off * k, z = o.z + o.rz * off * k;
        // -- nor on a road coming in at the deck's level, where its parapet ends before it (the small ring's km 18.2)
        if (deck ? !(beside(x, z, .2) && terrainH(T, x, z) > o.y - 1) : free(x, z) && !(past && inRoad(T, x, z) > .1 - past0)) { at = { x, z, k, past }; break; }
      }
      if (!at) continue; // a crossroads: roads either side as far as a lamp would reach
      // lit already, a road ridden again: a lamp stands near, and much nearer than the road runs between the two -- of
      // another pass, or of this one beyond a turn back. The lamp before it on a road running on is never in the way:
      // where the lamps thin out, the first single one stood within that reach of the last of the many and was left
      // out, 400 m dark behind them (review, 2026-12-13)
      const near = (l, j) => { const d = Math.hypot(l.x - at.x, l.z - at.z); return d < step * LAMP.apart && d < Math.abs(s - along[j]) / 2; };
      if (out.some(near)) continue;
      along.push(s);
      const base = deck ? o.y : terrainH(T, at.x, at.z), tall = cut ? Math.max(LAMP.pole, base - o.y + LAMP.over) : LAMP.pole;
      out.push({ x: at.x, z: at.z, y: o.y, base, tx: -o.rx * at.k, tz: -o.rz * at.k, kid: false, ...(at.past ? { past: at.past } : null), ...(tall > LAMP.pole ? { tall } : null), ...(post ? { post } : null), ...(twin ? { twin } : null), ...(baskets ? { baskets } : null) });
    }
    // and on the poles of a village's wires ("lines" with "lamp": true, js/surroundings.js addLines), on each that stands there
    for (const l of T.route.lines || []) if (l.lamp) for (const [lat, lon] of l.pts) {
      const { x, z } = proj(lat, lon, T.origin), n = nearest(T, x, z); if (n.d > LAMP.past || !poleStands(T, x, z)) continue;
      sampleAt(T, n.s, o); const d = Math.hypot(o.x - x, o.z - z) || 1, base = terrainH(T, x, z);
      out.push({ x, z, y: o.y, base, tx: (o.x - x) / d, tz: (o.z - z) / d, kid: false, post: l.c });
    }
    // and along the road going on past where the route turns off it, as far as that is lit (js/surroundings.js): on its
    // "side", or side to side; none within LAMP.meet of the route's own, where the two rows meet (two posts stood 3 m
    // apart on the small ring and the Central loop: review, 2026-12-26)
    const own = out.slice(), alone = p => !own.some(l => Math.hypot(l.x - p.x, l.z - p.z) < LAMP.meet);
    for (const l of T.onwardLines || []) for (const { every, side, off = LAMP.side, from = 0, to, post, twin } of l.r.lit || []) {
      for (const [k, first] of side ? [[side, 0]] : [[1, 0], [-1, every]]) for (const p of alongRoadOn(l, k, off, side ? every : 2 * every, from + first, to)) {
        if (free(p.x, p.z) && alone(p)) out.push({ x: p.x, z: p.z, y: p.y, base: p.y, tx: -p.rx, tz: -p.rz, kid: false, ...(post ? { post } : null), ...(twin ? { twin } : null) });
      }
    }
    return out;
  }
  for (const [lat, lon] of mapOf(T.route).lamps || []) {
    const p = proj(lat, lon, T.origin), n = nearest(T, p.x, p.z);
    if (n.d > 70 || !free(p.x, p.z)) continue; // a lamp by another route of the map, or one mapped on a road
    sampleAt(T, n.s, o);
    const dx = o.x - p.x, dz = o.z - p.z, d = Math.hypot(dx, dz) || 1;
    out.push({ x: p.x, z: p.z, y: o.y, base: terrainH(T, p.x, p.z), tx: dx / d, tz: dz / d, kid: false });
  }
  return out;
}

export function startLamps(sky) {
  const THREE = window.THREE;
  // the setup's choice, before a ride; the kids' lanterns' earlier tick, switched off, stands as "off"
  const mode = () => (LAMP_MODES.includes(settings.lamps) ? settings.lamps : settings.kidsLamps === false ? 'off' : 'auto');
  $('#lampsField').classList.toggle('hidden', quality() === 'low'); $('#lamps').value = mode();
  appHooks.filled.push(() => { $('#lamps').value = mode(); }); // an account's copy of the settings, arriving later
  $('#lamps').addEventListener('change', e => { settings.lamps = e.target.value; saveSettings(); });
  // a lit head is a light: it glows on high, as much as it is lit (glow.js)
  const shine = { value: 0 }, head = asLight(new THREE.MeshBasicMaterial({ color: HEAD_DAY }), shine), headNight = new THREE.Color(HEAD_NIGHT);
  const poolsLit = lampPoolUniforms(THREE), ahead = new THREE.Vector3();
  // none on low, where no lamp is drawn (FR-DSK-032): three.js works every light into every lit pixel, at noon too
  const lights = quality() === 'low' ? [] : Array.from({ length: LAMP.near }, () => { const l = new THREE.PointLight(0xffd29a, 0, LAMP.light, 2); scene.add(l); return l; });
  let built = null, group = null, spots = [], pools = [], at = 0, glowing = [HEAD_DAY, HEAD_NIGHT];
  // a lantern's parts as one shape, each point its part's colour (LANTERN_LOOKS)
  const shaped = parts => {
    const places = [], normals = [], colours = [], c = new THREE.Color();
    for (const [kind, colour, x, y, z, a, b, from, to] of parts) {
      let g;
      if (kind === 'post') g = new THREE.CylinderGeometry(b, a, to - from, 8).translate(0, (from + to) / 2, 0);
      else if (kind === 'ball') g = new THREE.SphereGeometry(a, 12, 8, 0, Math.PI * 2, 0, Math.PI * (from || 1)).scale(1, b, 1);
      else if (kind === 'cone') g = new THREE.ConeGeometry(a, b, 10);
      else if (kind === 'box') g = new THREE.BoxGeometry(a, b, from).rotateZ(to || 0);
      else g = new THREE.TorusGeometry(a, b, 6, 12, Math.PI * 2 * from).rotateY(Math.PI); // an arc up from its post and over, towards the road
      g = g.toNonIndexed().translate(x, y, z);
      places.push(...g.attributes.position.array); normals.push(...g.attributes.normal.array);
      c.set(colour); for (let i = 0; i < g.attributes.position.count; i++) colours.push(c.r, c.g, c.b);
      g.dispose();
    }
    const out = new THREE.BufferGeometry();
    out.setAttribute('position', new THREE.Float32BufferAttribute(places, 3)); out.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3)); out.setAttribute('color', new THREE.Float32BufferAttribute(colours, 3));
    return out;
  };

  function build(w) {
    if (group) {
      group.parent && group.parent.remove(group);
      // another world's lamps in their stead: this build's geometries, buffers and materials freed (a new
      // world frees them with the rest of it)
      group.traverse(o => { if (o.isMesh) { o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); } });
      group.userData.own.forEach(m => m.dispose());
      group = null;
    }
    spots = []; pools = []; at = 0;
    poolsLit.lampPoolAt.value.forEach(v => v.set(0, 0, 0, 0)); // none of another world's
    if (!w || !w.T || quality() === 'low') return;
    const list = lampPlaces(w);
    if (!list.length) return;
    group = new THREE.Group(); group.name = 'lamps';
    const look = w.fair ? LANTERN_LOOKS[lanternOf(w.T.route.of || w.T.route.id)] : null;
    const pole = new THREE.CylinderGeometry(0.07, 0.1, 1, 6), arm = new THREE.BoxGeometry(1, 0.1, 0.1), lampHead = look ? shaped(look.lit) : new THREE.BoxGeometry(0.7, 0.16, 0.32);
    const metal = new THREE.MeshLambertMaterial(look ? { vertexColors: true } : {}), tone = new THREE.Color(), heads2 = list.length + list.filter(l => l.twin).length; let next = list.length; // the second arms and heads after the first ones
    // a kids' lantern is one figure on its post; a street lamp a pole as tall as its ground asks, an arm and a head
    const poles = new THREE.InstancedMesh(look ? shaped(look.body) : pole, metal, list.length), arms = look ? null : new THREE.InstancedMesh(arm, metal, heads2);
    const heads = new THREE.InstancedMesh(lampHead, head, heads2);
    glowing = look ? look.glow : [HEAD_DAY, HEAD_NIGHT];
    poles.castShadow = !!look;
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
    list.forEach((l, i) => {
      const tall = l.tall || (look ? look.at[1] : LAMP.pole), reach = look ? look.at[0] : LAMP.arm;
      const base = Math.min(l.base, l.y) - LAMP.sunk, top = l.y + tall;
      const hx = l.x + l.tx * reach, hz = l.z + l.tz * reach;
      Q.setFromAxisAngle(up, facing(l.tx, l.tz));
      if (look) {
        poles.setMatrixAt(i, M.compose(P.set(l.x, l.y, l.z), Q, S.setScalar(l.bare ? 0 : 1)));
        heads.setMatrixAt(i, M);
      } else {
        tone.set(l.post || LAMP.metal); poles.setColorAt(i, tone);
        for (const way of l.twin ? [1, -1] : [1]) {
          const k = way > 0 ? i : next++, out = reach * way;
          arms.setMatrixAt(k, M.compose(P.set(l.x + l.tx * out / 2, top, l.z + l.tz * out / 2), Q, S.set(reach, 1, 1))); arms.setColorAt(k, tone);
          heads.setMatrixAt(k, M.compose(P.set(l.x + l.tx * out, top - 0.1, l.z + l.tz * out), Q, S.set(1, 1, 1)));
        }
        poles.setMatrixAt(i, M.compose(P.set(l.x, (base + top) / 2, l.z), Q.identity(), S.set(1, top - base, 1)));
      }
      // its pool round the ground under its head: a lamp standing past a road beside the route's lights as far into the
      // route's own as one at its edge, the wider
      pools.push({ x: hx, y: l.y, z: hz, half: l.kid ? LANTERN.pool : LAMP.pool + (l.past || 0) });
      // its light as strong on the ground under it as a street lamp's: a lantern's, lower, by its height squared
      spots.push(Object.assign(new THREE.Vector3(hx, top - (look ? 0 : 0.3), hz), { power: (tall / LAMP.pole) ** 2 }));
    });
    group.add(poles, heads); if (arms) group.add(arms);
    group.userData.own = [metal];
    const hung = list.filter(l => l.baskets);
    if (hung.length) {
      const leaves = new THREE.MeshLambertMaterial({ vertexColors: true }), im = new THREE.InstancedMesh(shaped(basketsOf(hung[0].baskets)), leaves, hung.length);
      hung.forEach((l, i) => im.setMatrixAt(i, M.makeTranslation(l.x, l.y, l.z)));
      im.name = 'baskets'; group.add(im); group.userData.own.push(leaves);
    }
    (typeof scenery !== 'undefined' && scenery ? scenery : scene).add(group);
  }

  appHooks.frame.push(() => {
    if (built !== world) { built = world; build(world); if (world && world.fair) asLight(world.fair.mats.light, shine); } // a kids' works' own lights with them
    const light = sky.light(), night = lampGlow(mode(), light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0);
    head.color.set(glowing[0]).lerp(headNight.set(glowing[1]), night); shine.value = night;
    poolsLit.lampPoolGlow.value = 0.55 * night; // none worked out by day
    // a few real lights, on the lamps nearest the camera, for what passes under them, and the nearest pools
    if (Date.now() - at < LAMP.every) return;
    at = Date.now();
    if (pools.length) {
      // the pools where they fall (lamplight.js): on the land as drawn and what lies over it -- the route's road and
      // its shoulders, its banks, the roads beside it and theirs -- each material once
      scenery.traverse(o => { if (o.isMesh && LIT_GROUND.has(o.name)) [].concat(o.material).forEach(m => lampLit(THREE, m)); });
      const look = camera.getWorldDirection(ahead), flat = Math.hypot(look.x, look.z) || 1;
      const lit = nearestPools(pools, camera.position.x + look.x / flat * POOLS_AHEAD_M, camera.position.z + look.z / flat * POOLS_AHEAD_M);
      poolsLit.lampPoolAt.value.forEach((v, i) => { const p = lit[i]; if (p) v.set(p.x, p.y, p.z, p.half); else v.set(0, 0, 0, 0); });
    }
    const near = spots.map(p => [p.distanceToSquared(camera.position), p]).sort((a, b) => a[0] - b[0]).slice(0, LAMP.near);
    lights.forEach((l, i) => { const s = near[i]; l.intensity = s && night > 0.05 ? 60 * night * s[1].power : 0; if (s) l.position.copy(s[1]); });
  });
  return { count: () => spots.length };
}
