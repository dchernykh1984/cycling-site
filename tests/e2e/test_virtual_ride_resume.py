"""Back in a ride or race together after its page went off -- a power cut, a crash (the maintainer, 2026-12-03): where
the site last saw the rider, the clock having run on as for a rider who fell there; what this browser kept of the ride
carried on, so it goes to Strava as one ride with a pause; and the others stand grey where they were meanwhile."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a race on the Central loop under way for ten minutes, its member the page's rider; `resume` where the site says they
# come back (null: they never rode it)
_UNDER_WAY = """resume => {
    MP.offset = 0; MP.status = 'on'; mpSchedule = () => {};
    Records.me = Object.assign({}, Records.me || {}, { authenticated: true, user_id: 1 });
    MP.groups = [{ id: 9, route: 'center', route_name: 'Center', host: { user_id: 2, name: 'Organizer' },
        is_member: true, is_host: false, members: [{ user_id: 1, name: 'Anna' }, { user_id: 2, name: 'Organizer' }],
        cancelled: false, wind_ms: 0, wind_from_deg: 0, start_at: new Date(Date.now() - 600e3).toISOString(),
        kind: 'race', mode: 'group', group_gap_s: 0, itt_interval_s: 30, draft_between_groups: true, loop: true,
        start_m: 0, finish_m: null, controls: [], resume_m: resume }];
}"""
# what this browser kept of race 9 at 3000 m: 300 s ridden, two track points, two seconds of power
_KEPT = """gid => localStorage.setItem('virtual-ride:resume', JSON.stringify({ gid, uid: 1, s: 3000, lap: 0,
    stats: { dist: 2980, gain: 40, sumP: 60000, sumCad: 0, nCad: 0, maxV: 12, t: 300, sumHR: 0, nHR: 0, maxHR: 0,
             real: true, demoT: 0 },
    track: [[1, 43.2, 76.9, 800, 1, 5, 200, 85, 0], [2, 43.2, 76.9, 800, 6, 5, 200, 85, 0]], powerLog: [200, 210],
    rr: [] }))"""


def _back_in(page: Page) -> None:
    page.evaluate("mpEnter(MP.groups[0])")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(16)")


@pytest.mark.django_db(transaction=True)
def test_a_rider_comes_back_where_they_were_the_clock_run_on_and_the_kept_ride_carried_on(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, 3020)
    page.evaluate(_KEPT, 9)
    _back_in(page)
    got = page.evaluate("[phase, me.s, Math.round(me.stats.dist), me.track.length, me.powerLog.length, raceT]")
    # at 3020 m, the 20 m since the browser kept it counted; its track and power go on; ten minutes on the clock
    assert got[:5] == ["race", 3020, 3000, 2, 2], got
    assert 595 <= got[5] <= 610, got
    page.evaluate("drawFrame(700)")
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.resumed', { km: fmt1(3) })"))


@pytest.mark.django_db(transaction=True)
def test_on_another_device_or_another_race_kept_the_ride_starts_where_the_site_saw_the_rider(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, 3020)
    page.evaluate(_KEPT, 7)  # kept in another race
    _back_in(page)
    assert page.evaluate("[me.s, Math.round(me.stats.dist), me.track.length]") == [3020, 3000, 0]


@pytest.mark.django_db(transaction=True)
def test_a_member_who_never_rode_it_joins_from_its_start(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, None)
    _back_in(page)
    assert page.evaluate("[me.s === world.S0, me.stats.dist]") == [True, 0]


@pytest.mark.django_db(transaction=True)
def test_the_card_offers_to_continue_from_where_the_page_went_off(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, 3020)
    page.evaluate("renderMP()")
    go = page.locator('#mpGroups .mp-group[data-gid="9"] .go')
    expect(go).to_have_text(page.evaluate("t('mp.resume', { km: fmt1(3) })"))


@pytest.mark.django_db(transaction=True)
def test_a_rider_whose_page_went_off_stands_grey_leaving_no_wake_until_they_come_back(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, None)
    _back_in(page)
    look = """away => {
        MP.riders = [{ user_id: 2, name: 'Organizer', route: 'center', distance_m: me.s + 3, speed_ms: 0,
                       cadence_rpm: 0, power_w: 0, lane_m: me.lane, away, age_s: 30 }];
        mpSyncRemotes();
        const b = bots.find(x => x.uid === 2), m = riderModels.get(b); let grey = 0, all = 0;
        m.g.traverse(o => { if (o.isMesh) { all++; if ([].concat(o.material)[0] === AWAY_GREY) grey++; } });
        return [grey === all, grey === 0, wakeOf(me, b) === 0];
    }"""
    assert page.evaluate(look, True) == [True, False, True]  # stood grey where they were, no wake behind them
    assert page.evaluate(look, False) == [False, True, False]  # back: their own colours, their wake again


@pytest.mark.django_db(transaction=True)
def test_a_race_number_keeps_to_its_plate_and_to_its_rider(page: Page, live_server):
    """(review, 2027-01-02) "100" ran past its plate's edges; a number changed on a rider gone grey threw; the rider's
    own figure, made anew for other clothes, lost it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, None)
    _back_in(page)
    seen = page.evaluate(
        """() => {
            const wide = [], real = CanvasRenderingContext2D.prototype.fillText;
            CanvasRenderingContext2D.prototype.fillText = function (text, x, y, most = Infinity) {
                const room = this.canvas.width / this.getTransform().a;
                wide.push([text, Math.min(most, this.measureText(text).width), room]);
                real.call(this, text, x, y, most);
            };
            const m = makeRider(CHARS[0]);
            ['7', '100', '3000', '88888'].forEach(bib => setBib(m, bib));
            CanvasRenderingContext2D.prototype.fillText = real;
            awayModel(m, true); setBib(m, '300'); awayModel(m, false);
            const on = m.bibPlate.material !== AWAY_GREY && !!m.bibPlate.material.map;
            me.bib = '12'; setPlayerChar(settings.char);
            return { over: wide.filter(([, w, room]) => w > room - 20).map(([text]) => text), drawn: wide.length, on,
                     own: !!playerAvatar.bibPlate };
        }"""
    )
    assert seen == {"over": [], "drawn": 4, "on": True, "own": True}


