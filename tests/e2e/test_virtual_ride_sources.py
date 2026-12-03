"""Where a ride's readings come from when two or more devices give them (the maintainer, 2026-12-03): in the member's
order -- the first that sends a reading leads, the next takes over when it drops out -- or their average, each reading
chosen apart and kept with the member's settings; each device's own readings shown in the devices list, the readings'
block and, where two or more send one, under the power in a ride."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _REACH, _trainer_in_its_menu

# a device as the page holds one: online, its roles, its readings, each as just sent
_DEVICES = """(list) => {
  globalThis.fake = {};
  for (const [name, roles, values] of list) {
    const d = new BLEDev({ name, id: name }); d.status = 'online';
    roles.forEach(r => d.roles.add(r)); Object.assign(d, values); fake[name] = d; Sensors.devs.push(d);
  }
  globalThis.fresh = () => {
    const now = performance.now(); Object.values(fake).forEach(d => { d.at = { w: now, c: now, h: now, p: now }; });
  };
  fresh(); Sensors.changed();
}"""
TRAINER_AND_METER = [
    ["KICKR CORE", ["trainer", "power", "cadence"], {"powerV": 200, "crankRpm": 88}],
    ["Stages L", ["power", "cadence"], {"powerV": 220, "crankRpm": 90}],
]


def _with(page: Page, devices) -> None:
    page.evaluate(_DEVICES, devices)


@pytest.mark.django_db(transaction=True)
def test_a_power_meter_takes_over_when_the_trainer_drops_out(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    assert page.evaluate("fresh(), Sensors.power()") == 200  # the trainer first, as before
    # the trainer reconnecting: its power was 0 while the pedals went on sending
    assert page.evaluate("fresh(), fake['KICKR CORE'].status = 'reconnecting', Sensors.power()") == 220
    # back, then silent for more than 3 s: the meter again
    page.evaluate("fake['KICKR CORE'].status = 'online'")
    assert page.evaluate("fresh(), fake['KICKR CORE'].at.p -= 3500, Sensors.power()") == 220
    # both silent: 0, and the ride stays one on power rather than turning to the demo
    assert page.evaluate("Object.values(fake).forEach(d => { d.at.p -= 3500; }), Sensors.power()") == 0
    assert page.evaluate("Sensors.mode()") == "power"


@pytest.mark.django_db(transaction=True)
def test_untouched_a_reading_is_taken_as_before_and_set_as_set(page: Page, live_server):
    """(the maintainer, 2026-12-03) the first device connected, the power from a smart trainer first and the cadence
    from the first that turns, until the member sets a reading; then as set."""
    _trainer_in_its_menu(page, live_server)
    _with(
        page,
        [
            ["Stages L", ["power", "cadence"], {"powerV": 220, "crankRpm": 0}],
            ["KICKR CORE", ["trainer", "power", "cadence"], {"powerV": 200, "crankRpm": 88}],
        ],
    )
    # the meter connected first, the trainer's power still leads; the meter's cadence 0, the turning one leads
    assert page.evaluate("fresh(), [Sensors.power(), Sensors.crank()]") == [200, 88]
    assert page.evaluate("settings.sources") is None
    # the cadence set in order: the first in it leads, turning or not
    page.get_by_label("Cadence", exact=True).select_option("mean")
    page.get_by_label("Cadence", exact=True).select_option("order")
    assert page.evaluate("fresh(), Sensors.crank()") == 0
    assert page.evaluate("settings.sources.cadence") == {"mode": "order", "order": []}


@pytest.mark.django_db(transaction=True)
def test_each_reading_is_taken_in_order_or_as_the_average_and_kept(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    block = page.locator("#srcBox")
    expect(block).to_be_visible()
    power = page.get_by_label("Power", exact=True)
    expect(power).to_have_value("order")
    # drawn as the setup page's other dropdowns, the trainer's type one (the maintainer, 2026-12-03)
    look = (
        "s => { const c = getComputedStyle(s);"
        " return [c.borderRadius, c.borderTopWidth, c.paddingLeft, c.backgroundColor,"
        " s.getBoundingClientRect().width]; }"
    )
    assert power.evaluate(look) == page.locator("#trainer").evaluate(look)
    power.select_option("mean")
    assert page.evaluate("fresh(), Sensors.power()") == 210
    assert page.evaluate("fresh(), Sensors.crank()") == 88  # the cadence apart: still in order
    page.get_by_label("Cadence", exact=True).select_option("mean")
    assert page.evaluate("fresh(), Sensors.crank()") == 89
    assert page.evaluate("[settings.sources.power.mode, settings.sources.cadence.mode]") == ["mean", "mean"]
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("[settings.sources.power.mode, settings.sources.cadence.mode]") == ["mean", "mean"]


@pytest.mark.django_db(transaction=True)
def test_the_member_orders_the_devices_and_the_order_is_kept(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    up = page.get_by_role("button", name="Up: Stages L").first  # the power's row comes first
    up.scroll_into_view_if_needed()
    wide, high = up.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
    up.click()
    assert page.evaluate("fresh(), Sensors.power()") == 220  # the pedals lead now
    assert page.evaluate("settings.sources.power.order") == ["Stages L", "KICKR CORE"]
    # and the trainer takes over when they fall silent
    assert page.evaluate("fresh(), fake['Stages L'].at.p -= 3500, Sensors.power()") == 200
    expect(page.get_by_role("button", name="Up: Stages L").first).to_be_disabled()  # first now
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    assert page.evaluate("fresh(), Sensors.power()") == 220


@pytest.mark.django_db(transaction=True)
def test_each_device_s_own_readings_are_shown_and_the_block_waits_for_a_second_device(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER[:1])
    expect(page.locator("#srcBox")).to_be_hidden()  # one device: nothing to choose
    page.evaluate("showReadings()")
    expect(page.locator("#devList .dev-vals").first).to_have_text("200 W \xb7 88 rpm")
    _with(page, TRAINER_AND_METER[1:])
    page.evaluate("fresh(), showReadings()")
    expect(page.locator("#srcBox")).to_be_visible()
    values = page.locator("#srcList .src-val")
    expect(values).to_have_text(["200 W", "220 W", "88 rpm", "90 rpm"])
    page.evaluate("fake['Stages L'].status = 'reconnecting', showReadings()")
    expect(values).to_have_text(["200 W", "\u2014", "88 rpm", "\u2014"])


@pytest.mark.django_db(transaction=True)
def test_the_pulse_and_its_rr_intervals_come_from_the_strap_that_leads(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(
        page,
        [
            ["HRM-Pro", ["hr"], {"hrV": 140, "rrQ": [430]}],
            ["Polar H10", ["hr"], {"hrV": 142, "rrQ": [425]}],
        ],
    )
    assert page.evaluate("fresh(), [Sensors.hr(), Sensors.takeRR()]") == [140, [430]]
    # the first strap off the chest (0): the second leads, the pulse and its beats alike
    assert page.evaluate("fresh(), fake['HRM-Pro'].hrV = 0, [Sensors.hr(), Sensors.takeRR()]") == [142, [425]]
    page.get_by_label("Heart rate", exact=True).select_option("mean")
    assert page.evaluate("fresh(), fake['HRM-Pro'].hrV = 140, Sensors.hr()") == 141


@pytest.mark.django_db(transaction=True)
def test_a_ride_shows_each_device_s_own_under_the_power_only_with_two_or_more(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("fresh(), drawFrame(120)")  # the HUD's tenth of a second
    line = page.locator("#srcLine")
    expect(line).to_be_visible()
    expect(line).to_have_text("KICKR 200 \xb7 Stages 220 W\nKICKR 88 \xb7 Stages 90 rpm")
    page.evaluate("fresh(), fake['Stages L'].status = 'reconnecting', drawFrame(120)")
    expect(line).to_be_hidden()
