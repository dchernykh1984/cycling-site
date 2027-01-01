"""Strava live segments on the virtual ride: a member's starred segment on the route, raced against their own times."""

import itertools
import json
import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _luminance, _ride_plan, _trainer_in_its_menu

SEG_STEP = 4  # js/segments.js's SEG_STEP_M: how finely the route is searched for a segment's ends
MINUS = chr(0x2212)  # the gap's sign, as the window writes it

# A route's own line from `a` to `b` metres along it, as Strava gives a segment's: [[lat, lon, height, metres], ...]
_LINE = """(T, a, b) => {
    const o = {}, points = [];
    for (let s = a; s <= b; s += 20) {
        sampleAt(T, s, o); const ll = unproj(o.x, o.z, T.origin);
        points.push([ll.lat, ll.lon, o.y, s - a]);
    }
    return points;
}"""
# A segment of that line with the member's three efforts on it and the best one's even pace; Site's reads of it
# answered in the page, as the site would answer them from Strava.
_STUB = (
    """({ route, a, b }) => {
    const T = buildTrack(ROUTES.find(r => r.id === route)), L = b - a, points = ("""
    + _LINE
    + """)(T, a, b);
    const first = points[0], last = points[points.length - 1];
    window.SEG = { id: 9, name: 'Test climb', distance_m: L, average_grade: 3,
        start: first.slice(0, 2), end: last.slice(0, 2), pr_s: 120 };
    window.SEG_DETAIL = { id: 9, distance_m: L, points, efforts: [120, 130, 150],
        best: { elapsed_s: 120, date: '2026-06-01', times: [[0, 0], [L, 120]] } };
    Records.me = { authenticated: true, user_id: 1, strava_available: true, strava_segments: true,
        strava_segments_url: '/en/virtual-ride/strava/connect/?segments=1' };
    const get = Site.get.bind(Site);
    Site.get = p => p === '/strava/segments' ? Promise.resolve([SEG])
        : p === '/strava/segments/9' ? Promise.resolve(SEG_DETAIL) : get(p);
}"""
)
# the rider rides on at 10 m/s, a metre a step, to `upto` metres along the route or until the try is over -- the ride's
# clock and distance moving on with each step, as a ride's do (js/ride.js)
_RIDE_ON = """upto => {
    let s = me.s;
    while (Segs.on[0].run && s < upto) {
        const to = Math.min(upto, s + 1), dt = (to - s) / 10;
        raceT += dt; me.stats.dist += to - s; Segs.step(s, to, dt, { P: 250 }); s = to;
    }
    me.s = s; segHUD();
}"""


