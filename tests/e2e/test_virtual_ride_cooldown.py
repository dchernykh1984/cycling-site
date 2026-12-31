"""After the line: a ride together never ends by itself, and a race lets its riders cool down."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from trainer import cooldown

# a ride or a race gathered on the page, its start `wait` ms away: a moment, or a while ago
_GATHERED = """([kind, route, event, finishM, wait = 500]) => {
    const at = Date.now() + wait;
    groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind,
        ...(finishM ? { startM: 0, finishM, controls: [] } : {}),
        race: event ? { event: { id: 3, title: { ru: 'Kubok', kk: 'Kubok', en: 'Cup' }, url: '/ru/calendar/3/' },
            mode: 'group', draftBetween: true, me: null } : null };
    routeSel = route; startRace();
}"""


def _riding(page: Page, kind: str, route: str, event: bool = False, finish_m: int | None = None):
    page.evaluate(_GATHERED, [kind, route, event, finish_m])
    page.wait_for_function("phase === 'countdown'", polling=100)
    # five minutes in: a ride or race together's time is the real time from its start (js/loop.js), so the start then
    page.evaluate("() => { phase = 'race'; cdT = -1; raceT = 300; groupRide.startAt = Date.now() - 300e3; me.v = 10; }")


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_on_a_loop_laps_on_until_its_rider_ends_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    # past its line, and past it again: nothing ends, nothing is saved, the laps go on, each said
    after = page.evaluate(
        """() => { const lap = world.FIN - world.S0, said = [], sayLap = rideHooks.lap;
            rideHooks.lap = n => { said.push(n); sayLap(n); };
            me.s = world.FIN - .5; me.stats.dist = lap - .5; drawFrame(200);
            me.s = world.FIN + world.T.L - .5; me.stats.dist = 2 * lap - .5; drawFrame(200);
            rideHooks.lap = sayLap;
            return [phase, me.finishT, !!me.cooling, me.lap, Records.data.history.length, said]; }"""
    )
    assert after == ["race", None, False, 2, 0, [2, 3]], after
    # the lap's number stays on the screen though a sight by the line comes up as it is said
    said = page.evaluate(
        """() => { rideHooks.lap(4); rideHooks.sight({ name: 'Tower', side: 'right', s: me.s + 200 });
            drawFrame(200); return $('#toast').textContent; }"""
    )
    assert said == page.evaluate("t('hud.lapToast', { n: 4 })"), said
    expect(page.locator("#resM")).to_be_hidden()
    # its rider ends it from the pause menu, and it is saved then, its whole distance in
    page.click("#btnPause")
    expect(page.locator("#pauseHint")).to_have_text(page.evaluate("t('pause.groupRideLoop')"))
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    saved = page.evaluate("() => [phase, Records.data.history.length, Records.data.history[0].dist]")
    assert saved[:2] == ["done", 1] and saved[2] > 13, saved


# the race over at its line: [phase, a finish time, cooling, rides saved, what the toast says]
_OVER = """() => { me.s = world.FIN - .5; drawFrame(200);
    return [phase, me.finishT != null, !!me.cooling, Records.data.history.length,
        document.querySelector('#toast').textContent]; }"""


@pytest.mark.django_db(transaction=True)
def test_a_race_on_a_loop_says_its_finish_and_is_saved_from_the_pause_with_its_cool_down(page: Page, live_server):
    """(the maintainer, 2026-12-05) Its results came at once on a big card and went to Strava, the cool-down after its
    line written nowhere: the race's finish and the result are said over the road, then a reminder to cool down, the
    ride going on; the pause saves it, cool-down and all, and shows its results."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", event=True)
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.group')"))  # the start's own word said first
    over = page.evaluate(_OVER)
    assert over[:4] == ["race", True, True, 0], over  # nothing saved yet
    assert over[4].startswith(page.evaluate("t('race.over').split('\\n')[0]")), over
    expect(page.locator("#resM")).to_be_hidden()
    banner = page.locator("#coolBanner")
    expect(banner).to_be_visible()
    expect(banner).to_have_text(page.evaluate("t('hud.raceOver')"))
    # the result said, then the reminder, on the ride's clock
    page.evaluate("() => { for (let i = 0; i < 70; i++) drawFrame(100); }")  # 7 s, a frame's step at most each
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('race.coolDown')"))
    # the rider rides on at their own power, finished once, saved not yet
    moved = page.evaluate(
        """() => { const s = me.s, t = me.finishT; world.lms = []; // a sight told on the way takes the reminder's place
            for (let i = 0; i < 10; i++) drawFrame(200);
            me.s = world.FIN + world.T.L; drawFrame(200);
            return [me.s > s, me.finishT === t, Records.data.history.length, phase]; }"""
    )
    assert moved == [True, True, 0, "race"], moved
    page.click("#btnPause")
    expect(page.locator("#pauseHint")).to_have_text(page.evaluate("t('pause.cool')"))
    expect(page.locator("#btnFinish")).to_have_text(page.evaluate("t('pause.finish')"))
    expect(page.locator("#btnQuit")).to_have_text(page.evaluate("t('pause.quit')"))
    page.click("#btnFinish")
    # saved once, its track run on past its line -- the cool-down in it -- and its results shown with its event
    saved = page.evaluate(
        "[phase, !!me.cooling, Records.data.history.length, me.track[me.track.length - 1][0] > me.finishT]"
    )
    assert saved == ["done", False, 1, True], saved
    expect(page.locator("#resM")).to_be_visible()
    expect(banner).to_be_hidden()
    expect(page.locator("#toast")).not_to_have_class(re.compile(r"\bshow\b"))  # the reminder gone with the cool-down
    link = page.locator("#resEvent a")
    expect(link).to_have_attribute("href", "/en/calendar/3/")
    expect(link).to_have_text(page.evaluate("t('res.eventLink')"))


