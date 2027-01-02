"""Starting, finishing and being timed at a route's points, the sights it passes (the maintainer, 2026-11-30): a start
at a sight, a finish at its line, a kilometre or a sight -- a race there, a free ride under its arch alone -- and a
ride or race together's checkpoints, a small arch over each, telling the rider their time and place there."""

import importlib.util
import itertools
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _trainer_in_its_menu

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


def _choose(page: Page, route: str, *, start: str = "begin", start_point: str = "", start_km: str = "", **finish):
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
    return page.evaluate(f"routePoints(ROUTES.find(r => r.id === '{route}')).find(p => p.key === '{key}').m")


@pytest.mark.django_db(transaction=True)
def test_the_points_kept_are_where_the_page_finds_its_sights_on_today_s_routes(page: Page, live_server):
    """The maps carry the points the script found: a route or a sight moved since, and it is to be run again."""
    script = _points_script()
    _trainer_in_its_menu(page, live_server, lang="en")  # a sight with no id of its own gets one from its English name
    found = {
        r["id"]: [(p["id"] or script.slug(p["name"]), p["m"], p["way"]) for p in r["points"]]
        for r in page.evaluate(script.FIND)
    }
    kept = page.evaluate(
        """() => Object.fromEntries(ROUTES.filter(r => !r.of) // a ring's other way round has them of its own way's
            .map(r => [r.id, (r.points || []).map(p => [p.id, p.m, p.way || ''])]))"""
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
def test_a_ride_begun_right_before_a_sight_tells_of_it_a_lap_on(page: Page, live_server):
    """Its rider is by it at the start: told of then, it took the place of the start's own words. A second ride on the
    same route tells of what the first one told of too."""
    _trainer_in_its_menu(page, live_server)
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center", start="km", start_km=str((hotel - 100) / 1000))
    for _ in range(2):
        _ride(page, "free")
        first, later = page.evaluate(
            """() => { const told = [], was = rideHooks.sight; rideHooks.sight = l => told.push(l.id);
                try {
                    phase = 'race'; cdT = -1; me.v = 8;
                    for (let m = 0; m <= 100; m += 5) { me.s = world.S0 + m; tellSights(world.T); }
                    const first = told.splice(0);
                    for (let m = -90; m <= 100; m += 5) { me.s = world.S0 + world.T.L + m; tellSights(world.T); }
                    return [first, told];
                } finally { rideHooks.sight = was; } }"""
        )
        assert "hotel-kazakhstan" not in first and later.count("hotel-kazakhstan") == 1, (first, later)
        page.evaluate("startMenu()")


@pytest.mark.django_db(transaction=True)
def test_a_rider_back_in_a_race_right_before_a_sight_is_told_of_it_a_lap_on(page: Page, live_server):
    """Told of on the way there already, it took the place of "Back at km 3.3: the clock ran on while you were away"
    after 1.4 s of its 5 (review)."""
    _trainer_in_its_menu(page, live_server)
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center")
    _ride(page, "race")
    first, later = page.evaluate(
        """hotel => { const told = [], was = rideHooks.sight; rideHooks.sight = l => told.push(l.id);
            const ride = from => {
                for (let m = 0; m <= 100; m += 5) { me.s = from + m; tellSights(world.T); }
                return told.splice(0); };
            try {
                groupRide = { gid: 7 }; phase = 'race'; cdT = -1; me.v = 8;
                const at = world.S0 + hotel - 90;
                mpResume(at);
                return [ride(at), ride(at + world.T.L)];
            } finally { rideHooks.sight = was; groupRide = null; } }""",
        hotel,
    )
    assert "hotel-kazakhstan" not in first and later.count("hotel-kazakhstan") == 1, (first, later)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [_PHONE_FRAME["width"], 834, 960])
def test_on_a_phone_and_an_upright_tablet_the_lists_of_sights_stand_under_their_labels_as_wide_as_their_card(
    page: Page, live_server, width
):
    """In a field's 170 px nearly every sight's name was cut, its kilometres with it. 960 px: past the widest iPhone on
    its side, 956 px, whose screen's safe areas leave the card some 830, and the site's frame, 936 px, in a window
    under 1200; a longer phone on its side and a 13-inch tablet upright have the wide page's rows. A kilometre's
    field, as any other, stays there beside the choice before it."""
    page.set_viewport_size({"width": width, "height": 800})
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, "medeu", start="point", at="point")
    for field in ("#startPointField", "#finishPointField"):
        at = page.evaluate(
            """f => { const box = part => $(f + part).getBoundingClientRect();
                const card = $(f).closest('.start-at').parentElement, inside = getComputedStyle(card);
                const words = box(' label'), list = box(' select');
                return { card: card.clientWidth - parseFloat(inside.paddingLeft) - parseFloat(inside.paddingRight),
                         list: list.width, below: list.top - words.bottom }; }""",
            field,
        )
        assert at["list"] == pytest.approx(at["card"], abs=1) and at["list"] > 200 and at["below"] >= 0, at
    _choose(page, "medeu", start="km", at="km")
    for row in page.evaluate(_ROWS):
        tops = [f["top"] for f in row["fields"]]
        assert len(tops) == 2 and (width < 700 or tops[1] == pytest.approx(tops[0], abs=0.6)), row


