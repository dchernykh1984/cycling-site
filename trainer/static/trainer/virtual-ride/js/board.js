'use strict';
/* ---------------- the riders table's figures: each rider chooses what the "Nearby" table shows (specs/714-board-fields) ---------------- */
// The figures, in the table's column order: [key, averaged, its name in the setup, its column's head (a unit, or a word
// where it has none)]. A rider who never chose sees power and the time gap, as the table was before (FR-714-004).
const BOARD_FIELDS = [
  ['power', true, () => t('board.f.power'), () => t('u.w')],
  ['wkg', true, () => t('board.f.wkg'), () => t('board.u.wkg')],
  ['gapT', false, () => t('board.f.gapT'), () => t('u.s')],
  ['gapM', false, () => t('board.f.gapM'), () => t('u.m')],
  ['height', false, () => t('board.f.height'), () => t('u.m')],
  ['speed', true, () => t('board.f.speed'), () => t('u.kmh')],
  ['vspeed', true, () => t('board.f.vspeed'), () => t('board.u.mh')],
  ['cad', true, () => t('board.f.cad'), () => t('u.rpm')],
  ['hr', true, () => t('board.f.hr'), () => t('u.bpm')],
  ['ridden', false, () => t('board.f.ridden'), () => t('u.km')],
  ['toFinish', false, () => t('board.f.toFinish'), () => t('u.km')],
  ['place', false, () => t('board.f.place'), () => t('board.u.place')],
  ['bib', false, () => t('board.f.bib'), () => t('board.u.bib')]
];
const BOARD_DEFAULT = { power: true, gapT: true };
const BOARD_MAX = 4;         // figures ticked at most (FR-714-003)
const BOARD_NARROW_MAX = 3;  // the narrow layout's columns: the first three ticked
// where the table has no room for four (virtual-ride.css): 760 px and less, a screen held sideways, and a desktop
// under 1280 px, its table kept off the plates in the middle (at 1200 px four columns left a name its ellipsis, review)
const BOARD_NARROW = window.matchMedia('(max-width:760px), (max-height:520px), (min-width:1200px) and (max-width:1279px) and (min-height:720px)');
// a rider's samples for the averages: one this often, the last 30 s of them kept, all dropped when they have been out
// of the table this long -- their average starts again when they come near again (FR-714-006)
const BOARD_SAMPLE_MS = 200, BOARD_KEEP_MS = 30500, BOARD_FORGET_MS = 5000;
const boardSamples = new Map();

// a choice of no figure at all -- kept so in the account by another page -- is the default's: a table of no column
// fell apart (review)
const boardChoice = () => { const f = settings.board && settings.board.fields; return f && BOARD_FIELDS.some(x => f[x[0]]) ? f : BOARD_DEFAULT; };
const boardOn = k => !!boardChoice()[k];
const boardAvg = k => { const s = +(((settings.board && settings.board.avg) || {})[k]); return AVG_CHOICES.includes(s) ? s : 0; };
// the columns shown: the ticked figures in their order, four at most, the narrow layout's first three
function boardColumns() {
  const on = BOARD_FIELDS.filter(f => boardOn(f[0])).slice(0, BOARD_MAX);
  return BOARD_NARROW.matches ? on.slice(0, BOARD_NARROW_MAX) : on;
}

