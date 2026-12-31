"""The power held (the maintainer, 2026-12-16): the power's whole plate is a lock -- in a ride free or together, on a
trainer that holds a power, pressed anywhere it has the trainer hold the power ridden, its last 3 s' average in 5 W from
20 W within what the trainer holds; under the plate then the power held, - and + either side moving it 5 W, and
pressed again the trainer rides the road again. In a workout it is the workout's ERG, shut at every start. Races, time
trials and a ride's countdown have none; it waits through a trainer's dropout."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _trainer_in_its_menu

# a trainer that holds a power, all it is told kept; `ergo` its range of watts, or none for one that holds no power
_TRAINER = """([mode, ergo]) => {
    window.told = [];
    const trainer = { name: 'KICKR', ctrl: true, ergRange: ergo, status: 'online', roles: new Set(['trainer', 'power']),
                      powerV: 0, at: { p: 0 }, setPower: async w => { told.push(['power', w]); return true; },
                      setGrade: async g => { told.push(['grade', Math.round(g * 10) / 10]); return true; } };
    window.theTrainer = trainer; Sensors.trainer = () => trainer;
    settings.mode = mode; settings.bots = mode === 'race' ? 3 : 0; $('#bots').value = String(settings.bots);
    pickRoute('center'); startRace();
}"""


def _riding(page: Page, live_server, watts: int, mode: str = "free", ergo=(0, 2000)) -> None:
    """A ride on the Central loop at the demo's power, under way for 5 s: the trainer's ERG taken (3 s of pedalling)."""
    _trainer_in_its_menu(page, live_server)
    # each word the ride says, kept: a free ride's own, 5 s on, took the place of the one a test reads on a slow runner
    page.evaluate(
        """() => { window.said = []; const say = toast;
            toast = (words, ...how) => { said.push(words); say(words, ...how); }; }"""
    )
    page.evaluate(_TRAINER, [mode, list(ergo) if ergo else None])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("updateModeUI()")
    expect(page.locator("#btnLock")).to_be_hidden()  # a countdown keeps no power to hold yet
    page.evaluate(f"window.countdownFigures = {_FIGURES}")
    page.evaluate(f"() => {{ phase = 'race'; cdT = -1; demoP = {watts}; updateModeUI(); }}")
    _ride(page, 5)


def _ride(page: Page, seconds: int) -> None:
    # frames of half a second: each one draws the scene, in software on a runner, and a test of a hundred of them
    # kept the page from answering a click for a minute under load
    page.evaluate(f"() => {{ for (let i = 0; i < {seconds * 2}; i++) drawFrame(500); }}")


def _told(page: Page):
    return page.evaluate("told[told.length - 1]")


# where the power's figures stand in its plate: their room, whatever the figures
_FIGURES = "(() => { const r = $('.pbox .fig').getBoundingClientRect(); return r.left + ' ' + r.width; })()"


# the lock over the whole of the power's plate, its sign at the right clear of the figures and as tall as they are
_ON_THE_PLATE = """(() => {
    const b = $('#btnLock').getBoundingClientRect(), p = $('.pbox').getBoundingClientRect(),
          sign = $('.pbox .lki').getBoundingClientRect(), v = $('#vPower').getBoundingClientRect();
    return Math.abs(b.left - p.left) < 1 && Math.abs(b.right - p.right) < 1 && Math.abs(b.top - p.top) < 1
        && Math.abs(b.bottom - p.bottom) < 1 && sign.left >= v.right && sign.height >= v.height;
})()"""


@pytest.mark.django_db(transaction=True)
def test_the_power_s_plate_is_its_lock_holds_the_power_ridden_moves_it_5_w_a_step_and_lets_go(page: Page, live_server):
    _riding(page, live_server, 203)
    lock = page.locator("#btnLock")
    expect(lock).to_have_attribute("aria-pressed", "false")
    expect(lock).to_have_attribute("aria-label", page.evaluate("t('lock.on')"))
    # the whole plate: its small sign by the unit was too small to hit while riding (the maintainer, 2026-12-16); the
    # figures kept its room from the countdown, nothing moved when it showed
    assert page.evaluate(_ON_THE_PLATE)
    assert page.evaluate(f"{_FIGURES} === window.countdownFigures")
    box = lock.bounding_box()
    assert box is not None
    page.mouse.click(box["x"] + 12, box["y"] + box["height"] / 2)  # on the figures, far from the sign
    _ride(page, 2)
    assert _told(page) == ["power", 205]  # 203 W over its last 3 s, in 5 W
    # the pointer resting on the plate after its press: the sign keeps its green (review, 2026-12-17)
    assert page.evaluate("getComputedStyle($('.pbox .lki')).backgroundColor") == "rgb(143, 209, 158)"
    expect(lock).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#lockW")).to_have_text(page.evaluate("'205 ' + t('u.w')"))
    expect(lock).to_have_attribute("aria-label", page.evaluate("t('lock.on')"))  # aria-pressed says it holds
    # the power held and its steps in a line under the plate, their middle under its middle
    mid = page.evaluate(
        """() => { const p = $('.pbox').getBoundingClientRect(), d = $('#lockDown').getBoundingClientRect(),
                          u = $('#lockUp').getBoundingClientRect();
                   return [p.left + p.width / 2, (d.left + u.right) / 2, d.top - p.bottom]; }"""
    )
    assert abs(mid[0] - mid[1]) < 1 and mid[2] > 0, mid
    page.locator("#lockUp").click()
    page.locator("#lockUp").click()
    page.locator("#lockDown").click()
    _ride(page, 2)
    assert _told(page) == ["power", 210]
    page.keyboard.press("-")
    page.keyboard.press("ControlOrMeta+=")  # the browser's zoom, not the lock's step
    _ride(page, 2)
    assert _told(page) == ["power", 205]
    # its colour how the trainer keeps 205 W, as a workout's figures against their target (the maintainer, 2026-12-17):
    # within 5 %, 10 %, past them
    plate = page.locator(".pbox")
    for watts, kept in ((203, "act-ok"), (222, "act-near"), (260, "act-off"), (205, "act-ok")):
        page.evaluate(f"() => {{ demoP = {watts}; updateModeUI(); }}")
        _ride(page, 1)
        expect(plate).to_have_attribute("data-hold", kept)
    # stopped, the trainer lets go: grey, not red -- it holds nothing; pedalling again, green once it takes the power
    # back (review, 2026-12-17)
    page.evaluate("() => { demoP = 0; updateModeUI(); }")
    _ride(page, 3)
    expect(plate).to_have_attribute("data-hold", "")
    page.evaluate("() => { demoP = 205; updateModeUI(); }")
    _ride(page, 4)
    expect(plate).to_have_attribute("data-hold", "act-ok")
    # the lock stays under the finger: the power held appears under it, the plate where it was
    held = lock.bounding_box()
    assert held is not None
    assert abs((held["x"] + held["width"] / 2) - (box["x"] + box["width"] / 2)) < 1, (box, held)
    lock.click()  # let go: the road's gradient again
    _ride(page, 2)
    assert _told(page)[0] == "grade", page.evaluate("told.slice(-3)")
    expect(page.locator("#lockRow")).to_be_hidden()
    expect(lock).to_have_attribute("aria-pressed", "false")
    expect(plate).to_have_attribute("data-hold", "")  # grey, as the plates beside it


@pytest.mark.django_db(transaction=True)
def test_below_20_w_the_lock_asks_for_pedalling_a_child_s_40_w_it_holds_and_above_its_trainer_the_trainer_s_most(
    page: Page, live_server
):
    """From 20 W, not 50: a child rides at some 40 W, and the lock is a child's too (the maintainer, 2026-12-16)."""
    _riding(page, live_server, 15)
    page.locator("#btnLock").click()
    assert page.evaluate("said.includes(t('lock.low', { w: 20 }))")
    _ride(page, 2)
    assert page.evaluate("PowerLock.on") is False
    assert _told(page)[0] == "grade"
    page.evaluate("() => { demoP = 42; updateModeUI(); }")
    _ride(page, 4)
    page.locator("#btnLock").click()
    _ride(page, 2)
    assert _told(page) == ["power", 40]
    # coloured within 5 W and 10 W of it, not 2 W and 4 W: a reading jumps more than that (the maintainer, 2026-12-17)
    for watts, kept in ((44, "act-ok"), (48, "act-near"), (52, "act-off"), (40, "act-ok")):
        page.evaluate(f"() => {{ demoP = {watts}; updateModeUI(); }}")
        _ride(page, 1)
        expect(page.locator(".pbox")).to_have_attribute("data-hold", kept)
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
    expect(page.locator("#btnLock")).to_be_hidden()
    # no room kept for it: the figures in the plate's middle
    assert "lockable" not in (page.locator(".pbox").get_attribute("class") or "")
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
    expect(page.locator("#btnLock")).to_be_visible()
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
    assert page.evaluate("said.includes(t('lock.lost'))")
    expect(page.locator("#btnLock")).to_be_hidden()
    expect(page.locator("#lockRow")).to_be_hidden()
    page.evaluate("() => { theTrainer.ergRange = [0, 2000]; updateModeUI(); }")
    page.keyboard.press("e")
    assert page.evaluate("PowerLock.on") is True
    page.evaluate("startMenu()")  # a ride left takes its lock with it
    assert page.evaluate("[PowerLock.on, PowerLock.seen.length]") == [False, 0]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("size", "watts"), [(_PHONE_FRAME, 205), ({"width": 360, "height": 740}, 1205)])
