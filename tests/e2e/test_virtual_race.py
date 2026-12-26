"""A virtual race with protocols on the trainer's page (specs/495-virtual-race): who drafts whom by its rules, the
route's control points and the crossings the page reports, the bib on the kit, what block 3 gathers in each mode,
and the phone told a heavy route may run slowly."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _STILL, _ride_alone, _trainer_in_its_menu


def test_a_time_trial_has_no_wake_and_categories_draft_each_other_only_when_the_maker_allows(page: Page):
    errors = _ride_alone(page)
    shares = page.evaluate(
        f"""() => {{
            globalThis.mpStepRemote = () => {{}};
            const ahead = newRider('ahead', 0, 75, me.s + 1.71 + .7, me.lane); ahead.remote = true; ahead.CdA = me.CdA;
            bots = [ahead]; me.group = 'Women';
            const share = (race, group) => {{
                globalThis.groupRide = race && {{ gid: 9, race }}; ahead.group = group;
                stepRide(1 / 60, {_STILL}, 0); return me.draft;
            }};
            return [
                share(null, 'Elite'),                                         // a group ride without an event
                share({{ mode: 'itt', draftBetween: true }}, 'Women'),         // a time trial: nobody's wake
                share({{ mode: 'group', draftBetween: false }}, 'Elite'),      // another category, not allowed
                share({{ mode: 'group', draftBetween: false }}, 'Women'),      // one's own category
                share({{ mode: 'group', draftBetween: true }}, 'Elite'),       // another category, allowed
            ];
        }}"""
    )
    assert shares == pytest.approx([0.45, 0, 0, 0.45, 0.45], abs=1e-3)
    assert errors == [], errors


def _routes(page: Page, live_server) -> None:
    """The trainer's page with its maps: the courses are built without drawing them."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")


@pytest.mark.django_db(transaction=True)
def test_a_route_s_control_points_are_its_turns_back(page: Page, live_server):
    _routes(page, live_server)
    points = page.evaluate(
        """() => Object.fromEntries(['granfondo', 'kyrbaltabay-tuganbay', 'sokol', 'center'].map(id => {
            const T = buildCourse(ROUTES.find(r => r.id === id)).T;
            return [id, turnPoints(T).map(Math.round)];
        }))"""
    )
    # Granfondo 2026 turns back twice, the second the smooth turn by Vostochka on Al-Farabi; an out-and-back turns
    # at its far end; a racetrack's hairpin and a city loop's corners are no turns back
    assert len(points["granfondo"]) == 2 and points["granfondo"] == pytest.approx([1446, 8920], abs=60), points
    assert len(points["kyrbaltabay-tuganbay"]) == 1, points
    assert points["sokol"] == [] and points["center"] == [], points


_CROSSINGS = """([id, laps]) => {
    MP.offset = 0; MP.crossings = [];
    world = buildCourse(ROUTES.find(r => r.id === id));
    groupRide = { gid: 9, race: { mode: 'group', draftBetween: true, me: { bib: '51', group: 'Women', laps } } };
    world.FIN = world.S0 + laps * world.T.L - world.finBack; // as race.js sets a race's
    const before = Date.now();
    for (let s = world.S0; s < world.FIN + 50; s += 7) raceCrossings(s, s + 7, .5);
    const after = Date.now(), turns = turnPoints(world.T);
    return { turns: turns.length, after, before,
             got: MP.crossings.map(c => [c.gid, c.point, c.last, c.at_ms]) };
}"""


@pytest.mark.django_db(transaction=True)
def test_a_race_reports_each_lap_and_turn_once_and_its_last_lap_as_the_finish(page: Page, live_server):
    _routes(page, live_server)
    loop = page.evaluate(_CROSSINGS, ["granfondo", 2])
    # two laps of a loop with two turns: each turn and the line once a lap, the second lap's line the finish
    assert [(g, p, last) for g, p, last, _ in loop["got"]] == [
        (9, 1, False),
        (9, 2, False),
        (9, 0, False),
        (9, 1, False),
        (9, 2, False),
        (9, 0, True),
    ], loop
    # at the moment each happened, on the site's clock
    assert all(loop["before"] - 1000 <= at <= loop["after"] for *_, at in loop["got"]), loop
    out_and_back = page.evaluate(_CROSSINGS, ["kyrbaltabay-tuganbay", 2])
    # a road out and back turned round at both ends is a loop: its far turn and its line each lap
    assert [(p, last) for _, p, last, _ in out_and_back["got"]] == [(1, False), (0, False), (1, False), (0, True)], (
        out_and_back
    )


@pytest.mark.django_db(transaction=True)
def test_a_line_crossed_inside_a_long_frame_is_timed_when_it_was_crossed(page: Page, live_server):
    """A line crossed early in a long frame or tick went to the protocol at the frame's end, up to 5 s late, while the
    page's own finish time was right (review, 2026-12-05): each 50 ms step knows the frame's time after it, and a
    crossing is timed back by it too."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    got = page.evaluate(
        """() => { phase = 'race'; MP.offset = 0; MP.crossings = [];
            const lefts = [], crossings = raceCrossings;
            raceCrossings = (from, to, dt, left) => lefts.push(Math.round(left * 100) / 100);
            advanceRide(.2, { P: 200, cad: 85, mode: 'power', rr: [] }, 0);
            raceCrossings = crossings;
            groupRide = { gid: 9, race: { mode: 'group', draftBetween: true, me: { bib: '51', group: 'W', laps: 1 } } };
            const before = Date.now(); raceCrossings(world.FIN - 1, world.FIN + 1, .05, 2.4);
            return [lefts, MP.crossings.length, before - MP.crossings[0].at_ms]; }"""
    )
    assert got[0] == [0.15, 0.1, 0.05, 0], got
    assert got[1] == 1 and got[2] == pytest.approx(2425, abs=30), got


@pytest.mark.django_db(transaction=True)
def test_past_its_finish_a_race_reports_nothing_more_while_its_rider_cools_down(page: Page, live_server):
    """(the maintainer, 2026-12-05) "Finished -- that's it, no more timing": riding on past the line to cool down, the
    rider passes the race's turns, its checkpoint and its line again, and none of them goes to its protocol."""
    _routes(page, live_server)
    runs = page.evaluate(
        """() => { MP.offset = 0;
            world = buildCourse(ROUTES.find(r => r.id === 'granfondo'));
            const me = { bib: '51', group: 'Women', laps: 1 };
            groupRide = { gid: 9, race: { mode: 'group', draftBetween: true, me } }; world.controls = [3000];
            world.FIN = world.S0 + world.T.L - world.finBack;
            const run = to => { MP.crossings = []; for (let s = world.S0; s < to; s += 7) raceCrossings(s, s + 7, .5);
                return MP.crossings.map(c => [c.point, c.last]); };
            return [run(world.FIN + 50), run(world.FIN + 2 * world.T.L)]; }"""
    )
    # its two turns, its checkpoint (numbered after them) and its line, the finish -- and two laps more add nothing
    assert sorted(runs[0]) == [[0, True], [1, False], [2, False], [3, False]], runs
    assert runs[0][-1] == [0, True] and runs[1] == runs[0], runs


_A_RACE = """offset => {
    MP.offset = 0;
    const host = { user_id: 2, name: 'Organizer' };
    MP.groups = [{ id: 9, route: 'center', route_name: 'Center', host, is_host: false, is_member: true,
        members: [{ user_id: 1, name: 'Anna', bib: '51' }], cancelled: false, wind_ms: 0, wind_from_deg: 0,
        start_at: new Date(Date.now() + 2000).toISOString(),
        event: { id: 3, title: { ru: 'Zimnii kubok', kk: 'Qysqy kubok', en: 'Winter Cup' }, url: '/ru/calendar/3/' },
        mode: 'group', group_gap_s: 0,
        itt_interval_s: 30, draft_between_groups: false, loop: true,
        me: { bib: '51', group: 'Women', laps: 3, start_offset_s: offset } }];
}"""


@pytest.mark.django_db(transaction=True)
def test_a_race_rider_wears_their_bib_and_rides_their_category_s_laps(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 0)
    page.evaluate("mpMaybeStart()")
    page.wait_for_function("phase === 'countdown'", polling=100)
    ridden = page.evaluate(
        """() => ({ laps: (world.FIN - world.S0) / world.T.L, bib: me.bib, group: me.group,
                    plate: !!playerAvatar.g.getObjectByName('bib') })"""
    )
    assert ridden == {"laps": pytest.approx(3), "bib": "51", "group": "Women", "plate": True}, ridden
    # its categories ride apart, as the race's maker chose: a rider of another one is not on the road at all, and
    # one of the rider's own beside them wears their bib, keeps their size and gives a wake
    other = page.evaluate(
        """() => {
            const boris = group => [{ user_id: 5, name: 'Boris', route: 'center', status: 'ride', mode: 'race',
                group_id: 9, distance_m: me.s + 2.41, speed_ms: 0, cadence_rpm: 0, power_w: 0, lane_m: me.lane,
                finished_s: null, age_s: 0, cda: .41, bib: '12', group }];
            MP.riders = boris('Elite'); mpSyncRemotes();
            me.finishT = 100; const apart = [bots.filter(x => x.remote).length, raceList().length];
            MP.riders = boris('Women'); mpSyncRemotes();
            const b = bots.find(x => x.remote), plate = riderModels.get(b).g.getObjectByName('bib');
            return { bib: b.bib, cda: b.CdA, plate: !!plate, within: wakeOf(me, b), apart,
                     together: raceList().length };
        }"""
    )
    assert other["apart"] == [0, 1], other
    assert other["bib"] == "12" and other["cda"] == pytest.approx(0.41) and other["plate"], other
    assert other["within"] > 0.45 and other["together"] == 2, other


