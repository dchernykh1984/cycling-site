'use strict';
/* ---------------- Рекорды: личный кабинет на сайте (для вошедших) или этот браузер ---------------- */
// the peak powers a ride keeps, seconds, as the site keeps them (trainer/records.py PEAK_SECONDS): a sprint's, the
// short and the long, and the lengths interval sessions are made of (the maintainer, 2026-12-18; 4 and 15 min,
// 2026-12-19)
const PEAKS = [5, 10, 30, 60, 120, 180, 240, 300, 480, 600, 900, 1200, 1800, 3600].map(sec => ['p' + sec, sec, durLabel(sec)]);
// a peak's field on the site: peak_5s_w, peak_1m_w...
const peakField = sec => 'peak_' + (sec < 60 ? sec + 's' : sec / 60 + 'm') + '_w';
// the strongest wind a ride's time on its route counts in, m/s: the site's own limit (trainer/records.py), where why
const ROUTE_TIME_WIND_MS = 10;
const fmtDate = d => d ? dateWords(new Date(d), { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
// A ride the web page sends, kept in this browser under its member until the site takes it (issue #730): the internet
// gone, the site deployed, the member signed out meanwhile -- it goes by itself, with the site's answers to the page
// (js/group-ride.js mpPoll), as the page opens, or by the results' "Send again"; never twice, by its client id. A ride
// the site refuses for itself is not kept: its reason is said. The desktop app keeps its own as files (desktop/main.js).
// each kept ride under a key of its own (UNSENT_KEY(uid) + its client id): two pages of the browser keeping and
// sending at once never write over one list, losing a ride (review, cycle 2)
const UNSENT_KEY = uid => STORE_PREFIX + 'unsent:' + uid + ':', REFUSED_KEY = uid => STORE_PREFIX + 'unsent-refused:' + uid;
// a ride the site refused once it was kept: its history line kept, with the site's reason, as the desktop app lists
// its own -- the last REFUSED_KEPT, the fields a line shows (site-records.js historyEntry), no track (review, cycle 1)
const REFUSED_KEPT = 10, REFUSED_FIELDS = ['client_id', 'finished_at', 'route', 'kind', 'duration_s', 'avg_speed_kmh', 'avg_power_w',
  'place', 'field_size', 'power_source', 'wind_ms', 'wind_from_deg', 'start_m', 'finish_m', 'cooldown_m'];
const Unsent = {
  // the member's kept rides, the earliest finished first
  all(uid) {
    const from = UNSENT_KEY(uid), out = [];
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && k.startsWith(from)) { try { out.push(JSON.parse(localStorage.getItem(k))); } catch (e) {} }
      }
    } catch (e) { return []; }
    return out.filter(b => b && b.client_id).sort((a, b) => String(a.finished_at).localeCompare(String(b.finished_at)));
  },
  // kept, or false: the browser's storage full -- the heart's RR intervals go first, as a ride to come back to's do
  keep(uid, body) {
    for (const one of [body, Object.assign({}, body, { rr: null })]) {
      try { localStorage.setItem(UNSENT_KEY(uid) + body.client_id, JSON.stringify(one)); return true; } catch (e) {}
    }
    return false;
  },
  drop(uid, id) { try { localStorage.removeItem(UNSENT_KEY(uid) + id); } catch (e) {} },
  refused(uid) { try { return JSON.parse(localStorage.getItem(REFUSED_KEY(uid)) || '[]'); } catch (e) { return []; } },
  refuse(uid, body, why) {
    const line = Object.fromEntries(REFUSED_FIELDS.filter(k => body[k] !== undefined).map(k => [k, body[k]]));
    const all = [...this.refused(uid).filter(b => b.client_id !== body.client_id), { ...line, refused: why }].slice(-REFUSED_KEPT);
    try { localStorage.setItem(REFUSED_KEY(uid), JSON.stringify(all)); } catch (e) {}
  }
};
// the site's word on the ride itself -- never to be taken as it is -- against a site that could not take it now
const refusedForGood = e => e.status >= 400 && e.status < 500 && e.status !== 401 && e.status !== 408 && e.status !== 429;
// why a ride did not reach the site, in the rider's words: no internet, the site not answering (deployed), late, away
const whyUnsent = e => !navigator.onLine ? t('rec.whyOffline') : e.status === 401 ? t('rec.whySignedOut')
  : e.status >= 500 || e.status === 429 ? t('rec.whySite') : e.name === 'AbortError' ? t('rec.whyLate') : t('rec.whyUnreachable');