@pytest.mark.django_db(transaction=True)
def test_a_starred_segment_on_the_route_is_timed_from_its_start_to_its_end_against_the_best_effort(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    # the setup names the segment the ride will race on the chosen route
    expect(page.locator("#segState")).to_have_text(page.evaluate("t('seg.onRoute', { n: 1, list: 'Test climb' })"))
    # a race alone: a free ride's own word, said 4.5 s on, took the toast from the segment's on a slow runner
    page.evaluate("() => { settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    placed = page.evaluate("() => [Segs.on[0].s0, Segs.on[0].len]")
    assert placed[0] == pytest.approx(800, abs=SEG_STEP) and placed[1] == pytest.approx(1000, abs=2 * SEG_STEP), placed
    # 300 m before it the window says it is coming, with the best time
    page.evaluate("() => { phase = 'race'; me.s = Segs.on[0].s0 - 300; segHUD(); }")
    box = page.locator("#segBox")
    expect(box).to_be_visible()
    expect(box.locator("#segName")).to_have_text("Test climb")
    expect(box).to_contain_text(page.evaluate("t('seg.soon')"))
    expect(box).to_contain_text("2:00")
    # the ride itself crosses its start: the try begins
    page.evaluate("() => { me.s = Segs.on[0].s0 - .3; me.v = 10; drawFrame(100); drawFrame(100); }")
    assert page.evaluate("!!Segs.on[0].run"), "the ride crossed the segment's start without starting a try"
    # halfway at 10 m/s: 50 s for what the best effort took 60 s, so 10 s ahead of it, green
    page.evaluate(f"({_RIDE_ON})(Segs.on[0].run.at + Segs.on[0].len / 2)")
    assert page.evaluate("Math.round(Segs.on[0].run.t)") == 50
    expect(box.locator("#segRows .ahead dd").first).to_have_text(f"{MINUS}0:10")
    expect(box.locator("canvas#segProf")).to_be_visible()
    # on to its end: 100 s against 120, the best now, said and shown with its place among the member's efforts
    page.evaluate(f"({_RIDE_ON})(Infinity)")
    result = page.evaluate("() => [Math.round(Segs.result.t), Segs.result.place, Segs.result.of]")
    assert result == [100, 1, 4], result
    said = page.evaluate("t('seg.doneFaster', { name: 'Test climb', t: '1:40', d: '0:20' })")
    expect(page.locator("#toast")).to_have_text(said)
    expect(box).to_contain_text(page.evaluate("t('seg.finished')"))
    expect(box).to_contain_text(page.evaluate("t('seg.placeOf', { p: 1, n: 4 })"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("starred_before", "strava_at_the_start"),
    [(False, "up"), (True, "down")],
    ids=["starred-after-the-menu-read-them", "strava-down-at-the-start"],
)
def test_the_starred_segments_are_read_again_at_the_start(page: Page, live_server, starred_before, strava_at_the_start):
    """A segment starred in Strava while the page was open is raced (the maintainer, 2026-12-01); a start Strava does
    not answer rides the list the page read before it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    # Strava's starred list as the member has it, counted as it is read: a failure while Strava is down
    page.evaluate(
        """before => { window.STARRED = before ? [SEG] : []; window.READS = 0; const get = Site.get;
            Site.get = p => p !== '/strava/segments' ? get(p) : (READS++, STARRED === 'down'
                ? Promise.reject(new Error('Strava is down')) : Promise.resolve(STARRED)); }""",
        starred_before,
    )
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    named = "t('seg.onRoute', { n: 1, list: 'Test climb' })" if starred_before else "t('seg.noneOnRoute', { n: 0 })"
    expect(page.locator("#segState")).to_have_text(page.evaluate(named))
    read = page.evaluate("READS")
    # the member stars it in Strava now, or Strava goes down; then Start
    page.evaluate("s => { STARRED = s === 'down' ? s : [SEG]; }", strava_at_the_start)
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    assert page.evaluate("READS") == read + 1


@pytest.mark.django_db(transaction=True)
def test_a_segment_on_a_road_ridden_both_ways_is_raced_only_the_way_it_runs(page: Page, live_server):
    """Kyrbaltabay-Tuganbay goes out and comes back on one road: a segment of its way back is not its way out."""
    _trainer_in_its_menu(page, live_server)
    starts, way_back = page.evaluate(
        """() => {
            const T = buildTrack(ROUTES.find(x => x.id === 'kyrbaltabay-tuganbay')), a = T.L * .75;
            const points = ("""
        + _LINE
        + """)(T, a, a + 1000);
            return [segPlaces(T, { distance_m: 1000, points }).map(p => Math.round(p.s0)), Math.round(a)];
        }"""
    )
    assert len(starts) == 1 and abs(starts[0] - way_back) <= SEG_STEP, (starts, way_back)


@pytest.mark.django_db(transaction=True)
def test_the_live_segments_box_asks_for_strava_s_permission_and_its_window_s_fields_are_kept(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#segHint")).to_have_text(page.evaluate("t('seg.hint')"))
    expect(page.locator("#segOpts")).to_be_hidden()
    page.evaluate(
        "() => { Records.me = { authenticated: true, user_id: 1, strava_available: true, strava_segments: false,"
        " strava_segments_url: '/ru/virtual-ride/strava/connect/?segments=1' }; }"
    )
    page.locator("#segOn").check()
    expect(page.locator("#segOpts")).to_be_visible()
    # what it needs is said right under it, over the lap's box: under that one, whose box it was of was not seen (#786)
    assert page.evaluate(
        "$('#segState').getBoundingClientRect().bottom <= $('#segLaps').closest('label').getBoundingClientRect().top"
    )
    # every field a box, on as a member who has not chosen finds them
    expect(page.locator("#segFields input")).to_have_count(page.evaluate("SEG_FIELDS.length"))
    ticked = page.evaluate("[...document.querySelectorAll('#segFields input')].map(i => i.checked)")
    assert ticked == page.evaluate("SEG_FIELDS.map(f => f[2])"), ticked
    # Strava's permission first, asked at Strava for the segments and back to the page, in a box that stands out
    expect(page.locator("#segState")).to_have_class(re.compile(r"\balert\b"))
    link = page.locator("#segState a")
    expect(link).to_have_text(page.evaluate("t('seg.allowLink')"))
    expect(link).to_have_attribute("href", re.compile(r"^/en/virtual-ride/strava/connect/\?segments=1&next="))
    page.locator('#segFields input[data-seg="power"]').check()
    page.locator('#segFields input[data-seg="profile"]').uncheck()
    kept = json.loads(page.evaluate("localStorage.getItem('virtual-ride:settings')"))["segments"]
    assert kept["on"] and kept["fields"]["power"] and not kept["fields"]["profile"], kept
    # off again, what Strava needs goes with it; the fields stay where they are, as chosen
    page.locator("#segOn").uncheck()
    expect(page.locator("#segOpts")).to_be_hidden()
    expect(page.locator("#segWindow")).to_be_visible()
    assert page.evaluate("settings.segments.fields.power === true && settings.segments.on === false")


@pytest.mark.django_db(transaction=True)
def test_what_the_windows_show_is_chosen_whether_or_not_one_is_on(page: Page, live_server):
    """(the maintainer, 2026-12-23) what the segments' windows show is a setting like any other in Appearance; the two
    boxes on the plate over it say only which windows show. The fields came and went with those boxes."""
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#segOn")).not_to_be_checked()
    expect(page.locator("#segLaps")).not_to_be_checked()
    expect(page.locator("#segWindow")).to_be_visible()
    page.locator('#segFields input[data-seg="power"]').check()
    page.locator('#segFields input[data-seg="profile"]').uncheck()
    kept = json.loads(page.evaluate("localStorage.getItem('virtual-ride:settings')"))["segments"]
    assert not kept["on"] and not kept["laps"] and kept["fields"]["power"] and not kept["fields"]["profile"], kept
    for box in ("#segOn", "#segLaps"):  # ticked and unticked, neither the plate nor what was chosen on it changes
        page.locator(box).check()
        expect(page.locator("#segWindow")).to_be_visible()
        page.locator(box).uncheck()
        expect(page.locator("#segWindow")).to_be_visible()
    assert page.evaluate("[segField('power'), segField('profile')]") == [True, False]


@pytest.mark.django_db(transaction=True)
def test_a_group_race_shows_each_rider_their_own_segments_whoever_gathered_it(page: Page, live_server):
    """The segments are the rider's: their box and their Strava, not the race's host's."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.locator("#segOn").check()
    page.evaluate(
        """() => {
            const at = Date.now() + 60e3;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, race: null, kind: 'race' };
            routeSel = 'center'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    # unticked, the same race shows none
    page.evaluate("() => { startMenu(); $('#segOn').click(); }")
    page.evaluate(
        """() => {
            const at = Date.now() + 60e3;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, race: null, kind: 'race' };
            routeSel = 'center'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.wait_for_timeout(500)
    assert page.evaluate("Segs.on.length") == 0


def _workout_with_a_segment(page: Page, live_server, a: float, b: float) -> None:
    """A workout on the Central loop with a starred segment from `a` to `b` metres, started: the demo's rider pedals
    from the first frame."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": a, "b": b})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    _ride_plan(page)
    page.evaluate("() => { settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    page.evaluate("drawFrame(100)")
    assert page.evaluate("[rideMode, phase]") == ["plan", "race"]


# the workout's own ride crosses the segment's start: a try begins
_CROSS_ITS_START = (
    "() => { me.s = Segs.on[0].s0 - .3; me.v = 10; drawFrame(100); drawFrame(100); return !!Segs.on[0].run; }"
)


@pytest.mark.django_db(transaction=True)
def test_a_workout_races_the_starred_segments_on_its_route(page: Page, live_server):
    _workout_with_a_segment(page, live_server, 800, 1800)
    assert page.evaluate(_CROSS_ITS_START), "the workout crossed the segment's start without starting a try"
    page.evaluate(f"({_RIDE_ON})(Infinity)")
    result = page.evaluate("() => [Math.round(Segs.result.t), Segs.result.place, Segs.result.of]")
    assert result == [100, 1, 4], result
    said = page.evaluate("t('seg.doneFaster', { name: 'Test climb', t: '1:40', d: '0:20' })")
    expect(page.locator("#toast")).to_have_text(said)
    expect(page.locator("#segBox")).to_contain_text(page.evaluate("t('seg.finished')"))


_CONNECTED_WITHOUT_THE_READING = (
    "() => { Records.me = { authenticated: true, user_id: 1, strava_available: true, strava_connected: true,"
    " strava_segments: false, strava_segments_url: '/ru/virtual-ride/strava/connect/?segments=1' }; }"
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["en", "kk"])
def test_strava_connected_without_the_segments_reading_says_so_and_how_to_allow_it(page: Page, live_server, lang):
    """Connected before the live segments were added, the member is told, where they ask for the segments, which
    permission Strava has not given and to connect again (the maintainer, 2026-11-29)."""
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang=lang)  # Kazakh: the longest words
    page.evaluate(_CONNECTED_WITHOUT_THE_READING)
    page.locator("#segOn").check()
    state = page.locator("#segState")
    expect(state).to_have_class(re.compile(r"\balert\b"))
    expect(state).to_contain_text(page.evaluate("t('seg.missing')"))
    link = state.locator("a")
    expect(link).to_have_text(page.evaluate("t('seg.reconnect')"))
    expect(link).to_have_attribute("href", re.compile(rf"^/{lang}/virtual-ride/strava/connect/\?segments=1&next="))
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    # the box's words read on its warning colour: 4.5:1 at least (the interface skill, principle 11)
    ink, ground = page.evaluate(
        "() => { const c = getComputedStyle(document.querySelector('#segState'));"
        " return [c.color, c.backgroundColor]; }"
    )
    light, dark = sorted((_luminance(ink), _luminance(ground)), reverse=True)
    assert (light + 0.05) / (dark + 0.05) >= 4.5, (ink, ground)


@pytest.mark.django_db(transaction=True)
def test_segments_that_did_not_come_say_why_with_one_full_stop(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CONNECTED_WITHOUT_THE_READING)
    page.locator("#segOn").check()
    page.evaluate(
        "() => { Records.me.strava_segments = true; Segs.failed = 'The site cannot be reached.'; renderSegState(); }"
    )
    said = page.evaluate("t('seg.failed', { msg: 'The site cannot be reached' })")
    expect(page.locator("#segState")).to_have_text(said)


@pytest.mark.django_db(transaction=True)
def test_a_ride_with_the_segments_on_and_not_allowed_says_why_none_comes(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CONNECTED_WITHOUT_THE_READING)
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("Segs.on.length") == 0
    page.wait_for_function("$('#toast').textContent === t('seg.missingRide')", polling=200, timeout=20000)
    expect(page.locator("#toast")).to_have_class(re.compile(r"\bshow\b"))


@pytest.mark.django_db(transaction=True)
def test_a_ride_left_before_the_missing_permission_is_said_says_nothing_in_the_menu(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CONNECTED_WITHOUT_THE_READING)
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("startMenu()")
    page.wait_for_timeout(11000)
    assert page.evaluate("$('#toast').textContent") != page.evaluate("t('seg.missingRide')")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("lang", "subscriber"), [("ru", True), ("ru", False), ("kk", True)])
def test_a_segment_coming_up_says_all_strava_gives_of_it_with_or_without_a_subscription(
    page: Page, live_server, lang, subscriber
):
    # (the maintainer, 2026-11-30) what Strava gives is shown: without its subscription the starred list's best, its
    # day and the times ridden; with it the efforts' own -- the day in figures in Kazakh too, where Chrome has no dates
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.evaluate(
        """subscriber => {
            Object.assign(SEG, { pr_s: 125, pr_date: '2026-05-05', effort_count: 7, maximum_grade: 8.5,
                                 climb_category: 5 });
            if (!subscriber) Object.assign(SEG_DETAIL, { efforts: null, best: null });
        }""",
        subscriber,
    )
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    page.evaluate("() => { phase = 'race'; me.s = Segs.on[0].s0 - 300; segHUD(); }")
    shown = dict(
        page.evaluate(
            "[...document.querySelectorAll('#segRows div')].map(d => [d.querySelector('dt').textContent, "
            "d.querySelector('dd').textContent])"
        )
    )
    best, day = ("2:00", "01.06.26") if subscriber else ("2:05", "05.05.26")
    expected = page.evaluate(
        """([day]) => ({ [t('seg.f.maxGrade')]: fmtPct(8.5), [t('seg.f.category')]: 'HC',
            [t('seg.f.bestDate')]: day, [t('seg.f.efforts')]: '7' })""",
        [day],
    )
    assert shown[page.evaluate("t('seg.f.best')")] == best, shown
    assert {k: shown.get(k) for k in expected} == expected, shown


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "size",
    [{"width": 1280, "height": 800}, {"width": 1024, "height": 768}, {"width": 390, "height": 844},
     {"width": 844, "height": 390}],
    ids=["desktop", "small-desktop", "phone", "phone-sideways"],
)  # fmt: skip
def test_a_segment_s_result_is_shown_in_its_window_and_said_clear_of_it(page: Page, live_server, size):
    # (the maintainer, 2026-11-30) the window stays a table at the side: the line saying its result covers none of it
    page.set_viewport_size(size)
    _trainer_in_its_menu(page, live_server, lang="kk")  # Kazakh: the longest words
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    page.evaluate("() => { phase = 'race'; me.s = Segs.on[0].s0 - .3; me.v = 10; drawFrame(100); drawFrame(100); }")
    page.evaluate(f"({_RIDE_ON})(Segs.on[0].run.at + Segs.on[0].len + 5)")
    expect(page.locator("#segBox")).to_contain_text(page.evaluate("t('seg.finished')"))
    where = page.evaluate(
        """() => { const r = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
            return { box: r($('#segBox')), toast: r($('#toast')), said: $('#toast').classList.contains('show'),
                     screen: [innerWidth, innerHeight] }; }"""
    )
    (bl, bt, br, bb), (tl, tt, tr, tb), (w, h) = where["box"], where["toast"], where["screen"]
    assert where["said"], where
    assert tr <= bl or tl >= br or tb <= bt or tt >= bb, where  # apart, side by side or one above the other
    assert 0 <= tl and tr <= w and 0 <= tt and tb <= h, where


@pytest.mark.django_db(transaction=True)
def test_a_try_counts_for_the_rest_of_the_ride_and_a_faster_one_is_raced_on_the_next_lap(page: Page, live_server):
    # a loop rides a segment every lap: the next try races this ride's own, kept in the page for the visit
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    page.evaluate("() => { phase = 'race'; me.s = Segs.on[0].s0 - .3; me.v = 10; drawFrame(100); drawFrame(100); }")
    # 1000 m at 10 m/s: 100 s, the best was 120 s
    page.evaluate(f"({_RIDE_ON})(Segs.on[0].run.at + Segs.on[0].len + 5)")
    kept = page.evaluate("() => ({ best: Segs.on[0].d.best.elapsed_s, efforts: Segs.on[0].d.efforts })")
    assert kept["best"] == pytest.approx(100, abs=0.5), kept
    assert kept["efforts"] == pytest.approx([100, 120, 130, 150], abs=0.5), kept
    # its result is against the best it raced
    expect(page.locator("#segBox .ahead dd").first).to_have_text(f"{MINUS}0:20")
    # the next try, the last one's result over (its 12 s; this clock stands): halfway at the same pace it is even with
    # that best's own pace, and first of five
    page.evaluate(
        """() => { const m = Segs.on[0]; Segs.result = null; Segs.results = [];
                   Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 });
                   me.s = m.s0 + .5; }"""
    )
    page.evaluate(f"({_RIDE_ON})(Segs.on[0].run.at + Segs.on[0].len / 2)")
    rows = page.evaluate(
        "Object.fromEntries([...document.querySelectorAll('#segRows div')].map(d => "
        "[d.querySelector('dt').textContent, d.querySelector('dd').textContent]))"
    )
    assert rows[page.evaluate("t('seg.f.gapBest')")] in ("0:00", f"{MINUS}0:00"), rows
    assert rows[page.evaluate("t('seg.f.place')")] == page.evaluate("t('seg.placeOf', { p: 1, n: 5 })"), rows


# the windows' row as tall as the page takes it (--seg-h): a ResizeObserver sets it before the next paint, and a line
# said over the row stands on it -- measured at once, WebKit had it 14 px short (2026-12-08)
_ROW_SIZED = "() => getComputedStyle($('#hud')).getPropertyValue('--seg-h').trim() === $('#segBox').offsetHeight + 'px'"


# Several segments of the route's own line, each with an effort or two, Site's reads of them answered in the page
_STUBS = (
    """({ route, segs }) => {
    const T = buildTrack(ROUTES.find(r => r.id === route)), line = ("""
    + _LINE
    + """), list = [], details = {};
    segs.forEach(([id, name, a, b]) => {
        const points = line(T, a, b), first = points[0], last = points[points.length - 1];
        list.push({ id, name, distance_m: b - a, average_grade: 3, start: first.slice(0, 2), end: last.slice(0, 2),
            pr_s: 120 });
        details[id] = { id, distance_m: b - a, points, efforts: [120, 130],
            best: { elapsed_s: 120, date: '2026-06-01', times: [[0, 0], [b - a, 120]] } };
    });
    Records.me = { authenticated: true, user_id: 1, strava_available: true, strava_segments: true,
        strava_segments_url: '/en/virtual-ride/strava/connect/?segments=1' };
    const get = Site.get.bind(Site);
    Site.get = p => p === '/strava/segments' ? Promise.resolve(list)
        : p.startsWith('/strava/segments/') ? Promise.resolve(details[+p.split('/').pop()]) : get(p);
}"""
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [{"width": 1280, "height": 800}, _PHONE_FRAME], ids=["desktop", "phone"])
def test_a_segment_ridden_and_those_coming_up_stand_side_by_side_three_at_most(page: Page, live_server, size):
    # (the maintainer, 2026-12-08) one window hid the next segment while one was ridden: up to three now, side by side
    # on a desktop -- the one under way, then the nearest ahead --, a phone's one as before
    page.set_viewport_size(size)
    _trainer_in_its_menu(page, live_server)
    segs = [[11, "Ridden", 800, 1800], [12, "Next", 1700, 2300], [13, "Then", 1900, 2500], [14, "Fourth", 2000, 2400]]
    page.evaluate(_STUBS, {"route": "center", "segs": segs})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 4", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 11);
                   Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 }); me.s = 1600; segHUD(); }"""
    )
    plates = page.locator("#segBox .seg-plate:not(.hidden)")
    phone = size["width"] < 640
    expect(plates).to_have_count(1 if phone else 3)
    names = plates.locator(".sgh b").all_text_contents()
    assert names == (["Ridden"] if phone else ["Ridden", "Next", "Then"]), names
    if phone:
        return
    boxes = page.evaluate(
        "() => [...document.querySelectorAll('#segBox .seg-plate:not(.hidden)')].map(e => "
        "{ const b = e.getBoundingClientRect(); return [b.left, b.right, b.bottom]; })"
    )
    # one row, left to right, each clear of the next, along one bottom line
    assert all(a[1] <= b[0] and abs(a[2] - b[2]) < 1 for a, b in itertools.pairwise(boxes)), boxes
    # a line said meanwhile stands above the row, not over it
    page.evaluate("() => toast('Test words said', 5)")
    page.wait_for_function(_ROW_SIZED, polling=50)
    where = page.evaluate(
        "() => [$('#segBox').getBoundingClientRect().top, $('#toast').getBoundingClientRect().bottom]"
    )
    assert where[1] <= where[0], where


@pytest.mark.django_db(transaction=True)
def test_a_segment_s_window_keeps_its_place_as_it_ends_where_the_next_begins(page: Page, live_server):
    # (review, 2026-12-08) the one ending where the next begins swapped places with it: its result came up in the
    # window the rider had watched the next one in
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUBS, {"route": "center", "segs": [[21, "First", 800, 1800], [22, "Second", 1800, 2400]]})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 2", polling=100)
    names = page.locator("#segBox .seg-plate:not(.hidden) .sgh b")
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 21);
                   Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 }); me.s = 1750; segHUD(); }"""
    )
    expect(names).to_have_text(["First", "Second"])  # the one ridden, the next coming up
    page.evaluate(
        """() => { const a = Segs.on.find(x => x.seg.id === 21), b = Segs.on.find(x => x.seg.id === 22);
                   Segs.step(a.run.at + a.len - 1, b.s0 + 1, .2, { P: 250 }); me.s = b.s0 + 1; segHUD(); }"""
    )
    assert page.evaluate("[Segs.results.length, Segs.on.filter(m => m.run).length]") == [1, 1]
    expect(names).to_have_text(["First", "Second"])  # its result where it was, the next timed in its own window


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "size, figures",
    [
        ({"width": 1024, "height": 768}, 2),
        ({"width": 1200, "height": 700}, 2),
        ({"width": 1280, "height": 640}, 2),
        # the table wider with four figures (specs/714-board-fields): the line kept clear of it all the same (review)
        ({"width": 1024, "height": 768}, 4),
        ({"width": 1440, "height": 900}, 4),
        ({"width": 1600, "height": 900}, 4),
        # a tablet held upright, two windows: the line was narrowed from both sides to 64 px (review, #714)
        ({"width": 768, "height": 1024}, 4),
    ],
    ids=["1024", "1200x700", "short", "1024-four", "1440-four", "1600-four", "768-four"],
)
def test_several_segment_windows_keep_clear_of_the_riders_table_and_a_short_screen_s_top(
    page: Page, live_server, size, figures
):
    # (review, 2026-12-08) at 1024 x 768, and at 1200 x 700, the line said over a row of windows ran over the table of
    # riders nearby; on a screen under 700 px a row of them, and that line, reached the figures at its top: there one
    # window shows
    page.set_viewport_size(size)
    _trainer_in_its_menu(page, live_server, lang="kk")
    segs = [[11, "Ridden", 800, 1800], [12, "Next", 1700, 2300], [13, "Then", 1900, 2500]]
    page.evaluate(_STUBS, {"route": "center", "segs": segs})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    if figures == 4:
        four = {"fields": {"power": True, "wkg": True, "gapT": True, "hr": True}}
        page.evaluate("board => { settings.board = board; renderBoardFields(); }", four)
    page.evaluate("() => { settings.mode = 'race'; $('#bots').value = '6'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 3", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 11);
            Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 }); me.s = 1600; for (let i = 0; i < 4; i++) drawFrame(50);
            segHUD(); toast(t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' }), 5);
        }"""
    )
    plates = page.locator("#segBox .seg-plate:not(.hidden)")
    if size["height"] < 700:
        expect(plates).to_have_count(1)
        return
    expect(plates).to_have_count(min(3, (size["width"] - 256) // 222))  # js/segments.js segRoom
    page.wait_for_function(_ROW_SIZED, polling=50)
    where = page.evaluate(
        """() => { const r = s => { const b = document.querySelector(s).getBoundingClientRect();
            return [b.left, b.top, b.right, b.bottom]; }; return [r('#toast'), r('#board')]; }"""
    )
    (tl, tt, tr, tb), (bl, bt, br, bb) = where
    assert tr <= bl or tl >= br or tb <= bt or tt >= bb, where  # the line clear of the table
    assert tr - tl >= 300, where  # and wide enough to be read


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("height", [720, 800])
def test_in_a_workout_a_row_of_windows_and_the_line_said_over_it_keep_clear_of_its_target(
    page: Page, live_server, height
):
    # (review, 2026-12-08) a workout's target brings the figures at the top further down: at 1200 x 720 the line said
    # over a row of windows, in two or three lines, ran over it; there one window shows, from 800 px a row clear of it
    page.set_viewport_size({"width": 1200, "height": height})
    _trainer_in_its_menu(page, live_server, lang="kk")
    segs = [[11, "Ridden", 800, 1800], [12, "Next", 1700, 2300], [13, "Then", 1900, 2500]]
    page.evaluate(_STUBS, {"route": "center", "segs": segs})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    _ride_plan(page)
    page.evaluate("() => { settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 3", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 11);
            Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 }); me.s = 1600; for (let i = 0; i < 4; i++) drawFrame(50);
            segHUD(); toast(t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' }), 5);
        }"""
    )
    expect(page.locator("#target")).to_be_visible()
    expect(page.locator("#segBox .seg-plate:not(.hidden)")).to_have_count(1 if height < 800 else 3)
    page.wait_for_function(_ROW_SIZED, polling=50)
    said, figures = page.evaluate(
        "() => [$('#toast').getBoundingClientRect().top, $('#hudTop').getBoundingClientRect().bottom]"
    )
    assert said >= figures, (said, figures)


@pytest.mark.django_db(transaction=True)
def test_a_line_said_keeps_its_place_while_a_second_window_would_come(page: Page, live_server):
    # (review, 2026-12-08) a second window coming while a line was said moved the line 165 px, from beside the first
    # window to over their row: the window waits for the line to be over
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUBS, {"route": "center", "segs": [[31, "First", 800, 1800], [32, "Second", 2100, 2600]]})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 2", polling=100)
    plates = page.locator("#segBox .seg-plate:not(.hidden)")
    # the first under way, the second still 600 m off: one window, a line said beside it
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 31);
            Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 }); me.s = 1500; segHUD(); toast('Test words said', 5); }"""
    )
    expect(plates).to_have_count(1)
    rect = "() => { const b = $('#toast').getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }"
    before = page.evaluate(rect)
    page.evaluate("() => { me.s = 1700; segHUD(); }")  # the second 400 m off now, the line still said
    expect(plates).to_have_count(1)
    assert page.evaluate(rect) == before
    page.evaluate("() => { $('#toast').classList.remove('show'); segHUD(); }")  # the line over: the second comes
    expect(plates).to_have_count(2)


