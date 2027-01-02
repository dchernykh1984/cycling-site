'use strict';
/* What a kids' route by a sea runs over, through and under ("through", js/maps.js; #814): its suspension bridge, the
   tunnels in its rocks, its tunnel of glass along the sea's floor -- and the sea seen from under, its light, its bubbles.
   Built by seaWorks with the route's world; drawn by stretches, each within its own distance (js/fairy.js fairyTick). */
const SEA_PIECE_M = 200; // a stretch's length
// the place u metres right of the road's middle and v over it, s metres along
function seaAt(T) { const o = {}; return (s, u, v) => { sampleAt(T, s, o); return [o.x + o.rx * u, o.y + v, o.z + o.rz * u]; }; }
// a shape laid corner by corner, a colour to each, [r, g, b] or, where `alpha`, [r, g, b, how opaque]
function seaShape(alpha) {
  const P = [], C = [], n = alpha ? 4 : 3;
  const tri = (a, b, c, ca, cb, cc) => { P.push(...a, ...b, ...c); C.push(...ca, ...cb, ...cc); };
  return {
    quad(a, b, c, d, ca, cb = ca, cc = ca, cd = ca) { tri(a, b, c, ca, cb, cc); tri(a, c, d, ca, cc, cd); },
    // a skin over rings of as many places each, colour(i, j) that of ring i's place j; open unless `closed`
    skin(rings, colour, closed, skip) {
      for (let i = 0; i + 1 < rings.length; i++) for (let j = 0, m = rings[0].length; j < (closed ? m : m - 1); j++) {
        const k = (j + 1) % m; if (!skip || !skip(i, j)) this.quad(rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j], colour(i, j), colour(i, k), colour(i + 1, k), colour(i + 1, j));
      }
    },
    // `up`: lit as what lies flat under the sky is, whichever way it faces
    geometry(up) {
      if (!P.length) return null;
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, n)); g.computeVertexNormals(); if (up) g.attributes.normal.array.forEach((_, i, N) => { N[i] = i % 3 === 1; }); return g;
    }
  };
}
// a stretch of the works: its meshes, drawn while the camera is within `far` metres of it and it is in view
function seaPiece(fair, grp, name, far, list) {
  const box = new THREE.Box3(), c = new THREE.Vector3(), meshes = list.filter(([g]) => g).map(([g, mat, more]) => {
    const m = more && more.at ? new THREE.InstancedMesh(g, mat, more.at.length) : more && more.points ? new THREE.Points(g, mat) : new THREE.Mesh(g, mat);
    if (more && more.at) { more.at.forEach((M, i) => m.setMatrixAt(i, M)); m.frustumCulled = false; } else { g.computeBoundingBox(); box.union(g.boundingBox); }
    if (more && more.order) m.renderOrder = more.order;
    if (more && more.tick) m.userData.tick = more.tick(m);
    m.name = name; grp.add(m); return m;
  });
  box.getCenter(c); const R = box.getSize(new THREE.Vector3()).length() / 2;
  fair.chunks.push({ meshes, kind: name, x: c.x, z: c.z, y: c.y, r: R, R, far });
}
// the kit's shapes laid by lay(k) in the world's own metres, as a stretch's meshes, what glows of them a light; `more`: shapes lit with the rest
function seaKit(lay, mats, more = []) { const k = fairyKit(); lay(k); return [[fairyMerge([...k.parts[''].lit, ...more].filter(Boolean)), mats.lit], [fairyMerge(k.parts[''].glow), mats.light]]; }
// a stretch cut in pieces, [from, to] each
function seaCut(from, to, long = SEA_PIECE_M) { const n = Math.max(1, Math.round((to - from) / long)); return Array.from({ length: n }, (_, i) => [from + (to - from) * i / n, from + (to - from) * (i + 1) / n]); }
const seaRange = (from, to, step) => { const n = Math.max(1, Math.round((to - from) / step)); return Array.from({ length: n + 1 }, (_, i) => from + (to - from) * i / n); };
function seaWorks(fair, grp, W) {
  (fair.route.through || []).forEach(p => ({ bridge: seaBridge, rock: seaRock, glass: seaGlass })[p.k](fair, grp, p, W));
  fair.monsters = (fair.route.monsters || []).map(p => seaMonster(fair, grp, p)); // heard too (audio/sound.js)
}

// ---- the monsters over it (fairy/monsters.js) ----
const SEA_MONSTER_M = 2600; // how far off one is drawn
const SEA_RIFT_M = 120; // it goes by the tunnel over the rift, this far and more from its ends: past them the floor lies as high as the tunnel's road
// the page's own rider, near whom a monster leaps: only where no one else is to see the same one -- alone, not in a
// group's ride or race, nor while another's ride is watched
const seaRider = T => (phase === 'race' && me && !groupRide && !Watch.who ? { m: ((me.s % T.L) + T.L) % T.L, v: me.v } : null);
// The sea's leaps over the bridge, clear of its cables, and goes out to beside the tunnel of glass; the land's over its road
function seaMonster(fair, grp, { k, from, to }) {
  const T = fair.T, line = m => sampleAt(T, m, {}), mid = line((from + to) / 2), through = way => fair.route.through.find(p => p.k === way);
  const place = { seed: fair.seed, from, to, line, rider: () => seaRider(T), air: scene.fog };
  if (k === 'sea') {
    const bridge = through('bridge'), cable = seaCable(T, bridge), [a, b] = through('glass').tube, beside = [];
    for (let s = a + SEA_RIFT_M; s <= b - SEA_RIFT_M; s += 10) {
      const p = line(s), dx = p.x - mid.x, dz = p.z - mid.z, off = dx * mid.rx + dz * mid.rz;
      beside.push({ m: (from + to) / 2 + dx * mid.tx + dz * mid.tz, side: Math.sign(off), off: Math.abs(off), h: p.y });
    }
    const nearest = m => beside.reduce((p, q) => (Math.abs(q.m - m) < Math.abs(p.m - m) ? q : p));
    place.tube = { side: beside[0].side, by: nearest };
    Object.assign(place, { top: m => Math.max(line(m).y + 24, cable(m - bridge.from) + 10), ground: () => 0 });
  } else Object.assign(place, { top: m => line(m).y + 20, ground: (x, z) => fair.stand(x, z) });
  const g = monsterAtLarge(k, place, fair.mats), { tick } = g.userData;
  g.userData.tick = t => { g.visible = Math.hypot(camera.position.x - mid.x, camera.position.z - mid.z) < SEA_MONSTER_M && (k === 'sea' || camera.position.y > 0); if (g.visible) tick(t); };
  grp.add(g);
  return g.userData.monster;
}

