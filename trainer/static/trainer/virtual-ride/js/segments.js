'use strict';
/* ---------------- Strava live segments: the member's starred segments on the route, against their own times ---------------- */
// What the member allowed at Strava is read for their own page alone (Strava's API agreement): their starred segments,
// each one's line, their own times on it and their best effort's pace. The site keeps none of it; the page keeps it
// in memory for the visit. A segment the route rides -- its start, its end ahead and its line between them along the
// route -- is timed from its start to its end in the route's metres, every lap of a loop, and shown in a window beside
// the road as a bike computer shows one: the fields the member ticked in the setup.
// The fields, in the window's order: [key, its words, on for a member who has not chosen]
const SEG_FIELDS = [
  ['time', () => t('seg.f.time'), true],
  ['gapBest', () => t('seg.f.gapBest'), true],
  ['left', () => t('seg.f.left'), true],
  ['done', () => t('seg.f.done'), false],
  ['place', () => t('seg.f.place'), true],
  ['gapAhead', () => t('seg.f.gapAhead'), false],
  ['projected', () => t('seg.f.projected'), false],
  ['best', () => t('seg.f.best'), true],
  // what Strava gives of a segment besides its line, said as it comes up: the best's day, the times ridden, its steepest
  // grade and a climb's category (a subscription or none)
  ['bestDate', () => t('seg.f.bestDate'), true],
  ['efforts', () => t('seg.f.efforts'), true],
  ['maxGrade', () => t('seg.f.maxGrade'), true],
  ['category', () => t('seg.f.category'), true],
  ['grade', () => t('seg.f.grade'), false],
  ['speed', () => t('seg.f.speed'), false],
  ['power', () => t('seg.f.power'), false],
  ['profile', () => t('seg.f.profile'), true]
];
const SEG_NEAR_M = 30;     // a segment's line and the route's this close are one road: a ride's GPS and the map apart
const SEG_LINE_M = 45;     // between its ends, its line this close to the route's all along
const SEG_STEP_M = 4;      // how finely the route is searched for a segment's ends
const SEG_SOON_M = 500;    // the window comes up this far before a segment's start
const SEG_RESULT_S = 12;   // and shows its result this long after its end
// at most this many windows at once, side by side: the tries under way, the results just in, the segments ahead -- a
// segment ridden and the next coming up both shown (the maintainer, 2026-12-08); a phone held upright or on its side
// has room for one, and a narrower screen for as many as stand clear of the demo power's and the gears' panels
const SEG_PLATES = 3, SEG_PLATE_W = 222, SEG_RIGHT_W = 256;
// a row of several, and the line said over it, wants a screen this tall: lower, they reached the figures at its top
const SEG_ONE_ONLY = window.matchMedia('(max-width:640px) and (orientation:portrait), (max-height:699px)');
// and in a workout, whose target brings the figures at the top further down, one this tall: at 1200 x 720 the line
// said over the row, in two or three lines, ran over the target (review, 2026-12-08)
const SEG_ONE_UNDER_TARGET = window.matchMedia('(max-height:799px)');
// Strava's climb categories, 1 the easiest of them and 5 beyond them (hors categorie), as a bike computer names them
const SEG_CATEGORY = { 1: '4', 2: '3', 3: '2', 4: '1', 5: 'HC' };
const SEG_MIN_M = 50;      // a segment shorter than this is no stretch to race
const SEG_PACE_M = 10;     // a try's pace is kept this finely: the ghost a later lap races, should it be the best
const SEG_SAID_S = 5;      // a try's result said this long
const SEG_AT_START_M = SEG_STEP_M; // a ride begun this close past a segment's start, as finely as it is found, is on it
const segOn = () => !!(settings.segments && settings.segments.on);
// the route's lap as a segment of its own, beside the Strava ones (the maintainer, 2026-12-19, task 26)
const lapsOn = () => !!(settings.segments && settings.segments.laps);
const segField = k => { const f = (settings.segments && settings.segments.fields) || {}; return k in f ? !!f[k] : SEG_FIELDS.find(x => x[0] === k)[2]; };
const segAllowed = () => !!(Records.me && Records.me.authenticated && Records.me.strava_segments);
const segLength = m => m >= 1000 ? fmt1(m / 1000) + ' ' + t('u.km') : Math.round(m) + ' ' + t('u.m');
const segGap = s => (s < 0 ? '−' : '+') + fmtTime(Math.abs(Math.round(s)));