def _ride_with(page: Page, live_server, segs) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUBS, {"route": "center", "segs": segs})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function(f"phase === 'countdown' && Segs.on.length === {len(segs)}", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -5; }")


@pytest.mark.django_db(transaction=True)
def test_a_lap_segment_s_result_keeps_its_window_before_the_next_lap_s_try(page: Page, live_server):
    # (review, 2026-12-08) a segment ending where it starts -- a circuit's lap -- began its next try at once, and the
    # try took the window: its result never came up there
    _ride_with(page, live_server, [[51, "Lap", 800, 1800]])
    kinds = page.evaluate(
        """() => { const m = Segs.on[0]; raceT += .15; Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 });
            const end = m.run.at + m.len; raceT += 100; Segs.step(end - .5, end + .5, .15, { P: 250 });
            // the next lap's try, begun where the last ended
            m.run = { at: end, t0: raceT, t: 0, sumP: 0, times: [[0, 0]] };
            return Segs.picks(3).map(p => p.kind); }"""
    )
    assert kinds == ["result"], kinds


@pytest.mark.django_db(transaction=True)
def test_segments_ending_together_say_both_results(page: Page, live_server):
    # (review, 2026-12-08) two segments ending at one place, a climb and its last kilometre at its top, finished in one
    # step: the second's result took the first's place in the same frame
    _ride_with(page, live_server, [[52, "Climb", 800, 1800], [53, "Top", 1300, 1800]])
    page.evaluate(
        """() => { const [a, b] = Segs.on; raceT += .15; Segs.step(a.s0 - 1, a.s0 + .5, .15, { P: 250 });
            raceT += 50; Segs.step(b.s0 - 1, b.s0 + .5, .15, { P: 250 }); const end = a.run.at + a.len;
            raceT += 50; Segs.step(end - .5, end + .5, .15, { P: 250 }); }"""
    )
    assert page.evaluate("Segs.results.length") == 2
    said = page.evaluate("$('#toast').textContent").split("\n")
    assert len(said) == 2 and "Climb" in said[0] and "Top" in said[1], said


