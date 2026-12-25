"""Every plate of the ride's screen, at every kind of screen and in the three languages: no words, picture or button of
one lies on another's, runs off the screen or is cut (audit, 2026-12-24: eleven findings of one kind, each in the one
state, size or language nobody had looked at).

The plates are the page's own, whatever it shows: a new one is measured the day it is made, and fails the test until a
state below shows it. A new state of the ride is a line in ``STATES`` and, where it takes doing, in ``_SHOW``."""

import json

import pytest
from playwright.sync_api import Page

from tests.e2e.conftest import E2E_SKIN
from tests.e2e.test_virtual_ride import GEAR_PLAN, _ride_plan, _trainer_in_its_menu
from tests.e2e.test_virtual_ride_segments import _STUBS
from tests.e2e.test_virtual_ride_sources import _DEVICES, HR_STRAPS, SPRINT

PHONES = [(320, 640), (360, 640), (390, 844), (600, 960), (640, 360), (740, 360), (844, 390), (932, 430)]
# the ride's frame on the site's own page: an iPhone 14, a 15 Pro Max, a Pixel 7, the largest iPhones by their size; a
# phone on its side
ON_THE_PAGE = [(366, 504), (406, 579), (388, 679), (416, 602)]
PHONES += [*ON_THE_PAGE, (696, 448)]
TABLETS_AND_WINDOWS = [(768, 1024), (820, 1180), (1024, 768), (800, 600), (900, 700), (1024, 600)]
TABLETS_AND_WINDOWS += [(696, 920), (936, 650)]  # the same frame on an iPad
# a small window; one made wider at the same height: what is measured once is measured anew
TABLETS_AND_WINDOWS += [(740, 700), (1060, 800), (1300, 800)]
COMPUTERS = [(1200, 720), (1280, 720), (1366, 657), (1920, 1080)]
SIZES = PHONES + TABLETS_AND_WINDOWS + COMPUTERS

