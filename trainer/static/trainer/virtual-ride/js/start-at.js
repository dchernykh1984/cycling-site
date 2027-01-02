'use strict';
/* ---------------- Where a ride starts and finishes along its route ----------------
   (the maintainer, 2026-11-29) From the route's own start, from a kilometre the member names, or where they finished
   last time on that route -- metres past the route's own start line (S00, track.js). Each route keeps its own kilometre
   (the maintainer, 2026-11-29), and the field takes none past the route's limit: short of its line again. A ride or
   race together starts everyone at its host's start (group-ride.js).
   (the maintainer, 2026-11-30) A ride starts, too, at one of the route's points -- the sights it passes, the maps'
   "points" -- and finishes at its line, at a kilometre or at a point: a race there, at its laps' last pass of it, a free
   ride under its arch alone, riding on. A ride or race together finishes at its host's finish. Every route is a loop,
   ridden round or there and back (the maintainer, 2026-12-05). */
// a start's furthest: this short of the route's own line, which would be its start again
const START_LOOP_SHORT_M = 100;
const START_FROM = { BEGIN: 'begin', KM: 'km', LAST: 'last', POINT: 'point' };
const FINISH_AT = { END: 'end', KM: 'km', POINT: 'point' };
// a place this near another is the same: a finish this near its start, either way, is the start's own line -- a whole
// lap, under one arch for both
const SAME_PLACE_M = 30;
// the checkpoints a ride may have, a protocol numbering them after the route's turns
const MAX_CONTROLS = 10;
// the route's points (the maps' "points"): the sights it passes, where a ride may start, finish or be timed, each named
// as its sight and, on a road ridden there and back, by the way it is passed
function routePoints(r) {
  if (r.of && !r.points) buildTrack(r); // a ring's other way round has its own once its track is measured (js/reverse.js)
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
// what a start may be on route r: its length and the furthest one
function startSpan(r) {
  if (!startTracks.has(r.id)) startTracks.set(r.id, buildTrack(r));
  const T = startTracks.get(r.id);
  return { L: T.L, max: Math.max(0, T.L - START_LOOP_SHORT_M) };
}
// the start a distance names on route r, round its loop
function startAt(r, m) {
  const span = startSpan(r);
  return { m: Math.max(0, m || 0) % span.L, span };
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
// Where a ride on route r finishes, metres past the route's start line: null for its line -- also where the finish
// asked is past its lap (beyond). A point chosen that is gone gives way to the first; one kept as FINISH_AT.END, from
// before every route was a loop, is the line.
function resolveFinish(r) {
  const c = finishChoice(r), span = startSpan(r), offered = routePoints(r);
  const point = c.at === FINISH_AT.POINT && c.point !== FINISH_AT.END ? offered.find(p => p.key === c.point) || offered[0] || null : null;
  const m = c.at === FINISH_AT.KM && c.km > 0 ? c.km * 1000 : point ? point.m : null;
  if (m == null) return { m: null };
  // a kilometre past its lap is its line, as a start there would be
  return m >= span.L ? { m: null, beyond: true } : m < 1 ? { m: null } : { m, point };
}
// a ride's length from its start at startM to its finish at m on route r, one pass of it: past its line where the
// finish comes before the start, a whole lap where it is the start's own place
function rideLength(r, startM, m) {
  const L = startSpan(r).L, d = ((m - startM) % L + L) % L;
  return d < SAME_PLACE_M ? d + L : d;
}
// a race's last lap from startM on route r, metres: to its own finish, else to its line -- on a loop turned back at its
// start, where its way back passes that line (lineBack)
function raceLap(r, startM, finishM) {
  return finishM != null ? rideLength(r, startM, finishM) : startSpan(r).L - lineBack(startTracks.get(r.id), COURSE_S0 + startM);
}
// Where a race to its line ends on a road ridden there and back, which its line alone does not say (the maintainer,
// 2026-12-24): under the start's arch on the way back, before the turn there -- or, begun further on, a whole lap on,
// both turns ridden; nothing on a loop ridden round
function turnWords(r, startM, laps) {
  startSpan(r); // its track built
  const T = startTracks.get(r.id), ride = kmWords(raceLap(r, startM, null));
  if (!lineBack(T, COURSE_S0)) return '';
  if (!lineBack(T, COURSE_S0 + startM)) return laps > 1 ? t('finish.bothTurnsLaps') : t('finish.bothTurns', { ride });
  return laps > 1 ? t('finish.backLaps') : t('finish.back', { ride });
}
// The ride over, on its way back to the menu: where it ended, for "where I finished last time". A ride left on its
// start line rode nothing: the last one ridden stays where it ended.
function rememberEnd() {
  if (!world || !me || !(me.stats.dist > 0)) return;
  const T = world.T, past = me.s - world.S00, r = world.route;
  settings.resume = Object.assign({}, settings.resume, { [r.id]: Math.round(((past % T.L) + T.L) % T.L) });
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
// `draw` may change the route's lines and the checkpoints' list, over what the reader is at: what they pressed (`held`),
// or the last of the two sections' headers under them that is on the screen or past it, keeps its place -- a race's card
// went off the screen as it was gathered (review)
// shortcut: with Group rides' header in sight under them, the mode's own controls move as a race comes or goes by
// itself; hold the section touched last once that is met on a ride
function inPlace(draw, held) {
  const setup = $('.setup'), top = el => el.getBoundingClientRect().top, end = setup.getBoundingClientRect().bottom;
  const at = held || [$('#hMp'), $('#hMode')].find(h => top(h) < end), was = at && top(at);
  draw();
  const moved = at ? top(at) - was : 0;
  if (moved) setup.scrollTop += moved;
}
// The way round a ring that may be ridden either way (the maintainer, 2026-12-27; js/reverse.js): beside its start and
// finish, each way with records of its own, told apart by the clock's hands. A linked ride's is its host's, whatever
// route the member's own card shows.
function renderRouteWay(r, room) {
  const on = (room && ROUTES.find(x => x.id === room.route)) || r, both = !!(on.of || on.both_ways);
  $('#routeWayField').classList.toggle('hidden', !both); $('#routeWayHint').classList.toggle('hidden', !both);
  $('#routeWay').value = on.of ? 'reverse' : 'forward'; $('#routeWay').disabled = !!room;
  if (both) $('#routeWayHint').textContent = clockwise(on) ? t('way.clockwise') : t('way.counter');
}
// a ring's way round as the map shows it, north up: by the area its points go round
const clockwise = r => r.pts.reduce((a, p, i) => { const q = r.pts[(i + 1) % r.pts.length]; return a + (q[1] - p[1]) * (q[0] + p[0] - 2 * r.pts[0][0]); }, 0) > 0;
function readRouteWay() {
  const r = ROUTES.find(x => x.id === routeSel), ring = ROUTES.find(x => x.id === baseId(r));
  inPlace(() => pickRoute(($('#routeWay').value === 'reverse' ? reverseOf(ring) : ring).id), $('#routeWay'));
}
function renderStartAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], c = startChoice(r), room = typeof MP !== 'undefined' && mpStartTarget();
  const points = routePoints(r).length > 0;
  renderRouteWay(r, room);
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
  if (c.from === START_FROM.KM && c.km > 0 && c.km >= startLimitKm(r)) hint.textContent = t('start.loopMax', { len, km: kmWords(s.m) });
  else if (s.last) hint.textContent = s.m ? t('start.lastAt', { km: kmWords(s.m) }) : t('start.lastNone');
  // a point named in full: a phone's select cuts a long one
  else if (s.point) hint.textContent = t('start.atPoint', { place: pointWords(s.point), len });
  else hint.textContent = t('start.at', { km: kmWords(s.m), len });
}
// the route block's finish: a choice, a kilometre or a point, and a line saying what it makes of the ride; a linked
// ride's is its host's, a workout has none
function renderFinishAt(r, room) {
  const c = finishChoice(r), offered = routePoints(r), points = offered.length > 0;
  const plan = !room && settings.mode === 'plan';
  // shown at the route's end where no point is left past the start, or none was once the start passed them all
  const at = c.at === FINISH_AT.POINT && (!points || c.point === FINISH_AT.END) ? FINISH_AT.END : c.at;
  $('#finishAt').querySelector('option[value="point"]').hidden = !points;
  $('#finishAt').value = at;
  if (document.activeElement !== $('#finishKm')) $('#finishKm').value = c.km || '';
  $('#finishKm').max = kmWords(startSpan(r).L).replace(',', '.');
  $('#finishKmField').classList.toggle('hidden', c.at !== FINISH_AT.KM);
  $('#finishPointField').classList.toggle('hidden', at !== FINISH_AT.POINT);
  fillPoints($('#finishPoint'), offered, c.point);
  // a workout has none: what was chosen stands shut in its place -- its rows gone, the page slid under the section as the
  // mode changed, its top out of sight (the maintainer, 2027-01-02)
  // shortcut: the line below says more in a free ride or a race than in a workout, and on a page narrower than a
  // computer's the mode still moves the page by one to three lines of it; hold the longest's room when somebody minds
  $('#finishAt').disabled = $('#finishKm').disabled = $('#finishPoint').disabled = !!room || plan;
  const hint = $('#finishHint'), span = startSpan(r);
  if (room) {
    // the laps of an event's race are the member's own; without a bib they are not known, and nothing is said of them
    const on = ROUTES.find(x => x.id === room.route) || r, laps = room.me ? room.me.laps : room.event ? 0 : 1;
    const turns = room.kind === 'race' && laps ? turnWords(on, room.start_m || 0, laps) : '';
    hint.textContent = room.finish_m == null ? (t('finish.roomEnd') + ' ' + turns).trim() : t('finish.room', { km: kmWords(room.finish_m) });
    return;
  }
  if (plan) { hint.textContent = t('finish.plan'); return; }
  const start = resolveStart(r).m, f = resolveFinish(r), len = kmWords(span.L);
  // a free ride's finish of its own is an arch it rides on past
  const free = settings.mode === 'free' ? ' ' + t('finish.free') : '';
  if (f.beyond) hint.textContent = t('finish.beyond', { len });
  else if (f.m == null) hint.textContent = (settings.mode === 'race' && turnWords(r, start, mpLaps())) || t('finish.line');
  else if (f.point) hint.textContent = t('finish.atPoint', { place: pointWords(f.point), ride: kmWords(rideLength(r, start, f.m)) }) + free;
  else hint.textContent = t('finish.at', { km: kmWords(f.m), ride: kmWords(rideLength(r, start, f.m)) }) + free;
}
// the choice and the chosen route's kilometre; one past the route's limit becomes the limit, in the field too
function readStartAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], typed = parseFloat(String($('#startKm').value).replace(',', '.'));
  let km = isFinite(typed) && typed > 0 ? Math.round(typed * 10) / 10 : 0;
  if (km > startLimitKm(r)) { km = startLimitKm(r); $('#startKm').value = km; }
  settings.start = { from: $('#startFrom').value };
  settings.startKm = Object.assign({}, settings.startKm, { [r.id]: km });
  if ($('#startPoint').value) settings.startPoint = Object.assign({}, settings.startPoint, { [r.id]: $('#startPoint').value });
  saveSettings(); renderStartSum();
}
// The checkpoints a ride is timed at (the maintainer, 2026-11-30): the route's points it rides through, each route's
// ticked kept with the settings -- a ride or race together's its host's: all but at its start's and its finish's
// places, under their arches, and, ridden in one lap, those past its finish, where nobody is timed (the maintainer,
// 2026-12-24). A race of several laps passes these on the laps before its last.
function controlChoices(r, startM, finishM, laps = 1) {
  const L = startSpan(r).L, on = (a, b) => ((b - a) % L + L) % L, apart = (a, b) => Math.min(on(a, b), on(b, a));
  const lap = raceLap(r, startM, finishM), away = (p, m) => apart(p.m, m) >= SAME_PLACE_M;
  return routePoints(r).filter(p => away(p, startM) && away(p, startM + lap) && (laps > 1 || on(startM, p.m) < lap));
}
// the metres of route r's points the member ticked, those not offered now with them
function tickedControls(r) {
  const mine = (settings.controls || {})[r.id];
  return [...new Set((Array.isArray(mine) ? mine : []).map(m => (pointNear(r, m) || {}).m))].filter(m => m != null).sort((a, b) => a - b);
}
// the ticked ones a ride of the member's own on route r is timed at, in their order along the route, ten at most
function ownControls(r, startM, finishM, laps) {
  const offered = new Set(controlChoices(r, startM, finishM, laps).map(p => p.m));
  return tickedControls(r).filter(m => offered.has(m)).slice(0, MAX_CONTROLS);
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
// A race's alone (the maintainer, 2026-11-30): a free ride and a workout time nobody, so offer none. A linked ride's are
// its host's: those the site keeps for it, no other, on its route and not the one chosen here -- as many as the line over
// Start and its card count (review)
const racesControls = () => settings.mode === 'race';
function renderControls(r, room) {
  const box = $('#routeControls'), list = $('#routeControlList'), on = room ? ROUTES.find(x => x.id === room.route) || r : r;
  const own = [r, resolveStart(r).m, resolveFinish(r).m, mpLaps()];
  const offered = room ? (room.controls || []).map(m => pointNear(on, m) || { m }) : racesControls() ? controlChoices(...own) : [];
  const ticked = new Set(room ? offered.map(p => p.m) : ownControls(...own));
  box.classList.toggle('hidden', !offered.length); $('#controlsMost').classList.toggle('hidden', !!room || offered.length <= MAX_CONTROLS);
  // built again only for other points: a box just ticked keeps the keyboard's focus
  const key = on.id + ':' + offered.map(p => p.m).join(',');
  if (list.dataset.key !== key) {
    list.dataset.key = key; list.innerHTML = '';
    offered.forEach(p => {
      const l = document.createElement('label'), i = document.createElement('input'), s = document.createElement('span');
      // the setup's own box, as on every other plate (the maintainer, 2026-12-23: a group ride window's, 22 px, before)
      l.className = 'chk'; i.type = 'checkbox'; i.value = String(p.m); s.textContent = p.name ? pointWords(p) : kmWords(p.m) + ' ' + t('u.km'); i.onchange = readControls;
      l.append(i, s); list.appendChild(l);
    });
  }
  // a linked ride's are its host's; ten at most
  list.querySelectorAll('input').forEach(i => { i.checked = ticked.has(+i.value); i.disabled = !!room || (!i.checked && ticked.size >= MAX_CONTROLS); });
}
function readControls() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0];
  // a point not offered now -- past this finish, under its arch -- keeps its tick for a start and finish that offer it
  // shortcut: of more than ten ticked over several finishes those past the tenth stand here unticked and go as a box is
  // pressed; kept apart if a rider ever ticks so many
  const boxes = [...$('#routeControlList').querySelectorAll('input')], listed = new Set(boxes.map(i => +i.value));
  const ticked = boxes.filter(i => i.checked).map(i => +i.value).slice(0, MAX_CONTROLS);
  settings.controls = Object.assign({}, settings.controls, { [r.id]: tickedControls(r).filter(m => !listed.has(m)).concat(ticked).sort((a, b) => a - b) });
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