# A race just over, its rider doing something else for `away` seconds and then riding on for twenty-five: what is read
# on their own ride's screen, line after line, and for how many seconds. Two sights were come up to at the line, one of
# them passed within the first second; steps of the page's own, nothing drawn
_READ_PAST_THE_LINE = """([doing, away]) => {
    const hide = on => Object.defineProperty(document, 'hidden', { configurable: true, get: () => on });
    const look = { watching: on => { Watch.who = on ? {} : null; }, hidden: hide,
        paused: on => { paused = on; } }[doing];
    const read = new Map(), step = (ms, seen, frame) => {
        takeTime(ms); const { dt } = rideStep(performance.now()); if (frame) toastTick(dt);
        const el = $('#toast'), text = el.textContent.split('\\n')[0];
        if (seen && el.classList.contains('show')) read.set(text, (read.get(text) || 0) + dt); };
    toast('', .01); toastTick(1); world.lms = [];
    Object.assign(me, { s: world.FIN - 1, v: 10, finishT: null, cooling: false, coolDue: false, sightsDue: [] });
    while (me.finishT == null) step(100, true, true);
    for (const [name, m] of [['Passed', 5], ['Tower', 900]]) rideHooks.sight({ name, side: 'right', s: me.s + m });
    if (doing === 'frozen') step(away * 1000, true, true);
    else {
        if (look) look(true);
        for (let i = 0; i < away * 5; i++) step(200, !look, doing !== 'hidden');
        if (look) look(false);
    }
    for (let i = 0; i < 125; i++) step(200, true, true);
    return [...read];
}"""