# what may come over an ordinary ride -- a trainer and a strap, an hour ridden --, one at a time, then all at once
EVERYWHERE = [
    *["long", "plain", "devices", "segment", "segments", "gear", "noSite", "trouble", "wind", "find", "said", "stars"],
    *["light", "demo", "cadence", "direct", "segment+said"],
]
STATES = {
    "free": [*EVERYWHERE, "lock", "segment+gear+lock+wind+trouble+noSite+find"],
    "race": [
        *EVERYWHERE,
        "cooling",
        "ghosts",
        "watching+street",  # a street's name in two lines under the map, then none
        "watching+nameless",
        "another+nameless",  # on to a rider with a longer name, nothing else changed
        "watching+ghosts",
        "segment+gear+ghosts+wind+trouble+noSite+find",
    ],
    "plan": [*EVERYWHERE, "asked", "segment+gear+wind+trouble+noSite+find"],
}
# each puts its plate up as the ride does; `after` is for those the ride's own loop would take down again
_SHOW = """() => {
  const every = window.every ||= Sensors.devs.slice(), ordinary = [every[0], every[2]], segments = Segs.on;
  // the ride's own lines come by its clock and not the test's: none but the test's is said
  const say = window.sayIt ||= toast; window.toast = () => {};
  const street = streetAt, long = 'Ridden street, its upper road';
  const trainer = Sensors.trainer, trouble = Trainer.trouble, show = id => () => $(id).classList.remove('hidden');
  const holds = { ctrl: true, ergRange: [0, 2000], status: 'online', roles: new Set(['trainer', 'power']), at: {} };
  const watch = (b, name) => { Object.assign(b, { remote: true, watchable: true, uid: 5, name }); Watch.start(b); };
  window.shown = new Set();
  window.plain = () => {
    Watch.stop(); Sensors.trainer = trainer; Trainer.trouble = trouble; rideWind = null; PowerLock.on = false;
    streetAt = street;
    Sensors.devs = ordinary.slice(); every.forEach(d => { d.gear = null; }); every[0].powerV = 250;
    every[0].roles = new Set(['trainer', 'power', 'cadence']); Segs.on = [];
    raceT = 4325; Object.assign(me.stats, { dist: 45600, gain: 840, t: 4325, sumP: 4325 * 245 }); me.lap = 6;
    settings.cadSpeed = 'physics'; toastT = 0; $('#toast').classList.remove('show');
    ['#hudFind', '#hudStars', '#btnLight', '#ghostBanner'].forEach(s => $(s).classList.add('hidden'));
    $('#hud').classList.remove('stars-on');
  };
  window.states = {
    plain: () => {},
    devices: () => { Sensors.devs = every.slice(); },
    segment: () => { Segs.on = segments.slice(0, 1); },
    segments: () => { Segs.on = segments; },
    long: () => { every[0].powerV = 1250; raceT = 12325; me.stats.dist = 123400; me.stats.gain = 1840; me.lap = 38; },
    street: () => { streetAt = () => ({ ru: long, kk: long, en: long }); },
    nameless: () => { streetAt = () => null; },
    gear: () => { every[0].gear = { f: 2, r: 11, fn: 2, rn: 11, F: 2, R: 11 }; },
    trouble: () => { Trainer.trouble = () => 'control'; trainerSaid = 'control'; },
    wind: () => { rideWind = { from: 90, ms: 5 }; },
    said: () => say(t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' }), 5),
    demo: () => { Sensors.devs = []; },
    cadence: () => { every[0].roles = new Set(['cadence']); Sensors.devs = every.slice(0, 1); },
    direct: () => { states.cadence(); settings.cadSpeed = 'direct'; gearF = 2; gearR = 11; },
    lock: () => { Sensors.trainer = () => holds; PowerLock.on = true; PowerLock.w = 1250; },
    watching: () => watch(bots[0], 'Rider A'),
    another: () => watch(bots[1], 'Rider number three'),
  };
  window.after = {
    noSite: show('#noSiteBanner'), cooling: show('#coolBanner'), ghosts: show('#ghostBanner'), find: show('#hudFind'),
    light: show('#btnLight'), stars: () => { $('#hud').classList.add('stars-on'); show('#hudStars')(); },
    asked: () => { const line = $('#tCad'); show('#tCad')(); line.style.visibility = '';
      line.textContent = [t('plan.cadLine', { c: '85-95' }), t('plan.hrLine', { h: '145-155' })].join(', '); },
  };
}"""
# the state put up and let settle -- two frames: the page measures its own plates between them --, then where each
# plate's words, pictures and buttons are drawn, and which of them are wrong
_LOOK = """async (names) => {
  const next = () => new Promise(done => realFrame(() => setTimeout(done)));
  plain(); names.forEach(n => states[n] && states[n]());
  for (let i = 0; i < 2; i++) {
    fresh(); updateModeUI(); updateHUD(readInput(), .12); renderLock(); names.forEach(n => after[n] && after[n]());
    await next();
  }
  const hud = $('#hud'), out = [], ink = new Map(), PLATE = '.panel, .lockrow, .avg, .vol, .ib, #hudFind, #profile';
  const seen = e => { const c = getComputedStyle(e), r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && c.visibility === 'visible' && +c.opacity > .05 && !e.closest('#tags'); };
  const called = e => e.id || String(e.className || e.tagName).trim().split(' ')[0];
  hud.querySelectorAll('*').forEach(e => { if (e.id && seen(e)) shown.add(e.id); });
  const put = (e, [l, t, r, b]) => {
    let plate = null;
    for (let x = e; x !== hud; x = x.parentElement) {
      if (x.matches(PLATE)) plate = x;
      if (getComputedStyle(x).overflow === 'visible') continue;
      const c = x.getBoundingClientRect();
      [l, t, r, b] = [Math.max(l, c.left), Math.max(t, c.top), Math.min(r, c.right), Math.min(b, c.bottom)];
    }
    if (!plate || r - l < 1 || b - t < 1) return;
    if (!ink.has(plate)) ink.set(plate, []);
    ink.get(plate).push([l, t, r, b, e]);
    if (l < -1 || t < -1 || r > innerWidth + 1 || b > innerHeight + 1) out.push('off the screen: ' + called(e));
  };
  const words = document.createTreeWalker(hud, NodeFilter.SHOW_TEXT);
  for (let n; (n = words.nextNode());) {
    const e = n.parentElement, tall = parseFloat(getComputedStyle(e).fontSize) * .72, range = document.createRange();
    if (!n.data.trim() || !seen(e)) continue;
    range.selectNodeContents(n);
    for (const r of range.getClientRects()) {
      const middle = (r.top + r.bottom) / 2; put(e, [r.left, middle - tall / 2, r.right, middle + tall / 2]);
    }
    if (e.matches('.nm')) continue;  // a rider's name, as long as they like
    // a pixel cut off is not seen, but the browser puts its dots for a tenth of one; a device's name may be cut short
    const { overflowX, textOverflow } = getComputedStyle(e), dots = textOverflow === 'ellipsis' && !e.closest('.srcs');
    const whole = range.getBoundingClientRect().width - e.getBoundingClientRect().width;
    const over = dots ? whole : e.scrollWidth - e.clientWidth;
    if (overflowX !== 'visible' && over > (dots ? .02 : 1))
      out.push('cut: ' + called(e) + ' "' + n.data.trim() + '" by ' + over.toFixed(2));
  }
  for (const e of hud.querySelectorAll('canvas, button, input')) {
    if (!seen(e) || e.id === 'btnLock') continue;  // the lock is its whole plate
    const r = e.getBoundingClientRect(); put(e, [r.left, r.top, r.right, r.bottom]);
    if (e.matches('button') && Math.min(r.width, r.height) < 24) out.push('small: ' + called(e));
  }
  const plates = [...ink], lies = (a, one, b, other, least = 1) => {
    const wide = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), high = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
    if (wide > least && high > 1)
      out.push([called(one), called(a[4]), 'over', called(other), called(b[4]), Math.round(wide), Math.round(high)]
        .join(' '));
  };
  plates.forEach(([one, inks], i) => {
    for (const [other, others] of plates.slice(i + 1))
      for (const a of inks) for (const b of others) lies(a, one, b, other);
    // two figures of one row less than two pixels apart: read as one
    const words = inks.filter(a => !a[4].matches('canvas, button, input'));
    words.forEach((a, k) => words.slice(k + 1).forEach(b => { if (a[4] !== b[4]) lies(a, one, b, one, -2); }));
  });
  // the riders' table on the corner of the line that names the one watched: the page measures the way out of it
  const ground = id => { const r = $(id).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, $(id)]; };
  lies(ground('#board'), $('#board'), ground('#watchBar'), $('#watchBar'));
  return [...new Set(out)];
}"""