@pytest.mark.django_db(transaction=True)
def test_a_segment_beginning_where_the_ride_begins_is_under_way_from_the_start(page: Page, live_server):
    # a ride from the route's line (20 m into it) on a segment starting right there: the start crossed no start, and
    # the first try went untimed (the maintainer, 2026-12-19)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 20, "b": 1020})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    assert page.evaluate("[Segs.on[0].s0, world.S0]") == [20, 20]
    page.evaluate("() => { phase = 'race'; me.v = 10; drawFrame(100); drawFrame(100); }")
    assert page.evaluate("Segs.on[0].run && Segs.on[0].run.at") == 20, "the first try went untimed"


# The route's lap as a segment (the maintainer, 2026-12-19, task 26): its length as the page works it out, from the
# route's own line to where a race on it finishes
_LAP_LEN = (
    "(() => { const T = buildTrack(ROUTES.find(r => r.id === 'center')); return T.L - lineBack(T, COURSE_S0); })()"
)
# the rider rides on at 10 m/s, a metre a step, to `upto` metres along the route: a lap's try ends where the next begins
_RIDE_LAPS = """upto => {
    let s = me.s;
    while (s < upto) {
        const to = Math.min(upto, s + 1), dt = (to - s) / 10;
        raceT += dt; me.stats.dist += to - s; Segs.step(s, to, dt, { P: 250 }); s = to;
    }
    me.s = s; segHUD();
}"""
# the ride's first step from the line, a metre ridden on power in 0.1 s
_FIRST_STEP = """() => {
    raceT += .1; Segs.step(world.S0, world.S0 + 1, .1, { P: 250 }); me.s = world.S0 + 1; me.stats.dist += 1; segHUD();
}"""
# the window's rows by their words
_ROWS = (
    "Object.fromEntries([...document.querySelectorAll('#segRows div')].map(d => "
    "[d.querySelector('dt').textContent, d.querySelector('dd').textContent]))"
)


