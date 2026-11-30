'use strict';
/* ---------------- Where a ride starts along its route ----------------
   (the maintainer, 2026-11-29) From the route's own start, from a kilometre the member names, or where they finished
   last time on that route -- metres past the route's own start line (S00, track.js). Each route keeps its own kilometre
   (the maintainer, 2026-11-29), and the field takes none past the route's limit: a loop's start short of its line again,
   one from one place to another keeping START_LEFT_M to ride; one ridden to its finish last time starts from the
   beginning again. A ride or race together starts everyone at its host's start (group-ride.js). */
const START_LEFT_M = 500;
// a loop's furthest start: this short of its own line, which would be its start again
const START_LOOP_SHORT_M = 100;
const START_FROM = { BEGIN: 'begin', KM: 'km', LAST: 'last' };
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
function startChoice(r) { return { from: (settings.start && settings.start.from) || START_FROM.BEGIN, km: (settings.startKm || {})[r.id] || 0 }; }
// the furthest kilometre the field takes on route r, a tenth down
const startLimitKm = r => Math.floor(startSpan(r).max / 100) / 10;
// where a ride of the member's own on route r starts
function resolveStart(r) {
  const c = startChoice(r);
  // held at the limit the field shows: a kilometre kept from before, or a route grown shorter, starts where it says
  if (c.from === START_FROM.KM) return startAt(r, Math.min(c.km, startLimitKm(r)) * 1000);
  if (c.from === START_FROM.LAST) return Object.assign(startAt(r, (settings.resume || {})[r.id] || 0), { last: true });
  return startAt(r, 0);
}
// The ride over, on its way back to the menu: where it ended, for "where I finished last time" -- the beginning again
// for a route from one place to another ridden to its finish. A ride left on its start line rode nothing: the last
// one ridden stays where it ended.
function rememberEnd() {
  if (!world || !me || !(me.stats.dist > 0)) return;
  const T = world.T, past = me.s - world.S00;
  const m = T.loop ? ((past % T.L) + T.L) % T.L : me.s >= world.FIN1 - 1 ? 0 : Math.max(0, past);
  settings.resume = Object.assign({}, settings.resume, { [world.route.id]: Math.round(m) });
  saveSettings();
}
const kmWords = m => fmt1(m / 1000);
/* ---- the route block's start: a choice, a kilometre, and a line saying where that is on the chosen route ---- */
function renderStartAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], c = startChoice(r), room = typeof MP !== 'undefined' && mpStartTarget();
  // the kilometre the member is typing is theirs: "2." stays as typed until it is a number
  $('#startFrom').value = c.from; $('#startKm').max = startLimitKm(r);
  if (document.activeElement !== $('#startKm')) $('#startKm').value = Math.min(c.km, startLimitKm(r)) || '';
  $('#startKmField').classList.toggle('hidden', c.from !== START_FROM.KM);
  $('#startFrom').disabled = $('#startKm').disabled = !!room;
  const hint = $('#startHint');
  // a linked ride or race starts everyone at its host's start
  if (room) { hint.textContent = room.start_m ? t('start.room', { km: kmWords(room.start_m) }) : t('start.roomBegin'); return; }
  const s = resolveStart(r), len = kmWords(s.span.L);
  // at the route's limit, the reason there is no further
  if (c.from === START_FROM.KM && c.km > 0 && c.km >= startLimitKm(r)) hint.textContent = s.span.loop ? t('start.loopMax', { len, km: kmWords(s.m) }) : t('start.clamped', { len, km: kmWords(s.m), left: kmWords(START_LEFT_M) });
  else if (s.last) hint.textContent = s.m ? t('start.lastAt', { km: kmWords(s.m) }) : t('start.lastNone');
  else hint.textContent = t('start.at', { km: kmWords(s.m), len });
}
// the choice and the chosen route's kilometre; one past the route's limit becomes the limit, in the field too
function readStartAt() {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], typed = parseFloat(String($('#startKm').value).replace(',', '.'));
  let km = isFinite(typed) && typed > 0 ? Math.round(typed * 10) / 10 : 0;
  if (km > startLimitKm(r)) { km = startLimitKm(r); $('#startKm').value = km; }
  settings.start = { from: $('#startFrom').value };
  settings.startKm = Object.assign({}, settings.startKm, { [r.id]: km });
  saveSettings(); renderStartSum();
}
