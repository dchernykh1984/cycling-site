'use strict';
/* ---------------- События ---------------- */
$('#btnConnect').onclick = () => Sensors.add();
// ANT+ beside it where the browser opens USB devices for sites: Chrome and Edge on a computer or Android (the
// maintainer, 2026-12-06: two ways, two buttons)
$('#btnAnt').classList.toggle('hidden', !Ant.supported()); $('.connect').classList.toggle('two', Ant.supported());
$('#btnAnt').onclick = () => Ant.choose();
$('#btnAntClose').onclick = () => Ant.closeChooser();
// the search for the remembered devices not connected: in the menu every one, on the pause and under the ride's
// figures the ones the page keeps trying
$('#btnFind').onclick = () => Sensors.find();
['#btnFindPause', '#hudFind'].forEach(id => { $(id).onclick = () => Sensors.find(true); });
$('#btAuto').onchange = e => Sensors.setAuto(e.target.checked);
// "Record HRV", kept with the settings and so with the account
$('#hrvOn').addEventListener('change', e => { settings.hrv = e.target.checked; saveSettings(); });
$('#routeWay').addEventListener('change', readRouteWay);
$('#startFrom').addEventListener('change', readStartAt);
// a page closed in the middle of a ride: where it was, for the next one to start there; and any change not sent yet
// goes to the account as the page closes
addEventListener('pagehide', () => { if (phase === 'race' || phase === 'done') rememberEnd(); SettingsSync.flush(); });
$('#startKm').addEventListener('input', readStartAt);
$('#startPoint').addEventListener('change', readStartAt);
$('#finishAt').addEventListener('change', readFinishAt);
$('#finishKm').addEventListener('input', readFinishAt);
$('#finishPoint').addEventListener('change', readFinishAt);
$('#btnStart').onclick = async () => {
  // the ride or race the page's link named, or the member's own within the hour: ridden as its card's button rides it --
  // a workout together weighs its own workout there (mpEnter): its one for all needs none of the rider's, its FTP asked
  const g = mpStartTarget(); if (g) { MP.started.delete(g.id); mpJoinEnter(g); return; }
  // a workout picked from intervals.icu that has not loaded: the line under the list says why, and nothing starts
  if (settings.mode === 'plan' && planWaits()) { Folds.show($('#plIcuInfo')); $('#plIcuInfo').scrollIntoView({ block: 'center' }); return; }
  groupRide = null; startRace();
};
$('#mpCreate').onclick = mpCreateGroup;
document.querySelectorAll('#menu .fold').forEach(b => { b.onclick = () => Folds.toggle(b.dataset.fold); });
// the rider's kit: its button opens and closes the list, a tap on the preview opens it
$('#kitBtn').onclick = () => toggleKits();
COLOUR_PARTS.forEach(part => { $('#' + part + 'Btn').onclick = () => toggleColours(part); });
$('#charPrev').addEventListener('click', () => toggleKits(true));
// the calendar box as the member left it last time, kept with the settings and so with the account; the mode's
// checkpoints follow it, an event's race riding several laps (mpLaps)
$('#mpEvent').addEventListener('change', e => { settings.mpEvent = e.target.checked; saveSettings(); inPlace(renderStartSum); });
// the desktop app's graphics: kept by the app for this computer, the page drawn anew with them
$('#quality').addEventListener('change', e => { if (window.desktop) window.desktop.setQuality(e.target.value); });
// the Discord box, kept with the settings and so with the account
$('#mpDiscord').addEventListener('change', e => { settings.discordRoom = e.target.checked; saveSettings(); });
$('#mpDelay').addEventListener('change', () => { renderWhen(); renderMP(); });
$('#mpRaceMode').addEventListener('change', renderRaceOpts);
$('#mpRaceDraft').addEventListener('change', renderRaceOpts); // categories riding apart need no gap between their starts
// a race's seconds are written back as the race will have them (js/group-ride.js mpRace)
['#mpRaceGap', '#mpRaceInterval'].forEach(id => $(id).addEventListener('change', () => { $(id).value = inRange(id, Math.round(+$(id).value || +$(id).defaultValue)); }));
// a workout together's workout -- each rider's own, or one for all -- kept with the settings
// block 2's list drawn again with it: a workout by an FTP the creator has not may be picked for all (renderIcu draws block 3 too)
$('#mpPlanFor').addEventListener('change', e => { settings.mpPlanFor = e.target.value; saveSettings(); renderIcu(); renderMP(); });
renderWhen(); // a browser may bring a chosen date and time back with the page
// когда шрифт загрузится, перерисовываем форму, чтобы надпись была нужным шрифтом
try { document.fonts && document.fonts.ready.then(() => { if (!renderer) return; setPlayerChar(settings.char); setPreview(settings.char); }); } catch (e) {} // no 3D on this device: the page already said so
$('#btnRecords').onclick = () => { renderRecords(); $('#recM').classList.remove('hidden'); };
$('#btnRecClose').onclick = () => $('#recM').classList.add('hidden');
// closed by a click beside it too, on the dimmed page round the card (the maintainer, 2026-12-13) -- one that began
// there: words selected on the card with the pointer let go outside it close nothing
{
  const records = $('#recM'); let began = null;
  records.addEventListener('pointerdown', e => { began = e.target; });
  records.addEventListener('click', e => { if (e.target === records && began === records) records.classList.add('hidden'); });
}
$('#btnRecReset').onclick = e => { const b = e.currentTarget; if (!b.dataset.armed) { b.dataset.armed = '1'; b.textContent = t('records.resetSure'); return; } Records.reset(); renderRecords(); renderMenu(); };
['#circ', '#wheelRoad', '#wheelRim', '#wheelInch', '#wheelMm', '#trainer', '#cadSpeed', '#bikeType', '#bikeKg', '#height', '#mass', '#bots', '#level', '#difficulty', '#hrmax', '#view'].forEach(id => $(id).addEventListener('change', () => { readSettings(); renderStartSum();
    if (id === '#circ' || id.startsWith('#wheel')) renderWheel();
    if (id === '#bikeKg') $('#bikeKg').value = settings.bikeKg;
    if (id === '#hrmax') $('#hrmax').value = hrmaxGiven() ? settings.hrmax : '';
    if (id === '#bikeType') nameBikes();
    if (id === '#height' || id === '#mass' || id === '#bikeType' || id === '#bikeKg') { if (id === '#height' || id === '#mass') $(id).value = id === '#height' ? settings.height : settings.mass; renderBodyHint(); setPlayerChar(settings.char); setPreview(settings.char); renderStartSum(); } if (id === '#view' && phase === 'menu') setView(settings.view, true); updateModeUI(); }));
