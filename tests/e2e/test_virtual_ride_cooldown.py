"""After the line: a ride together on a loop never ends by itself, and a race on a loop lets its riders cool down."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a ride or a race gathered on the page, its start a moment away
_GATHERED = """([kind, route, event]) => {
    const at = Date.now() + 500;
    groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, kind,
        race: event ? { event: { id: 3, title: { ru: 'Kubok', kk: 'Kubok', en: 'Cup' }, url: '/ru/calendar/3/' },
            mode: 'group', draftBetween: true, me: null } : null };
    routeSel = route; startRace();
}"""


def _riding(page: Page, kind: str, route: str, event: bool = False):
    page.evaluate(_GATHERED, [kind, route, event])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; raceT = 300; me.v = 10; }")


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_on_a_loop_laps_on_until_its_rider_ends_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    # past its line, and past it again: nothing ends, nothing is saved, the laps go on, each said
    after = page.evaluate(
        """() => { const lap = world.FIN - world.S0, said = [], sayLap = rideHooks.lap;
            rideHooks.lap = n => { said.push(n); sayLap(n); };
            me.s = world.FIN - .5; me.stats.dist = lap - .5; drawFrame(200);
            me.s = world.FIN + world.T.L - .5; me.stats.dist = 2 * lap - .5; drawFrame(200);
            rideHooks.lap = sayLap;
            return [phase, me.finishT, !!me.cooling, me.lap, Records.data.history.length, said]; }"""
    )
    assert after == ["race", None, False, 2, 0, [2, 3]], after
    # the lap's number stays on the screen though a sight by the line comes up as it is said
    said = page.evaluate(
        "() => { rideHooks.lap(4); rideHooks.sight({ name: 'Tower', side: 'right' }); return $('#toast').textContent; }"
    )
    assert said == page.evaluate("t('hud.lapToast', { n: 4 })"), said
    expect(page.locator("#resM")).to_be_hidden()
    # its rider ends it from the pause menu, and it is saved then, its whole distance in
    page.click("#btnPause")
    expect(page.locator("#pauseHint")).to_have_text(page.evaluate("t('pause.groupRideLoop')"))
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    saved = page.evaluate("() => [phase, Records.data.history.length, Records.data.history[0].dist]")
    assert saved[:2] == ["done", 1] and saved[2] > 13, saved


@pytest.mark.django_db(transaction=True)
def test_a_race_on_a_loop_is_over_at_its_line_and_its_rider_rides_on_to_cool_down(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", event=True)
    over = page.evaluate(
        """() => { me.s = world.FIN - .5; drawFrame(200);
            return [phase, me.finishT, !!me.cooling, Records.data.history.length]; }"""
    )
    assert over[0] == "race" and over[1] is not None and over[2:] == [True, 1], over
    # said plainly while the rider cools down, and in the results, which step aside for the cool-down
    banner = page.locator("#coolBanner")
    expect(banner).to_be_visible()
    expect(banner).to_have_text(page.evaluate("t('hud.raceOver')"))
    expect(page.locator("#resM")).to_be_visible()
    link = page.locator("#resEvent a")
    expect(link).to_have_attribute("href", "/en/calendar/3/")
    expect(link).to_have_text(page.evaluate("t('res.eventLink')"))
    page.click("#btnCool")
    expect(page.locator("#resM")).to_be_hidden()
    # the rider rides on at their own power, and nothing is finished or saved twice
    moved = page.evaluate(
        """() => { const s = me.s, t = me.finishT; for (let i = 0; i < 10; i++) drawFrame(200);
            me.s = world.FIN + world.T.L; drawFrame(200);
            return [me.s > s, me.finishT === t, Records.data.history.length, phase]; }"""
    )
    assert moved == [True, True, 1, "race"], moved
    expect(banner).to_be_visible()
    page.click("#btnPause")
    expect(page.locator("#pauseHint")).to_have_text(page.evaluate("t('pause.cool')"))
    expect(page.locator("#btnFinish")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_race_from_one_place_to_another_is_over_at_its_finish_as_before(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "farabi")
    over = page.evaluate("() => { me.s = world.FIN - .5; drawFrame(200); return [phase, !!me.cooling]; }")
    assert over == ["done", False], over
    expect(page.locator("#coolBanner")).to_be_hidden()
    expect(page.locator("#btnCool")).to_be_hidden()
    expect(page.locator("#resEvent")).to_be_hidden()