// a segment's point d metres from its start, on its own line: { x, z } in the route's metres
function segAt(P, d) {
  let i = 1; while (i < P.length - 1 && P[i].d < d) i++;
  const a = P[i - 1], b = P[i], f = clamp((d - a.d) / ((b.d - a.d) || 1), 0, 1);
  return { x: a.x + (b.x - a.x) * f, z: a.z + (b.z - a.z) * f };
}
// the segments of the member's starred list whose start and end both lie by the route: the ones worth reading
function segCandidates(T, list) {
  return (list || []).filter(s => {
    const a = proj(s.start[0], s.start[1], T.origin), b = proj(s.end[0], s.end[1], T.origin);
    return s.distance_m >= SEG_MIN_M && routeGap(T, a.x, a.z) < SEG_NEAR_M && routeGap(T, b.x, b.z) < SEG_NEAR_M;
  });
}
// Where a segment lies on the route: each pass of its start, its end ahead of it within half again its length, and its
// line between them along the route's all the way -- so a road ridden out and back takes it the way it was ridden.
// [{ s0, len }] in the route's metres; a loop's s0 within one lap.
function segPlaces(T, seg) {
  const P = seg.points.map(p => { const q = proj(p[0], p[1], T.origin); return { x: q.x, z: q.z, d: p[3] }; });
  const Ls = seg.distance_m || P[P.length - 1].d, A = P[0], B = P[P.length - 1], o = {}, out = [];
  if (Ls < SEG_MIN_M) return out;
  const gap = (s, p) => { sampleAt(T, s, o); return Math.hypot(o.x - p.x, o.z - p.z); };
  const pass = s0 => {
    const to = s0 + Ls * 1.5; let end = null, endD = SEG_NEAR_M;
    for (let s = s0 + Ls * .6; s <= to; s += SEG_STEP_M) { const d = gap(s, B); if (d < endD) { endD = d; end = s; } }
    if (end == null) return;
    const len = end - s0;
    for (let k = 1; k < 20; k++) if (gap(s0 + len * k / 20, segAt(P, Ls * k / 20)) > SEG_LINE_M) return;
    const at = ((s0 % T.L) + T.L) % T.L;
    // a loop's start line may split one pass in two, at its end and at its start
    if (!out.some(x => Math.abs(x.s0 - at) < SEG_MIN_M || T.L - Math.abs(x.s0 - at) < SEG_MIN_M)) out.push({ s0: at, len });
  };
  let runS = null, runD = SEG_NEAR_M;
  for (let s = 0; s <= T.L; s += SEG_STEP_M) {
    const d = gap(s, A);
    if (d < SEG_NEAR_M) { if (d < runD) { runD = d; runS = s; } }
    else if (runS != null) { pass(runS); runS = null; runD = SEG_NEAR_M; }
  }
  if (runS != null) pass(runS);
  return out;
}
// a day on the rider's clock, as Strava writes one: YYYY-MM-DD -- today, or that of a moment in milliseconds (a
// record's date)
const segToday = (ms = Date.now()) => { const n = new Date(ms), z = v => String(v).padStart(2, '0'); return n.getFullYear() + '-' + z(n.getMonth() + 1) + '-' + z(n.getDate()); };
// the best effort's time d metres into the segment, from its pace; without it its time spread evenly; null without one
function segBestAt(m, d) {
  const b = m.d.best, total = b ? b.elapsed_s : m.seg.pr_s; if (!total) return null;
  const T = b && b.times; if (!T || T.length < 2) return total * clamp(d / m.Ls, 0, 1);
  let i = 1; while (i < T.length - 1 && T[i][0] < d) i++;
  const a = T[i - 1], c = T[i], f = clamp((d - a[0]) / ((c[0] - a[0]) || 1), 0, 1);
  return a[1] + (c[1] - a[1]) * f;
}
// how far into the segment the best effort was after t seconds: the ghost on its profile
function segBestDist(m, t) {
  const b = m.d.best, total = b ? b.elapsed_s : m.seg.pr_s; if (!total) return null;
  const T = b && b.times; if (!T || T.length < 2) return m.Ls * clamp(t / total, 0, 1);
  let i = 1; while (i < T.length - 1 && T[i][1] < t) i++;
  const a = T[i - 1], c = T[i], f = clamp((t - a[1]) / ((c[1] - a[1]) || 1), 0, 1);
  return a[0] + (c[0] - a[0]) * f;
}
// The route's lap as a segment: from the route's own line, as long as a race on it runs (world.onceLenM, the lap the
// route's record times), in the same window without Strava's mark, against the member's best lap -- the route's
// record, theirs or this browser's -- and, as a segment's tries do, this ride's laps; its profile the route's heights.
// No efforts' list: the record keeps the best and the laps' count alone, so no place among them.
function lapSegment(w) {
  // world.onceLenM, worked out here: startRace sets it after it asks for the segments
  const T = w.T, from = w.S00, len = T.L - lineBack(T, from), rec = Records.data && Records.data.routes[w.route.id];
  if (len < SEG_MIN_M) return null;
  const points = [], o = {}, step = Math.max(10, len / 200);
  let maxGrade = 0;
  for (let d = 0; d <= len; d += step) {
    sampleAt(T, from + d, o); points.push([0, 0, o.y, d]); maxGrade = Math.max(maxGrade, gradeAt(T, from + d) * 100);
  }
  return {
    lap: true, n: 0, s0: ((from % T.L) + T.L) % T.L, len, Ls: len, scale: 1, run: null,
    seg: { name: '', pr_s: Records.best(w.route.id), pr_date: rec && rec.date ? segToday(rec.date) : null,
      effort_count: rec ? rec.attempts || 0 : 0, maximum_grade: maxGrade, average_grade: 0 },
    d: { points, distance_m: len, best: null }
  };
}
// the lap a ride is on, as the route's record counts them: the first whole lap from the route's line 1, none before it
// -- by the metre, which a page come back mid-ride goes on from (review). The ride's own word of a lap counts
// from where it began: begun past the line, the two are a lap apart
const lapNumber = () => Math.floor((me.s - world.S0 - world.onceFromM) / world.T.L) + 1;
// the window's name: a segment's own, a lap's number -- the one ridden, just ridden or coming
const segName = p => !p.m.lap ? p.m.seg.name : t('seg.lapN', { n: p.kind === 'result' ? p.res.n : p.kind === 'soon' ? lapNumber() + 1 : p.m.n });
const Segs = {
  list: null, listing: null, failed: null, details: new Map(), places: new Map(), tracks: new Map(),
  on: [], gen: 0, result: null, results: [],
  // the member's starred segments: read for the setup, and `fresh` again at each start, so one starred meanwhile is
  // raced; a failure is said and asked again next time, a start meanwhile riding the list read before it
  starred(fresh) {
    if (this.list && !fresh) return Promise.resolve(this.list);
    if (!this.listing) this.listing = Site.get('/strava/segments').then(l => { this.list = l; this.failed = null; return l; })
      .catch(e => { this.failed = e.message; return this.list; }).finally(() => { this.listing = null; });
    return this.listing;
  },
  detail(id) {
    if (!this.details.has(id)) this.details.set(id, Site.get('/strava/segments/' + id).catch(e => { this.details.delete(id); throw e; }));
    return this.details.get(id);
  },
  // the member's segments a route takes, each with its line read and where it lies on the route: [{ s, d, places }]
  async onRoute(route, T, list) {
    const found = await Promise.all(segCandidates(T, list).map(s => this.detail(s.id).then(d => ({ s, d })).catch(() => null)));
    return found.filter(Boolean).map(({ s, d }) => {
      const key = route.id + ':' + s.id; if (!this.places.has(key)) this.places.set(key, segPlaces(T, d));
      return { s, d, places: this.places.get(key) };
    }).filter(x => x.places.length);
  },
  // the segments the route about to be ridden takes, timed from its start
  async prepare(w) {
    const gen = ++this.gen; this.on = []; this.result = null; this.results = []; this.fresh = true; this.goT = null;
    const lap = lapsOn() ? lapSegment(w) : null;
    if (lap) this.on.push(lap);
    if (!segOn() || !segAllowed()) return;
    const list = await this.starred(true); if (gen !== this.gen || !list) return;
    const found = await this.onRoute(w.route, w.T, list);
    if (gen !== this.gen) return;
    found.forEach(({ s, d, places }) => {
      const Ls = d.distance_m || s.distance_m;
      places.forEach(p => this.on.push({ seg: s, d, s0: p.s0, len: p.len, Ls, scale: p.len / Ls, run: null }));
    });
    // read after the ride set off from its start -- a workout's go at the first stroke, a first visit's slow answer --:
    // a segment beginning where the ride did is under way from the go all the same, its seconds and power so far the
    // ride's (review)
    if (this.goT != null && Math.abs(this.goS - w.S0) < 1e-6) this.on.forEach(m => {
      if (m.lap || m.run) return;
      const at = this.next(m, w.S0 - SEG_AT_START_M - 1e-6);
      if (at <= w.S0 && me.s < at + m.len) m.run = { at, t0: this.goT, t: raceT - this.goT, sumP: me.stats.sumP, times: [[0, 0]] };
    });
  },
  stop() { this.gen++; this.on = []; this.result = null; this.results = []; },
  // the rider turned round on the road (js/turn-round.js): the tries under way are off
  turned() { this.on.forEach(m => { m.run = null; }); },
  // a page come back mid-ride: its ride's own best lap, kept with its sums (mpResume), raced as the best if better
  // than the record's -- forgotten, a slower lap was said faster than the best (review)
  resumed() {
    const m = this.on.find(x => x.lap), took = me.stats.routeT;
    const windy = typeof rideWind !== 'undefined' && rideWind && rideWind.ms > ROUTE_TIME_WIND_MS;
    if (!m || took == null || me.stats.noRoute || windy) return;
    m.seg.effort_count += me.stats.routeLaps || 0; // its laps counted, as the window had before the page went off
    if (!(m.seg.pr_s && m.seg.pr_s <= took)) Object.assign(m.seg, { pr_s: took, pr_date: segToday() });
  },
  // the next start of a segment after the route's metre s: each lap's
  next(m, s) { const T = world.T; return m.s0 + (Math.floor((s - m.s0) / T.L) + 1) * T.L; },
  // the rider went from `from` to `to` in dt seconds: their tries on the segments, started, timed and finished -- on
  // the ride's clock, as the route's record times a lap: a pause in a ride together and a frozen page's gap count,
  // where the steps' own seconds left them out (review)
  step(from, to, dt, inp) {
    const ds = to - from;
    for (const m of this.on) {
      const r = m.run;
      if (r && to < r.at) m.run = null; // brought back to the start of a route: that try is off
      else if (r) {
        const end = r.at + m.len, part = to >= end && ds > 0 ? (end - from) / ds : 1;
        r.t = raceT - dt * (1 - part) - r.t0; r.sumP += (inp.P || 0) * dt * part;
        const d = clamp((Math.min(to, end) - r.at) / m.scale, 0, m.Ls);
        if (d - r.times[r.times.length - 1][0] >= SEG_PACE_M) r.times.push([d, r.t]);
        if (to >= end) { this.finish(m, r); m.run = null; }
      }
      if (!m.run) {
        // a ride begun on a segment's start -- a lap's line, the route's start -- is on it from its first moment,
        // standing too: the start crossed no start, and a first lap begun at the line went untimed (the maintainer,
        // 2026-12-19). A lap from the line itself alone, as the record: begun a metre on, it counts that lap for
        // nothing (review)
        const reach = m.lap ? 0 : SEG_AT_START_M;
        const at = this.next(m, this.fresh ? from - reach - 1e-6 : from), begun = this.fresh && at <= from;
        if (begun || (from < at && to >= at && ds > 0)) {
          const part = begun ? 1 : (to - at) / ds;
          m.run = { at, t0: raceT - dt * part, t: dt * part, sumP: (inp.P || 0) * dt * part, times: [[0, 0]], demo: me.stats.demoT };
          if (m.lap) m.n = lapNumber();
        }
      }
    }
    if (this.fresh) { this.goT = raceT - dt; this.goS = from; }
    this.fresh = false;
  },
  finish(m, r) {
    if (m.lap) r.t = kept10(r.t); // as the race's own time, which one lap from the line is: said cut to the second, they differed (review)
    const best = m.d.best ? m.d.best.elapsed_s : m.seg.pr_s, efforts = m.d.efforts;
    this.result = { m, n: m.n, t: r.t, best, place: efforts ? 1 + efforts.filter(e => e < r.t).length : null, of: efforts ? efforts.length + 1 : null,
      power: r.t > 0 ? r.sumP / r.t : 0, speed: r.t > 0 ? m.Ls / r.t : 0, until: raceT + SEG_RESULT_S };
    this.results.push(this.result); // two finishing together -- one inside the other -- each keep their window
    const words = { name: m.seg.name, n: m.n, t: fmtTime(r.t) }, d = best ? fmtTime(Math.round(Math.abs(best - r.t))) : '';
    const said = m.lap ? (!best ? t('seg.lapDone', words) : r.t < best ? t('seg.lapFaster', Object.assign(words, { d })) : t('seg.lapSlower', Object.assign(words, { d })))
      : !best ? t('seg.done', words) : r.t < best ? t('seg.doneFaster', Object.assign(words, { d })) : t('seg.doneSlower', Object.assign(words, { d }));
    // the results of one step -- segments ending together at a climb's top -- said together, a line each: the second
    // took the first's place in the same frame (review, 2026-12-08)
    // watching another rider (js/watch.js), the member's own result is kept, its window put away, and neither said nor
    // heard over the watched rider's ride (review)
    const quiet = !!Watch.who, el = $('#toast'), along = this.saidAt === raceT && el.classList.contains('show');
    if (!quiet) { toast(along ? el.textContent + '\n' + said : said, SEG_SAID_S); this.saidAt = raceT; }
    // heard as it is said: a Strava segment's try, a record's sound when faster than its best (a lap's own is heard as
    // its lap is, rideEvent 'lap', and its record below, once it counts)
    if (!m.lap && !quiet) soundEvent(best && r.t < best ? 'segmentBest' : 'segment');
    // a lap with demo mode's seconds in it, or ridden in a wind over the record's, counts for nothing, as the route's
    // record has it (review); a Strava segment's try always counts
    if (m.lap && (me.stats.noRoute || me.stats.demoT !== r.demo || (typeof rideWind !== 'undefined' && rideWind && rideWind.ms > ROUTE_TIME_WIND_MS))) return;
    if (m.lap && best && r.t < best && !quiet) soundEvent('lapRecord'); // a lap faster than the best before it: a lap record
    // the try counts for the rest of the visit, kept in the page alone: among the member's efforts, in their count, and
    // as their best -- its own pace the ghost -- when it beat it, so a loop's next lap races it
    if (Array.isArray(m.d.efforts)) m.d.efforts = [...m.d.efforts, r.t].sort((a, b) => a - b);
    if (m.seg.effort_count != null) m.seg.effort_count++; // a lap's count of none counts its first
    if (!best || r.t < best) m.d.best = { elapsed_s: r.t, date: segToday(), times: [...r.times, [m.Ls, r.t]] };
  },
  // what the windows show now, `room` of them at most, each segment once: the tries under way in the order they began,
  // the results just in, the newest first, and the segments ahead, the nearest first
  picks(room = SEG_PLATES) {
    const out = [], add = p => { if (out.length < room && !out.some(o => o.m === p.m)) out.push(p); };
    this.results = this.results.filter(r => raceT < r.until);
    // a lap's result keeps its window its time before the next lap's try, begun where it ended: the try took the
    // window at once, the result never came up there (review, 2026-12-08)
    const done = new Set(this.results.map(r => r.m));
    // the Strava segments first, the lap after them: a lap is under way the whole ride, and on a screen of one window
    // a starred climb never came up (review)
    [false, true].forEach(lap => {
      const mine = m => !!m.lap === lap;
      this.on.filter(m => mine(m) && m.run && !done.has(m)).sort((a, b) => a.run.at - b.run.at).forEach(m => add({ kind: 'run', m }));
      [...this.results].reverse().filter(res => mine(res.m)).forEach(res => add({ kind: 'result', m: res.m, res }));
      this.on.filter(mine).map(m => ({ kind: 'soon', m, ahead: this.next(m, me.s) - me.s })).filter(p => p.ahead > 0 && p.ahead <= SEG_SOON_M)
        .sort((a, b) => a.ahead - b.ahead).forEach(add);
    });
    return out;
  }
};
// the rows of the window for what it shows: [label, value, how it reads (ahead, behind or plain)]
function segRows(p) {
  const m = p.m, rows = [], best = m.d.best ? m.d.best.elapsed_s : m.seg.pr_s, efforts = m.d.efforts;
  const add = (k, v, c) => { if (segField(k) && v != null) rows.push([m.lap && k === 'time' ? t('seg.lapTime') : SEG_FIELDS.find(x => x[0] === k)[1](), v, c || '']); };
  if (p.kind === 'soon') {
    rows.push([m.lap ? t('seg.lapSoon') : t('seg.soon'), segLength(p.ahead), 'big']);
    // a lap's grade is none: it ends where it began
    rows.push(m.lap ? [t('seg.lapLength'), segLength(m.Ls), ''] : [t('seg.length'), segLength(m.Ls) + ', ' + fmtPct(m.seg.average_grade), '']);
    add('maxGrade', m.seg.maximum_grade != null ? fmtPct(m.seg.maximum_grade) : null);
    add('category', SEG_CATEGORY[m.seg.climb_category] || null);
    add('best', best ? fmtTime(best) : efforts === null ? t('seg.noSub') : t('seg.noBest'));
    // the best's day in figures, short enough for a phone's window; read at noon on the reader's clock, a date alone read
    // at midnight UTC being the day before west of it
    const day = m.d.best ? m.d.best.date : m.seg.pr_date;
    add('bestDate', best && day ? dateWords(new Date(day + 'T12:00:00'), { day: '2-digit', month: '2-digit', year: '2-digit' }) : null);
    add('efforts', m.seg.effort_count || (efforts && efforts.length) || null);
    return rows;
  }
  if (p.kind === 'result') {
    const res = p.res;
    rows.push([m.lap ? t('seg.lapFinished') : t('seg.finished'), fmtTime(res.t), 'big']);
    // against the best it raced, not the one it may have just become
    if (res.best) add('gapBest', segGap(res.t - res.best), res.t < res.best ? 'ahead' : 'behind');
    if (res.place) add('place', t('seg.placeOf', { p: res.place, n: res.of }));
    add('speed', fmt1(res.speed * 3.6) + ' ' + t('u.kmh')); add('power', Math.round(res.power) + ' ' + t('u.w'));
    return rows;
  }
  const r = m.run, d = clamp((me.s - r.at) / m.scale, 0, m.Ls), at = segBestAt(m, d);
  // the finish foreseen: the time so far and what the best effort took from here
  const projected = at != null ? r.t + (best - at) : null;
  add('time', fmtTime(r.t), 'big');
  if (at != null) add('gapBest', segGap(r.t - at), r.t < at ? 'ahead' : 'behind');
  add('left', segLength(m.Ls - d)); add('done', segLength(d));
  if (efforts && projected != null) {
    const faster = efforts.filter(e => e < projected), place = faster.length + 1;
    add('place', t('seg.placeOf', { p: place, n: efforts.length + 1 }));
    add('gapAhead', faster.length ? segGap(projected - faster[faster.length - 1]) : t('seg.first'), faster.length ? 'behind' : 'ahead');
  }
  if (projected != null) add('projected', fmtTime(projected));
  add('best', best ? fmtTime(best) : efforts === null ? t('seg.noSub') : t('seg.noBest'));
  add('grade', fmtPct(gradeAt(world.T, me.s) * 100));
  add('speed', r.t > 1 ? fmt1(d / r.t * 3.6) + ' ' + t('u.kmh') : null); add('power', r.t > 1 ? Math.round(r.sumP / r.t) + ' ' + t('u.w') : null);
  return rows;
}
// the segment's profile from its own heights: the rider on it and, where there is one, the best effort's ghost
function segProfile(cv, p) {
  const m = p.m, P = m.d.points, dpr = Math.min(window.devicePixelRatio || 1, 2), w = cv.clientWidth || 200, h = cv.clientHeight || 46;
  if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const g = cv.getContext('2d'), W = cv.width, H = cv.height; g.clearRect(0, 0, W, H);
  let mn = Infinity, mx = -Infinity; P.forEach(q => { mn = Math.min(mn, q[2]); mx = Math.max(mx, q[2]); });
  const span = Math.max(10, mx - mn), X = d => d / m.Ls * W, Y = y => H - 3 * dpr - (y - mn) / span * (H - 8 * dpr);
  const yAt = d => { let i = 1; while (i < P.length - 1 && P[i][3] < d) i++; const a = P[i - 1], b = P[i], f = clamp((d - a[3]) / ((b[3] - a[3]) || 1), 0, 1); return a[2] + (b[2] - a[2]) * f; };
  g.beginPath(); g.moveTo(0, H); P.forEach(q => g.lineTo(X(q[3]), Y(q[2]))); g.lineTo(W, H); g.closePath(); g.fillStyle = 'rgba(252,76,2,.35)'; g.fill();
  g.lineWidth = 1.5 * dpr; g.strokeStyle = 'rgba(243,246,249,.85)'; g.beginPath(); P.forEach((q, i) => i ? g.lineTo(X(q[3]), Y(q[2])) : g.moveTo(X(q[3]), Y(q[2]))); g.stroke();
  const dot = (d, c, r) => { g.fillStyle = c; g.beginPath(); g.arc(X(d), Y(yAt(d)), r * dpr, 0, 7); g.fill(); };
  if (p.kind !== 'run') { dot(p.kind === 'soon' ? 0 : m.Ls, '#ffffff', 4); return; }
  const ghost = segBestDist(m, m.run.t); if (ghost != null) dot(ghost, 'rgba(243,246,249,.75)', 4);
  const d = clamp((me.s - m.run.at) / m.scale, 0, m.Ls); dot(d, '#ffffff', 5.5); dot(d, '#FC4C02', 3.5);
}
// how many windows the screen has room for beside the panels on its right
function segRoom() {
  const target = SEG_ONE_UNDER_TARGET.matches && !$('#target').classList.contains('hidden');
  return SEG_ONE_ONLY.matches || target ? 1 : clamp(Math.floor((innerWidth - SEG_RIGHT_W) / SEG_PLATE_W), 1, SEG_PLATES);
}
// the windows beside the road, redrawn with the HUD: the first as the page has it, more made from it as needed
function segHUD() {
  const box = $('#segBox'), hud = $('#hud'), before = (segHUD.order || []).filter(m => Segs.on.includes(m));
  // a line said beside a window or over their row keeps its place while it shows: no more windows come until it is
  // over, the row's classes as they were -- a second coming moved it 165 px, from beside the first to over their row
  // (review, 2026-12-08); the first comes as it always did, the line then beside it
  const said = before.length > 0 && $('#toast').classList.contains('show'), room = said ? Math.min(segRoom(), before.length) : segRoom();
  // while it is said, the windows shown keep their places -- the lap's too, which a segment coming up took for the
  // line's seconds since it gives way to them (review) --, a phone's one window giving way as ever
  // (all of them looked at: cut to the room first, a shown lap's window fell off behind two segments)
  const all = world && (segOn() || lapsOn()) ? Segs.picks(said ? (segRoom() > 1 ? Infinity : 1) : room) : [];
  const kept = said ? all.filter(p => before.includes(p.m)) : all, picked = kept.length ? kept : said ? Segs.picks(room) : kept;
  // each window keeps its place while its segment is shown, the new ones after them: a segment ending where the next
  // begins swapped the two, its result coming up in the other's window (review, 2026-12-08)
  const list = [...before.map(m => picked.find(p => p.m === m)).filter(Boolean), ...picked.filter(p => !before.includes(p.m))];
  segHUD.order = list.map(p => p.m);
  box.classList.toggle('hidden', !list.length);
  if (!said) { hud.classList.toggle('seg-on', !!list.length); hud.classList.toggle('seg-many', list.length > 1); }
  if (!list.length) return;
  const plates = [...box.querySelectorAll('.seg-plate')], prof = segField('profile');
  while (plates.length < list.length) {
    const more = plates[0].cloneNode(true); more.querySelectorAll('[id]').forEach(e => e.removeAttribute('id'));
    box.appendChild(more); plates.push(more);
  }
  plates.forEach((el, i) => el.classList.toggle('hidden', i >= list.length));
  list.forEach((p, i) => {
    const el = plates[i]; el.querySelector('.sgh b').textContent = segName(p);
    el.querySelector('.sgh svg').classList.toggle('hidden', !!p.m.lap); // a lap is no Strava segment
    el.querySelector('dl').innerHTML = segRows(p).map(r => '<div class="' + r[2] + '"><dt>' + escapeHTML(r[0]) + '</dt><dd>' + escapeHTML(r[1]) + '</dd></div>').join('');
    const cv = el.querySelector('canvas'); cv.classList.toggle('hidden', !prof); if (prof) segProfile(cv, p);
  });
  // how tall they stand, kept as their size changes rather than read every frame: a line said meanwhile on a phone held
  // upright, or over a row of several, goes above them
  if (!segHUD.sized && window.ResizeObserver) {
    segHUD.sized = new ResizeObserver(() => { hud.style.setProperty('--seg-h', box.offsetHeight + 'px'); hud.style.setProperty('--card-h', cardRoom() + 'px'); });
    segHUD.sized.observe(box); segHUD.sized.observe($('#hudTR'));
  }
}

