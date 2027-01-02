'use strict';
/* ---------------- What stands round a route: its roads, bridges and tunnels, lines and water ---------------- */
// Each from a route's own data (js/maps.js), in latitude and longitude, as OpenStreetMap maps it; drawn into the
// scenery's group G of the track T, a road W metres wide, on the ground as drawn (ground(x, z)).
const xzOf = (T, p) => proj(p[0], p[1], T.origin);
const spotOf = (T, p) => (p[2] == null ? xzOf(T, p) : { ...xzOf(T, p), y: p[2] }); // a line's point with a number of its own: a height, a depth
// a line of points every `step` metres along a polyline of { x, z }
function along(q, step) {
  const out = [];
  for (let i = 0; i + 1 < q.length; i++) {
    const a = q[i], b = q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z), n = Math.max(1, Math.ceil(L / step));
    for (let j = 0; j < n; j++) {
      const p = { x: a.x + (b.x - a.x) * j / n, z: a.z + (b.z - a.z) * j / n };
      if (a.y != null && b.y != null) p.y = a.y + (b.y - a.y) * j / n; // a line with heights keeps them, in between too
      out.push(p);
    }
  }
  if (q.length) out.push(q[q.length - 1]);
  return out;
}
// a band of half-width h -- a number, or one per point from h(point) -- along points, each of its edges' points at the
// height y gives that point (and its index), its geometry's positions and indexes added to P and I
function band(P, I, pts, h, y, mid) { // mid: the height of its middle, a point more across it
  const base = P.length / 3, n = mid ? 3 : 2;
  pts.forEach((p, i) => {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, w = typeof h === 'function' ? h(p) : h;
    const rx = -(b.z - a.z) / L, rz = (b.x - a.x) / L, l = { x: p.x - rx * w, z: p.z - rz * w }, r = { x: p.x + rx * w, z: p.z + rz * w };
    P.push(l.x, y(l, i), l.z, ...(mid ? [p.x, mid(p, i), p.z] : []), r.x, y(r, i), r.z);
    if (i) for (let v = base + i * n; v < base + (i + 1) * n - 1; v++) I.push(v - n, v - n + 1, v, v - n + 1, v + 1, v);
  });
}
function meshOf(G, P, I, mat, name) {
  if (!I.length) return null;
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setIndex(I); g.computeVertexNormals();
  const m = new THREE.Mesh(g, mat); m.name = name; G.add(m); return m;
}
// a wall standing on a line of { x, z, y0, y1 } points, thick metres through: its two faces, its top and its two ends,
// each turned out -- the app's shadows are set off along a face, and one turned in shaded itself in stripes; open at its
// ends, a parapet was hollow to a rider coming up to it (audit, 2026-12-24)
function wallOf(P, I, pts, thick) {
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], b = pts[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, nx = -(b.z - a.z) / L * thick / 2, nz = (b.x - a.x) / L * thick / 2;
    for (const k of [-1, 1]) {
      const v = P.length / 3;
      P.push(a.x + nx * k, a.y0, a.z + nz * k, b.x + nx * k, b.y0, b.z + nz * k, b.x + nx * k, b.y1, b.z + nz * k, a.x + nx * k, a.y1, a.z + nz * k);
      I.push(...(k > 0 ? [v, v + 1, v + 2, v, v + 2, v + 3] : [v, v + 2, v + 1, v, v + 3, v + 2]));
    }
    const v = P.length / 3;
    P.push(a.x - nx, a.y1, a.z - nz, b.x - nx, b.y1, b.z - nz, b.x + nx, b.y1, b.z + nz, a.x + nx, a.y1, a.z + nz);
    I.push(v, v + 2, v + 1, v, v + 3, v + 2);
    for (const [p, k] of [[i === 0 && a, -1], [i + 2 === pts.length && b, 1]]) if (p) {
      const e = P.length / 3;
      P.push(p.x + nx * k, p.y0, p.z + nz * k, p.x - nx * k, p.y0, p.z - nz * k, p.x - nx * k, p.y1, p.z - nz * k, p.x + nx * k, p.y1, p.z + nz * k);
      I.push(e, e + 1, e + 2, e, e + 2, e + 3);
    }
  }
}

// --- the route's own tunnels: [ramp's start, portal, portal, ramp's end] as indexes of its points. The road goes
// down between the ramps; the land beside it keeps the line between the ramps' ends, the ground the tunnel is cut in.
function tunnelZones(T) {
  if (T.zones) return T.zones;
  // more: other roofs over the same cutting, [[portal, portal], ...], after the first; between them it is open. rise: the
  // ground stands so many metres over the line between its ends, up over CUT_RISE_M of either, by the first and the last
  // portal at the latest: the road runs on as it is there
  T.zones = (T.route.tunnels || []).map(([r0, i0, i1, r1, more = [], rise = 0]) => {
    const roofs = [[i0, i1], ...more].map(r => r.map(i => routeAt(T, i))); // a portal between two points too (js/roadside.js)
    return { s0: T.ptS[r0], s1: T.ptS[r1], p0: roofs[0][0], p1: roofs[roofs.length - 1][1], roofs, rise, y0: T.route.pts[r0][2], y1: T.route.pts[r1][2] };
  });
  return T.zones;
}
const CUT_RISE_M = 90, PIER_M = 4, CUT_BLOCK_M = .35; // the piers of a cutting's roof: so long, twice as far apart; the block between its two halves, over the higher
const groundLine = (z, s) => z.y0 + (z.y1 - z.y0) * clamp((s - z.s0) / (z.s1 - z.s0 || 1), 0, 1) + (z.rise ? z.rise * smooth(Math.min((s - z.s0) / Math.min(CUT_RISE_M, z.p0 - z.s0), (z.s1 - s) / Math.min(CUT_RISE_M, z.s1 - z.p1))) : 0);
// the ground line over a tunnel's ramps and the tunnel at s along the route, or null
function cutGround(T, s, pad = 0) {
  for (const z of tunnelZones(T)) if (s >= z.s0 - pad && s <= z.s1 + pad) return groundLine(z, s);
  return null;
}
// "flyovers": [[r0, r1], ...], a stretch of the route each, as indexes of its points: up a ramp from r0, over its bridge
// ("bridges") and down to r1 -- the land under it keeps the line between the two, the streets below on it, and the bridge
// stands over them on columns. A bridge without: the land follows the road, what it crosses goes under down a cutting
function flyZones(T) {
  if (!T.flyZones) T.flyZones = (T.route.flyovers || []).map(([r0, r1]) => ({ s0: T.ptS[r0], s1: T.ptS[r1], y0: T.route.pts[r0][2], y1: T.route.pts[r1][2] }));
  return T.flyZones;
}
function flyGround(T, s) {
  for (const z of flyZones(T)) if (s >= z.s0 && s <= z.s1) return z.y0 + (z.y1 - z.y0) * (s - z.s0) / (z.s1 - z.s0 || 1);
  return null;
}
// whether the route at s is up on a flyover, clear of the streets on the land: one under it, or its cutting, breaks nothing
// that runs along it -- before its bridge begins too, where a driveway goes through its bank (review, 2026-12-26)
const FLY_OVER_M = 1;
function overStreets(T, s) {
  const y = flyGround(T, s), o = {};
  return y != null && sampleAt(T, s, o).y - y > FLY_OVER_M;
}
// How far the land beside a tunnel's zone at s has come up to its ground line, 0 to 1: over the tunnel itself whole --
// the streets crossing it lie on its roof at that line, and stood 1.2 m over the land beside it, a step where they left
// it and edges to look under (the maintainer, 2026-12-21: Granfondo's streets over its two tunnels) --, and down its
// ramps to the land's own 1.2 m under the road where the road comes up to the ground
function tunnelCover(T, s) {
  for (const z of tunnelZones(T)) {
    if (s < z.s0 || s > z.s1) continue;
    const k = clamp(s < z.p0 ? (s - z.s0) / (z.p0 - z.s0 || 1) : s > z.p1 ? (z.s1 - s) / (z.s1 - z.p1 || 1) : 1, 0, 1);
    return k * k * (3 - 2 * k);
  }
  return 0;
}
// over a tunnel itself, the street that crosses it: the ground line, not the road below
function overTunnel(T, s) {
  for (const z of tunnelZones(T)) if (z.roofs.some(([a, b]) => s >= a - 6 && s <= b + 6)) return groundLine(z, s);
  return null;
}

