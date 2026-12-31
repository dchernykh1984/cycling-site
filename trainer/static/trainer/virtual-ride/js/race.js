'use strict';
/* ---------------- Состояние заезда ---------------- */
function bikeType() { return BIKE_TYPES[settings.bikeType] || BIKE_TYPES.road; }
// the player's rider in the UBT kit, its size by their height; a woman's figure when their profile says so (MeOut.female)
// a rider's figure, bike and all, at their height: the model is a rider of FIGURE_CM
const FIGURE_CM = 178;
const figureSize = cm => (cm || FIGURE_CM) / FIGURE_CM;
// what a kit puts on a rider of the page's own: a team's, or a bot's jersey, helmet, shoes and bike -- the rider's own
// figure, face and height stay
const teamKit = id => (Object.keys(KITS).includes(id) ? KITS[id] : null);
function kitOver(id) {
  if (teamKit(id)) return teamKit(id).over;
  const c = CHARS.find(x => x.id === id);
  if (!c) return KITS.ubt.over;
  return { a: c.a, b: c.b, trim: c.b, pat: c.pat, helmet: c.helmet, stripe: c.b, bike: c.bike, rim: c.rim, deep: !!c.deep, shoe: c.shoe,
    sleeve: undefined, sleeveTex: false, cuff: undefined, orn: undefined, bib: undefined, backText: '' };
}
const ownKit = () => (RIDER_KITS.includes(settings.kit) ? settings.kit : KIT_UBT);
// the colour that stands for the rider in the race's lists: the kit's main one, a white kit's team colour
const ownColour = () => { const k = kitted(charById(settings.char)); return k.mark || k.a; };
// the team a member's profile names goes on the back of a bot's kit, as written (the maintainer, 2026-11-30); a team's
// kit carries its own name
const ownTeam = () => ((Records.me && Records.me.authenticated && Records.me.team) || '').trim();
const teamOnBack = (kit, team) => (teamKit(kit) ? '' : (team || '').trim());
function kitted(ch, kit = ownKit()) { return Object.assign({}, ch, kitOver(kit), { size: figureSize(settings.height), tire: bikeType().tire }, ch.id === PLAYER_CH.id ? { female: riderIsFemale(), teamName: teamOnBack(kit, ownTeam()), bikeKind: settings.bikeType } : {}); }
// the colours chosen for the bike, the helmet and the glasses, over their own (js/kits.js renderColours); an id this page
// does not know -- none chosen, or a newer page's -- leaves their own
const rideColour = id => (Object.keys(RIDE_COLOURS).includes(id) ? id : '');
function painted(bike, helmet, glasses) {
  const b = RIDE_COLOURS[rideColour(bike)], h = RIDE_COLOURS[rideColour(helmet)], g = RIDE_COLOURS[rideColour(glasses)];
  return Object.assign({}, b && { bike: b.c }, h && { helmet: h.c }, g && { glass: g.c });
}
// the page's own rider: the kit, and the colours chosen over it
const ownRider = id => Object.assign(kitted(charById(id)), painted(settings.bikeColour, settings.helmetColour, settings.glassesColour));
// the profile's gender, 'F' or 'M', or null where it names neither (a guest's page too)
const profileGender = () => (Records.me && Records.me.female ? 'F' : Records.me && Records.me.male ? 'M' : null);
// a woman's figure: as the profile says; one that says neither, as the member chose it with their kit (js/kits.js)
const riderIsFemale = () => { const g = profileGender(); return g ? g === 'F' : settings.figure === FIGURE.FEMALE; };
// the words for the player's rider in the language's own gender: "Gonshchitsa" in Russian for a woman
function renderRiderWords() {
  const she = riderIsFemale(), title = $('#hRider [data-t^="sec.rider"]'), prevCv = $('#charPrev');
  if (title) { title.dataset.t = she ? 'sec.riderF' : 'sec.rider'; title.textContent = she ? t('sec.riderF') : t('sec.rider'); }
  const kit = { kit: kitName(ownKit()) };
  if (prevCv) { prevCv.dataset.tLabel = she ? 'a11y.riderPreviewF' : 'a11y.riderPreview'; prevCv.setAttribute('aria-label', she ? t('a11y.riderPreviewF', kit) : t('a11y.riderPreview', kit)); }
}
function renderBodyHint() {
  const el = $('#bodyHint'); if (!el) return; const h = settings.height || 178, m = settings.mass || 75, a = riderAero(h, m), bt = bikeType(), bk = settings.bikeKg || bt.kg, cda = a.CdA * bt.aero, bmi = m / Math.pow(h / 100, 2);
  el.textContent = t('body.hint', { a: numF(a.A, 2), cda: numF(cda, 3), total: fmt1(m + bk), bike: lc(bt.name), kg: fmt1(bk) }) + (bmi < 15 || bmi > 45 ? t('body.check') : '');
} // игрок всегда в форме UBT
let paused = false, demoP = 150;
let routeSel = store.get('route', null);
if (!ROUTES.some(r => r.id === routeSel)) routeSel = firstRoute(); // the first visit, or a route no map has any more
const HRMAX_ASSUMED = 185; // the maximum heart rate the zones are worked out from until the rider gives their own
// what a member who has never ridden starts from, and a guest after a member signed out (the maintainer, 2026-11-29)
const settingsDefaults = () => ({ circ: 2105, trainer: 'fluid', ring: 50, mass: 75, bots: 6, level: 'mid', look: 'bodycam', difficulty: 50, hrmax: HRMAX_ASSUMED, view: 'chase', char: 'me', wind: { on: false, from: 0, ms: 5 }, segments: { on: false, fields: {} }, hrv: false });
const settings = Object.assign(settingsDefaults(), store.get('settings', {}));
// the route chosen, kept with the settings and so with the account (the maintainer, 2026-11-29): every device opens on
// it, its start where the member chose -- "where you finished" takes the ride on from there (start-at.js)
if (ROUTES.some(r => r.id === settings.route)) routeSel = settings.route;
// the wind the settings ask for, { ms, from }, or none; the words for it: "5 m/s from the north"
const ownWind = () => settings.wind && settings.wind.on && settings.wind.ms > 0 ? { ms: settings.wind.ms, from: settings.wind.from || 0 } : null;
const windFrom = (from, lang = LANG) => [t('wind.n', null, lang), t('wind.ne', null, lang), t('wind.e', null, lang), t('wind.se', null, lang), t('wind.s', null, lang), t('wind.sw', null, lang), t('wind.w', null, lang), t('wind.nw', null, lang)][Math.round((from || 0) / 45) % 8];
const windWords = w => t('wind.sum', { ms: Math.round(w.ms), from: windFrom(w.from) }); // whole m/s, as it is set

