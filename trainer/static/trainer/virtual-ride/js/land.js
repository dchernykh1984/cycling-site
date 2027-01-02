'use strict';
/* ---------------- A mountain or a sea road's land: cut finer by the road, in its own colours (js/maps.js "fine", "land") ---------------- */
// The land's cells are 40 m across, up to 70 on a long route, and between their corners the ground is a plane: a road cut
// into a mountain's side lay on a smooth ramp. A route with "fine" has every cell within FINE_REACH_M of its road cut
// into cells that many metres across, their heights the terrain's own (terrainH) -- whole up to FINE_FULL_M from the
// road, coming to the coarse cells' plane at FINE_REACH_M, so the two meet with no gap.
const FINE_REACH_M = 110, FINE_FULL_M = 55;
// Such a route's land is its relief's, moved up or down to the road where it runs -- the relief knows a road's height to
// some metres only --, whole within MEET_M[0] of the road and not at all past MEET_M[1]; and the road is a bench in it:
// past the bench's edge the ground rises no steeper than CUT_SLOPE and falls no steeper than its banks (FILL_SLOPE).
// The bench goes on past the shoulder by a fine cell: a cutting's foot runs from corner to corner of the cells, a saw's
// teeth, which cut into the shoulder where it began at its edge
const SIDE_LOOK_M = 8, SIDE_FROM = .05; // a side road's land looked at every so many metres: on one flatter than this it is raised by what it tilts, not cut in
const MEET_M = [90, 320], BENCH_UNDER_M = .25, CUT_SLOPE = 2.4;
const UNSEEN_M = 15; // a floor so deep under the sea is not seen from over it
const SHORE_LEAST_M = .3, SHORE_FALL = .7; // a sea road's ground: no lower than this over the sea; down to the sea steeper than a bank, by a wall or rocks
// how far the bench reaches on the side of the road (x, z) is on, s along it: past the shoulder there, or a path, a fence or a
// rock face's foot beside it -- on the saw's teeth past the bench a fence of boards 5 m off went up and down by a metre (review, 2026-12-26)
// By a lay-by no further than past the road before it, or to its own edge: past that the land falls away, as it does by a viewpoint
const benchEdge = (T, x, z, s) => { const by = onItsSide(T, laybysOf(T), x, z, s); return halfAt(T, s) + Math.max(2.5, besideAt(T, x, z, s, true) - by + .6) + Math.max(T.route.fine, by); };
// how wide the shoulder is there, or a path beside it (js/roadside.js); fences: or how far off a fence stands
function besideAt(T, x, z, s, fences) {
  if (!T.beside) { T.beside = besideRoad(T); T.fenced = besideRoad(T, true); }
  return onItsSide(T, fences ? T.fenced : T.beside, x, z, s);
}
// of two lists by sample, the road's left's and its right's, the one's of the side (x, z) is on
function onItsSide(T, lists, x, z, s) { const i = sampleOf(T, s); return lists[(x - T.X[i]) * -T.TZ[i] + (z - T.Z[i]) * T.TX[i] >= 0 ? 1 : 0][i]; }
const smooth = k => { const c = clamp(k, 0, 1); return c * c * (3 - 2 * c); };
// whether the road hangs there over land of its own ("hung", js/maps.js): the land under it is its relief's, no bench
const hungAt = (T, s) => (T.route.hung || []).some(([a, b]) => s > a && s < b);
// how far the road runs over its relief at each of the track's coarse points, evened out over five of them
function roadOverRelief(T) {
  // -- the ground's there, not the road's down a cutting or up on a flyover
  const C = T.C, n = C.x.length, own = T.route.tunnels || T.route.flyovers, off = Float32Array.from(C.x, (x, i) => {
    if (hungAt(T, C.d[i])) return 0;
    const h = reliefAt(T, x, C.z[i]), s = own && h != null ? nearest(T, x, C.z[i]).s : null, line = own && h != null ? cutGround(T, s) ?? flyGround(T, s) : null;
    return h == null ? 0 : (line ?? C.y[i]) - h;
  });
  return Float32Array.from(off, (_, i) => { let s = 0; for (let k = -2; k <= 2; k++) s += off[(i + k + n) % n]; return s / 5; });
}
// the ground at (x, z) of a route with "fine": n the road's nearest point, under its level there (the road's own, or a
// cutting's), cover how whole a tunnel's ground is over it (tunnelCover): there at that level itself, the streets on the
// roof lying on it -- lifted to a road's bench it stood a metre over them
function cutLand(T, x, z, n, under, cover) {
  const real = reliefAt(T, x, z), square = real != null && onSquare(T, x, z, 1.5 * T.route.fine);
  if (real != null && hungAt(T, n.s)) return real;
  const e = n.d - benchEdge(T, x, z, n.s), level = under + (1.2 - BENCH_UNDER_M) * (1 - cover);
  if ((e <= 0 && !square) || real == null) return level;
  const dry = T.route.sea ? clamp(real / 4, 0, 1) : 1; // by the sea the coast stays where it is: the road's height moves the land behind it
  let to = real;
  if (n.d < MEET_M[1]) {
    if (!T.overRelief) T.overRelief = roadOverRelief(T);
    // by the road's points round the place, the nearer the more: by the nearest alone, the land stepped half way between
    // a serpentine's two stretches
    let sum = 0, all = 0;
    coarseWithin(T, x, z, MEET_M[1], (i, d) => { const w = (1 - d / MEET_M[1]) ** 2 / (d * d + 400); sum += w * T.overRelief[i]; all += w; });
    if (all) to += sum / all * dry * (1 - smooth((n.d - MEET_M[0]) / (MEET_M[1] - MEET_M[0])));
    if (T.route.sea && real > 0) to = Math.max(to, Math.min(real, SHORE_LEAST_M));
  }
  // under a square's asphalt and the cells it touches: by the road level with it, as high as it is right across from there -- the
  // nearest of its samples, 4 m apart, stands a hand's breadth off on a climb, and the lanes ran in a trough --, then the relief
  if (square) { const on = routeAcross(T, x, z); return lerp(on.y, to, clamp((on.d - halfAt(T, on.s)) / T.route.fine - 1, 0, 1)) - LEVEL_UNDER_M; }
  return clamp(to, level - e / (dry < 1 ? SHORE_FALL : FILL_SLOPE), level + e * CUT_SLOPE);
}
const sidePlaces = T => (T.route.roads || []).filter(r => !r.c && !r.onward).flatMap(r => along(r.pts.map(p => xzOf(T, p)), SIDE_LOOK_M).map(p => ({ ...p, w: r.w })));
// The fine cells over the land's grid (pos, nx by nz cells): its ground, and itself as a grid of nx * k by nz * k cells --
// getX, getY, getZ, setY and each, as sinkUnderRoad and the others take the land's own --, a corner in no fine cell read
// off the coarse plane and never moved. shape: (x, z, n) => the terrain's height, n the road's nearest point
function fineGrid(T, pos, x0, z0, x1, z1, nx, nz, shape) {
  const cw = (x1 - x0) / nx, ch = (z1 - z0) / nz, k = Math.max(2, Math.round(Math.max(cw, ch) / T.route.fine)), m = k + 1, w = nx * k + 1;
  const patch = new Int32Array(nx * nz).fill(-1), cells = [], cut = (ix, iz) => { if (patch[ix + nx * iz] < 0) { patch[ix + nx * iz] = cells.length; cells.push([ix, iz]); } };
  // and where its own relief has a detail that is "fine" too, whole as far as that is: the crest of the dam the Cosmostation's
  // road climbs goes on 180 m from it, 14 m wide, and lay on one plane with its foot
  const own = T.route.relief ? (T.route.relief.detail || []).filter(g => g.fine) : [], inOwn = (x, z) => {
    const { lat, lon } = unproj(x, z, T.origin); return Math.max(0, ...own.map(g => (gridAt(g, lat, lon, g.in) || 0) / DETAIL_FADE));
  };
  own.forEach(({ lat: [la, dla, nr], lon: [lo, dlo, nc], in: into }) => into.forEach((v, i) => {
    if (v > 0) { const q = proj(la + Math.floor(i / nc) * dla, lo + i % nc * dlo, T.origin); cut(Math.floor((q.x - x0) / cw), Math.floor((q.z - z0) / ch)); }
  }));
  for (let i = 0; i < T.N; i += 4) {
    if (T.Y[i] > 0 && hungAt(T, T.D[i]) && reliefAt(T, T.X[i], T.Z[i]) < -UNSEEN_M) continue; // a bridge over deep water
    const x = T.X[i] - x0, z = T.Z[i] - z0, R = FINE_REACH_M + 10; // the road's points 16 m apart
    for (let ix = Math.max(0, Math.floor((x - R) / cw)); ix <= Math.min(nx - 1, Math.floor((x + R) / cw)); ix++)
      for (let iz = Math.max(0, Math.floor((z - R) / ch)); iz <= Math.min(nz - 1, Math.floor((z + R) / ch)); iz++) {
        if (patch[ix + nx * iz] >= 0 || Math.hypot(Math.max(ix * cw - x, 0, x - (ix + 1) * cw), Math.max(iz * ch - z, 0, z - (iz + 1) * ch)) > R) continue;
        cut(ix, iz);
      }
  }
  // and under a side road of asphalt on a slope, which is levelled into it (js/surroundings.js levelRoads): every cell a fine one under the
  // road reaches into
  const coarse = groundOf(pos, x0, z0, x1, z1, nx, nz), R = 1.5 * Math.max(cw, ch) / k;
  sidePlaces(T).forEach(({ x, z, w }) => {
    if (x < x0 + R || x > x1 - R || z < z0 + R || z > z1 - R) return;
    if (Math.hypot(coarse(x + SIDE_LOOK_M, z) - coarse(x - SIDE_LOOK_M, z), coarse(x, z + SIDE_LOOK_M) - coarse(x, z - SIDE_LOOK_M)) < 2 * SIDE_LOOK_M * SIDE_FROM) return;
    const reach = w / 2 + R;
    for (let ix = Math.floor((x - reach - x0) / cw); ix <= Math.floor((x + reach - x0) / cw); ix++) for (let iz = Math.floor((z - reach - z0) / ch); iz <= Math.floor((z + reach - z0) / ch); iz++) if (ix >= 0 && iz >= 0 && ix < nx && iz < nz) cut(ix, iz);
  });
  const H = new Float32Array(cells.length * m * m);
  const xAt = fx => x0 + fx * cw / k, zAt = fz => z0 + fz * ch / k;
  const near = new Float32Array(H.length), along = new Float64Array(H.length); // how far each corner is from the road, and where along it
  cells.forEach(([ix, iz], p) => {
    for (let b = 0; b < m; b++) for (let a = 0; a < m; a++) {
      const x = xAt(ix * k + a), z = zAt(iz * k + b), n = nearest(T, x, z), plane = coarse(x, z), o = p * m * m + a + b * m;
      near[o] = n.d; along[o] = n.s;
      const by = Math.max(1 - smooth((n.d - FINE_FULL_M) / (FINE_REACH_M - FINE_FULL_M)), own.length && inOwn(x, z));
      H[o] = by > 0 ? plane + (shape(x, z, n) - plane) * by : plane;
    }
  });
  const ground = (x, z) => {
    const gx = clamp((x - x0) / cw, 0, nx - 1e-6), gz = clamp((z - z0) / ch, 0, nz - 1e-6), ix = Math.floor(gx), iz = Math.floor(gz), p = patch[ix + nx * iz];
    if (p < 0) return coarse(x, z);
    const fx = (gx - ix) * k, fz = (gz - iz) * k, a = Math.min(k - 1, Math.floor(fx)), b = Math.min(k - 1, Math.floor(fz)), u = fx - a, v = fz - b, o = p * m * m + a + b * m;
    return u + v <= 1 ? H[o] + (H[o + 1] - H[o]) * u + (H[o + m] - H[o]) * v : H[o + m + 1] + (H[o + m] - H[o + m + 1]) * (1 - u) + (H[o + 1] - H[o + m + 1]) * (1 - v);
  };
  // the fine cells' own places of a corner: up to four, one in each cell round it
  const places = (i, fn) => {
    const fx = i % w, fz = Math.floor(i / w);
    for (const ix of fx % k ? [Math.floor(fx / k)] : [fx / k - 1, fx / k]) for (const iz of fz % k ? [Math.floor(fz / k)] : [fz / k - 1, fz / k]) {
      if (ix < 0 || iz < 0 || ix >= nx || iz >= nz || patch[ix + nx * iz] < 0) continue;
      fn(patch[ix + nx * iz] * m * m + fx - ix * k + (fz - iz * k) * m);
    }
  };
  const grid = {
    count: w * (nz * k + 1), getX: i => xAt(i % w), getZ: i => zAt(Math.floor(i / w)),
    getY: i => { let y = null; places(i, o => { y = H[o]; }); return y == null ? coarse(xAt(i % w), zAt(Math.floor(i / w))) : y; },
    setY: (i, y) => places(i, o => { H[o] = y; }),
    each: fn => cells.forEach(([ix, iz]) => { for (let b = 0; b < m; b++) for (let a = 0; a < m; a++) fn(ix * k + a + (iz * k + b) * w); }),
  };
  // the corners by a cell left coarse on its plane again, whatever let them down (world.js settle): where the rink's level
  // ground at Medeu runs past the fine cells, a slit 21 m high stood open to the sky (2026-12-28)
  const meets = i => {
    const fx = i % w, fz = Math.floor(i / w); if (fx % k && fz % k) return false;
    let fine = 0; places(i, () => { fine++; });
    return fine < (fx % k ? 1 : 2) * (fz % k ? 1 : 2);
  };
  const meet = () => grid.each(i => { if (meets(i)) grid.setY(i, coarse(xAt(i % w), zAt(Math.floor(i / w)))); });
  const has = (x, z) => x > x0 && x < x1 && z > z0 && z < z1 && patch[Math.floor((x - x0) / cw) + nx * Math.floor((z - z0) / ch)] >= 0;
  return { grid, meet, meets, has, ground, cells, patch, H, near, along, k, m, nx: nx * k, nz: nz * k, xAt, zAt, step: Math.min(cw, ch) / k };
}
// the fine cells as drawn, over the land's own mesh, whose cells under them are left out of it; colour: (x, z, h, n, steep,
// out) => the land's colour there, steep its slope (js/land.js landColour). In meshes of NEAR_PIECE cells one after another
// along the road, each drawn only when in view: a route of 87 km had 860,000 triangles of it drawn wherever a rider looked
const NEAR_PIECE = 60;
function fineMesh(T, fine, land, colour, material) {
  const { cells, H, near, along, m, k, patch, xAt, zAt, ground, step } = fine, count = H.length, P = new Float32Array(count * 3), N = new Float32Array(count * 3), C = new Float32Array(count * 3);
  const c = new THREE.Color(), snowed = T.route.land && T.route.land.snow && new Float32Array(count * 2), laid = [0, 0];
  cells.forEach(([ix, iz], p) => {
    for (let b = 0; b < m; b++) for (let a = 0; a < m; a++) {
      const o = p * m * m + a + b * m, x = xAt(ix * k + a), z = zAt(iz * k + b), dx = (ground(x - step, z) - ground(x + step, z)) / 2 / step, dz = (ground(x, z - step) - ground(x, z + step)) / 2 / step, l = Math.hypot(dx, 1, dz);
      P[o * 3] = x; P[o * 3 + 1] = H[o]; P[o * 3 + 2] = z; N[o * 3] = dx / l; N[o * 3 + 1] = 1 / l; N[o * 3 + 2] = dz / l;
      colour(x, z, H[o], { d: near[o], s: along[o] }, Math.hypot(dx, dz), c, laid);
      if (snowed) snowed.set(laid, o * 2);
      C[o * 3] = c.r; C[o * 3 + 1] = c.g; C[o * 3 + 2] = c.b;
    }
  });
  const whole = land.geometry.index.array; // PlaneGeometry's: six a cell, row by row
  land.geometry.setIndex(new THREE.BufferAttribute(whole.filter((_, i) => patch[Math.floor(i / 6)] < 0), 1));
  // the land as drawn -- its height, its colour, how far a place is past what lies beside the road -- for what the desktop
  // app lays on it (desktop/page/rocks.js drawnLand, grass.js)
  land.userData.ground = ground;
  land.userData.past = (x, z) => {
    const n = routeNearest(T, x, z), past = n.d - halfAt(T, n.s) - besideAt(T, x, z, n.s);
    // of two stretches side by side the nearest line may be the narrower one's: on the other's shoulder, not past it
    return T.half ? Math.min(past, pastLanes(T, x, z, j => besideAt(T, x, z, T.D[j]))) : past;
  };
  land.userData.colour = (x, z, out) => { const dx = (ground(x + step, z) - ground(x - step, z)) / 2 / step, dz = (ground(x, z + step) - ground(x, z - step)) / 2 / step; colour(x, z, ground(x, z), nearest(T, x, z), Math.hypot(dx, dz), out); return out; };
  const one = []; // a cell's own triangles
  for (let b = 0; b < k; b++) for (let a = 0; a < k; a++) { const o = a + b * m; one.push(o, o + m, o + 1, o + m, o + m + 1, o + 1); }
  const meshes = [];
  for (let from = 0; from < cells.length; from += NEAR_PIECE) {
    const n = Math.min(NEAR_PIECE, cells.length - from), g = new THREE.BufferGeometry(), I = new Uint32Array(n * one.length);
    for (let p = 0; p < n; p++) one.forEach((o, i) => { I[p * one.length + i] = p * m * m + o; });
    [['position', P], ['normal', N], ['color', C]].forEach(([name, all]) => g.setAttribute(name, new THREE.BufferAttribute(all.subarray(from * m * m * 3, (from + n) * m * m * 3), 3)));
    if (snowed) g.setAttribute('snowed', new THREE.BufferAttribute(snowed.subarray(from * m * m * 2, (from + n) * m * m * 2), 2));
    g.setIndex(new THREE.BufferAttribute(I, 1));
    const mesh = new THREE.Mesh(g, material); mesh.name = 'land near'; meshes.push(mesh);
  }
  return meshes;
}
// The ground of a route's woods and fields: under its woods a colour for each kind of its trees' rings ("woods" of its
// "land", js/maps.js), and rings of ground with a colour each ("fields") -- an orchard's, a vineyard's, a mown field's. A far
// wood is drawn as one tree to some hundreds of square metres: on a meadow's green it was a lawn with trees standing about.
// In cells PATCH_CELL_M across; none by the road, from PATCH_FROM_M off its middle on and whole at PATCH_WHOLE_M: there the
// stretch's own ground lies (landColour "by")
const PATCH_CELL_M = 20, PATCH_FROM_M = 9, PATCH_WHOLE_M = 30, PATCH_SHARE = .8, YARD = '#a59c8b';
function groundPatches(T, land) {
  const rings = Object.entries(land.woods || {}).flatMap(([kind, c]) => (T.route.trees[kind] || []).map(ring => [c, ring])).concat(land.fields || [], (T.route.groves || []).filter(v => v.ground).map(v => [v.ground, v.pts]));
  const names = [...new Set(rings.map(([c]) => c))], shades = [...names, YARD].map(c => new THREE.Color(c)), at = v => Math.floor(v / PATCH_CELL_M);
  const x0 = at(T.box.x0), z0 = at(T.box.z0), w = at(T.box.x1) - x0 + 1, h = at(T.box.z1) - z0 + 1, cells = new Uint8Array(w * h);
  rings.forEach(([c, places]) => {
    const n = names.indexOf(c) + 1, ring = places.map(p => proj(p[0], p[1], T.origin)), zs = ring.map(p => p.z);
    for (let row = Math.max(0, at(Math.min(...zs)) - z0); row <= Math.min(h - 1, at(Math.max(...zs)) - z0); row++) {
      const z = (row + z0 + .5) * PATCH_CELL_M, cuts = [];
      ring.forEach((a, i) => { const b = ring[(i + 1) % ring.length]; if ((a.z > z) !== (b.z > z)) cuts.push(a.x + (z - a.z) * (b.x - a.x) / (b.z - a.z)); });
      cuts.sort((a, b) => a - b);
      const cell = x => row * w + clamp(Math.round(x / PATCH_CELL_M) - x0, 0, w);
      for (let i = 0; i + 1 < cuts.length; i += 2) cells.fill(n, cell(cuts[i]), cell(cuts[i + 1]));
    }
  });
  // a village's house stands in a yard of trodden earth and concrete, not in a field's grass: the cells its corners are in
  (T.route.buildings || []).filter(b => b.kind === 'home').forEach(b => b.pts.forEach(q => {
    const p = proj(q[0], q[1], T.origin), i = at(p.x) - x0, j = at(p.z) - z0; if (i >= 0 && j >= 0 && i < w && j < h) cells[j * w + i] = shades.length;
  }));
  const laid = laidCells(cells, w, h, x0 * PATCH_CELL_M, z0 * PATCH_CELL_M, PATCH_CELL_M, PATCH_CELL_M, shades);
  return (x, z, d, out) => laid(x, z, PATCH_SHARE * smooth((d - PATCH_FROM_M) / (PATCH_WHOLE_M - PATCH_FROM_M)), out);
}
// Cells of ground, w by h of them, dx by dz metres each from (x0, z0) on, a shade's number in each, nought for none:
// (x, z, share, out) colours the ground there by how much of the four cells round it each shade holds
function laidCells(cells, w, h, x0, z0, dx, dz, shades) {
  const sum = new THREE.Color();
  return (x, z, share, out) => {
    const fx = (x - x0) / dx - .5, fz = (z - z0) / dz - .5, i = Math.floor(fx), j = Math.floor(fz);
    if (share <= 0 || i < 0 || j < 0 || i > w - 2 || j > h - 2) return;
    let all = 0; sum.setRGB(0, 0, 0);
    for (const [a, b] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
      const n = cells[(j + b) * w + i + a]; if (!n) continue;
      const part = share * (a ? fx - i : 1 - fx + i) * (b ? fz - j : 1 - fz + j), c = shades[n - 1];
      all += part; sum.r += c.r * part; sum.g += c.g * part; sum.b += c.b * part;
    }
    if (all) out.multiplyScalar(1 - all).add(sum);
  };
}
// What covers the land away from the road ("cover" of a route's "land", js/maps.js), read off the satellite's picture: by height
// alone a hill dark with scrub and pine to its skyline was as pale as the plain under it. None by the road, whose stretches have
// their own ground (landColour "by"), nor where the sea is
const COVER_FROM_M = 30, COVER_WHOLE_M = 150, COVER_SHARE = .85;
function landCover(T, { lat: [north, dla, rows], lon: [west, dlo, cols], c, runs }) {
  const a = proj(north, west, T.origin), b = proj(north + dla, west + dlo, T.origin), cells = new Uint8Array(rows * cols);
  runs.forEach((row, j) => { let at = j * cols; for (const [, n, kind] of row.matchAll(/(\d*)([.a-z])/g)) { const to = at + Number(n || 1); if (kind !== '.') cells.fill(kind.charCodeAt(0) - 96, at, to); at = to; } });
  const laid = laidCells(cells, cols, rows, a.x, a.z, b.x - a.x, b.z - a.z, c.map(v => new THREE.Color(v)));
  return (x, z, d, out) => laid(x, z, COVER_SHARE * smooth((d - COVER_FROM_M) / (COVER_WHOLE_M - COVER_FROM_M)), out);
}
// A route's land in its own colours ("land", js/maps.js): by height over the sea ("tones", the far relief's too), by the
// road the stretch's own ("by"), and bare rock where it is steep; null for a route without. One with no tones has colours
// of its own by its road alone, on the stretches of "by" that name them (own.on), and its map's elsewhere: a street
// another route of the map rides too, looking there as it does on that one
const SNOW_SOON = 1.7; // whole on a gentle slope before its whole height, so many times sooner; by the road at it
const SNOW_LIES = .3; // on a slope no steeper than this, a metre up to a metre along, snow lies whole; steeper, ribs of rock stand through it
const SPOTS_M = 500;
function landColour(T, land) {
  if (!land) return null;
  const col = c => new THREE.Color(c), tones = land.tones && land.tones.map(([h, c]) => [h, col(c)]);
  // a stretch with no colours takes its neighbour's, on is nought there
  const named = land.by.filter(b => b[1]), at0 = m => named.reduce((a, b) => (Math.abs(b[0] - m) < Math.abs(a[0] - m) ? b : a));
  const by = land.by.map(b => { const [, ground, rock, side] = b[1] ? b : at0(b[0]); return { m: b[0], on: new THREE.Vector3(b[1] ? 1 : 0), ground: col(ground), rock: col(rock), side: col(side) }; });
  // between two entries of a list at v, each from its own value on: fade metres either side of where one gives way
  const mix = (list, v, key, get, fade, out) => {
    let i = 0; while (i + 1 < list.length && key(list[i + 1]) <= v) i++;
    out.copy(get(list[i]));
    if (fade) { // stretches: half way over at the border, whole fade metres from it
      const next = list[i + 1], last = list[i - 1];
      if (next && key(next) - v < fade) out.lerp(get(next), .5 * smooth(1 - (key(next) - v) / fade));
      else if (last && v - key(list[i]) < fade) out.lerp(get(last), .5 * smooth(1 - (v - key(list[i])) / fade));
    } else if (list[i + 1]) out.lerp(get(list[i + 1]), clamp((v - key(list[i])) / (key(list[i + 1]) - key(list[i])), 0, 1));
    return out;
  };
  const near = new THREE.Color(), rock = new THREE.Color(), FADE = 250, patches = (land.woods || land.fields) && groundPatches(T, land), cover = land.cover && landCover(T, land.cover);
  const part = new THREE.Vector3(), share = s => mix(by, s, b => b.m, b => b.on, FADE, part).x;
  // "snow": over the stone in patches from its first height on, whole from its second, but none where it is too steep for
  // it: a range's ribs stand dark through it up to the tops. By the road itself -- by: 1 there, nought away from it -- from
  // its fourth, and more slowly up to whole, where it lies as anywhere: on the way to the Cosmostation it lay white on the road's
  // verges 250 m lower than the maintainer's films have it (2026-12-28). Gives the share of the snow laid
  const snow = land.snow && { from: land.snow[0], whole: land.snow[1], c: col(land.snow[2]), road: land.snow[3] ?? land.snow[0] };
  const snowy = snow ? (x, z, h, steep, out, by = 0) => {
    const from = snow.from + (snow.road - snow.from) * by, k = clamp((h - from) / (snow.whole - from), 0, 1), ribs = 1 - Math.abs(2 * fbm(x * .006, z * .006, 4) - 1);
    const lies = k && clamp(k * (SNOW_SOON - (SNOW_SOON - 1) * by * (1 - k * k)) - clamp((steep - SNOW_LIES) / .5, 0, 1) * (.45 + ribs * 1.35), 0, 1);
    out.lerp(snow.c, lies); return lies;
  } : () => 0;
  return {
    on: tones ? () => 1 : share,
    tone: tones ? (h, out) => mix(tones, h, t => t[0], t => t[1], 0, out) : null,
    snowy,
    side: (s, plain) => { const c = mix(by, s, b => b.m, b => b.side, FADE, new THREE.Color()); return tones ? c : new THREE.Color(plain).lerp(c, share(s)); },
    // laid: where given, how near the road the place is, 1 by it, and the share of the snow on it: a corner's "snowed", by
    // which the desktop app lays its own there (desktop/page/soil.js)
    at: (x, z, h, n, steep, out, laid) => {
      const spots = fbm(x * .02, z * .02, 3) - .44, fields = fbm(x * .0021 + 7, z * .0021, 2) - .38; // both about nought
      if (!tones) { // over its map's colour, in out
        const own = share(n.s) * (1 - smooth((n.d - 90) / 420)); if (own <= 0) return;
        mix(by, n.s, b => b.m, b => b.ground, FADE, near).multiplyScalar(1 + spots * .42 + fields * .2);
        out.lerp(near.lerp(mix(by, n.s, b => b.m, b => b.rock, FADE, rock).multiplyScalar(1 + spots * .7), clamp((steep - .85 + spots * .6) / .4, 0, 1)), own);
        return;
      }
      mix(tones, h + fields * 260, t => t[0], t => t[1], 0, out);
      const road = 1 - smooth((n.d - 90) / 420);
      if (road > 0) out.lerp(mix(by, n.s, b => b.m, b => b.ground, FADE, near), road);
      if (cover) cover(x, z, n.d, out);
      if (patches) patches(x, z, n.d, out);
      // a plain's spots far off, a cell each, are seen edge on, a pixel each: they drew a dashed line along the steppe's horizon
      const far = smooth((n.d - SPOTS_M) / SPOTS_M) * (1 - clamp(steep / .12, 0, 1));
      out.multiplyScalar(1 + spots * .42 * (1 - far) + fields * .2);
      const bare = clamp((steep - .85 + spots * .6) / .4, 0, 1); // steeper than a bank or a grassed slope
      if (bare > 0) out.lerp(mix(by, n.s, b => b.m, b => b.rock, FADE, rock).multiplyScalar(1 + spots * .7), bare);
      const lies = snowy(x, z, h, steep, out, road);
      if (laid) { laid[0] = road; laid[1] = lies; }
    },
  };
}
// The sea ("sea", js/maps.js): its surface at nought, which the ground goes under where the coast is
// (scripts/virtual_ride/relief.py) -- inside the scenery's box on the land's own cells that dip under it, lighter where it
// is shallow, and past the box out to SEA_REACH_M, falling with the Earth's curve as the far relief does --, and the surf
// along the line where the ground comes out of it. None in the hollows: outlines, [x, z] each, of what holds the water off
// where it comes through the surface (fairy/sea.js seaHollows)
const SEA_REACH_M = 100000, SEA_DEEP_M = 7, SURF_M = 3;
function addSea(grp, T, sea, pos, nx, nz, fine, ground, hollows = []) {
  const { x0, z0, x1, z1 } = T.box, cw = (x1 - x0) / nx, ch = (z1 - z0) / nz, w = nx + 1, c = new THREE.Color();
  const deep = new THREE.Color(sea.deep), shallow = new THREE.Color(sea.shallow);
  const cellLow = (ix, iz) => {
    const p = fine ? fine.patch[ix + nx * iz] : -1; let low = Infinity;
    if (p < 0) for (const i of [ix + iz * w, ix + 1 + iz * w, ix + (iz + 1) * w, ix + 1 + (iz + 1) * w]) low = Math.min(low, pos.getY(i));
    else for (let o = p * fine.m * fine.m; o < (p + 1) * fine.m * fine.m; o++) low = Math.min(low, fine.H[o]);
    return low;
  };
  const mesh = (P, I, C, name, part) => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); if (C) g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    g.setIndex(I); g.computeVertexNormals();
    const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial(C ? { vertexColors: true } : { color: sea.deep })); m.name = name; Object.assign(m.userData, { deep: deep.getHex(), sea: part }); grp.add(m); // the app's water (desktop/page/water.js)
    return m;
  };
  // inside the box: a corner's colour by how deep the bed lies under it
  const P = [], C = [], I = [], at = new Map();
  const lay = (x, z) => { c.copy(shallow).lerp(deep, smooth(-ground(x, z) / SEA_DEEP_M)); P.push(x, 0, z); C.push(c.r, c.g, c.b); return P.length / 3 - 1; };
  const corner = (ix, iz) => { const k = ix + iz * w; if (!at.has(k)) at.set(k, lay(x0 + ix * cw, z0 + iz * ch)); return at.get(k); };
  // the block of cells round a hollow, half a cell clear of it at least, is one sheet with a hole in it, every corner of
  // theirs in it: no seam opens in the water. The cutter leaves out a corner that lies in one line with its neighbours: to it
  // the block's sides bow in by a hand, and no corner within stands quite in its place. A sliver that comes
  // out turned over where its corners really stand is turned back, face up
  // shortcut: one hollow to a block; two within a cell or two of each other need one block round both
  const holed = new Set();
  hollows.forEach(ring => {
    const span = (k, o, d) => { const v = ring.map(p => (p[k] - o) / d); return [Math.floor(Math.min(...v) - .5), Math.ceil(Math.max(...v) + .5)]; };
    const [a, b] = span(0, x0, cw), [d, e] = span(1, z0, ch), rim = [], inner = [], bow = (i, lo, hi) => .1 * (i - lo) * (hi - i) / (hi - lo);
    for (let ix = a; ix < b; ix++) rim.push([ix, d, 0, bow(ix, a, b)]);
    for (let iz = d; iz < e; iz++) rim.push([b, iz, -bow(iz, d, e), 0]);
    for (let ix = b; ix > a; ix--) rim.push([ix, e, 0, -bow(ix, a, b)]);
    for (let iz = e; iz > d; iz--) rim.push([a, iz, bow(iz, d, e), 0]);
    for (let iz = d; iz < e; iz++) for (let ix = a; ix < b; ix++) {
      holed.add(ix + nx * iz); const x = x0 + ix * cw, z = z0 + iz * ch;
      if (ix > a && iz > d && !insideRing(ring, x, z) && ringGap(ring, x, z) > 1) inner.push([ix, iz, .1 * hash2(ix, iz), .1 * hash2(iz, ix)]);
    }
    const up = (a, b, c) => (P[3 * b + 2] - P[3 * a + 2]) * (P[3 * c] - P[3 * a]) > (P[3 * b] - P[3 * a]) * (P[3 * c + 2] - P[3 * a + 2]);
    const ids = [...rim.map(([ix, iz]) => corner(ix, iz)), ...ring.map(q => lay(...q)), ...inner.map(([ix, iz]) => corner(ix, iz))], flat = ([ix, iz, dx, dz]) => new THREE.Vector2(x0 + ix * cw + dx, z0 + iz * ch + dz);
    THREE.ShapeUtils.triangulateShape(rim.map(flat), [ring.map(q => new THREE.Vector2(...q)), ...inner.map(q => [flat(q)])]).map(t => t.map(i => ids[i])).forEach(([i, j, k]) => I.push(i, ...(up(i, k, j) ? [k, j] : [j, k])));
  });
  for (let iz = 0; iz < nz; iz++) for (let ix = 0; ix < nx; ix++) {
    if (holed.has(ix + nx * iz) || cellLow(ix, iz) > 0) continue;
    const a = corner(ix, iz), b = corner(ix + 1, iz), d = corner(ix, iz + 1), e = corner(ix + 1, iz + 1);
    I.push(a, d, b, d, e, b);
  }
  if (!I.length) return;
  mesh(P, I, C, 'water', 'near');
  // past the box: rings of quads round it, each further than the last, on the curve
  const outer = [0, 300, 1000, 2500, 5000, 9000, 15000, 23000, 33000, 45000, 60000, 80000, SEA_REACH_M], Q = [], J = [], side = 24;
  outer.forEach(r => {
    const X0 = x0 - r, X1 = x1 + r, Z0 = z0 - r, Z1 = z1 + r;
    for (let k = 0; k < 4 * side; k++) {
      const f = k % side / side, s = Math.floor(k / side), x = s === 0 ? X0 + (X1 - X0) * f : s === 1 ? X1 : s === 2 ? X1 - (X1 - X0) * f : X0, z = s === 0 ? Z0 : s === 1 ? Z0 + (Z1 - Z0) * f : s === 2 ? Z1 : Z1 - (Z1 - Z0) * f;
      Q.push(x, -curveDrop(T, x, z), z);
    }
  });
  for (let r = 0; r + 1 < outer.length; r++) for (let k = 0; k < 4 * side; k++) {
    const a = r * 4 * side + k, b = r * 4 * side + (k + 1) % (4 * side), d = a + 4 * side, e = b + 4 * side;
    J.push(a, b, d, b, e, d);
  }
  farHaze(mesh(Q, J, null, 'water', 'far').material);
  // the surf: where the land's own triangles cross nought, a band SURF_M wide on the water's side, its way there the
  // ground's at each end, so two triangles' bands meet
  const S = [], K = [], grey = [], down = (x, z) => { const e = 2, gx = ground(x + e, z) - ground(x - e, z), gz = ground(x, z + e) - ground(x, z - e), l = Math.hypot(gx, gz) || 1; return [-gx / l, -gz / l]; };
  const cross = (a, b, d) => {
    const cut = [[a, b], [b, d], [d, a]].filter(([p, q]) => (p[1] > 0) !== (q[1] > 0)).map(([p, q]) => { const f = p[1] / (p[1] - q[1]); return [p[0] + (q[0] - p[0]) * f, p[2] + (q[2] - p[2]) * f]; });
    if (cut.length !== 2) return;
    const n = S.length / 3, band = cut.flatMap(([x, z]) => { const [ux, uz] = down(x, z), wide = SURF_M * (.55 + .9 * vnoise(x * .05, z * .05)); return [[x - ux * .4, z - uz * .4], [x + ux * wide, z + uz * wide]]; });
    if (hollows.some(ring => band.some(q => insideRing(ring, ...q)))) return;
    band.forEach(([x, z]) => S.push(x, .05, z)); cut.forEach(([x, z]) => { const lit = .86 + .14 * vnoise(x * .4, z * .4); grey.push(lit, lit, lit, lit, lit, lit); });
    K.push(n, n + 1, n + 2, n + 1, n + 3, n + 2);
  };
  const tris = (a, b, d, e) => { cross(a, b, d); cross(d, b, e); }; // b, d: the split between the cell's two triangles
  for (let iz = 0; iz < nz; iz++) for (let ix = 0; ix < nx; ix++) {
    if (cellLow(ix, iz) > 0) continue;
    const p = fine ? fine.patch[ix + nx * iz] : -1;
    if (p < 0) { const v = (a, b) => { const i = ix + a + (iz + b) * w; return [pos.getX(i), pos.getY(i), pos.getZ(i)]; }; tris(v(0, 0), v(1, 0), v(0, 1), v(1, 1)); continue; }
    const { k, m, H, xAt, zAt } = fine, v = (a, b) => [xAt(ix * k + a), H[p * m * m + a + b * m], zAt(iz * k + b)];
    for (let b = 0; b < k; b++) for (let a = 0; a < k; a++) tris(v(a, b), v(a + 1, b), v(a, b + 1), v(a + 1, b + 1));
  }
  if (K.length) { const surf = mesh(S, K, grey, 'surf'); surf.material.side = THREE.DoubleSide; }
}
