'use strict';
/* ---------------- Strava: every finished ride goes there as a virtual ride, once the member allows it ---------------- */
const STRAVA_LOGO = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M15.387 17.944l-2.089-4.116h-3.065L15.387 24l5.15-10.172h-3.066m-7.008-5.599l2.836 5.598h4.172L10.463 0l-7 13.828h4.169"/></svg>';
// on the setup page: an offer to connect Strava, or, once connected, that the rides go there and where to manage it
function renderStravaNote() {
  const el = $('#stravaNote'), who = Records.me, on = !!(who && who.authenticated && who.strava_available);
  el.classList.toggle('hidden', !on); if (!on) return;
  el.textContent = '';
  const text = document.createElement('span'), a = document.createElement('a');
  a.target = '_top';
  if (who.strava_connected) {
    // a connected member's rides all go there: no box (the maintainer, 2026-12-05)
    text.textContent = t('strava.on'); a.href = Records.accountUrl + '#service-strava'; a.textContent = t('strava.manage');
  } else {
    a.className = 'strava-btn'; a.innerHTML = STRAVA_LOGO + '<span>Connect with Strava</span>';
    a.href = langPath(who.strava_connect_url) + '?next=' + encodeURIComponent(topPath());
    text.textContent = t('strava.offer');
  }
  el.append(text, a);
}
// what happened to a saved ride at Strava: processing, an activity to open, why not and another try, or queued
let stravaFor = null; // the ride the results show: a late answer about an earlier one is dropped
// when, in seconds from the save, the page asks Strava how the upload goes: three times, not every two seconds -- each
// answer spends Strava's read limit, which signing in and the live segments share (the maintainer, 2026-12-05)
const STRAVA_CHECKS_S = [5, 15, 30];
// a ride that waits for its service: at the time its limits let it go, else within the site's next round of sending
// another day's -- a day's limit ends at midnight UTC -- with its day (review, 2026-12-06)
const clockOf = iso => {
  const at = new Date(iso), time = { hour: '2-digit', minute: '2-digit' };
  return at.toDateString() === new Date().toDateString() ? at.toLocaleTimeString(LOCALE, time) : dateWords(at, { day: 'numeric', month: 'long', ...time });
};
function stravaShow(rideId, s, tries = 0) {
  if (tries === 0) stravaFor = rideId; else if (stravaFor !== rideId) return;
  const el = $('#resStrava');
  el.classList.toggle('hidden', !s); shotsStravaHint(); if (!s) return;
  el.textContent = '';
  if (s.status === 'queued') { el.textContent = s.resume_at ? t('strava.queuedAt', { t: clockOf(s.resume_at) }) : t('strava.queued'); return; }
  if (s.status === 'done') {
    const a = document.createElement('a'); a.href = s.activity_url; a.target = '_blank'; a.rel = 'noopener'; a.className = 'strava-link'; a.textContent = 'View on Strava';
    el.append(t('strava.done') + ' ', a); return;
  }
  if (s.status === 'failed') {
    const b = document.createElement('button'); b.className = 'btn'; b.type = 'button'; b.textContent = t('strava.retry');
    b.onclick = () => Site.post('/rides/' + rideId + '/strava').then(r => stravaShow(rideId, r)).catch(e => stravaShow(rideId, { status: 'failed', error: e.message }));
    el.append(t('strava.failed', { msg: s.error }) + ' ', b); return;
  }
  // half a minute of asking is enough: past it the page says so instead of seeming to wait for ever
  if (tries >= STRAVA_CHECKS_S.length) { el.textContent = t('strava.later'); return; }
  el.textContent = t('strava.processing');
  const wait = (STRAVA_CHECKS_S[tries] - (STRAVA_CHECKS_S[tries - 1] || 0)) * 1000;
  setTimeout(() => Site.get('/rides/' + rideId + '/strava').then(r => stravaShow(rideId, r, tries + 1)).catch(() => {}), wait);
}

