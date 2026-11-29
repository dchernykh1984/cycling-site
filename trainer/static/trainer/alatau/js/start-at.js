'use strict';
/* ---------------- Where a ride starts along its route ----------------
   (the maintainer, 2026-11-29) From the route's own start, from a kilometre the member names, or where they finished
   last time on that route -- metres past the route's own start line (S00, track.js). A loop takes any distance, round
   and round it; a route from one place to another keeps START_LEFT_M to ride, and one ridden to its finish last time
   starts from the beginning again. A ride or race together starts everyone at its host's start (group-ride.js). */
const START_LEFT_M = 500;
const START_FROM = { BEGIN: 'begin', KM: 'km', LAST: 'last' };
const startTracks = new Map();
// what a start may be on route r: its length, whether it loops, and the furthest one
function startSpan(r) {
  if (!startTracks.has(r.id)) startTracks.set(r.id, buildTrack(r));
  const T = startTracks.get(r.id), { FIN } = courseEnds(T, r);
  return { loop: T.loop, L: T.L, max: T.loop ? T.L : Math.max(0, FIN - COURSE_S0 - START_LEFT_M) };
}
// the start a distance names on route r: round a loop, held short of the finish of any other -- and what became of it
function startAt(r, m) {
  const span = startSpan(r), asked = Math.max(0, m || 0);
  if (span.loop) return { m: asked % span.L, wrapped: asked >= span.L, span };
  return { m: Math.min(asked, span.max), clamped: asked > span.max, span };
}
function startChoice() { return Object.assign({ from: START_FROM.BEGIN, km: 0 }, settings.start); }
// where a ride of the member's own on route r starts
function resolveStart(r) {
  const c = startChoice();
  if (c.from === START_FROM.KM) return startAt(r, c.km * 1000);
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
  const c = startChoice(), r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], room = typeof MP !== 'undefined' && mpStartTarget();
  // the kilometre the member is typing is theirs: "2." stays as typed until it is a number
  $('#startFrom').value = c.from; if (document.activeElement !== $('#startKm')) $('#startKm').value = c.km || '';
  $('#startKmField').classList.toggle('hidden', c.from !== START_FROM.KM);
  $('#startFrom').disabled = $('#startKm').disabled = !!room;
  const hint = $('#startHint');
  // a linked ride or race starts everyone at its host's start
  if (room) { hint.textContent = room.start_m ? t('start.room', { km: kmWords(room.start_m) }) : t('start.roomBegin'); return; }
  const s = resolveStart(r), len = kmWords(s.span.L);
  if (s.wrapped) hint.textContent = t('start.wrapped', { len, km: kmWords(s.m) });
  else if (s.clamped) hint.textContent = t('start.clamped', { len, km: kmWords(s.m), left: kmWords(START_LEFT_M) });
  else if (s.last) hint.textContent = s.m ? t('start.lastAt', { km: kmWords(s.m) }) : t('start.lastNone');
  else hint.textContent = t('start.at', { km: kmWords(s.m), len });
}
function readStartAt() {
  const km = parseFloat(String($('#startKm').value).replace(',', '.'));
  settings.start = { from: $('#startFrom').value, km: isFinite(km) && km > 0 ? Math.round(km * 10) / 10 : 0 };
  saveSettings(); renderStartSum();
}
