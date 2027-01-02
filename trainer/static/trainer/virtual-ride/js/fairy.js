'use strict';
/* ---------------- The kids' maps: biomes, what grows and moves in them, stars (maps/fairyland) ---------------- */
// (the maintainer, 2026-12-06, tmp/tasks.txt task 5) A route may carry biomes (js/maps.js): stretches of it, each from
// m metres on, with its ground's colours, the plants that grow in it and the animals that may live there. The road,
// its heights and where each biome lies are the route's own and never change; where each plant grows, which animals
// are there today and how each moves are drawn anew every day -- "today a hedgehog is here, yesterday there was
// none" -- from the day's seed (rideSeed), and they move by the real time of that day (fairyClock): every rider that
// day, alone or together, anywhere, sees one world, one dragon in one place (the maintainer, 2026-12-07). A route
// without biomes is built as it always was: nothing here runs for it.
const FAIRY_PLANTS = {}, FAIRY_ANIMALS = {}, FAIRY_MOVES = {};
// A plant's model (fairy/plants.js): build(k) lays its shapes with the kit (fairyKit); size [least, most] the scale an
// instance takes; tint the colours an instance's tinted shapes take, one at random; far the metres from the camera it
// is drawn within; trunk [metres, width] for a tree, whose trunk is drawn with the scenery's own trees (js/world.js
// addTrees), so that the scene's checks of trees hold for it; lean radians it may lean; sink metres into the ground;
// room the metres it spreads round its foot, kept off the road's shoulder by as much; face, a house's: its front (+z)
// to the road -- turned any way, many showed the road a blank back wall (review, 2026-12-06); float, a low cloud's:
// metres its foot hangs over the highest ground under it, times its size; bloom: butterflies and bees stop at it
// (fairyRound); lives, by a sea (js/maps.js "sea"): on dry land where it says nothing, "sea" afloat on it, its foot `sink`
// metres under, "bed" on its floor, `tall` metres of water over it.
function addPlant(kind, def) { FAIRY_PLANTS[kind] = def; }
// An animal's model (fairy/animals.js): build(k) lays its shapes, the moving parts as k.part(name, x, y, z) -- wings,
// legs, a tail, a head, an arm, by the start of their names --; colours the colour an animal takes, one at random;
// size [least, most]; speed metres a second; far the metres it is drawn within; flap and step how fast its wings beat
// and its legs swing; loop its round's [least, most] radius, long times the line it walks; flock: many at once, drawn
// together (fairyFlocks); lives, by a sea: on dry land where it says nothing, "sea" on its water, `clear` metres off the
// road over it, "bed" on its floor, "deep" between the two (fairyAfloat).
function addAnimal(kind, def) { FAIRY_ANIMALS[kind] = def; }

// One world a day (the maintainer, 2026-12-07): a route with biomes is drawn anew at midnight UTC, the same that day
// on every page -- a ride keeps the day it started in, a ride together the day of its start, whenever its riders
// joined -- and needs no server: the day is the site's time (the page's clock, set by the server's once the page is
// connected, js/group-ride.js),
// the seed the route's id and the day. A day by each rider's own midnight would give riders of two time zones two
// worlds at one moment.
const FAIRY_DAY_MS = 86400e3;
let fairyRideDay = 0; // the day of the seed drawn last, ms: the ride's clock counts from it (fairyStart)
function fairySiteNow() { return Date.now() + (typeof MP !== 'undefined' ? MP.offset || 0 : 0); }
// a ride together's day is its start's on the server (startUtc), the same for all of its members: taken from their
// own clocks, a start at midnight could fall on two days as their offsets moved (review, 2026-12-07)
function fairyDay() {
  const g = typeof groupRide !== 'undefined' ? groupRide : null;
  const at = g && Number.isFinite(g.startUtc) ? g.startUtc
    : g && (g.raceAt ?? g.startAt) != null ? (g.raceAt ?? g.startAt) + (MP.offset || 0) : fairySiteNow();
  return Math.floor(at / FAIRY_DAY_MS) * FAIRY_DAY_MS;
}
// The ride's seed on a route drawn anew each day -- a kids' map's, its biomes, and one of a map with a sky of its own
// (js/clouds.js; the maintainer, 2026-12-08) --: its route's and its day's. null for any other route, whose world is
// built once and kept for every ride.
function rideSeed(route) {
  if (!route.biomes && !mapOf(route).sky) return null;
  fairyRideDay = fairyDay();
  let h = 2166136261; for (const ch of baseId(route) + '@' + fairyRideDay) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}
// The time of the ride's day, seconds, that its animals, smoke and eggs go by: the site's time each frame, the same
// moment on every page. Set at the ride's start and gone on with the page's own clock, it ran ahead by the time a slow
// page took to build the world, and fell behind by a sleep of under a minute (review, 2026-12-07). Before a ride's
// start, the page's clock.
function fairyClock(w) {
  const f = w.fair;
  return f.day != null ? (fairySiteNow() - f.day) / 1000 : clockT;
}

// ---- the kit a model is laid out with ----
// Shapes in metres from the model's foot, its front along +z, each coloured whole: 0xRRGGBB, or null for the colour
// each plant of its kind takes (a flower's petals); k.glow(() => ...) lays shapes lit by nothing, as bright in shade
// (lava, a star). k.part(name, x, y, z) starts a part of an animal that moves, turning about (x, y, z); k.part('')
// goes back to its body.
function fairyKit(tint = null) {
  // how finely round shapes are cut: the web's 1; the desktop app's higher presets cut them finer (appHooks.detail)
  const d = appHooks.detail || 1, cut = seg => Math.max(3, Math.round(seg * d));
  // a shape turned rz about its foot, then tipped rx, then turned ry: tipped first, then turned to face its way
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), E = new THREE.Euler(0, 0, 0, 'YXZ'), S = new THREE.Vector3(), P = new THREE.Vector3(), C = new THREE.Color();
  const parts = { '': { at: [0, 0, 0], lit: [], tint: [], glow: [] } };
  let cur = parts[''], glowing = false;
  const put = (g, c, x, y, z, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1) => {
    if (g.index) g = g.toNonIndexed();
    M.compose(P.set(x - cur.at[0], y - cur.at[1], z - cur.at[2]), Q.setFromEuler(E.set(rx, ry, rz, 'YXZ')), S.set(sx, sy, sz)); g.applyMatrix4(M);
    const own = c != null || tint != null || g.attributes.color; // a skin comes with its colours
    if (!g.attributes.color) {
      const n = g.attributes.position.count, A = new Float32Array(n * 3);
      C.set(c != null ? c : tint != null ? tint : 0xffffff);
      for (let i = 0; i < n; i++) { A[3 * i] = C.r; A[3 * i + 1] = C.g; A[3 * i + 2] = C.b; }
      g.setAttribute('color', new THREE.BufferAttribute(A, 3));
    }
    (glowing ? cur.glow : own ? cur.lit : cur.tint).push(g);
    return g;
  };
  const up = (g, h) => { g.translate(0, h / 2, 0); return g; }; // a shape standing on its base
  const k = {
    parts,
    part(name, x = 0, y = 0, z = 0) { if (!parts[name]) parts[name] = { at: [x, y, z], lit: [], tint: [], glow: [] }; cur = parts[name]; },
    glow(f) { glowing = true; f(); glowing = false; },
    // a ball, stretched sx, sy, sz times
    ball: (r, c, x = 0, y = 0, z = 0, sx = 1, sy = 1, sz = 1, seg = 7) => put(new THREE.SphereGeometry(r, cut(seg), Math.max(3, Math.round(cut(seg) * .7))), c, x, y, z, 0, 0, 0, sx, sy, sz),
    // a cone standing on its base, turned rx and rz about its foot
    cone: (r, h, c, x = 0, y = 0, z = 0, seg = 7, rx = 0, rz = 0) => put(up(new THREE.ConeGeometry(r, h, cut(seg)), h), c, x, y, z, rx, 0, rz),
    // a cylinder r0 wide at its foot, r1 at its top, turned rx and rz about its foot
    cyl: (r0, r1, h, c, x = 0, y = 0, z = 0, seg = 6, rx = 0, rz = 0) => put(up(new THREE.CylinderGeometry(r1, r0, h, cut(seg)), h), c, x, y, z, rx, 0, rz),
    box: (w, h, d, c, x = 0, y = 0, z = 0, ry = 0, rx = 0, rz = 0) => put(up(new THREE.BoxGeometry(w, h, d), h), c, x, y, z, rx, ry, rz),
    // a flat disc lying on y, tipped rx and rz
    disc: (r, c, x = 0, y = 0, z = 0, seg = 10, rx = 0, rz = 0, sx = 1, sz = 1) => put(new THREE.CircleGeometry(r, seg).rotateX(-Math.PI / 2), c, x, y, z, rx, 0, rz, sx, 1, sz),
    // a ring of tube t round a circle of radius R, standing in the x-y plane, arc radians of it from the right
    torus: (R, t, c, x = 0, y = 0, z = 0, arc = Math.PI * 2, rx = 0, ry = 0, rz = 0, seg = 16) => put(new THREE.TorusGeometry(R, t, 5, seg, arc), c, x, y, z, rx, ry, rz),
    // a turned shape: its outline [[radius, height], ...] from the bottom up
    lathe: (outline, c, x = 0, y = 0, z = 0, seg = 10, sx = 1, sy = 1, sz = 1) => put(new THREE.LatheGeometry(outline.map(p => new THREE.Vector2(p[0], p[1])), seg), c, x, y, z, 0, 0, 0, sx, sy, sz),
    // a blade of grass or a leaf w wide at its foot and h tall, bending forward `lean` radians along it, turned `turn`
    // about its foot, tipped `tip` sideways
    blade: (w, h, c, x = 0, z = 0, lean = .3, turn = 0, tip = 0, y = 0) => {
      const N = 4, pos = [];
      let px = 0, py = 0;
      const pts = [[0, 0]];
      for (let i = 1; i <= N; i++) { const a = lean * i / N; px += Math.sin(a) * h / N; py += Math.cos(a) * h / N; pts.push([px, py]); }
      for (let i = 0; i < N; i++) {
        const a = pts[i], b = pts[i + 1], wa = w / 2 * (1 - i / N), wb = w / 2 * (1 - (i + 1) / N);
        pos.push(-wa, a[1], a[0], wa, a[1], a[0], wb, b[1], b[0], -wa, a[1], a[0], wb, b[1], b[0], -wb, b[1], b[0]);
      }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
      return put(g, c, x, y, z, 0, turn, tip);
    },
    // a flat leaf: an oval w wide and l long from its foot, tipped up `tilt` radians, turned `turn`
    leaf: (w, l, c, x = 0, y = 0, z = 0, tilt = 0, turn = 0) => {
      const g = new THREE.CircleGeometry(.5, 10).rotateX(-Math.PI / 2); g.scale(w, 1, l); g.translate(0, 0, l / 2);
      g.rotateX(-tilt); g.rotateY(turn);
      return put(g, c, x, y, z);
    },
    // a bar w wide and d deep from one place to another, [x, y, z] each: a strut, a rail, a cable
    bar: (from, to, w, d, c) => {
      const v = to.map((n, i) => n - from[i]), h = Math.hypot(...v) || 1e-6;
      return put(up(new THREE.BoxGeometry(w, h, d), h), c, ...from, Math.acos(clamp(v[1] / h, -1, 1)), Math.atan2(v[0], v[2]));
    },
    // a flat shape, its outline [[x, y], ...], d thick along z about its place, its holes, outlines too, through it; a
    // sheet where d is 0: a gable, a wedge, a wall with an arch in it, a painted sign
    slab: (outline, d, c, x = 0, y = 0, z = 0, ry = 0, rx = 0, rz = 0, holes = []) => {
      const line = pts => pts.map(p => new THREE.Vector2(p[0], p[1])), s = new THREE.Shape(line(outline)); s.holes = holes.map(h => new THREE.Path(line(h)));
      return put(d ? new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false }).translate(0, 0, -d / 2) : new THREE.ShapeGeometry(s), c, x, y, z, rx, ry, rz);
    },
    // a skin over rings of as many points each, [x, y, z, f], one ring joined to the next: f is each point's place on
    // the row of `colours` (0 the first, 1.5 halfway from the second to the third); smooth, or in facets where `flat`
    skin: (rings, colours, flat) => {
      const n = rings[0].length, pts = rings.flat(), row = colours.map(c => new THREE.Color(c)), faces = [];
      for (let i = 0; i + n < pts.length; i += n) for (let j = 0; j < n; j++) { const a = i + j, b = i + (j + 1) % n; faces.push(a, b, b + n, a, b + n, a + n); }
      let g = new THREE.BufferGeometry(); g.setIndex(faces);
      g.setAttribute('position', new THREE.Float32BufferAttribute(pts.flatMap(p => p.slice(0, 3)), 3));
      g.setAttribute('color', new THREE.Float32BufferAttribute(pts.flatMap(p => { const f = clamp(p[3], 0, row.length - 1), k = Math.floor(f); return C.copy(row[k]).lerp(row[k + 1] || row[k], f - k).toArray(); }), 3));
      if (flat) g = g.toNonIndexed();
      g.computeVertexNormals();
      return put(g, null, 0, 0, 0);
    },
    // a five-pointed star r across its points, d thick, standing up and facing along z
    star: (r, d, c, x = 0, y = 0, z = 0) => {
      const s = new THREE.Shape();
      for (let i = 0; i <= 10; i++) { const a = Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * .45 : r; if (i) s.lineTo(Math.cos(a) * q, Math.sin(a) * q); else s.moveTo(Math.cos(a) * q, Math.sin(a) * q); }
      const g = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false }); g.translate(0, 0, -d / 2);
      return put(g, c, x, y, z);
    }
  };
  return k;
}
// one geometry of a part's shapes, or null when it has none; tile: with their places in a picture that many metres across
function fairyMerge(list, tile) {
  if (!list.length) return null;
  let n = 0; list.forEach(g => { n += g.attributes.position.count; });
  const P = new Float32Array(n * 3), N = new Float32Array(n * 3), C = new Float32Array(n * 3);
  const U = tile && Float32Array.from(list.flatMap(g => Array.from(g.attributes.uv.array)), u => u / tile);
  let o = 0;
  list.forEach(g => { const c = g.attributes.position.count; P.set(g.attributes.position.array, o * 3); N.set(g.attributes.normal.array, o * 3); C.set(g.attributes.color.array, o * 3); o += c; g.dispose(); });
  const g = new THREE.BufferGeometry(); if (U) g.setAttribute('uv', new THREE.BufferAttribute(U, 2));
  g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3));
  g.computeBoundingSphere();
  return g;
}
// a model's parts, each { name, at, lit, tint, glow }: its geometries, coloured by the shapes', by the instance's and
// lit by nothing
function fairyModel(build, tint) {
  const k = fairyKit(tint); build(k);
  return Object.keys(k.parts).map(name => { const p = k.parts[name]; return { name, at: p.at, lit: fairyMerge(p.lit), tint: fairyMerge(p.tint), glow: fairyMerge(p.glow) }; });
}
// a model as one group to place, its moving parts each a group of its own at its pivot (an animal, a sign's figure)
function fairyFigure(build, tint, mats) {
  const g = new THREE.Group(), named = {};
  fairyModel(build, tint).forEach(p => {
    const node = p.name ? new THREE.Group() : g;
    if (p.name) { node.position.set(p.at[0], p.at[1], p.at[2]); g.add(node); named[p.name] = node; }
    [[p.lit, mats.lit], [p.tint, mats.lit], [p.glow, mats.glow]].forEach(([geo, mat]) => { if (geo) node.add(new THREE.Mesh(geo, mat)); });
  });
  g.userData.parts = named;
  return g;
}
// A material each for meshes, for instanced ones and for instanced ones with colours of their own, lit or glowing -- and for
// lights, which the desktop app draws aglow at night (desktop/page/lamps.js):
// three.js r128 keeps one shader per material whatever the mesh, and a shader made for instances' colours broke a
// mesh of instances without them (none drawn, a TypeError each frame)
function fairyMaterials() {
  const lit = () => new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), glow = () => new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide });
  return { lit: lit(), glow: glow(), light: glow(), inst: lit(), instTint: lit(), instGlow: glow() };
}

