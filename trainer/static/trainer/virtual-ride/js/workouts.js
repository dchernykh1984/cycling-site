'use strict';
/* ---------------- The plan screen: the workouts a plan ride rides (Training, issue #712; intervals.icu, #471) ----------------- */
// Three lists, read when the page learns who rides: the member's own workouts of the site for their eight days and the
// undated ones (Training), the workouts planned in intervals.icu that are not the site's own sent there, and the
// site's ready workouts, grouped behind a button -- a guest's only list. Every workout comes with its steps expanded
// in watts with the one FTP the site rides with (FR-712-034); one by FTP with none comes greyed, saying why. The page
// remembers which one was picked (settings.planPick), so a reload picks it again while it is still listed.
const Icu = { list: null, failed: '', plan: null, pickFailed: '' };
const Train = { list: null, ready: null, failed: '', readyFailed: '', readyOpen: false };
const READY_GROUPS = { ftp_test: () => t('ready.ftp_test'), base: () => t('ready.base'), cadence_gears: () => t('ready.cadence_gears') };
const AHEAD_DAYS = 8; // the rider's own today and the seven days after it
// the rider's own today, as their calendar counts days
const localDay = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
// a planned day (YYYY-MM-DD) in the words of the page: the weekday, the day and the month
function fmtDay(iso) {
  const [y, m, d] = String(iso).split('-').map(Number);
  return y && m && d ? dateWords(new Date(y, m - 1, d), { weekday: 'short', day: 'numeric', month: 'short' }) : '';
}
const signedIn = () => !!(Records.me && Records.me.authenticated);
function icuOn() { const who = Records.me; return !!(who && who.authenticated && who.intervals_connected); }
// what is picked: { src: 'site' | 'ready' | 'icu', id }, or null -- an intervals.icu workout picked before Training
// came (settings.planIcu) still picked
function picked() {
  if (!settings.planPick && settings.planIcu != null) settings.planPick = { src: 'icu', id: settings.planIcu };
  const p = settings.planPick;
  if (!p) return null;
  if ((p.src === 'site' || p.src === 'icu') && !signedIn()) return null;
  if (p.src === 'icu' && !icuOn()) return null;
  return p;
}
const isPicked = (src, id) => { const p = picked(); return !!p && p.src === src && p.id === id; };
// the rider's eight days by their own calendar: the site's window is wider, by its own date
function inMyDays(day) {
  const from = new Date(), to = new Date(); to.setDate(to.getDate() + AHEAD_DAYS - 1);
  return day >= localDay(from) && day <= localDay(to);
}
// the site's own workouts as listed here: undated ones, and dated ones in the rider's eight days
const siteListed = () => (Train.list || []).filter(w => !w.date || inMyDays(w.date));
// intervals.icu's that are the site's own -- sent from it, or brought to it -- show once, as the site's
const icuListed = () => { const ours = new Set((Train.list || []).map(w => w.intervals_event_id).filter(Boolean)); return (Icu.list || []).filter(w => !ours.has(w.id)); };
async function loadPlanLists() {
  Train.failed = Train.readyFailed = ''; Icu.failed = '';
  const reads = [];
  // an app newer than its site: no Training there yet (FR-DSK-026), its lists left out until the site has it
  if (siteBehind('training')) { Train.ready = []; Train.list = []; Icu.list = icuOn() ? null : []; }
  else reads.push(Site.get('/training/ready').then(r => { Train.ready = r; }, e => { Train.ready = []; Train.readyFailed = e.message; }));
  if (signedIn() && !siteBehind('training')) reads.push(Site.get('/training/workouts').then(r => { Train.list = r; }, e => { Train.list = []; Train.failed = e.message; }));
  else Train.list = [];
  if (icuOn()) reads.push(Site.get('/intervals/workouts?oldest=' + localDay(new Date())).then(r => { Icu.list = r; }, e => { Icu.list = []; Icu.failed = e.message; }));
  else Icu.list = [];
  renderIcu();
  await Promise.all(reads);
  // a workout picked before and no longer listed gives way: the rider picks again
  const p = picked();
  const still = p && (p.src === 'site' ? siteListed() : p.src === 'ready' ? Train.ready : icuListed()).some(w => w.id === p.id);
  if (p && !still) settings.planPick = null;
  if (p && still && p.src === 'icu') pickIcu(p.id); else renderIcu();
}
function pick(src, id) {
  settings.planPick = id == null ? null : { src, id }; delete settings.planIcu; saveSettings();
  if (src === 'icu' && id != null) pickIcu(id); else renderIcu();
}
async function pickIcu(id) {
  Icu.plan = null; Icu.pickFailed = ''; renderIcu();
  try {
    const w = await Site.get('/intervals/workouts/' + id);
    if (!isPicked('icu', id)) return; // another was picked while this one loaded
    // its cues, said from the workout's start, go each to the step they fall in, at their seconds into it
    let from = 0;
    const steps = w.steps.map(s => { const at = from; from += s.duration_s; return { min: s.duration_s / 60, w: s.power_w, w2: s.power_end_w, cad: s.cadence_rpm,
      cues: (w.cues || []).filter(c => c.at_s >= at && c.at_s < from).map(c => ({ at_s: c.at_s - at, text: c.text })) }; });
    Icu.plan = { name: w.name, ftp: w.ftp_w, steps };
  } catch (e) { if (isPicked('icu', id)) Icu.pickFailed = e.message; }
  renderIcu();
}
// a workout's row: its name, its day or none, its length; greyed when it rides by an FTP there is not -- but picked
// all the same as a workout together's one for all (block 3): each rider rides that by their own FTP, its creator
// asked for theirs at its line as anyone is (review, cycle 3)
function option(box, src, w, name, meta) {
  const b = document.createElement('button'); b.type = 'button'; b.className = 'route'; b.setAttribute('aria-pressed', isPicked(src, w.id) ? 'true' : 'false');
  b.innerHTML = '<b></b><span class="meta"></span>'; b.querySelector('b').textContent = name; b.querySelector('.meta').textContent = meta;
  if (w.needs_ftp) {
    b.disabled = !(signedIn() && typeof mpPlanForOn === 'function' && mpPlanForOn());
    b.querySelector('.meta').textContent = meta + ' · ' + (signedIn() ? t('plan.needsFtp') : Site.unconfirmed() ? t('plan.needsMail') : t('plan.needsSignIn'));
  }
  b.onclick = () => pick(src, w.id); box.appendChild(b);
}
const workoutLen = steps => { const timed = steps.reduce((a, s) => a + (s.min != null ? s.min * 60 : 0), 0); return fmtTime(timed) + (steps.some(s => s.min == null) ? '+' : ''); };
// a listed workout's length as the site gives it -- known with no FTP too, whose workout comes without steps (review)
// --, else from its steps (a list the desktop app kept from before)
const listedLen = w => w.duration_s != null ? fmtTime(w.duration_s) + (w.untimed ? '+' : '') : workoutLen(w.steps);
function heading(box, text) { const h = document.createElement('p'); h.className = 'hint'; h.textContent = text; box.appendChild(h); }
function renderIcu() {
  const box = $('#plIcuList'), member = signedIn(), p = picked(), lang = LANG.slice(0, 2);
  $('#plIcu').classList.remove('hidden');
  box.textContent = '';
  // the member's own, by day, then the undated
  const own = siteListed().slice().sort((a, b) => (a.date || '9') < (b.date || '9') ? -1 : 1);
  // an app newer than its site says why the site's workouts are missing (FR-712-035, review)
  if (siteBehind('training')) heading(box, t('plan.siteBehind'));
  else if (member) {
    heading(box, t('plan.yours'));
    if (!own.length) heading(box, Train.list == null ? t('icu.loading') : Train.failed ? t('icu.failed', { msg: Train.failed }) : t('plan.noneYours'));
    own.forEach(w => option(box, 'site', w, w.name, (w.date ? fmtDay(w.date) : t('plan.noDate')) + ' · ' + listedLen(w)));
  }
  if (icuOn()) {
    heading(box, Icu.list == null ? t('icu.loading') : Icu.failed ? t('icu.failed', { msg: Icu.failed }) : icuListed().length ? t('icu.list') : t('icu.none'));
    icuListed().forEach(w => option(box, 'icu', w, w.name || '—', fmtDay(w.date) + (w.duration_s ? ' · ' + fmtTime(w.duration_s) : '')));
  } else if (member && Records.me.intervals_available) {
    // where a plan is looked for: that one planned there can be ridden here (the maintainer, 2026-12-26)
    const a = document.createElement('a'); a.target = '_top'; a.href = Records.accountUrl + '#service-intervals'; a.textContent = t('connect.icuLink');
    heading(box, t('plan.fromIcu') + ' '); box.lastChild.append(a);
  }
  // the ready ones, behind their button, in their groups -- a guest's, the only ones there are, always open under a
  // heading: a button that folded nothing pressed nothing (review)
  if (member) {
    const toggle = document.createElement('button'); toggle.type = 'button'; toggle.className = 'btn'; toggle.textContent = t('plan.readyOpen');
    toggle.setAttribute('aria-expanded', Train.readyOpen ? 'true' : 'false');
    toggle.onclick = () => { Train.readyOpen = !Train.readyOpen; renderIcu(); };
    box.appendChild(toggle);
  } else heading(box, t('plan.readyOpen'));
  if (Train.readyOpen || !member) {
    if (Train.ready == null) heading(box, t('icu.loading'));
    else if (Train.readyFailed) heading(box, t('icu.failed', { msg: Train.readyFailed }));
    Object.keys(READY_GROUPS).forEach(group => {
      const rows = (Train.ready || []).filter(r => r.group === group);
      if (!rows.length) return;
      heading(box, READY_GROUPS[group]());
      rows.forEach(r => option(box, 'ready', r, r.name[lang] || r.name.en, listedLen(r)));
    });
  }
  // a picked workout that rides by an FTP there is not -- picked for all in block 3 -- says so, alone it waits for one
  const chosen = chosenPlan(), pickedRow = p && p.src !== 'icu' ? ((p.src === 'site' ? Train.list : Train.ready) || []).find(x => x.id === p.id) : null;
  $('#plIcuHint').textContent = member ? t('plan.pick') : Site.unconfirmed() ? t('plan.pick') + ' ' + t('mail.confirm') : t('plan.pickGuest');
  $('#plIcuInfo').textContent = !p ? '' : p.src === 'icu' ? (Icu.pickFailed ? t('icu.pickFailed', { name: icuName(p.id), msg: inSentence(Icu.pickFailed) }) : !Icu.plan ? t('icu.loadingOne', { name: icuName(p.id) })
    : t('icu.picked', { name: Icu.plan.name, n: Icu.plan.steps.length, t: workoutLen(Icu.plan.steps) }) + (Icu.plan.ftp ? t('icu.ftp', { w: Icu.plan.ftp }) : ''))
    : chosen ? t('icu.picked', { name: chosen.name, n: chosen.steps.length, t: workoutLen(chosen.steps) }) + (chosen.ftp ? t('plan.ftpSite', { w: chosen.ftp }) : '')
    : pickedRow && pickedRow.needs_ftp ? t('plan.needsFtp') : '';
  renderPlanChart(); if (phase === 'menu') renderStartSum();
  // block 3 says what a workout together's workout for all is: the one picked here (js/group-ride.js)
  if (typeof renderRaceOpts === 'function') renderRaceOpts();
}
const icuName = id => { const w = (Icu.list || []).find(x => x.id === id); return w ? w.name : ''; };
// the picked workout of the site's, as the ride rides it: its expanded steps, its name, which it is
function chosenPlan() {
  const p = picked(), lang = LANG.slice(0, 2);
  if (!p || p.src === 'icu') return null;
  const w = ((p.src === 'site' ? Train.list : Train.ready) || []).find(x => x.id === p.id); // none yet before the lists come
  if (!w || w.needs_ftp) return null;
  return { name: typeof w.name === 'string' ? w.name : (w.name[lang] || w.name.en), steps: w.steps, ftp: w.ftp_w, from: p.src === 'site' ? { workout_id: w.id } : { ready_id: w.id },
    src: w.source === 'intervals' ? 'icu' : p.src }; // the site's own, brought there from intervals.icu, is from there
}
const planSeconds = steps => steps.reduce((a, s) => a + (s.min != null ? s.min * 60 : 0), 0);
// what a plan ride rides: the picked workout once there, with which it is for the ride's save; null while none is
function planToRide() {
  const p = picked();
  if (p && p.src === 'icu') return Icu.plan ? { steps: Icu.plan.steps, name: Icu.plan.name, from: {}, src: 'icu' } : null;
  return chosenPlan();
}
// The plan to ride under the plan screen, a bar a step: as long as the step and as high as its target -- the power
// where the plan sets one (a ramp a slope; a step without a target no bar), else the cadence -- titled with both; a
// step of metres or an open one drawn as long as a minute, its length said in its title
function renderPlanChart() {
  const plan = planToRide(), steps = plan ? plan.steps : [];
  const secs = s => s.min != null ? s.min * 60 : 60;
  const byPower = steps.some(s => s.w != null), of = s => byPower ? [s.w, s.w2 != null ? s.w2 : s.w] : [s.cad, s.cad];
  const vals = steps.flatMap(of).filter(v => v != null), hi = Math.max(0, ...vals), lo = Math.min(...vals);
  $('#plChart').classList.toggle('hidden', !(hi > 0));
  if (!(hi > 0)) return;
  const W = 600, H = 80, total = steps.reduce((a, s) => a + secs(s), 0), unit = byPower ? t('u.w') : t('u.rpm');
  const y = v => H - v / hi * (H - 4);
  const svg = $('#plChartSvg'), make = (name, parent) => parent.appendChild(document.createElementNS('http://www.w3.org/2000/svg', name));
  svg.textContent = '';
  let x = 0;
  steps.forEach(s => {
    const w = secs(s) / total * W, [a, b] = of(s);
    if (a != null) {
      const bar = make('polygon', svg);
      bar.setAttribute('points', [x, H, x, y(a), x + w, y(b), x + w, H].map(n => +n.toFixed(1)).join(' '));
      make('title', bar).textContent = stepLen(s) + ' · ' + (a === b ? a : a + '–' + b) + ' ' + unit;
    }
    x += w;
  });
  const said = { v: lo === hi ? hi : lo + '–' + hi, u: unit, t: workoutLen(steps) };
  $('#plChartCap').textContent = byPower ? t('plan.chartPower', said) : t('plan.chartCad', said);
}
// nothing picked, or a picked one still loading or failed to: no plan ride starts until there is one
const planWaits = () => planToRide() == null;
function planSummary() {
  const plan = planToRide();
  return plan ? t('sum.icu', { name: plan.name, t: workoutLen(plan.steps) }) : t('sum.pick');
}