def test_on_a_phone_in_kazakh_the_plate_holds_its_lock_beside_its_figures_and_the_power_held_its_line_under_it(
    page: Page, live_server, size, watts
):
    """In the power's plate the steps ran 17 px off a phone, its words under the + (review, 2026-12-16): the plate is
    the lock, wider for its sign, the sign clear of the figures, every plate's figures within it and the plate no
    taller for it; the power held and its steps a line under it, on the screen."""
    page.set_viewport_size(size)
    _trainer_in_its_menu(page, live_server, lang="kk")
    page.evaluate(_TRAINER, ["free", [0, 2000]])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(f"() => {{ phase = 'race'; cdT = -1; demoP = {watts}; updateModeUI(); }}")
    _ride(page, 4)
    fit = page.evaluate(
        """() => {
            $('#hrBox').classList.remove('hidden');  // three plates, the heart rate's too
            const plate = $('.pbox'), tall = plate.getBoundingClientRect().height;
            plate.classList.remove('lockable'); const bare = plate.getBoundingClientRect().height;
            plate.classList.add('lockable');
            const within = [...document.querySelectorAll('.reads > .panel:not(.hidden)')].every(p => {
                const r = p.getBoundingClientRect();
                return [...p.querySelectorAll('.rv b, .rv span')].every(e => { const q = e.getBoundingClientRect();
                    return q.left >= r.left && q.right <= r.right; }); });
            return { lock: ON_THE_PLATE, still: tall === bare, within };
        }""".replace("ON_THE_PLATE", _ON_THE_PLATE)
    )
    assert fit == {"lock": True, "still": True, "within": True}, fit
    page.locator("#btnLock").click()
    width = size["width"]
    down, held, up = (page.locator(sel).bounding_box() for sel in ("#lockDown", "#lockW", "#lockUp"))
    plate = page.locator(".pbox").bounding_box()
    assert down is not None and held is not None and up is not None and plate is not None
    assert down["x"] >= 0 and up["x"] + up["width"] <= width, (down, held, up)
    assert down["x"] + down["width"] <= held["x"] and held["x"] + held["width"] <= up["x"], (down, held, up)
    assert down["y"] >= plate["y"] + plate["height"], (plate, down)
    # the power held whole: no word under its neighbour
    assert page.evaluate("(() => { const b = $('#lockW'); return b.scrollWidth <= b.clientWidth; })()")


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
    expect(page.locator("#lockRow")).to_be_hidden()  # the steps set the power, not - and +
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


