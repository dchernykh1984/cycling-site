"""Where each setting of the virtual ride's setup page stands (#786; the maintainer, 2027-01-02): in the section it is
about, what is changed rarely lower."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# the settings each section holds, top to bottom; what only a choice opens stands among them, hidden till then
_PLACES = {
    "fRoute": "routeWay startFrom startKm startPoint finishAt finishKm finishPoint windOn windFrom windMs",
    "fMode": "bots level",
    "fRider": "height mass hrmax",
    "fGraphics .cols": "view headlight lamps quality skyMode skyDate skyTime",
    "segWhose": "segOn segLaps",
}

# the width a dropdown has, and the one its longest choice asks for, the browser's own arrow in
_ROOM_AND_WORDS = """s => { const free = s.cloneNode(true); s.after(free);
  free.style.cssText = 'position:absolute;width:max-content;max-width:none;min-width:0';
  return [s, free].map(e => e.getBoundingClientRect().width); }"""


@pytest.mark.django_db(transaction=True)
def test_each_setting_stands_in_the_section_it_is_about(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    for section, settings in _PLACES.items():
        held = page.evaluate(
            "id => [...document.querySelectorAll(`#${id} :is(select, input)[id]`)].map(e => e.id)", section
        )
        assert held == settings.split(), section


@pytest.mark.django_db(transaction=True)
def test_group_rides_says_where_what_it_gathers_is_chosen(page: Page, live_server):
    """The button gathers what the mode is, a race only with "Race against rivals" chosen a section higher, and nothing
    by it said so: a line over it, in every mode."""
    _trainer_in_its_menu(page, live_server)
    for mode, button in (("free", "Gather a ride"), ("plan", "Gather a workout"), ("race", "Gather a race")):
        page.click(f"#modeSeg [data-mode='{mode}']")
        expect(page.locator("#mpCreate")).to_have_text(button)
        expect(page.locator("#mpKindHint + .mp-create")).to_be_visible()
        expect(page.locator("#mpKindHint")).to_have_text("A ride, a workout or a race is chosen in \u201cMode\u201d.")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_whose_workout_everyone_rides_is_read_whole_on_a_narrow_phone(page: Page, live_server, lang: str):
    """Naming its section, the choice ran past its dropdown on a phone: the line under it says which workout it is."""
    page.set_viewport_size({"width": 296, "height": 640})  # the ride's own page on the site on a 320 px phone
    _trainer_in_its_menu(page, live_server, lang)
    page.click("#modeSeg [data-mode='plan']")
    has, asks = page.locator("#mpPlanFor").evaluate(_ROOM_AND_WORDS)
    assert 0 < asks <= has, (asks, has)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_whose_power_erg_holds_is_read_whole_on_a_narrow_phone(page: Page, live_server, lang: str):
    """Named anew (#786), the choice ran past its dropdown in Kazakh inside the site on a 320 px phone."""
    page.set_viewport_size({"width": 296, "height": 640})
    _trainer_in_its_menu(page, live_server, lang)
    has, asks = page.locator("#ergBy").evaluate(_ROOM_AND_WORDS)
    assert 0 < asks <= has, (asks, has)


@pytest.mark.django_db(transaction=True)
def test_what_the_chosen_route_passes_stands_on_one_line_under_the_cards(page: Page, live_server):
    """In every card, the lists of sights pushed the start and the finish two screens down on a computer and four on a
    phone: one line under the cards names the chosen route and its sights, those told on the road."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('medeu')")
    line = page.locator("#routeSights")
    for card in range(page.locator("#routes .route").count()):
        page.locator("#routes .route").nth(card).click()
        route, words, told = page.evaluate(
            """() => { const r = ROUTES.find(x => x.id === routeSel), T = buildTrack(r);
                return [r.name, r.desc, nearLandmarks(T).filter(l => sightTold(T, l)).map(l => l.name)]; }"""
        )
        expect(page.locator("#routes .route[aria-pressed=true] .desc")).to_have_text(words)
        expect(line).to_have_text(f"{route}, on the way: {', '.join(told)}.")
    at = page.evaluate("['#routes', '#routeSights', '#startFrom'].map(s => $(s).getBoundingClientRect().top)")
    assert at == sorted(at), at


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [(369, 499), (1240, 1300)], ids=["phone", "computer"])
def test_the_way_round_just_chosen_stays_where_it_was_pressed(page: Page, live_server, size):
    """The two ways of a ring have words of their own on its card and its sights in another order under it, all over the
    choice of its way: that stays under the finger."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.add_style_tag(content="* { overflow-anchor: none !important; }")  # Safari before 27 holds no scroll by itself
    page.evaluate("() => { document.body.offsetHeight; return document.fonts.ready.then(() => true); }")
    moved = page.evaluate(
        """() => ROUTES.filter(r => r.both_ways).flatMap(r => { pickRoute(r.id);
            const way = $('#routeWay'), top = () => way.getBoundingClientRect().top;
            way.scrollIntoView({ block: 'center' });
            return ['reverse', 'forward'].map(value => { const was = top();
                way.value = value; way.dispatchEvent(new Event('change'));
                return [routeSel, Math.round(top() - was)]; }); })"""
    )
    assert len(moved) >= 14 and all(abs(by) <= 1 for _, by in moved), moved


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "columns"), [(390, 1), (834, 1), (1280, 2)], ids=["phone", "tablet", "computer"])
def test_a_race_s_checkpoints_stand_under_its_mode_in_two_columns_on_a_computer(
    page: Page, live_server, width: int, columns: int
):
    """Medeu's thirty-four stood in the route's section in one column, almost two screens of a computer: they read on
    into a second one there, down the road in each, every name whole and in its column."""
    page.set_viewport_size({"width": width, "height": 800})
    _trainer_in_its_menu(page, live_server, lang="kk")
    page.click("#modeSeg [data-mode='race']")
    page.evaluate("pickRoute('medeu')")
    at = page.evaluate(
        """() => { const box = e => e.getBoundingClientRect(), plate = box($('#routeControls'));
            const rows = [...$('#routeControlList').children].map(box);
            return { under: box($('#raceOpts')).bottom <= plate.top,
              held: $('#fMode').contains($('#routeControls')),
              lefts: rows.map(r => Math.round(r.left)),
              down: rows.every((r, i) => !i || r.left > rows[i - 1].left || r.top >= rows[i - 1].bottom - 1),
              out: rows.filter(r => r.right > plate.right || r.bottom > plate.bottom).length }; }"""
    )
    assert at["under"] and at["held"] and at["down"] and not at["out"], at
    assert len(set(at["lefts"])) == columns and at["lefts"] == sorted(at["lefts"]), at["lefts"]