# the start's row and the finish's: the fields shown in each, where each begins and ends and the middle of its words
_ROWS = """() => ['startFrom', 'finishAt'].map(first => {
    const row = document.getElementById(first).closest('.start-at');
    const fields = [...row.querySelectorAll('select, input')].filter(e => e.getClientRects().length).map(e => {
        const c = e.getBoundingClientRect(), w = $(`label[for=${e.id}]`).getBoundingClientRect();
        return { id: e.id, left: c.left, top: c.top, bottom: c.bottom, words: (w.top + w.bottom) / 2 }; });
    return { tall: row.getBoundingClientRect().height, fields }; })"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [961, 1280])
def test_the_start_s_fields_stand_on_one_line_and_so_do_the_finish_s(page: Page, live_server, width, lang):
    """(#815) A list of sights, its label over it, hung half a line under the choice beside it. Whatever is chosen, the
    words and the fields of a row are on one line, the second fields of both rows begin at one place, and no choice
    makes a row taller than another does."""
    page.set_viewport_size({"width": width, "height": 900})
    _trainer_in_its_menu(page, live_server, lang=lang)
    tall: set[int] = set()
    seconds: set[int] = set()
    for start, finish in itertools.product(("begin", "km", "point"), ("end", "km", "point")):
        _choose(page, "medeu", start=start, at=finish)
        for row, chosen in zip(page.evaluate(_ROWS), (start, finish), strict=True):
            fields = row["fields"]
            assert len(fields) == (1 if chosen in ("begin", "end") else 2), row
            for f in fields:
                assert f["top"] == pytest.approx(fields[0]["top"], abs=0.6), row
                assert f["bottom"] == pytest.approx(fields[0]["bottom"], abs=0.6), row
                assert f["words"] == pytest.approx((f["top"] + f["bottom"]) / 2, abs=1.5), row
            tall.add(round(row["tall"]))
            seconds.update(round(f["left"]) for f in fields[1:])
    assert len(tall) == 1 and len(seconds) == 1, (tall, seconds)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [834, 1101])
def test_every_sight_s_name_fits_its_list_on_a_tablet_and_on_a_computer(page: Page, live_server, width, lang):
    """834 px: a tablet upright. 1101 px: the ride's frame on the site in a window of 1200 px, 1116, less a scrollbar
    that takes room."""
    page.set_viewport_size({"width": width, "height": 900})
    _trainer_in_its_menu(page, live_server, lang=lang)
    cut = page.evaluate(  # each list against the width the browser itself gives it to hold its longest name
        """async () => {
            await document.fonts.ready;
            const out = [];
            for (const r of ROUTES.filter(r => (r.points || []).length)) {
                pickRoute(r.id);
                for (const [from, list] of [['#startFrom', '#startPoint'], ['#finishAt', '#finishPoint']]) {
                    $(from).value = 'point'; $(from).dispatchEvent(new Event('change'));
                    const sel = $(list), has = sel.getBoundingClientRect().width;
                    sel.style.width = 'max-content';
                    const wants = sel.getBoundingClientRect().width;
                    sel.style.width = '';
                    if (wants > has) out.push([r.id, list, has, wants]);
                }
            }
            return out;
        }"""
    )
    assert cut == [], cut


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
    page.evaluate("pickRoute('sokol')")
    assert page.evaluate(
        "['#startFrom', '#finishAt'].map(s => document.querySelector(s + ' option[value=\"point\"]').hidden)"
    ) == [True, True]


@pytest.mark.django_db(transaction=True)
def test_a_race_finishes_at_the_sight_chosen_under_its_own_arch(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.click("#modeSeg [data-mode='race']")
    lift = _point(page, "medeu", "medeu-shymbulak-cable-car@there")
    _choose(page, "medeu", at="point", point="medeu-shymbulak-cable-car@there")
    expect(page.locator("#finishHint")).to_have_text(
        page.evaluate(
            "t('finish.atPoint', { place: pointWords(routePoints(ROUTES.find(r => r.id === 'medeu'))"
            f".find(p => p.key === 'medeu-shymbulak-cable-car@there')), ride: kmWords({lift}) }})"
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
def test_a_workout_has_no_finish(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, "center", at="km", km="2.5")
    page.evaluate("() => { settings.mode = 'plan'; renderStartSum(); }")
    # what was chosen stands shut in its place, the page not sliding with the mode (the maintainer, 2027-01-02)
    fields = page.locator("#finishAt"), page.locator("#finishKm")
    for field, value in zip(fields, ("km", "2.5"), strict=True):
        expect(field).to_be_visible()
        expect(field).to_be_disabled()
        expect(field).to_have_value(value)
    expect(page.locator("#finishHint")).to_have_text(page.evaluate("t('finish.plan')"))
    # the finish chosen is the other modes' as it was
    page.evaluate("() => { settings.mode = 'race'; renderStartSum(); }")
    for field, value in zip(fields, ("km", "2.5"), strict=True):
        expect(field).to_be_enabled()
        expect(field).to_have_value(value)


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
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "center", at="point", point="almaty-museum-of-arts")
    expect(page.locator("#routeControls")).to_be_visible()
    boxes = page.locator("#routeControlList input")
    # the route's points the ride passes: all but the museum, its finish
    keys = ("hotel-kazakhstan", "palace-of-the-republic", "kok-tobe-cable-car", "almaty-1000-years-arch")
    hotel, palace, lift, arch = (_point(page, "center", k) for k in keys)
    assert boxes.evaluate_all("bs => bs.map(b => +b.value)") == [hotel, palace, lift, arch]
    boxes.nth(2).check()
    boxes.nth(0).check()
    expect(page.locator("#startSum")).to_contain_text(page.evaluate("t('sum.controls', { n: 2 })"))
    # the box just ticked keeps the keyboard's focus, the list not built again under it
    assert page.evaluate("document.activeElement === document.querySelectorAll('#routeControlList input')[0]")
    sent = page.evaluate("mpRace({ start_in_s: 60 })")
    museum = _point(page, "center", "almaty-museum-of-arts")
    assert (sent["finish_m"], sent["controls"]) == (museum, [hotel, lift]), sent


@pytest.mark.django_db(transaction=True)
def test_a_race_with_bots_is_timed_at_its_checkpoints_and_placed_among_them(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.click("#modeSeg [data-mode='race']")
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center")
    page.locator("#routeControlList input").first.check()
    page.evaluate("() => { settings.bots = 2; startRace(); }")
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
            const ride = { route: 'center', time: 600, dist: 4, avgSpeed: 24, date: Date.now(), whole: true,
                           routeTime: 600 };
            // ended before the route's own finish, it never rode the route whole: its page gives it no time on it
            Records.add(Object.assign({}, ride, { finishM: 2500, routeTime: null }), []);
            const after = Records.best('center');
            Records.add(ride, []);
            return [after, Records.best('center')]; }"""
    )
    assert timed == [None, 600], timed