@pytest.mark.django_db(transaction=True)
def test_on_a_320_x_568_phone_a_workout_s_words_keep_clear_of_the_step_s_box(page: Page, live_server):
    """With the lock a line of its own under the plates, the words its press said lay over the step's box for their
    seconds (review, 2026-12-16); the lock the power's plate, they keep clear of it."""
    page.set_viewport_size({"width": 320, "height": 568})
    _trainer_in_its_menu(page, live_server, lang="kk")
    _workout(page)
    page.evaluate("() => { phase = 'race'; cdT = -1; updateModeUI(); }")
    _ride(page, 3)
    page.locator("#btnLock").click()
    clear = page.evaluate(
        """() => { const a = $('#toast').getBoundingClientRect(), box = $('#target').getBoundingClientRect();
                   return $('#toast').textContent === t('erg.off') && (a.top >= box.bottom || a.bottom <= box.top); }"""
    )
    assert clear


@pytest.mark.django_db(transaction=True)
def test_a_trainer_that_holds_no_power_shows_no_lock_when_it_drops_out(page: Page, live_server):
    """Its every dropout showed a lock it never had, the plates moving for it (review, 2026-12-17)."""
    _riding(page, live_server, 180, ergo=None)
    figures = page.evaluate(_FIGURES)
    page.evaluate("() => { theTrainer.status = 'reconnecting'; theTrainer.ctrl = false; updateModeUI(); }")
    expect(page.locator("#btnLock")).to_be_hidden()
    assert page.evaluate(_FIGURES) == figures
    assert "lockable" not in (page.locator(".pbox").get_attribute("class") or "")


