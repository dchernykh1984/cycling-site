"""A ride whose page is hidden or whose browser froze (tmp/tasks.txt tasks 2 and 8; the maintainer, 2026-12-05: every
ride). Hidden -- another app over a full-screen browser -- it rides on from a worker's ticks, its devices read, its
track written, the site told where its rider is; a browser frozen whole stands its rider still while the time runs on,
said on the way back; and a ride's track keeps the real time, its pauses in, so its files place every point when it
was ridden."""

import itertools

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _surroundings, _trainer_in_its_menu
from tests.e2e.test_virtual_ride_cooldown import _CATCH_SAVE

# the page hidden or shown, as the browser says it
_SHOWN = """hidden => { Object.defineProperty(document, 'hidden', { value: hidden, configurable: true });
    document.dispatchEvent(new Event('visibilitychange')); }"""
# a tenth of a second at a time: the frames a page draws
_FRAMES = "n => { for (let i = 0; i < n; i++) drawFrame(100); }"


def _riding(page: Page) -> None:
    """A free ride on the Central loop under way, its rider at 200 W from the demo's slider."""
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    # its own word, said 5 s on, said first: on a slow runner it came over the words a test reads
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.free')"), timeout=15000)
    page.evaluate("() => { setDemo(200); phase = 'race'; cdT = -1; drawFrame(16); }")


@pytest.mark.django_db(transaction=True)
def test_a_ride_with_its_page_hidden_rides_on_and_pauses_for_no_one(page: Page, live_server):
    """Another app over the screen stopped the ride, its rider 30 s behind the group (tmp/tasks.txt task 2); a ride
    alone paused. Hidden, every ride goes on from the worker's ticks, no frame drawn; shown again, the frames take it
    on, the ticks stopped."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(_FRAMES, 30)
    before = page.evaluate("[raceT, me.s, me.track.length]")
    page.evaluate(_SHOWN, True)
    page.evaluate("takeTime(3000)")  # three seconds on the page's clock, no frame drawn
    page.wait_for_function(f"raceT > {before[0]} + 2.9", polling=50)
    after = page.evaluate("[raceT, me.s, me.track.length, paused, $('#pauseM').classList.contains('hidden')]")
    assert after[1] > before[1] + 3 and after[2] >= before[2] + 2, (before, after)  # ridden, and written
    assert after[3:] == [False, True], after  # no pause
    page.evaluate(_SHOWN, False)
    page.evaluate("takeTime(3000)")
    page.wait_for_timeout(400)  # a tick would have come by now
    assert page.evaluate("raceT") == pytest.approx(after[0], abs=0.01)  # the frames' now, none drawn yet


@pytest.mark.django_db(transaction=True)
def test_a_hidden_page_keeps_telling_the_site_where_its_rider_is(page: Page, live_server):
    """A hidden page's own timer comes once a minute after five: the others would see the rider stood grey. Its ticks
    ask the site as often as the page did."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(
        """() => { MP.status = 'on'; MP.offset = 0; window.asked = 0; mpSchedule = () => {};  // its own timer gone
            Site.post = async url => { if (url.split('?')[0] === '/presence') asked++;  // its protocol named (#723)
                return { server_now: new Date().toISOString(), online: [], riders: [], groups: [] }; }; }"""
    )
    page.evaluate(_SHOWN, True)
    page.wait_for_function("asked >= 3", polling=100, timeout=10000)
    page.evaluate(_SHOWN, False)