function spawnBots(n, levelKey, s0) {
  bots.forEach(removeRiderModel); bots = [];
  const lv = LEVELS[levelKey] || LEVELS.mid, W = world.route.width, pool = CHARS.filter(c => c.id !== ownKit()); // not the bot whose kit the rider wears
  for (let i = 0; i < n; i++) {
    const ch = pool[i % pool.length];
    const b = newRider(ch.name, ch.a, ch.mass, s0 - 3 - (i % 4) * 2.2, clamp(1.2 + (i % 3) * 1.6 + Math.random() * .4, .8, W / 2 - 1));
    b.ch = ch; b.wkg = lv[0] + (lv[1] - lv[0]) * (i + Math.random()) / Math.max(1, n); b.seed = Math.random() * 100; b.rank = i + 1;
    addRiderModel(b, ch); bots.push(b);
  }
}
function setPlayerChar(id) {
  settings.char = charById(id).id;
  if (playerAvatar) { scene.remove(playerAvatar.g); freeRiderModel(playerAvatar); }
  playerAvatar = makeRider(ownRider(settings.char)); playerAvatar.g.visible = false; scene.add(playerAvatar.g);
  if (me) me.color = ownColour();
}
/* превью персонажа в меню */
let prev = null;
function initPreview() {
  const cv = $('#charPrev'); if (!cv) return;
  try {
    const r = newRenderer({ canvas: cv, antialias: true, alpha: true }); r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    const sc = new THREE.Scene(); sc.add(new THREE.HemisphereLight(0xe6efff, 0x6a5e4c, .85 * LEGACY_LIGHT)); const dl = new THREE.DirectionalLight(0xfff2dc, .9 * LEGACY_LIGHT); dl.position.set(-2, 3, 2); sc.add(dl);
    const disc = new THREE.Mesh(new THREE.CircleGeometry(1.1, 40), new THREE.MeshLambertMaterial({ color: 0x9aa3ab })); disc.rotation.x = -Math.PI / 2; sc.add(disc);
    const c = new THREE.PerspectiveCamera(30, 1, .1, 50); c.position.set(3.1, 1.65, 3.45); c.lookAt(0, .88, 0);
    prev = { r, sc, c, model: null, rot: -.6, ph: 0 };
  } catch (e) { cv.classList.add('hidden'); }
}
function setPreview(id) {
  if (!prev) return; if (prev.model) { prev.sc.remove(prev.model.g); freeRiderModel(prev.model); }
  prev.model = makeRider(ownRider(id)); prev.sc.add(prev.model.g);
}
function renderPreview(dt) {
  if (!prev || !prev.model) return; const cv = prev.r.domElement, w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return;
  if (cv.width !== Math.round(w * prev.r.getPixelRatio())) { prev.r.setSize(w, h, false); prev.c.aspect = w / h; prev.c.updateProjectionMatrix(); }
  prev.rot += dt * .45; prev.ph += dt * 8; prev.model.g.rotation.y = prev.rot; poseRider(prev.model, prev.ph); prev.r.render(prev.sc, prev.c);
}
function renderChars() {} // выбор героев убран
// What would change a ride under way -- the rider's figure, the settings it started with -- waits for the menu: the
// site answering again mid-ride (Records.connect's retry) rebuilt the figure in the member's kit and swapped a guest's
// settings for the defaults under them (review, cycle 5)
const atMenu = [];
function whenMenu(f) { if (phase === 'menu' || phase === 'loading') f(); else atMenu.push(f); }
function startMenu() { // страница 1: настройки (3D-сцена скрыта и не рисуется)
  if (phase !== 'menu') rememberEnd(); // back from a ride: where it ended, for the next one to start there
  // back from a start line before its start: the ride waits for the member again, by itself or their button -- but not
  // in its last seconds, when it would take them straight back
  if (phase === 'countdown' && groupRide && typeof MP !== 'undefined' && groupRide.startAt - Date.now() > mpEnterBefore(routeSel)) MP.started.delete(groupRide.gid);
  phase = 'menu'; paused = false; Segs.stop(); shotsClear(); PowerLock.reset(); Watch.stop(false); // a ride's snapshots go with it: the results were their place; its lock and its watching too
  atMenu.splice(0).forEach(f => { try { f(); } catch (e) { console.error(e); } }); // before the rider below takes the settings
  // a ride's words end with it, those kept to be read whole and the one on screen: one kept came back in the next ride
  // (review, 2026-12-16)
  toastKept = []; toastNow = null; toastT = 0; $('#toast').classList.remove('show');
  $('#menu').classList.remove('hidden'); $('#gl').classList.add('hidden'); $('#hud').classList.add('hidden'); $('#count').classList.add('hidden');
  $('#resM').classList.add('hidden'); $('#pauseM').classList.add('hidden');
  bots.forEach(removeRiderModel); bots = [];
  me = newRider(t('you'), ownColour(), settings.mass, 0, 2.6);
  applyLook('clean'); setView(settings.view, true); renderStartSum();
  groupRide = null; rideMode = settings.mode; MP.resultsFor = null; if (MP.status === 'on') mpSchedule(300); renderMP();
  Guest.changed(); playMusic(); // a ride left unsaved is in no copy of the tab's (js/guest.js)
}
function renderStartSum() {
  renderStartAt(); // the route block's start, which a linked ride's start may take over
  const el = $('#startSum'); if (!el) return;
  const mine = typeof MP !== 'undefined' && mpStartTarget(); // what Start rides: a linked ride, the member's own
  const r = ROUTES.find(x => x.id === (mine ? mine.route : routeSel)) || ROUTES[0]; // on its route, in its wind
  const mode = mine ? ((mine.kind || 'race') === 'ride' ? t('sum.groupRide') : mine.kind === 'plan' ? t('sum.groupPlan') : t('sum.group')) : settings.mode === 'plan' ? planSummary() : settings.mode === 'free' ? t('where.free') : +settings.bots ? t('sum.raceBots', { n: settings.bots }) : t('sum.raceAlone');
  const sm = Sensors.mode(), dev = sm === 'demo' ? t('sum.demo') : sm === 'power' ? t('sum.power') : sm === 'speed' ? t('sum.speed') : t('sum.cadence');
  el.innerHTML = '<b></b><span></span>'; el.querySelector('b').textContent = r.name;
  const w = mine ? groupWind(mine) : ownWind(), from = mine ? mine.start_m || 0 : resolveStart(r).m; // and from its start
  // to its finish: a linked ride's, else the member's own where a ride of theirs finishes (a workout has none)
  const to = mine ? mine.finish_m ?? null : settings.mode === 'plan' ? null : resolveFinish(r).m;
  const cps = mine ? (mine.controls || []).length : racesControls() ? ownControls(r, from, to).length : 0; // its checkpoints, a race's
  el.querySelector('span').textContent = mode[0].toUpperCase() + mode.slice(1) + ', ' + dev + (Sensors.live('hr').length ? ', ' + t('sum.hr') : '') + ', ' + lc(bikeType().name) + ' ' + fmt1(settings.bikeKg || bikeType().kg) + ' ' + t('u.kg') + (w ? ', ' + windWords(w) : '') + (from ? ', ' + t('sum.startKm', { km: kmWords(from) }) : '') + (to != null ? ', ' + t('sum.finishKm', { km: kmWords(to) }) : '') + (cps ? ', ' + t('sum.controls', { n: cps }) : '') + '.';
  if (heavyRoute(r) && matchMedia('(pointer: coarse)').matches) { const n = document.createElement('small'); n.className = 'heavy'; n.textContent = t('route.heavy'); el.appendChild(n); }
}
// A route this full of buildings and streets may draw slowly on a phone, which is told so (specs/495-virtual-race):
// Granfondo 2026, the Medeu climb and the centre's loop have 1000 to 1400 of them, the others under 700; a route whose
// surroundings are fetched apart (maps.js) has more
const HEAVY_SCENERY = 800, heavyRoute = r => !r.light && (r.apart != null || (r.buildings || []).length + (r.roads || []).length > HEAVY_SCENERY);
// страница 2: заезд
let starts = 0; // each start's own number: one still waiting for its route's file when another was made is called off
function startRace() {
  $('#music').pause(); // the menu's music is the menu's: a ride is heard in its world's sounds (audio/sound.js)
  ErgMatch.reset(); // each ride measures its trainer against its power anew
  shotsClear(); // and takes its own snapshots
  PowerLock.reset(); // its power held by its own lock, if any
  Records.onScreen = null; // a ride before, sent later, writes nothing into this one's results (issue #730)
  Watch.stop(false); // its camera on its own rider (js/watch.js)
  readSettings();
  Calib.close(false); // a meter's calibration window, open as the ride starts: a calibration under way goes on, said on the screen
  // a group rides as a race -- a ride together endless --, a workout together as the rider's own workout
  rideMode = groupRide ? (groupRide.kind === 'plan' ? 'plan' : 'race') : settings.mode;
  rideWind = groupRide ? groupRide.wind : ownWind(); // in a group race, its host's: everyone in it rides in one air
  const route = ROUTES.find(r => r.id === routeSel), start = ++starts;
  showLoading(true);
  setTimeout(async () => {
    const whole = await surroundingsOf(route); // the route's surroundings, where they come apart from its map (maps.js)
    if (start !== starts) return;
    $('#gl').classList.remove('hidden'); onResize();
    // a kids' map's route anew each day, what grows and lives on it drawn again (js/fairy.js), and a map's sky
    // (js/clouds.js); any other kept
    const seed = rideSeed(route);
    if (!world || world.route.id !== route.id || (world.seed !== seed && !world.skyOf) || (world.bare && whole)) { buildWorld(route, seed); world.bare = !whole; }
    else if (world.seed !== seed) newSky(world, seed); // a real map's new day: its sky alone drawn again
    fairyStart(world);
    // where this ride starts: a ride or race together at its host's start, any other where the member chose; the
    // arches go there (start-at.js)
    const startM = groupRide ? groupRide.startM || 0 : resolveStart(route).m;
    world.S0 = world.S00 + startM;
    // and where it finishes: a ride or race together at its host's finish, any other where the member chose -- a
    // workout nowhere; null: the lap's line. Its checkpoints, a ride or race together's.
    world.finishM = groupRide ? groupRide.finishM ?? null : rideMode === 'plan' ? null : resolveFinish(route).m;
    world.controls = groupRide ? groupRide.controls || [] : rideMode === 'race' ? ownControls(route, startM, world.finishM) : [];
    world.finBack = world.finishM == null ? lineBack(world.T, world.S0) : 0; placeArches(world);
    Segs.prepare(world); // the member's Strava segments on this route, read while the countdown runs
    segSayMissing();
    world.lms.forEach(l => { l.done = false; });
    me = startRider(newRider(t('you'), ownColour(), settings.mass, world.S0, keepLane(route.width)));
    // the rider's place in the order the ride's riders came in: their row on its start's grid (js/pack.js)
    // one not in the list the page had -- come after it -- stands at the back, as the others' pages put them
    me.rank = groupRide && groupRide.order ? (groupRide.order[Records.me && Records.me.user_id] ?? LATE_RANK) : 0;
    const bt = bikeType(); me.CdA = riderAero(settings.height, settings.mass).CdA * bt.aero; me.bike = settings.bikeKg || bt.kg; me.Crr = bt.crr;
    // a race with protocols: the rider's bib and category, and their category's laps
    const rules = groupRide && groupRide.race, mine = rules && rules.me;
    // a loop turned back at its start finishes a race on its way back, before that turn (lineBack); a free ride or a
    // workout laps it whole
    const laps = mine ? mine.laps : 1;
    // a ride together has no finish (the maintainer, 2026-12-05: "just ride as long as you like"): its riders lap it as
    // long as they like, as in a free ride, and end it from the pause menu; a race is over at its laps, and its riders
    // ride on, cooling down (me.cooling)
    world.endless = !!(groupRide && (groupRide.kind === 'ride' || groupRide.kind === 'plan'));
    // a finish of its own ends a race there, at its laps' last pass of it; a free ride rides on past its arch
    world.ownFinish = world.finishM != null && rideMode === 'race' && !world.endless;
    world.FIN = world.S0 + (laps - 1) * world.T.L + (rideMode === 'race' && !world.endless ? raceLap(route, startM, world.finishM) : world.T.L);
    // The route once, from its own start line to where a race on it finishes (onceLenM): a ride that covers it has a
    // time on its route, whatever it is -- a race, a free ride, a workout, a ride together (the maintainer,
    // 2026-12-13) --, and the best of its whole laps is that time (js/ride.js; the maintainer, 2026-12-14: three laps
    // begun at a sight 12 m past the line had no time at all, and a ride's later laps counted for nothing). One that
    // starts further on rides to the route's own line first (onceFromM metres): its laps are counted from there.
    // onceM: where its first whole lap ends.
    world.onceFromM = startM ? world.T.L - startM : 0;
    world.onceLenM = world.T.L - lineBack(world.T, world.S00);
    world.onceM = world.onceFromM + world.onceLenM;
    me.laps = laps; me.bib = mine ? mine.bib : ''; me.group = mine ? mine.group : ''; setBib(playerAvatar, me.bib);
    // a ride or race whose page went off in the middle of it: back where its rider last was (mpResume)
    world.coolSayAt = 0; // a race over and left before its reminder was said has none to say in this one
    if (groupRide && groupRide.resumeM != null && groupRide.resumeM > world.S0) { mpResume(groupRide.resumeM); Segs.resumed(); }
    stravaShow(null, null); intervalsShow(null, null);
    const planMode = rideMode === 'plan', freeMode = rideMode === 'free';
    spawnBots(planMode || freeMode || groupRide ? 0 : +settings.bots, settings.level, world.S0);
    Work.active = false;
    // a workout together's one workout for all, in the rider's own watts (its window asked an FTP for it), else theirs
    const forAll = groupRide && groupRide.workout, plan = planMode ? (forAll ? (forAll.needs_ftp ? null : { steps: forAll.steps, name: forAll.name, from: {}, src: 'group' }) : planToRide()) : null, first = plan && plan.steps[0];
    if (plan) Work.start(plan.steps, plan.name);
    Work.from = plan ? plan.from : {}; // the workout ridden, for the ride's save (Training, FR-712-032)
    Work.src = plan ? plan.src : null; // and where it is from, for its results
    if (plan && world.workBack) { Work.resume(world.workBack); world.workBack = null; } // back in a workout together (mpResume)
    // the own plan starts on its first step's gear; any other ride, a workout by power too, on a middle one
    if (first && first.f != null) { gearF = clamp(first.f, 1, bikeF().length); gearR = clamp(first.r, 1, bikeR().length); } else { gearF = bikeF().length; gearR = Math.ceil(bikeR().length / 2); }
    const told = shifterGear(); if (told) rideGear(told); // a shifter's gear is ridden from the start, whatever the plan's
    $('#planList').classList.toggle('hidden', !planMode); $('#target').classList.toggle('hidden', !planMode); planListIdx = -2;
    $('#resEvent').classList.add('hidden'); // an earlier race's event is not this ride's: only a race its event holds links it
    $('#pauseHint').textContent = freeMode ? t('pause.free') : planMode ? t('pause.plan') : t('pause.race');
    // once the countdown's "go" is gone (3.999 + 0.8 s): said while it showed, the words kept its lower place over a
    // kids' route's map card to their end
    if (freeMode) setTimeout(() => toast(t('toast.free'), 5), 5000);
    if (groupRide) {
      const ride = groupRide.kind === 'ride', plan = groupRide.kind === 'plan', itt = groupRide.race && groupRide.race.mode === 'itt';
      $('#pauseHint').textContent = plan ? t('pause.groupPlan') : world.endless ? t('pause.groupRideLoop') : ride ? t('pause.groupRide') : t('pause.group');
      setTimeout(() => toast(me.bib ? t('toast.race', { bib: me.bib }) : ride ? t('toast.groupRide') : plan ? t('toast.groupPlan') : itt ? t('toast.groupItt') : t('toast.group'), 4), 300);
      if (me.finishT != null) coolDownOn(); // back in a race over, its cool-down going on (mpResume)
    }
    if (!whole) setTimeout(() => toast(t('toast.bare'), 6), 300);
    raceT = 0; pausedT = 0; cdT = groupRide ? Math.max(.5, (groupRide.startAt - Date.now()) / 1000) : 3.999; phase = 'countdown'; paused = false;
    playMusic(); // the menu's music quiet from the countdown: the ride's world sounds instead (audio/sound.js)
    $('#menu').classList.add('hidden'); $('#hud').classList.remove('hidden'); $('#count').classList.remove('hidden'); Guest.draw();
    applyLook('clean'); setView(settings.view, true); Trainer.sent = Trainer.held = null; drawProfileBase(); updateModeUI(); showLoading(false);
    trainerSaid = null; // each ride says once why its trainer does not ride the route
    hudAcc = 1; // its HUD drawn on its first frame: the last ride's figures and plates stood till its first tick
    last = performance.now(); lastWall = Date.now(); // the next frame counts from here: the time the course took to build is not the countdown's
    try { navigator.wakeLock && navigator.wakeLock.request('screen').catch(() => {}); } catch (e) {}
  }, 30);
}
// how long "the race's finish" and its result are said, and then the reminder to cool down
const RACE_OVER_S = 6, COOL_SAID_S = 6;
// The race over at its line (the maintainer, 2026-12-05: its results came at once on a big card and went to Strava,
// the cool-down after it written nowhere): said large, the race's finish and the result, then a reminder to cool down,
// the ride going on, saved from the pause with its cool-down. A ride together has no finish: ended from the pause, it
// is saved then, its results shown at once.
function finishRace() {
  rememberEnd(); // where it ended, kept now: a page closed on its results never goes back to the menu
  // the member's own race over: back to their own ride, its result said there -- said over another's, under "You are
  // watching", it was read as theirs (js/watch.js; review)
  Watch.stop(false);
  const cool = !world.endless;
  world.result = raceResult();
  const { list, place } = world.result;
  // the group's results asked 2.5 s on, unless they are being asked already: saved at once, or another's finish come
  if (groupRide) { const gid = groupRide.gid; setTimeout(() => { if (!MP.resultsFor) mpPollResults(gid, Date.now() + MP_RESULTS_MS); }, 2500); }
  if (!cool) { saveRace(1500); return; }
  coolDownOn();
  // a lap's or a segment's result said in this step -- a race begun at the line ends its last lap at its finish --
  // keeps its line, the race's words under it (review)
  const over = world.result.over = t('race.over', { t: fmtTime(me.finishT), place: bots.length && placesKnown(list) ? t('res.place', { p: place, n: list.length }) : '' });
  const el = $('#toast'), along = Segs.saidAt === raceT && el.classList.contains('show');
  toast(along ? el.textContent + '\n' + over : over, RACE_OVER_S);
  sightSaidTo = Math.max(sightSaidTo, clockT + RACE_OVER_S + COOL_SAID_S); // the sights wait for these two
  world.coolSayAt = clockT + RACE_OVER_S; // then the reminder, on the ride's clock (updateHUD)
}
// the race over at its line and its rider cooling down: what the screen and the pause say
function coolDownOn() { me.cooling = true; $('#pauseHint').textContent = t('pause.cool'); notLeaving(); }
// The race's result as it stands at its line (me.finishT): the ride to keep, the list and the rider's place in it and the
// figures shown
function raceResult() {
  const t = me.finishT, st = me.stats, distKm = (world.endless ? st.dist : world.FIN - world.S0) / 1000;
  const list = raceList(), place = placeOf(list);
  const avgP = Math.round(st.sumP / Math.max(1, st.t));
  const ride = { id: Date.now().toString(36), date: Date.now(), route: world.route.id, time: Math.round(t * 10) / 10, dist: Math.round(distKm * 100) / 100, avgSpeed: Math.round(distKm / (t / 3600) * 10) / 10, avgPower: avgP, real: st.real, demo: st.demoT > st.t * .5, maxSpeed: Math.round(st.maxV * 36) / 10, gain: Math.round(st.gain), avgCad: st.nCad ? Math.round(st.sumCad / st.nCad) : null, avgHR: st.nHR ? Math.round(st.sumHR / st.nHR) : null, place: rideTogether() ? 1 : place, of: rideTogether() ? 1 : list.length, char: settings.char, whole: !world.endless && !(me.laps > 1), group: !!groupRide, held: groupRide ? heldOf(groupRide.kind, groupRide.race && groupRide.race.mode) : undefined, wind: rideWind, startM: world.S0 - world.S00, finishM: world.ownFinish ? world.finishM : null, routeTime: routeTimeOf(t), routeLaps: routeLapsOf() };
  // the race's figures as they stood at its line, whatever is ridden after it; one with a name is the whole ride's as the
  // race is saved (saveRace)
  const sx = [[fmtTime(t), tr('res.time')], [fmt1(distKm / (t / 3600)), tr('res.avgKmh')], [avgP + ' ' + tr('u.w'), st.real ? tr('res.avgPower') : tr('res.avgPowerEst')], [st.nCad ? Math.round(st.sumCad / st.nCad) : '—', tr('res.avgCad')], [fmt1(st.maxV * 3.6), tr('res.maxKmh'), 'speed'], [Math.round(st.gain) + ' ' + tr('u.m'), tr('rec.gain')]];
  if (st.nHR) sx.push([Math.round(st.sumHR / st.nHR) + ' / ' + st.maxHR, tr('res.hr'), 'pulse']);
  fairyFigures(world, sx); // a kids' map's stars taken on the ride
  return { ride, list, place, sx };
}
// The race's ride as it is kept, its rider cooling down till now: its time, distance, climb, averages and place the
// race's, as at its line; its tops and its power peaks the whole ride's, and what was ridden on after the line beside
// them -- a cool-down counts everywhere but in the race's result (the maintainer, 2026-12-31)
function raceRide() {
  const st = me.stats, ride = world.result.ride, track = ride.demo ? [] : trackToSave(); // a demo ride's is not kept
  return Object.assign(ride, { maxSpeed: Math.round(st.maxV * 36) / 10, maxHR: st.maxHR || null, cool: coolDownOf(track, ride.dist * 1000) });
}
// The ride as it stands, whatever its kind (`more`: what is the kind's own): what ending it by hand keeps, and what a
// guest's pause copies (js/guest.js)
function rideNow(more) {
  const st = me.stats, t = raceT, km = st.dist / 1000;
  return { id: Date.now().toString(36), date: Date.now(), route: world.route.id, time: Math.round(t * 10) / 10, dist: Math.round(km * 100) / 100, avgSpeed: Math.round(km / Math.max(t / 3600, 1e-6) * 10) / 10, avgPower: Math.round(st.sumP / Math.max(1, st.t)), real: st.real, demo: st.demoT > st.t * .5, maxSpeed: Math.round(st.maxV * 36) / 10, gain: Math.round(st.gain), avgCad: st.nCad ? Math.round(st.sumCad / st.nCad) : null, avgHR: st.nHR ? Math.round(st.sumHR / st.nHR) : null, place: 1, of: 1, char: settings.char, wind: rideWind, startM: world.S0 - world.S00, routeTime: routeTimeOf(t), routeLaps: routeLapsOf(), ...more };
}
// A race left before its line (the maintainer, 2026-12-07): kept as it was ridden -- its km and time -- finishing where
// it was left (finishM), so it sets no time on its route, with no place; a group race's out of the group's places, its
// rider out of the race (mpLeave). Sent to Strava and intervals.icu as any ride the member saves.
function raceLeft() {
  const T = world.T, past = me.s - world.S00;
  // on the loop, past its line too: a lap or two on (rememberEnd)
  return rideNow({ kind: 'race', finishM: Math.round(((past % T.L) + T.L) % T.L), whole: false, maxHR: me.stats.maxHR || null });
}
function saveUnfinished() {
  const st = me.stats, t = raceT, km = st.dist / 1000;
  phase = 'done'; rememberEnd(); // where it ended, kept now: a page closed on its results never goes back to the menu
  const ride = raceLeft(), avgP = ride.avgPower;
  const rec = Records.add(ride, me.powerLog || []);
  $('#resTitle').textContent = tr('res.unfinished');
  $('#resSub').textContent = Guest.holds() ? tr('res.unfinishedGuest', { route: world.route.name }) : tr('res.unfinishedSub', { route: world.route.name });
  $('#resRec').innerHTML = rec.news.length ? '<b>' + tr('res.newRecords') + '</b><ul>' + rec.news.map(n => '<li>' + n + '</li>').join('') + '</ul>' : '';
  $('#resRec').classList.toggle('hidden', !rec.news.length);
  const sx = [[fmtTime(t), tr('res.time')], [fmt1(km) + ' ' + tr('u.km'), tr('res.dist')], [fmt1(ride.avgSpeed), tr('res.avgKmh')], [avgP + ' ' + tr('u.w'), st.real ? tr('res.avgPower') : tr('res.avgPowerEst')], [ride.avgCad || '\u2014', tr('res.avgCad')], [ride.gain + ' ' + tr('u.m'), tr('rec.gain')]];
  if (st.nHR) sx.push([Math.round(st.sumHR / st.nHR) + ' / ' + st.maxHR, tr('res.hr')]);
  fairyFigures(world, sx); // a kids' map's stars taken on the ride
  $('#resStats').innerHTML = sx.map(s => '<div class="stat"><div class="v">' + s[0] + '</div><div class="u">' + s[1] + '</div></div>').join('');
  $('#resList').innerHTML = '';
  $('#resM').classList.remove('hidden');
}
// A race together knows its places once the site has told who is home -- the winner may have saved their ride and left
// the road -- and nobody gone silent may be home before the rider (review). A time trial does once its last rider has set off and is home too -- they may be the faster --, which
// the page sees only while the others are shown, as ghosts, and the site answers. Till then the best time of those home
// leads so far (the maintainer, 2026-12-24): said in the results' title and in the words at the line
const placesKnown = list => !groupRide || !!world.result.told && !list.some(x => x.maybe) && (!boardItt()
  || mpGhosts() && !mpNoSite() && Date.now() > groupRide.race.lastAt && !list.some(x => x.human && x.est));
