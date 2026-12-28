'use strict';
/* ---------------- A guest's rides on the web: the open page's alone, till their rider signs in ---------------- */
// (the maintainer, 2026-12-28) Nothing of a guest's stays on the computer, which may be anyone's: the rides they finish
// are held by the open page alone. It says so -- in the pause, in the results beside their file -- and asks before it is
// closed. Signing in opens on a tab of its own, the page staying; looked at again, the page finds out who signed in. The
// ride in whose results "Sign in" was pressed goes to their cabinet by itself; about any other they are asked first, for
// on a shared computer it may be someone else's. The desktop app keeps its Guest's rides as files (desktop/main.js).
const GUEST_KEY = STORE_PREFIX + 'guest-rides';
// "Sign in" pressed longer ago than this, whoever has signed in since is asked all the same
const GUEST_GOES_MS = 30 * 60e3;
// a control going out of sight with the focus on it hands it on: it fell to the page's body, under the open window
const passFocus = (from, to) => { if (document.activeElement === from) to.focus(); };
const Guest = {
  rides: [], // the finished rides the page holds, as the site takes them (Records.bodyOf)
  goes: null, // the rides "Sign in" was pressed for, by their ids, and when
  filed: new Set(), // the rides saved to a file: closing the page does not lose them
  told: {}, // what came of the rides sent: `results`, said in the results of the ride named, and `window`, in the window
  back: false, // the rides are of this tab's page before this one, which the browser put away: said as it opens
  copied: false, looking: false, again: 0, from: null,
  // a guest's page on the web, the site having said so; one signed in with an address not confirmed is a guest too
  here() { return !window.desktop && !!Records.me && !Records.me.authenticated; },
  // a ride ended now is the page's alone: a guest's, or the site has not said who rides
  holds() { return !window.desktop && !Records.synced; },
  notIn() { return Site.unconfirmed() ? '' : t('guest.notIn') + ' '; },
  // whether leaving the page loses a ride, one under way too: "Sign in" opens on a tab of its own then (Site.guestLink)
  staying() { return !window.desktop && (this.rides.length > 0 || (phase !== 'menu' && phase !== 'loading')); },
  // a ride under way that a guest began, signed in since or not: the page alone has it till it is saved
  begun() { return phase === 'race' && (this.here() || !!me.rideId); },
  // closing the page asks first, a ride under way too; not for a demo ride, which nobody rode
  atRisk() {
    if (this.begun() && me.stats.dist > 0 && me.stats.demoT <= me.stats.t * .5) return true;
    return this.rides.some(b => b.power_source !== 'demo' && !this.filed.has(b.client_id));
  },
  hold(body) { this.rides.push(body); this.changed(); },
  // the rides held are others now: the tab's copy of them, if there is one, and what the page says
  changed() { if (this.copied) this.copy(); this.draw(); },
  // the ride under way, its id its own from here on: its copy and what it ends as are one ride
  underWay() { if (phase !== 'race') return []; me.rideId = me.rideId || crypto.randomUUID(); return [me.rideId]; },
  // "Sign in" pressed under the words on these rides: they go by themselves after it, one under way too, whether taken
  // from its copy or ended meanwhile
  pressed(ids) { this.goes = { ids: [...ids, ...this.underWay()], at: Date.now() }; this.copy(); },
  asItStands() {
    const log = me.powerLog || [];
    if (me.cooling) return Records.bodyOf(world.result.ride, bestPeaks(log.slice(0, world.result.logAtLine)));
    return Records.bodyOf(rideMode === 'race' ? raceLeft() : rideNow({ kind: rideMode }), bestPeaks(log));
  },
  // The tab's own memory, gone with the tab, takes a copy of what the page holds, a ride under way as it stands too: a
  // phone may put away a page out of sight, and a browser with no tabs opens the sign-in over it
  copy() {
    const all = this.begun() ? [...this.rides, this.asItStands()] : this.rides, last = all.slice(-1);
    // all of them; no room, the last alone, then without the heart's RR intervals (as Unsent.keep)
    for (const rides of all.length ? [all, last, last.map(b => ({ ...b, rr: null }))] : []) {
      try { sessionStorage.setItem(GUEST_KEY, JSON.stringify({ rides, goes: this.goes, back: topPath() })); this.copied = true; return; } catch (e) {}
    }
    try { sessionStorage.removeItem(GUEST_KEY); } catch (e) {}
    this.copied = false;
  },
  takeBack() {
    try {
      const kept = JSON.parse(sessionStorage.getItem(GUEST_KEY));
      if (kept) { this.rides = kept.rides; this.goes = kept.goes; this.copied = this.back = true; }
    } catch (e) {}
  },
  // the page looked at again: its rider may have signed in meanwhile, or confirmed the address they had
  async look() {
    if (!this.here() || this.looking) return;
    if (this.copied) this.copy(); // a ride ridden on since, as it stands now
    this.looking = true;
    try {
      const who = await Site.get('/me');
      if (who.authenticated || !!who.unconfirmed !== Site.unconfirmed()) { this.underWay(); dropSignIns(); await Records.connect(who); mpInit(); }
    // the site away for a moment: asked again in a while, as when the page opens (Records.connect)
    } catch (e) { clearTimeout(this.again); this.again = setTimeout(() => this.look(), RECONNECT_MS); } finally { this.looking = false; }
  },
  due() { return this.goes && Date.now() - this.goes.at < GUEST_GOES_MS ? this.rides.filter(b => this.goes.ids.includes(b.client_id)) : []; },
  // the page's rider is a member (Records.connect)
  signedIn() {
    if (!Records.synced) return;
    const due = this.due(); this.goes = null; this.back = false;
    if (due.length) this.send(due, due.some(b => Records.showing(b.client_id)) ? 'results' : 'window'); else this.changed();
  },
  // The member's from now, as a ride of theirs the site has not taken yet: kept in the browser under them, sent till taken.
  // What came of it is said in the ride's results or in the window, unless closed meanwhile
  async send(rides, where) {
    const uid = Records.me.user_id, these = b => rides.some(r => r.client_id === b.client_id);
    // of the ride the results show now: another may have taken its place by the time the site answers
    const ride = Records.onScreen && Records.onScreen.id;
    const say = words => { this.told[where] = words && { words, ride, rides }; this.draw(); return this.told[where]; };
    rides.forEach(b => { if (!Unsent.keep(uid, b)) Records.unkept.push(b); });
    this.rides = this.rides.filter(b => !these(b)); this.changed();
    const sending = say(t('rec.sending'));
    await Records.sendWaiting(true);
    if (this.told[where] !== sending) return;
    const refused = Unsent.refused(uid).find(these), waits = [...Unsent.all(uid), ...Records.unkept].some(these);
    // the results say themselves why the ride they show is not on the site (Records.notSaved)
    if (where === 'results' && (waits || refused)) say(null);
    else if (waits) say(t('rec.notOnSite') + '. ' + (Records.unkept.some(these) ? t('rec.notKept') : t('rec.keptHere')));
    else say(refused ? t('rec.notSaved') + ': ' + refused.refused : rides.length > 1 ? t('guest.savedMany') : t('guest.saved'));
  },
  // the rides a member is asked about, and what they answer
  asked() { const due = this.due(); return Records.synced ? this.rides.filter(b => !due.includes(b)) : []; },
  answer(mine) {
    const rides = this.asked();
    if (mine) this.send(rides, 'window'); else { this.rides = this.rides.filter(b => !rides.includes(b)); this.changed(); }
  },
  close() { this.told.window = null; this.back = false; this.draw(); },
  // what the page says of its guest's rides at this moment
  draw() { if (!window.desktop) { this.drawPause(); this.drawResults(); this.drawWindow(); } },
  // in the pause, shown to a guest (js/events.js pauseButtons), who may have signed in with it open
  drawPause() {
    const guest = this.here(), said = $('#pauseGuest span'), link = $('#pauseGuest a');
    said.textContent = !guest ? t('pause.signedIn') : Site.unconfirmed() ? t('pause.unconfirmed') : t('pause.guest');
    if (!guest) passFocus(link, $('#btnResume'));
    said.classList.toggle('warn', guest); link.classList.toggle('hidden', !guest); if (guest) Site.guestLink(link);
  },
  // signed in since the page opened: the account's settings come at the menu (whenMenu), those here are a guest's yet
  settingsWait() { return atMenu.length > 0 && settings.owner !== Records.rider; },
  // beside the file of the ride the results show: it is the page's alone, or what came of it
  drawResults() {
    $('#btnAgain').classList.toggle('hidden', this.settingsWait()); // once more now would ride with a guest's settings
    const id = Records.onScreen && Records.onScreen.id, held = this.rides.some(b => b.client_id === id), alone = held && this.here();
    const said = $('#resGuest'), told = this.told.results, link = $('#resSignIn');
    said.textContent = alone ? this.notIn() + t('guest.held') + ' ' + Site.guestWords(rideFile ? t('guest.goesOrFile') : t('guest.goes'))
      : told && told.ride === id ? told.words : held && this.due().length ? t('rec.sending') : '';
    said.classList.toggle('hidden', !said.textContent); said.classList.toggle('warn', alone);
    if (!alone) passFocus(link, $('#btnMenu'));
    link.classList.toggle('hidden', !alone); if (alone) Site.guestLink(link, [id]);
    $('#resFile').classList.toggle('hidden', !rideFile && !alone);
  },
  // Off the ride, a window, naming the rides it speaks of: what came of those sent; else the question about those held;
  // else, to a guest, that the ride of the page before this one is still there
  drawWindow() {
    const box = $('#keepM'), free = phase === 'menu' || phase === 'done', told = this.told.window;
    const asked = told ? [] : this.asked(), back = !told && this.back && this.here(), rides = told ? told.rides : back ? this.rides : asked, many = rides.length > 1;
    const was = !box.classList.contains('hidden'), on = free && rides.length > 0;
    box.classList.toggle('hidden', !on);
    if (on && !was) this.from = document.activeElement; // where the focus goes back as it closes
    if (!on) { if (was && this.from && this.from.isConnected) this.from.focus(); return; }
    $('#keepSaid').textContent = told ? told.words
      : back ? this.notIn() + (many ? t('guest.heldMany') : t('guest.held')) + ' ' + Site.guestWords(many ? t('guest.goesMany') : t('guest.goes'))
      : many ? t('guest.askMany', { name: Records.me.signed_in_as }) : t('guest.ask', { name: Records.me.signed_in_as });
    $('#keepList').innerHTML = rides.map(b => rideLine(historyEntry(b))).join('');
    $('#btnKeepNot').textContent = many ? t('guest.noMany') : t('guest.no');
    for (const id of ['#btnKeep', '#btnKeepNot']) $(id).classList.toggle('hidden', !asked.length);
    $('#keepSignIn').classList.toggle('hidden', !back); if (back) Site.guestLink($('#keepSignIn'), rides.map(b => b.client_id));
    $('#btnKeepClose').classList.toggle('hidden', !!asked.length);
    // the window holds the focus (aria-modal), a button pressed in it gone too
    const at = document.activeElement; if (!box.contains(at) || !at.offsetParent) $('#keepM .card').focus();
  }
};
// The site's page round the ride was drawn for a guest: once they have signed in, it asks them to no more
function dropSignIns() {
  try {
    window.top.document.querySelectorAll('#setup-hint, nav a[href*="/accounts/login/"], nav a[href*="/accounts/signup/"]').forEach(e => e.remove());
  } catch (e) { /* framed by another site */ }
}
// The site's own "Log in" and "Create account" over the ride, in its menu and its hint, and the hint's "Confirm" to one
// whose address is not confirmed, do as the page's "Sign in" does: on a tab of their own while the page holds a ride,
// which goes after them as after it
try {
  if (window.top !== window) window.top.document.addEventListener('click', e => {
    const a = e.target.closest('a'), shown = Records.onScreen && Records.onScreen.id;
    const signs = !!a && /\/accounts\/(login|signup)\/$/.test(a.pathname);
    if (!signs && !(a && a.closest('#setup-hint')) || !Guest.here() || !Guest.staying()) return;
    e.preventDefault(); Guest.pressed(shown && Records.showing(shown) ? [shown] : []);
    window.top.open(signs ? a.pathname + '?next=' + encodeURIComponent(langPath(Records.me.signed_in_url)) : a.href, '_blank', 'noopener');
  });
} catch (e) { /* framed by another site */ }
$('#btnKeep').onclick = () => Guest.answer(true);
$('#btnKeepNot').onclick = () => Guest.answer(false);
$('#btnKeepClose').onclick = () => Guest.close();