@pytest.mark.django_db(transaction=True)
def test_a_race_on_a_route_long_in_building_is_entered_sooner(page: Page, live_server):
    """Olympus is fetched and built once its rider is taken onto the line: seven seconds before the start left a slower
    computer there after it (review). Built anew after another route too, its surroundings come or not; not where the
    rider has just left it, its world still standing."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 0)
    entered = page.evaluate("""() => {
        const g = MP.groups[0], olympus = ROUTES.find(r => r.id === 'olympus'), out = {};
        let took; mpEnter = () => { took = true; };
        for (const [what, route, come, stands] of [
            ['another', 'center', true, null], ['olympus', 'olympus', false, null],
            ['olympus again', 'olympus', true, 'center'], ['olympus standing', 'olympus', true, 'olympus'],
        ]) {
            olympus.apart = !come; world = stands && { route: { id: stands } };
            out[what] = [31, 29, 8, 6].filter(s => {
                took = false; g.route = route; g.start_at = new Date(Date.now() + s * 1000).toISOString();
                mpMaybeStart(); return took;
            });
        }
        world = null; return out;
    }""")
    assert entered == {"another": [6], "olympus": [29, 8, 6], "olympus again": [29, 8, 6], "olympus standing": [6]}


@pytest.mark.django_db(transaction=True)
def test_a_time_trial_rider_starts_at_their_own_time(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 60)
    page.evaluate("mpMaybeStart()")
    page.wait_for_timeout(300)
    # a minute after the race's start: still waiting in the menu
    assert page.evaluate("phase") == "menu"
    page.evaluate("MP.groups[0].start_at = new Date(Date.now() - 58000).toISOString(); mpMaybeStart()")
    page.wait_for_function("phase === 'countdown'", polling=100)
    # the countdown runs to the rider's own start, the race's and a minute
    assert page.evaluate("groupRide.startAt - Date.parse(MP.groups[0].start_at)") == 60000


@pytest.mark.django_db(transaction=True)
def test_crossings_left_over_go_from_the_menu_with_their_race_and_are_sent_once(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    sent = page.evaluate(
        """async () => {
            const bodies = [];
            Site.post = async (path, body) => {
                bodies.push(body);
                return { server_now: new Date().toISOString(), online: [], groups: [], riders: [] };
            };
            MP.status = 'on'; MP.crossings = [{ gid: 9, point: 0, at_ms: Date.now() - 500, last: true }];
            await mpPoll(); await mpPoll();
            clearTimeout(MP.timer); MP.status = 'off';
            return { bodies, left: MP.crossings.length };
        }"""
    )
    first, second = sent["bodies"]
    # the finish the rider rode before going back to the menu, with its race, and nothing of the page's own queue
    assert first["status"] == "lobby" and first["group_id"] == 9, first
    assert [set(c) for c in first["crossings"]] == [{"point", "at_ms", "last"}], first
    assert "crossings" not in second and sent["left"] == 0, sent


@pytest.mark.django_db(transaction=True)
def test_block_three_gathers_what_the_mode_rides_together(page: Page, live_server):
    """A race with its settings at hand in race mode, a ride together in a free ride, nothing in a workout."""
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    expect(page.locator("#mpCreate")).to_have_text(page.evaluate("t('mp.create')"))
    expect(page.locator("#mpRaceOpts")).to_be_visible()  # no event to choose before them any more
    expect(page.locator("#mpRaceGapL")).to_be_visible()
    expect(page.locator("#mpRaceIntervalL")).to_be_hidden()
    page.select_option("#mpRaceMode", "itt")
    # a time trial: an interval between riders, and no drafting to choose
    expect(page.locator("#mpRaceIntervalL")).to_be_visible()
    expect(page.locator("#mpRaceGapL")).to_be_hidden()
    expect(page.locator("#mpRaceDraftL")).to_be_hidden()
    page.fill("#mpRaceInterval", "45")
    asked = page.evaluate("routeSel = 'center'; mpRace({ start_in_s: 120 })")
    assert {k: asked.get(k) for k in ("kind", "mode", "itt_interval_s", "start_in_s", "competition_id")} == {
        "kind": "race",
        "mode": "itt",
        "itt_interval_s": 45,
        "start_in_s": 120,
        "competition_id": None,
    }, asked
    assert "loop" not in asked, asked  # every route is a loop (the maintainer, 2026-12-05)
    # whole seconds, as the site takes them: 45.5 typed is 46
    page.fill("#mpRaceInterval", "45.5")
    assert page.evaluate("mpRace({ start_in_s: 120 }).itt_interval_s") == 46
    # a finger's 44 px where a finger taps, the setup's 37 under a mouse: every field's (the maintainer, 2026-12-23)
    tall = 44 if page.evaluate("matchMedia('(pointer: coarse)').matches") else 37
    for control in ("#mpRaceMode", "#mpRaceInterval"):
        box = page.locator(control).bounding_box()
        assert box and box["height"] >= tall - 0.5, (control, box)
    # a race's event, with its registration on the site, is an organizer's to add: the calendar box
    role = page.locator("#mpRoleHint")  # who may, and where to ask for the role (the maintainer, 2026-12-26)
    expect(role).to_be_hidden()  # no date asked for yet
    page.select_option("#mpDelay", "at")
    expect(page.locator("#mpEventL")).to_be_hidden()
    expect(role).to_be_hidden()  # a guest signs in first
    page.evaluate("Records.me = Object.assign({}, Records.me, { authenticated: true }); renderRaceOpts()")
    expect(role).to_be_visible()
    expect(role.locator("a")).to_have_attribute("href", re.compile(r"/accounts/profile/#role$|^#role$"))
    # the role is given on the site meanwhile: read with the member as the app's window comes back to the front (review)
    page.evaluate(
        """async () => { const get = Site.get; Site.get = async () => ({ ...Records.me, organizes: true });
             Records.synced = true; await Records.refreshMe(); Records.synced = false; Site.get = get; }"""
    )
    expect(page.locator("#mpEventL")).to_be_visible()
    expect(role).to_be_hidden()
    # a free ride gathers a ride together: no race's settings, and anyone adds its event
    page.evaluate("Records.me = Object.assign({}, Records.me, { organizes: false })")
    page.click("#modeSeg [data-mode='free']")
    expect(page.locator("#mpCreate")).to_have_text(page.evaluate("t('mp.createRide')"))
    expect(page.locator("#mpRaceOpts")).to_be_hidden()
    expect(page.locator("#mpEventL")).to_be_visible()
    expect(role).to_be_hidden()
    asked = page.evaluate("mpRace({ start_in_s: 120 })")
    assert asked["kind"] == "ride" and "mode" not in asked, asked
    # a workout gathers a workout together, each rider on their own workout (specs/723-group-workouts): no race's
    # settings, and anyone adds its event
    page.click("#modeSeg [data-mode='plan']")
    expect(page.locator("#mpCreate")).to_have_text(page.evaluate("t('mp.createPlan')"))
    expect(page.locator("#mpHint")).to_have_text(page.evaluate("t('mp.hintPlan')"))
    expect(page.locator("#mpRaceOpts")).to_be_hidden()
    expect(page.locator("#mpEventL")).to_be_visible()
    asked = page.evaluate("mpRace({ start_in_s: 120 })")
    assert asked["kind"] == "plan" and "mode" not in asked, asked
    # and no finish, one kept from a free ride or a race left behind (review, cycle 1)
    kept = page.evaluate(
        "() => { settings.finish = { at: FINISH_AT.KM }; settings.finishKm = { [routeSel]: 3 }; "
        "return mpRace({ start_in_s: 120 }); }"
    )
    assert kept["finish_m"] is None and kept["controls"] == [], kept
    page.evaluate("mpNote('note')")
    for seen in ("#mpStatus", "#mpNote"):
        expect(page.locator(seen)).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_link_to_a_ride_switches_a_workout_to_its_mode_once_and_leaves_a_mode_chosen_after_it(
    page: Page, live_server
):
    """A ride's link switches a workout to a free ride the first time it is listed; a member who then picked a workout
    again was flipped back by the next poll."""
    page.add_init_script("localStorage.setItem('virtual-ride:settings', JSON.stringify({ mode: 'plan' }))")
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en&group=7")
    page.wait_for_function("typeof mpFollowLink === 'function' && typeof LINKED !== 'undefined'")
    modes = page.evaluate(
        """() => {
            MP.groups = [{ id: 7, kind: 'ride', route: 'center', host: { user_id: 2, name: 'Anna' }, members: [] }];
            mpFollowLink(); const first = settings.mode;   // listed while the member's page is set to a workout
            settings.mode = 'plan'; mpFollowLink();         // then a workout, picked after it, stays
            return [first, settings.mode, MP.linkFollowed];
        }"""
    )
    assert modes == ["free", "plan", True], modes


@pytest.mark.django_db(transaction=True)
def test_a_link_to_a_workout_together_turns_any_other_mode_to_a_workout_once(page: Page, live_server):
    page.add_init_script("localStorage.setItem('virtual-ride:settings', JSON.stringify({ mode: 'free' }))")
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en&group=7")
    page.wait_for_function("typeof mpFollowLink === 'function' && typeof LINKED !== 'undefined'")
    modes = page.evaluate(
        """() => {
            MP.groups = [{ id: 7, kind: 'plan', route: 'center', host: { user_id: 2, name: 'Anna' }, members: [] }];
            mpFollowLink(); const first = settings.mode;   // listed while the member's page is set to a free ride
            settings.mode = 'free'; mpFollowLink();         // then a free ride, picked after it, stays
            return [first, settings.mode];
        }"""
    )
    assert modes == ["plan", "free"], modes


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_repeated_or_handed_over_is_gathered_in_workout(page: Page, live_server):
    # an event's workout together repeated, or the desktop app's form, set the page to a free ride: block 3 then
    # gathered a ride together (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    filled = page.evaluate(
        """() => {
            const ok = mpFillFrom({ route: 'center', kind: 'plan', start_m: 0, finish_m: null, controls: [] });
            renderMenu(); return [ok, settings.mode, mpKind()];
        }"""
    )
    assert filled == [True, "plan", "plan"], filled
    expect(page.locator("#mpCreate")).to_have_text(page.evaluate("t('mp.createPlan')"))


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_repeated_sets_its_workout_for_all_again(page: Page, live_server):
    # block 3's choice stayed as last set and nothing picked the workout again (review, cycle 2)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.select_option("#mpPlanFor", "own")
    filled = page.evaluate(
        """() => {
            const g = { route: 'center', kind: 'plan', start_m: 0, finish_m: null, controls: [] };
            mpFillFrom(Object.assign({}, g, { workout: { name: 'Tempo', steps: [], needs_ftp: false, ftp_w: 200,
                                                          in_watts: false, workout_id: null, ready_id: 5 } }));
            const all = [settings.mpPlanFor, $('#mpPlanFor').value, settings.planPick];
            mpFillFrom(g);
            return [all, [settings.mpPlanFor, $('#mpPlanFor').value]];
        }"""
    )
    assert filled == [["all", "all", {"src": "ready", "id": 5}], ["own", "own"]], filled


@pytest.mark.django_db(transaction=True)
def test_a_workout_not_ready_keeps_its_rider_off_the_line_however_they_come_to_it(page: Page, live_server):
    # the check was on Join alone: the ride's own entry 7 s before the start and the card's "to the start" rode the
    # own plan instead of the intervals.icu workout still being read (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    entered = page.evaluate(
        """() => {
            // a member's intervals.icu workout picked and still being read: no plan to ride yet (js/workouts.js)
            Records.me = Object.assign({}, Records.me, { authenticated: true, intervals_connected: true });
            settings.planPick = { src: 'icu', id: 'w1' }; Icu.plan = null;
            renderPlanEditor(); renderIcu();
            const g = { id: 5, route: 'center', kind: 'plan', start_at: new Date(Date.now() + 5e3).toISOString(),
                        host: { user_id: 2, name: 'Anna' }, members: [], is_member: true };
            mpEnter(g, true); mpEnter(g);
            return [phase, MP.started.has(5)];
        }"""
    )
    assert entered == ["menu", False], entered
    expect(page.locator("#plIcuInfo")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_an_app_newer_than_its_site_offers_no_workout_together_until_the_site_names_it(page: Page, live_server):
    # released at the merge, the app met a site of the night before, which refused the kind with a bare 422
    # (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        "() => { window.desktop = {}; Records.me = Object.assign({}, Records.me, { features: ['gather', 'open'] }); "
        "renderRaceOpts(); }"
    )
    expect(page.locator("#mpCreate")).to_be_hidden()
    expect(page.locator("#mpHint")).to_have_text(page.evaluate("t('mp.planLater')"))
    page.evaluate("() => { Records.me.features.push('workout_together'); renderRaceOpts(); }")
    expect(page.locator("#mpCreate")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_is_saved_as_its_rider_s_workout_with_its_group(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            window.sent = null;
            Site.post = async (path, body) => { if (path === '/rides') window.sent = body; return {}; };
            Records.synced = true; setDemo(demoPos(150));
            const at = Date.now() + 500;
            groupRide = { gid: 4, startAt: at, raceAt: at, startUtc: at, wind: null, race: null, kind: 'plan',
                          startM: 0, finishM: null, controls: [], order: {}, resumeM: null, resumeFinishedS: null };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; for (let i = 0; i < 8; i++) drawFrame(250); finishWorkout(); }")
    page.wait_for_function("window.sent !== null", polling=100)
    assert page.evaluate("[window.sent.kind, window.sent.group_id]") == ["plan", 4]


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_s_event_is_drafted_as_a_virtual_workout(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    fields = page.evaluate(
        """() => {
            let sent = null;
            HTMLFormElement.prototype.submit = function () {
                sent = [...new FormData(this)].map(([k, v]) => [k, String(v)]);
            };
            Records.me = Object.assign({}, Records.me, { event_draft_url: '/en/calendar/draft/' });
            const r = ROUTES.find(x => x.id === 'center');
            sendEventDraft(r, { id: 3, kind: 'plan', mode: 'group', route: 'center', wind_ms: 0, finish_m: null,
                                controls: [] }, new Date());
            const all = name => sent.filter(([k]) => k === name).map(([, v]) => v);
            return [all('event_type'), all('discipline'), all('title_en')[0].startsWith('Virtual workout:'),
                    all('registration')];
        }"""
    )
    assert fields == [["Virtual Ride", "Training / Leisure Outing"], ["Other (Road Cycling)"], True, []], fields


@pytest.mark.django_db(transaction=True)
def test_a_workout_for_all_s_event_says_everyone_rides_its_one_workout(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    said = page.evaluate(
        """() => {
            let sent = null;
            HTMLFormElement.prototype.submit = function () {
                sent = [...new FormData(this)].map(([k, v]) => [k, String(v)]);
            };
            Records.me = Object.assign({}, Records.me, { event_draft_url: '/en/calendar/draft/' });
            const r = ROUTES.find(x => x.id === 'center'), langs = ['en', 'ru', 'kk'];
            const described = more => {
                sendEventDraft(r, Object.assign({ id: 3, kind: 'plan', mode: 'group', route: 'center', wind_ms: 0,
                                                  finish_m: null, controls: [] }, more), new Date());
                return langs.map(l => sent.find(([k]) => k === 'description_' + l)[1]);
            };
            const head = (key, i) => t(key, null, langs[i]).slice(0, 150);
            const all = described({ workout: { name: 'Sweet spot', steps: [], needs_ftp: false, ftp_w: 200,
                                               in_watts: false } });
            const own = described({});
            return langs.map((l, i) => [all[i].startsWith(head('ev.planAllText', i)),
                                        !all[i].startsWith(head('ev.planText', i)),
                                        own[i].startsWith(head('ev.planText', i))]);
        }"""
    )
    assert said == [[True, True, True]] * 3, said


# the short months and weekdays, from Monday, of Kazakh in Unicode's own data (CLDR), as Safari writes them
_KK_MONTHS = (
    "\u049b\u0430\u04a3. \u0430\u049b\u043f. \u043d\u0430\u0443. \u0441\u04d9\u0443. "
    "\u043c\u0430\u043c. \u043c\u0430\u0443. \u0448\u0456\u043b. \u0442\u0430\u043c. "
    "\u049b\u044b\u0440. \u049b\u0430\u0437. \u049b\u0430\u0440. \u0436\u0435\u043b."
).split()
_KK_DAYS = ("\u0434\u0441 \u0441\u0441 \u0441\u0440 \u0431\u0441 \u0436\u043c \u0441\u0431 \u0436\u0441").split()


@pytest.mark.django_db(transaction=True)
def test_kazakh_dates_and_distances_read_alike_in_every_browser(page: Page, live_server):
    """(review) Each name in its place, the year bare as the site's calendar writes it, a segment's best day too; an
    event's words carry a comma whatever the page's own language."""
    _trainer_in_its_menu(page, live_server, "kk")
    months, days, best, words = page.evaluate(
        """() => {
            const on = (m, d, o) => dateWords(new Date(2026, m, d, 7, 5), o), r = ROUTES.find(x => x.id === 'center');
            const g = { id: 3, kind: 'race', mode: 'group', route: 'center', wind_ms: 0, finish_m: 4400, controls: [] };
            return [
                [...Array(12).keys()].map(m => on(m, 24, { day: 'numeric', month: 'short', year: 'numeric' })),
                [...Array(7).keys()].map(i => on(11, 21 + i, { weekday: 'short', day: 'numeric', month: 'short' })),
                on(11, 4, { day: '2-digit', month: '2-digit', year: '2-digit' }),
                ['kk', 'ru', 'en'].map(l => eventWords(l, r, g)).map(v => [v.km, v.finish]),
            ]; }"""
    )
    assert months == [f"2026 24 {name}" for name in _KK_MONTHS]
    assert days == [f"{21 + i} {_KK_MONTHS[11]}, {name}" for i, name in enumerate(_KK_DAYS)]  # 21 December, a Monday
    assert best == "04.12.26"
    for (km, finish), point in zip(words, (",", ",", "."), strict=True):
        assert re.fullmatch(rf"\d+{re.escape(point)}\d", km) and f"4{point}4" in finish, (km, finish)


# a workout of the member's own from Training, as the plan screen lists it (js/workouts.js Train.list)
_OWN_WORKOUT = """watts => {
    Records.me = Object.assign({}, Records.me, { authenticated: true });
    Train.list = [{ id: 31, name: 'Sweet spot', steps: [{ min: 10, w: 150, cues: [] }], needs_ftp: false,
                    in_watts: watts, ftp_w: 200, duration_s: 600, untimed: false }];
    settings.planPick = { src: 'site', id: 31 }; renderIcu();
}"""


@pytest.mark.django_db(transaction=True)
def test_block_three_sets_a_workout_for_all_and_warns_of_one_in_watts(page: Page, live_server):
    # the maintainer, 2026-12-23: the workout the organizer points to, one in watts warned of where it is gathered
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate("() => { MP.status = 'on'; }")
    page.select_option("#mpPlanFor", "all")
    hint = page.locator("#mpPlanForHint")
    expect(hint).to_have_text(page.evaluate("t('mp.planForNone')"))
    expect(hint).to_have_class(re.compile(r"\balert\b"))
    page.evaluate(_OWN_WORKOUT, True)
    expect(hint).to_have_text(page.evaluate("t('mp.planForWatts', { name: 'Sweet spot' })"))
    expect(hint).to_have_class(re.compile(r"\balert\b"))
    page.evaluate(_OWN_WORKOUT, False)
    expect(hint).to_have_text(page.evaluate("t('mp.planForShares', { name: 'Sweet spot' })"))
    expect(hint).not_to_have_class(re.compile(r"\balert\b"))
    assert page.evaluate("mpRace({ start_in_s: 120 }).workout_id") == 31
    page.select_option("#mpPlanFor", "own")
    assert page.evaluate("mpRace({ start_in_s: 120 }).workout_id") is None


@pytest.mark.django_db(transaction=True)
def test_a_creator_with_no_ftp_sets_a_workout_in_shares_of_ftp_for_all(page: Page, live_server):
    # block 2 greyed it and block 3 asked to pick it there (review, cycle 3): anyone who gathers may set one, each
    # rider riding it by their own FTP
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            MP.status = 'on'; Records.me = Object.assign({}, Records.me, { authenticated: true });
            Train.list = [{ id: 31, name: 'Sweet spot', steps: [], needs_ftp: true, in_watts: false, ftp_w: null,
                            duration_s: 600, untimed: false }];
            settings.planPick = null; renderIcu();
        }"""
    )
    row = page.locator("#plIcuList button", has_text="Sweet spot")
    expect(row).to_be_disabled()
    page.select_option("#mpPlanFor", "all")
    expect(row).to_be_enabled()
    row.click()
    expect(page.locator("#mpPlanForHint")).to_have_text(page.evaluate("t('mp.planForShares', { name: 'Sweet spot' })"))
    assert page.evaluate("mpRace({ start_in_s: 120 }).workout_id") == 31
    # ridden alone it waits for an FTP, and says so
    page.select_option("#mpPlanFor", "own")
    expect(row).to_be_disabled()
    expect(page.locator("#plIcuInfo")).to_have_text(page.evaluate("t('plan.needsFtp')"))