// a ride's upload given up after so long, kept to be sent again (the desktop app's too); its kept rides tried by
// themselves at most this often
const RIDE_SEND_MS = 120000, UNSENT_AGAIN_MS = 60000;
// the site's answer taking a ride names it: an empty one -- a 204, a page that is no JSON -- took nothing, and the
// ride stays kept (review, cycle 2; the desktop app's lib/rides.js settle, alike)
const sendRide = async body => {
  const res = await Site.post('/rides', body, RIDE_SEND_MS);
  if (!res || !res.ride) throw Object.assign(new Error('HTTP 200'), { status: 502 });
  return res;
};
// how long the site is waited for to say whom it takes the page's calls for (Records.stillMe); how long a page whose
// site did not say who rides as it opened waits to ask again (Records.connect)
const STILL_ME_MS = 10000, RECONNECT_MS = 30000;
// a ride of this member's another page of the browser sent or refused while these results say it is not on the site:
// they say what came of it (review, cycle 2)
addEventListener('storage', e => {
  const shown = Records.onScreen, uid = Records.me && Records.me.user_id;
  if (!shown || uid == null || e.key !== UNSENT_KEY(uid) + shown.id || e.newValue !== null || !$('#btnSendAgain')) return;
  const no = Unsent.refused(uid).find(b => b.client_id === shown.id);
  if (no) Records.notSaved(new Error(no.refused)); else Records.saySent();
});
// a ride this browser could not keep, not sent yet, or a guest's, the page's alone (js/guest.js): closing the page asks
// first (issue #730)
addEventListener('beforeunload', e => { if (Records.unkept.length || Guest.atRisk()) { e.preventDefault(); e.returnValue = ''; } });
const Records = {
  data: null, synced: false, me: null, loginUrl: '', accountUrl: '',
  // the rides this browser could not keep, not sent yet: in the page alone, each (review, cycle 1: one slot lost the
  // first to a second)
  unkept: [],
  isUnkept(id) { return this.unkept.some(b => b.client_id === id); },
  letGo(id) { this.unkept = this.unkept.filter(b => b.client_id !== id); },
  empty() { return { v: 1, routes: {}, peaks: {}, maxSpeed: null, totals: { rides: 0, dist: 0, gain: 0, time: 0 }, history: [] }; },
  load() {
    const d = store.get('records', null); this.data = d ? Object.assign(this.empty(), d) : this.empty();
    ROUTES.forEach(r => { const pb = store.get('pb:' + r.id, null); if (pb && !this.data.routes[r.id]) this.data.routes[r.id] = { time: pb, date: null, attempts: 1 }; });
    // what a guest left in a browser before their records became the open page's alone (save): no one's to see
    if (this.data.owner == null && !window.desktop) this.reset();
  },
  // The member back from a page of the site (Strava connected, the profile changed) is read anew: in the desktop app
  // when its window regains focus, on the web when the results that offered a service are looked at again (js/start.js)
  async refreshMe() {
    if (!this.synced) return;
    let me; try { me = await Site.get('/me'); } catch (e) { return; }
    if (!window.desktop) {
      if (me.user_id !== this.me.user_id) return; // the session may be another's by now: the page stays its own member's (stillMe)
      me.team = this.me.team; // a team written meanwhile js/kits.js takes itself, and draws it (review)
    }
    const planned = icuOn(); this.me = me;
    renderStravaNote(); renderIntervalsNote(); renderSegState(); renderBoardBehind();
    connectHint(); renderRaceOpts(); // without what is connected now, and with a role given meanwhile
    if (icuOn() !== planned) loadPlanLists(); // intervals.icu's workouts come with it
  },
  // `me`: the site's answer, had already: a guest's page whose rider signed in on another tab (js/guest.js)
  async connect(me) {
    try { me = me || await Site.get('/me'); } catch (e) {
      // the site away as the page opened -- deployed between the page and this call, the network down --: the member
      // asked for again in a while, so they are known and their ride kept and sent (review, cycle 2)
      this.me = null; this.known(); renderBoardBehind(); setTimeout(() => this.connect().then(mpInit), RECONNECT_MS); return;
    }
    try {
      this.me = me; this.loginUrl = langPath(me.login_url || ''); renderBoardBehind();
      this.known(me.authenticated ? me.user_id : null); Guest.draw();
      // a guest's: the ready workouts alone (Training, decision 58); the segments' line stood drawn before this answer
      if (!me.authenticated) { renderMenu(); renderSegState(); loadPlanLists(); if (!$('#recM').classList.contains('hidden')) renderRecords(); return; }
      this.synced = true; this.accountUrl = langPath(me.profile_url || ''); this.trainingUrl = langPath(me.training_url || ''); renderStravaNote(); renderIntervalsNote(); renderSegState(); loadPlanLists();
      renderRaceOpts(); // an organizer's calendar box, now that the site says who the member is
      // a woman's words and figure, if she is one, and the account's settings -- not waited for here; what the page fills
      // in by itself waits for them (group-ride.js) --: at once as the page opens, at the menu after a ride the site came
      // back during (the retry above), the ride going on as it started; nothing of this browser's goes to the account
      // before its copy is read (review, cycle 5)
      SettingsSync.held = true;
      this.settled = new Promise(done => whenMenu(() => {
        // a model that fails to build keeps the member signed in all the same
        try { renderKits(); setPreview(settings.char); setPlayerChar(settings.char); } catch (e) { console.error(e); }
        SettingsSync.held = false; done(SettingsSync.pull());
      }));
      await this.pull(); renderMenu();
      this.sendWaiting(); // the rides this browser kept, the site not taking them before (issue #730)
      if (!$('#recM').classList.contains('hidden')) renderRecords();
    // the site said who rides and then failed -- its records or rides, as it is deployed --: the member stays known,
    // their page naming them and keeping their rides (review, cycle 3: it went on as no one's, synced all the same)
    } catch (e) { this.known(); renderBoardBehind(); }
    Guest.signedIn(); // what this page held of a guest's
  },
  // Who rides on this page, once the site says: a member's id, null for a guest. What this browser keeps of another
  // member's is not theirs (the maintainer, 2026-11-29): the records it kept are let go, a guest gets the default
  // settings, and the devices and the auto-connect box are this rider's own (js/bluetooth.js). Left out, the site did not
  // answer -- a page with no site behind it, a network down -- and nothing is let go: the devices are those of the member
  // whose settings this browser keeps.
  known(who) {
    // the rider the site names once it answers after it did not as the page opened (connect's retry), and a guest who
    // has signed in on another tab: let in now (review, cycle 3: a guest kept the last member's records and settings),
    // their devices at the menu
    if (this.started) {
      if (who === undefined || this.rider != null || who === this.rider) return;
      this.letIn(who); if (Sensors.rider !== who) whenMenu(() => Sensors.change(who));
      return;
    }
    this.started = true;
    if (who !== undefined) this.letIn(who);
    Sensors.start(who !== undefined ? who : settings.owner ?? null);
  },
  letIn(who) {
    this.rider = who;
    if ((this.data.owner ?? null) !== who) this.reset();
    // a guest's settings the defaults: at the menu, a ride under way going on with those it started with (review, cycle 5)
    if (who == null && settings.owner != null) whenMenu(() => { if (settings.owner != null) replaceSettings({}, { owner: null, synced: 0, unsent: false }); });
  },
  // сводка и история из личного кабинета; план тренировки остаётся свой
  async pull() {
    const [sum, rides] = await Promise.all([Site.get('/records'), Site.get('/rides?limit=30')]);
    // offline, the desktop app's last copies: the records kept here, rides set since included, stay as they are
    if (Site.copy(sum) || Site.copy(rides)) return;
    this.data = Object.assign(recordsFromServer(sum, rides, this.data && this.data.plan), { owner: this.me.user_id });
    // the rides still on this computer -- the desktop app's, or kept in this browser (issue #730) -- listed as such: not
    // sent yet, or refused with the site's reason
    const kept = window.desktop ? await window.desktop.waitingRides() : { waiting: Unsent.all(this.me.user_id), refused: Unsent.refused(this.me.user_id) };
    if (kept) this.data.history = [...kept.waiting.map(h => ({ ...historyEntry(h), waiting: true })), ...kept.refused.map(h => ({ ...historyEntry(h), refused: String(h.refused) })), ...this.data.history].sort((a, b) => b.date - a.date).slice(0, 30);
    store.set('records', this.data);
  },
  // a ride as the site takes it (RideIn)
  bodyOf(ride, peaks) {
    const num = (v, lo, hi) => (v == null || isNaN(v)) ? null : Math.round(clamp(v, lo, hi));
    return {
      route: ride.route, route_name: routeName(ride.route), kind: ride.kind || 'race', group_id: ride.group && groupRide ? groupRide.gid : null,
      duration_s: Math.max(1, ride.time), distance_m: Math.round(clamp(ride.dist * 1000, 0, 1e6)), elevation_gain_m: clamp(ride.gain || 0, 0, 20000),
      avg_speed_kmh: clamp(ride.avgSpeed || 0, 0, MAX_SPEED_KMH), max_speed_kmh: clamp(ride.maxSpeed || 0, 0, MAX_SPEED_KMH), avg_power_w: num(ride.avgPower, 0, 3000),
      avg_cadence_rpm: num(ride.avgCad, 0, 250), avg_hr_bpm: num(ride.avgHR, 0, 260), max_hr_bpm: ride.maxHR != null ? num(ride.maxHR, 0, 260) : me && me.stats && me.stats.maxHR ? num(me.stats.maxHR, 0, 260) : null,
      power_source: ride.demo ? 'demo' : ride.real ? 'measured' : 'estimated', place: ride.of > 1 ? ride.place : null, field_size: ride.of > 1 ? ride.of : null,
      ...Object.fromEntries(PEAKS.map(([k, sec]) => [peakField(sec), num(peaks[k], 0, 3000)])),
      track: !ride.demo && me && me.track && me.track.length > 1 ? trackToSave() : null,
      rr: !ride.demo && me && me.track && me.track.length > 1 && me.rr && me.rr.length ? me.rr : null,
      wind_ms: ride.wind ? ride.wind.ms : 0, wind_from_deg: ride.wind ? ride.wind.from : 0,
      start_m: Math.round(ride.startM || 0), route_time_s: ride.routeTime, route_laps: ride.routeLaps || 0, // null: none, the page's word; undefined, left out: no word (js/ride.js routeTimeOf)
      finish_m: ride.finishM == null ? null : Math.round(ride.finishM),
      cooldown_m: ride.cool ? ride.cool.m : 0, // for its line here till the site has it (historyEntry): the site reads its own off the track
      // the workout ridden, and the rider's own day of the ride's start (Training, FR-712-032, FR-712-013)
      ...(ride.kind === 'plan' && Work.from ? Work.from : {}),
      ridden_on: localDay(new Date((window.desktop ? fairySiteNow() : Date.now()) - (raceT + pausedT) * 1000)),
      // its own id and the moment it finished: the desktop app keeps the ride as a file first, the web page in the
      // browser (Unsent), and either sends it when it can, never twice (issue #730)
      client_id: me.rideId || crypto.randomUUID(), finished_at: new Date(fairySiteNow()).toISOString()
    };
  },
  // завершённый заезд уходит в личный кабинет; рекорды считает сервер по всем заездам участника
  push(ride, powerLog) {
    rideFileOffer(ride); // its file, for anyone (js/strava.js)
    connectHint(null);
    const peaks = bestPeaks(powerLog || []), body = this.bodyOf(ride, peaks);
    if (body.group_id != null) mpForgetRide(); // saved: nothing of it to come back to
    this.onScreen = { id: body.client_id, ride, peaks }; // the ride the results show, sent later perhaps
    // the desktop app keeps a guest's ride too, as a file, for the member who may send it later (FR-DSK-021)
    if (Guest.holds()) { Guest.hold(body); return; }
    Guest.changed(); // begun by a guest signed in since: the tab's copy of it as it stood goes
    const sent = !window.desktop ? this.keepAndSend(body, ride) : window.desktop.keepRide(body).then(answer => {
      // the history says so: kept on this computer, or refused with the site's reason (the same ride, added above)
      if (answer.kept) { ride.waiting = true; this.save(); const e = new Error(answer.kept === 'guest' ? t('rec.keptGuest') : t('rec.kept')); e.kept = true; throw e; }
      if (answer.refused) { const why = (answer.data && answer.data.detail) || answer.status; ride.refused = typeof why === 'string' ? why : JSON.stringify(why); this.save(); }
      return Site.answer(answer);
    });
    sent
      // the ride taken, the records failing after it -- deployed a moment later -- are no failure of the ride's (review)
      .then(res => { if (this.showing(body.client_id)) this.shown(res, ride, peaks); return this.pull().catch(() => {}); })
      .then(() => { if (phase === 'menu') renderMenu(); })
      .catch(e => { if (this.showing(body.client_id)) this.notSaved(e); });
  },
  // the ride's results once the site took it: the records it set, its FTP test, its way to Strava and intervals.icu
  shown(res, ride, peaks) {
    if (phase === 'done' || (me && me.cooling)) { showServerRecords(res.records, ride, peaks); showFtpTest(res.ftp_test); stravaShow(res.ride.id, res.strava); intervalsShow(res.ride.id, res.intervals); connectHint(res); }
  },
  // the results' word on a ride the site did not take: kept on this computer (the app), kept in this browser or not
  // and why, with "Send again" (the web page), or the site's own reason
  notSaved(e) {
    const box = $('#resRec'); connectHint(false);
    if (e.unsent) {
      box.innerHTML = '<b>' + t('rec.notOnSite') + '</b><p>' + escapeHTML(e.message) + ' ' + (e.kept ? t('rec.keptHere') : t('rec.notKept')) + '</p>'
        + '<p><button class="btn" type="button" id="btnSendAgain">' + t('rec.sendAgain') + '</button></p>';
      const again = $('#btnSendAgain');
      again.onclick = async () => {
        again.disabled = true; again.textContent = t('rec.sending');
        await this.sendWaiting(true);
        // nothing came of it for this ride, the results not drawn again: pressable again (review, cycle 1)
        if (again.isConnected) { again.disabled = false; again.textContent = t('rec.sendAgain'); }
      };
    } else box.innerHTML = e.kept ? '<b>' + escapeHTML(e.message) + '</b>' : '<b>' + t('rec.notSaved') + '</b><ul><li>' + escapeHTML(e.message) + '</li></ul>';
    box.classList.remove('hidden');
  },
  // a ride the web page sends: kept first, sent, let go once taken; one the site could not take now stays kept, said so
  async keepAndSend(body, ride) {
    const uid = this.me && this.me.user_id, kept = uid != null && Unsent.keep(uid, body);
    // not kept, its only copy is the page's: closing it asks first from now, its first try out too (review, cycle 1)
    if (!kept) this.unkept.push(body);
    this.inFlight = body.client_id; // its first try: the kept rides' round leaves it to it
    try { const res = await sendRide(body); Unsent.drop(uid, body.client_id); this.letGo(body.client_id); return res; }
    catch (e) {
      if (refusedForGood(e)) { Unsent.drop(uid, body.client_id); this.letGo(body.client_id); throw e; }
      ride.waiting = true; this.save(); // the history says so
      throw Object.assign(new Error(whyUnsent(e)), { unsent: true, kept });
    } finally { this.inFlight = null; }
  },
  // Whether the site still takes the page's calls for its member: false once they signed out on another page or
  // another member signed in there -- the session is the browser's, the page's member its own, never another's on
  // the web -- null when it cannot be told (the site away, or not answering in STILL_ME_MS). Their kept rides never go
  // as another, nor the page's calls on (review, cycle 1)
  async stillMe() {
    if (window.desktop) return true; // the app sends with the account's own token
    const late = new Promise(done => setTimeout(() => done(undefined), STILL_ME_MS));
    // why it could not be told, for the results' word: the site deployed, no network, late (review, cycle 2)
    this.meError = { name: 'AbortError' };
    try {
      const who = await Promise.race([Site.get('/me'), late]);
      return who === undefined ? null : !!(who && who.authenticated && this.me && who.user_id === this.me.user_id);
    } catch (e) { this.meError = e; return null; }
  },
  // the results' ride reached the site from another page of this browser: said so, its button gone
  saySent() { const box = $('#resRec'); box.innerHTML = '<p><b>' + t('rec.sentNow') + '</b></p>'; box.classList.remove('hidden'); },
  // whether the results on screen are this ride's at this moment: an answer for one before, come late -- a first try
  // or a round out as the next ride ended --, writes nothing into another's (review, cycle 3)
  showing(id) { return !!this.onScreen && this.onScreen.id === id && (phase === 'done' || !!(me && me.cooling)); },
  // The member's kept rides sent one after another, and the one this browser could not keep -- by "Send again" (now),
  // else at most every UNSENT_AGAIN_MS: with the site's answers to the page, and as it opens. One the results show,
  // sent, shows what the site made of it; tried again in vain, why. Offline or the site down, the rest wait as well.
  async sendWaiting(now = false) {
    if (window.desktop || !this.synced || !this.me) return;
    // "Send again" while a round is out: a round of its own after it -- the one out may not hold this ride, its first
    // try out as the round began (review, cycle 1)
    if (this.sending) { if (now) { await this.roundDone; return this.sendWaiting(true); } return; }
    if (!now && Date.now() - (this.triedAt || 0) < UNSENT_AGAIN_MS) return;
    const uid = this.me.user_id, kept = Unsent.all(uid), unkept = this.unkept.filter(b => !kept.some(k => k.client_id === b.client_id));
    const waiting = [...kept, ...unkept].filter(b => b.client_id !== this.inFlight), shown = this.onScreen;
    // the results' ride no longer waiting nor on its first try: the site took it -- from another page of this browser,
    // or a round out as "Send again" was pressed -- or refused it, said with its reason (review, cycle 2); only while
    // the results still offer it, as the storage listener: a round that sent it drew what the site made of it there
    // (review, cycle 4)
    if (now && shown && shown.id !== this.inFlight && $('#btnSendAgain') && (phase === 'done' || (me && me.cooling)) && !waiting.some(b => b.client_id === shown.id)) {
      const no = Unsent.refused(uid).find(b => b.client_id === shown.id);
      if (no) this.notSaved(new Error(no.refused)); else this.saySent();
    }
    if (!waiting.length) return;
    let roundOver; this.roundDone = new Promise(done => { roundOver = done; });
    this.sending = true; this.triedAt = Date.now();
    let sent = 0, refused = 0;
    try {
      const same = await this.stillMe();
      if (same !== true) { // another member, or none, or the site away: kept for this one
        const here = waiting.find(b => this.showing(b.client_id));
        if (here) {
          const e = same === false ? { status: 401 } : this.meError;
          this.notSaved(Object.assign(new Error(whyUnsent(e)), { unsent: true, kept: !this.isUnkept(here.client_id) }));
        }
        return;
      }
      for (const body of waiting) {
        const mine = () => this.showing(body.client_id); // asked as each answer comes
        try {
          const res = await sendRide(body);
          Unsent.drop(uid, body.client_id); sent++; this.letGo(body.client_id);
          if (mine()) {
            const waited = $('#btnSendAgain'); // the results said it was not there: a guest's just sent had no such word
            this.shown(res, this.onScreen.ride, this.onScreen.peaks);
            if (waited) { const box = $('#resRec'); box.insertAdjacentHTML('afterbegin', '<p><b>' + t('rec.sentNow') + '</b></p>'); box.classList.remove('hidden'); }
          }
        } catch (e) {
          if (refusedForGood(e)) {
            // listed refused before it is let go: another page, told it went, looks for its refusal first
            Unsent.refuse(uid, body, e.message); Unsent.drop(uid, body.client_id); this.letGo(body.client_id); refused++;
            if (mine()) this.notSaved(e);
            continue;
          }
          if (mine()) this.notSaved(Object.assign(new Error(whyUnsent(e)), { unsent: true, kept: !this.isUnkept(body.client_id) }));
          // offline, or signed out: the rest wait as well; one the site could not take now -- a 5xx for that ride alone
          // -- keeps no other back, as the desktop app's rides (review, cycle 1)
          if (!e.status || e.status === 401) break;
        }
      }
    } finally { this.sending = false; roundOver(); }
    // the history from the site anew: the rides sent, and those it refused listed so (review, cycle 1)
    if (sent || refused) { try { await this.pull(); } catch (e) { return; } if (phase === 'menu') renderMenu(); }
  },
  // a guest's on the web stay in the open page alone, whoever's computer it is (the maintainer, 2026-12-28)
  save() { store.set('records', Guest.here() ? null : this.data); return Promise.resolve(); },
  best(routeId) { const r = this.data && this.data.routes[routeId]; return r && r.time ? r.time : null; },
  // The ride's time on its route, kept among the route's own: the whole of it ridden once from its start, in a wind of
  // ROUTE_TIME_WIND_MS at the most
  // -- the best of the ride's whole laps, each from the route's own line (js/ride.js; the maintainer, 2026-12-13: a
  // route ridden in free rides alone read "not ridden yet"; 2026-12-14: every whole lap counts). A top speed is still
  // air's alone (add); a ride with no whole lap has none (ride.routeTime null). The news it makes go
  // to `news`; returns the route's record before the ride.
  onRoute(ride, news) {
    const D = this.data, prev = D.routes[ride.route], rr = prev ? Object.assign({}, prev) : { attempts: 0 };
    const took = ride.wind && ride.wind.ms > ROUTE_TIME_WIND_MS ? null : ride.routeTime;
    if (took != null) {
      // the route's attempts, as the site counts them: every whole lap of the rides with a time on it, a ride that
      // names no laps counting for one
      rr.attempts = (rr.attempts || 0) + Math.max(1, ride.routeLaps || 0);
      if (!prev || !prev.time || took < prev.time) {
        news.push(prev && prev.time ? t('rec.bestFaster', { t: fmtTime(took), d: fmtTime(prev.time - took) }) : t('rec.first', { t: fmtTime(took) }));
        Object.assign(rr, { time: took, date: ride.date, char: ride.char, demo: ride.demo, place: ride.place, of: ride.of });
      }
      // the route's best average power and speed from a ride with a time on it, as the site counts them (records.route_bests)
      if (!ride.demo && ride.avgPower > (rr.avgPower || 0)) { if (prev && prev.avgPower) news.push(t('rec.avgPower', { w: ride.avgPower })); rr.avgPower = ride.avgPower; }
      if (ride.avgSpeed > (rr.avgSpeed || 0)) rr.avgSpeed = ride.avgSpeed;
    }
    D.routes[ride.route] = rr;
    return prev;
  },
  add(ride, powerLog) {
    const D = this.data, news = [], now = ride.date;
    const prev = this.onRoute(ride, news);
    if (!ride.demo) {
      PEAKS.forEach(([k, sec, label]) => {
        if (powerLog.length < sec) return;
        let sum = 0, best = 0; for (let i = 0; i < powerLog.length; i++) { sum += powerLog[i]; if (i >= sec) sum -= powerLog[i - sec]; if (i >= sec - 1) best = Math.max(best, sum / sec); }
        best = Math.round(best); const old = D.peaks[k];
        if (best > 0 && (!old || best > old.w)) { D.peaks[k] = { w: best, date: now, route: ride.route, est: !ride.real }; news.push(t('rec.peak', { d: label, w: best }) + (ride.real ? '' : t('rec.est'))); }
      });
    }
    if (!ride.demo && !ride.wind && (!D.maxSpeed || ride.maxSpeed > D.maxSpeed.v)) { D.maxSpeed = { v: ride.maxSpeed, date: now, route: ride.route }; if (D.totals.rides) news.push(t('rec.maxSpeed', { v: fmt1(ride.maxSpeed) })); }
    countRide(D.totals, ride);
    D.history.unshift(ride); D.history = D.history.slice(0, 30);
    this.save(); this.push(ride, powerLog);
    return { news, prev };
  },
  reset() { this.data = this.empty(); ROUTES.forEach(r => store.set('pb:' + r.id, null)); return this.save(); }
};
// a demo ride's kilometres were not ridden: listed, never counted in the totals, as the site counts a member's
// (trainer/records.py; the maintainer, 2026-12-09)
function countRide(T, ride) {
  const cool = ride.cool || { time: 0, m: 0, gain: 0 }; // a race's, in the totals as on the site
  if (!ride.demo) { T.rides++; T.dist += ride.dist + cool.m / 1000; T.gain += ride.gain + cool.gain; T.time += ride.time + cool.time; }
}
// what a group ride was, as its card named it: a ride or a workout together, a time trial or a group race
const heldOf = (kind, mode) => !kind ? undefined : kind === 'ride' || kind === 'plan' ? kind : mode === 'itt' ? 'itt' : 'group';
// what a ride was, before its route in the history: a workout, a free ride, its group's kind; a race alone says nothing
const histKind = h => h.held === 'plan' ? t('hist.groupPlan') : h.kind === 'plan' ? t('hist.plan') : h.kind === 'free' ? t('hist.free') : h.held === 'ride' ? t('hist.ride')
  : h.held === 'itt' ? t('hist.itt') : h.held === 'group' ? t('hist.group') : '';