$('#difficulty').addEventListener('input', renderDifficulty);
// a finger on its way through the page leaves a slider as it stood, whether it goes on to scroll from there or stops the
// page still rolling from the swipe before (this page; the site's own round its frame is not seen from here): Chrome
// moves a slider to where a touch begins, before it knows what for. Drawn on along the slider, it sets it
{
  let stood, stops = false, rolled = -1000;
  document.addEventListener('scroll', e => { rolled = e.timeStamp; }, true);
  document.addEventListener('pointerdown', e => {
    if (e.target.type !== 'range') return;
    stood = e.target.value; stops = e.pointerType === 'touch' && e.timeStamp - rolled < 100;
  });
  document.addEventListener('input', e => { if (stops && e.target.type === 'range') { stops = false; e.target.value = stood; } }, true);
  document.addEventListener('pointerup', () => { stops = false; });
  document.addEventListener('pointercancel', e => { if (e.target.type !== 'range') return; e.target.value = stood; e.target.dispatchEvent(new Event('input', { bubbles: true })); });
}
['#windOn', '#windFrom', '#windMs'].forEach(id => $(id).addEventListener('change', () => { readSettings(); renderWind(); renderStartSum(); }));
$('#segOn').addEventListener('change', () => { readSettings(); renderSegments(); });
$('#segLaps').addEventListener('change', () => { readSettings(); renderSegments(); });
$('#segFields').addEventListener('change', () => readSettings());
// four figures at most: the others turn off and on as one is ticked or unticked (js/board.js)
$('#boardFields').addEventListener('change', () => { readSettings(); renderBoardFields(); });
$('#demoP').addEventListener('input', e => setDemo(+e.target.value));
// the page's one volume is the member's, kept with their settings as their height is (0, silent, for a new one, on the
// web and in the app alike): the menu's music and a ride's sounds (audio/sound.js). It follows the finger, and the sound
// starts on the slider's change too: on a touch screen the finger's release lets a page sound, not the drag. A volume
// kept from before sounds from the page's first touch: a browser lets no page sound sooner
$('#musicVol').value = settings.musicVol || 0;
$('#musicVol').addEventListener('input', () => { settings.musicVol = +$('#musicVol').value || 0; soundStart(); playMusic(); });
$('#musicVol').addEventListener('change', () => { settings.musicVol = +$('#musicVol').value || 0; saveSettings(); soundStart(); playMusic(); });
// let go by the mouse in a ride, it leaves the arrows to the ride: the demo's power, a workout's steps
$('#musicVol').addEventListener('pointerup', e => { if (phase !== 'menu') e.currentTarget.blur(); });
['pointerdown', 'keydown'].forEach(type => document.addEventListener(type, () => { if (phase === 'menu') playMusic(); }, { once: true }));
$('#gUp').onclick = () => { gearR = Math.min(bikeR().length, gearR + 1); updateModeUI(); };
$('#gDown').onclick = () => { gearR = Math.max(1, gearR - 1); updateModeUI(); };
$('#gearV').parentElement.style.pointerEvents = 'auto'; $('#gearV').title = t('plan.chainringTitle');
$('#gearV').onclick = () => { if (shifterTells()) return; gearF = gearF >= bikeF().length ? 1 : gearF + 1; updateModeUI(); };
document.querySelectorAll('#modeSeg button').forEach(b => b.onclick = () => { settings.mode = b.dataset.mode; saveSettings(); inPlace(renderPlanEditor, b); });
$('#plFront').onchange = e => { settings.plan.front = e.target.value; savePlan(); renderPlanEditor(); updateModeUI(); };
$('#plCass').onchange = e => { settings.plan.cass = e.target.value; savePlan(); renderPlanEditor(); updateModeUI(); };
$('#plFrontCustom').onchange = e => { const a = parseTeeth(e.target.value, 20, 60).sort((x, y) => x - y).slice(0, 3); if (a.length) { settings.plan.frontCustom = a; savePlan(); } renderPlanEditor(); updateModeUI(); };
$('#plCassCustom').onchange = e => { const a = parseTeeth(e.target.value, 9, 52).sort((x, y) => y - x).slice(0, 13); if (a.length >= 2) { settings.plan.cassCustom = a; savePlan(); } else btHint(t('bt.twoSprockets'), true); renderPlanEditor(); updateModeUI(); };
// what ERG holds: the trainer's own power, or the ride's leading one (ErgMatch), kept with the settings
$('#ergBy').addEventListener('change', () => { settings.ergBy = $('#ergBy').value; saveSettings(); Trainer.last = -10; });
// What the pause offers, the same three whatever the ride and its moment (the maintainer, 2026-12-07): back to the
// ride, save it, leave it unsaved. Saving waits for the start -- on its line nothing is ridden yet, and the window says
// so. A group race left by hand past one's own start is left for good, as telling its judges "I'm done": did not finish
// in its protocol, no way back (trainer.live.abandons) -- so it asks first, saved or not. Before one's start the ride
// waits for its member again; a ride together takes them back.
function pauseButtons() {
  notLeaving(); // opened anew, or its start passing: whatever was pressed before is asked again
  const nothing = phase !== 'race', guest = Guest.here(), save = $('#btnFinish');
  save.disabled = nothing;
  // the lines on saving -- a guest's ride is the open page's alone (js/guest.js), nothing ridden yet -- describe the
  // button only while they stand: hidden, one was still read out with it
  const said = [guest && 'pauseGuest', nothing && 'pauseNothing'].filter(Boolean).join(' ');
  if (said) save.setAttribute('aria-describedby', said); else save.removeAttribute('aria-describedby');
  $('#pauseNothing').classList.toggle('hidden', !nothing);
  $('#pauseGuest').classList.toggle('hidden', !guest); Guest.draw();
}
// leaving now leaves a group race for good: past one's own start, its line not crossed yet
const leavesRace = () => !!groupRide && groupRide.kind === 'race' && phase === 'race' && me.finishT == null;
// Asked in the pause itself: a first press says under the buttons what leaving does, a second of the same button
// does it. A browser's dialog stopped the ride behind it, the race's clock running on, and could end full screen.
// The second is a press of its own, LEAVE_SURE_MS after the one before: a double click or tap, or a held key's
// repeats, answered at once a question never read (review, 2026-12-07).
const LEAVE_SURE_MS = 800;
let leaveArmed = null, leaveArmedAt = 0;
function sureToLeave(btn, words) {
  const now = Date.now(), last = leaveArmedAt;
  leaveArmedAt = now;
  if (leaveArmed === btn) return now - last >= LEAVE_SURE_MS;
  leaveArmed = btn;
  const said = $('#pauseLeave');
  said.classList.remove('hidden'); said.textContent = words;
  said.scrollIntoView({ block: 'nearest' }); // a phone held sideways scrolls the card: its last line was out of view
  return false;
}
function notLeaving() { leaveArmed = null; $('#pauseLeave').classList.add('hidden'); $('#pauseLeave').textContent = ''; }
$('#btnPause').onclick = () => { if (phase === 'race' || phase === 'countdown') { paused = !groupRide; pauseButtons(); $('#pauseM').classList.remove('hidden'); pauseFind(); renderPauseZero(); } };
// a power meter's calibration window (js/bluetooth.js Calib): Start, and Close -- Escape too, the ride's keys asleep
$('#btnZeroGo').onclick = () => Calib.run();
$('#btnZeroClose').onclick = () => Calib.close();
$('#btnResume').onclick = () => { paused = false; $('#pauseM').classList.add('hidden'); };
$('#btnFinish').onclick = e => {
  if (phase !== 'race') return;
  const leaving = leavesRace();
  if (leaving && !sureToLeave(e.currentTarget, t('pause.leaveRace', { button: e.currentTarget.textContent }))) return;
  notLeaving();
  $('#pauseM').classList.add('hidden'); paused = false;
  if (me.cooling) saveRace(); // a race over: its result and its cool-down
  else if (rideMode === 'free') finishFree();
  else if (rideMode === 'plan') finishWorkout();
  // a ride together on a loop ends when its rider ends it, saved then: back in, it takes them from its start
  else if (world && world.endless && me.finishT == null) { me.finishT = kept10(raceT); finishRace(); }
  else saveUnfinished(); // a race before its line, alone or with a group: kept as ridden
  if (leaving) mpLeave(groupRide.gid);
};
$('#btnQuit').onclick = e => {
  // a race left, or snapshots that would go with the ride unsaved (the maintainer, 2026-12-16), ask a second press
  const leaving = leavesRace(), unsaved = Shots.list.length, button = e.currentTarget.textContent; // none is saved before the results
  // Finish keeps them, in a ride; on the start line, its countdown, there is no Finish to name (review)
  const kept = phase === 'race' ? t('shots.unsaved', { n: unsaved, button, finish: $('#btnFinish').textContent }) : t('shots.unsavedLeave', { n: unsaved, button });
  const words = [leaving && t('pause.leaveRace', { button }), unsaved && kept];
  if ((leaving || unsaved) && !sureToLeave(e.currentTarget, words.filter(Boolean).join(' '))) return;
  notLeaving();
  // a ride together left unsaved keeps what the browser kept of it: its card's "Continue" carries it on, track and all
  if (leaving) mpLeave(groupRide.gid);
  $('#pauseM').classList.add('hidden'); $('#count').classList.add('hidden'); startMenu();
};
$('#btnAgain').onclick = () => { $('#resM').classList.add('hidden'); groupRide = null; startRace(); }; // a group race is ridden once: again is alone
$('#btnMenu').onclick = () => { startMenu(); renderMenu(); };
$('#btnPhoto').onclick = snapshot; // a snapshot at once, the ride going on (js/shots.js)
$('#btnView').onclick = () => setView(nextView(viewMode)); // first person, steady, near, far, first person again
$('#btnTurn').onclick = askTurn; // round, where the road is ridden both ways (js/turn-round.js)
$('#stepBack').onclick = () => planStepBy(-1); $('#stepNext').onclick = () => planStepBy(1); // a workout's steps
// The letter a key stands for: its own where it types a Latin one, in either case -- Caps Lock, Shift --, else its
// place's where it types another alphabet's (a Russian or a Kazakh layout); a sign is its own and never its place's --
// a German + typed where [ ] stand, a Japanese [ typed where ] stands, pressed a gear (review, 2026-12-19)
const KEY_PLACES = { KeyW: 'w', KeyS: 's', KeyV: 'v', KeyP: 'p', KeyU: 'u', BracketLeft: '[', BracketRight: ']' };
const keyLetter = e => /^[a-z[\]]$/i.test(e.key) ? e.key.toLowerCase() : /^\p{L}$/u.test(e.key) ? KEY_PLACES[e.code] || null : null;
// a window that holds the focus (aria-modal): Tab goes round its controls, not on to the page under it
function tabRound(e, keys) {
  const at = keys.indexOf(document.activeElement);
  e.preventDefault(); keys[(at + (e.shiftKey ? keys.length - 1 : 1)) % keys.length].focus();
}
window.addEventListener('keydown', e => {
  // the window on a guest's rides (js/guest.js), over any other
  if (!$('#keepM').classList.contains('hidden')) {
    if (e.key === 'Escape' && $('#btnKeepClose').offsetParent) Guest.close(); // a question waits for its answer
    else if (e.key === 'Tab') tabRound(e, [...document.querySelectorAll('#keepM .btn')].filter(b => b.offsetParent));
    return;
  }
  // the window asking a workout together's FTP: Escape closes it, Enter in its field saves it, and Tab goes round it
  // (aria-modal), as the calibration's does
  if (!$('#ftpM').classList.contains('hidden')) {
    if (e.key === 'Escape') mpCloseFtp();
    else if (e.key === 'Enter' && document.activeElement === $('#ftpW')) { e.preventDefault(); mpSaveFtp(); }
    else if (e.key === 'Tab') tabRound(e, [$('#ftpW'), $('#btnFtpSave'), $('#btnFtpClose')]);
    return;
  }
  if (!$('#zeroM').classList.contains('hidden')) {
    if (e.key === 'Escape') Calib.close();
    // not on to the page under it, where its meter could be disconnected behind it (review, 2026-12-16)
    else if (e.key === 'Tab') tabRound(e, [$('#btnZeroGo'), $('#btnZeroClose')].filter(b => !b.disabled));
    return;
  }
  // a text field or a list keeps its keys; the demo's slider in hand keeps the ride's -- its W, S and the rest did
  // nothing once the slider was dragged --, its arrows the ride's hundredth, not the slider's own thousandth (review);
  // the volume's too, but its arrows
  const demoInHand = e.target.id === 'demoP', volumeInHand = e.target.id === 'musicVol' && !e.key.startsWith('Arrow');
  if ((e.target.tagName === 'INPUT' && !demoInHand && !volumeInHand) || e.target.tagName === 'SELECT') return;
  if (demoInHand && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) e.preventDefault();
  // a button of the pause window takes its Space as a button does: Space on Finish resumed the ride (review); so does a
  // row of the riders nearby, or "Back to me", reached by Tab (js/watch.js)
  if (e.key === ' ' && e.target.tagName === 'BUTTON' && e.target.closest('#pauseM, #board, #watchBar')) return;
  // a hundredth of the slider a key, as fine as it is where the power stands
  const k = keyLetter(e);
  // watching another rider (js/watch.js; the maintainer, 2026-12-22: "watching only"), the watcher's own ride is not
  // worked, its controls put away: the view, the snapshot and the pause alone
  if (Watch.who && k !== 'v' && k !== 'p' && e.key !== ' ') return;
  if (e.key === 'ArrowUp' || k === 'w') setDemo(+$('#demoP').value + 10);
  if (e.key === 'ArrowDown' || k === 's') setDemo(+$('#demoP').value - 10);
  if (k === ']') $('#gUp').click(); if (k === '[') $('#gDown').click();
  if (k === 'v') $('#btnView').click();
  if (k === 'p' && !e.repeat) snapshot(); // P held takes one, not a burst (review)
  if (k === 'u' && !e.repeat && !e.ctrlKey && !e.metaKey) askTurn(); // a browser's own Ctrl+U is its page's source
  // the power held (js/lock.js): E, as ERG, locks and lets go -- L is the app's headlight (review) --, + and - move
  // it; a key held moves it once, and a browser's own Ctrl/Cmd + and - (its zoom) not at all. The keys by their place,
  // not their letter: a Kazakh layout types other letters there, and Caps Lock another case (review, 2026-12-16)
  const plain = !e.ctrlKey && !e.metaKey && !e.altKey && !e.repeat;
  if (plain && e.code === 'KeyE') PowerLock.toggle();
  if (plain && (e.code === 'Equal' || e.code === 'NumpadAdd')) PowerLock.step(1);
  if (plain && (e.code === 'Minus' || e.code === 'NumpadSubtract')) PowerLock.step(-1);
  // a workout's steps (js/workout.js planStepBy; the maintainer, 2026-12-22): the arrows left and right, one a press --
  // the demo's slider in hand moved by neither then
  if (plain && e.key === 'ArrowLeft' && planStepBy(-1)) e.preventDefault();
  if (plain && e.key === 'ArrowRight' && planStepBy(1)) e.preventDefault();
  // Space shuts the pause window whenever it is open: a group ride's opens with the ride going on, paused false, and
  // Space pressed the pause button again -- the window stayed, the rider reaching for the mouse (review)
  if (e.key === ' ' && (phase === 'race' || phase === 'countdown')) { e.preventDefault(); paused || !$('#pauseM').classList.contains('hidden') ? $('#btnResume').click() : $('#btnPause').click(); }
});
// A hidden page rides on, every ride (js/loop.js hiddenTicks; the maintainer, 2026-12-05): it pauses for no one
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) {
    // после возврата на страницу проверяем связь: браузер мог тихо разорвать её, пока экран был выключен. One still
    // being connected for the first time is left to that try: a second one beside it lost the device as it came in
    Sensors.devs.forEach(d => { if (d.status === 'online' && !d.manual && !(d.dev.gatt && d.dev.gatt.connected)) d.onDisc(); });
    // the pause, unseen while the page was hidden, names the devices not connected now, the ones lost meanwhile too:
    // opened as the page hid, it named none (review, 2026-12-04)
    if (!$('#pauseM').classList.contains('hidden')) pauseFind();
    if (phase === 'race' || phase === 'countdown') { try { navigator.wakeLock && navigator.wakeLock.request('screen').catch(() => {}); } catch (e) {} }
  }
});
// each device's readings in the menu, twice a second: the readings' block and the devices list (js/bluetooth.js)
setInterval(() => { if (phase === 'menu') showReadings(); }, 500);