@pytest.mark.django_db(transaction=True)
def test_block_three_takes_its_choice_from_the_account_s_settings(page: Page, live_server):
    # set once as the scripts ran, the choice of another device or of the app stayed this browser's (review, cycle 4)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.select_option("#mpPlanFor", "own")
    page.evaluate("() => replaceSettings(Object.assign({}, settings, { mpPlanFor: 'all' }), {})")
    expect(page.locator("#mpPlanFor")).to_have_value("all")


@pytest.mark.django_db(transaction=True)
def test_a_workout_for_all_in_shares_asks_a_rider_without_ftp_for_theirs_and_then_starts(page: Page, live_server):
    # the maintainer, 2026-12-23: the FTP asked for in a window, kept on the site; without it the workout waits
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            window.posted = null; const soon = new Date(Date.now() + 5e3).toISOString();
            const asked = { id: 6, route: 'center', kind: 'plan', start_at: soon, host: { user_id: 2, name: 'Anna' },
                            members: [], is_member: true, workout: { name: 'Sweet spot', steps: [], needs_ftp: true,
                            ftp_w: null, in_watts: false } };
            const ridden = Object.assign({}, asked, { workout: { name: 'Sweet spot', needs_ftp: false, ftp_w: 220,
                            in_watts: false, steps: [{ min: 10, w: 132, cues: [] }] } });
            MP.groups = [asked];
            Site.post = async (path, body) => { if (path === '/training/ftp') window.posted = body; return {}; };
            Site.get = async path => (path.startsWith('/groups/6') ? ridden : {});
            mpEnter(asked);
        }"""
    )
    expect(page.locator("#ftpM")).to_be_visible()
    expect(page.locator("#ftpWhat")).to_have_text(page.evaluate("t('ftp.what', { name: 'Sweet spot' })"))
    page.fill("#ftpW", "5")
    page.click("#btnFtpSave")
    expect(page.locator("#ftpErr")).to_have_text(page.evaluate("t('ftp.range', { lo: 30, hi: 1000 })"))
    assert page.evaluate("window.posted") is None
    page.fill("#ftpW", "220")
    page.click("#btnFtpSave")
    expect(page.locator("#ftpM")).to_be_hidden()
    assert page.evaluate("window.posted") == {"ftp_w": 220}
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("[groupRide.workout.ftp_w, Work.steps.length, Work.steps[0].w, Work.name]") == [
        220,
        1,
        132,
        "Sweet spot",
    ]
    # its results say whose it is (the maintainer, 2026-12-24)
    page.evaluate("() => { phase = 'race'; cdT = -1; drawFrame(200); finishWorkout(); }")
    expect(page.locator("#resSub")).to_contain_text("Sweet spot")
    expect(page.locator("#resSub")).to_contain_text(page.evaluate("'(' + t('res.fromGroup') + ')'"))


@pytest.mark.django_db(transaction=True)
def test_start_asks_for_the_ftp_of_a_workout_for_all_whatever_the_rider_s_own_workout(page: Page, live_server):
    # FR-009 "by any way": Start too, the rider's own workout in block 2 not ready (an intervals.icu one, not read)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            settings.planPick = { src: 'icu', id: 'w1' };
            const soon = new Date(Date.now() + 600e3).toISOString();
            MP.status = 'on';
            MP.groups = [{ id: 6, route: 'center', kind: 'plan', start_at: soon, host: { user_id: 2, name: 'Anna' },
                           members: [], is_member: true, workout: { name: 'Sweet spot', steps: [], needs_ftp: true,
                           ftp_w: null, in_watts: false } }];
        }"""
    )
    assert page.evaluate("planWaits()") is True
    page.click("#btnStart")
    expect(page.locator("#ftpM")).to_be_visible()
    # closed, the focus goes back to what opened it, as the calibration window's does (review, cycle 2)
    page.keyboard.press("Escape")
    expect(page.locator("#ftpM")).to_be_hidden()
    assert page.evaluate("document.activeElement.id") == "btnStart"