@pytest.mark.django_db(transaction=True)
def test_a_frozen_browser_stands_its_rider_still_while_the_time_runs_on(page: Page, live_server):
    """Whole seconds with no frame and no tick -- the lid closed, the system asleep: the ride's time runs on through
    them, its rider stood where they were, a stop in its track and zeros in its power log, and they are told so on the
    way back (the maintainer, 2026-12-05: every ride)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(_FRAMES, 30)
    before = page.evaluate("[raceT, me.s, me.powerLog.length, me.track.at(-1)[0]]")
    page.evaluate("drawFrame(90000)")  # a minute and a half frozen
    after = page.evaluate("[raceT, me.s, me.powerLog.length, me.powerLog.slice(-90).every(p => p === 0), me.v]")
    assert after[0] == pytest.approx(before[0] + 90, abs=0.01) and after[1] == before[1] and after[4] == 0, after
    assert after[2] - before[2] >= 90 and after[3], (before, after)
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('ride.frozen', { t: fmtTime(90) })"))
    page.evaluate(_FRAMES, 20)  # riding again
    resumed = page.evaluate(f"me.track.find(p => p[0] > {before[3]})[0]")
    assert resumed - before[3] > 90, (before, resumed)


@pytest.mark.django_db(transaction=True)
def test_a_world_long_in_building_costs_its_ride_no_countdown_and_is_no_frozen_browser(page: Page, live_server):
    """The first frame after a world was built bore the time before it, and the next one counted the build: Olympus, six
    seconds long, began with "The browser froze", a shorter one without its countdown (review)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        "() => { window.said = []; const was = toast; toast = (text, d) => { said.push(text); was(text, d); }; }"
    )
    before = page.evaluate("cdT")
    page.evaluate("() => { drawFrame(-6000); drawFrame(6016); drawFrame(16); }")
    assert page.evaluate("cdT") == pytest.approx(before - 0.032, abs=0.001)
    assert page.evaluate("said.filter(text => text === t('ride.frozen', { t: fmtTime(6) }))") == []


@pytest.mark.django_db(transaction=True)
def test_a_pause_is_in_the_track_at_its_real_time_and_the_track_ends_as_the_ride_is_saved(page: Page, live_server):
    """A pause left out of a ride's track moved everything before it in the files sent to Strava, as the frozen page did
    on 5 December (the maintainer, 2026-12-05): the track keeps the real time, a pause a stop in it, and it ends as the
    ride is saved; the ride's own time leaves its pauses out."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    # five minutes in, on a power meter: a demo's ride sends no track
    page.evaluate("() => { raceT = 300; readInput = () => ({ P: 200, cad: 85, mode: 'power', hr: 140, rr: [] }); }")
    page.evaluate(_FRAMES, 30)
    page.click("#btnPause")
    page.evaluate("drawFrame(20000)")  # twenty seconds paused
    page.click("#btnResume")
    page.evaluate(_FRAMES, 30)
    page.evaluate(_CATCH_SAVE)
    page.click("#btnPause")
    page.evaluate("drawFrame(10000)")  # ten more, then saved
    page.click("#btnFinish")
    page.wait_for_function("sent !== null", polling=100)
    track, ridden = page.evaluate("[sent.track, sent.duration_s]")
    steps = [b[0] - a[0] for a, b in itertools.pairwise(track)]
    assert max(steps) == pytest.approx(21, abs=1), steps  # the pause between two of its seconds
    assert track[-1][0] == pytest.approx(ridden + 30, abs=1.5), (track[-1], ridden)  # the save: its end
    assert track[-1][5:8] == [0, 0, 0], track[-1]  # stood: no speed, power or cadence


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_s_time_is_the_real_time_from_its_start(page: Page, live_server):
    """Whatever its page went through, a ride or race together's time is everyone's: the real time from its start."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => { const at = Date.now() - 60000;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind: 'ride', race: null };
            routeSel = 'center'; startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(16)")
    assert page.evaluate("phase") == "race"
    # a page that lost fifty seconds somewhere: its next frame takes the real time back, read as that frame is drawn
    since = page.evaluate(
        """() => { raceT = 10; const real = (Date.now() - groupRide.startAt) / 1000;
            drawFrame(16); return [raceT, real]; }"""
    )
    assert since[1] > 60 and since[1] <= since[0] < since[1] + 1, since


