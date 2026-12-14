// Street lamps at night in the app (issue #618, FR-DSK-032): where the map has them (OpenStreetMap's, the map's
// "lamps"), and lanterns along a kids' route. Lit by themselves at night, or always, or never, as the setup says before
// a ride (the maintainer, 2026-12-12). Drawn on medium and high; low is the web's scenery.
import { asLight } from './glow.js';
import { drawnLand, topOf } from './rocks.js';

export const LAMP_MODES = ['auto', 'on', 'off'];
// how brightly the lamps glow, 0 to 1: by the night on auto, full when on, none when off
export const lampGlow = (mode, night) => (mode === 'on' ? 1 : mode === 'off' ? 0 : night);
// pool: half a street lamp's pool of light across, metres -- wide enough for the lamps of a lit street, 25 m apart
// side to side, to light its whole road with no dark stretch between them
const LAMP = { pole: 8.5, sunk: 1.5, arm: 1.6, pool: 14, near: 6, light: 26, every: 1000, side: 1.5, apart: 0.8, parapet: 0.3, past: 20, pastStep: 2 };
const LANTERN = { step: 45, side: 2.5, pool: 5.4 };
const HEAD_DAY = 0x8a8f94, HEAD_NIGHT = 0xffe0a8;
// what a pool of light lies on, over the land: by the meshes' names -- those whose points are in the scene's own
// places when the lamps are built (a turning circle is moved to its place as a whole; the side roads' banks come later)
const LIT_GROUND = new Set(['road', 'shoulders', 'fills', 'onward', 'onward shoulders', 'median', 'roads']);
// A kids' route's lanterns, each route its own (the maintainer, 2026-12-13: beautiful ones, in the route's style): a
// candy cane with a sweet for its light, a post with an iron cage and a flame in it by the dragons, a flower's bell
// on its stem among the cats' flowers, a toadstool whose cap glows in Thumbelina's grass, a lamp post with a globe
// round the world -- and on a kids' route that names none.
export const LANTERNS = { 'candy-kingdom': 'candy', 'dragon-volcano': 'torch', 'flower-kitties': 'flower', thumbelina: 'toadstool', 'around-the-world': 'globe' };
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
// metre at its middle as at its end: side to side on a two-way road, on the right of a one-way one.
export function litAlong(route, length) {
  const out = [], metres = to => (to == null ? length : typeof to === 'number' ? to : ((route.points || []).find(p => p.id === to && p.way !== 'back') || {}).m);
  let from = 0, side = 1;
  for (const { to, every } of route.lit || []) {
    const end = Math.min(metres(to) ?? from, length), [a, b] = Array.isArray(every) ? every : [every, every];
    for (let s = from + a / 2, step = a; s < end; s += step) {
      step = 1 / (1 / a + (1 / b - 1 / a) * (s - from) / (end - from)); // the lamps a metre thin out evenly along it
      out.push({ s, side, step });
      if (!route.oneway) side = -side;
    }
    from = Math.max(from, end);
  }
  return out;
}

// A lamp's pool of light laid on what lies under it: a square 2 * half across, cells x cells, each point at the
// surface's height there and a hand over it -- the road, its shoulder, the land beside it, whatever their slopes. A
// flat square at the road's level cut through a climbing road and hung in the air over land that falls away (the
// maintainer, 2026-12-13). surface(x, z) gives the height, or null where nothing lies: there the lamp's own level.
// Returns the points [x, y, z, ...], their places in the pool's picture [u, v, ...] and the triangles.
// A cell whose corners lie more than POOL_DROP_M apart in height is left out: the edge of a bridge's deck over the
// land far below, a retaining wall -- the pool would hang down it as a lit sheet (review, 2026-12-13).
export const POOL_CELLS = 12, POOL_OVER_M = 0.06, POOL_DROP_M = 3;
export function poolGrid(cx, cz, half, level, surface, cells = POOL_CELLS) {
  const at = [], uv = [], index = [], row = cells + 1, h = k => at[3 * k + 1];
  for (let j = 0; j <= cells; j++) for (let i = 0; i <= cells; i++) {
    const x = cx + half * (2 * i / cells - 1), z = cz + half * (2 * j / cells - 1), y = surface(x, z);
    at.push(x, (y == null || !Number.isFinite(y) ? level : y) + POOL_OVER_M, z); uv.push(i / cells, j / cells);
  }
  for (let j = 0; j < cells; j++) for (let i = 0; i < cells; i++) {
    const k = j * row + i, corners = [h(k), h(k + 1), h(k + row), h(k + row + 1)];
    if (Math.max(...corners) - Math.min(...corners) <= POOL_DROP_M) index.push(k, k + row, k + 1, k + 1, k + row, k + row + 1);
  }
  return { at, uv, index };
}
// a soft round pool of light on the road, brightest under the lamp
function poolTexture(THREE) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, 'rgba(255,214,160,0.9)'); r.addColorStop(0.45, 'rgba(255,200,140,0.35)'); r.addColorStop(1, 'rgba(255,190,130,0)');
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