@pytest.mark.django_db(transaction=True)
def test_the_ftp_window_saves_once_however_often_it_is_pressed(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            window.typed = 0; const soon = new Date(Date.now() + 5e3).toISOString();
            const asked = { id: 6, route: 'center', kind: 'plan', start_at: soon, host: { user_id: 2, name: 'Anna' },
                            members: [], is_member: true, workout: { name: 'Sweet spot', steps: [], needs_ftp: true,
                            ftp_w: null, in_watts: false } };
            const ridden = Object.assign({}, asked, { workout: { name: 'Sweet spot', needs_ftp: false, ftp_w: 220,
                            in_watts: false, steps: [{ min: 10, w: 132, cues: [] }] } });
            MP.groups = [asked];
            Site.post = async path => {
                if (path === '/training/ftp') { window.typed += 1; await new Promise(done => setTimeout(done, 400)); }
                return {};
            };
            Site.get = async path => (path.startsWith('/groups/6') ? ridden : {});
            mpEnter(asked);
        }"""
    )
    page.fill("#ftpW", "220")
    page.dblclick("#btnFtpSave")
    page.press("#ftpW", "Enter")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("window.typed") == 1


# a workout for all whose start is seconds away, the ride's own entry ticking (mpMaybeStart), and its group read again
# slowly once the FTP is typed -- with the group a presence answer brings meanwhile, if ``fresh``
_SLOW_REREAD = """fresh => {
    window.starts = 0; const start = startRace;
    startRace = function () { window.starts += 1; return start.apply(this, arguments); };
    const soon = new Date(Date.now() + 5e3).toISOString();
    const asked = { id: 6, route: 'center', kind: 'plan', start_at: soon, host: { user_id: 2, name: 'Anna' },
                    members: [], is_member: true, workout: { name: 'Sweet spot', steps: [], needs_ftp: true,
                    ftp_w: null, in_watts: false } };
    const ridden = Object.assign({}, asked, { workout: { name: 'Sweet spot', needs_ftp: false, ftp_w: 220,
                    in_watts: false, steps: [{ min: 10, w: 132, cues: [] }] } });
    MP.status = 'on'; MP.groups = [asked];
    Site.post = async () => ({});
    Site.get = async path => {
        if (!path.startsWith('/groups/6')) return {};
        if (fresh) MP.groups = [ridden];
        await new Promise(done => setTimeout(done, 2500));
        return ridden;
    };
    mpEnter(asked, true);
}"""


@pytest.mark.django_db(transaction=True)
def test_the_ftp_window_stays_till_its_group_is_read_again_and_goes_as_the_ride_starts(page: Page, live_server):
    # closed before the slow read, the ride's own entry opened it again and the ride started under it (review, cycle 3)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(_SLOW_REREAD, False)
    expect(page.locator("#ftpM")).to_be_visible()
    page.fill("#ftpW", "220")
    page.click("#btnFtpSave")
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#ftpM")).to_be_hidden()
    assert page.evaluate("window.starts") == 1


@pytest.mark.django_db(transaction=True)
def test_a_ride_entered_while_its_group_is_read_again_is_not_entered_twice(page: Page, live_server):
    # a presence answer brought the group in the rider's watts during the read: the ride's own entry took them onto
    # the line, and the read's answer took them again -- a second start that drops the ride so far (review, cycle 3)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(_SLOW_REREAD, True)
    page.fill("#ftpW", "220")
    page.click("#btnFtpSave")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.wait_for_timeout(3500)  # the slow read answered
    expect(page.locator("#ftpM")).to_be_hidden()
    assert page.evaluate("window.starts") == 1


@pytest.mark.django_db(transaction=True)
def test_the_ftp_window_closed_while_its_save_is_out_starts_nothing(page: Page, live_server):
    # FR-009: closed, the workout does not start -- the read's answer took the rider onto the line all the same
    # (review, cycle 4)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            window.starts = 0; const start = startRace;
            startRace = function () { window.starts += 1; return start.apply(this, arguments); };
            const later = new Date(Date.now() + 1800e3).toISOString();
            const asked = { id: 6, route: 'center', kind: 'plan', start_at: later, host: { user_id: 2, name: 'Anna' },
                            members: [], is_member: true, workout: { name: 'Sweet spot', steps: [], needs_ftp: true,
                            ftp_w: null, in_watts: false } };
            const ridden = Object.assign({}, asked, { workout: { name: 'Sweet spot', needs_ftp: false, ftp_w: 220,
                            in_watts: false, steps: [{ min: 10, w: 132, cues: [] }] } });
            MP.groups = [asked];
            Site.post = async () => ({});
            Site.get = async path => {
                if (!path.startsWith('/groups/6')) return {};
                await new Promise(done => setTimeout(done, 1500));
                return ridden;
            };
            mpEnter(asked);
        }"""
    )
    page.fill("#ftpW", "220")
    page.click("#btnFtpSave")
    page.click("#btnFtpClose")
    expect(page.locator("#ftpM")).to_be_hidden()
    page.wait_for_timeout(2500)  # the read answered
    assert page.evaluate("[phase, window.starts]") == ["menu", 0]