@pytest.mark.django_db(transaction=True)
def test_a_race_s_last_words_its_reminder_and_the_sights_are_each_read_whole(page: Page, live_server):
    """Whatever the rider does past the line, for however long, the reminder to cool down is read whole on their own
    ride's screen, and then a sight still ahead: said late, once back from watching another, the reminder was cut by the
    sight; later still, it cut the sight in the frame that said it; said to a hidden page, neither was read (review,
    three times)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    page.evaluate("() => { groupRide = null; }")  # a race of one's own from here: a pause stops it
    over, reminder, tower, frozen_from = page.evaluate(
        "[t('race.over').split('\\n')[0], t('race.coolDown'), t('sight.right', { name: 'Tower' }), FROZEN_S]"
    )
    for doing in ("riding", "watching", "hidden", "paused", "frozen"):
        for away in (3, 8.4, 13, 22):
            read = page.evaluate(_READ_PAST_THE_LINE, [doing, away])
            frozen = [[page.evaluate("s => t('ride.frozen', { t: fmtTime(s) })", away), 6]]
            # its first words may be gone by while another ride, or the pause's window, is on the screen
            said = [line for line in read if line[0] != over]
            froze = doing == "frozen" and away > frozen_from
            wanted = [*(frozen if froze else []), [reminder, 6], [tower, 4.5]]
            assert [line for line, _ in said] == [line for line, _ in wanted], (doing, away, read)
            assert all(abs(a[1] - b[1]) < 0.35 for a, b in zip(said, wanted, strict=True)), (doing, away, read)
            if doing in ("riding", "hidden"):
                assert read[0][0] == over and abs(read[0][1] - 6) < 0.35, (doing, away, read)


@pytest.mark.django_db(transaction=True)
def test_what_still_waits_its_turn_is_said_neither_over_the_results_nor_in_the_next_ride(page: Page, live_server):
    """A sight left waiting as its ride was left for the menu was told of in a ride together entered after its start, on
    a route that has no such sight (review); a race's reminder to cool down is the race's own, too."""
    _trainer_in_its_menu(page, live_server)
    said = """() => { const said = []; for (let i = 0; i < 100; i++) {
        takeTime(200); rideStep(performance.now()); toastTick(.2); said.push($('#toast').textContent); }
        return { tower: said.some(words => words.includes('TV tower')),
            reminder: said.includes(t('race.coolDown')) }; }"""
    nothing = {"tower": False, "reminder": False}
    _riding(page, "race", "center")
    page.evaluate(_OVER)  # the old TV tower come up to right past the line, waiting for the race's last words
    assert page.evaluate("me.sightsDue.length") == 1
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    assert page.evaluate(said) == nothing
    page.evaluate("startMenu()")
    _riding(page, "race", "center")  # the same route, its world the one just ridden: the tower is by its start, too
    assert page.evaluate(said) == {"tower": True, "reminder": False}
    page.evaluate(_OVER)
    assert page.evaluate("me.sightsDue.length") == 1
    page.click("#btnPause")
    page.click("#btnQuit")
    page.evaluate(_GATHERED, ["ride", "small-ring", False, None, -60_000])
    page.wait_for_function("phase === 'countdown'", polling=100)  # its first step rides on: no countdown for it
    assert page.evaluate(said) == nothing
    assert page.evaluate("phase") == "race"


@pytest.mark.django_db(transaction=True)
def test_a_race_over_and_left_unsaved_keeps_nothing(page: Page, live_server):
    """Leaving a race over without saving it keeps neither the race nor its cool-down, as with any other ride."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    assert page.evaluate(_OVER)[:4] == ["race", True, True, 0]
    page.click("#btnPause")
    page.click("#btnQuit")
    assert page.evaluate("[phase, Records.data.history.length]") == ["menu", 0]


# what a saved ride sends to the site, caught: a member signed in, the site's answer a ride with nothing more
_CATCH_SAVE = """() => { Records.synced = true; globalThis.sent = null;
    Site.post = (url, body) => {
        if (url === '/rides') sent = body;
        return Promise.resolve({ ride: { id: 1 }, records: [] });
    };
    Site.get = () => new Promise(() => {}); }"""
# a figure of the results by the key of its words
_TILE = "name => [...$('#resStats').children].find(e => e.lastChild.textContent === t(name)).firstChild.textContent"