// ---- the world of a route with biomes, for one ride ----
// Its ground blends into the next biome over FAIRY_BLEND_M either side of where that begins, and into the route's
// own land from FAIRY_NEAR_M off the road over FAIRY_FAR_M; plants are kept in chunks of FAIRY_CHUNK_M of the route,
// each drawn within its kind's distance of the camera.
const FAIRY_ROCK = new THREE.Color(0x8a8178), FAIRY_SNOW = new THREE.Color(0xf4f8fb);
const FAIRY_BLEND_M = 50, FAIRY_NEAR_M = 160, FAIRY_FAR_M = 500, FAIRY_CHUNK_M = 400, FAIRY_SEEN_M = 600;
// none past the land's edge: it is drawn 1.6 km beyond the route, a thing further out stood over the plain on its edge
const FAIRY_EDGE_M = 1450, FAIRY_EDGE_FADE_M = 150;
// which biome a route's distance s lies in
function fairyBiome(route, L, s) {
  const B = route.biomes; s = ((s % L) + L) % L;
  let k = 0; while (k + 1 < B.length && B[k + 1].m <= s) k++;
  return k;
}
function fairyWorld(T, route, seed) {
  const rnd = rng(seed == null ? 1 : seed), B = route.biomes, look = route.look || {}, L = T.L;
  const hex = c => new THREE.Color(c);
  const grounds = B.map(b => (b.ground || ['#88c060']).map(hex)), land = hex(look.land || '#8cbf62');
  // a biome's verge: its shoulders and banks (js/world.js), its own colour or its ground's first, a shade darker
  const verges = B.map((b, k) => b.verge ? hex(b.verge) : grounds[k][0].clone().multiplyScalar(.88));
  const c2 = new THREE.Color();
  // its ground in patches of its colours, one into the next as the noise rises
  const tone = (k, x, z, out) => {
    const g = grounds[k], v = clamp(fbm(x * .008 + k * 7, z * .008, 3) * 2.6 - .8, 0, 1) * (g.length - 1), i = Math.min(g.length - 2, Math.floor(v));
    return g.length < 2 ? out.copy(g[0]) : out.copy(g[i]).lerp(g[i + 1], v - i);
  };
  const fair = {
    seed, rnd, mats: fairyMaterials(), T, route, chunks: [], animals: [], ticks: [], stars: null, starsGot: 0, rainbows: [], plates: [], ponds: [], bigs: [],
    land: land.getHex(), side: look.side ? hex(look.side).getHex() : null,
    verge: s => verges[fairyBiome(route, L, s)],
    // the land's colour at (x, z), n the route's nearest point: its biome's ground in patches of its two colours,
    // eased into the next biome near where it begins, and the route's land far off -- no dust by the path: the land's
    // cells, 40 m across, spread it into a pale band metres wide
    // h, where given: the land's height there -- a mountain's (look.peaks: [metres over the road where its rock
    // begins, where its snow does]) stony and white up high
    ground(x, z, n, W, out, h) {
      const k = fairyBiome(route, L, n.s), s = ((n.s % L) + L) % L, from = B[k].m, to = k + 1 < B.length ? B[k + 1].m : L;
      tone(k, x, z, out);
      if (B.length > 1) {
        const back = s - from, ahead = to - s, near = Math.min(back, ahead);
        if (near < FAIRY_BLEND_M) out.lerp(tone((k + (back < ahead ? B.length - 1 : 1)) % B.length, x, z, c2), .5 * (1 - near / FAIRY_BLEND_M));
      }
      // a biome's own land as far as its things past the band stand (appHooks.wide): on the plain's green a cactus
      // or a pyramid of the desert stood out (review, 2026-12-19); faded out by the land's own edge, 1.6 km off, where
      // the plain's green goes on -- over 500 m it still stood 70 % the biome's there (review, 2026-12-19)
      const wider = (appHooks.wide || 1) > 1;
      out.lerp(land, clamp((n.d - (wider ? FAIRY_EDGE_M : FAIRY_NEAR_M)) / (wider ? FAIRY_EDGE_FADE_M : FAIRY_FAR_M), 0, 1));
      if (look.peaks && h != null) {
        const up = h - n.y;
        out.lerp(FAIRY_ROCK, clamp((up - look.peaks[0]) / 60, 0, 1) * .85).lerp(FAIRY_SNOW, clamp((up - look.peaks[1]) / 40, 0, 1));
      }
    }
  };
  // a road's banks each biome's verge (js/world.js addFills)
  fair.palette = { slope: land.clone(), edge: land.getHex(), at: fair.verge };
  T.fair = fair; // the sights' too: a pond's lilies grow anew each day (objects/pond.js)
  return fair;
}

// A route's own things, each in its place whatever the day ("things": [[kind, latitude, longitude, size, the way its front
// faces, degrees from the north], ...]): a town, a wreck, a lighthouse; kinds of plants, and of animals that stay there
function fairyThing(fair, def, [, lat, lon, sc, way]) {
  const { x, z } = proj(lat, lon, fair.T.origin), rot = Math.PI - way * Math.PI / 180, r = (def.room || 0) * sc;
  const y = def.lives === 'sea' ? 0 : def.face ? fairyDoor(fair.stand, x, z, rot, r) : r ? fairyFoot(fair.stand, x, z, r * .6) : fair.stand(x, z);
  return { x, y: y - (def.sink || 0) * sc, z, sc, rot };
}
// Whether a place `off` metres off the road's middle at s, `spare` metres round it, is kept free: the rock a road runs through
// ("through") of anything, the ground or the water of a monster's rounds ("monsters": [{ k, from, to, room: [so far past
// its leaps' stretch, from so far off the road, to so far] }, ...]) of anything big
const FAIRY_ROCK_M = 13; // how far from the road's middle the skin of its rock reaches (fairy/sea.js)
function fairyKept(route, s, off, spare, big) {
  return (route.through || []).some(p => p.k === 'rock' && s > p.from - 4 && s < p.to + 4 && off - spare < FAIRY_ROCK_M)
    || !!big && (route.monsters || []).some(({ from, to, room: [past, near, far] }) => s > from - past && s < to + past && off + spare > near && off - spare < far);
}

// The plants of every biome: each entry [kind, how many to 100 m of the route, nearest and farthest metres off the
// road's edge, and times its size where its biome has it giant], placed at random within its stretch, off the road,
// its shoulder, the sights and the water -- its river's too --; a kind that grows in clumps (its clump: how many) a
// clump at a time, one colour to a clump; a tree's trunk among the scenery's trees. stand(x, z): the ground as drawn
// there, a road's bank over the land too.
function fairyPlants(fair, grp, W, tooClose, stand, trees) {
  fair.stand = stand; // the animals walk on it too
  fairyPonds(fair, grp, stand); // first: nothing grows in them
  fairyBridges(fair, grp, W, stand); // and their water
  fair.route.biomes.forEach((b, k, B) => { // nothing grows on them
    const s1 = k + 1 < B.length ? B[k + 1].m : fair.T.L;
    if (b.geysers) fairyGeysers(fair, grp, W, stand, b, b.m, s1);
    if (b.windmills) fairyWindmills(fair, grp, W, stand, b, b.m, s1);
  });
  const { T, route, rnd, mats } = fair;
  (route.things || []).forEach(thing => { const def = FAIRY_PLANTS[thing[0]] || FAIRY_ANIMALS[thing[0]], p = fairyThing(fair, def, thing); fair.bigs.push({ x: p.x, z: p.z, r: (def.room || 0) * p.sc, top: fairyTop(def, p.y, p.sc) }); });
  if (route.through) fair.bigs.push(...seaLegs(T)); // and a bridge's towers
  const B = route.biomes, M = new THREE.Matrix4(), Q = new THREE.Quaternion(), E = new THREE.Euler(), P = new THREE.Vector3(), S = new THREE.Vector3(), col = new THREE.Color();
  const o = {}, at = {}, chunks = new Map(), models = {}, bounds = {};
  // the desktop app's higher presets (appHooks.wide) carry what is seen across the land -- trees, boulders, houses, a
  // kind drawn FAIRY_SEEN_M off and further -- on past its band, to `wide` times as far off the road, short of the
  // land's edge, OUTER_THICK as thick there: by the road a few things, then nothing (the maintainer, 2026-12-18); a tuft
  // of grass far off no one sees. Past the band from a stream of its own: the day's world -- every later kind's band,
  // the animals, the stars -- stays the web's, the same for every rider (2026-12-07)
  const wide = appHooks.wide || 1, outerRnd = rng((fair.seed ^ 0x3c6ef372) >>> 0);
  B.forEach((b, k) => {
    const s0 = b.m, s1 = k + 1 < B.length ? B[k + 1].m : T.L, len = s1 - s0;
    (b.plants || []).forEach(([kind, per100, near, far, times = 1]) => {
      const def = FAIRY_PLANTS[kind]; if (!def) return;
      const n = Math.round(per100 * len / 100), size = (def.size || [.8, 1.2]).map(v => v * times), clump = def.clump || 1;
      // count plants of this entry, their random numbers from r, a clump's middle offOf(r) off the road's middle
      const sow = (count, r, offOf, outer) => {
        let cs = 0, cside = 1, coff = 0, cpick = 0;
        for (let i = 0; i < count; i++) {
          if (i % clump === 0) { cs = s0 + r() * len; cside = r() < .5 ? -1 : 1; coff = offOf(r); cpick = r(); }
          const spread = clump > 1 ? 2.5 * times : 0, s = cs + (r() - .5) * spread * 2, side = cside, off = Math.max(W / 2 + near, coff + (r() - .5) * spread * 2);
          sampleAt(T, s, o);
          const x = o.x + o.rx * off * side, z = o.z + o.rz * off * side, sc = size[0] + r() * (size[1] - size[0]);
          const turnAny = r() * Math.PI * 2, lean = (r() - .5) * (def.lean || 0), pick = clump > 1 ? cpick : r();
          if (s < s0 || s >= s1) continue;
          const closest = routeNearest(T, x, z);
          if (fairyBiome(route, T.L, closest.s) !== k) continue; // across a bend, another biome's ground
          // a house turned with its door to the road nearest it, a little askew -- by a hairpin, not to where it was set
          // beside (Thumbelina's notch, 2026-12-06); its nearest point sought a metre at a time 40 m round the coarse one,
          // 32 m apart past 16 m from the road: doors stood up to 58 degrees off (review, 2026-12-06); anything else any way
          const rot = def.face ? (fairyNearestOn(T, x, z, closest.s, at), Math.atan2(at.x - x, at.z - z) + (turnAny / Math.PI - 1) * .25) : turnAny;
          // kept off by its own room too, the metres it spreads round its foot: a dune 51 m long lay over the road's edge,
          // kept off by its middle alone (review, 2026-12-06)
          if (fairyInRiver(b, s, off * side, 1.5 + (def.room || 0) * sc) || fairyInPond(fair, x, z, .5 + (def.room || 0) * sc)) continue;
          // one past the band no nearer any leg of the road than the band reaches, nor in the river of the leg it lies by;
          // a house or a big thing past where the biome's animals and eggs may be: none of them is to stand in it, and
          // it is kept out of fair.bigs, which they read -- one they kept off moved the day's dragons (review, 2026-12-19)
          const big = def.face || (def.room || 0) >= FAIRY_BIG_ROOM, gap = outer ? routeGap(T, x, z) : 0;
          if (outer && (gap < W / 2 + far || (big && gap - (def.room || 0) * sc < W / 2 + fairyHerdReach(b)) || [1, -1].some(sign => fairyInRiver(b, closest.s, sign * closest.d, 1.5 + (def.room || 0) * sc)))) continue;
          if (tooClose(x, z, W / 2 + Math.max(near, def.trunk ? 4 : 2.8, 2.8 + (def.room || 0) * sc))) continue;
          if (route.sea && (!fairyLives(def, stand, x, z, sc) || fairyInBig(fair, x, z, (def.room || 0) * sc) || fairyKept(route, closest.s, closest.d, (def.room || 0) * sc, big || def.trunk))) continue;
          let foot = def.lives === 'sea' ? 0 : def.room ? fairyFoot(stand, x, z, def.room * sc) : stand(x, z);
          if (def.face) {
            // a house at its door's ground, its plinth (its model's, FAIRY_PLINTH_M deep) down to the ground behind it:
            // at the lowest ground round it, its door faced the road's bank or a slope up to it, buried up to 2.2 m
            // (review, 2026-12-06); where the land falls further than its plinth goes, no house
            const door = fairyDoor(stand, x, z, rot, def.room * sc);
            if (door - foot > FAIRY_PLINTH_M * sc) continue;
            foot = door;
          }
          // a low cloud over the highest ground under its spread: 5 m over the lowest, a big one lay 10 m deep in a
          // hillside (review, 2026-12-06)
          if (def.float) foot = fairyFoot(stand, x, z, def.room * sc, Math.max) + def.float * sc;
          const y = foot - (def.sink != null ? def.sink : .05);
          if (def.trunk) trees.push({ x, z, y: y + .05 - ROOT_M, k: 'fairy', s: sc, trunk: def.trunk[0] * sc, tw: def.trunk[1] * sc });
          if (big && !outer) fair.bigs.push({ x, z, r: (def.room || 0) * sc, top: fairyTop(def, y, sc) }); // no animal stands in it
          // past the band in chunks of their own, a side's apart: with the band's, they took a chunk's sphere out over
          // kilometres, and the band's plants were drawn from as far whatever the view (review, 2026-12-19)
          const key = kind + ':' + Math.floor(s / FAIRY_CHUNK_M) + (outer ? ':' + side : '');
          if (!chunks.has(key)) chunks.set(key, { kind, list: [], outer });
          chunks.get(key).list.push({ x, y, z, sc, rot, lean, pick });
        }
      };
      sow(n, rnd, r => W / 2 + near + Math.pow(r(), 1.4) * (far - near), false);
      const reach = Math.min(far * wide, FAIRY_EDGE_M);
      // a band of no width -- near as far -- has no thickness to carry on
      if (wide > 1 && (def.far || 300) >= FAIRY_SEEN_M && reach > far && far - near >= 1) {
        sow(Math.round(n * OUTER_THICK * (reach - far) / (far - near)), outerRnd, r => W / 2 + far + r() * (reach - far), true);
      }
    });
  });
  (route.things || []).forEach(thing => {
    const kind = thing[0], def = FAIRY_PLANTS[kind]; if (!def) return; // one that moves: fairyAnimals
    const p = fairyThing(fair, def, thing), key = kind + ':' + Math.round(p.x / FAIRY_CHUNK_M) + ':' + Math.round(p.z / FAIRY_CHUNK_M);
    if (!chunks.has(key)) chunks.set(key, { kind, list: [] });
    chunks.get(key).list.push({ ...p, lean: 0, pick: hash2(p.x, p.z) });
  });
  fair.grown = []; // for the insects to fly over (fairyRound)
  chunks.forEach(({ kind, list, outer }) => {
    const def = FAIRY_PLANTS[kind];
    const parts = models[kind] || (models[kind] = fairyModel(def.build)[0]);
    let cx = 0, cz = 0; list.forEach(p => { cx += p.x; cz += p.z; }); cx /= list.length; cz /= list.length;
    let r = 0; list.forEach(p => { r = Math.max(r, Math.hypot(p.x - cx, p.z - cz)); });
    const meshes = [[parts.lit, mats.inst, false], [parts.tint, mats.instTint, true], [parts.glow, mats.instGlow, false]].filter(m => m[0]).map(([geo, mat, tinted]) => {
      const im = new THREE.InstancedMesh(geo, mat, list.length);
      list.forEach((p, i) => {
        // leant, then turned: turned first, every plant leant north or south (review, 2026-12-06)
        M.compose(P.set(p.x, p.y, p.z), Q.setFromEuler(E.set(p.lean, p.rot, 0, 'YXZ')), S.set(p.sc, p.sc, p.sc)); im.setMatrixAt(i, M);
        if (tinted) { const t = def.tint || [0xffffff]; col.set(t[Math.floor(p.pick * t.length) % t.length]); im.setColorAt(i, col); }
      });
      im.frustumCulled = false; im.name = 'plants'; im.userData.kind = kind; if (def.puffs) im.userData.puffs = def.puffs; grp.add(im);
      return im;
    });
    // its sphere for the camera's view: round its plants as far as their model reaches, times their size, leant too --
    // a fixed 10 m round and 16 m up left a pyramid 34 m past it, gone at the screen's edge while in view (review,
    // 2026-12-06)
    const b = bounds[kind] || (bounds[kind] = fairyBounds(parts)), tilt = (def.lean || 0) / 2;
    if (!def.trunk && !def.lives) fair.grown.push({ x: cx, z: cz, r, list, outer, hi: b.hi * (appHooks.taller[kind] || 1), reach: b.reach, bloom: def.bloom }); // among the trees, not over them, nor into the sea
    let y0 = Infinity, y1 = -Infinity, sc = 0; list.forEach(p => { y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); sc = Math.max(sc, p.sc); });
    const lo = y0 + (b.lo - tilt * b.reach) * sc, hi = y1 + (b.hi + tilt * b.reach) * sc, wide = r + (b.reach + tilt * Math.max(b.hi, -b.lo)) * sc;
    // its kind kept with it: the app swaps a fire field's meshes for its own (desktop/page/volcano.js), its sounds read it
    fair.chunks.push({ meshes, kind, x: cx, z: cz, r: r + 10, far: def.far || 300, y: (lo + hi) / 2, R: Math.hypot(wide, (hi - lo) / 2) });
  });
}

