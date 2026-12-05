"""Starting, finishing and being timed at a route's points, the sights it passes (the maintainer, 2026-11-30): a start
at a sight, a finish at the route's end, a kilometre or a sight -- a race there, a free ride under its arch alone -- and
a ride or race together's checkpoints, a small arch over each, telling the rider their time and place there."""

import importlib.util
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "virtual_ride" / "route_points.py"


def _points_script():
    spec = importlib.util.spec_from_file_location("route_points", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# the ride's start and finish past the route's start line, and its arches: the one of both, the start's at the start,
# the finish's at the ride's own finish, the checkpoints' shown
_WHERE = """() => { const a = world.arches, at = s => sampleAt(world.T, s, {});
    const near = (g, s) => !!g && g.visible && Math.hypot(g.position.x - at(s).x, g.position.z - at(s).z) < 1;
    return { start: world.S0 - world.S00, fin: world.FIN - world.S00, finishM: world.finishM, L: world.T.L,
             both: !!(a.both && a.both.visible), startArch: near(a.start, world.S0 + 8),
             finishArch: world.finishM == null ? null : near(a.finish, world.S00 + world.finishM),
             controls: (a.controls || []).map(g => g.visible) }; }"""


# A route from one place to another with sights along it: the maps' one was Medeu, ridden up and back since (the
# maintainer, 2026-12-03), so such a route is tried on Medeu's way up alone, added for the test
ONE_WAY = "medeu-up"
_ONE_WAY = """() => {
  if (ROUTES.some(r => r.id === 'medeu-up')) return;
  const r = ROUTES.find(x => x.id === 'medeu'), T = buildTrack(r), turn = turnPoints(T)[0];
  // up to the island's tip, where its carriageway up ends and it would turn round: its last lane of one before the turn
  const up = Math.max(...r.narrow.filter(([, b, , n]) => n === 1 && T.ptS[b] < turn).map(([, b]) => b));
  ROUTES.push(Object.assign({}, r, { id: 'medeu-up', loop: false, pts: r.pts.slice(0, up + 1), circles: [],
    points: r.points.filter(p => p.way === 'there').map(p => ({ id: p.id, m: p.m })),
    roads: r.roads.filter(x => !x.onward), bridges: (r.bridges || []).filter(([, b]) => b <= up),
    narrow: (r.narrow || []).map(([a, b, w, n]) => [a, Math.min(b, up), w, n]).filter(([a, b]) => a <= b),
    streets: r.streets.filter(([i]) => i <= up) }));
}"""


def one_way(page: Page) -> None:
    page.evaluate(_ONE_WAY)


def _choose(page: Page, route: str, *, start: str = "begin", start_point: str = "", start_km: str = "", **finish):
    if route == ONE_WAY:
        one_way(page)
    page.evaluate(f"pickRoute('{route}')")
    page.select_option("#startFrom", start)
    if start_point:
        page.select_option("#startPoint", start_point)
    if start_km:
        page.fill("#startKm", start_km)
    page.select_option("#finishAt", finish.get("at", "end"))
    if "point" in finish:
        page.select_option("#finishPoint", finish["point"])
    if "km" in finish:
        page.fill("#finishKm", finish["km"])


def _ride(page: Page, mode: str) -> dict:
    page.evaluate(f"() => {{ settings.mode = '{mode}'; settings.bots = 0; startRace(); }}")
    page.wait_for_function("phase === 'countdown'", polling=100)
    return page.evaluate(_WHERE)


def _point(page: Page, route: str, key: str) -> int:
    if route == ONE_WAY:
        one_way(page)
    return page.evaluate(f"routePoints(ROUTES.find(r => r.id === '{route}')).find(p => p.key === '{key}').m")


@pytest.mark.django_db(transaction=True)
def test_the_points_kept_are_where_the_page_finds_its_sights_on_today_s_routes(page: Page, live_server):
    """The maps carry the points the script found: a route or a sight moved since, and it is to be run again."""
    script = _points_script()
    _trainer_in_its_menu(page, live_server, lang="en")  # the script names each sight in English, its id made of that
    found = {
        r["id"]: [(script.slug(p["name"]), p["m"], p["way"]) for p in r["points"]] for r in page.evaluate(script.FIND)
    }
    kept = page.evaluate(
        "() => Object.fromEntries(ROUTES.map(r => [r.id, (r.points || []).map(p => [p.id, p.m, p.way || ''])]))"
    )
    assert {k: [tuple(p) for p in v] for k, v in kept.items()} == found
    # the Cosmostation's top by its sign; a road ridden there and back passes the others both ways
    kosmos = dict(((p[0], p[2]), p[1]) for p in kept["kosmostantsiya"])
    assert ("cosmostation-sign", "") in kosmos and ("alma-arasan-eco-post", "there") in kosmos, kosmos
    assert kosmos[("alma-arasan-eco-post", "there")] < kosmos[("cosmostation-sign", "")]
    assert kosmos[("cosmostation-sign", "")] < kosmos[("alma-arasan-eco-post", "back")]


@pytest.mark.django_db(transaction=True)
def test_a_ride_starts_at_the_sight_chosen(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    museum = _point(page, "center", "almaty-museum-of-arts")
    _choose(page, "center", start="point", start_point="almaty-museum-of-arts")
    expect(page.locator("#startPointField")).to_be_visible()
    expect(page.locator("#startHint")).to_contain_text(page.evaluate(f"kmWords({museum})"))
    assert _ride(page, "free")["start"] == pytest.approx(museum, abs=0.5)


@pytest.mark.django_db(transaction=True)
def test_a_race_on_granfondo_from_its_sprint_s_start_to_its_finish_is_the_al_farabi_sprint(page: Page, live_server):
    """(the maintainer, 2026-12-05) The Al-Farabi sprint, from Esentai to Rozybakiev, lies on Granfondo 2026's way west:
    its start and its finish are Granfondo's points, each offered once -- its way back passes them on the avenue's
    other side --, and a race between them is the sprint's 3.87 km under its own arches."""
    _trainer_in_its_menu(page, live_server)
    offered = page.evaluate("routePoints(ROUTES.find(r => r.id === 'granfondo')).map(p => p.key)")
    assert offered.count("sprint-start") == 1 and offered.count("sprint-finish") == 1, offered
    _choose(page, "granfondo", start="point", start_point="sprint-start", at="point", point="sprint-finish")
    where = _ride(page, "race")
    assert where["fin"] - where["start"] == pytest.approx(3870, abs=10), where
    assert where["startArch"] and where["finishArch"], where


@pytest.mark.django_db(transaction=True)
def test_a_route_without_points_offers_no_sight_to_start_or_finish_at(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('farabi')")
    assert page.evaluate(
        "['#startFrom', '#finishAt'].map(s => document.querySelector(s + ' option[value=\"point\"]').hidden)"
    ) == [True, True]


@pytest.mark.django_db(transaction=True)
def test_a_race_from_one_place_to_another_finishes_at_the_sight_chosen_under_its_own_arch(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    lift = _point(page, ONE_WAY, "medeu-shymbulak-cable-car")
    _choose(page, ONE_WAY, at="point", point="medeu-shymbulak-cable-car")
    expect(page.locator("#finishHint")).to_have_text(
        page.evaluate(
            "t('finish.atPoint', { place: pointWords(routePoints(ROUTES.find(r => r.id === 'medeu-up'))"
            f".find(p => p.key === 'medeu-shymbulak-cable-car')), ride: kmWords({lift}) }})"
        )
    )

    expect(page.locator("#startSum")).to_contain_text(page.evaluate(f"t('sum.finishKm', {{ km: kmWords({lift}) }})"))
    where = _ride(page, "race")
    assert where["fin"] == pytest.approx(lift, abs=0.5), where
    assert where["startArch"] and where["finishArch"], where


@pytest.mark.django_db(transaction=True)
def test_a_race_on_a_loop_finishes_at_the_point_past_its_line_where_it_starts_after_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center", start="km", start_km="3", at="point", point="hotel-kazakhstan")
    where = _ride(page, "race")
    # from km 3 round past the line to the hotel: one pass of it, the line crossed on the way
    assert where["fin"] == pytest.approx(3000 + where["L"] - (3000 - hotel), abs=0.5), where
    assert not where["both"] and where["startArch"] and where["finishArch"], where


@pytest.mark.django_db(transaction=True)
def test_a_free_ride_rides_on_past_its_finish_s_arch(page: Page, live_server):
    """(the maintainer, 2026-11-30) Riding for its own sake, the finish is an arch the rider alone sees."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.evaluate("() => { settings.mode = 'free'; }")
    _choose(page, "center", at="km", km="2.5")
    expect(page.locator("#finishHint")).to_contain_text(page.evaluate("t('finish.free')"))
    where = _ride(page, "free")
    assert where["finishM"] == pytest.approx(2500) and where["finishArch"], where
    assert where["fin"] == pytest.approx(where["L"], abs=0.5), where  # the lap goes on as before


@pytest.mark.django_db(transaction=True)
def test_a_finish_not_past_the_start_from_one_place_to_another_is_the_route_s_end(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, ONE_WAY, start="km", start_km="4", at="km", km="3")
    expect(page.locator("#finishHint")).to_have_text(page.evaluate("t('finish.early')"))
    where = _ride(page, "race")
    assert where["finishM"] is None and where["finishArch"] is None, where
    assert where["fin"] == pytest.approx(page.evaluate("world.FIN1 - world.S00")), where


@pytest.mark.django_db(transaction=True)
def test_a_workout_has_no_finish(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, "center", at="km", km="2.5")
    page.evaluate("() => { settings.mode = 'plan'; renderStartSum(); }")
    expect(page.locator("#finishAtField")).to_be_hidden()
    expect(page.locator("#finishHint")).to_have_text(page.evaluate("t('finish.plan')"))


# a ride or race together gathered on the page, its start a moment away, its host's finish and checkpoints
_GATHERED = """([kind, route, finishM, controls]) => {
    const at = Date.now() + 500;
    groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind, race: kind === 'race' ? { mode: 'group' } : null,
        startM: 0, finishM, controls };
    routeSel = route; startRace();
}"""


@pytest.mark.django_db(transaction=True)
def test_the_checkpoints_ticked_in_the_route_block_go_with_the_ride_a_host_gathers(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, "center", at="point", point="almaty-museum-of-arts")
    expect(page.locator("#routeControls")).to_be_visible()
    boxes = page.locator("#routeControlList input")
    # the route's points the ride passes: all but the museum, its finish
    hotel, lift = (_point(page, "center", k) for k in ("hotel-kazakhstan", "kok-tobe-cable-car"))
    assert boxes.evaluate_all("bs => bs.map(b => +b.value)") == [
        hotel,
        _point(page, "center", "palace-of-the-republic"),
        lift,
    ]
    boxes.nth(2).check()
    boxes.nth(0).check()
    expect(page.locator("#startSum")).to_contain_text(page.evaluate("t('sum.controls', { n: 2 })"))
    # the box just ticked keeps the keyboard's focus, the list not built again under it
    assert page.evaluate("document.activeElement === document.querySelectorAll('#routeControlList input')[0]")
    page.evaluate("() => { settings.mode = 'race'; renderRaceOpts(); }")
    sent = page.evaluate("mpRace({ start_in_s: 60 })")
    museum = _point(page, "center", "almaty-museum-of-arts")
    assert (sent["finish_m"], sent["controls"]) == (museum, [hotel, lift]), sent


@pytest.mark.django_db(transaction=True)
def test_only_the_points_of_the_stretch_ridden_are_offered_as_checkpoints(page: Page, live_server):
    """(the maintainer, 2026-11-30) From the Medeu cable car to the top, the Royal Tulip far below was offered."""
    _trainer_in_its_menu(page, live_server)
    _choose(page, ONE_WAY, start="point", start_point="medeu-shymbulak-cable-car")
    expect(page.locator("#routeControls")).to_be_hidden()
    # from the beginning to the cable car: the points on the way, not the cable car, the finish
    _choose(page, ONE_WAY, at="point", point="medeu-shymbulak-cable-car")
    on_the_way = [_point(page, ONE_WAY, key) for key in ("royal-tulip-hotel", "turn-to-butakovka", "mosaic-art-panel")]
    assert page.locator("#routeControlList input").evaluate_all("bs => bs.map(b => +b.value)") == on_the_way


@pytest.mark.django_db(transaction=True)
def test_a_race_with_bots_is_timed_at_its_checkpoints_and_placed_among_them(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center")
    page.locator("#routeControlList input").first.check()
    page.evaluate("() => { settings.mode = 'race'; settings.bots = 2; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("[world.controls, world.arches.controls.length]") == [[hotel], 1]
    told = page.evaluate(
        """(hotel) => { phase = 'race'; cdT = -1; raceT = 200; const said = [], toastWas = toast;
            toast = (text) => said.push(text);
            bots[0].s = world.S00 + hotel + 30; bots[1].s = world.S00 + hotel - 200;
            try { controlPasses(world.S00 + hotel - 5, world.S00 + hotel + 5, 1); } finally { toast = toastWas; }
            return said; }""",
        hotel,
    )
    name = page.evaluate(
        f"(p => p.name.charAt(0).toUpperCase() + p.name.slice(1))(routePoints(world.route).find(p => p.m === {hotel}))"
    )
    # one bot already past it: second there
    assert told == [page.evaluate(f"t('toast.controlPlace', {{ name: '{name}', time: fmtTime(199.5), place: 2 }})")], (
        told
    )


@pytest.mark.django_db(transaction=True)
def test_a_checkpoint_has_a_small_arch_and_tells_the_rider_their_time_and_place_there(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel, museum = _point(page, "center", "hotel-kazakhstan"), _point(page, "center", "almaty-museum-of-arts")
    page.evaluate(_GATHERED, ["race", "center", None, [hotel, museum]])
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate(_WHERE)["controls"] == [True, True]
    told = page.evaluate(
        """(hotel) => { phase = 'race'; cdT = -1; raceT = 125; const said = [], toastWas = toast;
            toast = (text) => said.push(text);
            // one rider beside already past the hotel, one not yet there
            bots.push({ remote: true, s: world.S00 + hotel + 40 }, { remote: true, s: world.S00 + hotel - 300 });
            try { controlPasses(world.S00 + hotel - 5, world.S00 + hotel + 5, 1); }
            finally { toast = toastWas; bots.length = 0; }
            return said; }""",
        hotel,
    )
    name = page.evaluate(
        f"(p => p.name.charAt(0).toUpperCase() + p.name.slice(1))(routePoints(world.route).find(p => p.m === {hotel}))"
    )
    assert told == [page.evaluate(f"t('toast.controlPlace', {{ name: '{name}', time: fmtTime(124.5), place: 2 }})")], (
        told
    )


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_times_its_riders_at_a_checkpoint_without_a_place(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel = _point(page, "center", "hotel-kazakhstan")
    page.evaluate(_GATHERED, ["ride", "center", None, [hotel]])
    page.wait_for_function("phase === 'countdown'", polling=100)
    told = page.evaluate(
        """(hotel) => { phase = 'race'; cdT = -1; raceT = 60; const said = [], toastWas = toast;
            toast = (text) => said.push(text);
            // a ride together goes round as long as its riders like: the checkpoint times each lap
            try { const L = world.T.L; controlPasses(world.S00 + hotel - 5, world.S00 + hotel + 5, 1);
                  controlPasses(world.S00 + hotel + L - 5, world.S00 + hotel + L + 5, 1); }
            finally { toast = toastWas; }
            return said.length; }""",
        hotel,
    )
    assert told == 2


@pytest.mark.django_db(transaction=True)
def test_an_event_s_words_name_the_host_s_finish_and_checkpoints_in_each_language(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel, museum = _point(page, "center", "hotel-kazakhstan"), _point(page, "center", "almaty-museum-of-arts")
    finish = page.evaluate(
        """([hotel, museum]) => { Records.me = { page_url: '/ru/virtual-ride/' };
            const r = ROUTES.find(x => x.id === 'center');
            const g = { id: 4, kind: 'race', finish_m: museum, controls: [hotel] };
            return ['ru', 'en'].map(lang => eventWords(lang, r, g, new Date()).finish); }""",
        [hotel, museum],
    )
    names = page.evaluate(
        """(ids) => ids.map(id => LANDMARKS.find(l => l.id === id).names)""",
        ["almaty-museum-of-arts", "hotel-kazakhstan"],
    )
    for lang, text in zip(("ru", "en"), finish, strict=True):
        assert names[0][lang] in text and names[1][lang] in text, (lang, text)


@pytest.mark.django_db(transaction=True)
def test_a_ride_to_a_finish_of_its_own_sets_no_time_on_its_route(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    timed = page.evaluate(
        """() => { delete Records.data.routes.center;
            const ride = { route: 'center', time: 600, dist: 4, avgSpeed: 24, date: Date.now(), whole: true };
            Records.add(Object.assign({}, ride, { finishM: 2500 }), []);
            const after = Records.best('center');
            Records.add(ride, []);
            return [after, Records.best('center')]; }"""
    )
    assert timed == [None, 600], timed


@pytest.mark.django_db(transaction=True)
def test_a_checkpoint_ticked_that_the_start_has_passed_is_kept_ticked_but_neither_drawn_nor_timed(
    page: Page, live_server
):
    """(the maintainer, 2026-11-30) The tick stays for the start moved back; the ride from past it has no arch there and
    times nobody at it."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel = _point(page, ONE_WAY, "royal-tulip-hotel")
    _choose(page, ONE_WAY, at="point", point="medeu-shymbulak-cable-car")
    page.locator("#routeControlList input").first.check()
    page.select_option("#startFrom", "km")
    page.fill("#startKm", "5")
    offered = page.locator("#routeControlList input").evaluate_all("bs => bs.map(b => +b.value)")
    assert hotel not in offered, offered
    _ride(page, "race")
    assert page.evaluate("[world.controls, world.arches.controls.length]") == [[], 0]
    page.evaluate("startMenu()")
    page.select_option("#startFrom", "begin")
    expect(page.locator("#routeControlList input").first).to_be_checked()
    assert page.locator("#routeControlList input").first.get_attribute("value") == str(hotel)


@pytest.mark.django_db(transaction=True)
def test_a_checkpoint_off_the_stretch_ridden_from_one_place_to_another_is_left_out(page: Page, live_server):
    """Behind the start or past the finish, it would stand there never ridden through."""
    _trainer_in_its_menu(page, live_server)
    tulip, lift = _point(page, ONE_WAY, "royal-tulip-hotel"), _point(page, ONE_WAY, "medeu-shymbulak-cable-car")
    page.evaluate(
        """([tulip, lift]) => { const at = Date.now() + 500;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind: 'race', race: { mode: 'group' },
                startM: tulip + 600, finishM: null, controls: [tulip, lift] };
            routeSel = 'medeu-up'; startRace(); }""",
        [tulip, lift],
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("[world.controls, world.arches.controls.length]") == [[lift], 1]


@pytest.mark.django_db(transaction=True)
def test_a_finish_kilometre_past_a_loop_s_lap_is_its_line(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    length = page.evaluate("startSpan(ROUTES.find(r => r.id === 'center')).L")
    _choose(page, "center", at="km", km=str(round(length / 1000 + 3, 1)))
    expect(page.locator("#finishHint")).to_have_text(page.evaluate(f"t('finish.beyond', {{ len: kmWords({length}) }})"))
    assert _ride(page, "race")["finishM"] is None


@pytest.mark.django_db(transaction=True)
def test_a_start_at_a_sight_with_a_finish_kilometre_before_it_from_one_place_to_another_is_the_route_s_end(
    page: Page, live_server
):
    """(the maintainer, 2026-11-30) However each is chosen, the start comes before the finish on such a route."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, ONE_WAY, start="point", start_point="medeu-shymbulak-cable-car", at="km", km="5")
    expect(page.locator("#finishHint")).to_have_text(page.evaluate("t('finish.early')"))
    where = _ride(page, "race")
    assert where["finishM"] is None and where["fin"] == pytest.approx(page.evaluate("world.FIN1 - world.S00")), where


@pytest.mark.django_db(transaction=True)
def test_a_loop_started_near_its_lap_s_end_finishes_past_its_line_each_arch_in_its_place(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center", start="km", start_km="6.5", at="point", point="hotel-kazakhstan")
    where = _ride(page, "race")
    # from km 6.5 over the line to the hotel: the start's arch there, the finish's at the hotel, none of both
    assert where["start"] == pytest.approx(6500) and where["fin"] == pytest.approx(hotel + where["L"], abs=0.5), where
    assert where["startArch"] and where["finishArch"] and not where["both"], where


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("start_km", ["4.3", "4.31"])
def test_a_loop_s_finish_at_its_start_s_place_is_a_whole_lap_under_one_arch(page: Page, live_server, start_km):
    """A finish a few metres either side of the start: a race of those metres was no race, and two arches stood in one
    another."""
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", start="km", start_km=start_km, at="point", point="almaty-museum-of-arts")
    where = _ride(page, "race")
    # the museum a metre past the start (4.3) or nine before it (4.31): round the lap to it, near enough to the line
    ridden = where["fin"] - where["start"]
    assert abs(ridden - where["L"]) < page.evaluate("SAME_PLACE_M"), where
    assert where["both"] and not where["startArch"], where


@pytest.mark.django_db(transaction=True)
def test_the_history_marks_a_ride_to_a_finish_of_its_own(page: Page, live_server):
    """It set no time on its route: its line says where it finished, as one from further on says where it started."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    line = page.evaluate(
        """() => { Records.data.history = [{ id: 'a', date: Date.now(), route: 'center', time: 600, avgSpeed: 24,
                avgPower: 200, place: 1, of: 1, finishM: 2500 }];
            renderRecords(); return document.querySelector('#recHist li').textContent; }"""
    )
    assert page.evaluate("t('sum.finishKm', { km: kmWords(2500) })") in line, line


@pytest.mark.django_db(transaction=True)
def test_every_route_ridden_there_and_back_has_a_point_at_its_far_turn(page: Page, live_server):
    """(the maintainer, 2026-11-30) A checkpoint at the U-turn: every turn back of a road ridden there and back -- the
    way back beside the way there 500 m either side, not a mountain road's hairpin -- away from its lap's line has a
    point within 100 m: a sight there, else a sign of the route's own saying so. A loop's turn at its own line is where
    its way back crosses the line, its finish (lineBack)."""
    _trainer_in_its_menu(page, live_server, lang="en")
    missing = page.evaluate(
        """() => ROUTES.flatMap(r => {
            const T = buildTrack(r), points = routePoints(r), a = {}, b = {};
            const on = s => T.loop ? ((s % T.L) + T.L) % T.L : s;
            const back = s => {
                sampleAt(T, on(s - 500), a); sampleAt(T, on(s + 500), b);
                return Math.hypot(a.x - b.x, a.z - b.z) < 60;
            };
            return turnPoints(T).filter(back).map(s => s - COURSE_S0)
                .filter(m => !T.loop || Math.min(m, T.L - m) > LINE_BACK_M)
                .filter(m => !points.some(p => Math.abs(p.m - m) <= 100))
                .map(m => r.id + ' at ' + Math.round(m) + ' m');
        })"""
    )
    assert missing == [], missing


@pytest.mark.django_db(transaction=True)
def test_from_one_place_to_another_a_finish_is_chosen_strictly_after_the_start_and_checkpoints_between(
    page: Page, live_server
):
    """(the maintainer, 2026-11-30) On the Medeu climb from the Royal Tulip, the Royal Tulip was offered as the finish
    too, and the cable car as a checkpoint past the finish the ride did not have."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    tulip, turn = _point(page, ONE_WAY, "royal-tulip-hotel"), _point(page, ONE_WAY, "turn-to-butakovka")
    # the finish chosen at the hotel first, the start moved to it after
    _choose(page, ONE_WAY, at="point", point="royal-tulip-hotel")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "royal-tulip-hotel")
    finishes = page.locator("#finishPoint option").evaluate_all("os => os.map(o => o.value)")
    # the points after the start alone
    assert finishes == ["turn-to-butakovka", "mosaic-art-panel", "medeu-shymbulak-cable-car"], finishes
    expect(page.locator("#finishPoint")).to_have_value("turn-to-butakovka")
    expect(page.locator("#routeControls")).to_be_hidden()  # nothing between the hotel and the turn
    where = _ride(page, "race")
    assert (where["start"], where["fin"]) == (pytest.approx(tulip, abs=0.5), pytest.approx(turn, abs=0.5)), where


@pytest.mark.django_db(transaction=True)
def test_a_finish_given_way_to_the_next_point_stays_there_when_the_start_moves_back(page: Page, live_server):
    """(the maintainer, 2026-11-30) The finish at the Royal Tulip gave way to the next point (the cable car then) once
    the start moved to the hotel; the start moved back to the route's beginning brought the Royal Tulip back as the
    finish, unasked."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    turn = _point(page, ONE_WAY, "turn-to-butakovka")
    _choose(page, ONE_WAY, at="point", point="royal-tulip-hotel")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "royal-tulip-hotel")
    expect(page.locator("#finishPoint")).to_have_value("turn-to-butakovka")
    page.select_option("#startFrom", "begin")
    expect(page.locator("#finishPoint")).to_have_value("turn-to-butakovka")
    where = _ride(page, "race")
    assert (where["start"], where["fin"]) == (pytest.approx(0, abs=0.5), pytest.approx(turn, abs=0.5)), where


@pytest.mark.django_db(transaction=True)
def test_a_finish_point_the_start_reaches_gives_way_to_the_next_or_the_end_which_stays(page: Page, live_server):
    """(the maintainer, 2026-11-30) A finish still past the start stays; one the start reaches moves to the next point,
    or with none to the route's end, which the start moved back leaves where it is."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, ONE_WAY, at="point", point="medeu-shymbulak-cable-car")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "royal-tulip-hotel")
    expect(page.locator("#finishPoint")).to_have_value("medeu-shymbulak-cable-car")  # past the hotel still: kept
    page.select_option("#startPoint", "medeu-shymbulak-cable-car")
    expect(page.locator("#finishAt")).to_have_value("end")  # no point past the cable car
    page.select_option("#startFrom", "begin")
    expect(page.locator("#finishAt")).to_have_value("end")
    expect(page.locator("#finishPointField")).to_be_hidden()
    assert _ride(page, "race")["finishM"] is None


@pytest.mark.django_db(transaction=True)
def test_a_start_where_the_last_ride_ended_moves_a_finish_it_has_reached_as_a_start_chosen_does(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, ONE_WAY, start="last", at="point", point="royal-tulip-hotel")
    _ride(page, "race")
    page.evaluate("() => { me.s = world.S00 + 5000; me.stats.dist = 5000; startMenu(); }")  # past the hotel
    expect(page.locator("#finishPoint")).to_have_value("turn-to-butakovka")  # the first point past 5 km
    page.select_option("#startFrom", "begin")
    expect(page.locator("#finishPoint")).to_have_value("turn-to-butakovka")


@pytest.mark.django_db(transaction=True)
def test_a_finish_kilometre_the_start_reaches_moves_to_the_next_whole_one_or_the_end(page: Page, live_server):
    """(the maintainer, 2026-11-30) A finish kilometre the start reaches moves to the next whole kilometre past it, or
    past the route's end to its end; a finish typed never moves the start."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, ONE_WAY, start="km", start_km="2", at="km", km="3")
    page.fill("#startKm", "3.2")
    expect(page.locator("#finishKm")).to_have_value("4")
    page.fill("#startKm", "1")
    expect(page.locator("#finishKm")).to_have_value("4")  # past the start either way: kept
    page.fill("#finishKm", "0.5")
    expect(page.locator("#startKm")).to_have_value("1")
    expect(page.locator("#finishHint")).to_have_text(page.evaluate("t('finish.early')"))
    page.fill("#startKm", "12.1")  # the next whole kilometre, 13, is past the route's 12.7
    expect(page.locator("#finishKm")).to_have_value("")
    page.fill("#startKm", "1")
    expect(page.locator("#finishKm")).to_have_value("")
    assert _ride(page, "race")["finishM"] is None


@pytest.mark.django_db(transaction=True)
def test_from_one_place_to_another_a_finish_kilometre_at_the_start_is_not_after_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, ONE_WAY, start="km", start_km="3.2", at="km", km="3.2")
    expect(page.locator("#finishHint")).to_have_text(page.evaluate("t('finish.early')"))
    _choose(page, ONE_WAY, start="km", start_km="3.2", at="km", km="3.3")
    expect(page.locator("#finishHint")).not_to_have_text(page.evaluate("t('finish.early')"))


@pytest.mark.django_db(transaction=True)
def test_checkpoints_are_a_race_s_alone(page: Page, live_server):
    """(the maintainer, 2026-11-30) The route block offered checkpoints to a free ride: a free ride, a ride together
    and a workout time nobody, so only a race offers them, times its rider at them and hosts a race with them."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel = _point(page, ONE_WAY, "royal-tulip-hotel")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, ONE_WAY, at="point", point="medeu-shymbulak-cable-car")
    expect(page.locator("#routeControls")).to_be_visible()
    page.locator("#routeControlList input").first.check()
    for mode in ("free", "plan"):
        page.click(f"#modeSeg [data-mode='{mode}']")
        expect(page.locator("#routeControls")).to_be_hidden()
    hosted = page.evaluate(
        """() => ['free', 'race'].map(mode => { settings.mode = mode; return mpRace({ start_in_s: 60 }).controls; })"""
    )
    assert hosted == [[], [hotel]], hosted
    assert _ride(page, "free")["controls"] == []
    page.evaluate("startMenu()")
    assert _ride(page, "race")["controls"] == [True]


@pytest.mark.django_db(transaction=True)
def test_a_place_on_the_road_itself_is_told_as_ahead(page: Page, live_server):
    """(the maintainer, 2026-11-30) Kommunalnik, its bridges on the road to the Cosmostation, stands on no side of the
    road: told as ahead, and the Ayusai visitor centre among its houses on the side it stands."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    told = page.evaluate(
        """() => { const T = buildTrack(ROUTES.find(r => r.id === 'kosmostantsiya')), said = [], was = toast;
            toast = text => said.push(text);
            try { nearLandmarks(T).filter(l => l.type === 'place')
                    .forEach(l => { sightSaidTo = -Infinity; rideHooks.sight(l); }); }
            finally { toast = was; }
            return said; }"""
    )
    kommunalnik, ayusai = page.evaluate(
        "['kommunalnik', 'ayusai-visitor-centre'].map(id => LANDMARKS.find(l => l.id === id).name)"
    )
    assert page.evaluate("name => t('sight.ahead', { name })", kommunalnik) in told, told
    centre = [text for text in told if ayusai in text]
    assert centre and centre[0] != page.evaluate("name => t('sight.ahead', { name })", ayusai), told


@pytest.mark.django_db(transaction=True)
def test_a_road_ridden_there_and_back_tells_its_sights_both_ways_each_on_its_side(page: Page, live_server):
    """(the maintainer, 2026-12-03) The way down from the Cosmostation told nothing: a sight passed there and back is
    told each way, on the side of the road it will stand on as the road comes to it -- the Alpen Rose, by a bend of the
    climb, on the left going up and the right coming down; the border guards' checkpoint on the road, ahead, both ways;
    the U-turn's sign as the turn ahead, not as the side it stands on."""
    _trainer_in_its_menu(page, live_server)
    told = page.evaluate(
        """() => { const c = buildCourse(ROUTES.find(r => r.id === 'kosmostantsiya')), said = [], was = toast;
            const ids = ['alpen-rose-hotel', 'border-guards-checkpoint', 'u-turn-by-the-cosmostation'];
            toast = text => said.push(text);
            try { c.lms.filter(l => ids.includes(l.id)).sort((a, b) => a.s - b.s)
                    .forEach(l => { sightSaidTo = -Infinity; rideHooks.sight(l); }); }
            finally { toast = was; }
            return said; }"""
    )
    assert told == [
        "On the left as you ride: Alpen Rose hotel",
        "Ahead: the border guards' checkpoint",
        "Ahead: the U-turn by the Cosmostation",
        "Ahead: the border guards' checkpoint",
        "On the right as you ride: Alpen Rose hotel",
    ], told


@pytest.mark.django_db(transaction=True)
def test_a_sight_behind_a_route_s_start_is_not_on_its_way(page: Page, live_server):
    """The Al-Farabi sprint told of the Esentai Tower at its start, behind the rider, who never passes it; Granfondo,
    which passes it, still tells of it."""
    _trainer_in_its_menu(page, live_server)
    on = page.evaluate(
        """() => ['farabi', 'granfondo'].map(id => nearLandmarks(buildTrack(ROUTES.find(r => r.id === id)))
            .some(l => l.id === 'esentai-tower'))"""
    )
    assert on == [False, True]


@pytest.mark.django_db(transaction=True)
def test_sights_told_together_are_said_one_after_another(page: Page, live_server):
    """Nurly Tau and the Almaty Museum of Arts are told together on the Central loop, before Al-Farabi's tunnel: the
    second took the first's place at once. Each is said in turn, after the lap's number."""
    _trainer_in_its_menu(page, live_server)
    waits, said = page.evaluate(
        """() => { const c = buildCourse(ROUTES.find(r => r.id === 'center')), waits = [], said = [];
            const was = [toast, setTimeout], cue = l => Math.round(sightCue(c.T, l));
            const two = c.lms.filter(l => c.lms.some(m => m !== l && cue(m) === cue(l)));
            toast = text => said.push(text); setTimeout = (f, ms) => { waits.push(Math.round(ms)); f(); };
            try { phase = 'race'; sightSaidTo = -Infinity; lapSaidAt = clockT; two.forEach(l => rideHooks.sight(l)); }
            finally { [toast, setTimeout] = was; phase = 'menu'; }
            return [waits, said]; }"""
    )
    assert waits == [2500, 7000] and len(set(said)) == 2, (waits, said)
    # one still waiting when the ride is over is not said over its results
    late = page.evaluate(
        """() => { const said = [], was = [toast, setTimeout]; let later = null;
            toast = text => said.push(text); setTimeout = f => { later = f; };
            try { phase = 'race'; rideHooks.sight({ said: 'ahead', name: 'X' }); phase = 'done'; later(); }
            finally { [toast, setTimeout] = was; phase = 'menu'; }
            return said; }"""
    )
    assert late == []