@pytest.mark.django_db(transaction=True)
def test_a_race_s_power_peaks_and_top_pulse_are_the_whole_ride_s_its_cool_down_s_too(page: Page, live_server):
    """(#810; the maintainer, 2026-12-31) A cool-down counts everywhere but in the race's result: a sprint in it is a
    peak as in any other ride. Its time, its distance and its average power stay the race's."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    page.evaluate("() => { Object.assign(me.stats, { maxHR: 150, sumHR: 140, nHR: 1 }); }")
    assert page.evaluate(_OVER)[:3] == ["race", True, True]
    race = page.evaluate(
        "() => { const r = world.result.ride; return [r.time, Math.round(r.dist * 1000), r.avgPower]; }"
    )
    page.evaluate(_CATCH_SAVE)
    page.click("#btnPause")
    # a minute of the race at 200 W, a minute after its line at 400
    page.evaluate(
        """() => { me.powerLog = [...Array(60).fill(200), ...Array(60).fill(400)];
            Object.assign(me.stats, { maxHR: 180, maxV: 16 }); }"""
    )
    page.click("#btnFinish")
    assert page.evaluate("[sent.duration_s, sent.distance_m, sent.avg_power_w]") == race
    sent = page.evaluate("[sent.peak_5s_w, sent.peak_1m_w, sent.max_hr_bpm, sent.max_speed_kmh]")
    assert sent == [400, 400, 180, 57.6], sent
    # its card says the same tops as the records under it: "top 32.4 km/h" stood over a new record of 57.6 (review)
    assert page.evaluate(_TILE, "res.maxKmh") == page.evaluate("fmt1(57.6)")
    assert page.evaluate(_TILE, "res.hr") == "140 / 180"
    # every peak the site keeps goes, a sprint's to the hour's (the maintainer, 2026-12-18; 4 and 15 min, 2026-12-19):
    # longer than the ride, none
    peaks = page.evaluate("Object.keys(sent).filter(k => k.startsWith('peak_')).map(k => [k, sent[k]])")
    assert len(peaks) == 14 and dict(peaks)["peak_30s_w"] == 400 and dict(peaks)["peak_2m_w"] == 300, peaks
    assert dict(peaks)["peak_4m_w"] is None and dict(peaks)["peak_15m_w"] is None, peaks


@pytest.mark.django_db(transaction=True)
def test_a_kids_race_s_results_count_the_stars_its_cool_down_took_too(page: Page, live_server):
    """(#810 review) The ride's screen counted on past the line, 135 stars, and its results said 125."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "flower-kitties")
    assert page.evaluate(_OVER)[:3] == ["race", True, True]
    taken = page.evaluate("world.fair.starsGot += 2")
    page.click("#btnPause")
    page.click("#btnFinish")
    assert page.evaluate(_TILE, "res.stars") == str(taken)


@pytest.mark.django_db(transaction=True)
def test_a_cool_down_s_climb_is_one_number_on_the_page_and_on_the_site(page: Page, live_server):
    """(#810 review) Summed step by step, 25.5 m came out a hair under their half on the page, and the whole climb in
    its file a metre short of the site's."""
    _trainer_in_its_menu(page, live_server)
    track = [[i, 43.2, 76.9, round(1000 + 0.3 * i, 1), 7200 + 8 * i, 8, 100, 80, 120] for i in range(2, 88)]
    site = cooldown.ridden("race", 7200, track)
    assert site["cooldown_climb_m"] == 25.5
    assert page.evaluate("track => coolDownOf(track, 7200).gain", track) == 25.5


@pytest.mark.django_db(transaction=True)
def test_a_ride_s_day_is_the_one_it_began_on_its_cool_down_and_pauses_counted_back_too(page: Page, live_server):
    """(#810 review) A race begun at 23:40, its line at 23:55 and its cool-down over at 00:20 is the evening's: counted
    back from its end by the race's own fifteen minutes, it went into the next day's training."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    page.evaluate(_OVER)
    day = page.evaluate(
        """() => { const midnight = new Date(2026, 5, 2).getTime(); Date.now = () => midnight + 20 * 60e3;
            raceT = 35 * 60; pausedT = 5 * 60;
            return Records.bodyOf({ ...world.result.ride, time: 15 * 60 }, {}).ridden_on; }"""
    )
    assert day == "2026-06-01"


# the top plate as it is read, 0..1 of its bar, where the last mark drawn on the strip stands, 0..1 of it -- the rider's
# own --, and the metres ridden
_ON_SCREEN = """() => {
    const proto = CanvasRenderingContext2D.prototype, arc = proto.arc; let mark = null;
    proto.arc = function (x, ...rest) { mark = x / this.canvas.width; return arc.call(this, x, ...rest); };
    try { drawFrame(200); drawProfile(); } finally { proto.arc = arc; }
    return { km: $('#vDist').textContent, of: $('#uDist').textContent, bar: parseFloat($('#vProg').style.width) / 100,
        mark, m: me.stats.dist }; }"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("finish_m", [None, 2000])
def test_past_a_race_s_line_the_kilometres_the_bar_and_the_strip_go_on(page: Page, live_server, finish_m):
    """(#810) They stood at the finish through all the cool-down, as if the ride were over: from the line on they are
    the ride's own, the bar and the strip a lap's -- a race with a finish of its own ran along its own stretch alone."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", finish_m=finish_m)
    race, lap = page.evaluate("[world.FIN - world.S0, world.T.L]")
    assert race == pytest.approx(finish_m or lap, abs=1)
    at = "m => { me.s = world.S0 + m; me.stats.dist = m; }"
    page.evaluate(at, race / 2)
    before = page.evaluate(_ON_SCREEN)
    told = "([m, all]) => [fmt1(m / 1000), all ? t('hud.ofKm', { total: fmt1(all / 1000) }) : t('u.km')]"
    assert [before["km"], before["of"]] == page.evaluate(told, [before["m"], race]), before
    assert before["bar"] == pytest.approx(0.5, abs=0.01) and before["mark"] == pytest.approx(0.5, abs=0.01), before
    page.evaluate(_OVER)
    for on in (500, 900, lap + 700):  # metres past the line, more than a lap of them too
        page.evaluate(at, race + on)
        after = page.evaluate(_ON_SCREEN)
        assert after["m"] == pytest.approx(race + on, abs=5) and after["m"] >= race + on, (on, after)
        assert [after["km"], after["of"]] == page.evaluate(told, [after["m"], None]), after
        round_it = after["m"] % lap / lap
        assert after["bar"] == pytest.approx(round_it, abs=0.01), (on, after)
        assert after["mark"] == pytest.approx(round_it, abs=0.01), (on, after)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("finish_m", [None, 2000])
def test_a_watched_rider_past_the_race_s_line_rides_on_in_their_kilometres(page: Page, live_server, finish_m):
    """(#810) As the rider's own do: the race's whole way was the most that was told of them, and their mark stood at
    the end of its strip while the watcher's own race was on."""
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", finish_m=finish_m)
    page.evaluate("m => { me.s = world.S0 + m; }", 500)
    race = page.evaluate("[world.FIN - world.S0, world.T.L]")
    page.evaluate(_ANOTHER, [page.evaluate("world.FIN") + 500, 280])
    page.evaluate("() => { MP.riders[0].watchable = true; mpSyncRemotes(); drawFrame(100); }")
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100)")
    assert page.evaluate("Watch.who && Watch.who.uid") == 2
    shown = page.evaluate(_ON_SCREEN)
    ridden, lap = page.evaluate("[Watch.who.s - world.S0, world.T.L]")
    assert ridden > race[0] + 499
    assert [shown["km"], shown["of"]] == page.evaluate("m => [fmt1(m / 1000), t('u.km')]", ridden), (shown, ridden)
    assert shown["bar"] == pytest.approx(ridden % lap / lap, abs=0.01), shown
    assert shown["mark"] == pytest.approx(ridden % lap / lap, abs=0.01), shown
    # the strip under the marks is of those metres, and the race's again once the watching is over
    drawn = """() => { drawProfile(); const was = JSON.stringify(profScale);
        drawProfileBase(); return was === JSON.stringify(profScale); }"""
    assert page.evaluate(drawn)
    page.evaluate("Watch.stop(false)")
    own = page.evaluate(_ON_SCREEN)
    assert own["mark"] == pytest.approx(page.evaluate("me.s - world.S0") / race[0], abs=0.01), own
    assert page.evaluate(drawn)


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_has_no_finish_its_host_s_own_included(page: Page, live_server):
    """(the maintainer, 2026-12-05) A coffee ride has no finish -- "just ride as long as you like": past the finish its
    host gave it the ride goes on, written on, until its rider saves it from the pause."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => { const at = Date.now() + 500;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind: 'ride', race: null, startM: 0,
                finishM: 2000, controls: [] };
            routeSel = 'center'; startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    past = page.evaluate(
        """() => { phase = 'race'; cdT = -1; raceT = 300; groupRide.startAt = Date.now() - 300e3; me.v = 10;
            me.s = world.S00 + 2000 - .5; drawFrame(200); me.s = world.S0 + world.T.L - .5; drawFrame(200);
            return [phase, me.finishT, !!me.cooling, Records.data.history.length, world.endless]; }"""
    )
    assert past == ["race", None, False, 0, True], past
    expect(page.locator("#coolBanner")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_ended_asks_its_results_once(page: Page, live_server):
    """(review, 2026-12-05) Ended from the pause, a ride together is saved at once and its results asked; the ask its
    finish made 2.5 s on started a second chain beside the first, both asking every 2 s while anyone rode on."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    asked = page.evaluate(
        """() => { const asks = [], waits = [], was = [setTimeout, Site.get];
            Site.get = url => { asks.push(url); return new Promise(() => {}); };  // the first ask still under way
            setTimeout = (f, ms) => { waits.push([f, ms]); return 0; };
            try {
                me.finishT = raceT; finishRace();
                waits.filter(([, ms]) => ms === 2500).forEach(([f]) => f());  // the finish's own ask, 2.5 s on
            } finally { [setTimeout, Site.get] = was; }
            return asks.filter(url => url.endsWith('/results')).length; }"""
    )
    assert asked == 1, asked


