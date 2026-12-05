'use strict';
/* ---------------- HUD ---------------- */
let hudAcc = 0, toastT = 0, trainerSaid = null; // trainerSaid: the trainer's trouble the ride already said out loud
function toast(t, dur) { const el = $('#toast'); el.textContent = t; el.classList.add('show'); toastT = dur || 2.5; }
// the countdown over the scene: the seconds left, then "go", gone 0.8 s after the start
const COUNT_DIGITS_S = 10;
function showCount() {
  const el = $('#count'); if (cdT < -0.8) { el.classList.add('hidden'); return; }
  // a workout waits for its rider's first turn of the pedals, and says so in place of the seconds
  if (phase === 'countdown' && waitsForPedals()) { el.classList.add('long'); el.textContent = t('count.pedal'); return; }
  // a wait of minutes or days on a ride's start line: the time left alone, smaller -- on the line it can only be the
  // start's; the last ten seconds large
  const n = Math.ceil(cdT), long = n > COUNT_DIGITS_S; el.classList.toggle('long', long);
  el.textContent = long ? fmtCountdown(n) : n > 0 ? n : t('count.go');
}
function gradeColor(g) { const p = g * 100; if (p < -1.5) return 'rgba(61,123,182,.85)'; if (p < 2) return 'rgba(76,124,85,.85)'; if (p < 5) return 'rgba(214,160,40,.88)'; if (p < 8) return 'rgba(214,110,40,.9)'; return 'rgba(195,50,59,.92)'; }
let profBase = null, profScale = null;
function drawProfileBase() {
  const cv = $('#profile'); if (!cv || !world) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2), w = cv.clientWidth || 300, h = cv.clientHeight || 60;
  cv.width = w * dpr; cv.height = h * dpr; profBase = document.createElement('canvas'); profBase.width = cv.width; profBase.height = cv.height;
  const g = profBase.getContext('2d'), T = world.T, a = world.S0, b = world.FIN, o = {};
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
  const cv = $('#profile'); if (!profBase) return; const g = cv.getContext('2d'), dpr = cv.width / (cv.clientWidth || 1);
  g.clearRect(0, 0, cv.width, cv.height); g.drawImage(profBase, 0, 0);
  const span = world.FIN - world.S0, pr = profScale, o = {};
  const mark = (R, c, r) => { const rel = R.s - world.S0, f = rideMode !== 'race' && world.T.loop ? (((rel % span) + span) % span) / span : clamp(rel / span, 0, 1), y = sampleAt(world.T, R.s, o).y; const X = f * cv.width, Y = cv.height - 6 * dpr - (y - pr.mn) / pr.rng * (cv.height - 14 * dpr); g.fillStyle = c; g.beginPath(); g.arc(X, Y, r * dpr, 0, 7); g.fill(); };
  bots.forEach(b => mark(b, '#' + b.color.toString(16).padStart(6, '0'), 3));
  mark(me, '#ffffff', 6); mark(me, '#C3323B', 4);
}
function drawMini() {
  const cv = $('#mini'), g = cv.getContext('2d'), T = world.T, W = cv.width, H = cv.height;
  g.clearRect(0, 0, W, H);
  const sx = T.maxX - T.minX, sz = T.maxZ - T.minZ, sc = (W - 40) / Math.max(sx, sz), ox = (W - sx * sc) / 2, oz = (H - sz * sc) / 2;
  const P = (x, z) => [ox + (x - T.minX) * sc, oz + (z - T.minZ) * sc];
  g.lineWidth = 6; g.strokeStyle = 'rgba(243,246,249,.35)'; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath();
  for (let i = 0; i < T.N; i += 4) { const p = P(T.X[i], T.Z[i]); i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); } g.stroke();
  const o = {};
  bots.forEach(b => { sampleAt(T, b.s, o); const p = P(o.x, o.z); g.fillStyle = '#' + b.color.toString(16).padStart(6, '0'); g.beginPath(); g.arc(p[0], p[1], 6, 0, 7); g.fill(); });
  sampleAt(T, me.s, o); const p = P(o.x, o.z);
  g.fillStyle = '#fff'; g.beginPath(); g.arc(p[0], p[1], 11, 0, 7); g.fill(); g.fillStyle = '#C3323B'; g.beginPath(); g.arc(p[0], p[1], 8, 0, 7); g.fill();
  world.lms.forEach(l => { if (l.dist > 700) return; const q = P(l.x, l.z); if (q[0] < 0 || q[1] < 0 || q[0] > W || q[1] > H) return; g.save(); g.translate(q[0], q[1]); g.rotate(Math.PI / 4); g.fillStyle = '#E5A23A'; g.fillRect(-6, -6, 12, 12); g.restore(); });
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
// a reading's devices on its plate, each its own (sourcesOf): written only as they change, the HUD drawn ten times a
// second
function showSources(sel, metric) {
  const el = $(sel), rows = sourcesOf(metric), said = JSON.stringify(rows);
  if (el.dataset.said === said) return;
  el.dataset.said = said;
  el.innerHTML = rows.map(([name, v]) => '<li><span>' + escapeHTML(name) + '</span><b>' + v + '</b></li>').join('');
  el.classList.toggle('hidden', !rows.length);
}
// A figure wider than its room is drawn smaller to fit it, its place in the layout kept, so that nothing by it moves
// (review, 2026-12-05): where the plates share the column, the room is its plate's -- a sprint's four figures on a
// tablet's column or the narrowest phones, a pulse on an iPad mini held upright --; where a plate is as wide as it
// shows (a computer), the three figures' room it keeps, the figure drawn into it from its left -- a sprint past 999 W
// widened the power's plate and threw a workout's target over the plates. A figure as wide as its room is drawn whole.
// What was written is held and compared as written: the browser reads a style back rewritten.
function fitFigure(b) {
  const sized = getComputedStyle(b.closest('.panel')).flexBasis === 'auto';
  const kept = sized ? parseFloat(getComputedStyle(b, '::after').width) : NaN; // the pulse's keeps none: its plate grows
  const room = sized ? (kept > 0 ? kept : Infinity) : b.parentElement.clientWidth, wide = b.scrollWidth;
  // the width scrolled is a whole pixel, the room kept a fraction of one: 80 against 79.56 drew every cadence at 0.995
  const scale = room > 0 && wide > Math.ceil(room) ? (room / wide).toFixed(3) : '', drawn = scale && (sized ? 'kept ' : '') + scale;
  if (b.dataset.fit === drawn) return;
  b.dataset.fit = drawn;
  b.style.transform = scale ? 'scale(' + scale + ')' : '';
  b.style.maxWidth = scale && sized ? room + 'px' : ''; // its place the three figures' room: the text runs on from its left
  b.style.transformOrigin = scale && sized ? 'left center' : '';
}
// On a computer each plate is as wide as what it shows, the row centred: a plate keeps the widest it has been while the
// same plates and rows show on the same screen in one ride -- the pulse's its widest from the first, so that a strap
// silent at the start and then sending, a pulse past 100 or another zone's words move none of the others, nor a
// workout's target (review, 2026-12-05). Where the plates share the column, a plate's width is the column's. Everywhere
// a plate keeps its tallest too: in Kazakh the zone's words take two lines where the plates share the column and the
// bare unit of a strap gone quiet one, and what stands under the plates moved up 12 px. Held as numbers: the browser
// writes a style's back rounded.
let platesKept = null;
function forgetPlates() {
  platesKept = null;
  document.querySelectorAll('.reads > .panel').forEach(p => {
    p.style.minWidth = p.style.minHeight = ''; delete p.dataset.w; delete p.dataset.h;
  });
  ['#vHR', '#uHR'].forEach(s => { $(s).style.minWidth = $(s).style.minHeight = ''; });
}
// the pulse's plate at its widest and tallest -- three figures and the longest of its zones' words --, its own words put
// back; its figure and its unit keep that room too, or they re-centred in the plate kept: the figure 13 px at 100, the
// unit 6 px down in Kazakh as its second line went (review, 2026-12-05)
function widestPulse(hb) {
  const v = $('#vHR'), u = $('#uHR'), was = [v.textContent, u.textContent];
  let wide = 0, tall = 0, unitWide = 0, unitTall = 0; v.textContent = '000';
  const figure = v.getBoundingClientRect().width;
  for (let z = 1; z <= 5; z++) {
    u.textContent = t('hud.hrZone', { z });
    const r = hb.getBoundingClientRect(), q = u.getBoundingClientRect();
    wide = Math.max(wide, r.width); tall = Math.max(tall, r.height); unitWide = Math.max(unitWide, q.width); unitTall = Math.max(unitTall, q.height);
  }
  v.textContent = was[0]; u.textContent = was[1];
  v.style.minWidth = figure + 'px'; u.style.minWidth = unitWide + 'px'; u.style.minHeight = unitTall + 'px';
  return [wide, tall];
}
function keepPlates() {
  const plates = [...document.querySelectorAll('.reads > .panel')], shown = p => !p.classList.contains('hidden');
  const shape = [me, innerWidth, innerHeight, ...plates.map(p => shown(p) ? p.querySelectorAll('.srcs li').length : -1)];
  const anew = !platesKept || shape.some((v, i) => v !== platesKept[i]);
  if (anew) { forgetPlates(); platesKept = shape; }
  plates.forEach(p => {
    if (!shown(p)) return;
    const r = p.getBoundingClientRect(), [w0, h0] = anew && p.id === 'hrBox' ? widestPulse(p) : [0, 0];
    const wide = Math.max(r.width, w0), tall = Math.max(r.height, h0);
    if (getComputedStyle(p).flexBasis === 'auto' && wide > (+p.dataset.w || 0)) { p.dataset.w = wide; p.style.minWidth = wide + 'px'; }
    if (tall > (+p.dataset.h || 0)) { p.dataset.h = tall; p.style.minHeight = tall + 'px'; }
  });
}
// the figures fitted to their plates and the plates kept as wide and tall as they have been -- none while the HUD is
// hidden (a photo without it): measured then, the plates kept nothing and the pulse's widest was never measured again,
// its first pulse after the photo moving the plates (review, 2026-12-05)
function measurePlates() {
  if (!$('.pbox').getClientRects().length) return;
  ['#vPower', '#vCad', '#vHR'].forEach(s => fitFigure($(s))); keepPlates();
}
// a screen turned: the sizes kept are the old layout's -- measured anew at once, not on the HUD's next tick, a tenth of
// a second of the old sizes, then a snap (review, 2026-12-05)
addEventListener('resize', () => { forgetPlates(); measurePlates(); });
// the way a wind blowing from `from` degrees (0 north, 90 east) goes over a north-up map: [right, down]
const windArrow = from => [Math.sin((from + 180) * Math.PI / 180), -Math.cos((from + 180) * Math.PI / 180)];
function updateHUD(inp, grade) {
  const spd = me.v * 3.6, st = me.stats, span = world.FIN - world.S0, done = clamp(me.s - world.S0, 0, span);
  const once = (rideMode === 'race' && !world.endless) || (rideMode === 'free' && !world.T.loop); // a race, or a ride from place to place
  $('#coolBanner').classList.toggle('hidden', !me.cooling); // a race over: its rider cools down
  $('#ghostBanner').classList.toggle('hidden', me.cooling || !mpGhosts()); // a time trial's ghosts give no wake
  // the ride in one row: speed, distance, climbing, time; the bar under it is the route (or the plan) done
  $('#vSpeed').textContent = Math.round(spd);
  $('#uSpeed').textContent = inp.direct ? t('u.kmh') + ', ' + gearLabel(gearF, gearR) : t('u.kmh');
  if (once) { $('#vDist').textContent = fmt1(done / 1000); $('#uDist').textContent = t('hud.ofKm', { total: fmt1(span / 1000) }); }
  else { $('#vDist').textContent = fmt1(st.dist / 1000); $('#uDist').textContent = t('hud.lapKm', { lap: me.lap + 1 }); }
  $('#vGain').textContent = Math.round(st.gain || 0);
  $('#vTime').textContent = fmtTime(raceT);
  const prog = rideMode === 'plan' && Work.total() ? Work.t / Work.total() : once ? done / span : (st.dist % span) / span;
  $('#vProg').style.width = clamp(prog * 100, 0, 100).toFixed(1) + '%';
  // each reading on a plate of its own: the power large, the cadence and the heart rate beside it
  $('#vPower').textContent = Math.round(inp.P);
  // a dash for a ride by a wheel's speed with no cadence sensor; one whose cranks stand reads 0, as its rows do
  $('#vCad').textContent = inp.cad != null && inp.cad > 0 ? Math.round(inp.cad) : (inp.mode === 'speed' && inp.cad == null ? '—' : '0');
  if (rideMode !== 'plan') { $('#vCad').className = ''; $('#vPower').className = ''; } // against a target in a plan only
  showSources('#srcPower', 'power'); showSources('#srcCadence', 'cadence'); showSources('#srcHr', 'hr');
  // the pulse's plate while a strap is connected, a dash on it while the strap is silent or off the chest: shown and
  // hidden with the pulse, it moved the other plates and a workout's target at every dropout (review, 2026-12-05)
  const hr = Sensors.hr(), hb = $('#hrBox'); hb.classList.toggle('hidden', Sensors.reading('hr') == null);
  $('#vHR').textContent = hr != null ? hr : '—';
  if (hr != null) { const z = hrZone(hr); $('#uHR').textContent = t('hud.hrZone', { z }); hb.style.setProperty('--zone', ZONE_BG[z].replace(/,[\d.]+\)$/, ',1)')); }
  else { $('#uHR').textContent = t('u.bpm'); hb.style.removeProperty('--zone'); }
  // the grade strip over the map
  $('#vGrade').textContent = fmtPct(grade * 100);
  // the wind as the rider feels it here: ahead, behind or from the side
  const hw = $('#hudWind'), tail = me.tail || 0; hw.classList.toggle('hidden', !rideWind);
  if (rideWind) hw.textContent = tail > .5 ? t('wind.tail', { v: fmt1(tail) }) : tail < -.5 ? t('wind.head', { v: fmt1(-tail) }) : t('wind.cross');
  // the street ridden, under the map: its name where the map has one
  const street = streetAt(world.T, me.s), hs = $('#hudStreet'), named = street ? L(street) : '';
  if (hs.textContent !== named) hs.textContent = named;
  hs.classList.toggle('hidden', !named);
  const tg = Trainer.info(); $('#uGrade').textContent = tg != null ? t('hud.onTrainer', { p: fmtPct(tg) }) : t('hud.grade');
  // a trainer that does not ride the route -- another app or computer has it, or it refuses the grade -- says so in
  // words, and once a ride out loud why (not again each time a refusal comes and goes), when no other message is on
  // screen to cover it: the small "gradient" alone left a rider pedalling a resistance that was not the route's
  const trouble = Trainer.trouble(); $('#hudTrainer').classList.toggle('hidden', !trouble);
  if (trouble && trouble !== trainerSaid && toastT <= 0) { toast(trouble === 'control' ? t('bt.trainerNoCtrl') : t('dev.refusedGrade'), 8); trainerSaid = trouble; }
  $('#grade').style.background = gradeColor(grade);
  // under the power: the step's average cadence in a plan, the ride's average power otherwise
  let avg = '';
  if (rideMode === 'plan' && Work.active && Work.idx >= 0) { const x = Work.ss[Work.idx]; if (x && x.n > 3) avg = t('hud.avgCad', { c: Math.round(x.sumCad / x.n) }); }
  else if (st.t > 10) avg = t('hud.avgPower', { w: Math.round(st.sumP / st.t) });
  $('#avgLine').textContent = avg;
  if (rideMode === 'plan') updatePlanHUD(inp.cad, inp.P);
  // the riders nearby: this rider and up to six around them, with the gap in seconds and the power each rides at now
  // (a finished rider's none)
  const board = $('#board'); board.classList.toggle('hidden', !bots.length);
  if (bots.length) {
    const all = [me].concat(bots).slice().sort((a, b) => (b.finishT != null ? 1e9 - b.finishT : b.s) - (a.finishT != null ? 1e9 - a.finishT : a.s));
    const from = clamp(all.indexOf(me) - 3, 0, Math.max(0, all.length - 7));
    $('#boardList').innerHTML = all.slice(from, from + 7).map(r => {
      const dt = Math.round((r.s - me.s) / Math.max((r.v + me.v) / 2, 3));
      const gap = r === me ? '' : (dt > 0 ? '+' : dt < 0 ? '−' : '') + Math.abs(dt) + ' ' + t('u.s');
      const col = r === me ? '#fff' : '#' + r.color.toString(16).padStart(6, '0');
      const pw = r.finishT != null ? '' : Math.round((r === me ? inp.P : r.P) || 0) + ' ' + t('u.w');
      return '<li class="' + (r === me ? 'me' : '') + '"><span class="dot" style="background:' + col + '"></span><span class="nm">' + escapeHTML(r.name) + '</span><span class="pw">' + pw + '</span><span class="gap">' + gap + '</span></li>';
    }).join('');
  }
  segHUD();
  // the layout read once a tick, after its writes -- the plates shown or hidden share the room -- then the profile drawn
  // to its width (review, 2026-12-05: read in the middle, it took a layout pass of its own)
  measurePlates();
  drawMini(); drawProfile();
  updateTagText();
}