// the lamps' places in the scene: { x, y (the road's), z, tx, tz (towards the road), base (the ground's), kid, past
// (how far past the road's edge it had to stand, where not at it) } -- a
// kids' route's lanterns; a lit route's lamps (its "lit") at its road's edge; else the map's own lamps beside the
// ridden route (the page's sampleAt, sampleOf, edgeOn, nearest, onRoadOf, roadsNear, cutGround, terrainH, mapOf, proj)
export function lampPlaces(w) {
  const T = w.T, o = {}, out = [];
  if (w.fair) {
    for (const { s, side } of lanternsAlong(T.L)) {
      sampleAt(T, s, o);
      const off = T.route.width / 2 + LANTERN.side, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side;
      out.push({ x, z, y: o.y, base: terrainH(T, x, z), tx: -o.rx * side, tz: -o.rz * side, kid: true });
    }
    return out;
  }
  // no lamp on a road: the route's own, either way's, and the roads that meet it or pass under it (the maintainer,
  // 2026-12-13: a post stood in the middle of the Central loop's road at its start -- a boulevard's own, mapped
  // between its two ways)
  const beside = roadsNear(T, [...(T.route.roads || []), ...(T.route.under || [])]), free = (x, z) => !onRoadOf(T, x, z) && !beside(x, z, 0.5);
  if (T.route.lit) {
    const spans = (T.route.bridges || []).map(([a, b]) => [T.ptS[a] - 6, T.ptS[b] + 6]), along = [];
    for (const { s, side, step } of litAlong(T.route, T.L)) {
      if (T.route.tunnels && cutGround(T, s) != null) continue; // a tunnel and its ramps: walls where the posts would be
      sampleAt(T, s, o);
      const deck = spans.some(([a, b]) => s >= a && s <= b), i = sampleOf(T, s);
      // on a bridge the post stands on its parapet, from the deck; elsewhere just past the road's edge, from the land:
      // this side, else across the road where a road meets it here, else -- roads lying against both its edges, the
      // Central loop's for hundreds of metres (review, 2026-12-13) -- past them, the nearest free place first
      let at = null;
      for (let past = 0; !at && past <= LAMP.past; past += LAMP.pastStep) for (const k of [side, -side]) {
        const off = edgeOn(T, k > 0 ? 1 : 0, i) + (deck ? LAMP.parapet : LAMP.side + past), x = o.x + o.rx * off * k, z = o.z + o.rz * off * k;
        if (deck || free(x, z)) { at = { x, z, k, past }; break; }
      }
      if (!at) continue; // a crossroads: roads either side as far as a lamp would reach
      // lit already, a road ridden again: a lamp stands near, and much nearer than the road runs between the two -- of
      // another pass, or of this one beyond a turn back. The lamp before it on a road running on is never in the way:
      // where the lamps thin out, the first single one stood within that reach of the last of the many and was left
      // out, 400 m dark behind them (review, 2026-12-13)
      const near = (l, j) => { const d = Math.hypot(l.x - at.x, l.z - at.z); return d < step * LAMP.apart && d < Math.abs(s - along[j]) / 2; };
      if (out.some(near)) continue;
      along.push(s);
      out.push({ x: at.x, z: at.z, y: o.y, base: deck ? o.y : terrainH(T, at.x, at.z), tx: -o.rx * at.k, tz: -o.rz * at.k, kid: false, ...(at.past ? { past: at.past } : null) });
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
  $('#lampsField').classList.remove('hidden'); $('#lamps').value = mode();
  appHooks.filled.push(() => { $('#lamps').value = mode(); }); // an account's copy of the settings, arriving later
  $('#lamps').addEventListener('change', e => { settings.lamps = e.target.value; saveSettings(); });
  // a lit head is a light: it glows on high, as much as it is lit (glow.js)
  const shine = { value: 0 }, pool = poolTexture(THREE), head = asLight(new THREE.MeshBasicMaterial({ color: HEAD_DAY }), shine), headNight = new THREE.Color(HEAD_NIGHT);
  // none on low, where no lamp is drawn (FR-DSK-032): three.js works every light into every lit pixel, at noon too
  const lights = quality() === 'low' ? [] : Array.from({ length: LAMP.near }, () => { const l = new THREE.PointLight(0xffd29a, 0, LAMP.light, 2); scene.add(l); return l; });
  let built = null, group = null, spots = [], at = 0, glowing = [HEAD_DAY, HEAD_NIGHT];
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
    spots = [];
    if (!w || !w.T || quality() === 'low') return;
    const list = lampPlaces(w);
    if (!list.length) return;
    group = new THREE.Group(); group.name = 'lamps';
    const look = w.fair ? LANTERN_LOOKS[lanternOf(w.T.route.id)] : null;
    const pole = new THREE.CylinderGeometry(0.07, 0.1, 1, 6), arm = new THREE.BoxGeometry(1, 0.1, 0.1), lampHead = look ? shaped(look.lit) : new THREE.BoxGeometry(0.7, 0.16, 0.32);
    const metal = new THREE.MeshLambertMaterial(look ? { vertexColors: true } : { color: 0x4a4f55 });
    // a kids' lantern is one figure on its post; a street lamp a pole as tall as its ground asks, an arm and a head
    const poles = new THREE.InstancedMesh(look ? shaped(look.body) : pole, metal, list.length), arms = look ? null : new THREE.InstancedMesh(arm, metal, list.length);
    const heads = new THREE.InstancedMesh(lampHead, head, list.length);
    glowing = look ? look.glow : [HEAD_DAY, HEAD_NIGHT];
    poles.castShadow = !!look;
    // the pools of light, all one mesh, each laid on the surfaces under its lamp: the land as drawn and what lies over
    // it -- the route's road and its shoulders, its banks, the roads beside it
    const land = scenery.getObjectByName('land'), drawn = land ? drawnLand(land) : null, over = [];
    scenery.traverse(o => { if (o.isMesh && LIT_GROUND.has(o.name)) over.push(topOf(o)); });
    const surface = (x, z) => { let y = drawn ? drawn(x, z) : null; for (const top of over) { const v = top(x, z); if (v != null && (y == null || v > y)) y = v; } return y; };
    const lit = { at: [], uv: [], index: [] };
    const pools = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({
      map: pool, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0, polygonOffset: true, polygonOffsetFactor: -2,
    }));
    pools.name = 'lamps'; // light on the road, not a thing: post.js's shadows pass it by -- three's own ignore its opacity
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
    list.forEach((l, i) => {
      const tall = look ? look.at[1] : LAMP.pole, reach = look ? look.at[0] : LAMP.arm;
      const base = Math.min(l.base, l.y) - LAMP.sunk, top = l.y + tall;
      const hx = l.x + l.tx * reach, hz = l.z + l.tz * reach;
      Q.setFromAxisAngle(up, facing(l.tx, l.tz));
      if (look) {
        poles.setMatrixAt(i, M.compose(P.set(l.x, l.y, l.z), Q, S.set(1, 1, 1)));
        heads.setMatrixAt(i, M);
      } else {
        arms.setMatrixAt(i, M.compose(P.set(l.x + l.tx * reach / 2, top, l.z + l.tz * reach / 2), Q, S.set(reach, 1, 1)));
        heads.setMatrixAt(i, M.compose(P.set(hx, top - 0.1, hz), Q, S.set(1, 1, 1)));
        poles.setMatrixAt(i, M.compose(P.set(l.x, (base + top) / 2, l.z), Q.identity(), S.set(1, top - base, 1)));
      }
      // a lamp standing past a road beside the route's lights as far into the route's own as one at its edge: a wider
      // pool, of cells as small
      const half = l.kid ? LANTERN.pool : LAMP.pool + (l.past || 0);
      const one = poolGrid(hx, hz, half, l.y, surface, Math.ceil(POOL_CELLS * Math.max(1, half / LAMP.pool))), first = lit.at.length / 3;
      lit.at.push(...one.at); lit.uv.push(...one.uv); for (const k of one.index) lit.index.push(first + k);
      // its light as strong on the ground under it as a street lamp's: a lantern's, lower, by its height squared
      spots.push(Object.assign(new THREE.Vector3(hx, top - (look ? 0 : 0.3), hz), { power: (tall / LAMP.pole) ** 2 }));
    });
    pools.geometry.setAttribute('position', new THREE.Float32BufferAttribute(lit.at, 3)); pools.geometry.setAttribute('uv', new THREE.Float32BufferAttribute(lit.uv, 2)); pools.geometry.setIndex(lit.index);
    pools.frustumCulled = false;
    group.add(poles, heads, pools); if (arms) group.add(arms);
    group.userData.pools = pools; group.userData.own = [metal, pools.material];
    (typeof scenery !== 'undefined' && scenery ? scenery : scene).add(group);
  }

  appHooks.frame.push(() => {
    if (built !== world) { built = world; build(world); }
    const light = sky.light(), night = lampGlow(mode(), light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0);
    head.color.set(glowing[0]).lerp(headNight.set(glowing[1]), night); shine.value = night;
    // not drawn while they give no light: a lit city's pools are a hundred thousand triangles, by day too
    if (group) { group.userData.pools.material.opacity = 0.55 * night; group.userData.pools.visible = night > 0; }
    // a few real lights, on the lamps nearest the camera, for what passes under them
    if (Date.now() - at < LAMP.every) return;
    at = Date.now();
    const near = spots.map(p => [p.distanceToSquared(camera.position), p]).sort((a, b) => a[0] - b[0]).slice(0, LAMP.near);
    lights.forEach((l, i) => { const s = near[i]; l.intensity = s && night > 0.05 ? 60 * night * s[1].power : 0; if (s) l.position.copy(s[1]); });
  });
  return { count: () => spots.length };
}
