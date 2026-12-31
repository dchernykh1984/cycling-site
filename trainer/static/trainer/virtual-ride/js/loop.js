'use strict';
/* ---------------- Главный цикл ---------------- */
// Each frame the ride takes its step (js/ride.js) and the trainer is told the grade; then the scene and
// the HUD are drawn from the ride's state. The drawing writes nothing the ride reads: only the turn of
// the pedals (a rider's phase), which nothing but the drawing uses.
let last = performance.now(), clockT = 0;
// the real clock as the last step read it: a system asleep -- the lid closed -- may stop the page's own clock with it
// (macOS's does), and only the real one shows the sleep then; a minute and more of it counts (review, 2026-12-05) --
// none where a test drives the page's clock itself (tests/e2e/test_virtual_ride.py _trainer_in_its_menu)
let lastWall = Date.now(), asleepS = 60;
// how long a lap's number is said, and until when it last was -- longer under a lap's result
const LAP_SAID_S = 2.5;
let lapSaidTo = -Infinity;
// when the sight said last is over, and those whose words still wait their turn (saySights), each with its pass
let sightSaidTo = -Infinity, sightsDue = [];
// how long the words of a browser that froze are said, and until when they last were
const FROZEN_SAID_S = 6;
let frozenSaidTo = -Infinity;
Object.assign(rideHooks, {
  // the pause stays open over a group's start, which it does not stop: its Save comes alive with it
  go: () => { updateModeUI(); pauseButtons(); },
  lap: n => {
    // the member's own lap is not said over another's ride: read there as the watched rider's (js/watch.js; review)
    if (Watch.who) return;
    // a lap's own window said its result in this step: the new lap's number said under it, not in its place (task 26),
    // and a sight waits for both (review)
    const el = $('#toast'), along = Segs.saidAt === raceT && el.classList.contains('show'), said = t('hud.lapToast', { n });
    lapSaidTo = clockT + (along ? SEG_SAID_S : LAP_SAID_S);
    toast(along ? el.textContent + '\n' + said : said, along ? SEG_SAID_S : LAP_SAID_S);
  },
  // a sight, or a kids' map's plate, come up to: s metres along the lap
  sight: l => { sightsDue.push({ l, pass: sightNext(world.T, l, me.s).pass }); },
  finish: () => finishRace(),
  crossing: (point, last, ago) => mpCrossing(point, last, ago),
  control: (i, s, ago) => controlPassed(i, s, ago),
  // and a kids' map's stars and plates (js/fairy.js)
  moved: (from, to, dt, inp) => { Segs.step(from, to, dt, inp); if (world.fair) fairyRidden(world, from, to); },
  planStep: (i, s, shifted) => { if (shifted) updateModeUI(); toast(s.f != null ? t('plan.stepToast', { n: i + 1, g: gearLabel(s.f, s.r), c: ranged(s.cad, s.cad_hi) }) : t('plan.stepToastW', { n: i + 1, what: stepWhat(s) }), 5); },
  planSoon: s => toast(s.f != null ? t('plan.soon', { g: gearLabel(s.f, s.r), c: ranged(s.cad, s.cad_hi) }) : t('plan.soonW', { what: stepWhat(s) }), 4),
  planCue: text => toast(text, 6),
  planDone: () => planOver()
});
// what a sight is told of with: where it stands, as the rider comes to it
function sightWords(l) {
  const name = l.name;
  return l.said === 'ahead' ? t('sight.ahead', { name }) : l.said === 'mountains' ? t('sight.mountains', { name })
    : l.side === 'right' ? t('sight.right', { name }) : t('sight.left', { name });
}
// The sights come up to, said one at a time, and only while their words can stand to their end: after a lap's number, the
// sight before, a frozen browser's words and a race's last ones, never right before a line, whose own words would take
// their place. Asked at every step, by the ride's clock: by a timer's, words said late were cut by a sight put off till
// before they came (review). One passed meanwhile is told a lap on; none is said over another's ride (js/watch.js), a
// pause or the results
function saySights() {
  if (phase !== 'race') sightsDue = [];
  sightsDue = sightsDue.filter(due => sightNext(world.T, due.l, me.s).pass === due.pass);
  if (!sightsDue.length || Watch.who || clockT < Math.max(lapSaidTo, sightSaidTo, frozenSaidTo)) return;
  // a race's finish, and the line a race of several laps says each of them at
  const lines = [world.FIN, world.S0 - (world.finBack || 0)].map(s => sightNext(world.T, { s }, me.s).left);
  if (Math.min(...lines) < me.v * SIGHT_SAID_S) return;
  toast(sightWords(sightsDue.shift().l), SIGHT_SAID_S);
  sightSaidTo = clockT + SIGHT_SAID_S;
}
// The ride's own step, seen or not (tmp/tasks.txt task 2: another app over the screen stopped the ride, its rider 30 s
// behind the group): its devices read, its road and time ridden, its trainer told the road, its track written. A frame
// takes it before drawing; a hidden page's ticks take it alone (hiddenTicks). Answers what the drawing needs, or null.
function rideStep(now) {
  const wall = Date.now(), slept = (wall - lastWall - (now - last)) / 1000;
  // never back by a frame that began before the last step: Chromium gives the first one after a world was built the
  // time before it, and the next counted the build as the countdown's, or as a frozen browser's
  const gap = Math.max(0, (now - last) / 1000 + (slept > asleepS ? slept : 0)); last = Math.max(last, now); lastWall = wall; clockT += gap;
  // frozen on a ride's line too: a start passed meanwhile finds its rider there, not ridden off on the gap's seconds
  const frozen = paused, stood = (phase === 'race' || phase === 'countdown') && !!world && !frozen && gap > FROZEN_S;
  const dt = stood ? 0 : Math.min(gap, FROZEN_S);
  Sensors.tick(now);
  // the strap's RR intervals belong to the ride while it is under way: those of the menu and the countdown go
  if (phase !== 'race' && Sensors.takeRR) Sensors.takeRR();
  showNoRR();
  // на странице настроек 3D-сцену не рисуем; a smart trainer is let go back to a flat road, not left holding a workout's power
  if (phase === 'menu') { askHrMax(); Trainer.update(clockT, 0, me, null); return { dt, menu: true }; }
  if (!world) return null;
  if (stood) standStill(gap);
  if (phase === 'race' && frozen) pausedT += gap; // a pause: out of the ride's own time, in its track's
  const T = world.T, grade = gradeAt(T, me.s);
  // The devices as they read now, a pause's time too: the ride stands on it -- nothing ridden, nothing written --, and
  // its plates still show what the pedals, the meter and the strap give (the maintainer, 2026-12-12: a pause showed
  // zeros beside the step's last average). Only the demo, which rides by itself, stands with the ride
  const read = readInput(), still = { P: 0, cad: 0, mode: 'demo' };
  const inp = frozen ? still : read, shown = frozen && read.mode !== 'demo' ? read : inp;
  if (!frozen) { advanceRide(dt, inp, clockT); showCount(); saySights(); }
  // the strap's RR intervals since the last step, kept once: kept in each of its 50 ms steps, a hidden page's every tick
  // wrote them two or three times; and a pause's too -- its track keeps the pause, and the beats laid end to end in the
  // FIT file came short of it after one (review, 2026-12-05)
  if (phase === 'race') keepRR(me, read.rr);
  // a ride or race together's time is the real time from its start, whatever its page went through: everyone's
  if (groupRide && phase === 'race') raceT = (Date.now() - groupRide.startAt) / 1000;
  // the grade, or the power the lock holds -- a workout's step's, or the power locked in a ride free or together
  // (js/lock.js; Trainer holds it on a trainer that can); a rider who
  // stopped, or is not yet off, a flat road instead of that power (ErgRest)
  const riding = phase === 'race' && !frozen; ErgRest.update(inp, dt, riding);
  if (riding) PowerLock.feed(clockT, inp.P, dt); // the power ridden, for the lock to hold (js/lock.js)
  const w = riding ? PowerLock.held() : null, rest = w != null && Trainer.canErg() && ErgRest.off;
  // the lock's colour only while the trainer holds: grey while it has let a stopped rider go -- red said it held badly
  // what it held not at all (review, 2026-12-17)
  PowerLock.holds(w != null && Trainer.canErg() && !rest);
  if (riding) ErgMatch.update(clockT); // how the trainer's power stands to the ride's, for ERG by the ride's power
  Trainer.update(clockT, riding && !rest ? grade * 100 : 0, me, rest || w == null ? null : ErgMatch.told(w));
  MP.lastInp = inp;
  return { dt, inp, shown, grade, frozen, T };
}
// The browser frozen whole for gap s in a ride -- the lid closed, the system asleep: its time runs on and its rider
// stood where they were, no reading having come (the maintainer, 2026-12-05: "1a", every ride) -- a stop in its track
// and its files, each second of it a zero in its power log so that no peak spans it, and said on the way back
function standStill(gap) {
  if (phase === 'race') { raceT += gap; for (let i = 0; i < Math.floor(gap); i++) me.powerLog.push(0); }
  me.v = 0;
  toast(t('ride.frozen', { t: fmtTime(gap) }), FROZEN_SAID_S);
  frozenSaidTo = clockT + FROZEN_SAID_S;
}
// While the page is hidden its frames stop -- another app over a full-screen browser, a window minimised: the ride goes
// on from a worker's ticks (js/ticker-worker.js), nothing drawn, and the site hears from it as often as before -- a
// hidden page's own timers come once a minute after five (every ride: the maintainer, 2026-12-05). A browser without
// workers keeps the frozen-browser net alone (standStill).
const HIDDEN_TICK_MS = 100;
let ticker = null;
// the worker made with the page, there before it first hides -- fetched only then, offline or a deploy behind, it never
// came and every hidden ride stood -- and made again on the next hide when it failed (review, 2026-12-05)
function makeTicker() {
  try {
    ticker = new Worker('virtual-ride/js/ticker-worker.js');
    ticker.onmessage = hiddenTick;
    ticker.onerror = () => { ticker = null; };
  } catch (e) { ticker = null; }
}
function hiddenTicks(on) {
  if (!ticker && on) makeTicker();
  if (ticker) ticker.postMessage(on ? HIDDEN_TICK_MS : 0);
}
makeTicker();
function hiddenTick() {
  if (!document.hidden) return;
  rideStep(performance.now());
  soundTick(); // its sounds go on with the ride: a zone's as the rider rides into it
  if (MP.status === 'on' && !MP.busy && Date.now() - (MP.askedAt || 0) > mpAskEvery()) mpPoll();
}
document.addEventListener('visibilitychange', () => hiddenTicks(document.hidden));
// what moves on a real map, its lifts, wheels, flags; one too small to be seen moving from afar, a fountain's drops, only near
const moveSights = (ticks, at, c) => ticks.forEach(tick => { if (!tick.near || Math.hypot(tick.x - c.x, tick.z - c.z) < tick.near) tick(at); });
function frame(now) {
  requestAnimationFrame(frame);
  const step = rideStep(now);
  if (!step) return;
  appHooks.frame.forEach(hook => hook(step.dt)); // the desktop app's sky and lights; none on the web
  if (step.menu) { soundTick(); renderPreview(step.dt); return; }
  // a frozen browser's gap drawn as none: the scene moves on from where it stood, its word shown its own time
  const { inp, grade, frozen, T } = step, dt = step.dt;
  // the riders drawn apart on the road, the physics left as it is (js/pack.js); the bots' and the others' models
  drawRidersApart(frozen ? 0 : dt, phase === 'countdown');
  bots.forEach(b => {
    if (!frozen) b.phase += drawnCad(b.cad, b.P) / 60 * Math.PI * 2 * dt;
    const m = riderModels.get(b); if (!m.g.visible) return;
    const v = b.vis, o = riderPos(v, _p0); m.g.position.set(o.px, o.py, o.pz); m.g.rotation.y = riderHeading(v); m.g.rotation.x = -Math.atan(slopeAt(T, v.s)); poseRider(m, b.phase);
  });
  updateCamera(frozen ? 0 : dt, frozen ? 0 : drawnCad(inp.cad, inp.P), me.v);
  appHooks.placed.forEach(hook => hook()); // the desktop app's lamps, on the bikes where they now stand
  soundTick(); // the world heard from where the camera now stands (audio/sound.js)
  if (world.route.fine) showCells(now); // a long route's trees near the camera (js/roadside.js)
  if (world.fair) fairyTick(world, fairyClock(world)); // a kids' map's animals, eggs, smoke and stars, by its day's time (js/fairy.js)
  if (world.ticks.length) moveSights(world.ticks, fairySiteNow() / 1000, camera.position);
  // пост-обработка
  const u = postMat.uniforms;
  u.uTime.value = clockT; u.uDist.value = look.dist; u.uCA.value = look.ca; u.uGrain.value = look.grain; u.uVig.value = look.vig; u.uExp.value = look.exp; u.uSat.value = look.sat; u.uCon.value = look.con; u.uMono.value = look.mono; u.uTint.value.set(look.tint[0], look.tint[1], look.tint[2]);
  u.uBlur.value = look.blur * clamp((inView().v - 5) / 14, 0, 1) * .045; // the speed of the rider in view (js/watch.js)
  // the frame: the desktop app's own way on high (its bloom, desktop/page/post.js), else the page's
  if (appHooks.render) appHooks.render(u);
  else { renderer.setRenderTarget(rt); renderer.render(scene, camera); u.tD.value = rt.texture; renderer.setRenderTarget(null); renderer.render(postScene, postCam); }
  // интерфейс
  hudAcc += dt; if (hudAcc > .1) { hudAcc = 0; updateHUD(step.shown, grade); }
  placeTags();
  if (toastT > 0) { toastT -= dt; if (toastT <= 0) $('#toast').classList.remove('show'); } else if (toastKept.length) toast(...toastKept.shift(), true);
}
