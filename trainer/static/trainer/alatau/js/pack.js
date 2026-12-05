'use strict';
/* ---------------- The riders drawn apart ----------------
   The ride's physics keeps every rider on their lane and their metres (ride.js): the riders of a group ride start on
   one line in one lane, and one who catches another rides through them. What is drawn spreads them over their own half
   of the road -- the whole of a one-way road -- on rows as close as bikes ride, never onto the other half nor off the
   road: a start's riders stand on a grid, the first to come in front; one who comes up on another is drawn moving out
   to pass. Each rider's drawn place (R.vis: their metres and lane as drawn) eases towards where the packing puts them;
   the physics, the gaps, the times and the track sent to Strava keep the rider's own. Up to PACK.drawn riders are drawn,
   the nearest; the others still ride and count. */
const PACK = {
  row: 1.9,     // m from one rider's wheel to the next behind on a lane: a bike and a hand's width
  lat: .7,      // m between riders side by side: shoulder to shoulder, bars apart
  edge: .6,     // m kept from the road's edge
  centre: .45,  // m kept right of a two-way road's middle
  side: 1.6,    // m/s the drawn rider moves sideways
  along: 8,     // m/s a drawn rider's place along the road catches up with a row it was put in or let out of
  drawn: 120,   // riders drawn at once, the nearest to the rider
  reach: 220,   // m around the rider they are drawn within
  ahead: 3,     // m before another's wheel a faster rider is drawn moving out to pass
  closing: .3   // m/s faster than the rider ahead that counts as coming up on them
};
// the rank of a rider who joined after the list a page had: behind all who are in it
const LATE_RANK = 1e6;
// the lanes riders are drawn on across the road: the one they keep to, and others a shoulder apart on each side of it
// within its right half -- a one-way road's whole width -- clear of the edge and of the middle; those towards the middle
// first, so that of two lanes as good a rider passes on the left, as a rider does
function packLanes(T) {
  const h = T.route.width / 2, inner = T.route.oneway ? -h + PACK.edge : PACK.centre, outer = h - PACK.edge;
  const own = clamp(keepLane(T.route.width), Math.min(inner, outer), Math.max(inner, outer)), lanes = [own];
  for (let x = own - PACK.lat; x >= inner - 1e-6; x -= PACK.lat) lanes.push(x);
  for (let x = own + PACK.lat; x <= outer + 1e-6; x += PACK.lat) lanes.push(x);
  return lanes;
}
// How long a lane runs for a metre of the route's line: shorter on a bend's inside. Packed 1.9 m apart along the line,
// rows 7 m in from it on the Central loop's bend before its start stood 0.3 m apart, and where that lane folds over
// itself rows 7 m apart stood in one another (tmp/tasks.txt task 14, 2026-12-05). The route's turn over each metre,
// and its rider's line moved from the right lane there (laneOf), measured once a track
const PACK_FOLD = .8, PACK_FOLD_REACH_M = 40; // a lane under 80 % of the line's length holds no one; looked past so far
function packBends(T) {
  if (T.bends) return T.bends;
  const n = Math.max(1, Math.ceil(T.L)), turn = new Float32Array(n), shift = new Float32Array(n), a = {}, b = {};
  const keep = keepLane(T.route.width);
  for (let m = 0; m < n; m++) {
    sampleAt(T, m - .5, a); sampleAt(T, m + .5, b);
    turn[m] = (b.tx - a.tx) * a.rx + (b.tz - a.tz) * a.rz; // to the right, in radians over the metre
    if (b.line != null) shift[m] = b.line - keep;
  }
  return (T.bends = { n, turn, shift });
}
// the share of a metre of the route's line that the lane `lane` runs at s
function laneLength(T, s, lane) {
  const B = packBends(T), m = Math.floor(((s % T.L) + T.L) % T.L) % B.n;
  return 1 - B.turn[m] * (lane + B.shift[m]);
}
// Where each rider is drawn: riders = [{ r, s, rank }] -- the rider, their metres (round the loop) and the order
// they came in (the start's grid); T, the track, for its bends (packBends: none without it). The front one first, each on the lane that lets them furthest forward, never closer
// than a row behind the one drawn last on it. Of lanes as good: not one where they would ride up on a slower rider within
// PACK.ahead (a rider coming up moves out before, not into, the other's wheel), nor -- for one drawn out -- back in front
// of a rider close behind on their own lane (they stay out until clear); then their own lane, then the one they are on,
// then the one towards the middle. Answers { s, lane } per rider, s the metres they are drawn at (their own, or rows back).
function packRiders(riders, lanes, T) {
  const last = lanes.map(() => Infinity), lastV = lanes.map(() => 0), out = new Map(), half = PACK.lat / 2;
  // the furthest a rider at `from` may stand on lane j: a row behind the last one on it -- a row of the lane's own
  // length, longer along the line on a bend's inside -- and back past where the lane folds over itself
  const room = (j, from) => {
    const lane = lanes[j], ahead = last[j];
    let s = Math.min(from, ahead - PACK.row);
    if (!T) return s;
    if (ahead < Infinity) for (let k = 0; k < 2; k++) s = Math.min(from, ahead - PACK.row / Math.max(laneLength(T, (s + ahead) / 2, lane), PACK_FOLD));
    for (let k = 0; k < PACK_FOLD_REACH_M && laneLength(T, s, lane) < PACK_FOLD; k++) s -= 1;
    return s;
  };
  const order = riders.slice().sort((a, b) => b.s - a.s || a.rank - b.rank);
  const drawnOn = q => (q.r.vis ? q.r.vis.lane : q.r.lane);
  order.forEach((p, i) => {
    const on = drawnOn(p), own = p.r.lane, v = p.r.v || 0;
    // whether a rider close behind is on this lane as drawn now
    const behind = lane => { for (let k = i + 1; k < order.length && order[k].s >= p.s - PACK.row - PACK.ahead; k++) if (Math.abs(drawnOn(order[k]) - lane) < half) return true; return false; };
    let best = -1, bestS = -Infinity, bestCost = Infinity;
    lanes.forEach((lane, j) => {
      const s = room(j, p.s);
      let cost = Math.abs(lane - own) * .1 + (Math.abs(lane - on) < half ? 0 : .05) + j * 1e-4;
      if (s >= p.s && p.s > last[j] - PACK.row - PACK.ahead && v > lastV[j] + PACK.closing) cost += 2; // riding up on them
      if (Math.abs(lane - on) >= half && Math.abs(lane - own) < half && behind(lane)) cost += 1; // back in front of one
      if (s > bestS + 1e-6 || (Math.abs(s - bestS) <= 1e-6 && cost < bestCost)) { best = j; bestS = s; bestCost = cost; }
    });
    last[best] = bestS; lastV[best] = v; out.set(p.r, { s: bestS, lane: lanes[best] });
  });
  return out;
}
// a drawn lane kept on the road where the rider is drawn: a route narrower there than its width at the start -- a
// lane, a bridge -- holds its riders within its own edges, clear of its middle on a two-way road. The packing's lanes
// are the riders' own, which laneOf moves by their line's shift from the right lane: the road's edges are taken back by
// that shift -- held where the road itself has them, the riders on a lane apart were drawn 1.35 m left of their line,
// on the island's side, all in one another (review, 2026-12-04)
const _packAt = {};
function onTheRoad(T, s, lane) {
  const { lo, hi, lane: own } = roadSpan(T, s), line = T.line ? sampleAt(T, s, _packAt).line : null;
  const shift = line == null ? 0 : line - keepLane(T.route.width), a = lo - shift, b = hi - shift;
  const inner = T.route.oneway || own ? a + PACK.edge : Math.min(PACK.centre, b - PACK.edge);
  return clamp(lane, inner, Math.max(inner, b - PACK.edge));
}
// Each frame: the riders' drawn places eased towards where the packing puts them -- at once before the start, while
// they stand -- and the nearest of them shown
const _shown = [], _mine = {}, _theirs = {};
function drawRidersApart(dt, standing) {
  const T = world.T, lanes = packLanes(T), at = s => ((s % T.L) + T.L) % T.L;
  // a time trial's ghosts ride routes of their own: drawn where they are, through anyone
  bots.forEach(b => { if (b.ghost) b.vis = { s: b.s, lane: b.lane, back: 0 }; });
  const all = [me].concat(bots.filter(b => !b.ghost));
  const placed = packRiders(all.map(r => ({ r, s: at(r.s), rank: r.rank != null ? r.rank : LATE_RANK })), lanes, T);
  all.forEach(r => {
    const p = placed.get(r), back = p.s - at(r.s), lane = onTheRoad(T, r.s + back, p.lane); // behind their own metres
    if (!r.vis || standing) { r.vis = { s: r.s + back, lane, back }; return; }
    r.vis.back += clamp(back - r.vis.back, -PACK.along * dt, PACK.along * dt);
    r.vis.lane += clamp(lane - r.vis.lane, -PACK.side * dt, PACK.side * dt);
    r.vis.s = r.s + r.vis.back;
  });
  // the nearest within reach are drawn; the rider always. Near where they stand, not along the route: on a road ridden
  // there and back the riders still on their way up meet a rider on the way down (the maintainer, 2026-11-30), and on a
  // loop one a lap behind rides where they are
  _shown.length = 0;
  sampleAt(T, me.vis.s, _mine);
  bots.forEach(b => {
    sampleAt(T, b.vis.s, _theirs);
    const d = Math.hypot(_theirs.x - _mine.x, _theirs.y - _mine.y, _theirs.z - _mine.z);
    if (d <= PACK.reach) _shown.push([d, b]);
  });
  _shown.sort((a, b) => a[0] - b[0]);
  const near = new Set(_shown.slice(0, PACK.drawn).map(x => x[1]));
  bots.forEach(b => { const m = riderModels.get(b); if (m) m.g.visible = near.has(b); });
}