@pytest.mark.django_db(transaction=True)
def test_a_checkpoint_ticked_at_the_start_s_place_is_kept_ticked_but_neither_drawn_nor_timed(page: Page, live_server):
    """(the maintainer, 2026-11-30) The tick stays for the start moved away again; the ride from its place has no arch
    there and times nobody at it."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.click("#modeSeg [data-mode='race']")
    hotel = _point(page, "center", "hotel-kazakhstan")
    _choose(page, "center", at="point", point="almaty-museum-of-arts")
    page.locator(f"#routeControlList input[value='{hotel}']").check()
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "hotel-kazakhstan")
    offered = page.locator("#routeControlList input").evaluate_all("bs => bs.map(b => +b.value)")
    assert hotel not in offered, offered
    _ride(page, "race")
    assert page.evaluate("[world.controls, world.arches.controls.length]") == [[], 0]
    page.evaluate("startMenu()")
    page.select_option("#startFrom", "begin")
    expect(page.locator(f"#routeControlList input[value='{hotel}']")).to_be_checked()


@pytest.mark.django_db(transaction=True)
def test_a_finish_kilometre_past_a_loop_s_lap_is_its_line(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    length = page.evaluate("startSpan(ROUTES.find(r => r.id === 'center')).L")
    _choose(page, "center", at="km", km=str(round(length / 1000 + 3, 1)))
    expect(page.locator("#finishHint")).to_have_text(page.evaluate(f"t('finish.beyond', {{ len: kmWords({length}) }})"))
    assert _ride(page, "race")["finishM"] is None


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
            const back = s => {
                sampleAt(T, s - 500, a); sampleAt(T, s + 500, b);
                return Math.hypot(a.x - b.x, a.z - b.z) < 60;
            };
            return turnPoints(T).filter(back).map(s => s - COURSE_S0)
                .filter(m => Math.min(m, T.L - m) > LINE_BACK_M)
                .filter(m => !points.some(p => Math.abs(p.m - m) <= 100))
                .map(m => r.id + ' at ' + Math.round(m) + ' m');
        })"""
    )
    assert missing == [], missing