// how far from the route's line a tunnel's walls and a bridge's sides stand on side k (0 left, 1 right), but for their own
// gap: at the road's edge, a dual road's (js/roadside.js "other") beyond its other half and by its own narrower stretches
const CUT_WALL_M = .35; // a cutting's wall so far past the road's edge
const wallAt = (T, k, s) => otherOf(T) ? wholeEdge(T, k, sampleOf(T, s)) : wideHalf(T, s);
// A dual road's two halves go down one cutting: how far past the route's left edge the median's middle lies at s, and the other
// half's height there; null where it goes down alone. The other half is its own way back, in a zone of its own, or the one its
// data tells (js/roadside.js "other")
const ONE_CUT_M = 5; // two cuttings nearer than that are one
function cutMedian(T, z, s) {
  const O = otherOf(T), i = sampleOf(T, s), p = sampleAt(T, s, {});
  if (O) return O.w[i] && !O.up[i] ? { half: O.gap[i] / 2, y: p.y } : null;
  const e = wideHalf(T, s), x = p.x - p.rx * e, y = p.z - p.rz * e; let best = null;
  for (const b of tunnelZones(T)) if (b !== z) for (let j = sampleOf(T, b.s0); j < T.N && T.D[j] <= b.s1; j++) {
    const dx = T.X[j] - x, dz = T.Z[j] - y, out = dx * T.TZ[i] - dz * T.TX[i], gap = out - wideHalf(T, T.D[j]);
    // beside it, on its left, ridden the other way
    if (T.TX[i] * T.TX[j] + T.TZ[i] * T.TZ[j] < -.9 && Math.abs(dx * T.TX[i] + dz * T.TZ[i]) < 4 && out > 0 && gap < (best ? best.half * 2 : ONE_CUT_M)) best = { half: Math.max(gap, 0) / 2, y: T.Y[j], first: z.s0 < b.s0 };
  }
  return best;
}
// The land is drawn in cells 40 m across: over a tunnel and its cutting it would span the road like a lid, and a cell
// sloping down to the road would cut through the tunnel. So inside their walls, below a little over the ground line,
// the land's shader leaves it out: the zone as boxes along the route, 50 m long at most, wide enough for the bend.
function holesOf(T, W) {
  if (T.holes) return T.holes; // a world's, once: its cuttings (underCuts, T.channels) are laid before its land
  const out = [...(T.boxes || [])], a = {}, b = {}, m = {};
  T.holes = out;
  // a road going on down a cutting under the route: its cutting, as boxes 40 m long at most
  (T.route.roads || []).filter(r => r.onward).forEach(r => {
    const { q, floor } = onwardUnder(T, W, r);
    let k0 = -1;
    // up to its walls, as a tunnel's: wider, the land beside the walls was left out too, a slit along each
    const box = (i0, i1) => {
      const p0 = q[i0], p1 = q[i1], L = Math.hypot(p1.x - p0.x, p1.z - p0.z) || 1, ux = (p1.x - p0.x) / L, uz = (p1.z - p0.z) / L;
      let bend = 0;
      for (let i = i0; i <= i1; i++) bend = Math.max(bend, Math.abs((q[i].z - p0.z) * ux - (q[i].x - p0.x) * uz));
      out.push([new THREE.Vector4((p0.x + p1.x) / 2, (p0.z + p1.z) / 2, ux, uz), new THREE.Vector4(L / 2 + .5, r.w / 2 + .35 + bend, terrainH(T, p0.x, p0.z), terrainH(T, p1.x, p1.z)), 'onward']);
    };
    q.forEach((p, i) => {
      const deep = floor[i] < terrainH(T, p.x, p.z) - .3;
      if (deep && k0 < 0) k0 = i;
      if ((!deep || i === q.length - 1) && k0 >= 0) { for (let s = k0; s < i; s += 10) box(s, Math.min(i, s + 10)); k0 = -1; }
    });
  });
  // a road going under the route down its own cutting (underCuts) and a river's channel down to under its bridge
  // (channelRivers): boxes 40 or 20 points long at most, halved where the land as drawn between its ends rises over the
  // line between theirs -- the box's top is that line, by the route the land bulges -- or where they bend more than
  // CUT_BOX_BEND_M: as wide as its bend, a curved underpass's box left the land out 34 m past its walls, a hole to the
  // sky. Each pixel of the land is tried against every box, and a shader's arrays are bounded (a phone's 224 vectors,
  // two a box): halved at every bend Granfondo's would be 105, at a metre 87 (tests/e2e: 90 at most). Under the land a
  // cutting was a pair of walls on the grass, its road hidden, and Zharokov seemed to cross Al-Farabi on its level (the
  // maintainer, 2026-12-21). One sunk under a flyover is looked down on from over it: its boxes keep inside its walls,
  // and so do a mountain river's, by which the sky showed through the grass (review, 2026-12-27)
  const CUT_BOX_BEND_M = 1, SUNK_BOX_BEND_M = .1;
  const cutBox = (q, land, k, i1, half, kind, most = CUT_BOX_BEND_M) => {
    const h0 = land[k], h1 = land[i1], p0 = q[k], p1 = q[i1], L = Math.hypot(p1.x - p0.x, p1.z - p0.z) || 1, ux = (p1.x - p0.x) / L, uz = (p1.z - p0.z) / L;
    let over = 0, bend = 0;
    for (let i = k; i <= i1; i++) {
      over = Math.max(over, land[i] - h0 - (h1 - h0) * (i - k) / (i1 - k));
      bend = Math.max(bend, Math.abs((q[i].z - p0.z) * ux - (q[i].x - p0.x) * uz));
    }
    if ((over > 1 || bend > most) && i1 - k > 1) { const m = (k + i1) >> 1; cutBox(q, land, k, m, half, kind, most); cutBox(q, land, m, i1, half, kind, most); return; }
    // on past its ends: into the next box by the cutting's half, the outer side of a bend between them left out too;
    // at the cutting's own ends by as much as a wall stands off the box's line, its first stretch slanting to it
    const slant = (i, j) => { const dx = q[j].x - q[i].x, dz = q[j].z - q[i].z; return Math.abs(dx * uz - dz * ux) / (Math.hypot(dx, dz) || 1); };
    const turn = (i, j) => { const dx = q[j].x - q[i].x, dz = q[j].z - q[i].z; return Math.abs(dx * uz - dz * ux) / ((Math.hypot(dx, dz) || 1) + Math.abs(dx * ux + dz * uz)); };
    const e0 = .5 + half * (k > 0 ? turn(k - 1, k) : slant(k, k + 1)), e1 = .5 + half * (i1 < q.length - 1 ? turn(i1, i1 + 1) : slant(i1 - 1, i1)), mid = (e1 - e0) / 2;
    out.push([new THREE.Vector4((p0.x + p1.x) / 2 + ux * mid, (p0.z + p1.z) / 2 + uz * mid, ux, uz), new THREE.Vector4(L / 2 + (e0 + e1) / 2, half + bend, h0, h1), kind]);
  };
  (T.underCuts || []).forEach(c => { for (let k = 0; k + 1 < c.deep.length; k += 40) cutBox(c.deep, c.top, k, Math.min(c.deep.length - 1, k + 40), c.u.w / 2 + .35, 'under', c.own ? SUNK_BOX_BEND_M : CUT_BOX_BEND_M); });
  (T.channels || []).forEach(c => { for (let k = 0; k + 1 < c.pts.length; k += 20) cutBox(c.pts, c.land, k, Math.min(c.pts.length - 1, k + 20), c.half + .35, 'channel', T.route.scenery === 'gorge' ? SUNK_BOX_BEND_M : CUT_BOX_BEND_M); });
  tunnelZones(T).forEach(z => {
    const n = Math.max(1, Math.ceil((z.s1 - z.s0) / 50));
    for (let k = 0; k < n; k++) {
      const sa = z.s0 + (z.s1 - z.s0) * k / n, sb = z.s0 + (z.s1 - z.s0) * (k + 1) / n;
      sampleAt(T, sa, a); sampleAt(T, sb, b);
      const L = Math.hypot(b.x - a.x, b.z - a.z) || 1, ux = (b.x - a.x) / L, uz = (b.z - a.z) / L;
      // over: how far its ground line, risen between its ends, bulges over the line between the box's own
      let bend = 0, l = 0, r = 0, over = 0;
      const ga = cutGround(T, sa), gb = cutGround(T, sb);
      for (let s = sa; s <= sb; s += 5) { sampleAt(T, s, m); bend = Math.max(bend, Math.abs((m.z - a.z) * ux - (m.x - a.x) * uz)); l = Math.max(l, wallAt(T, 0, s) + (otherOf(T) ? 0 : cutMedian(T, z, s)?.half || 0)); r = Math.max(r, wallAt(T, 1, s)); over = Math.max(over, groundLine(z, s) - ga - (gb - ga) * (s - sa) / (sb - sa)); }
      const off = (r - l) / 2; // the box's middle right of the route's line: left of it under a dual road
      // past its ends to the line across the road there, wall to wall: on a bend it slants from the box's end, and 22 m
      // out, at a dual road's far wall, a wedge of land was left lying over the other half between two boxes
      const sla = a.rx * ux + a.rz * uz, slb = b.rx * ux + b.rz * uz, e0 = Math.max(.5, l * sla + .1, -r * sla + .1), e1 = Math.max(.5, r * slb + .1, -l * slb + .1), mid = (e1 - e0) / 2;
      out.push([new THREE.Vector4((a.x + b.x) / 2 - uz * off + ux * mid, (a.z + b.z) / 2 + ux * off + uz * mid, ux, uz), new THREE.Vector4((L + e0 + e1) / 2, (l + r) / 2 + .35 + bend, ga + over, gb + over), 'tunnel']);
    }
  });
  return out;
}
// whether (x, z) lies in a box the land leaves out (holesOf), a tunnel's but where tunnels is false: no pavement or
// barrier stands there, a street crosses it on a deck
const inBox = (boxes, x, z, more = 0) => boxes.some(([a, b]) => { // or within so many metres more of one
  const dx = x - a.x, dz = z - a.y;
  return Math.abs(dx * a.z + dz * a.w) < b.x + more && Math.abs(dz * a.z - dx * a.w) < b.y + more;
});
function overHole(T, x, z, tunnels = true) {
  const holes = holesOf(T, T.route.width); return inBox(tunnels ? holes : holes.filter(h => h[2] !== 'tunnel'), x, z);
}
// Each pixel of the land is tried against every box, and a shader's arrays are bounded (holesOf): a long route's land
// has more of them than LAND_HOLES_MAX -- the small ring 246 on its 39 km -- and its shader the nearest to the camera,
// chosen anew every LAND_HOLES_MOVE_M it goes (follow): what it leaves out is kilometres off, too far to look down into
const LAND_HOLES_MAX = 90, LAND_HOLES_MOVE_M = 40;
function landMaterial(T, W) {
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true }), holes = holesOf(T, W), n = Math.min(holes.length, LAND_HOLES_MAX);
  if (!n) return mat;
  const A = holes.slice(0, n).map(h => h[0]), B = holes.slice(0, n).map(h => h[1]), at = { x: NaN, z: NaN };
  if (holes.length > n) mat.follow = camera => {
    const x = camera.matrixWorld.elements[12], z = camera.matrixWorld.elements[14];
    if (Math.hypot(x - at.x, z - at.z) < LAND_HOLES_MOVE_M) return;
    at.x = x; at.z = z;
    holes.map(h => [Math.hypot(h[0].x - x, h[0].y - z), h]).sort((a, b) => a[0] - b[0]).slice(0, n).forEach(([, h], i) => { A[i] = h[0]; B[i] = h[1]; });
  };
  mat.customProgramCacheKey = () => 'land-holes-' + n; // the shader's arrays are as long as the route's boxes
  mat.onBeforeCompile = sh => {
    sh.uniforms.holeA = { value: A }; sh.uniforms.holeB = { value: B };
    sh.vertexShader = 'varying vec3 vHoleW;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n  vHoleW = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = 'uniform vec4 holeA[' + n + '];\nuniform vec4 holeB[' + n + '];\nvarying vec3 vHoleW;\n' + sh.fragmentShader.replace('void main() {', `void main() {
  for (int i = 0; i < ${n}; i++) {
    vec2 d = vHoleW.xz - holeA[i].xy;
    float u = dot(d, holeA[i].zw), v = dot(d, vec2(-holeA[i].w, holeA[i].z));
    if (abs(u) < holeB[i].x && abs(v) < holeB[i].y && vHoleW.y < mix(holeB[i].z, holeB[i].w, clamp(u / (2.0 * holeB[i].x) + 0.5, 0.0, 1.0)) + 1.5) discard;
  }`);
  };
  return mat;
}

// A road meeting the route that stops in its pavement -- the route maker cuts a way where it runs within 35 degrees of
// the route and half its width and a metre of its line, and the route is drawn narrower on some stretches -- goes on to
// a metre inside the route's road: on the line it comes in at where that line gets there within REACH_ALONG_M, else
// turning onto the route at REACH_TAPER: Rozybakiev's slip road onto Al-Farabi ended square at the pavement's edge
// (the maintainer, 2026-12-21); a slip road merges across the pavement as it does
const REACH_ALONG_M = 40, REACH_STEP_M = .5, REACH_TAPER = .2, REACH_TAPER_LEAST_M = 4, REACH_DECK_M = 6;
function reachRoute(T, r, wide) {
  if (r.onward || !r.pts || r.pts.length < 2) return r;
  const o = {}, gap = (x, z) => {
    const n = routeNearest(T, x, z); sampleAt(T, n.s, o);
    return n.d - edgeOn(T, (x - o.x) * o.rx + (z - o.z) * o.rz >= 0 ? 1 : 0, sampleOf(T, n.s));
  };
  // the ends of the bridges over the route: a road meeting one climbs onto its deck, never led on under it (Sokol's)
  const decks = (T.route.over || []).flatMap(b => b.pts.length ? [xzOf(T, b.pts[0]), xzOf(T, b.pts[b.pts.length - 1])] : []);
  let pts = r.pts;
  for (const end of [0, 1]) {
    const q = pts.map(p => xzOf(T, p)), e = end ? q.length - 1 : 0, f = end ? q.length - 2 : 1, g = gap(q[e].x, q[e].z);
    if (g <= 0 || g > wide + 2 || gap(q[f].x, q[f].z) <= g) continue; // on the road already, or not coming to it
    if (decks.some(d => Math.hypot(d.x - q[e].x, d.z - q[e].z) < REACH_DECK_M)) continue;
    const L = Math.hypot(q[e].x - q[f].x, q[e].z - q[f].z) || 1, dx = (q[e].x - q[f].x) / L, dz = (q[e].z - q[f].z) / L;
    let to = null;
    for (let a = REACH_STEP_M; a <= REACH_ALONG_M && !to; a += REACH_STEP_M) {
      const x = q[e].x + dx * a, z = q[e].z + dz * a;
      if (gap(x, z) <= -1) to = { x, z };
    }
    if (!to) { // running all but alongside: onto the route a little ahead, the way it goes
      const n = routeNearest(T, q[e].x, q[e].z); sampleAt(T, n.s, o);
      const side = (q[e].x - o.x) * o.rx + (q[e].z - o.z) * o.rz >= 0 ? 1 : 0, way = Math.sign(dx * o.tx + dz * o.tz);
      const s = n.s + way * Math.min(REACH_ALONG_M, Math.max(REACH_TAPER_LEAST_M, g / REACH_TAPER));
      if (!way || s < 0 || s > T.L) continue;
      sampleAt(T, s, o);
      const off = (side ? 1 : -1) * (edgeOn(T, side, sampleOf(T, s)) - 1);
      to = { x: o.x + o.rx * off, z: o.z + o.rz * off };
      if (gap(to.x, to.z) > -.5) continue;
    }
    // never onto the route down a tunnel's ramp, on its bridge or over a cutting, nor led along an underpass's cutting:
    // no road joins it there -- one led on dived 3 m to it at Granfondo's tunnels, one ran 27 m over a cutting's floor
    const at = routeNearest(T, to.x, to.z).s, far = Math.hypot(to.x - q[e].x, to.z - q[e].z);
    if (cutGround(T, at, 5) != null || onBridge(T, at) || overCut(T, at)) continue;
    let through = false;
    for (let a = 0; a <= far && !through; a += 1) through = inCutting(T, q[e].x + (to.x - q[e].x) * a / (far || 1), q[e].z + (to.z - q[e].z) * a / (far || 1));
    if (through) continue;
    const ll = unproj(to.x, to.z, T.origin);
    pts = end ? [...pts, [ll.lat, ll.lon]] : [[ll.lat, ll.lon], ...pts];
  }
  return pts === r.pts ? r : { ...r, pts };
}
// a road's line, a row every ROAD_STEP_M; on a land cut fine twice as often where it comes to the route's own road: a row by
// that road lies under it whole (addRoads onRoute), and with the next one 5 m off its edge a corner lay 1.5 m in the bank
const ROAD_STEP_M = 5, ROAD_MEET_M = 12;
// A turn the map makes in one point goes round an arc, just wide enough for the road's inner edge and no further off that point than the road
// is wide: the gravel of its one leg lay across the other's (#802)
const TURN_FROM = .45, TURN_STEP = .4;
function roundTurns(line, w) {
  const q = line.filter((p, i) => !i || Math.hypot(p.x - line[i - 1].x, p.z - line[i - 1].z) > .5); // a point told twice has no way through it
  return q.flatMap((p, i) => {
    const a = q[i - 1], b = q[i + 1]; if (!a || !b) return [p];
    const la = Math.hypot(p.x - a.x, p.z - a.z), lb = Math.hypot(b.x - p.x, b.z - p.z), from = Math.atan2(p.z - a.z, p.x - a.x), by = Math.atan2(b.z - p.z, b.x - p.x) - from;
    const turn = Math.atan2(Math.sin(by), Math.cos(by)), half = Math.abs(turn) / 2; if (2 * half < TURN_FROM || half > 1.5) return [p];
    const t = Math.min(la * .45, lb * .45, Math.min(w / 2 + .5, w / (1 / Math.cos(half) - 1)) * Math.tan(half)), n = Math.ceil(2 * half / TURN_STEP), step = 2 * t / Math.tan(half) * Math.sin(half / n);
    const arc = [{ x: p.x - Math.cos(from) * t, z: p.z - Math.sin(from) * t }];
    for (let k = 0; k < n; k++) { const at = from + turn * (k + .5) / n; arc.push({ x: arc[k].x + Math.cos(at) * step, z: arc[k].z + Math.sin(at) * step }); }
    return arc;
  });
}
function roadLine(T, r) {
  const q = along(roundTurns(r.pts.map(p => xzOf(T, p)), r.w), ROAD_STEP_M);
  if (!T.route.fine) return q;
  const by = q.map(p => pastRoad(T, p.x, p.z, routeNearest(T, p.x, p.z)) < ROAD_MEET_M);
  return q.flatMap((p, i) => (i && (by[i] || by[i - 1]) ? [{ x: (p.x + q[i - 1].x) / 2, z: (p.z + q[i - 1].z) / 2 }, p] : [p]));
}
// --- How high the side roads lie. One of asphalt is levelled into the land, as a road is built (the maintainer, 2026-12-31, #802):
// level across, its land evened over SIDE_EVEN_M either way, along it no steeper than SIDE_GRADE -- or than the land is over
// SIDE_BY_M there --, as much cut as filled where the land is steeper; at the height of what it meets: the route's road, a road
// going on past its turn, a wider asphalt road laid before it. The land over it is cut down to it (world.js), a bank closes it
// below (addRoads). A dirt road lies on the land, comes up to an asphalt one's height where it meets it, and is left out where
// it would stand as a wall: steeper along than DIRT_STEEP over DIRT_BY_M, or tilted more than DIRT_TILT across ("better without them")
const SIDE_GRADE = .12, SIDE_BY_M = 100, SIDE_EVEN_M = 15, SIDE_UNDER_M = .03, DIRT_RISE = .2, DIRT_STEEP = .3, DIRT_BY_M = 20, DIRT_TILT = .5, DIRT_UP_M = .5, DIRT_LEAST_M = 30, TOUCHES_M = .5;
// Each road's level: its rows q, how far along each is (cum), its height there (ys) and how much higher its right edge lies than
// its middle (tilt) -- nought but on a road it meets; touches: how far the route is from one that touches another side by side, else 0; loose: the rows that lie on the land as it is, rise: how low a dirt road may lie there
// -- cuts(x, z): whether the land there can be cut down to a road; elsewhere, on land all but level, the road lies over it whole
function levelRoads(T, roads, ground, cuts) {
  const levels = new Map(), cells = new Map(), CELL = 16, NEXT_M = ROAD_STEP_M + 1, at = v => Math.floor(v / CELL);
  const here = (x, z) => cells.get(cellKey(at(x), at(z))) || [], off = ([l, i], x, z) => { // how far (x, z) is from that stretch of it, and how far along
    const a = l.q[i], b = l.q[i + 1], dx = b.x - a.x, dz = b.z - a.z, f = clamp(((x - a.x) * dx + (z - a.z) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    return [Math.hypot(a.x + dx * f - x, a.z + dz * f - z), f];
  };
  const laid = (x, z, m) => { // the height of the levelled road (x, z) lies on, or within m of
    let best = Infinity, y = null;
    for (const e of here(x, z)) {
      const [l, i] = e; if (!l.ys || l.r.c || l.yard) continue;
      const [d, f] = off(e, x, z); if (d < l.r.w / 2 + m && d < best) { best = d; y = l.ys[i] + (l.ys[i + 1] - l.ys[i]) * f - SIDE_UNDER_M; }
    }
    return y;
  };
  const onYard = (x, z) => here(x, z).some(e => e[0].yard && off(e, x, z)[0] < e[0].r.w / 2);
  const own = (x, z, m) => { // the same of the route's road and of one going on past its turn
    const n = routeNearest(T, x, z);
    if (pastRoad(T, x, z, n) < m && n.s <= T.L && flyGround(T, n.s) == null) {
      const top = overTunnel(T, n.s); if (top != null) return top + .05;
      if (!T.route.tunnels || cutGround(T, n.s) == null) return routeAcross(T, x, z, n).y - .05;
    }
    for (const l of T.onwardLines || []) {
      if (x < l.box[0] || x > l.box[1] || z < l.box[2] || z > l.box[3]) continue;
      const k = nearestOn(l.q, x, z); if (k && !l.cut[k.j] && k.d < l.r.w / 2 + m) return l.ys[k.j] + (l.ys[k.j + 1] - l.ys[k.j]) * k.f - .05;
      // just past its far end too: a street it runs into, its last point there, dipped 1.1 m in its last 5 m (Polis, 2027-01-03)
      const n = l.q.length - 1, end = l.q[n]; if (!k && !l.cut[n - 1] && Math.hypot(end.x - x, end.z - z) < l.r.w / 2 + m) return l.ys[n] - .05;
    }
    return null;
  };
  const among = roads.filter(r => !r.onward && r.pts.length > 1);
  among.forEach((r, k) => {
    const q = roadLine(T, r), cum = [0]; for (let i = 1; i < q.length; i++) cum.push(cum[i - 1] + Math.hypot(q[i].x - q[i - 1].x, q[i].z - q[i - 1].z));
    const l = { r, q, cum, lift: .02 + (k % 5) * .015 }, m = r.w + NEXT_M; levels.set(r, l); // two roads that meet never flicker
    for (let i = 0; i + 1 < q.length; i++) for (let cx = at(Math.min(q[i].x, q[i + 1].x) - m); cx <= at(Math.max(q[i].x, q[i + 1].x) + m); cx++)
      for (let cz = at(Math.min(q[i].z, q[i + 1].z) - m); cz <= at(Math.max(q[i].z, q[i + 1].z) + m); cz++) { const key = cellKey(cx, cz); (cells.get(key) || cells.set(key, []).get(key)).push([l, i]); }
  });
  // strips side by side, each over the next one's edge for most of its way, are a yard or a car park: it lies on the land whole, as the land
  // is; so does a strip painted plain grey, a petrol station's. Levelled one by one they lay in steps and humps (2027-01-02)
  // -- and two that only touch lie at one level, the nearer the route's: each at its own, Medeu's car park by 9.56 km stood in terraces 5 m high
  const beside = (l, is) => l.q.filter((p, i) => { // is(o, past, f): by the other strip, how far it is from edge to edge and how far along its stretch
    const s = l.q[Math.max(0, i - 1)], e = l.q[Math.min(l.q.length - 1, i + 1)], D = Math.hypot(e.x - s.x, e.z - s.z) || 1;
    return here(p.x, p.z).some(([o, j]) => {
      if (o === l) return false;
      const a = o.q[j], dx = o.q[j + 1].x - a.x, dz = o.q[j + 1].z - a.z, L = Math.hypot(dx, dz) || 1, f = ((p.x - a.x) * dx + (p.z - a.z) * dz) / L / L;
      return Math.abs((e.x - s.x) * dx + (e.z - s.z) * dz) / L / D > .95 && is(o, Math.abs((p.x - a.x) * dz - (p.z - a.z) * dx) / L - (l.r.w + o.r.w) / 2, f);
    });
  }).length > l.q.length / 2;
  for (const l of levels.values()) l.yard = (!!l.r.c && new THREE.Color(l.r.c).getHSL({}).s < .04) || beside(l, (o, past, f) => past < -1 && f > .02 && f < .98);
  for (const l of levels.values()) l.touches = !l.r.c && !l.yard && beside(l, (o, past, f) => !o.r.c && !o.yard && past >= -1 && past < TOUCHES_M && f > -.02 && f < 1.02) ? routeNearest(T, l.q[l.q.length >> 1].x, l.q[l.q.length >> 1].z).d : 0;
  for (const r of among.filter(r => !r.c).sort((a, b) => b.w - a.w || levels.get(a).touches - levels.get(b).touches).concat(among.filter(r => r.c))) {
    const l = levels.get(r), { q, cum, lift } = l, n = q.length, L = cum[n - 1], half = r.w / 2;
    if (l.yard) { l.ys = q.map(() => null); l.loose = q.map(() => true); l.tilt = q.map(() => 0); l.rise = null; continue; }
    const edge = (i, k) => { const a = q[Math.max(0, i - 1)], b = q[Math.min(n - 1, i + 1)], d = Math.hypot(b.x - a.x, b.z - a.z) || 1; return [q[i].x - (b.z - a.z) / d * half * k, q[i].z + (b.x - a.x) / d * half * k]; };
    // on the route's road by any of its breadth, as it is drawn there (addRoads), on another's by its middle, or beside one it touches
    const byRoute = q.map((p, i) => !r.c && own(p.x, p.z, half) != null && [0, -1, 1].some(k => own(...edge(i, k), 0) != null)), on = q.map((p, i) => byRoute[i] || laid(p.x, p.z, 0) != null);
    const beside = q.map(p => !!l.touches && laid(p.x, p.z, half + TOUCHES_M) != null), near = (rows, i) => rows[i] || rows[i - 1] || rows[i + 1];
    const meets = (i, x, z) => (near(byRoute, i) ? own(x, z, half + NEXT_M) : null) ?? (near(on, i) || near(beside, i) ? laid(x, z, half + NEXT_M) : null), held = q.map((p, i) => meets(i, p.x, p.z));
    // two it meets one right after the other, at heights of their own: the one not the route's lets it go for as far as a ramp to the other needs
    if (!r.c) for (let i = 0; i + 1 < n; i++) {
      if (held[i] == null || held[i + 1] == null || Math.abs(held[i + 1] - held[i]) <= DIRT_STEEP * (cum[i + 1] - cum[i])) continue;
      const back = near(byRoute, i + 1) && !near(byRoute, i), from = back ? i + 1 : i, way = back ? -1 : 1;
      for (let j = from + way; j > 0 && j < n - 1 && held[j] != null && Math.abs(held[j] - held[from]) > SIDE_GRADE * Math.abs(cum[j] - cum[from]); j += way) held[j] = null;
    }
    l.tilt = q.map((_, i) => { if (held[i] == null) return 0; const [a, b] = [-1, 1].map(k => meets(i, ...edge(i, k))); return a == null || b == null || Math.abs(b - a) > r.w * DIRT_STEEP ? 0 : (b - a) / 2; }); // both on one road, not on two one over the other
    const step = (v, most, sign, pick) => { // v no further from its neighbours' than `most` lets it be, there and back
      for (let i = 1; i < n; i++) v[i] = pick(v[i], v[i - 1] + sign * most[i] * (cum[i] - cum[i - 1]));
      for (let i = n - 2; i >= 0; i--) v[i] = pick(v[i], v[i + 1] + sign * most[i + 1] * (cum[i + 1] - cum[i]));
      return v;
    };
    if (r.c) {
      l.loose = held.map(y => y == null);
      l.rise = l.loose.includes(false) ? step(held.map(y => y ?? -Infinity), q.map(() => DIRT_RISE), -1, Math.max) : null;
      l.ys = held;
      continue;
    }
    l.loose = q.map(p => onYard(p.x, p.z)); // by its middle: a street along a yard's edge is levelled, the yard's land cut to it
    l.loose.forEach((on, i) => { if (on) { held[i] = ground(q[i].x, q[i].z) + lift; l.tilt[i] = 0; } });
    // an end that meets nothing comes out on its land, not over it -- but for one cut short just past a road it meets, by a step 3 m high
    for (const [i, j] of [[0, held.findIndex(y => y != null)], [n - 1, n - 1 - [...held].reverse().findIndex(y => y != null)]]) if (held[i] == null) {
      const y = ground(q[i].x, q[i].z) + lift, most = DIRT_STEEP * Math.abs(cum[i] - cum[j]);
      held[i] = held[j] == null ? y : clamp(y, held[j] - most, held[j] + most);
    }
    // its land's height so far along it, past its ends straight on
    const land = q.map((p, i) => held[i] ?? ground(p.x, p.z)), past = (i, j, d) => { const D = Math.hypot(q[i].x - q[j].x, q[i].z - q[j].z) || 1; return ground(q[i].x + (q[i].x - q[j].x) / D * d, q[i].z + (q[i].z - q[j].z) / D * d); };
    const height = d => {
      if (d < 0) return past(0, 1, -d); if (d > L) return past(n - 1, n - 2, d - L);
      let a = 0, b = n - 1; while (b - a > 1) { const m = (a + b) >> 1; if (cum[m] <= d) a = m; else b = m; }
      return land[a] + (land[b] - land[a]) * (d - cum[a]) / (cum[b] - cum[a] || 1);
    };
    const even = cum.map(d => { const e = Math.min(SIDE_EVEN_M, d, L - d); return (height(d - e) + height(d - e / 2) + height(d) + height(d + e / 2) + height(d + e)) / 5 + lift; });
    const most = cum.map(d => Math.max(SIDE_GRADE, Math.abs(height(d + SIDE_BY_M / 2) - height(d - SIDE_BY_M / 2)) / SIDE_BY_M));
    let was = -1; // between two roads it meets as steep as it has to be
    held.forEach((y, i) => { if (y == null) return; if (was >= 0) for (let k = was + 1, g = Math.abs(y - held[was]) / (cum[i] - cum[was] || 1); k <= i; k++) most[k] = Math.max(most[k], g); was = i; });
    const over = step([...even], most, -1, Math.max), under = step([...even], most, 1, Math.min);
    const low = step(held.map(y => y ?? -Infinity), most, -1, Math.max), high = step(held.map(y => y ?? Infinity), most, 1, Math.min);
    l.ys = held.map((y, i) => y ?? clamp((over[i] + under[i]) / 2, low[i], high[i]));
    q.forEach((p, i) => { if (held[i] == null && !cuts(p.x, p.z)) for (const k of [-1, 0, 1]) l.ys[i] = Math.max(l.ys[i], ground(...edge(i, k)) + lift); });
  }
  levels.at = (x, z) => laid(x, z, 0); // the height of the levelled road (x, z) lies on, else null
  return levels;
}
// The fine land (js/land.js) cut down to the roads levelled into it: where a triangle of it rises over the road or SIDE_CLEAR_M beside,
// those of its corners that stand higher than the road come down to it, as far as it takes for the triangle to lie under the road's edge --
// all three down as far, as under a road going on past a turn, the road ran on a dam in a ditch of its own. No corner shared with a
// coarse cell, which would open a slit
const SIDE_CLEAR_M = .5, SIDE_CUT_M = 2.5;
function cutToLevels(T, fine, x0, z0, x1, z1) {
  const { grid, nx, nz } = fine, w = nx + 1;
  const down = (x, z, y) => {
    if (fine.ground(x, z) <= y) return;
    const fx = (x - x0) / (x1 - x0) * nx, fz = (z - z0) / (z1 - z0) * nz, ix = Math.floor(fx), iz = Math.floor(fz), u = fx - ix, v = fz - iz, B = ix + w * (iz + 1), D = ix + 1 + w * iz;
    const three = (u + v <= 1 ? [[ix + w * iz, 1 - u - v], [B, v], [D, u]] : [[ix + 1 + w * (iz + 1), u + v - 1], [B, 1 - u], [D, 1 - v]]).map(([c, share]) => [c, share, grid.getY(c) - y]);
    const sum = sign => three.reduce((s, [, share, up]) => s + share * Math.max(0, sign * up), 0), part = sum(-1) / sum(1);
    for (const [c, , up] of three) if (up > 0 && !fine.meets(c)) grid.setY(c, y + up * part);
  };
  for (const { r, q, ys, tilt, loose, yard } of T.levels.values()) if (!r.c && !yard) for (let i = 0, wide = r.w / 2 + SIDE_CLEAR_M, steps = Math.ceil(2 * wide), offs = Array.from({ length: steps + 1 }, (_, k) => (2 * k / steps - 1) * wide); i + 1 < q.length; i++) {
    const a = q[i], b = q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, n = Math.ceil(L / SIDE_CUT_M);
    if ((loose[i] && loose[i + 1]) || (!fine.has(a.x, a.z) && !fine.has(b.x, b.z))) continue; // there it lies over the land whole (levelRoads)
    for (let j = 0; j < n + (i + 2 === q.length); j++) for (const off of offs) {
      const f = j / n, x = a.x + (b.x - a.x) * f - (b.z - a.z) / L * off, z = a.z + (b.z - a.z) * f + (b.x - a.x) / L * off;
      down(x, z, ys[i] + (ys[i + 1] - ys[i]) * f + (tilt[i] + (tilt[i + 1] - tilt[i]) * f) * clamp(2 * off / r.w, -1, 1) - .1);
    }
  }
  // at the fine land's border, where a corner shared with a coarse cell is not cut, the road lies over what is left
  for (const { r, q, ys, tilt, loose, yard, lift } of T.levels.values()) if (!r.c && !yard) for (let i = 0; i + 1 < q.length; i++) {
    if (loose[i] || loose[i + 1]) continue;
    const a = q[i], b = q[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1; let up = 0;
    for (const f of [0, .25, .5, .75, 1]) for (const k of [-1, 0, 1]) {
      const off = k * r.w / 2, x = a.x + (b.x - a.x) * f - (b.z - a.z) / L * off, z = a.z + (b.z - a.z) * f + (b.x - a.x) / L * off;
      up = Math.max(up, fine.ground(x, z) + lift - ys[i] - (ys[i + 1] - ys[i]) * f - (tilt[i] + (tilt[i + 1] - tilt[i]) * f) * k);
    }
    ys[i] += up; ys[i + 1] += up;
  }
  // and to a lay-by: a slope right behind one came up through its outer metres, 1.1 m high by Medeu's 11.13 km (2027-01-02)
  for (const e of T.route.edges || []) if (e.k === 'layby') for (let s = routeAt(T, e.from); s < routeAt(T, e.to); s++) {
    const o = sampleAt(T, s, {}), half = halfAt(T, s), wide = laybyAt(T, s, e.side) + SIDE_CLEAR_M, n = Math.ceil(wide);
    for (let k = 0; k <= n; k++) { const off = (half + wide * k / n) * e.side; down(o.x + o.rx * off, o.z + o.rz * off, o.y - .1); }
  }
}
// A dirt road as the pieces of it a road can lie on (DIRT_STEEP, DIRT_TILT), none left shorter than DIRT_LEAST_M; any other road whole
function offSteep(T, ground) {
  return r => {
    const l = T.levels.get(r); if (!l || !r.c || l.yard) return [r];
    const { q, cum, loose, rise } = l, n = q.length, L = cum[n - 1];
    const lies = (x, z, i) => { // as addRoads lays it: down from the route's height, or an asphalt road's, to the land
      if (!loose[i]) return l.ys[i];
      const g = Math.max(ground(x, z), rise ? rise[i] : -Infinity), at = routeNearest(T, x, z), past = pastRoad(T, x, z, at);
      if (past > 22 || at.s > T.L) return g;
      const y = routeAcross(T, x, z, at).y; return past < .3 ? y : Math.max(y + (g - y) * past / 22, g);
    };
    const edge = (i, k) => { const a = q[Math.max(0, i - 1)], b = q[Math.min(n - 1, i + 1)], d = Math.hypot(b.x - a.x, b.z - a.z) || 1; return lies(q[i].x - (b.z - a.z) / d * r.w / 2 * k, q[i].z + (b.x - a.x) / d * r.w / 2 * k, i); };
    const ys = q.map((p, i) => lies(p.x, p.z, i)), tilt = q.map((_, i) => (edge(i, 1) - edge(i, -1)) / r.w), off = new Uint8Array(n);
    for (let i = 0, j = 0; i + 1 < n; i++) { // off: the stretch from this row to the next
      while (j + 1 < n && cum[j] < cum[i] + DIRT_BY_M) j++;
      if (cum[j] < cum[i] + DIRT_BY_M && i) break; // past the last whole window; a road shorter than one is its own
      const f = Math.min(1, (cum[i] + DIRT_BY_M - cum[j - 1]) / (cum[j] - cum[j - 1] || 1)), run = Math.min(DIRT_BY_M, cum[j] - cum[i]) || 1;
      const lean = tilt.slice(i, j + 1).reduce((a, b) => a + b, 0) / (j + 1 - i);
      if (Math.abs(ys[j - 1] + (ys[j] - ys[j - 1]) * f - ys[i]) > DIRT_STEEP * run || Math.abs(lean) > DIRT_TILT) off.fill(1, i, j);
    }
    if (!off.includes(1)) return [r];
    // no cut end over the land or on edge: by Shirokaya Shchel's 9.65 km thirty metres of a track were left along the route's edge, in the air
    const hangs = i => loose[i] && (Math.abs(tilt[i]) > DIRT_TILT || ys[i] - ground(q[i].x, q[i].z) > DIRT_UP_M), out = [];
    for (let a = 0; a + 1 < n; a++) {
      if (off[a]) continue;
      let b = a, from = a; while (b + 1 < n && !off[b]) b++;
      const next = b;
      while (from && from < b && hangs(from)) from++;
      while (b < n - 1 && b > from && hangs(b)) b--;
      if (cum[b] - cum[from] >= DIRT_LEAST_M) {
        const cut = v => v && v.slice(from, b + 1), piece = { ...r, pts: cut(q).map(p => { const ll = unproj(p.x, p.z, T.origin); return [ll.lat, ll.lon]; }) };
        T.levels.set(piece, { r: piece, q: cut(q), cum: cut(cum).map(d => d - cum[from]), lift: l.lift, ys: cut(l.ys), tilt: cut(l.tilt), loose: cut(loose), rise: cut(rise) });
        out.push(piece);
      }
      a = next;
    }
    return out;
  };
}
// what a side road's bank stops at: any road as drawn, the route's own too
function bankStops(T) { const side = roadsNear(T, T.roadsDrawn.filter(r => r.pts.length > 1)); return (x, z) => side(x, z, 0) || onRoadOf(T, x, z); }
// A side road's bank down to the land, from its edge { x, y, z } out along the unit way [x, z]: the verge's outer point, level with the edge but
// for a hand's breadth, then the bank's foot a little under the land, as far out as the verge stands over the land there times the first of
// SIDE_BANK_SLOPES that comes down within SIDE_BANK_M -- on a hillside as steep as itself a bank of 1 in 1.6 ran on down it and lay over the
// next road (2027-01-02) --, and no further than to a road (x, z) => whether one lies there; where one lies right beside, straight down from the
// edge. No bank, both at the edge itself, where it would lie over a cutting (hole): down Central loop's tunnel ramps one stood out through the
// wall as a ledge (audit, 2026-12-24)
const SIDE_VERGE_M = .45, SIDE_VERGE_DROP_M = .04, SIDE_BANK_SLOPES = [1.6, 1, .5], SIDE_BANK_M = 8, SIDE_BANK_LEAST_M = .3, SIDE_BANK_UNDER_M = .25;
function sideBank(edge, out, ground, hole = () => false, road = () => false) {
  const verge = { x: edge.x + out[0] * SIDE_VERGE_M, y: edge.y - SIDE_VERGE_DROP_M, z: edge.z + out[1] * SIDE_VERGE_M };
  const onto = d => road(verge.x + out[0] * d, verge.z + out[1] * d);
  if (!hole(verge.x, verge.z) && onto(0)) return { verge: edge, foot: { x: edge.x, y: Math.min(edge.y, ground(edge.x, edge.z) - SIDE_BANK_UNDER_M), z: edge.z } };
  let run = 0;
  for (const slope of SIDE_BANK_SLOPES) {
    run = SIDE_BANK_LEAST_M;
    for (let step = 0; step < 4; step++) run = Math.max(SIDE_BANK_LEAST_M, (verge.y - ground(verge.x + out[0] * run, verge.z + out[1] * run)) * slope);
    if (run <= SIDE_BANK_M) break;
  }
  run = Math.min(run, SIDE_BANK_M);
  for (let d = 0; d < run;) { d = Math.min(d + 1, run); if (onto(d)) run = Math.max(0, d - (onto(d - .5) ? 1 : .5)); }
  const fx = verge.x + out[0] * run, fz = verge.z + out[1] * run;
  if (hole(verge.x, verge.z) || hole(fx, fz)) return { verge: edge, foot: edge };
  return { verge, foot: { x: fx, y: Math.min(verge.y, ground(fx, fz) - SIDE_BANK_UNDER_M), z: fz } };
}
const SQUARE_OFF_M = 12, ROAD_CREASE_M = 2.5, ROAD_JOIN_M = 1, RAMP_WALL_GAP_M = .3, ROAD_NARROWEST_HALF_M = 1;
// the colour of every point of the roads' bands: an unpaved road's own, else its asphalt's, told ("a") or any street's
const roadColours = (strips, asphalt) => strips.flatMap(s => Array(2 * s.n).fill(new THREE.Color(s.c || s.a || asphalt).toArray()).flat());
// --- the roads round the route: on the ground, rising onto the route's own road where they meet it
// -- giving the outline of each one's asphalt where it crosses a cutting on a deck: that cutting's walls stand under it
// -- and, where paint(x, z, y, c) colours it, an asphalt road's bank from its edge down to the land
function addRoads(G, T, W, roads, ground, decks = [], paint = null) {
  const P = [], I = [], WP = [], WI = [], BP = [], BI = [], BC = [], ramps = rampsOf(T, roads, decks, ground), strips = [], crossings = [], tone = new THREE.Color(), onRoad = bankStops(T);
  // a deck's end, where a road onto a bridge begins: not a place where the road runs into the route's own
  // -- each with the way across it, to where its parapets end
  const deckEnds = decks.filter(d => !d.b.foot).flatMap(d => [[d.q[0], d.q[1]], [d.q[d.q.length - 1], d.q[d.q.length - 2]]].map(([p, n]) => {
    const L = Math.hypot(n.x - p.x, n.z - p.z) || 1;
    return { x: p.x, z: p.z, nx: -(n.z - p.z) / L * d.b.w / 2, nz: (n.x - p.x) / L * d.b.w / 2 };
  }));
  const atDeck = p => deckEnds.find(e => Math.hypot(e.x - p.x, e.z - p.z) < TOUCH_M);
  // a ramp begins at its deck's own corners, not square to itself: off at an angle, Sokol's wall stood a metre inside the
  // track's edge and left a black gap to the deck on its other side (audit, 2026-12-24)
  const corner = (d, x, z) => { const k = (x - d.x) * d.nx + (z - d.z) * d.nz < 0 ? -1 : 1; return { x: d.x + d.nx * k, z: d.z + d.nz * k }; };
  roads.forEach((r, k) => {
    const level = T.levels.get(r), { q, cum, lift } = level, flat = !r.c && !level.yard, up = ramps[k];
    // a slip road that runs into the route's own road comes down to it over its last 30 m, from a ramp too; a ramp
    // elsewhere keeps its height, beside the route's edge as well -- a deck's end may stand a metre off it
    const joins = [q[0], q[q.length - 1]].map(p => pastRoad(T, p.x, p.z, routeNearest(T, p.x, p.z)) < 3 && !atDeck(p));
    const toJoin = i => Math.min(joins[0] ? cum[i] : Infinity, joins[1] ? cum[cum.length - 1] - cum[i] : Infinity);
    // the land under a point of the road and ROAD_CREASE_M either way along it: a stretch between two points crossing
    // a fold of the land drawn -- its planes tens of metres wide -- went under it, by up to 6 m on Medeu's slopes
    // -- and across it (p an edge's point, as band lays it; the other edge across its middle): where a fold of the land
    // rises over the line between its edges, the road raised by as much, still tilted as the land is. Across a slope the
    // land's plane rose over the road's middle, by 0.64 m on Medeu's, once the land's lattice moved 6 m with the route's
    // turn at the top (2026-12-04); and the land half a road past its edge held the lower edge 1-2 m over the land drawn
    // (review, 2026-12-04)
    // how far p lies towards its right edge at the row i, its left one at -1
    const acrossAt = (p, i) => { const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1; return ((p.x - q[i].x) * -(b.z - a.z) + (p.z - q[i].z) * (b.x - a.x)) / L / (r.w / 2); };
    const onLand = (p, i) => {
      const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
      const dx = (b.x - a.x) / L * ROAD_CREASE_M, dz = (b.z - a.z) / L * ROAD_CREASE_M, o = { x: 2 * q[i].x - p.x, z: 2 * q[i].z - p.z };
      const at = e => Math.max(...[-1, -.5, 0, .5, 1].map(k => ground(e.x + dx * k, e.z + dz * k))), own = at(p), far = at(o);
      let over = 0;
      for (const t of [.25, .5, .75]) over = Math.max(over, ground(p.x + (o.x - p.x) * t, p.z + (o.z - p.z) * t) - own - (far - own) * t);
      return own + over;
    };
    const roofed = q.map(p => !!T.route.tunnels && overTunnel(T, routeNearest(T, p.x, p.z).s) != null);
    // onto a road going on past a turn it ends on it comes up as onto the route's own: left on the land, 1.2 m under
    // that road, its mouth lay under that road's bank (review, 2026-12-26)
    const onto = [q[0], q[q.length - 1]].map(p => (T.onwardLines || []).find(l => { const n = nearestOn(l.q, p.x, p.z); return n && !l.cut[n.j] && n.d < l.r.w / 2 + 3; }));
    const height = (p, i) => {
      const y = heightBy(p, i), l = onto[0] && cum[i] < 30 ? onto[0] : cum[cum.length - 1] - cum[i] < 30 ? onto[1] : null, n = l && nearestOn(l.q, p.x, p.z);
      if (!n || by(onRoute, i)) return y; // under the route's own road where it lies on that
      const top = l.ys[n.j] + (l.ys[n.j + 1] - l.ys[n.j]) * n.f, past = n.d - l.r.w / 2;
      if (past < .3 || by(onIt, i)) return top - .05;
      return flat && !up && !level.loose[i] ? y : Math.max(top + (y - top) * clamp(past / 22, 0, 1), past > ROAD_JOIN_M ? y : -Infinity); // levelled from that road's height on
    };
    const heightBy = (p, i) => {
      const n = routeNearest(T, p.x, p.z), loose = level.loose[i], lies = !loose ? level.ys[i] + level.tilt[i] * acrossAt(p, i) : level.rise ? level.rise[i] : -Infinity, land = loose || r.c ? Math.max(onLand(p, i) + lift, lies) : lies, g = Math.max(land, up ? up[i] : -Infinity), past = pastRoad(T, p.x, p.z, n);
      // what it meets is the route itself: not the valley drawn on past its finish, nor -- beside it -- its road down a
      // tunnel's ramp between walls, which a street beside keeps the ground over; on the route's road, under it
      // -- nor a flyover's road over the street under it
      // -- nor where a wide street over the roof has a corner out past the tunnel's mouth: down to the road there, it hung before it
      const ramp = T.route.tunnels && (past >= 0 || roofed[i - 1] || roofed[i] || roofed[i + 1]) && cutGround(T, n.s) != null && overTunnel(T, n.s) == null;
      if (past > 22 || n.s > T.L || ramp || flyGround(T, n.s) != null || (up && up[i] > -Infinity && toJoin(i) > 30)) return g;
      // over a tunnel the street keeps the ground line; under the route's own road a hand's breadth below it, so the
      // two never flicker; off its edge rising to it over 22 m, and never under the land beside it -- nor past a roof
      // that lies lower than the slope it is built into
      const top = overTunnel(T, n.s);
      if (top != null) return past > ROAD_JOIN_M ? Math.max(top + .05, land) : top + .05;
      // the route's height across from it, between its samples: the nearest sample's, 4 m apart, stood up to 28 cm off
      // on Medeu's 14% at 13.2 km, and a road meeting it came up through its asphalt as a grey wedge (2026-12-21)
      const y = routeAcross(T, p.x, p.z, n).y;
      if (past < .3 || by(onRoute, i)) return y - .05;
      // where it opens into a square, down under that one's tarmac, and by it on its land, not up to the route beside it: its
      // mouth stood half a metre over the yard (Medeu, 2026-12-28)
      if (onSquare(T, p.x, p.z)) return ground(p.x, p.z);
      if (onSquare(T, p.x, p.z, SQUARE_OFF_M) || (flat && !up && !loose)) return g; // levelled from the route's height on (levelRoads)
      return Math.max(y + (g - y) * clamp(past / 22, 0, 1), past > ROAD_JOIN_M ? land : -Infinity);
    };
    // beside a tunnel's ramp a street runs up to its wall, never over its cutting: narrower where its edge would be
    // (Central loop's, by 0.6 m, hung 3 m over the road down the ramp)
    const half = p => {
      const n = routeNearest(T, p.x, p.z);
      if (!T.route.tunnels || cutGround(T, n.s) == null || overTunnel(T, n.s) != null) return r.w / 2;
      return clamp(pastRoad(T, p.x, p.z, n) - RAMP_WALL_GAP_M, ROAD_NARROWEST_HALF_M, r.w / 2);
    };
    // a quad of its band with a corner on the route's road lies under that road whole, its other corners too: laid by
    // its corners alone, one up the slope beside the road lifted the quad over the route's asphalt -- a grey wedge
    // across Medeu's road at 13.2 km (2026-12-21). Each point's corners, as band lays them
    const cornerOn = on => q.map((p, i) => {
      const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, w = half(p);
      return [-1, 1].some(k => on(p.x - (b.z - a.z) / L * w * k, p.z + (b.x - a.x) / L * w * k));
    });
    const onRoute = cornerOn((x, z) => { const n = routeNearest(T, x, z); return pastRoad(T, x, z, n) < 0 && flyGround(T, n.s) == null; });
    const onIt = cornerOn((x, z) => onto.some(l => { const n = l && nearestOn(l.q, x, z); return n && n.d < l.r.w / 2; }));
    const by = (on, i) => [i - 1, i, i + 1].some(j => on[j]);
    strips.push({ at: P.length / 3, n: q.length, w: r.w, c: r.c, a: r.a, ramp: !!up }); // where its band's points are, kept for the app (desktop/page/sideroads.js)
    band(P, I, q, half, height);
    // the banks of a levelled road, where its edge stands over the land
    if (flat && paint) for (const side of [0, 1]) {
      const at = q.map((_, i) => 3 * (strips[strips.length - 1].at + 2 * i + side)), none = q.map((_, i) => level.loose[i] || (up && up[i] > -Infinity) || by(onRoute, i));
      const high = at.map((e, i) => !none[i] && ground(P[e], P[e + 2]) <= P[e + 1] - SIDE_BANK_LEAST_M);
      let was = null;
      at.forEach((e, i) => {
        if (none[i] || ![i - 1, i, i + 1].some(j => high[j])) { was = null; return; } // a row past it either way too: its end is closed
        const o = e + (side ? -3 : 3), w = Math.hypot(P[e] - P[o], P[e + 2] - P[o + 2]) || 1, edge = { x: P[e], y: P[e + 1], z: P[e + 2] };
        const { verge, foot } = sideBank(edge, [(P[e] - P[o]) / w, (P[e + 2] - P[o + 2]) / w], ground, (x, z) => overHole(T, x, z), onRoad), v = BP.length / 3;
        for (const c of [edge, verge, foot]) { BP.push(c.x, c === edge ? c.y - .01 : c.y, c.z); paint(c.x, c.z, c.y, tone); BC.push(tone.r, tone.g, tone.b); }
        if (was != null) for (const c of [0, 1]) BI.push(was + c, v + c, was + c + 1, v + c, v + c + 1, was + c + 1);
        was = v;
      });
    }
    for (const i of [0, q.length - 1]) {
      const deck = up && atDeck(q[i]), v = 3 * (strips[strips.length - 1].at + 2 * i);
      if (deck) for (const j of [v, v + 3]) { const c = corner(deck, P[j], P[j + 2]); P[j] = c.x; P[j + 2] = c.z; }
    }
    // over land left out but a tunnel's -- an underpass's cutting, its shallow end too, a road's going on down its own --
    // a deck under it and a parapet each side, from a point before to one past: opened, the Old Town's and Granfondo's
    // streets crossed them as ribbons (review, 2026-12-21)
    const over = q.map(p => overHole(T, p.x, p.z, false));
    for (let i = 0; i < q.length; i++) {
      if (!over[i] || (i && over[i - 1])) continue;
      let j = i;
      while (j + 1 < q.length && over[j + 1]) j++;
      const run = q.slice(Math.max(0, i - 1), Math.min(q.length, j + 2)), k0 = Math.max(0, i - 1), ys = run.map((p, n) => height(p, k0 + n));
      for (const side of [-1, 1]) {
        wallOf(WP, WI, run.map((p, n) => {
          const a = run[Math.max(0, n - 1)], b = run[Math.min(run.length - 1, n + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
          return { x: p.x - (b.z - a.z) / L * (r.w / 2 + .15) * side, z: p.z + (b.x - a.x) / L * (r.w / 2 + .15) * side, y0: ys[n] - .6, y1: ys[n] + 1 };
        }), .3);
      }
      band(WP, WI, run, r.w / 2 + .15, (e, n) => ys[n] - .6);
      const left = [], right = []; // three of its rows on past either end: at a slant its corners lie further out than its middle
      for (let n = Math.max(0, i - 3); n <= Math.min(q.length - 1, j + 3); n++) {
        const v = 3 * (strips[strips.length - 1].at + 2 * n);
        left.push([P[v], P[v + 2]]); right.unshift([P[v + 3], P[v + 5]]);
      }
      crossings.push([...left, ...right]);
    }
    if (!up) return;
    // a ramp up to a bridge stands between retaining walls, from the ground to a parapet over the road
    for (const side of [-1, 1]) {
      let run = [];
      q.forEach((p, i) => {
        const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
        const e = { x: p.x - (b.z - a.z) / L * (r.w / 2 + .15) * side, z: p.z + (b.x - a.x) / L * (r.w / 2 + .15) * side };
        const deck = (i === 0 || i === q.length - 1) && atDeck(p);
        if (deck) Object.assign(e, corner(deck, e.x, e.z));
        const y = height(e, i), g = ground(e.x, e.z);
        // none on the route's lanes, which a link joining it runs onto: across Granfondo's big lap one's parapet came in 2 m
        if (y > g + .3 && pastRoad(T, e.x, e.z, routeNearest(T, e.x, e.z)) >= 0) run.push({ x: e.x, z: e.z, y0: g - ROOT_M, y1: y + .9 });
        else { if (run.length > 1) wallOf(WP, WI, run, .3); run = []; }
      });
      if (run.length > 1) wallOf(WP, WI, run, .3);
    }
  });
  meshOf(G, WP, WI, concreteOf(T, 0xb9b6ae), 'ramps');
  faceUp(BP, BI);
  const banks = meshOf(G, BP, BI, litFromAbove(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })), 'side banks'); // the app on medium and high has its own (desktop/page/sideroads.js)
  if (banks) banks.geometry.setAttribute('color', new THREE.Float32BufferAttribute(BC, 3));
  const mesh = meshOf(G, P, I, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), 'roads');
  if (mesh) { mesh.userData.strips = strips; mesh.geometry.setAttribute('color', new THREE.Float32BufferAttribute(roadColours(strips, 0x55575b), 3)); }
  return crossings;
  return mesh;
}
// The route's own road going on past where the route turns back on it -- a road marked "onward", on from where the turn
// begins: as wide as the route's road and marked as it is, with its shoulders and banks (addOnwardShoulders,
// addFills); level with the route over the turn (onwardProfile), then on the land as the route's road lies over it,
// the ground drawn ROAD_OVER_LAND_M under it (terrainH, onwardLand)
// it begins ONWARD_LEAD_M before the turn, a centimetre under the route's own road, which gives way to it from there
// (scripts/virtual_ride/turn_on_road.py): the route's road ends where its points do, up to 4 m apart, and left a gap
const ROAD_OVER_LAND_M = 1.2, ONWARD_BLEND_M = 60, ONWARD_LEAD_M = 6;
// A road going on that passes under the route further on (Granfondo's Al-Farabi into its tunnel under the frontage
// roads' crossing at its near turn): its points 4 m apart, and each one's floor -- down a cutting, as a road under the
// route goes, UNDER_DEPTH_M under the route where it crosses, coming up at UNDER_GRADE (Infinity where none)
// the route this far either way from where a road going on leaves it is its own turn; the route crosses it within
// ONWARD_ACROSS of square to it
const ONWARD_OWN_TURN_M = 80, ONWARD_ACROSS = .7;
// A road going on past a turn on the road begins on the route's own line and runs straight along it ONWARD_STRAIGHT_M,
// under the whole turn, then joins its OpenStreetMap way over ONWARD_JOIN_M: Kyrbaltabay's way at its start runs 2.8 m
// off the route's line, and the turn, laid on the route's road, stuck out of the road going on in pieces (the
// maintainer, 2026-12-04). A road ahead (roads_ahead.py), where the route turns off it, keeps its way, and so does one
// whose turn lies on it already (turnOnWay): Medeu's at its top, laid along the serpentine's bends.
// Its way: the route's own over the ONWARD_AIM_M it runs on along the road's middle toward the turn, from where the road
// going on begins -- the route's tangent there still bent from the corner it came round onto the road (Medeu's at the
// island's tip), and the turn stuck out of the straightened road by 1.5 m
const ONWARD_STRAIGHT_M = 40, ONWARD_JOIN_M = 60, ONWARD_AIM_M = 5;
function onLine(T, W, r, q) {
  if (r.ahead || q.length < 2 || turnOnWay(T, W, q)) return q;
  const s0 = routeNearest(T, q[0].x, q[0].z).s, a = sampleAt(T, s0, {}), fx = q[1].x - q[0].x, fz = q[1].z - q[0].z;
  const [b, c] = [sampleAt(T, s0 + ONWARD_AIM_M, {}), sampleAt(T, s0 - ONWARD_AIM_M, {})];
  const to = (b.x - a.x) * fx + (b.z - a.z) * fz >= (c.x - a.x) * fx + (c.z - a.z) * fz ? b : c; // the pass toward the turn
  const n = Math.hypot(to.x - a.x, to.z - a.z) || 1, ux = (to.x - a.x) / n, uz = (to.z - a.z) / n;
  let cum = 0;
  return q.map((p, i) => {
    if (i) cum += Math.hypot(p.x - q[i - 1].x, p.z - q[i - 1].z);
    const t = clamp((cum - ONWARD_STRAIGHT_M) / ONWARD_JOIN_M, 0, 1), k = 1 - t * t * (3 - 2 * t);
    // from the route's own middle: Medeu's began on the serpentine's curve 2 m off the turn's line, laid on its chord
    return k <= 0 ? p : { ...p, x: p.x + (a.x + ux * cum - p.x) * k, z: p.z + (a.z + uz * cum - p.z) * k };
  });
}
// Whether the route's turn lies on a road going on as its way runs, q from where it begins: each of the route's samples
// within ONWARD_OWN_TURN_M of there and ahead of it within half the road, but ONWARD_ON_WAY_M, of its middle. Straightened
// along the route, Medeu's serpentine left its way by up to 24 m round its bend, the turn laid along it (review,
// 2026-12-04)
const ONWARD_ON_WAY_M = .2;
function turnOnWay(T, W, q) {
  const s0 = routeNearest(T, q[0].x, q[0].z).s, reach = q.slice(0, Math.ceil(2 * ONWARD_OWN_TURN_M / 4));
  for (let i = 0; i < T.N; i++) {
    const along = Math.abs(T.D[i] - s0), apart = Math.min(along, T.L - along);
    if (apart > ONWARD_OWN_TURN_M) continue;
    let best = Infinity;
    for (let j = 0, cum = 0; j + 1 < reach.length; j++) {
      const a = reach[j], b = reach[j + 1], dx = b.x - a.x, dz = b.z - a.z, L = Math.hypot(dx, dz) || 1, f = ((T.X[i] - a.x) * dx + (T.Z[i] - a.z) * dz) / (L * L);
      if (f >= 0 && f <= 1 && cum + f * L > 0) best = Math.min(best, Math.hypot(T.X[i] - a.x - dx * f, T.Z[i] - a.z - dz * f));
      cum += L;
    }
    if (best < W && best > W / 2 - ONWARD_ON_WAY_M) return false; // off its middle by more than half the road
  }
  return true;
}
function onwardUnder(T, W, r) {
  const q = onLine(T, W, r, along(r.pts.map(p => spotOf(T, p)), 4)), cum = [0], crossings = [], s0 = routeNearest(T, q[0].x, q[0].z).s, o = {};
  for (let i = 1; i < q.length; i++) cum.push(cum[i - 1] + Math.hypot(q[i].x - q[i - 1].x, q[i].z - q[i - 1].z));
  // the route over it, not the turn it goes on past -- a turn on the road reaches 25 m past where its road leaves it
  // -- nor the road it goes on as past a finish (Medeu's on to Shymbulak, which the route's nearest point runs on along)
  const apart = s => { const d = Math.abs(s - s0); return Math.min(d, T.L - d); };
  const over = (p, i) => {
    if (routeGap(T, p.x, p.z) >= W / 2 + .5) return false;
    const n = routeNearest(T, p.x, p.z);
    if (n.s < 0 || n.s > T.L || apart(n.s) <= ONWARD_OWN_TURN_M) return false;
    const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
    sampleAt(T, n.s, o);
    return Math.abs(((b.x - a.x) * o.tx + (b.z - a.z) * o.tz) / L) < ONWARD_ACROSS;
  };
  let run = null;
  q.forEach((p, i) => {
    const under = over(p, i);
    if (under) { const d = routeGap(T, p.x, p.z); if (!run || d < run.d) run = { d, x: p.x, z: p.z }; }
    else if (run) { crossings.push({ ...run, y: routeNearest(T, run.x, run.z).y }); run = null; }
  });
  if (run) crossings.push({ ...run, y: routeNearest(T, run.x, run.z).y });
  const floor = q.map(p => Math.min(Infinity, ...crossings.map(c => c.y - UNDER_DEPTH_M + Math.max(0, Math.hypot(p.x - c.x, p.z - c.z) - r.w / 2 - W / 2 - 4) * UNDER_GRADE)));
  return { q, cum, floor };
}
// The route's height across from (x, z): on its line between its nearest sample and the one either side, and how far
// off (d) and where along it (s) that is
function routeAcross(T, x, z, n = routeNearest(T, x, z)) { // n: the route's nearest point, where already found
  const i = sampleOf(T, n.s), o = {};
  let best = null;
  for (const j of [i - 1, i]) {
    if (j < 0 || j + 1 >= T.N) continue;
    const dx = T.X[j + 1] - T.X[j], dz = T.Z[j + 1] - T.Z[j], f = clamp(((x - T.X[j]) * dx + (z - T.Z[j]) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    const d = Math.hypot(T.X[j] + dx * f - x, T.Z[j] + dz * f - z);
    if (!best || d < best.d) best = { d, s: T.D[j] + (T.D[j + 1] - T.D[j]) * f };
  }
  return best ? { ...best, y: sampleAt(T, best.s, o).y } : n;
}
// A road going on past a turn as drawn: its points, and its heights -- the route's own wherever the route lies on it,
// from where it begins to the turn's far end, the rider's road there; past it to the land over ONWARD_BLEND_M -- and
// down its cutting where it goes under the route (onwardUnder). Eased away from where it began, it climbed off the turn
// laid level, and the rider rode up to 24 cm under its asphalt round Medeu's turn at the bottom, 12 cm round the
// Cosmostation's (review, 2026-12-04). Never steeper than ONWARD_GRADE, up or down, where the land is: eased to it, the
// serpentine past Medeu's top climbed 29% and Dostyk going on past its bottom fell 18% (review, 2026-12-04) -- a
// mountain road's climb, a guess (no source gives the serpentine's); where the land rises faster, it is cut down to
// the road (onwardLand). `ground`: the land as the route alone shapes it (terrainH before T.onwardLines), which the
// land by the road then follows. The halves of one road run on level: a later one of `lines` beside an earlier takes
// its height, not its own land's -- the Eastern Bypass past Shirokaya Shchel's turn lay with a bank a metre and a half
// high down its median (the maintainer, 2026-12-26)
const ONWARD_GRADE = .12, HALVES_APART_M = 8;
// Where (x, z) stands by a line q: the piece nearest it (from its point j on), how far along that (f, nought to one) and how
// far off (d), of its pieces that run as `runs` says; null before the line's beginning and past its end
function nearestOn(q, x, z, runs = () => true) {
  let best = null;
  for (let j = 0; j + 1 < q.length; j++) {
    const a = q[j], dx = q[j + 1].x - a.x, dz = q[j + 1].z - a.z, at = ((x - a.x) * dx + (z - a.z) * dz) / (dx * dx + dz * dz || 1), f = clamp(at, 0, 1);
    const d = Math.hypot(a.x + dx * f - x, a.z + dz * f - z);
    if ((!best || d < best.d) && runs(dx, dz)) best = { d, j, f, off: (at < 0 && !j) || (at > 1 && j + 2 === q.length) };
  }
  return best && !best.off ? best : null;
}
function halfBeside(lines, w, q, i) {
  const p = q[i], a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
  const along = (dx, dz) => Math.abs((b.x - a.x) * dx + (b.z - a.z) * dz) > .9 * L * Math.hypot(dx, dz);
  let y = null, near = Infinity;
  for (const l of lines) {
    const n = nearestOn(l.q, p.x, p.z, along);
    if (n && n.d < (w + l.r.w) / 2 + HALVES_APART_M && n.d < near) { near = n.d; y = l.ys[n.j] + (l.ys[n.j + 1] - l.ys[n.j]) * n.f; }
  }
  return y;
}
function onwardProfile(T, W, r, ground, lines = []) {
  const { q, cum, floor } = onwardUnder(T, W, r), s0 = routeNearest(T, q[0].x, q[0].z).s;
  const apart = s => { const d = Math.abs(s - s0); return Math.min(d, T.L - d); };
  // an avenue by the slip road the route leaves it or comes onto it by: level as far as the two touch
  const near = s => Math.max(W / 2, r.ahead ? r.w / 2 + halfAt(T, s) : 0);
  const own = q.map(p => { const n = routeAcross(T, p.x, p.z); return n.d < near(n.s) && apart(n.s) <= ONWARD_OWN_TURN_M ? n.y : null; });
  const last = own.reduce((k, y, i) => (y != null ? i : k), 0);
  let from = own[0] ?? routeNearest(T, q[0].x, q[0].z).y, was = null;
  const ys = q.map((p, i) => {
    if (i <= last) { if (own[i] != null) from = own[i]; was = from; return Math.min(floor[i], from); }
    const k = clamp((cum[i] - cum[last]) / ONWARD_BLEND_M, 0, 1), step = ONWARD_GRADE * (cum[i] - cum[i - 1]);
    if (p.y != null) { was = from + (p.y - from) * k; return was; } // heights of its own: up to the foot of a flyover
    was = clamp(from + ((halfBeside(lines, r.w, q, i) ?? ground(p.x, p.z) + ROAD_OVER_LAND_M) - from) * k * k * (3 - 2 * k), was - step, was + step);
    return Math.min(floor[i], was);
  });
  // down its own cutting: its floor under the land. A road the route crosses has a floor at every point, rising away
  // from the crossing, and Granfondo's Al-Farabi lost its shoulders and the land's shape by it for 430 m (review,
  // 2026-12-04)
  const cut = q.map((p, i) => floor[i] < ground(p.x, p.z) - .3);
  return { q, cum, floor, ys, cut };
}
// Each road going on past a turn with its profile, worked out before the land (buildWorld), and the box round it the
// land by it takes its shape within
function onwardLines(T, W, roads, land) {
  const lines = [];
  for (const r of roads) {
    const l = { r, ...onwardProfile(T, W, r, land, lines) }, reach = r.w / 2 + ONWARD_LAND_FROM_M + ONWARD_LAND_OVER_M;
    l.box = [Math.min(...l.q.map(p => p.x)) - reach, Math.max(...l.q.map(p => p.x)) + reach, Math.min(...l.q.map(p => p.z)) - reach, Math.max(...l.q.map(p => p.z)) + reach];
    lines.push(l);
  }
  return lines;
}
// where a road going on past a turn crosses over a cutting -- a road's under it (underCuts), a river's channel --: on a deck
// between two parapets there (addRouteStructures), no shoulder nor bank beside it; by its points
function onwardDeck(T, l) {
  if (l.deck) return l.deck;
  const holes = holesOf(T, T.route.width).filter(h => h[2] === 'under' || h[2] === 'channel'), h = l.r.w / 2 + OVER_CUT_SIDE_M;
  return l.deck = l.q.map((p, i) => {
    const a = l.q[Math.max(0, i - 1)], b = l.q[Math.min(l.q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
    return !l.cut[i] && [-1, -.5, 0, .5, 1].some(k => inBox(holes, p.x - (b.z - a.z) / L * h * k, p.z + (b.x - a.x) / L * h * k));
  });
}
// The places along a road going on past a turn (one of T.onwardLines), every `step` metres from `from` on: s along it,
// off metres past its asphalt's edge on a side (1 right, -1 left), at its shoulder's height; rx, rz out from it. Its
// rails and its street lamps stand there (js/roadside.js addEdges, desktop/page/lamps.js)
function alongRoadOn(l, side, off, step, from = 0, to = Infinity) {
  const out = [], end = Math.min(to, l.cum[l.cum.length - 1]);
  for (let s = from, i = 0; s <= end; s += step) {
    while (i + 2 < l.q.length && l.cum[i + 1] < s) i++;
    const a = l.q[i], b = l.q[i + 1], L = l.cum[i + 1] - l.cum[i] || 1, f = (s - l.cum[i]) / L, rx = -(b.z - a.z) / L * side, rz = (b.x - a.x) / L * side, d = l.r.w / 2 + off;
    out.push({ x: a.x + (b.x - a.x) * f + rx * d, z: a.z + (b.z - a.z) * f + rz * d, y: l.ys[i] + (l.ys[i + 1] - l.ys[i]) * f, s, rx, rz });
  }
  return out;
}
// The land by a road going on past a turn lies under it as the land by the route's own road does, ROAD_OVER_LAND_M
// below its shoulders' edge and coming back to its own over ONWARD_LAND_OVER_M: the land shaped by the route alone ran
// over a road climbing on past a turn, where its height eases away from the route's -- Medeu's serpentine went into the
// hillside (the maintainer, 2026-12-04). Not down its own cutting, where the land keeps its line up to its walls
const ONWARD_LAND_FROM_M = 6, ONWARD_LAND_OVER_M = 40;
function onwardLand(T, x, z, h, n) {
  let best = null;
  for (const l of T.onwardLines) {
    if (x < l.box[0] || x > l.box[1] || z < l.box[2] || z > l.box[3]) continue;
    for (let i = 0; i < l.q.length; i++) { const d = Math.hypot(l.q[i].x - x, l.q[i].z - z); if (!best || d < best.d) best = { d, l, i }; }
  }
  if (!best || best.d >= n.d || best.l.cut[best.i]) return h;
  const t = clamp((best.d - best.l.r.w / 2 - ONWARD_LAND_FROM_M) / ONWARD_LAND_OVER_M, 0, 1), k = t * t * (3 - 2 * t);
  // by a route with a finely cut land as near under it as under the route's own road (BENCH_UNDER_M), while its cells are
  // small there: a metre lower, the two roads' banks met at none of the Industrial Zone's corners, the land bare between
  const fine = T.route.fine ? 1 - smooth((n.d - FINE_FULL_M) / (FINE_REACH_M - FINE_FULL_M)) : 0;
  const under = best.l.ys[best.i] - ROAD_OVER_LAND_M + (ROAD_OVER_LAND_M - BENCH_UNDER_M) * fine;
  return under + (h - under) * k;
}
// Its shoulders, as wide and as high as the route's road has them: the route's ended square at the turn and the road
// going on lay bare beside the land -- Medeu's start stood on a pedestal (the maintainer, 2026-12-04). None down its
// own cutting, over another road (onStreet), nor over the route's road where that is drawn (not given way at the turn);
// by another road going on, half the strip between the two at most -- Granfondo's carriageways of Al-Farabi, 3 m
// apart, each had its 5 m laid over the other's lane (review, 2026-12-04). The points it is laid by on each side, with
// its width at each, 0 where none is drawn, go to l.sides: its banks start there (addFills)
// How far (x, z) lies inside the route's road, below 0 outside it: across from its line between two samples, against
// that side's edge there, as wide as the road is between them -- by its nearest sample (onRoadOf) a point between two
// samples 4 m apart stood up to half a metre further off than it is (review, 2026-12-21)
function inRoad(T, x, z) {
  const i = sampleOf(T, routeNearest(T, x, z).s);
  let best = null;
  for (const j of [i - 1, i]) {
    if (j < 0 || j + 1 >= T.N) continue;
    const dx = T.X[j + 1] - T.X[j], dz = T.Z[j + 1] - T.Z[j], f = clamp(((x - T.X[j]) * dx + (z - T.Z[j]) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    const ox = x - T.X[j] - dx * f, oz = z - T.Z[j] - dz * f, d = Math.hypot(ox, oz);
    if (!best || d < best.d) best = { d, j, f, k: ox * -dz + oz * dx > 0 ? 1 : 0 }; // its right, as the route's rx is
  }
  if (!best) return -Infinity;
  const { d, j, f, k } = best;
  return edgeOn(T, k, j) + (edgeOn(T, k, j + 1) - edgeOn(T, k, j)) * f - d;
}
// One toward the road's other half going on beside it is their median: to its middle, of the colour the road says
// ("median", js/maps.js). kerb: the colour of the face at its inner edge, on a route whose pavements have one -- without
// it grass showed between Ryskulov's asphalt and its pavement past the Small Ring's turn (review, 2026-12-26). ownSides:
// whether the route's own shoulder on each side is drawn from a sample to the next
function addOnwardShoulders(G, T, lines, wide, lift, mat, onStreet, onOnward, kerb, ownSides) {
  const verges = { P: [], I: [] }, medians = new Map(), kerbs = { P: [], I: [] }; let P, I;
  const face = (a, b) => { // under the edge from one of its points to the next
    const n = kerbs.P.length / 3;
    for (const j of [a, b]) { const [x, y, z] = P.slice(j * 3, j * 3 + 3); kerbs.P.push(x, y, z, x, y - lift - .05, z); }
    kerbs.I.push(n, n + 1, n + 2, n + 1, n + 3, n + 2);
  };
  // on the route's road as wide as it is there (inRoad): by the route's whole width, the shoulder of Al-Farabi going
  // on stopped 2 m short of Granfondo's narrower frontage road, a strip of bank between it and the route's own. Ten
  // centimetres in at least: round a tight turn the road's edge runs straight between its samples, short of the edge
  // between them, and at the Cosmostation's top the land showed between the two. Or on its other half's, which its own
  // road going on takes over a few metres before its end
  const overRoute = (x, z) => (inRoad(T, x, z) > .1 && !onOnward(sampleOf(T, routeNearest(T, x, z).s))) || onOther(T, x, z, -.1);
  lines.forEach(l => {
    const others = roadsNear(T, T.onwardLines.filter(m => m !== l).map(m => ({ w: m.r.w, q: m.q })));
    l.sides = [[], []]; const deck = onwardDeck(T, l);
    const h = l.r.w / 2;
    // its shoulder across from (px, pz) out along (rx, rz): half the room to another road going on at most, and off
    // the route's road from edge to edge, not by its middle alone -- where the route leaves a road going on for
    // another (Granfondo's frontage road off Al-Farabi), its middle lay off the route and its inner edge 1.2 m on the
    // rider's lane, a pavement standing on the road (the maintainer, 2026-12-21). Cut back to where it leaves the
    // road, 5 cm at a time from either end, rather than left out whole -- by quarter metres it stopped short of the
    // road's edge at the Cosmostation's top, the land showing between
    const section = (px, pz, rx, rz, most = wide) => {
      let room = Infinity; // by ten centimetres: by half metres it lay on the asphalt of a half a hand's breadth away (2026-12-28)
      for (let d = 0; d <= 2 * most && room === Infinity; d += .1) if (others(px + rx * (h + d), pz + rz * (h + d), 0)) room = d;
      const w = Math.min(most, room / 2), at = d => overRoute(px + rx * (h + d), pz + rz * (h + d));
      let from = 0, to = w;
      while (from < to && at(from + .02)) from += .05;
      while (to > from && at(to - .02)) to -= .05;
      // another road's mouth, here or within half a step along: by its middle at its points alone, 4 m apart, it lay
      // over half a side street of the Central loop's (review, 2026-12-26)
      const mouth = d => [0, w / 2].some(e => onStreet(px + rx * (h + e) + rz * d, pz + rz * (h + e) - rx * d, 0));
      return { from, to, room, gone: to - from < SHOULDER_LEAST_M, other: mouth(0), near: mouth(-2) || mouth(2) };
    };
    // from as wide as the route's own is where it turns off (its "sides"), easing as they do: begun at its whole width, a
    // pavement stood out of Medeu's as a square step with a black end (review, 2026-12-26)
    const n0 = routeNearest(T, l.q[0].x, l.q[0].z), at0 = sampleOf(T, n0.s), along0 = {}; sampleAt(T, T.D[at0], along0);
    const ahead = (l.q[1].x - l.q[0].x) * along0.tx + (l.q[1].z - l.q[0].z) * along0.tz > 0;
    [-1, 1].forEach((side, k) => {
      let prev = null;
      const own = T.route.sides && n0.d < h ? shouldersOf(T)[ahead ? k : 1 - k][at0] : null; // not a dual road's other half's
      const wideAt = (i, most) => own == null ? most : own + (most - own) * Math.min(1, l.cum[i] / SHOULDER_EASE_M);
      const across = (i, most) => {
        const p = l.q[i], a = l.q[Math.max(0, i - 1)], b = l.q[Math.min(l.q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
        return section(p.x, p.z, -(b.z - a.z) / L * side, (b.x - a.x) / L * side, most);
      };
      const halves = l.r.median && across(l.q.length >> 1, HALVES_APART_M / 2).room < Infinity, most = halves ? HALVES_APART_M / 2 : wide;
      if (halves && !medians.has(l.r.median)) medians.set(l.r.median, { P: [], I: [] });
      ({ P, I } = halves ? medians.get(l.r.median) : verges);
      const put = (px, pz, rx, rz, c, y) => {
        const v = P.length / 3;
        P.push(px + rx * (h + c.from), y, pz + rz * (h + c.from), px + rx * (h + c.to), y, pz + rz * (h + c.to));
        return v;
      };
      const join = (u, v) => { I.push(...(side > 0 ? [u, u + 1, v, u + 1, v + 1, v] : [u + 1, u, v + 1, u, v, v + 1])); face(u, v); };
      // the points it is laid by, and every half metre where the route's road comes off it between two of them or another
      // road's mouth begins: that road bends there, and by the points alone up to half a metre of land lay bare between
      // the two (Ryskulov's slip road)
      const by = [], keys = ['x', 'z', 'rx', 'rz', 'low'];
      l.q.forEach((p, i) => {
        const a = l.q[Math.max(0, i - 1)], b = l.q[Math.min(l.q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, was = by[by.length - 1];
        const st = { i, x: p.x, z: p.z, rx: -(b.z - a.z) / L * side, rz: (b.x - a.x) / L * side, low: l.ys[i], cut: !!l.cut[i], deck: deck[i] };
        const wideHere = wideAt(i, most); st.c = section(st.x, st.z, st.rx, st.rz, wideHere); st.partly = !st.c.gone && (st.c.from > 0 || st.c.to < Math.min(wideHere, st.c.room / 2));
        if (was && (st.partly || was.partly || st.c.near || was.c.near || ['gone', 'other'].some(key => st.c[key] !== was.c[key]))) for (let f = 1; f < 8; f++) {
          const m = { cut: was.cut || st.cut, deck: was.deck || st.deck }; keys.forEach(key => { m[key] = was[key] + (st[key] - was[key]) * f / 8; });
          by.push({ ...m, c: section(m.x, m.z, m.rx, m.rz, wideAt(i - 1, most) + (wideHere - wideAt(i - 1, most)) * f / 8) });
        }
        by.push(st);
      });
      by.forEach(p => {
        const { rx, rz, c, cut } = p, skip = c.gone || cut || c.other || p.deck, y = p.low + lift + .01; // a centimetre over the route's own where the two meet
        const v = put(p.x, p.z, rx, rz, c, y);
        // where it comes off the route's road between this point and the one before, or goes onto it: ended along the
        // road's edge, each of its edges where it leaves the road, found by halves -- the points 4 m apart, the median's
        // nose between the roads going on ahead from Granfondo's far U-turn began short of the road, a hole to the land
        const j = at0 + (ahead ? -1 : 1), begins = !prev && !skip && own > 0 && j > 0 && j + 1 < T.N;
        if (begins) { // on from the end of the route's own -- from nothing where none is drawn there --, along the route's
          // asphalt up to straight across from where its own begins, wider or aside: narrowed to a point there, it left
          // a notch and a strip of bank by the road, and by the route's edge where that turns off, it lay on the road
          // going on (Granfondo's far U-turn; review, 2026-12-26)
          const own1 = ownSides[ahead ? k : 1 - k](ahead ? j - 1 : j) ? own : 0, r = ahead ? side : -side, u = P.length / 3, o = {}; sampleAt(T, T.D[j], o);
          for (const d of [0, own1]) { const e = (edgeOn(T, r > 0 ? 1 : 0, j) + d) * r; P.push(o.x + o.rx * e, o.y + lift + .01, o.z + o.rz * e); }
          let lo = 0, hi = h + c.from;
          for (let t = 0; t < 8; t++) { const m = (lo + hi) / 2; if (inRoad(T, p.x + rx * m, p.z + rz * m) > 0) lo = m; else hi = m; }
          P.push(p.x + rx * lo, y, p.z + rz * lo, ...P.slice(v * 3 + 3, v * 3 + 6));
          join(u, u + 2);
        } else if (prev && prev.skip !== skip && !cut && !prev.cut && (skip ? c.gone && !c.other : prev.c.gone && !prev.c.other)) {
          const d = skip ? prev : p, g = skip ? p : prev;
          // each end at the height of the road going on there, between its two points: laid level, it stood off it by
          // as much as the road climbs over 4 m (review, 2026-12-21)
          const [yd, yg] = skip ? [prev.y, y] : [y, prev.y];
          const end = off => {
            const fx = d.x + d.rx * off, fz = d.z + d.rz * off, tx = g.x + d.rx * off - fx, tz = g.z + d.rz * off - fz;
            let lo = 1;
            if (overRoute(fx + tx, fz + tz)) {
              let hi = 1; lo = 0;
              for (let t = 0; t < 6; t++) { const m = (lo + hi) / 2; if (overRoute(fx + tx * m, fz + tz * m)) hi = m; else lo = m; }
            }
            return [fx + tx * lo, yd + (yg - yd) * lo, fz + tz * lo];
          };
          const u = P.length / 3;
          P.push(...end(h + d.c.from), ...end(h + d.c.to));
          if (skip) join(prev.v, u); else join(u, v);
        } else if (prev ? prev.skip !== skip && !cut && !prev.cut && !p.deck && !prev.deck : !skip) { // by a deck, up to its parapet's end
          // at another road's mouth, and where the road going on begins past one, it narrows to the asphalt's edge, along
          // its bank's top there (addFills): ended square, it stood as a slab in the air over the hole between (audit, 2026-12-24)
          const g = skip ? p : prev || { x: p.x - rz * side * 4, z: p.z + rx * side * 4 }, d = skip || !prev ? p : prev;
          const x = g.x + d.rx * h, z = g.z + d.rz * h;
          if (!overRoute(x, z)) {
            const u = P.length / 3, w = skip ? prev.v : v;
            P.push(x, (skip || !prev ? p : prev).low + .05, z);
            I.push(...((side > 0) === skip ? [w, w + 1, u] : [w + 1, w, u])); face(w, u);
          }
        }
        if (prev && !skip && !prev.skip) join(prev.v, v);
        l.sides[k].push({ x: p.x, z: p.z, rx, rz, low: p.low, wide: skip ? 0 : c.to, mouth: c.other, none: cut || p.deck });
        prev = { ...p, v, skip, y };
      });
    });
  });
  meshOf(G, verges.P, verges.I, mat, 'onward shoulders');
  medians.forEach((m, c) => meshOf(G, m.P, m.I, new THREE.MeshLambertMaterial({ color: c }), 'onward shoulders'));
  if (kerb) meshOf(G, kerbs.P, kerbs.I, kerb, 'kerbs');
}
const SHOULDER_LEAST_M = .25;
// the route's sample nearest a place of those its road is drawn by there: on the way back over it, none is
function drawnSampleAt(T, { x, z }) {
  let best = 0, d = Infinity;
  for (let i = 0; i < T.N; i++) { const e = T.again[i] ? Infinity : Math.hypot(T.X[i] - x, T.Z[i] - z); if (e < d) { d = e; best = i; } }
  return best;
}
function addOnwardRoads(G, T, W, roads, ground, roadMat) {
  const P = [], U = [], I = [], WP = [], WI = [];
  roads.forEach(r => {
    const { q, cum, floor, ys } = (T.onwardLines || []).find(l => l.r === r) || onwardProfile(T, W, r, ground);
    // its cutting's walls, from its floor to a parapet over the land -- under the route's road, to that road's deck
    for (const k of [-1, 1]) {
      let wall = [];
      const flush = () => { if (wall.length > 1) wallOf(WP, WI, wall, .35); wall = []; };
      q.forEach((p, i) => {
        if (floor[i] > ground(p.x, p.z) - .3) { flush(); return; }
        const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
        const x = p.x - (b.z - a.z) / L * (r.w / 2 + .3) * k, z = p.z + (b.x - a.x) / L * (r.w / 2 + .3) * k;
        // beside the route's pavement, a parapet over it: at the land's own 0.9 m it stood under the pavement's edge,
        // and a rider looked under the pavement into the cutting (the maintainer, 2026-12-21: Granfondo past its U-turn)
        const gap = routeGap(T, x, z), near = routeNearest(T, x, z);
        const top = gap < W / 2 + .5 ? near.y - .4 : Math.max(ground(x, z) + .9, gap < W / 2 + 6 ? near.y + 1.05 : -Infinity);
        wall.push({ x, z, y0: ys[i] - .2, y1: top });
      });
      flush();
    }
    // its dashes on from the route's: its road painted by the metres of the route it goes on from
    const base = P.length / 3, s0 = T.D[drawnSampleAt(T, q[0])], at = sampleAt(T, s0, {}), way = (q[1].x - q[0].x) * at.tx + (q[1].z - q[0].z) * at.tz < 0 ? -1 : 1;
    q.forEach((p, i) => {
      const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, rx = -(b.z - a.z) / L, rz = (b.x - a.x) / L;
      P.push(p.x - rx * r.w / 2, ys[i] + .05, p.z - rz * r.w / 2, p.x + rx * r.w / 2, ys[i] + .05, p.z + rz * r.w / 2);
      U.push(0, (s0 + way * cum[i]) / 9, 1, (s0 + way * cum[i]) / 9); // the route's road's markings, 9 m a repeat (js/world.js ribbon)
      if (i) { const v = base + i * 2; I.push(v - 2, v - 1, v, v - 1, v + 1, v); }
    });
  });
  if (!I.length) return;
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
  g.setIndex(I); g.computeVertexNormals();
  const m = new THREE.Mesh(g, roadMat); m.name = 'onward'; G.add(m);
  meshOf(G, WP, WI, new THREE.MeshLambertMaterial({ color: 0xc2beb4, side: THREE.DoubleSide }), 'onward cuttings');
}
// A road round the route, or one under it, that runs along a road going on past a turn, as drawn: drawn by it, its
// OpenStreetMap way as grey pieces over and under it is left out -- Dostyk's own along the avenue going on past
// Medeu's start, and Kyrbaltabay's street along its road straightened under its start's turn, 1-2.3 m out beside it
// (review, 2026-12-04)
function alongOnward(T, roads) {
  const lines = roads.map(r => ({ w: r.w, q: onwardUnder(T, T.route.width, r).q }));
  return r => {
    if (!lines.length) return false;
    const q = along(r.pts.map(p => xzOf(T, p)), 5);
    return q.filter(p => lines.some(l => l.q.some(a => Math.hypot(a.x - p.x, a.z - p.z) < l.w / 2 + 1))).length > q.length / 2;
  };
}
// Which of the route's points lie on a road going on past its turn: where the route's own line leaves the road's middle
// for the rider's lane round the turn, the road is that one, not the route's (1 a point on it, else 0). Where the route
// turns off it onto a narrower road, only up to the last point where that road lies whole on it (2 there and on to its
// edge: the route's road drawn under it, addRoad): begun where its middle was off it, at an angle, the two left a strip
// of shoulder and grass between them, across the rider's way (Shirokaya Shchel off Dostyk, 2026-12-26)
const ON_ONWARD = 1, UNDER_ONWARD = 2, WHOLE_ON_IT_M = .3; // whole on it but for so much
function onwardCover(T, roads, W) {
  const out = new Uint8Array(T.N);
  roads.forEach(r => {
    const { q, cum, floor } = onwardUnder(T, W, r), off = new Float32Array(T.N).fill(NaN);
    for (let i = 0; i < T.N; i++) {
      const n = nearestOn(q, T.X[i], T.Z[i]); if (!n) continue;
      off[i] = n.d;
      // short of ONWARD_LEAD_M, the route's own road; and where it goes under the route, the route's road over it
      if (n.d < r.w / 2 && cum[n.j] + (cum[n.j + 1] - cum[n.j]) * n.f >= ONWARD_LEAD_M && floor[n.j] === Infinity && floor[n.j + 1] === Infinity) out[i] = ON_ONWARD;
    }
    for (const way of [-1, 1]) for (let i = 0; i < T.N; i++) {
      if (out[i] !== ON_ONWARD || !(off[i + way] >= r.w / 2)) continue;
      let j = i; while (out[j] === ON_ONWARD && off[j] + Math.max(edgeOn(T, 0, j), edgeOn(T, 1, j)) > r.w / 2 + WHOLE_ON_IT_M) j -= way;
      const to = out[j] === ON_ONWARD ? j : j + way; // never whole on it, from where it begins on: an exit's lane beside the lanes going on
      for (let k = i; k !== to - way; k -= way) out[k] = UNDER_ONWARD;
    }
  });
  return out;
}
// How much higher the road going on lies than the route's own heights where its riders ride on it, metres by sample:
// they stand on it as drawn (riderPos), 8 cm down in Dostyk's asphalt else on the way off it to Shirokaya Shchel; and
// the route's road comes out from under it at its height, back to its own over the MOUTH_EASE samples after
const MOUTH_EASE = 4;
function onwardHeight(T, x, z) {
  let near = Infinity, y = null;
  for (const l of T.onwardLines) {
    const n = nearestOn(l.q, x, z);
    if (n && n.d < near) { near = n.d; y = l.ys[n.j] + (l.ys[n.j + 1] - l.ys[n.j]) * n.f; }
  }
  return y;
}
function ontoOnward(T, cover) {
  const up = new Float32Array(T.N);
  for (let i = 0; i < T.N; i++) if (cover[i]) up[i] = (onwardHeight(T, T.X[i], T.Z[i]) ?? T.Y[i]) - .01 - T.Y[i]; // its asphalt a centimetre lower on it
  for (const way of [-1, 1]) for (let i = 0; i < T.N; i++) {
    if (cover[i] !== UNDER_ONWARD) continue;
    for (let k = 1; k < MOUTH_EASE && cover[i + way * k] === 0; k++) up[i + way * k] = up[i] * (1 - k / MOUTH_EASE);
  }
  return up;
}
// where the route's road lies under the one it turns off (UNDER_ONWARD), how much over its own height at sample i its edge
// `off` m to the right does: a centimetre under that road's asphalt there -- level across, one edge came up through it
function underOnward(T, i, off) {
  const o = sampleAt(T, T.D[i], {}), y = onwardHeight(T, o.x + o.rx * off, o.z + o.rz * off);
  return (y ?? o.y + T.onto[i]) + .04 - o.y - T.onto[i];
}
// The roads that climb onto a bridge over the route. OpenStreetMap draws a bridge apart from the roads that lead to
// it, so the road touching an end of a road bridge's deck goes down from the deck at RAMP_GRADE to the ground, and on
// into the next road where the ramp runs on past a junction. Per road, the ramp's height at each of its points (as
// `along` lays them, 5 m apart), or null for a road on the ground.
const RAMP_GRADE = .06, TOUCH_M = 2.5;
function rampsOf(T, roads, decks, ground) {
  const levels = roads.map(r => T.levels && T.levels.get(r)), lines = roads.map((r, k) => (levels[k] ? levels[k].q : roadLine(T, r))), out = roads.map(() => null);
  const under = (k, i) => (levels[k] && !roads[k].c && !levels[k].yard ? levels[k].ys[i] : ground(lines[k][i].x, lines[k][i].z));
  // the highest ramp yet that set off from each road's end: a lower one from the same end has nothing to add, and a
  // road between two bridges takes the ramp of each, from its own end
  const best = new Map(), queue = decks.filter(d => !d.b.foot).flatMap(d => [d.q[0], d.q[d.q.length - 1]].map(p => ({ x: p.x, z: p.z, y: p.y })));
  while (queue.length) {
    const end = queue.shift();
    lines.forEach((q, k) => [0, q.length - 1].forEach(e => {
      const key = k + ':' + e;
      if (Math.hypot(q[e].x - end.x, q[e].z - end.z) > TOUCH_M || end.y <= (best.get(key) ?? -Infinity) + .01) return;
      best.set(key, end.y);
      const step = e ? -1 : 1, far = e ? 0 : q.length - 1;
      let s = 0, y = end.y;
      for (let i = e; ; i += step) {
        if (i !== e) s += Math.hypot(q[i].x - q[i - step].x, q[i].z - q[i - step].z);
        y = end.y - RAMP_GRADE * s;
        if (y <= under(k, i)) return;
        const h = out[k] || (out[k] = new Float32Array(q.length).fill(-Infinity));
        h[i] = Math.max(h[i], y);
        if (i === far) break;
      }
      best.set(k + ':' + far, Math.max(best.get(k + ':' + far) ?? -Infinity, y)); // not back down the same road
      queue.push({ x: q[far].x, z: q[far].z, y }); // the ramp runs on past the junction
    }));
  }
  return out;
}

// --- what crosses over the route: a footbridge or a road's bridge, its deck clear of the route's road
// Each bridge's deck: its line, 2 m apart, and its height -- clear of the highest of the road under it, across its
// whole width (a wide one crossing a road that climbs spans a stretch of it); none for one not over the road. One whose
// points have heights of their own lies by them: a street's flyover the route turns round under
function overDecks(T, W, list) {
  return list.flatMap(b => {
    const q = along(b.pts.map(p => spotOf(T, p)), 2), h = b.w / 2;
    let top = -Infinity;
    q.forEach((p, i) => {
      const a = q[Math.max(0, i - 1)], c = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(c.x - a.x, c.z - a.z) || 1;
      for (const k of [-1, 0, 1]) { const n = routeNearest(T, p.x - (c.z - a.z) / L * h * k, p.z + (c.x - a.x) / L * h * k); if (n.d < W / 2 + 1.5) top = Math.max(top, n.y); }
    });
    if (!Number.isFinite(top)) return [];
    const deck = top + (b.kind ? FOOTBRIDGE.clear + FOOTBRIDGES[b.kind].deep : b.foot ? 5.4 : 6);
    return [{ b, q: q.map(p => ({ ...p, y: p.y ?? deck })), deck }];
  });
}
// what is built of concrete by a route: "concrete", its colour, or the thing's own
const concreteOf = (T, c) => new THREE.MeshLambertMaterial({ color: T.route.concrete || c, side: THREE.DoubleSide });
const PIER_EVERY = 15; // of a deck's points, 2 m apart
// a row of piers across under a flyover's deck, FLY_ACROSS_M apart: none on a road, the route's among them, or down a cutting
function rowUnder(T, sides, i, p, th, ground, onRoad) {
  const [l, r] = sides.map(rail => rail[i]), n = Math.max(1, Math.floor(Math.hypot(r.x - l.x, r.z - l.z) / FLY_ACROSS_M)), out = [];
  for (let j = 0; j < n; j++) {
    const f = (j + .5) / n, x = l.x + (r.x - l.x) * f, z = l.z + (r.z - l.z) * f, y = ground(x, z) - ROOT_M;
    if (pastRoad(T, x, z, routeNearest(T, x, z)) > 1.5 && !onRoad(x, z, 1) && !overHole(T, x, z)) out.push({ x, z, y, h: p.y - th - y, w: 1.2 });
  }
  return out;
}
function addOverpasses(G, T, W, decks, ground, onRoad) {
  const RP = [], RI = [], light = { P: [], I: [], piers: [], mat: new THREE.MeshLambertMaterial({ color: 0xb9b6ae, side: THREE.DoubleSide }) };
  const own = T.route.concrete ? { P: [], I: [], piers: [], mat: concreteOf(T) } : light; // a road's bridges; footbridges stay light
  const rails = { P: [], I: [], piers: [], mat: new THREE.MeshLambertMaterial({ color: FLY_RAIL.color }) }; // a flyover's, over its low kerb
  const coloured = new Map(), ofIts = c => coloured.get(c) || coloured.set(c, { P: [], I: [], piers: [], mat: new THREE.MeshLambertMaterial({ color: c, side: THREE.DoubleSide }) }).get(c); // a bridge's of a colour of its own
  decks.forEach(({ b, q }) => {
    const h = b.w / 2, th = b.foot ? .6 : 1.2, { P, I, piers } = b.c ? ofIts(b.c) : b.foot ? light : own, rises = b.pts[0].length > 2, railed = rises || b.rail;
    // a flyover coming up from the land: a bank between its sides till it is FLY_BANK_M over that, a wall across where its deck begins
    const bank = q.map(p => rises && p.y - ground(p.x, p.z) < FLY_BANK_M), foot = p => Math.min(ground(p.x, p.z), p.y) - .3;
    const side = k => q.map((p, i) => {
      const a = q[Math.max(0, i - 1)], c = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(c.x - a.x, c.z - a.z) || 1, e = { x: p.x - (c.z - a.z) / L * h * k, z: p.z + (c.x - a.x) / L * h * k };
      return { ...e, y0: bank[i] ? foot({ ...e, y: p.y }) : p.y - th, y1: p.y + (railed ? FLY_RAIL.kerb : 1.1) };
    });
    // the deck -- a road's in the asphalt of the roads that climb onto it -- its underside and its two parapets
    if (b.foot) band(P, I, q, h, (p, i) => q[i].y); else band(RP, RI, q, h, (p, i) => q[i].y);
    band(P, I, q, h, (p, i) => q[i].y - th);
    const sides = [-1, 1].map(side);
    sides.forEach(rail => wallOf(P, I, rail, .2));
    if (railed) sides.forEach(rail => {
      FLY_RAIL.bars.forEach(up => wallOf(rails.P, rails.I, rail.map((e, i) => ({ x: e.x, z: e.z, y0: q[i].y + up - .04, y1: q[i].y + up + .04 })), .06));
      rail.forEach((e, i) => rails.piers.push({ x: e.x, z: e.z, y: q[i].y + FLY_RAIL.kerb, h: Math.max(...FLY_RAIL.bars) - FLY_RAIL.kerb, w: .09 }));
    });
    // at the bank's own last point: a point on, by Granfondo's big ring, one looked through between its side and the wall (2027-01-02)
    q.forEach((_, i) => { if (i && bank[i] !== bank[i - 1]) { const j = bank[i] ? i : i - 1, p = q[j]; wallOf(P, I, sides.map(rail => ({ ...rail[j], y0: foot(p), y1: p.y - .1 })), .35); } });
    // piers beside the road and at the ends, where a bridge stands on the ground, and all along a deck between, on no road
    // under it: decks of the Small Ring's interchanges hung over 100-335 m of land (review, 2026-12-26)
    let mid = false; // one pier on a median, not two 2 m apart
    q.forEach((p, i) => {
      if (rises) return i % (FLY_SPAN_M / 2) || bank[i] ? undefined : piers.push(...rowUnder(T, sides, i, p, th, ground, onRoad));
      const n = routeNearest(T, p.x, p.z), end = i === 0 || i === q.length - 1, past = pastRoad(T, p.x, p.z, n), was = mid; mid = inMedian(T, p.x, p.z, n);
      if (b.span) return; // from bank to bank, on its abutments alone
      if ((end && !onOther(T, p.x, p.z)) || (past > 1.2 && past < 3.2 && i % 2 === 0) || (mid && !was) || (i % PIER_EVERY === 7 && past > 8 && !onRoad(p.x, p.z, 1))) piers.push({ x: p.x, z: p.z, y: ground(p.x, p.z) - ROOT_M, h: p.y - th - ground(p.x, p.z) + ROOT_M, w: end && b.foot ? 3 : 1 });
    });
  });
  const kinds = [...new Set([light, own, rails, ...coloured.values()])], bg = new THREE.BoxGeometry(1, 1, 1), M = new THREE.Matrix4(); bg.translate(0, .5, 0);
  kinds.forEach(({ P, I, mat }) => meshOf(G, P, I, mat, 'overpasses'));
  meshOf(G, RP, RI, new THREE.MeshLambertMaterial({ color: 0x55575b, side: THREE.DoubleSide }), 'overpass-roads');
  kinds.filter(b => b.piers.length).forEach(b => {
    const { piers, mat } = b, im = new THREE.InstancedMesh(bg, mat, piers.length);
    piers.forEach((p, i) => im.setMatrixAt(i, M.makeScale(p.w, p.h, p.w).setPosition(p.x, p.y, p.z)));
    im.name = b === rails ? 'rail posts' : 'piers'; G.add(im);
  });
}

// --- the route's own bridges and tunnels: parapets along a bridge's edges; a tunnel's walls up its ramps to the
// ground line and its roof, the crossing street's deck
// The cuttings opened in the land, as lines of points, each marked where it is down a metre or more, and their width:
// a road's going on down its own past the route's turn (T.onwardLines), a road's under the route (underCuts), a river's
// channel down to under the route's bridge (T.channels)
function cuttingLines(T) {
  return [...(T.onwardLines || []).map(l => ({ q: l.q, cut: l.cut, w: l.r.w })),
    ...(T.underCuts || []).map(c => ({ q: c.deep, cut: c.deep.map((p, i) => c.floor(p) < c.land[i] - 1), w: c.u.w })),
    ...(T.channels || []).map(c => ({ q: c.pts, cut: c.pts.map(() => true), w: 2 * c.half }))];
}
// a route's own bridge as its sides are drawn, [from, to] metres along it: on past either end, but not beside the walls of
// a tunnel's ramp that begins there
const BRIDGE_SIDES_M = 6;
const bridgeSides = T => (T.route.bridges || []).map(([i0, i1]) => tunnelZones(T).reduce(([a, b], z) => [z.s1 <= T.ptS[i0] + 1 ? Math.max(a, z.s1) : a, z.s0 >= T.ptS[i1] - 1 ? Math.min(b, z.s0) : b],
  [T.ptS[i0] - BRIDGE_SIDES_M, T.ptS[i1] + BRIDGE_SIDES_M]));
// Where the route crosses over a cutting off its own bridges -- Granfondo's U-turn over Al-Farabi going on into its
// tunnel, a road under the route where OpenStreetMap marks no bridge on its way, a river's channel wider than its
// bridge --: [from, to] metres along it, wherever its road lies in a box the land leaves out (holesOf) but a tunnel's.
// Drawn with no sides, a rider looked under its edge and its pavement down into the cutting (the maintainer,
// 2026-12-21); taken from a cutting's middle line, 6 m either way, a wide or a slanting one was left open under up to
// 6 m of the road, the Esentai's channel under 4 m by its bridge (review, 2026-12-21). A pavement beside a cutting is
// cutBeside's
const OVER_CUT_SIDE_M = .5, OVER_CUT_STEP_M = 1;
function overCuts(T) {
  if (T.overCuts) return T.overCuts;
  const W = T.route.width, o = {}, at = [];
  // every pass of the route by a box -- a road ridden there and back passes it twice, its nearest point one of them --,
  // found by the route's own grid of points (routeGap): the whole route walked for each box cost a world 16% more
  routeGap(T, 0, 0);
  holesOf(T, W).forEach(([a, b]) => {
    const R = Math.hypot(b.x, b.y) + W + 2, near = new Set();
    for (let cx = Math.floor((a.x - R) / ROUTE_CELL); cx <= Math.floor((a.x + R) / ROUTE_CELL); cx++) {
      for (let cz = Math.floor((a.y - R) / ROUTE_CELL); cz <= Math.floor((a.y + R) / ROUTE_CELL); cz++) {
        for (const i of T.grid.get(cellKey(cx, cz)) || []) for (let s = Math.floor(T.D[i]) - 2; s <= T.D[i] + 2; s++) if (s >= 0 && s <= T.L) near.add(s);
      }
    }
    for (const s of near) {
      if (cutGround(T, s, 2) != null) continue; // a tunnel and its ramps: walls of their own
      sampleAt(T, s, o);
      const i = sampleOf(T, s), l = edgeOn(T, 0, i), r = edgeOn(T, 1, i), offs = [-l, r]; // and its very edges
      for (let off = -l - OVER_CUT_SIDE_M; off <= r + OVER_CUT_SIDE_M; off += OVER_CUT_STEP_M) offs.push(off);
      if (offs.some(off => {
        const dx = o.x + o.rx * off - a.x, dz = o.z + o.rz * off - a.y;
        return Math.abs(dx * a.z + dz * a.w) < b.x && Math.abs(dz * a.z - dx * a.w) < b.y;
      })) at.push(s);
    }
  });
  at.sort((a, b) => a - b);
  const spans = [];
  at.forEach(s => { const last = spans[spans.length - 1]; if (last && s - last[1] < 10) last[1] = s; else spans.push([s, s]); });
  // its sides' ends 2 m past the walls; the route's own bridges cut out of it, a piece either side
  T.overCuts = spans.flatMap(([a, b]) => bridgeSides(T).reduce((parts, [c, d]) => parts.flatMap(([x, y]) => y <= c || x >= d ? [[x, y]]
    : [[x, Math.min(y, c)], [Math.max(x, d), y]]), [[a - 2, b + 2]])).filter(([a, b]) => b - a > .5);
  return T.overCuts;
}
const overCut = (T, s) => overCuts(T).some(([a, b]) => s >= a && s <= b);
function addRouteStructures(G, T, W, ground, onRoad) {
  const P = [], I = [], o = {}, columns = [];
  // every 2 m from s0, and s1 itself: a bridge over a cutting cut short at the route's own stopped up to 2 m before it,
  // a slit in both its parapets and its deck (review, 2026-12-21)
  const steps = (s0, s1) => { const out = []; for (let s = s0; s < s1 - .5; s += 2) out.push(s); out.push(s1); return out; };
  const edge = (s0, s1, off, y0, y1) => {
    const pts = [];
    for (const s of steps(s0, s1)) { sampleAt(T, s, o); const a = off(s); pts.push({ x: o.x + o.rx * a, z: o.z + o.rz * a, y0: y0(s, o), y1: y1(s, o) }); }
    wallOf(P, I, pts, .35);
  };
  // the middle between its two sides at s, and half the way from one to the other
  const middle = (s, at = (k, s) => wallAt(T, k, s)) => { const l = at(0, s), r = at(1, s); sampleAt(T, s, o); return { x: o.x + o.rx * (r - l) / 2, z: o.z + o.rz * (r - l) / 2, y: o.y, s, h: (l + r) / 2 }; };
  bridgeSides(T).forEach(([s0, s1]) => {
    // the path along all of it is carried too: its side past that, not between the two
    const carried = (k, s) => Math.max(wallAt(T, k, s), halfAt(T, s) + pathOut(T, k ? 1 : -1, s0, s1));
    for (const k of [-1, 1]) {
      const off = s => k * (carried(k > 0 ? 1 : 0, s) + .3);
      // past the bridge a side ends before the mouth of a road that comes in there: a kerb of concrete ran across one by
      // the Cosmostation's bridge at 24.14 km (review, 2026-12-27)
      const mouth = s => { sampleAt(T, s, o); const x = o.x + o.rx * off(s), z = o.z + o.rz * off(s); return onRoad(x, z, .2) && ground(x, z) > o.y - 1; };
      const end = (from, way) => { let s = from, on = false; for (let d = 0; d < (s1 - s0) / 2 && (on || d <= BRIDGE_SIDES_M); d += .5) if ((on = mouth(from + way * d))) s = from + way * (d + .5); return s; };
      edge(end(s0, 1), end(s1, -1), off, (s, p) => p.y - .6, (s, p) => p.y + (T.route.parapet ?? 1.05));
    }
    // its deck's underside, the river or the road under it in sight from below (its land cut away under it, carveRivers)
    const deck = steps(s0, s1).map(s => middle(s, carried));
    band(P, I, deck, p => p.h + .3, (e, i) => deck[i].y - .6);
    if (flyGround(T, (s0 + s1) / 2) != null) columns.push(...flyColumns(T, s0, s1, middle, ground));
  });
  // over a road going on down its cutting: a bridge's sides and deck, by its own edges (a narrower stretch's)
  // -- none on the way back over a bridge of the route's own, whose sides stand from the way out: drawn twice some
  // centimetres apart, they showed a dark line along their top
  const places = spans => spans.flatMap(([a, b]) => steps(a, b).map(s => { sampleAt(T, s, o); return { s, x: o.x, z: o.z }; }));
  const stand = places(bridgeSides(T)), before = places(overCuts(T)); // nor over a box crossed on the way out already
  const again = s => { sampleAt(T, s, o); const here = p => Math.hypot(p.x - o.x, p.z - o.z) < 2; return stand.some(p => Math.abs(p.s - s) > 50 && here(p)) || before.some(p => s - p.s > 50 && here(p)); };
  const piped = roadsNear(T, T.trenches); // over a pipe's box a kerb for the road's rail, as on the route's own bridges
  overCuts(T).filter(([s0, s1]) => !again((s0 + s1) / 2)).forEach(([s0, s1]) => {
    sampleAt(T, (s0 + s1) / 2, o); const up = piped(o.x, o.z, 2) ? T.route.parapet ?? 1.05 : 1.05;
    for (const k of [0, 1]) {
      const pts = [];
      for (const s of steps(s0, s1)) { sampleAt(T, s, o); const off = (k ? 1 : -1) * (wholeEdge(T, k, sampleOf(T, s)) + .3); pts.push({ x: o.x + o.rx * off, z: o.z + o.rz * off, y0: o.y - .6, y1: o.y + up }); }
      wallOf(P, I, pts, .35);
    }
    const deck = [];
    for (const s of steps(s0, s1)) { sampleAt(T, s, o); deck.push({ x: o.x, z: o.z, y: o.y, h: Math.max(edgeOn(T, 0, sampleOf(T, s)), edgeOn(T, 1, sampleOf(T, s))) + .3 }); }
    band(P, I, deck, p => p.h, (e, i) => deck[i].y - .6);
  });
  (T.onwardLines || []).forEach(l => {
    const on = onwardDeck(T, l);
    on.forEach((v, i0) => {
      if (!v || on[i0 - 1]) return;
      let i1 = i0; while (on[i1 + 1]) i1++;
      const from = l.cum[Math.max(0, i0 - 1)], to = l.cum[Math.min(on.length - 1, i1 + 1)]; // a point past it either way, on the land
      const line = off => side => alongRoadOn(l, side, off, 2, from, to), deck = line(-l.r.w / 2)(1);
      [-1, 1].map(line(.3)).forEach(side => wallOf(P, I, side.map(p => ({ ...p, y0: p.y - .6, y1: p.y + 1.05 })), .35));
      if (deck.length > 1) band(P, I, deck, () => l.r.w / 2 + .3, (e, i) => deck[i].y - .6);
    });
  });
  tunnelZones(T).forEach(z => {
    const wall = (k, s0, s1) => edge(s0, s1, s => k * (wallAt(T, k > 0 ? 1 : 0, s) + CUT_WALL_M), (s, p) => p.y - .3, s => cutGround(T, s) + 1);
    wall(1, z.s0, z.s1);
    // between a road's two halves in one cutting no wall: a low block over the higher of the two, and piers under its roofs
    const dual = otherOf(T), at = steps(z.s0, z.s1).map(s => ({ s, m: cutMedian(T, z, s) }));
    for (let a = 0, b; a < at.length; a = b + 1) { for (b = a; (dual || !at[b].m) && b + 1 < at.length && (dual || !at[b + 1].m); b++); if (b > a) wall(-1, at[a].s, at[b].s); }
    const between = (s, m, y0, y1) => { sampleAt(T, s, o); const a = edgeOn(T, 0, sampleOf(T, s)) + m.half; return { x: o.x - o.rx * a, z: o.z - o.rz * a, y0: y0(o.y), y1: y1(o.y) }; };
    if (!dual) at.slice(1).forEach(({ s, m }, i) => {
      const p = at[i]; if (!m || !m.first || !p.m || m.half < .15) return;
      wallOf(P, I, [p, { s, m }].map(q => between(q.s, q.m, y => Math.min(y, q.m.y) - .3, y => Math.max(y, q.m.y) + CUT_BLOCK_M)), m.half + p.m.half - .1);
    });
    z.roofs.forEach(([p0, p1]) => {
      for (let s = p0 + .5; s < p1 - 1; s += PIER_M * 3) {
        const pier = steps(s, Math.min(s + PIER_M, p1)).map(v => ({ v, m: cutMedian(T, z, v) }));
        if (pier.every(q => q.m && (dual || q.m.first))) wallOf(P, I, pier.map(q => between(q.v, q.m, y => y - .3, () => cutGround(T, q.v) - .1)), .5);
      }
    });
    // the roof over the tunnel, a metre thick, its face to the road under it
    z.roofs.forEach(([p0, p1]) => {
      const roof = [], out = (k, s) => wallAt(T, k, s) + (k || dual ? 0 : Math.max(0, (cutMedian(T, z, s)?.half || 0) - .6)); // over the median up to its middle
      for (let s = p0; s <= p1 + 1e-6; s += 2) roof.push(middle(s, out));
      band(P, I, roof, p => p.h + .7, p => cutGround(T, routeNearest(T, p.x, p.z).s) - 1);
      band(P, I, roof, p => p.h + .7, p => cutGround(T, routeNearest(T, p.x, p.z).s) - .05);
      // at each portal the roof's face over the road and the crossing street's parapet on it: a rider riding under it
      // sees a bridge, not two sheets with the street beyond showing between them
      for (const s of [p0, p1]) {
        sampleAt(T, s, o);
        const c = cutGround(T, s);
        wallOf(P, I, [-1, 1].map(k => { const h = out(k > 0 ? 1 : 0, s) + .7; return { x: o.x + o.rx * h * k, z: o.z + o.rz * h * k, y0: c - 1, y1: c + 1.05 }; }), .35);
      }
    });
  });
  otherFlyovers(T, P, I, ground, columns);
  const conc = concreteOf(T, 0xc2beb4);
  meshOf(G, P, I, conc, 'structures');
  if (!columns.length) return;
  const round = new THREE.CylinderGeometry(.5, .5, 1, 8, 1, true); round.translate(0, .5, 0);
  const im = new THREE.InstancedMesh(round, conc, columns.length), M = new THREE.Matrix4();
  columns.forEach((c, i) => im.setMatrixAt(i, M.makeScale(c.w, c.h, c.w).setPosition(c.x, c.y, c.z)));
  im.name = 'columns'; im.computeBoundingSphere(); G.add(im);
}
// The other half's own flyovers ("other"'s up): a bank between walls as far as it is under FLY_BANK_M high, over that a deck
// on columns, a wall across under either end of it
const FLY_BANK_M = 4;
// a street's flyover the route turns under: metres up from its deck to the kerb its rail stands on, and to the rail's bars
const FLY_RAIL = { kerb: .35, bars: [.62, .86, 1.1], color: 0x969c9f };
function otherFlyovers(T, P, I, ground, columns) {
  const O = otherOf(T), o = {}; if (!O) return;
  const up = i => O.up[i] > 0, high = i => O.up[i] > FLY_BANK_M;
  const at = (i, off) => { sampleAt(T, T.D[i], o); const a = -edgeOn(T, 0, i) - off; return { x: o.x + o.rx * a, z: o.z + o.rz * a, y: o.y + O.up[i], s: T.D[i] }; };
  const near = i => O.gap[i] - .2, far = i => otherOut(T, i) + O.by[i] + .2, foot = p => Math.min(ground(p.x, p.z), p.y) - .3;
  const middle = i => ({ ...at(i, (near(i) + far(i)) / 2), h: (far(i) - near(i)) / 2 });
  const runs = on => { const out = []; for (let i = 0; i < T.N; i++) if (on(i)) { if (i && on(i - 1)) out[out.length - 1].push(i); else out.push([i]); } return out.filter(r => r.length > 1); };
  runs(up).forEach(run => [near, far].forEach(side => wallOf(P, I, run.map(i => { const p = at(i, side(i)); return { ...p, y0: high(i) ? p.y - FLY_DECK_M : foot(p), y1: p.y + (T.route.parapet ?? 1.05) }; }), .35)));
  runs(high).forEach(run => {
    const deck = run.map(middle), ends = [run[0], run[run.length - 1]];
    band(P, I, deck, p => p.h, (e, k) => deck[k].y - FLY_DECK_M);
    ends.forEach(i => wallOf(P, I, [near, far].map(side => { const p = at(i, side(i)); return { ...p, y0: foot(p), y1: p.y }; }), .35));
    columns.push(...flyColumns(T, ...ends.map(i => T.D[i]), s => middle(sampleOf(T, s)), ground));
  });
}
// A flyover's columns: round ones, a row across under its deck every FLY_SPAN_M where it stands clear of the land
const FLY_SPAN_M = 24, FLY_COLUMN_M = 1.4, FLY_ACROSS_M = 7, FLY_CLEAR_M = 1.5, FLY_DECK_M = .6;
function flyColumns(T, s0, s1, middle, ground) {
  const out = [], n = Math.max(1, Math.round((s1 - s0) / FLY_SPAN_M));
  for (let k = 1; k < n; k++) {
    const m = middle(s0 + (s1 - s0) * k / n), o = sampleAt(T, m.s, {}), row = Math.max(1, Math.floor(m.h * 2 / FLY_ACROSS_M));
    for (let j = 0; j < row; j++) {
      const off = (j - (row - 1) / 2) * FLY_ACROSS_M, x = m.x + o.rx * off, z = m.z + o.rz * off, y = ground(x, z) - ROOT_M, h = m.y - FLY_DECK_M - y;
      if (h > FLY_CLEAR_M && !overHole(T, x, z)) out.push({ x, z, y, h, w: FLY_COLUMN_M }); // none down a street's cutting
    }
  }
  return out;
}

// --- roads that go under the route: down a cutting between retaining walls to clear its road
const UNDER_DEPTH_M = 6.5, UNDER_GRADE = .06, UNDER_RUN_M = 110, UNDER_SIDE_M = .6, UNDER_ON = 3, UNDER_MEETS_M = 2; // UNDER_ON: points of its line, 3 m apart
// each road going under the route (but one down a road going on's own cutting): its line on UNDER_RUN_M past either
// end the way it leaves it -- on its first and last stretches, not from end to end: a curved one's cutting went off
// across the land where no road goes --, where a 6% ramp comes up from under the route's road; the part of it below the
// land (deep) and its floor there. One with depths of its own ("pts" with a third number) lies so far under the land along
// its line and no further: a street sunk under a roundabout, the route on its flyover 8 m over both. One whose line comes
// to no road of the route's, UNDER_MEETS_M from it, but goes under one going on past a turn (Al-Farabi under Dostyk by
// Medeu's start) goes down to clear that
function underCuts(T, W, route, ground) {
  const byOnward = alongOnward(T, (route.roads || []).filter(r => r.onward)), out = [];
  const on = (p, q) => { const L = Math.hypot(p.x - q.x, p.z - q.z) || 1; return { x: p.x + (p.x - q.x) / L * UNDER_RUN_M, z: p.z + (p.z - q.z) / L * UNDER_RUN_M }; };
  (route.under || []).filter(u => !byOnward(u)).forEach(u => {
    const own = u.pts[0].length > 2, q0 = u.pts.map(p => spotOf(T, p)), n = q0.length;
    const q = along(own ? q0 : [on(q0[0], q0[1]), ...q0, on(q0[n - 1], q0[n - 2])], 3);
    let cross = null;
    q.forEach(p => { const n = routeNearest(T, p.x, p.z); if (!cross || n.d < cross.d) cross = { d: n.d, y: n.y, x: p.x, z: p.z }; });
    if (cross && cross.d > UNDER_MEETS_M) T.onwardLines.forEach(l => q.forEach(p => {
      const n = nearestOn(l.q, p.x, p.z); if (n && n.d < cross.d) cross = { d: n.d, y: l.ys[n.j] + (l.ys[n.j + 1] - l.ys[n.j]) * n.f, x: p.x, z: p.z, wide: l.r.w / 2 };
    }));
    if (!cross || cross.d > W) return;
    const wide = cross.wide || Math.max(W / 2, wallAt(T, 0, routeNearest(T, cross.x, cross.z).s));
    const by = p => q.reduce((a, b) => Math.hypot(b.x - p.x, b.z - p.z) < Math.hypot(a.x - p.x, a.z - p.z) ? b : a); // its line's point nearest p
    const floor = own ? p => ground(p.x, p.z) - by(p).y : p => Math.min(ground(p.x, p.z) + .02, cross.y - UNDER_DEPTH_M + Math.max(0, Math.hypot(p.x - cross.x, p.z - cross.z) - u.w / 2 - wide - 4) * UNDER_GRADE);
    const deep = q.filter(p => floor(p) < ground(p.x, p.z) - .3);
    if (deep.length < 2) return;
    const xs = deep.map(p => p.x), zs = deep.map(p => p.z), half = u.w / 2 + .3;
    // its asphalt goes on past either end of the cutting, up on the ground from its last point, to where the street going on
    // begins: that one is left out round the cutting's end (outOfCuttings), and up to 7 m of grass lay between the two
    // -- as far out as the cutting is half wide
    const i0 = q.indexOf(deep[0]), i1 = q.indexOf(deep[deep.length - 1]), up = p => ({ x: p.x, z: p.z, up: true }), more = Math.max(UNDER_ON, Math.ceil(half / 3) + 1);
    const road = [...q.slice(Math.max(0, i0 - more), i0 + 1).map(up), ...deep.slice(1, -1), ...q.slice(i1, i1 + 1 + more).map(up)];
    // the land over it, along its middle; and as high as it comes at either wall: along a slope the land stood 0.4 m over
    // the box that leaves it out, a lid over the cutting's upper side (Al-Farabi's slip road under Shirokaya Shchel's start)
    const land = deep.map(p => ground(p.x, p.z)), top = land.map((y, i) => {
      const p = deep[i], a = deep[Math.max(0, i - 1)], b = deep[Math.min(deep.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
      return Math.max(y, ...[-half, half].map(off => ground(p.x - (b.z - a.z) / L * off, p.z + (b.x - a.x) / L * off)));
    });
    out.push({ u, own, deep, road, floor, half, land, top, x0: Math.min(...xs) - half, x1: Math.max(...xs) + half, z0: Math.min(...zs) - half, z1: Math.max(...zs) + half });
  });
  return out;
}
// whether (x, z) lies in an underpass's cutting (underCuts), within m metres of its walls
function inCutting(T, x, z, m = 0) {
  return (T.underCuts || []).some(c => {
    if (x < c.x0 - m || x > c.x1 + m || z < c.z0 - m || z > c.z1 + m) return false;
    for (let i = 0; i + 1 < c.deep.length; i++) {
      const a = c.deep[i], b = c.deep[i + 1], dx = b.x - a.x, dz = b.z - a.z, f = clamp(((x - a.x) * dx + (z - a.z) * dz) / (dx * dx + dz * dz || 1), 0, 1);
      if (Math.hypot(x - a.x - dx * f, z - a.z - dz * f) < c.half + m) return true;
    }
    return false;
  });
}
// A road round the route lying along an underpass's cutting -- the street going on from under the route, its own
// OpenStreetMap way beside the cutting's -- is left out there, its pieces either side kept: on the land it hid the
// cutting and rose onto the route as a road meeting it (Zharokov under Al-Farabi, the maintainer, 2026-12-21)
const CUT_ALONG_COS = Math.cos(35 * Math.PI / 180);
function outOfCuttings(T, cuts) {
  const boxes = cuts.map(c => {
    const xs = c.deep.map(p => p.x), zs = c.deep.map(p => p.z);
    return { c, x0: Math.min(...xs) - c.half, x1: Math.max(...xs) + c.half, z0: Math.min(...zs) - c.half, z1: Math.max(...zs) + c.half };
  });
  const inside = (p, hx, hz) => boxes.some(({ c, x0, x1, z0, z1 }) => {
    if (p.x < x0 || p.x > x1 || p.z < z0 || p.z > z1) return false;
    for (let i = 0; i + 1 < c.deep.length; i++) {
      const a = c.deep[i], b = c.deep[i + 1], dx = b.x - a.x, dz = b.z - a.z, L2 = dx * dx + dz * dz || 1;
      const f = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.z - a.z) * dz) / L2));
      if (Math.hypot(p.x - a.x - dx * f, p.z - a.z - dz * f) < c.half && Math.abs(hx * dx + hz * dz) / Math.sqrt(L2) > CUT_ALONG_COS) return true;
    }
    return false;
  });
  // and its ends out of any cutting, on the land at its edge: three streets begun inside one hung over its floor
  // (review, 2026-12-21)
  const ends = r => {
    let q = r.pts.map(p => xzOf(T, p));
    const inside = p => inCutting(T, p.x, p.z);
    if (!inside(q[0]) && !inside(q[q.length - 1])) return [r];
    q = along(q, 3);
    let a = 0, b = q.length - 1;
    while (a < b && inside(q[a])) a++;
    while (b > a && inside(q[b])) b--;
    if (b - a < 1) return [];
    return [{ ...r, pts: q.slice(a, b + 1).map(p => { const ll = unproj(p.x, p.z, T.origin); return [ll.lat, ll.lon]; }) }];
  };
  return r => (cut(r)).flatMap(x => x.onward || !x.pts || x.pts.length < 2 ? [x] : ends(x));
  function cut(r) {
    if (!boxes.length || r.onward || !r.pts || r.pts.length < 2) return [r];
    const q = along(r.pts.map(p => xzOf(T, p)), 3), out = [];
    let run = [], cut = false;
    q.forEach((p, i) => {
      const a = q[Math.max(0, i - 1)], b = q[Math.min(q.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
      if (inside(p, (b.x - a.x) / L, (b.z - a.z) / L)) { cut = true; if (run.length) out.push(run); run = []; } else run.push(p);
    });
    if (!cut) return [r];
    if (run.length) out.push(run);
    return out.filter(k => k.length >= 2 && Math.hypot(k[k.length - 1].x - k[0].x, k[k.length - 1].z - k[0].z) >= 8)
      .map(k => ({ ...r, pts: k.map(p => { const ll = unproj(p.x, p.z, T.origin); return [ll.lat, ll.lon]; }) }));
  }
}
const UNDER_BY_M = 3, UNDER_LOW_M = 1.6; // how near the route's road a cutting's wall goes by its asphalt, and the land how far under it
const WALL_STEPS = 12, DECK_EDGE_M = .15, UNDER_DECK_M = .3; // WALL_STEPS: between two points of a wall, 25 cm each
// a cutting's wall in pieces, each ending where it goes in under the route's road (its points' `low`): sloping down from
// one point to the next, 3 m on, its top lay across the road's parapet, a white plank on the asphalt (Granfondo's big lap)
function wallsBy(T, pts) {
  const runs = [[]], last = () => runs[runs.length - 1];
  pts.forEach((p, i) => {
    const a = pts[i - 1];
    if (a && a.low !== p.low) {
      const at = f => ({ x: a.x + (p.x - a.x) * f, z: a.z + (p.z - a.z) * f, y0: a.y0 + (p.y0 - a.y0) * f });
      let lo = 0, hi = 1;
      for (let k = 0; k < 6; k++) { const f = (lo + hi) / 2, q = at(f); if (pastRoad(T, q.x, q.z, routeNearest(T, q.x, q.z)) < UNDER_SIDE_M === a.low) lo = f; else hi = f; }
      last().push({ ...at(lo), y1: a.y1 });
      runs.push([{ ...at(lo), y1: p.y1 }]);
    }
    last().push(p);
  });
  return runs;
}
function addUnderpasses(G, T, cuts, ground, crossings) {
  const P = [], I = [], W2 = [], WI = [], onward = T.onwardLines || [], onOnward = roadsNear(T, onward.map(l => ({ w: l.r.w, q: l.q })));
  cuts.forEach(({ u, deep, road, floor, x0, x1, z0, z1 }) => {
    // where a street lies across a wall on its deck (crossings: addRoads) the wall's top is under its asphalt, from one
    // parapet to the other: it stood 0.9 m high across the roundabout's bridges over Zhansugurov (review, 2026-12-26),
    // and across Al-Farabi going on ahead of the Central loop (review, 2026-12-28)
    const over = crossings.filter(ring => ring.some(([x, z]) => x > x0 && x < x1 && z > z0 && z < z1));
    const underStreets = pts => {
      if (!over.length && !onward.length) return pts;
      const fine = pts.flatMap((a, i) => (pts[i + 1] ? Array.from({ length: WALL_STEPS }, (_, j) => {
        const at = k => a[k] + (pts[i + 1][k] - a[k]) * j / WALL_STEPS;
        return { x: at('x'), z: at('z'), y0: at('y0'), y1: at('y1') };
      }) : [a])), low = fine.map(p => over.some(ring => insideRing(ring, p.x, p.z) || ringGap(ring, p.x, p.z) < DECK_EDGE_M) || onOnward(p.x, p.z, DECK_EDGE_M));
      return fine.map((p, i) => (low[i] ? { ...p, y1: Math.min(p.y1, ground(p.x, p.z) - UNDER_DECK_M) } : p))
        .filter((p, i) => i % WALL_STEPS === 0 || low[i] !== low[i - 1] || low[i] !== low[i + 1]);
    };
    // its asphalt on under the walls' feet: from over it the land's far side showed as a pale line along each
    band(P, I, road, u.w / 2 + .3, (e, i) => (road[i].up ? ground(e.x, e.z) + .04 : floor(e)));
    for (const k of [-1, 1]) {
      const pts = deep.map((p, i) => {
        const c0 = deep[Math.max(0, i - 1)], c1 = deep[Math.min(deep.length - 1, i + 1)], LL = Math.hypot(c1.x - c0.x, c1.z - c0.z) || 1;
        const x = p.x - (c1.z - c0.z) / LL * (u.w / 2 + .3) * k, z = p.z + (c1.x - c0.x) / LL * (u.w / 2 + .3) * k;
        // running along right by the route's road its top is over the asphalt, not over the land up to UNDER_LOW_M under it:
        // a cutting lay open beside the Central loop at km 5.1 (review, 2026-12-27) -- not by a flyover's, far over the land.
        // And under the route's road below it: on a land cut fine by the road the ground there is right under the asphalt,
        // and on a slope the asphalt lies some centimetres under its nearest sample
        const n = routeNearest(T, x, z), past = pastRoad(T, x, z, n), i0 = sampleOf(T, n.s), land = ground(x, z);
        const by = past >= UNDER_SIDE_M && past < UNDER_BY_M && n.y - land < UNDER_LOW_M && Math.abs(T.TX[i0] * (c1.x - c0.x) + T.TZ[i0] * (c1.z - c0.z)) > .8 * LL;
        const y = (by ? Math.max(land, n.y) : land) + .9, low = T.route.fine != null && past < UNDER_SIDE_M;
        return { x, z, y0: floor(p) - .2, y1: low ? Math.min(y, n.y - .25) : y, low };
      });
      wallsBy(T, pts).forEach(run => wallOf(W2, WI, underStreets(run), .35));
    }
  });
  meshOf(G, P, I, new THREE.MeshLambertMaterial({ color: 0x55575b, side: THREE.DoubleSide }), 'underpasses');
  meshOf(G, W2, WI, concreteOf(T, 0xc2beb4), 'cuttings');
}

// --- a river's channel down to under the route's bridge: its walls from under its water to over its land, the land
// inside left out (holesOf), its water down it (addWater); a bridge's deck over it (addRouteStructures)
const CHANNEL_STEP_M = 6; // between a channel's points
function addChannels(G, T, ground) {
  const P = [], I = [], channels = T.channels || [];
  // where another river's channel runs into it its wall is open: it stood across the water of Granfondo's fork
  const inAnother = (c, p) => channels.some(o => o !== c && o.pts.some((q, i) => i && segDist(p.x, p.z, o.pts[i - 1].x, o.pts[i - 1].z, q.x, q.z) < o.half));
  channels.forEach(c => {
    const line = along(c.pts, WATER_STEP_M);
    for (const k of [-1, 1]) {
      const pts = line.map((p, i) => {
        const a = line[Math.max(0, i - 1)], b = line[Math.min(line.length - 1, i + 1)], L = Math.hypot(b.x - a.x, b.z - a.z) || 1;
        const x = p.x - (b.z - a.z) / L * (c.half + .3) * k, z = p.z + (b.x - a.x) / L * (c.half + .3) * k;
        // under the route's road its top stays below the asphalt: on a climb the land kept for it lies half a metre down,
        // and right under the asphalt where the land is cut fine by the road: there the wall ends lower than that land
        const g = ground(x, z), n = routeNearest(T, x, z), past = pastRoad(T, x, z, n), least = T.route.fine && past < 0 ? -Infinity : g + .05;
        return { x, z, y0: p.y - .5, y1: past < CHANNEL_STEP_M ? clamp(n.y - .4, least, g + .6) : g + .6 };
      });
      let run = [];
      for (const p of [...pts, null]) if (p && !inAnother(c, p)) run.push(p); else { if (run.length > 1) wallOf(P, I, run, .35); run = []; }
    }
    // its floor, in sight beside water narrower than it: down with the land where that falls away by its ends, as the water
    // goes -- kept level there, it lay over half the Shubaroy (review, 2027-01-01) --, and .6 m on past them: the land is
    // left out for half a metre more (holesOf)
    if (c.brook) {
      const on = (p, q) => { const k = .6 / (Math.hypot(p.x - q.x, p.z - q.z) || 1); return { x: p.x + (p.x - q.x) * k, z: p.z + (p.z - q.z) * k, y: p.y }; };
      const bed = [on(line[0], line[1]), ...line, on(line[line.length - 1], line[line.length - 2])], floor = (p, i) => Math.min(bed[i].y, ground(p.x, p.z)) - .05;
      band(P, I, bed, c.half + .3, floor, floor);
    }
  });
  meshOf(G, P, I, new THREE.MeshLambertMaterial({ color: 0xc2beb4, side: THREE.DoubleSide }), 'channels');
}

// --- lines seen from the road: power lines on towers or poles, their wires sagging; railways on their ballast
const LINE_REACH = 1500; // as far as the scenery's ground: further out they would hang over the plain
const LINE_CLEAR_M = 6, HOUSE_CLEAR_M = 4, POLE_OFF_M = 1, TOWER_OFF_M = 3; // HOUSE_CLEAR_M: over its walls, a pitched roof's ridge and a flat one's tank below it
// whether a line's pole at (x, z), d from the route, is off its asphalt as it is drawn there: a village's street is narrower than its route
const poleStands = (T, x, z, d = routeGap(T, x, z)) => d > halfAt(T, routeNearest(T, x, z).s) + POLE_OFF_M;
function addLines(G, T, lines, ground, houses) {
  const towers = [], poles = [], wires = [], P = [], I = [], rails = [];
  lines.forEach(l => {
    const q = l.pts.map(p => xzOf(T, p));
    if (!q.some(p => routeGap(T, p.x, p.z) < LINE_REACH)) return;
    if (l.k === 'rail') {
      const pts = along(q, 6).filter(p => routeGap(T, p.x, p.z) < LINE_REACH);
      band(P, I, pts, 1.8, p => ground(p.x, p.z) + .12);
      for (const k of [-.75, .75]) for (let i = 0; i + 1 < pts.length; i++) {
        const a = pts[i], b = pts[i + 1], L = Math.hypot(b.x - a.x, b.z - a.z) || 1, nx = -(b.z - a.z) / L * k, nz = (b.x - a.x) / L * k;
        rails.push(a.x + nx, ground(a.x, a.z) + .3, a.z + nz, b.x + nx, ground(b.x, b.z) + .3, b.z + nz);
      }
      return;
    }
    const power = l.k === 'power', h = power ? 19 : 9, arm = power ? [[-4.4, 0], [4.4, 0], [0, 8]] : [[-.6, 0], [.6, 0]]; // each wire so far out of the middle and over the longest arm
    const stands = q.filter(p => { const d = routeGap(T, p.x, p.z); return d < LINE_REACH && (power ? d > T.route.width / 2 + TOWER_OFF_M : poleStands(T, p.x, p.z, d)); }).map(p => ({ x: p.x, z: p.z, y: ground(p.x, p.z) }));
    stands.forEach((p, i) => {
      const nb = stands[Math.min(stands.length - 1, i + 1)], pb = stands[Math.max(0, i - 1)];
      const way = stands.length > 1 ? { tx: nb.x - pb.x, tz: nb.z - pb.z } : sampleAt(T, routeNearest(T, p.x, p.z).s, {}); // one whose line nobody knows stands along the road
      p.rot = Math.atan2(way.tx, way.tz);
      p.c = l.c; (power ? towers : poles).push(p);
    });
    // a span over the route's road keeps its wires LINE_CLEAR_M over it: the stands either side rise as it asks --
    // a gorge's line from the valley's floor up across a road on its side hung 4.7 m over it --, and a village's its own
    // HOUSE_CLEAR_M over the houses under them: ten of Cyprus's spans went in at one wall and out at the other (#812 review)
    const sagOf = span => Math.min(power ? 6 : 1.5, span * span / 30000);
    const wireY = (a, b, f, sag) => a.y + (a.lift || 0) + h - 1 + (b.y + (b.lift || 0) - a.y - (a.lift || 0)) * f - sag * 4 * f * (1 - f);
    for (let i = 0; i + 1 < stands.length; i++) {
      const a = stands[i], b = stands[i + 1], span = Math.hypot(b.x - a.x, b.z - a.z);
      if (span > 600) continue;
      let need = 0;
      for (let k = 0; k <= 32; k++) {
        const f = k / 32, x = a.x + (b.x - a.x) * f, z = a.z + (b.z - a.z) * f, n = routeNearest(T, x, z);
        if (n.d < T.route.width / 2 + 1) need = Math.max(need, LINE_CLEAR_M - (wireY(a, b, f, sagOf(span)) - n.y));
        if (!power && houses) houses.at(x, z, 1).forEach(h => { need = Math.max(need, ground(h.cx, h.cz) + h.h + HOUSE_CLEAR_M - wireY(a, b, f, sagOf(span))); });
      }
      if (need > 0) { a.lift = (a.lift || 0) + need; b.lift = (b.lift || 0) + need; } // over what the span before has raised
    }
    for (let i = 0; i + 1 < stands.length; i++) {
      const a = stands[i], b = stands[i + 1], span = Math.hypot(b.x - a.x, b.z - a.z);
      if (span > 600) continue; // a line that leaves the scenery and comes back is not one wire
      const sag = sagOf(span);
      for (const [off, up] of arm) {
        const ax = a.x + Math.cos(a.rot) * off, az = a.z - Math.sin(a.rot) * off, bx = b.x + Math.cos(b.rot) * off, bz = b.z - Math.sin(b.rot) * off;
        for (let k = 0; k < 8; k++) {
          const f0 = k / 8, f1 = (k + 1) / 8, y = f => wireY(a, b, f, sag) + up;
          wires.push(ax + (bx - ax) * f0, y(f0), az + (bz - az) * f0, ax + (bx - ax) * f1, y(f1), az + (bz - az) * f1);
        }
      }
    }
  });
  meshOf(G, P, I, new THREE.MeshLambertMaterial({ color: 0x7d746a }), 'ballast');
  const seg = (arr, colour, name) => {
    if (!arr.length) return;
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3));
    const m = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: colour })); m.name = name; G.add(m);
  };
  seg(wires, 0x3d4045, 'wires'); seg(rails, 0x5a5550, 'rails');
  const stand = (list, geo, sx, sy, colour, name, lattice) => {
    if (!list.length) return;
    const own = list.some(p => p.c), tone = new THREE.Color(), im = new THREE.InstancedMesh(geo, new THREE.MeshLambertMaterial({ color: own ? 0xffffff : colour, wireframe: !!lattice }), list.length), M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(sx, sy, sx), V = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
    // a stand risen for a span over the road: a tower or a pole taller, an arm higher
    list.forEach((p, i) => { Q.setFromAxisAngle(up, p.rot); V.set(p.x, p.y - ROOT_M + (sy === 1 ? p.lift || 0 : 0), p.z); S.set(sx, sy === 1 ? 1 : sy + (p.lift || 0), sx); M.compose(V, Q, S); im.setMatrixAt(i, M); if (own) im.setColorAt(i, tone.set(p.c || colour)); });
    im.name = name; G.add(im);
  };
  // a lattice tower's four legs come together under its three arms, the longest lowest, as the Cosmostation's gorge has them (issue #802); a pole is a post
  const turned = line => new THREE.LatheGeometry(line.map(([r, y]) => new THREE.Vector2(r, y)), 4);
  const tower = turned([[2.7, 0], [2.2, .1], [1.75, .2], [1.35, .31], [1, .43], [.75, .55], [.65, .66], [.55, .78], [.42, .9], [.05, 1]]).rotateY(Math.PI / 4);
  const armG = new THREE.BufferGeometry(), spars = [[18, 4.6], [21.5, 3.7], [25, 2.8]].flatMap(([y, out]) => [...turned([[.03, -out], [.45, -.6], [.45, .6], [.03, out]]).rotateZ(Math.PI / 2).translate(0, y + ROOT_M, 0).toNonIndexed().attributes.position.array]);
  armG.setAttribute('position', new THREE.Float32BufferAttribute(spars, 3)); armG.computeVertexNormals();
  const pole = new THREE.CylinderGeometry(.12, .18, 1, 6); pole.translate(0, .5, 0);
  stand(towers, tower, 1, 27, 0x8a8f94, 'towers', true); stand(towers, armG, 1, 1, 0x8a8f94, 'arms', true); stand(poles, pole, 1, 9.3, 0x9a948a, 'poles');
}

// --- water: rivers and canals as bands at the ground, lakes and ponds flat at the lowest ground round them
// A river's band has a point every WATER_STEP_M, each edge's on the land under it: 6 m apart, the land dipped between
// two by up to 1.5 m, and the water's edge hung over it there (the Cosmostation's). In a pipe under the road it goes
// PIPE_FROM_ROAD_M from the asphalt, under its shoulder
const RIVER_AREA_FALL_M = 3, WATER_STEP_M = 2, PIPE_FROM_ROAD_M = .5, BROOK_OVER_M = .5;
function addWater(G, T, water, ground) {
  const P = [], I = [], mat = litFromAbove(new THREE.MeshLambertMaterial({ color: 0x5d7c8c, side: THREE.DoubleSide })), streams = [];
  const lines = water.filter(w => w.pts).flatMap(w => along(w.pts.map(p => xzOf(T, p)), 6));
  water.forEach(w => {
    if (w.area) {
      const ring = w.area.map(p => xzOf(T, p)), shore = ring.map(p => [p.x, p.z]);
      if (!ring.some(p => routeGap(T, p.x, p.z) < LINE_REACH) || ring.length < 3) return;
      const hs = ring.map(p => ground(p.x, p.z)), y = Math.min(...hs) + .05;
      // water whose shore falls RIVER_AREA_FALL_M is a river's bed down a slope, not a lake, in a gorge or where the
      // map's river runs through it: its line runs there. Flat, Granfondo's Big Almatinka lay as a sheet a kilometre long
      // over its own channel, up to a step of 3 m at Al-Farabi's bridge (audit, 2026-12-24)
      if (Math.max(...hs) - y > RIVER_AREA_FALL_M && (T.route.scenery === 'gorge' || lines.some(p => insideRing(shore, p.x, p.z)))) return;
      let tris = []; try { tris = THREE.ShapeUtils.triangulateShape(ring.map(p => new THREE.Vector2(p.x, p.z)), []); } catch (e) { return; }
      const base = P.length / 3; ring.forEach(p => P.push(p.x, y, p.z)); tris.forEach(t => I.push(base + t[0], base + t[1], base + t[2]));
      return;
    }
    // a gorge's river along its profile, running down (carveRivers), else on the ground
    const profile = T.rivers && T.rivers.get(w);
    // under the route's own bridge it runs on, below the road; by the asphalt as drawn: on a way back inRoad has the route's
    // own width, 1.3 m off where the road is wider
    const piped = p => (T.half ? pastLanes(T, p.x, p.z, () => 0) : -inRoad(T, p.x, p.z)) < PIPE_FROM_ROAD_M && !underBridge(T, p.x, p.z);
    const clear = p => !piped(p) && (profile || !overHole(T, p.x, p.z, false)); // a stream on the ground ends at the wall of the channel it runs into
    // a river under the route's road is cut where it passes under it, each run of points on its own, however narrow the
    // road: cut by gaps of 12 m and more alone, streams went on under the Cosmostation's, and the app's stones of their
    // beds stood out of the asphalt (review, 2026-12-27). A gorge's runs along its bed, but never over the land at its
    // edge: a bank lower than the bed beside it left the water's edge in the air, and its dark underside to be seen
    // (the maintainer, 2026-12-03, at Medeu)
    let run = [];
    const flush = () => {
      if (run.length > 1) {
        const from = I.length;
        // the edge under the land at it and half way to its neighbours: under the route's bridge the land carved for
        // the river dips between two points of it (the Cosmostation's at 19437 m by 1 m). By the dip alone, not down to
        // the land there: down a slope of 1 in 3 the whole river lay under its land (audit, 2026-12-24)
        const under = (e, i) => {
          const dx = e.x - run[i].x, dz = e.z - run[i].z, y = ground(e.x, e.z);
          let dip = 0;
          for (const j of [i - 1, i + 1]) if (run[j]) dip = Math.max(dip, (y + ground(run[j].x + dx, run[j].z + dz)) / 2 - ground((run[i].x + run[j].x) / 2 + dx, (run[i].z + run[j].z) / 2 + dz));
          return y - dip;
        };
        // a brook goes over its land's humps up to BROOK_OVER_M, most of them a hand high: a river shows beside one, a brook
        // was gone whole, and ran down a hillside in dashes. Down a steep slope over any fold it still comes down to
        const over = (e, i, y) => {
          const land = ground(e.x, e.z), above = Math.max((run[i - 1] || run[i]).y, (run[i + 1] || run[i]).y);
          if (w.w >= BROOK_M || land <= y || overHole(T, e.x, e.z, false)) return y;
          return land < y + BROOK_OVER_M ? land : Math.max(y, Math.min(under(e, i), above));
        };
        const up = profile ? (e, i) => over(e, i, Math.min(run[i].y, under(e, i) + RIVER_BED_M)) + .04 : e => ground(e.x, e.z) + .04;
        band(P, I, run, w.w / 2, up, up); // its middle too: across a slope it lay under the land, drawn straight from edge to edge
        streams.push({ pts: run.map(q => ({ x: q.x, z: q.z, bed: profile && overHole(T, q.x, q.z, false) ? q.y : null })), half: w.w / 2, index: [from, I.length] }); // bed: the water's height in a channel of its own (T.channels), for the app's river
      }
      run = [];
    };
    // it runs right up to its pipe, not to its last point before: the Cosmostation's at 23.28 km broke off square in the
    // grass, up to 3.4 m from the asphalt (review, 2026-12-27). A step of a hand's breadth alone adds no point
    const mouth = (on, off) => {
      let a = 0, b = 1; const at = f => ({ x: on.x + (off.x - on.x) * f, y: on.y + (off.y - on.y) * f, z: on.z + (off.z - on.z) * f });
      for (let k = 0; k < 6; k++) { const m = (a + b) / 2; if (piped(at(m))) b = m; else a = m; }
      return a > .05 ? [at(a)] : [];
    };
    let last = null;
    along(profile || w.pts.map(p => xzOf(T, p)), WATER_STEP_M).forEach(p => {
      if (routeGap(T, p.x, p.z) < LINE_REACH && clear(p)) { if (last && !run.length && piped(last)) run.push(...mouth(p, last)); run.push(p); } else { if (run.length && piped(p)) run.push(...mouth(last, p)); flush(); }
      last = p;
    });
    flush();
  });
  // the rivers' runs and where their triangles are in the mesh: the desktop app draws a river itself, in their place
  // (desktop/page/streams.js)
  faceUp(P, I); // round a sharp bend a river's band folds over itself: the fold's underside was a black patch (review)
  const mesh = meshOf(G, P, I, mat, 'water'); if (mesh) mesh.userData.streams = streams;
}

// whether (x, z) lies on one of the roads round the route, m metres to spare: no tree or house stands there. A road
// is its points ([latitude, longitude]), or its line already in metres (q)
function roadsNear(T, roads) {
  const cell = 30, g = new Map(), segs = [];
  (roads || []).forEach(r => {
    const q = r.q || r.pts.map(p => xzOf(T, p));
    for (let i = 0; i + 1 < q.length; i++) {
      const a = q[i], b = q[i + 1], k = segs.push({ a, b, h: r.w / 2 }) - 1;
      for (let x = Math.floor(Math.min(a.x, b.x) / cell) - 1; x <= Math.floor(Math.max(a.x, b.x) / cell) + 1; x++)
        for (let z = Math.floor(Math.min(a.z, b.z) / cell) - 1; z <= Math.floor(Math.max(a.z, b.z) / cell) + 1; z++) { const key = cellKey(x, z); (g.get(key) || g.set(key, []).get(key)).push(k); }
    }
  });
  return (x, z, m) => (g.get(cellKey(Math.floor(x / cell), Math.floor(z / cell))) || []).some(k => { const { a, b, h } = segs[k]; return segDist(x, z, a.x, a.z, b.x, b.z) < h + m; });
}

// How much land lies beside the road at each of its points before another stretch of the same route running
// alongside it -- a dual carriageway's other half, a road ridden back: [left, right], Infinity where none comes near,
// below 0 where the two are one road. A stretch that crosses it is no neighbour. A strip between two stretches
// belongs to the earlier one (room.first), so it is drawn once.
function roomBeside(T, W) {
  routeGap(T, 0, 0); // lays the route's grid
  const room = [new Float32Array(T.N).fill(Infinity), new Float32Array(T.N).fill(Infinity)];
  const first = [new Uint8Array(T.N), new Uint8Array(T.N)], gap = 2 * W + 20, k = Math.ceil((W + 16) / ROUTE_CELL), o = {};
  for (let i = 0; i < T.N; i++) {
    sampleAt(T, T.D[i], o);
    const cx = Math.floor(T.X[i] / ROUTE_CELL), cz = Math.floor(T.Z[i] / ROUTE_CELL);
    for (let a = -k; a <= k; a++) for (let b = -k; b <= k; b++) for (const j of T.grid.get(cellKey(cx + a, cz + b)) || []) {
      const along = Math.abs(T.D[i] - T.D[j]), back = Math.min(along, T.L - along);
      const dx = T.X[j] - T.X[i], dz = T.Z[j] - T.Z[i], k2 = Math.min(T.N - 1, j + 1), k1 = k2 - 1;
      const tl = Math.hypot(T.X[k2] - T.X[k1], T.Z[k2] - T.Z[k1]) || 1;
      if (back <= gap || Math.abs(dx * o.tx + dz * o.tz) > 3) continue;
      if (Math.abs(((T.X[k2] - T.X[k1]) * o.tx + (T.Z[k2] - T.Z[k1]) * o.tz) / tl) < .9) continue; // crossing, not alongside
      // the land between the two roads' edges: a narrower stretch's own (T.half, a lane split off on its side), else the
      // route's width; the other stretch's edge on its side towards this one
      const lat = dx * o.rx + dz * o.rz, side = lat > 0 ? 1 : 0, facing = (T.X[i] - T.X[j]) * -T.TZ[j] + (T.Z[i] - T.Z[j]) * T.TX[j] > 0 ? 1 : 0;
      const free = Math.abs(lat) - (T.half ? edgeOn(T, side, i) + edgeOn(T, facing, j) : W);
      if (Math.abs(lat) < W / 2) continue; // its own road ridden back the other way: no neighbour, its shoulders stay
      if (free < room[side][i]) { room[side][i] = free; first[side][i] = T.D[i] < T.D[j] ? 1 : 0; }
    }
  }
  // the narrowest within 8 m either way, then eased over 24 m: a strip's edge runs smooth, and never wider than it is
  const ease = a => {
    const n = a.length, at = i => a[((i % n) + n) % n], low = new Float32Array(n), out = new Float32Array(n);
    for (let i = 0; i < n; i++) { let m = Infinity; for (let k = -2; k <= 2; k++) m = Math.min(m, at(i + k)); low[i] = m; }
    const lo = i => low[((i % n) + n) % n];
    for (let i = 0; i < n; i++) { let sum = 0, c = 0, m = lo(i); for (let k = -3; k <= 3; k++) { const v = lo(i + k); if (Number.isFinite(v)) { sum += v; c++; } } out[i] = Number.isFinite(m) && c ? Math.min(m + 1, sum / c) : m; }
    return out;
  };
  const eased = [ease(room[0]), ease(room[1])];
  eased.first = first;
  return eased;
}
// The land beside the route up to the wall of a road going on down its cutting beside it, room as roomBeside gives it
// (twice the shoulder's width): Granfondo's Al-Farabi past its turn goes down beside the frontage road the route turns
// onto, and the route's pavement, as wide as the land between two carriageways, hung over the cutting's edge in
// triangles, a rider looking under it (the maintainer, 2026-12-21)
const CUT_BESIDE_M = 6;
function cutBeside(T, lines, room) {
  const o = {}, sides = bridgeSides(T);
  room.wall = [new Float32Array(T.N), new Float32Array(T.N)]; // metres to such a wall where no pavement is left for it, for the bank there
  (lines || []).forEach(l => l.q.forEach((p, j) => {
    if (!l.cut[j]) return;
    const n = routeNearest(T, p.x, p.z), i = sampleOf(T, n.s);
    // a bridge's pavement where it is over a hole only (world.js mouth): cut here for 24 m either way of each point,
    // 600 m of Granfondo's bridges' pavement over their land went, their road's edge open over it (review, 2026-12-21)
    if (sides.some(([a, b]) => n.s >= a && n.s <= b)) return;
    sampleAt(T, T.D[i], o);
    const lat = (p.x - o.x) * o.rx + (p.z - o.z) * o.rz, side = lat > 0 ? 1 : 0;
    // to its wall's outer face; nearer than a pavement's width, no pavement there at all -- narrowed from one sample to
    // the next it ran out in a point over the wall
    const free = Math.max(0, Math.abs(lat) - edgeOn(T, side, i) - l.w / 2 - .65), keep = free >= CUT_BESIDE_M ? 2 * free : 0;
    for (let k = Math.max(0, i - 6); k <= Math.min(T.N - 1, i + 6); k++) {
      room[side][k] = Math.min(room[side][k], keep);
      if (!keep) room.wall[side][k] = Math.min(room.wall[side][k] || Infinity, Math.max(free, .01)); // 0: no wall, not one at the edge
    }
  }));
}
// a dual carriageway's narrow median, from half a metre to 4 m: a concrete barrier down its middle, broken where the
// route turns across it
function addMedianBarriers(G, T, W, room) {
  const P = [], I = [], o = {}, turning = i => {
    const a = Math.max(0, i - 4), b = Math.min(T.N - 1, i + 4);
    const h0 = Math.atan2(T.Z[a + 1] - T.Z[a], T.X[a + 1] - T.X[a]), h1 = Math.atan2(T.Z[b] - T.Z[b - 1], T.X[b] - T.X[b - 1]);
    return Math.abs(((h1 - h0 + 3 * Math.PI) % (2 * Math.PI)) - Math.PI) > Math.PI / 4;
  };
  for (const k of [0, 1]) {
    let run = [];
    const flush = () => { if (run.length > 1) wallOf(P, I, run, .4); run = []; };
    for (let i = 0; i < T.N; i += 2) {
      const free = room[k][i];
      // none beside a lane split off: its own carriageway's island (the maintainer, 2026-12-04: "blocks in the middle")
      if (!(free >= .5 && free < 4) || !room.first[k][i] || T.again[i] || turning(i) || (T.lane && T.lane[i])) { flush(); continue; }
      sampleAt(T, T.D[i], o);
      const off = (k ? 1 : -1) * (edgeOn(T, k, i) + free / 2), x = o.x + o.rx * off, z = o.z + o.rz * off;
      if (overHole(T, x, z)) { flush(); continue; } // on no land: over Zharokov's cutting between two decks
      run.push({ x, z, y0: o.y - .2, y1: o.y + .85 });
    }
    flush();
  }
  meshOf(G, P, I, new THREE.MeshLambertMaterial({ color: 0xbdb9b0, side: THREE.DoubleSide }), 'median');
}
