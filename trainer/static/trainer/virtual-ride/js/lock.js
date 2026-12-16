'use strict';
/* ---------------- The power held (the maintainer, 2026-12-16) ---------------- */
// A lock beside the ride's power, as Zwift's Watt Lock: in a ride free or together, on a trainer that holds a power
// (ERG), pressed it has the trainer hold the power ridden -- its last 3 s' average, in 5 W -- whatever the road; - and +
// move it 5 W, and pressed again the trainer rides the road again. Stopped, the trainer lets go and takes the power back
// once the rider pedals, as a workout's ERG does (ErgRest). Races, time trials and workouts have none: a race is ridden
// on the road, a workout holds its own steps. The lock goes with its ride, and with a trainer that can no longer hold.
const LOCK_AVG_S = 3, LOCK_STEP_W = 5, LOCK_MIN_W = 50, LOCK_MAX_W = 2000;
const PowerLock = {
  on: false, w: 0, seen: [],
  // the ride's power frame by frame, its last seconds kept for the average
  feed(t, P) {
    this.seen.push([t, P]);
    while (t - this.seen[0][0] > LOCK_AVG_S) this.seen.shift();
  },
  allowed() {
    return (phase === 'race' || phase === 'countdown') && Trainer.canErg() && (rideTogether() || (!groupRide && rideMode === 'free'));
  },
  toggle() {
    if (this.on) { this.off(); toast(t('lock.offSaid')); return; }
    if (!this.allowed()) return;
    const avg = this.seen.length ? this.seen.reduce((a, s) => a + s[1], 0) / this.seen.length : 0;
    if (avg < LOCK_MIN_W) { toast(t('lock.low', { w: LOCK_MIN_W })); return; }
    this.on = true; this.w = clamp(Math.round(avg / LOCK_STEP_W) * LOCK_STEP_W, LOCK_MIN_W, LOCK_MAX_W);
    Trainer.last = -10; renderLock(); toast(t('lock.onSaid', { w: this.w }));
  },
  step(k) {
    if (!this.on) return;
    this.w = clamp(this.w + k * LOCK_STEP_W, LOCK_MIN_W, LOCK_MAX_W);
    Trainer.last = -10; renderLock();
  },
  off() { this.on = false; this.seen = []; Trainer.last = -10; renderLock(); },
};
// the lock's row under the power: shown where it may hold, its steps and the power held beside it while it does
function renderLock() {
  const shown = PowerLock.allowed();
  if (!shown && PowerLock.on) { PowerLock.on = false; Trainer.last = -10; } // its ride gone, or its trainer
  const on = PowerLock.on, btn = $('#btnLock');
  $('#lockRow').classList.toggle('hidden', !shown);
  btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  btn.setAttribute('aria-label', on ? t('lock.held', { w: PowerLock.w }) : t('lock.on'));
  $('#lockW').textContent = on ? PowerLock.w + ' ' + t('u.w') : '';
  $('#lockDown').classList.toggle('hidden', !on); $('#lockUp').classList.toggle('hidden', !on);
  $('#btnLock').closest('.pbox').classList.toggle('held', on);
}
$('#btnLock').onclick = () => PowerLock.toggle();
$('#lockDown').onclick = () => PowerLock.step(-1);
$('#lockUp').onclick = () => PowerLock.step(1);
