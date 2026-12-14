// The sky's moment in the app's setup (issue #618, FR-DSK-030, FR-DSK-031): now, or a date and time in the route's own
// local time, kept with the member's settings (the web ignores them); its zone from the route's coordinates, offline.
import { skyClock } from './clock.js';
import { chosenPlace } from './sky.js';

// tz-lookup is a plain script: loaded beside the page's own, it leaves `tzlookup` for this module
const zoneReady = new Promise((resolve, reject) => {
  const tag = document.createElement('script');
  tag.src = new URL('./vendor/tz-lookup/11.8.0/tz.js', import.meta.url).href;
  tag.onload = resolve; tag.onerror = reject; document.head.append(tag);
});

// the route chosen in the menu, whose day the date and time fields set, not the world left from the last ride
const zoneOf = () => { const { lat, lon } = chosenPlace(); return window.tzlookup(lat, lon); };
const pad = n => String(n).padStart(2, '0');
// a moment's local date and time in a zone, as the date and time fields take them
function localIn(t, zone) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    .formatToParts(new Date(t)).map(x => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${pad(p.minute)}` };
}

export async function startSkyTime(sky) {
  await zoneReady;
  let route = null;
  // the sky's clock, set anew when the choice or the route (its zone) changes; a chosen moment goes on from then
  const sync = () => {
    const chosen = settings.sky && settings.sky.mode === 'at' ? settings.sky : null, zone = zoneOf();
    route = routeSel;
    sky.clock.now = skyClock(chosen ? { mode: 'at', local: chosen.local, zone } : { mode: 'now' }, {
      together: () => typeof groupRide !== 'undefined' && !!groupRide, siteNow: () => fairySiteNow(),
    }).now;
    $('#skyMode').value = chosen ? 'at' : 'now';
    $('#skyAtField').classList.toggle('hidden', !chosen); $('#skyHint').classList.toggle('hidden', !chosen);
    $('#skyZone').textContent = zone.replace(/_/g, ' ');
    const shown = chosen ? { date: chosen.local.slice(0, 10), time: chosen.local.slice(11) } : localIn(Date.now(), zone);
    $('#skyDate').value = shown.date; $('#skyTime').value = shown.time;
    sky.apply();
  };
  const choose = () => {
    settings.sky = $('#skyMode').value === 'at' ? { mode: 'at', local: `${$('#skyDate').value}T${$('#skyTime').value}` } : { mode: 'now' };
    saveSettings(); sync();
  };
  ['#skyMode', '#skyDate', '#skyTime'].forEach(id => $(id).addEventListener('change', choose));
  $('#skyField').classList.remove('hidden');
  sync();
  // an account's copy of the settings, arriving later, brings its own moment: shown and drawn, not overwritten by
  // the fields' old values at the next touch -- in the menu at once; a ride's sky goes on as it was, the new moment
  // taken back in the menu (review, 2026-12-14: it jumped back mid-ride)
  let arrived = false;
  appHooks.filled.push(() => { if (phase === 'menu') sync(); else arrived = true; });
  // another route, another place: its zone, its sky
  appHooks.frame.push(() => { if (routeSel !== route || (arrived && phase === 'menu')) { arrived = false; sync(); } });
}