// ---- the bridge ----
const SEA_TOWER_M = 118, SEA_CABLE_LOW_M = 33, SEA_DECK_M = 4.75, SEA_CABLE_OFF_M = 5.7;
// its lamps, on either rail: one every so many metres of it, metres off the road's middle and over the road (the app's light of theirs: desktop/page/lamps.js)
const SEA_LAMP = { every: 24, off: 4.6, up: 1.43 };
// its cables' height over the water, m metres from where it begins: from its ends up to the towers' tops and down between them
function seaCable(T, p) {
  const at = seaAt(T), [t0, t1] = p.towers, L = p.to - p.from, top = SEA_TOWER_M - 5, ends = [at(p.from, 0, 2.6)[1], at(p.to, 0, 2.6)[1]];
  const side = (y, f, long) => y + (top - y) * f - long * .24 * f * (1 - f); // f: 0 at its end, 1 at the tower
  return m => m < t0 ? side(ends[0], m / t0, t0) : m > t1 ? side(ends[1], (L - m) / (L - t1), L - t1) : SEA_CABLE_LOW_M + (top - SEA_CABLE_LOW_M) * ((2 * m - t0 - t1) / (t1 - t0)) ** 2;
}
// where the legs of its towers stand, for what swims and flies by (js/fairy.js fairyAfloat)
const seaLegs = T => T.route.through.filter(p => p.k === 'bridge').flatMap(p => p.towers.flatMap(m => [-1, 1].map(s => { const [x, , z] = seaAt(T)(p.from + m, s * 8.3, 0); return { x, z, r: 5, top: SEA_TOWER_M }; })));
function seaBridge(fair, grp, p) {
  const { T, mats } = fair, at = seaAt(T), cable = seaCable(T, p), L = p.to - p.from, STEEL = 0xe9e4d6, RED = 0xd8452f, GOLD = 0xf2c14e, STONE = 0xd9ccb2, TEAL = 0x2f8f9f;
  const bright = [0xff5a5f, 0x2f9be0, 0xffc928, 0x3fbf7f, 0xff8a3c, 0xb06cf0].map(c => new THREE.Color(c).toArray());
  seaCut(0, L, L).forEach(([a, b]) => { // in one piece: a fairy tale's bridge is seen whole from most of its loop, in two calls
    const ms = seaRange(a, b, 12), flags = seaShape();
    // little flags on a line between the hangers, their faces to the road
    [-1, 1].forEach(s => { for (let m = Math.ceil(a / 2.4) * 2.4, i = Math.round(m / 2.4); m < b; m += 2.4, i++) { const q = (m % 12) / 12, v = 3.3 - 1.9 * q * (1 - q), c = bright[i % 6], A = at(p.from + m, s * 4.9, v), B = at(p.from + m + 1.5, s * 4.9, v - .06), D = at(p.from + m + .75, s * 4.95, v - 1.05); flags.quad(...(s > 0 ? [A, B] : [B, A]), D, D, c); } });
    seaPiece(fair, grp, 'bridge', 4200, seaKit(k => {
      // the deck's girder, its edges, rails and posts, the cables over it and their hangers
      const ring = pts => m => pts.map(([u, v, f]) => [...at(p.from + m, u, v), f]);
      k.skin(ms.map(ring([[-SEA_DECK_M, -.04, 0], [-SEA_DECK_M, -.5, 0], [-3.3, -2.3, 1], [3.3, -2.3, 1], [SEA_DECK_M, -.5, 0], [SEA_DECK_M, -.04, 0], [4, -.1, 1], [-4, -.1, 1]])), [STEEL, 0x7f8a90], true);
      [-1, 1].forEach(s => {
        [[.62, .05], [1.16, .08]].forEach(([v, w]) => k.skin(ms.map(ring([[s * 4.6 - w, v - w, 0], [s * 4.6 + w, v - w, 0], [s * 4.6 + w, v + w, 0], [s * 4.6 - w, v + w, 0]])), [v > 1 ? RED : STEEL], true));
        k.skin(ms.map(m => Array.from({ length: 6 }, (_, i) => { const q = i * Math.PI / 3, [x, , z] = at(p.from + m, s * SEA_CABLE_OFF_M + Math.cos(q) * .34, 0); return [x, cable(m) + Math.sin(q) * .34, z, 0]; })), [RED]);
        for (let m = Math.ceil(a / 6) * 6; m < b; m += 6) {
          k.bar(at(p.from + m, s * 4.6, 0), at(p.from + m, s * 4.6, 1.2), .11, .11, STEEL);
          if (m % 12) continue;
          const foot = at(p.from + m, s * SEA_DECK_M, 0), head = at(p.from + m, s * SEA_CABLE_OFF_M, 0); head[1] = cable(m);
          if (head[1] > foot[1] + 1.5) k.bar(foot, head, .09, .09, RED);
          if (m % SEA_LAMP.every === 0) k.glow(() => k.ball(.17, 0xffe2a0, ...at(p.from + m, s * SEA_LAMP.off, SEA_LAMP.up), 1, 1.15, 1, 5));
        }
      });
    }, mats, [flags.geometry(true)]));
  });
  // its towers, castles' ones: two legs leaning to each other from the sea's floor, beams between, pointed roofs with flags
  p.towers.forEach((m, n) => {
    const o = sampleAt(T, p.from + m, {}), deck = o.y, ry = Math.atan2(o.tx, o.tz), leg = y => 9.4 - 3.7 * clamp((y + 20) / (SEA_TOWER_M + 14), 0, 1), ROOF = n ? RED : TEAL;
    const put = (u, along) => [o.x + o.rx * u + o.tx * along, o.z + o.rz * u + o.tz * along];
    seaPiece(fair, grp, 'bridge', 9000, seaKit(k => {
      const foot = Math.min(...[-1, 1].map(s => fair.stand(...put(s * 9.6, 0)))) - 3;
      [-1, 1].forEach(s => {
        const rows = [[foot, 5.2], [0, 4.4], [3, 4.3], [3.4, 3.4], [26, 3.1], [60, 2.75], [92, 2.5], [SEA_TOWER_M - 12, 2.4], [SEA_TOWER_M - 11.4, 3.1], [SEA_TOWER_M - 8, 3.1]];
        k.skin(rows.map(([y, r]) => { const [x, z] = put(s * leg(y), 0); return Array.from({ length: 10 }, (_, i) => { const a = i * Math.PI / 5; return [x + Math.sin(a) * r, y, z + Math.cos(a) * r, y < 3.2 ? 1 : 0]; }); }), [STONE, 0x8f8a80], true);
        [[20, 3.25], [48, 2.95], [74, 2.75], [97, 2.6]].forEach(([y, r]) => { const [x, z] = put(s * leg(y), 0); k.cyl(r + .18, r + .18, 1, 0xb8a888, x, y, z, 10); });
        const [x, z] = put(s * leg(SEA_TOWER_M), 0), top = SEA_TOWER_M - 8;
        for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; k.box(1.2, 1.5, .7, STONE, x + Math.sin(a) * 2.75, top, z + Math.cos(a) * 2.75, a); }
        k.cyl(2.1, 2, 4.4, STONE, x, top, z, 10); k.cone(3.2, 11, ROOF, x, top + 4.2, z, 12); k.ball(.5, GOLD, x, top + 15.3, z); k.bar([x, top + 15, z], [x, top + 20, z], .14, .14, GOLD); k.slab([[0, 0], [3.6, .9], [0, 1.9]], 0, RED, x, top + 17.8, z, ry + .4);
        // its windows, a light in each
        [14, 36, 42, 56, 66, 84].forEach(y => [-1, 1].forEach(d => { const u = s * leg(y), [X, Z] = put(u, d * (y < 30 ? 3.2 : y < 60 ? 2.95 : 2.7)); k.box(1.5, 2.6, .5, 0x8f8a80, X, y, Z, ry); k.glow(() => k.box(.9, 1.9, .62, 0xffcf7a, X, y + .3, Z, ry)); }));
      });
      const beam = (y, tall, deep) => { const w = leg(y); k.slab([[-w, tall], [-w, 0], ...Array.from({ length: 9 }, (_, i) => { const a = Math.PI * (1 - i / 8); return [Math.cos(a) * (w - 2.6), Math.sin(a) * tall * .55]; }), [w, 0], [w, tall]], deep, STONE, o.x, y, o.z, ry); };
      beam(deck - 8.5, 5.6, 3); beam(62, 8, 2.4); beam(SEA_TOWER_M - 21, 10, 2.4);
      [-1, 1].forEach(d => { const [x, z] = put(0, d * 1.35), g = k.star(2.6, .5, GOLD); g.rotateY(ry); g.translate(x, SEA_TOWER_M - 13.5, z); });
    }, mats));
  });
  // where its cables are held: a pair of turrets at either end
  [[0, 1], [L, -1]].forEach(([m, way]) => seaPiece(fair, grp, 'bridge', 2600, seaKit(k => [-1, 1].forEach(s => {
    const [x, y, z] = at(p.from + m - way * 1.5, s * 7.6, 0), low = Math.min(y - 3, fair.stand(x, z) - 2);
    k.cyl(2.5, 2.2, y + 7 - low, STONE, x, low, z, 10); k.cyl(2.6, 2.6, .7, 0xb8a888, x, y + 7, z, 10); for (let i = 0; i < 7; i++) { const a = i * .9; k.box(.9, 1, .5, STONE, x + Math.sin(a) * 2.2, y + 7.6, z + Math.cos(a) * 2.2, a); }
    k.cone(2, 5, way > 0 ? TEAL : RED, x, y + 7.7, z, 10); k.ball(.3, GOLD, x, y + 12.8, z); k.glow(() => k.cyl(2.45, 2.42, .8, 0xffe2a0, x, y + 4, z, 10));
  }), mats)));
}

