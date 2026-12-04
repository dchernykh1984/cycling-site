'use strict';
/* ---------------- Where a ride starts and finishes along its route ----------------
   (the maintainer, 2026-11-29) From the route's own start, from a kilometre the member names, or where they finished
   last time on that route -- metres past the route's own start line (S00, track.js). Each route keeps its own kilometre
   (the maintainer, 2026-11-29), and the field takes none past the route's limit: a loop's start short of its line again,
   one from one place to another keeping START_LEFT_M to ride; one ridden to its finish last time starts from the
   beginning again. A ride or race together starts everyone at its host's start (group-ride.js).
   (the maintainer, 2026-11-30) A ride starts, too, at one of the route's points -- the sights it passes, the maps'
   "points" -- and finishes at the route's end, at a kilometre or at a point: a race there, a free ride under its arch
   alone, riding on; a loop's at its laps' last pass of it. A ride or race together finishes at its host's finish. */
const START_LEFT_M = 500;
// a loop's furthest start: this short of its own line, which would be its start again
const START_LOOP_SHORT_M = 100;
const START_FROM = { BEGIN: 'begin', KM: 'km', LAST: 'last', POINT: 'point' };
const FINISH_AT = { END: 'end', KM: 'km', POINT: 'point' };
// a place this near another is the same: a loop's finish this near its start, either way, is the start's own line --
// a whole lap, under one arch for both -- and a finish of its own from one place to another is past its start by more
// (the maintainer, 2026-11-30: strictly after it)
const SAME_PLACE_M = 30;
// the checkpoints a ride may have, a protocol numbering them after the route's turns
const MAX_CONTROLS = 10;
// the route's points (the maps' "points"): the sights it passes, where a ride may start, finish or be timed, each named
// as its sight and, on a road ridden there and back, by the way it is passed
function routePoints(r) {
  return (r.points || []).map(p => {
    const lm = LANDMARKS.find(l => l.city === r.city && l.id === p.id);
    return lm && { key: p.id + (p.way ? '@' + p.way : ''), m: p.m, way: p.way || '', name: lm.name, names: lm.names };
  }).filter(Boolean);
}
const pointOf = (r, key) => routePoints(r).find(p => p.key === key) || routePoints(r)[0] || null;
// a point in a list or a line: its sight, the way it is passed, its kilometre -- never inside a sentence, where a
// sight's name would want another case
function pointWords(p) {
  const name = p.name.charAt(0).toUpperCase() + p.name.slice(1), km = kmWords(p.m);
  return p.way === 'there' ? t('point.there', { name, km }) : p.way === 'back' ? t('point.back', { name, km }) : t('point.at', { name, km });
}
const startTracks = new Map();
// what a start may be on route r: its length, whether it loops, and the furthest one
function startSpan(r) {
  if (!startTracks.has(r.id)) startTracks.set(r.id, buildTrack(r));
  const T = startTracks.get(r.id), { FIN } = courseEnds(T, r);
  return { loop: T.loop, L: T.L, max: Math.max(0, T.loop ? T.L - START_LOOP_SHORT_M : FIN - COURSE_S0 - START_LEFT_M) };
}
// the start a distance names on route r: round a loop, held short of the finish of any other -- and what became of it
function startAt(r, m) {
  const span = startSpan(r), asked = Math.max(0, m || 0);
  if (span.loop) return { m: asked % span.L, span };
  return { m: Math.min(asked, span.max), clamped: asked > span.max, span };
}
// how a ride on route r starts: from where, and the route's own kilometre
function startChoice(r) { return { from: (settings.start && settings.start.from) || START_FROM.BEGIN, km: (settings.startKm || {})[r.id] || 0, point: (settings.startPoint || {})[r.id] || '' }; }
// the furthest kilometre the field takes on route r, a tenth down
const startLimitKm = r => Math.floor(startSpan(r).max / 100) / 10;
// where a ride of the member's own on route r starts
function resolveStart(r) {
  const c = startChoice(r);
  // held at the limit the field shows: a kilometre kept from before, or a route grown shorter, starts where it says
  if (c.from === START_FROM.KM) return startAt(r, Math.min(c.km, startLimitKm(r)) * 1000);
  if (c.from === START_FROM.LAST) return Object.assign(startAt(r, (settings.resume || {})[r.id] || 0), { last: true });
  // at a point: the route's first where the one chosen is gone, its beginning where it has none
  const p = c.from === START_FROM.POINT && pointOf(r, c.point);
  if (p) return Object.assign(startAt(r, p.m), { point: p });
  return startAt(r, 0);
}
function finishChoice(r) { return { at: (settings.finish && settings.finish.at) || FINISH_AT.END, km: (settings.finishKm || {})[r.id] || 0, point: (settings.finishPoint || {})[r.id] || '' }; }
// The points a ride started at startM on route r may finish at: on a route from one place to another those strictly
// after its start, on a loop any -- one at its start's own place a whole lap
function finishPoints(r, startM) {
  return startSpan(r).loop ? routePoints(r) : routePoints(r).filter(p => p.m > startM + SAME_PLACE_M);
}
// Where a ride on route r started at startM finishes, metres past the route's start line: null for the route's own
// finish -- its end, a loop's line -- also where the finish asked is past the end (beyond) or, on a route from one
// place to another, not after the start (early). A point chosen that the start has passed gives way to the first after it;
// a route's point kept as FINISH_AT.END is its end, the start having passed them all (keepFinishPastStart).
function resolveFinish(r, startM = resolveStart(r).m) {
  const c = finishChoice(r), span = startSpan(r), offered = finishPoints(r, startM);
  const point = c.at === FINISH_AT.POINT && c.point !== FINISH_AT.END ? offered.find(p => p.key === c.point) || offered[0] || null : null;
  let m = c.at === FINISH_AT.KM && c.km > 0 ? c.km * 1000 : point ? point.m : null;
  if (m == null) return { m: null };
  // a loop's kilometre past its lap is its line, as a start there would be
  if (span.loop) return m >= span.L ? { m: null, beyond: true } : m < 1 ? { m: null } : { m, point };
  if (m >= span.max + START_LEFT_M) return { m: null, beyond: true };
  if (m <= startM + SAME_PLACE_M) return { m: null, early: true };
  return { m, point };
}
// a ride's length from its start at startM to its finish at m on route r, one pass of it: on a loop past its line
// where the finish comes before the start, a whole lap where it is the start's own place
function rideLength(r, startM, m) {
  const span = startSpan(r);
  if (span.loop) { const d = ((m - startM) % span.L + span.L) % span.L; return d < SAME_PLACE_M ? d + span.L : d; }
  return (m == null ? span.max + START_LEFT_M : m) - startM;
}
// The ride over, on its way back to the menu: where it ended, for "where I finished last time" -- the beginning again
// for a route from one place to another ridden to its finish. A ride left on its start line rode nothing: the last
// one ridden stays where it ended.
function rememberEnd() {
  if (!world || !me || !(me.stats.dist > 0)) return;
  const T = world.T, past = me.s - world.S00, r = world.route, shown = resolveFinish(r), was = resolveStart(r).m;
  const m = T.loop ? ((past % T.L) + T.L) % T.L : me.s >= world.FIN1 - 1 ? 0 : Math.max(0, past);
  settings.resume = Object.assign({}, settings.resume, { [r.id]: Math.round(m) });
  keepFinishPastStart(r, shown, was); // a start where the last ride finished has moved with it
  saveSettings();
}
const kmWords = m => fmt1(m / 1000);
/* ---- the route block's start: a choice, a kilometre, and a line saying where that is on the chosen route ---- */
// a list of points to choose from, the one chosen selected -- the first where it is not among them
function fillPoints(sel, pts, key) {
  const keys = pts.map(p => p.key).join('|');
  if (sel.dataset.keys !== keys) {
    sel.innerHTML = ''; sel.dataset.keys = keys;
    pts.forEach(p => { const o = document.createElement('option'); o.value = p.key; o.textContent = pointWords(p); sel.appendChild(o); });
  }
  const chosen = pts.find(p => p.key === key) || pts[0];
  if (chosen) sel.value = chosen.key;
}
function renderStartAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], c = startChoice(r), room = typeof MP !== 'undefined' && mpStartTarget();
  const points = routePoints(r).length > 0;
  // a route with no points yet offers no start at one: where one was chosen, it starts at its beginning
  $('#startFrom').querySelector('option[value="point"]').hidden = !points;
  // the kilometre the member is typing is theirs: "2." stays as typed until it is a number
  $('#startFrom').value = c.from === START_FROM.POINT && !points ? START_FROM.BEGIN : c.from; $('#startKm').max = startLimitKm(r);
  if (document.activeElement !== $('#startKm')) $('#startKm').value = Math.min(c.km, startLimitKm(r)) || '';
  $('#startKmField').classList.toggle('hidden', c.from !== START_FROM.KM);
  $('#startPointField').classList.toggle('hidden', c.from !== START_FROM.POINT || !points);
  fillPoints($('#startPoint'), routePoints(r), c.point);
  $('#startFrom').disabled = $('#startKm').disabled = $('#startPoint').disabled = !!room;
  renderFinishAt(r, room);
  renderControls(r, room);
  const hint = $('#startHint');
  // a linked ride or race starts everyone at its host's start
  if (room) { hint.textContent = room.start_m ? t('start.room', { km: kmWords(room.start_m) }) : t('start.roomBegin'); return; }
  const s = resolveStart(r), len = kmWords(s.span.L);
  // at the route's limit, the reason there is no further
  if (c.from === START_FROM.KM && c.km > 0 && c.km >= startLimitKm(r)) hint.textContent = s.span.loop ? t('start.loopMax', { len, km: kmWords(s.m) }) : t('start.clamped', { len, km: kmWords(s.m), left: kmWords(START_LEFT_M) });
  else if (s.last) hint.textContent = s.m ? t('start.lastAt', { km: kmWords(s.m) }) : t('start.lastNone');
  else if (s.point && s.clamped) hint.textContent = t('start.clamped', { len, km: kmWords(s.m), left: kmWords(START_LEFT_M) });
  // a point named in full: a phone's select cuts a long one
  else if (s.point) hint.textContent = t('start.atPoint', { place: pointWords(s.point), len });
  else hint.textContent = t('start.at', { km: kmWords(s.m), len });
}
// the route block's finish: a choice, a kilometre or a point, and a line saying what it makes of the ride; a linked
// ride's is its host's, a workout has none
function renderFinishAt(r, room) {
  // the points it may finish at: from one place to another those after the start alone
  const c = finishChoice(r), offered = finishPoints(r, room ? room.start_m || 0 : resolveStart(r).m), points = offered.length > 0;
  const plan = !room && settings.mode === 'plan';
  // shown at the route's end where no point is left past the start, or none was once the start passed them all
  const at = c.at === FINISH_AT.POINT && (!points || c.point === FINISH_AT.END) ? FINISH_AT.END : c.at;
  $('#finishAt').querySelector('option[value="point"]').hidden = !points;
  $('#finishAt').value = at;
  if (document.activeElement !== $('#finishKm')) $('#finishKm').value = c.km || '';
  $('#finishKm').max = kmWords(startSpan(r).loop ? startSpan(r).L : startSpan(r).max + START_LEFT_M).replace(',', '.');
  $('#finishKmField').classList.toggle('hidden', c.at !== FINISH_AT.KM || plan);
  $('#finishPointField').classList.toggle('hidden', at !== FINISH_AT.POINT || plan);
  $('#finishAtField').classList.toggle('hidden', plan);
  fillPoints($('#finishPoint'), offered, c.point);
  $('#finishAt').disabled = $('#finishKm').disabled = $('#finishPoint').disabled = !!room;
  const hint = $('#finishHint'), span = startSpan(r);
  if (room) { hint.textContent = room.finish_m == null ? t('finish.roomEnd') : t('finish.room', { km: kmWords(room.finish_m) }); return; }
  if (plan) { hint.textContent = t('finish.plan'); return; }
  const start = resolveStart(r).m, f = resolveFinish(r, start), len = kmWords(span.loop ? span.L : span.max + START_LEFT_M);
  // a free ride's finish of its own is an arch it rides on past
  const free = settings.mode === 'free' ? ' ' + t('finish.free') : '';
  if (f.early) hint.textContent = t('finish.early');
  else if (f.beyond) hint.textContent = t('finish.beyond', { len });
  else if (f.m == null) hint.textContent = span.loop ? t('finish.line') : t('finish.endAt', { len });
  else if (f.point) hint.textContent = t('finish.atPoint', { place: pointWords(f.point), ride: kmWords(rideLength(r, start, f.m)) }) + free;
  else hint.textContent = t('finish.at', { km: kmWords(f.m), ride: kmWords(rideLength(r, start, f.m)) }) + free;
}
// the choice and the chosen route's kilometre; one past the route's limit becomes the limit, in the field too
function readStartAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], typed = parseFloat(String($('#startKm').value).replace(',', '.'));
  let km = isFinite(typed) && typed > 0 ? Math.round(typed * 10) / 10 : 0;
  if (km > startLimitKm(r)) { km = startLimitKm(r); $('#startKm').value = km; }
  const shown = resolveFinish(r), was = resolveStart(r).m;
  settings.start = { from: $('#startFrom').value };
  settings.startKm = Object.assign({}, settings.startKm, { [r.id]: km });
  if ($('#startPoint').value) settings.startPoint = Object.assign({}, settings.startPoint, { [r.id]: $('#startPoint').value });
  keepFinishPastStart(r, shown, was);
  saveSettings(); renderStartSum();
}
// The finish once the start has moved from wasM on a route from one place to another, on every map (the maintainer,
// 2026-11-30): the one shown before stays while it is still past the start; one the start has reached moves to the first
// allowed past it -- a point to the next point, a kilometre to the next whole one -- or, with none, to the route's end,
// kept for this route alone. A finish chosen never moves the start; a loop's may be anywhere on its lap.
function keepFinishPastStart(r, shown, wasM) {
  const c = finishChoice(r), span = startSpan(r), startM = resolveStart(r).m;
  if (span.loop || startM === wasM) return;
  if (c.at === FINISH_AT.POINT) {
    const p = shown.point && (shown.point.m > startM + SAME_PLACE_M ? shown.point : finishPoints(r, startM)[0]);
    settings.finishPoint = Object.assign({}, settings.finishPoint, { [r.id]: p ? p.key : FINISH_AT.END });
  } else if (c.at === FINISH_AT.KM && c.km > 0 && c.km * 1000 <= startM + SAME_PLACE_M) {
    const km = Math.floor((startM + SAME_PLACE_M) / 1000) + 1;
    settings.finishKm = Object.assign({}, settings.finishKm, { [r.id]: km * 1000 < span.max + START_LEFT_M ? km : 0 });
  }
}
// The checkpoints a ride is timed at (the maintainer, 2026-11-30): the route's points it rides through, each route's
// ticked kept with the settings -- a ride or race together's its host's. On a route from one place to another those
// between its start and its finish alone; on a loop all but at its start's and its finish's places, under their arches.
function controlChoices(r, startM, finishM) {
  const span = startSpan(r), L = span.L, apart = (a, b) => Math.min(((a - b) % L + L) % L, ((b - a) % L + L) % L);
  const end = finishM == null ? span.max + START_LEFT_M : finishM;
  return routePoints(r).filter(p => span.loop
    ? apart(p.m, startM) >= SAME_PLACE_M && (finishM == null || apart(p.m, finishM) >= SAME_PLACE_M)
    : p.m > startM + SAME_PLACE_M && p.m < end - SAME_PLACE_M);
}
// the ticked ones a ride of the member's own on route r is timed at, in their order along the route, ten at most
function ownControls(r, startM, finishM) {
  const offered = new Set(controlChoices(r, startM, finishM).map(p => p.m));
  const kept = ((settings.controls || {})[r.id] || []).map(m => (pointNear(r, m) || {}).m).filter(m => offered.has(m));
  return [...new Set(kept)].sort((a, b) => a - b).slice(0, MAX_CONTROLS);
}
// the route's point a checkpoint kept by its metre names: the nearest within CONTROL_NEAR_M -- a map built again moves a
// point a few metres (Medeu's cable car from 11854 to 11850 m), and matched exactly a member's tick was dropped and a
// ride's checkpoint named by its kilometre, unseen (review, 2026-12-04)
const CONTROL_NEAR_M = 10;
function pointNear(r, m) {
  let best = null;
  for (const p of routePoints(r)) if (Math.abs(p.m - m) <= CONTROL_NEAR_M && (!best || Math.abs(p.m - m) < Math.abs(best.m - m))) best = p;
  return best;
}
// A race's alone (the maintainer, 2026-11-30): a free ride and a workout time nobody, so offer none -- a linked ride's are
// its host's
const racesControls = () => settings.mode === 'race';
function renderControls(r, room) {
  const box = $('#routeControls'), list = $('#routeControlList'), noRace = !room && !racesControls();
  const start = room ? room.start_m || 0 : resolveStart(r).m, finish = room ? room.finish_m ?? null : resolveFinish(r, start).m;
  const offered = controlChoices(r, start, finish), ticked = new Set(room ? room.controls || [] : ownControls(r, start, finish));
  box.classList.toggle('hidden', !offered.length || noRace);
  // built again only for other points: a box just ticked keeps the keyboard's focus
  const key = r.id + ':' + offered.map(p => p.m).join(',');
  if (list.dataset.key !== key) {
    list.dataset.key = key; list.innerHTML = '';
    offered.forEach(p => {
      const l = document.createElement('label'), i = document.createElement('input'), s = document.createElement('span');
      l.className = 'mp-check'; i.type = 'checkbox'; i.value = String(p.m); s.textContent = pointWords(p); i.onchange = readControls;
      l.append(i, s); list.appendChild(l);
    });
  }
  // a linked ride's are its host's; ten at most
  list.querySelectorAll('input').forEach(i => { i.checked = ticked.has(+i.value); i.disabled = !!room || (!i.checked && ticked.size >= MAX_CONTROLS); });
}
function readControls() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0];
  const ticked = [...$('#routeControlList').querySelectorAll('input:checked')].map(i => +i.value).sort((a, b) => a - b).slice(0, MAX_CONTROLS);
  settings.controls = Object.assign({}, settings.controls, { [r.id]: ticked });
  saveSettings(); renderStartSum();
}
// the finish chosen on the chosen route: its kilometre kept as typed, a tenth down
function readFinishAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], typed = parseFloat(String($('#finishKm').value).replace(',', '.'));
  settings.finish = { at: $('#finishAt').value };
  settings.finishKm = Object.assign({}, settings.finishKm, { [r.id]: isFinite(typed) && typed > 0 ? Math.round(typed * 10) / 10 : 0 });
  if ($('#finishPoint').value) settings.finishPoint = Object.assign({}, settings.finishPoint, { [r.id]: $('#finishPoint').value });
  saveSettings(); renderStartSum();
}