@pytest.mark.django_db(transaction=True)
def test_each_rr_interval_is_kept_once_whatever_the_steps_a_tick_takes(page: Page, live_server):
    """Kept in each of a step's 50 ms parts, the strap's RR intervals were written twice on a hidden page's 100 ms tick
    and three times on a 101 ms one -- the HRV in its FIT file wrong (review, 2026-12-05): each is kept once."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    kept = page.evaluate(
        """() => { let read = 0; me.rr = [];
            readInput = () => ({ P: 200, cad: 85, mode: 'power', hr: 140, rr: [800 + (read++ % 50)] });
            for (let i = 0; i < 20; i++) drawFrame(101);
            return [me.rr.length, read]; }"""
    )
    assert kept[0] == kept[1] == 20, kept


@pytest.mark.parametrize(("ahead_s", "phase"), [(30, "countdown"), (-1, "race")])
@pytest.mark.django_db(transaction=True)
def test_a_group_start_passed_in_a_frozen_browser_finds_its_rider_on_the_line_on_the_real_time(
    page: Page, live_server, ahead_s, phase
):
    """A start that passed while the browser was frozen -- an iPad's Safari sends a page away for Discord -- set the
    race's time from the start and then rode on the gap's other seconds: its rider 5 s ahead of everyone's time all
    race, and ridden off the line while frozen (review, 2026-12-05). They stand on the line, their time the real one.
    Frozen just after the start instead, they were told of the tower by the line in the same step and never read why
    their time had jumped (CI): the sights wait for those words."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """ahead => { const at = Date.now() + ahead * 1000;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind: 'race', race: null };
            routeSel = 'center'; startRace(); }""",
        ahead_s,
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.group')"))  # the start's own word said first
    assert page.evaluate("() => { setDemo(300); drawFrame(16); return phase; }") == phase
    got = page.evaluate(
        """() => { const back = Date.now() + 60000, line = me.s; Date.now = () => back;  // a minute frozen
            drawFrame(60000);
            return [phase, me.s === line, raceT, (Date.now() - groupRide.startAt) / 1000, $('#toast').textContent]; }"""
    )
    assert got[0] == "race" and got[1] and got[2] == pytest.approx(got[3], abs=0.5), got
    assert got[4] == page.evaluate("t('ride.frozen', { t: fmtTime(60) })"), got


@pytest.mark.django_db(transaction=True)
def test_a_sight_waits_for_the_words_of_a_frozen_browser_and_anew_for_those_of_one_frozen_again(
    page: Page, live_server
):
    """Said as the browser came back, a sight took the place of the words that say why the ride's time jumped (CI);
    still waiting for them when the browser froze again, it was said over the second freeze's (review)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    said = page.evaluate(
        """() => { const step = ms => {
                takeTime(ms); rideStep(performance.now()); toastTick(ms > 1000 ? 0 : ms / 1000); };
            const after = s => { for (let i = 0; i < s * 5; i++) step(200); return $('#toast').textContent; };
            world.lms = []; me.sightsDue = [];
            step(60000); rideHooks.sight({ name: 'Tower', side: 'right', s: me.s + 900 });
            const first = after(5); step(70000); return [first, after(5), after(1.2)]; }"""
    )
    frozen = [page.evaluate("s => t('ride.frozen', { t: fmtTime(s) })", s) for s in (60, 70)]
    assert said == [*frozen, page.evaluate("t('sight.right', { name: 'Tower' })")], said