// ---- the tunnels through the rocks ----
// the arch inside, from its left foot over its top to its right one: metres right of the road's middle and over it
const ROCK_ARCH = [[-4.95, -.6], [-5.05, 1.1], [-4.9, 3.1], [-3.9, 4.6], [-2.2, 5.6], [0, 6], [2.2, 5.6], [3.9, 4.6], [4.9, 3.1], [5.05, 1.1], [4.95, -.6]];
const ROCK_STEP_M = 4, [WINDOW_TONE, ...ROCK_TONES] = [0x877a68, 0x9a8874, 0x7d6e60, 0x8d7b6a].map(c => new THREE.Color(c).toArray());
// its lamps, metres of the route, one every 16 m
const rockLamps = p => Array.from({ length: Math.floor((p.to - p.from - 10) / 16) + 1 }, (_, i) => p.from + 8 + 16 * i);
// How light it is inside, at s and (u, v) of the arch: by its lamps, each at the top, warm, and by the day at its ends and windows
function rockLight(p, s, u, v, windows) {
  const lamp = rockLamps(p).reduce((sum, at) => sum + (Math.abs(s - at) < 30 ? 1 / (1 + ((s - at) ** 2 + u * u * .7 + (5.3 - v) ** 2) / 13) : 0), 0);
  let day = Math.exp(-Math.max(0, Math.min(s - p.from, p.to - s)) / 7);
  windows.forEach(w => { day = Math.max(day, .75 * Math.exp(-Math.hypot(s - w.s, (u - w.side * 5) * .7) / 4)); });
  return [.17 + lamp * 1.35 + day * .8, .16 + lamp * 1.02 + day * .84, .17 + lamp * .62 + day * .88];
}
function seaRock(fair, grp, p) {
  const { T, mats } = fair, at = seaAt(T), ss = seaRange(p.from, p.to, ROCK_STEP_M), step = ss[1] - ss[0], J = ROCK_ARCH.length;
  const rough = (i, j, k) => hash2(Math.round(p.from) + i * 3.7 + k * 91, j * 5.3 + k * 17);
  // windows out to the sea on the side its slope falls to, each two rings long with as much rock between; the wall is thin from
  // three rings before the first to three past the last -- thick between them, its rough ends stood in every window's view
  const falls = s => [-1, 1].map(side => { const [x, y, z] = at(s, side * 15, 0); return fair.stand(x, z) - y; }), windows = [];
  for (let i = 3; i < ss.length - 4; i += 4) { const f = falls(ss[i + 1]), k = f[0] < f[1] ? 0 : 1; if (f[k] < -2) [i, i + 1].forEach(n => windows.push({ i: n, j: k ? J - 3 : 1, s: ss[n] + step / 2, side: k ? 1 : -1 })); }
  const thin = (i, side) => i > 0 && i < ss.length - 1 && windows.some(w => w.side === side && Math.abs(w.i + .5 - i) < 4);
  const isWindow = (i, j) => windows.some(w => w.i === i && w.j === j);
  const inner = ss.map((s, i) => ROCK_ARCH.map(([u, v], j) => { const r = j && j < J - 1 ? rough(i, j, 1) * .5 : 0; return at(s, u * (1 + r * .09), v + (j > 1 && j < J - 2 ? r * .8 : 0)); }));
  const outer = ss.map((s, i) => ROCK_ARCH.map(([u, v], j) => {
    const q = rough(i, j, 2), side = Math.sign(u), gallery = thin(i, side), thick = (i === 0 || i === ss.length - 1 ? 2.2 : 3.2) + q * 3.4;
    if (j === 0 || j === J - 1) { const [x, y, z] = at(s, side * (gallery ? 6.6 : 7.4), 0); return [x, Math.min(y - 11, fair.stand(x, z) - 1), z]; } // down into the land, also where a cliff falls off right beside it
    if (gallery && (v < 3.2)) return at(s, u + side * (v < 2 ? 1.1 : 1.5), v + (v < 2 ? -.25 : .5)); // its sill and its lintel
    const l = Math.hypot(u, Math.max(.6, v - 1.4)); return at(s, clamp(u + u / l * thick * 1.15, -12, 12), v + Math.max(.3, v - 1.4) / l * thick + (j === 1 || j === J - 2 ? .6 : 0));
  }));
  const shade = (c, l) => c.map((x, k) => Math.min(1, x * l[k])), tone = (i, j) => ROCK_TONES[Math.floor(rough(i, j, 3) * 3)];
  const inside = (i, j) => shade(tone(i, j), rockLight(p, ss[i], ...ROCK_ARCH[j], windows));
  for (let a = 0; a < ss.length - 1; a += 25) {
    const b = Math.min(ss.length - 1, a + 25), rock = seaShape(), lit = seaShape(), dark = seaShape();
    lit.skin(inner.slice(a, b + 1), (i, j) => inside(a + i, j), false, (i, j) => isWindow(a + i, j));
    for (let i = a; i < b; i++) for (let j = 0; j < J - 1; j++) if (!isWindow(i, j)) { const c = ROCK_TONES[Math.floor(rough(i, j, 4) * 3)]; rock.quad(outer[i][j], outer[i][j + 1], outer[i + 1][j + 1], outer[i + 1][j], c); }
    windows.filter(w => w.i >= a && w.i < b).forEach(({ i, j }) => [!isWindow(i - 1, j) && [i, j, i, j + 1], [i, j + 1, i + 1, j + 1], !isWindow(i + 1, j) && [i + 1, j + 1, i + 1, j], [i + 1, j, i, j]].filter(Boolean).forEach(([i0, j0, i1, j1]) => lit.quad(inner[i0][j0], inner[i1][j1], outer[i1][j1], outer[i0][j0], WINDOW_TONE)));
    // its faces at either end, the stones of an arch round its mouth
    [[0, a === 0], [ss.length - 1, b === ss.length - 1]].forEach(([i, here]) => { if (here) for (let j = 0; j < J - 1; j++) rock.quad(inner[i][j], inner[i][j + 1], outer[i][j + 1], outer[i][j], ROCK_TONES[j % 3]); });
    // the road and its shoulders darker in there, as its walls are
    const floor = seaRange(ss[a], ss[b], ROCK_STEP_M).map(s => [-4.9, -2, 2, 4.9].map(u => at(s, u, ROAD_LIFT_M + .03))), us = [-4.9, -2, 2, 4.9], sf = seaRange(ss[a], ss[b], ROCK_STEP_M);
    dark.skin(floor, (i, j) => rockLight(p, sf[i], us[j], 0, windows).map(l => Math.min(1, .3 + l * .8)));
    const stones = fairyKit(); // the lamps' light painted on them, as on its walls: as lights (seaKit's glow) they burnt by night in the app (review)
    const things = seaKit(k => {
      // a frame of hewn stones round each window
      windows.filter((w, n) => n % 2 === 0 && w.i >= a && w.i < b).forEach(({ i, j }) => {
        const edge = (i0, j0, i1, j1, c) => stones.bar(inner[i0][j0], inner[i1][j1], .5, .42, c);
        [j, j + 1].forEach(n => [0, 1].forEach(d => edge(i + d, n, i + d + 1, n, d === n % 2 ? 0xa3957f : 0x8f826e))); [0, 2].forEach(d => edge(i + d, j, i + d, j + 1, 0x978a75));
      });
      for (const s of rockLamps(p)) if (s >= ss[a] && s < ss[b]) { const [x, y, z] = at(s, 0, 5.15); k.glow(() => { k.ball(.24, 0xffe7ac, x, y, z, 1, 1.25, 1, 7); k.cone(.34, .22, 0x4a3b2c, x, y + .28, z, 7); k.bar([x, y + .4, z], [x, y + 1, z], .05, .05, 0x3a3029); }); }
      for (let i = a + 1; i < b; i++) {
        const q = rough(i, 7, 5), side = rough(i, 8, 5) < .5 ? -1 : 1, s = ss[i] + q;
        if (i % 3 === 0 && !windows.some(w => w.side === side && Math.abs(w.s - s) < 5)) { const c = [0x7cf0ff, 0xc08aff, 0x9affb0, 0xff9ae0][Math.floor(q * 4)], o = sampleAt(T, s, {}); k.glow(() => [[0, 1.3, .2, 0], [.35, .8, .15, .5], [-.3, .9, .15, -.45]].forEach(([d, h, r, l]) => k.cone(r, h, c, o.x + o.rx * side * 4.72 + o.tx * d, o.y - .05, o.z + o.rz * side * 4.72 + o.tz * d, 5, l, side * .25))); }
        k.glow(() => { for (let n = 0; n < 4; n++) { const j = 3 + Math.floor(rough(i, n, 6) * 5), f = rough(i, n, 7), A = inner[i][j], B = inner[i + 1][Math.min(J - 1, j + 1)]; k.ball(.05, n % 2 ? 0xb8ff9a : 0x8affe8, A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f - .08, A[2] + (B[2] - A[2]) * f, 1, 1, 1, 3); } }); // glow-worms
        if (q > .45) { const j = 4 + Math.floor(q * 3), [x, y, z] = inner[i][j], l = rockLight(p, ss[i], ROCK_ARCH[j][0], 4.6, windows), c = new THREE.Color().setRGB(...shade(tone(i, 2), l)).getHex(); stones.cone(.18 + q * .12, .5 + q * .9, c, x, y + .1, z, 5, Math.PI); }
      }
    }, mats);
    seaPiece(fair, grp, 'rockTunnel', 2200, [[rock.geometry(), mats.lit]]);
    seaPiece(fair, grp, 'rockInside', 400, [[fairyMerge([lit.geometry(), ...stones.parts[''].lit]), mats.glow], ...things, [dark.geometry(), new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, blending: THREE.MultiplyBlending, premultipliedAlpha: true, fog: false })]]);
  }
  // the mouths: a ring of hewn stones round each, a timber frame within, a lantern at either side
  [[p.from, 1], [p.to, -1]].forEach(([s, way]) => seaPiece(fair, grp, 'rockTunnel', 900, seaKit(k => {
    const o = sampleAt(T, s - way * .25, {}), ry = Math.atan2(o.tx, o.tz);
    ROCK_ARCH.slice(0, -1).forEach(([u, v], i) => { const [u1, v1] = ROCK_ARCH[i + 1]; k.bar(at(s - way * .35, u * 1.06, v + .15), at(s - way * .35, u1 * 1.06, v1 + .15), 1, .95, i % 2 ? 0xb5a78f : 0x9c8e78); }); k.box(1.3, 1.9, 1.2, 0xcfc1a4, o.x - o.tx * way * .2, o.y + 5.6, o.z - o.tz * way * .2, ry);
    [1.5, 5].forEach(d => { const at2 = (u, v) => at(s + way * d, u, v); k.bar(at2(-4.7, 0), at2(-4.7, 4.4), .3, .3, 0x6f5236); k.bar(at2(4.7, 0), at2(4.7, 4.4), .3, .3, 0x6f5236); k.bar(at2(-4.9, 4.4), at2(4.9, 4.4), .34, .34, 0x7c5c3c); k.bar(at2(-4.7, 3.1), at2(-3.2, 4.4), .2, .2, 0x6f5236); k.bar(at2(4.7, 3.1), at2(3.2, 4.4), .2, .2, 0x6f5236); });
    [-1, 1].forEach(d => { const [x, y, z] = at(s - way * .9, d * 5.7, 2.7); k.glow(() => k.ball(.26, 0xffe2a0, x, y, z, 1, 1.2, 1, 7)); k.cone(.36, .25, 0x3a3029, x, y + .3, z, 7); k.bar([x, y + .5, z], at(s, d * 5.7, 3.4), .07, .07, 0x3a3029); });
  }, mats)));
  for (let i = 0; i < Math.round((p.to - p.from) / 28); i++) {
    const def = FAIRY_ANIMALS.bat, g = fairyFigure(def.build, null, mats), sc = 1.3 + hash2(i, p.from) * .8; g.scale.setScalar(sc); g.name = 'animal'; g.userData.kind = 'bat'; grp.add(g);
    const long = Math.min(26, (p.to - p.from) / 2 - 6), s = p.from + long + 4 + hash2(p.from, i * 7) * Math.max(0, p.to - p.from - 2 * long - 8), o = sampleAt(T, s, {});
    fair.animals.push({ kind: 'bat', def, move: 'flit', ph: i * 17.3, sc, side: 1, T, s, x: o.x, z: o.z, y: 0, dir: 0, len: long, r: 0, g });
  }
}
addAnimal('bat', { flock: true, colours: [0x3a3340], size: [1.3, 2], far: 110, flap: 13, build: k => {
  k.ball(.09, 0x4a3f4f, 0, 0, 0, 1, 1, 1.7, 6); k.ball(.075, 0x4a3f4f, 0, .04, .15, 1, 1, 1, 6); [-1, 1].forEach(s => { k.cone(.03, .1, 0x4a3f4f, s * .04, .09, .14, 4); k.ball(.014, 0xffe14a, s * .03, .05, .215, 1, 1, 1, 4); });
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .05, .03, 0); k.slab([[0, .12], [s * .28, .2], [s * .55, .06], [s * .42, -.08], [s * .3, -.02], [s * .18, -.13], [0, -.1]], 0, 0x2f2936, s * .05, .03, 0, 0, Math.PI / 2); });
} });
const _bat = {};
// to and fro along a tunnel, from side to side and up and down under its roof (bats)
FAIRY_MOVES.flit = (a, t) => {
  const q = t * .21 + a.ph, s = a.s + Math.sin(q) * a.len, u = Math.sin(t * .9 + a.ph) * 2.4, du = Math.cos(t * .9 + a.ph) * 2.16, v = Math.cos(q) * a.len * .21; sampleAt(a.T, s, _bat);
  return { x: _bat.x + _bat.rx * u, z: _bat.z + _bat.rz * u, up: _bat.y + 4 + Math.sin(t * 2.3 + a.ph) * .55, head: Math.atan2(_bat.tx * v + _bat.rx * du, _bat.tz * v + _bat.rz * du), gait: 1, bank: -du * .2 };
};