@pytest.mark.django_db(transaction=True)
def test_an_ftp_kept_meanwhile_lets_the_window_go_and_the_workout_start_by_it(page: Page, live_server):
    # the site keeps a typed FTP only for a rider with none (409): one kept since the window opened is ridden by
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.evaluate(
        """() => {
            const soon = new Date(Date.now() + 5e3).toISOString();
            const asked = { id: 6, route: 'center', kind: 'plan', start_at: soon, host: { user_id: 2, name: 'Anna' },
                            members: [], is_member: true, workout: { name: 'Sweet spot', steps: [], needs_ftp: true,
                            ftp_w: null, in_watts: false } };
            const ridden = Object.assign({}, asked, { workout: { name: 'Sweet spot', needs_ftp: false, ftp_w: 250,
                            in_watts: false, steps: [{ min: 10, w: 150, cues: [] }] } });
            MP.groups = [asked];
            Site.post = async path => {
                if (path === '/training/ftp') throw Object.assign(new Error('An FTP is kept already'), { status: 409 });
                return {};
            };
            Site.get = async path => (path.startsWith('/groups/6') ? ridden : {});
            mpEnter(asked);
        }"""
    )
    page.fill("#ftpW", "220")
    page.click("#btnFtpSave")
    expect(page.locator("#ftpM")).to_be_hidden()
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("[groupRide.workout.ftp_w, Work.steps[0].w]") == [250, 150]


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_s_card_names_its_workout_for_all(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const soon = new Date(Date.now() + 600e3).toISOString(), anna = { user_id: 7, name: 'Anna' };
            MP.status = 'on';
            MP.groups = [
                { id: 1, route: 'center', start_at: soon, host: anna, members: [anna], kind: 'plan', mode: 'group',
                  workout: { name: 'Sweet spot', steps: [], needs_ftp: false, ftp_w: 200, in_watts: false } },
                { id: 2, route: 'center', start_at: soon, host: anna, members: [anna], kind: 'plan', mode: 'group' },
            ];
            renderMP();
        }"""
    )
    cards = page.locator("#mpGroups .mp-group small")
    expect(cards.nth(0)).to_contain_text(page.evaluate("t('mp.planAll', { name: 'Sweet spot' }).trim()"))
    expect(cards.nth(1)).to_contain_text(page.evaluate("t('mp.planEach').trim()"))


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_starts_at_its_group_s_start_not_with_the_pedals(page: Page, live_server):
    # a workout alone waits for the pedals; one together waited for them too, and its rider set off before the others
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            setDemo(demoPos(150)); settings.mode = 'plan';
            const at = Date.now() + 30e3;
            groupRide = { gid: 1, startAt: at, raceAt: at, startUtc: at, wind: null, race: null, kind: 'plan',
                          startM: 0, finishM: null, controls: [], order: {}, resumeM: null, resumeFinishedS: null };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { for (let i = 0; i < 4; i++) drawFrame(250); }")  # a second's pedalling, the start 30 s off
    assert page.evaluate("[phase, rideMode]") == ["countdown", "plan"]
    expect(page.locator("#count")).not_to_have_text(page.evaluate("t('count.pedal')"))
    # its workout over, the pause stops nothing: its words say so (review, cycle 1)
    page.evaluate("planOver()")
    expect(page.locator("#pauseHint")).to_have_text(page.evaluate("t('pause.groupPlanOver')"))


@pytest.mark.django_db(transaction=True)
def test_a_workout_together_s_card_and_its_riders_say_so(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const soon = new Date(Date.now() + 600e3).toISOString(), anna = { user_id: 7, name: 'Anna' };
            MP.status = 'on';
            MP.online = [
                { user_id: 8, name: 'Boris', status: 'ride', route: 'center', group_kind: 'plan', group_mode: 'group' },
            ];
            MP.groups = [
                { id: 1, route: 'center', start_at: soon, host: anna, members: [anna], kind: 'plan', mode: 'group' },
                { id: 2, route: 'center', start_at: soon, host: { user_id: 0, name: '' }, members: [], kind: 'plan',
                  mode: 'group' },
            ];
            renderMP();
        }"""
    )
    cards = page.locator("#mpGroups .mp-group")
    expect(cards.nth(0).locator("b")).to_contain_text("Anna is gathering a workout")
    expect(cards.nth(1).locator("b")).to_contain_text("A workout without a host")
    expect(page.locator(".mp-chip small")).to_contain_text("workout together")


@pytest.mark.django_db(transaction=True)
def test_an_organizer_s_calendar_box_comes_once_the_site_says_who_they_are(page: Page, live_server):
    """A race at a date and time restored from the last visit showed no calendar box to an organizer until they
    touched a control: the site's answer came after the block was drawn."""
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    page.select_option("#mpDelay", "at")
    expect(page.locator("#mpEventL")).to_be_hidden()
    page.evaluate(
        """async () => {
            Site.get = async path => path === '/me' ? { authenticated: true, organizes: true, user_id: 1 } : {};
            Records.pull = async () => {};
            await Records.connect();
        }"""
    )
    expect(page.locator("#mpEventL")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_the_calendar_box_is_kept_as_it_was_left_and_unticked_the_button_only_gathers(page: Page, live_server):
    """Two buttons, "Gather a ride" and "Add event", read as two ways of doing one thing: one button, and a box that
    sends its ride or race on to the event form -- left ticked or not as it was last time."""
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.select_option("#mpDelay", "at")
    expect(page.locator("#mpEventL")).to_have_text(page.evaluate("t('mp.eventOn')"))
    page.check("#mpEvent")
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#mpEvent")).to_be_checked()
    asked = page.evaluate(
        """() => {
            const asked = [];
            MP.status = 'on'; mpAction = (path, body) => asked.push('gather ' + path + ' ' + body.kind);
            mpAddEvent = () => asked.push('event form');
            settings.mode = 'free'; renderPlanEditor();
            $('#mpDelay').value = 'at'; renderWhen();
            mpCreateGroup();
            $('#mpEvent').checked = false; mpCreateGroup();
            $('#mpDelay').value = '60'; renderWhen(); $('#mpEvent').checked = true; mpCreateGroup();
            return asked;
        }"""
    )
    # ticked at a date and time: its event's form; unticked, or with a start minutes away, the ride alone
    assert asked == ["event form", "gather /groups ride", "gather /groups ride"], asked


@pytest.mark.django_db(transaction=True)
def test_a_race_an_event_already_holds_is_not_sent_on_to_another_event_s_form(page: Page, live_server):
    """Issue #614: the second form would make an event that holds no race, and so no start."""
    _trainer_in_its_menu(page, live_server)
    asked = page.evaluate(
        """async () => {
            const asked = [];
            MP.status = 'on'; settings.mode = 'race'; renderPlanEditor();
            $('#mpDelay').value = 'at'; renderWhen();
            const when = mpWhen(), r = ROUTES.find(x => x.id === routeSel) || ROUTES[0];
            const held = { id: 5, is_host: true, route: r.id, kind: 'race', start_at: when.start_at, event: { id: 9 } };
            MP.groups = [held];
            Site.post = async (path, body) => { asked.push('gather'); return { ...held, id: 6, event: null }; };
            sendEventDraft = (route, g) => asked.push('form for ' + g.id);
            await mpAddEvent();
            MP.groups = [{ ...held, event: null }];
            await mpAddEvent();
            return asked;
        }"""
    )
    # the held race: another gathered for the form; one no event holds yet: that one
    assert asked == ["gather", "form for 6", "form for 5"], asked


@pytest.mark.django_db(transaction=True)
def test_a_card_tells_a_ride_from_a_race_and_a_time_trial_says_the_rider_s_own_start(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const soon = new Date(Date.now() + 600e3).toISOString();
            const later = new Date(Date.now() + 7200e3).toISOString();
            const host = { user_id: 7, name: 'Anna' };
            MP.status = 'on';
            MP.groups = [
                { id: 1, route: 'center', start_at: soon, host, members: [host], kind: 'ride', mode: 'group' },
                { id: 2, route: 'center', start_at: later, host, members: [host], is_member: true, kind: 'race',
                  mode: 'itt', itt_interval_s: 30, me: { bib: '', group: '', laps: 1, start_offset_s: 60 } },
            ];
            renderMP();
        }"""
    )
    cards = page.locator("#mpGroups .mp-group")
    expect(cards.nth(0).locator("b")).to_contain_text("Anna is gathering a ride")
    expect(cards.nth(1).locator("b")).to_contain_text("Anna is gathering a race")
    expect(cards.nth(1).locator("small")).to_contain_text("Individual time trial. Your start 1:00 after the race's.")


@pytest.mark.django_db(transaction=True)
def test_a_card_whose_host_s_account_is_gone_says_it_has_no_host(page: Page, live_server):
    # its host's account deleted and no event's author taking it on, the site names nobody (user 0, trainer/pairs.py)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const soon = new Date(Date.now() + 600e3).toISOString();
            const gone = { user_id: 0, name: '' };
            MP.status = 'on';
            MP.groups = [
                { id: 1, route: 'center', start_at: soon, host: gone, members: [], kind: 'ride', mode: 'group' },
                { id: 2, route: 'center', start_at: soon, host: gone, members: [], kind: 'race', mode: 'group' },
            ];
            renderMP();
        }"""
    )
    cards = page.locator("#mpGroups .mp-group")
    expect(cards.nth(0).locator("b")).to_contain_text("A ride without a host")
    expect(cards.nth(1).locator("b")).to_contain_text("A race without a host")