@pytest.mark.django_db(transaction=True)
def test_a_group_race_lists_a_rider_cooling_down_at_their_time_at_the_line_and_those_who_saved_and_left(
    page: Page, live_server
):
    """(the maintainer, 2026-12-05) Past the line the riders cool down before saving: one riding on past it, not saved
    yet, is listed at their time at the line -- not "on the way" at a time reckoned from where they are --, and a member
    who saved theirs and left the road stays in the list shown when the ride is saved."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    # the group's results answered before the finish: it asks for them 2.5 s on too
    page.evaluate(
        """() => { const get = Site.get;
            Site.get = function (path) {
                return path.endsWith('/results') ? Promise.resolve({ finished: [
                    { user_id: 3, name: 'Vera', duration_s: 290, finished_at: '', group: '', female: true }] })
                    : get.call(this, path);
            }; }"""
    )
    assert page.evaluate(_OVER)[:3] == ["race", True, True]
    page.evaluate(
        """() => { MP.riders = [{ user_id: 2, name: 'Organizer', route: 'center', distance_m: world.FIN + 300,
                speed_ms: 5, cadence_rpm: 80, power_w: 100, lane_m: 2, finished_s: 280, age_s: 0 }];
            mpSyncRemotes(); }"""
    )
    rows = page.locator("#resList li")
    expect(rows).to_have_count(3)
    organizer = rows.filter(has_text="Organizer")
    expect(organizer).to_contain_text(page.evaluate("fmtTime(280)"))
    expect(organizer).not_to_contain_text(page.evaluate("t('res.onTheWay')"))
    assert page.evaluate("MP.resultsFor") is None  # everyone has a time: asked no more
    # Vera's result gone from the list as it was drawn from the road alone, the ride saved: listed again. Drawn once
    # the finish's own ask has come: coming after it, it listed her again (CI, 2026-12-06)
    page.wait_for_timeout(2600)
    page.evaluate("() => renderRaceList(raceList())")
    expect(rows).to_have_count(2)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(rows).to_have_count(3)
    expect(rows.filter(has_text="Vera")).to_contain_text(page.evaluate("fmtTime(290)"))


# another member on the road of the group: [their metres, their time at the line, for how long their page is silent,
# how old the state of one who is not silent is]
_ANOTHER = """([m, home, silent, age]) => { MP.riders = [{ user_id: 2, name: 'Organizer', route: 'center',
        distance_m: m, speed_ms: silent ? 0 : 5, cadence_rpm: 80, power_w: 100, lane_m: 2, finished_s: home,
        group_id: 9, age_s: silent || age || 0, away: !!silent }];
    mpSyncRemotes(); }"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", ["ride", "race"])