// ---- the tunnel of glass ----
// its section, from its left foot over its top to its right one and on under the road: on the sea's floor an arch, over the rift a tube
const GLASS_ARCH = [[-4.7, -.45], [-4.75, 1.4], [-4.35, 3], [-3.25, 4.35], [-1.7, 5.15], [0, 5.4], [1.7, 5.15], [3.25, 4.35], [4.35, 3], [4.75, 1.4], [4.7, -.45], [2.9, -.5], [1, -.5], [-1, -.5], [-2.9, -.5]];
const GLASS_TUBE = GLASS_ARCH.map((_, i) => { const a = (i < 11 ? -2.2 + i * .44 : 2.2 + (i - 10) * (2 * Math.PI - 4.4) / 5); return [Math.sin(a) * 5.15, .5 + Math.cos(a) * 5.15]; });
const GLASS_RIB_M = 10, GLASS_MORPH_M = 16;
// how much of a tube it is at s: 0 an arch, 1 a tube
const glassTube = (p, s) => p.tube ? smooth(Math.min(s - p.tube[0] + GLASS_MORPH_M, p.tube[1] + GLASS_MORPH_M - s) / GLASS_MORPH_M) : 0;
const glassAt = (p, s, j) => { const f = glassTube(p, s), A = GLASS_ARCH[j], B = GLASS_TUBE[j]; return [A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f]; };
// how wide the arch is, from its middle, h metres over its road; 0 over its top
function glassHalf(h) {
  if (h <= 1.4) return 4.75;
  for (let j = 9; j > 5; j--) { const [u1, v1] = GLASS_ARCH[j], [u0, v0] = GLASS_ARCH[j - 1]; if (h <= v0) return u1 + (u0 - u1) * (h - v1) / (v0 - v1); }
  return 0;
}
function seaGlass(fair, grp, p) {
  const { T, mats } = fair, at = seaAt(T), pane = new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, side: THREE.DoubleSide }), STEEL = 0xc9d6dc;
  const M = new THREE.Matrix4(), rib = k => tube => { const ring = i => { const [u, v] = (tube ? GLASS_TUBE : GLASS_ARCH)[i]; return [u, v]; }, n = tube ? 15 : 11; for (let i = 0; i < (tube ? 15 : 10); i++) k.bar([...ring(i), 0], [...ring((i + 1) % n), 0], .2, .26, STEEL); };
  const ribs = [false, true].map(tube => { const k = fairyKit(); rib(k)(tube); return fairyMerge(k.parts[''].lit); });
  // the glass: clear at its sides, a little of the sky's shine along its shoulders
  const SHINE = [.1, .1, .13, .5, .12, .26, .12, .5, .13, .1, .1, .12, .16, .16, .12];
  seaCut(p.from, p.to).forEach(([a, b]) => {
    const ss = seaRange(a, b, 8), glass = seaShape(true), rings = ss.map(s => GLASS_ARCH.map((_, j) => at(s, ...glassAt(p, s, j))));
    glass.skin(rings, (i, j) => [.72, .93, 1, SHINE[j]], true, (i, j) => j >= 10 && glassTube(p, ss[i]) < .5); // under the road of an arch lies the floor
    const own = seaKit(k => {
      const strip = (j, w, c, f) => k.skin(ss.map(s => { const [u, v] = glassAt(p, s, j); return [[-w, -w], [w, -w], [w, w], [-w, w]].map(([x, y]) => [...at(s, u + x, v + y), 0]); }), [c]);
      [3, 5, 7].forEach(j => strip(j, .07, STEEL)); [0, 10].forEach(j => strip(j, .16, 0x8fa6b0));
      const deck = ss.filter(s => glassTube(p, s) > 0); if (deck.length > 1) k.skin(deck.map(s => [[-4.02, -.03], [-4.02, -.45], [0, -.6], [4.02, -.45], [4.02, -.03]].map(([u, v]) => [...at(s, u, v), 0])), [0x6f8791]); // the road's own floor in the tube
      k.glow(() => [-1, 1].forEach(s => k.skin(ss.map(q => [[0, 0], [.05, 0], [.05, .05], [0, .05]].map(([x, y]) => [...at(q, s * (3.9 + x), .08 + y), 0])), [0x7fdcec]))); // a line of light at either foot
    }, mats);
    const places = [[], []], o = {};
    for (let n = Math.ceil((a - p.from) / GLASS_RIB_M); p.from + n * GLASS_RIB_M < b; n++) {
      const s = p.from + n * GLASS_RIB_M; sampleAt(T, s, o); const grade = T.L > s + 4 ? (at(s + 4, 0, 0)[1] - o.y) / 4 : 0;
      M.makeBasis(new THREE.Vector3(o.rx, 0, o.rz), new THREE.Vector3(-o.tx * grade, 1, -o.tz * grade).normalize(), new THREE.Vector3(o.tx, grade, o.tz).normalize()); M.setPosition(o.x, o.y, o.z);
      const f = glassTube(p, s); if (f === 0 || f === 1) places[f].push(M.clone());
    }
    seaPiece(fair, grp, 'glass', 330, [[glass.geometry(), pane, { order: 3 }], ...own, ...places.map((list, i) => list.length && [ribs[i], mats.inst, { at: list }]).filter(Boolean), ...seaRays(fair, a, b), ...seaBubbles(fair, a, b)]);
  });
  // a stone gate at either end, grown over with what the sea brings
  [[p.from, 1], [p.to, -1]].forEach(([s, way]) => seaPiece(fair, grp, 'glass', 1500, seaKit(k => {
    const o = sampleAt(T, s, {}), ry = Math.atan2(o.tx, o.tz);
    [[6.1, .95, 0x9a9486, 0], [5.5, .55, 0xcfc6b0, way * -.5]].forEach(([R, r, c, d]) => k.torus(R, r, c, o.x + o.tx * d, o.y - .2, o.z + o.tz * d, Math.PI, 0, ry, 0, 16));
    [-1, 1].forEach(d => { const [x, y, z] = at(s, d * 6.1, -.5); k.cyl(1.25, 1.1, 1.6, 0x857f72, x, y - 1, z, 9); [[.5, 1, 0xff7a8a], [-.6, 1.3, 0xffb02e], [.1, 2.3, 0xd06cf0]].forEach(([e, v, c], i) => { const q = at(s - way * .95, d * (6.1 + e), v); k.ball(.3, c, ...q, 1.2, .9, .8, 6); }); k.glow(() => k.ball(.32, 0xbff6ff, ...at(s - way * .6, d * 6.1, 7.2 - 2.4), 1, 1, 1, 8)); });
    for (let i = 0; i < 5; i++) { const a = .5 + i * .535, q = at(s - way * 1.05, Math.cos(a) * 6.2, -.2 + Math.sin(a) * 6.2); k.ball(.34, [0xffe0a8, 0xff9ab0, 0xffffff][i % 3], ...q, 1, 1, .6, 7); }
  }, mats)));
  seaUnder(fair, grp, p);
}
// how high the crown of the tunnel at s is over its road, 0 in the open
function seaCrown(T, s) {
  const m = ((s % T.L) + T.L) % T.L, p = T.route.through.find(q => q.k !== 'bridge' && m > q.from - 1 && m < q.to + 1);
  return p ? (p.k === 'rock' ? ROCK_ARCH : GLASS_ARCH)[5][1] : 0;
}
// Where the tunnel comes out of the sea no water lies in it: its outline there at the water's level, [x, z] each, for the
// water to be laid round it (js/land.js addSea). Hidden by lids no one sees, a hand over and a hand under the surface, it
// stood across the whole view as the rider's eyes came to its level: the camera cut the lid next to them off (review)
function seaHollows(T) {
  const at = seaAt(T), runs = [];
  (T.route.through || []).filter(p => p.k === 'glass').forEach(p => {
    const half = s => { const y = at(s, 0, 0)[1]; return y < .9 ? glassHalf(-y) : 0; }, mid = s => { const [x, , z] = at(s, 0, 0); return [x, z]; };
    for (let s = p.from, run = null; s <= p.to; s += 3) {
      const w = half(s); if (!w) { run = null; continue; }
      if (!run) { runs.push(run = [[], []]); if (half(s - 3) === 0 && at(s, 0, 0)[1] < -2) run[0].push(mid(s - 3)); } // its crown's tip
      [-w, w].forEach((u, i) => { const [x, , z] = at(s, u, 0); run[i].push([x, z]); });
      if (half(s + 3) === 0) run[0].push(mid(s + 3));
    }
  });
  return runs.map(([left, right]) => [...left, ...right.reverse()]);
}
// shafts of light down through the water by the tunnel, and columns of bubbles up from the floor
function seaRays(fair, a, b) {
  const T = fair.T, at = seaAt(T), rays = seaShape(true), n = Math.round((b - a) / 16);
  for (let i = 0; i < n; i++) {
    const s = a + (i + hash2(a, i)) * 16, side = i % 2 ? 1 : -1, u = side * (7 + hash2(i, a) * 20), [x, y, z] = at(s, u, 0); if (y > -7) continue;
    const low = Math.max(fair.stand(x, z), y - 14), lean = (-low) * .28, w = .5 + hash2(i, a + 5), bright = .1 + hash2(i + 9, a) * .1;
    [[1, 0], [.35, .94]].forEach(([c, d]) => rays.quad([x - c * w, -.2, z - d * w], [x + c * w, -.2, z + d * w], [x + lean + c * w * 2.6, low, z + lean * .7 + d * w * 2.6], [x + lean - c * w * 2.6, low, z + lean * .7 - d * w * 2.6], [.75, 1, .95, bright], [.75, 1, .95, bright], [.5, .9, 1, 0], [.5, .9, 1, 0]));
  }
  const g = rays.geometry();
  return g ? [[g, new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, fog: false }), { order: 4, tick: m => t => { m.material.opacity = (.8 + Math.sin(t * .6 + a) * .2) * seaDay(); } }]] : [];
}
const SEA_BUBBLE_M = 1.6; // from one of a column to the next
let seaDrop = null; // a bubble's picture
function seaBubbles(fair, a, b) {
  const T = fair.T, at = seaAt(T), P = [];
  for (let s = a + 9; s < b; s += 17) {
    const side = hash2(s, 3) < .5 ? -1 : 1, [x, y, z] = at(s, side * (6.2 + hash2(s, 5) * 9), 0), low = Math.max(fair.stand(x, z), y - 25);
    for (let v = low; v < -1.2 - SEA_BUBBLE_M; v += SEA_BUBBLE_M / 2) { const k = Math.round((v - low) * 10); P.push(x + Math.sin(v * .9) * .35 + (hash2(k, s) - .5) * .5, v, z + Math.cos(v * .7) * .35 + (hash2(s, k) - .5) * .5); }
  }
  if (!P.length) return [];
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
  if (!seaDrop || !seaDrop.image) seaDrop = canvasTex(32, 32, c => { c.strokeStyle = '#eafcff'; c.lineWidth = 3; c.beginPath(); c.arc(16, 16, 12, 0, 7); c.stroke(); c.fillStyle = 'rgba(210,245,255,.28)'; c.fill(); c.fillStyle = '#fff'; c.beginPath(); c.arc(12, 11, 3.4, 0, 7); c.fill(); });
  return [[g, new THREE.PointsMaterial({ map: seaDrop.clone(), size: .34, transparent: true, depthWrite: false }), { points: true, order: 4, tick: m => t => { m.position.y = t * 1.1 % SEA_BUBBLE_M; } }]];
}

