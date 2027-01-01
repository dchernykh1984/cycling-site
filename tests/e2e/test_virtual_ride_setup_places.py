"""Where each setting of the virtual ride's setup page stands (#786; the maintainer, 2027-01-02): in the section it is
about, what is changed rarely lower."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# the settings each section holds, top to bottom; what only a choice opens stands among them, hidden till then
_PLACES = {
    "fRoute": "routeWay startFrom startKm startPoint finishAt finishKm finishPoint windOn windFrom windMs",
    "fMode": "bots level",
    "fRider": "height mass hrmax",
    "fGraphics .cols": "view headlight lamps quality skyMode skyDate skyTime",
    "segWindow": "segOn segLaps",
}


@pytest.mark.django_db(transaction=True)
def test_each_setting_stands_in_the_section_it_is_about(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    for section, settings in _PLACES.items():
        held = page.evaluate(
            "id => [...document.querySelectorAll(`#${id} :is(select, input)[id]`)].map(e => e.id)", section
        )
        assert held == settings.split(), section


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
