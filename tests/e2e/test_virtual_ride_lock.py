"""The power held (the maintainer, 2026-12-16): a lock under the ride's power -- in a ride free or together, on a
trainer that holds a power, pressed it has the trainer hold the power ridden, its last 3 s' average in 5 W from 20 W
within what the trainer holds; - and + move it 5 W, and pressed again the trainer rides the road again. In a workout it
is the workout's ERG, shut at every start. Races, time trials and a ride's countdown have none; it waits through a
trainer's dropout."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _trainer_in_its_menu

# a trainer that holds a power, all it is told kept; `ergo` its range of watts, or none for one that holds no power
_TRAINER = """([mode, ergo]) => {
    window.told = [];
    const trainer = { ctrl: true, ergRange: ergo, status: 'online', roles: new Set(['trainer', 'power']),
                      powerV: 0, at: { p: 0 }, setPower: async w => { told.push(['power', w]); return true; },
                      setGrade: async g => { told.push(['grade', Math.round(g * 10) / 10]); return true; } };
    window.theTrainer = trainer; Sensors.trainer = () => trainer;
    settings.mode = mode; settings.bots = mode === 'race' ? 3 : 0; $('#bots').value = String(settings.bots);
    pickRoute('center'); startRace();
}"""


def _riding(page: Page, live_server, watts: int, mode: str = "free", ergo=(0, 2000)) -> None:
    """A ride on the Central loop at the demo's power, under way for 5 s: the trainer's ERG taken (3 s of pedalling)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_TRAINER, [mode, list(ergo) if ergo else None])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("updateModeUI()")
    expect(page.locator("#lockRow")).to_be_hidden()  # a countdown keeps no power to hold yet
    page.evaluate(f"() => {{ phase = 'race'; cdT = -1; demoP = {watts}; updateModeUI(); }}")
    _ride(page, 5)


def _ride(page: Page, seconds: int) -> None:
    # frames of half a second: each one draws the scene, in software on a runner, and a test of a hundred of them
    # kept the page from answering a click for a minute under load
    page.evaluate(f"() => {{ for (let i = 0; i < {seconds * 2}; i++) drawFrame(500); }}")


def _told(page: Page):
    return page.evaluate("told[told.length - 1]")


@pytest.mark.django_db(transaction=True)
def test_the_lock_holds_the_power_ridden_moves_it_5_w_a_step_and_lets_go(page: Page, live_server):
    _riding(page, live_server, 203)
    lock = page.locator("#btnLock")
    expect(lock).to_have_attribute("aria-pressed", "false")
    expect(lock).to_have_attribute("aria-label", page.evaluate("t('lock.on')"))
    box = lock.bounding_box()
    assert box is not None
    lock.click()
    _ride(page, 2)
    assert _told(page) == ["power", 205]  # 203 W over its last 3 s, in 5 W
    expect(lock).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#lockW")).to_have_text(page.evaluate("'205 ' + t('u.w')"))
    # the words on it first, then what it does; aria-pressed says it holds
    expect(lock).to_have_attribute("aria-label", page.evaluate("'205 ' + t('u.w') + ', ' + t('lock.on')"))
    page.locator("#lockUp").click()
    page.locator("#lockUp").click()
    page.locator("#lockDown").click()
    _ride(page, 2)
    assert _told(page) == ["power", 210]
    page.keyboard.press("-")
    page.keyboard.press("ControlOrMeta+=")  # the browser's zoom, not the lock's step
    _ride(page, 2)
    assert _told(page) == ["power", 205]
    # the lock stays under the finger: its steps appear either side of it, its middle where it was
    held = lock.bounding_box()
    assert held is not None
    assert abs((held["x"] + held["width"] / 2) - (box["x"] + box["width"] / 2)) < 1, (box, held)
    lock.click()  # let go: the road's gradient again
    _ride(page, 2)
    assert _told(page)[0] == "grade", page.evaluate("told.slice(-3)")
    expect(page.locator("#lockUp")).to_be_hidden()
    expect(lock).to_have_attribute("aria-pressed", "false")


