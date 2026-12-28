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
// file itself from the ride's track -- a TCX, as the site builds one for the services (trainer/strava.py tcx: a lap of
// trackpoints with position, height, power, cadence, pulse) -- so it is there with no account and no network. Offered
// for a ride that has a track and was not ridden in demo mode: the site gives a file of no other either.
const TCX_NS = 'http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2', TPX_NS = 'http://www.garmin.com/xmlschemas/ActivityExtension/v2';
// points as the ride's track keeps them ([t_s, lat, lon, ele_m, distance_m, speed_ms, power_w, cadence_rpm, hr_bpm]),
// endMs when the last of them was ridden, maxSpeedKmh the ride's top speed
function rideTcx(points, endMs, maxSpeedKmh) {
  const last = points[points.length - 1], start = endMs - last[0] * 1000, r1 = v => Math.round(v * 10) / 10;
  const stamp = s => new Date(start + s * 1000).toISOString().replace(/\.\d+Z$/, 'Z');
  const turning = points.some(p => p[7] > 0); // a stop is a cadence of 0 in a ride whose cranks were read
  const track = points.map(([s, lat, lon, ele, dist, v, P, cad, hr]) => '<Trackpoint><Time>' + stamp(s) + '</Time><Position><LatitudeDegrees>' + lat.toFixed(6)
    + '</LatitudeDegrees><LongitudeDegrees>' + lon.toFixed(6) + '</LongitudeDegrees></Position><AltitudeMeters>' + r1(ele) + '</AltitudeMeters><DistanceMeters>' + r1(dist)
    + '</DistanceMeters>' + (hr ? '<HeartRateBpm><Value>' + Math.round(hr) + '</Value></HeartRateBpm>' : '') + (cad || turning ? '<Cadence>' + Math.min(254, Math.round(cad)) + '</Cadence>' : '')
    + '<Extensions><TPX xmlns="' + TPX_NS + '"><Speed>' + v.toFixed(2) + '</Speed><Watts>' + Math.round(P) + '</Watts></TPX></Extensions></Trackpoint>').join('');
  // a kilojoule of work on the pedals is about a kilocalorie burnt
  const kcal = Math.min(65535, Math.round(points.reduce((sum, p) => sum + p[6], 0) / 1000));
  return '<?xml version="1.0" encoding="UTF-8"?><TrainingCenterDatabase xmlns="' + TCX_NS + '"><Activities><Activity Sport="Biking"><Id>' + stamp(0) + '</Id><Lap StartTime="' + stamp(0)
    + '"><TotalTimeSeconds>' + r1(last[0]) + '</TotalTimeSeconds><DistanceMeters>' + r1(last[4]) + '</DistanceMeters><MaximumSpeed>' + (maxSpeedKmh / 3.6).toFixed(2) + '</MaximumSpeed><Calories>' + kcal
    + '</Calories><Intensity>Active</Intensity><TriggerMethod>Manual</TriggerMethod><Track>' + track + '</Track></Lap></Activity></Activities></TrainingCenterDatabase>';
}
// the ride whose results are open: its track as it was saved, when it ended, its top speed and its route
let rideFile = null;
function rideFileOffer(ride) {
  const points = !ride.demo && me && me.track && me.track.length > 1 ? trackToSave() : null;
  rideFile = points && { points, end: Date.now(), maxSpeed: ride.maxSpeed || 0, route: ride.route };
  for (const id of ['#resFile', '#btnRideFile']) $(id).classList.toggle('hidden', !points);
}
// the file's name: the route and when the ride began, by the rider's own clock
function rideFileName(route, startMs) {
  const at = new Date(startMs), two = n => String(n).padStart(2, '0');
  return 'virtual-ride-' + route + '-' + at.getFullYear() + two(at.getMonth() + 1) + two(at.getDate()) + '-' + two(at.getHours()) + two(at.getMinutes()) + '.tcx';
}
function rideFileSave() {
  if (!rideFile) return;
  if (Records.onScreen) Guest.filed.add(Records.onScreen.id); // closing the page loses it no more (js/guest.js)
  const { points, end, maxSpeed, route } = rideFile, a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([rideTcx(points, end, maxSpeed)], { type: 'application/vnd.garmin.tcx+xml' }));
  a.download = rideFileName(route, end - points[points.length - 1][0] * 1000);
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000); // once the browser has it
}
$('#btnRideFile').onclick = rideFileSave;
