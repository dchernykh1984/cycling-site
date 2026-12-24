"""An electronic groupset's ANT+ shifter on the virtual ride (the maintainer, 2026-12-11): listed by its kind and its
gear, its gear ridden by a cadence sensor's speed and kept in the ride's track a second at a time, its teeth from the
bike set on the page -- the trainer's own cassette, not the bike's."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_ant import _POLL, _STICK, _beat, _hear, _listening
from tests.e2e.test_virtual_ride_cooldown import _CATCH_SAVE, _riding

# the maintainer's LTWOO ER9 as their stick heard it (2026-12-11)
ER9 = 53365
# its multi-component maker page: the maker id 1 -- Garmin's -- and model 2501, as it sends them
MAKER_PAGE = [0x4E, 0xFF, 0xFF, 0x34, 0x01, 0x00, 0xC5, 0x09]
X, DOT = "\xd7", "\xb7"  # the gear's "2x6" and the separator before its teeth, as the page writes them


def _gear(front: int, rear: int, fronts: int = 2, rears: int = 11, count: int = 0) -> list[int]:
    """A shifter's page 1: the gear it is in, each index from 0 -- the smallest chainring, the largest sprocket --, and
    how many there are, as the ER9 sends it."""
    return [0x01, count & 255, 0xFF, front << 5 | rear, fronts << 5 | rears, 0, 0, 0]


def _said(gear: str, teeth: str = "") -> str:
    return gear.replace("x", X) + (f" {DOT} " + teeth.replace("x", X) if teeth else "")


def _menu_with_the_stick(page: Page, live_server) -> None:
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Sensors.known", polling=_POLL)
    _listening(page)


def _connected_shifter(page: Page, live_server, gear: list[int]) -> None:
    """The shifter heard in the chooser at `gear`, connected, the chooser closed."""
    _menu_with_the_stick(page, live_server)
    _hear(page, 34, ER9, gear)
    page.locator("#antList li button").click()
    page.click("#btnAntClose")


@pytest.mark.django_db(transaction=True)
def test_the_chooser_lists_a_shifter_by_its_kind_and_its_gear_and_names_it_by_its_number(page: Page, live_server):
    _menu_with_the_stick(page, live_server)
    _hear(page, 34, ER9, MAKER_PAGE)
    _hear(page, 34, ER9, _gear(1, 5))
    row = page.locator("#antList li")
    expect(row.locator("b")).to_have_text(page.evaluate("t('ant.kindShift')"))
    # its page names Garmin's maker id, and it is no Garmin
    expect(row.locator("small")).to_have_text(f"ANT+: {ER9}")
    # the big ring, the 6th sprocket from the largest, with their teeth on the page's bike: 50 and 10:11-28's 15
    expect(row.locator(".dev-vals")).to_have_text(_said("2x6", "50x15"))


@pytest.mark.django_db(transaction=True)
def test_a_connected_shifter_s_gear_is_ridden_and_said_in_the_devices(page: Page, live_server):
    _connected_shifter(page, live_server, _gear(0, 2))
    # ridden as it connects -- the small ring and the 3rd sprocket, no gear the page starts on --, then as it shifts
    page.wait_for_function("gearF === 1 && gearR === 3", polling=_POLL)
    _hear(page, 34, ER9, _gear(1, 3, count=1))
    page.wait_for_function("gearR === 4", polling=_POLL)
    expect(page.locator("#gearV")).to_have_text(_said("2x4", "50x19"))
    row = page.locator("#devList li").first
    expect(row.locator(".tags")).to_have_text(page.evaluate("t('role.gear')"))
    expect(row.locator(".dev-vals")).to_have_text(_said("2x4", "50x19"))
    # the small ring: the front's own index
    _hear(page, 34, ER9, _gear(0, 3, count=2))
    page.wait_for_function("gearF === 1 && gearR === 4", polling=_POLL)


@pytest.mark.django_db(transaction=True)
def test_a_shift_is_ridden_within_a_few_frames_of_a_ride_drawn_slowly_however_many_sensors_talk(
    page: Page, live_server
):
    """(the maintainer, 2026-12-24: "the gear comes into the app very late") One read at a time took one message a
    frame: 15 a second where eight sensors send 32, and a shift waited seconds behind the others."""
    _connected_shifter(page, live_server, _gear(1, 3))
    page.wait_for_function("gearR === 4", polling=_POLL)
    page.evaluate("fakeStick.slow = true")
    for beat in range(4):  # a second of eight straps around
        for strap in range(8):
            _hear(page, 120, 100 + strap, _beat(beat, 1024 * beat, 0, 62))
    _hear(page, 34, ER9, _gear(1, 6, count=1))
    # four frames of a ride, a moment for the stick after each
    page.evaluate("""async () => {
        for (let i = 0; i < 4; i++) { fakeStick.moment(); await new Promise(done => setTimeout(done, 0)); }
    }""")
    assert page.evaluate("[gearR, Ant.heard.size]") == [7, 9]


@pytest.mark.django_db(transaction=True)
def test_a_shifter_with_other_gears_than_the_bike_set_here_is_said_under_them(page: Page, live_server):
    _connected_shifter(page, live_server, _gear(1, 10))  # the 11th sprocket of 11, the page's bike having 10
    warn = page.locator("#gearWarn")
    expect(warn).to_have_text(page.evaluate("t('gear.countWarn', { f: 2, r: 11, bf: 2, br: 10 })"))
    # ridden on the bike's last sprocket, and kept by its own number, without teeth
    page.wait_for_function("gearR === 10", polling=_POLL)
    assert page.evaluate("gearOfPoint()") == [2, 50, 11, 0]
    # the trainer's cassette set as the shifter counts: the warning goes, the gear has its teeth
    page.select_option("#plCass", "11-28")
    expect(warn).to_be_hidden()
    page.wait_for_function("gearR === 11", polling=_POLL)
    assert page.evaluate("gearOfPoint()") == [2, 50, 11, 11]
    # and with the shifter disconnected, nothing to compare
    page.select_option("#plCass", "10:11-28")
    expect(warn).to_be_visible()
    page.locator("#devList li button").first.click()
    expect(warn).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_shifter_asleep_between_shifts_stays_connected_with_its_gear(page: Page, live_server):
    _connected_shifter(page, live_server, _gear(1, 5))
    page.wait_for_function("gearR === 6", polling=_POLL)
    # the ER9 slept 30 s without a shift (2026-12-11): silence is its way, not a lost link
    page.evaluate("takeTime(30000), Ant.check(performance.now())")
    expect(page.locator("#devList li small").first).to_have_text(page.evaluate("t('dev.online')"))
    assert page.evaluate("gearOfPoint()") == [2, 50, 6, 15]
    # the stick pulled out is another matter: its shifter is reconnecting too
    page.evaluate("fakeStick.unplug()")
    page.wait_for_function("!Ant.usb", polling=_POLL)
    page.evaluate("takeTime(5100), Ant.check(performance.now())")
    expect(page.locator("#devList li small").first).to_have_text(page.evaluate("t('dev.reconnecting')"))


@pytest.mark.django_db(transaction=True)
def test_the_ride_s_track_keeps_the_gear_a_second_at_a_time_and_is_saved_with_it_whole(page: Page, live_server):
    _connected_shifter(page, live_server, _gear(1, 5))
    page.wait_for_function("gearR === 6", polling=_POLL)
    _riding(page, "ride", "center")
    # ridden from the start on the shifter's gear, not on the middle one a ride starts on
    assert page.evaluate("[gearF, gearR]") == [2, 6]
    # the ride's input brings the gear, the ride itself knowing no devices
    point = page.evaluate("trackPoint(Object.assign(readInput(), { P: 200, cad: 85, hr: 140 }))")
    assert len(point) == 13 and point[6:] == [200, 85, 140, 2, 50, 6, 15], point
    # a point from before the shifter told its gear is saved with the gear unknown; the ride's last, at the save, keeps
    # the gear ridden
    page.evaluate(_CATCH_SAVE)
    sent = page.evaluate(
        """() => { const before = trackPoint({ P: 180, cad: 80, hr: 130 });
            me.track = [before, trackPoint(readInput())]; raceT += 30;
            Records.push({ route: 'center', kind: 'race', time: 60, dist: 0.5, demo: false, real: true }, [200]);
            return sent.track.map(p => p.slice(9)); }"""
    )
    assert sent == [[0, 0, 0, 0], [2, 50, 6, 15], [2, 50, 6, 15]], sent


@pytest.mark.django_db(transaction=True)
def test_a_ride_shows_the_shifter_s_gear_on_a_plate_beside_the_readings_on_a_computer(page: Page, live_server):
    page.set_viewport_size({"width": 1280, "height": 800})
    _connected_shifter(page, live_server, _gear(1, 5))
    page.wait_for_function("gearR === 6", polling=_POLL)
    _riding(page, "ride", "center")
    page.evaluate("drawFrame(200)")  # the HUD is drawn every tenth of a second
    # no cadence sensor rides by the gears here, so their own box with its buttons is away: the plate says the gear
    plate = page.locator("#gearBox")
    expect(plate).to_be_visible()
    expect(page.locator("#gear")).to_be_hidden()
    expect(page.locator("#vGear")).to_have_text(_said("2x6"))
    expect(page.locator("#uGear")).to_have_text(_said("50x15"))
    # in the readings' row, after the cadence
    left = "el => el.getBoundingClientRect().left"
    assert plate.evaluate(left) > page.locator("#cadBox").evaluate(left)
    _hear(page, 34, ER9, _gear(0, 3, count=1))
    page.evaluate("drawFrame(200)")
    expect(page.locator("#vGear")).to_have_text(_said("1x4"))
    expect(page.locator("#uGear")).to_have_text(_said("34x19"))
    # a gear past the bike set here keeps its number, with no teeth to say
    _hear(page, 34, ER9, _gear(0, 10, count=2))
    page.evaluate("drawFrame(200)")
    expect(page.locator("#vGear")).to_have_text(_said("1x11"))
    expect(page.locator("#uGear")).to_have_text("")
    # a phone's row has no room for it, nor a window up to 900 px wide, where a fourth plate squeezed the others
    for width, height in ((390, 844), (900, 800), (1280, 500)):
        page.set_viewport_size({"width": width, "height": height})
        expect(plate).to_be_hidden()
    page.set_viewport_size({"width": 901, "height": 800})
    expect(plate).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_ride_without_a_shifter_keeps_its_points_as_they_were(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    page.evaluate("drawFrame(200)")
    expect(page.locator("#gearBox")).to_be_hidden()
    assert page.evaluate("readInput().gear") is None
    assert len(page.evaluate("trackPoint(readInput())")) == 9


# a plan by gears ridden a second on a cadence sensor, as the ride's step takes its input: [gearF, gearR] after it
_PLAN_STEP = """() => { rideMode = 'plan';
    Work.start([{ f: 1, r: 2, cad: 80, min: 1 }, { f: 1, r: 1, cad: 75, min: 1 }], null);
    stepRide(1, Object.assign(readInput(), { mode: 'cadence', cad: 80, P: 100 }), 0); return [gearF, gearR]; }"""


@pytest.mark.django_db(transaction=True)
def test_a_plan_s_step_says_its_gear_and_leaves_the_shifter_s_ridden(page: Page, live_server):
    _connected_shifter(page, live_server, _gear(1, 5))
    page.wait_for_function("gearR === 6", polling=_POLL)
    _riding(page, "ride", "center")
    assert page.evaluate(_PLAN_STEP) == [2, 6]


@pytest.mark.django_db(transaction=True)
def test_a_step_s_gear_past_the_rider_s_bike_is_its_last(page: Page, live_server):
    # (review) a coach's 3x15 on the default 2x10 showed gear 15, and the easier button took six presses to move
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    assert page.evaluate(_PLAN_STEP.replace("{ f: 1, r: 2, cad: 80", "{ f: 3, r: 15, cad: 80")) == [2, 10]
    # and every line says the gear ridden, not the one written past the bike
    assert page.evaluate("[Work.steps[0].f, Work.steps[0].r]") == [2, 10]


@pytest.mark.django_db(transaction=True)
def test_a_shifter_that_knows_no_gear_yet_leaves_a_plan_s_step_to_shift(page: Page, live_server):
    # front 7 and rear 31: either side unknown (review, 2026-12-11)
    _connected_shifter(page, live_server, _gear(7, 31))
    page.wait_for_function("Sensors.devs.some(d => d.gear)", polling=_POLL)
    assert page.evaluate("readInput().gear") is None
    _riding(page, "ride", "center")
    assert page.evaluate(_PLAN_STEP) == [1, 2]


@pytest.mark.django_db(transaction=True)
def test_the_gear_box_s_buttons_wait_while_a_shifter_tells_the_gear(page: Page, live_server):
    _connected_shifter(page, live_server, _gear(1, 5))
    page.wait_for_function("gearR === 6", polling=_POLL)
    # a tap, a key or the box itself moved the gear ridden away from the bike's until its next shift (review,
    # 2026-12-11): held in their places, they wait
    taps = page.evaluate(
        """() => { const before = [gearF, gearR];
            $('#gUp').click(); $('#gDown').click(); $('#gearV').click();
            document.dispatchEvent(new KeyboardEvent('keydown', { key: ']' }));
            return [before, [gearF, gearR], $('#gUp').disabled, $('#gDown').disabled]; }"""
    )
    assert taps == [[2, 6], [2, 6], True, True], taps
    # without it, they shift again
    page.locator("#devList li button").first.click()
    assert page.evaluate("$('#gUp').click(), [gearR, $('#gUp').disabled]") == [7, False]
