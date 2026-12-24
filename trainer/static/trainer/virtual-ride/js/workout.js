'use strict';
/* ---- план во время заезда: подсказки и итоги (сам план выполняет заезд, js/ride.js) ---- */
let planListIdx = -2; // the step the list on the left was last drawn for
// a step of a workout by its power: watts, a ramp's two ends, or a free ride
const stepPower = s => s.w == null ? t('plan.freeStep') : (s.w_lo != null ? s.w_lo + '–' + s.w_hi : s.w2 != null && s.w2 !== s.w ? s.w + '–' + s.w2 : s.w) + ' ' + t('u.w');
// a value or its range, as a figure's target is said: "85" or "85–100"
const ranged = (lo, hi) => hi != null && hi !== lo ? lo + '–' + hi : String(lo);
// a step in a few words: its gear or its power, and the cadence it asks for
const stepWhat = s => (s.f != null ? gearLabel(s.f, s.r) : stepPower(s)) + (s.cad ? ', ' + ranged(s.cad, s.cad_hi) + ' ' + t('u.rpm') : '');
// a step's length in words: its time, its metres, or until the rider goes on (Training, FR-712-036)
const metres = m => m < 1000 ? Math.round(m) + ' ' + t('u.m') : fmt1(m / 1000) + ' ' + t('u.km');
const stepLen = s => s.min != null ? fmtTime(s.min * 60) : s.dist_m != null ? metres(s.dist_m) : t('plan.openLen');
// the step's own words on its plate: its name, else its part (a warm-up, an interval, a rest, a cool-down)
const ROLE_WORDS = { warmup: () => t('role.warmup'), interval: () => t('role.interval'), rest: () => t('role.rest'), cooldown: () => t('role.cooldown') };
const stepHead = s => s.name || (ROLE_WORDS[s.role] ? ROLE_WORDS[s.role]() : '');
// the line over a step's target: its gear, or how its power is held -- by the rider, or by the trainer in ERG
// -- a watched rider's gear step brings the teeth of their own bike (js/watch.js)
const stepTitle = (s, erg) => s.f != null ? t('plan.holdOn', { g: gearLabel(s.f, s.r), teeth: (s.teeth || gearTeeth(s.f, s.r)).join('×') })
  : s.w == null ? t('plan.freeHint') : s.w2 != null && s.w2 !== s.w ? t('plan.ramp', { w: s.w2 }) : erg ? t('plan.ergHolds') : t('plan.holdPower');
// the line under a step's target -- one's own step k's, stepSub: what is left of it -- its time or its metres, as given;
// an open step, lasting until
// the rider presses on, its time ridden, counted up (FR-712-036) -- and what comes next: from a gear to a gear, its
// cadence alone; else the next step in its words -- a power step after a gear has no cadence to say (review)
const stepSubOf = (s, nx, left) => {
  if (s.min == null && s.dist_m == null) return !nx ? t('plan.openLast', { t: left }) : t('plan.openThen', { t: left, what: stepWhat(nx) });
  return !nx ? t('plan.leftLast', { t: left }) : s.f != null && nx.f != null && nx.cad ? t('plan.leftNext', { t: left, c: ranged(nx.cad, nx.cad_hi) }) : t('plan.leftThen', { t: left, what: stepWhat(nx) }); };
