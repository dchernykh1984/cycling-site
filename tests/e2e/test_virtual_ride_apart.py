"""A route's surroundings kept out of its map's file (js/maps.js "apart"): fetched as a ride on it starts, once; the
ride goes on without them where their file does not come, and the next start asks again."""

import re

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import came_to_its_menu

FILE = re.compile(r"/virtual-ride/maps/almaty/apart-test\.js$")
# a short loop of its own on Almaty's map, whose houses its own file brings
ROUTE = """() => {
  const at = k => [43.24 + .006 * Math.sin(k / 12 * Math.PI), 76.95 + .008 * Math.cos(k / 12 * Math.PI), 800];
  ROUTES.push({ id: 'apart-test', city: 'almaty', name: 'apart', names: { en: 'apart' }, desc: '', loop: true,
    width: 8, lanes: 2, scenery: 'steppe', apart: true, pts: Array.from({ length: 24 }, (_, k) => at(k)) });
}"""
HOUSES = """addSurroundings("apart-test",
  {"buildings": [{"h": 9, "pts": [[43.24, 76.95], [43.2402, 76.95], [43.2402, 76.9503]]}]});"""
START = "() => { routeSel = 'apart-test'; startRace(); }"
RIDING = "() => phase === 'countdown' && world && world.route.id === 'apart-test'"


def _opened(page: Page, live_server) -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof startRace === 'function'")
    came_to_its_menu(page)
    page.evaluate(ROUTE)


@pytest.mark.django_db(transaction=True)
def test_a_route_s_surroundings_come_as_its_ride_starts_and_once(page: Page, live_server):
    asked = []

    def serve(route):
        asked.append(route.request.url)
        if len(asked) == 1:  # the first time the network fails, the second the file comes
            route.abort()
        else:
            route.fulfill(body=HOUSES, content_type="text/javascript")

    page.route(FILE, serve)
    _opened(page, live_server)
    assert not asked  # opening the page fetches none of it
    page.evaluate(START)
    page.wait_for_function(RIDING)
    assert page.evaluate("() => [world.bare, !!world.route.buildings]") == [True, False]  # it rides without them
    page.wait_for_function("() => /did not load/.test(document.querySelector('#toast').textContent)")
    # its file is not named on the loading screen, over the world being built
    assert "apart-test" not in page.evaluate("document.querySelector('#loading').textContent")
    page.evaluate("() => { phase = 'menu'; }")
    page.evaluate(START)
    page.wait_for_function(RIDING)
    assert page.evaluate("() => [world.bare, world.route.buildings.length]") == [False, 1]  # built anew with them
    page.evaluate("() => { phase = 'menu'; }")
    page.evaluate(START)
    page.wait_for_function(RIDING)
    assert len(asked) == 2  # there already: not fetched again


@pytest.mark.django_db(transaction=True)
def test_a_start_that_waits_for_its_surroundings_is_called_off_by_a_later_one(page: Page, live_server):
    """A race entered while a start alone still waited for its route's file was lost as the file came: the rider was put
    back on the first route's line (review)."""
    held = []
    page.route(FILE, lambda route: held.append(route))
    _opened(page, live_server)
    page.evaluate(START)
    while not held:
        page.wait_for_timeout(50)
    page.evaluate("() => { routeSel = 'oldtown'; startRace(); }")
    page.wait_for_function("() => phase === 'countdown' && world && world.route.id === 'oldtown'")
    page.evaluate("() => { me.s += 300; }")
    held[0].fulfill(body=HOUSES, content_type="text/javascript")
    page.wait_for_function("() => ROUTES.find(r => r.id === 'apart-test').buildings")
    page.wait_for_timeout(200)
    assert page.evaluate("() => [world.route.id, me.s > world.S0 + 299]") == ["oldtown", True]