@pytest.mark.django_db(transaction=True)
def test_checkpoints_are_a_race_s_alone(page: Page, live_server):
    """(the maintainer, 2026-11-30) The route block offered checkpoints to a free ride: a free ride, a ride together
    and a workout time nobody, so only a race offers them, times its rider at them and hosts a race with them."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    hotel = _point(page, "center", "hotel-kazakhstan")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "center", at="point", point="almaty-museum-of-arts")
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
    road: told as ahead, and the Ayusai visitor centre -- its own houses and bears drawn since 2026-12-13 -- on the
    side it stands."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    told = page.evaluate(
        """() => nearLandmarks(buildTrack(ROUTES.find(r => r.id === 'kosmostantsiya')))
            .filter(l => ['place', 'visitorcentre'].includes(l.type)).map(sightWords)"""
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
        """() => { const c = buildCourse(ROUTES.find(r => r.id === 'kosmostantsiya'));
            const ids = ['alpen-rose-hotel', 'border-guards-checkpoint', 'u-turn-by-the-cosmostation'];
            return c.lms.filter(l => ids.includes(l.id)).sort((a, b) => a.s - b.s).map(sightWords); }"""
    )
    assert told == [
        "Ahead on the left: Alpen Rose hotel",
        "Ahead: the border guards' checkpoint",
        "Ahead: the U-turn by the Cosmostation",
        "Ahead: the border guards' checkpoint",
        "Ahead on the right: Alpen Rose hotel",
    ], told
    # and its booth on the right of the way up: given the road's very middle, the place put it across the road
    side = page.evaluate(
        """() => nearLandmarks(buildTrack(ROUTES.find(r => r.id === 'kosmostantsiya')))
            .find(l => l.id === 'border-guards-checkpoint').side"""
    )
    assert side == "right", side


# A ride of the page's own begun: [route, kind -- a free ride, or a group's ride or race --, laps, a finish of its own]
_BEGUN = """([id, kind, laps, finishM]) => {
    const at = Date.now() + 500, title = { ru: 'Kubok', kk: 'Kubok', en: 'Cup' };
    const race = { event: { id: 3, title, url: '/ru/calendar/3/' }, mode: 'group', draftBetween: true,
        me: { laps, bib: '', group: '' } };
    settings.mode = 'free'; routeSel = id;
    groupRide = kind === 'free' ? null : { gid: 9, startAt: at, raceAt: at, wind: null, kind, startM: 0, finishM,
        controls: [], race: kind === 'race' ? race : null };
    startRace();
}"""
# It ridden whole from its start by the page's own steps, nothing drawn, at v metres a second: a free ride and a ride
# together for two laps and a kilometre, a race till a kilometre past its finish. How many sights were come up to, and
# every word said: [the ride's clock, the words, the seconds they are to stand, the metres to the sight they are of]
_RIDDEN = """v => {
    const was = [toast, readInput, sightWords, rideHooks.sight], said = [], T = world.T; let of = null, due = 0;
    toast = (text, s) => {
        said.push([clockT, text, s || 2.5, of && sightNext(T, of, me.s).left]); of = null; was[0](text, s); };
    sightWords = l => { of = l; return was[2](l); };
    rideHooks.sight = l => { due++; was[3](l); };
    readInput = () => ({ P: 0, cad: 0, mode: 'wheel', direct: true, wheelKmh: v * 3.6, rr: [] });
    try {
        Object.assign(me, { s: world.S0, v, finishT: null, cooling: false, coolDue: false, sightsDue: [], lap: 0 });
        me.stats.dist = 0; toastT = 0; sightsFrom(T, me.s); phase = 'race'; cdT = -1;
        const end = (groupRide && groupRide.race ? world.FIN : world.S0 + 2 * T.L) + 1000;
        while (me.s < end) {
            takeTime(100); rideStep(performance.now()); toastTick(.1);
        }
        return [due, said];
    } finally { [toast, readInput, sightWords, rideHooks.sight] = was; }
}"""


@pytest.mark.django_db(transaction=True)
def test_a_sight_s_words_take_no_other_s_place_and_lose_theirs_to_none(page: Page, live_server):
    """Whatever the ride, a sight's words stand their 4.5 s, and so do a lap's number, a race's finish and its reminder
    to cool down, whichever of them come together: two sights told together by Al-Farabi's tunnel, one right before the
    line a lap is said at, one right before a finish, one right past it (review). Each sight come up to is said, and
    before it is passed."""
    _trainer_in_its_menu(page, live_server)
    together, by_the_line = 4100, 5000  # a finish right after two sights come up to together; any other, on two laps
    rides = [("free", 1, None), ("ride", 1, None), ("race", 1, None), ("race", 1, together), ("race", 2, by_the_line)]
    cases = [("center", *ride) for ride in rides] + [
        ("kyrbaltabay-tuganbay", "race", 2, None)
    ]  # it finishes going back
    for route, kind, laps, finish in cases:
        page.evaluate(_BEGUN, [route, kind, laps, finish])
        page.wait_for_function("phase === 'countdown'", polling=30)
        length = page.evaluate("world.T.L")
        for v in (8, 14):
            due, said = page.evaluate(_RIDDEN, v)
            where, left = (route, kind, laps, finish, v), [row[3] for row in said if row[3] is not None]
            cut = [(one, by) for one, by in itertools.pairwise(said) if by[0] - one[0] < one[2] - 0.15]
            assert not cut, (where, cut)
            assert len(left) == due > 3 and max(left) < length / 2, (where, due, said)  # none passed: a lap ahead then
        page.evaluate("startMenu()")


@pytest.mark.django_db(transaction=True)
def test_a_race_offers_every_checkpoint_it_passes_and_none_past_its_finish(page: Page, live_server):
    """(the maintainer, 2026-12-24) A race with a finish of its own offered the points past it too, where nobody is
    timed -- half of what the climb to Medeu offers. Every route here, from its line, a few metres past it and each of
    its points, to its line and each of them: offered is what the ride passes between its start's arch and its
    finish's -- in several laps, every point but those under the two."""
    _trainer_in_its_menu(page, live_server, lang="en")
    wrong = page.evaluate(
        """() => { const was = world, wrong = [];
          for (const r of ROUTES) {
            const { L } = startSpan(r), T = startTracks.get(r.id), points = routePoints(r);
            const marks = points.map(p => p.m);
            const near = (a, b) => Math.min(((a - b) % L + L) % L, ((b - a) % L + L) % L) < SAME_PLACE_M;
            for (const startM of [0, 40, ...marks]) for (const finishM of [null, ...marks]) {
              const S0 = COURSE_S0 + startM;
              const FIN = S0 + (finishM == null ? L - lineBack(T, S0) : rideLength(r, startM, finishM));
              world = { T, S0, FIN, endless: false };
              const between = points.filter(p => !near(p.m, startM) && !near(p.m, FIN - COURSE_S0));
              const once = between.filter(p => passesBetween([COURSE_S0 + p.m], S0, FIN).length > 0);
              for (const [laps, due] of [[1, once], [RACE_LAPS, between]]) {
                const offered = controlChoices(r, startM, finishM, laps).map(p => p.key).join();
                if (offered !== due.map(p => p.key).join()) wrong.push([r.id, laps, startM, finishM, offered]);
              }
            }
          }
          world = was; return wrong.slice(0, 5); }"""
    )
    assert wrong == [], wrong