/* ---------------- intervals.icu: connected on the profile with the member's own key (issue #471) ---------------- */
// on the setup page: that rides go there once connected (no box: the maintainer, 2026-12-05), and where to connect it
function renderIntervalsNote() {
  const el = $('#intervalsNote'), who = Records.me, on = !!(who && who.authenticated && who.intervals_available);
  el.classList.toggle('hidden', !on); if (!on) return;
  el.textContent = '';
  const text = document.createElement('span'), a = document.createElement('a');
  a.target = '_top'; a.href = Records.accountUrl + '#service-intervals';
  if (who.intervals_connected) { text.textContent = t('intervals.on'); a.textContent = t('intervals.manage'); }
  else { text.textContent = t('intervals.offer'); a.textContent = t('intervals.connect'); }
  el.append(text, ' ', a);
}
// what happened to a saved ride at intervals.icu: an activity to open, or why not and another try
let intervalsFor = null; // the ride the results show: a late answer about an earlier one is dropped
function intervalsShow(rideId, s) {
  intervalsFor = rideId;
  const el = $('#resIntervals');
  el.classList.toggle('hidden', !s); if (!s) return;
  el.textContent = '';
  if (s.status === 'queued') { el.textContent = s.resume_at ? t('intervals.queuedAt', { t: clockOf(s.resume_at) }) : t('intervals.queued'); return; }
  if (s.status === 'done') {
    const a = document.createElement('a'); a.href = s.activity_url; a.target = '_blank'; a.rel = 'noopener'; a.className = 'strava-link'; a.textContent = t('intervals.view');
    el.append(t('intervals.done') + ' ', a); return;
  }
  const b = document.createElement('button'); b.className = 'btn'; b.type = 'button'; b.textContent = t('intervals.retry');
  // one try at a time: whether intervals.icu drops a second copy of an activity is not documented
  b.onclick = () => { b.disabled = true; Site.post('/rides/' + rideId + '/intervals').then(r => { if (intervalsFor === rideId) intervalsShow(rideId, r); })
    .catch(e => { if (intervalsFor === rideId) intervalsShow(rideId, { status: 'failed', error: e.message }); }); };
  el.append(t('intervals.failed', { msg: s.error }) + ' ', b);
}

/* ---------------- a ride's results: the services not connected yet ---------------- */
// Offered in its results after every ride a service could take (rideFile: none in demo mode nor without a track), the
// app's Guest asked to sign in first -- a guest on the web is beside the ride's file (js/guest.js) --, until connected or
// "Do not show again" -- the guest's and the member's each kept with the settings (the maintainer, 2026-12-26). `sent`:
// the site's answer taking the ride; null till it comes, the offer's room held empty; false: not taken, nothing offered.
// Left out: as it was last. Not to one whose settings have not come yet: theirs may say not to, and a "no" would be lost.
// A service opens in a tab of its own: the results, with the snapshots and the file, stay.
let hintSent = null;
function connectHint(sent = hintSent) {
  hintSent = sent;
  const who = Records.me, guest = !!who && !who.authenticated, member = !!who && who.authenticated, went = sent || {};
  const onStrava = member && (who.strava_connected || !!went.strava), onIcu = member && (who.intervals_connected || !!went.intervals);
  const strava = member && who.strava_available && !onStrava, icu = member && who.intervals_available && !onIcu;
  const on = !!rideFile && (guest ? !!window.desktop && !settings.signInHintOff : sent !== false && (strava || icu) && !settings.servicesHintOff && !Guest.settingsWait());
  $('#resConnect').classList.toggle('hidden', !on); $('#resConnect').classList.toggle('held', !guest && !sent); if (!on) return;
  $('#connectSaid').textContent = guest ? Site.guestWords(t('connect.guest')) : onStrava || onIcu ? t('connect.more', { name: strava ? 'Strava' : 'intervals.icu' }) : t('connect.none');
  $('#connectStrava').classList.toggle('hidden', !strava); $('#connectIcu').classList.toggle('hidden', !icu); $('#connectSignIn').classList.toggle('hidden', !guest);
  if (guest) { Site.guestLink($('#connectSignIn a')); return; }
  $('#connectStrava a').href = langPath(who.strava_connect_url); // and back to its row on the profile's card
  $('#connectIcu a').href = Records.accountUrl + '#service-intervals';
}
$('#connectStrava a').innerHTML = STRAVA_LOGO + '<span>Connect with Strava</span>'; // once: filled anew between a press and its release, it lost the click (review)
$('#btnConnectOff').onclick = () => {
  settings[Records.me.authenticated ? 'servicesHintOff' : 'signInHintOff'] = true; saveSettings();
  $('#resConnect').classList.add('hidden');
};

