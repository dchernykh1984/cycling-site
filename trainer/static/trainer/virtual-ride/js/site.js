'use strict';
/* ---------------- Сайт: личный кабинет и совместная езда через /api/v1/virtual-ride/ ---------------- */
// Страница открыта во фрейме сайта и говорит с его API от имени вошедшего участника (сессия + CSRF).
const API_BASE = '/api/v1/virtual-ride';
const Site = {
  csrf() { const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/); return m ? decodeURIComponent(m[1]) : ''; },
  // keepalive: sent as the page closes, which a request outlives only so (js/site.js, SettingsSync.flush); timeoutMs:
  // given up after so long unanswered, an AbortError thrown
  async req(method, path, body, keepalive, timeoutMs) {
    // the desktop app calls the site for the page, with its account's token, which the page never holds (desktop/main.js)
    if (window.desktop) return this.answer(await window.desktop.site({ method, path: API_BASE + path, body, language: LANG, timeoutMs }));
    // the page's language, for what the site writes out in words for this rider (a ride's line on Strava)
    const headers = { 'Accept': 'application/json', 'X-Page-Language': LANG };
    // the member the page rides as (issue #730): the site refuses the call once the browser's session is another's
    const member = typeof Records !== 'undefined' && Records.me && Records.me.user_id;
    if (member) headers['X-Page-Member'] = String(member);
    if (body) headers['Content-Type'] = 'application/json';
    if (method !== 'GET') headers['X-CSRFToken'] = this.csrf();
    const ctl = timeoutMs ? new AbortController() : null, timer = ctl && setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const r = await fetch(API_BASE + path, { method, credentials: 'same-origin', headers, body: body ? JSON.stringify(body) : undefined, keepalive: !!keepalive, signal: ctl ? ctl.signal : undefined });
      // an answer cut off half way is no answer: who rides taken for nobody, their ride was not kept (review)
      const data = r.status === 204 ? null : await r.json().catch(e => { if (r.ok || e.name === 'AbortError') throw e; return null; });
      return this.answer({ status: r.status, data });
    } catch (e) { throw e.status ? e : this.away(e.name); } finally { clearTimeout(timer); }
  },
  // the answers the desktop app gave from its copies, offline (Site.copy): the page keeps its own records then
  copies: new WeakSet(),
  copy(data) { return !!data && typeof data === 'object' && this.copies.has(data); },
  // a call nobody answered, in the rider's words: the browser's own are "Failed to fetch" on a page of any language
  away(name) { return Object.assign(new Error(whyUnsent({ name })), { name: name === 'AbortError' ? name : 'Error' }); },
  // the site's answer, from the page's fetch or the app's call: its JSON, or an error with the site's words and status
  answer({ status, data, error, copy }) {
    if (error) throw this.away(error === 'timeout' ? 'AbortError' : 'Error');
    if (copy && data && typeof data === 'object') this.copies.add(data);
    if (status === 204) return null;
    if (status < 200 || status > 299) {
      // the site's words -- a validation's list of them as text, not "[object Object]" (review, #730)
      const said = data && (data.detail || data.message);
      const e = new Error(typeof said === 'string' ? said : said ? JSON.stringify(said) : 'HTTP ' + status); e.status = status; throw e;
    }
    return data;
  },
  get(p) { return this.req('GET', p); },
  post(p, b, timeoutMs) { return this.req('POST', p, b || {}, false, timeoutMs); },
  patch(p, b) { return this.req('PATCH', p, b || {}); },
  loginHref(next = topPath()) { return (Records.loginUrl || '/accounts/login/') + '?next=' + encodeURIComponent(next); },
  // What one riding as a guest is told, and where the link after it leads: one signed in whose address is not confirmed was
  // asked to sign in like the rest (the maintainer, 2026-12-26). `words`: a place's own, for one who is not signed in
  unconfirmed() { return !!Records.me && !!Records.me.unconfirmed; },
  guestWords(words) { return this.unconfirmed() ? t('mail.confirm') : words; },
  // A page that must stay, for the rides it holds (js/guest.js), has it on a tab of its own, as is so at the press; `rides`
  // are those the words beside it speak of, by their ids
  guestLink(a, rides = []) {
    const aim = () => {
      const stays = Guest.staying(), confirms = this.unconfirmed();
      a.target = stays ? '_blank' : '_top';
      a.href = confirms ? langPath(Records.me.profile_url) : stays ? this.loginHref(langPath(Records.me.signed_in_url)) : this.loginHref();
      return stays;
    };
    aim(); a.rel = 'noopener'; a.onclick = () => { if (aim()) Guest.pressed(rides); };
    a.textContent = this.unconfirmed() ? t('openProfile') : t('signIn'); return a;
  }
};
// The settings with the member's account, so every device they sign in on shows the same. The account stamps each
// copy by the site's clock; this browser remembers whose account its copy goes with (settings.owner), the stamp of
// the copy it last had (settings.synced) and whether it changed anything since (settings.unsent). Its changes replace
// the account's copy only if that is still the one it had; otherwise another device saved later, and its copy comes
// here. A browser that never changed anything sends nothing: its defaults must not take the place of what the member
// chose elsewhere; nor does a browser another member used send that member's settings into this one's account, nor
// show them: a member who has never ridden starts from the defaults (the maintainer, 2026-11-29).
const SettingsSync = {
  // held: the account's copy not read yet, its member named during a ride (Records.connect)
  timer: null, changes: 0, busy: false, again: false, held: false,
  me() { return Records.me && Records.me.user_id; },
  async pull() {
    let kept; try { kept = await Site.get('/settings'); } catch (e) { return; }
    if (settings.owner !== this.me()) {
      let guest = null;
      if ((kept.saved_at || 0) > 0) takeSettings(kept.settings, kept.saved_at);
      // the desktop app's Guest's settings, which the member chose to carry into this account still empty (FR-DSK-021)
      else if (window.desktop && (guest = await window.desktop.guestSettings())) { replaceSettings(guest, { owner: null, synced: 0, unsent: true }); this.push(); }
      // kept here before the account kept anything: they go to an account still empty
      else if (settings.owner == null && store.get('settings', null) !== null) this.push();
      // another member's, or none: this one has never ridden here, and nothing goes to their account until they change
      // something -- their weight from Training's log, if they gave one there (FR-712-050)
      // -- and the weight it took is kept beside them (adoptedKg): its first push tells a change of it from the log's
      else if (settings.owner != null || kept.weight_kg != null) replaceSettings(kept.weight_kg != null ? { mass: kept.weight_kg } : {}, { owner: this.me(), synced: 0, unsent: false, adoptedKg: kept.weight_kg ?? null });
      return;
    }
    if (settings.unsent) this.push();
    else if ((kept.saved_at || 0) > (settings.synced || 0)) takeSettings(kept.settings, kept.saved_at);
    // a page riding with the log's weight it took, not changed here, takes a newer one typed on Training since (review)
    else if (!settings.synced && settings.adoptedKg != null && settings.mass === settings.adoptedKg && kept.weight_kg != null && kept.weight_kg !== settings.adoptedKg) {
      const { synced, unsent, owner, adoptedKg, ...own } = settings;
      replaceSettings({ ...own, mass: kept.weight_kg }, { owner, synced: 0, unsent: false, adoptedKg: kept.weight_kg });
    }
  },
  later() { this.changes++; clearTimeout(this.timer); this.timer = setTimeout(() => this.push(), 1500); },
  // The page closing -- the member signing out, going elsewhere -- sends a change not sent yet at once: it would stay in
  // this browser alone, and be lost to the next member who signs in here
  flush() { if (!Records.synced || !settings.unsent) return; clearTimeout(this.timer); this.push(true); },
  // one at a time: a second copy sent before the first is answered would be behind it, and refused -- but not as the
  // page closes, when there is no later
  push(closing) {
    if (this.held) return; // nothing of this browser's -- perhaps another member's -- before the account's copy is read
    if (this.busy && !closing) { this.again = true; return; }
    this.busy = true; this.again = false;
    const { synced, unsent, owner, adoptedKg, ...own } = settings, sent = this.changes, me = this.me();
    // the rider's own day, for a weight changed here (Training's weight log, FR-712-050); its site's day otherwise (review);
    // adopted_kg: the log's weight this page took with the account's own state, which kept no copy -- a weight it sends
    // otherwise is the member's change here, kept and logged; the same one gives way to a newer one typed on Training
    // since (review)
    const adopted_kg = owner === me && !synced ? adoptedKg ?? null : null;
    Site.req('PUT', '/settings', { settings: own, base: owner === me ? synced || 0 : 0, day: localDay(new Date()), adopted_kg }, closing).then(kept => {
      if (!kept.accepted) { takeSettings(kept.settings, kept.saved_at); return; }
      Object.assign(settings, { owner: me, synced: kept.saved_at }); if (this.changes === sent) settings.unsent = false;
      store.set('settings', settings);
    }).catch(() => {}).finally(() => { this.busy = false; if (this.again) this.push(); });
  }
};
// the address the reader sees: the site's page that frames the trainer, or the trainer itself
// The address a round trip through the site comes back to: the page framing the trainer; in the desktop app, which the
// site cannot send back to, the cabinet's services card (the member returns to the app by hand)
function topPath() {
  if (window.desktop) return (Records.accountUrl || '/') + '#services';
  try { return window.top.location.pathname + window.top.location.search; } catch (e) { return location.pathname + location.search; }
}
// What the site offers the desktop app beyond the page's own (MeOut.features, trainer/protocol.py): an app newer than
// its site -- the site updates at night -- hides what the site does not take yet, with a line saying so. Never on the web.
function siteBehind(feature) { return !!window.desktop && !(Records.me && (Records.me.features || []).includes(feature)); }
// What the scene draws (FR-DSK-003): low on the web, as it always has; in the desktop app the computer's own choice,
// high unless changed (on an Intel Mac low) -- a laptop's graphics and a desktop's differ, so it is kept with the app,
// not the account
const QUALITIES = ['low', 'medium', 'high'];
function quality() { return window.desktop && QUALITIES.includes(window.desktop.quality) ? window.desktop.quality : 'low'; }
// In the desktop app "Sign in" is the app's own sign-in through the site (FR-DSK-006): a link to the site's login
// page starts it instead of opening that page
if (window.desktop) document.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('a'), href = a && a.getAttribute('href');
  if (href && Records.loginUrl && href.startsWith(Records.loginUrl)) { e.preventDefault(); window.desktop.signIn(); }
});
// the site's address, for a link built to it: the page's own on the site, the site's in the desktop app
function siteAddress() { return window.desktop ? window.desktop.siteAddress : location.origin; }