@pytest.mark.django_db(transaction=True)
def test_a_race_ridden_passes_what_its_page_offered_and_nothing_more(page: Page, live_server):
    """(review) The ride's own finish, not one worked out here: from Flow Park the way to the Cosmostation and back is
    over at the start's line, short of a whole lap and of the park on the way back."""
    _trainer_in_its_menu(page, live_server, lang="en")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "kosmostantsiya")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "flow-park@there")
    offered = page.locator("#routeControlList input").evaluate_all("bs => bs.map(b => +b.value)")
    _ride(page, "race")
    passed = page.evaluate(
        """() => routePoints(world.route).filter(p => p.key !== 'flow-park@there'
            && passesBetween([COURSE_S0 + p.m], world.S0, world.FIN).length > 0).map(p => p.m)"""
    )
    assert offered and offered == passed


@pytest.mark.django_db(transaction=True)
def test_a_point_past_the_finish_is_an_event_s_race_s_alone_which_passes_it_on_the_laps_before(page: Page, live_server):
    """(the maintainer, 2026-12-24) A race with a finish of its own offers no point past it -- a tick there kept for
    another finish --; one gathered for the calendar, its event's categories riding several laps, offers and sends
    it."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "center")
    keys = ("hotel-kazakhstan", "palace-of-the-republic", "almaty-1000-years-arch", "almaty-museum-of-arts")
    hotel, palace, arch, museum = (_point(page, "center", key) for key in keys)
    tick = page.locator(f"#routeControlList input[value='{museum}']")
    tick.check()
    page.select_option("#finishAt", "point")
    page.select_option("#finishPoint", "kok-tobe-cable-car")
    offered = "[...document.querySelectorAll('#routeControlList input')].map(b => +b.value)"
    assert page.evaluate(offered) == [
        hotel,
        palace,
    ]  # the arch and the museum lie past the cable car, the race's finish
    expect(page.locator("#startSum")).not_to_contain_text(page.evaluate("t('sum.controls', { n: 1 })"))
    assert page.evaluate("mpRace({ start_in_s: 60 }).controls") == []
    # an organizer's race at a date and time, for the calendar: its event's categories ride several laps
    page.evaluate("Records.me = Object.assign({}, Records.me, { organizes: true })")
    page.select_option("#mpDelay", "at")
    page.fill("#mpDate", "")
    page.fill("#mpTime", "07:10")
    page.check("#mpEvent")
    assert page.evaluate(offered) == [hotel, palace, arch, museum]
    # the box leaves a date not typed yet, and its time, as they are: no day the page made up is gathered (review)
    assert page.evaluate("[$('#mpDate').value, $('#mpTime').value, mpWhen()]") == ["", "07:10", None]
    expect(tick).to_be_checked()
    assert page.evaluate("mpRace({ start_in_s: 60 }).controls") == [museum]
    page.uncheck("#mpEvent")
    assert page.evaluate(offered) == [hotel, palace]
    # another box pressed meanwhile leaves the museum's tick as it was, offered again with the finish at the line
    other = page.locator(f"#routeControlList input[value='{hotel}']")
    other.check()
    assert page.evaluate("mpRace({ start_in_s: 60 }).controls") == [hotel]
    page.select_option("#finishAt", "end")
    expect(tick).to_be_checked()
    assert page.evaluate("mpRace({ start_in_s: 60 }).controls") == [hotel, museum]
    other.uncheck()
    page.select_option("#finishAt", "point")
    # the member's own race is one lap, whatever is being gathered
    page.check("#mpEvent")
    assert _ride(page, "race")["controls"] == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["medeu", "kosmostantsiya", "kyrbaltabay-tuganbay"])
def test_a_race_on_a_road_ridden_there_and_back_says_where_it_ends_and_ends_there(page: Page, live_server, route: str):
    """(the maintainer, 2026-12-24) "The start and the finish under one arch: there, round, and back, no turn after": so
    it was, and the page said "on the lap's line" alone. Begun further on, a race is a whole lap, both turns ridden."""
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    hint = page.locator("#finishHint")
    say = "([key, m]) => t(key, m == null ? {} : { ride: kmWords(m) })"
    lap = page.evaluate(f"startSpan(ROUTES.find(r => r.id === '{route}')).L")
    _choose(page, route, start="km", start_km="3")
    expect(hint).to_have_text(page.evaluate(say, ["finish.bothTurns", lap]))
    # an organizer's race for the calendar: its event's categories ride several laps
    page.evaluate("Records.me = Object.assign({}, Records.me, { organizes: true })")
    page.select_option("#mpDelay", "at")
    page.check("#mpEvent")
    expect(hint).to_have_text(page.evaluate(say, ["finish.bothTurnsLaps", None]))
    _choose(page, route)
    expect(hint).to_have_text(page.evaluate(say, ["finish.backLaps", None]))
    page.uncheck("#mpEvent")
    # a race its member is linked to says it too, after its host's finish; a ride together, which ends nowhere, does not
    linked = """([kind, event, laps]) => { window.own = window.own || mpStartTarget; mpStartTarget = () => ({ id: 9,
        kind, event, route: routeSel, start_m: 0, finish_m: null, controls: [], me: laps ? { laps } : null,
        start_at: new Date().toISOString() }); renderStartSum(); }"""
    end = page.evaluate("t('finish.roomEnd')")
    organized = {"id": 1, "title": "Race"}
    page.evaluate(linked, ["race", organized, 3])
    expect(hint).to_have_text(end + " " + page.evaluate(say, ["finish.backLaps", None]))
    page.evaluate(linked, ["race", organized, None])  # no bib yet: how many laps is not known, and not guessed
    expect(hint).to_have_text(end)
    page.evaluate(linked, ["race", None, None])  # friends race one lap
    expect(hint).to_have_text(end + " " + page.evaluate("turnWords(ROUTES.find(r => r.id === routeSel), 0, 1)"))
    page.evaluate(linked, ["ride", None, None])
    expect(hint).to_have_text(end)
    page.evaluate("() => { mpStartTarget = own; renderStartSum(); }")
    words = hint.text_content()
    _ride(page, "race")
    ends = page.evaluate(
        """() => { const a = sampleAt(world.T, world.S0, {}), b = sampleAt(world.T, world.FIN, {});
            return [Math.hypot(a.x - b.x, a.z - b.z), a.tx * b.tx + a.tz * b.tz, world.FIN - world.S0]; }"""
    )
    assert ends[0] < 1 and ends[1] < -0.9 and lap - 100 < ends[2] < lap, ends  # under the start's arch, on the way back
    assert words == page.evaluate(say, ["finish.back", ends[2]])


@pytest.mark.django_db(transaction=True)
def test_a_race_round_a_loop_ends_on_its_line_and_a_free_ride_anywhere_says_no_more(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    line = page.evaluate("t('finish.line')")
    for mode, route in (("race", "center"), ("race", "granfondo"), ("free", "kyrbaltabay-tuganbay")):
        page.click(f"#modeSeg [data-mode='{mode}']")
        _choose(page, route)
        expect(page.locator("#finishHint")).to_have_text(line)


@pytest.mark.django_db(transaction=True)
def test_a_linked_ride_lists_its_host_s_checkpoints_and_no_other(page: Page, live_server):
    """(the maintainer, 2026-12-24) A ride or workout together, which times nobody, listed the route's points, all shut;
    a race with a checkpoint past its finish and no event left it out, and one on another route than the one chosen here
    listed this one's, the line over Start counting the host's (review)."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.click("#modeSeg [data-mode='race']")  # the member's own checkpoints are offered in it alone
    hotel, lift, museum = (
        _point(page, "center", key) for key in ("hotel-kazakhstan", "kok-tobe-cable-car", "almaty-museum-of-arts")
    )
    medeu = page.evaluate("routePoints(ROUTES.find(r => r.id === 'medeu'))[1].m")
    page.evaluate("pickRoute('center')")
    linked = """([kind, event, route, finish, controls]) => { mpStartTarget = () => ({ id: 9, kind, event, route,
        start_m: 0, finish_m: finish, controls, start_at: new Date().toISOString() }); renderStartSum(); }"""
    boxes = page.locator("#routeControlList input")
    for kind in ("ride", "plan", "race"):
        page.evaluate(linked, [kind, None, "center", None, []])
        expect(page.locator("#routeControls")).to_be_hidden()
    for kind, event, route, controls in (
        ("race", {"id": 5}, "center", [museum]),  # past its finish: passed on the laps before the last
        ("race", None, "center", [hotel, museum]),  # its event's form left unsent
        ("ride", None, "center", [hotel, 5000]),  # by an API client: at no point of the route too
        ("race", None, "medeu", [medeu]),
    ):
        page.evaluate(linked, [kind, event, route, lift, controls])
        expect(page.locator("#routeControls")).to_be_visible()
        assert boxes.evaluate_all("bs => bs.map(b => [+b.value, b.checked, b.disabled])") == [
            [m, True, True] for m in controls
        ]
        expect(page.locator("#startSum")).to_contain_text(page.evaluate(f"t('sum.controls', {{ n: {len(controls)} }})"))
    # the last one's sight is named as its own route knows it: on the route chosen here it is a bare kilometre
    named = page.evaluate("pointWords(routePoints(ROUTES.find(r => r.id === 'medeu'))[1])")
    expect(page.locator("#routeControlList")).to_have_text(named)
    page.evaluate(linked, ["ride", None, "center", None, [5000]])
    expect(page.locator("#routeControlList")).to_have_text(page.evaluate("kmWords(5000) + ' ' + t('u.km')"))