def _known(mode: str, size: tuple[int, int], state: str, what: str) -> bool:
    """What does not fit and waits for the maintainer's word (2026-12-25); nothing may join it."""
    # on a phone this low a line said comes over the plates for its few seconds
    if size in ((320, 640), (360, 640), *ON_THE_PAGE) and "over toast" in what:
        return True
    # in a workout on the site's own page nothing more has room between the target and the map's card
    if size in ON_THE_PAGE[:2] and mode == "plan" and ("segment" in state or state in ("noSite", "find")):
        return True
    # a third line under a watched rider's plates, the smallest phone on its side or the site's own page
    return size in ((640, 360), (366, 504)) and state == "watching+ghosts"


def _under_way(page: Page, mode: str) -> None:
    if mode == "plan":
        _ride_plan(page, GEAR_PLAN + [GEAR_PLAN[-1]] * 10)
    page.evaluate(
        "mode => { settings.mode = mode; $('#bots').value = mode === 'race' ? '6' : '0'; startRace(); }", mode
    )
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 3", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const first = Segs.on.find(x => x.seg.id === 11);
            Segs.step(first.s0 - 1, first.s0 + .5, .15, { P: 250 });
            me.s = 1600; me.v = 11; bots.forEach((b, i) => { b.s = me.s + (i - 3) * 25; b.v = 10; b.P = 250; });
            for (let i = 0; i < 4; i++) drawFrame(50); }"""
    )
    page.evaluate(_SHOW)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_no_plate_of_the_ride_lies_on_another_or_is_cut(page: Page, live_server, browser_name: str, lang: str):
    if browser_name != "chromium" or E2E_SKIN != "light":
        pytest.skip("the sweep runs once: the ride has one look in every skin, each browser's own tests sample it")
    page.add_init_script("window.realFrame = window.requestAnimationFrame.bind(window)")
    _trainer_in_its_menu(page, live_server, lang)
    page.wait_for_function("document.fonts.status === 'loaded'", polling=100)
    come_and_go = set(page.evaluate("[...$('#hud').querySelectorAll('.hidden[id]')].map(e => e.id)"))
    segments = [[11, "Ridden", 800, 1800], [12, "Next", 1700, 2300], [13, "Then", 1900, 2500]]
    page.evaluate(_STUBS, {"route": "center", "segs": segments})
    page.add_style_tag(content="#hud * { transition: none !important }")  # a line said is measured whole, not coming
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate(_DEVICES, SPRINT + HR_STRAPS)
    wrong, shown = [], set()
    for mode, states in STATES.items():
        _under_way(page, mode)
        for size in SIZES:
            page.set_viewport_size({"width": size[0], "height": size[1]})
            for state in [*states, states[0]]:  # each size begins with the words the last one ended with
                if state.count("+") > 1 and size in PHONES:
                    continue  # so much at once has no room on a phone
                found = [f for f in page.evaluate(_LOOK, state.split("+")) if not _known(mode, size, state, f)]
                wrong += [f"{mode}, {size[0]}x{size[1]}, {state}: {what}" for what in found]
        shown |= set(page.evaluate("[...shown]"))
        page.evaluate("() => { plain(); startMenu(); }")
    assert not wrong, f"{len(wrong)}:\n" + "\n".join(wrong[:60])
    assert come_and_go <= shown, f"no state shows {json.dumps(sorted(come_and_go - shown))}: add one to STATES"
