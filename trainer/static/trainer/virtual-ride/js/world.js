'use strict';
/* ---------------- Мир: рельеф, дорога, здания, деревья, горы, старт и финиш ---------------- */
let scenery = null; // the 3D world drawn along the course being ridden
function disposeWorld() {
  if (!scenery) return;
  seaDry(); // the fog and the light lent to a sea's floor (fairy/sea.js)
  scene.remove(scenery);
  scenery.traverse(o => { if (o.geometry) o.geometry.dispose(); [].concat(o.material || []).forEach(m => { if (m === buildingMat || m === treeMat || m === osmMat) return; if (m.map) m.map.dispose(); m.dispose(); }); });
  scenery = null; world = null;
}
// A grid of heights (js/maps.js) at a latitude and longitude, or null outside it
function gridAt(g, lat, lon, H = g.h) {
  const [la0, dla, nr] = g.lat, [lo0, dlo, nc] = g.lon, fi = (lat - la0) / dla, fj = (lon - lo0) / dlo;
  if (fi < 0 || fj < 0 || fi > nr - 1 || fj > nc - 1) return null;
  const i = Math.min(nr - 2, Math.floor(fi)), j = Math.min(nc - 2, Math.floor(fj)), u = fi - i, v = fj - j;
  const h = H[i * nc + j] * (1 - u) * (1 - v) + H[(i + 1) * nc + j] * u * (1 - v) + H[i * nc + j + 1] * (1 - u) * v + H[(i + 1) * nc + j + 1] * u * v;
  return Number.isNaN(h) ? null : h; // a grid along a road alone (alongRoad) has none there
}
// A relief's surface as it is drawn, on the two triangles a cell is -- split from its next column's corner to its next
// row's, as addRelief lays them --, or null outside it
function drawnAt(g, lat, lon) {
  const [la0, dla, nr] = g.lat, [lo0, dlo, nc] = g.lon, fi = (lat - la0) / dla, fj = (lon - lo0) / dlo;
  if (fi < 0 || fj < 0 || fi > nr - 1 || fj > nc - 1) return null;
  const i = Math.min(nr - 2, Math.floor(fi)), j = Math.min(nc - 2, Math.floor(fj)), u = fi - i, v = fj - j, at = (a, b) => g.h[(i + a) * nc + j + b];
  return u + v <= 1 ? at(0, 0) + (at(1, 0) - at(0, 0)) * u + (at(0, 1) - at(0, 0)) * v : at(1, 1) + (at(0, 1) - at(1, 1)) * (1 - u) + (at(1, 0) - at(1, 1)) * (1 - v);
}
// The grids a route's ground is read off (js/maps.js): `far`, those drawn past the scenery -- its own relief, then its
// map's round it --, and `all`, their details before them, a city's ground `evened` of its roofs before its map's coarser
// details, which hold them for the ground: a hill 15 m high at the corner of Abay and Dostyk. Its own relief comes to its
// map's drawn surface over its outer RELIEF_MEET cells, so the two meet there
const RELIEF_MEET = 8, DETAIL_FADE = 3;
function gridsOf(route) {
  if (route.grids) return route.grids;
  const own = route.relief, rel = mapOf(route).relief, far = [own, rel].filter(Boolean);
  far.forEach(g => (g.detail || []).forEach(alongRoad));
  if (own && rel) {
    const [la, dla, nr] = own.lat, [lo, dlo, nc] = own.lon;
    own.h = own.h.map((h, k) => {
      const i = Math.floor(k / nc), j = k % nc, e = Math.min(i, j, nr - 1 - i, nc - 1 - j) / RELIEF_MEET, out = e < 1 ? drawnAt(rel, la + i * dla, lo + j * dlo) : null;
      return out == null ? h : out + (h - out) * e * e * (3 - 2 * e);
    });
  }
  const details = far.flatMap(g => g.detail || []), coarser = d => own && own.evened && rel && (rel.detail || []).includes(d) && Math.abs(d.lat[1]) > Math.abs(own.lat[1]);
  return route.grids = { far, all: [...details.filter(d => !coarser(d)), ...far.slice(0, -1), ...details.filter(coarser), ...far.slice(-1)] };
}
// A detail grid along a road alone ("spans": [[row, column, height, each next one less the last], ...]) unrolled: its
// heights, NaN where it has none, and how many cells in from there each lies, up to DETAIL_FADE (`in`)
function alongRoad(g) {
  if (!g.spans) return;
  const nr = g.lat[2], nc = g.lon[2], h = g.h = new Float32Array(nr * nc).fill(NaN), w = g.in = new Float32Array(nr * nc);
  for (const [i, j, ...steps] of g.spans) { let v = 0; steps.forEach((d, k) => { h[i * nc + j + k] = v += d; }); }
  g.spans = null;
  const of = (i, j) => i < 0 || j < 0 || i >= nr || j >= nc ? -1 : w[i * nc + j];
  for (const by of [-1, 1]) for (let a = 0; a < nr * nc; a++) { // there, then back
    const k = by < 0 ? a : nr * nc - 1 - a, i = Math.floor(k / nc), j = k % nc;
    const next = Number.isNaN(h[k]) ? -1 : Math.min(of(i + by, j - 1), of(i + by, j), of(i + by, j + 1), of(i, j + by)) + 1;
    w[k] = by < 0 ? next : Math.min(w[k], next, DETAIL_FADE);
  }
}
// The ground at (x, z) on the route's metres as its grids have it, or null outside them: a detail grid where one covers
// the place, else the relief's own (js/maps.js); over a detail grid's outer DETAIL_FADE cells it gives way to the grid
// under it, where it ended in a step (Medeu's in four city sceneries, up to 34 m)
function reliefAt(T, x, z) {
  const grids = gridsOf(T.route).all;
  if (!grids.length) return null;
  const { lat, lon } = unproj(x, z, T.origin);
  const at = k => {
    if (k >= grids.length) return null;
    const g = grids[k], h = gridAt(g, lat, lon);
    if (h == null) return at(k + 1);
    if (k === grids.length - 1) return h;
    const fi = (lat - g.lat[0]) / g.lat[1], fj = (lon - g.lon[0]) / g.lon[1];
    const inside = (g.in ? gridAt(g, lat, lon, g.in) : Math.min(fi, fj, g.lat[2] - 1 - fi, g.lon[2] - 1 - fj)) / DETAIL_FADE;
    if (inside >= 1) return h;
    const under = at(k + 1);
    return under == null ? h : under + (h - under) * inside;
  };
  return at(0);
}
// The far relief's own surface at (x, z), lowered by the Earth's curve: no detail of it, the scenery's alone
function farReliefAt(T, x, z) {
  const { lat, lon } = unproj(x, z, T.origin);
  for (const g of gridsOf(T.route).far) { const h = drawnAt(g, lat, lon); if (h != null) return h - curveDrop(T, x, z); }
  return null;
}
// How far the Earth's curve lowers the far land at (x, z): from the route's origin; with a relief of its own, laid as near
// its scenery as the scenery is wide, from the scenery's box (T.box) on -- 20 km off the origin a coast stood 27 m under its sea
function curveDrop(T, x, z) {
  const b = T.route.relief && T.box, d2 = b ? Math.max(b.x0 - x, 0, x - b.x1) ** 2 + Math.max(b.z0 - z, 0, z - b.z1) ** 2 : x * x + z * z;
  return d2 / (2 * EARTH_R) * REFRACTION;
}
// A route's land: under the road a little below it, and away from it, over 80 to 580 m, the ground SRTM has there --
// the hills and slopes round a city's or the steppe's roads; a gorge's walls rise from 6 to 66 m off its road, its
// road in SRTM's valley (Medeu's within metres of it); a gorge on a map without a relief has walls drawn for it
const RELIEF_FROM = 80, RELIEF_OVER = 500, GORGE_FROM = 6, GORGE_OVER = 60;
// a gorge's land snowy from SNOW_FROM_M, white from SNOW_WHOLE_M: the Cosmostation's top white, as the maintainer likes it
const SNOW_FROM_M = 3000, SNOW_WHOLE_M = 3200;
// and stone with no grass from ROCK_WHOLE_M, the grass thinning out from ROCK_FROM_M: past the border guards' post on
// the way to the Cosmostation, as the maintainer remembers it
const ROCK_FROM_M = 2600, ROCK_WHOLE_M = 2800;
function terrainH(T, x, z, near) {
  const n = near || nearest(T, x, z), h = routeLand(T, x, z, n);
  return T.onwardLines && T.onwardLines.length ? onwardLand(T, x, z, h, n) : h; // and by a road going on past a turn
}
function routeLand(T, x, z, n) {
  let h = n.y - 1.2 - (T.hump ? T.hump(n.s) : 0); // n: the route's nearest point; under a bridge's arch, the road's own level
  // round a tunnel and its ramps the land keeps the ground line up to their walls: the road goes down into a cutting,
  // the ground does not; inside the walls the land is left out (landMaterial)
  const cut = T.route.tunnels ? cutGround(T, n.s) : null, cover = cut != null ? tunnelCover(T, n.s) : 0;
  if (cut != null) h = cut - 1.2 * (1 - cover);
  const low = T.route.flyovers ? flyGround(T, n.s) : null; // under a flyover the ground goes on as it was (js/surroundings.js)
  if (low != null) h = low - 1.2;
  if (T.route.scenery === 'racetrack') h = trackLevel(T, x, z, n); // js/racetrack.js
  else if (T.route.fine) return cutLand(T, x, z, n, h, cover); // cut into its slope (js/land.js)
  if (T.route.scenery !== 'gorge') {
    const far = n.d > T.route.width / 2 + RELIEF_FROM ? reliefAt(T, x, z) : null;
    if (far != null) { const k = clamp((n.d - T.route.width / 2 - RELIEF_FROM) / RELIEF_OVER, 0, 1); h += (far - 1.2 - h) * k * k * (3 - 2 * k); }
  }
  if (T.route.scenery === 'gorge') {
    const real = reliefAt(T, x, z);
    if (real != null) { const k = clamp((n.d - T.route.width / 2 - GORGE_FROM) / GORGE_OVER, 0, 1); h += (real - 1.2 - h) * k * k * (3 - 2 * k); }
    else if (n.d > 45) { const k = n.d - 45, f = clamp((n.s - 1200) / 3000, .12, 1); h += f * (k * .46 + fbm(x * .004, z * .004) * Math.min(1, k / 120) * 70); }
  } else if (n.d > 70) { h += (fbm(x * .003, z * .003) - .5) * 5 * Math.min(1, (n.d - 70) / 250); }
  return T.route.hills ? fairyLand(T, x, z, n, h) : h; // a kids' route's hills (js/fairy.js)
}
// The ground as drawn: the height of the terrain's grid at a point, each cell split along the diagonal three.js's
// PlaneGeometry splits it on, (ix, iz+1)-(ix+1, iz). terrainH is the shape the grid samples; between its vertices,
// tens of metres apart, the drawn ground is a plane and can sit metres above or below it.
function groundOf(pos, x0, z0, x1, z1, nx, nz) {
  const w = nx + 1, y = (ix, iz) => pos.getY(ix + w * iz);
  return (x, z) => {
    const fx = clamp((x - x0) / (x1 - x0) * nx, 0, nx - 1e-6), fz = clamp((z - z0) / (z1 - z0) * nz, 0, nz - 1e-6);
    const ix = Math.floor(fx), iz = Math.floor(fz), u = fx - ix, v = fz - iz;
    const a = y(ix, iz), b = y(ix, iz + 1), c = y(ix + 1, iz + 1), d = y(ix + 1, iz);
    return u + v <= 1 ? a + (d - a) * u + (b - a) * v : c + (b - c) * (1 - u) + (d - c) * (1 - v);
  };
}
// A ground's triangles (positions P, indexes I) all turned face up, whichever side of its road they were laid on: the
// app's shadows are set off along a face, and one turned down shaded itself in stripes (audit, 2026-12-24)
function faceUp(P, I) {
  for (let t = 0; t < I.length; t += 3) {
    const a = 3 * I[t], b = 3 * I[t + 1], c = 3 * I[t + 2];
    if ((P[b + 2] - P[a + 2]) * (P[c] - P[a]) < (P[b] - P[a]) * (P[c + 2] - P[a + 2])) [I[t + 1], I[t + 2]] = [I[t + 2], I[t + 1]];
  }
}
// The material of such a ground, seen from both sides and lit from above on either: where a bank or a river's band
// folds over itself inside a bend it stands steep, a road below it sees its other side, and that was black (review)
function litFromAbove(mat) {
  mat.onBeforeCompile = sh => { sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_begin>', '#include <normal_fragment_begin>\n  normal = normalize(vNormal);'); };
  return mat;
}
// The top of a mesh's triangles (positions P, indexes I) over a point: (x, z) => the highest of them there, or null. Each
// triangle is filed under the SURFACE_CELL_M cells its box covers, so a point looks at a few of them.
const SURFACE_CELL_M = 8;
function surfaceOf(P, I) {
  const cells = new Map(), key = (i, j) => i * 100003 + j, c = SURFACE_CELL_M;
  for (let t = 0; t < I.length; t += 3) {
    const xs = [0, 1, 2].map(k => P[3 * I[t + k]]), zs = [0, 1, 2].map(k => P[3 * I[t + k] + 2]);
    for (let i = Math.floor(Math.min(...xs) / c); i <= Math.floor(Math.max(...xs) / c); i++)
      for (let j = Math.floor(Math.min(...zs) / c); j <= Math.floor(Math.max(...zs) / c); j++) {
        const k = key(i, j); if (!cells.has(k)) cells.set(k, []); cells.get(k).push(t);
      }
  }
  return (x, z) => {
    let top = null;
    for (const t of cells.get(key(Math.floor(x / c), Math.floor(z / c))) || []) {
      const a = 3 * I[t], b = 3 * I[t + 1], e = 3 * I[t + 2], ax = P[a], az = P[a + 2], bx = P[b], bz = P[b + 2], ex = P[e], ez = P[e + 2];
      const d = (bz - ez) * (ax - ex) + (ex - bx) * (az - ez); if (Math.abs(d) < 1e-9) continue;
      const u = ((bz - ez) * (x - ex) + (ex - bx) * (z - ez)) / d, v = ((ez - az) * (x - ex) + (ax - ex) * (z - ez)) / d;
      if (u < -1e-6 || v < -1e-6 || u + v > 1 + 1e-6) continue;
      const y = u * P[a + 1] + v * P[b + 1] + (1 - u - v) * P[e + 1]; if (top == null || y > top) top = y;
    }
    return top;
  };
}
// The ground under the road and beside it, wide metres across, kept 10 cm below them: between the grid's vertices,
// tens of metres apart, the ground is a plane, and one leaning on a gorge's wall rose over the road (Medeu's, by up to
// 4 m). Where it does, its three vertices go down together as far as it rose; a tunnel's cutting is left as it is.
// the land under a road going on past a turn, and its shoulders, sunk as under the route's own (sinkUnderRoad)
// half a metre at a step from a to b, and b itself: on a road 7.5 m wide the steps ended half a metre short of its right side; a
// metre at a step, the land came up between them where the Cosmostation's 7 m road is 8 m wide (2027-01-02)
const across = (a, b) => [...Array.from({ length: Math.ceil(2 * (b - a)) }, (_, k) => a + k / 2), b];
function sinkUnderOnward(lines, pos, x0, z0, x1, z1, nx, nz, side) {
  const w = nx + 1, drawn = groundOf(pos, x0, z0, x1, z1, nx, nz);
  for (const l of lines) l.q.forEach((p, i) => {
    if (l.cut[i]) return; // down its own cutting, between its walls
    const a = l.q[Math.max(0, i - 1)], b = l.q[Math.min(l.q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, rx = -(b.z - a.z) / L, rz = (b.x - a.x) / L;
    for (const off of across(-l.r.w / 2 - side, l.r.w / 2 + side)) {
      const x = p.x + rx * off, z = p.z + rz * off, over = drawn(x, z) - (l.ys[i] - .1);
      if (over <= 0) continue;
      const fx = clamp((x - x0) / (x1 - x0) * nx, 0, nx - 1e-6), fz = clamp((z - z0) / (z1 - z0) * nz, 0, nz - 1e-6);
      const ix = Math.floor(fx), iz = Math.floor(fz), first = fx - ix + fz - iz <= 1;
      for (const [c, d] of first ? [[ix, iz], [ix, iz + 1], [ix + 1, iz]] : [[ix + 1, iz + 1], [ix, iz + 1], [ix + 1, iz]]) pos.setY(c + w * d, pos.getY(c + w * d) - over);
    }
  });
}
function sinkUnderRoad(T, pos, x0, z0, x1, z1, nx, nz, side) {
  const w = nx + 1, o = {}, drawn = groundOf(pos, x0, z0, x1, z1, nx, nz);
  for (let s = 0; s <= T.L; s += 2) {
    if (T.route.tunnels && cutGround(T, s) != null) continue;
    sampleAt(T, s, o);
    const half = Math.max(T.route.width / 2, halfAt(T, s)) + side, under = onSquare(T, o.x, o.z, half) ? .05 : .1; // a square's asphalt ends level with the road's
    for (const off of across(-half - otherOut(T, sampleOf(T, s)), half)) {
      const x = o.x + o.rx * off, z = o.z + o.rz * off, over = drawn(x, z) - (o.y - under);
      if (over <= 0) continue;
      const fx = clamp((x - x0) / (x1 - x0) * nx, 0, nx - 1e-6), fz = clamp((z - z0) / (z1 - z0) * nz, 0, nz - 1e-6);
      const ix = Math.floor(fx), iz = Math.floor(fz), first = fx - ix + fz - iz <= 1;
      for (const [a, b] of first ? [[ix, iz], [ix, iz + 1], [ix + 1, iz]] : [[ix + 1, iz + 1], [ix, iz + 1], [ix + 1, iz]]) pos.setY(a + w * b, pos.getY(a + w * b) - over);
    }
  }
}
// The ground under a sight that lies flat on it (PADS, js/landmarks.js): inside its ring and within its margin, no
// higher than its level -- a rink in a valley's bowl, where the land had covered its ice by up to 22 m.
// A pad with a shore (pad.slope, a lake's): the land on the slope through the water's level, pad.level, the ring's
// distance away on either side -- below it inside, down to pad.y, above it outside for a cell and a half of the land
// -- so the land's cells, tens of metres across, cut the water along the ring; laid level under it inside, they cut it
// at their own corners, and Big Almaty Lake's shore ran in squares (the maintainer, 2026-12-18)
function sinkUnderPad(pos, x0, z0, x1, z1, nx, nz, pad) {
  const shore = pad.slope ? 1.5 * Math.max((x1 - x0) / nx, (z1 - z0) / nz) : 0;
  const xs = pad.ring.map(p => p[0]), zs = pad.ring.map(p => p[1]), m = Math.max(pad.margin, shore), n = pad.ring.length;
  const inside = (x, z) => { let c = false; for (let i = 0, j = n - 1; i < n; j = i++) { const [xi, zi] = pad.ring[i], [xj, zj] = pad.ring[j]; if ((zi > z) !== (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi) + xi) c = !c; } return c; };
  const edge = (x, z) => { let d = Infinity; for (let i = 0, j = n - 1; i < n; j = i++) d = Math.min(d, segDist(x, z, pad.ring[j][0], pad.ring[j][1], pad.ring[i][0], pad.ring[i][1])); return d; };
  const lx = Math.min(...xs) - m, hx = Math.max(...xs) + m, lz = Math.min(...zs) - m, hz = Math.max(...zs) + m;
  const lower = i => {
    const x = pos.getX(i), z = pos.getZ(i);
    if (x < lx || x > hx || z < lz || z > hz) return;
    if (shore) {
      const d = inside(x, z) ? -edge(x, z) : edge(x, z), y = Math.max(pad.y, pad.level + pad.slope * d);
      if (d <= shore && pos.getY(i) > y) pos.setY(i, y);
    } else if (pos.getY(i) > pad.y && (inside(x, z) || edge(x, z) <= m)) pos.setY(i, pad.y);
  };
  if (pos.each) pos.each(lower); else for (let i = 0; i < pos.count; i++) lower(i); // a fine land's own corners alone (js/land.js)
}
// A gorge's rivers run down: each along its OpenStreetMap way, which runs with the stream (turned round where it starts
// lower than it ends), never rising -- on the land it climbed onto the road's shelf and down again --, and the land
// under it and RIVER_BANK_M beside it cut down to RIVER_BED_M under it: each corner of the land to the river's height
// where the river comes nearest to it, so the land falls as the river does -- all three of a cell to the lowest in it,
// the river after the cut land and under the land of its next cell, four fifths of it by the Cosmostation's road lay
// under the grass (audit, 2026-12-24). A corner of the road's own triangles no lower than the road's bank comes down to
// there: lower, it left the road over a hollow its fills then filled. Its profile goes to addWater (T.rivers). Under the route's own
// bridges it runs down RIVER_UNDER_M as a city's does (riverProfile), the land under the bridge cut with it.
const RIVER_BED_M = .3, RIVER_BANK_M = 1, RIVER_CUTS = 3; // the river follows the land cut, the land the river: three times over they agree
const TRENCH_SINK_M = 1; // the land by a trench's bed comes down no further under it than this
// Under the route's own bridges a river runs RIVER_UNDER_M below the road, and away from there back up to its land no
// steeper than RIVER_UNDER_GRADE, the land under the bridge cut with it: laid on the land as the route leaves it, 1.2
// m under the road, a city's river ran level with the road it passes under (the maintainer, 2026-12-21: Granfondo's
// Big Almatinka "on one level with Al-Farabi"); every real route's rivers are carved now, not a gorge's alone
const RIVER_UNDER_M = 4.5, RIVER_UNDER_GRADE = .03; // in its channel: at 8 % it ran down a ramp to the bridge
const GORGE_UNDER_GRADE = .1, RIVER_SEEN_M = 25; // a mountain stream falls so by itself, its channel a third as long; seen that far from its bridge
const RIVER_BESIDE_M = 70, GORGE_FALL_M = 120, GORGE_FALL = 1.5; // how evenly it comes down to it: over so far above the bridge, no steeper than so many times its mean there
// the route's own bridges as stretches of it, [from, to] metres
function bridgeSpans(T) {
  if (!T.bridgeSpans) T.bridgeSpans = (T.route.bridges || []).map(([i0, i1]) => [T.ptS[i0] - 2, T.ptS[i1] + 2]);
  return T.bridgeSpans;
}
const onBridge = (T, s) => bridgeSpans(T).some(([a, b]) => s >= a && s <= b);
// whether the road over (x, z) is one of the route's bridges, by the bridge's own points: of a road ridden there and
// back the nearest pass may be the way back's, and the map marks a bridge on the way out alone
const underBridge = (T, x, z) => bridgeSpans(T).some(([a, b]) => T.D.some((s, i) => s >= a && s <= b && Math.hypot(T.X[i] - x, T.Z[i] - z) < T.route.width / 2 + 2));
// The map's pieces of one river, end to end, as one: cut in two at a bridge's edge, Granfondo's Big Almatinka ran 3 m
// under Al-Farabi by its piece there and level with the bank by the piece before it, a step in the water (audit, 2026-12-24)
function wholeRivers(water) {
  const out = water.map(w => ({ ...w })), last = w => w.pts[w.pts.length - 1].join();
  out.forEach(a => {
    for (let b; a.pts && (b = out.find(o => o !== a && o.pts && o.w === a.w && o.pts[0].join() === last(a)));) { a.pts = a.pts.concat(b.pts.slice(1)); b.pts = null; }
  });
  return out.filter(w => w.pts || w.area);
}
// A river's line with its stream and its profile, never rising, and down under the route's bridges: null where it
// runs not near the route
function riverProfile(T, w, drawn) {
  let pts = along(w.pts.map(p => xzOf(T, p)), 6).filter(p => routeGap(T, p.x, p.z) < LINE_REACH);
  if (pts.length < 2) return null;
  if (drawn(pts[0].x, pts[0].z) < drawn(pts[pts.length - 1].x, pts[pts.length - 1].z)) pts = pts.reverse();
  // where it passes under the route's bridges: how far along it each point is, and the road's height over it
  const cum = [0];
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i].x - pts[i - 1].x, pts[i].z - pts[i - 1].z));
  const under = [];
  pts.forEach((p, i) => {
    const n = routeNearest(T, p.x, p.z);
    if (n.d < T.route.width / 2 + 2 && underBridge(T, p.x, p.z)) under.push({ i, at: cum[i], dip: Math.max(0, drawn(p.x, p.z) - (n.y - RIVER_UNDER_M)) });
  });
  // how far under its land the river runs: as deep under the bridge as its road asks, less by the grade away from it --
  // from its land, not a line from the road: a stream coming down faster than the grade sank under its land the
  // further from the bridge, 405 m on the Cosmostation, the land carved down after it (review, 2026-12-21)
  const grade = T.route.scenery === 'gorge' ? GORGE_UNDER_GRADE : RIVER_UNDER_GRADE;
  const dip = i => Math.max(0, ...under.map(u => u.dip - Math.abs(cum[i] - u.at) * grade));
  // one w.below metres under the road beside it: by the map's heights, a point each 100 m, Medeu's lay 5 m over its road, level,
  // and fell 7 m in 20 (#802)
  const beside = p => { const n = routeNearest(T, p.x, p.z); return n.d < RIVER_BESIDE_M ? n.y - w.below : Infinity; };
  let y = Infinity;
  const profile = pts.map((p, i) => { y = Math.min(y, drawn(p.x, p.z) - dip(i), w.below ? beside(p) : Infinity); return { x: p.x, z: p.z, y, byBridge: under.some(u => Math.abs(cum[i] - u.at) < RIVER_SEEN_M) }; });
  // and evenly down to the bridge: level above it and then 9 m down in 12, a wall of water stood before the Cosmostation's
  // bridge at 19.44 km, where the films show the river foaming by the road's own height
  if (T.route.scenery === 'gorge') (w.below ? pts.map((_, i) => ({ i })) : under).forEach(({ i: at }) => {
    let top = at; while (top && cum[at] - cum[top] < GORGE_FALL_M) top--;
    const fall = GORGE_FALL * (profile[top].y - profile[at].y) / (cum[at] - cum[top] || 1);
    for (let i = top; i < at; i++) profile[i].y = Math.min(profile[i].y, profile[at].y + fall * (cum[at] - cum[i]));
  });
  profile.under = under.length > 0;
  return profile;
}
// A city's or the steppe's river keeps its land -- a channel cut in its cells, 40 m across, took the streets along its
// banks down with it -- and, where it runs under the route's bridge, RIVER_CHANNEL_M or more under the land, runs in a
// channel of its own between walls, the land over it left out (holesOf, addChannels). Its profile goes to addWater
// (T.rivers), a river under no bridge on its land as before
const RIVER_CHANNEL_M = .5, RIVER_SHOWN_M = .04; // the water drawn that much over its profile (addWater)
const CHANNEL_ON = 4, CHANNEL_ON_M = .1; // points past a gorge's channel looked at, and a bank over its water there
const BROOK_M = 2.5; // water narrower than this is a brook: its bridge's opening is this wide still -- as wide as the water it was a slit 4 m deep
function channelRivers(T, water, drawn) {
  T.rivers = new Map(); T.channels = [];
  water.forEach(w => {
    if (w.area || !w.pts) return;
    const profile = riverProfile(T, w, drawn);
    if (!profile || !profile.under) return;
    T.rivers.set(w, profile); channelsOf(T, w, profile, drawn);
  });
}
// its stretches under its land: a channel of its own by its bridge where it runs RIVER_CHANNEL_M or more under the land
// there, out to where it is on the land again -- its ends hid under the land for 12 to 40 m --, else on its land
// as before: a fold of the land over a river that never rises hid it for 85 m (review, 2026-12-21)
function channelsOf(T, w, profile, drawn, gorge = false) {
  const half = Math.max(w.w, BROOK_M) / 2;
  let run = [];
  // the land left out over it: up to its highest across the channel, a slope's by one wall over the river's middle
  const landOver = (p, i, line) => {
    const a = line[i - 1] || p, b = line[i + 1] || p, L = Math.hypot(b.x - a.x, b.z - a.z) || 1, dx = (a.z - b.z) / L * half, dz = (b.x - a.x) / L * half;
    return Math.max(...[-1, 0, 1].map(k => drawn(p.x + dx * k, p.z + dz * k)));
  };
  const flush = end => {
    const bridge = run.some(p => p.byBridge);
    if (bridge && run.length > 1 && run.some(p => p.y < drawn(p.x, p.z) - RIVER_CHANNEL_M)) {
      // a gorge's from its last point on the land to its next there: coming down steeply, it went under the land between
      // two of them, by wedges of grass across the water over the Cosmostation's bridge at 19.44 km (review, 2026-12-27).
      // And on to where no bank stands CHANNEL_ON_M over it, looked for CHANNEL_ON points past those: its middle on the
      // land, the higher bank still lay over a third of it below that bridge (review)
      if (gorge) {
        let from = end - run.length - 1, to = end;
        for (let i = Math.max(0, from - CHANNEL_ON); i < Math.min(profile.length, end + CHANNEL_ON); i++)
          if (landOver(profile[i], i, profile) > profile[i].y + CHANNEL_ON_M) { from = Math.min(from, i - 1); to = Math.max(to, i + 1); }
        run = profile.slice(Math.max(0, from), to + 1);
      }
      T.channels.push({ pts: run, half, brook: w.w < BROOK_M || !!w.bed, land: run.map(landOver) });
    } else if (bridge || !gorge) run.forEach(p => { p.y = drawn(p.x, p.z); }); // away from its bridges a gorge's river lies as carved
    run = [];
  };
  profile.forEach((p, i) => { if (p.y < drawn(p.x, p.z) - RIVER_SHOWN_M) run.push(p); else flush(i); });
  flush(profile.length);
}
function carveRivers(T, water, pos, x0, z0, x1, z1, nx, nz, wide) {
  const w1 = nx + 1, drawn = groundOf(pos, x0, z0, x1, z1, nx, nz), o = {}, keep = new Map(), under = new Set(); // the land kept for the road, and of it what lies under it
  const corners = (x, z) => {
    const fx = clamp((x - x0) / (x1 - x0) * nx, 0, nx - 1e-6), fz = clamp((z - z0) / (z1 - z0) * nz, 0, nz - 1e-6);
    const ix = Math.floor(fx), iz = Math.floor(fz), first = fx - ix + fz - iz <= 1;
    return (first ? [[ix, iz], [ix, iz + 1], [ix + 1, iz]] : [[ix + 1, iz + 1], [ix, iz + 1], [ix + 1, iz]]).map(([a, b]) => a + w1 * b);
  };
  for (let s = 0; s <= T.L; s += 2) {
    if (onBridge(T, s)) continue; // over a river it crosses, the land under its road is the river's
    sampleAt(T, s, o);
    for (let off = -wide / 2; off <= wide / 2 + 1e-6; off += 1) corners(o.x + o.rx * off, o.z + o.rz * off).forEach(i => {
      const out = Math.hypot(pos.getX(i) - o.x, pos.getZ(i) - o.z) - wide / 2, bank = o.y - Math.max(0, out) / FILL_SLOPE;
      if (!(keep.get(i) > bank)) keep.set(i, bank);
      if (out <= 0) under.add(i);
    });
  }
  T.rivers = new Map();
  water.forEach(w => {
    if (!w.bed && (w.area || !w.pts)) return;
    const profile = w.bed ? w.bed() : riverProfile(T, w, drawn);
    if (profile) T.rivers.set(w, profile);
  });
  // each corner of the land under a river down to its bed where the river comes nearest to it
  for (let pass = 0; pass < RIVER_CUTS; pass++) {
    const beds = [new Map(), new Map()]; // the rivers', and apart the trenches': by the nearest of both, a trench's higher bed left the land over the river beside it
    T.rivers.forEach((profile, w) => profile.forEach((p, i) => {
      const near = beds[w.bed ? 1 : 0], q = profile[Math.min(i + 1, profile.length - 1)], r = profile[Math.max(i - 1, 0)], dx = q.x - r.x, dz = q.z - r.z, l = Math.hypot(dx, dz) || 1;
      for (let off = -w.w / 2 - RIVER_BANK_M; off <= w.w / 2 + RIVER_BANK_M + 1e-6; off += 1) corners(p.x - dz / l * off, p.z + dx / l * off).forEach(k => {
        const d = Math.hypot(pos.getX(k) - p.x, pos.getZ(k) - p.z);
        if (!near.has(k) || d < near.get(k).d) near.set(k, { d, y: p.y - RIVER_BED_M, steep: w.steep });
      });
    }));
    // steep: its sides as steep as they come, right to the land under the road: the road's slope, over cells 8 m wide, lay on half its water
    beds.forEach(near => near.forEach(({ y, steep }, k) => { const bed = keep.has(k) && (!steep || under.has(k)) ? Math.max(y, keep.get(k)) : y; if (pos.getY(k) > bed) pos.setY(k, bed); }));
    T.rivers.forEach((profile, w) => {
      let y = Infinity;
      if (!w.bed) { profile.forEach(p => { y = Math.min(y, p.y, drawn(p.x, p.z) + RIVER_BED_M); p.y = y; }); return; }
      // a trench's bed stays as given: the cell still over it comes down by as much, no lower than TRENCH_SINK_M under it --
      // beside a corner kept for the road the others went down again at every point, into pits 17 m deep
      profile.forEach(p => {
        const over = drawn(p.x, p.z) + RIVER_BED_M - p.y, low = p.y - TRENCH_SINK_M;
        if (over > 0) corners(p.x, p.z).forEach(k => { const y = pos.getY(k); if (!keep.has(k) && y > low) pos.setY(k, Math.max(low, y - over)); });
      });
    });
  }
  // the land kept for the road beside its bridge stands over it still: a channel of its own there, as a city's -- the
  // Cosmostation's and the Medeu road's rivers went under a meadow at their bridges (audit, 2026-12-24)
  T.channels = [];
  T.rivers.forEach((profile, w) => { if (profile.under) channelsOf(T, w, profile, drawn, true); });
}
// how deep a trunk goes into the ground: a slope under it leaves no gap at its foot
const ROOT_M = .3, LAND_POINTS = 200000, ROAD_STRIPS = 16;
let world_osmKept = 0;
// A map's sky drawn for another day, the world under it kept (js/race.js): rebuilt whole, a new day cost a page left
// open the land, the buildings and the trees of a whole route again -- seconds on a phone, taken from a ride
// together's countdown (review, 2026-12-08)
function newSky(w, seed) {
  scenery.children.filter(o => o.name === 'sky' || o.name === 'cirrus').forEach(o => {
    scenery.remove(o); o.geometry.dispose(); if (o.material.map) o.material.map.dispose(); o.material.dispose();
  });
  w.sky = skyClouds(w.T, w.skyOf.sky, w.skyOf.land, scenery, seed, w.sights); w.seed = seed;
}
// a sight's meshes, each a box as it stands, added to out -- an instanced mesh's each instance: three r128 boxes one by
// its geometry alone, and the Medeu road's steel-lattice dam was a metre's cube at the sea's level (review, 2026-12-08)
function sightBoxes(G, out) {
  G.updateMatrixWorld(true);
  const m = new THREE.Matrix4();
  G.traverse(o => {
    if (!o.isMesh) return;
    if (!o.isInstancedMesh) { out.push(new THREE.Box3().setFromObject(o)); return; }
    if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    for (let i = 0; i < o.count; i++) { o.getMatrixAt(i, m); out.push(o.geometry.boundingBox.clone().applyMatrix4(m.premultiply(o.matrixWorld))); }
  });
}
// the course to ride, and the scenery along it; seed, on a route drawn anew each day -- its biomes, its map's sky --, the
// ride's (js/fairy.js rideSeed)
function buildWorld(route, seed) {
  disposeWorld();
  const course = buildCourse(route), { T, S0, lms } = course, grp = new THREE.Group(), r = rng(baseId(route).length * 977 + 13);
  // a kids' map's route: its biomes and what lives in them, for this day (js/fairy.js); null for any other route
  const fair = route.biomes ? fairyWorld(T, route, seed) : null;
  // a racetrack lies in the steppe, its edges run-off and barriers: no tree stands along it
  const W = route.width, gorge = route.scenery === 'gorge', track = route.scenery === 'racetrack', steppe = track || route.scenery === 'steppe';
  // road ridden earlier, at a distance along the route: drawn once, and passed by the trees already planted on it
  const againAt = s => T.again[clamp(Math.round(s / T.L * (T.N - 1)), 0, T.N - 1)];
  // --- рельеф ---
  const margin = gorge ? 2400 : 1600;
  const x0 = T.minX - margin, x1 = T.maxX + margin, z0 = T.minZ - margin, z1 = T.maxZ + margin;
  T.box = { x0, z0, x1, z1 };
  // cells 40 m across, LAND_POINTS at most: a long route's land had cells 50 by 85 m, too coarse for a road cut into a
  // gorge's side (the Cosmostation's)
  const cell = Math.max(40, Math.sqrt((x1 - x0) * (z1 - z0) / LAND_POINTS));
  const nx = Math.ceil((x1 - x0) / cell), nz = Math.ceil((z1 - z0) / cell);
  const tg = new THREE.PlaneGeometry(x1 - x0, z1 - z0, nx, nz); tg.rotateX(-Math.PI / 2); tg.translate((x0 + x1) / 2, 0, (z0 + z1) / 2);
  const pos = tg.attributes.position, cols = new Float32Array(pos.count * 3);
  const cGrass = new THREE.Color(0x7c8a58), cDust = new THREE.Color(0x9a9684), cForest = new THREE.Color(0x3c5536), cRock = new THREE.Color(0x837a6c), cSnow = new THREE.Color(0xeef2f5), tmp = new THREE.Color();
  const cDry = new THREE.Color(0xa49b67), cMeadow = new THREE.Color(0x8b8e58); // the steppe: dry grass, and greener hollows
  // a road going on past a turn, its line and heights worked out on the land the route alone shapes, before the land
  // takes its shape by it as by the route's own road (onwardLand)
  T.onwardLines = null;
  T.onwardLines = onwardLines(T, W, (route.roads || []).filter(x => x.onward), (x, z) => terrainH(T, x, z));
  const shape = (x, z, n) => edgeLand(T, x, z, terrainH(T, x, z, n), x0, x1, z0, z1);
  const own = landColour(T, route.land), off = own && { d: new Float32Array(pos.count), s: new Float64Array(pos.count) }; // a route's own colours of its land (js/land.js)
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getZ(i), n = nearest(T, x, z), h = shape(x, z, n);
    pos.setY(i, h);
    if (own) { off.d[i] = n.d; off.s[i] = n.s; if (own.tone) continue; } // coloured by its slope too, once the land lies as it will
    const nz2 = fbm(x * .01, z * .01, 3);
    if (fair) fair.ground(x, z, n, W, tmp, h);
    else if (gorge) { const rise = h - n.y; tmp.copy(cForest).lerp(cGrass, clamp(1 - n.d / 120, 0, 1) * .6).lerp(cRock, clamp((rise - 250) / 350, 0, 1) * .8 + nz2 * .15); if (h > ROCK_FROM_M) tmp.lerp(cRock, clamp((h - ROCK_FROM_M) / (ROCK_WHOLE_M - ROCK_FROM_M), 0, 1)); if (h > SNOW_FROM_M) tmp.lerp(cSnow, clamp((h - SNOW_FROM_M) / (SNOW_WHOLE_M - SNOW_FROM_M), 0, 1)); }
    else if (steppe) tmp.copy(cDry).lerp(cMeadow, clamp(fbm(x * .0012, z * .0012, 3) * 1.6 - .45, 0, 1) * .85).lerp(cDust, clamp(1 - (n.d - W) / 30, 0, 1) * .5 + nz2 * .12);
    else tmp.copy(cGrass).lerp(cDust, clamp(1 - (n.d - W) / 60, 0, 1) * .7 + nz2 * .3);
    cols[i * 3] = tmp.r; cols[i * 3 + 1] = tmp.g; cols[i * 3 + 2] = tmp.b;
  }
  const water = route.water && wholeRivers(route.water), sunk = lms.flatMap(lm => (PADS[lm.type] ? PADS[lm.type](lm, T) || [] : [])), pads = sunk.filter(p => p.ring);
  // what lies in a trench of its own, cut as a river's bed is (objects/pipe.js): a sight told on both ways once
  const once = what => sunk.filter(p => p[what]).filter((p, i, all) => all.findIndex(o => o.of === p.of) === i);
  T.trenches = once('bed');
  T.boxes = once('boxes').flatMap(p => p.boxes); // the land left out whole under a sight (holesOf): objects/spillway.js
  // the land under the road, the sights and the water let down: the grid's, then a fine land's by the road (js/land.js)
  const settle = (at, mx, mz) => {
    sinkUnderRoad(T, at, x0, z0, x1, z1, mx, mz, gorge || steppe ? 2.5 : 5); // and under a dual one's other half
    sinkUnderOnward(T.onwardLines, at, x0, z0, x1, z1, mx, mz, gorge || steppe ? 2.5 : 5);
    pads.forEach(pad => sinkUnderPad(at, x0, z0, x1, z1, mx, mz, pad));
    turningCircles(T, route).forEach(c => sinkUnderPad(at, x0, z0, x1, z1, mx, mz, { ring: c.ring, margin: 1, y: c.y - .1 }));
    if (gorge && water) carveRivers(T, water.concat(T.trenches), at, x0, z0, x1, z1, mx, mz, W + 2 * 2.5);
  };
  settle(pos, nx, nz);
  const fine = route.fine ? fineGrid(T, pos, x0, z0, x1, z1, nx, nz, shape) : null;
  if (fine) { settle(fine.grid, fine.nx, fine.nz); fine.meet(); }
  const ground = fine ? fine.ground : groundOf(pos, x0, z0, x1, z1, nx, nz);
  if (!gorge && !fair && water) channelRivers(T, water, ground);
  T.underCuts = underCuts(T, W, route, ground); // the land over them left out (holesOf), the roads in them too
  // the roads round the route as drawn, and the land cut down to those of asphalt: not where a road going on draws over
  // its OpenStreetMap way's pieces, which left gaps by Medeu's start with no road in them (review, 2026-12-04)
  const onward = (route.roads || []).filter(r => r.onward), byOnward = alongOnward(T, onward), met = (route.roads || []).filter(x => x.onward || !byOnward(x))
    .flatMap(outOfCuttings(T, T.underCuts)) // not along an underpass's cutting
    .map(x => reachRoute(T, x, !gorge && !steppe ? 5 : 2.5)); // on to the route's road where they stop in its pavement
  T.levels = levelRoads(T, met, ground, (x, z) => !!fine && fine.has(x, z));
  if (fine) cutToLevels(T, fine, x0, z0, x1, z1);
  const drawn = met.flatMap(offSteep(T, ground));
  T.roadsDrawn = drawn; // the app keeps its grass off these: it stood through a slip road's asphalt (review, 2026-12-26)
  if (route.hills) fairyShade(pos, cols, nx, nz, (x1 - x0) / nx, (z1 - z0) / nz); // its slopes a shade darker (js/fairy.js)
  const steepAt = (x, z) => Math.hypot(ground(x + cell, z) - ground(x - cell, z), ground(x, z + cell) - ground(x, z - cell)) / 2 / cell;
  const snowed = own && route.land.snow && new Float32Array(pos.count * 2), snowLies = [0, 0]; // js/land.js own.at
  if (own) for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getZ(i);
    own.at(x, z, pos.getY(i), { d: off.d[i], s: off.s[i] }, steepAt(x, z), tmp.fromArray(cols, i * 3), snowLies);
    if (snowed) snowed.set(snowLies, i * 2);
    cols[i * 3] = tmp.r; cols[i * 3 + 1] = tmp.g; cols[i * 3 + 2] = tmp.b;
  }
  tg.setAttribute('color', new THREE.BufferAttribute(cols, 3)); tg.computeVertexNormals();
  if (snowed) tg.setAttribute('snowed', new THREE.BufferAttribute(snowed, 2));
  const landMesh = new THREE.Mesh(tg, landMaterial(T, W)); landMesh.name = 'land'; grp.add(landMesh);
  if (fine) grp.add(...fineMesh(T, fine, landMesh, own.at, landMesh.material));
  const { follow } = landMesh.material; // a long route's land: the boxes left out of it by the camera (landMaterial)
  if (follow) grp.children.forEach(m => { if (m.material === landMesh.material) m.onBeforeRender = (r, sc, camera) => follow(camera); });
  if (route.sea) addSea(grp, T, route.sea, pos, nx, nz, fine, ground, seaHollows(T));
  // the lowest ground under a footprint d by w turned by rot: its corners, the middles of its sides and its centre
  const lowest = (x, z, d, w, rot) => {
    const c = Math.cos(rot), sn = Math.sin(rot); let m = Infinity;
    for (const a of [-.5, 0, .5]) for (const b of [-.5, 0, .5]) m = Math.min(m, ground(x + a * d * c + b * w * sn, z - a * d * sn + b * w * c));
    return m;
  };
  // a block goes down to the lowest ground under it, its roof where it was
  const standing = (b, top) => { b.y = Math.min(b.y, lowest(b.x, b.z, b.d, b.w, b.rot) - ROOT_M); b.h = top - b.y; return b; };
  const plain = fair ? fair.land : own && own.tone ? own.tone(-Infinity, tmp).getHex() : steppe ? 0x9d9563 : 0x7f8a60; // the ground beyond the scenery's, to the horizon
  const under = new THREE.Mesh(new THREE.PlaneGeometry(160000, 160000), new THREE.MeshLambertMaterial({ color: plain }));
  // under a map's relief, its lowest ground: the plain shows only past the relief's edge
  const far = gridsOf(route).far;
  under.rotation.x = -Math.PI / 2; under.position.y = Math.min(T.minY - 30, ...far.map(g => reliefLow(g) - 100)); grp.add(under);
  // a kids' route's hollows go deeper than that: it lies under the lowest of them
  if (route.hills) { let low = Infinity; for (let i = 0; i < pos.count; i++) low = Math.min(low, pos.getY(i)); under.position.y = Math.min(under.position.y, low - 5); }

  // --- дорога, тротуары ---
  // offsets right of the middle, a number or one per point (null: nothing there); `own` (a sample's quad to the next)
  // in place of the rules for road ridden again and `skip`: a lane split off is drawn over the road the earlier way drew
  const ribbon = (off0, off1, dy, mat, uvScale, skip, own, paint) => {
    // paint: a colour for each sample's two vertices (a kids' map's shoulders, each its biome's verge), or none
    const N = T.N, P = new Float32Array(N * 6), U = new Float32Array(N * 4), I = [], drawn = [], C = paint ? new Float32Array(N * 6) : null;
    const o = {}, a0 = typeof off0 === 'function' ? off0 : () => off0, a1 = typeof off1 === 'function' ? off1 : () => off1;
    for (let i = 0; i < N; i++) {
      sampleAt(T, T.D[i], o);
      // a stretch over road drawn before lies a centimetre above it for each one under it, so the two never flicker
      const up = typeof dy === 'function' ? dy(i) : dy, y = o.y + .01 * T.over[i] + T.onto[i], y0 = y + (up[0] ?? up), y1 = y + (up[1] ?? up), f0 = a0(i), f1 = a1(i); // dy: one, each edge's own, or a sample's
      P.set([o.x + o.rx * f0, y0, o.z + o.rz * f0, o.x + o.rx * f1, y1, o.z + o.rz * f1], i * 6);
      U.set([0, T.D[i] / uvScale, 1, T.D[i] / uvScale], i * 4);
      if (C) { const c = paint(i); C.set([c.r, c.g, c.b, c.r, c.g, c.b], i * 6); }
      if (i < N - 1 && (own ? own(i) : !(T.again[i] && T.again[i + 1]) && !(skip && (skip(i) || skip(i + 1))))) drawn.push(i);
    }
    // two triangles from a sample to the next; where a painted road's width changes between them, ROAD_STRIPS pairs side by side: every
    // line along the road broke at the side the two share, a zigzag where the road widens before the Cosmostation's
    // checkpoint (review, 2026-12-26) and by the end of the Central loop's shared street (2026-12-27). The stretch before and
    // the one after take the same points across, so that no crack shows between
    const wide = i => Math.hypot(P[i * 6 + 3] - P[i * 6], P[i * 6 + 5] - P[i * 6 + 2]), eases = i => !!mat.map && !C && Math.abs(wide(i + 1) - wide(i)) >= .02;
    const split = new Set(drawn.filter(eases).flatMap(i => [i, i + 1])), rows = new Map(), midP = [], midU = [];
    const row = i => { // a sample's points, from its left edge to its right
      if (!split.has(i)) return [i * 2, i * 2 + 1];
      if (!rows.has(i)) {
        const own = [];
        for (let k = 1; k < ROAD_STRIPS; k++) { own.push(N * 2 + midU.length / 2); [0, 1, 2].forEach(c => midP.push(P[i * 6 + c] + (P[i * 6 + 3 + c] - P[i * 6 + c]) * k / ROAD_STRIPS)); midU.push(k / ROAD_STRIPS, U[i * 4 + 1]); }
        rows.set(i, [i * 2, ...own, i * 2 + 1]);
      }
      return rows.get(i);
    };
    drawn.forEach(i => {
      const a = row(i), b = row(i + 1);
      if (eases(i)) for (let k = 0; k < ROAD_STRIPS; k++) I.push(a[k], a[k + 1], b[k], a[k + 1], b[k + 1], b[k]);
      else { a.slice(1).forEach((q, k) => I.push(a[k], q, b[0])); b.slice(1).forEach((q, k) => I.push(a[a.length - 1], q, b[k])); }
    });
    const joined = (all, more) => { const out = new Float32Array(all.length + more.length); out.set(all); out.set(more, all.length); return out; };
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(joined(P, midP), 3)); g.setAttribute('uv', new THREE.BufferAttribute(joined(U, midU), 2)); g.setIndex(I); g.computeVertexNormals();
    if (C) g.setAttribute('color', new THREE.BufferAttribute(C, 3));
    const m = new THREE.Mesh(g, mat); grp.add(m); return m;
  };
  const rtex = roadTexture(route.lanes, route.oneway, fair && route.look); rtex.wrapS = THREE.ClampToEdgeWrapping; rtex.wrapT = THREE.RepeatWrapping;
  const roadMat = new THREE.MeshLambertMaterial({ map: rtex });
  // where the route turns back on its road, it is drawn as the road going on past the turn (addOnwardRoads), not as
  // the route's own line, which leaves the road's middle for the rider's lane there
  const covered = onwardCover(T, onward, W), onOnward = i => covered[i] === 1;
  T.onwardOn = covered; // the arches' too (landmarks.js archAt)
  T.onto = ontoOnward(T, covered);
  // a few points inside a turn the road on past it leaves uncovered, where OpenStreetMap's way bends off the route's
  // road (Kyrbaltabay's start): the route's own road there and over the stretch either side of them, or its rider rode
  // 4 m over the land (the maintainer, 2026-12-01)
  const TURN_GAP = 4, gap = i => !onOnward(i) && [-1, 1].every(d => { for (let k = 1; k <= TURN_GAP; k++) if (onOnward(i + d * k)) return true; return false; });
  const yields = i => onOnward(i) && !gap(i - 1) && !gap(i + 1); // the route's road gives way to the one on past the turn
  // a stretch on a narrower road (T.half): its own width, marked for its own lanes, the switch half way through its ease
  const narrowest = T.half ? Math.min(...T.half) : W / 2, edge = (k, i) => edgeOn(T, k, i), thin = i => T.half != null && T.half[i] < (W / 2 + narrowest) / 2;
  const lane = i => T.lane != null && T.lane[i] === 1;
  const laid = i => covered[i] === UNDER_ONWARD ? [underOnward(T, i, -edge(0, i)), underOnward(T, i, edge(1, i))] : ROAD_LIFT_M;
  // a route marked by stretches (js/roadside.js): each marking's road apart
  const marked = route.marks && markedRoad(T, route);
  if (marked) marked.forEach(({ mat, on }) => { ribbon(i => -edge(0, i), i => edge(1, i), laid, mat, 9, i => yields(i) || lane(i) || (!on(i) && !on(i - 1))).name = 'road'; }); // a piece goes with its first sample
  else ribbon(i => -edge(0, i), i => edge(1, i), laid, roadMat, 9, i => yields(i) || (thin(i) && thin(i - 1)) || lane(i)).name = 'road';
  // each narrow stretch marked for its own lanes
  new Set(route.narrow && !route.marks ? route.narrow.filter(n => n[3] > 1).map(n => n[3]) : []).forEach(lanes => {
    const tex = roadTexture(lanes, route.oneway); tex.wrapS = THREE.ClampToEdgeWrapping; tex.wrapT = THREE.RepeatWrapping;
    const mine = i => thin(i) && !lane(i) && T.halfLanes[i] === lanes;
    ribbon(i => -edge(0, i), i => edge(1, i), laid, new THREE.MeshLambertMaterial({ map: tex }), 9, i => onOnward(i) || (!mine(i) && !mine(i - 1))).name = 'road';
  });
  // a lane split off, from the sample before it to the one after it, over the road ridden again too: the road the
  // earlier way drew whole ends at its first sample, under the two lanes
  if (T.lane) {
    const at = i => T.laneMid[i] || 0, laneOn = i => (lane(i) || lane(i + 1)) && !onOnward(i) && !onOnward(i + 1);
    (marked || [{ on: () => true }]).filter(({ on }) => T.lane.some((l, i) => l && on(i))).forEach(({ m, on }) => {
      const tex = laneTexture(m); tex.wrapS = THREE.ClampToEdgeWrapping; tex.wrapT = THREE.RepeatWrapping;
      ribbon(i => at(i) - T.laneW[i] / 2 - T.laneSeam[i], i => at(i) + T.laneW[i] / 2, ROAD_LIFT_M, new THREE.MeshLambertMaterial({ map: tex }), 9, null, i => laneOn(i) && on(i)).name = 'road';
    });
  }
  // what lies beside the road on each side: as wide as the land the route leaves -- half the strip between a dual
  // carriageway's two halves -- broken where a road round it meets it, as drawn
  const room = roomBeside(T, W), onRoad = roadsNear(T, drawn), o2 = {};
  cutBeside(T, cuttingLines(T), room); // the pavement short of every cutting's wall beside the route
  const wides = route.sides ? shouldersOf(T) : null, dual = otherOf(T); // as wide as each stretch says (js/roadside.js); a dual road's left: its median
  const sideOf = (k, wide) => i => !k && dual && dual.w[i] ? 0 : clamp(Math.min(room[k][i], free[k][i]) / 2, 0, wides ? Math.min(wide, wides[k][i]) : wide);
  // none where the land between is under a metre, where a road meets the route, or over another stretch's road
  const mouth = (k, wide) => i => {
    sampleAt(T, T.D[i], o2); const off = (k ? 1 : -1) * (edge(k, i) + sideOf(k, wide)(i) * .5), x = o2.x + o2.rx * off, z = o2.z + o2.rz * off;
    // and none over a road going on down its cutting, where the route crosses it as a bridge (overCuts), nor over land
    // left out anywhere across it (holesOf) -- by a cutting's edge it hung over the hole, a rider looking under it
    // (review, 2026-12-21) --, but by a tunnel and its ramps, whose walls stand on the land left out up to them
    const across = t => { const d = (k ? 1 : -1) * (edge(k, i) + sideOf(k, wide)(i) * t); return overHole(T, o2.x + o2.rx * d, o2.z + o2.rz * d); };
    // nor from an edge that lies on the road itself (free 0, below)
    return onOnward(i) || room[k][i] < 1 || free[k][i] === 0 || onRoadOf(T, x, z) || (!overStreets(T, T.D[i]) && (onRoad(x, z, 0) || overCut(T, T.D[i])
      || [i - 1, i, i + 1].some(j => atMouth[k][j] === 1)
      || (cutGround(T, T.D[i], 2) == null && [0, .5, 1].some(across))));
  };
  // a city's pavements, else gravel: beside the route's road and the road going on past its turns
  const town = !gorge && !steppe, sideWide = route.sides ? Math.max(...route.sides.flatMap(([, l, w]) => [l, w])) + Math.max(...laybysOf(T).flatMap(w => w.reduce((a, b) => Math.max(a, b), 0))) : town ? 5 : 2.5, sideLift = town ? .18 : .02;
  // and before any stretch's road straight out from the edge, half the land up to it: the room roomBeside leaves out
  // -- a stretch within 2W + 20 m of this one along the route, a U-turn's other half --, and the road's own on the
  // inside of a turn tighter than the shoulder is wide: round Granfondo's U-turn at its far end the inner shoulder
  // folded over onto the road (2026-12-21). The road as each of its stretches between two samples within reach lays
  // it, as wide as it is there with round ends (intoBand); the first the line out from the edge enters -- not one it
  // starts on, its own and its neighbours'
  const reach = W + 2 * sideWide, cells = Math.ceil(reach / ROUTE_CELL), o4 = {}, span = [0, 0];
  // and before a road going on past a turn, as wide as it is, none from an edge on it: the route's own pavement lay
  // 1.4-2.3 m over Al-Farabi going on beside Granfondo's frontage road (review, 2026-12-21)
  const ways = (T.onwardLines || []).map(l => ({ q: l.q, h: l.r.w / 2, box: l.box }));
  const free = [0, 1].map(k => Float32Array.from({ length: T.N }, (_, i) => {
    sampleAt(T, T.D[i], o4);
    const side = k ? 1 : -1, e = edge(k, i), nx = o4.rx * side, nz = o4.rz * side, px = o4.x + nx * e, pz = o4.z + nz * e;
    const cx = Math.floor(px / ROUTE_CELL), cz = Math.floor(pz / ROUTE_CELL);
    let first = Infinity, inside = false;
    for (let u = -cells; u <= cells; u++) for (let v = -cells; v <= cells; v++) for (const j of T.grid.get(cellKey(cx + u, cz + v)) || []) {
      if (j + 1 >= T.N || Math.abs(j - i) <= 1) continue; // its own band and its neighbours', which the line starts in
      // the same road ridden again, or a lane beside it, along it within its width: its edge this one's, no neighbour
      // (roomBeside's own) -- taken as one, the Cosmostation's shoulders went where its road is ridden twice
      if (Math.abs(T.TX[i] * T.TX[j] + T.TZ[i] * T.TZ[j]) > .9 && Math.abs((T.X[j] - T.X[i]) * -T.TZ[i] + (T.Z[j] - T.Z[i]) * T.TX[i]) < W / 2) continue;
      // a lane split off lies off the route's line (T.mid): its band round its own middle -- round the line, as wide
      // as its wider side, it reached past the lane by twice its offset at Medeu's forks (review, 2026-12-21)
      const e0 = Math.max(edge(0, j), edge(0, j + 1)), e1 = Math.max(edge(1, j), edge(1, j + 1)), h = (e0 + e1) / 2;
      const dx = T.X[j + 1] - T.X[j], dz = T.Z[j + 1] - T.Z[j], L = Math.hypot(dx, dz) || 1, mx = -dz / L * (e1 - e0) / 2, mz = dx / L * (e1 - e0) / 2;
      if (!intoBand(px, pz, nx, nz, T.X[j] + mx, T.Z[j] + mz, T.X[j + 1] + mx, T.Z[j + 1] + mz, h, span)) continue;
      if (span[0] < 0 && span[1] > 0) inside = true; // the edge within another stretch's band
      if (span[0] > .05 && span[0] < first) first = span[0];
    }
    for (const w of ways) {
      if (px < w.box[0] || px > w.box[1] || pz < w.box[2] || pz > w.box[3]) continue;
      for (let j = 0; j + 1 < w.q.length; j++) {
        const a = w.q[j], b = w.q[j + 1], far = reach + w.h + Math.abs(b.x - a.x) + Math.abs(b.z - a.z);
        if (Math.abs(a.x - px) > far || Math.abs(a.z - pz) > far) continue; // out of reach: no band to test
        // its first and last points flat, as the road is drawn: round, they took the shoulder from an edge behind where
        // its asphalt begins, bare bank by the road for a sample (review, 2026-12-21)
        if (!intoBand(px, pz, nx, nz, a.x, a.z, b.x, b.z, w.h, span, (j > 0 ? 1 : 0) | (j + 2 < w.q.length ? 2 : 0)) || span[1] <= 0) continue;
        if (span[0] <= 0) return 0;
        if (span[0] < first) first = span[0];
      }
    }
    // none from an edge on the road itself, round the inside of a turn drawn sharper than the road is wide, nor a
    // corner on it -- the far U-turn's tip at Granfondo, its corner 0.6 m over the road a sample further round
    // (2026-12-21) -- as the road is drawn (onRoadOf): a band's round ends cover more than the road at a sharp corner,
    // and by them the U-turn's island lost its tip. Only where a band reaches the edge or comes within reach
    if (inside && onRoadOf(T, px + nx * .05, pz + nz * .05)) return 0;
    let w = Math.min(first, 2 * sideWide) / 2;
    if (inside || first < 2 * sideWide) while (w > .25 && onRoadOf(T, px + nx * w, pz + nz * w)) w -= .25;
    return Math.min(first, 2 * w);
  }));
  // none up on a flyover: its shoulder runs on over a driveway through its bank (mouth), and its shelf under it
  const mouthNear = mouthsOf(T, drawn), o3 = {}, atMouth = [0, 1].map(k => Uint8Array.from({ length: T.N }, (_, i) => {
    if (overStreets(T, T.D[i])) return 0;
    sampleAt(T, T.D[i], o3);
    const e = edge(k, i), w = sideOf(k, sideWide)(i), side = k ? 1 : -1;
    for (let d = 0; d < w + 1; d++) { const a = e + Math.min(d, w); if (mouthNear(o3.x + o3.rx * a * side, o3.z + o3.rz * a * side, MOUTH_NEAR_M)) return 1; }
    return 0;
  }));
  // a kids' map's shoulders of its path's look (js/maps.js), else each biome's verge; a route's own by its land's stretches
  const paving = town ? 0xa7a59c : 0x8b8574, verged = !!own || (!!fair && fair.side == null), verge = own ? i => own.side(T.D[i], paving) : verged ? i => fair.verge(T.D[i]) : null;
  const sideMat = new THREE.MeshLambertMaterial(verged ? { vertexColors: true } : { color: fair ? fair.side : paving });
  // a lane split off has its own over the road ridden again too: the earlier way's road stops at its middle there, and
  // the later lane's outer shoulder was missing for 10-30 m at each of Medeu's forks (review, 2026-12-04)
  // nor a piece between two samples with the middle of either of its triangles over land left out: a corner of Medeu's hung
  // over the river by its bridge (2026-12-28)
  const holed = (k, i) => {
    if (!holesOf(T, W).length || i + 1 >= T.N || overStreets(T, T.D[i]) || cutGround(T, T.D[i], 2) != null) return false;
    const four = [i, i + 1].flatMap(j => { sampleAt(T, T.D[j], o2); return [0, 1].map(t => { const d = (k ? 1 : -1) * (edge(k, j) + sideOf(k, sideWide)(j) * t); return [o2.x + o2.rx * d, o2.z + o2.rz * d]; }); });
    const [x, z] = [0, 1].map(n => four.reduce((sum, q) => sum + q[n], 0));
    return (k ? [0, 3] : [1, 2]).some(n => overHole(T, (x - four[n][0]) / 3, (z - four[n][1]) / 3)); // each of the two without one corner, as ribbon cuts them
  };
  const shoulder = k => { const m = mouth(k, sideWide); return i => (T.lane && (T.lane[i] || T.lane[i + 1]) || !(T.again[i] && T.again[i + 1])) && !m(i) && !m(i + 1) && !holed(k, i); };
  const median = verge && medianOf(T); // a dual road's, between its two halves both ridden (js/roadside.js "sides")
  // from a lay-by's far edge where there is one: under it, laid in longer pieces, it came up through it in strips round a bend (2027-01-02)
  const past = (k, i) => edge(k, i) + clamp(laybysOf(T)[k][i] - LAYBY_OVER_M, 0, sideOf(k, sideWide)(i));
  ribbon(i => -edge(0, i) - sideOf(0, sideWide)(i), i => -past(0, i), sideLift, sideMat, 1, null, shoulder(0), median ? i => median[i] || verge(i) : verge).name = 'shoulders';
  ribbon(i => past(1, i), i => edge(1, i) + sideOf(1, sideWide)(i), sideLift, sideMat, 1, null, shoulder(1), verge).name = 'shoulders';
  // "kerb": the face of its pavements' kerbs, its colour -- without, the land under them shows as a line along the asphalt
  const kerb = route.kerb ? new THREE.MeshLambertMaterial({ color: route.kerb, side: THREE.DoubleSide }) : null;
  if (kerb) [0, 1].forEach(k => { const on = shoulder(k), at = i => (k ? 1 : -1) * edge(k, i); ribbon(at, at, [ROAD_LIFT_M - .1, sideLift], kerb, 1, null, i => sideOf(k, sideWide)(i) > 0 && on(i)).name = 'kerbs'; });
  if (dual) addOther(T, ribbon, (x, z) => onRoad(x, z, 0), sideLift, sideMat, verge, kerb);
  // the roads drawn round it: Dostyk's own pieces under the avenue going on took its shoulders
  const others = roadsNear(T, drawn.filter(x => !x.onward)), ownSides = [shoulder(0), shoulder(1)];
  // a road going on in a route's own colours: its shoulder's where the route turns off it
  if (own) T.onwardLines.forEach(l => { const s = nearest(T, l.q[0].x, l.q[0].z).s; addOnwardShoulders(grp, T, [l], Math.min(sideWide, 2.5), sideLift, new THREE.MeshLambertMaterial({ color: own.side(s, paving) }), others, onOnward, kerb, ownSides); });
  else addOnwardShoulders(grp, T, T.onwardLines, sideWide, sideLift, sideMat, others, onOnward, kerb, ownSides);
  addMedianBarriers(grp, T, W, room);
  // a turning circle where the road ends: its asphalt over the road ridden round it, which there crosses itself
  turningCircles(T, route).forEach(c => {
    const g = new THREE.CircleGeometry(c.r, 48); g.rotateX(-Math.PI / 2);
    // a centimetre over the road ridden round it, which a rider stands on: 10 cm over, their tyres sank into it
    const m = new THREE.Mesh(g, circleMat(marked ? route.marks[route.marks.length - 1][1].road : undefined)); m.position.set(c.x, c.y + ROAD_LIFT_M + .01, c.z); m.name = 'turning circle'; grp.add(m);
  });
  // banks under the road's edges on every route, coloured as the land beside its road -- under a road meeting it or
  // running beside it too, which lies over them: one stopped there left a trench 1.2 m deep between the Central loop and
  // the street beside it. None by a road passing under the route, down its own cutting, nor where a sight is the land up
  // to the road (a dam climbed in hairpins): a plain slope with the road on it, as in life
  const underNear = roadsNear(T, route.under), palette = fair ? fair.palette : gorge ? { slope: new THREE.Color(0x3c5536).lerp(new THREE.Color(0x7c8a58), .6), edge: 0x7d7a5c, heights: true }
    : steppe ? { slope: new THREE.Color(0xa49b67).lerp(new THREE.Color(0x9a9684), .5), edge: 0x9a9684 }
    : { slope: new THREE.Color(0x7c8a58).lerp(new THREE.Color(0x9a9684), .7), edge: 0x9a9684 };
  if (own) palette.own = (s, x, z, y, c, laid) => own.at(x, z, y, { d: 0, s: s ?? nearest(T, x, z).s }, 0, c, laid);
  const bankTop = addFills(grp, T, W, ground, (x, z) => underNear(x, z, 3), onOnward,
    { edge: (k, i) => wholeEdge(T, k, i), shelf: (k, i) => !k && dual && dual.w[i] ? dual.by[i] : sideOf(k, sideWide)(i), paved: (k, i) => (i + 1 < T.N && ownSides[k](i)) || (i && ownSides[k](i - 1)) ? sideOf(k, sideWide)(i) : 0, lift: sideLift, room, palette, onward, circles: turningCircles(T, route), side: sideWide, mouths: atMouth, parts: i => !!dual && !dual.w[i] !== !dual.w[i - 1] });
  // the roads round the route, what crosses over it and under it, its own bridges and tunnels, lines and water
  // a bridge over the route first: the roads that lead to it climb onto its deck
  const decks = route.over ? overDecks(T, W, route.over) : [];
  const crossings = route.roads ? addRoads(grp, T, W, drawn.filter(r => !r.onward), ground, decks, own && ((x, z, y, c) => palette.own(null, x, z, y, c))) : [];
  // marked as the route is where it goes on from
  if (route.marks) onward.forEach(r => { const i = drawnSampleAt(T, xzOf(T, r.pts[0])); addOnwardRoads(grp, T, W, [r], ground, marked.find(m => m.on(i)).mat); });
  else if (onward.length) addOnwardRoads(grp, T, W, onward, ground, roadMat);
  const cityBridges = decks.filter(({ b }) => b.kind), plainDecks = decks.filter(({ b }) => !b.kind);
  if (plainDecks.length) addOverpasses(grp, T, W, plainDecks, ground, others);
  if (cityBridges.length) addFootbridges(grp, T, W, cityBridges, ground); // footbridges of the city's kinds
  if (T.underCuts.length) addUnderpasses(grp, T, T.underCuts, ground, crossings);
  if (route.bridges || route.tunnels || dual || (T.onwardLines && T.onwardLines.length) || T.underCuts.length) addRouteStructures(grp, T, W, ground, onRoad);
  const osmB = route.buildings ? routeBuildings(route, T) : null;
  if (route.lines) addLines(grp, T, route.lines, ground, osmB);
  if (water) { addWater(grp, T, water, ground); addChannels(grp, T, ground); }

  // --- здания ---
  const bl = [];
  // no tree under a road's bridge over the route: its crown came out of the deck (review, 2026-12-26)
  const underDeck = roadsNear(T, decks.filter(({ b }) => !b.foot && !b.kind).map(({ b, q }) => ({ w: b.w, q })));
  const platforms = lms.flatMap(l => l.stops ? busstopPlaces(T, l) : []);
  // by the sea nothing grows lower over it than its shore: orchards told by a satellite's cells ran on into the water; on
  // a kids' map a kind says itself whether it lives on the floor (js/fairy.js fairyLives)
  const wet = wetAt(T), ends = turningCircles(T, route), taken = (x, z, rad, house, told) => routeGap(T, x, z) < rad || ends.some(c => Math.hypot(c.x - x, c.z - z) < c.r + 1) || (!told && (onSquare(T, x, z, 0, true) || lms.some(l => Math.hypot(l.x - x, l.z - z) < l.r + rad * .5))) || underDeck(x, z, 3) || platforms.some(p => Math.hypot(p[0] - x, p[1] - z) < BUSSTOP_W) || house(x, z) || onRoad(x, z, 1.5) || onOther(T, x, z, 1, true) || wet(x, z) || inBox(T.boxes, x, z, BY_BOX_M) || (!!route.sea && !fair && ground(x, z) < SHORE_LEAST_M) || inCutting(T, x, z, 1);
  const tooClose = (x, z, rad) => taken(x, z, rad, osmB ? osmB.hit : () => false);
  // where a route's data plants along its road ("plants"): off the houses themselves, not off the circle round each -- a
  // block 100 m long left its whole street without a tree. told: one the data sets down alone stands in a sight's room
  // too, and on its paving
  const noTree = (x, z, rad, told) => taken(x, z, rad, (a, b) => !!osmB && osmB.hit(a, b) && osmB.near(a, b, 1.5), told);
  // «окна» в застройке, чтобы достопримечательности было видно с дороги
  const inView = (s, side) => lms.some(l => { if (l.dist > 700 || (l.side === 'right' ? 1 : -1) !== side) return false; const a = Math.abs(s - l.s), d = Math.min(a, T.L - a); return d < l.r + 60 + l.dist * .25; });
  if (osmB) { world_osmKept = addOSMBuildings(grp, T, lms, osmB, ground); }
  else if (steppe) { /* the steppe has no houses */ }
  else if (!gorge) {
    for (const side of [-1, 1]) for (const row of [0, 1]) {
      let s = r() * 20;
      while (s < T.L) {
        const o = sampleAt(T, s, {}), w = 14 + r() * 18, d = 12 + r() * 12;
        const off = W / 2 + 14 + r() * 18 + row * 46;
        const x = o.x + o.rx * off * side, z = o.z + o.rz * off * side;
        const roll = r(); let h = roll < .7 ? 15 + r() * 12 : roll < .9 ? 30 + r() * 18 : 50 + r() * 45;
        if (row === 1) h *= 1.15;
        if (!inView(s, side) && !tooClose(x, z, W / 2 + 6 + Math.max(w, d) * .55)) bl.push(standing({ x, z, y: o.y - 2, w, d, rot: Math.atan2(o.tx, o.tz), c: r() }, o.y + h));
        s += w + 6 + r() * 16;
      }
    }
  } else {
    let s = 120;
    while (s < 4200) { const o = sampleAt(T, s, {}), side = r() < .5 ? -1 : 1, off = W / 2 + 18 + r() * 40, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side, w = 10 + r() * 10, d = 9 + r() * 8;
      if (!tooClose(x, z, W / 2 + 5 + w * .6)) { const y = terrainH(T, x, z) - 2, h = 8 + r() * 9; bl.push(standing({ x, z, y, w, d, rot: Math.atan2(o.tx, o.tz), c: r() }, y + h)); }
      s += 30 + r() * 70; }
  }
  if (bl.length) {
    const facades = [0xd8cfbf, 0xc9c2b5, 0xe2dccd, 0xb9b5ad, 0xd6c4a8, 0xc7cdd1, 0xe8e3d8, 0xb7a993];
    const bg = new THREE.BoxGeometry(1, 1, 1); bg.translate(0, .5, 0);
    const im = new THREE.InstancedMesh(bg, buildingMat, bl.length), M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), Pv = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), col = new THREE.Color();
    bl.forEach((b, i) => { Q.setFromAxisAngle(up, b.rot); S.set(b.d, b.h, b.w); Pv.set(b.x, b.y, b.z); M.compose(Pv, Q, S); im.setMatrixAt(i, M); col.setHex(facades[Math.floor(b.c * facades.length)]); im.setColorAt(i, col); });
    im.frustumCulled = false; im.name = 'houses'; grp.add(im);
  }

  // --- деревья: тополя в городе, тянь-шаньские ели в ущелье, редкие карагачи в степи ---
  // each stands on the ground as drawn, or on a bank over it, its trunk a little way into it
  const trees = [];
  // where OpenStreetMap maps them -- a gorge's too once its woods carry their leaves (the Cosmostation's); Medeu's,
  // without, has its Tian Shan spruces at random
  // a kids' map's plants where its biomes have them, a new place for each every day (js/fairy.js)
  if (fair) fairyPlants(fair, grp, W, tooClose, (x, z) => { const y = ground(x, z), b = bankTop(x, z); return b != null && b > y ? b : y; }, trees);
  else if (route.trees && (!gorge || (own ? own.tone : route.trees.firs))) plantOwnTrees(T, route.trees, r, tooClose, ground, W, trees);
  else if (steppe) {
    // along the road a tree now and then, in ones, twos and threes, beyond the shoulder; and a few alone in the grass
    if (!track) for (const side of [-1, 1]) {
      let s = r() * 40;
      while (s < T.L) {
        const n = r() < .55 ? 1 + Math.floor(r() * 3) : 0;
        for (let k = 0; k < n; k++) {
          const at = s + k * (6 + r() * 4), o = sampleAt(T, at, {}), off = W / 2 + 5 + r() * 3.5, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side;
          if (at < T.L && !againAt(at) && !tooClose(x, z, W / 2 + 4)) trees.push({ x, z, y: ground(x, z) - ROOT_M, k: r() < .75 ? 'd' : 'p', s: .7 + r() * .5 });
        }
        s += 18 + r() * 70;
      }
    }
    for (let i = 0; i < 120; i++) { const s = r() * T.L, o = sampleAt(T, s, {}), side = r() < .5 ? -1 : 1, off = W / 2 + 60 + r() * 700, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side; if (r() < .35 && !againAt(s) && !tooClose(x, z, W / 2 + 30)) trees.push({ x, z, y: ground(x, z) - ROOT_M, k: 'd', s: .8 + r() * .5 }); }
  } else if (!gorge) {
    for (const side of [-1, 1]) { let s = r() * 6; while (s < T.L) { const o = sampleAt(T, s, {}), off = W / 2 + 6.5 + r() * .8, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side; if (!againAt(s) && !tooClose(x, z, W / 2 + 4)) trees.push({ x, z, y: ground(x, z) - ROOT_M, k: 'p', s: .85 + r() * .4 }); s += 7 + r() * 4; } }
    for (let i = 0; i < 1400; i++) { const s = r() * T.L, o = sampleAt(T, s, {}), side = r() < .5 ? -1 : 1, off = W / 2 + 40 + r() * 600, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side; if (!tooClose(x, z, W / 2 + 30)) trees.push({ x, z, y: ground(x, z) - ROOT_M, k: r() < .5 ? 'p' : 'd', s: .7 + r() * .5 }); }
  } else {
    // where a gorge's road is a street of its map's city too, in that street's own colours (js/land.js): the trees mapped
    // there, and no spruce
    const city = s => !!own && own.on(s) > .5;
    if (own && route.trees) plantOwnTrees(T, route.trees, rng((baseId(route).length * 977 + 13) ^ 0x2c1b3c6d), (x, z, m) => !city(nearest(T, x, z).s) || tooClose(x, z, m), ground, W, trees);
    // a spruce at random: its place's distance off the road from offOf, its numbers from rr; one past the band no
    // nearer any leg of the road than the band reaches -- by a serpentine's next bend it stood among the web's
    const spruce = (rr, offOf, past) => { const s = rr() * T.L, o = sampleAt(T, s, {}), side = rr() < .5 ? -1 : 1, off = W / 2 + 7 + offOf(rr), x = o.x + o.rx * off * side, z = o.z + o.rz * off * side; const h = ground(x, z); if (h > 2700 || tooClose(x, z, W / 2 + 5) || (past && routeGap(T, x, z) < W / 2 + 7 + 650)) return; const t = { x, z, y: h - ROOT_M, k: s < 2500 && rr() < .6 ? 'd' : 's', s: .7 + rr() * .7 }; if (!city(s)) trees.push(t); };
    for (let i = 0; i < 5200; i++) spruce(r, rr => Math.pow(rr(), 1.6) * 650);
    // on past 650 m on the desktop app's higher presets (appHooks.wide), OUTER_THICK as thick, short of the land's
    // edge, from a stream of their own: the web's spruces stay, the same for every rider
    const band = Math.min(650 * (appHooks.wide || 1), 1490), past = Math.round(5200 * OUTER_THICK * (band - 650) / 650), rr = rng((baseId(route).length * 977 + 13) ^ 0x5bd1e995);
    for (let i = 0; i < past; i++) spruce(rr, q => 650 + q() * (band - 650), true);
  }
  // a racetrack's run-offs and what stands by it (js/racetrack.js)
  if (route.grounds) { const by = fine || { nx, nz }; layGrounds(grp, T, route.grounds, ground, { x0, z0, cw: (x1 - x0) / by.nx, ch: (z1 - z0) / by.nz }); }
  if (route.track) addTrackside(grp, T, route.track, ground);
  // what runs along the route's road, and along it going on past a turn
  const edges = [...(route.edges || []), ...T.onwardLines.flatMap(l => (l.r.edges || []).map(e => ({ ...e, by: l })))];
  if (edges.length) addEdges(grp, T, edges, (x, z) => { const y = ground(x, z), b = bankTop(x, z); return b != null && b > y ? b : y; }, (x, z) => onRoad(x, z, 0), own && ((x, z, y, c) => own.at(x, z, y, routeNearest(T, x, z), steepAt(x, z), c)), sideLift);
  // one planted where a road's bank lies over the land stands on the bank, as trees grow on a fill: on the land, it was
  // buried in it, up to 26 m deep on the Cosmostation's serpentines (the maintainer, 2026-12-03). So does one on the top of a
  // cutting's face of rock and on its ledges; on the steep of the face none grows: crowns came out of the stone (review, 2026-12-27)
  roadPlants(T, route, noTree, ground, trees, room);
  if (route.groves || route.lone) plantGroves(T, route, tooClose, (x, z) => noTree(x, z, 0, true), ground, trees);
  if (route.sides && !fair) offShoulders(T, trees, ground, noTree); // a kids' map's keep off them as they are planted (js/fairy.js)
  const [rock, lawn, sideBanks] = ['cut', 'lawn', 'side banks'].map(name => { const m = grp.children.find(m => m.name === name); return m ? surfaceOf(m.geometry.attributes.position.array, m.geometry.index.array) : () => null; }), bare = new Set();
  const rise = (x, z, y, i, j) => Math.max(...[-1, 1].map(k => Math.abs(y - (rock(x + k * i, z + k * j) ?? y))));
  // more than one up for one along, either way: a stone stuck in the foot of a face; a stone hung on one half as steep (review, 2026-12-27)
  const steep = (x, z, y, k) => Math.hypot(rise(x, z, y, 1, 0), rise(x, z, y, 0, 1)) > (k === 'rock' ? .5 : 1);
  const overLand = (x, z) => Math.max(...[bankTop, rock, lawn, sideBanks].map(top => top(x, z) ?? -Infinity)), fourWays = [[1, 0], [-1, 0], [0, 1], [0, -1]];
  trees.forEach(t => {
    // where it is drawn: a mesh's numbers have 32 bits, 2 mm apart 17 km off -- a spruce on a bank's very edge was .65 m deep in it
    const x = Math.fround(t.x), z = Math.fround(t.z), y = overLand(x, z);
    if (t.k === 'stone') { // on any slope, its foot in the ground on its lower side too: a bank's stones, by the maintainer's film (2026-12-28)
      const r = t.s / 2, low = Math.min(...fourWays.map(([i, j]) => { const x = t.x + i * r, z = t.z + j * r; return Math.max(ground(x, z), overLand(x, z)); }));
      t.y = Math.min(Math.max(y, ground(t.x, t.z)), low + t.s / 4); return;
    }
    if (y - ROOT_M <= t.y) return;
    if (y === rock(x, z) && steep(x, z, y, t.k)) bare.add(t); else t.y = y - ROOT_M;
  });
  // a route's own leaves ("leaves", js/maps.js): each tree with no colour of its own in one of its kind's, by its place
  if (route.leaves) trees.forEach(t => { const of = !t.c && route.leaves[t.k]; if (of) t.c = of[Math.floor(hash2(t.x, t.z) * of.length)]; });
  const plant = (g, list) => { addTrees(g, list.filter(t => !GROWS[t.k]), !!route.fine); addGrown(g, list); };
  const planted = trees.filter(t => lies(t, ground) && !bare.has(t)); if (route.fine) inCells(grp, planted, plant); else plant(grp, planted);
  if (route.signals) addSignals(grp, T, W, route.signals, ground, (x, z) => onRoad(x, z, .5) || inRoad(T, x, z) > -.5);
  if (route.rails) addRails(grp, T, W, route.rails, ground, (x, z) => onRoad(x, z, 0));

  // --- the land beyond the scenery: the map's relief as it is, else a range to the south where a route or map has one ---
  const range = route.mountains || mapOf(route).mountains;
  if (far.length) far.forEach((g, i) => addRelief(grp, T, g, plain, [new THREE.Vector4(x0, z0, x1, z1), ...far.slice(0, i).map(inner => reliefBox(T, inner))], own && own.tone ? own : null));
  else if (range) addMountains(grp, T, range.south, plain);
  // --- ориентиры ---
  // the land as drawn: the scenery's ground, and past its edge the map's relief
  const land = (x, z) => x > x0 && x < x1 && z > z0 && z < z1 ? ground(x, z) : (reliefAt(T, x, z) ?? terrainH(T, x, z));
  // each sight's boxes as built, one a mesh, the sky keeping clear of them (js/clouds.js): one box round a whole sight
  // made a cable car 4 km across its valley a zone no cloud stood in, 2.8 km from its line (review, 2026-12-08)
  // a sight told on both ways is built once, as its first pass turns it -- a sign to the riders reading it on their way
  // up, a checkpoint's booth on that way's side: built for each pass, the Royal Tulip stood twice, a sign once facing
  // each way, a checkpoint had a booth on each side (the maintainer, 2026-12-08)
  const sights = [], built = new Set();
  lms.forEach(lm => {
    if (built.has(lm.of || lm)) return;
    built.add(lm.of || lm);
    const G = addLandmark(grp, lm, T, ground, land); sightBoxes(G, sights);
    if (G.userData.tick && !fair) course.ticks.push(Object.assign(G.userData.tick, { x: lm.x, z: lm.z })); // a real map's that move (js/loop.js); a kids' map's below
  });
  // a kids' map's animals, its stars and rainbows, and what of it moves each frame (js/fairy.js fairyTick)
  if (fair) { fairyWater(fair, grp, W, fair.stand); fairyAnimals(fair, grp, W, lms); fairyEggs(fair, grp, W); fairyFun(fair, grp, W, fair.stand); fairyClouds(fair, grp, lms); if (route.through) seaWorks(fair, grp, W); fairyFlocks(fair, grp); grp.traverse(o => { if (o.userData.tick) fair.ticks.push(o); }); }
  // a real map's sky, its clouds at their levels (js/clouds.js); a kids' map has its own
  const sky = !fair && mapOf(route).sky;
  course.sky = sky ? skyClouds(T, sky, land, grp, seed, sights) : null; course.sights = sights;
  course.skyOf = sky ? { sky, land } : null; // what another day's sky is drawn from (newSky)
  // --- старт и финиш ---
  course.arches = { both: addArch(grp, T, S0 + 8, t('arch.both')) };

  scene.add(grp); scenery = grp;
  // a route drawn the same every day is built once whatever the ride (race.js)
  course.fair = fair; course.seed = fair || sky ? seed : null;
  world = course; // only once its scenery stands: a build that failed half way leaves nothing to ride
  return world;
}
// a route's own trees, as OpenStreetMap maps them: rows along the fields' edges, a tree about every 7 m, woods, one
// tree to about 90 square metres, and trees alone; none on the road's shoulder (a racetrack's: none on its run-off,
// 30 m) and none past 1.5 km from it -- the ground is drawn 1.6 km beyond the route, and a tree further out would
// hang over the plain. A wood's leaves say its trees: firs spruces, broad and the rest broadleaved with a poplar here and
// there, leaf with none, mixed half and half -- in a gorge one whose leaves OpenStreetMap does not give has spruces in the spruce belt, FIRS_FROM_M to
// TREES_TO_M, broadleaved under it and none over it. Its woods hold OWN_TREES at most between them -- on a route with a
// fine land TREES_A_M to a metre of it, up to LONG_TREES --, those within NEAR_TREES_M of the route first, up to
// NEAR_SHARE of them.
// A gorge's woods have no poplars over POPLARS_TO_M: those narrow as a pillar are planted ones, in the films the last at 1560 m.
// BY_BOX_M: none so near the land left out under a sight (T.boxes), whose concrete goes on past it: a spruce grew through a river's bank.
const BY_BOX_M = 4, FIRS_FROM_M = 1500, TREES_TO_M = 2700, POPLARS_TO_M = 1600, OWN_TREES = 25000, LONG_TREES = 40000, TREES_A_M = .9, NEAR_TREES_M = 150, NEAR_SHARE = .6;
// In a river or a pipe's trench, 2 m either side of it, or in a lake: no tree or house stands there -- a wood drawn round a valley takes
// in its river (the Cosmostation's spruces up to the Alpen Rose), and Medeu's spruces at random stood in its river
function wetAt(T) {
  const water = T.route.water || [], rivers = roadsNear(T, water.filter(w => w.pts).concat(T.trenches || []));
  const lakes = water.filter(w => w.area).map(w => w.area.map(p => proj(p[0], p[1], T.origin)).map(q => [q.x, q.z]));
  return (x, z) => rivers(x, z, 2) || lakes.some(ring => insideRing(ring, x, z));
}
function plantOwnTrees(T, own, r, tooClose, ground, W, trees) {
  const at = p => proj(p[0], p[1], T.origin), clear = T.route.scenery === 'racetrack' ? 30 : 4, gorge = T.route.scenery === 'gorge';
  // a tree's kind and size drawn from rr: the world's own numbers, or the more trees' own stream
  const leafy = T.route.broad || 'd', broad = (y, rr) => (rr() < .75 || T.route.poplars === false || gorge && y > POPLARS_TO_M ? leafy : 'p');
  const add = (x, z, kind = broad, rr = r) => {
    const gap = routeGap(T, x, z);
    if (gap >= 1500 || tooClose(x, z, W / 2 + clear)) return;
    const y = ground(x, z), k = kind(y, rr);
    if (k) trees.push({ x, z, y: y - ROOT_M, k, s: .7 + rr() * .5, far: gap > FAR_TREE_M });
  };
  (own.pts || []).forEach(p => { const q = at(p); add(q.x, q.z); });
  (own.rows || []).forEach(row => {
    const q = row.map(at);
    for (let i = 0; i + 1 < q.length; i++) {
      const a = q[i], b = q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z);
      for (let s = r() * 4; s < L; s += 5 + r() * 4) add(a.x + (b.x - a.x) * s / L, a.z + (b.z - a.z) * s / L);
    }
  });
  const kinds = {
    woods: gorge ? (y, rr) => y > TREES_TO_M ? null : y > FIRS_FROM_M ? 's' : broad(y, rr) : broad,
    firs: () => 's', broad, leaf: () => leafy, mixed: (y, rr) => rr() < .5 ? 's' : broad(y, rr)
  };
  Object.keys(GROWS).forEach(k => { kinds[k] = () => k; }); // a warm country's (js/roadside.js)
  const most = T.route.fine ? clamp(T.L * TREES_A_M, OWN_TREES, LONG_TREES) : OWN_TREES;
  const woods = Object.keys(kinds).flatMap(key => (own[key] || []).map(wood => {
    const ring = wood.map(at).map(p => [p.x, p.z]);
    let area = 0; ring.forEach((p, i) => { const n = ring[(i + 1) % ring.length]; area += p[0] * n[1] - n[0] * p[1]; });
    return { ring, kind: kinds[key], want: Math.min(1500, Math.round(Math.abs(area) / 2 / 90)) };
  }));
  // every wood's trees as it would have them, then OWN_TREES of them: up to NEAR_SHARE of them within NEAR_TREES_M of
  // the route, the rest spread evenly over the woods further off -- thinned evenly with woods kilometres away, a forest
  // beside the road stood in scattered trees (the Cosmostation's spruces up to the Alpen Rose, the maintainer,
  // 2026-12-02); all of them by the road, the gorge's slopes beyond stood bare
  const places = [];
  woods.forEach(({ ring, kind, want }) => {
    const xs = ring.map(p => p[0]), zs = ring.map(p => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
    for (let k = 0, put = 0; put < want && k < want * 6; k++) {
      const x = x0 + r() * (x1 - x0), z = z0 + r() * (z1 - z0);
      if (insideRing(ring, x, z)) { places.push({ x, z, kind, near: routeGap(T, x, z) < NEAR_TREES_M }); put++; }
    }
  });
  const near = places.filter(p => p.near).length, far = places.length - near;
  const nearOnes = Math.min(near, most * NEAR_SHARE), keepNear = nearOnes / Math.max(1, near);
  const keepFar = clamp((most - nearOnes) / Math.max(1, far), 0, 1);
  places.forEach(p => { p.kept = r() < (p.near ? keepNear : keepFar); if (p.kept) add(p.x, p.z, p.kind); });
  // the desktop app's higher presets (appHooks.wide) keep more of the woods past NEAR_TREES_M -- those far off
  // OUTER_THICK as many again for each band as wide as the web's --, from a stream of their own: the web's trees, the
  // same for every rider, stay, the wood by the road too; past it more than scattered trees (the maintainer, 2026-12-18)
  const wide = appHooks.wide || 1;
  if (wide > 1 && keepFar < 1) {
    const more = clamp((most - nearOnes) * (1 + OUTER_THICK * (wide - 1)) / Math.max(1, far), 0, 1), also = (more - keepFar) / (1 - keepFar);
    const rr = rng((baseId(T.route).length * 977 + 13) ^ 0x68e31da4);
    places.forEach(p => { if (!p.near && !p.kept && rr() < also) add(p.x, p.z, p.kind, rr); });
  }
}
// A route's turning circles (turn_on_road.py's "circles", [[lat, lon, radius]]): each at its road's height, a ring
// round it for the land to sink under
function turningCircles(T, route) {
  return (route.circles || []).map(([lat, lon, r]) => {
    const c = xzOf(T, [lat, lon]);
    return { x: c.x, z: c.z, r, y: routeNearest(T, c.x, c.z).y, ring: Array.from({ length: 24 }, (_, k) => [c.x + Math.cos(k / 24 * Math.PI * 2) * r, c.z + Math.sin(k / 24 * Math.PI * 2) * r]) };
  });
}
// asphalt without lines, as the road's, a tile every 8 m
const circleMats = new Map(); // by the asphalt's colour
function circleMat(road) {
  if (circleMats.has(road)) return circleMats.get(road);
  const tex = canvasTex(256, 256, (g, w, h) => asphalt(g, w, h, road));
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.repeat.set(4, 4);
  circleMats.set(road, new THREE.MeshLambertMaterial({ map: tex }));
  return circleMats.get(road);
}
// A road's banks: the land's cells, 40 m across, cannot follow a road, and the land is laid 1.2 m under it (terrainH),
// so the road and its shoulders stood over it with nothing under their edges -- on every route a rider looked under the
// road (the maintainer, 2026-12-01), and a gorge's road hung over its slope by up to 30 m on the Cosmostation. Where
// the land beside the road lies under it, a bank closes it: from the road's edge a shelf as wide as its shoulder or
// pavement may be, just under them -- itself the shoulder where none is drawn, at a road meeting it --, then a slope
// down at FILL_SLOPE to the land. Toward another stretch of road it comes down to that one's bank, steeper where it
// would reach that one's shoulder: ended half way, a serpentine's fill hung over the stretch below like a roof. One
// that meets nothing within FILL_MAX_M ends on the land there. Coloured as the land round it, earthier at the road's
// edge -- a fill of earth, as big as the land's own slopes, stood out as a wall. None on a bridge, nor where `kept`
// keeps the land as it is (buildWorld's).
// a shelf lies SHELF_UNDER_M under the shoulder's height (the road's middle and the shoulder's lift), under the
// shoulder drawn on it -- this way's, or the first way's where a road is ridden again: at BANK_UNDER_M, 2 cm under the
// shoulder, it crossed it where the road is tilted across and the other way's shelf lay in it, white over the snow
// line: flat white sheets on the shoulder (the maintainer, 2026-12-19). At a road's mouth, where no shoulder is, its
// own height (MOUTH_UNDER_M).
const SHELF_UNDER_M = .1;
const CORNER_LEVEL_M = .5; // two of the route's stretches no further apart in height meet at a turn, not one above the other
const FILL_SLOPE = 1.5, FILL_MAX_M = 80, STREET_OFF_M = .5, BANK_MIN_M = .15, BANK_UNDER_M = .02, BRIDGE_END_M = 2, KEEP_CLEAR_M = .3, MOUTH_UNDER_M = .07, MOUTH_NEAR_M = .5, MOUTH_OUT_M = 8, MOUTH_ALONG_M = 60;
// The mouths of the roads round the route that end on it (within half its road and 3 m, as addRoads joins them), as
// roadsNear takes them: each one from where it leaves the route's road out to MOUTH_OUT_M past its edge, MOUTH_ALONG_M
// of it at most -- one meeting the route at a slant reaches past the shelf only further along; one inside the route's
// road is the route's own street there, Kyrbaltabay's for 60 m (review, 2026-12-04). A street running beside the
// route keeps the shelf under it, as before: stopped there, a trench 1.2 m deep showed
function mouthsOf(T, roads) {
  const out = [];
  roads.filter(x => !x.onward).forEach(x => {
    const q = along(x.pts.map(p => xzOf(T, p)), 1);
    for (const line of [q, [...q].reverse()]) {
      const half = wideHalf(T, routeNearest(T, line[0].x, line[0].z).s);
      if (routeGap(T, line[0].x, line[0].z) >= half + 3) continue;
      const k0 = line.findIndex(p => routeGap(T, p.x, p.z) >= half);
      if (k0 < 0) continue;
      const rest = line.slice(k0), k = rest.findIndex(p => routeGap(T, p.x, p.z) > half + MOUTH_OUT_M);
      out.push({ w: x.w, q: rest.slice(0, Math.min(k < 0 ? rest.length : k + 1, MOUTH_ALONG_M + 1)) });
    }
  });
  return roadsNear(T, out);
}
function addFills(grp, T, W, ground, kept, onOnward, scenery) {
  const { edge: edgeAt, shelf, paved, lift, room, palette, onward, circles, side: sideWide, mouths, parts } = scenery;
  // by a kids' map's sea the land itself comes up to the road's edge (js/land.js cutLand): only a notch between its cells
  // is left under the shelf, closed straight down -- a bank out of one ran as a lone strip 20 m down the serpentine's
  // cliff. A real coast's banks go down to their land as everywhere (review)
  const reach = T.route.sea && T.route.biomes ? .5 : FILL_MAX_M;
  const P = [], I = [], C = [], o = {}, bridges = (T.route.bridges || []).map(([a, b]) => [T.ptS[a] - BRIDGE_END_M, T.ptS[b] + BRIDGE_END_M]).concat(T.hump ? T.hump.spans : [], T.trenches.length ? overCuts(T) : [], T.route.hung || []);
  // on a road going on past a turn, as its band lies: across from its line, never round its first point -- taken as a
  // disc there, the road going on from Granfondo's far U-turn took the bank under the median island's tip behind it
  const onwardNear = (x, z, more = 0) => (T.onwardLines || []).some(({ r, q, box }) => { // more: metres past its edge
    if (x < box[0] || x > box[1] || z < box[2] || z > box[3]) return false;
    for (let j = 0; j + 1 < q.length; j++) {
      const a = q[j], b = q[j + 1], dx = b.x - a.x, dz = b.z - a.z, L2 = dx * dx + dz * dz || 1, f = ((x - a.x) * dx + (z - a.z) * dz) / L2;
      if (f >= 0 && f <= 1 && Math.abs((x - a.x) * dz - (z - a.z) * dx) / Math.sqrt(L2) < r.w / 2 + more) return true;
    }
    return false;
  });
  // just under a road going on there; where it bends past its own end it has no height to give: taken for nought, a bank's
  // foot lay at the level of the sea (Granfondo at 1.44 km, review, 2026-12-28)
  const underOnward = (x, z) => (onwardHeight(T, x, z) ?? Infinity) - MOUTH_UNDER_M;
  // nor over a levelled street lower beside it: one along the Small ring lay under its grass for a kilometre (2027-01-02)
  const street = p => T.levels.at(p.x, p.z) ?? Infinity;
  // the land's slope near a road, earthier at the road's edge; a gorge's stony and snowy with the height as the land round it
  const slope = new THREE.Color(palette.slope), earth = new THREE.Color(palette.edge), rock = new THREE.Color(0x837a6c), snow = new THREE.Color(0xeef2f5), c = new THREE.Color();
  const snowed = palette.own && T.route.land.snow && [], laid = [0, 0];
  const fillColour = (y, edge, s, x, z) => {
    if (palette.at && s != null) { const v = palette.at(s, x, z, y); return [v.r, v.g, v.b]; } // a kids' map's: its biome's verge
    c.copy(slope).lerp(earth, edge ? .45 : 0);
    if (palette.heights) c.lerp(rock, clamp((y - ROCK_FROM_M) / (ROCK_WHOLE_M - ROCK_FROM_M), 0, 1)).lerp(snow, clamp((y - SNOW_FROM_M) / (SNOW_WHOLE_M - SNOW_FROM_M), 0, 1));
    if (palette.own) { palette.own(s, x, z, y, c, laid); if (snowed) snowed.push(...laid); } // the land's own colours (js/land.js)
    return [c.r, c.g, c.b];
  };
  // another stretch's shelf at s metres, on its side towards (x, z)
  const o2 = {}, shelfAt = (s, x, z) => {
    let lo = 0, hi = T.N - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T.D[m] <= s) lo = m; else hi = m; }
    sampleAt(T, T.D[lo], o2);
    return shelf((x - o2.x) * o2.rx + (z - o2.z) * o2.rz > 0 ? 1 : 0, lo);
  };
  // from one sample's bank to the next one's: the shelf, then the slope
  const join = (p, q, s) => {
    const b = P.length / 3; P.push(...p, ...q);
    I.push(b, b + 1, b + 4, b, b + 4, b + 3, b + 1, b + 2, b + 5, b + 1, b + 5, b + 4);
    [[p, 0, 1], [p, 3, 1], [p, 6, 0], [q, 0, 1], [q, 3, 1], [q, 6, 0]].forEach(([v, j, e]) => C.push(...fillColour(v[j + 1], e, s, v[j], v[j + 2])));
  };
  for (const k of [0, 1]) {
    const side = k ? 1 : -1;
    let prev = null, was = null;
    for (let i = 0; i < T.N; i++) {
      const s = T.D[i];
      sampleAt(T, s, o);
      // the shelf from the road's edge to its shoulder's, just under the shoulder where one is drawn on it -- but at a
      // road's mouth, where a road meets the route, none: the bank from the road's edge, under the road meeting it
      // there (addRoads lays it 5 cm under the route's road). At the shoulder's height, the shelf hid the first metres
      // of every road meeting Medeu below its start, a gap in its shoulders with no road in it (the maintainer,
      // 2026-12-04)
      const edge = edgeAt(k, i), meets = !!(mouths && mouths[k][i]), top = meets ? o.y - MOUTH_UNDER_M : o.y + lift - SHELF_UNDER_M;
      const at = d => ({ x: o.x + o.rx * d * side, z: o.z + o.rz * d * side });
      let fill = null, from = meets ? edge : edge + shelf(k, i);
      // the shelf ends short of a lower street -- but under the pavement drawn on it, which hung over the street in the air
      // (the Small ring at 35.1 and 38.2 km, 2027-01-03): whole there, and straight down to the street at its edge
      for (let d = edge + paved(k, i), to = d; d < from; d += .25) if (street(at(d)) < top) from = Math.max(to, d - STREET_OFF_M);
      const r = at(edge), a = at(from), first = at(from + .5);
      // none out over a road going on past a turn: at Granfondo's far U-turn, made on the road, the bank lay over the
      // road going on ahead from it, the way between them grassed over (the maintainer, 2026-12-21); nor on its shoulder,
      // where the route's road comes out from under it (onwardCover)
      // by a cutting's wall with no pavement up to it the bank ends at that wall: the frontage road's edge stood open over
      // the land there (Granfondo at 1.32 km, 2026-12-28)
      const wall = room.wall[k][i];
      // onto a square none: level with the road, it showed the bank's edge as a green line along the lanes (Medeu, 2026-12-28)
      if (!onOnward(i) && (room[k][i] >= 1 || wall > 1) && !onSquare(T, first.x, first.z) && !onRoadOf(T, a.x, a.z) && !kept(a.x, a.z) && !bridges.some(([p, q]) => s >= p && s <= q)
        && !onwardNear(first.x, first.z, T.onwardOn[i] === UNDER_ONWARD ? sideWide || 0 : 0)) {
        // where the land beside the road lies under it: under the shoulder's height, as before the shelf sank under
        // it -- measured from the shelf, the land 15 to 23 cm under the shoulder lost its bank (review)
        if (ground(first.x, first.z) < (meets ? top : o.y + lift - BANK_UNDER_M) - BANK_MIN_M) {
          // that wall only under a pavement: by a street's mouth, where none is drawn, the street lies centimetres under the
          // road's edge, and the bank ended there, the land a metre lower left open beside it (review)
          let end = !meets && paved(k, i) && street(a) < top ? { ...a, y: street(a) } : null, last = null, step = null;
          // back from d to that other stretch's edge: half a metre out the bank lay on its asphalt (Granfondo by its
          // start, one of Al-Farabi's halves on the land, the other down a tunnel's ramp beside it)
          // nor into another stretch's cutting: through its wall the bank stood green along its foot (Al-Farabi's underpass at
          // 0.75 km of Granfondo, 2026-12-28)
          const cut = n => tunnelZones(T).some(z => n.s > z.s0 && n.s < z.s1);
          const walled = p => {
            const n = routeNearest(T, p.x, p.z); if (!cut(n)) return false;
            sampleAt(T, n.s, o2); return Math.abs((p.x - o2.x) * o2.rx + (p.z - o2.z) * o2.rz) < wallAt(T, 1, n.s) + CUT_WALL_M + .05;
          };
          const clear = d => { while (d > from && (onRoadOf(T, at(d).x, at(d).z) || walled(at(d)))) d -= .1; return Math.max(d, from); };
          // out to the land; past the middle to another stretch, down to its bank -- a road ridden out and back is its
          // own neighbour, which roomBeside counts: not here
          for (let d = from + .5; d <= from + reach && !end; d += d < from + 4 ? .5 : 1) {
            const q = at(d), y = top - (d - from) / FILL_SLOPE, g = ground(q.x, q.z), gap = routeGap(T, q.x, q.z);
            // down to a road going on that lies lower beside it, not over it: half a metre deep on the ring road's edge lane by
            // Granfondo's big lap (review, 2026-12-28)
            const road = Math.min(onwardNear(q.x, q.z) ? underOnward(q.x, q.z) : Infinity, street(q));
            if (wall && d > edge + wall) { const e = at(edge + wall); end = { ...e, y: ground(e.x, e.z) }; }
            else if (road < y) { let e = d; while (e > from && (onwardNear(at(e).x, at(e).z) || street(at(e)) < Infinity)) e -= .1; end = { ...at(e), y: road }; }
            else if (g >= y) { const e = clear(d); if (e <= from) break; end = { ...at(e), y: g }; } // no room between the two: no bank
            else if (gap < d - 1) {
              // another stretch's, not this one's own on the inside of its bend, nearer than straight out
              const n = routeNearest(T, q.x, q.z), along = Math.abs(n.s - s), own = Math.min(along, T.L - along) < 2 * d + W;
              if (!own && cut(n)) { if (walled(q)) end = { ...at(clear(d)), y: top }; } // level up to its wall
              else if (!own) {
                // that stretch's road and shoulder kept clear: its shelf runs out to `keep`, its bank down from there. A
                // fill reaching them still over that bank ends at the last step clear of them, at the bank's height
                // there, steeper than FILL_SLOPE -- it lay over the shoulder and the road of the stretch below on the
                // Cosmostation's serpentines (the maintainer, 2026-12-02)
                // that stretch's bank from its shelf's height, SHELF_UNDER_M under its shoulder (review)
                const sp = roadSpan(T, n.s), keep = Math.max(-sp.lo, sp.hi) + shelfAt(n.s, q.x, q.z) + KEEP_CLEAR_M, bank = g2 => n.y + lift - SHELF_UNDER_M - Math.max(0, g2 - keep) / FILL_SLOPE;
                const theirs = bank(gap);
                // reached them at once, the step before is the last one clear of them
                if (gap < keep && !last && step) last = { ...step, theirs: bank(routeGap(T, step.x, step.z)) };
                if (gap < keep) end = last ? { x: last.x, y: Math.min(last.y, last.theirs), z: last.z } : { ...at(clear(d)), y: Math.min(y, theirs) };
                else if (theirs >= y) end = { x: q.x, y, z: q.z };
                else last = { x: q.x, y, z: q.z, theirs };
              }
            }
            if (!end && d + 1 > from + reach) end = { x: q.x, y: g, z: q.z };
            step = { x: q.x, y, z: q.z };
          }
          if (end) fill = [r.x, top, r.z, a.x, top, a.z, end.x, end.y, end.z];
        }
      }
      // where a dual road's other half goes its own way the edge comes in by its whole width at once: a band of bank lay
      // across its lanes there
      if (fill && prev && (k || !parts(i))) join(prev, fill, s);
      // by a turn off the route's own road it runs on along the edge, each of its lines up to the other stretch's asphalt:
      // a dark hollow was left there under the avenue's grass (Industrial Zone at 8.72 km, review, 2026-12-27)
      const own = fill || prev, [off, on] = fill ? [r, was] : [was, r];
      if (was && !fill !== !prev && !onRoadOf(T, off.x, off.z) && onRoadOf(T, on.x, on.z) && Math.abs(routeNearest(T, on.x, on.z).y - own[1]) < CORNER_LEVEL_M) {
        const corner = [0, 3, 6].flatMap(j => {
          let a = 0, b = 1; const to = f => [own[j] + (on.x - off.x) * f, own[j + 2] + (on.z - off.z) * f];
          for (let n = 0; n < 6; n++) { const f = (a + b) / 2, [x, z] = to(f); if (onRoadOf(T, x, z) || onwardNear(x, z)) b = f; else a = f; }
          // by that stretch's road no higher than its own bank: a piece ended upright on the asphalt, 8 cm high, by the Cosmostation's great
          // block; the shelf's end nowhere higher: inside its hairpins, where the road falls, a piece lay 9 cm over the shoulder
          const [x, z] = to(a), n = routeNearest(T, x, z), beside = j < 6 || n.d <= halfAt(T, n.s) + shelfAt(n.s, x, z);
          return [x, beside ? Math.min(own[j + 1], n.y + lift - SHELF_UNDER_M) : own[j + 1], z];
        });
        // but where its foot would hang over the land: a ledge lay across the shoulder inside the Cosmostation's hairpin at 24.33 km
        if (ground(corner[6], corner[8]) > corner[7] - BANK_MIN_M) join(...(fill ? [corner, fill] : [prev, corner]), s);
      }
      prev = fill; was = r;
    }
  }
  // a slope from (x, z) at top, out along (ux, uz) down to the land: [x, top, z, x', y', z']. Up to the route's own road
  // at most, as its own banks end by another stretch's: from the Eastern Bypass's median the grass lay over the edge line
  // of the road turning off it (Shirokaya Shchel at 4.64 km, review, 2026-12-27). And down to another road going on that
  // lies lower, one of `others`: the ring road's one half had the other's bank on its edge lane (review, 2026-12-28)
  const slopeOut = (x, z, top, ux, uz, others = () => false) => {
    for (let d = .5; ; d += .5) {
      const y = top - d / FILL_SLOPE, met = overRoute(x + ux * d, z + uz * d), at = () => ({ x: x + ux * d, z: z + uz * d });
      const road = Math.min(others(x + ux * d, z + uz * d, 0) ? underOnward(x + ux * d, z + uz * d) : Infinity, street(at()));
      if (road < y) { while (d > 0 && (others(x + ux * d, z + uz * d, 0) || street(at()) < Infinity)) d -= .1; return [x, top, z, x + ux * d, road, z + uz * d]; }
      if (!met && ground(x + ux * d, z + uz * d) < y && d < FILL_MAX_M) continue;
      while (d > 0 && overRoute(x + ux * d, z + uz * d)) d -= .1;
      return [x, top, z, x + ux * d, ground(x + ux * d, z + uz * d), z + uz * d];
    }
  };
  const strip = lines => lines.forEach((cur, j) => {
    const prev = lines[j - 1]; if (!prev) return;
    const b = P.length / 3; P.push(...prev, ...cur); I.push(b, b + 1, b + 3, b, b + 3, b + 2);
    [[prev, 0, 1], [prev, 3, 0], [cur, 0, 1], [cur, 3, 0]].forEach(([q, j, e]) => C.push(...fillColour(q[j + 1], e, null, q[j], q[j + 2])));
  });
  // the road going on past a turn and the circle a road ends in: a bank under their edges too, where they stand over the
  // land -- the Cosmostation's circle at its top and the road on past its turn at its start stood over it. The road's
  // from its shoulders' edge, at their height, as the route's own road's: from the asphalt's edge, under the route's
  // shoulders, it showed as a step where the route's ended at the turn (the maintainer, 2026-12-04). Where no shoulder
  // is drawn, from the asphalt's edge: a bank a shoulder out left a dark gap beside the road (review, 2026-12-04)
  const runs = lines => { let cur = []; lines.forEach(l => { if (l) cur.push(l); else { strip(cur); cur = []; } }); strip(cur); };
  // across a bank's end and the shoulder over it, `wide` metres, from their top down to the land: up to the route's asphalt,
  // where it stood across the edge line (Granfondo at 1.85 km, review, 2026-12-27)
  const cap = ([x, top, z, fx, g, fz], wide) => {
    const v = P.length / 3, D = Math.hypot(fx - x, fz - z) || 1, inner = w => [x - (fx - x) / D * w, z - (fz - z) / D * w];
    while (wide > 0 && inRoad(T, ...inner(wide)) > 0) wide -= .1;
    const [ix, iz] = inner(Math.max(0, wide));
    P.push(ix, top, iz, x, top, z, fx, g, fz, ix, g, iz); I.push(v, v + 1, v + 2, v, v + 2, v + 3);
    [[top, 1], [top, 1], [g, 0], [g, 0]].forEach(([y, e]) => C.push(...fillColour(y, e, null, x, z)));
  };
  const overRoute = (x, z) => inRoad(T, x, z) > -.5 && !onOnward(sampleOf(T, routeNearest(T, x, z).s)); // as wide as it is there: a slip road off an avenue is half as wide
  for (const r of onward) {
    const line = (T.onwardLines || []).find(l => l.r === r), { q, floor, ys } = line || onwardProfile(T, W, r, ground);
    // nor on another road going on that it crosses: a centimetre or two higher there, the one's bank showed as a line
    // of grass across the other's asphalt (Industrial Zone, the 8th Line)
    const others = roadsNear(T, (T.onwardLines || []).filter(m => m.r !== r).map(m => ({ w: m.r.w, q: m.q })));
    const onRoad = (x, z) => overRoute(x, z) || others(x, z, 0) || onSquare(T, x, z); // and none on a square: a patch of grass lay on the asphalt of Medeu's turn
    for (const [k, side] of [[0, -1], [1, 1]]) {
      // by the points its shoulder is laid by (addOnwardShoulders): by its own alone, 4 m apart, a hole lay between the two
      // at a side street's mouth (review, 2026-12-26). None down its own cutting, between its walls, or on a deck
      const pts = line && line.sides ? line.sides[k] : q.map((p, i) => {
        const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
        const none = floor[i] < ground(p.x, p.z) - .3 || (line && onwardDeck(T, line)[i]);
        return { x: p.x, z: p.z, rx: -(b.z - a.z) / L * side, rz: (b.x - a.x) / L * side, low: ys[i], wide: sideWide || 0, none };
      });
      // from its shoulder's outer edge, with no shelf under the shoulder: at SHELF_UNDER_M a slit would open under it
      const edge = ({ x, z, rx, rz, low }, wide) => ({ x: x + rx * (r.w / 2 + wide), z: z + rz * (r.w / 2 + wide), top: low + (wide ? lift : .05) - BANK_UNDER_M, nx: rx, nz: rz });
      const bank = ({ x, z, top, nx, nz }) => ground(x + nx * .5, z + nz * .5) < top - BANK_MIN_M ? slopeOut(x, z, top, nx, nz, others) : null;
      const over = p => { const e = edge(p, p.wide); return onRoad(e.x, e.z); }; // the route's own road where that is drawn, which has its own banks there
      const lines = pts.flatMap((p, i) => {
        if (p.none) return [null];
        const was = pts[i - 1], on = over(p), here = on ? null : bank(edge(p, p.wide));
        if (!was || was.none || over(was) === on) return [here];
        // up to that road's edge, between the two points: ended at a point, 4 m short of a slip road's mouth, the land lay bare there
        // -- but by another road's, where the shoulder itself narrows to the asphalt's edge
        const { wide } = on ? was : p, [a, b] = [was, p].map(x => edge(x, was.mouth || p.mouth ? x.wide : wide)), mix = f => Object.fromEntries(Object.keys(a).map(key => [key, a[key] + (b[key] - a[key]) * f]));
        let off = on ? 0 : 1, up = 1 - off;
        for (let n = 0; n < 6; n++) { const f = (off + up) / 2, m = mix(f); if (onRoad(m.x, m.z)) up = f; else off = f; }
        return [bank(mix(off)), here];
      });
      runs(lines);
      // where the road going on begins past a side road's mouth, no shoulder of the route's before it: open, its bank and
      // shoulder were a black hollow to the rider coming up to the turn (audit, 2026-12-24)
      if (lines[0]) cap(lines[0], pts[0].wide / 2); // the inner half is over the route's own bank
    }
  }
  for (const c of circles) {
    const top = c.y + ROAD_LIFT_M + .01 - BANK_UNDER_M, ring = [];
    for (let a = 0; a <= 360; a += 7.5) {
      const ux = Math.cos(a * Math.PI / 180), uz = Math.sin(a * Math.PI / 180), x = c.x + ux * c.r, z = c.z + uz * c.r;
      ring.push(ground(x + ux * .5, z + uz * .5) < top - BANK_MIN_M ? slopeOut(x, z, top, ux, uz) : null);
    }
    runs(ring);
  }
  faceUp(P, I);
  const m = meshOf(grp, P, I, litFromAbove(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })), 'fills');
  if (m) m.geometry.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
  if (m && snowed) m.geometry.setAttribute('snowed', new THREE.Float32BufferAttribute(snowed, 2));
  return m ? surfaceOf(m.geometry.attributes.position.array, I) : () => null; // the banks' top as drawn, for what stands on them
}
// A mountain road's guardrail from rails.from to rails.to (each [latitude, longitude], on the route's first pass), on
// a side whose land falls away RAIL_DROP_M within RAIL_LOOK_M of its edge -- past the shelf the road lies on, about 10 m
// wide on a land drawn finer by the road (js/land.js): 2.5 m in 6 left 150 m of the 3.3 km of rail above the lake
// (review, 2026-12-26) --: a beam in black and white on posts on the
// shoulder; and at a turn tighter than RAIL_TURN_DEG in 40 m, red and white chevrons -- signs 1.34.1 and 1.34.2,
// "direction of the turn" -- the road from Big Almaty Lake up to the Cosmostation, as the maintainer's photograph has it,
// whatever a film shows (the maintainer, 2026-12-28: black on yellow for a while, they are red again). Its beams alone left
// out where "beam" is false: the route's "edges" tell them, by a film.
// Placed as GOST R 52289-2019, 5.2.36 has them (the maintainer, 2026-12-03): on the curve's outside, where the lane
// leading into it runs on straight, at least four over the curve, at most 20 m apart, 1.5 to 2.0 m up; their fronts to
// the riders coming (5.1.5), their nearest edge 0.5 to 2.5 m off the carriageway (5.1.7). Two on one post, each turned
// to its riders, stood as a cross. The board's size is a guess: the standard's table was not to be had.
const RAIL_DROP_M = 5, RAIL_LOOK_M = 20, RAIL_MOUTH_M = 6, RAIL_OFF_M = .7, RAIL_POST_M = 4, RAIL_TURN_DEG = 100;
// the curve: where the road turns tighter than CHEVRON_ARC_R_M within CHEVRON_REACH_M of its tightest point; the signs
// CHEVRON_APART_M apart along the road's middle (further apart at the outside's edge, under 20 m there), their foot
// CHEVRON_FOOT_M up, the middle of the range on a slope, and their middle CHEVRON_OFF_M beyond the edge -- a board
// square to the edge keeps 0.7 m off it
const CHEVRON_ARC_R_M = 60, CHEVRON_REACH_M = 80, CHEVRONS_MIN = 4, CHEVRON_APART_M = 12, CHEVRON_FOOT_M = 1.75, CHEVRON_OFF_M = 1.5;
function addRails(grp, T, W, rails, ground, onRoad) {
  const firstPass = p => { const q = proj(p[0], p[1], T.origin); return T.D[firstPassAt(T, q.x, q.z)]; };
  const s0 = firstPass(rails.from), s1 = firstPass(rails.to), o = {};
  const painted = { rail: ['#f2f2ee', '#1d1f22'], stripes: RAIL_STRIPES, sky: true }, turn = RAIL_STRIPES[0] + RAIL_STRIPES[1], stripes = canvasTex(256, 32, railPaint(painted.rail, RAIL_STRIPES)); // js/roadside.js
  stripes.wrapS = THREE.RepeatWrapping;
  const P = [], UV = [], I = [], posts = [];
  for (const side of rails.beam === false ? [] : [-1, 1]) {
    let prev = null;
    for (let s = s0, k = 0; s <= s1; s += 2, k++) {
      sampleAt(T, s, o);
      const at = d => ({ x: o.x + o.rx * d * side, z: o.z + o.rz * d * side }), q = at(W / 2 + RAIL_LOOK_M), e = at(W / 2 + RAIL_OFF_M), m = at(W / 2 + RAIL_MOUTH_M);
      // none across a road meeting the route there: the Panorama's car park was railed off
      const steep = ground(q.x, q.z) < o.y - RAIL_DROP_M && !onRoad(e.x, e.z) && !onRoad(m.x, m.z);
      if (!steep) { prev = null; continue; }
      const cur = [e.x, o.y, e.z, s];
      if (prev) {
        const b = P.length / 3;
        P.push(prev[0], prev[1] + .6, prev[2], prev[0], prev[1] + .92, prev[2], cur[0], cur[1] + .6, cur[2], cur[0], cur[1] + .92, cur[2]);
        UV.push(prev[3] / turn, 0, prev[3] / turn, 1, s / turn, 0, s / turn, 1);
        I.push(b, b + 2, b + 1, b + 1, b + 2, b + 3);
      }
      if (k % (RAIL_POST_M / 2) === 0) posts.push({ x: e.x, y: o.y, z: e.z }); // a post every RAIL_POST_M: by the step's count -- by the metre, a start on an odd one had none
      prev = cur;
    }
  }
  if (I.length) {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(UV, 2)); g.setIndex(I);
    g.setAttribute('normal', new THREE.Float32BufferAttribute(P.map((_, i) => +(i % 3 === 1)), 3)); // lit by the sky, as edgeRail's
    const m = new THREE.Mesh(g, litFromAbove(new THREE.MeshLambertMaterial({ map: stripes, side: THREE.DoubleSide }))); m.name = 'rails'; Object.assign(m.userData, painted); grp.add(m);
  }
  if (posts.length) {
    const im = new THREE.InstancedMesh(new THREE.BoxGeometry(.12, 1, .12), new THREE.MeshLambertMaterial({ color: 0x8d9296 }), posts.length), M = new THREE.Matrix4();
    posts.forEach((p, i) => { M.makeTranslation(p.x, p.y + .35, p.z); im.setMatrixAt(i, M); });
    im.name = 'railPosts'; grp.add(im);
  }
  // chevrons on the outside of the tight turns, for the riders coming each way
  const chev = canvasTex(256, 96, (c, w, h) => {
    c.fillStyle = '#d23a2f'; c.fillRect(0, 0, w, h); c.fillStyle = '#ffffff';
    for (let k = 0; k < 3; k++) { const x = 40 + k * 72; c.beginPath(); c.moveTo(x, 10); c.lineTo(x + 34, h / 2); c.lineTo(x, h - 10); c.lineTo(x + 18, h - 10); c.lineTo(x + 52, h / 2); c.lineTo(x + 18, 10); c.fill(); }
  });
  const c = {}, grey = new THREE.MeshLambertMaterial({ color: 0x9aa0a6 }), face = printed(new THREE.MeshBasicMaterial({ map: chev }));
  const pole = new THREE.MeshLambertMaterial({ color: 0x8d9296 }), boardG = new THREE.BoxGeometry(1.6, .6, .05), postG = new THREE.BoxGeometry(.08, 3.2, .08);
  const heading = x => { sampleAt(T, x, c); return Math.atan2(c.tx, c.tz); }, turned = (p, q) => ((q - p + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
  const rate = x => Math.abs(turned(heading(x - 2), heading(x + 2))) / 4;
  let past = -Infinity;
  for (let s = s0 + 20; s <= s1 - 20; s += 4) {
    const turn = turned(heading(s - 20), heading(s + 20));
    if (Math.abs(turn) * 180 / Math.PI < RAIL_TURN_DEG || s < past) continue;
    // the turn's arc: about its tightest point, where the road turns tighter than CHEVRON_ARC_R_M
    let m = s; for (let x = s - 20; x <= s + 40; x++) if (rate(x) > rate(m)) m = x;
    let sa = m, sb = m;
    while (sa > m - CHEVRON_REACH_M && rate(sa - 1) > 1 / CHEVRON_ARC_R_M) sa--;
    while (sb < m + CHEVRON_REACH_M && rate(sb + 1) > 1 / CHEVRON_ARC_R_M) sb++;
    past = sb + 20;
    // a growing heading turns left (from facing +z to +x): its outside is on the right. Each way's signs stand on the
    // half of the arc its riders come into -- where their lane runs on straight --, CHEVRONS_MIN at least, at most
    // CHEVRON_APART_M apart, each with its front to them as they come and its arrows the way they turn
    const out = turn > 0 ? 1 : -1, mid = (sa + sb) / 2;
    [[sa, sb, 1, turn > 0], [sb, sa, -1, turn < 0]].forEach(([from, leave, way, left]) => {
      sampleAt(T, from, c); const fx = c.tx * way, fz = c.tz * way, n = Math.max(CHEVRONS_MIN, Math.ceil(Math.abs(mid - from) / CHEVRON_APART_M));
      for (let k = 0; k < n; k++) {
        sampleAt(T, from + (mid - from) * (k + .5) / n, c);
        const x = c.x + c.rx * (W / 2 + CHEVRON_OFF_M) * out, z = c.z + c.rz * (W / 2 + CHEVRON_OFF_M) * out;
        const board = new THREE.Mesh(boardG, [grey, grey, grey, grey, face, grey]);
        board.position.set(x, c.y + CHEVRON_FOOT_M + .3, z); board.rotation.order = 'YXZ'; board.rotation.y = Math.atan2(-fx, -fz);
        board.rotation.z = left ? Math.PI : 0; board.name = 'chevron'; board.userData = { way, from, leave }; grp.add(board);
        const post = new THREE.Mesh(postG, pole); post.position.set(x, c.y + .5, z); grp.add(post); // its foot down into the bank
      }
    });
  }
}
// Traffic lights where the route's road has them, turned to the riders coming on their side -- a ride's lights always green.
// Where a street comes in there (onRoad) one stands before it as they come, or else past it: on Medeu one stood in the
// middle of its street (review, 2026-12-27). One light for each way, on its own right, before its crossing: [lat, lon,
// heading, sign] -- where its riders go, in degrees from the north --, an arm over the road with a sign on it (js/roadside.js
// SIGNS), its stop line before it. OpenStreetMap has a point for each way of one crossing: with a pole on both sides at every one, the climb to Medeu
// met two and three pairs in a row (the maintainer, #802). One with no heading is such a point not looked at yet: a pole each side
const SIGNAL_ASIDE_M = 20, STOP_BEFORE_M = 2;
function addSignals(grp, T, W, list, ground, onRoad) {
  const o = {}, bins = new Map(), line = paintBin(bins), white = new THREE.Color(ZEBRA[1]);
  list.forEach(p => {
    const q = proj(p[0], p[1], T.origin), n = routeNearest(T, q.x, q.z);
    // on the route's road going on past its turn, by that road's edges: by the turn's, both of Dostyk's at Al-Farabi stood
    // in the middle of it before Medeu's finish (review, 2026-12-26)
    const by = (T.onwardLines || []).map(l => ({ l, n: nearestOn(l.q, q.x, q.z) })).find(x => x.n && x.n.d < n.d - 1);
    // m metres on along the road from there, its edge on that side
    const at = (m, side) => {
      if (by) {
        const a = by.l.q[by.n.j], b = by.l.q[by.n.j + 1], L = Math.hypot(b.x - a.x, b.z - a.z);
        o.tx = (b.x - a.x) / L; o.tz = (b.z - a.z) / L; o.rx = -o.tz; o.rz = o.tx; o.x = a.x + (b.x - a.x) * by.n.f + o.tx * m; o.z = a.z + (b.z - a.z) * by.n.f + o.tz * m;
      } else sampleAt(T, n.s + m, o);
      const off = ((by ? by.l.r.w / 2 : wallAt(T, side > 0 ? 1 : 0, n.s + m)) + 1.2) * side; // a dual road's left one past its other half
      return { x: o.x + o.rx * off, z: o.z + o.rz * off };
    };
    const told = p[2] != null, way = told && (at(0, 1), Math.sin(p[2] * Math.PI / 180) * o.tx - Math.cos(p[2] * Math.PI / 180) * o.tz > 0 ? 1 : -1);
    (told ? [way] : [-1, 1]).forEach(on => {
      const side = on * T.hand, free = m => { const p = at(m, side); return !onRoad(p.x, p.z); };
      let m = 0; while (m > -SIGNAL_ASIDE_M && !free(m * on)) m--;
      if (!free(m * on)) { m = 0; while (m < SIGNAL_ASIDE_M && !free(m * on)) m++; }
      const { x, z } = at(m * on, side), half = by ? by.l.r.w / 2 : halfAt(T, n.s), g = roadMast(told ? Math.min(half, MAST_ARM_M) : 0, p[3], true, T.hand);
      g.position.set(x, ground(x, z), z); g.rotation.y = Math.atan2(-o.tx * on, -o.tz * on); g.name = 'signal'; grp.add(g);
      if (!told || by) return;
      // across their own half, or a one-way road's whole width, or its other half's
      const O = otherOf(T), i = sampleOf(T, n.s), gap = O && O.w[i] ? O.gap[i] : 0, s = n.s - on * STOP_BEFORE_M;
      const [a, b] = !T.route.oneway ? (side > 0 ? [0, half] : [-half, 0]) : side > 0 ? [-half, half] : [-half - gap - (gap && O.w[i]), -half - gap];
      if (b > a) onAsphalt(line, T, s, s + ZEBRA_LINE_M, a, b, white);
    });
  });
  if (line.I.length) { const m = edgeMesh(line); m.name = 'paint'; grp.add(m); }
}
function addTrees(grp, list, many = false) { // many: a new route's thousands, their poplars of fewer faces
  // a kids' map's tree ('fairy') is its trunk alone here, its own model drawn over it (js/fairy.js)
  const kinds = { p: [], d: [], s: [] }; list.forEach(t => { if (kinds[t.k]) kinds[t.k].push(t); });
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P = new THREE.Vector3(), col = new THREE.Color();
  const trunkG = new THREE.CylinderGeometry(.18, .28, 1, 5, 1, true); trunkG.translate(0, .5, 0);
  const all = list.length; if (!all) return;
  const trunks = new THREE.InstancedMesh(trunkG, new THREE.MeshLambertMaterial({ color: 0x5a4a3a }), all); let ti = 0;
  trunks.name = 'trunks';
  const crowns = (geo, arr, f) => { if (!arr.length) return; const im = new THREE.InstancedMesh(geo, treeMat, arr.length); arr.forEach((t, i) => { f(t, i, im); M.makeTranslation(t.x, t.y, t.z); M.scale(S.set(1, t.s * (t.k === 's' ? 2.2 : 3), 1)); trunks.setMatrixAt(ti++, M); }); im.frustumCulled = false; grp.add(im); };
  const pG = many ? new THREE.SphereGeometry(1, 6, 5) : new THREE.SphereGeometry(1, 8, 6); pG.translate(0, 1, 0);
  crowns(pG, kinds.p, (t, i, im) => { P.set(t.x, t.y + 2.2 * t.s, t.z); S.set(1.7 * t.s, 8.5 * t.s, 1.7 * t.s); M.compose(P, Q.identity(), S); im.setMatrixAt(i, M); col.setHSL(.24 + Math.random() * .04, .35, .27 + Math.random() * .08); im.setColorAt(i, t.c ? col.set(t.c) : col); });
  const dG = new THREE.IcosahedronGeometry(1, 0); dG.translate(0, 1, 0);
  crowns(dG, kinds.d, (t, i, im) => { P.set(t.x, t.y + 2 * t.s, t.z); S.set(3.4 * t.s, 3 * t.s, 3.4 * t.s); M.compose(P, Q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.random() * 6), S); im.setMatrixAt(i, M); col.setHSL(.2 + Math.random() * .08, .4, .3 + Math.random() * .1); im.setColorAt(i, t.c ? col.set(t.c) : col); });
  const sG = new THREE.ConeGeometry(1, 1, 7); sG.translate(0, .5, 0);
  crowns(sG, kinds.s, (t, i, im) => { P.set(t.x, t.y + 1.2 * t.s, t.z); S.set(2.6 * t.s, 15 * t.s, 2.6 * t.s); M.compose(P, Q.identity(), S); im.setMatrixAt(i, M); col.setHSL(.38 + Math.random() * .05, .3, .17 + Math.random() * .06); im.setColorAt(i, t.c ? col.set(t.c) : col); });
  list.forEach(t => { if (t.k === 'fairy') { M.makeTranslation(t.x, t.y, t.z); M.scale(S.set(t.tw, t.trunk, t.tw)); trunks.setMatrixAt(ti++, M); } });
  trunks.count = ti; trunks.frustumCulled = false; grp.add(trunks);
}
// A range farther than this from the origin rises from the plain over the rest of the way, and is seen through a
// quarter of the haze beyond it: the scene's haze is there to hide where the ground ends near the road, and would
// hide a far range whole, which real air shows for a hundred kilometres. A range this near keeps the scene's haze.
const RANGE_CLEAR_M = 9500, RANGE_HAZE = .25;
// A range runs 150 km either way from the origin, so it never ends in view: 90 km in all ended 45 km to the east of
// Kyrbaltabay's, inside the view on the way back towards it, where the real range goes on; 400 columns keep its
// ridges about 750 m apart.
const RANGE_WIDE_M = 300000, RANGE_COLUMNS = 400;
function addMountains(grp, T, south, plain) {
  const near = T.maxZ + 2600, zStart = Math.max(near, south), ramp = Math.max(0, zStart - Math.max(RANGE_CLEAR_M, near)), W = RANGE_WIDE_M, D = 36000 + ramp;
  const g = new THREE.PlaneGeometry(W, D, RANGE_COLUMNS, 90 + Math.ceil(ramp / 400)); g.rotateX(-Math.PI / 2); g.translate(0, 0, zStart - ramp + D / 2 - 800);
  const p = g.attributes.position, cols = new Float32Array(p.count * 3), c = new THREE.Color(), forest = new THREE.Color(0x40563a), rock = new THREE.Color(0x7d766c), snow = new THREE.Color(0xf3f6f8), low = new THREE.Color(plain);
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = Math.max(p.getZ(i), zStart - 800), dz = z - zStart; // on the rise to the foot, the foot's height
    const ridge = clamp(dz / 7000, 0, 1), ridge2 = Math.exp(-Math.pow((dz - 14000) / 9000, 2));
    const n = fbm(x * .00018, z * .00018, 5), m = 1 - Math.abs(fbm(x * .0004 + 3, z * .0004, 4) * 2 - 1);
    let h = 900 + ridge * 900 + ridge2 * (1700 + n * 1700 + m * 900) + dz * .02;
    c.copy(forest).lerp(rock, clamp((h - 2300) / 600, 0, 1)); if (h > 3250 + n * 400) c.copy(snow);
    if (p.getZ(i) < z) { const f = clamp((p.getZ(i) - (zStart - 800 - ramp)) / ramp, 0, 1); h = lerp(T.minY - 30, h, f * f); c.lerp(low, 1 - f); }
    p.setY(i, h);
    cols[i * 3] = c.r; cols[i * 3 + 1] = c.g; cols[i * 3 + 2] = c.b;
  }
  g.setAttribute('color', new THREE.BufferAttribute(cols, 3)); g.computeVertexNormals();
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true });
  if (ramp > 0) farHaze(mat);
  const range = new THREE.Mesh(g, mat); range.name = 'range'; grp.add(range);
}
// beyond RANGE_CLEAR_M the land shows through a quarter of the scene's haze
function farHaze(mat) {
  const C = RANGE_CLEAR_M.toFixed(1), k = RANGE_HAZE.toFixed(2);
  mat.onBeforeCompile = sh => {
    sh.fragmentShader = sh.fragmentShader.replace('#include <fog_fragment>', THREE.ShaderChunk.fog_fragment
      .replace('#ifdef FOG_EXP2', '#ifdef FOG_EXP2\n\t\tfloat hazeDepth = vFogDepth < ' + C + ' ? vFogDepth : ' + C + ' + (vFogDepth - ' + C + ') * ' + k + ';')
      .replace('vFogDepth * vFogDepth', 'hazeDepth * hazeDepth'));
  };
  mat.customProgramCacheKey = () => 'far-range';
}
// A map's relief (js/maps.js): SRTM heights on a grid of latitude and longitude, the real mountains, hills and
// valleys round its routes, laid out from the route's origin and lowered by the Earth's curve as a rider sees it -- a
// peak 100 km off stands about 680 m lower, the air's bending taken off (0.87 of the drop). Over the scenery's own
// ground (x0..x1, z0..z1) it is not drawn: the two meet at that ground's edge, the ground come to the relief's own
// surface there (edgeLand, farReliefAt); beyond RANGE_CLEAR_M it shows through a quarter of the haze.
const EARTH_R = 6371000, REFRACTION = .87, RELIEF_EDGE = 400;
// The scenery's ground within RELIEF_EDGE of its edge comes to the far relief's surface, so the two meet there: the
// finer grids and a gorge's walls are the scenery's alone
function edgeLand(T, x, z, h, x0, x1, z0, z1) {
  const e = Math.min(x - x0, x1 - x, z - z0, z1 - z), far = e < RELIEF_EDGE ? farReliefAt(T, x, z) : null;
  if (far == null) return h;
  const k = clamp(e / RELIEF_EDGE, 0, 1);
  return far + (h - far) * k * k * (3 - 2 * k);
}
const reliefLow = rel => rel.low != null ? rel.low : (rel.low = rel.h.reduce((a, b) => Math.min(a, b), Infinity));
// the box (x0, z0, x1, z1) a relief drawn inside another covers, a little in from its edge, where the two surfaces are one
function reliefBox(T, g) {
  const a = proj(g.lat[0], g.lon[0], T.origin), b = proj(g.lat[0] + g.lat[1] * (g.lat[2] - 1), g.lon[0] + g.lon[1] * (g.lon[2] - 1), T.origin);
  return new THREE.Vector4(Math.min(a.x, b.x) + 30, Math.min(a.z, b.z) + 30, Math.max(a.x, b.x) - 30, Math.max(a.z, b.z) - 30);
}
// holes: boxes (x0, z0, x1, z1) it is left out of -- the scenery's own ground, a finer relief's; own: the route's own
// colours (js/land.js)
function addRelief(grp, T, rel, plain, holes, own) {
  const [la0, dla, nr] = rel.lat, [lo0, dlo, nc] = rel.lon, H = rel.h, O = T.origin;
  const P = new Float32Array(nr * nc * 3), cols = new Float32Array(nr * nc * 3), I = [];
  const c = new THREE.Color(), low = new THREE.Color(plain), forest = new THREE.Color(0x40563a), rock = new THREE.Color(0x7d766c), snow = new THREE.Color(0xf3f6f8);
  const o0 = proj(la0, lo0, O), o1 = proj(la0 + dla, lo0 + dlo, O), dx = 2 * (o1.x - o0.x), dz = 2 * (o1.z - o0.z); // two cells across, and along
  for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) {
    const k = i * nc + j, q = proj(la0 + i * dla, lo0 + j * dlo, O), m = H[k];
    const h = m - curveDrop(T, q.x, q.z); // over the scenery's own ground it is not drawn at all
    const n = fbm(q.x * .0004, q.z * .0004, 3);
    if (own) { // a route's own colours by height (js/land.js)
      own.tone(m + (n - .44) * 500, c);
      if (i && j && i + 1 < nr && j + 1 < nc) own.snowy(q.x, q.z, m, Math.hypot((H[k + nc] - H[k - nc]) / dz, (H[k + 1] - H[k - 1]) / dx), c);
    }
    else {
      c.copy(low).lerp(forest, clamp((m - 1100) / 500, 0, 1)).lerp(rock, clamp((m - 2300 - n * 300) / 500, 0, 1));
      if (m > 3300 + n * 400) c.copy(snow);
    }
    P[k * 3] = q.x; P[k * 3 + 1] = h; P[k * 3 + 2] = q.z; cols[k * 3] = c.r; cols[k * 3 + 1] = c.g; cols[k * 3 + 2] = c.b;
    if (i + 1 < nr && j + 1 < nc) I.push(k, k + nc, k + 1, k + 1, k + nc, k + nc + 1);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('color', new THREE.BufferAttribute(cols, 3));
  g.setIndex(I); g.computeVertexNormals();
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true }); farHaze(mat);
  // inside the scenery's box its own ground is the land: the relief's facets there, a kilometre across, stood through
  // it where it dips between their corners (Medeu's gorge, by up to 110 m), so they are left out
  const haze = mat.onBeforeCompile;
  mat.onBeforeCompile = sh => {
    haze(sh);
    sh.uniforms.holes = { value: holes };
    sh.vertexShader = 'varying vec2 vBoxXZ;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n  vBoxXZ = (modelMatrix * vec4(transformed, 1.0)).xz;');
    sh.fragmentShader = 'uniform vec4 holes[' + holes.length + '];\nvarying vec2 vBoxXZ;\n' + sh.fragmentShader.replace('void main() {', 'void main() {\n  for (int i = 0; i < ' + holes.length + '; i++) if (vBoxXZ.x > holes[i].x && vBoxXZ.x < holes[i].z && vBoxXZ.y > holes[i].y && vBoxXZ.y < holes[i].w) discard;');
  };
  mat.customProgramCacheKey = () => 'far-range-boxed' + holes.length;
  const relief = new THREE.Mesh(g, mat); relief.name = 'relief'; grp.add(relief);
}
// Where a line from (px, pz) along the unit (nx, nz) is within h of the segment a-b -- the band round it with round
// ends, convex, so the line is in it over one stretch -- into out as [enter, leave]; false where it never is. ends:
// which ends are round (1 a's, 2 b's), the others flat. No closure nor array made per call: the shoulders' room called
// it some 900 000 times building the Cosmostation's world (review, 2026-12-21)
function intoBand(px, pz, nx, nz, ax, az, bx, bz, h, out, ends = 3) {
  let enter = Infinity, leave = -Infinity;
  for (let e = 0; e < 2; e++) { // its round ends
    if (!(ends & (e ? 2 : 1))) continue;
    const qx = (e ? bx : ax) - px, qz = (e ? bz : az) - pz, t = qx * nx + qz * nz, off = qx * qx + qz * qz - t * t;
    if (off < h * h) { const w = Math.sqrt(h * h - off); if (t - w < enter) enter = t - w; if (t + w > leave) leave = t + w; }
  }
  const dx = bx - ax, dz = bz - az, L = Math.hypot(dx, dz);
  if (L > 1e-6) { // its box: along it from 0 to L, across it within h
    const ux = dx / L, uz = dz / L, u0 = (px - ax) * ux + (pz - az) * uz, v0 = -(px - ax) * uz + (pz - az) * ux;
    const un = nx * ux + nz * uz, vn = -nx * uz + nz * ux;
    let lo = -Infinity, hi = Infinity, hit = true;
    if (Math.abs(un) < 1e-9) hit = u0 >= 0 && u0 <= L;
    else { const a = -u0 / un, b = (L - u0) / un; lo = Math.min(a, b); hi = Math.max(a, b); }
    if (hit && Math.abs(vn) < 1e-9) hit = Math.abs(v0) <= h;
    else if (hit) { const a = (-h - v0) / vn, b = (h - v0) / vn; lo = Math.max(lo, Math.min(a, b)); hi = Math.min(hi, Math.max(a, b)); }
    if (hit && lo <= hi) { if (lo < enter) enter = lo; if (hi > leave) leave = hi; }
  }
  if (leave < enter) return false;
  out[0] = enter; out[1] = leave;
  return true;
}
