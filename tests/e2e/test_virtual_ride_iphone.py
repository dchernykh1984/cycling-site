"""The virtual ride where riders with an iPhone open it: Bluefy, which brings a Bluetooth of its own into the page, and
Chrome and Safari, which give a site none (riders' letters, 2026-12-26). The browsers themselves come from the App Store
alone and run nowhere in CI, so each is stood in for by what sets it apart, in every engine the suite runs in -- an
iPhone's own among them, "webkit, iPhone 15"."""

import json
import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu, trainer_page

# Bluefy: its own script runs before the page's, and a name declared there may not be declared again; its Bluetooth has
# the chooser alone, no list of the devices the site knows, and one way to write. A smart trainer is in reach:
# pedals(watts, rpm) has it say so, told is what the page has written to it
_BLUEFY = """(() => {
    for (const name of NAMES)
        Object.defineProperty(window, name, { value() {}, writable: true, enumerable: true, configurable: false });
    const point = () => ({ fns: [], addEventListener(name, fn) { this.fns.push(fn); }, async startNotifications() {},
        say(...bytes) { const value = new DataView(new Uint8Array(bytes).buffer);
            this.fns.forEach(fn => fn({ target: { value } })); } });
    const told = window.told = [], bike = point(), control = point();
    control.writeValue = async bytes => { told.push([...bytes]); setTimeout(() => control.say(0x80, bytes[0], 1), 1); };
    window.pedals = (watts, rpm) => bike.say(0x44, 0, 0, 0, rpm * 2, 0, watts, 0);
    const none = () => { throw new DOMException('Not found.', 'NotFoundError'); };
    const trainer = { [0x2AD2]: bike, [0x2AD9]: control };
    const service = { getCharacteristic: async uuid => trainer[uuid] || none() };
    const server = { getPrimaryService: async uuid => uuid === 0x1826 ? service : none() };
    const gatt = { connect: async () => server, disconnect() {} };
    const device = { id: 'A1', name: 'KICKR', addEventListener() {}, gatt };
    Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice: async () => device }, configurable: true });
})()"""


def _declared() -> set[str]:
    """Every name js/bluetooth.js declares, its own and those it hands the page's other files."""
    code = (trainer_page.PAGE.parent / "virtual-ride" / "js" / "bluetooth.js").read_text(encoding="utf-8")
    lines = re.findall(r"^(?:const|let) .*", code, re.MULTILINE)
    names = set(re.findall(r"^(?:class|function) (\w+)", code, re.MULTILINE))
    return names.union(*(re.findall(r"(?:^\w+|,) ([A-Za-z_]\w*)(?= = )", line) for line in lines))


@pytest.mark.django_db(transaction=True)
def test_the_ride_starts_and_a_trainer_drives_it_in_a_browser_that_has_taken_the_page_s_names(page: Page, live_server):
    """A rider in Bluefy read "Can't find variable: AVG_CHOICES" and no ride came: a browser that has taken one name of
    the Bluetooth file runs none of it. Whichever are taken, the page starts, the trainer connects, its power moves the
    rider and the road reaches it."""
    names = _declared()
    assert {"UUID", "SERVICES", "AVG_CHOICES", "AVG_KEEP_MS", "BLEDev", "Sensors", "btHint"} <= names
    page.add_init_script(_BLUEFY.replace("NAMES", json.dumps(sorted(names))))
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Sensors.known", polling=100)
    page.click("#btnConnect")
    expect(page.locator("#devList li small")).to_have_text("connected")
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    ridden = page.evaluate(
        """async () => {
            const from = me.s; phase = 'race'; cdT = -1; told.length = 0;
            for (let i = 0; i < 12; i++) {
                pedals(200, 85); drawFrame(250); await new Promise(done => setTimeout(done, 10)); }
            return { metres: me.s - from, power: $('#vPower').textContent, told: told.map(bytes => bytes[0]) };
        }"""
    )
    assert ridden["metres"] > 5 and ridden["power"] == "200", ridden
    assert 0x11 in ridden["told"], ridden  # the road, by the standard's "simulation"
