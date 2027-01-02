'use strict';
/* ---------------- Настоящие здания из OpenStreetMap (map.js маршрута) ---------------- */
// Подготовка зданий: метры, центр, радиус и сетка для быстрых проверок
function prepOSM(arr, colours, roofs, kinds) {
  const list = [], g = new Map(), cell = 40;
  (arr || []).forEach((a, ai) => {
    if (!Array.isArray(a) || a.length < 8) return;
    const h = a[0] / 10, mh = a[1] / 10; if (mh > .5) return; // части зданий на высоте пропускаем
    const ring = []; for (let i = 2; i + 1 < a.length; i += 2) ring.push([a[i] / 10, a[i + 1] / 10]);
    if (ring.length < 3) return;
    let cx = 0, cz = 0; ring.forEach(p => { cx += p[0]; cz += p[1]; }); cx /= ring.length; cz /= ring.length;
    let r = 0; ring.forEach(p => { r = Math.max(r, Math.hypot(p[0] - cx, p[1] - cz)); });
    const b = { ring, h: clamp(h, 1.5, 320), cx, cz, r, c: colours && colours[ai] ? parseInt(colours[ai].slice(1), 16) : null, roof: roofs && roofs[ai] || null, kind: kinds && kinds[ai] || null }; list.push(b);
    for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) { const k = cellKey(Math.floor(cx / cell) + i, Math.floor(cz / cell) + j); (g.get(k) || g.set(k, []).get(k)).push(b); } // by every cell it is looked for from
  });
  const over = (b, x, z, m) => Math.hypot(b.cx - x, b.cz - z) < b.r + m && (insideRing(b.ring, x, z) || ringGap(b.ring, x, z) < m);
  return {
    list,
    // inside a footprint or within m metres of its walls: hit() takes a building for the circle round it, which for a
    // grandstand 376 m long covers the road beside it
    near(x, z, m) { return list.some(b => over(b, x, z, m)); },
    at(x, z, m) { return (g.get(cellKey(Math.floor(x / cell), Math.floor(z / cell))) || []).filter(b => over(b, x, z, m)); }, // those of them, of a village's size
    hit(x, z) { const L = g.get(cellKey(Math.floor(x / cell), Math.floor(z / cell))); return !!L && L.some(b => Math.hypot(b.cx - x, b.cz - z) < b.r + 1.5); }
  };
}
function insideRing(ring, x, z) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [xi, zi] = ring[i], [xj, zj] = ring[j]; if ((zi > z) !== (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi) + xi) inside = !inside; }
  return inside;
}
function ringGap(ring, x, z) {
  let best = Infinity;
  for (let i = 0; i < ring.length; i++) { const [ax, az] = ring[i], [bx, bz] = ring[(i + 1) % ring.length], dx = bx - ax, dz = bz - az, f = clamp(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1), 0, 1); best = Math.min(best, Math.hypot(x - ax - dx * f, z - az - dz * f)); }
  return best;
}
// a route's own buildings -- footprints in latitude and longitude with a height each and a colour where OpenStreetMap
// gives one, a map's data -- packed as prepOSM reads a file's, in the route's metres
function routeBuildings(route, T) {
  return prepOSM(route.buildings.map(b => [b.h * 10, 0].concat(...b.pts.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x * 10, q.z * 10]; }))), route.buildings.map(b => b.c), route.buildings.map(b => b.roof), route.buildings.map(b => b.kind));
}
// A house's pitched roof ("roof": its colour, js/maps.js): the slopes of the smallest rectangle round its footprint, the
// ridge along the longer side, hipped where the house is near square, over the footprint alone: its eaves ROOF_EAVES_M out
// over the walls, and the walls -- a gable, a notch's -- up to it. Laid over the whole rectangle it hung metres out over a
// notch in two hundred houses beside the roads, and one looked up under it (the maintainer, 2026-12-27, of a mosque's dome).
// None for a footprint that fills under ROOF_FILL of that rectangle: a house with wings keeps its flat top, in that colour.
// It rises ROOF_RISE_M at the most, a wide shed's the flatter: as steep as a house's, one 40 m across stood by the
// Eastern Bypass as a grey pyramid over its 3 m walls (2026-12-26). b.h is the walls' height
const ROOF_RISE_M = 3.5, ROOF_PITCH = .48, ROOF_LIFT_M = .03, ROOF_EAVES_M = .45, ROOF_FILL = .72, HIP_UNDER = 1.35;
// each wall's way out of a ring of corners, way 1 or -1 by the way round they are told, and the ring m metres out over them
const wallsOut = (ring, way) => ring.map((p, i) => { const q = ring[(i + 1) % ring.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1; return [(q[1] - p[1]) / L * way, (p[0] - q[0]) / L * way]; });
const grownBy = (ring, out, m) => ring.map((p, i) => { const a = out[(i || ring.length) - 1], b = out[i], f = m / Math.max(.3, 1 + a[0] * b[0] + a[1] * b[1]); return [p[0] + (a[0] + b[0]) * f, p[1] + (a[1] + b[1]) * f]; });
function boxRound(ring) {
  let best = null;
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]); if (L < .5) return;
    const ux = (q[0] - p[0]) / L, uz = (q[1] - p[1]) / L, a = ring.map(r => r[0] * ux + r[1] * uz), b = ring.map(r => -r[0] * uz + r[1] * ux);
    const a0 = Math.min(...a), a1 = Math.max(...a), b0 = Math.min(...b), b1 = Math.max(...b), area = (a1 - a0) * (b1 - b0);
    if (!best || area < best.area) best = { area, ux, uz, a0, a1, b0, b1 };
  });
  return best;
}
// a round house -- a yurt, a dome, a hut of eight corners -- has a cone for its roof: four slopes over a ring of walls came out in lobes
const ROUND_BY = .82; // its nearest corner so far from its middle, of its farthest, and so wide the box round it is of its length: a hall of eight corners is twice as long as wide
function coneRoof(ring, top, push) {
  const n = ring.length, cx = ring.reduce((a, p) => a + p[0], 0) / n, cz = ring.reduce((a, p) => a + p[1], 0) / n, far = ring.map(p => Math.hypot(p[0] - cx, p[1] - cz)), r = Math.max(...far), b = n < 6 ? null : boxRound(ring);
  if (!b || Math.min(...far) < ROUND_BY * r || Math.min((b.a1 - b.a0) / (b.b1 - b.b0), (b.b1 - b.b0) / (b.a1 - b.a0)) < ROUND_BY) return false;
  const wide = (r + ROOF_EAVES_M) / r, rise = Math.min(r * ROOF_PITCH, ROOF_RISE_M), l = Math.hypot(rise, r), low = top + ROOF_LIFT_M - rise * (wide - 1), eaves = ring.map(p => [cx + (p[0] - cx) * wide, low, cz + (p[1] - cz) * wide]);
  eaves.forEach((a, i) => {
    const b = eaves[(i + 1) % n], up = (b[2] - a[2]) * (cx - a[0]) - (b[0] - a[0]) * (cz - a[2]) > 0;
    [[cx, top + ROOF_LIFT_M + rise, cz], ...(up ? [a, b] : [b, a])].forEach(p => push(p, [((a[0] + b[0]) / 2 - cx) / (r * wide) * rise / l, r / l, ((a[2] + b[2]) / 2 - cz) / (r * wide) * rise / l]));
  });
  return true;
}
function pitchedRoof(ring, area, top, push) {
  if (coneRoof(ring, top, push)) return true;
  const r = boxRound(ring); if (!r || area < ROOF_FILL * r.area) return false;
  // u along the longer side, v across it, from the middle
  const long = r.a1 - r.a0 >= r.b1 - r.b0, hu = (long ? r.a1 - r.a0 : r.b1 - r.b0) / 2 + ROOF_EAVES_M, hv = (long ? r.b1 - r.b0 : r.a1 - r.a0) / 2 + ROOF_EAVES_M;
  const ca = (r.a0 + r.a1) / 2, cb = (r.b0 + r.b1) / 2, cx = ca * r.ux - cb * r.uz, cz = ca * r.uz + cb * r.ux, U = long ? [r.ux, r.uz] : [-r.uz, r.ux], V = [-U[1], U[0]];
  // its slopes, each a height over u and v, [a, b, c] for a u + b v + c -- a hipped one's two ends too: the roof is the
  // lowest of them, ROOF_LIFT_M over the longer walls' top, which showed through it as a dotted line
  const rise = Math.min(hv * ROOF_PITCH, ROOF_RISE_M), k = rise / hv, high = top + ROOF_LIFT_M + rise - ROOF_EAVES_M * k, slopes = [[0, k, high], [0, -k, high]];
  if (hu / hv < HIP_UNDER) for (const e of [-k / .8, k / .8]) slopes.push([e, 0, high - rise + hu * k / .8]);
  const on = (f, p) => f[0] * p[0] + f[1] * p[1] + f[2], roofAt = p => Math.min(...slopes.map(f => on(f, p)));
  const lay = (p, y, n) => push([cx + U[0] * p[0] + V[0] * p[1], y, cz + U[1] * p[0] + V[1] * p[1]], [U[0] * n[0] + V[0] * n[2], n[1], U[1] * n[0] + V[1] * n[2]]);
  const between = (p, q, f) => [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f], cross = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  const foot = ring.map(p => [(p[0] - cx) * U[0] + (p[1] - cz) * U[1], (p[0] - cx) * V[0] + (p[1] - cz) * V[1]]).filter((p, i, a) => { const q = a[(i + 1) % a.length]; return Math.hypot(q[0] - p[0], q[1] - p[1]) > .05; });
  const next = (a, i) => a[(i + 1) % a.length], way = foot.reduce((a, p, i) => a + p[0] * next(foot, i)[1] - next(foot, i)[0] * p[1], 0) > 0 ? 1 : -1;
  const out = wallsOut(foot, way), eaves = grownBy(foot, out, ROOF_EAVES_M);
  slopes.forEach(f => { // the part of the eaves' outline where this slope is the lowest
    const part = slopes.reduce((ps, g) => g === f ? ps : ps.flatMap((p, i) => {
      const q = next(ps, i), a = on(g, p) - on(f, p), b = on(g, q) - on(f, q);
      return [...(a >= 0 ? [p] : []), ...((a >= 0) !== (b >= 0) ? [between(p, q, a / (a - b))] : [])];
    }), eaves), l = Math.hypot(f[0], 1, f[1]), n = [-f[0] / l, 1 / l, -f[1] / l];
    if (part.length > 2) THREE.ShapeUtils.triangulateShape(part.map(p => new THREE.Vector2(p[0], p[1])), []).forEach(t => {
      const [a, b, c] = t.map(i => part[i]); (cross(a, b, c) > 0 ? [a, c, b] : [a, b, c]).forEach(p => lay(p, on(f, p), n));
    });
  });
  foot.forEach((p, i) => { // each wall up to it, in pieces where one slope meets another over the wall
    const q = next(foot, i), cuts = [0, 1];
    slopes.forEach((f, a) => slopes.slice(a + 1).forEach(g => { const d = on(f, p) - on(g, p), e = d / (d - on(f, q) + on(g, q)); if (e > 0 && e < 1 && on(f, between(p, q, e)) < roofAt(between(p, q, e)) + 1e-6) cuts.push(e); }));
    const at = cuts.sort((a, b) => a - b).map(e => between(p, q, e)), n = [out[i][0], 0, out[i][1]];
    for (let j = 1; j < at.length; j++) {
      const [a, b] = way < 0 ? [at[j - 1], at[j]] : [at[j], at[j - 1]], ya = Math.max(top, roofAt(a)), yb = Math.max(top, roofAt(b)); if (Math.max(ya, yb) < top + .1) continue;
      [...(yb > top ? [[a, top], [b, top], [b, yb]] : []), ...(ya > top ? [[a, top], [b, yb], [a, ya]] : [])].forEach(([w, y]) => lay(w, y, n));
    }
  });
  return true;
}
// whether a face of it is a wall's under it, by its normal: it is of the walls' colour, not of tiles
const gableWall = n => Math.abs(n[1]) < .05;
// a hall's walls: HALL_PIECE_M of them on the picture, a joint between two sheets at every metre, and a plinth darker than they
// are for the lower half of HALL_FOOT_M over the ground, one row of the picture up from there
const HALL_PIECE_M = 4, HALL_FOOT_M = 1.4, SHED_M2 = 15; // the last: a shed or a kiosk smaller than that on the ground has no windows either
function hallSheets() {
  const t = canvasTex(128, 32, (g, w, h) => {
    g.fillStyle = '#fff'; g.fillRect(0, 0, w, h);
    g.fillStyle = 'rgba(0,0,0,.035)'; for (let x = 4; x < w; x += 8) g.fillRect(x, 0, 3, h);
    g.fillStyle = 'rgba(0,0,0,.2)'; for (let x = 15; x < w; x += 32) g.fillRect(x, 0, 1, h);
    g.fillStyle = 'rgba(40,38,34,.42)'; g.fillRect(0, h / 2, w, h / 2);
  });
  t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping; return t;
}
// Все здания маршрута — одна геометрия: стены, крыша, цвет фасада в вершинах
// ground(x, z): the land as drawn (js/world.js groundOf); a building goes down to the lowest of it under its walls,
// every BUILDING_FOOT_STEP metres along them, its roof as high over the land at its middle as it was
const BUILDING_FOOT_STEP = 10, HOUSE_WALL_STEP = 2, HOUSE_OVER_PAVED_M = 1.2; // the last: a wall may stand so far in over a pavement's edge, as wide as a guess
function footOf(ring, ground) {
  let low = Infinity;
  for (let i = 0; i < ring.length; i++) {
    const p = ring[i], q = ring[(i + 1) % ring.length], n = Math.max(1, Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / BUILDING_FOOT_STEP));
    for (let k = 0; k < n; k++) low = Math.min(low, ground(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n));
  }
  return low;
}
// a sight stands in for the house on its spot; a place draws nothing and a fountain plays between houses, so theirs stay: the
// houses round a yard's fountain went on five routes, and the cafe and the substation riders know (review, 2026-12-27)
const HOUSES_STAY = ['place', 'fountain'];
function addOSMBuildings(grp, T, lms, osmB, ground) {
  // a house goes by its road and the shoulder beside it as wide as they are there, both halves of a dual one: by the route's
  // widest road and 5.5 m beside it the shops right at the small ring's pavement went, and fifty houses along the
  // Cosmostation's lanes, whose route says nothing of its shoulders
  const paved = besideRoad(T), onPaved = (x, z, more = 0) => {
    const n = routeNearest(T, x, z), i = sampleOf(T, n.s), k = (x - T.X[i]) * -T.TZ[i] + (z - T.Z[i]) * T.TX[i] >= 0 ? 1 : 0;
    return n.d < edgeOn(T, k, i) + Math.max(0, paved[k][i] - HOUSE_OVER_PAVED_M) + more || (!more && inRoad(T, x, z) > 0);
  };
  // never on the road itself, by a shoulder of half a metre, nor across it between two corners of its own: every
  // HOUSE_WALL_STEP metres of its walls, of the houses near enough (review, 2026-12-26). One may stand on a tunnel's roof
  const roofed = (x, z) => T.route.tunnels && cutGround(T, routeNearest(T, x, z).s) != null;
  const onWay = ({ cx, cz, r, ring }) => onPaved(cx, cz, r + HOUSE_WALL_STEP) && ring.some((p, i) => {
    const q = ring[(i + 1) % ring.length], n = Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / HOUSE_WALL_STEP) || 1;
    const at = k => [p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n];
    return Array.from({ length: n }, (_, k) => at(k)).some(([x, z], k) => onPaved(x, z) && !(k && roofed(x, z)));
  });
  const pal = [0xd8cfbf, 0xc9c2b5, 0xe2dccd, 0xb9b5ad, 0xd6c4a8, 0xc7cdd1, 0xe8e3d8, 0xb7a993, 0xcfc1a9], glass = 0x7f97ab;
  const P = [], N = [], C = [], c = new THREE.Color(), roofs = laidBin(), told = new Set(); let kept = 0; // told: the first points of the houses with a colour of their own (desktop/page/windows.js)
  // a warehouse's or a works' hall ("kind": "hall", js/maps.js) stands in a mesh of its own, its walls of sheets, with no window
  // in them: an industrial zone's stood as blocks of flats, balconies and all (Industrialka, 2026-12-27)
  const halls = laidBin(), homes = []; let hall = false; // homes: a village's houses, greenhouses and ruins (js/homes.js)
  const push = (x, y, z, nx, ny, nz, u = 0, up = 1) => {
    if (hall) { halls.P.push(x, y, z); halls.N.push(nx, ny, nz); halls.C.push(c.r, c.g, c.b); halls.U.push(u / HALL_PIECE_M, up); return; }
    P.push(x, y, z); N.push(nx, ny, nz); C.push(c.r, c.g, c.b);
  };
  osmB.list.forEach(b => {
    if (lms.some(l => !HOUSES_STAY.includes(l.type) && Math.hypot(l.x - b.cx, l.z - b.cz) < l.r + b.r * .5)) return;   // на месте наших достопримечательностей
    if (onWay(b)) return; // ничего на проезжей части и тротуаре
    let area = 0; const R0 = b.ring; for (let i = 0; i < R0.length; i++) { const p = R0[i], q = R0[(i + 1) % R0.length]; area += p[0] * q[1] - q[0] * p[1]; }
    const R = area > 0 ? R0.slice().reverse() : R0; // обход, при котором нормали стен смотрят наружу
    kept++;
    if (['home', 'stone', 'greenhouse', 'bows', 'ruin', 'canopy'].includes(b.kind)) { homes.push({ ...b, ring: R, area: Math.abs(area) / 2, x: b.cx, z: b.cz }); return; }
    const mid = ground ? ground(b.cx, b.cz) : terrainH(T, b.cx, b.cz), top = mid + b.h;
    const base = Math.min(mid, ground ? footOf(b.ring, ground) : mid) - 1.5; // where the drawn land dips under it
    // by its place, not its number in the list: one house looks the same on every route that passes it (the maintainer, 2026-12-26)
    hall = b.kind === 'hall' || Math.abs(area) / 2 < SHED_M2; if (b.c != null && !hall) told.add(P.length / 3);
    c.setHex(b.c != null ? b.c : b.h > 45 ? glass : pal[Math.floor(hash2(Math.round(b.cx), Math.round(b.cz)) * pal.length)]);
    for (let i = 0; i < R.length; i++) {
      const p = R[i], q = R[(i + 1) % R.length], ex = q[0] - p[0], ez = q[1] - p[1], L = Math.hypot(ex, ez) || 1, nx = -ez / L, nz = ex / L;
      const foot = (base - mid) / HALL_FOOT_M, eaves = b.h / HALL_FOOT_M;
      push(p[0], base, p[1], nx, 0, nz, 0, foot); push(q[0], base, q[1], nx, 0, nz, L, foot); push(q[0], top, q[1], nx, 0, nz, L, eaves);
      push(p[0], base, p[1], nx, 0, nz, 0, foot); push(q[0], top, q[1], nx, 0, nz, L, eaves); push(p[0], top, p[1], nx, 0, nz, 0, eaves);
    }
    if (b.roof) { const wall = c.clone(); c.set(b.roof); pitchedRoof(R, Math.abs(area) / 2, top, (p, n) => { roofs.P.push(...p); roofs.N.push(...n); roofs.C.push(...(gableWall(n) ? wall : c)); }); }
    let tris = []; try { tris = THREE.ShapeUtils.triangulateShape(R.map(p => new THREE.Vector2(p[0], p[1])), []); } catch (e) {}
    tris.forEach(t => {
      let [a, b2, d] = t; const A = R[a], B = R[b2], D = R[d];
      if ((B[1] - A[1]) * (D[0] - A[0]) - (B[0] - A[0]) * (D[1] - A[1]) < 0) { const tmp = b2; b2 = d; d = tmp; }
      [a, b2, d].forEach(k => push(R[k][0], top, R[k][1], 0, 1, 0));
    });
  });
  if (homes.length) { const looks = homeLooks(), onLane = roadsNear(T, T.route.roads); inCells(grp, homes, (cell, list) => addHomes(cell, T, list, ground, looks, onPaved, onLane)); }
  if (P.length) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    g.computeBoundingSphere(); const houses = new THREE.Mesh(g, osmMat); houses.userData.told = told; grp.add(houses);
  }
  if (halls.P.length) grp.add(laid(halls, new THREE.MeshLambertMaterial({ vertexColors: true, map: hallSheets() }), 'halls'));
  if (roofs.P.length) grp.add(laid(roofs, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), 'roofs'));
  return kept;
}