@pytest.mark.django_db(transaction=True)
def test_a_sight_is_said_after_a_line_kept_for_its_turn_and_never_to_a_page_nobody_sees(page: Page, live_server):
    """Said to a hidden page, a sight's words stood there till its rider was back, long past it (review)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    read, passed, ahead = page.evaluate(
        """() => { const read = [];
            const hide = on => Object.defineProperty(document, 'hidden', { configurable: true, get: () => on });
            const step = shown => { takeTime(200); rideStep(performance.now()); if (shown) toastTick(.2);
                const el = $('#toast'), text = el.classList.contains('show') ? el.textContent : '';
                if (shown && read.at(-1) !== text) read.push(text); };
            const tower = m => rideHooks.sight({ name: 'Tower', side: 'right', s: me.s + m });
            const quiet = () => { toast('', .01); toastTick(1); me.sightsDue = []; read.length = 0; };
            world.lms = []; quiet(); toast('One', 2, true); toast('Two', 2, true); tower(900);
            for (let i = 0; i < 30; i++) step(true);
            const away = m => { quiet(); hide(true); tower(m); const from = me.s;
                while (me.s < from + 60) step(false);
                hide(false); step(true); return [...read]; };
            return [[...read].filter(Boolean), away(30), away(900)]; }"""
    )
    tower = page.evaluate("t('sight.right', { name: 'Tower' })")
    assert (read, passed, ahead) == (["One", "Two", tower], [""], [tower])


@pytest.mark.django_db(transaction=True)
def test_a_hidden_page_in_the_menu_asks_the_site_as_seldom_as_a_shown_one(page: Page, live_server):
    """Hidden in the menu, the ticks asked the site every second where the page asks every three (review,
    2026-12-05)."""
    _trainer_in_its_menu(page, live_server)
    asked = page.evaluate(
        """() => { let asked = 0; mpPoll = () => { asked++; }; MP.status = 'on'; MP.busy = false;
            Object.defineProperty(document, 'hidden', { value: true, configurable: true });
            const real = Date.now, t0 = real(); MP.askedAt = t0;
            const at = ms => { Date.now = () => t0 + ms; hiddenTick(); return asked; };
            const seen = [at(2000), at(3100)];
            Date.now = real; Object.defineProperty(document, 'hidden', { value: false, configurable: true });
            return seen; }"""
    )
    assert asked == [0, 1], asked


@pytest.mark.django_db(transaction=True)
def test_the_ticks_worker_is_there_before_the_page_hides_and_made_again_when_it_failed(page: Page, live_server):
    """Fetched only as the page first hid -- offline then, or a deploy behind -- the worker never came, and every hidden
    ride after stood (review, 2026-12-05): it is made with the page, and made again on the next hide when it failed."""
    _trainer_in_its_menu(page, live_server)
    made = page.evaluate(
        """() => { const first = ticker; if (first) first.onerror(new Event('error'));
            const gone = ticker === null; hiddenTicks(true); const again = !!ticker && ticker !== first;
            hiddenTicks(false); return [!!first, gone, again]; }"""
    )
    assert made == [True, True, True], made


@pytest.mark.django_db(transaction=True)
def test_a_group_start_inside_a_long_frame_rides_only_the_seconds_after_it(page: Page, live_server):
    """A start inside a long frame or tick -- Safari sent away for a few seconds round it -- had each of the frame's
    50 ms steps read its end: the first started the race and the others rode the seconds before the start too, the
    rider off the line early and the track's times running back after it (review, 2026-12-05). Each step reads its
    own time."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => { const t0 = Date.now(); window.shift = 0; Date.now = () => t0 + shift;
            const at = t0 + 4500;  // the start 4.5 s into the frame drawn next
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind: 'race', race: null };
            routeSel = 'center'; startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.group')"))  # the start's own word said first
    got = page.evaluate(
        """() => { setDemo(300); drawFrame(16); const line = me.s;
            shift = 4900; drawFrame(4900);
            const off = me.s - line, at = raceT;
            for (let i = 0; i < 30; i++) { shift += 100; drawFrame(100); }
            const t = me.track.map(p => p[0]);
            return [phase, off, at, t.every((x, i) => !i || x > t[i - 1])]; }"""
    )
    assert got[0] == "race" and got[1] < 2 and got[2] == pytest.approx(0.4, abs=0.06) and got[3], got


@pytest.mark.django_db(transaction=True)
def test_a_pause_keeps_the_heart_s_rr_intervals_as_its_track_keeps_its_time(page: Page, live_server):
    """ "Record HRV": the strap's RR intervals were dropped while paused, while the track now keeps the pause -- every
    beat after one sat that much early in the FIT file, which lays them end to end (review, 2026-12-05)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    kept = page.evaluate(
        """() => { settings.hrv = true; me.rr = []; Sensors.takeRR = () => [800];
            for (let i = 0; i < 10; i++) drawFrame(100);
            paused = true; for (let i = 0; i < 20; i++) drawFrame(100);
            paused = false; for (let i = 0; i < 10; i++) drawFrame(100);
            return me.rr.length; }"""
    )
    assert kept == 40, kept


@pytest.mark.django_db(transaction=True)
def test_a_system_asleep_that_stopped_the_page_s_own_clock_is_seen_by_the_real_one(page: Page, live_server):
    """With the lid closed macOS stops the clock a page measures its frames by: the sleep was no gap to the page, the
    ride's time left it out and its rider was told nothing (review, 2026-12-05). The real clock shows it: two minutes
    asleep, the time runs on through them, the rider stood and told so."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(_FRAMES, 30)
    got = page.evaluate(
        """() => { asleepS = 60; const before = [raceT, me.s];
            // the real clock since the last frame, the frame's own 16 ms in it: two minutes, half a second off a whole
            // one -- taken from the moment the test ran, a slow runner's second could end within those 16 ms
            Date.now = () => lastWall + 120500; const slept = (Date.now() - lastWall) / 1000;
            drawFrame(16);  // the page's own clock: 16 ms on
            return [raceT - before[0], slept, me.s === before[1], t('ride.frozen', { t: fmtTime(slept) })]; }"""
    )
    assert got[1] > 120 and got[0] == pytest.approx(got[1], abs=0.1) and got[2], got
    expect(page.locator("#toast")).to_have_text(got[3])