// who is home comes first (byPlace), as the site has told of them
const leadsSoFar = list => boardItt() && !!world.result.told && !placesKnown(list) && placeOf(list) === 1;
// the place, or the lead so far, beside the words at the line, as the site tells who is home
function sayPlace(list) {
  const el = $('#toast'), place = list.length > 1 && placesKnown(list) ? t('res.place', { p: placeOf(list), n: list.length }) : '';
  if (el.classList.contains('show') && el.textContent.endsWith(world.result.over)) el.textContent += leadsSoFar(list) ? '\n' + t('res.lead') : place;
}
// The results' title, the rider's place and the list under them, all from one list each time it is drawn: the place taken
// at the line told the first home of a time trial they had won, over a list that put them second (audit, 2026-12-24). A
// ride together has no winner: its riders finish, with no place
function drawResults(list) {
  const place = placeOf(list), field = list.length > 1 && !rideTogether(), open = field && list.some(x => x.human && x.est), best = world.result.best;
  const won = field && place === 1 && placesKnown(list);
  $('#resTitle').textContent = won ? (groupRide ? tr('res.winGroup') : tr('res.win')) : leadsSoFar(list) ? tr('res.lead') : tr('res.finish');
  $('#resSub').textContent = world.route.name + (field && (boardItt() ? world.result.told && !open : placesKnown(list)) ? tr('res.place', { p: place, n: list.length }) : '') + (best ? tr('res.best', { t: fmtTime(best) }) : '.') + (open ? tr('res.pending') : '');
  renderRaceList(list);
}
// The race's result kept -- in the member's records, on the site and, as the member chose, at Strava and intervals.icu,
// with the track ridden till now, a cool-down's too -- and its results shown, at once or `wait` ms later
function saveRace(wait = 0) {
  // its list as at its line -- the others may have saved and left since --, who is still on the way as now; its
  // figures too, but for its tops and a kids' map's stars: the whole ride's, as it is kept, as its records under them
  // and the ride's own screen say
  const ride = raceRide(), t = ride.time, whole = { speed: fmt1(ride.maxSpeed), pulse: ride.avgHR + ' / ' + ride.maxHR, stars: world.fair && world.fair.starsGot };
  const sx = [...world.result.sx.map(([v, name, own]) => [own ? whole[own] : v, name]), ...(coolKm(ride) ? [[coolKm(ride), tr('role.cooldown')]] : [])];
  me.cooling = false; phase = 'done'; world.coolSayAt = 0; $('#coolBanner').classList.add('hidden'); // saved from the pause too
  // its time on its route as it stands now: a lap of its cool-down counts as any lap ridden (the maintainer, 2026-12-14)
  ride.routeTime = routeTimeOf(t); ride.routeLaps = routeLapsOf();
  if ($('#toast').textContent === tr('race.coolDown')) { toastT = 0; $('#toast').classList.remove('show'); } // reminded of nothing now
  const rec = Records.add(ride, me.powerLog || []), pb = rec.prev && rec.prev.time;
  world.result.best = pb && t >= pb ? pb : null;
  $('#resRec').innerHTML = rec.news.length ? '<b>' + tr('res.newRecords') + '</b><ul>' + rec.news.map(n => '<li>' + n + '</li>').join('') + '</ul>' : '';
  $('#resRec').classList.toggle('hidden', !rec.news.length);
  $('#resStats').innerHTML = sx.map(s => '<div class="stat"><div class="v">' + s[0] + '</div><div class="u">' + s[1] + '</div></div>').join('');
  drawResults(groupRide ? world.result.list : raceList()); // a group's as last asked: the riders who saved and left are in it
  if (groupRide && !MP.resultsFor) mpPollResults(groupRide.gid, Date.now() + MP_RESULTS_MS); // with those who saved and left
  // a race its event holds: where its results and the rest of it are
  const ev = groupRide && groupRide.race && groupRide.race.event, evBox = $('#resEvent');
  evBox.textContent = ''; evBox.classList.toggle('hidden', !ev);
  if (ev) {
    const [before, after] = tr('res.event', { link: '\u0000' }).split('\u0000'), a = document.createElement('a');
    a.href = langPath(ev.url); a.target = '_top'; a.textContent = tr('res.eventLink');
    evBox.append(before, a, after || '');
  }
  if (wait) setTimeout(() => $('#resM').classList.remove('hidden'), wait); else $('#resM').classList.remove('hidden');
}