// the frame in section 2: a checkbox a figure, and beside an averaged one the Devices block's choice of what to show
// an app newer than its site: others' W/kg, pulse and metres come with the site's next update (FR-DSK-007) -- said
// once the site has said what it takes (/me), drawn again each time it answers (js/records.js): before, unknown, it was
// said on a site that took them (review)
function renderBoardBehind() { $('#boardBehind').classList.toggle('hidden', !(Records.me && siteBehind('nearby_figures'))); }
function renderBoardFields() {
  renderBoardBehind();
  const box = $('#boardFields');
  if (!box.children.length) box.innerHTML = BOARD_FIELDS.map(([k, avg, name]) => '<div class="board-field"><label class="chk"><input type="checkbox" data-board="' + k + '"> <span>' + escapeHTML(name()) + '</span></label>'
    + (avg ? '<select data-board-avg="' + k + '" aria-label="' + escapeHTML(t('src.shown') + ': ' + name()) + '">' + AVG_CHOICES.map(s => '<option value="' + s + '">' + escapeHTML(s ? t('src.avg', { s }) : t('src.now')) + '</option>').join('') + '</select>' : '') + '</div>').join('');
  // four ticked: no more until one is unticked; one ticked: that one stays (the table keeps a column)
  const ticked = BOARD_FIELDS.filter(f => boardOn(f[0])).length;
  box.querySelectorAll('input').forEach(i => { i.checked = boardOn(i.dataset.board); i.disabled = i.checked ? ticked <= 1 : ticked >= BOARD_MAX; });
  box.querySelectorAll('select').forEach(s => { s.value = String(boardAvg(s.dataset.boardAvg)); s.disabled = !boardOn(s.dataset.boardAvg); });
}
function readBoardFields() {
  const fields = {}, avg = {};
  $('#boardFields').querySelectorAll('input').forEach(i => { fields[i.dataset.board] = i.checked; });
  $('#boardFields').querySelectorAll('select').forEach(s => { avg[s.dataset.boardAvg] = +s.value; });
  settings.board = { fields, avg };
}

// the room the table takes at the right edge, measured -- its width and the 12 px either side of it, none while it is
// hidden: the line said over the road keeps clear of it by this (virtual-ride.css --board-room), whatever its columns,
// words and layout make of its width (review, #714: six rules carrying copies of its width rule drifted from it)
function boardRoom() {
  const w = $('#board').getBoundingClientRect().width;
  $('#hud').style.setProperty('--board-room', w ? Math.ceil(w) + 24 + 'px' : '0px');
}
if (window.ResizeObserver) new ResizeObserver(boardRoom).observe($('#board'));

// a rider's figures now: the rider's own from their devices, a member's as their page sent them, a bot's from its ride
// (it has no cadence nor pulse); a finished rider rides no power. The rider's own W/kg is the one their page sends
// (js/group-ride.js mpWkg), so they see what the others see (review)
function boardNow(r, own) {
  const done = r.finishT != null, v = r.v || 0;
  const P = done ? null : own ? own.P : r.P || 0;
  const wkg = done ? null : own ? mpWkg(own) : r.remote ? r.wkgNow ?? null : r.mass ? (r.P || 0) / r.mass : null;
  return { power: P, wkg, speed: v * 3.6, vspeed: v * gradeAt(world.T, r.s) * 3600,
    cad: own ? own.cad : r.remote ? r.cad ?? null : null, hr: own ? own.hr : r.remote ? r.hrNow ?? null : null };
}
function boardKeep(r, now, values) {
  let list = boardSamples.get(r);
  if (!list || now - list.at > BOARD_FORGET_MS) { list = []; boardSamples.set(r, list); }
  list.at = now;
  if (!list.length || now - list[list.length - 1].t >= BOARD_SAMPLE_MS) list.push(Object.assign({ t: now }, values));
  while (list.length && now - list[0].t > BOARD_KEEP_MS) list.shift();
  return list;
}
function boardMean(list, key, seconds, now) {
  let sum = 0, n = 0;
  for (let i = list.length - 1; i >= 0 && list[i].t >= now - seconds * 1000; i--) { const v = list[i][key]; if (v != null) { sum += v; n++; } }
  return n ? sum / n : null;
}
const boardItt = () => !!(typeof groupRide !== 'undefined' && groupRide && groupRide.race && groupRide.race.mode === 'itt');
const boardSigned = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v);
const boardNum = (v, digits) => v == null || !isFinite(v) ? '—' : digits ? numF(v, digits) : String(Math.round(v));