@pytest.mark.django_db(transaction=True)
def test_a_member_waits_on_the_start_line_for_the_real_start_however_far_ahead(page: Page, live_server):
    """ "Start" while waiting rode alone, and the race took its riders onto its line seven seconds before it: a member
    now goes to its start line when they like and counts down there to its start, in days, hours, minutes and
    seconds while it is far, by the clock -- a pause keeps no one from it -- and may go back and come again."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const host = { user_id: 7, name: 'Anna' }, me = { user_id: 1, name: 'Me' };
            MP.status = 'on'; MP.offset = 0; mpSchedule = () => {}; // the site is not asked: these are the races
            MP.groups = [{ id: 4, route: 'center', start_at: new Date(Date.now() + 2 * 3600e3).toISOString(), host,
                           members: [host, me], is_member: true, kind: 'ride', mode: 'group' }];
            renderMP();
        }"""
    )
    go = page.locator("#mpGroups .mp-group .go")
    expect(go).to_have_text(page.evaluate("t('mp.toStart')"))
    go.click()
    page.wait_for_function("phase === 'countdown' && world && world.route.id === 'center'", polling=100)
    page.evaluate("drawFrame(200)")
    left = page.evaluate("cdT")
    assert 2 * 3600 - 60 < left <= 2 * 3600, left
    # the time left alone: on the line it can only be the start's
    expect(page.locator("#count")).to_have_text(re.compile(r"^(1 h 59 min \d\d|2 h 00 min 00) s$"))
    # back to the menu before the start: the button takes them there again
    page.evaluate("startMenu()")
    assert page.evaluate("MP.started.has(4)") is False


_AN_EVENT_S_RACE = """registered => {
    window.open = (url, target) => { window.opened = [url, target]; }; // the site's pages, opened in the top window
    MP.status = 'on'; MP.offset = 0; mpSchedule = () => {}; // the site is not asked: this is the race
    MP.groups = [{ id: 9, route: 'center', route_name: 'Center', host: { user_id: 2, name: 'Organizer' },
        is_host: false, is_member: false, members: [], cancelled: false, wind_ms: 0, wind_from_deg: 0, kind: 'race',
        start_at: new Date(Date.now() + 2 * 3600e3).toISOString(), mode: 'group', group_gap_s: 0,
        itt_interval_s: 30, draft_between_groups: true, loop: true, me: null,
        event: { id: 3, title: { ru: 'Zimnii kubok', kk: 'Qysqy kubok', en: 'Winter Cup' }, url: '/ru/calendar/3/',
                 registered, register_url: '/ru/competitions/3/register/',
                 participants_url: '/ru/competitions/3/participants/' } }];
    renderMP();
}"""


@pytest.mark.django_db(transaction=True)
def test_a_race_card_sends_a_member_the_event_does_not_have_to_register(page: Page, live_server):
    """ "Join" on a race an event holds did nothing for a member not registered for it: the site refused, and the
    lobby, drawn again at once, wiped the refusal. The card sends them to the event's registration instead, and a
    race no one has come to yet does not read "Riders: ."."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AN_EVENT_S_RACE, False)
    card = page.locator('#mpGroups .mp-group[data-gid="9"]')
    expect(card.locator(".act")).to_have_text(page.evaluate("t('mp.register')"))
    expect(card.locator(".go")).to_be_hidden()
    expect(card.locator("small")).not_to_contain_text(page.evaluate("t('mp.members', { list: '' })").strip(" ."))
    card.locator(".act").click()
    assert page.evaluate("window.opened") == ["/en/competitions/3/register/", "_top"]


@pytest.mark.django_db(transaction=True)
def test_a_registered_member_s_race_card_counts_down_lists_the_registered_and_its_line_takes_them_in(
    page: Page, live_server
):
    """Registering for the event is joining its race: the card counts down and offers its start line, which takes
    the member into the race with their bib, and in place of "Join" the list of who is registered."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AN_EVENT_S_RACE, True)
    card = page.locator('#mpGroups .mp-group[data-gid="9"]')
    expect(card.locator(".act")).to_have_text(page.evaluate("t('mp.registered')"))
    expect(card.locator(".mp-countdown")).to_be_visible()
    card.locator(".act").click()
    assert page.evaluate("window.opened") == ["/en/competitions/3/participants/", "_top"]
    page.evaluate(
        """() => {
            window.asked = [];
            Site.post = async path => {
                window.asked.push(path);
                const me = { bib: '12', group: 'Elite', laps: 2, start_offset_s: 0 };
                const members = [{ user_id: 1, name: 'Me', bib: '12' }];
                return Object.assign({}, MP.groups[0], { is_member: true, members, me });
            };
        }"""
    )
    card.locator(".go").click()
    page.wait_for_function("phase === 'countdown'", polling=100)
    # its line checked first (the route's copy, FR-DSK-016), then the bib
    assert page.evaluate("[window.asked, me.bib]") == [["/groups/9/enter", "/groups/9/join"], "12"]


@pytest.mark.django_db(transaction=True)
def test_a_line_the_site_is_slow_to_check_still_leaves_the_start_its_lead(page: Page, live_server):
    """The ride enters a race by itself seven seconds before its start. A site slow to check the line -- everyone
    entering at once -- held a rider up to five of them, onto the line after the gun; it waits two at most now, then
    admits as before."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AN_EVENT_S_RACE, True)
    page.evaluate(
        """() => {
            const me = { bib: '12', group: 'Elite', laps: 2, start_offset_s: 0 };
            const members = [{ user_id: 1, name: 'Me', bib: '12' }];
            // when the line was asked for and when the rider was let on to join, on the page's own clock
            Site.post = path => {
                if (path.endsWith('/enter')) { window.askedAt = Date.now(); return new Promise(() => {}); }
                window.letOnAt = Date.now();
                return Promise.resolve(Object.assign({}, MP.groups[0], { is_member: true, members, me }));
            };
        }"""
    )
    page.locator('#mpGroups .mp-group[data-gid="9"] .go').click()
    page.wait_for_function("phase === 'countdown'", polling=100, timeout=20000)
    # The wait for the site alone: the world built after it is no part of it, and took a slow runner past a second
    # (CI, 2026-12-12: 3.1-3.3 s from the press to the countdown, against the 3 s this once allowed for both)
    held = page.evaluate("window.letOnAt - window.askedAt")
    # the timer is set a moment before the line is asked for: a few milliseconds under its two seconds is still its wait
    assert page.evaluate("LINE_WAIT_MS") - 50 <= held < 3000, held


@pytest.mark.django_db(transaction=True)
def test_a_press_the_race_s_card_is_drawn_again_under_still_lands(page: Page, live_server):
    """The card is drawn again each second. A button whose words were written again between a press and its release
    lost it in WebKit -- "Go to the start" did nothing (CI, 2026-12-10) --, and the event's link, built again, lost it
    in every browser."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AN_EVENT_S_RACE, True)
    page.evaluate(
        """() => {
            const race = MP.groups[0];
            race.discord_invite_url = 'https://example.org/';
            race.start_at = new Date(Date.now() + 1800e3).toISOString(); // within the hour its words tick each second
            renderMP();
            window.pressed = [];
            document.addEventListener('click', e => {
                e.preventDefault(); e.stopPropagation(); window.pressed.push(e.target.textContent);
            }, true);
        }"""
    )
    card = page.locator('#mpGroups .mp-group[data-gid="9"]')
    parts = [card.locator(part) for part in (".go", ".act", ".share", ".discord", "small a")]
    for part in parts:
        part.hover()
        page.mouse.down()
        page.evaluate(
            """() => {
                const race = MP.groups[0];
                race.start_at = new Date(Date.parse(race.start_at) - 1000).toISOString(); // a second on
                renderMP();
            }"""
        )
        page.mouse.up()
    assert page.evaluate("window.pressed") == [part.text_content() for part in parts]