def test_a_rider_still_on_the_road_heads_for_a_time_in_a_race_and_for_none_in_a_ride_together(
    page: Page, live_server, kind: str
):
    """(audit, 2026-12-24) A ride together has no finish, and its results still gave a rider on the road a time: an
    hour and forty to a line that is not there."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, kind, "center")
    page.evaluate(_ANOTHER, [300, None])
    page.evaluate("() => { me.finishT = raceT; world.result = {}; renderRaceList(raceList()); }")
    said = page.locator("#resList li", has_text="Organizer").locator("> span").last.text_content() or ""
    assert said.startswith(page.evaluate("t('res.onTheWay')")), said
    assert bool(re.search(r"\d", said)) is (kind == "race"), said


@pytest.mark.django_db(transaction=True)
def test_who_crossed_first_is_first_before_the_site_has_said_their_time(page: Page, live_server):
    """(review) The place said at the line counted before me only those whose time the site had passed on; who crossed a
    second ahead has none yet, and the second home of two was told "place 1 of 2"."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    page.evaluate(_ANOTHER, [page.evaluate("world.FIN") + 8, None])
    page.evaluate(_OVER)
    assert page.evaluate("[world.result.place, world.result.list.length]") == [2, 2]


# the group's results as the site gives them: `home`, who has saved their ride; refused while there is none
_RESULTS = """() => { window.home = null; const get = Site.get;
    Site.get = function (path) {
        if (!path.endsWith('/results')) return get.call(this, path);
        return window.home ? Promise.resolve({ finished: window.home }) : Promise.reject(new Error('no site'));
    }; }"""
_VERA_HOME = """() => { window.home = [{ user_id: 3, name: 'Vera', duration_s: 290, finished_at: '', group: '',
    female: true }]; }"""