// ---- the animals ----
// Each biome's entries { k: kind, n: how many may be there, p: the chance each is there today, move: the ways it
// may move, one taken each day, off: [nearest, farthest] metres off the road's edge, react: what it does as the
// rider comes (a route's own idea, routes 4 and 5), in: "pond" for one on a pond of its stretch, "volcano" for a flier
// over the route's volcano, scale: times its size, a giant of Thumbelina's land, c: its colour, leader: the volcano's
// leader, circling over the others, fire: it breathes fire now and then }.
function fairyAnimals(fair, grp, W, lms) {
  const { T, route, rnd, mats } = fair, B = route.biomes, o = {};
  (route.things || []).forEach(thing => {
    const def = FAIRY_ANIMALS[thing[0]]; if (!def) return;
    const { rot, ...p } = fairyThing(fair, def, thing), g = fairyFigure(def.build, (def.colours || [null])[0], mats);
    g.scale.setScalar(p.sc); g.name = 'animal'; g.userData.kind = thing[0]; grp.add(g);
    fair.animals.push({ kind: thing[0], def, move: def.move, ph: 0, side: 1, T, ...p, dir: rot, len: 0, r: 0, g });
  });
  B.forEach((b, k) => {
    const s0 = b.m, s1 = k + 1 < B.length ? B[k + 1].m : T.L, len = s1 - s0;
    // where an animal may live on or over: a pond of its stretch, the route's volcano wherever it stands
    const homes = { pond: fair.ponds.filter(pd => pd.biome === k && !pd.nohome), volcano: lms.filter(l => l.type === 'volcano') };
    (b.animals || []).forEach(e => {
      const def = FAIRY_ANIMALS[e.k]; if (!def) return;
      for (let i = 0; i < (e.n || 1); i++) {
        // drawn whether there or not, so the same seed gives the same world whatever an entry's chance
        const here = rnd() < (e.p == null ? 1 : e.p), moves = e.move || ['stand'], move = moves[Math.floor(rnd() * moves.length) % moves.length];
        const s = s0 + rnd() * len, side = rnd() < .5 ? -1 : 1, off0 = W / 2 + (e.off ? e.off[0] + rnd() * (e.off[1] - e.off[0]) : 4 + rnd() * 20);
        const drawn = (def.colours || [null])[Math.floor(rnd() * (def.colours || [null]).length)], colour = e.c ? new THREE.Color(e.c).getHex() : drawn;
        const size = def.size || [1, 1], sc = (size[0] + rnd() * (size[1] - size[0])) * (e.scale || 1);
        const ph = rnd() * 100, turn = (rnd() - .5) * .6, where = e.in ? homes[e.in] || [] : [], home = where[Math.floor(rnd() * where.length)] || null;
        const pond = e.in === 'pond' ? home : null;
        if (!here || (e.in && !home) || (!home && fairyInRiver(b, s, off0 * side, 2))) continue;
        sampleAt(T, s, o);
        // past the shoulder, its own size to spare, whatever its entry asks: a cat a metre off the road sat on its gravel
        const off = Math.max(off0, W / 2 + 2.5 + .4 * sc);
        const a = { kind: e.k, def, move, ph, sc, side, react: e.react || null, s, state: null, T };
        if (pond) {
          const rr = (pond.r - 1.5) * (.35 + rnd() * .5), ang = rnd() * Math.PI * 2;
          Object.assign(a, { x: pond.x, z: pond.z, r: rr, ang, y: pond.water, dir: 0, len: 0 });
        } else if (home) Object.assign(a, { x: home.x, z: home.z, dir: 0, len: 0 }); // round a volcano's crater
        else {
          Object.assign(a, { x: o.x + o.rx * off * side, z: o.z + o.rz * off * side, dir: Math.atan2(o.tx, o.tz) + turn + (rnd() < .5 ? 0 : Math.PI), len: (6 + rnd() * 14) * (def.long || 1), r: 3 + rnd() * 8 });
          a.lane = off * side; // how far right of the road's middle it stands, for one that crosses the road
        }
        // a flier over its own place; one of a volcano's over its crater, its smoke round it -- the route's description
        // has dragons circling over it, and none came within 734 m of it (review, 2026-12-06)
        if (!home && (fairyInPond(fair, a.x, a.z, .5 * sc) || fairyInBig(fair, a.x, a.z, .5 * sc))) continue; // none walks on a pond's water, nor in a house
        // low over its rim, so as to be seen from the road a kilometre off: 40-140 m over it, a 2.5 times dragon was a
        // speck of 5-18 px (review, 2026-12-06); and drawn as far as the volcano is: they blinked out 2.5 km off, the
        // volcano still in view (review, 2026-12-06)
        // its rise and fall within half its height over the volcano's top: by 15 % of its whole height, a dragon's wing
        // dipped 22 m into the crater's rim (review, 2026-12-06)
        if (def.fly && home && !pond) {
          a.h = (home.h || 300) + 20 + rnd() * 50; a.swing = (a.h - (home.h || 300)) * .5; a.r = (home.r || 600) * (.25 + rnd() * .3); a.far = home.reach || (home.far ? 14000 : 1300);
          // the volcano's leader (the maintainer's daughter, 2026-12-06): a giant circling over the others, its lowest
          // over their highest, wider and slower -- its own branch, the others' flight fell to a low flier's, inside
          // the volcano (review, 2026-12-06)
          if (e.leader) { a.h = (home.h || 300) + 140 + rnd() * 30; a.swing = 20; a.r = (home.r || 600) * (.5 + rnd() * .15); a.speed = 7; a.leader = true; }
        } else if (def.fly) { a.h = def.fly[0] + rnd() * (def.fly[1] - def.fly[0]); a.r = def.loop ? def.loop[0] + rnd() * (def.loop[1] - def.loop[0]) : 30 + rnd() * 60; }
        else if (move === 'flutter') { if (!fairyRound(a, fair, W)) continue; }
        else if (def.loop && !pond) a.r = def.loop[0] + (a.r - 3) / 8 * (def.loop[1] - def.loop[0]);
        else if (!pond && !def.lives) fairyKeepOff(a, T, W);
        if (route.sea && !home && !fairyAfloat(a, e, o, fair, W)) continue;
        a.tint = colour; a.g = fairyFigure(def.build, colour, mats); a.g.scale.setScalar(sc); a.g.name = 'animal'; a.g.userData.kind = e.k;
        if (e.fire) a.fire = fairyFire(a.g);
        if (move === 'sleep') a.zzz = fairyZzz(a.g);
        grp.add(a.g); fair.animals.push(a);
      }
    });
  });
  fair.grown = null;
}

// The round of a butterfly or a bee (issue 845: "they fly lower than the grass stands; they should fly over it, not too
// high, so as to be seen, from flower to flower"): it stops at up to FAIRY_ROUND_STOPS plants that bloom round its place
// -- within the first of FAIRY_ROUND_M that holds two: a field of lavender grows in clumps 30 m apart --, at any plant
// where nothing blooms (the jungle, the candy lands), and on its way keeps just over the tops of what grows there, no
// higher: about one spot a metre up, Thumbelina's flew two thirds of the time lower than the grass round it, 4 to 7 m tall. Laid once,
// closed, a point every FAIRY_ROUND_S seconds, by a stream of its own: the same on every page at the same moment -- but
// for one now and then in the app on High, whose taller plants (appHooks.taller) give it another stop --, the plants
// past the web's band (outer) only flown over. False where it has nowhere to go: no insect there.
const FAIRY_ROUND_M = [16, 32, 64], FAIRY_ROUND_STOPS = 5, FAIRY_ROUND_S = .25, FAIRY_ROUND_EASE = 2;
function fairyRound(a, fair, W) {
  const T = fair.T, r = rng((a.ph * 1e6) >>> 0), clearOf = (x, z) => routeGap(T, x, z) > W / 2 + .5 + .35 * a.sc; // its wings off the road
  const way = (p, q) => {
    const len = Math.hypot(q.x - p.x, q.z - p.z), n = Math.ceil(len / 2);
    return len > a.sc && Array.from({ length: n }, (_, k) => k / n).every(f => clearOf(p.x + (q.x - p.x) * f, p.z + (q.z - p.z) * f));
  };
  let near, stops;
  const top = (x, z, all) => near.reduce((h, p) => (all || !p.outer) && p.top > h && Math.hypot(p.x - x, p.z - z) < p.wide ? p.top : h, -Infinity);
  const found = (reach, any) => {
    near = []; stops = [];
    fair.grown.forEach(c => {
      if (Math.hypot(c.x - a.x, c.z - a.z) > c.r + reach + 2 * c.reach) return;
      c.list.forEach(p => {
        const d = Math.hypot(p.x - a.x, p.z - a.z), wide = .6 * c.reach * p.sc + .1 * a.sc;
        if (d < reach + wide) near.push({ x: p.x, z: p.z, top: p.y + c.hi * p.sc, wide, sits: !c.outer && d < reach && (any || c.bloom), outer: c.outer });
      });
    });
    // the plants it may sit on: each the tallest where it stands, so that what sits there is seen
    const from = near.filter(p => p.sits && p.top >= top(p.x, p.z) && clearOf(p.x, p.z));
    for (let k = 0; k < 40 && from.length > 1 && stops.length < FAIRY_ROUND_STOPS; k++) {
      const p = from[Math.floor(r() * from.length)];
      if (!stops.length || way(stops[stops.length - 1], p)) stops.push(p);
    }
    while (stops.length > 2 && !way(stops[stops.length - 1], stops[0])) stops.pop();
    return stops.length > 1;
  };
  if (![false, true].some(any => FAIRY_ROUND_M.some(reach => found(reach, any)))) return false;
  const pts = [], clear = .15 + .12 * a.sc, v = 1.4 * Math.sqrt(a.sc);
  const headTo = (p, q) => Math.atan2(q.x - p.x, q.z - p.z), sit = p => Math.max(p.top, top(p.x, p.z, true), fair.stand(p.x, p.z)) + .1 * a.sc;
  stops.forEach((p, i) => {
    const q = stops[(i + 1) % stops.length], came = headTo(stops[(i || stops.length) - 1], p), goes = headTo(p, q);
    const stay = Math.round((2.5 + r() * 2.5) / FAIRY_ROUND_S), go = Math.round(Math.hypot(q.x - p.x, q.z - p.z) / v / FAIRY_ROUND_S);
    for (let k = 0; k < stay; k++) pts.push({ x: p.x, y: sit(p), z: p.z, head: fairyTurn(came, goes, smooth(k / stay)) });
    for (let k = 1; k < go; k++) { // weaving as it goes
      const f = smooth(k / go), aside = Math.sin(f * Math.PI * 4) * .1 * a.sc, x = p.x + (q.x - p.x) * f + Math.cos(goes) * aside, z = p.z + (q.z - p.z) * f - Math.sin(goes) * aside;
      pts.push({ x, y: Math.max(sit(p) + (sit(q) - sit(p)) * f, top(x, z, true) + clear, fair.stand(x, z) + clear), z, head: goes });
    }
  });
  // up before what it is to fly over and down after it: the highest of the points round each, then their mean
  [w => Math.max(...w), w => w.reduce((x, y) => x + y) / w.length].forEach(f => {
    const y = pts.map((_, k) => f(Array.from({ length: 2 * FAIRY_ROUND_EASE + 1 }, (_, j) => pts[(k + j - FAIRY_ROUND_EASE + pts.length) % pts.length].y)));
    pts.forEach((p, k) => { p.y = y[k]; });
  });
  a.round = pts; a.y = 0;
  return true;
}
// the heading f of the way from one to another, the shorter way round
const fairyTurn = (from, to, f) => from + Math.atan2(Math.sin(to - from), Math.cos(to - from)) * f;

// The kinds that come in flocks (def.flock: a cliff's puffins, a tunnel's bats): each of their shapes is drawn for the
// whole flock in one call, where the figures' own parts are, these unseen -- a figure at a time, three dozen puffins
// were a hundred calls a frame
function fairyFlocks(fair, grp) {
  const flocks = new Map();
  fair.animals.filter(a => a.def.flock).forEach(a => {
    const shapes = [], key = `${a.kind} ${a.tint}`;
    a.g.traverse(o => { if (o.isMesh) { shapes.push(o); o.visible = false; } });
    if (!flocks.has(key)) flocks.set(key, []);
    flocks.get(key).push({ g: a.g, shapes });
  });
  fair.flocks = [...flocks.values()].map(birds => ({ birds, batches: birds[0].shapes.map(shape => {
    const batch = new THREE.InstancedMesh(shape.geometry, shape.material === fair.mats.glow ? fair.mats.instGlow : fair.mats.inst, birds.length);
    batch.name = 'flock'; batch.userData.kind = birds[0].g.userData.kind; batch.frustumCulled = false; batch.visible = false; grp.add(batch); return batch;
  }) }));
}
// those in the camera's view, each where its figure has just been posed
function fairyFlocksDraw(fair) {
  (fair.flocks || []).forEach(({ birds, batches }) => {
    let n = 0;
    birds.forEach(({ g, shapes }) => {
      FAIRY_VIEW_S.center.copy(g.position); FAIRY_VIEW_S.radius = 2.5 * g.scale.x;
      if (!g.visible || !FAIRY_VIEW.intersectsSphere(FAIRY_VIEW_S)) return;
      g.updateMatrixWorld(true); shapes.forEach((shape, i) => batches[i].setMatrixAt(n, shape.matrixWorld)); n++;
    });
    batches.forEach(b => { b.count = n; b.visible = n > 0; b.instanceMatrix.needsUpdate = true; });
  });
}

