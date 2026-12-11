// The moment the app's sky shows (issue #618, FR-DSK-030, FR-DSK-031, FR-DSK-034): now, or a chosen date and time in
// the route's own local time -- its zone found from its coordinates, never stored -- going on as the ride goes on. A
// ride together or a race shows everyone the route's real time.

// A local date and time ('YYYY-MM-DDTHH:MM') in an IANA zone, as an instant (milliseconds)
export function instantIn(local, zone) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(local || '');
  if (!m) return null;
  const wall = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
  // the zone's offset at an instant: its wall clock there, read as UTC, less the instant
  const parts = t => Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' })
    .formatToParts(new Date(t)).map(p => [p.type, p.value]));
  const offset = t => { const p = parts(t); return Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - t; };
  // twice: the offset at the first guess may differ from the one at the answer (a clock moved in between)
  let t = wall - offset(wall);
  t = wall - offset(t);
  return t;
}

// The clock the sky reads: { mode: 'now' } or { mode: 'at', local, zone }; `together` says whether a ride together or a
// race is under way, `siteNow` the site's time then (the same moment on every page)
export function skyClock(choice, { together = () => false, siteNow = () => Date.now(), wallNow = () => Date.now() } = {}) {
  const from = choice && choice.mode === 'at' ? instantIn(choice.local, choice.zone) : null, set = wallNow();
  return { now: () => new Date(together() ? siteNow() : from == null ? wallNow() : from + (wallNow() - set)) };
}