@pytest.mark.django_db(transaction=True)
def test_a_race_is_gathered_with_ten_checkpoints_at_most_however_many_ticks_are_kept(page: Page, live_server):
    """(review) The ticks of a finish not chosen now are kept beside those offered, so a route's may come to more than
    the ten a race together has: the site refuses more, and the race was not gathered."""
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "medeu")
    points = page.evaluate("controlChoices(ROUTES.find(r => r.id === 'medeu'), 0, null).map(p => p.m)")
    assert len(points) > 12
    page.evaluate("kept => { settings.controls = { medeu: kept }; renderStartSum(); }", points[:12])
    assert page.evaluate("mpRace({ start_in_s: 60 }).controls") == points[:10]
    # the other boxes go out at the tenth, and the plate says why (#786); where fewer are offered it has nothing to say
    expect(page.locator("#controlsMost")).to_be_visible()
    ticked = "[...document.querySelectorAll('#routeControlList input:checked')].map(b => +b.value)"
    assert page.evaluate(ticked) == points[:10]
    _choose(page, "center")
    assert 0 < page.locator("#routeControlList input").count() <= 10
    expect(page.locator("#controlsMost")).to_be_hidden()


# the ride's page on a phone, in the site's frame, and on a computer whose screen shows the list's end with block 3
_SCREENS = [(369, 499), (1240, 1300)]
# a race in the lobby at one checkpoint of Medeu's, the site not asked
_RACE = """
    MP.status = 'on'; MP.offset = 0; mpSchedule = () => {};
    const race = { id: 9, route: 'medeu', route_name: 'Medeu', host: { user_id: 2, name: 'Anna' }, kind: 'race',
        members: [], is_member: false, mode: 'group', start_m: 0, finish_m: null, wind_ms: 0, wind_from_deg: 0,
        controls: [routePoints(ROUTES.find(r => r.id === 'medeu'))[1].m],
        start_at: new Date(Date.now() + 1800e3).toISOString() };
    const rows = () => document.querySelectorAll('#routeControlList input').length;
"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", _SCREENS, ids=["phone", "computer"])
def test_what_is_pressed_under_the_checkpoints_stays_in_its_place_as_their_list_changes(page: Page, live_server, size):
    """(review) Of Medeu's points a race to a finish on the way offers some, an event's race all and a free ride none:
    with the list over it the calendar's box just pressed went off the screen, and a mode's button by the route's lines
    over it, which the mode changes too."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="ru")
    _choose(page, "medeu", at="km", km="5")
    page.evaluate("Records.me = Object.assign({}, Records.me, { organizes: true })")
    # the page's fonts in first: one come late moved what was pressed (review)
    page.evaluate("() => { document.body.offsetHeight; return document.fonts.ready.then(() => true); }")
    some, every = page.evaluate(
        "(r => [1, RACE_LAPS].map(laps => controlChoices(r, 0, 5000, laps).length))(ROUTES.find(r => r.id === 'medeu'))"
    )
    assert every > some + 9
    press = """([sel, value, block]) => {
        const el = document.querySelector(sel), top = () => el.getBoundingClientRect().top;
        el.scrollIntoView({ block });
        const was = top();
        if (value) { el.value = value; el.dispatchEvent(new Event('change')); } else el.click();
        return new Promise(done => setTimeout(() => done([Math.round(top() - was),
            document.querySelectorAll('#routeControlList input').length]), 100)); }"""
    presses = (
        ("#modeSeg [data-mode='race']", None, some),
        ("#mpDelay", "at", some),
        ("#mpEvent", None, every),
        ("#mpDelay", "300", some),
        ("#mpDelay", "at", every),
        ("#mpEvent", None, some),
        ("#modeSeg [data-mode='free']", None, 0),
    )
    # low on the screen, then high on it: a mode's button has the next section in sight under it, which the list moves
    for block, (control, value, listed) in itertools.product(("end", "start"), presses):
        moved, rows = page.evaluate(press, [control, value, block])
        assert rows == listed and abs(moved) <= 1, (block, control, value, moved, rows)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", _SCREENS, ids=["phone", "computer"])
