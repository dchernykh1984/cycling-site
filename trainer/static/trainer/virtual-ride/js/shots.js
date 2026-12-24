'use strict';
/* ---------------- Snapshots (the maintainer, 2026-12-16) ---------------- */
// The camera button and P take a snapshot at once, the ride going on: the screen as it is -- the scene and everything
// over it in the ride, the profile, the map, the plates, the Strava plate, the plan. A flash says so and the button
// counts them; they wait for the ride's results, where each is saved as a file and all of them into a folder. The
// desktop app photographs its own window (desktop.capture); a browser lets no page do that, so the web page draws
// itself into a picture (html2canvas-pro, loaded with the first snapshot of a visit). Strava takes no pictures from
// apps but its partners': the results say to add them there by hand.
const SHOTS_MAX = 30; // each 0.5 to 2 MB, kept in memory until the results
// the flash's length (virtual-ride.css shot-flash): the next snapshot waits it out -- the app's picture is the window as
// it is drawn, and a second one taken at once was washed white by the first one's flash (review, 2026-12-16)
const FLASH_MS = 350;
// a web page's picture that never comes -- its copy's fonts or pictures never loaded -- is given up: the next press
// tries again (review, 2026-12-16)
const PICTURE_MS = 20000;
const Shots = { list: [], busy: false, saving: false, first: 0 };
const PAINTER_SRC = 'vendor/html2canvas-pro/2.6.6/html2canvas-pro.min.js';
// what a picture of the page leaves out: the flash, and what a ride hides -- the menu, the loading screen and the
// windows, whose copies took most of a picture's time
const UNDRAWN = new Set(['flash', 'menu', 'loading', 'pauseM', 'antM', 'zeroM', 'ftpM', 'recM', 'resM']);
let painter = null;

