'use strict';
/* ---- план во время заезда: подсказки и итоги (сам план выполняет заезд, js/ride.js) ---- */
let planListIdx = -2; // the step the list on the left was last drawn for
// a step of a workout by its power: watts, a ramp's two ends, or a free ride
const stepPower = s => s.w == null ? t('plan.freeStep') : (s.w2 != null && s.w2 !== s.w ? s.w + '–' + s.w2 : s.w) + ' ' + t('u.w');
// a step in a few words: its gear or its power, and the cadence it asks for
const stepWhat = s => (s.f != null ? gearLabel(s.f, s.r) : stepPower(s)) + (s.cad ? ', ' + s.cad + ' ' + t('u.rpm') : '');
// the line over a step's target: its gear, or how its power is held -- by the rider, or by the trainer in ERG
const stepTitle = (s, erg) => s.f != null ? t('plan.holdOn', { g: gearLabel(s.f, s.r), teeth: gearTeeth(s.f, s.r).join('×') })
  : s.w == null ? t('plan.freeHint') : s.w2 != null && s.w2 !== s.w ? t('plan.ramp', { w: s.w2 }) : erg ? t('plan.ergHolds') : t('plan.holdPower');
// the line under step k's target: the time left, as given, and what comes next
const stepSub = (k, time) => { const s = Work.steps[k], nx = Work.steps[k + 1];
  return !nx ? t('plan.leftLast', { t: time }) : s.f != null ? t('plan.leftNext', { t: time, c: nx.cad }) : t('plan.leftThen', { t: time, what: stepWhat(nx) }); };