def _ride_with_the_lap(page: Page, live_server, record, before: str = "() => {}") -> float:
    """A free ride on the centre's loop with the lap box alone on, the route's record `record(length)` -- its date a
    day's ISO words --, `before` run on the page first; returns the lap's length."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(before)
    length = page.evaluate(_LAP_LEN)
    page.evaluate(
        "rec => { Records.data.routes.center = { ...rec, date: rec.date ? Date.parse(rec.date) : null }; }",
        record(length),
    )
    page.evaluate("pickRoute('center')")
    page.locator("#segLaps").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1 && Segs.on[0].lap", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    return length


@pytest.mark.django_db(transaction=True)
def test_a_lap_begun_at_the_line_is_timed_from_the_start_and_the_next_races_it_and_the_record(page: Page, live_server):
    # a ride begun on the route's line: its first lap counts from the start; the second lap races the first, the best
    # now, and both count among the record's laps (task 26)
    # the route's record: 20 s slower than a lap at 10 m/s, of four laps ridden before
    length = _ride_with_the_lap(
        page,
        live_server,
        lambda length: {"time": round(length / 10) + 20, "date": "2026-12-01T10:00:00", "attempts": 4},
    )
    best = round(length / 10) + 20
    # its first step from the line, ridden on power (a page's own frames ride in demo mode, whose laps the record
    # leaves out: tested apart below)
    page.evaluate(_FIRST_STEP)
    assert page.evaluate("Segs.on[0].run && Segs.on[0].run.at") == pytest.approx(page.evaluate("world.S00"), abs=0.01)
    box = page.locator("#segBox")
    expect(box).to_be_visible()
    expect(box.locator("#segName")).to_have_text(page.evaluate("t('seg.lapN', { n: 1 })"))
    expect(box.locator(".sgh svg")).to_be_hidden()  # a lap is no Strava segment
    expect(box).to_contain_text(page.evaluate("t('seg.lapTime')"))
    # the whole lap at 10 m/s: 20 s faster than the record, said with the lap's number (ridden to its end, the step
    # that ends it the ride's own word of a lap's too)
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len + .001)")
    lap = page.evaluate("() => ({ t: Segs.results[0].t, n: Segs.results[0].n, best: Segs.on[0].d.best.elapsed_s })")
    assert lap["n"] == 1 and lap["t"] == pytest.approx(length / 10, abs=0.5) and lap["best"] == lap["t"], lap
    said = page.evaluate(
        "([t0, d]) => t('seg.lapFaster', { n: 1, t: fmtTime(t0), d: fmtTime(d) })", [lap["t"], round(best - lap["t"])]
    )
    expect(page.locator("#toast")).to_have_text(said)
    # the ride's own word of the new lap, said in the same step, comes under the lap's result, not in its place
    page.evaluate("rideHooks.lap(2)")
    expect(page.locator("#toast")).to_have_text(said + "\n" + page.evaluate("t('hud.lapToast', { n: 2 })"))
    # the second lap, its first's result over: halfway at the same pace it is even with the first, its best
    page.evaluate("() => { Segs.results = []; Segs.result = null; }")
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len / 2)")
    expect(box.locator("#segName")).to_have_text(page.evaluate("t('seg.lapN', { n: 2 })"))
    rows = page.evaluate(_ROWS)
    # within a second of it: the two laps' starts a step's fraction apart on the ride's clock
    assert rows[page.evaluate("t('seg.f.gapBest')")] in ("0:00", "+0:00", f"{MINUS}0:00"), rows
    assert rows[page.evaluate("t('seg.f.best')")] == page.evaluate("fmtTime", lap["t"]), rows
    assert page.evaluate("Segs.on[0].seg.effort_count") == 5  # the record's four laps and this ride's first


@pytest.mark.django_db(transaction=True)
def test_a_ride_begun_mid_lap_counts_down_to_the_line_with_the_record_and_its_laps(page: Page, live_server):
    # begun a kilometre on, as the member may choose: the lap's window comes up before the line, as a segment's does,
    # with what the record holds, and the lap it counts down to is the first
    _ride_with_the_lap(
        page,
        live_server,
        lambda _length: {"time": 600, "date": None, "attempts": 3},
        before="() => { settings.start = { from: 'km' }; settings.startKm = { center: 1 }; }",
    )
    assert page.evaluate("world.S0 - world.S00") == 1000
    # the ride's first step, then on to 300 m before the line: no lap under way from a start past the line
    page.evaluate(f"({_RIDE_LAPS})(world.S0 + 1)")
    assert page.evaluate("Segs.on[0].run") is None
    page.evaluate(f"({_RIDE_LAPS})(Segs.next(Segs.on[0], me.s) - 300)")
    box = page.locator("#segBox")
    expect(box.locator("#segName")).to_have_text(page.evaluate("t('seg.lapN', { n: 1 })"))
    rows = page.evaluate(_ROWS)
    assert rows[page.evaluate("t('seg.lapSoon')")] == page.evaluate("segLength(300)"), rows
    assert rows[page.evaluate("t('seg.f.best')")] == "10:00", rows
    assert rows[page.evaluate("t('seg.f.efforts')")] == "3", rows
    assert page.evaluate("t('seg.lapLength')") in rows, rows


@pytest.mark.django_db(transaction=True)
def test_the_lap_box_alone_asks_nothing_of_strava(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('center')")
    # the whole section: an empty line's margin sticks out of its folding part
    tall = "$('#fMode').closest('.box').getBoundingClientRect().height"
    before = page.evaluate(tall)
    page.locator("#segLaps").check()
    expect(page.locator("#segState")).to_have_text("")  # no sign-in nor Strava's permission asked for a lap
    assert page.evaluate(tall) == before  # nor a gap left where Strava's line would stand (review)
    assert page.evaluate("settings.segments.laps") is True and page.evaluate("settings.segments.on") is False
    expect(page.locator("#segLapsHint")).to_have_text(page.evaluate("t('seg.lapsHint')"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_lap_box_and_its_words_never_push_the_setup_sideways_on_a_narrow_phone(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    page.locator("#segLaps").check()
    expect(page.locator("#segFields")).to_be_visible()
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)


@pytest.mark.django_db(transaction=True)
def test_a_lap_counts_the_seconds_stood_after_the_go_and_a_pause_as_the_record_does(page: Page, live_server):
    # the record times a lap on the ride's clock, from the go: 5 s stood at the line before the first pedal stroke and
    # a pause of 40 s in a ride together (its clock the real one) are in it, and so in the window's lap (review)
    length = _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate("() => { raceT += 5; Segs.step(world.S0, world.S0, 5, { P: 0 }); }")
    assert page.evaluate("Segs.on[0].run && Math.round(Segs.on[0].run.t)") == 5
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len / 2)")
    page.evaluate("() => { raceT += 40; }")  # no step meanwhile
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len + 5)")
    assert page.evaluate("Segs.results[0].t") == pytest.approx(length / 10 + 45, abs=0.5)


@pytest.mark.django_db(transaction=True)
def test_a_page_come_back_mid_ride_numbers_its_laps_on(page: Page, live_server):
    # a ride together's page come back in its fourth lap: the lap's window counts from the ride's distance, as its own
    # word of a lap does, not from 1 again (review)
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate(
        """() => { const L = world.T.L; Segs.fresh = false;
                   me.s = world.S00 + 3 * L - .5; me.stats.dist = 3 * L - .5; }"""
    )
    page.evaluate(f"({_RIDE_LAPS})(me.s + 1)")
    expect(page.locator("#segBox #segName")).to_have_text(page.evaluate("t('seg.lapN', { n: 4 })"))


@pytest.mark.django_db(transaction=True)
def test_a_ride_begun_just_past_the_line_leaves_that_lap_untimed_as_the_record_does(page: Page, live_server):
    # begun 2 m on, the record counts its first lap for nothing (world.onceFromM): so does the window (review)
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate("() => { world.S0 = world.S00 + 2; me.s = world.S0; }")
    page.evaluate(f"({_RIDE_LAPS})(world.S0 + 5)")
    assert page.evaluate("Segs.on[0].run") is None


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "spoiled",
    [
        "() => { me.stats.demoT += 1; }",
        "() => { rideWind = { from: 0, ms: 11 }; }",
        "() => { me.stats.noRoute = true; }",
    ],
    ids=["demo-mode", "strong-wind", "from-another-browser"],
)
def test_a_lap_the_record_leaves_out_counts_for_nothing_in_the_window(page: Page, live_server, spoiled):
    # the record leaves out a lap with a second of demo mode in it, one ridden in a wind over its limit, and those of a
    # ride come from another browser: the window's best and laps' count do too (review)
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 9999, "date": None, "attempts": 2})
    page.evaluate(_FIRST_STEP)
    page.evaluate(spoiled)
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len + 5)")
    kept = page.evaluate("() => [Segs.results.length, Segs.on[0].d.best, Segs.on[0].seg.effort_count]")
    assert kept == [1, None, 2], kept


@pytest.mark.django_db(transaction=True)
def test_a_race_s_finish_keeps_its_last_lap_s_result_said_above_its_words(page: Page, live_server):
    # a race begun at the line ends its last lap at its finish, in one step: the race's words come under the lap's
    # result, not in its place (review)
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate(_FIRST_STEP)
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len + .001)")  # the lap's end, the finish, one step
    lap = page.evaluate("$('#toast').textContent")
    over = page.evaluate(
        "() => { me.finishT = raceT; finishRace(); return t('race.over', { t: fmtTime(me.finishT), place: '' }); }"
    )
    expect(page.locator("#toast")).to_have_text(lap + "\n" + over)


@pytest.mark.django_db(transaction=True)
def test_a_race_of_one_lap_and_its_lap_say_one_time(page: Page, live_server):
    # crossed at 299.96 s: the race's time is kept to the tenth, 5:00, and its lap's was said cut, 4:59 (review)
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate(_FIRST_STEP)
    page.evaluate(
        "() => { const m = Segs.on[0], end = m.run.at + m.len; "
        "m.run.t0 = 0; raceT = 299.96; Segs.step(end - .01, end, .001, { P: 250 }); }"
    )
    assert page.evaluate("[fmtTime(Segs.results[0].t), fmtTime(kept10(raceT))]") == ["5:00", "5:00"]
    expect(page.locator("#toast")).to_contain_text("5:00")


@pytest.mark.django_db(transaction=True)
def test_a_lap_begun_at_the_line_is_under_way_from_the_ride_s_own_first_step(page: Page, live_server):
    # the ride's own frames, not the test's steps: its first step from the line starts the first lap
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate("() => { me.v = 10; drawFrame(100); drawFrame(100); }")
    assert page.evaluate("Segs.on[0].run && Segs.on[0].run.at") == pytest.approx(page.evaluate("world.S00"), abs=0.01)


@pytest.mark.django_db(transaction=True)
def test_a_screen_of_one_window_gives_it_to_a_strava_segment_before_the_lap(page: Page, live_server):
    # a lap is under way the whole ride: on a phone's single window it held its place, and a starred climb never came up
    # there -- coming, under way or done (review)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.locator("#segLaps").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 2", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    page.evaluate(_FIRST_STEP)
    picked = "() => Segs.picks(1).map(p => [p.kind, !!p.m.lap])"
    assert page.evaluate(picked) == [["run", True]]  # nothing else to show: the lap's window
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[1].s0 - 300)")
    assert page.evaluate(picked) == [["soon", False]]
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[1].s0 + 100)")
    assert page.evaluate(picked) == [["run", False]]
    # three windows: the segment's try, then the lap's
    assert page.evaluate("() => Segs.picks(3).map(p => [p.kind, !!p.m.lap])") == [["run", False], ["run", True]]
    # its result, too, before the lap
    page.evaluate(f"({_RIDE_ON.replace('Segs.on[0]', 'Segs.on[1]')})(Infinity)")
    assert page.evaluate(picked) == [["result", False]]


@pytest.mark.django_db(transaction=True)
def test_a_segment_read_after_the_go_beginning_where_the_ride_did_is_timed_from_the_go(page: Page, live_server):
    # a first visit's answer from Strava slower than the countdown, or a workout's go at the first stroke: the segment
    # at the ride's start comes after the first step, and is under way from the go all the same (review)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 20, "b": 1020})
    page.evaluate(
        """() => { const get = Site.get, later = p => new Promise(done => { window.answer = () => done(get(p)); });
                   Site.get = p => p === '/strava/segments' ? later(p) : get(p); }"""
    )
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && typeof window.answer === 'function'", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    page.evaluate(_FIRST_STEP)
    page.evaluate(f"({_RIDE_LAPS})(world.S0 + 50)")  # 50 m on, the answer still to come
    go = page.evaluate("Segs.goT")
    page.evaluate("window.answer()")
    page.wait_for_function("Segs.on.length === 1", polling=100)
    assert page.evaluate("Segs.on[0].run && Segs.on[0].run.t0") == pytest.approx(go)


@pytest.mark.django_db(transaction=True)
def test_a_sight_waits_for_a_lap_s_result_and_its_number_said_together(page: Page, live_server):
    # the lap's result with the new lap's number under it is said 5 s: a sight just past the line waited 2.5 s and cut
    # it off (review)
    _ride_with_the_lap(page, live_server, lambda _length: {"time": 0, "date": None, "attempts": 0})
    page.evaluate(_FIRST_STEP)
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[0].run.at + Segs.on[0].len + .001)")
    page.evaluate("rideHooks.lap(2)")
    together = page.evaluate("$('#toast').textContent")
    page.evaluate(
        "() => { toastTick(3); rideHooks.sight({ name: 'Test sight', side: 'left', s: me.s + 200 }); sayWaiting(); }"
    )
    expect(page.locator("#toast")).to_have_text(together)


@pytest.mark.django_db(transaction=True)
def test_while_a_line_is_said_the_lap_s_window_keeps_its_place_and_a_segment_coming_up_waits(page: Page, live_server):
    # the lap gives way to the segments, but not in the middle of a line said beside its window: a segment coming up
    # took its window for the line's seconds and gave it back beside it (review)
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 800, "b": 1800})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.locator("#segLaps").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 2", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    page.evaluate(_FIRST_STEP)
    order = "() => segHUD.order.map(m => !!m.lap)"
    assert page.evaluate(order) == [True]
    page.evaluate("() => toast('Test words said', 5)")
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[1].s0 - 300)")
    assert page.evaluate(order) == [True], "a segment coming up took the lap's window while a line was said"
    page.evaluate("() => { $('#toast').classList.remove('show'); segHUD(); }")
    assert page.evaluate(order) == [True, False]  # the line over: the segment's window after the lap's


@pytest.mark.django_db(transaction=True)
def test_while_a_line_is_said_two_windows_keep_the_lap_s_beside_a_segment_s(page: Page, live_server):
    # a screen of two windows, a segment's try and the lap's shown: a second segment coming up while a line is said
    # took the lap's place, cut off behind the two segments before the windows shown were kept (review)
    page.set_viewport_size({"width": 760, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUBS, {"route": "center", "segs": [[61, "First", 800, 1300], [62, "Second", 1600, 2100]]})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.locator("#segLaps").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 3", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    page.evaluate(_FIRST_STEP)
    order = "() => segHUD.order.map(m => m.lap ? 'lap' : m.seg.name)"
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[1].s0 + 10)")
    assert page.evaluate(order) == ["lap", "First"]
    page.evaluate("() => toast('Test words said', 5)")
    page.evaluate(f"({_RIDE_LAPS})(Segs.on[2].s0 - 300)")
    assert page.evaluate(order) == ["lap", "First"], "the second segment took the lap's place while a line was said"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("record", "kept", "raced"),
    [
        (600, "{ routeT: 100, routeLaps: 2 }", [100, True, 5]),
        (50, "{ routeT: 100, routeLaps: 2 }", [50, False, 5]),
        (600, "{ routeT: 100, routeLaps: 2, noRoute: true }", [600, False, 3]),
        (600, "{ routeT: 100, routeLaps: 2, windy: true }", [600, False, 3]),
    ],
    ids=["better", "slower", "from-another-browser", "in-a-strong-wind"],
)
def test_a_page_come_back_mid_ride_races_its_ride_s_best_lap_if_better(page: Page, live_server, record, kept, raced):
    # a ride together's page come back mid-ride: its own best lap and laps come back with its sums (mpResume) --
    # forgotten, a slower lap was said faster than the best; none of a ride begun elsewhere or in a strong wind (review)
    _trainer_in_its_menu(page, live_server)
    page.evaluate("rec => { Records.data.routes.center = rec; }", {"time": record, "date": None, "attempts": 3})
    page.evaluate("pickRoute('center')")
    page.locator("#segLaps").check()
    page.evaluate(
        f"""() => {{ const k = {kept};
            mpResume = s => {{ me.s = s;
                Object.assign(me.stats, {{ routeT: k.routeT, routeLaps: k.routeLaps, noRoute: !!k.noRoute }}); }};
            // a ride together rides in its host's wind (js/race.js)
            groupRide = {{ gid: 'g', kind: 'ride', startAt: Date.now() + 60000, startM: 0, resumeM: 3000,
                wind: k.windy ? {{ from: 0, ms: 11 }} : null }};
            settings.mode = 'free'; startRace(); }}"""
    )
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    got = page.evaluate(
        "() => { const s = Segs.on[0].seg; return [s.pr_s, s.pr_date === segToday(), s.effort_count]; }"
    )
    assert got == raced, got


@pytest.mark.django_db(transaction=True)
def test_a_segment_read_after_the_rider_rode_past_its_end_is_not_joined(page: Page, live_server):
    # a segment beginning at the ride's start, read only once the rider has left it behind: no try from the go (review)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STUB, {"route": "center", "a": 20, "b": 120})
    page.evaluate(
        """() => { const get = Site.get, later = p => new Promise(done => { window.answer = () => done(get(p)); });
                   Site.get = p => p === '/strava/segments' ? later(p) : get(p); }"""
    )
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && typeof window.answer === 'function'", polling=100)
    page.evaluate("() => { phase = 'race'; }")
    page.evaluate(_FIRST_STEP)
    page.evaluate(f"({_RIDE_LAPS})(world.S0 + 150)")  # past its end, the answer still to come
    page.evaluate("window.answer()")
    page.wait_for_function("Segs.on.length === 1", polling=100)
    assert page.evaluate("Segs.on[0].run") is None


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "size,seg,figures,mode,wide",
    [
        ((800, 600), True, 2, "race", 250),
        ((800, 600), True, 4, "race", 180),
        ((800, 600), False, 4, "race", 400),
        ((1024, 690), True, 4, "race", 400),
        ((1024, 600), True, 4, "race", 400),
        ((800, 600), True, 2, "free", 500),
        ((1024, 600), True, 2, "free", 700),
    ],
    ids=["800-seg-two", "800-seg-four", "800-four", "1024x690-seg-four", "1024x600-seg-four", "800-seg-alone",
         "1024-seg-alone"],
)  # fmt: skip
def test_on_a_low_screen_a_line_said_keeps_its_room_clear_of_the_table_a_window_and_the_top(
    page: Page, live_server, size, seg, figures, mode, wide
):
    # (review, #714) under 720 px tall the line was narrowed by the table on both sides, and with no table on screen as
    # well: 54 px wide at 800 x 600 beside a segment's window, over the table's rows and the figures at the top at
    # 1024 x 600; now it is centred in the room the table leaves, and as before with none
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="kk")
    page.evaluate(_STUBS, {"route": "center", "segs": [[11, "Ridden", 800, 1800]]})
    page.evaluate("pickRoute('center')")
    if seg:
        page.locator("#segOn").check()
    if figures == 4:
        four = {"fields": {"power": True, "wkg": True, "gapT": True, "hr": True}}
        page.evaluate("board => { settings.board = board; renderBoardFields(); }", four)
    page.evaluate("mode => { settings.mode = mode; $('#bots').value = '3'; startRace(); }", mode)
    page.wait_for_function(f"phase === 'countdown' && Segs.on.length === {int(seg)}", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 11);
            if (m) Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 });
            me.s = 1600; for (let i = 0; i < 4; i++) drawFrame(50);
            segHUD(); toast(t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' }), 5);
            // a free ride's own words, five seconds after its start, took the line's place on a slow computer
            window.toast = () => {};
        }"""
    )
    expect(page.locator("#toast.show")).to_be_visible()
    expect(page.locator("#board")).to_be_visible() if mode == "race" else expect(page.locator("#board")).to_be_hidden()
    if seg:
        page.wait_for_function(_ROW_SIZED, polling=50)
    where = page.evaluate(
        """() => { const r = s => { const e = $(s).getBoundingClientRect(); return [e.x, e.y, e.right, e.bottom]; };
            return { toast: r('#toast'), board: r('#board'), top: r('#hudTop'), seg: r('#segBox') }; }"""
    )
    line = where["toast"]

    def apart(other):
        return line[2] <= other[0] or line[0] >= other[2] or line[3] <= other[1] or line[1] >= other[3]

    assert apart(where["board"]) and apart(where["top"]) and apart(where["seg"]), where
    assert 0 <= line[0] and line[2] <= size[0], where
    assert line[2] - line[0] >= wide, where  # room to be read: 0-96 px with the table, 278 px with none (review)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["center", "candy-kingdom"])
def test_the_window_stands_over_the_map_card_whatever_the_card_shows(page: Page, live_server, route: str):
    """(audit, 2026-12-24) On a phone held upright the lap's window lay over the map card's grade: it stood a fixed
    height up, and a kids' route's stars and the wind made the card taller."""
    page.set_viewport_size({"width": 390, "height": 844})
    _trainer_in_its_menu(page, live_server)
    page.evaluate("route => { pickRoute(route); if (!$('#windOn').checked) $('#windOn').click(); }", route)
    page.locator("#segLaps").check()
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    page.evaluate("() => { phase = 'race'; me.v = 10; drawFrame(200); }")
    expect(page.locator("#hudWind")).to_be_visible()
    # the window's place follows the card's height a frame later (a ResizeObserver)
    page.wait_for_function(
        "() => $('#segBox').getBoundingClientRect().bottom <= $('#hudTR').getBoundingClientRect().top",
        polling=100,
        timeout=5000,
    )