@pytest.mark.django_db(transaction=True)
def test_the_host_of_a_race_their_event_holds_registers_before_they_go_to_its_start(page: Page, live_server):
    """Not registered for their own event, its host was offered "Go to the start" and rode outside the race: nobody
    saw them, and the site refused their ride. Their card registers them first; registered, they ride it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AN_EVENT_S_RACE, False)
    page.evaluate("() => { Object.assign(MP.groups[0], { is_host: true, host: { user_id: 1 } }); renderMP(); }")
    card = page.locator('#mpGroups .mp-group[data-gid="9"]')
    expect(card.locator(".mp-countdown")).to_be_hidden()
    expect(card.locator(".act")).to_have_text(page.evaluate("t('mp.cancel')"))
    expect(card.locator(".go")).to_have_text(page.evaluate("t('mp.register')"))
    card.locator(".go").click()
    assert page.evaluate("window.opened") == ["/en/competitions/3/register/", "_top"]
    page.evaluate("() => { MP.groups[0].event.registered = true; renderMP(); }")
    expect(card.locator(".mp-countdown")).to_be_visible()
    expect(card.locator(".go")).to_have_text(page.evaluate("t('mp.toStart')"))


@pytest.mark.django_db(transaction=True)
def test_a_time_trial_s_card_counts_down_to_the_rider_s_own_start(page: Page, live_server):
    """A time trial's later riders saw the count reach its first start, then "Starting" for minutes, and lost the
    button to its line: the card counts down to their own start, and the line is open till then."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 300)  # their own start five minutes after the race's
    page.evaluate(
        """() => {
            MP.status = 'on'; mpSchedule = () => {};
            Object.assign(MP.groups[0], { mode: 'itt', start_at: new Date(Date.now() - 60e3).toISOString() });
            renderMP();
        }"""
    )
    card = page.locator('#mpGroups .mp-group[data-gid="9"]')
    expect(card.locator(".mp-countdown")).to_contain_text(re.compile(r"\b(4 min [0-5]\d|3 min 5\d) s"))
    expect(card.locator(".go")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_on_a_time_trial_s_line_the_start_follows_the_site_and_a_cancelled_race_sends_the_rider_back(
    page: Page, live_server
):
    """Its order is by category, then bib, so a rider's own start moves as others come to the line: the line kept the
    start it was entered with. A race cancelled meanwhile went on counting down, to a ride alone."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 0)
    page.evaluate(
        """() => {
            MP.status = 'on'; mpSchedule = () => {};
            Object.assign(MP.groups[0], { mode: 'itt', start_at: new Date(Date.now() + 600e3).toISOString() });
            mpEnter(MP.groups[0]);
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    moved = page.evaluate(
        """async () => {
            const me = Object.assign({}, MP.groups[0].me, { start_offset_s: 90 });
            const g = Object.assign({}, MP.groups[0], { me }), now = new Date().toISOString();
            Site.post = async () => ({ server_now: now, online: [], riders: [], groups: [g] });
            MP.busy = false; await mpPoll();
            return Math.round((groupRide.startAt - mpStartLocal(g)) / 1000);
        }"""
    )
    assert moved == 90
    page.evaluate(
        """async () => {
            Site.post = async () => ({ server_now: new Date().toISOString(), online: [], riders: [], groups: [] });
            MP.busy = false; await mpPoll();
        }"""
    )
    assert page.evaluate("phase") == "menu"
    expect(page.locator("#mpNote")).to_have_text(page.evaluate("t('mp.linkCancelled')"))


@pytest.mark.django_db(transaction=True)
def test_a_rider_who_leaves_the_line_in_its_last_seconds_is_not_put_straight_back(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 0)  # its start two seconds ahead
    page.evaluate("() => { MP.status = 'on'; mpSchedule = () => {}; mpMaybeStart(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { startMenu(); mpMaybeStart(); }")
    assert page.evaluate("phase") == "menu"


@pytest.mark.django_db(transaction=True)
def test_a_refusal_to_gather_a_ride_for_the_calendar_stays_in_the_status_line(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """async () => {
            MP.status = 'on'; MP.groups = []; mpSchedule = () => {}; settings.mode = 'free';
            const at = Date.now() + 2 * 3600e3;
            mpWhen = () => ({ start_at: new Date(at).toISOString(), at });
            Site.post = async () => { throw new Error('You already have a group race starting within an hour'); };
            await mpAddEvent();
            renderMP(); // the lobby, drawn again each second
        }"""
    )
    expect(page.locator("#mpStatus")).to_contain_text("You already have a group race starting within an hour")


@pytest.mark.django_db(transaction=True)
def test_a_second_press_before_the_first_is_answered_asks_the_site_nothing(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    asked = page.evaluate(
        """async () => {
            MP.status = 'on'; MP.groups = []; mpSchedule = () => {};
            const asked = []; let answer;
            Site.post = path => { asked.push(path); return new Promise(done => { answer = done; }); };
            const first = mpAction('/groups/9/leave');
            await mpAction('/groups/9/leave'); // pressed again while the first is on its way
            answer({}); await first;
            return asked;
        }"""
    )
    assert asked == ["/groups/9/leave"]


@pytest.mark.django_db(transaction=True)
def test_a_refusal_stays_in_the_lobby_s_status_line_while_it_is_drawn_again(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """async () => {
            MP.status = 'on'; MP.groups = []; mpSchedule = () => {};
            Site.post = async () => { throw new Error('Your category has no free bib left'); };
            await mpAction('/groups/9/join');
            renderMP(); // the lobby, drawn again each second
        }"""
    )
    expect(page.locator("#mpStatus")).to_contain_text("Your category has no free bib left")


@pytest.mark.django_db(transaction=True)
def test_the_host_changes_the_race_s_wind_on_its_card_and_a_rider_on_its_line_takes_it(page: Page, live_server):
    """A race kept the wind its host had when they made it: its card now lets the host change it until the start,
    and a page already on its line rides in the new one."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            MP.status = 'on'; MP.offset = 0; mpSchedule = () => {}; // the site is not asked: these are the races
            const host = { user_id: 1, name: 'Me' }, start_at = new Date(Date.now() + 2 * 3600e3).toISOString();
            const race = (id, is_host) => ({ id, route: 'center', route_name: 'Center', host, is_host, is_member: true,
                members: [host], cancelled: false, wind_ms: 6, wind_from_deg: 270, kind: 'race', start_at,
                mode: 'group', group_gap_s: 0, itt_interval_s: 30, draft_between_groups: true, loop: true, me: null,
                event: null });
            MP.groups = [race(4, true), race(5, false)];
            window.sent = [];
            Site.patch = async (path, body) => { window.sent.push([path, body]); return null; };
            renderMP();
        }"""
    )
    mine, theirs = page.locator('#mpGroups .mp-group[data-gid="4"]'), page.locator('#mpGroups .mp-group[data-gid="5"]')
    expect(theirs.locator(".mp-wind")).to_be_hidden()
    expect(mine.locator(".mp-wind .ms")).to_have_value("6")
    expect(mine.locator(".mp-wind .from")).to_have_value("270")
    mine.locator(".mp-wind .ms").fill("12")
    mine.locator(".mp-wind .from").select_option("90")
    assert page.evaluate("window.sent.at(-1)") == ["/groups/4", {"wind_ms": 12, "wind_from_deg": 90}]
    # on its line, the page takes the wind the site gives the race with its next call
    page.evaluate("() => { MP.groups.pop(); mpEnter(MP.groups[0]); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        """async () => {
            const changed = Object.assign({}, MP.groups[0], { wind_ms: 12, wind_from_deg: 90 });
            const now = new Date().toISOString();
            Site.post = async () => ({ server_now: now, online: [], riders: [], groups: [changed] });
            MP.busy = false; MP.status = 'on'; await mpPoll();
        }"""
    )
    assert page.evaluate("[rideWind.ms, rideWind.from]") == [12, 90]


@pytest.mark.django_db(transaction=True)
def test_a_ride_on_a_route_the_maps_no_longer_have_is_not_offered(page: Page, live_server):
    """(review, 2026-12-05) A race gathered on the Al-Farabi sprint before it went stood in the lobby, and a page
    entering it stood loading for ever: a ride or race on a route the page cannot draw is left out."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 0)
    listed = page.evaluate(
        """async () => {
            const gone = Object.assign({}, MP.groups[0], { id: 10, route: 'farabi' }), now = new Date().toISOString();
            Site.post = async () => ({ server_now: now, online: [], riders: [], groups: [MP.groups[0], gone] });
            MP.busy = false; MP.status = 'on'; await mpPoll();
            return MP.groups.map(g => g.id);
        }"""
    )
    assert listed == [9], listed


@pytest.mark.django_db(transaction=True)
def test_a_race_card_names_its_event_and_each_rider_s_bib(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_A_RACE, 0)
    page.evaluate("MP.status = 'on'; MP.groups[0].start_at = new Date(Date.now() + 600e3).toISOString(); renderMP()")
    card = page.locator("#mpGroups .mp-group small")
    # its event in the page's language, linked to the event's page in that language, out of the trainer's frame
    expect(card).to_contain_text("Event: Winter Cup.")
    link = card.get_by_role("link", name="Winter Cup")
    expect(link).to_have_attribute("href", "/en/calendar/3/")
    expect(link).to_have_attribute("target", "_top")
    expect(card).to_contain_text("Anna #51")
    expect(card).to_contain_text("Your bib 51, Women, laps: 3.")


@pytest.mark.django_db(transaction=True)
def test_a_phone_is_told_a_heavy_route_may_run_slowly(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    notice = page.locator("#startSum .heavy")
    coarse = page.evaluate("matchMedia('(pointer: coarse)').matches")
    page.evaluate("routeSel = 'granfondo'; renderStartSum()")
    # on this browser as it is: told only where the pointer is a finger
    expect(notice).to_have_count(1 if coarse else 0)
    page.evaluate(
        """() => {
            const real = matchMedia.bind(window);
            window.matchMedia = q => q === '(pointer: coarse)' ? { matches: true } : real(q);
        }"""
    )
    page.evaluate("renderStartSum()")
    expect(notice).to_have_text("May run slowly on a phone: many houses, roads and trees.")
    # a racetrack with a few buildings round it is not heavy
    page.evaluate("routeSel = 'sokol'; renderStartSum()")
    expect(notice).to_have_count(0)


_INVITE = "https://discord.gg/AbC12"


@pytest.mark.django_db(transaction=True)
def test_an_organizer_s_discord_box_is_kept_sent_with_the_race_shown_on_its_card_and_written_into_its_event(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    # offered once the site says the member may open a room
    expect(page.locator("#mpDiscordL")).to_be_hidden()
    page.evaluate(
        """async () => {
            const me = { authenticated: true, organizes: true, discord_rooms: true, user_id: 1,
                page_url: '/en/virtual-ride/', event_draft_url: '/en/calendar/submit/draft/' };
            Site.get = async path => path === '/me' ? me : {};
            Records.pull = async () => {};
            await Records.connect();
        }"""
    )
    expect(page.locator("#mpDiscordL")).to_have_text(page.evaluate("t('mp.discordOn')"))
    expect(page.locator("#mpDiscordHint")).to_be_visible()
    page.check("#mpDiscord")
    assert page.evaluate(
        "settings.discordRoom === true && JSON.parse(localStorage.getItem('virtual-ride:settings')).discordRoom"
    )
    # gathering asks for it, and a refusal of Discord's is said
    sent = page.evaluate(
        """async () => {
            let body;
            Site.post = async (path, b) => {
                if (path !== '/groups') return {};
                body = b; return { id: 5, discord_note: 'Discord answered 500' };
            };
            MP.status = 'on'; $('#mpDelay').value = '60'; renderWhen(); await mpCreateGroup();
            await new Promise(r => setTimeout(r, 50));
            return body;
        }"""
    )
    assert sent["discord_room"] is True, sent
    expect(page.locator("#mpNote")).to_have_text(page.evaluate("t('mp.discordNote', { msg: 'Discord answered 500' })"))
    # the race's card links its room
    page.evaluate(
        """invite => {
            MP.offset = 0; Site.post = async () => ({});
            MP.groups = [{ id: 5, kind: 'race', route: 'center', route_name: 'Center',
                host: { user_id: 1, name: 'Org' }, is_host: true, is_member: true, members: [], cancelled: false,
                wind_ms: 0, wind_from_deg: 0, start_at: new Date(Date.now() + 600e3).toISOString(), mode: 'group',
                loop: true, discord_invite_url: invite }];
            renderMP();
        }""",
        _INVITE,
    )
    room = page.locator(".mp-group .discord")
    expect(room).to_have_attribute("href", _INVITE)
    expect(room).to_have_text(page.evaluate("t('mp.discordRoom')"))
    # and the event made from it carries the room's line in each language
    texts = page.evaluate(
        """invite => {
            let form; HTMLFormElement.prototype.submit = function () { form = this; };
            const r = ROUTES.find(x => x.id === 'center');
            const g = Object.assign({}, MP.groups[0], { discord_invite_url: invite });
            sendEventDraft(r, g, new Date(Date.now() + 600e3));
            return ['ru', 'kk', 'en'].map(l => form.querySelector('[name=description_' + l + ']').value);
        }""",
        _INVITE,
    )
    for lang, text in zip(("ru", "kk", "en"), texts, strict=True):
        said = page.evaluate(f"t('ev.discord', null, '{lang}')")
        assert text.endswith(f'<p><a href="{_INVITE}">{said}</a></p>'), (lang, text[-160:])


@pytest.mark.django_db(transaction=True)
def test_the_host_is_asked_before_a_cancel_deletes_the_event_and_a_no_leaves_it(page: Page, live_server):
    # cancelling an event's last ride deletes the event: the site asks first (428), the page puts the question
    # (specs/716-invite-only-virtual-rides)
    _trainer_in_its_menu(page, live_server)
    said = 'Cancelling it deletes the event "Night ride" from the calendar: it is its last ride.'
    page.evaluate(
        """said => {
            MP.status = 'on'; MP.busy = true; MP.offset = 0; window.cancels = [];
            Site.post = async path => {
                if (!path.includes('/cancel')) return {};
                window.cancels.push(path);
                if (path.includes('delete_event')) return {};
                const e = new Error(said); e.status = 428; throw e;
            };
            MP.groups = [{ id: 5, kind: 'ride', route: 'center', route_name: 'Center',
                host: { user_id: 1, name: 'Org' }, is_host: true, is_member: true, members: [], cancelled: false,
                wind_ms: 0, wind_from_deg: 0, start_at: new Date(Date.now() + 600e3).toISOString(), mode: 'group',
                loop: true }];
            renderMP();
        }""",
        said,
    )
    asked: list[str] = []

    def answer_no(dialog) -> None:
        asked.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", answer_no)
    page.locator(".mp-group .act").click()
    page.wait_for_function("window.cancels.length === 1 && !MP.acting", polling=100)
    assert asked == [said]
    assert page.evaluate("window.cancels") == ["/groups/5/cancel"]
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".mp-group .act").click()
    page.wait_for_function("window.cancels.length === 3", polling=100)
    assert page.evaluate("window.cancels")[1:] == ["/groups/5/cancel", "/groups/5/cancel?delete_event=true"]
    # started, it is not cancelled: its host, riding in it, has the rider's button
    page.evaluate("() => { MP.groups[0].start_at = new Date(Date.now() - 60e3).toISOString(); renderMP(); }")
    expect(page.locator(".mp-group .act")).to_have_text(page.evaluate("t('mp.leave')"))
    # and once they left it for good, none: nothing to leave again
    page.evaluate("() => { MP.groups[0].left = true; renderMP(); }")
    expect(page.locator(".mp-group .act")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_host_is_told_when_the_route_changed_since_the_race_was_gathered(page: Page, live_server):
    """(issue #618, FR-DSK-016) The site keeps the route's shape a race was gathered on, only to tell its host when the
    route changed since: they may cancel it and gather it again. Nobody is refused for it; the site tells the host
    alone (tests/test_virtual_ride_shapes.py)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AN_EVENT_S_RACE, False)
    card = page.locator('#mpGroups .mp-group[data-gid="9"] small')
    said = page.evaluate("t('mp.routeChanged')").strip()
    page.evaluate("() => { Object.assign(MP.groups[0], { route_changed: true }); renderMP(); }")
    expect(card).to_contain_text(said)
    page.evaluate("() => { Object.assign(MP.groups[0], { route_changed: false }); renderMP(); }")
    expect(card).not_to_contain_text(said)


@pytest.mark.django_db(transaction=True)
def test_a_page_refused_by_the_site_asks_again_in_a_while(page: Page, live_server):
    # refused once (401, 403: signed out on another page, a check of the site's network), the page never asked again
    # until reloaded (issue #730)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            window.calls = 0; const wait = window.setTimeout;
            window.setTimeout = (f, ms, ...rest) => wait(f, ms === 30000 ? 50 : ms, ...rest); // half a minute, at once
            Records.synced = true; Records.me = Object.assign({}, Records.me, { user_id: 5, authenticated: true });
            window.who = 5; // whom the site takes the page's calls for now
            Site.get = async path => (path === '/me' ? { authenticated: true, user_id: window.who } : {});
            Site.post = async () => {
                window.calls += 1;
                if (window.calls === 1) throw Object.assign(new Error('Forbidden'), { status: 403 });
                return { server_now: new Date().toISOString(), online: [], riders: [], groups: [] };
            };
            MP.status = 'on'; mpPoll();
        }"""
    )
    page.wait_for_function("window.calls >= 2 && MP.status === 'on'", polling=100, timeout=10000)


@pytest.mark.django_db(transaction=True)
def test_a_page_refused_while_another_member_signed_in_rides_as_no_one(page: Page, live_server):
    # the browser's session another member's by now: the page asked again as them, its rider's lobby theirs (review)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            window.calls = 0; const wait = window.setTimeout;
            window.setTimeout = (f, ms, ...rest) => wait(f, ms === 30000 ? 50 : ms, ...rest);
            Records.synced = true; Records.me = Object.assign({}, Records.me, { user_id: 5, authenticated: true });
            Site.get = async path => (path === '/me' ? { authenticated: true, user_id: 6 } : {});
            Site.post = async () => {
                window.calls += 1; throw Object.assign(new Error('Forbidden'), { status: 403 });
            };
            MP.status = 'on'; mpPoll();
        }"""
    )
    page.wait_for_timeout(1500)  # some thirty rounds of the shortened half minute
    assert page.evaluate("[window.calls, MP.status]") == [1, "guest"]


@pytest.mark.django_db(transaction=True)
def test_a_race_s_seconds_past_their_bounds_show_those_it_will_have(page: Page, live_server):
    """(#766 review) The field kept what was typed, and the race got the bound."""
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    for mode, field, sent, numbers in (
        ("group", "#mpRaceGap", "group_gap_s", (("9999", "3600"), ("-5", "0"), ("60", "60"), ("", "0"))),
        ("itt", "#mpRaceInterval", "itt_interval_s", (("9999", "600"), ("2", "5"), ("45", "45"), ("", "30"))),
    ):
        page.select_option("#mpRaceMode", mode)
        for typed, held in numbers:
            page.locator(field).fill(typed)
            page.locator(field).dispatch_event("change")
            expect(page.locator(field)).to_have_value(held)
            assert page.evaluate("name => String(mpRace({ start_in_s: 60 })[name])", sent) == held