// how near a figure is to its target: within near, within far, or off
const onTarget = (v, aim, near, far) => { const d = Math.abs(v - aim); return d <= near ? 'act-ok' : d <= far ? 'act-near' : 'act-off'; };
// a power against its target, by the ride's bands (js/ride.js powerOn, powerNear): its figure's colour and the lock's
const powerOnTarget = (P, w) => onTarget(P || 0, w, powerOn(w), powerNear(w));
// the share of the time with a target that was spent on it, in per cent
const zonePct = ss => { const aimed = ss.reduce((a, x) => a + x.aimed, 0); return aimed ? Math.round(ss.reduce((a, x) => a + x.zone, 0) / aimed * 100) : 0; };
// whether a plan sets any target at all: a workout by heart rate comes without power, and has no time on target to tell
const aimsAt = steps => steps.some(s => s.w != null || s.cad);
function updatePlanHUD(cad, P) {
  if (!Work.active) return;
  // during the countdown the first step, as Work.cur() gives it: the target and the list are there from the start
  const i = Math.max(Work.idx, 0), s = Work.steps[i], left = Work.ends[i] - Work.t, dur = s.min * 60, n = Work.steps.length, w = Work.target();
  // the step's target beside the power: a gear and its cadence, or the watts (and the cadence, if asked)
  if (s.f != null) {
    $('#tTitle').textContent = stepTitle(s, false);
    $('#tVal').textContent = s.cad; $('#tUnit').textContent = t('u.rpm');
  } else {
    $('#tTitle').textContent = stepTitle(s, Trainer.held != null);
    $('#tVal').textContent = w != null ? w : s.cad || '—'; $('#tUnit').textContent = w != null ? t('u.w') : s.cad ? t('u.rpm') : '';
  }
  $('#tSub').textContent = stepSub(i, fmtTime(Math.ceil(left)));
  // the rider's own steps: none before the ride is under way, none on past the last step
  const going = phase === 'race', back = !going || Work.idx < 0, on = !going || !Work.canGoOn();
  if ($('#stepBack').disabled !== back) $('#stepBack').disabled = back;
  if ($('#stepNext').disabled !== on) $('#stepNext').disabled = on;
  // the cadence a power step asks for, a line of its own: on one line with "ERG: the trainer holds it" it read as the
  // trainer holding the cadence (the maintainer, 2026-12-02); with no power the cadence is the big figure itself
  // its room kept through a plan any of whose power steps asks for one, so the box keeps its height from step to step
  const cadLine = s.f == null && w != null && s.cad, room = Work.steps.some(x => x.f == null && x.w != null && x.cad), el = $('#tCad');
  el.classList.toggle('hidden', !room); el.style.visibility = cadLine ? '' : 'hidden'; el.textContent = cadLine ? t('plan.cadLine', { c: s.cad }) : '\u00a0'; // a line's height, kept by a space that does not collapse
  $('#tProg').style.width = clamp((dur - left) / dur * 100, 0, 100).toFixed(1) + '%';
  $('#vPower').className = w != null ? powerOnTarget(P, w) : '';
  $('#vCad').className = s.cad ? onTarget(Math.round(cad || 0), s.cad, 5, 10) : '';
  // the title and the line under it keep the room of the widest the plan may show -- ERG's title too while a trainer that
  // holds a power is connected, the time left in zeros as long as its step (no font's figures are all of one width): the
  // box keeps its width, and the power beside it its place, as the seconds go by, when ERG takes the power over or lets
  // it go and from step to step; with no such trainer the box stays as narrow as the rider's own titles
  const erg = Trainer.canErg(), tt = $('#tTitle');
  if (planListIdx !== i || tt.dataset.erg !== String(erg)) {
    tt.dataset.erg = erg; tt.dataset.room = [...new Set(Work.steps.flatMap(x => [stepTitle(x, false), stepTitle(x, erg)]))].join('\n');
    $('#tSub').dataset.room = [...new Set(Work.steps.map((x, k) => stepSub(k, fmtTime(x.min * 60).replace(/\d/g, '0'))))].join('\n');
    // the cadence's line too: where the time left is not shown -- a short screen's --, it was the box's widest, and the
    // box moved by 10 px from a step asking a cadence to one asking none
    $('#tCad').dataset.room = [...new Set(Work.steps.filter(x => x.f == null && x.w != null && x.cad).map(x => t('plan.cadLine', { c: x.cad })))].join('\n');
  }
  // the steps on the left: three done, the current one, the next ones
  if (planListIdx !== i) {
    planListIdx = i;
    const from = Math.max(0, i - 3);
    $('#plItems').innerHTML = Work.steps.slice(from, from + 12).map((x, k) => { const idx = from + k; return '<li class="' + (idx < i ? 'done' : idx === i ? 'cur' : '') + '"><span class="ic"></span><span>' + fmtTime(x.min * 60) + ', ' + (x.f != null ? gearLabel(x.f, x.r) : stepPower(x)) + '</span><span>' + (x.cad ? x.cad + ' ' + t('u.rpm') : '') + '</span></li>'; }).join('')
      + (from + 12 < n ? '<li><span class="ic"></span><span>' + t('plan.more', { n: n - from - 12 }) + '</span><span></span></li>' : '');
  }
  const total = Work.total();
  $('#plLeft').textContent = t('plan.toEnd', { t: fmtTime(Math.ceil(total - Work.t)) });
  $('#plProg').style.width = clamp(Work.t / total * 100, 0, 100).toFixed(1) + '%';
  $('#plFoot').textContent = Work.name == null ? t('plan.footer', { i: i + 1, n, p: zonePct(Work.ss) })
    : aimsAt(Work.steps) ? t('plan.footerW', { i: i + 1, n, p: zonePct(Work.ss) }) : t('plan.footerStep', { i: i + 1, n });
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
  $('#target').classList.add('hidden');
  document.querySelectorAll('#plItems li.cur').forEach(li => li.classList.replace('cur', 'done'));
  $('#plLeft').textContent = t('plan.overLeft'); $('#plProg').style.width = '100%';
  $('#pauseHint').textContent = t('pause.planOver');
  updateModeUI(); toast(t('plan.over'), 8);
}
function finishWorkout() {
  phase = 'done'; rememberEnd(); // where it ended, kept now: a page closed on its results never goes back to the menu
  const st = me.stats, t = raceT, km = st.dist / 1000, zone = zonePct(Work.ss);
  const avgP = Math.round(st.sumP / Math.max(1, st.t));
  const ride = { id: Date.now().toString(36), date: Date.now(), kind: 'plan', route: world.route.id, time: Math.round(t * 10) / 10, dist: Math.round(km * 100) / 100, avgSpeed: Math.round(km / Math.max(t / 3600, 1e-6) * 10) / 10, avgPower: avgP, real: st.real, demo: st.demoT > st.t * .5, maxSpeed: Math.round(st.maxV * 36) / 10, gain: Math.round(st.gain), avgCad: st.nCad ? Math.round(st.sumCad / st.nCad) : null, avgHR: st.nHR ? Math.round(st.sumHR / st.nHR) : null, place: 1, of: 1, char: settings.char, wind: rideWind, startM: world.S0 - world.S00, steps: Work.steps.length, zone, routeTime: routeTimeOf(t), routeLaps: routeLapsOf() };
  const rec = Records.addWorkout(ride, me.powerLog || []);
  $('#resTitle').textContent = tr('res.workoutDone');
  const said = { name: Work.name, n: Work.steps.length, t: fmtTime(t), route: world.route.name, z: zone };
  $('#resSub').textContent = Work.name == null ? tr('res.planSub', said) : aimsAt(Work.steps) ? tr('res.icuSub', said) : tr('res.icuSubFree', said);
  $('#resRec').innerHTML = rec.news.length ? '<b>' + tr('res.newRecords') + '</b><ul>' + rec.news.map(n => '<li>' + n + '</li>').join('') + '</ul>' : '';
  $('#resRec').classList.toggle('hidden', !rec.news.length);
  const sx = [[fmtTime(t), tr('res.time')], [fmt1(km) + ' ' + tr('u.km'), tr('res.dist')], [fmt1(ride.avgSpeed), tr('res.avgKmh')], [avgP + ' ' + tr('u.w'), st.real ? tr('res.avgPower') : tr('res.avgPowerEst')], [ride.avgCad || '—', tr('res.avgCad')], [ride.gain + ' ' + tr('u.m'), tr('rec.gain')]];
  if (st.nHR) sx.push([Math.round(st.sumHR / st.nHR) + ' / ' + st.maxHR, tr('res.hr')]);
  fairyFigures(world, sx); // a kids' map's stars taken on the ride
  $('#resStats').innerHTML = sx.map(s => '<div class="stat"><div class="v">' + s[0] + '</div><div class="u">' + s[1] + '</div></div>').join('');
  $('#resList').innerHTML = Work.steps.map((s, i) => { const x = Work.ss[i], avg = x.n ? Math.round(x.sumCad / x.n) : 0, z = x.aimed ? ', ' + Math.round(x.zone / x.aimed * 100) + '%' : '';
    // a gear step by its cadence; a workout's step by its power, against the target where it set one
    if (s.f != null) return '<li><span>' + (i + 1) + '</span><span>' + tr('res.stepRow', { g: gearLabel(s.f, s.r), c: s.cad, t: fmtTime(s.min * 60) }) + '</span><span>' + avg + ' ' + tr('u.rpm') + z + '</span></li>';
    return '<li><span>' + (i + 1) + '</span><span>' + escapeHTML(stepWhat(s)) + ', ' + fmtTime(s.min * 60) + '</span><span>' + Math.round(x.sumP / Math.max(x.time, 1e-6)) + ' ' + tr('u.w') + z + '</span></li>'; }).join('');
  setTimeout(() => $('#resM').classList.remove('hidden'), 1200);
}