@pytest.mark.django_db(transaction=True)
def test_a_site_not_answering_for_ten_seconds_is_said_and_unsaid_with_its_answer(page: Page, live_server):
    # the internet gone, the site deployed: the ride went on and nobody said so -- the others only stood still (#730)
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    banner = page.locator("#noSiteBanner")
    # the site away: every call fails as with no network; a frame of 150 ms draws the HUD (it is drawn every 100 ms)
    page.evaluate(
        """() => { Site.post = async () => { throw new TypeError('Failed to fetch'); }; mpSchedule = () => {};
                   MP.status = 'on'; MP.recv = Date.now() - 9000; drawFrame(150); }"""
    )
    expect(banner).to_be_hidden()
    page.evaluate("() => { MP.recv = Date.now() - 11000; drawFrame(150); }")
    expect(banner).to_be_visible()
    expect(banner).to_have_text(page.evaluate("t('hud.noSite')"))
    # back: the ride's next call answered
    page.evaluate(
        """() => { Site.post = async () => ({ server_now: new Date().toISOString(), online: [], riders: [],
                                                groups: [] });
                   mpPoll(); }"""
    )
    page.wait_for_function("Date.now() - MP.recv < 5000", polling=100)
    page.evaluate("() => drawFrame(150)")
    expect(banner).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["kk", "ru", "en"])
def test_the_no_site_banner_fits_a_320_px_phone_in_every_language(page: Page, live_server, lang):
    page.set_viewport_size({"width": 320, "height": 640})
    _trainer_in_its_menu(page, live_server, lang)
    _riding(page)
    page.evaluate(
        """() => { Site.post = async () => { throw new TypeError('Failed to fetch'); }; mpSchedule = () => {};
                   MP.status = 'on'; MP.recv = Date.now() - 11000; drawFrame(150); }"""
    )
    expect(page.locator("#noSiteBanner")).to_be_visible()
    fit = page.evaluate(
        "() => { const e = $('#noSiteBanner'), r = e.getBoundingClientRect(); "
        "return [e.scrollWidth <= e.clientWidth, r.left >= 0, r.right <= innerWidth, r.height < 80]; }"
    )
    assert fit == [True, True, True, True], fit


