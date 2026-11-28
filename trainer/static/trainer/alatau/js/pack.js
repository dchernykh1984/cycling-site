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
  reach: 220    // m ahead and behind they are drawn within
};
// the lanes riders are drawn on across the road: the one they keep to, and others a shoulder apart on each side of it
// within its right half -- a one-way road's whole width -- clear of the edge and of the middle
function packLanes(T) {
  const h = T.route.width / 2, inner = T.route.oneway ? -h + PACK.edge : PACK.centre, outer = h - PACK.edge;
  const own = clamp(keepLane(T.route.width), Math.min(inner, outer), Math.max(inner, outer)), lanes = [own];
  for (let x = own + PACK.lat; x <= outer + 1e-6; x += PACK.lat) lanes.push(x);
  for (let x = own - PACK.lat; x >= inner - 1e-6; x -= PACK.lat) lanes.push(x);
  return lanes;
}
// Where each rider is drawn: riders = [{ r, s, rank }] -- the rider, their metres (on a loop, round it) and the order
// they came in (the start's grid). The front one first, each on the lane that lets them furthest forward, never closer
// than a row behind the one drawn last on it; of lanes as good, the one they were drawn on, else the nearest to their
// own. Answers { s, lane } per rider, s the metres they are drawn at (their own, or rows behind).
function packRiders(riders, lanes) {
  const last = lanes.map(() => Infinity), out = new Map();
  riders.slice().sort((a, b) => b.s - a.s || a.rank - b.rank).forEach(p => {
    const want = p.r.vis ? p.r.vis.lane : p.r.lane;
    let best = -1, bestS = -Infinity, bestD = Infinity;
    lanes.forEach((lane, j) => {
      const s = Math.min(p.s, last[j] - PACK.row), d = Math.abs(lane - want);
      if (s > bestS + 1e-6 || (Math.abs(s - bestS) <= 1e-6 && d < bestD)) { best = j; bestS = s; bestD = d; }
    });
    last[best] = bestS; out.set(p.r, { s: bestS, lane: lanes[best] });
  });
  return out;
}
// Each frame: the riders' drawn places eased towards where the packing puts them -- at once before the start, while
// they stand -- and the nearest of them shown
const _shown = [];
function drawRidersApart(dt, standing) {
  const T = world.T, lanes = packLanes(T), all = [me].concat(bots), at = s => (T.loop ? ((s % T.L) + T.L) % T.L : s);
  const placed = packRiders(all.map(r => ({ r, s: at(r.s), rank: r.rank != null ? r.rank : 1e9 })), lanes);
  all.forEach(r => {
    const p = placed.get(r), back = p.s - at(r.s); // how far behind their own metres the packing put them
    if (!r.vis || standing) { r.vis = { s: r.s + back, lane: p.lane, back }; return; }
    r.vis.back += clamp(back - r.vis.back, -PACK.along * dt, PACK.along * dt);
    r.vis.lane += clamp(p.lane - r.vis.lane, -PACK.side * dt, PACK.side * dt);
    r.vis.s = r.s + r.vis.back;
  });
  // the nearest within reach are drawn; the rider always
  _shown.length = 0;
  bots.forEach(b => { const d = Math.abs(b.vis.s - me.vis.s); if (d <= PACK.reach) _shown.push([d, b]); });
  _shown.sort((a, b) => a[0] - b[0]);
  const near = new Set(_shown.slice(0, PACK.drawn).map(x => x[1]));
  bots.forEach(b => { const m = riderModels.get(b); if (m) m.g.visible = near.has(b); });
}
