"""Where each setting of the virtual ride's setup page stands (#786; the maintainer, 2027-01-02): in the section it is
about, what is changed rarely lower."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# the settings each section holds, top to bottom; what only a choice opens stands among them, hidden till then
_PLACES = {
    "fRoute": "routeWay startFrom startKm startPoint finishAt finishKm finishPoint windOn windFrom windMs",
}


@pytest.mark.django_db(transaction=True)
def test_each_setting_stands_in_the_section_it_is_about(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    for section, settings in _PLACES.items():
        held = page.evaluate(
            "id => [...document.querySelectorAll(`#${id} :is(select, input)[id]`)].map(e => e.id)", section
        )
        assert held == settings.split(), section