@pytest.mark.django_db(transaction=True)
def test_a_page_asking_again_after_a_refusal_counts_its_ten_seconds_from_then(page: Page, live_server):
    # its last answer long gone, the page asking again after a refusal showed the line at once, for a round's trip
    # (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(
        """() => { Site.post = async () => { throw new TypeError('Failed to fetch'); }; mpSchedule = () => {};
                   Records.synced = true;
                   Records.me = Object.assign({}, Records.me, { user_id: 5, authenticated: true });
                   MP.recv = Date.now() - 40000; MP.since = Date.now() - 50000; mpInit(); drawFrame(150); }"""
    )
    expect(page.locator("#noSiteBanner")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_no_site_banner_looks_as_the_ride_screen_s_other_banners(page: Page, live_server):
    # a bare panel, its words against its rounded edge, beside two banners drawn otherwise (review, cycle 3)
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    looks = page.evaluate(
        """() => ['#ghostBanner', '#noSiteBanner'].map(s => { const e = $(s); e.classList.remove('hidden');
            const c = getComputedStyle(e); return [c.padding, c.fontWeight, c.textAlign, c.borderRadius]; })"""
    )
    assert looks[0] == looks[1], looks


@pytest.mark.django_db(transaction=True)
def test_the_no_site_banner_coming_and_going_moves_no_button(page: Page, live_server):
    # above the search for devices, a flaky network's line moved it, a button, each time it came (review, cycle 3)
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    tops = page.evaluate(
        """() => { $('#hudFind').classList.remove('hidden'); const at = () => $('#hudFind').getBoundingClientRect().top;
            const before = at(); $('#noSiteBanner').classList.remove('hidden'); return [before, at()]; }"""
    )
    assert tops[0] == tops[1], tops


@pytest.mark.django_db(transaction=True)
def test_a_rider_gone_leaves_nothing_on_the_graphics_card(page: Page, live_server):
    # every bot of every race and every rider who rode beside and left stayed there for good: some 5 MB a race (audit,
    # 2026-12-24)
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    before, beside, after = page.evaluate(
        """() => {
          const held = () => { drawFrame(16); const { geometries, textures } = renderer.info.memory;
            return [geometries, textures]; };
          held();
          const before = held(), ch = charById('aybar');
          const b = Object.assign(newRider('Bot', 0xff0000, 70, me.s + 4, 0), { ch, wkg: 2, seed: 1, rank: 1 });
          addRiderModel(b, ch); bots.push(b);
          riderModels.get(b).g.traverse(o => { o.frustumCulled = false; });
          const beside = held();
          bots.pop(); removeRiderModel(b);
          return [before, beside, held()];
        }"""
    )
    assert beside[0] > before[0] + 20 and beside[1] > before[1]
    assert after == before
    # nor does a kit chosen: the rider's own figure, and the one turning in the menu, are made anew for it
    kits = page.evaluate(
        """() => {
          const own = () => { drawFrame(16); return renderer.info.memory.geometries; };
          const turning = () => { prev.r.render(prev.sc, prev.c); return prev.r.info.memory.geometries; };
          return [[own, setPlayerChar], [turning, setPreview]].map(([held, choose]) => {
            choose(settings.char); const one = held(); choose(settings.char); return [one, held()];
          });
        }"""
    )
    assert all(one > 20 and another == one for one, another in kits), kits


@pytest.mark.django_db(transaction=True)
def test_a_route_left_gives_its_whole_world_back(page: Page, live_server):
    """Of every route of the list: what its world made anew is given back when it goes, its shapes and its pictures;
    what stays is what the page keeps for good and takes again (audit, 2026-12-24)."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    left = page.evaluate(
        """() => {
          const made = () => { const all = new Set();
            scenery.traverse(o => { if (o.geometry) all.add(o.geometry);
              for (const m of [].concat(o.material || []))
                for (const v of Object.values(m)) if (v && v.isTexture) all.add(v); });
            return all; };
          const stays = r => { buildWorld(r); const all = made(), gone = new Set();
            for (const x of all) x.addEventListener('dispose', () => gone.add(x));
            disposeWorld(); return [all.size, [...all].filter(x => !gone.has(x))]; };
          return ROUTES.map(r => { const [, kept] = stays(r), [count, again] = stays(r);
            return [r.id, count, again.filter(x => !kept.includes(x)).map(x => x.type || x.constructor.name)]; });
        }"""
    )
    assert left and all(count > 20 for _route, count, _left in left), left
    assert [route for route in left if route[2]] == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk"])
def test_the_setup_page_says_in_its_own_language_that_the_site_did_not_answer(page: Page, live_server, lang):
    """A race gathered without a connection answered "Failed to fetch" on every page, and half a minute into it the
    lobby still said "only you are on the page so far" (audit, 2026-12-24)."""
    _trainer_in_its_menu(page, live_server, lang=lang)
    status = page.locator("#mpStatus")
    page.evaluate("() => { mpSchedule = () => {}; MP.status = 'on'; MP.recv = Date.now(); }")
    page.context.set_offline(True)
    page.evaluate("mpAction('/groups', {})")
    page.wait_for_function("MP.failed", polling=50)
    words = page.evaluate("t(navigator.onLine ? 'rec.whyUnreachable' : 'rec.whyOffline')")
    expect(status).to_have_text(page.evaluate("why => t('mp.failed', { msg: why })", words))
    # the refusal read, the site silent for longer than a slow answer takes
    page.evaluate("() => { MP.failed = null; MP.recv = MP.since = Date.now() - 11000; renderMP(); }")
    expect(status).to_have_text(page.evaluate("t('rec.whyUnreachable')"))
    page.evaluate("() => { MP.recv = Date.now(); renderMP(); }")
    expect(status).to_have_text(page.evaluate("t('mp.alone')"))
    # its first answer on the way: nobody is called alone yet (review)
    page.evaluate("() => { MP.recv = null; MP.since = Date.now(); renderMP(); }")
    expect(status).to_have_text(page.evaluate("t('mp.connecting')"))
