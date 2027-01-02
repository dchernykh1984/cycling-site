'use strict';
/* ---------------- Трасса: карта, профиль, уклон, старт, финиш и ориентиры ---------------- */
// back from metres on the scene to the map: where the rider is, for the track a Strava upload carries
function unproj(x, z, O) { const R = 6371000; return { lat: O.lat - z / R * 180 / Math.PI, lon: O.lon + x / (R * Math.cos(O.lat * Math.PI / 180)) * 180 / Math.PI }; }
function proj(lat, lon, O) { const R = 6371000; return { x: (lon - O.lon) * Math.PI / 180 * R * Math.cos(O.lat * Math.PI / 180), z: -(lat - O.lat) * Math.PI / 180 * R }; }

function buildTrack(r) {
  const src = r.pts;
  const O = r.origin || mapOf(r).origin; // the route's metres: its own origin's, else its map's; its sights and riders share them
  const v = src.map(p => { const q = proj(p[0], p[1], O); return new THREE.Vector3(q.x, p[2], q.z); });
  // every route a loop, ridden round or there and back (the maintainer, 2026-12-05: no route from one place to another)
  const curve = new THREE.CatmullRomCurve3(v, true, 'centripetal', .5);
  // the curve measured every half metre: with three.js's 200 steps for the whole route its points came centimetres to
  // twenty metres apart, and the grade and the road bent at them
  let chord = 0; for (let i = 1; i < v.length; i++) chord += v[i].distanceTo(v[i - 1]);
  curve.arcLengthDivisions = Math.ceil(chord * 2);
  const n = Math.max(80, Math.round(curve.getLength() / 4));
  const sp = curve.getSpacedPoints(n);
  const N = sp.length, X = new Float32Array(N), Y0 = new Float32Array(N), Z = new Float32Array(N), Y = new Float32Array(N), D = new Float64Array(N);
  for (let i = 0; i < N; i++) { X[i] = sp[i].x; Y0[i] = sp[i].y; Z[i] = sp[i].z; }
  // heights averaged three times over 60 m (15 points): the grade rises and falls without a step at either end
  const R = 7, M = N - 1, at = j => ((j % M) + M) % M;
  const box = (A, B) => { for (let i = 0; i < N; i++) { let s = 0; for (let k = -R; k <= R; k++) s += A[at(i + k)]; B[i] = s / (2 * R + 1); } };
  const Y1 = new Float32Array(N); box(Y0, Y); box(Y, Y1); box(Y1, Y);
  Y[N - 1] = Y[0];
  for (let i = 1; i < N; i++) D[i] = D[i - 1] + Math.hypot(X[i] - X[i - 1], Z[i] - Z[i - 1]);
  // the way the route runs at each point, from the point before it to the point after (sampleAt bends by them)
  const TX = new Float32Array(N), TZ = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    const a = at(i - 1), b = at(i + 1);
    const dx = X[b] - X[a], dz = Z[b] - Z[a], l = Math.hypot(dx, dz) || 1; TX[i] = dx / l; TZ[i] = dz / l;
  }
  let gain = 0, minY = 1e9, maxY = -1e9, minX = 1e9, maxX = -1e9, minZ = 1e9, maxZ = -1e9;
  for (let i = 0; i < N; i++) { if (i && Y[i] > Y[i - 1]) gain += Y[i] - Y[i - 1]; minY = Math.min(minY, Y[i]); maxY = Math.max(maxY, Y[i]); minX = Math.min(minX, X[i]); maxX = Math.max(maxX, X[i]); minZ = Math.min(minZ, Z[i]); maxZ = Math.max(maxZ, Z[i]); }
  if (r.of) layReversed(r, D[N - 1]); // a ring the other way round: what it tells by metres (js/reverse.js)
  // a kids' route's humpbacked bridges (js/fairy.js fairyHumps): the road arched over each after the smoothing, which
  // would spread a hump of a metre over 40 m into a swell of a few centimetres; its climb counted without them, its
  // coarse points taken with them, so that nearest() and routeNearest() agree -- taken before, the land under a bridge
  // lost its arch twice, a metre deep (review, 2026-12-06)
  const hump = typeof fairyHumps === 'function' ? fairyHumps(r, D[N - 1]) : null, Yroad = hump ? Float32Array.from(Y) : null;
  if (hump) for (let i = 0; i < N; i++) Y[i] += hump(D[i]);
  const cx = [], cz = [], cy = [], cd = [];
  for (let i = 0; i < N; i += 8) { cx.push(X[i]); cz.push(Z[i]); cy.push(Y[i]); cd.push(D[i]); }
  const C = { x: Float32Array.from(cx), z: Float32Array.from(cz), y: Float32Array.from(cy), d: Float32Array.from(cd) };
  const L = D[N - 1], { again, first, over } = ridden(X, Z, D, L, r.width || 8);
  // where each of the route's points lies along it: its bridges and tunnels are stretches between two of them. The
  // first time the route passes it: one that passes a place again later -- a loop turned back at its start comes back
  // onto its first point -- put the points of that turn at its very end, and their rider's line with them
  const ptS = new Float64Array(v.length), PASSED = 9; // within 3 m: the curve runs through every point, 4 m a sample
  for (let k = 0, j = 0; k < v.length; k++) {
    let best = Infinity, bj = j;
    for (let m = j; m < Math.min(N, j + 600); m++) {
      const d = (X[m] - v[k].x) ** 2 + (Z[m] - v[k].z) ** 2;
      if (d < best) { best = d; bj = m; } else if (best < PASSED) break;
    }
    ptS[k] = D[bj]; j = bj;
  }
  // a point's fourth value: how much of the lane they keep a rider rides out to there, by a corner's apex or round a turn
  // on the road (js/maps.js)
  let share = null;
  if (src.some(p => p.length > 3)) {
    share = new Float32Array(N); const own = p => p.length > 3 ? p[3] : 1;
    for (let i = 0, k = 0; i < N; i++) {
      while (k + 1 < src.length && ptS[k + 1] <= D[i]) k++;
      const k2 = k + 1 < src.length ? k + 1 : 0, s1 = k2 > k ? ptS[k2] : L, f = s1 > ptS[k] ? clamp((D[i] - ptS[k]) / (s1 - ptS[k]), 0, 1) : 0;
      share[i] = own(src[k]) + (own(src[k2]) - own(src[k])) * f;
    }
    // out to an apex and back along a curve, the mean of APEX_EASE samples either side: on straight lines from point to
    // point the rider swerved 16 degrees within 5 m where a corner's began (#783). A turn on the road keeps its points' own
    const back = i => { const a = at(i - TURN_HELD_K), b = at(i + TURN_HELD_K); return TX[a] * TX[b] + TZ[a] * TZ[b] < -.8; };
    share = share.map((told, i) => {
      if (back(i)) return told;
      let sum = 0; for (let k = -APEX_EASE; k <= APEX_EASE; k++) sum += share[at(i + k)];
      return sum / (2 * APEX_EASE + 1);
    });
  }
  // the streets it rides, each from the point where it begins (maps.js): { s, n: its names, null where none } -- on a
  // kids' map's route its biomes, each from where it begins
  const streets = r.streets ? r.streets.map(([k, nm]) => ({ s: ptS[k] || 0, n: nm })) : (r.biomes || []).map(b => ({ s: b.m, n: b.name }));
  const T = { route: r, origin: O, N, X, Y, Z, D, L, TX, TZ, streets, gain, minY, maxY, minX, maxX, minZ, maxZ, C, again, first, over, ptS, share, hump: null, Yroad };
  T.hand = (mapOf(r) || {}).left ? -1 : 1; // the half of the road its riders keep to: the right one, the left where traffic keeps left
  // the arch at s as the road is drawn -- between its points as sampleAt lays it --, and the road's own height without
  // it: what a trainer and the climb read (gradeAt, js/ride.js), so that nothing of it is felt (review, 2026-12-06)
  if (hump) { T.hump = s => sampleAt(T, s, _hs).y - trackAlong(T, Yroad, s); T.hump.spans = hump.spans; }
  T.half = narrowHalves(T, r);
  T.line = keptLine(T);
  if (T.lane) laneLines(T);
  return T;
}
// Where a route comes back onto road it rode before -- out and back along one road, a loop round a turn: again[i]
// is 1 where point i lies on the road of a stretch ridden earlier (its own lane apart), first[i] the nearest point there
// of the earliest such stretch, over[i] how many earlier stretches its road overlaps. A stretch is earlier when it is
// more than two road widths behind along the route.
function segDist(px, pz, ax, az, bx, bz) {
  const dx = bx - ax, dz = bz - az, f = clamp(((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz || 1), 0, 1);
  return Math.hypot(px - ax - dx * f, pz - az - dz * f);
}
function ridden(X, Z, D, L, W) {
  const N = X.length, again = new Uint8Array(N), first = new Int32Array(N), over = new Uint8Array(N), cell = new Map(), gap = 2 * W + 20;
  const key = (x, z) => Math.floor(x / W) + ',' + Math.floor(z / W);
  for (let i = 0; i < N; i++) {
    const near = [];
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) {
      for (const j of cell.get((Math.floor(X[i] / W) + a) + ',' + (Math.floor(Z[i] / W) + b)) || []) {
        const back = D[i] - D[j];
        if (back > gap && L - back > gap && Math.hypot(X[i] - X[j], Z[i] - Z[j]) < W) near.push(j);
      }
    }
    near.sort((a, b) => D[a] - D[b]);
    const on = near.filter(j => j + 1 < N && segDist(X[i], Z[i], X[j], Z[j], X[j + 1], Z[j + 1]) < 1.5); // points 4 m apart
    if (on.length) {
      const far = j => Math.hypot(X[i] - X[j], Z[i] - Z[j]);
      again[i] = 1; first[i] = on.reduce((a, j) => (D[j] - D[on[0]] < gap && far(j) < far(a) ? j : a));
    }
    for (let k = 0; k < near.length; k++) if (!k || D[near[k]] - D[near[k - 1]] > gap) over[i]++;
    const c = key(X[i], Z[i]); if (!cell.has(c)) cell.set(c, []); cell.get(c).push(i);
  }
  return { again, first, over };
}
// A stretch on a narrower road than the route's (narrow.py's "narrow", [[point, point, width, lanes]] -- Granfondo
// 2026's frontage roads and their crossing over Al-Farabi at its near turn) or on a wider one -- Medeu's first
// kilometres, a street of four lanes --: the road's half width at each sample, eased over NARROW_EASE_M at each end,
// and its lanes (T.halfLanes); null for a route with none. What the wider ones add and the narrower ones take are eased
// apart: where one followed the other, the later's ease cut the earlier's width short, a step of 1.25 m in the road's
// edge by the Cosmostation's lower dam (review, 2026-12-26).
// A stretch of one lane is a lane of the road split off onto a carriageway of its own -- Medeu's below the cable car
// and round the island at the rink, one lane each way (the maintainer, 2026-12-04): its road is that lane (T.lane),
// T.mid metres right of its line -- beside the other way's lane while the two run within a lane of each other, on the
// road they share the lanes either side of its middle, and on its own carriageway apart --, with no easing: the two
// lanes part where the road does. Where the later of the two ways comes off the road the earlier one drew whole, or
// back onto it, its lane runs LANE_ON_M over that road, so the earlier's road ends under the two lanes
const NARROW_EASE_M = 20, LANE_ON_M = 8;
// a place on a route by its points, 12.5 half way from its 13th to the next: its metres
const routeAt = (T, i) => { const k = Math.min(Math.floor(i), T.ptS.length - 1), a = T.ptS[k], b = k + 1 < T.ptS.length ? T.ptS[k + 1] : T.L; return a + (b - a) * (i - k); };
// a later way's lane runs this far over the earlier's beside it: the two meet at the earlier's samples, 4 m apart, and
// the straight edges between them parted by a few centimetres where the lanes bend apart
const LANE_SEAM_M = .15;
function narrowHalves(T, r) {
  if (!r.narrow) return null;
  const more = new Float32Array(T.N), less = new Float32Array(T.N), zones = [];
  T.halfLanes = new Uint8Array(T.N).fill(r.lanes);
  // a route with a lane split off: its lanes (T.lane), where each lies (T.mid), and, at each of its samples and the one
  // either side of it, where its ribbon begins and ends and how far its inner edge runs over the other way's lane --
  // none on a route whose narrower stretches are all roads of their own (Granfondo's)
  if (r.narrow.some(n => n[3] === 1)) {
    T.mid = new Float32Array(T.N); T.lane = new Uint8Array(T.N);
    T.laneMid = new Float32Array(T.N).fill(NaN); T.laneW = new Float32Array(T.N); T.laneSeam = new Float32Array(T.N);
  }
  r.narrow.forEach(([i0, i1, w, lanes]) => {
    const s0 = routeAt(T, i0), s1 = i1 === T.ptS.length - 1 ? T.L : routeAt(T, i1); // one to the last point goes on to the line itself
    if (lanes === 1) {
      const zone = [];
      for (let i = 0; i < T.N; i++) if (T.D[i] >= s0 && T.D[i] <= s1) zone.push(i);
      if (!zone.length) return;
      // on over the road the earlier way drew where this one rides it again
      const first = zone[0], last = zone[zone.length - 1];
      for (let i = first - 1; i >= 0 && T.again[i] && T.D[i] >= s0 - LANE_ON_M; i--) zone.push(i);
      for (let i = last + 1; i < T.N && T.again[i] && T.D[i] <= s1 + LANE_ON_M; i++) zone.push(i);
      zone.forEach(i => { T.halfLanes[i] = 1; T.lane[i] = 1; });
      zones.push([zone, w]);
      return;
    }
    for (let i = 0; i < T.N; i++) {
      const s = T.D[i], k = s < s0 ? (s0 - s) / NARROW_EASE_M : s > s1 ? (s - s1) / NARROW_EASE_M : 0;
      const d = (w - r.width) / 2 * (1 - k * k * (3 - 2 * k)), kept = d > 0 ? more : less;
      if (k < 1 && Math.abs(d) > Math.abs(kept[i])) { kept[i] = d; T.halfLanes[i] = lanes; }
    }
  });
  const out = new Float32Array(T.N).map((_, i) => r.width / 2 + more[i] + less[i]);
  zones.forEach(([zone, w]) => zone.forEach(i => { out[i] = w / 2; }));
  // where a road is ridden again its riders have the asphalt its first pass drew: by the way up's widths alone the way back
  // from the Cosmostation was told as 7 m wide all along, and a group's outer riders went off a road of 5.5 (review, 2026-12-27)
  T.asphalt = out.map((h, i) => (!T.again[i] || more[i] || less[i] || (T.lane && (T.lane[i] || T.lane[T.first[i]])) ? h : out[T.first[i]]));
  // the lanes' places: the earlier way's first, then the later's against them
  const todo = new Map();
  zones.forEach(([zone, w]) => zone.forEach(i => [i - 1, i, i + 1].forEach(j => { if (j >= 0 && j < T.N && !todo.has(j)) todo.set(j, w); })));
  // the later way's lane against the earlier's wherever the two run within two lanes: its own measure of how far apart
  // they are, at its own samples, parted the edges by up to a metre where the two bend apart fast
  const others = new Map(), later = (i, w) => others.get(i).earlier && others.get(i).d < 2 * w;
  todo.forEach((w, i) => others.set(i, otherWay(T, i)));
  todo.forEach((w, i) => { if (!later(i, w)) { T.laneMid[i] = laneMidAt(others.get(i), w); T.laneW[i] = w; } });
  const seamY = new Map(); // the earlier lane's height where a later one meets it
  todo.forEach((w, i) => {
    if (!later(i, w)) return;
    const l = laneBeside(T, i, others.get(i), w);
    T.laneMid[i] = l.mid; T.laneW[i] = w; T.laneSeam[i] = l.seam;
    if (l.y != null) seamY.set(i, l.y);
  });
  if (T.lane) for (let i = 0; i < T.N; i++) if (T.lane[i]) T.mid[i] = T.laneMid[i];
  if (zones.length) laneHeights(T, zones, seamY);
  return out;
}
// the other way's line nearest sample i -- the route more than two road widths along from it --: how far (d), how far
// right of i's line (lat), its height there (y), whether it was ridden before i (earlier), and where on it (sample j
// and f of the way to the next)
function otherWay(T, i) {
  routeGap(T, T.X[i], T.Z[i]); // lays the route's grid
  const gap = 2 * T.route.width + 20, rx = -T.TZ[i], rz = T.TX[i], cx = Math.floor(T.X[i] / ROUTE_CELL), cz = Math.floor(T.Z[i] / ROUTE_CELL);
  const o = { d: Infinity, lat: 0, y: 0, earlier: false, j: -1, f: 0 };
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const j of T.grid.get(cellKey(cx + a, cz + b)) || []) {
    const along = Math.abs(T.D[i] - T.D[j]), back = Math.min(along, T.L - along);
    if (back <= gap || j + 1 >= T.N) continue;
    const dx = T.X[j + 1] - T.X[j], dz = T.Z[j + 1] - T.Z[j], f = clamp(((T.X[i] - T.X[j]) * dx + (T.Z[i] - T.Z[j]) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    const px = T.X[j] + dx * f - T.X[i], pz = T.Z[j] + dz * f - T.Z[i], d = Math.hypot(px, pz);
    if (d < o.d) { o.d = d; o.lat = px * rx + pz * rz; o.y = T.Y[j] + (T.Y[j + 1] - T.Y[j]) * f; o.earlier = j < i; o.j = j; o.f = f; }
  }
  return o;
}
// how far right of its line the earlier way's lane w wide lies, o the other way (otherWay): against the later way's
// line where that runs within a lane of it, else on its own line. Where the two lanes touch, the line between them is
// the earlier way's own where they leave the road it drew whole -- its middle, so both lanes keep to its edges -- and
// moves towards half way between the two ways as they part (d/w of the way there at d apart); with the other way on
// its right, the lane keeps right
function laneMidAt(o, w) {
  if (o.d >= w) return 0;
  if (o.lat >= 0) return w / 2;
  return w / 2 - o.d * o.d / (2 * w);
}
// where the later way's lane lies at sample i, beside the earlier's: how far right of its line (mid), how far its
// inner edge reaches on over the earlier's (seam), and the earlier's height where they meet (y; null where they do not).
// Its inner edge lies on the earlier lane's own, as drawn between that one's samples: straight across from it, where
// the earlier's edge crosses its line -- each way's samples 4 m apart where the other's are, the two edges worked out
// each at its own, then at the earlier's nearest point, parted by up to a metre where the lanes bend apart fast (the
// island at Medeu's rink), and their heights by 7 cm up the slope. Up to a lane right of its line: on the road they
// share, the later way's line wanders a little either side of the earlier's, and held to its own right half its lane
// stopped short of the road's edge. Where it is a lane apart by its own measure while the earlier's still leans on it,
// its edge reaches over to the earlier's -- whole while that lane leans on it by over half its lean, none by the
// island's tip, where the land shows between them
function laneBeside(T, i, o, w) {
  const at = j => Number.isNaN(T.laneMid[j]) ? w / 2 : T.laneMid[j], edge = j => {
    const k = at(j) - w / 2;
    return { x: T.X[j] - T.TZ[j] * k, z: T.Z[j] + T.TX[j] * k };
  };
  // the earlier's edge, from two samples before its nearest point to two after, crossed by i's line across the road
  const rx = -T.TZ[i], rz = T.TX[i];
  let cut = null;
  for (let j = Math.max(0, o.j - 2); j <= Math.min(T.N - 2, o.j + 2); j++) {
    const a = edge(j), b = edge(j + 1), ex = b.x - a.x, ez = b.z - a.z, ax = a.x - T.X[i], az = a.z - T.Z[i];
    const det = ex * rz - rx * ez;
    if (Math.abs(det) < 1e-9) continue;
    const off = (ex * az - ax * ez) / det, u = (rx * az - rz * ax) / det;
    if (u >= 0 && u <= 1 && (!cut || Math.abs(off) < Math.abs(cut.off))) cut = { off, j, u };
  }
  if (!cut) return { mid: 0, seam: LANE_SEAM_M, y: null };
  const mid = cut.off + w / 2, y = T.Y[cut.j] + (T.Y[cut.j + 1] - T.Y[cut.j]) * cut.u;
  if (mid >= 0) return { mid: Math.min(mid, w), seam: LANE_SEAM_M, y };
  const lean = (at(cut.j) + (at(cut.j + 1) - at(cut.j)) * cut.u) / (w / 2);
  return { mid: 0, seam: LANE_SEAM_M - mid * clamp(2 * lean, 0, 1), y };
}
// a lane beside the earlier way's at that way's height where the two meet (seamY), and between two such places the
// change in its height straight along the way from the one to the other, eased back to none over LANE_EASE samples
// past the last: their profiles, each smoothed along its own way, stood up to 30 cm apart where the two lanes touch
// (Medeu's carriageways), and a change eased out by how far apart the two ran stepped the grade 1.8 points where they
// part fast
const LANE_EASE = 10;
function laneHeights(T, zones, seamY) {
  const dy = new Float32Array(T.N);
  zones.forEach(([zone, w]) => {
    const lo = Math.min(...zone), hi = Math.max(...zone), others = new Map(), anchors = [];
    const other = i => { if (!others.has(i)) others.set(i, otherWay(T, i)); return others.get(i); };
    for (let i = lo; i <= hi; i++) {
      const o = other(i);
      if (o.earlier && o.d < w) { dy[i] = (seamY.has(i) ? seamY.get(i) : o.y) - T.Y[i]; anchors.push(i); }
    }
    if (!anchors.length) return;
    for (let k = 0; k + 1 < anchors.length; k++) {
      const a = anchors[k], b = anchors[k + 1];
      for (let i = a + 1; i < b; i++) dy[i] = dy[a] + (dy[b] - dy[a]) * (T.D[i] - T.D[a]) / (T.D[b] - T.D[a]);
    }
    const first = anchors[0], last = anchors[anchors.length - 1];
    for (let k = 1; k <= LANE_EASE; k++) {
      if (first - k >= 0 && other(first - k).earlier) dy[first - k] = dy[first] * (1 - k / LANE_EASE);
      if (last + k < T.N && other(last + k).earlier) dy[last + k] = dy[last] * (1 - k / LANE_EASE);
    }
  });
  for (let i = 0; i < T.N; i++) T.Y[i] += dy[i];
}
// The line a rider keeps with nobody by: along the edge of the carriageway on their own side, wherever the road is as wide as
// it is there -- KEEP_EDGE_M in from its asphalt's edge, KEEP_LINE_M in from its edge line where a paved strip goes on past
// that --, so many metres into their half of the road at each sample. 3.2 m from the middle at most, whatever the road, they
// rode by the edge of Medeu's second lane (the maintainer, 2026-12-28). The narrowest of KEEP_EASE samples either side, then the
// mean of as many: never nearer the edge than a place allows, in before the road narrows, and straight on past a bus bay
// or a crossing's mouth. Round a bend to their own side no nearer its middle than BEND_M. A corner taken by its apex and a
// turn on the road: so much of all that as the route says there (T.share)
const KEEP_EDGE_M = 1.5, KEEP_LINE_M = .5, KEEP_EASE = 15, BEND_M = 5, BEND_EASE = 5, BEND_HELD = 3, APEX_EASE = 2;
function keptLine(T) {
  const { N, TX, TZ, hand, route } = T, W = route.width || 8, M = N - 1, at = i => ((i % M) + M) % M;
  const eased = (A, n, reach = n) => {
    const low = A.map((_, i) => { let v = Infinity; for (let k = -reach; k <= reach; k++) v = Math.min(v, A[at(i + k)]); return v; });
    return A.map((_, i) => { let v = 0; for (let k = -n; k <= n; k++) v += low[at(i + k)]; return v / (2 * n + 1); });
  };
  const half = new Float32Array(N).map((_, i) => T.asphalt && !(T.lane && T.lane[i]) ? T.asphalt[i] : W / 2); // a lane split off has a line of its own (laneLines)
  T.widest = 2 * half.reduce((a, b) => Math.max(a, b));
  const strips = hand > 0 && route.marks ? route.marks.map(([k, m]) => [routeAt(T, k), m.strip || 0]) : [[0, 0]];
  let k = 0, keep = half.map((h, i) => {
    while (k + 1 < strips.length && T.D[i] >= strips[k + 1][0]) k++;
    return h - Math.max(KEEP_EDGE_M, 2 * h * strips[k][1] + KEEP_LINE_M);
  });
  if (keep.some(v => v !== keep[0])) keep = eased(keep, KEEP_EASE);
  const bend = i => { // how far in from its middle a bend to the rider's own side lets them
    const a = at(i - 1), b = at(i + 1), turn = hand * Math.atan2(TX[a] * TZ[b] - TZ[a] * TX[b], TX[a] * TX[b] + TZ[a] * TZ[b]) / (2 * T.L / M);
    return turn > 0 ? Math.max(keepLane(W), 1 / turn - BEND_M) : Infinity;
  };
  if (keep.some((v, i) => bend(i) < v)) keep = eased(keep.map((v, i) => Math.min(v, bend(i))), BEND_EASE, BEND_EASE + BEND_HELD);
  return T.share ? keep.map((v, i) => v * T.share[i]) : keep;
}
// the rider's line on a lane split off: its right lane, 1.5 m in from its edge -- 3 m right of the road's middle where
// it runs beside the other way's, as on the road before it -- and eased into from the road's own line over
// LANE_LINE_M either side: where a carriageway's line began apart from the other's, the rider turned 37 degrees in half
// a metre at Medeu's lower fork
const LANE_LINE_M = 15;
function laneLines(T) {
  // a turn on the road beside a lane -- Medeu's at its top, where its carriageways come together -- keeps the line its
  // points give: the route there runs from the road's middle out to its edge and round, and a line off the right lane
  // is the turn's own. Taken into the mean of the lanes' lines either side, it came to 1.5 m all round the turn, and the
  // rider rode 5.6 m off the road's middle, on its shoulder (review, 2026-12-04): neither eased nor counted in a mean
  const held = T.held = turnHeld(T);
  for (let i = 0; i < T.N; i++) if (T.lane[i]) T.line[i] = T.mid[i] + T.laneW[i] / 2 - KEEP_EDGE_M;
  for (let i = 0; i < T.N; i++) {
    if (!T.lane[i]) continue;
    for (const d of [-1, 1]) {
      if (T.lane[i + d] || i + d < 0 || i + d >= T.N) continue;
      for (let j = i + d; j >= 0 && j < T.N && !T.lane[j]; j += d) {
        const k = 1 - Math.abs(T.D[j] - T.D[i]) / LANE_LINE_M;
        if (k <= 0) break;
        if (!held[j]) T.line[j] += (T.line[i] - T.line[j]) * k * k * (3 - 2 * k);
      }
    }
  }
  // and over the way, round a lane and as it parts from the other's: the mean of the line RIDE_EASE samples either side,
  // RIDE_PASSES times -- it went from the road's right lane to its own lane's in 12 m where Medeu's island parts, as the road
  // turned 40 degrees, and the rider turned 23 degrees a metre (review, 2026-12-04)
  // -- each pass kept within the road where it is, as laneOf keeps the rider: held there after, the line bent where its
  // mean ran past a lane's edge
  const near = new Uint8Array(T.N), at = j => clamp(j, 0, T.N - 1);
  for (let i = 0; i < T.N; i++) if (T.lane[i]) for (let j = Math.max(0, i - RIDE_REACH); j <= Math.min(T.N - 1, i + RIDE_REACH); j++) near[j] = 1;
  const edge = (i, k) => T.lane[i] ? T.mid[i] + (k ? 1 : -1) * T.laneW[i] / 2 : (k ? 1 : -1) * T.asphalt[i];
  // -- within bounds eased themselves: the nearest of each edge over BOUND_EASE samples either side, then their mean, so
  // never past the edge. Held at the edge itself, the line bent where a lane's middle stepped from one sample to the
  // next as it parted: 4.6 degrees a metre more than the road (review, 2026-12-04)
  const lo = new Float32Array(T.N), hi = new Float32Array(T.N), lo1 = new Float32Array(T.N), hi1 = new Float32Array(T.N);
  for (let i = 0; i < T.N; i++) {
    let a = -Infinity, b = Infinity;
    for (let k = -BOUND_EASE; k <= BOUND_EASE; k++) { a = Math.max(a, edge(at(i + k), 0) + .6); b = Math.min(b, edge(at(i + k), 1) - .6); }
    lo1[i] = Math.min(a, (a + b) / 2); hi1[i] = Math.max(b, (a + b) / 2);
  }
  for (let i = 0; i < T.N; i++) {
    let a = 0, b = 0;
    for (let k = -BOUND_EASE; k <= BOUND_EASE; k++) { a += lo1[at(i + k)]; b += hi1[at(i + k)]; }
    lo[i] = a / (2 * BOUND_EASE + 1); hi[i] = b / (2 * BOUND_EASE + 1);
  }
  for (let pass = 0; pass < RIDE_PASSES; pass++) {
    const was = Float32Array.from(T.line);
    for (let i = 0; i < T.N; i++) {
      if (!near[i] || held[i]) continue;
      // a turn's line counts as its end nearest, so the line runs on into it: its own, from the road's middle to its edge
      // and round, pulled a rider off their lane before it, and its end left a step after it (review, 2026-12-04)
      let sum = was[i];
      for (const d of [-1, 1]) {
        let end = null;
        for (let k = 1; k <= RIDE_EASE; k++) { const j = at(i + d * k); if (end == null && held[j]) end = was[j]; sum += end ?? was[j]; }
      }
      T.line[i] = clamp(sum / (2 * RIDE_EASE + 1), lo[i], hi[i]);
    }
  }
  // and on into a turn's line over LANE_LINE_M, as into a lane's: the mean ended half a metre short of it
  for (let i = 0; i < T.N; i++) {
    if (!held[i]) continue;
    for (const d of [-1, 1]) {
      if (held[i + d] || i + d < 0 || i + d >= T.N) continue;
      for (let j = i + d; j >= 0 && j < T.N && !held[j]; j += d) {
        const k = 1 - Math.abs(T.D[j] - T.D[i]) / LANE_LINE_M;
        if (k <= 0) break;
        T.line[j] = clamp(T.line[j] + (T.line[i] - T.line[j]) * k * k * (3 - 2 * k), lo[j], hi[j]);
      }
    }
  }
}
// The samples of a turn on the road whose line is the turn's own: the run of them off the right lane round a place
// where the route's way turns round between TURN_HELD_K samples before and after (as turnPoints finds a turn) -- the
// lanes' own lines ease into theirs on roads that run on. The whole run: from its start, where the way had not yet
// turned so far, it was eased, and the rider swung 21 degrees a metre into the turn (review, 2026-12-04)
const TURN_HELD_K = 15, TURN_HELD_ON_M = 20;
function turnHeld(T) {
  const out = new Uint8Array(T.N), off = i => !T.lane[i] && !!T.share && T.share[i] < .98;
  const way = i => Math.atan2(T.Z[i + 1] - T.Z[i], T.X[i + 1] - T.X[i]);
  for (let i = TURN_HELD_K; i + TURN_HELD_K + 1 < T.N; i++) {
    if (out[i] || !off(i)) continue;
    if (Math.abs(((way(i + TURN_HELD_K) - way(i - TURN_HELD_K) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI) < Math.PI * .8) continue;
    // and on along the road's middle to a lane within TURN_HELD_ON_M: the turn's own line from where its lane ends
    let a = i, b = i;
    while (a > 0 && off(a - 1)) a--;
    while (b + 1 < T.N && off(b + 1)) b++;
    let a2 = a, b2 = b;
    while (a2 > 0 && !T.lane[a2 - 1] && T.D[a] - T.D[a2 - 1] <= TURN_HELD_ON_M) a2--;
    while (b2 + 1 < T.N && !T.lane[b2 + 1] && T.D[b2 + 1] - T.D[b] <= TURN_HELD_ON_M) b2++;
    for (let j = a2 > 0 && T.lane[a2 - 1] ? a2 : a; j <= (b2 + 1 < T.N && T.lane[b2 + 1] ? b2 : b); j++) out[j] = 1;
  }
  return out;
}
const RIDE_EASE = 5, RIDE_REACH = 10, RIDE_PASSES = 4, BOUND_EASE = 2;
// the road's half width where a rider is
function halfAt(T, s) {
  if (!T.half) return T.route.width / 2;
  return T.asphalt[sampleOf(T, s)];
}
// what stands beside the road keeps off this much of it: half the route's width, or more where a stretch is wider
const wideHalf = (T, s) => Math.max(T.route.width / 2, halfAt(T, s));
// the samples either side of s and how far between them: found along the route's ground (T.D), as sampleAt finds them
// -- the samples lie evenly along the curve up and down its slopes, not along the ground, and taken as even a sample
// came up to 1.5 samples off on Medeu, its rider jumping 22 cm sideways where a lane parts
function sampleBetween(T, s) {
  s = ((s % T.L) + T.L) % T.L;
  let lo = 0, hi = T.N - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T.D[m] <= s) lo = m; else hi = m; }
  return { lo, hi, f: clamp((s - T.D[lo]) / ((T.D[hi] - T.D[lo]) || 1), 0, 1) };
}
// the sample nearest s
function sampleOf(T, s) { const b = sampleBetween(T, s); return b.f < .5 ? b.lo : b.hi; }
// where the road is at s, metres right of the route's line: its left edge (lo) and its right (hi) -- both right of the
// line on a lane split off beside the other way's, on the road they share -- and whether it is such a lane (above);
// between two samples, the road between theirs; on a road ridden again, as wide as it is drawn (T.asphalt)
function roadSpan(T, s) {
  if (!T.half) return { lo: -T.route.width / 2, hi: T.route.width / 2, lane: false };
  const { lo, hi, f } = sampleBetween(T, s), at = A => A ? A[lo] + (A[hi] - A[lo]) * f : 0;
  const m = at(T.mid), h = at(T.asphalt || T.half);
  return { lo: m - h, hi: m + h, lane: !!T.lane && T.lane[f < .5 ? lo : hi] === 1 };
}
// how far from the route's line the road's edge is on side k (0 its left, 1 its right) at sample i
function edgeOn(T, k, i) {
  if (!T.half) return T.route.width / 2;
  const m = T.mid ? T.mid[i] : 0;
  return k ? T.half[i] + m : T.half[i] - m;
}
// whether (x, z) lies on the route's own road: within the half width of the stretch nearest it -- a narrower stretch's
// own (T.half), else the route's --, or between the edges of a lane split off near it, either way's: the nearest of its
// samples may be the other way's, the lane it lies on a few metres off
function onRoadOf(T, x, z) {
  const n = routeNearest(T, x, z);
  if (!T.lane) return routeGap(T, x, z) < halfAt(T, n.s) - .1;
  const near = sampleOf(T, n.s);
  if (!T.lane[near] && n.d < T.half[near] - .1) return true;
  const cx = Math.floor(x / ROUTE_CELL), cz = Math.floor(z / ROUTE_CELL);
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const j of T.grid.get(cellKey(cx + a, cz + b)) || []) {
    if (!T.lane[j]) continue;
    const dx = x - T.X[j], dz = z - T.Z[j], along = dx * T.TX[j] + dz * T.TZ[j], lat = -dx * T.TZ[j] + dz * T.TX[j];
    if (Math.abs(along) <= 2.5 && lat > T.mid[j] - T.half[j] + .1 && lat < T.mid[j] + T.half[j] - .1) return true;
  }
  return false;
}
// how far (x, z) is past the asphalt's edge and what lies beside it, by(i) wide, on a route not of one width all along: the
// least by either way's samples beside it, each by its own edges. A lane lies aside of its way's line, and where two
// ways part or meet the nearest sample may be the other's, its road half as wide: the grass came up to .5 m onto the
// asphalt at the ends of Medeu's two carriageways (2026-12-27)
function pastLanes(T, x, z, by) {
  let least = Infinity;
  nearSamples(T, x, z).forEach(j => {
    const dx = x - T.X[j], dz = z - T.Z[j], lat = -dx * T.TZ[j] + dz * T.TX[j];
    if (Math.abs(dx * T.TX[j] + dz * T.TZ[j]) <= 2.5) least = Math.min(least, Math.abs(lat - (T.mid ? T.mid[j] : 0)) - T.asphalt[j] - by(j));
  });
  return least;
}
// the route at s metres, round its loop
function sampleAt(T, s, o) {
  s = ((s % T.L) + T.L) % T.L;
  let lo = 0, hi = T.N - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T.D[m] <= s) lo = m; else hi = m; }
  const f = (s - T.D[lo]) / ((T.D[hi] - T.D[lo]) || 1);
  // between two points the route bends as their ways say, a cubic from one to the other: a corner turns smoothly,
  // where a straight line between them turned at each point and a lane's line jumped back there by up to two metres
  const d = T.D[hi] - T.D[lo], f2 = f * f, f3 = f2 * f, a0 = 2 * f3 - 3 * f2 + 1, a1 = (f3 - 2 * f2 + f) * d, b0 = 3 * f2 - 2 * f3, b1 = (f3 - f2) * d;
  o.x = a0 * T.X[lo] + a1 * T.TX[lo] + b0 * T.X[hi] + b1 * T.TX[hi]; o.z = a0 * T.Z[lo] + a1 * T.TZ[lo] + b0 * T.Z[hi] + b1 * T.TZ[hi];
  o.y = T.Y[lo] + (T.Y[hi] - T.Y[lo]) * f;
  const g0 = 6 * f2 - 6 * f, g1 = (3 * f2 - 4 * f + 1) * d, g2 = (3 * f2 - 2 * f) * d;
  const tx = g0 * (T.X[lo] - T.X[hi]) + g1 * T.TX[lo] + g2 * T.TX[hi], tz = g0 * (T.Z[lo] - T.Z[hi]) + g1 * T.TZ[lo] + g2 * T.TZ[hi], l = Math.hypot(tx, tz) || 1;
  o.tx = tx / l; o.tz = tz / l;
  o.rx = -o.tz; o.rz = o.tx; // вправо по ходу
  o.line = T.line ? T.line[lo] + (T.line[hi] - T.line[lo]) * f : null;
  return o;
}
const _ga = {}, _gb = {};
function gradeAt(T, s) {
  const a = s - 15, b = s + 15; // a humpbacked bridge's arch seen, not felt: the road's own heights (js/fairy.js fairyHumps)
  return T.Yroad ? (trackAlong(T, T.Yroad, b) - trackAlong(T, T.Yroad, a)) / (b - a) : (sampleAt(T, b, _gb).y - sampleAt(T, a, _ga).y) / (b - a);
}
// the slope a rider's figure is pitched by: the trainer's grade and a humpbacked bridge's arch as it is drawn -- by the
// grade alone, a bike on the arch's 25 % had a wheel 13 cm into its deck (review, 2026-12-06)
function slopeAt(T, s) { return gradeAt(T, s) + (T.hump ? T.hump(s + .5) - T.hump(s - .5) : 0); }
// a value kept at each of the route's points, at s metres along it, between two points as sampleAt lays the heights
// (not along: js/surroundings.js has one, and the later script's wins)
const _hs = {};
function trackAlong(T, A, s) {
  s = ((s % T.L) + T.L) % T.L;
  let lo = 0, hi = T.N - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T.D[m] <= s) lo = m; else hi = m; }
  return A[lo] + (A[hi] - A[lo]) * (s - T.D[lo]) / ((T.D[hi] - T.D[lo]) || 1);
}
// The coarse points by runs of NEAR_RUN, each with its middle and how far it reaches from there: what lies near a place
// is looked for in the runs that can hold it alone -- every point scanned, 3500 on Olympus for each of the 350 000
// corners of its land, took its world longer than all the rest
const NEAR_RUN = 16;
function coarseRuns(C) {
  if (C.runs) return C.runs;
  C.runs = [];
  for (let from = 0; from < C.x.length; from += NEAR_RUN) {
    const to = Math.min(from + NEAR_RUN, C.x.length); let x = 0, z = 0, r = 0;
    for (let i = from; i < to; i++) { x += C.x[i] / (to - from); z += C.z[i] / (to - from); }
    for (let i = from; i < to; i++) r = Math.max(r, Math.hypot(C.x[i] - x, C.z[i] - z));
    C.runs.push({ from, to, x, z, r: r + 1e-6 });
  }
  return C.runs;
}
const runGap = (run, x, z) => Math.sqrt((run.x - x) * (run.x - x) + (run.z - z) * (run.z - z));
// a cell of a grid as one whole number: looked up by a text of its two, nine for every place asked of, a long route's world
// took a third longer to build (2027-01-02)
const cellKey = (cx, cz) => (cx + 4096) * 8192 + cz + 4096;
// The runs that can hold what is asked for from any place of its cell, kept by the cell: the nearest point of all (R none),
// else every point within R
const RUN_CELL = 256;
function runsBy(C, x, z, R = 0) {
  const by = C.by || (C.by = new Map()), cells = by.get(R) || by.set(R, new Map()).get(R), cx = Math.floor(x / RUN_CELL), cz = Math.floor(z / RUN_CELL), k = cellKey(cx, cz);
  let near = cells.get(k);
  if (!near) {
    const mx = (cx + .5) * RUN_CELL, mz = (cz + .5) * RUN_CELL, half = RUN_CELL * .71, runs = coarseRuns(C); let reach = R;
    if (!R) { reach = Infinity; for (const run of runs) reach = Math.min(reach, runGap(run, mx, mz) + run.r + half); }
    cells.set(k, near = runs.filter(run => runGap(run, mx, mz) - run.r - half <= reach));
  }
  return near;
}
// the coarse points within R of (x, z), each with its distance, to fn
function coarseWithin(T, x, z, R, fn) {
  const C = T.C;
  for (const run of runsBy(C, x, z, R)) {
    if (runGap(run, x, z) - run.r > R) continue;
    for (let i = run.from; i < run.to; i++) { const d = Math.sqrt((C.x[i] - x) * (C.x[i] - x) + (C.z[i] - z) * (C.z[i] - z)); if (d < R) fn(i, d); }
  }
}
// The route's nearest point to (x, z) by its coarse points: on the line between the nearest and the one either side, its
// height and place along it there -- the nearest point's own height made the land by the route a stair, a step at
// each point's edge, up to half a metre every 32 m on a climb, and the roads round the route and on past its turns
// rode its steps (the maintainer, 2026-12-21: Granfondo's Al-Farabi past its turn "all bumps", its side roads crooked)
function nearest(T, x, z) {
  const C = T.C, n = C.x.length, loop = !!T.route.loop; let best = 1e18, bi = 0;
  const runs = runsBy(C, x, z); let reach = Infinity;
  for (const run of runs) reach = Math.min(reach, runGap(run, x, z) + run.r); // some run lies whole within this
  for (const run of runs) {
    if (runGap(run, x, z) - run.r > reach) continue;
    for (let i = run.from; i < run.to; i++) { const dx = C.x[i] - x, dz = C.z[i] - z, d = dx * dx + dz * dz; if (d < best) { best = d; bi = i; } }
  }
  // between two points their heights without a humped bridge's hump, which is no line, the hump where it is added back:
  // the land by a kids' bridge waved 1.6 m; a loop's last point and its first one more stretch
  const hump = s => T.hump ? T.hump(s) : 0, flat = i => C.y[i] - hump(C.d[i]);
  let out = { d: Math.sqrt(best), y: C.y[bi], s: C.d[bi] };
  for (const j of [bi - 1, bi]) {
    const a = loop ? (j + n) % n : j, b = loop ? (j + 1) % n : j + 1;
    if (a < 0 || b >= n || a === b) continue;
    const dx = C.x[b] - C.x[a], dz = C.z[b] - C.z[a], f = clamp(((x - C.x[a]) * dx + (z - C.z[a]) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    const d = Math.hypot(C.x[a] + dx * f - x, C.z[a] + dz * f - z);
    if (d > out.d) continue;
    const sb = b > a ? C.d[b] : T.L, s0 = C.d[a] + (sb - C.d[a]) * f, s = s0 >= T.L ? s0 - T.L : s0;
    out = { d, y: flat(a) + (flat(b) - flat(a)) * f + hump(s), s };
  }
  return out;
}
// the route's own points in a grid, laid once per track: by the cell (T.grid), and by the cell with the eight round it (T.round)
const ROUTE_CELL = 16;
function layGrid(T) {
  T.grid = new Map(); T.round = new Map();
  for (let i = 0; i < T.N; i++) { const k = cellKey(Math.floor(T.X[i] / ROUTE_CELL), Math.floor(T.Z[i] / ROUTE_CELL)); (T.grid.get(k) || T.grid.set(k, []).get(k)).push(i); }
  const round = k => { const at = []; for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) at.push(k + cellKey(a, b) - cellKey(0, 0)); return at; };
  for (const own of T.grid.keys()) for (const k of round(own)) if (!T.round.has(k)) T.round.set(k, round(k).flatMap(c => T.grid.get(c) || []));
}
// the route's samples in the cells round (x, z): every one within ROUTE_CELL of it, and some a little farther
const NONE_NEAR = [];
function nearSamples(T, x, z) {
  if (!T.grid) layGrid(T);
  return T.round.get(cellKey(Math.floor(x / ROUTE_CELL), Math.floor(z / ROUTE_CELL))) || NONE_NEAR;
}
// the first of them nearest to it, or -1: measured to the last digit only where it may be the nearest
function nearSample(T, x, z) {
  let best = Infinity, most = Infinity, at = -1;
  for (const i of nearSamples(T, x, z)) {
    const dx = T.X[i] - x, dz = T.Z[i] - z; if (dx * dx + dz * dz > most) continue;
    const d = Math.hypot(dx, dz); if (d < best) { best = d; at = i; most = d * d * 1.000001; }
  }
  return at;
}
// how far a point is from the route itself: nearest() measures to its coarse points, 32 m apart along it, which
// puts a point on the road up to 16 m away. Within ROUTE_CELL of the route the route's own points say it exactly (their
// grid); further out the coarse measure is near enough.
function routeGap(T, x, z) {
  const i = nearSample(T, x, z), d = i < 0 ? Infinity : Math.hypot(T.X[i] - x, T.Z[i] - z);
  return d <= ROUTE_CELL ? d : Math.min(d, nearest(T, x, z).d);
}
// the route's nearest point to (x, z) as routeGap finds it: { d: how far, y: its height, s: where along the route }
function routeNearest(T, x, z) {
  const i = nearSample(T, x, z), d = i < 0 ? Infinity : Math.hypot(T.X[i] - x, T.Z[i] - z);
  if (d <= ROUTE_CELL) return { d, y: T.Y[i], s: T.D[i] };
  const n = nearest(T, x, z); return { d: Math.min(d, n.d), y: n.y, s: n.s };
}
// the names of the street the route rides at distance s, or null where the map has none
function streetAt(T, s) {
  s = ((s % T.L) + T.L) % T.L;
  let at = null; for (const st of T.streets) { if (st.s > s) break; at = st.n; }
  return at;
}
// Where a rider's own lane (R.lane) lies on their road when they ride the line they keep (T.line): another's, farther right or left
// of that by the difference. As every page sends it to the others (js/group-ride.js), older ones among them
const keepLane = W => Math.min(3.2, W / 2 - 1.5);
// how far right of the road's middle a rider rides at the place o (a sample of the track): the line they keep there, with a
// bunch spread round it, all within the road's edges. A rider's lane and that line are metres into their own half of the road:
// where traffic keeps left (T.hand) they lie left of the middle, below nought here
function laneOf(R, o, s = R.s) {
  const { hand, half, route } = world.T;
  if (o.line == null && !half) return hand * R.lane;
  const sp = roadSpan(world.T, s || 0); // the road where o is, not where the rider is
  return clamp(hand * (o.line == null ? R.lane : o.line + R.lane - keepLane(route.width)), sp.lo + .6, sp.hi - .6);
}
// The road is drawn ROAD_LIFT_M over the route's own heights, and a stretch over road drawn before a centimetre more for
// each one under it (world.js's ribbons): a rider stands on the road as drawn -- on the route's own line their tyres
// sank 7.6 cm into the asphalt everywhere (the maintainer, 2026-12-01)
const ROAD_LIFT_M = .06;
function roadLiftAt(T, s) {
  if (!T.over) return ROAD_LIFT_M; // a track built without its scene's stretches (the physics alone)
  s = ((s % T.L) + T.L) % T.L;
  let lo = 0, hi = T.N - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T.D[m] <= s) lo = m; else hi = m; }
  const f = clamp((s - T.D[lo]) / (T.D[hi] - T.D[lo] || 1), 0, 1), onto = T.onto ? T.onto[lo] + (T.onto[hi] - T.onto[lo]) * f : 0; // on a road going on past a turn (ontoOnward)
  return ROAD_LIFT_M + .01 * Math.max(T.over[lo], T.over[hi]) + onto;
}
// where a rider is on the map: py the height of the road they stand on, y the route's own (their track's); turning round
// they leave the route's line for the other way's (js/turn-round.js)
const riderPos = (R, out, s = R.s) => (R.round ? placeInTurn : placeOn)(R, out, s);
function placeOn(R, out, s) { const o = sampleAt(world.T, s, out), lane = laneOf(R, o, s); o.px = o.x + o.rx * lane; o.pz = o.z + o.rz * lane; o.py = o.y + roadLiftAt(world.T, s); return o; }
const _hb = {}, _hf = {};
// the way a rider faces: along the line they ride, from a metre behind them to a metre ahead -- or, where those two
// meet, the route's own way there
function riderHeading(R) {
  const b = riderPos(R, _hb, R.s - 1), f = riderPos(R, _hf, R.s + 1), dx = f.px - b.px, dz = f.pz - b.pz;
  return dx * dx + dz * dz > 1e-6 ? Math.atan2(dx, dz) : Math.atan2(f.tx, f.tz);
}
// The route's first pass by a place on its metres: the earliest of its points within FIRST_PASS_M of the nearest. A road
// ridden out and back passes it twice, each pass's points 4 m apart: within a metre, its way back's came first
const FIRST_PASS_M = 2.5;
function firstPassAt(T, x, z) {
  const d2 = i => (T.X[i] - x) ** 2 + (T.Z[i] - z) ** 2; let best = Infinity;
  for (let i = 0; i < T.N; i++) best = Math.min(best, d2(i));
  let i = 0; while (Math.sqrt(d2(i)) > Math.sqrt(best) + FIRST_PASS_M) i++;
  return i;
}
// the place off metres right of the road's middle at s
const rightOfRoad = (T, s, off) => { const o = sampleAt(T, s, {}); return { x: o.x + o.rx * off, z: o.z + o.rz * off }; };
const SIGHT_ACROSS = .7; // a road within 45 degrees of running across the mountains' way
function nearLandmarks(T) {
  const out = [];
  // a map's own sights: two maps may show one each; one of some routes alone (a U-turn's sign) on those only
  LANDMARKS.filter(lm => lm.city === T.route.city && (!lm.routes || lm.routes.includes(baseId(T.route)))).forEach(lm => {
    const land = landOf(T.route, lm), q = land ? rightOfRoad(T, landSignM(T.route, land), T.route.width / 2 + LAND_SIGN.off) : proj(lm.lat, lm.lon, T.origin); let best = 1e18, bi = 0;
    for (let i = 0; i < T.N; i += 2) { const dx = T.X[i] - q.x, dz = T.Z[i] - q.z, d = dx * dx + dz * dz; if (d < best) { best = d; bi = i; } }
    // on a road ridden there and back, the first pass: the Cosmostation's Flow Park, on the left on the way up, was
    // told on the right at the end of the lap
    for (let i = 0; i < bi; i++) if (Math.hypot(T.X[i] - q.x, T.Z[i] - q.z) <= Math.sqrt(best) + FIRST_PASS_M) { bi = i; break; }
    // a sight is shown within its reach of the route: its own, else 14 km for one seen from afar, else 1.3 km
    const dist = Math.sqrt(best); if (dist > (lm.reach || (lm.far ? 14000 : 1300))) return;
    out.push(Object.assign({}, lm, { x: q.x, z: q.z, dist }, sightPass(T, lm, q, dist, T.D[bi])));
  });
  return out;
}
// A sight passed s metres along route T, q its place: the side of the road it stands on there, which is what it is told
// on -- as the road comes to it: on a hairpin, the side it will be on (the Alpen Rose, by a bend of the climb)
function sightPass(T, lm, q, dist, s) {
  const o = sampleAt(T, s, {});
  const side = ((q.x - o.x) * o.rx + (q.z - o.z) * o.rz) > 0 ? 'right' : 'left';
  // one told as on the mountains' side ("told": "mountains"), where the road runs across their way and it stands
  // toward them: on Granfondo's out-and-back past Flow Park, left one way and right the other, the side it was
  // told on was not the side the rider saw it on
  const range = lm.told === 'mountains' && (T.route.mountains || mapOf(T.route).mountains);
  // one on the road itself -- a place known by its name, its bridges there (objects/place.js) -- is told as ahead, and
  // so is one "told": "ahead", a U-turn's sign: the turn, not the side its sign stands on
  const said = dist < (T.route.width || 6) / 2 || lm.told === 'ahead' ? 'ahead'
    : range && range.south != null && Math.abs(o.tz) < SIGHT_ACROSS && q.z > o.z ? 'mountains' : side;
  return { s, side, said };
}
// The sights a ride tells of, each pass of each: on a road ridden there and back, its way back's too (the route's
// "back" point), told then on the side it stands that way (the maintainer, 2026-12-03: the way down from the
// Cosmostation told nothing). One nearer the start than it is told ahead is told on the way back alone: the rider is by
// it at the start, and the road before the start line, at the lap's end, is the way back (the Cosmostation's Flow Park).
function sightPasses(T) {
  return nearLandmarks(T).flatMap(l => {
    const back = (T.route.points || []).filter(p => p.id === l.id && p.way === 'back')
      .map(p => Object.assign({}, l, sightPass(T, l, l, l.dist, p.m + COURSE_S0), { of: l })); // the sight it passes
    l.twoWay = back.length > 0;
    return (l.twoWay && l.s < sightAhead(l) ? [] : [l]).concat(back);
  });
}
// A route's control points beyond its start-finish line: its turns back -- the road reversing its way within 60 m
// either side, a U-turn across a dual carriageway, the loop at the end of an out-and-back -- each at its middle, where
// the way there and the way back 200 m either side come closest, as distances along the route (specs/495-virtual-race).
// Two within 120 m are one turn; a turn after which the route does not come back alongside itself -- 200 m either
// side further apart than 60 m, a circuit's hairpin -- is none.
function turnPoints(T) {
  if (T.turns) return T.turns;
  const k = 15, way = i => Math.atan2(T.Z[i + 1] - T.Z[i], T.X[i + 1] - T.X[i]), found = [], a = {}, b = {};
  for (let i = k; i + k + 1 < T.N; i++) {
    const turn = Math.abs(((way(i + k) - way(i - k) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI);
    if (turn < Math.PI * .8) continue;
    sampleAt(T, T.D[i] - 200, a); sampleAt(T, T.D[i] + 200, b);
    const gap = Math.hypot(a.x - b.x, a.z - b.z), last = found[found.length - 1];
    if (last && T.D[i] - last.end < 120) { last.end = T.D[i]; if (gap < last.gap) Object.assign(last, { s: T.D[i], gap }); }
    else found.push({ s: T.D[i], end: T.D[i], gap });
  }
  T.turns = found.filter(f => f.gap < 60).map(f => f.s);
  return T.turns;
}
// Where a rider at v metres a second is told of a sight beside the route: SIGHT_LEAD_S of riding before its nearest point,
// SIGHT_AHEAD_M at most -- told so far ahead on a climb, a sight came up to two minutes after its words (issue #805) --,
// earlier the further it stands off, so that it is ahead to one side and in view; and before a tunnel's cutting that
// would hide it then -- Nurly Tau was told of in the cutting by Al-Farabi's tunnel, its walls in the way. SIGHT_SAID_S:
// how long it is said; SIGHT_LATE_M: how far past the place it is told at a ride may begin and still tell of it
const SIGHT_AHEAD_M = 220, SIGHT_LEAD_S = 25, SIGHT_OFF_AHEAD = 1.2, SIGHT_SAID_S = 4.5, SIGHT_LATE_M = 60;
// a sight is "quiet" on every route of its map, or on those it names; the others near the road are the ones a ride, its
// map and its route's list tell of
const quietOn = (l, id) => l.quiet === true || (l.quiet || []).includes(id);
const SIGHT_TOLD_M = 700, sightTold = (T, l) => l.dist <= SIGHT_TOLD_M && !quietOn(l, baseId(T.route));
const sightAhead = (l, v = Infinity) => Math.max(Math.min(SIGHT_AHEAD_M, v * SIGHT_LEAD_S), l.dist * SIGHT_OFF_AHEAD);
// the tunnel whose cutting a rider s metres along is in, on whichever lap, or within 20 m of
function cuttingAt(T, s) {
  if (!T.route.tunnels || typeof tunnelZones !== 'function') return undefined;
  const at = ((s % T.L) + T.L) % T.L;
  return tunnelZones(T).find(z => at >= z.s0 - 20 && at <= z.s1 + 20);
}
// a loop's cue before its start line comes on the lap before -- unless its road is ridden there and back (sightPasses)
function sightCue(T, l, v) {
  const at = l.s - sightAhead(l, v), cut = cuttingAt(T, at), cue = cut ? cut.s0 - 40 : at;
  return !l.twoWay ? ((cue % T.L) + T.L) % T.L : Math.max(0, cue);
}
// from s metres along the ride: how far the sight's nearest point is, and which pass of it that will be, by laps
function sightNext(T, l, s) { const left = (((l.s - s) % T.L) + T.L) % T.L; return { left, pass: Math.round((s + left - l.s) / T.L) }; }
// A loop turned back at its start (Kyrbaltabay's): its way back passes the start line heading the other way before
// that turn, and a race finishes there, as in life -- its last lap so many metres short of a whole one (race.js).
// 0 for any other loop: one that passes its line once a lap. Its way back is looked for over the loop's last
// LINE_BACK_M, half a metre at a time.
const LINE_BACK_M = 300;
function lineBack(T, S0) {
  // the lap's last LINE_BACK_M before its line, the line where this ride starts (start-at.js)
  const line = sampleAt(T, S0, {}), o = {}, top = T.L + S0 - COURSE_S0;
  let best = 1, at = null;
  for (let s = top; s > top - LINE_BACK_M; s -= .5) {
    sampleAt(T, s, o);
    const d = Math.hypot(o.x - line.x, o.z - line.z);
    if (d < best && o.tx * line.tx + o.tz * line.tz < -.9) { best = d; at = s; }
  }
  return at == null ? 0 : T.L + S0 - at;
}
// The course of a ride: its track, where it starts and finishes, and the sights along it. A route's own start line is
// 20 m past its first point, its finish a lap on, under the one arch of both. S00 is that line; S0 the one a ride
// starts from, moved further on by the start the member chose (start-at.js); FIN1 the lap's line.
const COURSE_S0 = 20;
function buildCourse(route) {
  const T = buildTrack(route), S0 = COURSE_S0, FIN = COURSE_S0 + T.L;
  return { T, S0, S00: S0, FIN, FIN1: FIN, finBack: lineBack(T, S0), route, lms: sightPasses(T), ticks: [] };
}
