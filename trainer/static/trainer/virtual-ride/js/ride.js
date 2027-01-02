'use strict';
/* ---------------- Заезд: состояние и шаг ---------------- */
// The ride itself, apart from its drawing: nothing here reads the page or draws. Each frame the ride
// takes a step; the scene and the HUD are then drawn from its state, and what happened during the
// step reaches the page through rideHooks.
let world = null; // the course being ridden (js/track.js)
let phase = 'loading', bots = [], me = null, raceT = 0, cdT = 0;
// how long the countdown's "go" stays after the start, s: cdT counts on down to -GO_SHOWN_S and the HUD shows it while
// above (js/hud.js showCount) -- one test, strict in both: counting on while over -0.8 and shown while at it or over, a
// countdown landing on -0.8 to the bit (-0.75 less a step of .05 is) stopped there, its "go" over the whole ride (the
// maintainer, 2026-12-08)
const GO_SHOWN_S = .8;
// the ride's paused time, s: its own time (raceT) leaves its pauses out, its track (trackPoint) keeps them, each point at
// the real time it was ridden (the maintainer, 2026-12-05: a pause in a file sent to Strava moved all before it)
let pausedT = 0;
let rideMode = 'race';  // режим текущего заезда: race | plan | free
let rideWind = null; // the wind of the ride under way, { ms, from }: a group race's, else the rider's own when on
// what the page does when something happens in the ride: go, lap, sight, finish, turned, planStep, planSoon, planDone
const rideHooks = {};
function rideEvent(type, ...args) { const f = rideHooks[type]; if (f) f(...args); }
// a ride begun s metres along, or come back to there: a sight to be told of more than SIGHT_LATE_M before s is passed
// over, its rider by it already, and told a lap on
function sightsFrom(T, s) { for (const l of world.lms) { const { left, pass } = sightNext(T, l, s); l.toldPass = left < sightAhead(l) - SIGHT_LATE_M ? pass : null; } }
// The sights the rider comes up to, each told of once a pass, as far ahead as their speed asks (sightCue); one whose turn
// comes in a cutting, as the rider speeds up there, waits for the open road
function tellSights(T) {
  for (const l of world.lms) {
    if (!sightTold(T, l)) continue;
    const { left, pass } = sightNext(T, l, me.s), lead = (((l.s - sightCue(T, l, me.v)) % T.L) + T.L) % T.L;
    if (l.toldPass === pass || !left || left > lead || cuttingAt(T, me.s)) continue;
    l.toldPass = pass; rideEvent('sight', l);
  }
}
// rho and draft are the air a rider is in: sea level and no wake until the ride's step sets them (airAround)
function newRider(name, color, mass, s, lane) { return { name, color, mass, v: 0, s, lane, CdA: PHYS.CdA, rho: airDensity(0), draft: 0, phase: Math.random() * 6, finishT: null, P: 0 }; }
// The bikes as drawn (js/riders.js) are 1.71 m from tyre to tyre: two riders' points that far apart leave no gap
const BIKE_LENGTH = 1.71;
// The rules of a race with protocols being ridden (specs/495-virtual-race) -- its mode, whether categories draft each
// other, and the rider's bib, category and laps -- or null; the page keeps them (js/group-ride.js)
const raceRules = () => (typeof groupRide !== 'undefined' && groupRide && groupRide.race) || null;
// the share of r's drag that o's wake takes, o being anyone on the road: round the loop the one just behind is a lap ahead.
// In a race with protocols a time trial has nobody's wake, and a group race whose maker said so none across
// categories; the rider ahead's size counts (draftScale).
function wakeOf(r, o) {
  if (o === r || o.away) return 0; // a rider stood grey by the road, their page gone off, leaves none
  const rules = raceRules();
  if (rules && (rules.mode === 'itt' || (!rules.draftBetween && (o.group || '') !== (r.group || '')))) return 0;
  const T = world.T, d = (((o.s - r.s) % T.L) + T.L) % T.L;
  return draftShare(d - BIKE_LENGTH, o.lane - r.lane) * draftScale(o.CdA, r.CdA);
}
// the air a rider rides in this step: its density at their height y, the best wake among the riders ahead and the
// wind along their way
const _wa = {};
function airAround(r, y) {
  const o = sampleAt(world.T, r.s, _wa); r.tail = tailwind(rideWind, o.tx, o.tz);
  r.rho = airDensity(y); r.draft = wakeOf(r, me);
  for (const b of bots) r.draft = Math.max(r.draft, wakeOf(r, b));
}
// a rider at the start of a ride: nothing ridden yet
function startRider(r) {
  r.stats = { dist: 0, gain: 0, sumP: 0, sumCad: 0, nCad: 0, maxV: 0, t: 0, sumHR: 0, nHR: 0, maxHR: 0, real: false, demoT: 0 };
  r.powerLog = []; r.pAcc = 0; r.pT = 0; r.track = []; r.rr = []; r.lap = 0;
  r.sightsDue = []; // the sights come up to whose words still wait their turn, each with its pass (js/loop.js sayWaiting)
  return r;
}
// The rider's power second by second, which its peaks are counted from: each the average of its own second, what a step
// runs over it in the next one's. Begun anew after each, they were a step too long, 3580 of them to an hour: an hour
// ridden had no best hour (issue #827). Answers whether a second came full, as the steps add up to one
const SECOND_S = .999;
function logPower(r, P, dt) {
  r.pAcc += P * dt; r.pT += dt;
  const full = r.pT >= SECOND_S;
  while (r.pT >= SECOND_S) { r.pT -= 1; r.powerLog.push(r.pAcc - P * r.pT); r.pAcc = P * r.pT; }
  return full;
}
// The ride's time on its route for its result, t its whole time: null for a ride that never covered the route from
// its start; a race that ends on the route's own finish has its own time to the tenth. A race's may be longer than
// the race: a lap of its cool-down, where the race itself rode no whole lap of the route (a finish of its own).
// Null is the page's word that the ride has none -- no whole lap, or demo mode in it --; a ride another browser
// began (noRoute) has no word of this page's, undefined: the site gives a whole race its own time then
const routeTimeOf = t => (me.stats.noRoute ? undefined : me.stats.routeT == null ? null : Math.round((Math.abs(me.stats.routeT - t) < .2 ? t : me.stats.routeT) * 10) / 10);
// and how many whole laps of its route it rode, each one that could set that time: the route's attempts
const routeLapsOf = () => me.stats.routeLaps || 0;
const MAX_TRACK = 6 * 3600; // the site keeps six hours of a ride's track, a point a second
const MAX_RR = 6 * 3600 * 220 / 60; // and six hours of RR intervals at 220 beats a minute (api: _MAX_RR)
// the strap's RR intervals since the last frame (readInput gives them while "Record HRV" is on): those of a heart at 27
// to 270 beats a minute
function keepRR(r, rr) { for (const ms of rr || []) if (ms >= 220 && ms <= 2500 && r.rr.length < MAX_RR) r.rr.push(ms); }
// The track as the ride is saved: ending now, on its real time, so a pause or a frozen browser before the save is a stop
// in it and the files place every point when it was ridden (fit.ridden: the activity ends at its last point); within
// the site's six hours, the last point moved rather than one more
function trackToSave() {
  const tr = withGears(me.track), end = tr[tr.length - 1], now = Math.round((raceT + pausedT) * 10) / 10;
  if (!end || now <= end[0] + 1) return tr;
  const close = [now, end[1], end[2], end[3], end[4], 0, 0, 0, end[8], ...end.slice(9)];
  return tr.length < MAX_TRACK ? tr.concat([close]) : tr.slice(0, -1).concat([close]);
}
// A race's cool-down off its track, as the site reads it (trainer/cooldown.py): what was ridden on after the line, raceM
// metres from its start -- seconds, metres and climb. A race's distance is kept to ten metres, so the track is past the
// line LINE_SLACK_M on; of a pause, a gap longer than PAUSE_FROM_S, one second was ridden
const LINE_SLACK_M = 10, PAUSE_FROM_S = 3;
function coolDownOf(track, raceM) {
  const after = track.filter(p => p[4] > raceM + LINE_SLACK_M), cool = { time: 0, m: 0, gain: 0 };
  if (!after.length) return cool;
  after.slice(1).forEach((p, i) => { const gap = p[0] - after[i][0]; cool.time += gap > PAUSE_FROM_S ? 1 : gap; cool.gain += Math.max(0, p[3] - after[i][3]); });
  cool.gain = Math.round(cool.gain * 10) / 10; // to the tenth the heights are kept to, as the site's: summed, 25.5 m came out 25.4999
  cool.m = after[after.length - 1][4] - raceM;
  return cool;
}
// Every point with the gear once one has it, the site taking a track's points all of one kind: those before the shifter
// told it with the gear unknown
function withGears(tr) { return tr.some(p => p.length > 9) ? tr.map(p => (p.length > 9 ? p : p.concat([0, 0, 0, 0]))) : tr; }
// [t_s, lat, lon, ele_m, distance_m, speed_ms, power_w, cadence_rpm, hr_bpm]: the route's place on the map, not a GPS fix;
// t_s the ride's real time, its pauses in (pausedT); then, with a shifter connected, its gear and their teeth (the
// input's, js/gears.js gearOfPoint), a second at a time (the maintainer, 2026-12-11: recorded for analysis)
// its height the road's own: a humpbacked bridge's arch, left out of the ride's climb, rose 2.4 m and fell again in the
// file's records (review, 2026-12-06)
function trackPoint(inp) {
  const o = riderPos(me, {}), ll = unproj(o.px, o.pz, world.T.origin), y = o.y - (world.T.hump ? world.T.hump(me.s) : 0);
  const point = [Math.round((raceT + pausedT) * 10) / 10, +ll.lat.toFixed(6), +ll.lon.toFixed(6), Math.round(y * 10) / 10, Math.round(me.stats.dist * 10) / 10,
    Math.round(clamp(me.v, 0, MAX_SPEED_MS) * 100) / 100, Math.round(clamp(inp.P || 0, 0, 3000)), Math.round(clamp(inp.cad || 0, 0, 250)), Math.round(clamp(inp.hr || 0, 0, 260))];
  return inp.gear ? point.concat(inp.gear) : point;
}
/* ---- выполнение плана во время заезда ---- */
// A step is { f, r, cad } -- a gear and a cadence -- or { w, w2, cad }: the power in watts at its start and at its end
// (a ramp moves between them; none for a free ride) and the cadence it asks for, if any (issue #471). A workout of the
// site's (Training, issue #712) adds what training_plan_generator writes: a range's ends w_lo..w_hi around the w held,
// cad_hi, hr..hr_hi, its role and name; and its length: min, dist_m metres, or open. Each step's cues are
// { at_s, text }, seconds into it.
// The rider's own steps through a plan (the maintainer, 2026-12-22): back goes to the step's own start past its first
// STEP_BACK_S seconds, else to the step before -- as a player's back does, so a step gone on from by mistake is one
// press away
const STEP_BACK_S = 5;
const Work = {
  active: false, steps: [], idx: -1, t: 0, st: 0, sd: 0, ss: [], warned: false, cue: 0, name: null,
  how: { mode: null, told: false }, // the input the last step was ridden with: a step gone to shifts as one come to does
  // a step lasts its minutes, its metres (dist_m), or -- open -- until the rider goes on (Training, FR-712-036); its
  // cues are said at their seconds into it
  start(steps, name) {
    // a step's cues by their seconds, whatever order they were written in: one added later in the editor is said on
    // time, not after the one listed before it; and its gear on the rider's bike, one past it the bike's last -- the
    // gear every line and plate says, as the one ridden (review)
    this.steps = steps.map(s => Object.assign({}, s, { cues: (s.cues || []).slice().sort((a, b) => a.at_s - b.at_s) },
      s.f != null ? { f: clamp(s.f, 1, bikeF().length), r: clamp(s.r, 1, bikeR().length) } : {}));
    this.ss = this.steps.map(() => ({ time: 0, dist: 0, sumCad: 0, n: 0, zone: 0, aimed: 0, sumP: 0 })); this.idx = -1; this.t = 0; this.st = 0; this.sd = 0;
    this.active = true; this.warned = false; this.cue = 0; this.name = name ?? null; this.how = { mode: null, told: false };
  },
  // a timed step's seconds; null for a step of metres or an open one
  len(i) { const s = this.steps[Math.max(0, i)]; return s && s.min != null ? s.min * 60 : null; },
  // the time still ahead: what is left of the step under way and the timed steps after it -- a step gone past by the
  // rider's own press is not ahead; a step of metres or an open one counts nothing (untimedAhead says there is one)
  remaining() {
    let ahead = Math.max(0, this.left() || 0);
    for (let i = Math.max(this.idx, 0) + 1; i < this.steps.length; i++) if (this.steps[i].min != null) ahead += this.steps[i].min * 60;
    return ahead;
  },
  // how much of the plan is ridden: the time ridden against it and the time ahead
  progress() { const ahead = this.remaining(); return this.t + ahead > 0 ? this.t / (this.t + ahead) : 0; },
  // the seconds left of the step under way, or null where its length is not time
  left() { const n = this.len(this.idx); return n == null ? null : n - (this.idx < 0 ? 0 : this.st); },
  // whether any step from the one under way on lasts as long as the rider takes
  untimedAhead() { return this.steps.some((s, i) => i >= Math.max(this.idx, 0) && s.min == null); },
  // back in a workout together after the page went off (mpResume): the same workout on from its step, with the time and
  // metres ridden in it, its cues said and each step's figures as kept; another workout starts from its first step
  resume(kept) {
    if (kept.n !== this.steps.length || (kept.name ?? null) !== this.name) return;
    Object.assign(this, { t: kept.t, idx: kept.idx, st: kept.st, sd: kept.sd, cue: kept.cue, ss: kept.ss, active: kept.active });
  },
  cur() { return this.steps[Math.max(0, this.idx)]; },
  // the power the step under way asks for at this second, in watts, or null for a step without one
  target() {
    const i = Math.max(0, this.idx), s = this.steps[i]; if (!this.active || !s || s.w == null) return null;
    const n = this.len(i), f = n ? clamp((this.idx < 0 ? 0 : this.st) / n, 0, 1) : 0;
    return Math.round(s.w + ((s.w2 == null ? s.w : s.w2) - s.w) * f);
  },
  // step i begun: said, and the own plan's gear shifted -- a shifter's gear is the rider's own: the step's gear is then
  // only said, the rider shifting to it
  enter(i, mode, told) {
    this.idx = i; this.st = 0; this.sd = 0; this.cue = 0; this.warned = false;
    const s = this.steps[i], shift = s.f != null && (mode === 'cadence' || mode === 'demo') && !told;
    // a step's gear on the rider's bike: one past it is the bike's last (review)
    if (shift) { gearF = clamp(s.f, 1, bikeF().length); gearR = clamp(s.r, 1, bikeR().length); }
    rideEvent('planStep', i, s, shift);
  },
  // told: a shifter tells the gear ridden (the input's gear); ds the metres ridden in these dt seconds
  update(dt, cad, mode, P, told = false, ds = 0) {
    this.t += dt; this.how = { mode, told };
    if (this.idx < 0) this.enter(0, mode, told);
    let s = this.steps[this.idx];
    const n = this.len(this.idx);
    if ((n != null && this.st >= n) || (s.dist_m != null && this.sd >= s.dist_m)) {
      if (this.idx + 1 >= this.steps.length) { this.active = false; return true; }
      this.enter(this.idx + 1, mode, told); s = this.steps[this.idx];
    }
    this.st += dt; this.sd += ds;
    const st = this.ss[this.idx], w = this.target();
    st.time += dt; st.dist += ds; st.sumP += (P || 0) * dt; if (cad > 0) { st.sumCad += cad * dt; st.n += dt; }
    // the time on the step's target, as its figure's green says (js/workout.js updatePlanHUD): the power on it
    // (powerOn), anywhere in its range where it asks for one, or else the cadence within 5 rpm of it, within its range
    // where it asks for one -- a range held at its middle counted only near the middle (review)
    if (w != null) { st.aimed += dt; if (s.w_lo != null ? rangeGap(P || 0, s.w_lo, s.w_hi) === 0 : Math.abs((P || 0) - w) <= powerOn(w)) st.zone += dt; }
    else if (s.cad) { st.aimed += dt; if (rangeGap(cad || 0, s.cad, s.cad_hi) <= (s.cad_hi != null ? 0 : 5)) st.zone += dt; }
    while (this.cue < s.cues.length && s.cues[this.cue].at_s <= this.st) rideEvent('planCue', s.cues[this.cue++].text);
    const nx = this.steps[this.idx + 1], speed = dt > 0 ? ds / dt : 0;
    const soon = this.len(this.idx) != null ? this.len(this.idx) - this.st : s.dist_m != null && speed > 0 ? (s.dist_m - this.sd) / speed : null;
    if (!this.warned && soon != null && soon < 10 && nx) { this.warned = true; rideEvent('planSoon', nx); }
    return false;
  },
  // the rider's own move: step i from its start -- the steps passed over and their cues unsaid, a step gone back to
  // saying its own again; what was ridden of each step stays its own; the plan's time runs on as ridden
  goTo(i) {
    if (!this.active || this.idx < 0 || i < 0 || i >= this.steps.length) return;
    this.enter(i, this.how.mode, this.how.told);
  },
  back() { const i = this.idx; this.goTo(i > 0 && this.st <= STEP_BACK_S ? i - 1 : i); },
  // on: none past the last step -- the plan ended by a press could not be gone back to --, but from an open last step,
  // which ends no other way: the press ends the plan, as its plate says (review)
  open(i) { const s = this.steps[i]; return !!s && s.min == null && s.dist_m == null; },
  canGoOn() { return this.active && this.idx >= 0 && (this.idx + 1 < this.steps.length || this.open(this.idx)); },
  next() {
    if (!this.canGoOn()) return;
    if (this.idx + 1 < this.steps.length) this.goTo(this.idx + 1);
    else { this.active = false; rideEvent('planDone'); }
  }
};
// a ride's time as it is kept and sent, to the tenth: cut to the second from more digits, a rider's own card said 0:56
// and every other place 0:57 (audit, 2026-12-24)
const kept10 = s => Math.round(s * 10) / 10;
// how far a figure is from its target, or from its range's nearer end: 0 within it
const rangeGap = (v, lo, hi) => v < lo ? lo - v : hi != null && v > hi ? v - hi : hi == null ? Math.abs(v - lo) : 0;
// A race with protocols: the rider's crossings of its finish between `from` and `to` along the route -- each lap's pass
// of it, the last the finish -- of the route's turns (turnPoints) and of the ride's checkpoints, numbered
// after the turns; each told to the page with how many seconds ago it was, the step having gone from `from` to `to`
// in the `dt` seconds before the `left` the frame's other steps rode after it -- a line crossed early in a long frame
// went to the protocol at the frame's end (review, 2026-12-05)
function raceCrossings(from, to, dt, left = 0) {
  const rules = raceRules(); if (!rules || !rules.me || to <= from) return;
  const T = world.T, L = T.L, found = [], turns = turnPoints(T);
  // the finish, each lap's pass of it: the line, or the ride's own finish (start-at.js); on a loop turned back at its
  // start, the line where its way back passes it (lineBack) -- all of it in world.FIN
  for (let k = 1; k <= rules.me.laps; k++) { const s = world.FIN - (rules.me.laps - k) * L; if (from < s && to >= s) found.push({ s, point: 0, last: k === rules.me.laps }); }
  passesBetween(turns, from, to).forEach(c => found.push({ s: c.s, point: c.i + 1, last: false }));
  passesBetween((world.controls || []).map(m => world.S00 + m), from, to).forEach(c => found.push({ s: c.s, point: turns.length + c.i + 1, last: false }));
  found.sort((a, b) => a.s - b.s).forEach(c => rideEvent('crossing', c.point, c.last, dt * (to - c.s) / (to - from) + left));
}
// Points along the route the rider passed between `from` and `to`, after their start and before their finish: each
// lap's -- a ride together going round as long as its riders like (world.endless) on every one
function passesBetween(points, from, to) {
  const T = world.T, L = T.L, found = [], open = s => s > world.S0 && (world.endless || s < world.FIN);
  points.forEach((p, i) => {
    for (let m = Math.floor((from - p) / L) + 1; p + m * L <= to; m++) if (open(p + m * L)) found.push({ s: p + m * L, i });
  });
  return found;
}
// The ride's checkpoints passed between `from` and `to` (a ride or race together's): each told with its pass and how
// many seconds ago it was
function controlPasses(from, to, dt) {
  if (!(world.controls || []).length || to <= from) return;
  passesBetween(world.controls.map(m => world.S00 + m), from, to).sort((a, b) => a.s - b.s)
    .forEach(c => rideEvent('control', c.i, c.s, dt * (to - c.s) / (to - from)));
}
// A frame's time is ridden in steps of at most RIDE_STEP s: a device that draws few frames rides the same
// road in the same time as one that draws many, a hidden page's ticks (js/loop.js) too. A gap longer than FROZEN_S s is
// a browser frozen whole -- the lid closed, the system asleep: its time runs on, nothing ridden in it (standStill)
const RIDE_STEP = .05, FROZEN_S = 5;
function advanceRide(dt, inp, t) { const n = Math.max(1, Math.ceil(dt / RIDE_STEP)); for (let i = 0; i < n; i++) stepRide(dt / n, inp, t, dt * (n - 1 - i) / n); }
// the lap of a ride without a finish, its first 0: by where the rider is on the route
const lapHere = () => Math.floor((me.s - world.S0) / (world.FIN - world.S0));
// one step of the ride, dt seconds at time t, `left` more of its frame after it: the countdown, the rider, the bots
// and what the rider passes
const _ry = {};
// A workout counts no seconds down: it starts when its rider starts pedalling -- power, cadence or a turning wheel,
// whichever the sensors give (the maintainer, 2026-11-29)
// a workout alone starts with the pedals; a workout together at its group's start, everyone at once
// (specs/723-group-workouts)
const waitsForPedals = () => rideMode === 'plan' && !groupRide;
const pedalling = inp => inp.P > 0 || inp.cad > 0 || inp.wheelKmh > 0;
// ERG lets go of a rider who stopped (the maintainer, 2026-12-02): holding a power, a trainer brakes the slow flywheel of
// a start as hard as it can, so getting going again would be a fight against the step's whole power. Paused or before
// the start at once, stopped after ERG_STILL_S without pedalling, the rider rides a flat road; ERG takes the power back
// after ERG_BACK_S of pedalling, the flywheel spinning by then
const ERG_STILL_S = 2, ERG_BACK_S = 3;
// a power on its target: within 5 % of it, near it within 10 %, but never closer than 5 W and 10 W -- 5 % of a child's
// 40 W is 2 W, less than a reading jumps from one turn of the cranks to the next (the maintainer, 2026-12-17). A step's
// time on its target counts by it, and its figure's colour and the lock's (js/workout.js powerOnTarget)
const POWER_ON_W = 5, POWER_NEAR_W = 10;
const powerOn = w => Math.max(w * .05, POWER_ON_W), powerNear = w => Math.max(w * .1, POWER_NEAR_W);
const ErgRest = {
  off: true, still: 0, going: 0,
  // this frame's input, dt seconds after the last one, while the ride is under way (riding) or not
  update(inp, dt, riding) {
    const on = riding && pedalling(inp);
    this.still = on ? 0 : this.still + dt; this.going = on ? this.going + dt : 0;
    if (!riding || this.still >= ERG_STILL_S) this.off = true; else if (this.going >= ERG_BACK_S) this.off = false;
  }
};
// (the maintainer, 2026-11-29) Power and no cadence -- a trainer or a power meter without it, a speed sensor alone: the
// figure still turns its pedals, at an even DRAWN_CAD. Only drawn: no cadence is recorded, shown or sent for it.
const DRAWN_CAD = 85;
const drawnCad = (cad, P) => (cad > 0 ? cad : P > 0 ? DRAWN_CAD : 0);
function stepRide(dt, inp, t, left = 0) {
  const T = world.T, grade = gradeAt(T, me.s) * slopeShare(me), level = s => T.Yroad ? trackAlong(T, T.Yroad, s) : sampleAt(T, s, _ry).y, y0 = level(me.s); // a bridge's arch no climb
  airAround(me, y0); // in the countdown too: a smart trainer is set to the air at the start
  if (phase === 'countdown') {
    if (waitsForPedals()) { if (pedalling(inp)) cdT = 0; }
    // a ride or race together's at the real time this step ends at -- the frame's end less its other steps': each
    // step read the frame's end, and a start inside a long frame rode its seconds before the start (review, 2026-12-05)
    else cdT = groupRide ? (groupRide.startAt - Date.now()) / 1000 + left : cdT - dt; // a pause keeps no one from the start
    // a ride or race entered after its start: its rider stood on the line, brakes on, since -- their time runs from it
    if (cdT <= 0) {
      phase = 'race'; raceT = groupRide ? Math.max(0, -cdT) : 0;
      // its time on its route runs from its own start, not from the start it came late to (review, 2026-12-13)
      if (me.stats.dist < 1) me.stats.routeFrom = raceT;
      rideEvent('go');
    }
  } else if (phase === 'race' || phase === 'done') {
    if (cdT > -GO_SHOWN_S) cdT -= dt;
    if (phase === 'race') {
      raceT += dt; const s0 = me.s, ds = heldToTurn(me, inp.direct ? directStep(me, inp.wheelKmh, dt) : stepRider(me, inp.P, grade, dt), dt); me.s += ds; me.stats.dist += ds;
      // The route's whole laps (js/race.js: the first from world.onceFromM metres into the ride, each world.onceLenM
      // long, a route's length between their starts): the ride's time on its route is the best of them, each timed
      // from the moment its line was passed inside a step to the moment its end was; kept with the ride's sums, which
      // a page come back mid-ride reads again. Only a step that itself passed a line counts: a ride come back past it
      // -- its distance moved there in one go, the rider standing -- has no moment it was passed at, and one another
      // browser began has no start here (mpResume, noRoute): no time on the route, where a guess took 2 s off for
      // every metre past the line (review, 2026-12-13). By the metre on the route, not by those ridden: a rider who turned
      // round (js/turn-round.js) has ridden others, and the lap they turned in is no lap of it
      if (!me.stats.noRoute && world.onceLenM != null) {
        // metres past the route's line the ride first reaches, before the step and after it: lap k runs from k
        // lengths of the route to onceLenM further
        const R = me.stats, L = world.T.L, pace = Math.max(me.v, .5), line = world.S0 + world.onceFromM, was = s0 - line, now = me.s - line;
        const ended = Math.floor((now - world.onceLenM) / L), end = ended * L + world.onceLenM;
        // the lap whose start is timed (routeLap, from routeFrom): none of a ride begun further on until it passes
        // the line, the first of one begun at the line -- from its own start, above
        const timed = R.routeLap ?? (world.onceFromM ? -1 : 0);
        // that lap's end passed in this step: the lap's time, the ride's on its route if its best -- a lap ridden,
        // none with a second of demo mode in it (the maintainer, 2026-12-14: every lap really ridden counts, a
        // race's cool-down's too, no demo mode's)
        if (ended >= 0 && end > was && timed === ended) {
          const took = raceT - (R.routeFrom || 0) - (now - end) / pace;
          // and one more of the route's attempts: its passes, not its rides (the maintainer, 2026-12-14)
          if (R.demoT === (R.routeDemo || 0)) { R.routeLaps = (R.routeLaps || 0) + 1; if (R.routeT == null || took < R.routeT) R.routeT = took; }
          R.routeLap = -1;
        }
        // a lap's line passed in this step, at speed: the lap's start (a first lap from the ride's own start at the
        // line is timed from the start itself, above)
        const begun = Math.floor(now / L);
        if (now >= 0 && begun * L > was && (begun > 0 || world.onceFromM > 0)) { R.routeFrom = raceT - (now - begun * L) / pace; R.routeLap = begun; R.routeDemo = R.demoT; }
      }
      if (rideMode === 'race') raceCrossings(s0, me.s, dt, left);
      controlPasses(s0, me.s, dt);
      rideEvent('moved', s0, me.s, dt, inp); // the Strava segments the rider is on (js/segments.js)
      const st = me.stats, y1 = level(me.s); if (y1 > y0) st.gain += y1 - y0;
      st.t += dt; st.sumP += inp.P * dt; if (inp.cad > 0) { st.sumCad += inp.cad; st.nCad++; } st.maxV = Math.max(st.maxV, me.v); if (inp.mode === 'demo') st.demoT += dt; if (logPower(me, inp.P, dt) && me.track.length < MAX_TRACK) me.track.push(trackPoint(inp)); if (inp.mode === 'power') st.real = true; if (inp.hr) { st.sumHR += inp.hr; st.nHR++; st.maxHR = Math.max(st.maxHR, inp.hr); }
      if (rideMode === 'plan' || rideMode === 'free' || world.endless) {
        // тренировка по плану: маршрут крутится кругами, финиш — когда закончится последний шаг; a free ride and a ride
        // together lap it as long as their riders like
        const lap = lapHere();
        if (lap > me.lap) { me.lap = lap; rideEvent('lap', lap + 1); }
        if (rideMode === 'plan' && Work.active && Work.update(dt, inp.cad, inp.mode, inp.P, !!inp.gear, me.s - s0)) rideEvent('planDone');
      } else if (me.finishT == null && me.s >= world.FIN) { me.finishT = kept10(raceT); me.crossedT = raceT; rideEvent('finish'); }
      else if (me.finishT == null && world.FIN - world.S0 > T.L * 1.5) { // a race of several laps: each one said, at its line
        const lap = Math.floor((me.s - world.S0 + (world.finBack || 0)) / T.L);
        if (lap > me.lap) { me.lap = lap; rideEvent('lap', lap + 1); }
      }
      tellSights(T); stepTurn(me);
    } else { me.s += stepRider(me, 60, grade, dt); }
  }
  bots.forEach(b => {
    // the others where they are at this step's end, `left` before the frame's: at the frame's end in every step, a
    // long frame's wakes and checkpoints were measured against where they would be later (review, 2026-12-06)
    if (b.remote) { mpStepRemote(b, dt, performance.now() - left * 1000); return; }
    if (phase === 'countdown') return;
    const gb = gradeAt(T, b.s), P = botPower(b, gb, world.FIN - b.s, t);
    b.P = P;
    b.cad = botCadence(b, gb, t);
    airAround(b, sampleAt(T, b.s, _ry).y);
    b.s += stepRider(b, P, gb, dt);
    if (b.finishT == null && b.s >= world.FIN) b.finishT = raceT;
  });
}
