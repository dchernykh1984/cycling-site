"""The power held (the maintainer, 2026-12-16): a lock beside the ride's power, as Zwift's Watt Lock -- in a ride free
or together, on a trainer that holds a power, pressed it has the trainer hold the power ridden, its last 3 s' average
in 5 W; - and + move it 5 W, and pressed again the trainer rides the road again. Races, time trials and workouts have
none."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a trainer that holds a power, all it is told kept; `ergo` false for one that holds none
_TRAINER = """([mode, ergo]) => {
    window.told = [];
    const trainer = { ctrl: true, ergRange: ergo ? [0, 2000] : null, status: 'online',
                      roles: new Set(['trainer', 'power']), powerV: 0, at: { p: 0 },
                      setPower: async w => { told.push(['power', w]); return true; },
                      setGrade: async g => { told.push(['grade', Math.round(g * 10) / 10]); return true; } };
    window.theTrainer = trainer; Sensors.trainer = () => trainer;
    settings.mode = mode; settings.bots = mode === 'race' ? 3 : 0; $('#bots').value = String(settings.bots);
    pickRoute('center'); startRace();
}"""


def _riding(page: Page, live_server, watts: int, mode: str = "free", ergo: bool = True) -> None:
    """A ride on the Central loop at the demo's power, under way for 5 s: the trainer's ERG taken (3 s of pedalling)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_TRAINER, [mode, ergo])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(f"() => {{ phase = 'race'; cdT = -1; demoP = {watts}; updateModeUI(); }}")
    _ride(page, 5)


def _ride(page: Page, seconds: int) -> None:
    page.evaluate(f"() => {{ for (let i = 0; i < {seconds * 10}; i++) drawFrame(100); }}")


def _told(page: Page):
    return page.evaluate("told[told.length - 1]")


@pytest.mark.django_db(transaction=True)
def test_the_lock_holds_the_power_ridden_moves_it_5_w_a_step_and_lets_go(page: Page, live_server):
    _riding(page, live_server, 203)
    lock = page.locator("#btnLock")
    expect(lock).to_have_attribute("aria-pressed", "false")
    expect(lock).to_have_attribute("aria-label", page.evaluate("t('lock.on')"))
    lock.click()
    _ride(page, 2)
    assert _told(page) == ["power", 205]  # 203 W over its last 3 s, in 5 W
    expect(lock).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#lockW")).to_have_text(page.evaluate("'205 ' + t('u.w')"))
    expect(lock).to_have_attribute("aria-label", page.evaluate("t('lock.held', { w: 205 })"))
    box = lock.bounding_box()
    assert box is not None
    page.locator("#lockUp").click()
    page.locator("#lockUp").click()
    page.locator("#lockDown").click()
    _ride(page, 2)
    assert _told(page) == ["power", 210]
    page.keyboard.press("-")
    _ride(page, 2)
    assert _told(page) == ["power", 205]
    # the lock stays under the finger: its steps appear either side of it (its middle where it was)
    held = lock.bounding_box()
    assert held is not None
    assert abs((held["x"] + held["width"] / 2) - (box["x"] + box["width"] / 2)) < 1, (box, held)
    lock.click()  # let go: the road's gradient again
    _ride(page, 2)
    assert _told(page)[0] == "grade", page.evaluate("told.slice(-3)")
    expect(page.locator("#lockUp")).to_be_hidden()
    expect(lock).to_have_attribute("aria-pressed", "false")


@pytest.mark.django_db(transaction=True)
def test_below_50_w_the_lock_asks_for_pedalling_and_holds_nothing(page: Page, live_server):
    _riding(page, live_server, 30)
    page.locator("#btnLock").click()
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('lock.low', { w: 50 })"))
    _ride(page, 2)
    assert page.evaluate("PowerLock.on") is False
    assert _told(page)[0] == "grade"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("mode", "ergo"), [("race", True), ("free", False)])
def test_no_lock_in_a_race_nor_on_a_trainer_that_holds_no_power(page: Page, live_server, mode, ergo):
    _riding(page, live_server, 200, mode, ergo)
    expect(page.locator("#lockRow")).to_be_hidden()
    page.keyboard.press("l")
    _ride(page, 2)
    assert page.evaluate("PowerLock.on") is False


@pytest.mark.django_db(transaction=True)
def test_l_locks_and_the_lock_goes_with_its_trainer_and_with_its_ride(page: Page, live_server):
    _riding(page, live_server, 180)
    page.keyboard.press("l")
    _ride(page, 2)
    assert _told(page) == ["power", 180]
    # the trainer gone from ERG -- another app took it -- lets the lock go
    page.evaluate("() => { theTrainer.ergRange = null; updateModeUI(); }")
    assert page.evaluate("PowerLock.on") is False
    expect(page.locator("#lockRow")).to_be_hidden()
    page.evaluate("() => { theTrainer.ergRange = [0, 2000]; updateModeUI(); }")
    page.keyboard.press("l")
    assert page.evaluate("PowerLock.on") is True
    page.evaluate("startMenu()")  # a ride left takes its lock with it
    assert page.evaluate("[PowerLock.on, PowerLock.seen.length]") == [False, 0]