def test_a_race_gathered_or_cancelled_keeps_group_rides_where_the_reader_has_them(page: Page, live_server, size):
    """(review) A race gathered puts its own checkpoints in the list, and cancelled the member's back: with Medeu's
    list over it the race's card went off the screen as it was gathered."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.add_style_tag(content="* { overflow-anchor: none !important; }")  # Safari before 27 holds no scroll by itself
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "medeu")
    seen = page.evaluate(
        "() => {"
        + _RACE
        + """
            const top = () => document.querySelector('#hMp').getBoundingClientRect().top, listed = rows();
            document.querySelector('#mpCreate').scrollIntoView({ block: 'end' });
            return [[Object.assign(race, { is_member: true, is_host: true })], []].map(groups => {
                const was = top(); MP.groups = groups; renderMP();
                return [rows(), Math.abs(top() - was) <= 1];  // a page scrolls by whole pixels, rows end anywhere
            }).concat([listed]);
        }"""
    )
    assert seen[2] > 12 and seen[:2] == [[1, True], [seen[2], True]]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", _SCREENS, ids=["phone", "computer"])
@pytest.mark.parametrize("mine", [False, True], ids=["other", "own"])
def test_a_race_s_link_opens_on_its_card_whatever_the_list_over_it(page: Page, live_server, size, mine):
    """(review) The page went to the race its link names, then put that race's one checkpoint in place of Medeu's points
    over it: the card was gone from the screen. A host's own, taller than a phone's screen, shows its head."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="ru", query="&group=9")
    page.add_style_tag(content="* { overflow-anchor: none !important; }")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "medeu")
    rows, card, view = page.evaluate(
        "mine => {"
        + _RACE
        + """
            MP.groups = [Object.assign(race, { is_member: mine, is_host: mine })]; renderMP();
            const box = el => (r => [Math.round(r.top), Math.round(r.bottom)])(el.getBoundingClientRect());
            return [rows(), box(document.querySelector('#mpGroups .linked')), box(document.querySelector('.setup'))];
        }""",
        mine,
    )
    assert rows == 1
    tall = card[1] - card[0] > view[1] - view[0]
    assert tall == (mine and size == _SCREENS[0])
    assert abs(card[0] - view[0]) <= 1 if tall else view[0] <= card[0] and card[1] <= view[1], (card, view)
