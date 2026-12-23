'use strict';
/* ---------------- Watching another rider through their eyes (specs/715-watching-riders) ----------------
   The site names, of each rider beside a member (/presence), whether the member may watch them: an event's author its
   ride's riders, a ride's host theirs, an admin anyone. Such a rider's row in the table of riders nearby is a button:
   pressed, the camera, the HUD and what is counted from the rider -- the riders drawn, the name tags, the sounds of the
   place -- are that rider's, the "rider in view", while the watcher's own ride goes on as it was, its controls put
   away (the maintainer, 2026-12-22: "watching only"). A line under the figures says whom, with "Back to me"; the
   watcher's own row goes back too, and so does the watched rider going -- their state not come for WATCH_LOST_S, grey,
   gone from the road -- or the watcher's own ride ending. */
const WATCH_LOST_S = 6;
// a rider pressed whose HUD the site has not answered with by then is watched without it, as an older page's
const WATCH_WAIT_MS = 3000;
const Watch = {
  who: null, // the remote rider watched (a record of `bots`), or null
  // the rider pressed and asked for (ask): watched once the site answers a call naming them, their HUD with it
  asked: null, askedAt: 0, keyed: false,
  // the words a watched rider's workout plate has shown, for its room (js/workout.js drawPlan): it widens as their steps
  // come, never narrows, so the plates beside it stay put
  room: null,
  // A press (pressRow): the site gives a rider's HUD to the member who names them watched alone (review), so it is
  // asked at once, and the camera and the HUD go over to them together once its answer comes -- shown before it, the
  // HUD stood as an older page's for a second or two, and moved as their own came (review). With no site to ask --
  // the page riding alone, its riders the tests' -- at once; one whose answer does not come, after WATCH_WAIT_MS
  ask(b, keyed) {
    // the rider asked for pressed again waits no longer: the time it waits at most runs from the first press (review)
    if (!b || !b.remote || !b.watchable || b === this.who || b === this.asked) return;
    this.keyed = !!keyed;
    if (MP.status !== 'on') { this.start(b); return; }
    // a HUD kept of them from an earlier watching is old: theirs comes with the answer, or none after WATCH_WAIT_MS
    b.hud = null; this.asked = b; this.askedAt = performance.now();
    if (MP.busy) MP.askAgain = true; else mpSchedule(0); // a call under way named whom it named: the next one at once
  },
  // the site's answer to a call that named `named` (js/group-ride.js mpPoll): the rider asked for, their HUD with it --
  // none from a page too old to send one
  answered(named) { if (this.asked && named === this.asked.uid) this.start(this.asked); },
  start(b) {
    this.asked = null;
    if (!b || !b.remote || !b.watchable || b === this.who) return;
    ghostLook(this.who, true); ghostLook(b, false);
    this.who = b; this.room = { title: new Set(), sub: new Set(), cad: new Set() }; planListIdx = -2;
    $('#watchWho').textContent = t('watch.who', { name: b.name });
    this.shown(true);
    if (this.keyed) $('#watchBack').focus(); // pressed by the keyboard: the focus where the next press is (keyedOn)
    this.keyed = false;
  },
  // back to the watcher's own rider; `lost`: the watched one went, and the page says so
  stop(lost) {
    const b = this.who;
    this.asked = null;
    if (!b) return;
    this.who = null;
    ghostLook(b, true);
    this.shown(false);
    updateModeUI(); // the power's unit as the watcher's own devices give it: demo, measured or reckoned
    // the watcher's own workout, lock and its colour where the rider watched had theirs (js/hud.js watchedHUD)
    ownPlanShown(); PowerLock.hold = null; renderLock();
    // the own figures' means over the last seconds begun anew: they took no figure while another's were shown, and the
    // last one from before watching stood for the whole time watched (review; js/bluetooth.js Shown)
    Shown.past.clear();
    if (lost) toast(t('watch.lost', { name: b.name }), 4);
  },
  // the HUD as the rider in view's, the camera put on them at once: a cut, not a flight across the route
  shown(on) {
    $('#hud').classList.toggle('watching', on); $('#watchBar').classList.toggle('hidden', !on);
    cam.from = null; cam.init = false; cam.cinit = false;
  },
  // each time the HUD is drawn: a ride over; a watched rider whose state stopped coming, turned grey or gone, said so --
  // asked first: the site names a grey rider not to be watched too, and the word went unsaid (review); then one the site
  // no longer lets the member watch -- asked at each answer, not at the press alone (review)
  check() {
    const a = this.asked;
    // the rider asked for gone, no longer to be watched, or the ride over: asked no more; their answer late: watched
    if (a && ((phase !== 'race' && phase !== 'countdown') || !bots.includes(a) || a.away || !a.watchable)) this.asked = null;
    else if (a && performance.now() - this.askedAt > WATCH_WAIT_MS) this.start(a);
    const b = this.who;
    if (!b) return;
    if (phase !== 'race' && phase !== 'countdown') { this.stop(false); return; }
    if (!bots.includes(b) || b.away || (performance.now() - b.sampleT) / 1000 > WATCH_LOST_S) { this.stop(true); return; }
    if (!b.watchable) this.stop(false);
  },
};
// A time trial's others drawn as ghosts (js/group-ride.js ghostModel): the one watched is drawn whole while watched, as
// one's own figure is -- through their eyes they are the rider, and see-through before the camera they read as nobody
// (review); back to a ghost as watching ends
function ghostLook(b, ghost) {
  const m = b && b.ghost && riderModels.get(b);
  if (!m) return;
  m.g.traverse(o => {
    if (!o.isMesh) return;
    o.material.transparent = ghost; o.material.opacity = ghost ? GHOST_OPACITY : 1; o.material.depthWrite = !ghost; o.material.needsUpdate = true;
  });
}
// a watched rider's workout as their page sends it (planSent), for drawPlan; none where the step ridden is not among the
// steps sent
function watchedPlan(p) {
  if (!p || !Array.isArray(p.steps) || !p.steps[p.i - p.base]) return null;
  return { own: false, who: Watch.who.uid, room: Watch.room, steps: p.steps, base: p.base, i: p.i, n: p.n, w: p.target_w,
    left: p.left_s, sd: p.sd, st: p.st, erg: p.erg, remaining: p.remaining_s, more: p.more, progress: p.progress,
    zone: p.zone_pct, aims: p.aims, asks: p.asks, named: p.named, over: !!p.over };
}
// the rider the camera rides with and the HUD shows: the one watched, else the page's own
const inView = () => Watch.who || me;
// their figure: what the desktop app lays round the rider -- the sun's shadows, the far ridges' shade -- is laid round
// it (desktop/page/post.js, farsun.js); round one's own, the scene round the rider watched had no shadows (review)
const figureInView = () => (Watch.who && riderModels.get(Watch.who)) || playerAvatar;
// A row of the table pressed (js/hud.js drawBoard): a rider the member may watch, or their own row while watching
function pressRow(uid, keyed) {
  if (uid === 'me') Watch.stop(false);
  else Watch.ask(bots.find(b => b.remote && String(b.uid) === uid), keyed);
}
// By the pointer: the rider the press began on, as it is let go anywhere over the table -- the rows are sorted anew ten
// times a second, and the row let go of may hold another rider by then (review), or no button at all, the press lost
// (review). It leaves no focus on the row: Space pauses the ride (js/events.js), and on a focused row it pressed it again
let pressedOn = null;
$('#boardList').addEventListener('pointerdown', e => {
  const row = e.button === 0 && e.target.closest('button[data-uid]');
  pressedOn = row ? row.dataset.uid : null;
});
// the row a press began on keeps no focus, whatever became of the press: let go off the table it stayed in focus, and
// Space, the pause, pressed it (review)
const unfocusRows = () => { const held = document.activeElement; if (held && held.closest && held.closest('#boardList')) held.blur(); };
// heard on the page: a row become one to read lets the pointer through to the scene, where the press was let go
document.addEventListener('pointerup', e => {
  const uid = pressedOn;
  pressedOn = null;
  if (uid == null) return;
  unfocusRows();
  if (e.button !== 0) return;
  const box = $('#board').getBoundingClientRect();
  if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) return; // let go off it
  pressRow(uid);
});
// a touch the browser took for a pan is no press: kept, a later letting go over the table watched its rider (review)
document.addEventListener('pointercancel', () => { if (pressedOn == null) return; pressedOn = null; unfocusRows(); });
// By the keyboard -- a click no pointer made: the row in focus, and the focus led on after it (keyedOn)
$('#boardList').addEventListener('click', e => {
  const row = e.target.closest('button[data-uid]');
  if (!row || e.detail) return;
  const was = Watch.who;
  pressRow(row.dataset.uid, true);
  keyedOn(was);
});
$('#watchBack').addEventListener('click', e => {
  const was = Watch.who;
  if (e.detail) e.currentTarget.blur();
  Watch.stop(false);
  if (!e.detail) keyedOn(was);
});
// A press by the keyboard leaves the focus where the next one is (review): on "Back to me" once watching; once back, on
// the row of the rider watched, a button again -- the table drawn at once for it. The row pressed became a row to read
// and "Back to me" was put away: the focus fell to the page each time
function keyedOn(was) {
  if (Watch.asked) return; // its answer to come: Watch.start leads the focus on then
  if (Watch.who) { $('#watchBack').focus(); return; }
  drawBoard(MP.lastInp || readInput());
  const row = was && $('#boardList button[data-uid="' + was.uid + '"]');
  if (row) row.focus();
}