/* ---------------- the ride as a file: for anyone, a guest too ---------------- */
// (the maintainer, 2026-12-14) "Save to a file" beside the services' words in a ride's results. The page builds the
// file itself from the ride's track, so it is there with no account and no network: the FIT activity the site makes of
// it for the services (trainer/fit.py activity: what the messages and their fields are is told there), one format for
// all of them (the maintainer, 2026-12-29). A change here goes there: a test holds the two together. Offered for a ride
// that has a track and was not ridden in demo mode: the site gives a file of no other either.
const FIT = {
  FILE_ID: 0, SESSION: 18, LAP: 19, RECORD: 20, EVENT: 21, ACTIVITY: 34, HRV: 78, // the messages
  activityFile: 4, development: 255, cycling: 2, virtualActivity: 58,
  timer: 0, sessionEvent: 8, lapEvent: 9, activityEvent: 26, frontGear: 42, rearGear: 43, start: 0, stop: 1, marker: 3, stopAll: 4,
  enum: [0x00, 1], u8: [0x02, 1], u16: [0x84, 2], s32: [0x85, 4], u32: [0x86, 4], u32z: [0x8C, 4], // the base types: code, bytes
  epochS: 631065600, semicircles: 2 ** 31 / 180, rrs: 5, noRr: 0xFFFF
};
function fitCrc(bytes) {
  let crc = 0;
  for (const b of bytes) { crc ^= b; for (let bit = 0; bit < 8; bit++) crc = crc & 1 ? (crc >> 1) ^ 0xA001 : crc >> 1; }
  return crc;
}
// points as the ride's track keeps them ([t_s, lat, lon, ele_m, distance_m, speed_ms, power_w, cadence_rpm, hr_bpm], then
// with a shifter its gear: [front, its teeth, rear, its teeth]), rr the RR intervals in ms, end when the ride ended,
// seconds and metres its own, maxSpeed in km/h, avgPower in watts, gain the metres climbed
function rideFit({ points, rr = [], end, seconds = 0, metres = 0, maxSpeed = 0, avgPower = 0, gain = 0 }) {
  const { enum: ENUM, u8, u16, s32, u32, u32z } = FIT, body = [], last = points[points.length - 1]; let shape = '';
  const put = (to, v, size) => { for (let i = 0; i < size; i++) to.push((v >> 8 * i) & 255); };
  // a value as its field holds it, or none when it does not fit
  const fits = (v, type) => { const n = Math.round(v); return n >= 0 && n < 256 ** type[1] - 1 ? n : null; };
  // a message with its fields, [number, type, value or a list of them]: one without a value is left out, and the shape
  // is told again whenever it changes
  const say = (message, fields) => {
    const given = fields.filter(f => f[2] != null), told = given.flatMap(([n, [code, size], v]) => [n, size * [v].flat().length, code]);
    if (shape !== message + ':' + told) { shape = message + ':' + told; body.push(0x40, 0, 0, message, 0, given.length, ...told); }
    body.push(0);
    for (const [, [, size], v] of given) for (const one of [v].flat()) put(body, one, size);
  };
  // the ride's time and distance, or its track's where that runs on past them: a race's cool-down (fit.py ridden)
  const lasted = Math.max(seconds, last[0]), far = Math.max(metres, last[4]);
  const at = s => Math.floor((end - Math.round((lasted - s) * 1000)) / 1000) - FIT.epochS, start = at(0);
  say(FIT.FILE_ID, [[0, ENUM, FIT.activityFile], [1, u16, FIT.development], [2, u16, 1], [3, u32z, 1], [4, u32, start]]);
  say(FIT.EVENT, [[253, u32, start], [0, ENUM, FIT.timer], [1, ENUM, FIT.start]]);
  const turning = points.some(p => p[7] > 0); // a stop is a cadence of 0 in a ride whose cranks were read
  let known = null, sec = 0; // the gear after the last change; the last point's second
  for (const [t, lat, lon, ele, dist, v, P, cad, hr, ...gear] of points) {
    sec = at(t) > sec ? at(t) : at(t) + 1; // each its own: of two a hair under a second apart both had one, the next none
    if (gear[0] || gear[2]) {
      const was = known || [0, 0, 0, 0], now = [...(gear[0] ? gear : was).slice(0, 2), ...(gear[2] ? gear : was).slice(2, 4)];
      const shift = side => say(FIT.EVENT, [[253, u32, sec], [0, ENUM, side], [1, ENUM, FIT.marker], [3, u32, now[2] | now[3] << 8 | now[0] << 16 | now[1] << 24]]);
      if (now[0] !== was[0] && (known || !now[2])) shift(FIT.frontGear);
      if (now[2] !== was[2]) shift(FIT.rearGear);
      known = now;
    }
    say(FIT.RECORD, [[253, u32, sec], [0, s32, Math.round(lat * FIT.semicircles)], [1, s32, Math.round(lon * FIT.semicircles)], [2, u16, fits((ele + 500) * 5, u16)],
      [3, u8, hr ? fits(hr, u8) : null], [4, u8, cad || turning ? fits(cad, u8) : null], [5, u32, fits(dist * 100, u32)], [6, u16, fits(v * 1000, u16)], [7, u16, fits(P, u16)]]);
  }
  for (let i = 0; i < rr.length; i += FIT.rrs) say(FIT.HRV, [[0, u16, Array.from({ length: FIT.rrs }, (_, k) => fits(rr[i + k], u16) || FIT.noRr)]]);
  const stop = Math.max(at(lasted), sec);
  say(FIT.EVENT, [[253, u32, stop], [0, ENUM, FIT.timer], [1, ENUM, FIT.stopAll]]);
  const took = fits(lasted * 1000, u32), pulses = points.map(p => p[8]).filter(Boolean), top = fits(maxSpeed / 3.6 * 1000, u16);
  // a kilojoule of work on the pedals is about a kilocalorie burnt
  const sums = [[253, u32, stop], [2, u32, start], [7, u32, took], [8, u32, took], [9, u32, fits(far * 100, u32)], [11, u16, fits(points.reduce((sum, p) => sum + p[6], 0) / 1000, u16)]];
  say(FIT.LAP, [...sums, [0, ENUM, FIT.lapEvent], [1, ENUM, FIT.stop], [14, u16, top], [25, ENUM, FIT.cycling], [39, ENUM, FIT.virtualActivity]]);
  say(FIT.SESSION, [...sums, [0, ENUM, FIT.sessionEvent], [1, ENUM, FIT.stop], [5, ENUM, FIT.cycling], [6, ENUM, FIT.virtualActivity], [15, u16, top],
    [16, u8, pulses.length ? fits(pulses.reduce((sum, p) => sum + p, 0) / pulses.length, u8) : null], [17, u8, pulses.length ? fits(pulses.reduce((a, b) => Math.max(a, b)), u8) : null],
    [20, u16, avgPower ? fits(avgPower, u16) : null], [22, u16, fits(gain, u16)], [25, u16, 0], [26, u16, 1]]);
  say(FIT.ACTIVITY, [[253, u32, stop], [0, u32, took], [1, u16, 1], [2, ENUM, 0], [3, ENUM, FIT.activityEvent], [4, ENUM, FIT.stop]]);
  const file = [14, 0x20]; put(file, 2132, 2); put(file, body.length, 4); file.push(...[...'.FIT'].map(c => c.charCodeAt(0)));
  put(file, fitCrc(file), 2);
  const whole = file.concat(body); put(whole, fitCrc(whole), 2);
  return new Uint8Array(whole);
}
// the ride whose results are open: what its file is made of (rideFit) and its route
let rideFile = null;
function rideFileOffer(ride) {
  const points = !ride.demo && me && me.track && me.track.length > 1 ? trackToSave() : null, cool = ride.cool || { time: 0, gain: 0 };
  // a race's average power and climb are the race's alone: the file's take in its cool-down, as its time does (fit.py)
  const avgPower = points && cool.time ? Math.round(points.reduce((sum, p) => sum + p[6], 0) / points.length) : ride.avgPower;
  rideFile = points && { points, rr: me.rr, end: Date.now(), seconds: ride.time, metres: ride.dist * 1000, maxSpeed: ride.maxSpeed, avgPower, gain: ride.gain + cool.gain, route: ride.route };
  for (const id of ['#resFile', '#btnRideFile']) $(id).classList.toggle('hidden', !points);
}
// the file's name, or a snapshot's of the ride: the route, when the ride began by the rider's own clock, and its tail
function rideFileName(route, startMs, tail) {
  const at = new Date(startMs), two = n => String(n).padStart(2, '0');
  return 'virtual-ride-' + route + '-' + at.getFullYear() + two(at.getMonth() + 1) + two(at.getDate()) + '-' + two(at.getHours()) + two(at.getMinutes()) + tail;
}
function rideFileSave() {
  if (!rideFile) return;
  if (Records.onScreen) Guest.filed.add(Records.onScreen.id); // closing the page loses it no more (js/guest.js)
  const { points, end, route } = rideFile, a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([rideFit(rideFile)], { type: 'application/octet-stream' }));
  a.download = rideFileName(route, end - points[points.length - 1][0] * 1000, '.fit');
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000); // once the browser has it
}
$('#btnRideFile').onclick = rideFileSave;
