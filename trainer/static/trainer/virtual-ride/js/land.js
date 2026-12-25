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
const MEET_M = [90, 320], BENCH_UNDER_M = .25, CUT_SLOPE = 2.4;
const benchEdge = route => route.width / 2 + 2.5 + route.fine;
const smooth = k => { const c = clamp(k, 0, 1); return c * c * (3 - 2 * c); };
// how far the road runs over its relief at each of the track's coarse points, evened out over five of them
function roadOverRelief(T) {
  const C = T.C, n = C.x.length, off = Float32Array.from(C.x, (x, i) => { const h = reliefAt(T, x, C.z[i]); return h == null ? 0 : C.y[i] - h; });
  return Float32Array.from(off, (_, i) => { let s = 0; for (let k = -2; k <= 2; k++) s += off[(i + k + n) % n]; return s / 5; });
}
// the ground at (x, z) of a route with "fine": n the road's nearest point, under its level there (the road's own, or a cutting's)
function cutLand(T, x, z, n, under) {
  const real = reliefAt(T, x, z), e = n.d - benchEdge(T.route), level = under + 1.2 - BENCH_UNDER_M;
  if (e <= 0 || real == null) return level;
  let to = real;
  if (n.d < MEET_M[1]) {
    if (!T.overRelief) T.overRelief = roadOverRelief(T);
    // by the road's points round the place, the nearer the more: by the nearest alone, the land stepped half way between
    // a serpentine's two stretches
    let sum = 0, all = 0;
    coarseWithin(T, x, z, MEET_M[1], (i, d) => { const w = (1 - d / MEET_M[1]) ** 2 / (d * d + 400); sum += w * T.overRelief[i]; all += w; });
    if (all) to += sum / all * (1 - smooth((n.d - MEET_M[0]) / (MEET_M[1] - MEET_M[0])));
  }
  return clamp(to, level - e / FILL_SLOPE, level + e * CUT_SLOPE);
}
// The fine cells over the land's grid (pos, nx by nz cells): its ground, and itself as a grid of nx * k by nz * k cells --
// getX, getY, getZ, setY and each, as sinkUnderRoad and the others take the land's own --, a corner in no fine cell read
// off the coarse plane and never moved. shape: (x, z, n) => the terrain's height, n the road's nearest point
function fineGrid(T, pos, x0, z0, x1, z1, nx, nz, shape) {
  const cw = (x1 - x0) / nx, ch = (z1 - z0) / nz, k = Math.max(2, Math.round(Math.max(cw, ch) / T.route.fine)), m = k + 1, w = nx * k + 1;
  const patch = new Int32Array(nx * nz).fill(-1), cells = [];
  for (let i = 0; i < T.N; i += 4) {
    const x = T.X[i] - x0, z = T.Z[i] - z0, R = FINE_REACH_M + 10; // the road's points 16 m apart
    for (let ix = Math.max(0, Math.floor((x - R) / cw)); ix <= Math.min(nx - 1, Math.floor((x + R) / cw)); ix++)
      for (let iz = Math.max(0, Math.floor((z - R) / ch)); iz <= Math.min(nz - 1, Math.floor((z + R) / ch)); iz++) {
        if (patch[ix + nx * iz] >= 0 || Math.hypot(Math.max(ix * cw - x, 0, x - (ix + 1) * cw), Math.max(iz * ch - z, 0, z - (iz + 1) * ch)) > R) continue;
        patch[ix + nx * iz] = cells.length; cells.push([ix, iz]);
      }
  }
  const coarse = groundOf(pos, x0, z0, x1, z1, nx, nz), H = new Float32Array(cells.length * m * m);
  const xAt = fx => x0 + fx * cw / k, zAt = fz => z0 + fz * ch / k;
  const near = new Float32Array(H.length); // how far each corner is from the road
  cells.forEach(([ix, iz], p) => {
    for (let b = 0; b < m; b++) for (let a = 0; a < m; a++) {
      const x = xAt(ix * k + a), z = zAt(iz * k + b), n = nearest(T, x, z), plane = coarse(x, z), o = p * m * m + a + b * m;
      near[o] = n.d;
      const by = 1 - smooth((n.d - FINE_FULL_M) / (FINE_REACH_M - FINE_FULL_M));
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
  return { grid, ground, cells, patch, H, near, k, m, nx: nx * k, nz: nz * k, xAt, zAt, step: Math.min(cw, ch) / k };
}
// the fine cells as drawn, over the land's own mesh, whose cells under them are left out of it; colour: (x, z, h, n, steep,
// out) => the land's colour there, steep its slope (js/land.js landColour)
function fineMesh(T, fine, land, colour, material) {
  const { cells, H, m, k, patch, xAt, zAt, ground, step } = fine, count = H.length, P = new Float32Array(count * 3), N = new Float32Array(count * 3), C = new Float32Array(count * 3);
  const I = new Uint32Array(cells.length * k * k * 6), c = new THREE.Color();
  let q = 0;
  cells.forEach(([ix, iz], p) => {
    for (let b = 0; b < m; b++) for (let a = 0; a < m; a++) {
      const o = p * m * m + a + b * m, x = xAt(ix * k + a), z = zAt(iz * k + b), dx = (ground(x - step, z) - ground(x + step, z)) / 2 / step, dz = (ground(x, z - step) - ground(x, z + step)) / 2 / step, l = Math.hypot(dx, 1, dz);
      P[o * 3] = x; P[o * 3 + 1] = H[o]; P[o * 3 + 2] = z; N[o * 3] = dx / l; N[o * 3 + 1] = 1 / l; N[o * 3 + 2] = dz / l;
      colour(x, z, H[o], nearest(T, x, z), Math.hypot(dx, dz), c);
      C[o * 3] = c.r; C[o * 3 + 1] = c.g; C[o * 3 + 2] = c.b;
      if (a < k && b < k) { I[q++] = o; I[q++] = o + m; I[q++] = o + 1; I[q++] = o + m; I[q++] = o + m + 1; I[q++] = o + 1; }
    }
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3));
  g.setIndex(new THREE.BufferAttribute(I, 1));
  const whole = land.geometry.index.array; // PlaneGeometry's: six a cell, row by row
  land.geometry.setIndex(new THREE.BufferAttribute(whole.filter((_, i) => patch[Math.floor(i / 6)] < 0), 1));
  land.userData.ground = ground; // the land as drawn, for what the desktop app lays on it (desktop/page/rocks.js drawnLand)
  const mesh = new THREE.Mesh(g, material); mesh.name = 'land near';
  return mesh;
}
// A route's land in its own colours ("land", js/maps.js): by height over the sea ("tones", the far relief's too), by the
// road the stretch's own ("by"), and bare rock where it is steep; null for a route without
function landColour(T, land) {
  if (!land) return null;
  const col = c => new THREE.Color(c), tones = land.tones.map(([h, c]) => [h, col(c)]);
  const by = land.by.map(([m, ground, rock, side]) => ({ m, ground: col(ground), rock: col(rock), side: col(side) }));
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
  const near = new THREE.Color(), rock = new THREE.Color(), FADE = 250, bench = T.route.fine ? benchEdge(T.route) : 0;
  return {
    tone: (h, out) => mix(tones, h, t => t[0], t => t[1], 0, out),
    side: s => mix(by, s, b => b.m, b => b.side, FADE, new THREE.Color()),
    bank: s => mix(by, s, b => b.m, b => b.ground, FADE, new THREE.Color()).lerp(mix(by, s, b => b.m, b => b.side, FADE, near), .4),
    at: (x, z, h, n, steep, out) => {
      const spots = fbm(x * .02, z * .02, 3) - .44, fields = fbm(x * .0021 + 7, z * .0021, 2) - .38; // both about nought
      mix(tones, h + fields * 260, t => t[0], t => t[1], 0, out);
      const road = 1 - smooth((n.d - 90) / 420);
      if (road > 0) out.lerp(mix(by, n.s, b => b.m, b => b.ground, FADE, near), road);
      out.multiplyScalar(1 + spots * .42 + fields * .2);
      const bare = clamp((steep - .85 + spots * .6) / .4, 0, 1); // steeper than a bank or a grassed slope
      if (bare > 0) out.lerp(mix(by, n.s, b => b.m, b => b.rock, FADE, rock).multiplyScalar(1 + spots * .7), bare);
      else if (n.d < bench) out.lerp(mix(by, n.s, b => b.m, b => b.side, FADE, near), smooth((bench - n.d) / 4)); // the shoulder's gravel goes on over the bench
    },
  };
}