@pytest.mark.django_db(transaction=True)
def test_the_ride_is_kept_as_it_is_ridden_and_forgotten_once_saved(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, None)
    _back_in(page)
    kept = page.evaluate(
        "() => { me.s += 100; keptRideAt = 0; mpKeepRide();"
        " const k = JSON.parse(localStorage.getItem('virtual-ride:resume')); return [k.gid, k.uid, k.s === me.s]; }"
    )
    assert kept == [9, 1, True]
    page.evaluate(
        "() => { Records.synced = true; Site.post = async () => { throw new Error('offline'); };"
        " Records.push({ route: 'center', group: true, time: 100, dist: 3 }, []); }"
    )
    assert page.evaluate("localStorage.getItem('virtual-ride:resume')") is None


# the race of _UNDER_WAY over 1000 m past its start, its rider back 2 km past that line; `kept` what this browser kept:
# the race over at 140.5 s with its result there, or nothing (another device)
_OVER_AND_BACK = """kept => {
    Object.assign(MP.groups[0], { finish_m: 1000, resume_finished_s: 150 });
    Site.post = () => new Promise(() => {}); Site.get = () => new Promise(() => {});
    if (kept) localStorage.setItem('virtual-ride:resume', JSON.stringify({ gid: 9, uid: 1, s: 3000, lap: 0,
        stats: { dist: 2980, gain: 40, sumP: 60000, sumCad: 0, nCad: 0, maxV: 12, t: 300, sumHR: 0, nHR: 0, maxHR: 0,
                 real: true, demoT: 0 },
        track: [], powerLog: [200, 210], rr: [], finishT: 140.5,
        result: { ride: { id: 'r', date: 1, route: 'center', time: 140.5, dist: 1, avgSpeed: 25.6, avgPower: 205 },
                  list: [{ name: 'You', t: 140.5, me: true }], place: 1, sx: [] } }));
}"""


@pytest.mark.parametrize(("kept", "time"), [(True, 140.5), (False, 150)])
@pytest.mark.django_db(transaction=True)
def test_a_rider_back_in_their_cool_down_carries_on_from_the_race_s_result(page: Page, live_server, kept, time):
    """(the maintainer, 2026-12-05) Past its line a race's rider cools down before saving it: a page back meanwhile
    keeps the race's result -- this browser's, or the time at the line the site kept on another device -- and the
    cool-down goes on, saved from the pause; finished anew, the race took the time the page came back at."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_UNDER_WAY, 3020)
    page.evaluate(_OVER_AND_BACK, kept)
    _back_in(page)
    page.evaluate("() => { for (let i = 0; i < 10; i++) drawFrame(200); }")
    back = page.evaluate("[phase, me.s > world.FIN, me.finishT, !!me.cooling, world.result.ride.time]")
    assert back == ["race", True, time, True, time], back
    assert page.evaluate("Records.data.history.length") == 0
    page.evaluate("() => { keptRideAt = 0; mpKeepRide(); }")  # kept on with its result
    assert page.evaluate("JSON.parse(localStorage.getItem('virtual-ride:resume')).result.ride.time") == time
    page.click("#btnPause")
    expect(page.locator("#pauseHint")).to_have_text(page.evaluate("t('pause.cool')"))
    page.click("#btnFinish")
    assert page.evaluate("[phase, Records.data.history.length, Records.data.history[0].time]") == ["done", 1, time]


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_comes_back_on_from_its_step_not_over_from_its_first(page: Page, live_server):
    # its kept ride carried on, but its workout started over from the first step (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(_UNDER_WAY, 3020)
    page.evaluate("() => { MP.groups[0].kind = 'plan'; }")
    page.evaluate(_KEPT, 9)
    # the workout the rider picked (js/workouts.js): two steps of ten minutes by power
    page.evaluate(
        "() => { globalThis.planToRide = () => ({ name: 'Tempo', from: {}, steps: [{ min: 10, w: 150, cues: [] }, "
        "{ min: 10, w: 200, cues: [] }] }); }"
    )
    steps = page.evaluate("planToRide().steps.length")
    page.evaluate(
        """n => { const kept = JSON.parse(localStorage.getItem('virtual-ride:resume'));
            kept.work = { t: 400, idx: 0, st: 400, sd: 0, cue: 0, ss: Array.from({ length: n }, () => ({ time: 0,
                          dist: 0, sumCad: 0, n: 0, zone: 0, aimed: 0, sumP: 0 })), active: true, n,
                          name: planToRide().name ?? null };
            localStorage.setItem('virtual-ride:resume', JSON.stringify(kept)); }""",
        steps,
    )
    _back_in(page)
    assert page.evaluate("[rideMode, Work.t >= 400]") == ["plan", True]