// A ride started with the segments on that Strava does not let the site read: said in the ride too, once the start's
// own words are over, so the rider knows why no segment comes
const SEG_MISSING_SAY_MS = 10000;
function segSayMissing() {
  const who = Records.me;
  if (!(segOn() && who && who.authenticated && who.strava_available && !who.strava_segments)) return;
  // left for the menu meanwhile: nothing to say
  setTimeout(() => { if (phase === 'countdown' || phase === 'race') toast(t('seg.missingRide'), 6); }, SEG_MISSING_SAY_MS);
}

/* ---- the setup: the box, its fields, and whether the member's Strava lets it work ---- */
function renderSegments() {
  const s = settings.segments || {}; $('#segOn').checked = !!s.on; $('#segLaps').checked = !!s.laps;
  // what Strava's segments need first, while they are on. What the windows show is a setting of its own beside them,
  // there whatever these boxes say (the maintainer, 2026-12-23)
  $('#segOpts').classList.toggle('hidden', !s.on);
  const box = $('#segFields');
  if (!box.children.length) box.innerHTML = SEG_FIELDS.map(f => '<label class="chk"><input type="checkbox" data-seg="' + f[0] + '"> <span>' + escapeHTML(f[1]()) + '</span></label>').join('');
  box.querySelectorAll('input').forEach(i => { i.checked = segField(i.dataset.seg); });
  renderSegState();
}
function readSegments() {
  const fields = {}; $('#segFields').querySelectorAll('input').forEach(i => { fields[i.dataset.seg] = i.checked; });
  settings.segments = { on: $('#segOn').checked, laps: $('#segLaps').checked, fields };
}
// a line under Strava's box: what the member needs first, or how many of their segments the chosen route takes
function renderSegState() {
  const el = $('#segState'); el.textContent = ''; el.classList.remove('alert');
  if (!segOn()) return;
  const who = Records.me, link = (href, words) => { const a = document.createElement('a'); a.href = href; a.target = '_top'; a.textContent = words; return a; };
  if (!who || !who.authenticated) { el.append(Site.guestWords(t('seg.signIn')) + ' ', Site.guestLink(document.createElement('a'))); return; }
  if (!who.strava_available) { el.textContent = t('seg.unavailable'); return; }
  if (!who.strava_segments) {
    // the moment the member asks for the segments: what Strava has not allowed, in a box that stands out, and the
    // way to allow it -- connecting again, which asks for every permission (the maintainer, 2026-11-29)
    const connected = !!who.strava_connected; el.classList.add('alert');
    const words = connected ? t('seg.missing') : t('seg.allow'), action = connected ? t('seg.reconnect') : t('seg.allowLink');
    el.append(words + ' ', link(langPath(who.strava_segments_url) + '&next=' + encodeURIComponent(topPath()), action));
    return;
  }
  // said once: the member's next step in the setup asks Strava again (never this answer itself: Strava down, a loop)
  if (Segs.failed) { el.textContent = t('seg.failed', { msg: inSentence(Segs.failed) }); Segs.failed = null; return; }
  if (!Segs.list) { el.textContent = t('seg.loading'); Segs.starred().then(() => { if (segOn()) renderSegState(); }); return; }
  // the segments the ride will race: their ends by the route and their lines along it the way it runs -- a segment
  // by a one-way road ridden the other way is not named
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], list = Segs.list;
  if (!Segs.tracks.has(r.id)) Segs.tracks.set(r.id, buildTrack(r));
  el.textContent = t('seg.loading');
  Segs.onRoute(r, Segs.tracks.get(r.id), list).then(found => {
    if (!segOn() || routeSel !== r.id && ROUTES.some(x => x.id === routeSel)) return; // the menu moved on meanwhile
    el.textContent = found.length ? t('seg.onRoute', { n: found.length, list: found.map(x => x.s.name).join(', ') }) : t('seg.noneOnRoute', { n: list.length });
  });
}