@pytest.mark.django_db(transaction=True)
def test_below_20_w_the_lock_asks_for_pedalling_a_child_s_40_w_it_holds_and_above_its_trainer_the_trainer_s_most(
    page: Page, live_server
):
    """From 20 W, not 50: a child rides at some 40 W, and the lock is a child's too (the maintainer, 2026-12-16)."""
    _riding(page, live_server, 15)
    page.locator("#btnLock").click()
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('lock.low', { w: 20 })"))
    _ride(page, 2)
    assert page.evaluate("PowerLock.on") is False
    assert _told(page)[0] == "grade"
    page.evaluate("() => { demoP = 42; updateModeUI(); }")
    _ride(page, 4)
    page.locator("#btnLock").click()
    _ride(page, 2)
    assert _told(page) == ["power", 40]
    for _ in range(5):
        page.keyboard.press("-")
    _ride(page, 2)
    assert _told(page) == ["power", 20]  # and no lower
    page.locator("#btnLock").click()
    # a trainer that holds 1200 W at most, ridden at 1300 W: it holds 1200, and + goes no higher
    page.evaluate("() => { theTrainer.ergRange = [0, 1200]; demoP = 1300; updateModeUI(); }")
    _ride(page, 4)
    page.locator("#btnLock").click()
    page.locator("#lockUp").click()
    _ride(page, 2)
    assert _told(page) == ["power", 1200]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("mode", "ergo"), [("race", (0, 2000)), ("free", None)])
def test_no_lock_in_a_race_nor_on_a_trainer_that_holds_no_power(page: Page, live_server, mode, ergo):
    _riding(page, live_server, 200, mode, ergo)
    expect(page.locator("#lockRow")).to_be_hidden()
    page.keyboard.press("e")
    _ride(page, 2)
    assert page.evaluate("PowerLock.on") is False


@pytest.mark.django_db(transaction=True)
def test_e_locks_the_lock_waits_through_a_dropout_and_goes_with_a_trainer_that_holds_no_power(page: Page, live_server):
    _riding(page, live_server, 180)
    page.keyboard.press("e")  # L is the app's headlight
    _ride(page, 2)
    assert _told(page) == ["power", 180]
    # a dropout (bluetooth.js onDisc): the lock waits, shown, and the trainer back is told the power again
    page.evaluate("() => { theTrainer.status = 'reconnecting'; theTrainer.ctrl = false; updateModeUI(); }")
    assert page.evaluate("PowerLock.on") is True
    expect(page.locator("#lockRow")).to_be_visible()
    page.evaluate(
        "() => { theTrainer.status = 'online'; theTrainer.ctrl = true; Trainer.sent = Trainer.held = null;"
        " told.length = 0; updateModeUI(); }"
    )
    _ride(page, 2)
    assert _told(page) == ["power", 180]
    # back holding no power -- another app took it: the lock lets go and says so
    page.evaluate("() => { theTrainer.ergRange = null; updateModeUI(); }")
    assert page.evaluate("PowerLock.on") is False
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('lock.lost')"))
    expect(page.locator("#lockRow")).to_be_hidden()
    page.evaluate("() => { theTrainer.ergRange = [0, 2000]; updateModeUI(); }")
    page.keyboard.press("e")
    assert page.evaluate("PowerLock.on") is True
    page.evaluate("startMenu()")  # a ride left takes its lock with it
    assert page.evaluate("[PowerLock.on, PowerLock.seen.length]") == [False, 0]


@pytest.mark.django_db(transaction=True)
def test_on_a_320_px_phone_the_lock_and_its_steps_fit_under_the_plates_in_kazakh(page: Page, live_server):
    """In the power's plate the steps ran 17 px off a 320 px phone, its words under the + (review, 2026-12-16)."""
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang="kk")
    page.evaluate(_TRAINER, ["free", [0, 2000]])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        "() => { phase = 'race'; cdT = -1; demoP = 1205; $('#hrBox').classList.remove('hidden'); updateModeUI(); }"
    )
    _ride(page, 4)
    page.locator("#btnLock").click()
    width = _PHONE_FRAME["width"]
    down, lock, up = (page.locator(sel).bounding_box() for sel in ("#lockDown", "#btnLock", "#lockUp"))
    assert down is not None and lock is not None and up is not None
    assert down["x"] >= 0 and up["x"] + up["width"] <= width, (down, lock, up)
    assert down["x"] + down["width"] <= lock["x"] and lock["x"] + lock["width"] <= up["x"], (down, lock, up)
    # the power held whole on its button: no word under its neighbour
    assert page.evaluate("(() => { const b = $('#btnLock'); return b.scrollWidth <= b.clientWidth; })()")


