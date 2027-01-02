'use strict';
/* ---------------- Совместная езда: лобби, групповые гонки и соперники онлайн ---------------- */
const MP = { status: 'connecting', online: [], groups: [], riders: [], offset: 0, busy: false, timer: null, started: new Set(), refused: new Set(), leaving: new Set(), failed: null, acting: false, askAgain: false, lastInp: null, resultsFor: null, linkShown: false, linkChecked: false, crossings: [], clock: [], serverNow: null };
// a group race named by the link the page was opened with (?group=)
const LINKED = (g => /^[0-9]{1,12}$/.test(g || '') ? +g : null)(new URLSearchParams(location.search).get('group'));
// An event tied to a virtual ride, repeated here with a ride of its own (issue #613): the site's page passes on, for a
// member who may repeat it, the event, its title, its ride -- the one its page opens, or the race it holds -- and the
// copy's start (trainer/views.py, calendar_app.repeat.ride_of)
const REPEAT = (q => /^[0-9]{1,12}$/.test(q.get('repeat') || '') ? { event: +q.get('repeat'), title: q.get('repeat_title') || '', ride: /^[0-9]{1,12}$/.test(q.get('ride') || '') ? +q.get('ride') : null, start: q.get('start') || '' } : null)(new URLSearchParams(location.search));
// a gather form the desktop app handed over: { route, kind, start_at, ... } as it sends a ride (mpRace), else null. Any
// link may carry one: only its known fields come in, each of its own type -- what is not one is the field's default
const GATHER = (q => {
  let g; try { g = JSON.parse(q.get('gather') || 'null'); } catch (e) { return null; }
  if (!g || typeof g !== 'object' || typeof g.route !== 'string' || typeof g.start_at !== 'string') return null;
  const num = (v, d) => (typeof v === 'number' && isFinite(v) ? v : d), id = v => (Number.isInteger(v) && v > 0 ? v : null);
  // a workout together's one workout for all, as mpRace sends it, in a group's shape for mpFillFrom (review, cycle 3)
  const forAll = g.kind === 'plan' && (id(g.workout_id) || id(g.ready_id)) ? { workout_id: id(g.workout_id), ready_id: id(g.ready_id) } : null;
  return {
    route: g.route, start_at: g.start_at, kind: g.kind === 'ride' || g.kind === 'plan' ? g.kind : 'race', mode: g.mode === 'itt' ? 'itt' : 'group',
    start_m: Math.max(0, num(g.start_m, 0)), finish_m: g.finish_m == null ? null : Math.max(0, num(g.finish_m, 0)),
    controls: Array.isArray(g.controls) ? g.controls.filter(m => typeof m === 'number' && isFinite(m)) : [],
    wind_ms: num(g.wind_ms, 0), wind_from_deg: num(g.wind_from_deg, 0), group_gap_s: num(g.group_gap_s, 0),
    itt_interval_s: num(g.itt_interval_s, 30), draft_between_groups: g.draft_between_groups !== false, show_ghosts: g.show_ghosts === true,
    workout: forAll,
  };
})(new URLSearchParams(location.search));
// the address of a group race: the site's page that frames the trainer, which also hands a newcomer
// the cookie the page needs to join -- never the trainer page (virtual-ride.html) on its own
// the figures the riders table shows of this rider to the others (specs/714-board-fields): the power over the
// rider's own weight -- the weight itself never leaves the page --, to a tenth, as the table shows it, and over the weight
// to an even kilogram: second after second, the power beside an exact W/kg gave the weight back to a tenth of a
// kilogram (review); now whoever watches learns it to a kilogram or so, however long. The pulse while a strap reads one
const mpWkg = inp => (settings.mass ? Math.round(clamp((inp.P || 0) / (Math.round(settings.mass / 2) * 2 || 2), 0, 40) * 10) / 10 : null);
// the drag area the others draw this rider's wake by: of the weight to an even kilogram too, as the W/kg sent is, so the
// two tell no more of the weight together than the W/kg alone (review of #714); the rider's own ride keeps the exact one
const mpCda = () => Math.round(clamp(riderAero(settings.height, Math.round((settings.mass || 75) / 2) * 2).CdA * bikeType().aero, .1, 1.2) * 100) / 100;
const mpHr = () => { const hr = Sensors.hr(); return hr ? Math.round(clamp(hr, 20, 250)) : null; };
function groupLink(id) {
  const page = Records.me && Records.me.page_url;
  let base = page ? siteAddress() + langPath(page) + '?' : location.origin + location.pathname + '?lang=' + LANG + '&';
  try { if (!page && window.top !== window) base = window.top.location.origin + window.top.location.pathname + '?'; } catch (e) {}
  return base + 'group=' + id;
}
function mpNote(text) { const el = $('#mpNote'); el.textContent = text; el.classList.toggle('hidden', !text); }
async function mpShare(g) {
  const url = groupLink(g.id);
  try {
    const kind = g.kind || 'race', route = routeTitle(g);
    const title = kind === 'ride' ? t('mp.shareTitleRide', { route }) : kind === 'plan' ? t('mp.shareTitlePlan', { route }) : t('mp.shareTitle', { route });
    // the site's one rule for a share button (issue #613): a touch screen's share sheet, else the link copied
    if (navigator.share && matchMedia('(pointer: coarse)').matches) { await navigator.share({ title, url }); return; }
    await navigator.clipboard.writeText(url); mpNote(t('mp.copied', { url }));
  } catch (e) { if (e.name !== 'AbortError') mpNote(t('mp.copyFailed', { url })); }
}
// A link names a ride, a race or a workout together: a page set to a workout turns once to the mode that rides a ride
// or a race, and any other page to a workout for a workout together, each rider's own (specs/723-group-workouts)
function mpFollowLink() {
  const g = LINKED && !MP.linkFollowed && MP.groups.find(x => x.id === LINKED);
  if (!g) return;
  MP.linkFollowed = true; // once, the first time it is listed: a mode picked after it is the member's
  const kind = g.kind || 'race', plan = kind === 'plan';
  if (plan === (settings.mode === 'plan')) return;
  settings.mode = plan ? 'plan' : kind === 'ride' ? 'free' : 'race'; saveSettings(); renderPlanEditor();
}
// a linked race that is not open any more says why, once
async function mpCheckLink() {
  if (!LINKED || MP.linkChecked || MP.groups.some(g => g.id === LINKED)) return;
  MP.linkChecked = true;
  // a cancelled one is nobody's (specs/716-invite-only-virtual-rides): it answers 404, "missing"
  try { await Site.get('/groups/' + LINKED + SPEAKS); mpNote(t('mp.linkOver')); }
  catch (e) { if (e.status === 404) mpNote(t('mp.linkMissing')); }
}
// the line over block 3's gathering naming the event repeated, there from the page's first moment
function mpRepeatSay(text) { const el = $('#mpRepeat'); el.textContent = text; el.classList.remove('hidden'); }
if (REPEAT) mpRepeatSay(t('mp.repeating', { title: REPEAT.title }));
// Once the lobby is on: the event's ride or race, read as a link's is, and the setup filled from it once the
// account's settings are in (Records.settled) -- arriving after it, they would take the place of what was filled. A
// ride the site no longer has fills nothing; a read that failed otherwise is made again with the lobby's next answer.
async function mpRepeatRide() {
  if (!REPEAT || REPEAT.busy || REPEAT.done) return;
  REPEAT.busy = true;
  let g;
  try { g = REPEAT.ride == null ? null : await Site.get('/groups/' + REPEAT.ride + SPEAKS); }
  catch (e) { g = e.status === 404 ? null : undefined; } // undefined: not read this time
  try { await Records.settled; } catch (e) {} // the settings as they are, the account's not come
  REPEAT.busy = false;
  if (g === undefined || phase !== 'menu') return;
  REPEAT.done = true; mpRepeatFill(g);
}
// The setup as a ride was -- an event's, repeated, or a gather form the desktop app handed over --, each control set
// as the member sets it by hand, so that no redraw undoes it: its route, a ride or a race -- a race's mode, gap,
// interval, drafting and ghosts --, its wind, start, finish and checkpoints; at a date and time, `day` and `time`
// ('YYYY-MM-DD', 'HH:MM') if given, and the calendar box ticked. The Discord box stays as the member left it. A ride
// on a route the maps no longer have leaves the form as it was: false.
function mpFillFrom(g, day, time) {
  const r = g && ROUTES.find(x => x.id === g.route);
  if (!r) return false;
  const race = (g.kind || 'race') === 'race', own = (kept, v) => Object.assign({}, kept, { [r.id]: v }), km = m => Math.round(m / 100) / 10;
  // where it starts and finishes: the route's line, one of its points, else a kilometre
  const from = g.start_m ? pointNear(r, g.start_m) : null, to = g.finish_m != null ? pointNear(r, g.finish_m) : null;
  settings.start = { from: !g.start_m ? START_FROM.BEGIN : from ? START_FROM.POINT : START_FROM.KM };
  if (from) settings.startPoint = own(settings.startPoint, from.key); else if (g.start_m) settings.startKm = own(settings.startKm, km(g.start_m));
  settings.finish = { at: g.finish_m == null ? FINISH_AT.END : to ? FINISH_AT.POINT : FINISH_AT.KM };
  if (to) settings.finishPoint = own(settings.finishPoint, to.key); else if (g.finish_m != null) settings.finishKm = own(settings.finishKm, km(g.finish_m));
  if (race) settings.controls = own(settings.controls, (g.controls || []).slice()); // a ride together times nobody
  // its wind, in the setup's whole metres a second and eight directions
  const w = groupWind(g);
  settings.wind = w ? { on: true, from: WIND_STEP_DEG * (Math.round(w.from / WIND_STEP_DEG) % (360 / WIND_STEP_DEG)), ms: Math.round(clamp(w.ms, 1, +$('#windMs').max)) } : Object.assign({}, settings.wind, { on: false });
  // gathered in the mode of its kind: a race's race, a workout together's workout, a ride's free ride
  settings.mode = race ? 'race' : g.kind === 'plan' ? 'plan' : 'free'; settings.mpEvent = true; $('#mpEvent').checked = true;
  // a workout together's one workout for all, set for all again in block 3 and picked again in block 2 -- the creator's
  // own for its creator alone, a ready one for anyone; a workout no longer theirs leaves block 3 asking for one
  if (g.kind === 'plan') {
    const w = g.workout; settings.mpPlanFor = w ? 'all' : 'own'; $('#mpPlanFor').value = settings.mpPlanFor;
    if (w && (w.workout_id || w.ready_id)) settings.planPick = w.workout_id ? { src: 'site', id: w.workout_id } : { src: 'ready', id: w.ready_id };
  }
  if (race) {
    $('#mpRaceMode').value = g.mode === 'itt' ? 'itt' : 'group'; $('#mpRaceGap').value = g.group_gap_s || 0; $('#mpRaceInterval').value = g.itt_interval_s || 30;
    $('#mpRaceDraft').checked = g.draft_between_groups !== false; $('#mpRaceGhosts').checked = !!g.show_ghosts;
  }
  $('#mpDelay').value = 'at';
  if (day) { $('#mpDate').value = day; $('#mpTime').value = time; }
  pickRoute(r.id); renderWind(); renderPlanEditor(); renderMP(); // the settings kept, and every block drawn from them
  return true;
}
const ymd = at => at.getFullYear() + '-' + String(at.getMonth() + 1).padStart(2, '0') + '-' + String(at.getDate()).padStart(2, '0');
const hm = at => String(at.getHours()).padStart(2, '0') + ':' + String(at.getMinutes()).padStart(2, '0');
// An event's ride repeated: the copy's start on the member's clock; on a bare day, at the ride's own time of day. A
// ride gone fills nothing, and the page says so.
function mpRepeatFill(g) {
  const bare = /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(REPEAT.start), at = new Date(bare ? g && g.start_at : REPEAT.start);
  const known = REPEAT.start && !isNaN(at);
  if (!mpFillFrom(g, known ? (bare ? REPEAT.start : ymd(at)) : null, known ? hm(at) : null)) {
    mpRepeatSay(t('mp.repeatGone', { title: REPEAT.title })); $('#mpRepeat').scrollIntoView({ block: 'center' }); return;
  }
  // a race goes to the calendar from an organizer alone (renderWhen): anyone else is told how to repeat its event
  const race = (g.kind || 'race') === 'race';
  mpRepeatSay(race && !mpOrganizes() ? t('mp.repeatRace', { title: REPEAT.title }) : t('mp.repeating', { title: REPEAT.title }));
  $('#mpRepeat').scrollIntoView({ block: 'center' });
}
// A gather form the desktop app handed over (issue #618, FR-DSK-006): what the member typed there, set up here to gather
// with the site's session, the event's form after it -- nothing typed twice. Filled once the account's settings are
// in, as a repeat is.
async function mpGatherFill() {
  if (!GATHER || GATHER.busy || GATHER.done) return;
  GATHER.busy = true;
  try { await Records.settled; } catch (e) {}
  GATHER.busy = false;
  if (phase !== 'menu' || GATHER.done) return;
  GATHER.done = true;
  const at = new Date(GATHER.start_at);
  mpRepeatSay(!isNaN(at) && mpFillFrom(GATHER, ymd(at), hm(at)) ? t('mp.gathered') : t('mp.gatherGone'));
  $('#mpRepeat').scrollIntoView({ block: 'center' });
}
let groupRide = null;   // { gid, startAt, wind, race } во время групповой гонки; wind, { ms, from }, is its host's
// a ride together names no winner: its riders finish, nobody is placed
const rideTogether = () => !!groupRide && groupRide.kind === 'ride';
// when the last of a time trial's riders sets off, by the page's clock: one each interval
const lastOff = g => mpStartLocal(g) + ((g.members || []).length - 1) * (g.itt_interval_s || 0) * 1000;
// A race with protocols (specs/495-virtual-race) or a time trial: its event, mode and drafting rule, and what the member
// rides in it -- bib, group, laps and own start
const groupRules = g => g.event || g.mode === 'itt' ? { event: g.event || null, mode: g.mode, draftBetween: g.draft_between_groups !== false, me: g.me || null, ghosts: !!g.show_ghosts, lastAt: lastOff(g) } : null;
// whom a race's rules keep apart, as on a route of their own -- not drawn, not drafting: a time trial's others unless
// shown as ghosts, another category riding apart
function mpApart(r) {
  const rules = groupRide && groupRide.race; if (!rules) return false;
  if (rules.mode === 'itt') return !rules.ghosts;
  return !rules.draftBetween && !!rules.me && (r.group || '') !== (rules.me.group || '');
}
// a time trial's others as ghosts: see-through, never drafting (js/ride.js leaves a time trial's wakes out)
const mpGhosts = () => !!(groupRide && groupRide.race && groupRide.race.mode === 'itt' && groupRide.race.ghosts);
const GHOST_OPACITY = .35;
function ghostModel(m) {
  m.g.traverse(o => { if (o.isMesh) { o.material = o.material.clone(); o.material.transparent = true; o.material.opacity = GHOST_OPACITY; o.material.depthWrite = false; } });
}
// A member whose page went off on the road -- a power cut, a crash -- stands there grey on the others' pages, leaving no
// wake, until they come back (the maintainer, 2026-12-03: as if they had fallen there); their own colours then again
const AWAY_GREY = new THREE.MeshLambertMaterial({ color: 0x9aa0a6 });
function awayModel(m, on) {
  if (!m) return;
  m.g.traverse(o => {
    if (!o.isMesh) return;
    if (on) { if (!o.userData.own) o.userData.own = o.material; o.material = Array.isArray(o.material) ? o.material.map(() => AWAY_GREY) : AWAY_GREY; }
    else if (o.userData.own) { o.material = o.userData.own; delete o.userData.own; }
  });
}
// A ride or race together kept in this browser every KEEP_RIDE_MS while it is ridden: a page that goes off comes back to
// it -- its track, power, heart rate and stats carry on, so it goes to Strava as one ride with a pause; a race over at its
// line, its result there with them, its rider cooling down. The heart's RR intervals go first when the browser's storage
// is full; then the ride is not kept, and another device starts it anew.
const KEEP_RIDE_MS = 10000, RESUME_KEY = STORE_PREFIX + 'resume';
let keptRideAt = 0;
function mpKeepRide() {
  if (!groupRide || phase !== 'race' || !me || Date.now() - keptRideAt < KEEP_RIDE_MS) return;
  keptRideAt = Date.now();
  const slot = { gid: groupRide.gid, uid: Records.me && Records.me.user_id, s: me.s, lap: me.lap, stats: me.stats, track: me.track, powerLog: me.powerLog, rr: me.rr, finishT: me.finishT, result: me.finishT != null ? world.result : null, stars: world.fair && world.fair.stars ? world.fair.starsGot : null,
    // a workout together's own workout: on from its step and second, not over from its first (review, cycle 1)
    work: rideMode === 'plan' ? { t: Work.t, idx: Work.idx, st: Work.st, sd: Work.sd, cue: Work.cue, ss: Work.ss, active: Work.active,
      n: Work.steps.length, name: Work.name } : null };
  try { localStorage.setItem(RESUME_KEY, JSON.stringify(slot)); }
  catch (e) { try { localStorage.setItem(RESUME_KEY, JSON.stringify(Object.assign(slot, { rr: [] }))); } catch (e2) { mpForgetRide(); } }
}
function mpForgetRide() { try { localStorage.removeItem(RESUME_KEY); } catch (e) {} }
// A group race left by hand past one's own start (the maintainer, 2026-12-07): the site keeps the rider out of it --
// did not finish, no way back -- and nothing of it is kept here to come back to
function mpLeave(gid) {
  mpForgetRide();
  // its card says so at once, the lobby's lists until the site answers too (mpPoll), and takes no press back into it
  const g = MP.groups.find(x => x.id === gid);
  if (g) g.left = true;
  MP.leaving.add(gid);
  // kept alive: a page closed at once still tells the site; one that failed leaves the card as the site has it -- its
  // Leave asks and leaves --, the lobby saying why
  Site.req('POST', '/groups/' + gid + '/leave', {}, true)
    .then(() => { MP.leaving.delete(gid); mpSchedule(50); })
    .catch(e => { MP.leaving.delete(gid); if (g) g.left = false; mpFailed(e); });
}
// back where the page went off: the last place the site knew of the rider, the race's clock having run on as for a rider
// who fell there (startRace: a ride entered after its start runs from it); what this browser kept of the ride carries
// on, the stretch since it was kept counted in its distance
function mpResume(s) {
  let kept = null;
  try { kept = JSON.parse(localStorage.getItem(RESUME_KEY)); } catch (e) {}
  const uid = Records.me && Records.me.user_id;
  const ours = !!(kept && kept.gid === groupRide.gid && kept.uid === uid && kept.s <= s + 5 && kept.stats);
  if (ours) {
    Object.assign(me, { stats: kept.stats, track: kept.track || [], powerLog: kept.powerLog || [], rr: kept.rr || [] });
    me.stats.dist += Math.max(0, s - kept.s);
    // a kids' route's stars carry on with them: they started from none again (review, 2026-12-06)
    if (kept.stars != null && world.fair) world.fair.starsGot = kept.stars;
  } else { me.stats.dist = s - world.S0; me.stats.noRoute = true; } // begun elsewhere: no time on its route from here (js/ride.js)
  // over at its line before the page went off (the maintainer, 2026-12-05: the rider cools down before saving it): its
  // result there, this browser's, else built from the time at the line the site kept -- another device knows no more of
  // the race -- and the cool-down goes on; finished anew, the race took the time the page came back at
  // a workout together's place in its workout, this browser's, taken once the workout has started (startRace)
  world.workBack = ours && kept.work ? kept.work : null;
  const finishT = ours && kept.finishT != null ? kept.finishT : groupRide.resumeFinishedS;
  if (finishT != null) { me.finishT = finishT; world.result = ours && kept.result ? kept.result : raceResult(); }
  me.s = s;
  const T = world.T;
  sightsFrom(T, s);
  // its laps counted as the ride counts them, so none of those behind is said again
  me.lap = rideMode !== 'race' || world.endless ? lapHere()
    : world.FIN - world.S0 > T.L * 1.5 ? Math.floor((s - world.S0 + (world.finBack || 0)) / T.L) : 0;
  setTimeout(() => toast(t('toast.resumed', { km: fmt1((s - world.S0) / 1000) }), 5), 600);
}
// what block 3 gathers: the mode's -- a free ride's ride together, a race, a workout's workout together, everyone on
// their own workout (specs/723-group-workouts)
const mpKind = () => settings.mode === 'race' ? 'race' : settings.mode === 'free' ? 'ride' : settings.mode === 'plan' ? 'plan' : null;
// A workout together's one workout for all (specs/723-group-workouts): the workout picked in block 2 -- the member's
// own from Training, or a ready one -- what the gather sends and block 3 says of it; intervals.icu's, whose steps come
// in its creator's watts, and none picked are none for all
function mpPlanForAll() {
  const p = picked();
  if (!p) return { why: 'none' };
  if (p.src === 'icu') return { why: 'icu' };
  const w = ((p.src === 'site' ? Train.list : Train.ready) || []).find(x => x.id === p.id);
  if (!w) return { why: 'none' };
  const lang = LANG.slice(0, 2), name = typeof w.name === 'string' ? w.name : (w.name[lang] || w.name.en);
  return { name, inWatts: !!w.in_watts, sent: p.src === 'site' ? { workout_id: w.id } : { ready_id: w.id } };
}
const mpPlanForOn = () => mpKind() === 'plan' && $('#mpPlanFor').value === 'all';
// what block 3 says of a workout together's workout: each rider's own, or the one for all -- one in watts and none to
// set said on the warning colour, where the creator gathers it (the maintainer, 2026-12-23)
function mpRenderPlanFor() {
  const hint = $('#mpPlanForHint'), all = $('#mpPlanFor').value === 'all', w = all ? mpPlanForAll() : {};
  hint.textContent = !all ? t('mp.planForOwnHint') : w.why === 'icu' ? t('mp.planForIcu') : w.why ? t('mp.planForNone')
    : w.inWatts ? t('mp.planForWatts', { name: w.name }) : t('mp.planForShares', { name: w.name });
  hint.classList.toggle('alert', all && (!!w.why || !!w.inWatts));
}
// the protocol this page speaks, named to the calls that list rides and races: a workout together is given only to a
// page or app that knows one (trainer/protocol.py)
const SPEAKS = '?protocol=' + PROTOCOL.current;
// who may make a race an event with its registration: an organizer, as the event form lets them register riders
const mpOrganizes = () => !!(Records.me && Records.me.organizes);
// a crossing the ride reports (js/ride.js), `ago` seconds ago: queued with its race for the site, at the moment it
// happened on the site's clock, as a chronometer would take it -- a rider who started late carries the time they lost
function mpCrossing(point, last, ago) { MP.crossings.push({ gid: groupRide.gid, point, last, at_ms: Math.round(Date.now() + MP.offset - ago * 1000) }); }
const groupWind = g => g.wind_ms > 0 ? { ms: g.wind_ms, from: g.wind_from_deg || 0 } : null;
const WIND_STEP_DEG = 45; // the setup's directions, the card's wind row's too: eight, 45 degrees apart
const MP_COLORS = [0x2f6db5, 0x3f8f5a, 0x7a4fb0, 0x1f9aa3, 0xb53f7a, 0xe5a23a, 0x5a6470, 0xd36b2c, 0x2c3e8f, 0x8fa33a];
const mpColor = id => MP_COLORS[Math.abs(+id || 0) % MP_COLORS.length];
const mpStartLocal = g => Date.parse(g.start_at) - MP.offset;   // время старта по своим часам
function mpInit() {
  if (!Records.synced) { MP.status = Records.me ? 'guest' : 'off'; renderMP(); return; }
  // the desktop app rides together only with a site whose protocol overlaps its own (FR-DSK-014): else it says which
  // side has to be updated
  const behind = protocolBehind(Records.me && Records.me.protocol);
  if (behind) { MP.status = behind; renderMP(); return; }
  MP.status = 'on'; MP.since = Date.now(); mpPoll(); // the banner's 10 s from each start of asking (review, cycle 1)
}
// which side is behind when the page's protocol (js/protocol.js) and its site's do not overlap: 'updateApp',
// 'siteBehind', or null -- never on the web, whose page and site are one deploy
function protocolBehind(site) {
  if (!window.desktop || !site || site.current == null) return null;
  if (PROTOCOL.current < site.oldest) return 'updateApp';
  if (site.current < PROTOCOL.oldest) return 'siteBehind';
  return null;
}
// Block 3 by the mode: the button for the mode's kind, its hints, and a race's settings -- a gap between categories in
// a group race, an interval in a time trial
function renderRaceOpts() {
  const kind = mpKind(), ride = kind === 'ride', plan = kind === 'plan', itt = $('#mpRaceMode').value === 'itt';
  // a desktop app newer than its site: a workout together comes with the site's next update, the block saying so
  // (FR-DSK-026); the site would refuse it
  const later = plan && siteBehind('workout_together');
  $('#mpGather').classList.toggle('hidden', kind === null || later); $('#mpHint').classList.toggle('hidden', kind === null);
  $('#mpCreate').textContent = ride ? t('mp.createRide') : plan ? t('mp.createPlan') : t('mp.create');
  $('#mpPlanOpts').classList.toggle('hidden', !plan || later);
  if (plan && !later) mpRenderPlanFor();
  $('#mpHint').textContent = ride ? t('mp.hintRide') : later ? t('mp.planLater') : plan ? t('mp.hintPlan') : t('mp.hint');
  $('#mpEventHint').textContent = siteBehind('gather') ? t('mp.eventLater') : ride ? t('mp.eventHintRide') : plan ? t('mp.eventHintPlan') : t('mp.eventHint');
  renderDiscordBox();
  $('#mpRaceOpts').classList.toggle('hidden', kind !== 'race');
  // categories riding together start apart by the gap; riding apart, each rides a route of its own and needs none
  $('#mpRaceGapL').classList.toggle('hidden', itt || !$('#mpRaceDraft').checked); $('#mpRaceDraftL').classList.toggle('hidden', itt);
  $('#mpRaceGhostsL').classList.toggle('hidden', !itt);
  $('#mpRaceIntervalL').classList.toggle('hidden', !itt); renderWhen();
}
function mpSchedule(ms) { clearTimeout(MP.timer); MP.timer = setTimeout(mpPoll, ms); }
// The site's clock against the page's, from the last MP_CLOCK_N answers: the quickest one's -- an answer held up on its
// way, or by a busy site, puts it off by half the delay, and every rider drawn by it would move with it (tmp/tasks.txt
// task 7). An answer's offset is right to within half its time there and back (rtt), so those further than that from
// a new one's were taken before the page's clock was set, and go: kept, the quickest of them held a wrong one for 20
// answers, and the crossings and the race's start with it (review, 2026-12-06). serverNow: the last answer's own time
// on the site's clock.
const MP_CLOCK_N = 20;
function mpClock(t0, t1, serverNow, rtt = t1 - t0) {
  const e = { rtt, offset: serverNow - (t1 - rtt / 2) };
  MP.clock = MP.clock.filter(c => Math.abs(c.offset - e.offset) <= (c.rtt + e.rtt) / 2);
  MP.clock.push(e); if (MP.clock.length > MP_CLOCK_N) MP.clock.shift();
  MP.offset = MP.clock.reduce((a, b) => (b.rtt < a.rtt ? b : a)).offset; MP.serverNow = serverNow;
}
// how often the site is asked: every second in a ride, every three in the menu -- a hidden page's ticks too (js/loop.js)
const mpAskEvery = () => (phase === 'menu' ? 3000 : 1000);
// How long a call is waited for before it is given up and made again at once: one never answered held every later call
// back, the others standing still on the rider's screen and the rider on theirs (tmp/tasks.txt task 7). Each one given
// up gives the next twice as long, up to MP_PATIENCE_MAX_MS, so that a slow line still gets its answers; an answer
// gives the next twice its own time, MP_PATIENCE_MS at least and MP_PATIENCE_MAX_MS at most: put back to 3 s, a site
// answering in 4 had every other call given up, answering fewer while it served more (review, 2026-12-06). A site
// slower than MP_PATIENCE_MAX_MS is taken for a dead line and answers none: waited for longer, a line that died
// would be found again that much later.
const MP_PATIENCE_MS = 3000, MP_PATIENCE_MAX_MS = 12000;
MP.patience = MP_PATIENCE_MS;
// how long a page refused (401, 403) waits before it asks again: a member signed in again, a check passed
const MP_REFUSED_AGAIN_MS = 30000;
// The site not answering this long -- the internet gone, the site deployed -- the ride screen says so, the ride going on
// (issue #730): its first answer takes the line away and carries where the rider got to. A page that talks to it only.
const MP_NO_SITE_MS = 10000;
const mpNoSite = () => MP.status === 'on' && Date.now() - Math.max(MP.recv || 0, MP.since || 0) > MP_NO_SITE_MS;
// the same member still (Records.stillMe): another signed in on another page meanwhile -- the browser's session -- is
// not this page's to ride as, nor one signed out (review, cycle 1)
async function mpAgain() {
  if (MP.status !== 'guest' || !Records.synced) return;
  if (await Records.stillMe()) mpInit(); else { clearTimeout(MP.again); MP.again = setTimeout(mpAgain, MP_REFUSED_AGAIN_MS); }
}
async function mpPoll() {
  if (MP.status !== 'on') return;
  if (MP.busy) { mpSchedule(300); return; }
  MP.busy = true; MP.askedAt = Date.now(); // when the site was last asked (hiddenTick)
  const riding = phase !== 'menu' && world && me, inp = MP.lastInp || {};
  if (riding) mpKeepRide();
  // a race with protocols: the crossings the site has not taken yet go with every call until one is answered, one
  // race's at a time -- the race ridden, else, in the menu, the one left over: a rider gone back at once still sends it
  const gid = riding ? (groupRide ? groupRide.gid : null) : (MP.crossings.length ? MP.crossings[0].gid : null);
  const sent = MP.crossings.filter(c => c.gid === gid).slice(0, 50), crossings = sent.map(c => ({ point: c.point, at_ms: c.at_ms, last: c.last }));
  const body = riding
    ? { status: 'ride', route: world.route.id, mode: rideMode, group_id: groupRide ? groupRide.gid : null, distance_m: Math.round(me.s * 10) / 10, speed_ms: Math.round(clamp(me.v, 0, MAX_SPEED_MS) * 100) / 100, cadence_rpm: inp.cad == null ? null : Math.round(clamp(inp.cad, 0, 250)), power_w: Math.round(clamp(inp.P || 0, 0, 3000)), w_per_kg: mpWkg(inp), heart_rate_bpm: mpHr(), ridden_m: Math.round(me.stats.dist), lane_m: Math.round(me.lane * 10) / 10, finished_s: me.finishT != null ? Math.round(me.finishT * 10) / 10 : null, cda: mpCda(), height_cm: inRange('#height', Math.round(settings.height || FIGURE_CM)), kit: ownKit(), bike_colour: rideColour(settings.bikeColour), helmet_colour: rideColour(settings.helmetColour), glasses_colour: rideColour(settings.glassesColour), gloves_colour: rideColour(settings.glovesColour), figure_female: riderIsFemale(), crossings, watch: hudSent(inp), watching: (Watch.asked || Watch.who) ? (Watch.asked || Watch.who).uid : null }
    : Object.assign({ status: 'lobby', route: routeSel }, sent.length ? { group_id: gid, crossings } : {});
  // the moment the state was read, on the site's clock: the others carry the rider on from it, the way there counted --
  // the ride's last step (js/loop.js lastWall), up to a frame before the call, a hidden page's tick (review, 2026-12-06)
  const t0 = Date.now(), p0 = performance.now(); if (riding && MP.clock.length) body.at_ms = Math.round(lastWall + MP.offset);
  // the desktop app's headlight, lit or not, for the others' apps to draw (desktop/page/headlight.js); a web page sends none
  if (riding && window.appHeadlight) body.headlight = window.appHeadlight.lit() ? 'on' : 'off';
  // the page's copy of the route: riders on another copy are left out of the others (FR-DSK-016)
  if (riding && ROUTE_SHAPES[world.route.id]) body.shape_fp = ROUTE_SHAPES[world.route.id].fp;
  let late = false;
  try {
    const res = await Site.post('/presence' + SPEAKS, body, MP.patience), t1 = Date.now();
    // the call's time there and back by both clocks, the longer: the page's own is never set, the real one runs on
    // through a sleep that stops the page's -- set back while the call was out, the real one made it negative, and the
    // quickest of all
    const rtt = Math.max(t1 - t0, performance.now() - p0);
    MP.patience = clamp(2 * rtt, MP_PATIENCE_MS, MP_PATIENCE_MAX_MS);
    MP.crossings = MP.crossings.filter(c => !sent.includes(c));
    mpClock(t0, t1, Date.parse(res.server_now), rtt);
    MP.online = res.online || []; MP.riders = res.riders || []; MP.recv = t1;
    Records.sendWaiting(); // the site answering again: the rides this browser kept go to it (issue #730)
    // a ride or race on a route the maps no longer have is not offered: its page could not draw it, and stood loading
    // (one gathered on the Al-Farabi sprint before it went; review, 2026-12-05)
    if (!riding) MP.groups = (res.groups || []).filter(g => ROUTES.some(r => r.id === g.route));
    // a race being left: an answer from before the site took the leave still has the rider in it
    if (!riding) MP.groups.forEach(g => { if (MP.leaving.has(g.id)) g.left = true; });
    else if (groupRide && phase === 'countdown') {
      // on a race's line until its start: its host may change its wind, and a time trial's riders' starts move as
      // others come to the line (its order is by category, then bib); gone from the answer before it, it was cancelled
      const g = (res.groups || []).find(x => x.id === groupRide.gid);
      if (g) { groupRide.wind = groupWind(g); rideWind = groupRide.wind; groupRide.startAt = mpStartOf(g); groupRide.startUtc = Date.parse(g.start_at); groupRide.race = groupRules(g); groupRide.startM = g.start_m || 0; groupRide.finishM = g.finish_m ?? null; groupRide.controls = g.controls || []; }
      else if (Date.now() < groupRide.raceAt - MP_GONE_MARGIN_MS) { startMenu(); mpNote(t('mp.linkCancelled')); }
    }
    if (phase === 'menu') { mpFollowLink(); mpMaybeStart(); renderMP(); mpCheckLink(); mpRepeatRide(); mpGatherFill(); } else { mpSyncRemotes(body.watching); Watch.answered(body.watching); }
  } catch (e) {
    // refused -- signed out on another page, a check of the site's network -- the lobby says so, and the page asks
    // again in a while: refused once, it never asked again until reloaded (issue #730)
    if (e.status === 401 || e.status === 403) {
      MP.status = 'guest'; renderMP(); MP.busy = false; clearTimeout(MP.again); MP.again = setTimeout(mpAgain, MP_REFUSED_AGAIN_MS); return;
    }
    late = e.name === 'AbortError'; if (late) MP.patience = Math.min(MP.patience * 2, MP_PATIENCE_MAX_MS);
  }
  MP.busy = false;
  // a rider pressed to watch while the call was out: the next call names them at once (js/watch.js Watch.ask)
  const again = MP.askAgain; MP.askAgain = false;
  mpSchedule(late || again ? 0 : mpAskEvery());
}
// The hour a page waits for a race to start, and the least gap between one host's races (trainer/live.py). The race
// a page waits for is its member's first to start within the hour; one further ahead waits on its own, and a
// member joins any race that keeps the hour from theirs.
const MP_HOUR = 3600e3;
// a ride is said to be starting this long after its start, under way after it
const MP_STARTING_MS = 30e3;
// how long until a start, in days, hours, minutes and seconds: the larger ones only once there are any
const fmtCountdown = sec => { const d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60), p2 = n => String(n).padStart(2, '0'); return (d ? t('cd.days', { d }) + ' ' : '') + (d || h ? t('cd.hours', { h }) + ' ' : '') + (d || h || m ? t('cd.minutes', { m: d || h ? p2(m) : m }) + ' ' : '') + t('cd.seconds', { s: d || h || m ? p2(sec % 60) : sec % 60 }); };
// the member's own ride or race to start: within the hour, and under way only for the moments the page takes them onto
// its line by itself -- one ridden since is done with, and "Start" and gathering are theirs again (a card joins it late)
// never one the member left by hand (mpLeave): it takes them no more
function mpMyGroup() { const now = Date.now(); return MP.groups.find(g => g.is_member && !g.left && mpStartLocal(g) - now < MP_HOUR && now < mpStartOf(g) + MP_ENTER_AFTER_MS); }
// a race an event holds that the member is registered for and has not come to the line of yet: registering is
// joining it, and its line takes them in (mpEnter)
const mpRegistered = g => !g.is_member && !!(g.event && g.event.registered);
// a race left for good is over for its rider: it keeps them from no other (review, 2026-12-07)
const mpClash = g => MP.groups.some(o => o.is_member && !o.left && o.id !== g.id && Math.abs(Date.parse(o.start_at) - Date.parse(g.start_at)) < MP_HOUR);
// the start the menu asks for: { start_in_s }, or { start_at, at } at a date and time on the member's own clock, or
// null for a moment too soon, too far or not filled in
function mpWhen() {
  if ($('#mpDelay').value !== 'at') return { start_in_s: +$('#mpDelay').value || 60 };
  const at = new Date($('#mpDate').value + 'T' + $('#mpTime').value), ahead = at - Date.now();
  return isNaN(at) || ahead < 60e3 || ahead > 365 * 864e5 ? null : { start_at: at.toISOString(), at };
}
// the ride or race gathered goes to the calendar with its event; a race there rides its event's laps
const mpToCalendar = () => !$('#mpEventL').classList.contains('hidden') && $('#mpEvent').checked;
const mpLaps = () => mpKind() === 'race' && mpToCalendar() ? RACE_LAPS : 1;
// a date and time to start from: the next whole hour but one, today or tomorrow
function renderWhen() {
  const at = $('#mpDelay').value === 'at', pad = n => String(n).padStart(2, '0'), day = d => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  // an event for a ride or a workout together, by anyone; for a race, with its registration, by an organizer -- in the
  // desktop app through the site's page, which a site a deploy behind does not take yet: the box then hidden and its
  // hint saying so
  const may = at && (mpKind() === 'ride' || mpKind() === 'plan' || (mpKind() === 'race' && mpOrganizes())), offered = may && !siteBehind('gather');
  $('#mpWhen').classList.toggle('hidden', !at); $('#mpEventL').classList.toggle('hidden', !offered); $('#mpEventHint').classList.toggle('hidden', !may);
  // a race's event is an organizer's: a member who is none is told so, with the way to ask for the role, where a repeat's
  // line does not say it already; a guest has nothing to ask with (the maintainer, 2026-12-26)
  const me = Records.me || {};
  $('#mpRoleHint').classList.toggle('hidden', !(at && mpKind() === 'race' && me.authenticated && !me.organizes && !REPEAT));
  $('#mpRoleHint a').href = Records.accountUrl + '#role';
  if (at && !$('#mpDate').value) { const d = new Date(Date.now() + 2 * MP_HOUR); $('#mpDate').value = day(d); $('#mpTime').value = pad(d.getHours()) + ':00'; }
  $('#mpDate').min = day(new Date()); $('#mpDate').max = day(new Date(Date.now() + 365 * 864e5));
}
// when the member starts: in a time trial their own start, their place in the start order after the race's
const mpStartOf = g => mpStartLocal(g) + ((g.me && g.me.start_offset_s) || 0) * 1000;
// onto the ride's or race's start line, the scene drawn, counting down to its start: by itself mpEnterBefore before
// it, or as soon as the member asks ("Go to the start"), however long before
// (two seconds: the ride enters by itself only seven before the start on most routes, and a site slow at a race's start
// -- everyone entering at once -- left a rider waiting most of them, onto the line after the gun)
const LINE_WAIT_MS = 2000;
async function mpEnter(g, auto = false) {
  // a workout together rides the member's own workout: one not ready yet -- an intervals.icu workout still being read,
  // or not read -- keeps them off its line and is said, as alone (js/events.js); the ride's own entry says it once, and
  // tries again at its next poll
  // its one workout for all in shares of FTP, the rider with none: their FTP asked for first (mpAskFtp)
  if ((g.kind || 'race') === 'plan' && g.workout && g.workout.needs_ftp) { mpAskFtp(g); return; }
  if ((g.kind || 'race') === 'plan' && !g.workout && planWaits()) {
    if (!auto || !MP.planSaid) { Folds.show($('#plIcuInfo')); $('#plIcuInfo').scrollIntoView({ block: 'center' }); }
    MP.planSaid = true; return;
  }
  if (!$('#ftpM').classList.contains('hidden')) mpCloseFtp(); // a ride entering never leaves the FTP window over it
  MP.started.add(g.id);
  // onto its line: the site compares this page's copy of the route and its protocol with the riders already there --
  // before a registered rider gets a bib (FR-DSK-016). A site without the call (404), or one that does not answer
  // within LINE_WAIT_MS -- offline, a slow network --, admits as before: the line never holds a rider for good
  const waited = new Promise(done => setTimeout(done, LINE_WAIT_MS));
  try { await Promise.race([Site.post('/groups/' + g.id + '/enter', mpLineCard(g.route)), waited]); } catch (e) {
    if (e.status === 409) { MP.started.delete(g.id); MP.refused.add(g.id); mpFailed(e); return; }
  }
  if (mpRegistered(g)) { // into the race as they come to its line, their bib given then; a refusal is said, once
    try { g = await Site.post('/groups/' + g.id + '/join'); } catch (e) { MP.started.delete(g.id); MP.refused.add(g.id); mpFailed(e); return; }
  }
  // order: each member's place in the order they came in, for the start's grid (js/pack.js)
  groupRide = { gid: g.id, startAt: mpStartOf(g), raceAt: mpStartLocal(g), startUtc: Date.parse(g.start_at), wind: groupWind(g), race: groupRules(g), kind: g.kind || 'race', workout: g.workout || null, startM: g.start_m || 0, finishM: g.finish_m ?? null, controls: g.controls || [], order: Object.fromEntries((g.members || []).map((m, i) => [m.user_id, i])), resumeM: g.resume_m ?? null, resumeFinishedS: g.resume_finished_s ?? null };
  routeSel = g.route; renderMenu(); startRace();
}
// A workout together's one workout for all in shares of FTP, its rider with none (the maintainer, 2026-12-23): their FTP
// asked for in a window and kept on the site as their accepted FTP (training/ftp.py typed, within its bounds), the
// group read again for the workout in their watts -- without one, the workout does not start: the window comes again
const FTP_TYPED_W = [30, 1000];
function mpAskFtp(g) {
  if (!$('#ftpM').classList.contains('hidden')) return;
  MP.ftpFor = g.id; MP.ftpBack = document.activeElement; // where the focus goes back as it closes
  $('#ftpWhat').textContent = t('ftp.what', { name: g.workout.name });
  $('#ftpErr').classList.add('hidden'); $('#ftpM').classList.remove('hidden'); $('#ftpW').focus();
}
function mpCloseFtp() {
  $('#ftpM').classList.add('hidden'); MP.ftpFor = null;
  const back = MP.ftpBack; MP.ftpBack = null; if (back && back.isConnected && back !== document.body) back.focus();
}
async function mpSaveFtp() {
  const w = Math.round(+$('#ftpW').value), err = $('#ftpErr'), say = text => { err.textContent = text; err.classList.remove('hidden'); };
  if (!(w >= FTP_TYPED_W[0] && w <= FTP_TYPED_W[1])) { say(t('ftp.range', { lo: FTP_TYPED_W[0], hi: FTP_TYPED_W[1] })); return; }
  // one save at a time: a double click, or Enter pressed twice, types the FTP once and comes to the line once
  const button = $('#btnFtpSave'); if (button.disabled) return;
  const gid = MP.ftpFor; button.disabled = true;
  try {
    // 409: an FTP is kept already -- typed in another tab, a mentor's accepted meanwhile --, and the group read again rides by it
    try { await Site.post('/training/ftp', { ftp_w: w }); } catch (e) { if (e.status !== 409) { say(t('ftp.failed', { why: e.message || '' })); return; } }
    // the window stays until the group is read again in the rider's watts: the ride's own entry, a tick a second, asks
    // for nothing meanwhile (mpAskFtp), and one that took them onto the line meanwhile is not taken twice (review, cycle 3)
    let g; try { g = await Site.get('/groups/' + gid + SPEAKS); } catch (e) { if (MP.ftpFor === gid) mpCloseFtp(); mpFailed(e); return; }
    MP.groups = MP.groups.map(x => (x.id === g.id ? g : x));
    // closed meanwhile -- Escape, Close, a ride entering -- nothing starts: nor once a ride is under way (review, cycle 4)
    const asked = MP.ftpFor === gid; if (asked) mpCloseFtp();
    if (asked && phase === 'menu' && !MP.started.has(g.id)) mpEnter(g);
  } finally { button.disabled = false; }
}
$('#btnFtpSave').onclick = mpSaveFtp;
$('#btnFtpClose').onclick = mpCloseFtp;
// what the page brings to a line: its copy of the route (data/route-shapes.js) and the protocol it speaks
function mpLineCard(route) {
  const shape = ROUTE_SHAPES[route];
  return { shape_v: shape ? shape.v : null, shape_fp: shape ? shape.fp : '', protocol_oldest: PROTOCOL.oldest, protocol_current: PROTOCOL.current };
}
// onto a ride's or race's line as its member -- joining it first when they are not one, a latecomer too
async function mpJoinEnter(g) {
  MP.refused.delete(g.id);
  if (!g.is_member && !mpRegistered(g)) { try { g = await Site.post('/groups/' + g.id + '/join'); } catch (e) { mpFailed(e); return; } }
  mpEnter(g);
}
// what Start rides: the ride or race the page's link named -- within the hour, or under way and not ridden on this page
// yet --, or the member's own (mpMyGroup); else nothing, and Start rides the mode alone
function mpStartTarget() {
  if (typeof MP === 'undefined' || MP.status !== 'on') return null;
  const now = Date.now(), ridden = g => MP.started.has(g.id) && now >= mpStartOf(g);
  const linked = LINKED && MP.groups.find(g => g.id === LINKED && !g.left && mpStartLocal(g) - now < MP_HOUR && !ridden(g));
  return linked || mpMyGroup() || null;
}
// the ride takes its member onto its line by itself from mpEnterBefore before their start to MP_ENTER_AFTER_MS after;
// a race may drop out of the line's answer MP_GONE_MARGIN_MS before its start, the clocks apart. A route whose
// surroundings come apart from its map is built after that: 6 s on a fast computer for the longest, over 12 on one half
// as fast, its rider on the line after the start -- each time but where it is the world that stands already, though its
// surroundings have come (review, 2026-12-26)
const MP_ENTER_BEFORE_MS = 7000, MP_ENTER_APART_MS = 30000, MP_ENTER_AFTER_MS = 30000, MP_GONE_MARGIN_MS = 3000;
const mpEnterBefore = id => ((ROUTES.find(r => r.id === id) || {}).apart != null && !(world && world.route.id === id) ? MP_ENTER_APART_MS : MP_ENTER_BEFORE_MS);
function mpMaybeStart() {
  const g = mpMyGroup() || MP.groups.find(x => mpRegistered(x) && mpStartLocal(x) - Date.now() < MP_HOUR);
  if (!g || MP.started.has(g.id) || MP.refused.has(g.id)) return;
  const at = mpStartOf(g), now = Date.now();
  if (now >= at - mpEnterBefore(g.route) && now < at + MP_ENTER_AFTER_MS) mpEnter(g, true);
}
// a refusal stays in the status line a while: the lobby, drawn again at once, wiped it before anyone read it
const MP_FAILED_MS = 10000;
function mpFailed(e) { MP.failed = { msg: t('mp.failed', { msg: e.message }), until: Date.now() + MP_FAILED_MS }; renderMP(); }
// the host's new wind for their race, as the card's wind row sets it -- kept on the card at once: a redraw before the
// answer set the field left back to the old wind, and the next field's change sent that old one
async function mpSetWind(g, ms, from) {
  g.wind_ms = ms; g.wind_from_deg = from;
  try { await Site.patch('/groups/' + g.id, { wind_ms: ms, wind_from_deg: from }); MP.failed = null; } catch (e) { mpFailed(e); }
  mpSchedule(50);
}
// one press at a time: a second before the first was answered was refused, and its refusal stood over the first's success
async function mpAction(path, body) {
  if (MP.acting) return;
  MP.acting = true;
  try { mpRoomNote(await Site.post(path, body)); MP.failed = null; } catch (e) { mpFailed(e); }
  MP.acting = false; mpSchedule(50);
}
// cancelling the last ride of an event deletes the event: the site asks first, naming it (428), and goes on on a yes
// (specs/716-invite-only-virtual-rides)
async function mpCancel(id) {
  if (MP.acting) return;
  MP.acting = true;
  const path = '/groups/' + id + '/cancel';
  try { await Site.post(path); MP.failed = null; }
  catch (e) {
    if (e.status !== 428) mpFailed(e);
    else if (confirm(e.message)) {
      try { await Site.post(path + '?delete_event=true'); MP.failed = null; } catch (again) { mpFailed(again); }
    }
  }
  MP.acting = false; mpSchedule(50);
}
// a ride or a race, as the mode gathers, on the chosen route in the host's wind, which is its riders'
function mpRace(when) {
  const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0], w = ownWind(), kind = mpKind();
  // a race's mode, and the gaps and the drafting rule an event's registration gives categories to
  const together = $('#mpRaceDraft').checked;
  // a workout together's one workout for all, when its creator set one (mpPlanForAll)
  const forAll = kind === 'plan' && mpPlanForOn() ? mpPlanForAll().sent || {} : {};
  const race = kind === 'race' ? { mode: $('#mpRaceMode').value, group_gap_s: together ? clamp(Math.round(+$('#mpRaceGap').value || 0), 0, 3600) : 0, itt_interval_s: clamp(Math.round(+$('#mpRaceInterval').value || 30), 5, 600), draft_between_groups: together, show_ghosts: $('#mpRaceGhosts').checked } : {};
  // everyone starts and finishes where the host chose to, and a race's riders are timed at the checkpoints they ticked
  // (start-at.js); a ride together times nobody, a workout together has no finish -- each rider's workout ends it
  const start = resolveStart(r).m, finish = resolveFinish(r).m;
  return Object.assign({ route: r.id, route_name: r.name, kind, wind_ms: w ? w.ms : 0, wind_from_deg: w ? w.from : 0, start_m: Math.round(start), finish_m: finish == null || kind === 'plan' ? null : Math.round(finish), controls: kind === 'race' ? ownControls(r, start, finish, mpLaps()) : [], discord_room: mpDiscordAsked() }, race, forAll, when.start_at ? { start_at: when.start_at } : { start_in_s: when.start_in_s });
}
// A checkpoint passed (ride.js): its time since the rider's start, and in a race started together -- a race with bots
// too -- their place there, one more than the riders already past it; a ride together, a free ride and a time trial,
// whose riders start apart, time alone. In an event's race the crossing goes to its timing with the turns'
// (raceCrossings).
function controlPassed(i, s, ago) {
  // the member's own time and place there, not said over another's ride, where they read as its rider's (js/watch.js)
  if (Watch.who) return;
  const m = world.controls[i], p = pointNear(world.route, m);
  const name = p ? p.name.charAt(0).toUpperCase() + p.name.slice(1) : kmWords(m), time = fmtTime(Math.max(0, raceT - ago));
  const together = groupRide ? groupRide.kind === 'race' && !(groupRide.race && groupRide.race.mode === 'itt') : rideMode === 'race' && bots.length > 0;
  if (!together) { toast(t('toast.control', { name, time }), 4); return; }
  const place = 1 + bots.filter(b => !b.ghost && b.s >= s).length;
  toast(t('toast.controlPlace', { name, time, place }), 4);
}
// the Discord box: offered to an organizer on a site with a bot (MeOut.discord_rooms), ticked as they left it
const mpDiscordAsked = () => !!(Records.me && Records.me.discord_rooms) && $('#mpDiscord').checked;
function renderDiscordBox() {
  const offered = !!(Records.me && Records.me.discord_rooms) && mpKind() !== null;
  ['#mpDiscordL', '#mpDiscordHint'].forEach(id => $(id).classList.toggle('hidden', !offered));
  $('#mpDiscord').checked = !!settings.discordRoom;
}
// a race gathered: why its Discord room asked for is not there, if it is not
function mpRoomNote(g) { if (g && g.discord_note) mpNote(t('mp.discordNote', { msg: g.discord_note })); return g; }
function mpCreateGroup() {
  if (MP.status !== 'on' || !mpKind()) return;
  // at a date and time with "Add it to the calendar" ticked: the ride or race, and its event's form
  if (mpToCalendar()) { mpAddEvent(); return; }
  const when = mpWhen(); if (!when) { mpNote(t('mp.badTime')); return; }
  mpAction('/groups', mpRace(when));
}
// With the calendar box ticked: the ride or race at that date and time -- the member's own of that kind on this route
// at that minute, or a new one -- and the event form, filled from the route's template, for the member to check. A
// race an event already holds is not sent on to another: the site would not let that event hold it, and the event
// would be made with no start (issue #614)
// shortcut: one gathered already -- without the box ticked, or with it and its event's form left unsaved -- goes as it
// was gathered, its start, finish and checkpoints, whatever the setup says since: the site changes a ride's wind alone;
// more there if organizers meet it
async function mpAddEvent() {
  const when = mpWhen(); if (!when || !when.start_at) { mpNote(t('mp.badTime')); return; }
  if (MP.status !== 'on' || MP.eventBusy || !mpKind()) return;
  // the desktop app makes no event: the site's page in the browser gets what was typed, to gather it there with the
  // site's own session and fill the event's form (FR-DSK-006)
  if (window.desktop) { window.open(siteAddress() + langPath(Records.me.page_url) + '?gather=' + encodeURIComponent(JSON.stringify(mpRace(when))), '_blank'); return; }
  MP.eventBusy = true; $('#mpCreate').disabled = true; // one race and one form for one press
  try {
    const r = ROUTES.find(x => x.id === routeSel) || ROUTES[0];
    const kind = mpKind(), same = x => x.is_host && !x.event && x.route === r.id && (x.kind || 'race') === kind && Math.abs(Date.parse(x.start_at) - when.at) < 60e3;
    const g = MP.groups.find(same) || mpRoomNote(await Site.post('/groups', mpRace(when)));
    sendEventDraft(r, g, new Date(Date.parse(g.start_at)));
  } catch (e) { mpFailed(e); }
  MP.eventBusy = false; mpSchedule(50);
}
const LOCALES = { ru: 'ru-RU', kk: 'kk-KZ', en: 'en-GB' };
// The event's type and discipline by the English names every database has them under (calendar's draft): a virtual
// ride either way, a workout together a training too; a ride a coffee ride, a workout together road cycling's other, a
// race a road race or a time trial by its mode
const EVENT_TYPES = ['Virtual Ride'];
const EVENT_TYPES_PLAN = ['Virtual Ride', 'Training / Leisure Outing'];
const EVENT_DISCIPLINE = { ride: 'Coffee Ride', plan: 'Other (Road Cycling)', group: 'Road Race', itt: 'Individual Time Trial' };
// a race's registration as its event starts with it: men and women born from 1900 on, its laps, the women's bibs
// and the men's -- each category as many riders as its bibs, the race all of them -- and a Strava link asked of each
const RACE_LAPS = 3, FIRST_BIRTH_YEAR = 1900, RACE_BIBS = { women: [1, 99], men: [100, 999] };
// the ride's or race's words in one language: the route -- its name, way with its length and climb, and finish --, its
// wind, the word on the button that joins it; a race's start and its laps. Its day and time are the site's, on the clock
// at the event's place: the event's schedule gives them, with the link to the ride, and builds the line under the
// event's link and the day and time on its picture from them (calendar_app.schedule, issue #614)
function eventWords(lang, r, g) {
  const T = buildTrack(r);
  const v = {
    km: numF(T.L / 1000, 1, lang),
    climb: String(Math.round(T.gain)),
    wind: g.wind_ms > 0 ? t('mp.wind', { ms: Math.round(g.wind_ms), from: windFrom(g.wind_from_deg, lang) }, lang) : '',
    join: t((g.kind || 'race') === 'race' ? 'mp.toStart' : 'mp.join', null, lang), // a race's registered riders come to its line
    name: (r.names && r.names[lang]) || r.name
  };
  v.way = fillIn(r.event.way[lang], v); v.finish = r.event.finish[lang];
  // a finish of the host's own, at a sight or a kilometre, and the checkpoints: named in the event's language
  const km = m => numF(m / 1000, 1, lang);
  const sight = m => { const p = pointNear(r, m); return p && p.names ? p.names[lang] || p.name : null; };
  if (g.finish_m != null) v.finish = sight(g.finish_m) ? t('ev.finishAt', { place: sight(g.finish_m), km: km(g.finish_m) }, lang) : t('ev.finishKm', { km: km(g.finish_m) }, lang);
  if ((g.controls || []).length) v.finish += t('ev.controls', { list: g.controls.map(m => sight(m) || km(m)).join(', ') }, lang);
  if ((g.kind || 'race') === 'race') {
    v.how = g.mode === 'itt' ? t('ev.raceItt', { interval: g.itt_interval_s }, lang)
      : g.group_gap_s > 0 ? t('ev.raceGroupGap', { gap: g.group_gap_s }, lang) : t('ev.raceGroup', null, lang);
    v.laps = t('ev.raceLaps', null, lang);
  }
  return v;
}
// a text's {placeholders} filled from v, each through `as` (escapeHTML for a description), an unknown one left
const fillIn = (text, v, as = x => x) => text.replace(/\{(\w+)\}/g, (m, k) => k in v ? as(v[k]) : m);
// the route as a GPX track for the event's map: its points, closed back at its start
function routeGpx(r) {
  const pts = r.pts.concat([r.pts[0]]);
  return '<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="' + escapeHTML(location.host) + '" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>' + escapeHTML(r.name) + '</name><trkseg>'
    + pts.map(p => '<trkpt lat="' + p[0] + '" lon="' + p[1] + '"><ele>' + p[2] + '</ele></trkpt>').join('') + '</trkseg></trk></gpx>\n';
}
// The form the site keeps a draft from (calendar's SubmitDraftView), sent to the whole window: the words of a ride or a
// race in every language, the date of the start for the event's date, its type and discipline, the route's start
// as its venue in the virtual world, the route's track; for a race its registration with men and women and the race it is to hold
function sendEventDraft(r, g, at) {
  const form = document.createElement('form'), race = (g.kind || 'race') === 'race', plan = g.kind === 'plan';
  form.method = 'post'; form.action = langPath(Records.me.event_draft_url); form.target = '_top';
  const put = (name, value) => { const i = document.createElement('input'); i.type = 'hidden'; i.name = name; i.value = value; form.appendChild(i); };
  const pad = n => String(n).padStart(2, '0');
  put('csrfmiddlewaretoken', Site.csrf()); put('date_start', at.getFullYear() + '-' + pad(at.getMonth() + 1) + '-' + pad(at.getDate()));
  Object.keys(LOCALES).forEach(lang => {
    const v = eventWords(lang, r, g), words = race
      ? [t('ev.raceTitle', null, lang), t('ev.raceText', null, lang)]
      // a workout together's text says what its riders ride: each their own, or its one workout for all
      : plan ? [t('ev.planTitle', null, lang), g.workout ? t('ev.planAllText', null, lang) : t('ev.planText', null, lang)]
      : [t('ev.rideTitle', null, lang), t('ev.rideText', null, lang)];
    put('title_' + lang, fillIn(words[0], v));
    // and its Discord room, its words the link, as a line of its own: the site takes it out when the room closes
    const room = g.discord_invite_url ? '<p><a href="' + escapeHTML(g.discord_invite_url) + '">' + escapeHTML(t('ev.discord', null, lang)) + '</a></p>' : '';
    put('description_' + lang, fillIn(words[1], v, escapeHTML) + room);
  });
  (plan ? EVENT_TYPES_PLAN : EVENT_TYPES).forEach(n => put('event_type', n)); put('discipline', EVENT_DISCIPLINE[race ? g.mode : g.kind]);
  put('virtual_ride', g.id); // the ride or race the event is ridden in: its page opens it
  if (REPEAT) put('repeat', REPEAT.event); // the event it repeats: the site copies that by the rules of a repeat (#613)
  // its start in the virtual world, named after the route in each language, for the event's venue: a ring's one either
  // way round (js/reverse.js)
  const own = ROUTES.find(x => x.id === baseId(r)); put('start_lat', own.pts[0][0]); put('start_lng', own.pts[0][1]);
  Object.keys(LOCALES).forEach(lang => put('route_name_' + lang, own.names[lang] || own.name));
  put('track_name', r.id); put('track_gpx', routeGpx(r));
  // the picture a chat shows for the event, in the page's language: the route's view with the title and the route's
  // length and climb over it, and the day and time the site gives it at the event's place (calendar_app/ride_picture.py)
  const here = eventWords(LANG, r, g);
  put('picture_route', r.id); put('picture_language', LANG);
  put('picture_title', fillIn(race ? t('ev.raceTitle') : plan ? t('ev.planTitle') : t('ev.rideTitle'), here));
  put('picture_facts', t('route.meta', { d: here.km, g: here.climb }));
  if (race) {
    const laps = RACE_LAPS, born = { birth_from: FIRST_BIRTH_YEAR, birth_to: new Date().getFullYear() };
    const bibs = ([a, b]) => ({ bib_from: a, bib_to: b, max_participants: b - a + 1 });
    const all = Object.values(RACE_BIBS).reduce((n, [a, b]) => n + b - a + 1, 0);
    put('registration', '1');
    put('categories', JSON.stringify([
      Object.assign({ name: t('ev.catMen'), male: true, female: false, laps }, born, bibs(RACE_BIBS.men)),
      Object.assign({ name: t('ev.catWomen'), male: false, female: true, laps }, born, bibs(RACE_BIBS.women))
    ]));
    put('birth_date_mode', 'year'); put('max_participants', all);
    put('additional_info_mode', 'strava'); put('additional_info_label', t('ev.stravaLink'));
    put('show_additional_info_in_list', '1'); put('additional_info_required', '1');
  }
  document.body.appendChild(form); form.submit(); form.remove();
}
// живые соперники: те же записи, что у ботов, но без своей физики
// `named`: the rider the call named watched (js/watch.js), whose HUD alone the site gives; none, every rider's as given
function mpSyncRemotes(named) {
  if (!world || phase === 'menu') return;
  const want = new Map(MP.riders.filter(r => r.route === world.route.id && !mpApart(r)).map(r => [r.user_id, r]));
  // кто пропал из ответа, остаётся на трассе ещё 20 с: связь у соседа могла просто запнуться
  const nowMs = performance.now();
  // how old each rider's state is now: the site's age runs to its answer's own time, and the answer's way here is added
  const since = MP.serverNow != null ? Math.max(0, Date.now() + MP.offset - MP.serverNow) / 1000 : 0;
  for (let i = bots.length - 1; i >= 0; i--) { const b = bots[i]; if (b.remote && !want.has(b.uid) && nowMs - (b.seenAt || 0) > 20000) { removeRiderModel(b); bots.splice(i, 1); } }
  let changedFinish = false;
  want.forEach((r, uid) => {
    let b = bots.find(x => x.remote && x.uid === uid);
    if (!b) {
      // a member in their kit -- in UBT's, their helmet their colour -- at their own height, not the one of the page they
      // are drawn on (the maintainer, 2026-11-29), a woman's figure when their profile or their choice says so; the bike,
      // the helmet, the glasses (2026-12-25) and the gloves (#803) in the colours they chose, if any
      const col = mpColor(uid), kit = RIDER_KITS.includes(r.kit) ? r.kit : KIT_UBT;
      const ch = Object.assign({}, kitted(PLAYER_CH, kit), { size: figureSize(r.height_cm), female: !!r.female, teamName: teamOnBack(kit, r.team) }, kit === KIT_UBT ? { helmet: col, stripe: col } : {}, painted(r.bike_colour, r.helmet_colour, r.glasses_colour, r.gloves_colour));
      b = newRider(r.name || (r.female ? t('mp.riderF') : t('mp.rider')), col, 75, r.distance_m, clamp(r.lane_m || 2, .5, world.route.width / 2 - .8));
      Object.assign(b, { remote: true, uid, ch, seed: 0, wkg: 0, bib: r.bib || '', female: !!r.female, rank: groupRide && groupRide.order && uid in groupRide.order ? groupRide.order[uid] : LATE_RANK });
      addRiderModel(b, ch); bots.push(b); b.fresh = true;
      if (mpGhosts()) { b.ghost = true; ghostModel(riderModels.get(b)); }
    }
    // their drag area, for the wake they leave; their category and bib in a race with protocols
    b.CdA = r.cda || PHYS.CdA; b.group = r.group || ''; b.headlight = r.headlight || ''; // the app's lamp: on, off, or unknown
    // whether the member may watch them through their eyes, and the ride or race they ride in (js/watch.js)
    b.watchable = !!r.watchable; b.gid = r.group_id ?? null;
    if ((r.bib || '') !== (b.bib || '')) { b.bib = r.bib || ''; setBib(riderModels.get(b), b.bib); }
    // where they would be drawn now by what was known before: a new state's difference is measured from it -- from where
    // they were drawn at the last step, their ride since was taken for one and drew them behind, and on a screen taking
    // no steps, paused, it grew until they were put 60 m on, again and again (review, 2026-12-06)
    // one turning grey, gone from the road (or back on it), is put where the site has them at once: carried on past
    // their last state while their page was silent, they glided backwards to it (review, 2026-12-06)
    if (!!r.away !== !!b.away) b.fresh = true;
    const was = b.fresh ? null : mpReckoned(b, nowMs) + (b.off || 0);
    b.seenAt = nowMs; b.sampleS = r.distance_m; b.sampleT = nowMs - ((r.age_s || 0) + since) * 1000; b.v = r.speed_ms || 0; b.cad = r.cadence_rpm ?? null; /* none from a rider with no cadence: a dash in the table, not 0 (review) */ b.P = r.power_w || 0;
    // the riders table's figures, as the site gives them to this rider: none it may not have (js/board.js)
    b.wkgNow = typeof r.w_per_kg === 'number' ? r.w_per_kg : null; b.hrNow = typeof r.heart_rate_bpm === 'number' ? r.heart_rate_bpm : null;
    b.riddenM = typeof r.ridden_m === 'number' ? r.ridden_m : null; // from their own start: theirs is not this rider's
    // their HUD, given to a member who may watch them alone (js/watch.js); a rider the call did not name keeps theirs --
    // the one watched while another is asked for, whose answer may start no watching: blank for a second, their HUD
    // stood as an older page's (review)
    if (r.watch && typeof r.watch === 'object') b.hud = r.watch; else if (named === undefined || named === b.uid) b.hud = null;
    // the difference fades as they ride on (mpStepRemote); one new, or far off, is put there at once
    const off = was == null ? 0 : was - mpReckoned(b, nowMs), put = was == null || Math.abs(off) > MP_SNAP_M;
    b.off = put ? 0 : off; if (put) b.s = mpReckoned(b, nowMs); b.fresh = false;
    b.lane = clamp(r.lane_m || b.lane, .5, world.route.width / 2 - .8); b.name = r.name || (r.female ? t('mp.riderF') : t('mp.rider'));
    const f = typeof r.finished_s === 'number' ? r.finished_s : null; if (f !== b.finishT) { b.finishT = f; changedFinish = true; }
    const away = !!r.away; if (away !== !!b.away) { b.away = away; awayModel(riderModels.get(b), away); }
  });
  // a rider finished meanwhile: the results asked anew -- the riders who saved theirs and left are only there
  if (changedFinish && groupRide && (phase === 'done' || me.cooling) && me.finishT != null && !MP.resultsFor) mpPollResults(groupRide.gid, Date.now() + MP_RESULTS_MS);
}
// Where a rider is reckoned to be at the page's time now (ms, as performance.now()): on from their last state at their
// speed then for MP_AHEAD_S, then slowing evenly to a stand in MP_COAST_S more, as far as half of it at that speed.
// Stood still at once, a rider whose states stopped coming fell back from the others, and came on with a jump when
// they came again (tmp/tasks.txt task 7); slowed by a third every 2 s, they crept on 6 s later (review, 2026-12-06).
const MP_AHEAD_S = 2.5, MP_COAST_S = 2;
const mpAhead = (v, age) => {
  const d = clamp(age - MP_AHEAD_S, 0, MP_COAST_S);
  return v * (Math.min(age, MP_AHEAD_S) + d - d * d / (2 * MP_COAST_S));
};
const mpReckoned = (b, now) => b.sampleS + mpAhead(b.v, Math.max(0, (now - b.sampleT) / 1000));
// A rider is drawn where they are reckoned to be, with what a new state moved that by fading out -- to a third in
// MP_FADE_S: put there at once they jerked, and eased towards it they rode a quarter of a second of their speed behind
// it, metres in a group (tmp/tasks.txt task 7). Further off than MP_SNAP_M, they are put there at once.
// shortcut: one who turns round (js/turn-round.js) is so put on the road's other side, riding back; draw their turn, as the
// rider's own, once people ride together on such roads often
const MP_FADE_S = .5, MP_SNAP_M = 60;
function mpStepRemote(b, dt, now = performance.now()) {
  b.off = (b.off || 0) * Math.exp(-dt / MP_FADE_S);
  b.s = mpReckoned(b, now) + b.off;
}
// итоги групповой гонки с сервера: время тех, кто финишировал, и тех, кто ещё едет. A rider past the line cools down
// before saving their ride (the maintainer, 2026-12-05): their time at the line stands until they save it; the race is
// asked about every 2 s, as long as MP_RESULTS_MS, while a rider of it has neither
const MP_RESULTS_MS = 10 * 60000;
async function mpPollResults(gid, until) {
  if ((phase !== 'done' && !(me && me.cooling)) || !groupRide || groupRide.gid !== gid || Date.now() > until) { MP.resultsFor = null; return; }
  MP.resultsFor = gid;
  try {
    const res = await Site.get('/groups/' + gid + '/results'), myId = Records.me && Records.me.user_id;
    const done = new Set(res.finished.map(f => f.user_id)), same = sameCategory();
    const list = res.finished.filter(f => same(f.group)).map(f => ({ name: f.user_id === myId ? t('you') : f.name, t: f.duration_s, me: f.user_id === myId, color: f.user_id === myId ? hexs(ownColour()) : hexs(mpColor(f.user_id)), human: f.user_id !== myId, female: !!f.female }));
    if (!done.has(myId) && me.finishT != null) list.push({ name: t('you'), t: me.finishT, me: true, color: hexs(ownColour()) });
    const riding = bots.filter(b => b.remote && !done.has(b.uid) && same(b.group));
    riding.forEach(b => list.push({ name: b.name, t: homeAt(b), color: hexs(b.color), est: b.finishT == null, maybe: maybeHome(b), human: true, female: !!b.female }));
    if (boardItt()) groupRide.race.lastAt = lastOff(res.group); // who joined since sets off after the others
    // the road's riders as they stand now: the site back after a silence answers this before it tells of them
    if (!mpNoSite()) world.result.told = true;
    list.sort(byPlace); world.result.list = list; drawResults(list);
    if (me.cooling) sayPlace(list);
    // a time trial that shows no others cannot see that all are home: asked about to the end
    const more = !placesKnown(list) || riding.some(b => b.finishT == null);
    if (more) setTimeout(() => mpPollResults(gid, until), 2000); else MP.resultsFor = null;
  } catch (e) { setTimeout(() => mpPollResults(gid, until), 5000); }
}
function renderMP() {
  const st = $('#mpStatus'); if (!st) return;
  const create = $('#mpCreate'), online = $('#mpOnline'), box = $('#mpGroups');
  online.innerHTML = '';
  if (MP.status !== 'on') {
    create.disabled = true; box.innerHTML = '';
    if (MP.status === 'guest') st.replaceChildren(Site.guestWords(LINKED ? t('mp.guestLinked') : t('mp.guest')) + ' ', Site.guestLink(document.createElement('a')));
    else st.textContent = MP.status === 'connecting' ? t('mp.connecting') : MP.status === 'updateApp' ? t('mp.updateApp') : MP.status === 'siteBehind' ? t('mp.siteBehind') : t('mp.offSite');
    inPlace(renderStartSum); return;
  }
  st.textContent = MP.failed && Date.now() < MP.failed.until ? MP.failed.msg : mpNoSite() ? t('rec.whyUnreachable') : !MP.recv ? t('mp.connecting') : MP.online.length ? t('mp.others', { n: MP.online.length }) : t('mp.alone');
  MP.online.forEach(p => {
    const el = document.createElement('span'); el.className = 'mp-chip';
    const held = heldOf(p.group_kind, p.group_mode);
    const where = p.status === 'ride' ? (held === 'ride' ? t('where.ride') : held === 'plan' ? t('where.groupPlan') : held === 'itt' ? t('where.itt') : held ? t('where.group') : p.mode === 'free' ? t('where.free') : p.mode === 'plan' ? t('where.plan') : t('where.race')) + ': ' + routeName(p.route) : t('where.lobby');
    el.innerHTML = '<i></i><b></b><small></small>'; el.querySelector('i').style.background = hexs(mpColor(p.user_id));
    el.querySelector('b').textContent = p.name; el.querySelector('small').textContent = where;
    online.appendChild(el);
  });
  const mine = mpMyGroup();
  // cards are updated in place: rebuilt every second, they would swallow a tap landing mid-rebuild -- and so would a
  // button whose words are written again between a press and its release, in WebKit (Safari; CI, 2026-12-10)
  const relabel = (el, words) => { if (el.textContent !== words) el.textContent = words; };
  const ids = MP.groups.map(g => String(g.id));
  [...box.children].forEach(c => { if (!ids.includes(c.dataset.gid)) c.remove(); });
  MP.groups.forEach(g => {
    const left = Math.max(0, Math.ceil((mpStartLocal(g) - Date.now()) / 1000)), far = left * 1000 >= MP_HOUR;
    const own = Math.max(0, Math.ceil((mpStartOf(g) - Date.now()) / 1000)); // a time trial's rider's own start
    const when = far ? dateWords(new Date(mpStartLocal(g)), { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }) : '';
    let card = box.querySelector('[data-gid="' + g.id + '"]');
    if (!card) {
      card = document.createElement('div'); card.dataset.gid = g.id;
      card.innerHTML = '<div><b></b><span class="mp-countdown hidden"></span><small><span></span><a class="hidden" target="_top"></a><span></span></small></div><div class="mp-wind hidden"><label class="mp-field"><span></span><input class="ms" type="number" min="0" max="30" step="1" inputmode="numeric"></label><label class="mp-field"><span></span><select class="from"></select></label></div><div class="mp-acts"><button class="btn primary go hidden" type="button"></button><button class="btn act" type="button"></button><button class="btn share" type="button"></button><a class="btn discord hidden" target="_blank" rel="noopener"></a></div>';
      box.appendChild(card);
    }
    card.className = 'mp-group' + (g.is_member ? ' on' : '') + (g.id === LINKED ? ' linked' : '');
    const ride = (g.kind || 'race') === 'ride', plan = g.kind === 'plan', name = g.host.name;
    // a host whose account was deleted, none taking it on, is no one's (user 0): the card says so
    const who = g.is_host ? (ride ? t('mp.yoursRide') : plan ? t('mp.yoursPlan') : t('mp.yours'))
      : !g.host.user_id ? (ride ? t('mp.hostGoneRide') : plan ? t('mp.hostGonePlan') : t('mp.hostGone'))
      : ride ? t('mp.hostGathersRide', { name }) : plan ? t('mp.hostGathersPlan', { name }) : t('mp.hostGathers', { name });
    card.querySelector('b').textContent = who + ': ' + routeTitle(g);
    // a ride or race the member is in: the time left to its start, ticking each second, from the day they joined
    // its riders count down: its members -- a host of a race no event holds always one -- and an event's registered riders
    const count = card.querySelector('.mp-countdown'), counting = (g.is_member || mpRegistered(g)) && own > 0;
    count.classList.toggle('hidden', !counting); if (counting) count.textContent = t('mp.countdown', { t: fmtCountdown(own) });
    const [said, event, more] = card.querySelector('small').children; // its event's link is kept: built again, it lost a press
    let words = (g.id === LINKED ? t('mp.byLink') : '') + (far ? t('mp.startsOn', { when }) : left ? t('mp.startsIn', { t: fmtTime(left) }) : Date.now() - mpStartLocal(g) < MP_STARTING_MS ? t('mp.starting') : t('mp.going')) + (g.members.length ? t('mp.members', { list: g.members.map(m => ((Records.me && m.user_id === Records.me.user_id) ? t('youLower') : m.name) + (m.bib ? ' #' + m.bib : '')).join(', ') }) : '.') + (groupWind(g) ? t('mp.wind', { ms: Math.round(g.wind_ms), from: windFrom(g.wind_from_deg) }) : '') + (g.start_m ? t('mp.startKm', { km: kmWords(g.start_m) }) : '') + (g.finish_m != null ? t('mp.finishKm', { km: kmWords(g.finish_m) }) : '') + ((g.controls || []).length ? t('mp.controlsN', { n: g.controls.length }) : ''), rest = '';
    if (g.event) { // a race with protocols: its event, linked; a time trial said so; the member's own bib, category, laps and start
      const [before, after] = t('mp.raceOf', { title: '\u0000' }).split('\u0000');
      words += before; event.href = langPath(g.event.url); relabel(event, L(g.event.title));
      rest = after + (g.mode === 'itt' ? t('mp.raceItt') : '') + (g.me ? t('mp.raceMe', { bib: g.me.bib, group: g.me.group, laps: g.me.laps }) + (g.me.start_offset_s ? t('mp.raceStart', { t: fmtTime(g.me.start_offset_s) }) : '') : '');
    } else if (g.mode === 'itt') { // a time trial without an event: the member's own start, as they joined
      words += t('mp.raceItt') + (g.me && g.me.start_offset_s ? t('mp.raceStart', { t: fmtTime(g.me.start_offset_s) }) : '');
    } else if (g.kind === 'plan') { // a workout together: its one workout for all, else each rider's own
      words += g.workout ? t('mp.planAll', { name: g.workout.name }) : t('mp.planEach');
    }
    // to its host: the route's shape changed since it was gathered (FR-DSK-016) -- never refused, only said
    if (g.route_changed) rest += t('mp.routeChanged');
    relabel(said, words); relabel(more, rest); event.classList.toggle('hidden', !g.event);
    // its host changes its wind until the start, the riders on its line too taking it: not while one sets it
    const windRow = card.querySelector('.mp-wind'), setting = g.is_host && left > 0;
    windRow.classList.toggle('hidden', !setting);
    if (setting) {
      const ms = windRow.querySelector('.ms'), from = windRow.querySelector('.from'), [msName, fromName] = windRow.querySelectorAll('.mp-field > span');
      msName.textContent = t('wind.ms'); fromName.textContent = t('wind.from');
      if (from.options.length !== $('#windFrom').options.length) from.innerHTML = $('#windFrom').innerHTML;
      if (document.activeElement !== ms) ms.value = String(Math.round(g.wind_ms || 0));
      if (document.activeElement !== from) from.value = String(WIND_STEP_DEG * (Math.round((g.wind_from_deg || 0) / WIND_STEP_DEG) % (360 / WIND_STEP_DEG)));
      ms.onchange = from.onchange = () => mpSetWind(g, clamp(Math.round(+ms.value || 0), 0, +ms.max), +from.value || 0);
    }
    // the host of a race their event holds rides it only once registered: until then its first button registers them
    const go = card.querySelector('.go'), unregistered = g.is_host && !g.is_member && !!(g.event && !g.event.registered) && left > 0;
    // under way: a member, a registered rider, or anyone where no event holds it joins late, from the start
    const late = own === 0 && (g.is_member || mpRegistered(g) || !g.event);
    // one whose page went off in the middle of it comes back where they were, the clock having run on (mpResume)
    const back = late && g.resume_m != null ? { km: fmt1(Math.max(0, g.resume_m - COURSE_S0 - (g.start_m || 0)) / 1000) } : null;
    go.classList.toggle('hidden', !counting && !unregistered && !late); relabel(go, g.left ? t('mp.left') : unregistered ? t('mp.register') : back ? t('mp.resume', back) : late ? t('mp.joinLate') : t('mp.toStart'));
    go.onclick = unregistered ? () => window.open(langPath(g.event.register_url), '_top') : late ? () => { MP.started.delete(g.id); mpJoinEnter(g); } : () => { if (!MP.started.has(g.id)) { MP.refused.delete(g.id); mpEnter(g); } };
    // left by hand past its start: said, and nothing more offered (the maintainer, 2026-12-07)
    go.disabled = !!g.left;
    if (g.left) { go.classList.remove('hidden'); go.onclick = null; }
    const share = card.querySelector('.share'); relabel(share, t('mp.share')); share.onclick = () => mpShare(g);
    // its Discord room, when its host opened one: a voice channel on the club's server
    const room = card.querySelector('.discord'); room.classList.toggle('hidden', !g.discord_invite_url);
    if (g.discord_invite_url) { room.href = g.discord_invite_url; relabel(room, t('mp.discordRoom')); }
    const btn = card.querySelector('.act'); btn.disabled = false;
    const ev = g.event;
    // started, a ride is not cancelled (specs/716-invite-only-virtual-rides): its host then has a rider's button
    if (g.is_host && left > 0) { relabel(btn, t('mp.cancel')); btn.onclick = () => mpCancel(g.id); }
    // a race an event holds is its registered riders': theirs see who else is, anyone else is sent to register
    else if (ev && ev.registered) { relabel(btn, t('mp.registered')); btn.onclick = () => window.open(langPath(ev.participants_url), '_top'); }
    else if (ev) { relabel(btn, t('mp.register')); btn.onclick = () => window.open(langPath(ev.register_url), '_top'); }
    // a race they rode past their own start and have not finished: leaving it here is leaving it for good, asked first
    // as the pause asks -- when the site says so (abandons)
    else if (g.is_member) { relabel(btn, t('mp.leave')); btn.onclick = () => { if (g.abandons && !confirm(t('mp.leaveRace'))) return; mpAction('/groups/' + g.id + '/leave'); }; }
    else { relabel(btn, t('mp.join')); btn.disabled = mpClash(g); btn.onclick = () => mpAction('/groups/' + g.id + '/join'); }
    // under way, its first button joins; left, nothing to leave again -- its host's neither: started, it has no Cancel
    btn.classList.toggle('hidden', !!g.left || (late && !g.is_member && !g.is_host && !ev));
  });
  // one race to wait for at a time; one at a date and time keeps an hour from the others, as the site checks
  // a workout for all with none to set -- none picked, or intervals.icu's -- gathers nothing till one is picked
  create.disabled = !mpKind() || !!MP.eventBusy || (!!mine && $('#mpDelay').value !== 'at') || (mpPlanForOn() && !!mpPlanForAll().why);
  inPlace(renderStartSum);
  // what the link named, once: after the line above, whose checkpoints' list over the card is then the ride's; from its
  // head where it is taller than the screen, as its host's is on a phone (review)
  const linked = box.querySelector('.linked');
  if (linked && !MP.linkShown) { MP.linkShown = true; linked.scrollIntoView({ block: linked.offsetHeight > $('.setup').clientHeight ? 'start' : 'center' }); }
}
// in a race with protocols the rider's own category: its riders ride its laps, the others are not in the same race
function sameCategory() {
  const mine = groupRide && groupRide.race && groupRide.race.me ? groupRide.race.me.group : null;
  return group => mine == null || (group || '') === mine;
}
// a rider's time at the line, or the one they are heading for; a ride together has no line to head for (audit, 2026-12-24)
const homeAt = b => b.finishT != null ? b.finishT : world.endless ? Infinity : raceT + (world.FIN - b.s) / Math.max(b.v, 2);
// One silent since before this rider's line may be home before them, untold (placesKnown), if from where they were last
// heard of they could have come to it by then, at no more than MP_FASTEST_MS all the way: who was ahead or behind at that
// word does not tell (review). For MP_GONE_MS after it: silent longer they have shut the page, as most who stop do, and
// take nobody's place away; back later, they are ranked by their time
const MP_GONE_MS = 2 * 60000, MP_FASTEST_MS = 25;
function maybeHome(b) {
  if (!groupRide || world.endless || b.finishT != null) return false;
  const silent = performance.now() - b.sampleT, rode = (me.crossedT ?? me.finishT) * 1000 - (Date.now() - groupRide.startAt - silent);
  return silent < MP_GONE_MS && world.FIN - b.sampleS < MP_FASTEST_MS * rode / 1000;
}
// by their times, home or headed for: from one start who is a second ahead is so before the site has said their time
// (review); in a time trial who still rides may beat those home, and stands after them till then
// -- against the bots the rider by the moment they crossed (at): their time, kept to the tenth, put them behind one they
// had beaten; members by that tenth, two computers' clocks telling no more
const homeBy = x => groupRide ? kept10(x.t) : x.at ?? x.t;
const byPlace = (a, b) => (boardItt() ? !!a.est - !!b.est : 0) || homeBy(a) - homeBy(b);
// A rider's place in the sorted list, one's own unless named: riders of one time share it, the next comes after them all
// -- 1, 1, 3 (the maintainer, 2026-12-25)
const placeOf = (list, x = list.find(y => y.me)) => list.findIndex(y => x && !byPlace(y, x)) + 1;
function raceList() {
  const same = sameCategory();
  const list = [{ name: t('you'), t: me.finishT, at: me.crossedT, me: true, color: hexs(ownColour()) }].concat(bots.filter(b => same(b.group)).map(b => ({ name: b.name, t: homeAt(b), color: hexs(b.color), est: b.finishT == null, maybe: maybeHome(b), human: !!b.remote, female: !!b.female })));
  list.sort(byPlace); return list;
}
function renderRaceList(list) {
  $('#resList').innerHTML = list.map(x => '<li class="' + (x.me ? 'me' : '') + '"><span>' + (rideTogether() || (boardItt() ? x.est || !world.result.told : !placesKnown(list)) ? '' : placeOf(list, x)) + '</span><span><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:' + x.color + ';margin-right:8px"></span>' + escapeHTML(x.name) + (x.human ? ' <small style="color:var(--muted)">' + (x.female ? t('res.humanF') : t('res.human')) + '</small>' : '') + '</span><span>' + (x.est && x.human ? t('res.onTheWay') : '') + (x.t === Infinity ? '' : (x.est ? (x.human ? ', ≈ ' : '≈ ') : '') + fmtTime(x.t)) + '</span></li>').join('');
}
function escapeHTML(t) { return String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); }
setInterval(() => { if (phase === 'menu' && MP.status === 'on') { mpMaybeStart(); renderMP(); } }, 1000);
