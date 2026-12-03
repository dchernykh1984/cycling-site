"""Where a ride's readings come from when two or more devices give them (the maintainer, 2026-12-03): in the member's
order -- the first that sends a reading leads, the next takes over when it drops out -- or their average, each reading
chosen apart and kept with the member's settings; each device's own readings shown in the devices list, the readings'
block and, where two or more send one, under the power in a ride."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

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