// A dragon's fire (fire: an entry's; the maintainer's daughter, 2026-12-06): flames out of its mouth, forward, a burst
// of FAIRY_FIRE_ON_S every FAIRY_FIRE_S seconds, flickering, its head bowed as it breathes
const FAIRY_FIRE_S = 9, FAIRY_FIRE_ON_S = 2.6, FAIRY_FIRE_M = 7;
function fairyFire(g) {
  const head = g.userData.parts.head, fire = new THREE.Group();
  if (!head) return null;
  [[1.1, 1, 0xff4a1a, .35], [.75, .85, 0xff8c1a, .55], [.4, .7, 0xffe27a, .9]].forEach(([r, l, c, o]) => {
    const m = new THREE.Mesh(new THREE.ConeGeometry(r, FAIRY_FIRE_M * l, 10, 1, true), new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: o, depthWrite: false, side: THREE.DoubleSide }));
    m.rotation.x = -Math.PI / 2; m.position.z = FAIRY_FIRE_M * l / 2; fire.add(m); // its tip at the mouth, its spread ahead
  });
  // and billows along it, yellow to red, swelling: a cone alone read as a traffic cone
  for (let i = 0; i < 6; i++) {
    const f = .35 + i * .13, b = new THREE.Mesh(new THREE.SphereGeometry(.45 + f * .9, 8, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0xffe27a).lerp(new THREE.Color(0xe8351a), f), transparent: true, opacity: .85 - f * .45, depthWrite: false }));
    b.position.z = FAIRY_FIRE_M * f; b.userData.f = f; fire.add(b);
  }
  fire.position.set(0, -.03, 1.25); fire.visible = false; fire.name = 'fire'; head.add(fire); // at the snout's front
  return fire;
}
function fairyFireTick(a, t) {
  const u = ((t + a.ph) % FAIRY_FIRE_S + FAIRY_FIRE_S) % FAIRY_FIRE_S, on = u < FAIRY_FIRE_ON_S;
  a.fire.visible = on;
  if (!on) return;
  const grow = Math.min(1, u / .3, (FAIRY_FIRE_ON_S - u) / .3), flick = 1 + Math.sin(t * 37) * .08 + Math.sin(t * 23 + 1) * .06;
  a.fire.scale.set(grow * flick, grow * flick, Math.max(.05, grow) * (1 + Math.sin(t * 29) * .1));
  a.fire.children.forEach((b, i) => { if (b.userData.f != null) { const j = Math.sin(t * 17 + i * 2.3); b.position.x = j * .25 * b.userData.f; b.position.y = Math.cos(t * 13 + i) * .2 * b.userData.f; b.scale.setScalar(1 + j * .15); } });
  a.g.userData.parts.head.rotation.x += .25 * grow; // bowed to breathe it
}

// Where a kind may be by a sea: dry land a little over the water, "sea" two metres deep and more, "bed" a floor with room
// for it under the waves, no deeper than is seen; on land no steeper than this rise over a metre: out of the cliff a
// cushion of thrift stuck like a shelf
const FAIRY_DRY_M = .5, FAIRY_DEEP_M = 70, FAIRY_LEVEL = .7;
function fairyLives(def, stand, x, z, sc) {
  const y = stand(x, z);
  if (def.lives) return def.lives === 'sea' ? y < -2 : y < -1 - (def.tall || 1) * sc && y > -FAIRY_DEEP_M;
  return y > FAIRY_DRY_M && fairyFoot(stand, x, z, .5, Math.max) - fairyFoot(stand, x, z, .5) < FAIRY_LEVEL;
}
// whether the land at (x, z) bears one on its feet there: dry and level, not in the rock over a tunnel
function fairyBears(a, fair, x, z) {
  const n = routeNearest(fair.T, x, z);
  return fairyLives(a.def, fair.stand, x, z, a.sc) && !fairyKept(fair.route, n.s, n.d, a.sc);
}
// the places of a round as its move takes it, one every FAIRY_WAY_M metres: between sixteen of a long one a road slipped through
const FAIRY_WAY_M = 6;
function fairyWay(a) {
  const wave = ['fly', 'cruise', 'drift'].includes(a.move) ? .3 : 0, n = Math.max(16, Math.ceil(2 * Math.PI * a.r * (1 + wave) / FAIRY_WAY_M));
  return Array.from({ length: n }, (_, i) => { const ang = i / n * 2 * Math.PI, r = Math.max(1, a.r) * (1 + wave * Math.sin(2 * ang + a.ph)); return [a.x + Math.sin(ang) * r, a.z + Math.cos(ang) * r]; });
}
// An animal's place on a route with a sea, whether there is one: on the land; a flier over the highest of its round, a tower or the
// rock over a tunnel too, or over the road by its entry ("over": "road"), clear of a bridge's towers; one that lives at "sea" on its water all round, clear of
// the road, of what stands in the water and, a big one or one that stands there itself, of the giant's rounds; one in the "deep" at
// its entry's height over the road there (h: [least, most]), over the tunnel the road runs in or clear of it, clear of the floor and
// of what lies on it, and under the waves
function fairyAfloat(a, e, o, fair, W) {
  const { T, route, stand } = fair, def = a.def, flies = a.move === 'fly';
  if (def.lives === 'bed') return fairyLives(def, stand, a.x, a.z, a.sc);
  // on its feet, a bird too; none on another leg of its road: goats stood on the serpentine's asphalt
  if (!flies && !def.lives) { if (def.fly) fairyKeepOff(a, T, W); return fairyBears(a, fair, a.x, a.z) && routeGap(T, a.x, a.z) > W / 2 + 2; }
  const spare = a.sc * (def.wide || (def.clear ? 5 : 1)), way = [[a.x, a.z], ...(def.loop ? fairyWay(a) : [])].map(([x, z]) => ({ x, z, ...routeNearest(T, x, z) }));
  const reach = Math.max(...way.map(p => Math.hypot(p.x - a.x, p.z - a.z))) + spare, things = fair.bigs.filter(b => !(flies && b.top === Infinity) && Math.hypot(b.x - a.x, b.z - a.z) < b.r + reach);
  const top = p => Math.max(stand(p.x, p.z), flies && fairyKept(route, p.s, p.d, 1) ? p.y + FAIRY_ROCK_TOP_M : -Infinity, ...things.filter(b => Math.hypot(b.x - p.x, b.z - p.z) < b.r + spare).map(b => b.top));
  const high = Math.max(...way.map(top)), gap = Math.min(...way.map(p => p.d));
  if (flies) { a.y = e.over === 'road' ? o.y : Math.max(0, high); return high < a.y + .8 * a.h; }
  if (def.lives === 'sea') {
    a.y = 0;
    const firm = d => d.clear || !d.loop; // a ship, a whale; a buoy, the seals' rock
    if (!(high < -3 && gap > W / 2 + (def.clear || 8)) || way.some(p => fairyKept(route, p.s, p.d, spare, firm(def)))) return false;
    // no ship into another or a whale, none of them nor a dolphin over a buoy or through the seals' rock
    return !fair.animals.some(b => b.def.lives === 'sea' && firm(b.def) && (firm(def) || !b.def.loop) && way.some(p => Math.abs(Math.hypot(p.x - b.x, p.z - b.z) - (b.def.loop ? b.r : 0)) < 4 * b.sc + spare));
  }
  a.y = o.y; a.swing = .5;
  const glass = Math.max(...way.filter(p => p.d < W / 2 + 2 + spare).map(p => p.y)) + FAIRY_GLASS_M; // where it passes over the glass
  a.h = Math.max(e.h[0] + (e.h[1] - e.h[0]) * (a.ph / 100), Math.max(glass, high + .8) + spare - a.y);
  return a.y + a.h < -1.2 - spare;
}
const FAIRY_GLASS_M = 7, FAIRY_ROCK_TOP_M = 13; // how high over its road a tunnel of glass reaches, one's rock (fairy/sea.js), and a little

// One that walks, hops or circles keeps off the road and its shoulder, a pond and a house, its own size to spare: its
// circle or its line made shorter till every place on it does -- a cat's circle of up to 11 m, its centre a metre or two off the road,
// crossed the road in each of ten rides (review, 2026-12-06) --, and where none does, it stands
function fairyKeepOff(a, T, W) {
  if (T.route.sea && !fairyBears(a, T.fair, a.x, a.z)) return; // no place for it at all (fairyAfloat)
  for (let k = 0; k < 8 && !fairyFits(a, T, W); k++) { a.r *= .7; a.len *= .7; }
  if (!fairyFits(a, T, W)) a.move = 'stand';
}
// whether every place of its circle or its line keeps off the road and its shoulder, the ponds and the houses
function fairyFits(a, T, W) {
  const clear = (x, z) => routeGap(T, x, z) > W / 2 + 2.5 + .4 * a.sc && !fairyInPond(T.fair, x, z, .3 * a.sc) && !fairyInBig(T.fair, x, z, .3 * a.sc) && (!T.route.sea || fairyBears(a, T.fair, x, z)), line = f => [a.x + Math.sin(a.dir) * a.len * f, a.z + Math.cos(a.dir) * a.len * f];
  // a circle as its move walks it, a metre round at least: checked at its own smaller radius, a gummy bear's came 0.3 m
  // onto the shoulder (2026-12-06)
  const R = Math.max(1, a.r), n = a.def.long ? Math.ceil(a.len / 2) : 4; // a long line every two metres: a tumbleweed rolled through a house
  return a.move === 'circle' || a.move === 'whirl' ? [0, 1, 2, 3, 4, 5, 6, 7].every(k => clear(a.x + Math.sin(k * Math.PI / 4) * R, a.z + Math.cos(k * Math.PI / 4) * R))
    : a.move === 'walk' || a.move === 'hop' || a.move === 'roll' ? Array.from({ length: n + 1 }, (_, i) => i / n - .5).every(f => clear(...line(f))) : true;
}
// where its moves have it at the time t, on its own clock: stopped while it watched the rider
const fairyMove = (a, t) => (FAIRY_MOVES[a.move] || FAIRY_MOVES.stand)(a, t - (a.paused || 0));
// three Zs over a sleeper's head, rising and fading one after another (fairyPose)
function fairyZzz(g) {
  const tex = canvasTex(64, 64, (c, w, h) => {
    c.font = '900 56px Golos Text, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.lineWidth = 8; c.strokeStyle = '#2a2a4a'; c.strokeText('Z', w / 2, h / 2); c.fillStyle = '#ffffff'; c.fillText('Z', w / 2, h / 2);
  });
  return [0, 1, 2].map(() => { const z = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false })); z.scale.setScalar(.9); g.add(z); return z; });
}
// ---- how they move: each a function of the time, (a, t) => { x, z, up: metres over the ground, head: the way it
// faces, gait: 0 standing to 1 at its pace, bank: a flier's roll } ----
const FAIRY_TURN_S = 1.2;
Object.assign(FAIRY_MOVES, {
  // standing, now and then looking round
  stand: (a, t) => ({ x: a.x, z: a.z, up: 0, head: a.dir + Math.sin(t * .4 + a.ph) * .5, gait: 0 }),
  // lying asleep on its belly, its head down and its wings folded, breathing, Zs rising over it (a dragon in its lair):
  // stood on its legs, eyes open, it slept in its name alone (review, 2026-12-06)
  sleep: (a, t) => ({ x: a.x, z: a.z, up: -1.05 * a.sc, head: a.dir, gait: 0, breathe: Math.sin(t * 1.3 + a.ph), asleep: true }),
  // to and fro along its line, turning round at each end
  walk: (a, t) => fairyToAndFro(a, t, a.def.speed || 1, 0),
  // the same in hops (a frog, a kangaroo, a bunny)
  hop: (a, t) => fairyToAndFro(a, t, a.def.speed || 1.5, a.def.hop || .5),
  // round and round (ducks on a pond, a cat round a bush)
  circle: (a, t) => {
    const r = Math.max(1, a.r), ang = (a.ang || 0) + a.ph + t * (a.def.speed || 1) / r;
    return { x: a.x + Math.sin(ang) * r, z: a.z + Math.cos(ang) * r, up: 0, head: ang + Math.PI / 2, gait: 1 };
  },
  swim: (a, t) => FAIRY_MOVES.circle(a, t),
  // high in loops over the land, now nearer now further, rising and falling (dragons, birds)
  fly: (a, t) => {
    const v = a.speed || a.def.speed || 8, ang = a.ph + t * v / a.r, r = a.r * (1 + .3 * Math.sin(ang * 2 + a.ph));
    return { x: a.x + Math.sin(ang) * r, z: a.z + Math.cos(ang) * r, up: a.h + Math.sin(t * .5 + a.ph) * (a.swing != null ? a.swing : a.h * .15), head: ang + Math.PI / 2, gait: 1, bank: -.35 };
  },
  // on its round of the flowers (fairyRound)
  flutter: (a, t) => {
    const n = a.round.length, u = (((t + a.ph) / FAIRY_ROUND_S) % n + n) % n, k = Math.floor(u), f = u - k, p = a.round[k], q = a.round[(k + 1) % n];
    return { x: p.x + (q.x - p.x) * f, z: p.z + (q.z - p.z) * f, up: p.y + (q.y - p.y) * f, head: fairyTurn(p.head, q.head, f), gait: 1 };
  }
});
// along its line of a.len metres and back at v m/s, hopping `hop` metres high, a pause to turn at each end
function fairyToAndFro(a, t, v, hop) {
  const go = a.len / v, period = 2 * (go + FAIRY_TURN_S);
  const u = ((t + a.ph) % period + period) % period;
  let f, head = a.dir, gait = 1;
  if (u < go) f = u / go;
  else if (u < go + FAIRY_TURN_S) { f = 1; head += Math.PI * (u - go) / FAIRY_TURN_S; gait = .3; }
  else if (u < 2 * go + FAIRY_TURN_S) { f = 1 - (u - go - FAIRY_TURN_S) / go; head += Math.PI; }
  else { f = 0; head += Math.PI * (1 + (u - 2 * go - FAIRY_TURN_S) / FAIRY_TURN_S); gait = .3; }
  const d = (f - .5) * a.len, up = hop && gait === 1 ? Math.abs(Math.sin(u * Math.PI * v / 1.6)) * hop : 0;
  return { x: a.x + Math.sin(a.dir) * d, z: a.z + Math.cos(a.dir) * d, up, head, gait };
}
// What an animal of a route's own idea does as the rider comes within FAIRY_REACT_M: runs off from them (flee), flies up
// and away and down again (takeoff) -- each over FAIRY_RUN_S, slowing to a stop --, waves (wave), crosses the road
// ahead (cross), or turns to watch them (look)
const FAIRY_REACT_M = 35, FAIRY_RUN_S = 5, FAIRY_TAKEOFF_M = 8;
// The animal stands at (x, z) at the time t: its moves go on from there, its line or its circle moved with it -- moved
// back to where they had been, a fled zebra jumped up to 10 m as it settled, in front of the rider (review, 2026-12-06)
// -- and where that line or circle would now reach the road or its shoulder, it stands there: moved whole after each
// rider, a gummy bear's circle came onto the road within a lap (review, 2026-12-06)
function fairyRebase(a, t, x, z) {
  const q = fairyMove(a, t); a.x += x - q.x; a.z += z - q.z;
  if (!fairyFits(a, a.T, a.T.route.width)) { a.move = 'stand'; a.x = x; a.z = z; }
}
function fairyReact(a, p, t, rider) {
  // the rider measured from where it is drawn: held where it stood (look, wave) or where it ran to (flee, takeoff) --
  // its moves' own place went on under it, and a watcher turned its head from there, up to 64 degrees off the rider,
  // and let go of them anywhere from 34 to 70 m (review, 2026-12-06)
  const st0 = a.state, held = st0 && (a.react === 'look' || a.react === 'wave') ? st0.from : st0 && (a.react === 'flee' || a.react === 'takeoff') ? st0.last || st0.from : p;
  const dx = rider.x - held.x, dz = rider.z - held.z, d = Math.hypot(dx, dz);
  // one crossing the road does so ahead of the rider, not behind them
  const ahead = ((a.s - rider.s) % a.T.L + a.T.L) % a.T.L, comes = a.react === 'cross' ? ahead > 8 && ahead < FAIRY_REACT_M + 10 : d < FAIRY_REACT_M;
  if (!a.state && comes) a.state = { at: t, from: { x: p.x, z: p.z }, away: Math.atan2(-dx, -dz) };
  const st = a.state; if (!st) return p;
  const since = t - st.at;
  if (a.react === 'look' || a.react === 'wave') {
    // it stops where it is to watch the rider -- its moves going on under it, it slid 7 to 17 m with its legs still
    // (review, 2026-12-06) --, and once they are gone goes on from there: its moves' clock stood while it watched
    if (d > FAIRY_REACT_M * 1.5) { a.paused = (a.paused || 0) + t - st.at; a.state = null; return fairyMove(a, t); }
    return Object.assign(p, { x: st.from.x, z: st.from.z, up: 0, head: Math.atan2(dx, dz), gait: 0, waving: a.react === 'wave' ? Math.sin(t * 8) : null });
  }
  if (a.react === 'flee' || a.react === 'takeoff') {
    // off at its pace and a half -- 10 m/s at most, a flier's cruise no takeoff -- slowing to a stop
    const k = Math.min(since / FAIRY_RUN_S, 1), run = Math.min(a.def.speed || 2, 4) * 2.5 * FAIRY_RUN_S / 2 * (1 - (1 - k) * (1 - k));
    let x = st.from.x + Math.sin(st.away) * run, z = st.from.z + Math.cos(st.away) * run;
    // run straight off past a bend, it would come onto the road: it stops short of the shoulder, where it got to
    const W = a.T.route.width;
    if (st.stop || routeGap(a.T, x, z) < W / 2 + 2.5 + .4 * a.sc) { st.stop = st.stop || st.last || { x: st.from.x, z: st.from.z }; x = st.stop.x; z = st.stop.z; }
    st.last = { x, z };
    // settled where it ran to, the rider gone: its moves go on from there
    if (k >= 1 && d > FAIRY_REACT_M) { fairyRebase(a, t, x, z); a.state = null; return fairyMove(a, t); }
    const up = a.react === 'takeoff' ? 4 * FAIRY_TAKEOFF_M * k * (1 - k) : Math.abs(Math.sin(since * 5)) * (a.def.hop || 0) * (1 - k);
    return Object.assign(p, { x, z, up, head: st.away, gait: k < 1 ? 1 : 0 });
  }
  if (a.react === 'cross') {
    // across the road ahead of the rider in three seconds, from where it stands to the same place on the road's other
    // side, and there once the rider is gone (a crosser stands: tests/test_virtual_ride_maps.py)
    const k = clamp(since / 3, 0, 1), o = sampleAt(a.T, a.s, {}), to = -a.lane, x1 = o.x + o.rx * to, z1 = o.z + o.rz * to;
    const x = st.from.x + (x1 - st.from.x) * k, z = st.from.z + (z1 - st.from.z) * k;
    if (k >= 1 && Math.hypot(rider.x - x, rider.z - z) > 60) { a.lane = to; fairyRebase(a, t, x, z); a.state = null; return fairyMove(a, t); }
    return Object.assign(p, { x, z, up: 0, head: Math.atan2(x1 - st.from.x, z1 - st.from.z), gait: k < 1 ? 1 : 0 });
  }
  return p;
}

