"""How the virtual ride page names each kind of ride (the maintainer, 2026-11-30): a workout, a free ride, a ride
together, a group race, a time trial -- in its history, in the list of who is riding where, and on a ride's results."""

import datetime
import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_cooldown import _riding
from tests.test_virtual_ride_hrv import _messages
from trainer import cooldown, fit
from trainer.models import VirtualRide


def _row(n: int, kind: str = "race", group_kind: str | None = None, group_mode: str | None = None) -> dict:
    """A saved ride as the site lists it."""
    return {
        "id": n, "finished_at": f"2026-11-2{n}T10:00:00Z", "kind": kind, "route": "center", "duration_s": 900,
        "avg_speed_kmh": 30, "avg_power_w": 200, "place": None, "field_size": None, "power_source": "measured",
        "wind_ms": 0, "wind_from_deg": 0, "group_kind": group_kind, "group_mode": group_mode,
    }  # fmt: skip


@pytest.mark.django_db(transaction=True)
def test_the_history_names_a_group_ride_as_its_card_did(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    # newest first, as the site lists them
    rides = [_row(5, group_kind="race", group_mode="itt"), _row(4, group_kind="race", group_mode="group"),
             _row(3, group_kind="ride", group_mode="group"), _row(2, "plan"), _row(1)]  # fmt: skip
    shown = page.evaluate(
        """rides => {
            const SUMMARY = { rides: 5, distance_km: 50, elevation_m: 0, time_s: 4500, routes: [], peaks: {} };
            Records.data = Object.assign(recordsFromServer(SUMMARY, rides, null), { owner: null });
            renderRecords();
            return [...document.querySelectorAll('#recHist li > span:nth-child(2)')].map(s => s.textContent);
        }""",
        rides,
    )
    words = page.evaluate("['hist.itt', 'hist.group', 'hist.ride', 'hist.plan'].map(k => t(k) + routeName('center'))")
    # a race alone says nothing before its route
    assert shown == [*words, page.evaluate("routeName('center')")], json.dumps(shown, ensure_ascii=False)


@pytest.mark.django_db(transaction=True)
def test_who_rides_where_says_what_their_group_is(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    rider = {"name": "B", "status": "ride", "route": "center", "mode": "race", "group_id": None}
    online = [
        {**rider, "user_id": 1, "group_id": 7, "group_kind": "ride", "group_mode": "group"},
        {**rider, "user_id": 2, "group_id": 8, "group_kind": "race", "group_mode": "group"},
        {**rider, "user_id": 3, "group_id": 9, "group_kind": "race", "group_mode": "itt"},
        {**rider, "user_id": 4, "mode": "plan"},
        {**rider, "user_id": 5},
    ]
    shown = page.evaluate(
        """online => {
            MP.status = 'on'; MP.online = online; renderMP();
            return [...document.querySelectorAll('.mp-chip small')].map(s => s.textContent);
        }""",
        online,
    )
    route = page.evaluate("routeName('center')")
    words = page.evaluate("['where.ride', 'where.group', 'where.itt', 'where.plan', 'where.race'].map(k => t(k))")
    assert shown == [f"{w}: {route}" for w in words], json.dumps(shown, ensure_ascii=False)


@pytest.mark.django_db(transaction=True)
def test_on_the_page_a_ride_in_a_wind_within_the_limit_sets_its_route_s_time_and_no_top_speed(page: Page, live_server):
    """(the maintainer, 2026-12-13) round a loop a wind mostly costs time: up to the site's limit a time counts."""
    _trainer_in_its_menu(page, live_server)
    kept = page.evaluate(
        """() => {
            Records.data = Records.empty();
            const ride = { id: 'r', date: Date.now(), route: 'center', time: 900, dist: 7, avgSpeed: 28, avgPower: 200,
                           real: true, demo: false, maxSpeed: 40, gain: 10, place: 1, of: 1, char: settings.char };
            Records.add({ ...ride, routeTime: 900 }, []);
            const within = { ms: ROUTE_TIME_WIND_MS, from: 0 }, over = { ms: ROUTE_TIME_WIND_MS + 1, from: 0 };
            Records.add({ ...ride, time: 800, routeTime: 800, maxSpeed: 70, wind: within }, []);
            Records.add({ ...ride, time: 700, routeTime: 700, wind: over }, []);
            return { time: Records.data.routes.center.time, top: Records.data.maxSpeed.v, limit: ROUTE_TIME_WIND_MS };
        }"""
    )
    assert kept == {"time": 800, "top": 40, "limit": 10}, kept


@pytest.mark.django_db(transaction=True)
def test_every_ride_that_rode_its_route_whole_sets_its_time_on_the_page(page: Page, live_server):
    # a race's own time, and the first pass of a free ride, a workout, a ride together or a race of several laps (the
    # maintainer, 2026-12-13: a route ridden in free rides alone read "not ridden yet"); one that never rode the whole
    # of it from its start, or rode in a wind stronger than the site's limit for a route's time, sets none
    _trainer_in_its_menu(page, live_server)
    told = page.evaluate(
        """() => {
            Records.data = Records.empty();
            const ride = { id: 'r', date: Date.now(), route: 'center', time: 300, dist: 2, avgSpeed: 24, avgPower: 200,
                           real: true, demo: false, maxSpeed: 40, gain: 10, place: 1, of: 1, char: settings.char };
            const part = Records.add({ ...ride, whole: false, routeTime: null }, []).news;
            const wind = { ms: ROUTE_TIME_WIND_MS + 2, from: 0 }, long = { ...ride, kind: 'free', time: 2400 };
            const windy = Records.addWorkout({ ...long, routeTime: 700, wind }, []).news;
            const once = Records.add({ ...ride, time: 900, avgSpeed: 8, routeTime: 900 }, []).news;
            const free = Records.addWorkout({ ...long, routeTime: 850 }, []).news;
            const laps = Records.add({ ...ride, time: 2700, whole: false, routeTime: 880 }, []).news;
            const route = Records.data.routes.center;
            renderRecords();
            const rows = [...document.querySelectorAll('#recRoutes .rrow')];
            const shown = rows.find(r => r.textContent.includes(routeName('center'))).querySelector('.rv').textContent;
            const faster = t('rec.bestFaster', { t: fmtTime(850), d: fmtTime(50) });
            return { part, windy, once, free, laps, time: route.time, attempts: route.attempts, shown, faster,
                     first: t('rec.first', { t: fmtTime(900) }), best: fmtTime(850) };
        }"""
    )
    assert told["part"] == [] and told["windy"] == [] and told["once"] == [told["first"]], told
    assert told["free"] == [told["faster"]] and told["laps"] == [], told
    assert (told["time"], told["attempts"]) == (850, 3) and told["shown"].startswith(told["best"]), told


@pytest.mark.django_db(transaction=True)
def test_a_free_ride_s_first_pass_of_its_route_is_its_time_on_it_and_goes_to_the_site(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world", polling=100)
    ridden = page.evaluate(
        """() => {
            const once = world.onceM, lap = world.T.L - lineBack(world.T, world.S0);
            // ridden to a few metres before the route's end, 200 s in, then over it at 10 m/s
            phase = 'race'; cdT = -1; raceT = 200; me.stats.dist = once - 4; me.s = world.S0 + once - 4; me.v = 10;
            const before = me.stats.routeT;
            const inp = { P: 300, cad: 90, mode: 'power', hr: 0, direct: false };
            for (let i = 0; i < 90 && me.stats.routeT == null; i++) stepRide(1 / 60, inp, i / 60);
            const at = me.stats.routeT, on = raceT;
            for (let i = 0; i < 600; i++) stepRide(1 / 60, inp, 2 + i / 60); // and on, into its second lap
            const sent = []; Records.push = ride => sent.push(ride);
            Records.data = Records.empty(); finishFree();
            const kept = Records.data.history[0];
            return { once, lap, before, at, on, later: me.stats.routeT, time: kept.time, routeTime: kept.routeTime,
                     best: Records.best('center'), sent: sent.length && sent[0].routeTime };
        }"""
    )
    assert ridden["once"] == pytest.approx(ridden["lap"]) and ridden["once"] > 1000, ridden
    # set once, at the moment the line was passed inside the step that passed it: 0.4 s on, at 10 m/s
    assert ridden["before"] is None and ridden["at"] == pytest.approx(200.4, abs=0.05), ridden
    assert ridden["at"] <= ridden["on"] and ridden["later"] == ridden["at"], ridden
    assert ridden["routeTime"] == pytest.approx(200.4, abs=0.05) and ridden["time"] > ridden["routeTime"] + 5, ridden
    assert ridden["best"] == ridden["routeTime"] == ridden["sent"], ridden


@pytest.mark.django_db(transaction=True)
def test_a_ride_come_back_past_its_route_s_end_has_no_time_on_it_and_a_late_start_counts_from_itself(
    page: Page, live_server
):
    # a ride together come back 5 km past the line, the rider standing, was given 40 min less 2 s a metre: a time
    # below zero the site refused the whole ride for, or a record never ridden (review, 2026-12-13)
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world", polling=100)
    seen = page.evaluate(
        """() => {
            const once = world.onceM, inp = { P: 300, cad: 90, mode: 'power', hr: 0, direct: false };
            const ride = n => { for (let i = 0; i < n; i++) stepRide(1 / 60, inp, i / 60); };
            // back in the ride 500 m past the line, standing
            phase = 'race'; cdT = -1; raceT = 2400; me.v = 0; me.stats.dist = once + 500; me.s = world.S0 + once + 500;
            ride(120);
            const jumped = me.stats.routeT === undefined ? null : me.stats.routeT, none = routeTimeOf(raceT);
            // begun in another browser, come back before the line and ridden over it: no start here to count from
            Object.assign(me.stats, { dist: once - 4, noRoute: true }); me.s = world.S0 + once - 4; me.v = 10;
            ride(90);
            const elsewhere = me.stats.routeT === undefined ? null : me.stats.routeT;
            // come 600 s late to its start, the line passed 200 s after its own go
            Object.assign(me.stats, { dist: once - 4, noRoute: false, routeFrom: 600 }); me.s = world.S0 + once - 4;
            me.v = 10; raceT = 800;
            ride(90);
            return { jumped, none, elsewhere, late: me.stats.routeT };
        }"""
    )
    assert seen["jumped"] is None and seen["none"] is None and seen["elsewhere"] is None, seen
    assert seen["late"] == pytest.approx(200.4, abs=0.05), seen
    # and the page's own paths set what the step reads: a ride together entered 600 s after its start marks its own
    # start, one another browser began (nothing of it kept here) is marked as having none (review, 2026-12-13)
    marks = page.evaluate(
        """() => {
            const inp = { P: 300, cad: 90, mode: 'power', hr: 0, direct: false };
            groupRide = { gid: 7, startAt: Date.now() - 600000, race: null };
            phase = 'countdown';
            Object.assign(me.stats, { dist: 0, routeFrom: undefined, noRoute: false, routeT: null });
            me.s = world.S0; me.v = 0;
            stepRide(1 / 60, inp, 0);
            const went = phase, from = me.stats.routeFrom;
            localStorage.removeItem(RESUME_KEY); mpResume(world.S0 + 500);
            const marked = { noRoute: me.stats.noRoute, dist: Math.round(me.stats.dist) };
            groupRide = null;
            return { went, from, ...marked };
        }"""
    )
    assert marks["went"] == "race" and marks["from"] == pytest.approx(600, abs=1), marks
    assert marks["noRoute"] is True and marks["dist"] == 500, marks


@pytest.mark.django_db(transaction=True)
def test_a_race_s_time_on_its_route_is_its_own_and_a_ride_from_further_on_counts_its_laps_from_the_line(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'race'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world", polling=100)
    race = page.evaluate(
        """() => {
            const length = world.FIN - world.S0;
            // a race that ends on the route's own finish: its time on the route is its own, to the tenth
            me.stats.routeT = 1499.96; const own = routeTimeOf(1500);
            me.stats.routeT = 480; const firstLap = routeTimeOf(1500); // a race of several laps: its best one
            me.stats.routeT = null; const none = routeTimeOf(1500) === null; // the page's word: none
            me.stats.noRoute = true; const noWord = routeTimeOf(1500) === undefined; // another browser's: no word
            delete me.stats.noRoute;
            return { once: world.onceM, length, own, firstLap, none, noWord,
                     sent: JSON.stringify({ a: routeTimeOf(1500) }) };
        }"""
    )
    assert race["once"] == pytest.approx(race["length"]), race
    assert (race["own"], race["firstLap"], race["none"], race["noWord"]) == (1500, 480, True, True), race
    assert race["sent"] == '{"a":null}', race  # none is sent as null: the site gives such a race no time of its own
    page.evaluate(
        "() => { phase = 'menu'; startMenu(); settings.start = { from: START_FROM.KM };"
        " settings.startKm = { center: 3 }; startRace(); }"
    )
    page.wait_for_function("phase === 'countdown' && !!world && world.S0 > world.S00", polling=100)
    # 3 km on: the route's line is the rest of the lap away, and its first whole lap ends a route further
    further = page.evaluate("({ from: world.onceFromM, lap: world.T.L, once: world.onceM, len: world.onceLenM })")
    assert further["from"] == pytest.approx(further["lap"] - 3000), further
    assert further["once"] == pytest.approx(further["from"] + further["len"]), further


# rides the route at `speed` m/s from where the rider is to `to` metres of the ride, a sixtieth of a second a step
_RIDE_TO = """(to, speed) => {
    const inp = { P: 0, cad: 90, mode: 'power', hr: 0, direct: true, wheelKmh: speed * 3.6 };
    me.v = speed;
    for (let i = 0; i < 200000 && me.stats.dist < to; i++) stepRide(1 / 60, inp, raceT);
}"""


@pytest.mark.django_db(transaction=True)
def test_the_best_of_a_ride_s_whole_laps_is_its_time_on_the_route(page: Page, live_server):
    """(the maintainer, 2026-12-14) a ride's later laps counted for nothing: the first pass alone was its time."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('sokol'); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world", polling=100)
    laps = page.evaluate(
        """(rideTo) => {
            const go = eval(rideTo), L = world.T.L, len = world.onceLenM, times = [];
            phase = 'race'; cdT = -1; raceT = 0; me.stats.routeFrom = 0;
            go(len + 1, 8); times.push(me.stats.routeT);       // the first lap at 8 m/s
            go(L + len + 1, 16); times.push(me.stats.routeT);  // the second faster, most of it at 16 m/s
            go(2 * L + len + 1, 6); times.push(me.stats.routeT); // the third slower: the second stands
            // saved: what goes to the site, and what the page's own records make of it
            const sent = []; Site.post = (path, body) => { sent.push(body); return new Promise(() => {}); };
            Records.synced = true; Records.data = Records.empty(); finishFree();
            return { L, len, times, laps: routeLapsOf(), sent: sent.map(body => body.route_laps),
                     attempts: Records.data.routes.sokol.attempts };
        }""",
        _RIDE_TO,
    )
    first, second, third = laps["times"]
    assert first == pytest.approx(laps["len"] / 8, abs=1.5), laps
    assert second < first * 0.7 and third == second, laps
    # the route's attempts are its passes: three of them in this one ride, told to the site and counted by the page
    assert (laps["laps"], laps["sent"], laps["attempts"]) == (3, [3], 3), laps


@pytest.mark.django_db(transaction=True)
def test_a_race_s_last_lap_ends_at_its_line_and_its_cool_down_s_laps_count_but_none_with_demo_mode_in_it(
    page: Page, live_server
):
    """(the maintainer, 2026-12-14) every lap really ridden counts -- a race's last, at the lap's own line, and the
    laps of its cool-down --, none ridden in demo mode."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('sokol'); settings.mode = 'race'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world", polling=100)
    ridden = page.evaluate(
        """(rideTo) => {
            const go = eval(rideTo), L = world.T.L, len = world.onceLenM;
            phase = 'race'; cdT = -1; raceT = 0; me.stats.routeFrom = 0;
            go(len - 5, 8); const before = { over: me.finishT != null, lap: me.stats.routeT };
            go(len + 1, 8); // over the line: the race over, its lap timed in the same step
            const race = { time: me.finishT, lap: me.stats.routeT, kept: world.result.ride.routeTime,
                           length: world.FIN - world.S0, cooling: me.cooling };
            go(L + len + 1, 16); const cooled = me.stats.routeT; // a lap of the cool-down, faster
            // a faster one still, a second of it in demo mode: no lap ridden
            const demo = { P: 0, cad: 90, mode: 'demo', hr: 0, direct: true, wheelKmh: 72 };
            for (let i = 0; i < 60; i++) stepRide(1 / 60, demo, raceT);
            go(2 * L + len + 1, 20); const withDemo = me.stats.routeT;
            go(3 * L + len + 1, 20); const after = me.stats.routeT; // and the next, ridden: counted again
            saveRace();
            return { L, len, before, race, cooled, withDemo, after, saved: world.result.ride.routeTime,
                     savedTime: world.result.ride.time, laps: world.result.ride.routeLaps };
        }""",
        _RIDE_TO,
    )
    assert ridden["before"] == {"over": False, "lap": None}, ridden
    race = ridden["race"]
    # the race ends where the lap does, its time the lap's
    assert race["length"] == pytest.approx(ridden["len"]) and race["cooling"] is True, ridden
    assert race["lap"] == pytest.approx(race["time"], abs=0.2) and race["kept"] == pytest.approx(race["time"], abs=0.1)
    assert ridden["cooled"] < race["lap"] * 0.7 and ridden["withDemo"] == ridden["cooled"], ridden
    assert ridden["after"] < ridden["cooled"] * 0.9, ridden
    # saved with its cool-down: the race's own time and distance, its route's time the best lap ridden
    assert ridden["saved"] == pytest.approx(ridden["after"], abs=0.1), ridden
    assert ridden["savedTime"] == pytest.approx(race["time"], abs=0.1), ridden
    # and three of the route's attempts: the race's lap, the cool-down's and the last -- not the one with demo mode
    assert ridden["laps"] == 3, ridden


@pytest.mark.django_db
def test_the_file_the_page_makes_of_a_ride_says_what_the_site_s_does(page: Page, live_server):
    """(the maintainer, 2026-12-29) one format for every ride: the page's "Save to a file" and the site's, for the
    services and the cabinet, are two writers of one file, message for message."""
    _trainer_in_its_menu(page, live_server)
    unknown, small, big = [0, 0, 0, 0], [1, 34, 0, 0], [2, 50, 6, 18]  # a gear: not told, its front alone, told
    points = [
        [0, 43.2402, 76.929, 832, 0, 0, 0, 0, 0, *unknown],
        [1.2, 43.2403, 76.9291, 948.9, 8.4, 8.25, 201, 88, 0, *small],  # 7244.5 fifths of a metre over -500: a half
        [2.1, -43.2404, -76.9292, 832.4, 16.9, 8.51, 1204, 91, 141, *big],
        [3.1, 43.2405, 76.9293, 2901.8, 25.3, 8.4, 233, 0, 152, *[2, 50, 7, 16]],  # the cranks still, a sprocket down
        [24.1, 43.2406, 76.9294, -12.2, 4025.3, 0, 0, 0, 152, *unknown],  # twenty seconds paused
    ]
    # points a hair under a second after the one before, both in one second of the clock, the ride's last among them
    # (issue #827, review)
    near = [[t, *point[1:]] for t, point in zip((0, 1, 1.9, 3, 3.9), points, strict=True)]
    end = datetime.datetime(2026, 12, 29, 8, 0, 3, 950000, tzinfo=datetime.UTC)
    for track, rr, seconds, metres in (
        (near, [], 3.9, 4031),
        (points, [812, 805, 799, 790, 801, 820, 815], 24.9, 4031),  # the ride's end a moment after its last point
        ([point[:9] for point in points], [], 12, 2000),  # a race's cool-down, run on past its line
    ):
        ride = VirtualRide(
            pk=1, finished_at=end, duration_s=seconds, distance_m=metres, avg_power_w=182, elevation_gain_m=71,
            max_speed_kmh=30.6,
        )  # fmt: skip
        own = {"end": round(end.timestamp() * 1000), "seconds": seconds, "metres": metres, "maxSpeed": 30.6}
        told = {"points": track, "rr": rr, **own, "avgPower": 182, "gain": 71}
        written = page.evaluate("ride => [...rideFit(ride)]", told)
        assert _messages(bytes(written)) == _messages(fit.activity(ride, track, rr))


@pytest.mark.django_db(transaction=True)
def test_a_race_s_cool_down_stands_beside_its_result_and_goes_with_it_everywhere_else(page: Page, live_server):
    """(#810; the maintainer, 2026-12-31) What is ridden on past a race's line counts wherever a ride does but in the
    race's result: the results and the history name it, the totals have it in them, and the page's file says of the
    whole ride what the site's does."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "medeu", finish_m=2000)
    got = page.evaluate(
        """() => {
            const ride = (to, P, speed) => {
                const inp = { P, cad: 90, mode: 'power', hr: P, direct: true, wheelKmh: speed * 3.6 };
                me.v = speed;
                for (let i = 0; i < 200000 && me.stats.dist < to; i++) stepRide(1 / 60, inp, raceT);
            };
            let sent = null;
            Records.synced = true; Records.data = Records.empty();
            Site.post = (path, body) => { if (path === '/rides') sent = body; return new Promise(() => {}); };
            raceT = 0;
            ride(2001, 200, 8);  // over the line
            const line = { over: !!me.cooling, time: me.finishT, gain: me.stats.gain };
            ride(2800, 100, 10); // 800 m of its cool-down at half the power, uphill still
            saveRace(); renderRecords();
            return { line, sent, cool: world.result.ride.cool, totals: Records.data.totals,
                told: $('#recHist li').textContent, word: t('role.cooldown'), km: fmt1(.8) + ' ' + t('u.km'),
                file: [...rideFit({ ...rideFile, end: Date.parse(sent.finished_at) })] };
        }"""
    )
    line, sent = got["line"], got["sent"]
    # the race's result, as at its line
    assert line["over"] and sent["distance_m"] == 2000 and sent["avg_power_w"] == 200, sent
    assert sent["duration_s"] == pytest.approx(line["time"], abs=0.1)
    assert sent["elevation_gain_m"] == pytest.approx(line["gain"], abs=1)
    # its cool-down, as the site reads it off the ride's track and as the page does
    cool = cooldown.ridden("race", sent["distance_m"], sent["track"])
    assert cool["cooldown_m"] == pytest.approx(800, abs=15) and cool["cooldown_s"] == pytest.approx(80, abs=3), cool
    assert cool["cooldown_climb_m"] > 20, cool
    for key, field in (("time", "cooldown_s"), ("m", "cooldown_m"), ("gain", "cooldown_climb_m")):
        assert got["cool"][key] == pytest.approx(cool[field], abs=0.1), (field, got["cool"], cool)
    expect(page.locator("#resStats .stat", has_text=got["word"])).to_contain_text(got["km"])
    named = f"{got['word']} {got['km']}"
    assert named in got["told"], got["told"]
    # so does its line while the site has not got it: waiting to be sent, and refused, with the fields kept of one
    lines = page.evaluate(
        """ride => { Unsent.refuse(5, ride, 'why');
            return [ride, Unsent.refused(5)[0]].map(historyEntry).map(rideLine); }""",
        sent,
    )
    assert all(named in line for line in lines), lines
    totals = got["totals"]
    assert totals["dist"] == pytest.approx(2.8, abs=0.02), totals
    assert totals["time"] == pytest.approx(sent["duration_s"] + cool["cooldown_s"], abs=0.2), totals
    assert totals["gain"] == pytest.approx(sent["elevation_gain_m"] + cool["cooldown_climb_m"], abs=1), totals
    # the page's file and the site's, message for message
    kept = ("duration_s", "distance_m", "elevation_gain_m", "avg_power_w", "max_speed_kmh")
    finished = datetime.datetime.fromisoformat(sent["finished_at"])
    ride = VirtualRide(pk=1, finished_at=finished, **{field: sent[field] for field in kept}, **cool)
    site = _messages(fit.activity(ride, sent["track"], []))
    assert _messages(bytes(got["file"])) == site
    session = dict(site)[fit.SESSION]
    assert 160 < session[20][0] < 185, session  # 250 s at 200 W and 80 s at 100


@pytest.mark.django_db(transaction=True)
def test_a_guest_saves_their_ride_to_a_file_from_its_results_and_a_demo_ride_has_none(page: Page, live_server):
    """(the maintainer, 2026-12-14) "Save to a file" beside the services' words, for anyone, a guest too. The page
    builds the file itself, a FIT activity as the site's own."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('sokol'); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world", polling=100)
    page.evaluate(
        "(rideTo) => { const go = eval(rideTo); phase = 'race'; cdT = -1; raceT = 0; go(100, 10); finishFree(); }",
        _RIDE_TO,
    )
    saved_at = datetime.datetime.now(datetime.UTC)
    expect(page.locator("#resM")).to_be_visible()
    assert page.evaluate("!Records.synced")  # a guest: nothing of the ride goes to the site
    button = page.locator("#btnRideFile")
    expect(button).to_be_visible()
    with page.expect_download() as got:
        button.click()
    assert re.fullmatch(r"virtual-ride-sokol-\d{8}-\d{4}\.fit", got.value.suggested_filename)
    messages = _messages(Path(got.value.path()).read_bytes())
    lap = next(fields for number, fields in messages if number == fit.LAP)
    points = [fields for number, fields in messages if number == fit.RECORD]
    assert len(points) >= 9, len(points)  # a point a second of its ten seconds
    assert lap[7][0] / 1000 == pytest.approx(10, abs=1.5)
    assert points[-1][5][0] / 100 == pytest.approx(100, abs=12)
    first = points[0]
    assert 43 < first[0][0] * 180 / 2**31 < 44  # the racetrack's own place
    assert first[4] == [90]
    assert first[6][0] / 1000 == pytest.approx(10, abs=0.5)
    # its times run on from its start, which the lap names: the ten seconds before the moment it was saved
    assert first[253][0] >= lap[2][0]
    assert abs(fit._stamp(saved_at) - lap[2][0] - 10) < 5, (saved_at, lap)
    # a ride ended before its track has two points is offered none: no file of it could be made
    page.evaluate("() => { phase = 'menu'; startMenu(); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world && me.stats.dist === 0", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; raceT = 0; finishFree(); }")
    expect(page.locator("#resM")).to_be_visible()
    expect(button).to_be_hidden()
    # a ride in demo mode has no file, as the site gives none of it
    page.evaluate("() => { phase = 'menu'; startMenu(); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown' && !!world && me.stats.dist === 0", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -1; raceT = 0;
                   const demo = { P: 200, cad: 90, mode: 'demo', hr: 0, direct: true, wheelKmh: 36 };
                   for (let i = 0; i < 600; i++) stepRide(1 / 60, demo, raceT);
                   finishFree(); }"""
    )
    expect(page.locator("#resM")).to_be_visible()
    expect(button).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ride_begun_past_the_line_is_timed_from_the_route_s_own_line_not_from_its_start(page: Page, live_server):
    """(the maintainer, 2026-12-14) three laps begun at a sight 12 m past the line had no time on the route."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        "() => { pickRoute('sokol'); settings.mode = 'free'; settings.bots = 0;"
        " settings.start = { from: START_FROM.KM }; settings.startKm = { sokol: 0.5 }; startRace(); }"
    )
    page.wait_for_function("phase === 'countdown' && !!world && world.S0 > world.S00", polling=100)
    ridden = page.evaluate(
        """(rideTo) => {
            const go = eval(rideTo), L = world.T.L, len = world.onceLenM, from = world.onceFromM;
            phase = 'race'; cdT = -1; raceT = 0; me.stats.routeFrom = 0;
            go(from - 1, 4); const before = me.stats.routeT;    // slowly to the line: no lap yet
            go(from + len - 5, 10); const during = me.stats.routeT;
            go(from + len + 1, 10); const after = me.stats.routeT;
            return { from, len, L, before, during, after, start: world.S0 - world.S00 };
        }""",
        _RIDE_TO,
    )
    assert ridden["start"] == pytest.approx(500) and ridden["from"] == pytest.approx(ridden["L"] - 500), ridden
    assert ridden["before"] is None and ridden["during"] is None, ridden
    # the lap alone, at 10 m/s: not the slow way to the line with it
    assert ridden["after"] == pytest.approx(ridden["len"] / 10, abs=1.5), ridden


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_ends_with_no_place_and_is_kept_as_one(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    page.evaluate(
        """() => { bots.push({ name: 'B', s: world.S0 + 10, v: 5, finishT: null, color: 0xff0000, human: true,
                               remote: true, uid: 2, group: '' });
                   me.s = world.S0 + 500; me.stats.dist = 500; }"""
    )
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    shown = page.evaluate(
        """() => ({ sub: $('#resSub').textContent, title: $('#resTitle').textContent, route: world.route.name,
                    places: [...document.querySelectorAll('#resList li > span:first-child')].map(s => s.textContent),
                    kept: (({ place, of, held, whole }) => ({ place, of, held, whole }))(Records.data.history[0]),
                    finish: tr('res.finish') })"""
    )
    # nor a place among those still riding, settled as they finish
    assert (shown["sub"], shown["title"]) == (shown["route"] + ".", shown["finish"]), shown
    assert shown["places"] == ["", ""], shown
    assert shown["kept"] == {"place": 1, "of": 1, "held": "ride", "whole": False}, shown


@pytest.mark.django_db(transaction=True)
def test_the_history_says_where_a_ride_from_further_on_started(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    shown = page.evaluate(
        """ride => {
            const SUMMARY = { rides: 1, distance_km: 8, elevation_m: 0, time_s: 900, routes: [], peaks: {} };
            Records.data = Object.assign(recordsFromServer(SUMMARY, [ride], null), { owner: null });
            renderRecords();
            return [$('#recHist li > span:nth-child(2)').textContent,
                    routeName('center') + ', ' + t('sum.startKm', { km: kmWords(2000) })];
        }""",
        {**_row(1), "start_m": 2000},
    )
    assert shown[0] == shown[1], shown
