'use strict';
/* ---------------- Велосипед, передачи и план по каденсу ---------------- */
// Нумерация как принято у велосипедистов: спереди 1 — самая маленькая звезда, сзади 1 — самая большая (самая лёгкая передача).
const FRONTS = { '50-34': [34, 50], '52-36': [36, 52], '53-39': [39, 53], '46-30': [30, 46], '48-35-26': [26, 35, 48], '1x40': [40], '1x44': [44] };
// задние звёзды от самой большой (1) к самой маленькой
const CASSETTES = {
  '10:11-25': [25, 23, 21, 19, 17, 15, 14, 13, 12, 11], '10:11-28': [28, 24, 21, 19, 17, 15, 14, 13, 12, 11],
  '10:12-25': [25, 23, 21, 19, 17, 16, 15, 14, 13, 12], '10:12-28': [28, 25, 23, 21, 19, 17, 15, 14, 13, 12],
  '10:11-32': [32, 28, 25, 23, 21, 19, 17, 15, 13, 11], '10:11-34': [34, 31, 28, 24, 21, 19, 17, 15, 13, 11], '10:11-36': [36, 32, 28, 24, 21, 19, 17, 15, 13, 11],
  '11-28': [28, 25, 23, 21, 19, 17, 15, 14, 13, 12, 11], '11-32': [32, 28, 25, 22, 20, 18, 16, 14, 13, 12, 11], '11-42': [42, 37, 32, 28, 24, 21, 19, 17, 15, 13, 11],
  '11-34': [34, 30, 27, 24, 21, 19, 17, 15, 14, 13, 12, 11]
};
const CASS_GROUPS = [[t('cass.n', { n: 10 }), ['10:11-25', '10:11-28', '10:12-25', '10:12-28', '10:11-32', '10:11-34', '10:11-36']], [t('cass.n', { n: 11 }), ['11-28', '11-32', '11-42']], [t('cass.n', { n: 12 }), ['11-34']]];
const cassName = k => k.replace('10:', '').replace('-', '–');
const FRONT_LABEL = { '50-34': '50/34 (' + t('front.compact') + ')', '52-36': '52/36', '53-39': '53/39', '46-30': '46/30 (' + t('front.gravel') + ')', '48-35-26': '48/35/26 (' + t('front.triple') + ')', '1x40': '1× 40', '1x44': '1× 44', custom: t('bike.custom') };
function parseTeeth(str, min, max) { const a = String(str || '').split(/[^0-9]+/).map(Number).filter(n => n >= min && n <= max); return a; }
const bikeF = () => settings.plan.front === 'custom' && (settings.plan.frontCustom || []).length ? settings.plan.frontCustom : (FRONTS[settings.plan.front] || FRONTS['50-34']);
const bikeR = () => settings.plan.cass === 'custom' && (settings.plan.cassCustom || []).length ? settings.plan.cassCustom : (CASSETTES[settings.plan.cass] || CASSETTES['10:11-28']);
const gearTeeth = (f, r) => [bikeF()[clamp(f, 1, bikeF().length) - 1], bikeR()[clamp(r, 1, bikeR().length) - 1]];
const gearLabel = (f, r) => f + '×' + r;
let gearF = 2, gearR = 6;
// The gear the bike's shifter is in, the first connected one's that has told it (an ANT+ shifter, the maintainer,
// 2026-12-11): { f, r, nf, nr } -- the gears from 1 as here, null where unknown, and how many there are; null with none
function shifterGear() { const d = Sensors.devs.find(x => x.gear); return d ? d.gear : null; }
// a shifter telling a gear, either side of it: the gear ridden is then its, not the page's buttons'
const shifterTells = () => { const g = shifterGear(); return !!g && !!(g.f || g.r); };
// A gear the shifter told, ridden where the trainer rides by its gears (a cadence sensor's speed, the plan by gears):
// its teeth from the bike set here, the trainer's own cassette and not the bike's (the maintainer, 2026-12-11)
function rideGear(g) {
  if (g.f) gearF = clamp(g.f, 1, bikeF().length);
  if (g.r) gearR = clamp(g.r, 1, bikeR().length);
  updateModeUI();
}
// a shifter's gear as the devices' list and the chooser say it, as the gear's own box does: "2×6 · 50×17"
function gearText(g) {
  if (!g || (!g.f && !g.r)) return '—';
  const F = bikeF(), R = bikeR(), known = g.f && g.r && g.f <= F.length && g.r <= R.length;
  return (g.f || '–') + '×' + (g.r || '–') + (known ? ' · ' + F[g.f - 1] + '×' + R[g.r - 1] : '');
}
// A track point's gear (js/ride.js trackPoint): [front, its teeth, rear, its teeth], 0 for what is unknown -- a gear
// past the bike set here has no teeth --; none without a shifter
function gearOfPoint() {
  if (!shifterTells()) return null; // none known yet: a plan's step still shifts (review, 2026-12-11)
  const g = shifterGear();
  const F = bikeF(), R = bikeR(), teeth = (n, list) => n && n <= list.length ? list[n - 1] : 0;
  return [g.f || 0, teeth(g.f, F), g.r || 0, teeth(g.r, R)];
}
// the shifter telling other numbers of chainrings or sprockets than the bike set here: said under them
function renderGearWarn() {
  const el = $('#gearWarn'), g = shifterGear(), F = bikeF().length, R = bikeR().length;
  const off = !!g && ((g.nf != null && g.nf !== F) || (g.nr != null && g.nr !== R));
  el.classList.toggle('hidden', !off);
  const said = off ? t('gear.countWarn', { f: g.nf ?? F, r: g.nr ?? R, bf: F, br: R }) : '';
  if (el.textContent !== said) el.textContent = said;
}
function defaultPlan() {
  // the chainrings and the cassette alone: the own plan's steps left the ride for Training (FR-712-033), its example
  // with them (training/own_plan.py EXAMPLE); steps kept from before stay, the conversion's source
  return { front: '50-34', cass: '10:11-28', updated: 0, steps: [] };
}
// what every copy of the settings is made to hold: as the page opens, and when another copy takes this browser's place
function fitSettings() {
  if (!settings.plan || !Array.isArray(settings.plan.steps)) settings.plan = defaultPlan();
  // a free ride by default (the maintainer, 2026-12-28), once for everyone: the race was the default and is kept by
  // whoever picks it again
  if (!settings.freeFirst) { if (settings.mode !== 'plan') settings.mode = 'free'; settings.freeFirst = true; }
  if (!CASSETTES[settings.plan.cass] && settings.plan.cass !== 'custom') settings.plan.cass = '10:11-28';
  if (!settings.plan.updated && settings.plan.cass === '11-32') settings.plan.cass = '10:11-28';
  if (!settings.viewDefault3) { settings.view = 'chase'; settings.viewDefault3 = true; } // стандартный вид — от третьего лица
  // #471: a cadence sensor alone rides by the physics by default, once for everyone: the gear's speed was the default
  // and is kept by whoever picks it again
  if (!settings.cadPhysics) { settings.cadSpeed = 'physics'; settings.cadPhysics = true; }
  settings.char = 'me'; // выбор героев убран: игрок всегда в форме UBT
  // one volume for the menu's music and a ride's sounds (the maintainer, 2026-12-19): the menu's slider's is kept, the
  // ride's music's own gone with that music
  delete settings.rideMusicVol;
  // the one kilometre every route once shared goes to the route chosen now; each route keeps its own since
  if (settings.start && typeof settings.start.km === 'number') {
    const { km, ...rest } = settings.start;
    if (km > 0 && !(settings.startKm || {})[routeSel]) settings.startKm = Object.assign({}, settings.startKm, { [routeSel]: km });
    settings.start = rest;
  }
}
fitSettings();
let planSaveT = null;
function savePlan() {
  settings.plan.updated = Date.now(); saveSettings();
  if (Records.data) { Records.data.plan = settings.plan; clearTimeout(planSaveT); planSaveT = setTimeout(() => Records.save(), 1200); }
}
function syncPlanFromRecords() {
  const rp = Records.data && Records.data.plan;
  if (rp && Array.isArray(rp.steps) && (rp.updated || 0) > (settings.plan.updated || 0)) { settings.plan = JSON.parse(JSON.stringify(rp)); saveSettings(); renderPlanEditor(); }
}
function renderPlanEditor() {
  const P = settings.plan, F = bikeF(), R = bikeR();
  document.querySelectorAll('#modeSeg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === settings.mode ? 'true' : 'false'));
  $('#planEd').classList.toggle('hidden', settings.mode !== 'plan');
  $('#raceOpts').classList.toggle('hidden', settings.mode !== 'race');
  renderRaceOpts(); // block 3 gathers what the mode rides together, or nothing in a workout
  $('#plFront').innerHTML = Object.keys(FRONTS).concat('custom').map(k => '<option value="' + k + '"' + (k === P.front ? ' selected' : '') + '>' + FRONT_LABEL[k] + '</option>').join('');
  $('#plCass').innerHTML = CASS_GROUPS.map(g => '<optgroup label="' + g[0] + '">' + g[1].map(k => '<option value="' + k + '"' + (k === P.cass ? ' selected' : '') + '>' + cassName(k) + '</option>').join('') + '</optgroup>').join('') + '<option value="custom"' + (P.cass === 'custom' ? ' selected' : '') + '>' + t('bike.custom') + '</option>';
  $('#plFrontCustomF').classList.toggle('hidden', P.front !== 'custom'); $('#plCassCustomF').classList.toggle('hidden', P.cass !== 'custom');
  if (document.activeElement !== $('#plFrontCustom')) $('#plFrontCustom').value = (P.frontCustom || []).slice().reverse().join('-');
  if (document.activeElement !== $('#plCassCustom')) $('#plCassCustom').value = (P.cassCustom || []).slice().reverse().join('-');
  $('#plBikeInfo').textContent = t('bike.info', { f: F.length, fl: F.slice().reverse().join('/'), r: R.length, rl: R[R.length - 1] + '–' + R[0] });
  // a shifter's gear ridden on the chainrings and cassette as now set, and said where they differ from its own
  const told = shifterGear(); if (told) rideGear(told); else renderGearWarn();
  renderPlanChart(); if (phase === 'menu') renderStartSum();
}