@pytest.mark.django_db(transaction=True)
def test_the_second_home_of_a_race_is_told_no_first_place_with_the_winner_saved_and_gone(page: Page, live_server):
    """(review, 2026-12-25) The place at the line was counted among those on the road: the winner had saved their ride
    and left, and the second rode the whole cool-down as "place 1 of 2". It is said as the site tells who is home."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    page.evaluate(_RESULTS)
    page.evaluate(_VERA_HOME)
    page.evaluate(_ANOTHER, [300, None])
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.group')"))  # the start's own word said first
    over = page.evaluate(_OVER)[4]
    page.evaluate(_ANOTHER, [300, None])  # the road's news of every second: they are behind
    assert not re.search(page.evaluate("t('res.place', { p: 1, n: 2 })"), over), over
    second = page.evaluate("t('res.place', { p: 2, n: 3 })")
    expect(page.locator("#toast")).to_have_text(over + second)


# the places before the names of the results' list
_NUMBERS = "rows => rows.map(li => li.children[0].textContent)"


@pytest.mark.django_db(transaction=True)
def test_a_race_is_won_by_nobody_while_the_site_is_silent(page: Page, live_server):
    """(review, 2026-12-25) With the site gone since before the finish the others stood on the road where it had last
    seen them: the results told the rider they had won, with the first place, until the site was back."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    page.evaluate(_RESULTS)
    page.evaluate(_ANOTHER, [300, None])
    page.evaluate("() => { MP.status = 'on'; MP.recv = MP.since = Date.now() - MP_NO_SITE_MS - 60000; }")
    finish, won, first, second = page.evaluate(
        "[t('res.finish'), t('res.winGroup'), t('res.place', { p: 1, n: 2 }), t('res.place', { p: 2, n: 2 })]"
    )
    page.evaluate(_OVER)
    page.click("#btnPause")
    page.click("#btnFinish")
    title, said = page.locator("#resTitle"), page.locator("#resSub")
    expect(title).to_have_text(finish)
    expect(said).not_to_contain_text(first)
    assert page.locator("#resList li").evaluate_all(_NUMBERS) == ["", ""]
    # back: who has saved their ride is told a moment before the road, where the other one is home before them
    page.evaluate("async () => { window.home = []; await mpPollResults(9, Date.now() + 60000); }")
    expect(title).to_have_text(finish)
    expect(said).not_to_contain_text(first)
    page.evaluate(_ANOTHER, [page.evaluate("world.FIN") + 300, 280])
    page.evaluate("() => { MP.recv = Date.now(); }")
    expect(said).to_contain_text(second, timeout=10000)
    expect(title).to_have_text(finish)
    # told once, it stands whatever the site does then
    page.evaluate(_ANOTHER, [300, None])
    page.evaluate("async () => { await mpPollResults(9, Date.now() + 60000); MP.recv = MP.since = 0; saveRace(); }")
    expect(title).to_have_text(won)
    expect(said).to_contain_text(first)