const stepSub = (k, left) => stepSubOf(Work.steps[k], Work.steps[k + 1], left); // of one's own workout's step k
// what is left of the step under way, in its own measure -- of an open one, the time ridden on it (on: its seconds); a
// length's widest, in zeros, for the room it is given -- an open step's an hour's
const leftOf = (s, secs, ridden, on) => s.min != null ? fmtTime(Math.ceil(secs)) : s.dist_m != null ? metres(Math.max(0, s.dist_m - ridden)) : fmtTime(on);
const roomOf = s => (s.min != null ? fmtTime(s.min * 60) : s.dist_m != null ? metres(s.dist_m) : fmtTime(3600)).replace(/\d/g, '0');
// how near a figure is to its target: within near, within far, or off -- to a range's nearer end, within it on target
const onTarget = (v, aim, near, far, top) => { const d = rangeGap(v, aim, top); return d <= (top != null ? 0 : near) ? 'act-ok' : d <= far ? 'act-near' : 'act-off'; };
// a power against its target, by the ride's bands (js/ride.js powerOn, powerNear): its figure's colour and the lock's
const powerOnTarget = (P, w) => onTarget(P || 0, w, powerOn(w), powerNear(w));
// the share of the time with a target that was spent on it, in per cent
const zonePct = ss => { const aimed = ss.reduce((a, x) => a + x.aimed, 0); return aimed ? Math.round(ss.reduce((a, x) => a + x.zone, 0) / aimed * 100) : 0; };
// whether a plan sets any target at all: a workout by heart rate comes without power, and has no time on target to tell
const aimsAt = steps => steps.some(s => s.w != null || s.cad);
// the plate's title: the step's own words, then how its target is held
const headed = (s, title) => stepHead(s) ? stepHead(s) + ' · ' + title : title;
// what a step asks of the figures beside its target: its cadence where its power is the target, its heart rate
const asksLine = s => [s.f == null && s.w != null && s.cad ? t('plan.cadLine', { c: ranged(s.cad, s.cad_hi) }) : '', s.hr ? t('plan.hrLine', { h: ranged(s.hr, s.hr_hi) }) : ''].filter(Boolean).join(' · ');
// What a workout's plate and its list show: the rider's own workout (Work), or the one of the rider watched, as their
// page sends it (js/watch.js watchedPlan). `v` holds the steps known -- the whole workout of one's own, the dozen its list
// shows of a watched one's, the first of them the workout's `base`-th --, the step ridden `i` of `n`, its target now
// `w`, what is left of it, and how far into the workout the rider is
function ownPlan() {
  return { own: true, steps: Work.steps, base: 0, i: Math.max(Work.idx, 0), n: Work.steps.length, w: Work.target(),
    left: Work.left(), sd: Work.idx < 0 ? 0 : Work.sd, st: Work.idx < 0 ? 0 : Work.st, erg: Trainer.held != null,
    remaining: Work.remaining(), more: Work.untimedAhead(), progress: Work.progress(), zone: zonePct(Work.ss),
    aims: aimsAt(Work.steps), asks: Work.steps.some(x => asksLine(x)), named: Work.name != null };
}
function updatePlanHUD(cad, P, hr) {
  if (!Work.active) return;
  drawPlan(ownPlan(), cad, P, hr);
}
function drawPlan(v, cad, P, hr) {
  // during the countdown the first step, as Work.cur() gives it: the target and the list are there from the start
  const i = v.i, k = i - v.base, s = v.steps[k], n = v.n, w = v.w;
  const left = v.left, dur = s.min != null ? s.min * 60 : null;
  // the step's target beside the power: a gear and its cadence, or the watts (and the cadence, if asked)
  if (s.f != null) {
    $('#tTitle').textContent = headed(s, stepTitle(s, false));
    $('#tVal').textContent = ranged(s.cad, s.cad_hi); $('#tUnit').textContent = t('u.rpm');
  } else {
    $('#tTitle').textContent = headed(s, stepTitle(s, v.erg));
    $('#tVal').textContent = w != null ? w : s.cad ? ranged(s.cad, s.cad_hi) : '—'; $('#tUnit').textContent = w != null ? t('u.w') : s.cad ? t('u.rpm') : '';
  }
  $('#tSub').textContent = stepSubOf(s, v.steps[k + 1], leftOf(s, left, v.sd, v.st));
  // the rider's own steps: none before the ride is under way, none on past the last step -- and none of a watched
  // rider's: their steps are theirs (#hud.watching puts the buttons away)
  const going = phase === 'race' && v.own, back = !going || Work.idx < 0, on = !going || !Work.canGoOn();
  if ($('#stepBack').disabled !== back) $('#stepBack').disabled = back;
  if ($('#stepNext').disabled !== on) $('#stepNext').disabled = on;
  // the cadence a power step asks for, a line of its own: on one line with "ERG: the trainer holds it" it read as the
  // trainer holding the cadence (the maintainer, 2026-12-02); with no power the cadence is the big figure itself
  // its room kept through a plan any of whose power steps asks for one, so the box keeps its height from step to step
  // and the heart rate a step asks for (Training, FR-712-036), on the same line: shown, never driving the trainer
  const line = asksLine(s), el = $('#tCad');
  el.classList.toggle('hidden', !v.asks); el.style.visibility = line ? '' : 'hidden'; el.textContent = line || '\u00a0'; // a line's height, kept by a space that does not collapse
  const done = dur ? (dur - left) / dur : s.dist_m != null ? v.sd / s.dist_m : 0;
  $('#tProg').style.width = clamp(done * 100, 0, 100).toFixed(1) + '%';
  // a range's middle is held; on target anywhere in it
  $('#vPower').className = w != null ? (s.w_lo != null ? onTarget(P || 0, s.w_lo, 0, powerNear(w), s.w_hi) : powerOnTarget(P, w)) : '';
  $('#vCad').className = s.cad ? onTarget(Math.round(cad || 0), s.cad, 5, 10, s.cad_hi) : '';
  $('#vHR').className = s.hr && hr != null ? onTarget(hr, s.hr, 3, 8, s.hr_hi) : '';
  // the title and the line under it keep the room of the widest the plan may show -- ERG's title too while a trainer that
  // holds a power is connected, the time left in zeros as long as its step (no font's figures are all of one width): the
  // box keeps its width, and the power beside it its place, as the seconds go by, when ERG takes the power over or lets
  // it go and from step to step; with no such trainer the box stays as narrow as the rider's own titles. A watched
  // rider's are those of the steps their page has sent while watched (Watch.room): wider as more come, never narrower
  const erg = v.own ? Trainer.canErg() : true, tt = $('#tTitle'), drawn = v.own ? i : 'w' + v.who + ':' + i + ':' + v.base;
  if (planListIdx !== drawn || tt.dataset.erg !== String(erg)) {
    const room = v.room || { title: new Set(), sub: new Set(), cad: new Set() };
    v.steps.forEach((x, j) => {
      room.title.add(headed(x, stepTitle(x, false))); room.title.add(headed(x, stepTitle(x, erg)));
      room.sub.add(stepSubOf(x, v.steps[j + 1], roomOf(x)));
      if (asksLine(x)) room.cad.add(asksLine(x));
    });
    tt.dataset.erg = erg; tt.dataset.room = [...room.title].join('\n');
    $('#tSub').dataset.room = [...room.sub].join('\n');
    // the cadence's line too: where the time left is not shown -- a short screen's --, it was the box's widest, and the
    // box moved by 10 px from a step asking a cadence to one asking none
    $('#tCad').dataset.room = [...room.cad].join('\n');
  }
  // the steps on the left: three done, the current one, the next ones
  if (planListIdx !== drawn) {
    planListIdx = drawn;
    const from = Math.max(0, i - 3);
    $('#plItems').innerHTML = v.steps.slice(from - v.base, from - v.base + 12).map((x, j) => { const idx = from + j; return '<li class="' + (idx < i ? 'done' : idx === i ? 'cur' : '') + '"><span class="ic"></span><span>' + (stepHead(x) ? escapeHTML(stepHead(x)) + ', ' : '') + stepLen(x) + ', ' + (x.f != null ? gearLabel(x.f, x.r) : stepPower(x)) + '</span><span>' + (x.cad ? ranged(x.cad, x.cad_hi) + ' ' + t('u.rpm') : '') + '</span></li>'; }).join('')
      + (from + 12 < n ? '<li><span class="ic"></span><span>' + t('plan.more', { n: n - from - 12 }) + '</span><span></span></li>' : '');
  }
  // to the end: the timed steps' time left, and a "+" while a step of metres or an open one is still to come
  $('#plLeft').textContent = t('plan.toEnd', { t: fmtTime(Math.ceil(v.remaining)) + (v.more ? '+' : '') });
  $('#plProg').style.width = clamp(v.progress * 100, 0, 100).toFixed(1) + '%';
  $('#plFoot').textContent = !v.named ? t('plan.footer', { i: i + 1, n, p: v.zone })
    : v.aims ? t('plan.footerW', { i: i + 1, n, p: v.zone }) : t('plan.footerStep', { i: i + 1, n });
}
// The member's own workout's plate and list as their own ride has them, back from watching another's (js/watch.js):
// drawn anew at the next tick while it runs; over, its list as it ended
function ownPlanShown() {
  const plan = rideMode === 'plan';
  $('#planList').classList.toggle('hidden', !plan); $('#target').classList.toggle('hidden', !(plan && Work.active));
  planListIdx = -2;
  if (plan && !Work.active && Work.steps.length) { drawPlan(ownPlan(), 0, 0, null); planOverShown(); }
}
// The rider's own steps (the maintainer, 2026-12-22): the buttons either side of the time left, and the arrows left and
// right (js/events.js), the ride under way -- not its countdown, whose first step has not begun, nor its pause, whose
// window covers the buttons (review) --; back as js/ride.js Work.back. Whether a step was taken: an arrow pressed
// elsewhere keeps its own work
function planStepBy(dir) {
  if (phase !== 'race' || rideMode !== 'plan' || !Work.active || paused || !$('#pauseM').classList.contains('hidden')) return false;
  if (dir < 0) Work.back(); else Work.next();
  return true;
}
Records.addWorkout = function (ride, powerLog) {
  const D = this.data, news = [], now = ride.date;
  this.onRoute(ride, news); // its time on the route, the best of its whole laps, and its laps the route's attempts
  if (!ride.demo) {
    PEAKS.forEach(([k, sec, label]) => {
      if (powerLog.length < sec) return;
      let sum = 0, best = 0; for (let i = 0; i < powerLog.length; i++) { sum += powerLog[i]; if (i >= sec) sum -= powerLog[i - sec]; if (i >= sec - 1) best = Math.max(best, sum / sec); }
      best = Math.round(best); const old = D.peaks[k];
      if (best > 0 && (!old || best > old.w)) { D.peaks[k] = { w: best, date: now, route: ride.route, est: !ride.real }; news.push(t('rec.peak', { d: label, w: best }) + (ride.real ? '' : t('rec.est'))); }
    });
    if (!ride.wind && (!D.maxSpeed || ride.maxSpeed > D.maxSpeed.v)) { D.maxSpeed = { v: ride.maxSpeed, date: now, route: ride.route }; if (D.totals.rides) news.push(t('rec.maxSpeed', { v: fmt1(ride.maxSpeed) })); }
  }
  countRide(D.totals, ride);
  D.history.unshift(ride); D.history = D.history.slice(0, 30);
  this.save(); this.push(ride, powerLog);
  return { news };
};
// Свободная езда: без финиша и соперников, завершается вручную
function finishFree() {
  if (phase !== 'race') return;
  const st = me.stats, t = raceT, km = st.dist / 1000;
  phase = 'done'; rememberEnd(); // where it ended, kept now: a page closed on its results never goes back to the menu
  const avgP = Math.round(st.sumP / Math.max(1, st.t));
  const ride = { id: Date.now().toString(36), date: Date.now(), kind: 'free', route: world.route.id, time: Math.round(t * 10) / 10, dist: Math.round(km * 100) / 100, avgSpeed: Math.round(km / Math.max(t / 3600, 1e-6) * 10) / 10, avgPower: avgP, real: st.real, demo: st.demoT > st.t * .5, maxSpeed: Math.round(st.maxV * 36) / 10, gain: Math.round(st.gain), avgCad: st.nCad ? Math.round(st.sumCad / st.nCad) : null, avgHR: st.nHR ? Math.round(st.sumHR / st.nHR) : null, place: 1, of: 1, char: settings.char, wind: rideWind, startM: world.S0 - world.S00, routeTime: routeTimeOf(t), routeLaps: routeLapsOf() };
  const rec = Records.addWorkout(ride, me.powerLog || []);
  $('#resTitle').textContent = tr('mode.free');
  $('#resSub').textContent = tr('res.freeSub', { route: world.route.name, n: me.lap + 1 });
  $('#resRec').innerHTML = rec.news.length ? '<b>' + tr('res.newRecords') + '</b><ul>' + rec.news.map(n => '<li>' + n + '</li>').join('') + '</ul>' : '';
  $('#resRec').classList.toggle('hidden', !rec.news.length);
  const sx = [[fmtTime(t), tr('res.time')], [fmt1(km) + ' ' + tr('u.km'), tr('res.dist')], [fmt1(ride.avgSpeed), tr('res.avgKmh')], [avgP + ' ' + tr('u.w'), st.real ? tr('res.avgPower') : tr('res.avgPowerEst')], [ride.avgCad || '—', tr('res.avgCad')], [ride.gain + ' ' + tr('u.m'), tr('rec.gain')]];
  if (st.nHR) sx.push([Math.round(st.sumHR / st.nHR) + ' / ' + st.maxHR, tr('res.hr')]);
  fairyFigures(world, sx); // a kids' map's stars taken on the ride
  $('#resStats').innerHTML = sx.map(s => '<div class="stat"><div class="v">' + s[0] + '</div><div class="u">' + s[1] + '</div></div>').join('');
  $('#resList').innerHTML = '';
  $('#resM').classList.remove('hidden');
}
// The plan done, the ride goes on as a free one: nothing is saved, nor sent to the services, until the rider ends it
// from the pause menu, the time after the plan in it too (the maintainer, 2026-11-26). The trainer is let go of the
// plan's power: Work.target() gives none once the plan is over.
function planOver() {
  // the panels the rider watched has while watched (js/watch.js), the own ones drawn so when back (ownPlanShown)
  if (!Watch.who) planOverShown();
  // a workout together's pause stops nothing: its words say so (review, cycle 1)
  $('#pauseHint').textContent = groupRide ? t('pause.groupPlanOver') : t('pause.planOver');
  updateModeUI(); toast(t('plan.over'), 8);
}
// a workout over, as its panels show it: no target, the step that was under way done, nothing left to its end
function planOverShown() {
  $('#target').classList.add('hidden');
  document.querySelectorAll('#plItems li.cur').forEach(li => li.classList.replace('cur', 'done'));
  $('#plLeft').textContent = t('plan.overLeft'); $('#plProg').style.width = '100%';
}
// where a workout is from, said with its name in its results (the maintainer, 2026-12-24)
const WORK_FROM = { icu: () => t('res.fromIcu'), site: () => t('res.fromSite'), ready: () => t('res.fromReady'), group: () => t('res.fromGroup') };
function finishWorkout() {
  phase = 'done'; rememberEnd(); // where it ended, kept now: a page closed on its results never goes back to the menu
  const st = me.stats, t = raceT, km = st.dist / 1000, zone = zonePct(Work.ss);
  const avgP = Math.round(st.sumP / Math.max(1, st.t));
  // a workout together's: saved with its group (js/records.js), its riders' workouts each their own
  const ride = { id: Date.now().toString(36), date: Date.now(), kind: 'plan', group: !!groupRide, held: groupRide ? 'plan' : undefined, route: world.route.id, time: Math.round(t * 10) / 10, dist: Math.round(km * 100) / 100, avgSpeed: Math.round(km / Math.max(t / 3600, 1e-6) * 10) / 10, avgPower: avgP, real: st.real, demo: st.demoT > st.t * .5, maxSpeed: Math.round(st.maxV * 36) / 10, gain: Math.round(st.gain), avgCad: st.nCad ? Math.round(st.sumCad / st.nCad) : null, avgHR: st.nHR ? Math.round(st.sumHR / st.nHR) : null, place: 1, of: 1, char: settings.char, wind: rideWind, startM: world.S0 - world.S00, steps: Work.steps.length, zone, routeTime: routeTimeOf(t), routeLaps: routeLapsOf() };
  const rec = Records.addWorkout(ride, me.powerLog || []);
  $('#resTitle').textContent = tr('res.workoutDone');
  const said = { name: Work.name, from: Work.src ? WORK_FROM[Work.src]() : '', n: Work.steps.length, t: fmtTime(t), route: world.route.name, z: zone };
  $('#resSub').textContent = Work.name == null ? tr('res.planSub', said) : aimsAt(Work.steps) ? tr('res.icuSub', said) : tr('res.icuSubFree', said);
  $('#resRec').innerHTML = rec.news.length ? '<b>' + tr('res.newRecords') + '</b><ul>' + rec.news.map(n => '<li>' + n + '</li>').join('') + '</ul>' : '';
  $('#resRec').classList.toggle('hidden', !rec.news.length);
  const sx = [[fmtTime(t), tr('res.time')], [fmt1(km) + ' ' + tr('u.km'), tr('res.dist')], [fmt1(ride.avgSpeed), tr('res.avgKmh')], [avgP + ' ' + tr('u.w'), st.real ? tr('res.avgPower') : tr('res.avgPowerEst')], [ride.avgCad || '—', tr('res.avgCad')], [ride.gain + ' ' + tr('u.m'), tr('rec.gain')]];
  if (st.nHR) sx.push([Math.round(st.sumHR / st.nHR) + ' / ' + st.maxHR, tr('res.hr')]);
  fairyFigures(world, sx); // a kids' map's stars taken on the ride
  $('#resStats').innerHTML = sx.map(s => '<div class="stat"><div class="v">' + s[0] + '</div><div class="u">' + s[1] + '</div></div>').join('');
  $('#resList').innerHTML = Work.steps.map((s, i) => { const x = Work.ss[i], avg = x.n ? Math.round(x.sumCad / x.n) : 0, z = x.aimed ? ', ' + Math.round(x.zone / x.aimed * 100) + '%' : '';
    // a gear step by its cadence; a workout's step by its power, against the target where it set one
    const length = s.min != null ? fmtTime(s.min * 60) : fmtTime(x.time); // a step of metres or an open one: as ridden
    if (s.f != null) return '<li><span>' + (i + 1) + '</span><span>' + tr('res.stepRow', { g: gearLabel(s.f, s.r), c: ranged(s.cad, s.cad_hi), t: length }) + '</span><span>' + avg + ' ' + tr('u.rpm') + z + '</span></li>';
    return '<li><span>' + (i + 1) + '</span><span>' + escapeHTML((stepHead(s) ? stepHead(s) + ', ' : '') + stepWhat(s)) + ', ' + length + '</span><span>' + Math.round(x.sumP / Math.max(x.time, 1e-6)) + ' ' + tr('u.w') + z + '</span></li>'; }).join('');
  setTimeout(() => $('#resM').classList.remove('hidden'), 1200);
}
