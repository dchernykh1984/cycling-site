'use strict';
/* ---------------- HUD ---------------- */
let hudAcc = 0, toastT = 0, trainerSaid = null; // trainerSaid: the trainer's trouble the ride already said out loud
// a line keeps the place it was said in to its end: said over the countdown, it keeps clear of the digits -- moved as
// the countdown went, it jumped 42 px while read (review, 2026-12-06)
// keep: words to be read whole -- they wait their turn while other words are shown, and come back after words that
// took their place before they were read: a meter's calibration said as a ride starts, the race's bib or the free
// ride's word coming a moment later (review, 2026-12-16)
let toastKept = [], toastNow = null;
function toast(t, dur, keep) {
  if (keep && toastT > 0) { toastKept.push([t, dur]); return; }
  if (toastNow && toastNow.keep && toastT > 0 && toastNow.t !== t) toastKept.unshift([toastNow.t, toastNow.dur]);
  const el = $('#toast'); el.textContent = t; el.classList.add('show'); toastT = dur || 2.5; toastNow = { t, dur, keep: !!keep };
  sayOverCard();
  el.classList.toggle('with-count', $('#hud').classList.contains('counting'));
}
// a frame's time of the line shown; once it is over, the next one kept
function toastTick(dt) { if (toastT > 0) { toastT -= dt; if (toastT <= 0) $('#toast').classList.remove('show'); } else if (toastKept.length) toast(...toastKept.shift(), true); }
// On a phone held upright a line stands over the map card as tall as it is when said -- a kids' route's stars, a
// street's name -- and keeps that place while read: following the card, it jumped 35 px as a street's name came and
// went (review, 2026-12-08). A street's name that may yet come under the map is counted in, two lines of it: one
// coming lifted the card 13-27 px under the line. Read once a line, not every frame, and not while the card is hidden
// (the menu's): it then read 0 px; again as the phone is turned, the card another
function sayOverCard() { if ($('#hudTR').offsetHeight) $('#hud').style.setProperty('--tr-h', cardRoom() + 'px'); }
// the map card's height, a street's name that may yet come under the map counted in
function cardRoom() {
  const st = $('#hudStreet'), cs = getComputedStyle(st), two = 2 * parseFloat(cs.lineHeight) + parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
  const named = world && world.T && world.T.streets && world.T.streets.length;
  return $('#hudTR').offsetHeight + (named ? Math.max(0, two - st.offsetHeight) : 0);
}
addEventListener('resize', () => { if ($('#toast').classList.contains('show')) sayOverCard(); });
// the countdown over the scene: the seconds left, then "go", gone GO_SHOWN_S after the start (js/ride.js)
const COUNT_DIGITS_S = 10;
// (the HUD's words keep their own place while it shows: raised over a kids' route's star count, a ride together's first
// words ran across its digits on a phone held upright, review 2026-12-06)
function showCount() {
  const el = $('#count'), on = cdT > -GO_SHOWN_S; $('#hud').classList.toggle('counting', on);
  if (!on) { el.classList.add('hidden'); return; }
  // a workout waits for its rider's first turn of the pedals, and says so in place of the seconds
  if (phase === 'countdown' && waitsForPedals()) { el.classList.add('long'); el.textContent = t('count.pedal'); return; }
  // a wait of minutes or days on a ride's start line: the time left alone, smaller -- on the line it can only be the
  // start's; the last ten seconds large
  const n = Math.ceil(cdT), long = n > COUNT_DIGITS_S; el.classList.toggle('long', long);
  el.textContent = long ? fmtCountdown(n) : n > 0 ? n : t('count.go');
}
function gradeColor(g) { const p = g * 100; if (p < -1.5) return 'rgba(61,123,182,.85)'; if (p < 2) return 'rgba(76,124,85,.85)'; if (p < 5) return 'rgba(214,160,40,.88)'; if (p < 8) return 'rgba(214,110,40,.9)'; return 'rgba(195,50,59,.92)'; }
// A race is ridden to its finish once: its kilometres, the bar under them and its strip are told against its whole way.
// Past its line its rider rides on round the lap, as in any other ride (the maintainer, 2026-12-31: the kilometres stood
// still there, and the ride read as over). Which of the two is told by the rider in view: one of the race watched past
// the line, from a race still on, has a lap's strip (js/watch.js)
const raceOnce = () => rideMode === 'race' && !world.endless;
const toFinish = () => { const w = Watch.who; return raceOnce() && (w && groupRide && w.gid === groupRide.gid ? w.s < world.FIN : me.finishT == null); };
const shownM = () => (raceOnce() && !toFinish() ? world.T.L : world.FIN - world.S0);
let profBase = null, profScale = null, profM = null; // the strip as drawn: its picture, its heights, the metres it shows
function drawProfileBase() {
  const cv = $('#profile'); if (!cv || !world) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2), w = cv.clientWidth || 300, h = cv.clientHeight || 60;
  cv.width = w * dpr; cv.height = h * dpr; profBase = document.createElement('canvas'); profBase.width = cv.width; profBase.height = cv.height;
  const g = profBase.getContext('2d'), T = world.T, a = world.S0, b = a + (profM = shownM()), o = {};
  let mn = 1e9, mx = -1e9; const ys = [];
  for (let i = 0; i <= 200; i++) { const y = sampleAt(T, a + (b - a) * i / 200, o).y; ys.push(y); mn = Math.min(mn, y); mx = Math.max(mx, y); }
  const rng2 = Math.max(30, mx - mn); profScale = { mn, rng: rng2 };
  g.beginPath(); g.moveTo(0, cv.height);
  ys.forEach((y, i) => g.lineTo(i / 200 * cv.width, cv.height - 6 * dpr - (y - mn) / rng2 * (cv.height - 14 * dpr)));
  g.lineTo(cv.width, cv.height); g.closePath(); g.fillStyle = 'rgba(243,246,249,.22)'; g.fill();
  g.lineWidth = 1.5 * dpr; g.strokeStyle = 'rgba(243,246,249,.85)'; g.beginPath(); ys.forEach((y, i) => { const X = i / 200 * cv.width, Y = cv.height - 6 * dpr - (y - mn) / rng2 * (cv.height - 14 * dpr); i ? g.lineTo(X, Y) : g.moveTo(X, Y); }); g.stroke();
  g.fillStyle = 'rgba(243,246,249,.7)'; g.font = (11 * dpr) + 'px Golos Text, sans-serif'; g.fillText(Math.round(mx) + ' ' + t('u.m'), 6 * dpr, 13 * dpr); g.fillText(Math.round(mn) + ' ' + t('u.m'), 6 * dpr, cv.height - 4 * dpr);
}
function drawProfile() {
  const cv = $('#profile'); if (!profBase) return;
  if (profM !== shownM()) drawProfileBase(); // the line passed, or another rider in view
  const g = cv.getContext('2d'), dpr = cv.width / (cv.clientWidth || 1);
  g.clearRect(0, 0, cv.width, cv.height); g.drawImage(profBase, 0, 0);
  // a race ridden to its finish once goes along it all; any other ride round its lap -- a ride together too, a race
  // with no finish whose strip is one lap: from the second its marks stood at the strip's end (review)
  const span = shownM(), pr = profScale, o = {}, once = toFinish();
  const mark = (R, c, r) => { const rel = R.s - world.S0, f = !once ? (((rel % span) + span) % span) / span : clamp(rel / span, 0, 1), y = sampleAt(world.T, R.s, o).y; const X = f * cv.width, Y = cv.height - 6 * dpr - (y - pr.mn) / pr.rng * (cv.height - 14 * dpr); g.fillStyle = c; g.beginPath(); g.arc(X, Y, r * dpr, 0, 7); g.fill(); };
  bots.forEach(b => mark(b, '#' + b.color.toString(16).padStart(6, '0'), 3));
  mark(me, '#ffffff', 6); mark(me, '#C3323B', 4);
  const w = Watch.who; // the rider watched, as large as one's own, in their colour (js/watch.js)
  if (w) { mark(w, '#ffffff', 6); mark(w, '#' + w.color.toString(16).padStart(6, '0'), 4); }
}
// A ride's line on the mini-map: a short stick across the road where it is, dark-edged to stand off the road's own
// line -- in one colour, or in two, half each, where the start's line is the finish's too. No word by it: a rider
// knows what stands across the road at the two ends of a ride (the maintainer, 2026-12-13: without them the map did
// not say where the ride begins and where it ends).
const MINI_START = '#37B36B', MINI_FINISH = '#F3F6F9', MINI_STICK = 20;
function miniLine(g, P, T, s, colours) {
  const o = sampleAt(T, s, {}), [x, y] = P(o.x, o.z), n = Math.hypot(o.rx, o.rz) || 1, dx = o.rx / n * MINI_STICK, dy = o.rz / n * MINI_STICK;
  const stroke = (from, to, colour, width) => { g.strokeStyle = colour; g.lineWidth = width; g.beginPath(); g.moveTo(x + dx * from, y + dy * from); g.lineTo(x + dx * to, y + dy * to); g.stroke(); };
  g.lineCap = 'butt';
  stroke(-1.15, 1.15, 'rgba(11,18,32,.85)', 10);
  colours.forEach((c, i) => stroke(-1 + 2 * i / colours.length, -1 + 2 * (i + 1) / colours.length, c, 6));
  g.lineCap = 'round';
}
function drawMini() {
  const cv = $('#mini'), g = cv.getContext('2d'), T = world.T, W = cv.width, H = cv.height;
  g.clearRect(0, 0, W, H);
  const sx = T.maxX - T.minX, sz = T.maxZ - T.minZ, sc = (W - 40) / Math.max(sx, sz), ox = (W - sx * sc) / 2, oz = (H - sz * sc) / 2;
  const P = (x, z) => [ox + (x - T.minX) * sc, oz + (z - T.minZ) * sc];
  g.lineWidth = 6; g.strokeStyle = 'rgba(243,246,249,.35)'; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath();
  for (let i = 0; i < T.N; i += 4) { const p = P(T.X[i], T.Z[i]); i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); } g.stroke();
  // the ride's lines, under the riders: the start's and the finish's, or the one that is both
  const lines = rideLines(world);
  if (lines.finish == null) miniLine(g, P, T, lines.start, [MINI_START, MINI_FINISH]);
  else { miniLine(g, P, T, lines.start, [MINI_START]); miniLine(g, P, T, lines.finish, [MINI_FINISH]); }
  const o = {};
  bots.forEach(b => { sampleAt(T, b.s, o); const p = P(o.x, o.z); g.fillStyle = '#' + b.color.toString(16).padStart(6, '0'); g.beginPath(); g.arc(p[0], p[1], 6, 0, 7); g.fill(); });
  const big = (R, c) => { sampleAt(T, R.s, o); const p = P(o.x, o.z); g.fillStyle = '#fff'; g.beginPath(); g.arc(p[0], p[1], 11, 0, 7); g.fill(); g.fillStyle = c; g.beginPath(); g.arc(p[0], p[1], 8, 0, 7); g.fill(); };
  big(me, '#C3323B');
  if (Watch.who) big(Watch.who, '#' + Watch.who.color.toString(16).padStart(6, '0')); // the rider watched, as large (js/watch.js)
  world.lms.forEach(l => { if (!sightTold(world.T, l)) return; const q = P(l.x, l.z); if (q[0] < 0 || q[1] < 0 || q[0] > W || q[1] > H) return; g.save(); g.translate(q[0], q[1]); g.rotate(Math.PI / 4); g.fillStyle = '#E5A23A'; g.fillRect(-6, -6, 12, 12); g.restore(); });
  g.fillStyle = 'rgba(243,246,249,.6)'; g.font = '600 18px Golos Text, sans-serif'; g.fillText(t('map.north'), W - 26, 24);
  // the wind ridden in, as it blows over the map, north up: an arrow the way it goes and its speed
  if (rideWind) {
    const [dx, dy] = windArrow(rideWind.from), cx = 40, cy = 40, r = 24;
    g.strokeStyle = g.fillStyle = 'rgba(243,246,249,.92)'; g.lineWidth = 5; g.lineCap = 'round';
    g.beginPath(); g.moveTo(cx - dx * r, cy - dy * r); g.lineTo(cx + dx * (r - 10), cy + dy * (r - 10)); g.stroke();
    g.beginPath(); g.moveTo(cx + dx * (r + 4), cy + dy * (r + 4)); g.lineTo(cx + dx * (r - 12) - dy * 10, cy + dy * (r - 12) + dx * 10);
    g.lineTo(cx + dx * (r - 12) + dy * 10, cy + dy * (r - 12) - dx * 10); g.closePath(); g.fill();
    g.font = '700 22px Golos Text, sans-serif'; g.textAlign = 'center'; g.fillText(Math.round(rideWind.ms) + ' ' + t('u.ms'), cx, cy + r + 30); g.textAlign = 'start';
  }
}
// Where the rider in view is (js/watch.js): the grade strip over the map; the wind as they feel it there -- ahead,
// behind or from the side --, tail m/s behind them; the street ridden, under the map, its name where the map has one
function placeHUD(R, grade, tail) {
  $('#vGrade').textContent = fmtPct(grade * 100); $('#grade').style.background = gradeColor(grade);
  const hw = $('#hudWind'); hw.classList.toggle('hidden', !rideWind);
  if (rideWind) hw.textContent = tail > .5 ? t('wind.tail', { v: fmt1(tail) }) : tail < -.5 ? t('wind.head', { v: fmt1(-tail) }) : t('wind.cross');
  const street = streetAt(world.T, R.s), hs = $('#hudStreet'), named = street ? L(street) : '';
  if (hs.textContent !== named) hs.textContent = named;
  hs.classList.toggle('hidden', !named);
}
// the ride's time, its word left out from the first hour on: "1:00:00" says it itself, and the two did not fit their
// cell in any language -- "t..." stood after the figure (audit, 2026-12-24)
const HOUR_S = 3600;
function timeSaid(s) { const b = $('#vTime'); b.textContent = s != null ? fmtTime(s) : '—'; b.nextElementSibling.hidden = s >= HOUR_S; }
// The HUD of the rider watched (js/watch.js; specs/715-watching-riders), as their own HUD shows it as far as the site
// sends it: their speed, power, cadence and place on the road, and to a member who may watch them their HUD's own --
// its time and climbing, the pulse and its zone where the pulse goes (live.figures_for), the gear ridden, the lock, the
// average under the power and a workout's step, its target and its list (the maintainer, 2026-12-23: all of it to
// see, nothing to press). What an older page does not send reads a dash, its plate put away as one's own is without
// its device. Their distance: of a ride or race of the watcher's, counted as the watcher's is, its laps or its whole
// (js/ride.js); another's from their own start as their page counts it -- an older page's, their place on the lap
function watchedHUD(inp) {
  const b = Watch.who, h = b.hud || {}, T = world.T, span = world.FIN - world.S0;
  const shared = !!groupRide && b.gid === groupRide.gid, lapAt = ((b.s % T.L) + T.L) % T.L;
  // in a race together by where they are on its way; else the metres ridden, which are not the same for one who turned round
  const place = shared ? Math.max(0, b.s - world.S0) : lapAt, once = shared && raceOnce(), from = once ? place : b.riddenM ?? place, home = once && from >= span; // past the race's line they ride on, as one's own does
  $('#vSpeed').textContent = Math.round(b.v * 3.6); $('#uSpeed').textContent = t('u.kmh');
  $('#vDist').textContent = fmt1(from / 1000);
  $('#uDist').textContent = !shared || home ? t('u.km') : once ? t('hud.ofKm', { total: fmt1(span / 1000) }) : t('hud.lapKm', { lap: Math.floor(place / span) + 1 });
  $('#vGain').textContent = h.gain_m != null ? Math.round(h.gain_m) : '—';
  timeSaid(h.ride_s);
  const going = !!h.plan && !h.plan.over; // a workout under way: its share ridden, its step's figures
  const prog = going ? h.plan.progress : home ? (from % T.L) / T.L : once ? from / span : shared ? (place % span) / span : lapAt / T.L;
  $('#vProg').style.width = clamp(prog * 100, 0, 100).toFixed(1) + '%';
  // a finished rider rides on at no power the table names; their figures as their page sends them, a dash for a
  // cadence it reads none of
  $('#vPower').textContent = Math.round(b.P || 0); $('#uPower').textContent = t('u.w');
  $('#vCad').textContent = b.cad == null ? '—' : Math.round(b.cad);
  const hr = b.hrNow != null ? Math.round(b.hrNow) : null, hb = $('#hrBox'), z = hr != null ? h.hr_zone : null;
  hb.classList.toggle('hidden', hr == null && !h.hr_strap); // kept, a dash, while a strap is on and silent
  $('#vHR').textContent = hr != null ? hr : '—';
  if (z) { $('#uHR').textContent = t('hud.hrZone', { z }); hb.style.setProperty('--zone', ZONE_BG[z].replace(/,[\d.]+\)$/, ',1)')); }
  else { $('#uHR').textContent = t('u.bpm'); hb.style.removeProperty('--zone'); }
  const g = h.gear, gb = $('#gearBox');
  gb.classList.toggle('hidden', !g);
  // as js/gears.js gearText says it: a dash while the shifter tells neither side
  if (g) { boardText($('#vGear'), g[0] || g[2] ? (g[0] || '–') + '×' + (g[2] || '–') : '—'); boardText($('#uGear'), g[1] && g[3] ? g[1] + '×' + g[3] : ''); }
  // the lock as their own plate shows it (js/lock.js renderLock): its room kept wherever it may hold, so nothing moves
  // as it opens and shuts (review), open or shut, coloured by how their trainer keeps the power; under the plate the
  // power a ride's lock holds -- a workout's is its step's target, on its own plate --, its steps not to be pressed
  const plate = $('#vPower').closest('.pbox'), look = h.lock || '', keeps = h.hold || '';
  plate.classList.toggle('lockable', !!look); plate.classList.toggle('lockshown', look === 'open' || look === 'shut'); plate.classList.toggle('shut', look === 'shut');
  if (plate.dataset.hold !== keeps) plate.dataset.hold = keeps;
  const lockW = h.lock_w != null ? h.lock_w + ' ' + t('u.w') : '', row = $('#lockRow'), was = row.classList.contains('hidden') + $('#lockW').textContent;
  boardText($('#lockW'), lockW); row.classList.toggle('hidden', !lockW);
  if (row.classList.contains('hidden') + lockW !== was) placeSteps(); // under the plate's middle, as one's own is
  // under the power: the step's average cadence in a workout, the ride's average power otherwise
  $('#avgLine').textContent = going ? (h.plan.avg_cad != null ? t('hud.avgCad', { c: h.plan.avg_cad }) : '') : h.avg_w != null ? t('hud.avgPower', { w: h.avg_w }) : '';
  // their workout: its target and list while it runs; over, its list as it ended, as their own page keeps it
  const plan = watchedPlan(h.plan);
  $('#target').classList.toggle('hidden', !plan || plan.over); $('#planList').classList.toggle('hidden', !plan);
  if (plan) drawPlan(plan, b.cad, b.P, hr);
  if (plan && plan.over) planOverShown();
  if (!plan || plan.over) { $('#vCad').className = ''; $('#vPower').className = ''; $('#vHR').className = ''; }
  const o = sampleAt(T, b.s, {});
  placeHUD(b, gradeAt(T, b.s), tailwind(rideWind, o.tx, o.tz));
  $('#uGrade').textContent = t('hud.grade'); $('#grade').classList.remove('two');
  // the member's segment windows put away (#hud.watching): the lines said keep no room beside them (review); a workout's
  // list is the watched rider's, its room kept while it shows; segHUD and updateHUD give the member's own back
  $('#hud').classList.remove('seg-on', 'seg-many'); $('#hud').classList.toggle('plan-on', !!plan);
  drawBoard(inp);
  fitPlates();
  drawMini(); drawProfile();
  updateTagText();
}
// The riders nearby: the rider in view and up to six around them, with the figures the member chose to see of each, in
// columns under their units (js/board.js boardRows, specs/714-board-fields). A rider the member may watch is a button
// (js/watch.js), and so is the watcher's own row while they watch: its words are what it shows, with what it does said
// to a screen reader. A rider to watch wears an eye in a column after the figures, said in words over the table while
// one shows (the interface's rule 8); the watcher's own row wears none -- "Back to me" says its way in words under the
// figures, and an arrow there stood unexplained (review). The column stands for a member beside whom such a rider
// rides at all, in the rows or beyond them: kept by the rows shown, it came and went as such a rider rode in and out of
// them, the names narrowing under it (review); no one else's table moves
function drawBoard(inp) {
  const board = $('#board'), eye = inView();
  board.classList.toggle('hidden', !bots.length);
  // board-on: the table shown -- for the rules that move the line said to make room for it (virtual-ride.css)
  $('#hud').classList.toggle('board-on', !!bots.length);
  if (!bots.length) return;
  // a race's order, its laps counted; any other ride's, those ahead on the road above, as near as the loop has them
  const all = [me].concat(bots).sort(gapsByLaps() ? (a, b) => (b.finishT != null ? 1e9 - b.finishT : b.s) - (a.finishT != null ? 1e9 - a.finishT : a.s)
    : (a, b) => roadGap(b, eye) - roadGap(a, eye));
  const from = clamp(all.indexOf(eye) - 3, 0, Math.max(0, all.length - BOARD_ROWS)), shown = all.slice(from, from + BOARD_ROWS);
  const pressed = r => (r === me ? !!Watch.who : !!(r.remote && r.watchable && r !== eye));
  board.classList.toggle('can-watch', !!Watch.who || bots.some(b => b.remote && b.watchable));
  board.classList.toggle('has-eye', shown.some(r => r !== me && pressed(r)));
  const n = boardRows(all, shown, { P: inp.P || 0, cad: inp.cad != null ? inp.cad : null, hr: Sensors.hr() }, eye, pressed);
  // the columns' count on the whole HUD: the table's width and the room a line said leaves it both read it
  $('#hud').style.setProperty('--n', n);
}
// a reading's devices on its plate, each its own (sourcesOf): written only as they change, the HUD drawn ten times a
// second
function showSources(sel, metric) {
  const el = $(sel), rows = sourcesOf(metric), said = JSON.stringify(rows);
  if (el.dataset.said === said) return;
  el.dataset.said = said;
  el.innerHTML = rows.map(([name, v]) => '<li><span>' + escapeHTML(name) + '</span><b>' + v + '</b></li>').join('');
  el.classList.toggle('hidden', !rows.length);
}
// a figure wider than its plate -- a sprint's four figures on a narrow one -- is drawn smaller to fit it, its place in
// the layout kept; one as wide as its plate is drawn whole. Written only as it changes, compared as written: the
// browser reads a style back rewritten (review, 2026-12-05)
function fitFigure(b) {
  const room = b.parentElement.clientWidth, wide = b.scrollWidth;
  if (!room) return; // a HUD hidden keeps its figures as drawn: let go, they ran past their plates
  const scale = wide > room ? (room / wide).toFixed(3) : '';
  if (b.dataset.fit === scale) return;
  b.dataset.fit = scale; b.style.transform = scale ? 'scale(' + scale + ')' : '';
}
// the words by a figure of the top row and on the map's card, drawn smaller where they do not fit beside or under it: a
// lap past nine, a gear after "km/h", a language's longer word, a font's wider letters were cut, each at a width of its
// own (review, 2026-12-25). Measured anew as the words, the room or the length of what stands beside them change
function fitWords(e) {
  const room = e.parentElement.clientWidth, said = [e.textContent, room, innerWidth, innerHeight, e.parentElement.textContent.length].join();
  if (!e.clientWidth || e.dataset.fit === said) return; // hidden, it is measured once it is seen
  e.dataset.fit = said; e.style.fontSize = '';
  // a word with a margin of its own inside takes a second look: the margin does not grow smaller with it
  for (let i = 0; i < 3 && e.scrollWidth > e.clientWidth; i++)
    e.style.fontSize = Math.floor(parseFloat(getComputedStyle(e).fontSize) * e.clientWidth / e.scrollWidth * 10) / 10 + 'px';
}
function fitPlates() {
  ['#vPower', '#vCad', '#vHR', '#vGear'].forEach(s => fitFigure($(s)));
  document.querySelectorAll('.tbar span, #uGrade, #hudWind, #hudStars span').forEach(fitWords);
}
// the way a wind blowing from `from` degrees (0 north, 90 east) goes over a north-up map: [right, down]
const windArrow = from => [Math.sin((from + 180) * Math.PI / 180), -Math.cos((from + 180) * Math.PI / 180)];
function updateHUD(inp, grade) {
  Watch.check(); // the watched rider gone, or the ride over: back to one's own (js/watch.js)
  // the site away a while: the member's own connection, said whoever is watched (review: drawn below the watched HUD's
  // return, it stood on through a watching the site answered again)
  $('#noSiteBanner').classList.toggle('hidden', !(typeof mpNoSite === 'function' && mpNoSite()));
  if (Watch.who) { watchedHUD(inp); return; }
  const spd = me.v * 3.6, st = me.stats, span = shownM(), done = clamp(me.s - world.S0, 0, span), once = toFinish();
  $('#coolBanner').classList.toggle('hidden', !me.cooling); // a race over: its rider cools down
  $('#ghostBanner').classList.toggle('hidden', me.cooling || !mpGhosts()); // a time trial's ghosts give no wake
  // the ride in one row: speed, distance, climbing, time; the bar under it is the route (or the plan) done
  $('#vSpeed').textContent = Math.round(Shown.of('speed', 'speed', spd)); // as the member chose to see the speed (Readings)
  $('#uSpeed').textContent = inp.direct ? t('u.kmh') + ', ' + gearLabel(gearF, gearR) : t('u.kmh');
  if (once) { $('#vDist').textContent = fmt1(done / 1000); $('#uDist').textContent = t('hud.ofKm', { total: fmt1(span / 1000) }); }
  else { $('#vDist').textContent = fmt1(st.dist / 1000); $('#uDist').textContent = raceOnce() ? t('u.km') : t('hud.lapKm', { lap: me.lap + 1 }); } // a race's laps end at its line
  $('#vGain').textContent = Math.round(st.gain || 0);
  timeSaid(raceT);
  const prog = rideMode === 'plan' && Work.active ? Work.progress() : once ? done / span : ((me.s - world.S0) % span) / span;
  $('#vProg').style.width = clamp(prog * 100, 0, 100).toFixed(1) + '%';
  // each reading on a plate of its own: the power large, the cadence and the heart rate beside it -- now, or their mean
  // over the seconds the member chose to see (Shown, js/bluetooth.js)
  const P = Shown.of('power', 'power', inp.P), cad = Shown.of('cadence', 'cadence', inp.cad);
  PowerLock.keeps(P, cad); // the lock's colour: how the trainer keeps the power held (js/lock.js)
  $('#vPower').textContent = Math.round(P);
  // a dash for a ride by a wheel's speed with no cadence sensor; one whose cranks stand reads 0, as its rows do
  $('#vCad').textContent = cad != null && cad > 0 ? Math.round(cad) : (inp.mode === 'speed' && cad == null ? '—' : '0');
  if (rideMode !== 'plan') { $('#vCad').className = ''; $('#vPower').className = ''; $('#vHR').className = ''; } // against a target in a plan only
  showSources('#srcPower', 'power'); showSources('#srcCadence', 'cadence'); showSources('#srcHr', 'hr');
  // the pulse's plate while a strap is connected, a dash on it while the strap is silent or off the chest: shown and
  // hidden with the pulse, it moved the other plates and a workout's target at every dropout (review, 2026-12-05)
  const hr0 = Shown.of('hr', 'hr', Sensors.hr()), hr = hr0 != null ? Math.round(hr0) : null, hb = $('#hrBox');
  hb.classList.toggle('hidden', Sensors.reading('hr') == null);
  $('#vHR').textContent = hr != null ? hr : '—';
  if (hr != null) { const z = hrZone(hr); $('#uHR').textContent = t('hud.hrZone', { z }); hb.style.setProperty('--zone', ZONE_BG[z].replace(/,[\d.]+\)$/, ',1)')); }
  else { $('#uHR').textContent = t('u.bpm'); hb.style.removeProperty('--zone'); }
  // The gear a shifter tells on a plate of its own beside the readings (the maintainer, 2026-12-12: read and written,
  // and shown nowhere on a ride by a power meter): the gear, its teeth under it; a dash while the shifter tells none,
  // the plate staying as the pulse's does. Not where the trainer rides by its gears -- a cadence sensor alone --,
  // whose own box says the gear ridden beside its buttons
  const told = shifterGear(), gb = $('#gearBox');
  gb.classList.toggle('hidden', !told || Sensors.mode() === 'cadence');
  if (told) {
    const [gear, teeth = ''] = gearText(told).split(' · ');
    if ($('#vGear').textContent !== gear) $('#vGear').textContent = gear;
    if ($('#uGear').textContent !== teeth) $('#uGear').textContent = teeth;
  }
  placeHUD(me, grade, me.tail || 0);
  const tg = Trainer.info(); $('#grade').classList.toggle('two', tg != null); $('#uGrade').textContent = tg != null ? t('hud.onTrainer', { p: fmtPct(tg) }) : t('hud.grade');
  // a trainer that does not ride the route -- another app or computer has it, or it refuses the grade -- says so in
  // words, and once a ride out loud why (not again each time a refusal comes and goes), when no other message is on
  // screen to cover it: the small "gradient" alone left a rider pedalling a resistance that was not the route's
  const trouble = Trainer.trouble(); $('#hudTrainer').classList.toggle('hidden', !trouble);
  if (trouble && trouble !== trainerSaid && toastT <= 0) { toast(trouble === 'control' ? t('bt.trainerNoCtrl') : t('dev.refusedGrade'), 8); trainerSaid = trouble; }
  // under the power: the step's average cadence in a plan, the ride's average power otherwise
  let avg = '';
  if (rideMode === 'plan' && Work.active && Work.idx >= 0) { const x = Work.ss[Work.idx]; if (x && x.n > 3) avg = t('hud.avgCad', { c: Math.round(x.sumCad / x.n) }); }
  else if (st.t > 10) avg = t('hud.avgPower', { w: Math.round(st.sumP / st.t) });
  $('#avgLine').textContent = avg;
  if (rideMode === 'plan') updatePlanHUD(cad, P, hr); // the figures against their target as they are shown
  // plan-on: a workout's list of steps and target shown -- for the rules that move the line said to make room for them
  // (virtual-ride.css); board-on, the table's, is drawBoard's
  $('#hud').classList.toggle('plan-on', rideMode === 'plan');
  drawBoard(inp);
  segHUD();
  // the figures fitted to their plates once a tick, after its writes: read in the middle, it took a layout pass of
  // its own (review, 2026-12-05)
  fitPlates();
  drawMini(); drawProfile();
  updateTagText();
}
