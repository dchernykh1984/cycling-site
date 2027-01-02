'use strict';
/* ---------------- Turning round on a road ridden there and back (issue #816) ----------------
   Where the route passes a place twice on one road, out and back, its rider may turn round there and ride the other way.
   A press asks for it: the rider brakes and goes round over the width of the road as soon as the road allows -- at
   once, or, pressed where the two ways part or a wall stands between them, the button staying lit, past there --, and
   another press before the turn takes it back. What a place is, its geometry alone says (twinAt), nothing in the maps:
   a route round a loop has none, and no button. Not in a race, whose course is ridden as it is laid.
   A rider's metre goes over to the other way's in the middle of the turn (round.back): on the loop of the route the two
   are far apart, on the ground half a road. So everything that goes by the metre -- the grade, the map, the sights, the
   laps -- is right on either side of it; the metres ridden (stats.dist) run on. */
const TURN = {
  near: 2, facing: -.9, level: .5, // the other way's line no further off, its way so much against this one (a cosine), its height within
  speed: 2.8, brake: 3.5,          // m/s ridden round at most; m/s2 braked at before it
  reach: 2.2,                      // m forward a turn takes at least, over a road so narrow that it is not half round
  after: 12                        // m past it that what rides behind the rider, a camera, still comes round
};
// the same place on the route's other way, where metre s lies on a road ridden both ways: its metre, in the lap of the
// ride's own that s is in; null where there is none, or the two ways are apart
const _tw = {};
function twinAt(T, s) {
  const o = sampleAt(T, s, _tw), at = ((s % T.L) + T.L) % T.L, i = sampleOf(T, at), w = otherWay(T, i);
  if (w.d > TURN.near || o.tx * T.TX[w.j] + o.tz * T.TZ[w.j] > TURN.facing || Math.abs(w.y - T.Y[i]) > TURN.level) return null;
  if (T.walls && T.walls.some(b => Math.hypot(o.x - b.x, o.z - b.z) < b.reach)) return null;
  const place = T.D[w.j] + (T.D[w.j + 1] - T.D[w.j]) * w.f - (at - T.D[i]), from = world.S0;
  return from + Math.floor((s - from) / T.L) * T.L + (((place - from) % T.L) + T.L) % T.L;
}
// whether the route has such places at all, looked for once: every road ridden again is looked at, not every metre
function turnable(T) {
  if (T.turnable == null) {
    T.turnable = false;
    for (let i = 0; i < T.N && !T.turnable; i += 5) T.turnable = !!T.again[i] && twinAt(T, T.D[i]) != null;
  }
  return T.turnable;
}
const turnsHere = () => !!world && !!me && (rideMode !== 'race' || !!world.endless) && turnable(world.T);
// where a rider is in their turn, metres from its beginning: below nought still on their way to it, past its length on
// the way back; s any metre by them
const roundAt = (k, s) => k.back ? k.len + s - k.b : s - k.a;
// a turn begun at metre a, its rider there on the road's other side: half an ellipse, as far forward as half the way over
function turnFrom(R, a) {
  const T = world.T, b = twinAt(T, a); if (b == null) return null;
  const p = placeOn(R, {}, a), q = placeOn(R, {}, b), over = Math.hypot(p.px - q.px, p.pz - q.pz) / 2, r = Math.max(over, TURN.reach);
  const len = Math.PI * (3 * (over + r) - Math.sqrt((3 * over + r) * (over + 3 * r))) / 2, lap = s => Math.floor((s - world.S0) / T.L);
  // all of the road it takes, not its beginning alone; and not over a lap's line: past it first, the lap told there
  return over < .5 || twinAt(T, a + r + 1) == null || lap(a + len / 2) !== lap(b - len / 2) ? null : { a, b, r, len, back: false };
}
// a step of ds metres at the rider's speed, held to what a turn before them lets them ride
function heldToTurn(R, ds, dt) {
  const k = R.round, p = k ? roundAt(k, R.s) : Infinity;
  if (!k || p >= k.len) return ds;
  const most = Math.sqrt(TURN.speed ** 2 + 2 * TURN.brake * Math.max(0, -p));
  if (R.v <= most) return ds;
  R.v = most; return Math.min(ds, most * dt);
}
// at a step's end: a turn asked for laid as far ahead as its braking takes, the rider's metre gone over half way round
// it, and the turn let go of once it is behind them
function stepTurn(R) {
  const k = R.round;
  if (!k) {
    if (R.turnAsked) R.round = turnFrom(R, R.s + Math.max(0, R.v ** 2 - TURN.speed ** 2) / (2 * TURN.brake) + 1);
    return;
  }
  const p = roundAt(k, R.s);
  if (p >= 0 && !k.back) R.turnAsked = false; // on their way round: the next press asks for another
  if (!k.back && p >= k.len / 2) { k.back = true; R.s = k.b + p - k.len; rideEvent('turned'); }
  else if (k.back && p > k.len + TURN.after) R.round = null;
}
// the button's press, or its key: asks for a turn, or takes it back while the rider is not in it yet
function askTurn() {
  if (!turnsHere() || phase !== 'race') return;
  me.turnAsked = !me.turnAsked;
  if (!me.turnAsked) me.round = me.round && roundAt(me.round, me.s) < 0 ? null : me.round;
  else if (!me.round) stepTurn(me);
  toast(!me.turnAsked ? t('turn.off') : me.round ? t('turn.now') : t('turn.soon'));
  showTurn();
}
function showTurn() {
  const b = $('#btnTurn'), on = String(!!me && !!me.turnAsked);
  b.classList.toggle('hidden', !turnsHere());
  if (b.getAttribute('aria-pressed') !== on) b.setAttribute('aria-pressed', on);
}
// a rider's place at metre s of their way round: as riderPos, which asks here while they turn
const _ta = {}, _tb = {};
function placeInTurn(R, out, s) {
  const k = R.round, p = roundAt(k, s);
  if (p <= 0) return placeOn(R, out, k.a + p);
  if (p >= k.len) return placeOn(R, out, k.b + p - k.len);
  const f = placeOn(R, _ta, k.a), g = placeOn(R, _tb, k.b), u = Math.PI * p / k.len, c = Math.cos(u), n = Math.sin(u) * k.r;
  const hx = (f.px - g.px) / 2, hz = (f.pz - g.pz) / 2, vx = f.tx * k.r * c - hx * Math.sin(u), vz = f.tz * k.r * c - hz * Math.sin(u), l = Math.hypot(vx, vz);
  placeOn(R, out, k.a + n);
  out.px = (f.px + g.px) / 2 + hx * c + f.tx * n; out.pz = (f.pz + g.pz) / 2 + hz * c + f.tz * n;
  out.tx = vx / l; out.tz = vz / l; out.rx = -out.tz; out.rz = out.tx;
  return out;
}
// how much of the road's slope lies along a rider's way: all of it, none across the road
function slopeShare(R) { const k = R.round, p = k ? roundAt(k, R.s) : -1; return k && p > 0 && p < k.len ? Math.abs(Math.cos(Math.PI * p / k.len)) : 1; }
// the lean of a turn itself, to its inside, right above nought
function turnLean(k, s, v) {
  const p = k ? roundAt(k, s) : -1;
  return k && p > 0 && p < k.len ? -world.T.hand * LEAN_MAX * Math.tanh(v * v / (k.r * PHYS.g) / LEAN_MAX) * Math.sin(Math.PI * p / k.len) : 0;
}
// how near a turn a rider is, one in it: the cameras look that much less far ahead of them
function turning(R) {
  const k = R.round, p = k ? roundAt(k, R.s) : 0;
  return k ? 1 - smooth(Math.max(-p, p - k.len) / TURN.after) : 0;
}
