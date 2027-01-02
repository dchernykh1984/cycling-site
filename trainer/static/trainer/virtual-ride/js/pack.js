'use strict';
/* ---------------- The riders drawn apart ----------------
   The ride's physics keeps every rider on their lane and their metres (ride.js): the riders of a group ride start on
   one line in one lane, and one who catches another rides through them. What is drawn spreads them over their own half
   of the road -- the whole of a one-way road -- on rows as close as bikes ride, never onto the other half nor off the
   road: a start's riders stand on a grid, the first to come in front; one who comes up on another is drawn moving out
   to pass. Each rider's drawn place (R.vis: their metres and lane as drawn) eases towards where the packing puts them;
   the physics, the gaps, the times and the track sent to Strava keep the rider's own. Up to PACK.drawn riders are drawn,
   the nearest; the others still ride and count. Drawn, a rider leans into a bend and into another lane (leanOf). */
const PACK = {
  row: 1.9,     // m from one rider's wheel to the next behind on a lane: a bike and a hand's width
  lat: .7,      // m between riders side by side: shoulder to shoulder, bars apart
  edge: .6,     // m kept from the road's edge
  centre: .45,  // m kept right of a two-way road's middle
  side: .8,     // m/s the drawn rider moves sideways at most
  steer: 2.5,   // 1/s how soon a drawn rider steers over to another lane (steerTo)
  pace: 2,      // 1/s how soon a drawn rider's lean follows their speed (easedV)
  along: 8,     // m/s a drawn rider's place along the road catches up with a row it was put in or let out of
  drawn: 120,   // riders drawn at once, the nearest to the rider
  reach: 220,   // m around the rider they are drawn within
  ahead: 3,     // m before another's wheel a faster rider is drawn moving out to pass
  soon: 2,      // s before it, where that is farther: steering over takes as long
  each: .4,     // of that sooner for each lane more there is to cross
  closing: .3,  // m/s faster than the rider ahead that counts as coming up on them
  wait: 4       // m a rider is drawn held back at most rather than going over across another beside them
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
// PACK.ahead (a rider coming up moves out before, not into, the other's wheel; twice as far ahead on a lane they would
// go over to, or they changed their mind half way and swung back; where every lane has one, the lane whose one they come
// up on last), nor -- for one drawn out -- back in front of a rider close behind on their own lane (they stay out until
// clear); then their own lane, then the one they are on, then the one towards the middle. And nobody goes over across one
// drawn beside them: they wait behind. Sliding over took half a second and steering over takes two: so long were they in
// one another (issue #783).
// shortcut: one for whom no lane comes free, or not in time, is let forward through the one ahead as their own metres come
// past: in a fifth of a second if held back till then, in up to a second and a half where the next one rides close before
// the one just passed; to be looked into again when bunches of dozens are common (packed by where they are drawn instead
// of by their metres, more of them were in one another, and for longer).
// Answers { s, lane } per rider, s the metres they are drawn at (their own, or rows back).
// held(s, lane): where the road at s holds that lane, on a route whose road changes: two lanes it pushes into one another
// are one there, or the third of three abreast was drawn inside the first on the 5.5 m up to the Cosmostation (review, 2026-12-27)
function packRiders(riders, lanes, held) {
  const last = lanes.map(() => Infinity), lastV = lanes.map(() => 0), out = new Map(), half = PACK.lat / 2;
  const order = riders.slice().sort((a, b) => b.s - a.s || a.rank - b.rank);
  const drawnOn = q => (q.r.vis ? q.r.vis.lane : q.r.lane), drawnAt = q => q.s + (q.r.vis ? q.r.vis.back : 0);
  const rows = new Map(), rowOf = q => Math.floor(drawnAt(q) / PACK.row);
  order.filter(q => q.r.vis).forEach(q => { const k = rowOf(q); if (!rows.has(k)) rows.set(k, []); rows.get(k).push(q); });
  order.forEach((p, i) => {
    const on = drawnOn(p), own = p.r.lane, v = p.r.v || 0;
    // whether a rider close behind is on this lane as drawn now
    const behind = lane => { for (let k = i + 1; k < order.length && order[k].s >= p.s - PACK.row - PACK.ahead; k++) if (Math.abs(drawnOn(order[k]) - lane) < half) return true; return false; };
    // whether somebody is drawn beside them on the way over to a lane, or on it
    const across = lane => p.r.vis && [-1, 0, 1].some(k => (rows.get(rowOf(p) + k) || []).some(q => {
      const off = (drawnOn(q) - on) * Math.sign(lane - on);
      return Math.abs(drawnAt(q) - drawnAt(p)) < PACK.row && off > half && off < Math.abs(lane - on) + half;
    }));
    // in how many seconds they ride up on the one drawn last on a lane, if within so many times that way; else never
    const upIn = (j, times) => {
      const gap = last[j] - PACK.row - p.s, by = v - lastV[j];
      return gap >= 0 && by > PACK.closing && gap < times * Math.max(PACK.ahead, by * PACK.soon) ? gap / by : Infinity;
    };
    // how far over the nearest lane free is. shortcut: a lane is looked at twice that way ahead and no further, so round
    // more than five abreast they still move out late; to be looked into with the one above
    const far = Math.min(...lanes.map((lane, j) => (upIn(j, 2) < Infinity || last[j] - PACK.row < p.s ? Infinity : Math.abs(lane - on))));
    let best = -1, bestS = -Infinity, bestCost = Infinity;
    const open = [];
    lanes.forEach((lane, j) => {
      const x = held ? held(p.s, lane) : lane; if (open.some(o => Math.abs(o - x) < PACK.lat - .05)) return;
      open.push(x);
      const mine = Math.abs(x - on) < half, s = Math.min(p.s, last[j] - PACK.row) - (across(x) ? PACK.wait : 0);
      let cost = Math.abs(lane - own) * .1 + (mine ? 0 : .05) + j * 1e-4;
      const meet = upIn(j, mine ? 1 + PACK.each * clamp(far / PACK.lat - 1, 0, 4) : 2);
      if (meet < Infinity) cost += 2 + 2 / (1 + meet); // riding up on them: of lanes that all have one, where it is last
      if (!mine && Math.abs(lane - own) < half && behind(lane)) cost += 1; // back in front of one
      if (s > bestS + 1e-6 || (Math.abs(s - bestS) <= 1e-6 && cost < bestCost)) { best = j; bestS = s; bestCost = cost; }
    });
    const s = Math.min(p.s, last[best] - PACK.row);
    last[best] = s; lastV[best] = v; out.set(p.r, { s, lane: lanes[best] });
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
// A drawn rider goes over to another lane as one steers there: the pull sideways comes and goes evenly, towards the lane
// first and then against it, and they lean by it (the maintainer, 2026-12-30). Moved at PACK.side from the first moment
// and stopped at the last, they slid over bolt upright. The same way over whatever a frame's length
function steerTo(vis, lane, dt) {
  const p = PACK.steer, far = 3 * PACK.side / p, off = clamp(vis.lane - lane, -far, far);
  const b = vis.side + p * off, c = (vis.pull + p * (b + vis.side)) / 2, fade = Math.exp(-p * dt);
  const y = off + (b + c * dt) * dt, y1 = b + 2 * c * dt;
  vis.lane += y * fade - off; vis.side = (y1 - p * y) * fade; vis.pull = (2 * c - 2 * p * y1 + p * p * y) * fade;
}
// the speed a rider is drawn leaning at: their own, a step in it evened out -- another member's comes in one with each
// answer of the site
const easedV = (r, dt) => (r.vis ? r.vis.v + (r.v - r.vis.v) * (1 - Math.exp(-dt * PACK.pace)) : r.v);
// How a rider leans into a bend (the maintainer, 2026-12-30): by the pull to its outside, the speed squared by the bend's
// curve, against their weight, no further than LEAN_MAX -- at 28 degrees a road bike's pedal, at its lowest, is on the
// road. A body with its middle RIDER_MIDDLE_M up neither falls over nor rises at once, it takes about LEAN_S: a rider
// leans before a bend and is up again after it. So the bends either side of them count, each the less the longer they ride
// to it. By the place and the speed alone, nothing kept from frame to frame: put elsewhere, a rider leans as that place asks
const LEAN_MAX = 27 * Math.PI / 180, LEAN_S = Math.sqrt(RIDER_MIDDLE_M / PHYS.g), LEAN_CELL_M = 2, _way = {};
// how sharp the line a rider keeps is at each LEAN_CELL_M of the route, 1/m, to the right above nought: worked out as
// somebody comes by
function bendAt(i) {
  const T = world.T;
  if (!T.bends) T.bends = new Float32Array(Math.round(T.L / LEAN_CELL_M)).fill(NaN);
  const n = T.bends.length, m = T.L / n; i = ((i % n) + n) % n;
  if (Number.isNaN(T.bends[i])) {
    const kept = { lane: keepLane(T.route.width) }, [a, b, c] = [-1, 0, 1].map(k => riderPos(kept, {}, (i + k) * m));
    const x = b.px - a.px, z = b.pz - a.pz, x1 = c.px - b.px, z1 = c.pz - b.pz;
    T.bends[i] = Math.atan2(x * z1 - z * x1, x * x1 + z * z1) / m;
  }
  return T.bends[i];
}
// the lean of a rider where they are drawn: radians, to the right above nought
function leanOf({ s, v, pull = 0, round = null }) {
  const T = world.T, m = T.L / Math.round(T.L / LEAN_CELL_M), reach = Math.max(m, v * LEAN_S);
  let sum = 0, all = 0;
  for (let i = Math.ceil((s - 6 * reach) / m); i * m < s + 6 * reach; i++) {
    const w = Math.exp(-Math.abs(i * m - s) / reach);
    sum += w * Math.tanh((v * v * bendAt(i) + T.hand * pull) / PHYS.g / LEAN_MAX); all += w;
  }
  return LEAN_MAX * sum / all + turnLean(round, s, v);
}
// a rider's figure where they are drawn: on the road, facing the way they go, pitched by its slope, leaning
function placeFigure(g, vis) {
  const o = riderPos(vis, _way), over = Math.atan((vis.side || 0) / Math.max(vis.v, 4));
  g.position.set(o.px, o.py, o.pz);
  g.rotation.set(-Math.atan(slopeAt(world.T, vis.s) * slopeShare(vis)), riderHeading(vis) - world.T.hand * over, leanOf(vis));
}
// Each frame: the riders' drawn places eased towards where the packing puts them -- at once before the start, while
// they stand -- and the nearest of them shown
const _shown = [], _mine = {}, _theirs = {};
function drawRidersApart(dt, standing) {
  const T = world.T, lanes = packLanes(T), at = s => ((s % T.L) + T.L) % T.L;
  // a time trial's ghosts ride routes of their own: drawn where they are, through anyone
  bots.forEach(b => { if (b.ghost) b.vis = { s: b.s, lane: b.lane, back: 0, side: 0, pull: 0, v: easedV(b, dt) }; });
  const all = [me].concat(bots.filter(b => !b.ghost));
  if (standing) all.forEach(r => { if (!r.v) r.vis = null; }); // the start's grid: by the order they came in alone, on every page
  const placed = packRiders(all.map(r => ({ r, s: at(r.s), rank: r.rank != null ? r.rank : LATE_RANK })), lanes, T.half && ((s, lane) => onTheRoad(T, s, lane)));
  all.forEach(r => {
    const p = placed.get(r), back = p.s - at(r.s), lane = onTheRoad(T, r.s + back, p.lane); // behind their own metres
    if (!r.vis) { r.vis = { s: r.s + back, lane, back, side: 0, pull: 0, v: r.v }; return; }
    // over to another lane first, then forward on it: not into the wheel they are going round
    const going = Math.abs(r.vis.lane - lane) > PACK.lat / 2, to = going ? Math.min(back, r.vis.back) : back;
    r.vis.back += clamp(to - r.vis.back, -PACK.along * dt, PACK.along * dt);
    steerTo(r.vis, lane, dt); r.vis.v = easedV(r, dt);
    r.vis.s = r.s + r.vis.back; r.vis.round = r.round;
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