// What this rider's HUD shows beyond the riders table's figures, sent with their presence for a member who may watch
// them (specs/715-watching-riders; the site gives it to such a member alone, the pulse's zone only where the pulse goes):
// the ride's time and climbing, the pulse's zone, the gear ridden, the lock, the ride's average power
// and a workout's step. Each within the site's bounds (api/endpoints/virtual_ride.py Watched): past one, the site drops
// the whole of it
const WATCH_STEPS = 12; // a workout's steps sent: the dozen its list shows, from three before the one ridden
const sentInt = (v, hi, lo = 0) => (v == null || !isFinite(v) ? null : Math.round(clamp(v, lo, hi)));
const sentTenth = (v, hi) => Math.round(clamp(v || 0, 0, hi) * 10) / 10;
function hudSent(inp) {
  const st = me.stats, hr = Sensors.hr(), look = lockLook();
  return {
    ride_s: sentTenth(raceT, 7 * 86400), gain_m: sentInt(st.gain || 0, 100000), hr_zone: hr ? hrZone(hr) : null,
    hr_strap: Sensors.reading('hr') != null, // its plate kept while a strap is on, as one's own (js/hud.js)
    // the lock as their plate shows it -- its room, open or shut --, the power a ride's lock holds under it, and how
    // the trainer keeps the power held, the plate's colour (js/lock.js)
    gear: gearSent(), lock: !look.room ? '' : !look.shown ? 'room' : look.shut ? 'shut' : 'open',
    lock_w: PowerLock.on ? sentInt(PowerLock.w, 3000) : null, hold: PowerLock.holdOf(inp.P || 0, inp.cad),
    // a workout's, over too: their own page keeps its list as it ended (review)
    avg_w: st.t > 10 ? sentInt(st.sumP / st.t, 3000) : null, plan: rideMode === 'plan' && Work.steps.length ? planSent() : null
  };
}
// the gear ridden, as the HUD says it: a shifter's, or the page's own where the trainer rides by its gears -- [front,
// its teeth, rear, its teeth] on the rider's own bike, 0 for what is unknown, all of it while a shifter tells none yet
// (its plate a dash, as one's own: review); none else
function gearSent() {
  const own = () => [gearF, gearTeeth(gearF, gearR)[0], gearR, gearTeeth(gearF, gearR)[1]];
  const g = shifterTells() ? gearOfPoint() : Sensors.mode() === 'cadence' ? own() : shifterGear() ? [0, 0, 0, 0] : null;
  return g && g.map(x => sentInt(x || 0, 99));
}
// the workout's step under way and the dozen steps around it (js/workout.js drawPlan), each step with what its plate and
// its list say of it: its own name cut to the site's 80 letters -- letters, not UTF-16 halves: an emoji cut in two left
// a half the site refuses, and the whole HUD with it (review) --, a part the page names
function planSent() {
  const i = Math.max(Work.idx, 0), base = Math.max(0, i - 3), done = Work.ss[i];
  const step = s => {
    const o = { min: s.min != null ? clamp(s.min, 0, 1440) : null, dist_m: s.dist_m != null ? clamp(s.dist_m, 0, 1e6) : null,
      w: sentInt(s.w, 3000), w2: sentInt(s.w2, 3000), w_lo: sentInt(s.w_lo, 3000), w_hi: sentInt(s.w_hi, 3000),
      cad: sentInt(s.cad, 250), cad_hi: sentInt(s.cad_hi, 250), hr: s.hr ? sentInt(s.hr, 250, 20) : null,
      hr_hi: s.hr_hi ? sentInt(s.hr_hi, 250, 20) : null, name: Array.from(String(s.name || '')).slice(0, 80).join(''), role: ROLE_WORDS[s.role] ? s.role : '' };
    if (s.f != null) Object.assign(o, { f: sentInt(s.f, 9, 1), r: sentInt(s.r, 20, 1), teeth: gearTeeth(s.f, s.r).map(x => sentInt(x, 99, 1)) });
    if (o.min != null) o.min = Math.round(o.min * 1000) / 1000;
    Object.keys(o).forEach(key => { if (o[key] == null || o[key] === '') delete o[key]; }); // the site's own defaults
    return o;
  };
  return {
    named: Work.name != null, over: !Work.active, i: Math.min(i, 10000), n: clamp(Work.steps.length, 1, 10000), base: Math.min(base, 10000),
    steps: Work.steps.slice(base, base + WATCH_STEPS).map(step), target_w: sentInt(Work.target(), 3000),
    left_s: Work.left() == null ? null : sentTenth(Work.left(), 86400), sd: sentTenth(Work.idx < 0 ? 0 : Work.sd, 1e6),
    st: sentTenth(Work.idx < 0 ? 0 : Work.st, 86400), started: Work.idx >= 0, erg: Trainer.held != null,
    remaining_s: sentTenth(Work.remaining(), 7 * 86400), more: Work.untimedAhead(), progress: Math.round(clamp(Work.progress(), 0, 1) * 1000) / 1000,
    zone_pct: sentInt(zonePct(Work.ss), 100), aims: aimsAt(Work.steps), asks: Work.steps.some(x => asksLine(x)),
    avg_cad: done && done.n > 3 ? sentInt(done.sumCad / done.n, 250) : null
  };
}