@pytest.mark.django_db(transaction=True)
def test_the_best_home_of_a_time_trial_leads_so_far_and_wins_once_the_last_is_home(page: Page, live_server):
    """(audit, 2026-12-24) The riders of a time trial set off one by one: the first home was told they had won, with
    the first place, over a list that put them second. They are told that they lead so far (the maintainer)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", event=True)
    page.evaluate(
        """() => { Object.assign(groupRide.race, { mode: 'itt', ghosts: true }); window.home = [];
            const at = new Date(Date.now() - 300e3).toISOString();
            window.trial = { start_at: at, members: [1, 2], itt_interval_s: 30 };
            const get = Site.get;
            Site.get = function (path) {
                if (!path.endsWith('/results')) return get.call(this, path);
                return Promise.resolve({ group: window.trial, finished: window.home });
            }; }"""
    )
    page.evaluate(_ANOTHER, [300, None])
    first, second, won, finish, lead = page.evaluate(
        "[t('res.place', { p: 1, n: 2 }), t('res.place', { p: 2, n: 2 }), t('res.winGroup'), t('res.finish'), "
        "t('res.lead')]"
    )
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.group')"))  # the start's own word said first
    over = page.evaluate(_OVER)[4]
    assert first not in over, over
    # in the words at the line too, once the site has told who is home: asked 2.5 s on, later on a busy computer
    expect(page.locator("#toast")).to_have_text(f"{over}\n{lead}", timeout=15000)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    expect(page.locator("#resTitle")).to_have_text(lead)
    expect(page.locator("#resSub")).not_to_contain_text(second)  # by a time only reckoned
    rows = page.locator("#resList li")
    assert rows.evaluate_all("rows => rows.map(li => li.children[0].textContent)") == ["1", ""]
    expect(rows.last).to_contain_text("Organizer")
    # the other one home, ten seconds the faster of the two
    page.evaluate(
        "() => { window.home = [{ user_id: 2, name: 'Organizer', duration_s: 290, finished_at: '', group: '', "
        "female: false }]; }"
    )
    expect(page.locator("#resSub")).to_contain_text(second, timeout=10000)
    expect(page.locator("#resTitle")).to_have_text(finish)
    # or slower: they have won now
    page.evaluate("() => { window.home[0].duration_s = 400; mpPollResults(9, Date.now() + 5000); }")
    expect(page.locator("#resTitle")).to_have_text(won)
    # another one joined since and is yet to set off, seen nowhere on the road: they lead, till that one's start is past
    # and nobody is on the way
    page.evaluate("() => { trial.members.push(3); trial.itt_interval_s = 600; mpPollResults(9, Date.now() + 60000); }")
    expect(page.locator("#resTitle")).to_have_text(lead)
    page.evaluate("() => { trial.itt_interval_s = 30; }")
    expect(page.locator("#resTitle")).to_have_text(won, timeout=10000)
    # its others not shown, the page cannot know that none of them still rides
    page.evaluate("() => { groupRide.race.ghosts = false; drawResults(world.result.list); }")
    expect(page.locator("#resTitle")).to_have_text(lead)
    expect(page.locator("#resSub")).to_contain_text(first)


@pytest.mark.django_db(transaction=True)
def test_the_lead_in_a_time_trial_that_shows_no_others_goes_to_who_comes_home_faster(page: Page, live_server):
    """(review, 2026-12-24) With nobody seen on the road the site was asked once: the lead stayed after a faster rider
    had come home, and was told before the site had said who was there."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", event=True)
    page.evaluate(
        """() => { Object.assign(groupRide.race, { mode: 'itt', ghosts: false }); window.home = null;
            const get = Site.get;
            Site.get = function (path) {
                if (!path.endsWith('/results')) return get.call(this, path);
                const group = { start_at: new Date().toISOString(), members: [1, 2], itt_interval_s: 30 };
                if (!window.home) return Promise.reject(new Error('no site'));
                return Promise.resolve({ group, finished: window.home });
            }; }"""
    )
    finish, lead = page.evaluate("[t('res.finish'), t('res.lead')]")
    page.evaluate(_OVER)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    expect(page.locator("#resTitle")).to_have_text(finish)
    page.evaluate("() => { window.home = []; }")
    expect(page.locator("#resTitle")).to_have_text(lead, timeout=15000)
    page.evaluate(
        "() => { window.home = [{ user_id: 2, name: 'Organizer', duration_s: 290, finished_at: '', group: '', "
        "female: false }]; }"
    )
    expect(page.locator("#resTitle")).to_have_text(finish, timeout=15000)


@pytest.mark.django_db(transaction=True)
def test_a_race_won_by_a_wheel_is_won_in_the_results_too(page: Page, live_server):
    """(review) The rider's time, kept to the tenth, rounded up past that of a bot a hand's breadth behind: first at the
    line, second in the results. Tried at twenty moments of the race's clock."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'race'; settings.bots = 1; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    places = page.evaluate(
        """() => { phase = 'race'; cdT = -1; const b = bots[0], places = [];
            for (let k = 0; k < 20; k++) {
                me.finishT = b.finishT = null; me.cooling = false; phase = 'race'; world.result = null;
                raceT = 60 + .05 * k; me.v = b.v = 12; me.s = world.FIN - 1 - .06 * (k % 8); b.s = me.s - .1;
                for (let n = 0; n < 40 && (me.finishT == null || b.finishT == null); n++) {
                    const was = raceT; stepRide(.05, { P: 300, cad: 90, mode: 'demo' }, raceT);
                    if (raceT === was) raceT += .05;
                }
                places.push([world.result.place, raceList().findIndex(x => x.me) + 1]);
            }
            return places; }"""
    )
    assert places == [[1, 1]] * 20, places


@pytest.mark.django_db(transaction=True)
def test_a_time_at_the_line_is_one_time_on_the_card_and_in_the_history(page: Page, live_server):
    """(audit, 2026-12-24) Crossed at 56.96 s, the card said 0:56 and the history 0:57: one cut the seconds, the other
    had rounded them to the tenth first."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { settings.mode = 'race'; $('#bots').value = '0'; pickRoute('center'); startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    at = page.evaluate(
        "() => { phase = 'race'; cdT = -1; raceT = 56.91; me.v = 10; me.s = world.FIN - .01; "
        "drawFrame(50); return raceT; }"
    )
    assert 56.95 <= at < 57, at
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    kept = page.evaluate("fmtTime(Records.data.history[0].time)")
    assert (page.locator("#resStats .v").first.text_content(), kept) == ("0:57", "0:57")
