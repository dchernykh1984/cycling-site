'use strict';
/* ---------------- Watching another rider through their eyes (specs/715-watching-riders) ----------------
   The site names, of each rider beside a member (/presence), whether the member may watch them: an event's author its
   ride's riders, a ride's host theirs, an admin anyone. Such a rider's row in the table of riders nearby is a button:
   pressed, the camera, the HUD and what is counted from the rider -- the riders drawn, the name tags, the sounds of the
   place -- are that rider's, the "rider in view", while the watcher's own ride goes on as it was, its controls put
   away (the maintainer, 2026-12-22: "watching only"). A line under the figures says whom, with "Back to me"; the
   watcher's own row goes back too, and so does the watched rider going -- their state not come for WATCH_LOST_S, grey,
   gone from the road -- or the watcher's own ride ending. */
const WATCH_LOST_S = 6;
const Watch = {
  who: null, // the remote rider watched (a record of `bots`), or null
  start(b) {
    if (!b || !b.remote || !b.watchable || b === this.who) return;
    ghostLook(this.who, true); ghostLook(b, false);
    this.who = b;
    $('#watchWho').textContent = t('watch.who', { name: b.name });
    this.shown(true);
  },
  // back to the watcher's own rider; `lost`: the watched one went, and the page says so
  stop(lost) {
    const b = this.who;
    if (!b) return;
    this.who = null;
    ghostLook(b, true);
    this.shown(false);
    updateModeUI(); // the power's unit as the watcher's own devices give it: demo, measured or reckoned
    // the own figures' means over the last seconds begun anew: they took no figure while another's were shown, and the
    // last one from before watching stood for the whole time watched (review; js/bluetooth.js Shown)
    Shown.past.clear();
    if (lost) toast(t('watch.lost', { name: b.name }), 4);
  },
  // the HUD as the rider in view's, the camera put on them at once: a cut, not a flight across the route
  shown(on) {
    $('#hud').classList.toggle('watching', on); $('#watchBar').classList.toggle('hidden', !on);
    cam.from = null; cam.init = false; cam.cinit = false;
  },
  // each time the HUD is drawn: a ride over; a watched rider whose state stopped coming, turned grey or gone, said so --
  // asked first: the site names a grey rider not to be watched too, and the word went unsaid (review); then one the site
  // no longer lets the member watch -- asked at each answer, not at the press alone (review)
  check() {
    const b = this.who;
    if (!b) return;
    if (phase !== 'race' && phase !== 'countdown') { this.stop(false); return; }
    if (!bots.includes(b) || b.away || (performance.now() - b.sampleT) / 1000 > WATCH_LOST_S) { this.stop(true); return; }
    if (!b.watchable) this.stop(false);
  },
};
// A time trial's others drawn as ghosts (js/group-ride.js ghostModel): the one watched is drawn whole while watched, as
// one's own figure is -- through their eyes they are the rider, and see-through before the camera they read as nobody
// (review); back to a ghost as watching ends
function ghostLook(b, ghost) {
  const m = b && b.ghost && riderModels.get(b);
  if (!m) return;
  m.g.traverse(o => {
    if (!o.isMesh) return;
    o.material.transparent = ghost; o.material.opacity = ghost ? GHOST_OPACITY : 1; o.material.depthWrite = !ghost; o.material.needsUpdate = true;
  });
}
// the rider the camera rides with and the HUD shows: the one watched, else the page's own
const inView = () => Watch.who || me;
// their figure: what the desktop app lays round the rider -- the sun's shadows, the far ridges' shade -- is laid round
// it (desktop/page/post.js, farsun.js); round one's own, the scene round the rider watched had no shadows (review)
const figureInView = () => (Watch.who && riderModels.get(Watch.who)) || playerAvatar;
// A row of the table pressed (js/hud.js drawBoard): a rider the member may watch, or their own row while watching
function pressRow(uid) {
  if (uid === 'me') Watch.stop(false);
  else Watch.start(bots.find(b => b.remote && String(b.uid) === uid));
}
// By the pointer: the rider the press began on, as it is let go anywhere over the table -- the rows are sorted anew ten
// times a second, and the row let go of may hold another rider by then (review), or no button at all, the press lost
// (review). It leaves no focus on the row: Space pauses the ride (js/events.js), and on a focused row it pressed it again
let pressedOn = null;
$('#boardList').addEventListener('pointerdown', e => {
  const row = e.button === 0 && e.target.closest('button[data-uid]');
  pressedOn = row ? row.dataset.uid : null;
});
// the row a press began on keeps no focus, whatever became of the press: let go off the table it stayed in focus, and
// Space, the pause, pressed it (review)
const unfocusRows = () => { const held = document.activeElement; if (held && held.closest && held.closest('#boardList')) held.blur(); };
// heard on the page: a row become one to read lets the pointer through to the scene, where the press was let go
document.addEventListener('pointerup', e => {
  const uid = pressedOn;
  pressedOn = null;
  if (uid == null) return;
  unfocusRows();
  if (e.button !== 0) return;
  const box = $('#board').getBoundingClientRect();
  if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) return; // let go off it
  pressRow(uid);
});
// a touch the browser took for a pan is no press: kept, a later letting go over the table watched its rider (review)
document.addEventListener('pointercancel', () => { if (pressedOn == null) return; pressedOn = null; unfocusRows(); });
// By the keyboard -- a click no pointer made: the row in focus, and the focus led on after it (keyedOn)
$('#boardList').addEventListener('click', e => {
  const row = e.target.closest('button[data-uid]');
  if (!row || e.detail) return;
  const was = Watch.who;
  pressRow(row.dataset.uid);
  keyedOn(was);
});
$('#watchBack').addEventListener('click', e => {
  const was = Watch.who;
  if (e.detail) e.currentTarget.blur();
  Watch.stop(false);
  if (!e.detail) keyedOn(was);
});
// A press by the keyboard leaves the focus where the next one is (review): on "Back to me" once watching; once back, on
// the row of the rider watched, a button again -- the table drawn at once for it. The row pressed became a row to read
// and "Back to me" was put away: the focus fell to the page each time
function keyedOn(was) {
  if (Watch.who) { $('#watchBack').focus(); return; }
  drawBoard(MP.lastInp || readInput());
  const row = was && $('#boardList button[data-uid="' + was.uid + '"]');
  if (row) row.focus();
}
