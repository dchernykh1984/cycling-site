"""A ride whose page is hidden -- another app over a full-screen browser (tmp/tasks.txt task 2; the maintainer,
2026-12-05: every ride): it rides on from a worker's ticks, its devices read, its track written, the site told where
its rider is, and pauses for no one."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# the page hidden or shown, as the browser says it
_SHOWN = """hidden => { Object.defineProperty(document, 'hidden', { value: hidden, configurable: true });
    document.dispatchEvent(new Event('visibilitychange')); }"""
# a tenth of a second at a time: the frames a page draws
_FRAMES = "n => { for (let i = 0; i < n; i++) drawFrame(100); }"


def _riding(page: Page) -> None:
    """A free ride on the Central loop under way, its rider at 200 W from the demo's slider."""
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { setDemo(200); phase = 'race'; cdT = -1; drawFrame(16); }")


@pytest.mark.django_db(transaction=True)
def test_a_ride_with_its_page_hidden_rides_on_and_pauses_for_no_one(page: Page, live_server):
    """Another app over the screen stopped the ride, its rider 30 s behind the group (tmp/tasks.txt task 2); a ride
    alone paused. Hidden, every ride goes on from the worker's ticks, no frame drawn; shown again, the frames take it
    on, the ticks stopped."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(_FRAMES, 30)
    before = page.evaluate("[raceT, me.s, me.track.length]")
    page.evaluate(_SHOWN, True)
    page.evaluate("takeTime(3000)")  # three seconds on the page's clock, no frame drawn
    page.wait_for_function(f"raceT > {before[0]} + 2.9", polling=50)
    after = page.evaluate("[raceT, me.s, me.track.length, paused, $('#pauseM').classList.contains('hidden')]")
    assert after[1] > before[1] + 3 and after[2] >= before[2] + 2, (before, after)  # ridden, and written
    assert after[3:] == [False, True], after  # no pause
    page.evaluate(_SHOWN, False)
    page.evaluate("takeTime(3000)")
    page.wait_for_timeout(400)  # a tick would have come by now
    assert page.evaluate("raceT") == pytest.approx(after[0], abs=0.01)  # the frames' now, none drawn yet


@pytest.mark.django_db(transaction=True)
def test_a_hidden_page_keeps_telling_the_site_where_its_rider_is(page: Page, live_server):
    """A hidden page's own timer comes once a minute after five: the others would see the rider stood grey. Its ticks
    ask the site as often as the page did."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(
        """() => { MP.status = 'on'; MP.offset = 0; window.asked = 0; mpSchedule = () => {};  // its own timer gone
            Site.post = async url => { if (url === '/presence') asked++;
                return { server_now: new Date().toISOString(), online: [], riders: [], groups: [] }; }; }"""
    )
    page.evaluate(_SHOWN, True)
    page.wait_for_function("asked >= 3", polling=100, timeout=10000)
    page.evaluate(_SHOWN, False)
