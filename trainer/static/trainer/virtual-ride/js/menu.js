'use strict';
/* ---------------- Меню ---------------- */
function sparkline(cv, route) {
  const T = buildTrack(route), dpr = 2, g = cv.getContext('2d'); cv.width = 96 * dpr; cv.height = 38 * dpr;
  const o = {}, ys = []; let mn = 1e9, mx = -1e9; for (let i = 0; i <= 60; i++) { const y = sampleAt(T, T.L * i / 60, o).y; ys.push(y); mn = Math.min(mn, y); mx = Math.max(mx, y); }
  const r = Math.max(40, mx - mn); g.beginPath(); g.moveTo(0, cv.height);
  ys.forEach((y, i) => g.lineTo(i / 60 * cv.width, cv.height - 3 - (y - mn) / r * (cv.height - 8))); g.lineTo(cv.width, cv.height); g.closePath();
  g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--apple').trim() || '#C3323B'; g.globalAlpha = .85; g.fill();
  return T;
}
// a ring's route as its way round was chosen, and so kept with the settings, each ring its own (js/reverse.js); the chosen
// route's own ring as that route goes: a ride together is on its host's way round (js/group-ride.js)
const wayChosen = r => ROUTES.find(x => x.id === routeSel && baseId(x) === r.id) || (settings.reverse && settings.reverse[r.id] && reverseOf(r)) || r;
function pickRoute(id) {
  const r = ROUTES.find(x => x.id === id);
  if (r && (r.of || r.both_ways)) settings.reverse = Object.assign({}, settings.reverse, { [baseId(r)]: !!r.of });
  routeSel = id; store.set('route', id); settings.route = id; saveSettings(); renderMenu(); if (MP.status === 'on') mpSchedule(200);
}
// what the chosen route passes, on a line under the cards: in every card, the lists pushed the start and the finish two
// screens down on a computer and four on a phone (#786)
function renderSights(T) {
  const r = T.route, near = nearLandmarks(T); if (r.of) near.sort((a, c) => a.s - c.s); // the maps list them as the first way passes them
  const sights = near.filter(l => sightTold(T, l)).map(l => l.name);
  $('#routeSights').classList.toggle('hidden', !sights.length);
  $('#routeSights').textContent = sights.length ? t('route.sights', { route: r.name, list: sights.join(', ') }) : '';
}
function renderMenu() {
  const city = (ROUTES.find(r => r.id === routeSel) || ROUTES[0]).city; // the map of the chosen route: its routes are listed
  $('#cities').innerHTML = '';
  CITIES.forEach(c => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'city'; b.textContent = c.name; b.setAttribute('aria-pressed', c.id === city ? 'true' : 'false');
    b.onclick = () => { if (c.id !== city) pickRoute(wayChosen(ROUTES.find(r => r.city === c.id)).id); }; // another city: its first route
    $('#cities').appendChild(b);
  });
  const box = $('#routes'); box.innerHTML = '';
  ROUTES.filter(r => r.city === city && !r.of).map(wayChosen).forEach(r => { // a ring's two ways round are one card
    const b = document.createElement('button'); b.type = 'button'; b.className = 'route'; b.setAttribute('aria-pressed', r.id === routeSel ? 'true' : 'false');
    const cv = document.createElement('canvas'); const T = sparkline(cv, r);
    const pb = Records.best(r.id);
    b.innerHTML = '<b></b><span class="meta"></span><span class="desc"></span>';
    b.querySelector('b').textContent = r.name;
    b.querySelector('.meta').textContent = t('route.meta', { d: fmt1(T.L / 1000), g: Math.round(T.gain) }) + (pb ? ', ' + t('route.record', { t: fmtTime(pb) }) : '');
    b.querySelector('.desc').textContent = r.desc; b.appendChild(cv);
    if (r.id === routeSel) renderSights(T);
    b.onclick = () => pickRoute(r.id);
    box.appendChild(b);
  });
  renderStartSum(); renderSegState();
}
// The setup's sections fold by their headers, as the cabinet's do (the maintainer, 2026-12-09): each open until folded,
// the folded ones kept with the settings -- in this browser and, for a member, in their account. A section the page
// opens to show what is in it -- what a group's link named, why a workout waits -- is open for this visit alone.
const Folds = {
  shown: new Set(),
  // the account's copy may come through the API: anything but a list of keys folds nothing
  folded() { return Array.isArray(settings.folded) ? settings.folded : []; },
  open(key) { return this.shown.has(key) || !this.folded().includes(key); },
  render() {
    document.querySelectorAll('#menu .fold').forEach(b => {
      const open = this.open(b.dataset.fold);
      b.setAttribute('aria-expanded', open); b.closest('.box').classList.toggle('folded', !open);
    });
  },
  toggle(key) {
    const folded = this.folded().filter(k => k !== key);
    if (this.open(key)) folded.push(key);
    this.shown.delete(key); settings.folded = folded; saveSettings(); this.render();
  },
  // open for the visit, the account's copy arriving later with it folded too
  show(el) { this.shown.add(el.closest('.box').querySelector('.fold').dataset.fold); this.render(); }
};
// a page opened by a group's link shows what the link named: the group's card, or a guest's word on signing in to it
if (LINKED) Folds.show($('#mpGroups'));
// every change: kept in this browser and, for a signed-in member, with their account
function saveSettings() {
  settings.unsent = true; store.set('settings', settings);
  if (Records.synced) SettingsSync.later();
}
// Another copy takes this browser's place whole, never laid over it: what the copy lacks is the default, not what another
// member left here (the maintainer, 2026-11-29). marks: whose copy it now is, and its stamp. The menu shows the result.
function replaceSettings(kept, marks) {
  Object.keys(settings).forEach(k => { delete settings[k]; });
  Object.assign(settings, settingsDefaults(), kept, marks); fitSettings(); store.set('settings', settings);
  routeSel = ROUTES.some(r => r.id === settings.route) ? settings.route : firstRoute(); store.set('route', routeSel);
  // the rider on the road as well as in the preview: at the height, and on the bike, the copy brings
  // block 2's list drawn again too: the copy's pick, and its rows a workout for all may pick (review, cycle 4)
  fillSettings(); renderMenu(); renderPlanEditor(); renderIcu(); setPreview(settings.char); setPlayerChar(settings.char); renderStartSum();
  Sensors.noteGives(); // what the devices here gave, which the copy may lack (review)
  renderSources(); // the Readings' choices -- the way each is taken, what it shows -- as the copy has them
  Sensors.fromAccount(); // and its devices: the ones the account names, remembered here too
  renderDevs(); Calib.recheck(); // and the meters it ticks to be calibrated as they connect (js/bluetooth.js Calib)
  // and its view, on the setup page: V went on from the one before, its first press changing nothing (review,
  // 2026-12-04). A ride under way keeps its own
  if (typeof phase !== 'undefined' && phase === 'menu') setView(settings.view, true);
}
// the account's copy, saved later than this browser's
function takeSettings(kept, savedAt) {
  if (!kept || typeof kept !== 'object' || Array.isArray(kept)) return;
  replaceSettings(kept, { owner: SettingsSync.me(), synced: savedAt, unsent: false });
}
// a number held to its field's own min and max: the page says the range once (a child rides from 10 kg and 70 cm)
const inRange = (id, v) => clamp(v, +$(id).min, +$(id).max);
function readSettings() {
  readWheel(); settings.trainer = $('#trainer').value;
  settings.mass = inRange('#mass', +$('#mass').value || 75); settings.height = inRange('#height', Math.round(+$('#height').value || 178)); settings.bikeType = BIKE_TYPES[$('#bikeType').value] ? $('#bikeType').value : 'road'; settings.bikeKg = Math.round(clamp(+$('#bikeKg').value || bikeType().kg, 5, 30) * 10) / 10; settings.bots = +$('#bots').value; settings.level = $('#level').value; settings.difficultyExact = +$('#difficulty').value; settings.difficulty = quarter(settings.difficultyExact); settings.hrmaxGiven = $('#hrmax').value !== ''; settings.hrmax = clamp(settings.hrmaxGiven ? +$('#hrmax').value : HRMAX_ASSUMED, 120, 230); settings.view = $('#view').value; settings.cadSpeed = $('#cadSpeed').value;
  settings.wind = { on: $('#windOn').checked, from: +$('#windFrom').value || 0, ms: Math.round(clamp(+$('#windMs').value || 5, 1, +$('#windMs').max)) };
  readSegments();
  readBoardFields();
  saveSettings();
}
// the menu of bikes, each with its weight but the chosen one: closed, the menu has room for a name alone and cut the
// weight off, and the chosen bike's weight stands in the field below
function nameBikes() { for (const o of $('#bikeType').options) { const b = BIKE_TYPES[o.value]; o.text = b.name + (o.selected ? '' : ', ≈' + fmt1(b.kg) + ' ' + t('u.kg')); } }
// the difficulty's number beside its slider, as it is dragged
function renderDifficulty() { const el = $('#difficulty'), v = el.value + '%'; $('#difficultyV').textContent = v; el.setAttribute('aria-valuetext', v); }
function fillSettings() { $('#appLook').classList.toggle('hidden', !window.desktop); $('#quality').value = quality(); renderWheel(); $('#trainer').value = settings.trainer; $('#mass').value = settings.mass; $('#height').value = settings.height || 178; $('#bikeType').innerHTML = Object.keys(BIKE_TYPES).map(k => '<option value="' + k + '"></option>').join(''); $('#bikeType').value = BIKE_TYPES[settings.bikeType] ? settings.bikeType : 'road'; nameBikes(); $('#bikeKg').value = settings.bikeKg || bikeType().kg; renderBodyHint(); $('#bots').value = settings.bots; $('#level').value = settings.level; $('#difficulty').value = difficultyOf(settings); renderDifficulty(); $('#hrmax').value = hrmaxGiven() ? settings.hrmax : ''; $('#hrmaxHint').textContent = t('body.hrmaxHint', { n: HRMAX_ASSUMED }); $('#view').value = settings.view; $('#cadSpeed').value = settings.cadSpeed || 'physics'; $('#musicVol').value = settings.musicVol || 0; $('#ergBy').value = settings.ergBy === 'lead' ? 'lead' : 'trainer'; renderWind(); renderSegments(); renderBoardFields(); $('#mpDiscord').checked = !!settings.discordRoom; $('#mpEvent').checked = !!settings.mpEvent; $('#mpPlanFor').value = settings.mpPlanFor === 'all' ? 'all' : 'own'; $('#hrvOn').checked = !!settings.hrv; renderKits(); Folds.render(); appHooks.filled.forEach(hook => hook()); }
// One who never gave their maximum heart rate saw zones worked out from the default and was told nowhere (the maintainer,
// 2026-12-26): its field stands empty, and while a strap is on they are asked for it under the devices, the words
// leading to the field among the rider's own.
const hrmaxGiven = () => !!settings.hrmaxGiven || settings.hrmax !== HRMAX_ASSUMED;
function askHrMax() {
  const el = $('#hrmaxAsk'), ask = !hrmaxGiven() && Sensors.live('hr').length > 0;
  if (el.classList.contains('hidden') === ask) { el.firstElementChild.textContent = t('body.hrmaxAsk', { n: HRMAX_ASSUMED }); el.classList.toggle('hidden', !ask); }
}
$('#hrmaxAsk a').onclick = e => {
  e.preventDefault();
  const field = $('#hrmax'); Folds.show(field); field.scrollIntoView({ block: 'center' }); field.focus({ preventScroll: true });
};
// the wind's box, kept with the other settings: its direction and speed shown while it is on
function renderWind() {
  const w = settings.wind || {}; $('#windOn').checked = !!w.on; $('#windFrom').value = String(w.from || 0); $('#windMs').value = w.ms || 5;
  $('#windOpts').classList.toggle('hidden', !w.on); $('#windHint').classList.toggle('hidden', !w.on);
}
// what is being built is named: the route chosen, on whatever map it lies -- a kids' map was "Building Almaty" too
function showLoading(on) {
  if (on) $('#loading').textContent = ROUTES.some(r => r.id === routeSel) ? t('loadingRoute', { route: routeName(routeSel) }) : t('loading');
  $('#loading').classList.toggle('hidden', !on);
}
// The menu's music, at the page's one volume (settings.musicVol, the menu's slider): while the menu is on screen, quiet
// through a ride -- whose sounds are its world's (the maintainer, 2026-12-19; audio/sound.js). It plays while the volume is
// above 0. A browser lets a page sound only once it is touched -- a slider is -- and one that refuses to play it leaves
// the page silent, the page working on.
// shortcut: iOS ignores an element's volume, so on an iPhone the slider only turns the menu's music on and off (the
// world's sounds go through Web Audio and follow it); send the music through Web Audio too if iPhone riders ask
const MENU_MUSIC_GAIN = .5; // twice quieter than the volume says, a ride's sounds as it says (the maintainer, 2026-12-25)
function playMusic() {
  const music = $('#music'), v = phase === 'menu' ? soundVolume() : 0;
  music.volume = v * MENU_MUSIC_GAIN;
  if (v) music.play().catch(() => {}); else music.pause();
}
