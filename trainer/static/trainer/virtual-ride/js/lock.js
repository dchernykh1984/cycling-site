'use strict';
/* ---------------- The power held (the maintainer, 2026-12-16) ---------------- */
// One lock, the power's whole plate, for every power a trainer holds (ERG), coloured while it holds by how the trainer
// keeps the power -- green, yellow or red as a workout's figures against their target, grey while it is open:
// - in a ride free or together, pressed it has the trainer hold the power ridden -- its last 3 s' average, in 5 W, from
//   20 W (a child rides at some 40 W; the maintainer, 2026-12-16), within what the trainer holds -- whatever the road;
//   under the plate then the power held, and - and + either side move it 5 W; pressed again the trainer rides the road
//   again;
// - in a workout of power steps it is the workout's ERG: shut at every workout's start, whatever the last one ended
//   with -- the trainer holds each step's power --, open the rider holds it, the trainer on the road's grade.
// Stopped, the trainer lets go and takes the power back once the rider pedals (ErgRest). Races and time trials have
// none: a race is ridden on the road. The lock waits through a trainer's dropout; it goes with its ride, and with a
// trainer back that holds no power, which is said.
const LOCK_AVG_S = 3, LOCK_STEP_W = 5, LOCK_MIN_W = 20, LOCK_MAX_W = 2000;
const HOLD_RANK = ['act-ok', 'act-near', 'act-off']; // how the power held is kept, best first (js/workout.js onTarget)
const PowerLock = {
  on: false, w: 0, seen: [], plan: true, holding: false, hold: '', could: false,
  // the ride's power step by step, each its seconds, its last seconds kept for the average: a frame's or a hidden
  // page's tick each count for their time, not one apiece (review, 2026-12-16)
  feed(t, P, dt) {
    this.seen.push([t, P, dt]);
    while (t - this.seen[0][0] > LOCK_AVG_S) this.seen.shift();
  },
  // a ride free or together, the lock's own: not a group race, a time trial nor a workout
  freeRide() { return rideTogether() || (!groupRide && rideMode === 'free'); },
  // one under way; its countdown keeps no power to hold yet (review)
  where() { return phase === 'race' && this.freeRide(); },
  // a workout of power steps, from its countdown on, alone or together (a workout together's rideMode is 'plan'); a
  // ride or a race together is never one (race.js: its rideMode is 'race')
  planHere() { return (phase === 'race' || phase === 'countdown') && rideMode === 'plan' && Work.active && Work.steps.some(s => s.w != null); },
  // the watts the trainer is to hold now, or null for the road's grade
  held() { return rideMode === 'plan' ? (this.plan ? Work.target() : null) : this.on ? this.w : null; },
  // the watts a trainer holds, within the lock's own bounds: one that holds 1200 W at most is not shown 1300 held
  range() {
    const d = Sensors.trainer(), r = (d && d.ergRange) || [0, LOCK_MAX_W];
    return [Math.max(LOCK_MIN_W, r[0]), Math.min(LOCK_MAX_W, r[1])];
  },
  toggle() {
    if (this.planHere()) {
      if (!Trainer.canErg()) { sayAway(); return; }
      this.plan = !this.plan; Trainer.last = -10; renderLock(); toast(this.plan ? t('erg.on') : t('erg.off'), 3);
      return;
    }
    if (this.on) { this.off(); toast(t('lock.offSaid')); return; }
    if (!this.where()) return;
    if (!Trainer.canErg()) { sayAway(); return; }
    // the last seconds of the ride's own clock: a pause's seconds are not the power ridden now
    const recent = this.seen.filter(s => clockT - s[0] <= LOCK_AVG_S), time = recent.reduce((a, s) => a + s[2], 0);
    const avg = time > 0 ? recent.reduce((a, s) => a + s[1] * s[2], 0) / time : 0;
    if (avg < LOCK_MIN_W) { toast(t('lock.low', { w: LOCK_MIN_W })); return; }
    const [lo, hi] = this.range();
    this.on = true; this.w = clamp(Math.round(avg / LOCK_STEP_W) * LOCK_STEP_W, lo, hi);
    Trainer.last = -10; renderLock(); toast(t('lock.onSaid', { w: this.w }));
  },
  step(k) {
    if (!this.on) return;
    const [lo, hi] = this.range();
    this.w = clamp(this.w + k * LOCK_STEP_W, lo, hi);
    Trainer.last = -10; renderLock();
  },
  // let go; the power ridden kept, for a lock pressed again at once -- old seconds fall out of the average by their time
  off() { this.on = false; Trainer.last = -10; renderLock(); },
  // whether the trainer holds a power this frame (js/loop.js) -- not on a workout's step of no power, where it rides the
  // grade, nor while the trainer is away (review, 2026-12-16)
  holds(on) { this.holding = on; },
  // how it keeps it, as the HUD shows the power and the cadence (js/hud.js): nothing while it holds none, else as a
  // workout's figures against their target -- the power within 5 % and 10 %, at least 5 and 10 W (js/workout.js
  // powerOnTarget), and a workout's step's cadence within 5 and 10 rpm where a cadence is read, the worse of the two
  // (the maintainer, 2026-12-17): with none read the plate stayed red through the step (review)
  // the same for a member who may watch the rider (js/watch.js hudSent): holdOf, the plate's colour
  holdOf(P, cad) {
    if (!this.holding) return '';
    const w = this.held(), s = rideMode === 'plan' ? Work.steps[Math.max(Work.idx, 0)] : null;
    let state = powerOnTarget(P, w);
    if (s && s.cad && cad != null) { const c = onTarget(Math.round(cad), s.cad, 5, 10); if (HOLD_RANK.indexOf(c) > HOLD_RANK.indexOf(state)) state = c; }
    return state;
  },
  keeps(P, cad) {
    const state = this.holdOf(P, cad);
    if (state !== this.hold) { this.hold = state; $('#vPower').closest('.pbox').dataset.hold = state; }
  },
  // a ride's start and its end: nothing of the last ride's power kept, and a workout's lock shut again
  reset() { this.seen = []; this.plan = true; this.holding = false; this.keeps(0, 0); this.off(); },
};
// the rider's trainer away for a moment, on its way back (bluetooth.js onDisc): the lock waits for it, as a workout's ERG
// does -- dropped then, the trainer came back riding the grade with nothing said (review, 2026-12-16)
function trainerAway() { const d = Sensors.trainer(); return !!d && (d.status === 'reconnecting' || d.status === 'connecting'); }
// a press while it is away is said, not lost without a word (review, 2026-12-17)
function sayAway() { if (trainerAway()) toast(t('dev.lost', { name: Sensors.trainer().name }), 3.5); }
// the lock over the power's plate wherever a trainer holds a power, and while it is away a moment on its way back -- the
// lock keeps its place then, in a workout as in a ride: the HUD jumped 50 px and back (review, 2026-12-16) -- but only a
// trainer that held a power when last online: one that holds none showed a lock it never had at every dropout, the
// plates moving for it (review, 2026-12-17); the plate's figures keep its room from a ride's countdown on, so that they
// stay put when it shows at the start; and while it holds in a ride free or together, the power held and its steps in a
// line under the plate
// What the power's plate shows of the lock, as renderLock draws it and a member who may watch the rider is sent it
// (js/watch.js hudSent): the lock's room kept, the lock shown, shut
function lockLook() {
  const plan = PowerLock.planHere(), where = PowerLock.where(), may = trainerAway() ? PowerLock.could : Trainer.canErg();
  const room = plan || ((phase === 'race' || phase === 'countdown') && PowerLock.freeRide());
  return { plan, where, may, room: room && may, shown: (plan || where) && may, shut: plan ? PowerLock.plan : PowerLock.on };
}
function renderLock() {
  if (!trainerAway()) PowerLock.could = Trainer.canErg();
  const { plan, where, may } = lockLook();
  if (PowerLock.on && (!where || !may)) {
    PowerLock.on = false; Trainer.last = -10;
    if (where) toast(t('lock.lost')); // the trainer back holds no power: said, not dropped unseen
  }
  const on = PowerLock.on, btn = $('#btnLock'), plate = $('#vPower').closest('.pbox'), { room, shown, shut } = lockLook();
  plate.classList.toggle('lockable', room); plate.classList.toggle('lockshown', shown); plate.classList.toggle('shut', shut);
  btn.classList.toggle('hidden', !shown);
  btn.setAttribute('aria-pressed', shut ? 'true' : 'false');
  // what it does; whether it holds, aria-pressed says, and the power held is the line's under the plate
  btn.setAttribute('aria-label', plan ? t('lock.plan') : t('lock.on'));
  $('#lockW').textContent = on ? PowerLock.w + ' ' + t('u.w') : '';
  $('#lockRow').classList.toggle('hidden', !on);
  placeSteps();
}
// the power held and its steps right under the power's plate, their middle under its middle as far as their line allows
// (on a phone they are wider than the plate)
function placeSteps() {
  const row = $('#lockRow');
  if (row.classList.contains('hidden')) return;
  const plate = $('#vPower').closest('.pbox').getBoundingClientRect(), line = row.getBoundingClientRect();
  const wide = row.lastElementChild.getBoundingClientRect().right - row.firstElementChild.getBoundingClientRect().left;
  row.style.paddingLeft = clamp(plate.left + (plate.width - wide) / 2 - line.left, 0, Math.max(0, line.width - wide)) + 'px';
}
new ResizeObserver(placeSteps).observe($('#vPower').closest('.pbox'));
// a double click's second press is not a second press of the lock: in the app one on the plate let go at once what its
// first had locked (review, 2026-12-17); a key's press (detail 0) is one
$('#btnLock').onclick = e => { if (e.detail < 2) PowerLock.toggle(); };
$('#lockDown').onclick = () => PowerLock.step(-1);
$('#lockUp').onclick = () => PowerLock.step(1);
