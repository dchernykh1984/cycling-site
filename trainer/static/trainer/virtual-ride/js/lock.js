'use strict';
/* ---------------- The power held (the maintainer, 2026-12-16) ---------------- */
// A lock under the ride's power, as Zwift's Watt Lock: in a ride free or together, on a trainer that holds a power
// (ERG), pressed it has the trainer hold the power ridden -- its last 3 s' average, in 5 W, within what the trainer
// holds -- whatever the road; - and + move it 5 W, and pressed again the trainer rides the road again. Stopped, the
// trainer lets go and takes the power back once the rider pedals, as a workout's ERG does (ErgRest). Races, time trials
// and workouts have none: a race is ridden on the road, a workout holds its own steps. The lock waits through a
// trainer's dropout; it goes with its ride, and with a trainer back that holds no power, which is said.
const LOCK_AVG_S = 3, LOCK_STEP_W = 5, LOCK_MIN_W = 50, LOCK_MAX_W = 2000;
const PowerLock = {
  on: false, w: 0, seen: [],
  // the ride's power step by step, each its seconds, its last seconds kept for the average: a frame's or a hidden
  // page's tick each count for their time, not one apiece (review, 2026-12-16)
  feed(t, P, dt) {
    this.seen.push([t, P, dt]);
    while (t - this.seen[0][0] > LOCK_AVG_S) this.seen.shift();
  },
  // a ride under way, free or together; its countdown keeps no power to hold yet (review)
  where() { return phase === 'race' && (rideTogether() || (!groupRide && rideMode === 'free')); },
  // the watts a trainer holds, within the lock's own bounds: one that holds 1200 W at most is not shown 1300 held
  range() {
    const d = Sensors.trainer(), r = (d && d.ergRange) || [0, LOCK_MAX_W];
    return [Math.max(LOCK_MIN_W, r[0]), Math.min(LOCK_MAX_W, r[1])];
  },
  toggle() {
    if (this.on) { this.off(); toast(t('lock.offSaid')); return; }
    if (!this.where() || !Trainer.canErg()) return;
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
  // a ride's start and its end: nothing of the last ride's power kept
  reset() { this.seen = []; this.off(); },
};
// the rider's trainer away for a moment, on its way back (bluetooth.js onDisc): the lock waits for it, as a workout's ERG
// does -- dropped then, the trainer came back riding the grade with nothing said (review, 2026-12-16)
function trainerAway() { const d = Sensors.trainer(); return !!d && (d.status === 'reconnecting' || d.status === 'connecting'); }
// the lock's row under the readings, a line of its own: on a phone the power's plate had no room for it (review); the
// lock in its middle, the power held on it and its steps either side while it holds
function renderLock() {
  const where = PowerLock.where(), can = Trainer.canErg();
  if (PowerLock.on && (!where || (!can && !trainerAway()))) {
    PowerLock.on = false; Trainer.last = -10;
    if (where) toast(t('lock.lost')); // the trainer back holds no power: said, not dropped unseen
  }
  const on = PowerLock.on, btn = $('#btnLock'), held = on ? PowerLock.w + ' ' + t('u.w') : '';
  $('#lockRow').classList.toggle('hidden', !(where && (can || on)));
  btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  // the words on it first, then what it does; whether it holds, aria-pressed says
  btn.setAttribute('aria-label', on ? held + ', ' + t('lock.on') : t('lock.on'));
  $('#lockW').textContent = held;
  $('#lockDown').classList.toggle('hidden', !on); $('#lockUp').classList.toggle('hidden', !on);
  $('#vPower').closest('.pbox').classList.toggle('held', on);
}
$('#btnLock').onclick = () => PowerLock.toggle();
$('#lockDown').onclick = () => PowerLock.step(-1);
$('#lockUp').onclick = () => PowerLock.step(1);
