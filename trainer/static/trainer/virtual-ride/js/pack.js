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
  // told from the lane they keep, which lies by the road's edge: as far left of it as the road goes where it is widest
  const h = (T.widest || T.route.width) / 2, shift = h - KEEP_EDGE_M - keepLane(T.route.width);
  const inner = (T.route.oneway ? -h + PACK.edge : PACK.centre) - shift, outer = h - PACK.edge - shift;
  const own = clamp(keepLane(T.route.width), Math.min(inner, outer), Math.max(inner, outer)), lanes = [own];
  for (let x = own - PACK.lat; x >= inner - 1e-6; x -= PACK.lat) lanes.push(x);
  for (let x = own + PACK.lat; x <= outer + 1e-6; x += PACK.lat) lanes.push(x);
  return lanes;
}
// Where each rider is drawn: riders = [{ r, s, rank }] -- the rider, their metres (round the loop) and the order
// they came in (the start's grid). The front one first, each on the lane that lets them furthest forward, never closer
// than a row behind the one drawn last on it. Of lanes as good: not one where they would ride up on a slower rider within
// PACK.ahead (a rider coming up moves out before, not into, the other's wheel), nor -- for one drawn out -- back in front
// of a rider close behind on their own lane (they stay out until clear); then their own lane, then the one they are on,
// then the one towards the middle. Answers { s, lane } per rider, s the metres they are drawn at (their own, or rows back).
// held(s, lane): where the road at s holds that lane, on a route whose road changes: two lanes it pushes into one another
// are one there, or the third of three abreast was drawn inside the first on the 5.5 m up to the Cosmostation (review, 2026-12-27)
function packRiders(riders, lanes, held) {
  const last = lanes.map(() => Infinity), lastV = lanes.map(() => 0), out = new Map(), half = PACK.lat / 2;
  const order = riders.slice().sort((a, b) => b.s - a.s || a.rank - b.rank);
  const drawnOn = q => (q.r.vis ? q.r.vis.lane : q.r.lane);
  order.forEach((p, i) => {
    const on = drawnOn(p), own = p.r.lane, v = p.r.v || 0;
    // whether a rider close behind is on this lane as drawn now
    const behind = lane => { for (let k = i + 1; k < order.length && order[k].s >= p.s - PACK.row - PACK.ahead; k++) if (Math.abs(drawnOn(order[k]) - lane) < half) return true; return false; };
    let best = -1, bestS = -Infinity, bestCost = Infinity;
    const open = [];
    lanes.forEach((lane, j) => {
      const x = held ? held(p.s, lane) : lane; if (open.some(o => Math.abs(o - x) < PACK.lat - .05)) return;
      open.push(x);
      const s = Math.min(p.s, last[j] - PACK.row);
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
// are the riders' own, which laneOf moves by how far their line lies past keepLane: the road's edges are taken back by
// that shift -- held where the road itself has them, the riders on a lane apart were drawn 1.35 m left of their line,
// on the island's side, all in one another (review, 2026-12-04). By a wall in the road's middle (T.walls: a dam's, between
// its two openings) they keep off it as off the road's edge: the innermost rode into it (review, 2026-12-27)
const _packAt = {};
function onTheRoad(T, s, lane) {
  const { lo, hi, lane: own } = roadSpan(T, s), line = T.line ? sampleAt(T, s, _packAt).line : null;
  const shift = line == null ? 0 : line - keepLane(T.route.width), a = lo - shift, b = hi - shift;
  const p = T.walls && sampleAt(T, s, _packAt), wall = T.walls && T.walls.find(w => Math.hypot(p.x - w.x, p.z - w.z) < w.reach);
  const inner = T.route.oneway || own ? a + PACK.edge : Math.min((wall ? wall.half + PACK.edge : PACK.centre) - shift, keepLane(T.route.width), b - PACK.edge);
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
  const placed = packRiders(all.map(r => ({ r, s: at(r.s), rank: r.rank != null ? r.rank : LATE_RANK })), lanes, T.half && ((s, lane) => onTheRoad(T, s, lane)));
  all.forEach(r => {
    const p = placed.get(r), back = p.s - at(r.s), lane = onTheRoad(T, r.s + back, p.lane); // behind their own metres
    if (!r.vis || standing) { r.vis = { s: r.s + back, lane, back }; return; }
    r.vis.back += clamp(back - r.vis.back, -PACK.along * dt, PACK.along * dt);
    r.vis.lane += clamp(lane - r.vis.lane, -PACK.side * dt, PACK.side * dt);
    r.vis.s = r.s + r.vis.back;
  });
  // the nearest within reach are drawn; the rider always. Near where they stand, not along the route: on a road ridden
  // there and back the riders still on their way up meet a rider on the way down (the maintainer, 2026-11-30), and on a
  // loop one a lap behind rides where they are. Near the rider in view: the one watched, else one's own (js/watch.js)
  _shown.length = 0;
  sampleAt(T, inView().vis.s, _mine);
  bots.forEach(b => {
    sampleAt(T, b.vis.s, _theirs);
    const d = Math.hypot(_theirs.x - _mine.x, _theirs.y - _mine.y, _theirs.z - _mine.z);
    if (d <= PACK.reach) _shown.push([d, b]);
  });
  _shown.sort((a, b) => a[0] - b[0]);
  const near = new Set(_shown.slice(0, PACK.drawn).map(x => x[1]));
  bots.forEach(b => { const m = riderModels.get(b); if (m) m.g.visible = near.has(b); });
}