@pytest.mark.django_db(transaction=True)
def test_a_press_while_the_trainer_is_away_says_so(page: Page, live_server):
    """A press was lost without a word while the trainer reconnected (review, 2026-12-17)."""
    _riding(page, live_server, 180)
    page.evaluate("() => { theTrainer.status = 'reconnecting'; theTrainer.ctrl = false; updateModeUI(); }")
    page.locator("#btnLock").click()
    assert page.evaluate("said.includes(t('dev.lost', { name: theTrainer.name }))")
    assert page.evaluate("PowerLock.on") is False


@pytest.mark.django_db(transaction=True)
def test_a_double_click_on_the_plate_presses_its_lock_once(page: Page, live_server):
    """In the app a double click on the plate locked and let go at once (review, 2026-12-17)."""
    _riding(page, live_server, 180)
    page.locator("#btnLock").dblclick()
    _ride(page, 2)
    assert page.evaluate("PowerLock.on") is True  # pressed twice, it would have let go


@pytest.mark.django_db(transaction=True)
def test_a_workout_s_lock_is_coloured_by_the_worse_of_its_step_s_power_and_cadence(page: Page, live_server):
    """(the maintainer, 2026-12-17) green, yellow or red as the figures against the step's power and its cadence; no
    cadence read counts for nothing -- it kept the plate red through the step (review, 2026-12-17)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_WORKOUT)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; updateModeUI(); }")
    _ride(page, 4)
    # frame by frame while the trainer holds the step's 200 W: the demo's rider rides the power held, green
    expect(page.locator(".pbox")).to_have_attribute("data-hold", "act-ok")
    kept = page.evaluate(
        """() => { Work.steps[0].cad = 90; const seen = [];
            for (const [P, cad] of [[200, 90], [200, 82], [200, 70], [230, 90], [200, null]]) {
                PowerLock.keeps(P, cad); seen.push($('.pbox').dataset.hold); }
            return seen; }"""
    )
    assert kept == ["act-ok", "act-near", "act-off", "act-off", "act-ok"], kept
