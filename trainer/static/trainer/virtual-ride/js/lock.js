'use strict';
/* ---------------- The power held (the maintainer, 2026-12-16) ---------------- */
// One lock under the ride's power for every power a trainer holds (ERG):
// - in a ride free or together, pressed it has the trainer hold the power ridden -- its last 3 s' average, in 5 W, from
//   20 W (a child rides at some 40 W; the maintainer, 2026-12-16), within what the trainer holds -- whatever the road;
//   - and + move it 5 W, and pressed again the trainer rides the road again;
// - in a workout of power steps it is the workout's ERG: shut at every workout's start, whatever the last one ended
//   with -- the trainer holds each step's power --, open the rider holds it, the trainer on the road's grade.
// Stopped, the trainer lets go and takes the power back once the rider pedals (ErgRest). Races and time trials have
// none: a race is ridden on the road. The lock waits through a trainer's dropout; it goes with its ride, and with a
// trainer back that holds no power, which is said.
const LOCK_AVG_S = 3, LOCK_STEP_W = 5, LOCK_MIN_W = 20, LOCK_MAX_W = 2000;
const PowerLock = {
  on: false, w: 0, seen: [], plan: true, holding: false,
  // the ride's power step by step, each its seconds, its last seconds kept for the average: a frame's or a hidden
  // page's tick each count for their time, not one apiece (review, 2026-12-16)
  feed(t, P, dt) {
    this.seen.push([t, P, dt]);
    while (t - this.seen[0][0] > LOCK_AVG_S) this.seen.shift();
  },
  // a ride under way, free or together; its countdown keeps no power to hold yet (review)
  where() { return phase === 'race' && (rideTogether() || (!groupRide && rideMode === 'free')); },
  // a workout of power steps, from its countdown on: a group ride is never one (race.js: its rideMode is 'race')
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
      if (!Trainer.canErg()) return;
      this.plan = !this.plan; Trainer.last = -10; renderLock(); toast(this.plan ? t('erg.on') : t('erg.off'), 3);
      return;
    }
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
  // whether the trainer holds a power this frame (js/loop.js): the plate's ring says so -- not on a workout's step of no
  // power, where it rides the grade, nor while the trainer is away (review, 2026-12-16)
  holds(on) { if (on !== this.holding) { this.holding = on; renderLock(); } },
  // a ride's start and its end: nothing of the last ride's power kept, and a workout's lock shut again
  reset() { this.seen = []; this.plan = true; this.off(); },
};
// the rider's trainer away for a moment, on its way back (bluetooth.js onDisc): the lock waits for it, as a workout's ERG
// does -- dropped then, the trainer came back riding the grade with nothing said (review, 2026-12-16)
function trainerAway() { const d = Sensors.trainer(); return !!d && (d.status === 'reconnecting' || d.status === 'connecting'); }
// the lock's row under the readings, a line of its own: on a phone the power's plate had no room for it (review); the
// lock in its middle, and in a ride free or together the power held on it and its steps either side while it holds
function renderLock() {
  const plan = PowerLock.planHere(), where = PowerLock.where(), can = Trainer.canErg();
  if (PowerLock.on && (!where || (!can && !trainerAway()))) {
    PowerLock.on = false; Trainer.last = -10;
    if (where) toast(t('lock.lost')); // the trainer back holds no power: said, not dropped unseen
  }
  const on = PowerLock.on, shut = plan ? PowerLock.plan : on, btn = $('#btnLock'), held = on ? PowerLock.w + ' ' + t('u.w') : '';
  // a trainer away for a moment keeps the row where it was, in a workout as in a ride: the HUD jumped 50 px and back
  const away = trainerAway();
  $('#lockRow').classList.toggle('hidden', !(plan ? can || away : where && (can || on)));
  btn.setAttribute('aria-pressed', shut ? 'true' : 'false');
  // the words on it first, then what it does; whether it holds, aria-pressed says
  btn.setAttribute('aria-label', plan ? t('lock.plan') : on ? held + ', ' + t('lock.on') : t('lock.on'));
  $('#lockW').textContent = held;
  $('#lockDown').classList.toggle('hidden', !on); $('#lockUp').classList.toggle('hidden', !on);
  $('#vPower').closest('.pbox').classList.toggle('held', PowerLock.holding);
}
$('#btnLock').onclick = () => PowerLock.toggle();
$('#lockDown').onclick = () => PowerLock.step(-1);
$('#lockUp').onclick = () => PowerLock.step(1);