// the table's rows: a head with the columns' units, then each rider in the order shown, the rider's own row leaving
// the gaps and the height difference empty (FR-714-005)
function boardRows(all, shown, own) {
  const cols = boardColumns(), now = performance.now(), T = world.T, myY = sampleAt(T, me.s, {}).y;
  for (const [r, list] of boardSamples) if (now - list.at > BOARD_FORGET_MS) boardSamples.delete(r);
  const head = '<li class="units" aria-hidden="true"><span></span><span></span>' + cols.map(f => '<span class="c">' + escapeHTML(f[3]()) + '</span>').join('') + '</li>';
  return { n: cols.length, html: head + shown.map(r => {
    // "now" is now; the samples, one a fifth of a second, make the averages
    const mine = r === me, figures = boardNow(r, mine ? own : null), list = boardKeep(r, now, figures);
    const val = k => { const s = boardAvg(k); return s ? boardMean(list, k, s, now) : figures[k]; };
    const cell = k => {
      if (k === 'power') return boardNum(val('power'), 0);
      if (k === 'wkg') return boardNum(val('wkg'), 1);
      if (k === 'speed') return boardNum(val('speed'), 1);
      if (k === 'vspeed') { const v = val('vspeed'); return v == null || !isFinite(v) ? '—' : boardSigned(Math.round(v)); } // a minus as the gaps'
      if (k === 'cad') return boardNum(val('cad'), 0);
      if (k === 'hr') return boardNum(val('hr'), 0);
      if (k === 'gapT') return mine ? '' : boardSigned(Math.round((r.s - me.s) / Math.max((r.v + me.v) / 2, 3)));
      if (k === 'gapM') return mine ? '' : boardSigned(Math.round(r.s - me.s));
      if (k === 'height') return mine ? '' : boardSigned(Math.round(sampleAt(T, r.s, {}).y - myY));
      // another member's from their own start, as their page sent it (an older page sends none); a bot started here
      if (k === 'ridden') { const m = r.remote ? r.riddenM ?? null : Math.max(0, r.s - world.S0); return boardNum(m == null ? null : m / 1000, 1); }
      // to the finish where the ride has one -- a race to its finish -- and the place in a race, by the table's order
      // the finish is where this rider's laps end: another category's riders may ride other laps (review)
      if (k === 'toFinish') return rideMode === 'race' && !world.endless && isFinite(world.FIN) && !(r.remote && (r.group || '') !== (me.group || ''))
        ? numF(Math.max(0, world.FIN - r.s) / 1000, 1) : '—';
      // not in a time trial -- its riders start apart, who is ahead on the road is not ahead on time -- nor in a ride
      // together, which names no winner (review)
      if (k === 'place') {
        if (rideMode !== 'race' || boardItt() || rideTogether()) return '—';
        // among this rider's own category, as the results place them; another category's rider has none here (review:
        // a leading woman behind the men's earlier wave read 4th)
        const cat = x => (x === me ? me.group : x.group) || '';
        return cat(r) !== cat(me) ? '—' : String(all.filter(x => cat(x) === cat(me)).indexOf(r) + 1);
      }
      return (mine ? me.bib : r.bib) || '—';
    };
    const col = mine ? '#fff' : '#' + r.color.toString(16).padStart(6, '0'), vals = cols.map(f => cell(f[0]));
    // each figure named: two of one unit -- the distance gap and the height difference -- told apart; its head word
    // after it unless the name already says it -- W/kg, a place, a bib's number (review)
    const said = cols.map((f, i) => {
      if (!vals[i] || vals[i] === '—') return '';
      const name = f[2](), head = f[3](), named = head.length > 2 && name.toLowerCase().split(/\s+/).some(w => w.startsWith(head.toLowerCase()));
      return name + ' ' + vals[i] + (named ? '' : ' ' + head);
    }).filter(Boolean).join(', ');
    return '<li class="' + (mine ? 'me' : '') + '"><span class="dot" style="background:' + col + '"></span><span class="nm">' + escapeHTML(r.name) + '</span>'
      // every cell escaped: a bib is whatever an event's start list gave (review: one with a tag ran as markup); a
      // screen reader hears the figures with their units, as the cells said them before the head row took the units
      // (review), from one unseen line last in the row -- the cells keep their places
      + cols.map((f, i) => '<span class="c' + (f[0] === 'bib' ? ' bib' : '') + '" aria-hidden="true">' + escapeHTML(vals[i]) + '</span>').join('')
      + (said ? '<span class="vh">' + escapeHTML(said) + '</span>' : '') + '</li>';
  }).join('') };
}
