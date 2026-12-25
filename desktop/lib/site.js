// The page's calls to the site, made by the app (issue #618): only the virtual ride's API, at the site's address,
// following no redirect -- the account's token, added here, never reaches the page or another host. The page gets the
// status and the answer's JSON, or why there was none.
import { GUEST } from './accounts.js';
import { COPIED } from './copies.js';
import { METHODS, bridgePath } from './rules.js';

// fetch(url, options) -> a Response; accounts() and copies(): the app's own, there once it has started; refused(owner):
// a member whose token the site refuses or the system no longer opens, to be asked to sign in again (US2.3)
export function siteCaller({ site, fetch, accounts, copies, refused }) {
  // owner: whose call it is -- the account of the window that made it, or of the rides being sent -- never whoever is
  // current when it starts or answers: a switch of account meanwhile must not send one member's ride as another's
  // a member's read the app keeps, answered from their last copy, marked as one; else null
  const copyOf = (verb, path, owner) => {
    const kept = verb === 'GET' && COPIED.test(path) && owner !== GUEST ? copies().get(owner, path) : null;
    return kept !== null ? { status: 200, data: kept, copy: true } : null;
  };
  return async function callSite({ method = 'GET', path, body, language, timeoutMs, owner = GUEST } = {}) {
    const verb = String(method).toUpperCase();
    if (!METHODS.has(verb) || !bridgePath(path)) return { status: 400, data: { detail: 'Refused by the app' } };
    const headers = { Accept: 'application/json', 'X-Page-Language': ['ru', 'kk', 'en'].includes(language) ? language : 'en' };
    if (body != null) headers['Content-Type'] = 'application/json';
    const token = owner !== GUEST && accounts() ? accounts().token(owner) : null;
    // a member's call without their token -- the system no longer opens it -- is never sent as a guest's (US2.3)
    if (owner !== GUEST && !token) { refused(owner); return { status: 401, data: { detail: 'Sign in again' } }; }
    if (token) headers.Authorization = `Bearer ${token}`; // the account's own, added here: the page never holds it
    const stop = new AbortController(), timer = timeoutMs ? setTimeout(() => stop.abort(), timeoutMs) : null;
    try {
      // no-store: an answer about a member is kept in their copies alone, which go with the account -- the browser's cache
      // under the app held it in files nothing deleted (review)
      const answer = await fetch(site + path, {
        method: verb, headers, body: body == null ? undefined : JSON.stringify(body), redirect: 'error', credentials: 'omit', cache: 'no-store', signal: stop.signal,
      });
      if (answer.status === 401 && owner !== GUEST) refused(owner); // revoked on the site (US2.3)
      const text = await answer.text();
      let data = null;
      // an answer cut off half way is no answer, as on the web, and is written over no copy (review)
      try { data = text ? JSON.parse(text) : null; } catch (error) { if (answer.ok) throw error; }
      // an account's reads kept for offline (FR-DSK-012)
      if (verb === 'GET' && answer.status === 200 && owner !== GUEST) copies().set(owner, path, data);
      // a site that answers but cannot serve -- deployed (502, 503), too busy (429) -- is no site: its copy as offline
      // (issue #730)
      const kept = answer.status >= 500 || answer.status === 429 ? copyOf(verb, path, owner) : null;
      return kept || { status: answer.status, data };
    } catch (error) {
      // offline: the account's last copy, marked as one -- the page then keeps its own records and history
      return copyOf(verb, path, owner) || { status: 0, error: error.name === 'AbortError' ? 'timeout' : 'network' };
    } finally {
      clearTimeout(timer);
    }
  };
}