// ---- the sea from under ----
// The water's surface over one's head: the same as from above, its other side, light running over it in nets
const SEA_SHUT_M = -9; // from so deep, in the water's fog, nothing over the sea is seen through the glass's top where that comes out of it
function seaUnder(fair, grp, p) {
  const T = fair.T, tops = grp.children.filter(m => m.name === 'water' || m.name === 'surf'), near = tops.find(m => m.userData.sea === 'near'); if (!near) return;
  const roof = new THREE.Mesh(near.geometry, new THREE.ShaderMaterial({
    side: THREE.BackSide, uniforms: { time: { value: 0 }, day: { value: 1 }, fogCol: { value: scene.fog.color }, thick: { value: 0 } },
    vertexShader: '#include <common>\n#include <logdepthbuf_pars_vertex>\nvarying vec3 vP;\nvoid main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);\n#include <logdepthbuf_vertex>\n}',
    fragmentShader: '#include <common>\n#include <logdepthbuf_pars_fragment>\nuniform float time, day, thick; uniform vec3 fogCol; varying vec3 vP;\n'
      + 'float net(vec2 p){ float v = 0.0; for (int i = 0; i < 3; i++) { float k = float(i); p += vec2(sin(p.y * .9 + time * .7 + k), cos(p.x * .8 - time * .6 + k * 2.)) * .6; v += abs(sin(p.x + k) * cos(p.y - k)); } return pow(clamp(1.0 - v / 2.1, 0.0, 1.0), 2.5); }\n'
      + 'void main(){\n#include <logdepthbuf_fragment>\nfloat d = length(cameraPosition - vP); float light = net(vP.xz * .32) + .5 * net(vP.zx * .13 + 4.); vec3 col = (vec3(.16, .55, .66) + vec3(.62, .85, .8) * light) * day; float f = 1.0 - exp(-thick * thick * d * d); gl_FragColor = vec4(mix(col, fogCol, f), 1.0); }'
  }));
  roof.name = 'seaRoof'; roof.renderOrder = 2; roof.visible = false; roof.frustumCulled = false; grp.add(roof);
  const wall = new THREE.Mesh(new THREE.CylinderGeometry(1300, 1300, 400, 24, 1, true), new THREE.MeshBasicMaterial({ color: 0x0e5a7d, side: THREE.DoubleSide })); wall.name = 'seaFar'; wall.visible = false; wall.frustumCulled = false; grp.add(wall); // what lies so far off is all fog, up to the water's level: higher, it stood as a belt over the horizon
  // the dark of the rift under the tube: veils one under another
  if (p.tube) {
    const at = seaAt(T), mid = (p.tube[0] + p.tube[1]) / 2, [x, y, z] = at(mid, 0, 0), veils = seaShape(true), R = (p.tube[1] - p.tube[0]) * .75;
    [-26, -36, -48, -62, -80].forEach(v => { const rim = Array.from({ length: 13 }, (_, i) => [x + Math.sin(i * Math.PI / 6) * R * 1.5, y + v, z + Math.cos(i * Math.PI / 6) * R]); for (let i = 0; i < 12; i++) veils.quad([x, y + v, z], rim[i], rim[i + 1], rim[i + 1], [.006, .05, .1, .42], [.006, .05, .1, .42], [.006, .05, .1, .42], [.006, .05, .1, .42]); });
    const m = new THREE.Mesh(veils.geometry(), new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, side: THREE.DoubleSide })); m.name = 'abyss'; m.visible = false; m.renderOrder = 2; grp.add(m); roof.userData.abyss = m;
  }
  const rocks = (T.route.through || []).filter(q => q.k === 'rock');
  // what is not seen is not drawn: from under the water what stands over it, from elsewhere what lies under it
  const lives = kind => (FAIRY_PLANTS[kind] || FAIRY_ANIMALS[kind] || { lives: 'works' }).lives, wet = [], dry = [];
  [...fair.chunks, ...fair.animals].forEach(c => { const l = lives(c.kind); if (l === 'bed' || l === 'deep') wet.push(c); else if (!l) dry.push(c); });
  const hide = c => { if (c.g) c.g.visible = false; else c.meshes.forEach(m => { m.visible = false; }); };
  roof.userData.tick = t => {
    const vm = inView().vis || inView(), s = ((vm.s % T.L) + T.L) % T.L, glass = s > p.from - 30 && s < p.to + 30, y = camera.position.y, under = glass && y < 0;
    roof.visible = wall.visible = under; wall.position.set(camera.position.x, -wall.geometry.parameters.height / 2, camera.position.z); tops.forEach(m => { m.visible = !under; }); if (roof.userData.abyss) roof.userData.abyss.visible = under;
    if (under && y < SEA_SHUT_M) dry.forEach(hide); else if (!glass) wet.forEach(hide);
    const sunk = glass ? clamp((.35 - y) / 1.3, 0, 1) : 0, inRock = rocks.reduce((k, q) => Math.max(k, clamp(Math.min(s - q.from, q.to - s) / 9, 0, 1)), 0);
    if (!sunk && !inRock) { seaDry(); return; }
    // the water's own fog and light, deeper blue the deeper, dark by night as the day's own is; or the lamps' of a tunnel in the rock
    const day = seaDay(), deep = clamp(-y / 30, 0, 1), rift = p.tube ? smooth(Math.min(s - p.tube[0] + 60, p.tube[1] + 60 - s) / 160) : 0;
    const c = [.2 - .14 * deep - .03 * rift, .62 - .22 * deep - .12 * rift, .72 - .14 * deep - .14 * rift], to = (o, k, v, w = sunk) => seaLend(o, k, own => own + (v(own) - own) * w);
    ['r', 'g', 'b'].forEach((k, i) => {
      to(scene.fog.color, k, () => c[i] * day);
      to(sun.color, k, own => own * [.55, .95, 1][i]); to(hemi.color, k, own => sunk ? own * [.62, .95, 1][i] : [1, .82, .58][i], sunk || inRock); to(hemi.groundColor, k, own => sunk ? [.16, .36, .42][i] * day : [.5, .4, .3][i], sunk || inRock);
    });
    to(scene.fog, 'density', () => .0092 + .0045 * deep); to(sun, 'intensity', own => own * (sunk ? .62 : .2), sunk || inRock); to(hemi, 'intensity', own => sunk ? own * 1.15 : Math.max(own, .5 + 1.9 * day), sunk || inRock);
    roof.material.uniforms.time.value = t % 1000; roof.material.uniforms.day.value = day; roof.material.uniforms.thick.value = scene.fog.density;
  };
}
// The page's own fog and lights, lent to the sea for a frame: each with what it was before, unless somebody has set it since
// (the desktop app's sky does, every frame), and given back as the rider comes out (seaDry)
const SEA_LENT = new Map();
const seaKept = (o, k) => { if (!SEA_LENT.has(o)) SEA_LENT.set(o, {}); return SEA_LENT.get(o); };
function seaOwn(o, k) { const e = seaKept(o)[k]; return e && o[k] === e.lent ? e.own : o[k]; }
function seaLend(o, k, f) { const own = seaOwn(o, k); o[k] = f(own); seaKept(o)[k] = { own, lent: o[k] }; }
// how light the day is, by its haze: 1 at noon, .1 by night
const seaDay = () => clamp(seaOwn(scene.fog.color, 'g') / .8, .1, 1);
function seaDry() { SEA_LENT.forEach((all, o) => Object.keys(all).forEach(k => { o[k] = seaOwn(o, k); })); SEA_LENT.clear(); }