// ---- the stars over the road and the rainbows (a route's "fun") ----
// Runs of golden stars in the rider's lane, FAIRY_STAR_M apart; one is taken as the rider rides through it and is back
// on the next lap, the HUD counting the ride's stars. Rainbows stand over the road at random places, a new set each day.
// one taken flies up and fades over FAIRY_STAR_POP_M behind the rider: grown where it hung, it stood between the
// chase camera and the rider (review, 2026-12-06)
const FAIRY_STAR_M = 7, FAIRY_STAR_UP = 1.25, FAIRY_STAR_GONE_M = 300, FAIRY_STAR_POP_M = 6;
const FAIRY_BOW_M = 30; // no rainbow nearer to a bridge or a tunnel: past its towers and portals
function fairyFun(fair, grp, W, stand) {
  const { T, route, rnd, mats } = fair, fun = route.fun || {}, o = {};
  if (fun.stars) {
    const at = [];
    while (at.length < fun.stars) {
      const s0 = 60 + rnd() * (T.L - 120), n = 4 + Math.floor(rnd() * 6);
      for (let i = 0; i < n && at.length < fun.stars; i++) at.push(((s0 + i * FAIRY_STAR_M) % T.L + T.L) % T.L);
    }
    at.sort((a, b) => a - b);
    const model = fairyModel(k => k.glow(() => k.star(.45, .12, 0xffd23f)))[0];
    const im = new THREE.InstancedMesh(model.glow, mats.instGlow, at.length); im.frustumCulled = false; im.name = 'stars';
    const lane = keepLane(W);
    fair.stars = { im, list: at.map(s => { sampleAt(T, s, o); return { s, x: o.x + o.rx * lane, y: o.y + ROAD_LIFT_M + FAIRY_STAR_UP, z: o.z + o.rz * lane }; }) };
    grp.add(im); fairyStarsDraw(fair, 0, null);
  }
  for (let i = 0; i < (fun.rainbows || 0); i++) {
    let s = (i + .2 + rnd() * .6) * T.L / fun.rainbows; sampleAt(T, s, o);
    // by a sea its feet stand on dry land, and it over the open road, no nearer than FAIRY_BOW_M to a bridge or a tunnel:
    // on one day in five it stood in a tunnel through the rock, whose land is dry, its bands out of the roof over the rider --
    // nor before the start's arch, whose words it hid every other day
    const amiss = () => Math.min(s, T.L - s) < 3 * FAIRY_BOW_M || (route.through || []).some(p => s > p.from - FAIRY_BOW_M && s < p.to + FAIRY_BOW_M)
      || Math.min(stand(o.x + o.rx * 12, o.z + o.rz * 12), stand(o.x - o.rx * 12, o.z - o.rz * 12)) < FAIRY_DRY_M;
    for (let n = T.L / 90; n > 0 && route.sea && amiss(); n--) { s = (s + 90) % T.L; sampleAt(T, s, o); }
    const R = W / 2 + 7, at = d => stand(o.x + o.rx * d, o.z + o.rz * d);
    // its feet on the land, no lower than the road's own: on a hill's downhill side its band came down to 1.8 m over
    // the rider's lane (review, 2026-12-06); where the land falls away, each band goes on down to it -- its foot hung
    // 1.5 m over it (review, 2026-12-06)
    const own = o.y - (T.hump ? T.hump(s) : 0) - 1.2, y = Math.max(Math.min(at(R), at(-R)), own) - .5;
    const g = fairyFigure(k => {
      [0xe53935, 0xfb8c00, 0xfdd835, 0x43a047, 0x1e88e5, 0x3949ab, 0x8e24aa].forEach((c, j) => {
        const r = R - j * .55; k.torus(r, .3, c, 0, 0, 0, Math.PI, 0, 0, 0, 40);
        [r, -r].forEach(d => { const leg = y - at(d) + .3; if (leg > .3) k.cyl(.3, .3, leg, c, d, -leg, 0, 8); });
      });
    }, null, mats);
    g.position.set(o.x, y, o.z);
    g.rotation.y = Math.atan2(-o.rz, o.rx); g.name = 'rainbow'; grp.add(g); fair.rainbows.push({ s, g });
  }
}
// A kids' route's land (the maintainer: the routes lay on a plain, 2026-12-06): its hills, ridges and hollows, the
// route's own (route.hills: [lat, lon, metres high -- a hollow's below --, metres along its long axis and across it,
// that axis's bearing]), each h exp(-(along / a)^2 - (across / b)^2), on a base the road's heights spread over the
// land less the hills' there: the land meets the road where it runs, and where it runs along a slope rises on its one
// side and falls on the other. The land takes their shape FAIRY_HILLS_FROM metres past the shoulder, wholly
// FAIRY_HILLS_OVER further: the signs and plants by the road stand on level ground.
const FAIRY_HILLS_FROM = 5, FAIRY_HILLS_OVER = 35, FAIRY_BASE_M = 40;
function fairyRelief(T) {
  const hills = T.route.hills.map(([lat, lon, h, a, b, deg]) => {
    const p = proj(lat, lon, T.origin), r = deg * Math.PI / 180;
    return { x: p.x, z: p.z, h, ia: 1 / (a * a), ib: 1 / (b * b), ux: Math.sin(r), uz: -Math.cos(r), reach: 3 * a };
  });
  const R = { hills, base: [] }, o = {};
  for (let s = 0; s < T.L; s += FAIRY_BASE_M) { sampleAt(T, s, o); R.base.push(o.x, o.z, o.y - (T.hump ? T.hump(s) : 0) - 1.2 - fairyHillsAt(R, o.x, o.z)); }
  return R;
}
function fairyHillsAt(R, x, z) {
  let y = 0;
  for (const H of R.hills) {
    const dx = x - H.x, dz = z - H.z;
    if (Math.abs(dx) > H.reach || Math.abs(dz) > H.reach) continue;
    const al = dx * H.ux + dz * H.uz, ac = dz * H.ux - dx * H.uz;
    y += H.h * Math.exp(-al * al * H.ia - ac * ac * H.ib);
  }
  return y;
}
// the base at (x, z): the road's points' levels, each weighed by 1 / (its distance^2 + 30^2)^2 -- the nearest road's
// level beside it, the land between two of the loop's sides theirs blended
function fairyBase(R, x, z) {
  const B = R.base; let num = 0, den = 0;
  for (let i = 0; i < B.length; i += 3) { const dx = x - B[i], dz = z - B[i + 1], q = dx * dx + dz * dz + 900, w = 1 / (q * q); num += w * B[i + 2]; den += w; }
  return num / den;
}
// the land at (x, z), h as the route's land has it there and n its nearest point
function fairyLand(T, x, z, n, h) {
  const R = T.fairyHills || (T.fairyHills = fairyRelief(T));
  const k = clamp((n.d - T.route.width / 2 - 2.5 - FAIRY_HILLS_FROM) / FAIRY_HILLS_OVER, 0, 1);
  return k ? h + (fairyBase(R, x, z) + fairyHillsAt(R, x, z) - n.y + (T.hump ? T.hump(n.s) : 0) + 1.2) * k * k * (3 - 2 * k) : h;
}
// the land's colours darker on its slopes, by up to a third on the steepest: on pale ground -- ice, marshmallow -- the
// light alone left the hills flat
function fairyShade(pos, cols, nx, nz, cx, cz) {
  const w = nx + 1, y = (i, j) => pos.getY(clamp(i, 0, nx) + w * clamp(j, 0, nz));
  for (let j = 0; j <= nz; j++) for (let i = 0; i <= nx; i++) {
    const gx = (y(i + 1, j) - y(i - 1, j)) / (2 * cx), gz = (y(i, j + 1) - y(i, j - 1)) / (2 * cz), k = 1 - Math.min(.32, Math.hypot(gx, gz) * .9), v = 3 * (i + w * j);
    cols[v] *= k; cols[v + 1] *= k; cols[v + 2] *= k;
  }
}
// how far a model's parts reach below and over its foot and round it
function fairyBounds(parts) {
  const b = { lo: 0, hi: 0, reach: 0 };
  Object.values(parts).forEach(g => {
    const p = g && g.attributes && g.attributes.position; if (!p) return;
    for (let i = 0; i < p.count; i++) { b.lo = Math.min(b.lo, p.getY(i)); b.hi = Math.max(b.hi, p.getY(i)); b.reach = Math.max(b.reach, Math.hypot(p.getX(i), p.getZ(i))); }
  });
  return b;
}
// the route's point nearest (x, z), sought a metre at a time within 40 m along of s, into o
function fairyNearestOn(T, x, z, s, o) {
  let best = Infinity, bs = s;
  for (let d = -40; d <= 40; d++) { sampleAt(T, s + d, o); const q = (o.x - x) ** 2 + (o.z - z) ** 2; if (q < best) { best = q; bs = s + d; } }
  return sampleAt(T, bs, o);
}
// the ground before the door of a house r metres round, turned by rot
const fairyDoor = (stand, x, z, rot, r) => Math.max(...[.6, 1].map(k => stand(x + Math.sin(rot) * r * k, z + Math.cos(rot) * r * k)));
// the lowest ground round a big thing's foot, r metres out: a house or a dune on a slope stands into it, not over it;
// the highest with pick Math.max
function fairyFoot(stand, x, z, r, pick = Math.min) {
  let y = stand(x, z);
  for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; y = pick(y, stand(x + Math.sin(a) * r, z + Math.cos(a) * r)); }
  return y;
}
// A biome's humpbacked bridges (b.bridges: [{ m: metres into the biome to its middle, len: metres long, rise: metres its
// middle stands over its ends, puddle: [metres across the road, along it] }]): the road arched over its water (the
// maintainer's daughter, 2026-12-06), seen and ridden over but not felt -- buildTrack adds the arch to the road's
// heights after their smoothing, and gradeAt and a ride's climb leave it out: a trainer answering a hump of a metre over
// 40 m late would kick past it. fairyHumps(route, L): the arch at s metres, its spans in .spans; null where none.
function fairyHumps(r, L) {
  const list = [];
  (r.biomes || []).forEach(b => (b.bridges || []).forEach(br => list.push({ s: b.m + br.m, half: br.len / 2, rise: br.rise })));
  if (!list.length) return null;
  const f = s => {
    let y = 0;
    for (const h of list) { const u = ((s - h.s) % L + L * 1.5) % L - L / 2; if (Math.abs(u) < h.half) y += h.rise * (1 + Math.cos(Math.PI * u / h.half)) / 2; }
    return y;
  };
  f.spans = list.map(h => [h.s - h.half, h.s + h.half]);
  return f;
}
// Each bridge: stone walls from the land up to its deck's edges, an arch's opening under its middle, the deck's
// underside and its vault, a wooden railing along each side -- and its puddle across the road under it, no plant nor
// animal in it (a pond of fair.ponds that is no animal's home, nohome; so are a geyser's and a windmill's feet)
const FAIRY_BRIDGE_END_M = 4;
function fairyBridges(fair, grp, W, stand) {
  const { T, route } = fair, o = {}, P = [], C = [], I = [], edge = W / 2 + 2.5, stone = new THREE.Color(0xb9ab95), dark = new THREE.Color(0x8f8270), wood = new THREE.Color(0x8d5a33);
  const quad = (a, b, c, d, col) => { const n = P.length / 3; [a, b, c, d].forEach(v => { P.push(v[0], v[1], v[2]); C.push(col.r, col.g, col.b); }); I.push(n, n + 1, n + 2, n, n + 2, n + 3); };
  route.biomes.forEach((b, k) => (b.bridges || []).forEach(br => {
    const mid = b.m + br.m, half = br.len / 2;
    sampleAt(T, mid, o);
    const land = o.y - T.hump(mid) - 1.2, at = (s, side, up) => { sampleAt(T, s, o); return [o.x + o.rx * edge * side, o.y + up, o.z + o.rz * edge * side]; };
    // its walls and railings a road's sample (4 m) past each end of the arch, where they are the bank's face: from its
    // ends, the bank stopped a metre short of them (review, 2026-12-06)
    const run = br.len + 2 * FAIRY_BRIDGE_END_M, steps = Math.ceil(run), opening = s => { sampleAt(T, s, o); const u = (s - mid) / half; return Math.max(0, o.y - .5 - land) * Math.sqrt(Math.max(0, 1 - u * u)); };
    for (let i = 0; i < steps; i++) {
      const s0 = mid - half - FAIRY_BRIDGE_END_M + i * run / steps, s1 = s0 + run / steps;
      [-1, 1].forEach(side => {
        const t0 = at(s0, side, .05), t1 = at(s1, side, .05), b0 = at(s0, side, 0), b1 = at(s1, side, 0);
        const low0 = land + opening(s0), low1 = land + opening(s1), e0 = at(s0, side, -.35), e1 = at(s1, side, -.35);
        quad(t0, t1, e1, e0, dark); // the deck's edge
        quad(e0, e1, [b1[0], Math.min(low1, e1[1]), b1[2]], [b0[0], Math.min(low0, e0[1]), b0[2]], stone); // the wall, its arch cut out of it
        const r0 = at(s0, side * (1 - .03), .9), r1 = at(s1, side * (1 - .03), .9);
        quad(r0, r1, [r1[0], r1[1] - .1, r1[2]], [r0[0], r0[1] - .1, r0[2]], wood); // the railing's top rail
        const m0 = at(s0, side * (1 - .03), .5), m1 = at(s1, side * (1 - .03), .5);
        quad(m0, m1, [m1[0], m1[1] - .08, m1[2]], [m0[0], m0[1] - .08, m0[2]], wood);
        if (i % 3 === 0) { const p0 = at(s0, side * (1 - .03), 0), p1 = at(s0 + .2, side * (1 - .03), 0); quad([p0[0], p0[1], p0[2]], [p1[0], p1[1], p1[2]], [p1[0], p1[1] + .95, p1[2]], [p0[0], p0[1] + .95, p0[2]], wood); }
      });
      // the deck's underside, and the vault over the arch's opening
      const l0 = at(s0, -1, -.35), l1 = at(s1, -1, -.35), r0 = at(s0, 1, -.35), r1 = at(s1, 1, -.35);
      quad(l0, l1, r1, r0, dark);
      const v0 = land + opening(s0), v1 = land + opening(s1);
      if (v0 > land + .05 || v1 > land + .05) quad([l0[0], v0, l0[2]], [l1[0], v1, l1[2]], [r1[0], v1, r1[2]], [r0[0], v0, r0[2]], dark);
    }
    if (br.puddle) {
      sampleAt(T, mid, o);
      const [w, l] = br.puddle, x = o.x, z = o.z, rot = Math.atan2(-o.rz, o.rx); // its x across the road
      const g = fairyFigure(kit => {
        kit.disc(1.12, 0x8a6e52, 0, 0, 0, 28, 0, 0, w / 2, l / 2); // its muddy rim
        kit.disc(1, 0x8fbcd4, 0, .02, 0, 28, 0, 0, w / 2, l / 2);
        kit.disc(.6, 0x6fa4c4, .1, .03, -.05, 22, 0, 0, w / 2, l / 2);
      }, null, fair.mats);
      g.position.set(x, land + .05, z); g.rotation.y = rot; g.name = 'puddle'; grp.add(g);
      fair.ponds.push({ x, z, r: Math.max(w, l) / 2 * 1.12, water: land + .07, biome: k, nohome: true });
    }
  }));
  if (!P.length) return;
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
  g.setIndex(I); g.computeVertexNormals();
  const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })); m.name = 'bridge'; grp.add(m);
}
// A biome's ponds (b.ponds: [{ m: metres into it, off: metres right of the road's middle, r: its water's radius,
// lilies: how many, giant: Thumbelina's, as big as rafts }]): the water over the highest land under it, a ring of sand,
// its bank going down below the lowest, and on it its lilies where the ride's seed puts them. The biome's own, no sight
// of the map: a pond named apart from its biome read as two ponds in the route's list and as it was told (review,
// 2026-12-06). Its ducks swim on it at its water's height (fairyAnimals).
const FAIRY_POND_SHORE_M = 1.6;
function fairyPonds(fair, grp, stand) {
  const { T, route, rnd, mats } = fair, o = {};
  route.biomes.forEach((b, k) => (b.ponds || []).forEach(pd => {
    sampleAt(T, b.m + pd.m, o);
    const x = o.x + o.rx * pd.off, z = o.z + o.rz * pd.off, r = pd.r, rim = r + FAIRY_POND_SHORE_M;
    let hi = -Infinity, lo = Infinity;
    for (let i = 0; i <= 12; i++) for (const f of [0, .5, 1]) { const a = i / 12 * Math.PI * 2, y = stand(x + Math.sin(a) * rim * f, z + Math.cos(a) * rim * f); hi = Math.max(hi, y); lo = Math.min(lo, y); }
    const water = hi + .12, deep = water - lo + .6, giant = pd.giant ? 3.2 : 1;
    const g = fairyFigure(kit => {
      kit.cyl(rim, rim + .3, deep, 0xd9c08a, 0, -deep, 0, 28); // the bank, down into the land
      kit.disc(rim, 0xe6cf98, 0, -.02, 0, 28);
      const lemonade = pd.drink === 'lemonade';
      kit.disc(r, lemonade ? 0xfff59d : 0x3fb5e0, 0, .01, 0, 28); kit.disc(r * .6, lemonade ? 0xffee58 : 0x2fa0d0, 0, .015, 0, 24);
      // big ice cubes, afloat, lit by nothing as ice shines -- lit, they were grey stones -- and slices of lemon, their
      // rind a deeper yellow and their flesh paler than the lemonade, which they had vanished into -- a greener rind read
      // as a lime's (review, 2026-12-06)
      kit.glow(() => {
        for (let i = 0; i < (pd.ice || 0); i++) {
          const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * (r - 2.5), e = 1.2 + rnd() * .8;
          kit.box(e, e * .8, e, 0xe6f7ff, Math.sin(a) * d, -e * .4, Math.cos(a) * d, rnd() * 6, (rnd() - .5) * .4, (rnd() - .5) * .4);
        }
      });
      for (let i = 0; i < (pd.lemons || 0); i++) {
        const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * (r - 1.5), lx = Math.sin(a) * d, lz = Math.cos(a) * d, lr = .8 + rnd() * .5;
        kit.disc(lr, 0xf5c400, lx, .05, lz, 14); kit.disc(lr * .84, 0xfffde7, lx, .06, lz, 14);
        for (let j = 0; j < 4; j++) kit.box(.05, .01, lr * 1.6, 0xffffff, lx, .065, lz, j * Math.PI / 4);
      }
      for (let i = 0; i < (pd.lilies || 0); i++) {
        const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * (r - 1.2 * giant), lx = Math.sin(a) * d, lz = Math.cos(a) * d, pr = (.45 + rnd() * .35) * giant;
        kit.disc(pr, 0x3e9a3a, lx, .04, lz, 12); kit.box(.02, .01, pr, 0x2f7a2c, lx, .05, lz + pr / 2, rnd() * 6);
        if (rnd() < .45) { const c = rnd() < .6 ? 0xffffff : 0xff9cc8; for (let j = 0; j < 6; j++) kit.leaf(pr * .32, pr * .5, c, lx, .06, lz, .7, j * Math.PI / 3); kit.ball(pr * .1, 0xffd23f, lx, .1, lz); }
      }
    }, null, mats);
    g.position.set(x, water, z); g.name = 'pond'; grp.add(g);
    fair.ponds.push({ x, z, r, water, biome: k, drink: pd.drink }); // its drink heard as it is drawn (desktop/page/sounds.js)
  }));
}
// whether (x, z) lies on a pond or its sand, `spare` metres to spare
const fairyInPond = (fair, x, z, spare) => !!fair && fair.ponds.some(pd => Math.hypot(x - pd.x, z - pd.z) < pd.r + FAIRY_POND_SHORE_M + spare);
// A house, a dune, a pyramid -- a plant with a face or this much room at its foot -- is no place for an animal: an elf
// stood inside its mushroom house (2026-12-06)
const FAIRY_BIG_ROOM = 3;
// how far the land may fall under a house from its door's ground: its model's plinth goes half a metre further
const FAIRY_PLINTH_M = 2;
// how high a big thing stands by its kind's "tall", one on the sea's floor a metre without it; of any other it is not known
const fairyTop = (def, y, sc) => (def.tall || def.lives === 'bed' ? y + (def.tall || 1) * sc : Infinity);
function fairyInBig(fair, x, z, spare) { return fair.bigs.some(b => Math.hypot(x - b.x, z - b.z) < b.r + spare); }
// A biome's tea geysers (b.geysers: { n, off: [nearest, farthest metres off the road's edge] }; the maintainer's
// daughter, 2026-12-06): a mound of caramel round a pool of tea, its tea bursting up now and then and falling back, its
// steam puffing -- each where the ride's seed puts it, its own time between bursts
function fairyGeysers(fair, grp, W, stand, b, s0, s1) {
  const { T, rnd, mats } = fair, o = {}, G = b.geysers;
  for (let i = 0; i < G.n; i++) {
    const s = s0 + 40 + rnd() * (s1 - s0 - 80), side = rnd() < .5 ? -1 : 1, off = W / 2 + G.off[0] + rnd() * (G.off[1] - G.off[0]);
    sampleAt(T, s, o);
    const x = o.x + o.rx * off * side, z = o.z + o.rz * off * side, top = 6 + rnd() * 8, period = 6 + rnd() * 5, ph = rnd() * period;
    const g = new THREE.Group(); g.position.set(x, stand(x, z) - .1, z); g.name = 'geyser';
    g.add(fairyFigure(kit => { kit.lathe([[0, 0], [3.2, 0], [2.4, .7], [1.3, 1.1], [1, 1.05], [0, .95]], 0xd9a066, 0, 0, 0, 14); kit.disc(1.05, 0x8b4513, 0, 1.08, 0, 14); }, null, mats));
    const column = fairyFigure(kit => { kit.cyl(.9, .5, 1, 0xb5651d, 0, 0, 0, 9); kit.ball(.8, 0xd2a06a, 0, 1, 0, 1, .6, 1); }, null, mats);
    column.position.y = 1.05; g.add(column);
    const puffs = [0, 1, 2].map(j => { const p = fairyFigure(kit => kit.ball(.9, 0xffffff, 0, 0, 0, 1, .8, 1), null, mats); g.add(p); return p; });
    g.userData.tick = t => {
      const u = ((t + ph) % period + period) % period, burst = u < 3 ? Math.sin(Math.PI * u / 3) : 0, h = .15 + top * burst;
      column.scale.set(1, h, 1); g.userData.burst = burst; // how high it bursts now, for its sound (desktop/page/sounds.js)
      puffs.forEach((p, j) => { const f = ((t * .25 + j / 3) % 1 + 1) % 1; p.position.set(Math.sin(j * 2.1) * .6, 1.2 + h + f * 6, Math.cos(j * 2.1) * .6); p.scale.setScalar((.4 + f * 1.6) * (.4 + burst * .8)); });
    };
    g.userData.tick(0); grp.add(g);
    fair.ponds.push({ x, z, r: 3.2, water: stand(x, z), biome: fair.route.biomes.indexOf(b), nohome: true }); // nothing grows on it
  }
}
// A biome's windmills (b.windmills: { n, off: [nearest, farthest metres off the road's edge] }; the tulip fields'), each
// turned to the road, its four sails going round in the wind
function fairyWindmills(fair, grp, W, stand, b, s0, s1) {
  const { T, rnd, mats } = fair, o = {}, M = b.windmills;
  for (let i = 0; i < M.n; i++) {
    const s = s0 + 40 + rnd() * (s1 - s0 - 80), side = rnd() < .5 ? -1 : 1, off = W / 2 + M.off[0] + rnd() * (M.off[1] - M.off[0]), speed = .5 + rnd() * .5, ph = rnd() * 6;
    sampleAt(T, s, o);
    const x = o.x + o.rx * off * side, z = o.z + o.rz * off * side, g = new THREE.Group();
    g.position.set(x, fairyFoot(stand, x, z, 2.4) - .1, z); g.rotation.y = Math.atan2(o.x - x, o.z - z); g.name = 'windmill';
    g.add(fairyFigure(kit => {
      kit.cyl(2.4, 1.5, 9, 0xf4eee0, 0, 0, 0, 10); kit.cyl(2.5, 2.5, .6, 0x8d6e63, 0, 0, 0, 10);
      kit.cone(1.9, 2.4, 0xb5482a, 0, 9, 0, 10); kit.box(1, 1.8, .1, 0x6d4c33, 0, 0, 2.38); kit.ball(.4, 0x9ad0ff, 0, 5.5, 1.9, 1, 1, .3);
    }, null, mats));
    const sails = fairyFigure(kit => {
      kit.ball(.35, 0x6d4c33, 0, 0, 0);
      // each sail from the hub outward: a box turns about its foot
      for (let j = 0; j < 4; j++) { const a = j * Math.PI / 2; kit.box(.15, 6.2, .1, 0x6d4c33, 0, 0, 0, 0, 0, -a); kit.box(1.1, 5.4, .06, 0xfafafa, Math.sin(a) * .6 + Math.cos(a) * .6, Math.cos(a) * .6 - Math.sin(a) * .6, -.05, 0, 0, -a); }
    }, null, mats);
    sails.position.set(0, 8.6, 1.9); g.add(sails);
    g.userData.tick = t => { sails.rotation.z = -(t * speed + ph); };
    g.userData.sails = { turned: () => -sails.rotation.z, speed }; // its sails' sweep heard as they turn (desktop/page/sounds.js)
    g.userData.tick(0); grp.add(g);
    fair.ponds.push({ x, z, r: 2.6, water: stand(x, z), biome: fair.route.biomes.indexOf(b), nohome: true });
  }
}
// A route's clouds (route.clouds: { n, h: [lowest, highest metres over the land], c: [colours] }; the maintainer and
// their daughter, 2026-12-06 -- the Candy Kingdom's of cotton candy), over its land, drifting to and fro in the wind;
// none over a biome of a clear sky (b.clear: a desert's), seen far off over the next lands
// It drifts FAIRY_DRIFT_M to and fro: it hangs over the highest land of the box it drifts over, and none where a sight
// stands on the land under it (a volcano's cone): set over the land at its middle, they drifted 16 m into hills and
// stood in the cone (review, 2026-12-06)
const FAIRY_CLEAR_M = 1200, FAIRY_DRIFT_M = [120, 60];
function fairyClouds(fair, grp, lms) {
  const { T, rnd, mats, route } = fair, C = route.clouds; if (!C) return;
  const o = {}, clearAt = []; // the road of each clear sky's biome, a point every 50 m
  route.biomes.forEach((b, k, B) => { if (b.clear) for (let s = b.m; s < (k + 1 < B.length ? B[k + 1].m : T.L); s += 50) { sampleAt(T, s, o); clearAt.push([o.x, o.z]); } });
  const puffs = []; // every cloud's balls, [x, y, z, rx, ry, rz, colour]: the desktop app draws them soft (desktop/page/clouds.js)
  const g = fairyFigure(kit => {
    const ball = (r, c, x, y, z, sx, sy, sz, seg) => { kit.ball(r, c, x, y, z, sx, sy, sz, seg); puffs.push([x, y, z, r * sx, r * sy, r * sz, c]); };
    for (let i = 0; i < C.n; i++) {
      // over the land under it, its hills too: over the road's mean, a cloud stood in the ice cream mountains
      const x = T.minX - 600 + rnd() * (T.maxX - T.minX + 1200), z = T.minZ - 600 + rnd() * (T.maxZ - T.minZ + 1200), big = 10 + rnd() * 12, up = C.h[0] + rnd() * (C.h[1] - C.h[0]);
      const ex = FAIRY_DRIFT_M[0] + big * 1.6, ez = FAIRY_DRIFT_M[1] + big * 1.6;
      let land = (T.minY + T.maxY) / 2;
      for (const fx of [-1, -.5, 0, .5, 1]) for (const fz of [-1, 0, 1]) land = Math.max(land, terrainH(T, x + fx * ex, z + fz * ez));
      if ((lms || []).some(l => (l.r || 0) >= 100 && Math.hypot(l.x - x, l.z - z) < l.r + Math.hypot(ex, ez))) continue;
      const y = land + up;
      if (clearAt.some(([cx, cz]) => Math.hypot(x - cx, z - cz) < FAIRY_CLEAR_M)) continue;
      const c = C.c[Math.floor(rnd() * C.c.length)];
      // lit by nothing, as a cloud shines in the sky, its underside a shade greyer: lit as the land is, seen from below
      // they were grey and black lumps against the sky (review, 2026-12-06)
      kit.glow(() => {
        for (let j = 0; j < 7; j++) { const a = j * 2.4 + rnd(), d = j ? big * (.6 + rnd() * .5) : 0; ball(big * (j ? .55 + rnd() * .3 : 1), c, x + Math.sin(a) * d, y + (rnd() - .3) * big * .3, z + Math.cos(a) * d * .7, 1, .7, 1, 8); }
        ball(big * 1.3, new THREE.Color(c).multiplyScalar(.86).getHex(), x, y - big * .35, z, 1.2, .35, 1, 8);
      });
    }
  // in no fog where there is a sea: its water's made them teal in the blue sky over the tunnel's top (fairy/sea.js seaUnder)
  }, null, route.sea ? { ...mats, glow: Object.assign(mats.glow.clone(), { fog: false }) } : mats);
  g.name = 'clouds'; g.userData.puffs = puffs; g.userData.tick = t => { g.position.x = Math.sin(t / 240) * FAIRY_DRIFT_M[0]; g.position.z = Math.cos(t / 310) * FAIRY_DRIFT_M[1]; };
  grp.add(g);
}
// how far off the road's middle, past its half, a biome's animals may go and its eggs lie: the farthest of their
// entries' places (an animal's 4-24 m when its entry gives none) with its way -- a walk's line up to 20 m or circle to
// 11 m and a flight from the rider of up to 25 m, a flier's circle (its loop, else 30-90 m)
function fairyHerdReach(b) {
  const ways = (b.animals || []).filter(a => !a.in).map(a => {
    const def = FAIRY_ANIMALS[a.k] || {};
    return (a.off ? a.off[1] : 24) + (def.fly ? (def.loop ? def.loop[1] : 90) : 50);
  });
  return Math.max(0, ...ways, b.eggs && b.eggs.off ? b.eggs.off[1] + 5 : 0);
}
// whether a place s metres along the route, lateral metres right of the road's middle, is in its biome's river: one
// that crosses the road (river.cross: metres into the biome, under a bridge there) runs on its other side after it
function fairyInRiver(b, s, lateral, spare) {
  const R = b.river; if (!R) return false;
  if (R.cross == null) return Math.abs(lateral - R.off) < R.w / 2 + spare;
  const at = b.m + R.cross, off = s < at ? R.off : -R.off;
  return Math.abs(lateral - off) < R.w / 2 + spare || (Math.abs(s - at) < R.w / 2 + spare && Math.abs(lateral) < Math.abs(R.off) + R.w / 2 + spare);
}
// Each biome's river, from 30 m into its stretch to 30 m before its end, on the land; and its plates: little signs by
// the road (b.plates: { m: metres into the biome, side: 1 right or -1 left, text: { ru, kk, en }, c: colour, way: 1 for the
// ring's first way round alone, -1 for the other, as one that tells what is ahead }), each turned to the riders coming to it
function fairyWater(fair, grp, W, stand) {
  const { T, route, mats } = fair, B = route.biomes, o = {};
  B.forEach((b, k) => {
    const s0 = b.m, s1 = k + 1 < B.length ? B[k + 1].m : T.L;
    if (b.river) {
      const R = b.river, P = [], I = [], C = [], col = new THREE.Color(R.c || '#5d3a1a'), at = R.cross == null ? null : b.m + R.cross;
      // a strip of water from s0 to s1, off metres right of the road's middle; or, across, from one side to the other
      const strip = (a0, a1, off) => {
        for (let s = a0, i = 0; s <= a1; s += 4, i++) {
          sampleAt(T, s, o); const n = P.length / 3;
          [off - R.w / 2, off + R.w / 2].forEach(d => { const x = o.x + o.rx * d, z = o.z + o.rz * d; P.push(x, stand(x, z) + .06, z); C.push(col.r, col.g, col.b); });
          if (i) I.push(n - 2, n, n - 1, n - 1, n, n + 1);
        }
      };
      if (at == null) strip(s0 + 30, s1 - 30, R.off);
      else {
        strip(s0 + 30, at - R.w / 2, R.off); strip(at + R.w / 2, s1 - 30, -R.off);
        const reach = Math.abs(R.off) + R.w / 2;
        for (let d = -reach, i = 0; d <= reach + 1e-6; d += 2, i++) {
          const n = P.length / 3;
          [at - R.w / 2, at + R.w / 2].forEach(s => { sampleAt(T, s, o); const x = o.x + o.rx * d, z = o.z + o.rz * d; P.push(x, stand(x, z) + .06, z); C.push(col.r, col.g, col.b); });
          if (i) I.push(n - 2, n, n - 1, n - 1, n, n + 1);
        }
      }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
      g.setIndex(I); g.computeVertexNormals();
      const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })); m.name = 'river'; grp.add(m);
    }

    (b.plates || []).filter(p => !p.way || p.way === (fair.route.of ? -1 : 1)).forEach(p => {
      // a board a metre high just past the shoulder, its words on two lines where they are long: 0.55 m high, a 9-year-old
      // riding by read a white strip (review, 2026-12-06)
      const s = s0 + p.m, side = p.side || 1, lines = fairyLines(L(p.text), FAIRY_PLATE_CHARS), w = clamp(Math.max(...lines.map(l => l.length)) * .2 + .5, 1.6, 3.6), h = lines.length > 1 ? 1.2 : .8;
      sampleAt(T, s, o);
      const x = o.x + o.rx * (W / 2 + 2.9) * side, z = o.z + o.rz * (W / 2 + 2.9) * side, G = new THREE.Group();
      const tex = canvasTex(1024, Math.round(1024 * h / w), (c, cw, ch) => {
        c.fillStyle = p.c || '#ffffff'; c.fillRect(0, 0, cw, ch); c.strokeStyle = '#5a3a20'; c.lineWidth = ch * .07; c.strokeRect(0, 0, cw, ch);
        c.fillStyle = '#3a2a1a'; c.textAlign = 'center'; c.textBaseline = 'middle';
        let size = ch / lines.length * .7; c.font = '800 ' + size + 'px Golos Text, sans-serif';
        while (lines.some(l => c.measureText(l).width > cw * .9) && size > 8) { size *= .93; c.font = '800 ' + size + 'px Golos Text, sans-serif'; }
        lines.forEach((l, i) => c.fillText(l, cw / 2, ch * (i + .5) / lines.length));
      });
      const board = new THREE.Mesh(new THREE.BoxGeometry(w, h, .07), [mats.lit, mats.lit, mats.lit, mats.lit, printed(new THREE.MeshBasicMaterial({ map: tex })), printed(new THREE.MeshBasicMaterial({ map: tex }))]);
      board.position.y = 1.1 + h / 2; G.add(board);
      // on two posts at its ends, up to its top: one in its middle ran up through its words (review, 2026-12-06)
      const wood = new THREE.MeshLambertMaterial({ color: 0x6a4526 });
      [-1, 1].forEach(e => { const post = new THREE.Mesh(new THREE.CylinderGeometry(.05, .05, 1.5 + h, 6), wood); post.position.set(e * (w / 2 - .08), (1.5 + h) / 2 - .4, -.06); G.add(post); });
      fair.plates.push({ s, name: L(p.text), side: side > 0 ? 'right' : 'left' });
      const back = sampleAt(T, s - 25, {});
      G.position.set(x, stand(x, z) - .2, z); G.rotation.y = Math.atan2(back.x - x, back.z - z); G.name = 'plate'; grp.add(G);
    });
  });
}
// a plate's words on one line, or on two of about even length where they run past n letters: never the second begun
// with a dash, nor the first ended on a little word (a dash began the Russian plate's second line, "the" ended the
// English one's first: review, 2026-12-06),
// after a stop where it can
const FAIRY_PLATE_CHARS = 16;
function fairyLines(text, n) {
  const words = text.split(' ');
  if (text.length <= n || words.length < 2) return [text];
  const dash = w => /^[\u2013\u2014-]$/.test(w), little = w => /^[\p{L}']{1,3}$/u.test(w), stop = w => /[,.!?:;\u2013\u2014]$/.test(w);
  let best = [text], score = Infinity;
  for (let i = 1; i < words.length; i++) {
    if (dash(words[i])) continue;
    const a = words.slice(0, i).join(' '), b = words.slice(i).join(' ');
    const sc = Math.max(a.length, b.length) + (little(words[i - 1]) ? 6 : 0) - (stop(words[i - 1]) ? 1 : 0);
    if (sc < score) { score = sc; best = [a, b]; }
  }
  return best;
}
function fairyStarsDraw(fair, t, s) {
  const st = fair.stars, M = new THREE.Matrix4(), Q = new THREE.Quaternion(), P = new THREE.Vector3(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), L = fair.T.L;
  st.list.forEach((p, i) => {
    // how far behind the rider it lies, along the lap: taken within FAIRY_STAR_GONE_M behind them
    const back = s == null ? Infinity : ((s - p.s) % L + L) % L, gone = back < FAIRY_STAR_GONE_M, popping = back < FAIRY_STAR_POP_M;
    const size = !gone ? 1 : popping ? 1 - back / FAIRY_STAR_POP_M : 0, lift = gone && popping ? back * .6 : 0;
    Q.setFromAxisAngle(up, t * 2.2 + i * .7); M.compose(P.set(p.x, p.y + lift + Math.sin(t * 2 + i) * .12, p.z), Q, S.setScalar(size)); st.im.setMatrixAt(i, M);
  });
  st.im.instanceMatrix.needsUpdate = true;
}

// ---- eggs that hatch (the maintainer, 2026-12-07) ----
// A biome's eggs { k: the animal that hatches, n: how many lie there at a time, off: [nearest, farthest] metres off the
// road's edge, none nearer than its shoulder and its baby's hop }: drawn as its plant eggs are, among them, each at one of twice as many places. Every
// EGG_EVERY_S seconds of the day's time, somewhere on the map, an egg rocks, its cap flies off, its baby rises in its
// shell, looks round, hops out towards the road and burrows into the ground, the shell going down with it -- and as it
// hides, an egg rises out of the ground at a place where none lies. Its places from the day's seed and its turn from
// the day's time: the same eggs hatching on every page at one moment, whoever rides there. A turn takes longer than
// the eggs are apart in time: EGG_AT_ONCE of them are in their turns at a time. Some five seen a lap on average, a rider
// seeing ~100 m of the road ahead at 25 km/h: one every 12 s was one or two a lap, and a rider hardly ever saw one
// (the maintainer, 2026-12-13).
const EGG_EVERY_S = 4, EGG_FAR_M = 400; // drawn as far as the plant eggs are (fairy/plants.js)
// its turn, seconds into it: rocking till ROCK, its cap off till OPEN, the baby up in its shell till UP, looking round
// till LOOK, hopping out till HOP, burrowing till DUG; the next egg rising over RISE after that
const EGG_T = { ROCK: 2.4, OPEN: 2.9, UP: 3.4, LOOK: 7, HOP: 7.6, DUG: 9.8, RISE: 2.5 }, EGG_HOP_M = .9, EGG_CAP_M = .85;
const EGG_AT_ONCE = Math.ceil(EGG_T.DUG / EGG_EVERY_S); // how many eggs are in their turns at a time
// The plant egg's shape (a ball of .45 m, 1.35 times as tall, its middle .55 m up), in two: its shell up to the crack at
// EGG_CRACK_M, with teeth along it, and its cap, with teeth down from it -- each's teeth inside the other while whole
const EGG_R = .45, EGG_MID = .55, EGG_TALL = 1.35, EGG_CRACK_M = .7;
const eggRadius = y => EGG_R * Math.sqrt(Math.max(0, 1 - ((y - EGG_MID) / (EGG_R * EGG_TALL)) ** 2));
function fairyEggFigure(tint, mats) {
  const foot = EGG_MID - EGG_R * EGG_TALL, top = EGG_MID + EGG_R * EGG_TALL, rim = eggRadius(EGG_CRACK_M) * .85;
  const line = (y0, y1, n) => Array.from({ length: n + 1 }, (_, i) => { const y = y0 + (y1 - y0) * i / n; return [eggRadius(y), y]; });
  const spots = [[.3, .7, .2], [-.25, .45, .3], [.05, .9, -.33], [-.3, .8, -.15]];
  return fairyFigure(k => {
    k.lathe(line(foot, EGG_CRACK_M, 5), null, 0, 0, 0, 7);
    for (let i = 0; i < 9; i++) { const a = i * Math.PI * 2 / 9; k.cone(.05, .1, null, Math.cos(a) * rim, EGG_CRACK_M - .02, Math.sin(a) * rim, 4); }
    spots.filter(([, y]) => y < EGG_CRACK_M).forEach(([x, y, z]) => k.ball(.09, 0xffffff, x, y, z, 1, 1, .4));
    k.part('cap', 0, EGG_CRACK_M, 0);
    k.lathe(line(EGG_CRACK_M, top, 3).map(([r, y]) => [r, y - EGG_CRACK_M]), null, 0, EGG_CRACK_M, 0, 7);
    for (let i = 0; i < 9; i++) { const a = (i + .5) * Math.PI * 2 / 9; k.cone(.05, .1, null, Math.cos(a) * rim, EGG_CRACK_M + .02, Math.sin(a) * rim, 4, Math.PI); }
    spots.filter(([, y]) => y >= EGG_CRACK_M).forEach(([x, y, z]) => k.ball(.09, 0xffffff, x, y, z, 1, 1, .4));
  }, tint, mats);
}
function fairyEggs(fair, grp, W) {
  const { T, route, mats } = fair, B = route.biomes, o = {}, places = [];
  // their own stream of the seed: the plants and the animals stay where the day's seed puts them
  const rnd = rng((fair.seed ^ 0x2545f491) >>> 0);
  let kind = null, n = 0;
  B.forEach((b, j) => {
    const e = b.eggs; if (!e || !FAIRY_ANIMALS[e.k]) return;
    kind = kind || e.k; n += e.n; // one kind for the map's eggs: its first biome's with them
    const s0 = b.m, s1 = j + 1 < B.length ? B[j + 1].m : T.L;
    for (let i = 0, tries = 0; i < 2 * e.n && tries < 50 * e.n; tries++) {
      const s = s0 + rnd() * (s1 - s0), side = rnd() < .5 ? -1 : 1, sc = .8 + rnd() * .6;
      // past the shoulder by its hop and its size: its baby lands on the land, not on the gravel
      const off = Math.max(W / 2 + e.off[0] + rnd() * (e.off[1] - e.off[0]), W / 2 + 2.5 + 1.6 * sc), turn = (rnd() - .5) * .8;
      sampleAt(T, s, o);
      const x = o.x + o.rx * off * side, z = o.z + o.rz * off * side;
      if (fairyInPond(fair, x, z, sc) || fairyInBig(fair, x, z, sc) || fairyInRiver(b, s, off * side, 1) || places.some(p => Math.hypot(p.x - x, p.z - z) < 5)) continue;
      // facing the road, so that its baby looks at the riders and hops towards them -- onto the land there, a road's
      // bank rising to it
      const face = Math.atan2(-o.rx * side, -o.rz * side) + turn, lx = x + Math.sin(face) * EGG_HOP_M * sc, lz = z + Math.cos(face) * EGG_HOP_M * sc;
      // and its cap lands EGG_CAP_M to its side, on the land there: at the egg's height it sank into a bank or hung
      // over it (review, 2026-12-07)
      const y = fairyStandOn(fair, x, z), cx = x + Math.cos(face) * EGG_CAP_M * sc, cz = z - Math.sin(face) * EGG_CAP_M * sc;
      places.push({ s, x, z, y, sc, face, land: fairyStandOn(fair, lx, lz), capY: fairyStandOn(fair, cx, cz) - y });
      i++;
    }
  });
  if (!n || places.length <= n + EGG_AT_ONCE) return; // a free place for the next egg: fairyEggPlace leaves the last n + EGG_AT_ONCE out
  const tints = FAIRY_PLANTS.egg ? FAIRY_PLANTS.egg.tint : [0x5bd15b, 0xa86bff, 0xffc928, 0xff5a5a, 0x45c3ff];
  const hide = g => { g.visible = false; g.name = 'egg'; grp.add(g); return g; };
  // n eggs lie at a time, those in their turns are still there and one rises as each goes: a figure for each, in the
  // plant eggs' colours in turn -- and a baby for each egg that may be in its turn, in its kind's colours in turn
  const slots = Array.from({ length: n + EGG_AT_ONCE + 1 }, (_, i) => hide(fairyEggFigure(tints[i % tints.length], mats)));
  const def = FAIRY_ANIMALS[kind], colours = def.colours || [null];
  const babies = Array.from({ length: Math.max(EGG_AT_ONCE, colours.length) }, (_, i) => hide(fairyFigure(def.build, colours[i % colours.length], mats)));
  fair.eggs = { places, n, kind, def, slots, babies, seq: [], rnd: rng((fair.seed ^ 0x6b43a9b5) >>> 0) };
}
// the place of the day's m-th egg: the first n at n places, each next one at a place none of those before it that
// still lie or are in their turns is at
function fairyEggPlace(eg, m) {
  while (eg.seq.length <= m) {
    const i = eg.seq.length, taken = new Set(eg.seq.slice(Math.max(0, i - eg.n - EGG_AT_ONCE), i)), free = [];
    for (let j = 0; j < eg.places.length; j++) if (!taken.has(j)) free.push(j);
    eg.seq.push(free[Math.floor(eg.rnd() * free.length)]);
  }
  return eg.places[eg.seq[m]];
}
const eggEase = f => f * f * (3 - 2 * f);
// The eggs at the day's time t: the n lying, those in their turns with their babies, and those rising; each drawn
// within EGG_FAR_M of the camera at (cx, cz)
function fairyEggsTick(fair, t, cx, cz) {
  const eg = fair.eggs; if (!eg) return;
  // a day's time: before its start -- riders on the line of a ride together that starts just after midnight -- the eggs
  // lie as they will at it; wrapped to the day's end, they all moved at once at midnight (review, 2026-12-07). A clock
  // days on, or none, is taken within a day
  if (!(t >= 0) || !Number.isFinite(t)) t = 0; else if (t >= 3 * 86400) t %= 86400;
  const C = EGG_EVERY_S, T = EGG_T, N = Math.floor(t / C), n = eg.n;
  eg.slots.forEach(g => { g.visible = false; });
  eg.babies.forEach(g => { g.visible = false; });
  for (let m = Math.max(0, N - EGG_AT_ONCE + 1); m <= N + n; m++) {
    const g = eg.slots[m % eg.slots.length], p = fairyEggPlace(eg, m), cap = g.userData.parts.cap;
    if (Math.hypot(p.x - cx, p.z - cz) > EGG_FAR_M) continue;
    let up = 0, rock = 0;
    cap.position.set(0, EGG_CRACK_M, 0); cap.rotation.set(0, 0, 0);
    const u = t - m * C; // seconds into its turn: before it, it lies
    if (u >= 0) {
      if (u >= T.DUG) continue; // gone into the ground
      if (u < T.ROCK) rock = Math.sin(u * 14) * .16 * u / T.ROCK;
      else { // its cap off to the side, an arc, landing upside down by the shell
        const f = Math.min(1, (u - T.ROCK) / (T.OPEN - T.ROCK)), capTall = EGG_MID + EGG_R * EGG_TALL - EGG_CRACK_M;
        cap.position.set(EGG_CAP_M * f, EGG_CRACK_M + (capTall + .02 + p.capY / p.sc - EGG_CRACK_M) * f + 2 * f * (1 - f), 0);
        cap.rotation.z = -Math.PI * f;
      }
      if (u > T.HOP) up = -1.4 * eggEase((u - T.HOP) / (T.DUG - T.HOP)); // the shell goes down with its baby
      fairyBaby(eg, eg.babies[m % eg.babies.length], p, u, t);
    } else {
      // lying, or rising where the egg n before it hatched went down
      const rise = m < n ? 1 : (t - ((m - n) * C + T.DUG)) / T.RISE;
      if (rise <= 0) continue;
      if (rise < 1) { up = -(EGG_MID + EGG_R * EGG_TALL + .1) * (1 - eggEase(rise)); rock = Math.sin(t * 9) * .06 * (1 - rise); }
    }
    g.visible = true; g.position.set(p.x, p.y + up * p.sc, p.z); g.rotation.set(0, p.face, rock, 'YXZ'); g.scale.setScalar(p.sc);
  }
}
// The baby of an egg at p, u seconds into its turn: up in its shell, looking round and flapping, out towards the road
// in a hop, and down into the ground, wriggling, nose first
function fairyBaby(eg, g, p, u, t) {
  const T = EGG_T, sc = p.sc * .65; // smaller than the babies about the lair, and out of an egg of its size
  // up from just under the rim once its cap is off: risen from deep, it lay outside its shell's pointed foot on a bank,
  // its head on the land beside it (review, 2026-12-07)
  if (u < T.OPEN || u >= T.DUG) return;
  // y: metres over the ground at the shell, then, from the hop's middle, over the land it lands on (p.land)
  let fwd = 0, y = .22, head = p.face, bank = 0, pitch = 0, gait = 0, base = p.y;
  if (u < T.UP) y = -.2 + .42 * eggEase((u - T.OPEN) / (T.UP - T.OPEN));
  // round and back once, facing the road again as it hops: ended 24 degrees off, it turned at once (review, 2026-12-07)
  else if (u < T.LOOK) { head += .8 * Math.sin((u - T.UP) * Math.PI * 2 / (T.LOOK - T.UP)); gait = u > 4.6 && u < 5.4 ? 1 : 0; }
  else if (u < T.HOP) {
    const f = (u - T.LOOK) / (T.HOP - T.LOOK); fwd = EGG_HOP_M * f; gait = 1;
    base = p.y + (p.land - p.y) * f; y = .22 * (1 - f) + 2.2 * f * (1 - f);
  } else {
    const f = (u - T.HOP) / (T.DUG - T.HOP); fwd = EGG_HOP_M; base = p.land; gait = .4;
    y = -1.5 * f * Math.sqrt(f); bank = Math.sin((u - T.HOP) * 22) * .4; pitch = .55 * Math.min(1, f * 4); // from upright
  }
  g.visible = true;
  g.position.set(p.x + Math.sin(p.face) * fwd * p.sc, base + y * p.sc, p.z + Math.cos(p.face) * fwd * p.sc);
  g.rotation.set(pitch, head, bank, 'YXZ'); g.scale.setScalar(sc);
  fairyPose({ g, def: eg.def, ph: 0, sc }, { gait }, t);
}

// ---- every frame, while riding a route with biomes (js/loop.js) ----
// plants and animals drawn within their distance of the camera; the animals placed where their moves have them at
// the time t; the sights' own ticks (a volcano's smoke); the stars turned and counted
// the camera's view, kept between frames; a plant's height at its size 1, its chunk's sphere reaching over it
const FAIRY_VIEW = new THREE.Frustum(), FAIRY_VIEW_M = new THREE.Matrix4(), FAIRY_VIEW_S = new THREE.Sphere();
function fairyTick(w, now) {
  const fair = w.fair, cx = camera.position.x, cz = camera.position.z;
  // a chunk within its kind's distance and in the camera's view: drawn behind it too, 39 to 74 % of the plants'
  // triangles were in chunks wholly out of view (review, 2026-12-06)
  camera.updateMatrixWorld(); FAIRY_VIEW_M.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse); FAIRY_VIEW.setFromProjectionMatrix(FAIRY_VIEW_M, camera.coordinateSystem, camera.reversedDepth);
  fair.chunks.forEach(c => {
    let v = Math.hypot(c.x - cx, c.z - cz) - c.r < c.far;
    if (v && c.R != null) { FAIRY_VIEW_S.center.set(c.x, c.y, c.z); FAIRY_VIEW_S.radius = c.R; v = FAIRY_VIEW.intersectsSphere(FAIRY_VIEW_S); }
    c.meshes.forEach(m => { m.visible = v; });
  });
  // the animals heed the rider in view: the one watched, else one's own (js/watch.js)
  const R = inView(), vm = R.vis || R, rider = riderPos(vm, {}), r = { x: rider.px, z: rider.pz, s: vm.s };
  fair.animals.forEach(a => {
    const far = a.far || a.def.far || 350, seen = Math.hypot(a.x - cx, a.z - cz) < far + (a.r || 0) + (a.len || 0);
    a.g.visible = seen; if (!seen) return;
    let p = fairyMove(a, now);
    if (a.react) p = fairyReact(a, p, now, r);
    const y = a.y != null ? a.y : fairyStandOn(fair, p.x, p.z);
    a.g.position.set(p.x, y + (p.up || 0), p.z); a.g.rotation.set(p.pitch || 0, p.head, p.bank || 0, 'YXZ');
    fairyPose(a, p, now);
  });
  fairyFlocksDraw(fair);
  fairyEggsTick(fair, now, cx, cz);
  fair.ticks.forEach(o => o.userData.tick(now));
  if (fair.stars) {
    // a star heard as the rider watched rides through it, as one's own is as it is taken (fairyRidden; js/watch.js):
    // from where they were at the frame before, while the same one is watched
    const R = inView(), seen = fair.starsSeen;
    if (R === me) fair.starsSeen = null;
    else {
      if (seen && seen.r === R && R.s > seen.s) { const passes = fairyPasses(fair.T.L, seen.s, R.s); if (fair.stars.list.some(p => passes(p.s))) soundEvent('star'); }
      fair.starsSeen = { r: R, s: R.s };
    }
    // taken as the rider in view rides through them; the count, the member's own (put away while watching)
    fairyStarsDraw(fair, now, R.s);
    const el = $('#hudStars b'), n = String(fair.starsGot);
    if (el && el.textContent !== n) el.textContent = n;
  }
}
// The stars the rider rode through on a step of the ride (js/loop.js, its "moved"), from `from` to `to` metres, each
// on whichever lap: counted as the ride rides, a hidden page's too -- counted by the frames, a stretch ridden hidden
// lost them (review, 2026-12-06) -- and none for a ride started further on or a ride together taken up again, which
// move the rider without a step. And the plates they come to, FAIRY_PLATE_SAID_M before each: told as a sight is, on
// its side -- a phone's screen held them too small to read (review, 2026-12-06)
const FAIRY_PLATE_SAID_M = 40;
// whether a stretch ridden, from `from` to `to` metres, passes the lap's point s -- on whichever lap
const fairyPasses = (L, from, to) => s => { const at = s + Math.floor((to - s) / L) * L; return at > from && at <= to; };
function fairyRidden(w, from, to) {
  const fair = w.fair, st = fair.stars, passes = fairyPasses(fair.T.L, from, to);
  if (!(to > from)) return;
  // counted as ever, heard unless another's ride is on the screen: its rider's stars are heard there (fairyTick)
  if (st) st.list.forEach(p => { if (passes(p.s)) { fair.starsGot++; if (!Watch.who) soundEvent('star'); } });
  fair.plates.forEach(p => { if (passes(p.s - FAIRY_PLATE_SAID_M)) rideEvent('sight', { name: p.name, side: p.side, said: p.side, s: p.s }); });
}
// Where an animal stands at (x, z): on the ground as drawn, or a road's bank -- and on the road or its shoulder, one
// crossing it, on their surface: the land lies 1.2 m under them
function fairyStandOn(fair, x, z) {
  const g = fair.stand(x, z), n = routeNearest(fair.T, x, z);
  return n.d < fair.route.width / 2 + 2.6 ? Math.max(g, n.y + ROAD_LIFT_M) : g;
}
// an animal's moving parts: wings beat, legs swing with its gait, a tail wags, an arm waves; a sleeper breathes
function fairyPose(a, p, t) {
  const parts = a.g.userData.parts, d = a.def;
  for (const name in parts) {
    const n = parts[name], side = name.endsWith('R') ? -1 : 1, odd = /[13R]$/.test(name) ? 1 : 0;
    if (name.startsWith('wing')) n.rotation.z = side * Math.sin(t * (d.flap || 6) + a.ph) * (p.gait ? .7 : .1);
    else if (name.startsWith('leg')) n.rotation.x = Math.sin(t * (d.step || 7) + odd * Math.PI + a.ph) * .55 * (p.gait || 0);
    else if (name.startsWith('tail')) n.rotation.y = Math.sin(t * 2.6 + a.ph) * .35;
    else if (name === 'armR') n.rotation.z = p.waving != null ? -2.4 + p.waving * .45 : 0;
    else if (name.startsWith('head')) n.rotation.x = Math.sin(t * 1.7 + a.ph) * .08;
    else if (name.startsWith('swim')) n.rotation.y = Math.sin(t * 3 + a.ph + odd * 1.6) * .13; // a part of a shoal
    else if (name.startsWith('fall')) n.position.y = -(t * 4 % .78); // water falling, its next drops in the last ones' places
    else if (name.startsWith('foam')) n.scale.set(1 + Math.sin(t * 5 + odd * 3) * .1, 1 + Math.sin(t * 7 + odd * 2) * .3, 1);
    else if (name === 'spout') { n.visible = p.spout > .02; n.scale.setScalar(Math.max(.02, p.spout || 0)); } // a whale's breath
    if (p.asleep && name.startsWith('wing')) n.rotation.z = -side * .7;
    if (p.asleep && name.startsWith('head')) n.rotation.x = .75;
  }
  if (p.breathe != null) a.g.scale.set(a.sc, a.sc * (1 + p.breathe * .03), a.sc);
  if (a.fire) fairyFireTick(a, t);
  if (a.zzz) a.zzz.forEach((z, i) => { const f = ((t / 3 + i / 3) % 1 + 1) % 1; z.position.set(.4 + f * .8, 4.4 + f * 2.2, 2.6); z.material.opacity = Math.sin(f * Math.PI); });
}
// A ride's results' figures with its stars where its route has them -- a race's, a free ride's and a workout's: the free
// ride's and the workout's showed none (review, 2026-12-06)
function fairyFigures(w, sx) {
  if (w && w.fair && w.fair.stars) sx.push([w.fair.starsGot, tr('res.stars'), 'stars']);
  return sx;
}
// A ride's start on a route with biomes: its clock set to count from its day, its stars counted from none, the HUD's
// count shown where the route has stars and hidden on any other
function fairyStart(w) {
  const fair = w && w.fair, el = $('#hudStars');
  if (fair) fair.day = fairyRideDay || fairyDay(); // its clock counts from its day (fairyClock)
  if (fair && fair.stars) fair.starsGot = 0;
  if (fair) (fair.monsters || []).forEach(M => M.anew());
  if (el) { el.classList.toggle('hidden', !(fair && fair.stars)); el.querySelector('b').textContent = '0'; }
  $('#hud').classList.toggle('stars-on', !!(fair && fair.stars)); // the words said over the map card make room for them
}