// a snapshot is taken in a ride, its windows closed: the pause's and the results' are not the ride
function canSnap() {
  return (phase === 'race' || phase === 'countdown') && !!world && $('#pauseM').classList.contains('hidden') && $('#resM').classList.contains('hidden');
}
function loadPainter() {
  if (!painter) painter = new Promise((done, fail) => {
    const s = document.createElement('script');
    s.src = PAINTER_SRC; s.onload = () => (window.html2canvas ? done(window.html2canvas) : fail(new Error('html2canvas'))); s.onerror = fail;
    document.head.append(s);
  }).catch(e => { painter = null; throw e; }); // a load that failed is tried again with the next snapshot
  return painter;
}
// The copy the painter draws from, put as it can draw it: it knows no slider -- the demo's power came out a white box,
// the volume beside the ride's buttons would --
// and sets each figure as wide as itself where the page has them all alike, "0:06" running into the word after it
function forPainter(doc) {
  doc.head.insertAdjacentHTML('beforeend', '<style>*{font-variant-numeric:normal!important}</style>');
  ['demoP', 'musicVol'].forEach(id => {
    const slider = doc.getElementById(id);
    if (!slider) return; // a phone's volume is in the menu, which is not drawn
    const at = slider.value / slider.max;
    slider.insertAdjacentHTML('afterend', '<div style="position:relative;flex:1;height:' + slider.offsetHeight + 'px;margin:2px 0;background:linear-gradient(90deg,var(--apple) '
      + 100 * at + '%,#E3E7EC ' + 100 * at + '%) center/100% 6px no-repeat"><i style="position:absolute;top:calc(50% - 8px);left:calc((100% - 16px) * '
      + at + ');width:16px;height:16px;border-radius:50%;background:var(--apple)"></i></div>');
    slider.remove();
  });
  void doc.body.offsetWidth; // laid out, the copy asks for its fonts; Safari drew it before they came, letters over letters
  return doc.fonts.ready;
}
// the web page as it is, in one JPEG: the scene's canvas keeps its frame (preserveDrawingBuffer), the rest is drawn
async function pagePicture() {
  const draw = await loadPainter();
  const drawn = draw(document.body, { backgroundColor: '#0b1118', logging: false, useCORS: true, scale: Math.min(window.devicePixelRatio || 1, 2), ignoreElements: el => UNDRAWN.has(el.id), onclone: forPainter });
  const canvas = await Promise.race([drawn, new Promise((_, fail) => setTimeout(() => fail(new Error('no picture in time')), PICTURE_MS))]);
  return new Promise(done => canvas.toBlob(done, 'image/jpeg', 0.92));
}
async function snapshot() {
  if (!canSnap() || Shots.busy) return;
  if (Shots.list.length >= SHOTS_MAX) { toast(t('shots.full', { n: SHOTS_MAX })); return; }
  Shots.busy = true;
  try {
    const blob = window.desktop ? new Blob([await window.desktop.capture()], { type: 'image/jpeg' }) : await pagePicture();
    if (!blob || !blob.size) throw new Error('no picture');
    if (!Shots.list.length) Shots.first = Date.now();
    Shots.list.push({ blob, url: URL.createObjectURL(blob) });
    const f = $('#flash'); f.classList.remove('on'); void f.offsetWidth; f.classList.add('on'); // after the picture: not in it
    soundEvent('shot'); // and its shutter, heard after it too
    renderShots();
    await new Promise(done => setTimeout(done, FLASH_MS));
  } catch (e) {
    toast(t('shots.failed'));
  } finally {
    Shots.busy = false;
  }
}
function shotsClear() {
  Shots.list.forEach(s => URL.revokeObjectURL(s.url));
  Shots.list = []; Shots.first = 0; $('#shotsSaid').textContent = '';
  renderShots();
}
// a snapshot's file: the ride's own name, as its TCX's (strava.js rideFileName), and its number
function shotName(i) {
  const start = rideFile ? rideFile.end - rideFile.points[rideFile.points.length - 1][0] * 1000 : Shots.first;
  const route = rideFile ? rideFile.route : world ? world.route.id : 'ride';
  return rideFileName(route, start).replace(/\.tcx$/, '-' + String(i + 1).padStart(2, '0') + '.jpg');
}
// the words that Strava takes none of them: with them, where the results say the ride goes to Strava
function shotsStravaHint() { $('#shotsStrava').classList.toggle('hidden', !Shots.list.length || $('#resStrava').classList.contains('hidden')); }
// the camera button's count, and the results' row of them
function renderShots() {
  const n = Shots.list.length;
  $('#shotsN').textContent = n ? String(n) : '';
  $('#btnPhoto').setAttribute('aria-label', n ? t('shots.taken', { n }) : t('shots.take'));
  $('#resShots').classList.toggle('hidden', !n);
  shotsStravaHint();
  const list = $('#shotList');
  list.textContent = '';
  Shots.list.forEach((s, i) => {
    const li = document.createElement('li'), img = document.createElement('img'), b = document.createElement('button');
    img.src = s.url; img.alt = t('shots.alt', { n: i + 1 });
    b.className = 'btn'; b.type = 'button'; b.textContent = t('shots.save'); b.onclick = () => shotDownload(s.blob, shotName(i));
    li.append(img, b); list.append(li);
  });
}
// one of them as a download: the browser's, or in the app the system's own "save as" window; a link of its own, let go
// once the browser has it, as a ride's TCX's (strava.js rideFileSave)
function shotDownload(blob, name) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
// all of them into a folder: in the app one it asks for; in a browser that has a folder's choice (Chrome, Edge) the
// one chosen; else one by one into the browser's downloads (the maintainer, 2026-12-16)
// One save at a time, of the snapshots and names of its press: a second press saved them all twice, and Again pressed
// in the middle had it go on with the next ride's (review, 2026-12-16)
async function shotsSaveAll() {
  if (Shots.saving || !Shots.list.length) return;
  const shots = Shots.list.map((s, i) => ({ blob: s.blob, name: shotName(i) })), n = shots.length, said = $('#shotsSaid'), btn = $('#btnShotsAll');
  Shots.saving = true; btn.disabled = true;
  try {
    if (window.desktop) {
      const r = await window.desktop.saveShots(await Promise.all(shots.map(async s => ({ name: s.name, bytes: new Uint8Array(await s.blob.arrayBuffer()) }))));
      if (!r || r.cancelled) return;
      if (r.saved !== n) throw new Error(r.error || 'not saved');
    } else if (window.showDirectoryPicker) {
      let dir;
      try { dir = await window.showDirectoryPicker({ id: 'virtual-ride-shots', mode: 'readwrite', startIn: 'pictures' }); } catch (e) { return; } // closed
      for (const s of shots) {
        const file = await dir.getFileHandle(await freeShotName(dir, s.name), { create: true }), out = await file.createWritable();
        await out.write(s.blob); await out.close();
      }
    } else {
      for (const s of shots) { shotDownload(s.blob, s.name); await new Promise(done => setTimeout(done, 400)); } // a burst is refused
    }
    said.textContent = t('shots.saved', { n });
  } catch (e) {
    said.textContent = t('shots.failedSave');
  } finally {
    Shots.saving = false; btn.disabled = false;
  }
}
// a name the folder has not got yet: a snapshot saved there before keeps its file
async function freeShotName(dir, name) {
  for (let k = 1; ; k++) {
    const free = k === 1 ? name : name.replace(/\.jpg$/, '-' + k + '.jpg');
    try { await dir.getFileHandle(free); } catch (e) { if (e && e.name === 'NotFoundError') return free; throw e; }
  }
}
$('#btnShotsAll').onclick = shotsSaveAll;