@pytest.mark.django_db(transaction=True)
def test_the_power_held_is_the_last_seconds_by_their_time_not_by_their_frames(page: Page, live_server):
    """2 s at 100 W in frames of 250 ms, then 1 s at 300 W in frames of 50 ms: some 167 W by their time, some 243 W by
    their frames (review, 2026-12-16)."""
    _riding(page, live_server, 100)
    page.evaluate(
        "() => { for (let i = 0; i < 8; i++) drawFrame(250); demoP = 300; for (let i = 0; i < 20; i++) drawFrame(50); }"
    )
    page.locator("#btnLock").click()
    _ride(page, 1)
    told = _told(page)
    assert told[0] == "power" and 150 <= told[1] <= 170, told


@pytest.mark.django_db(transaction=True)
def test_the_lock_stands_in_a_ride_together_and_not_in_a_group_race_nor_a_time_trial(page: Page, live_server):
    _riding(page, live_server, 200)
    kinds = page.evaluate(
        """() => {
            const seen = {};
            const kinds = [['together', { kind: 'ride' }], ['race', { kind: 'race', race: { mode: 'group' } }],
                           ['itt', { kind: 'race', race: { mode: 'itt' } }]];
            for (const [name, ride] of kinds) {
                groupRide = ride; seen[name] = PowerLock.where();
            }
            groupRide = null;
            return seen;
        }"""
    )
    assert kinds == {"together": True, "race": False, "itt": False}


# a workout of one 200 W step, on a trainer that holds a power, all it is told kept
_WORKOUT = """() => {
    window.told = [];
    const trainer = { ctrl: true, ergRange: [0, 2000], status: 'online', roles: new Set(['trainer', 'power']),
                      powerV: 0, at: { p: 0 }, setPower: async w => { told.push(['power', w]); return true; },
                      setGrade: async g => { told.push(['grade', Math.round(g * 10) / 10]); return true; } };
    Sensors.trainer = () => trainer;
    Records.me = { authenticated: true, intervals_connected: true };
    settings.mode = 'plan'; settings.planIcu = 9;
    Icu.plan = { name: 'Steady', ftp: 250, cues: [], steps: [{ min: 30, w: 200, w2: 200, cad: null }] };
    startRace();
}"""


def _workout(page: Page) -> None:
    page.evaluate(_WORKOUT)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("updateModeUI()")


@pytest.mark.django_db(transaction=True)
def test_a_workout_starts_its_lock_shut_the_trainer_holding_its_steps_and_open_on_the_road(page: Page, live_server):
    """The workout's ERG is the lock (the maintainer, 2026-12-16): shut at every workout's start, whatever the last
    one ended with; open, the rider holds the step's power and the trainer rides the road's grade."""
    _trainer_in_its_menu(page, live_server)
    _workout(page)
    lock = page.locator("#btnLock")
    expect(lock).to_have_attribute("aria-pressed", "true")  # shut from its countdown
    expect(lock).to_have_attribute("aria-label", page.evaluate("t('lock.plan')"))
    expect(page.locator("#lockUp")).to_be_hidden()  # the steps set the power, not - and +
    page.evaluate("() => { phase = 'race'; cdT = -1; }")
    _ride(page, 5)
    assert _told(page) == ["power", 200]
    lock.click()
    _ride(page, 2)
    assert _told(page)[0] == "grade", page.evaluate("told.slice(-3)")
    expect(lock).to_have_attribute("aria-pressed", "false")
    page.evaluate("startMenu()")
    _workout(page)  # the next workout: shut again
    expect(lock).to_have_attribute("aria-pressed", "true")