const routeName = id => (ROUTES.find(r => r.id === id) || { name: id }).name;
// a group race in the language of the page when the page knows its route, else as its host named it
const routeTitle = g => ROUTES.some(r => r.id === g.route) ? routeName(g.route) : (g.route_name || g.route);
// a race's cool-down in kilometres, or nothing for a ride with none
const coolKm = h => (h.cool && Math.round(h.cool.m / 100) ? fmt1(h.cool.m / 1000) + ' ' + t('u.km') : '');
// a ride's line in a list of them: its day, what and where it was, its time, speed and power
const rideLine = h => '<li><span>' + fmtDate(h.date) + '</span><span>' + histKind(h) + routeName(h.route) + (h.of > 1 ? t('hist.place', { p: h.place, n: h.of }) : '') + (h.demo ? t('rec.demo') : '') + (h.wind ? t('wind.mark') : '') + (h.startM ? ', ' + t('sum.startKm', { km: kmWords(h.startM) }) : '') + (h.finishM != null ? ', ' + t('sum.finishKm', { km: kmWords(h.finishM) }) : '') + (coolKm(h) ? ', ' + t('role.cooldown') + ' ' + coolKm(h) : '') + (h.waiting ? t('hist.waiting') : '') + (h.refused ? t('hist.refused', { why: escapeHTML(h.refused) }) : '') + '</span><span>' + fmtTime(h.time) + '<small>' + fmt1(h.avgSpeed) + ' ' + t('u.kmh') + ', ' + h.avgPower + ' ' + t('u.w') + '</small></span></li>';
function renderRecords() {
  const D = Records.data, T = D.totals;
  $('#recSync').textContent = Records.synced ? t('records.synced') : (Guest.here() ? Guest.notIn() + t('records.guest') : t('records.local')) + ' ' + Site.guestWords(t('records.signIn'));
  if (!Records.synced && Records.loginUrl) $('#recSync').append(' ', Site.guestLink(document.createElement('a')));
  // the records and progress on Training (FR-712-082); a site from before it, the profile's card
  if (Records.synced && (Records.trainingUrl || Records.accountUrl)) {
    const a = document.createElement('a'); a.target = '_top';
    if (Records.trainingUrl) { a.href = Records.trainingUrl; a.textContent = ' ' + t('rec.toTraining'); } else { a.href = Records.accountUrl + '#virtual-rides'; a.textContent = ' ' + t('openProfile'); }
    $('#recSync').appendChild(a);
  }
  const tile = (v, u) => '<div class="stat"><div class="v">' + v + '</div><div class="u">' + u + '</div></div>';
  $('#recTotals').innerHTML = tile(T.rides, tn('rides', T.rides)) + tile(fmt1(T.dist) + ' ' + t('u.km'), t('rec.totalDist')) + tile(Math.round(T.gain) + ' ' + t('u.m'), t('rec.gain')) + tile(fmtTime(T.time), t('rec.saddle'));
  $('#recPeaks').innerHTML = PEAKS.map(([k, , label]) => { const p = D.peaks[k]; return tile(p ? p.w + ' ' + t('u.w') : '—', label + (p && p.est ? t('rec.estShort') : '')); }).join('') + tile(D.maxSpeed ? fmt1(D.maxSpeed.v) + ' ' + t('u.kmh') : '—', t('rec.topSpeed'));
  $('#recRoutes').innerHTML = ROUTES.filter(r => !r.of || D.routes[r.id]).map(r => { // a ring's other way round once ridden
    const x = D.routes[r.id];
    return '<div class="rrow"><div><b>' + r.name + '</b><small>' + (x && x.time ? fmtDate(x.date) + (x.demo ? t('rec.demo') : '') + t('rec.attempts', { n: x.attempts }) : t('rec.notYet')) + '</small></div><div class="rv">' + (x && x.time ? fmtTime(x.time) : '—') + (x && x.avgPower ? '<small>' + t('rec.avgW', { w: x.avgPower }) + '</small>' : '') + '</div></div>';
  }).join('');
  $('#recHist').innerHTML = D.history.length ? D.history.slice(0, 12).map(rideLine).join('') : '<li class="empty">' + t('hist.empty') + '</li>';
  const rb = $('#btnRecReset'); rb.textContent = t('records.reset'); rb.dataset.armed = ''; rb.classList.toggle('hidden', !!Records.synced);
}
