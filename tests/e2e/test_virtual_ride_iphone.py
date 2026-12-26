"""The virtual ride where riders with an iPhone open it: Bluefy, which brings a Bluetooth of its own into the page, and
Chrome and Safari, which give a site none (riders' letters, 2026-12-26). The browsers themselves come from the App Store
alone and run nowhere in CI, so each is stood in for by what sets it apart, in every engine the suite runs in -- an
iPhone's own among them, "webkit, iPhone 15"."""

import json
import re
from urllib.parse import quote

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _SIDEWAYS, _trainer_in_its_menu, came_to_its_menu, trainer_page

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


# a browser as the page sees it: its user agent, the fingers its screen takes, whether it gives a site Bluetooth
_AS = """(([ua, touch, bluetooth]) => {
    const is = (name, value) => Object.defineProperty(navigator, name, { value, configurable: true });
    is('userAgent', ua); is('maxTouchPoints', touch); is('bluetooth', bluetooth ? { requestDevice() {} } : undefined);
    is('platform', ua.includes('Macintosh') ? 'MacIntel' : 'other');
})"""
_ENGINE = " AppleWebKit/605.1.15 (KHTML, like Gecko) "
_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X)" + _ENGINE
_SAFARI = "Version/26.1 Mobile/15E148 Safari/604.1"
_CHROME = (_IPHONE + "CriOS/149.0.0.0 Mobile/15E148 Safari/604.1", 5, False)
_BROWSERS = {
    "safari": ((_IPHONE + _SAFARI, 5, False), True),
    "ipad": (("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)" + _ENGINE + _SAFARI, 5, False), True),
    "bluefy": ((_IPHONE + "Mobile/15E148", 5, True), False),
    "a-computer-s-firefox": (
        ("Mozilla/5.0 (X11; Linux x86_64; rv:151.0) Gecko/20100101 Firefox/151.0", 0, False),
        False,
    ),
}


def _browser(browser: tuple) -> str:
    return f"({_AS})({json.dumps(browser)})"


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_browser_of_an_iphone_without_bluetooth_opens_the_page_in_bluefy(page: Page, live_server, lang: str):
    """Chrome on an iPhone found no trainer, and the page said why at its devices alone, a dozen screens down, and of
    Safari (riders' letters, 2026-12-26): it says so where it opens, with a way to the browser that can."""
    page.set_viewport_size({"width": 320, "height": 700})
    page.add_init_script(_browser(_CHROME))
    page.goto(f"{live_server.url}/{lang}/virtual-ride/?group=5")
    frame = page.frame_locator("iframe.virtual-ride-frame")
    came_to_its_menu(frame.locator("html"))
    hint, (opens, gets) = frame.locator("#iosHint"), frame.locator("#iosHint a").all()
    expect(hint).to_contain_text(re.compile("Safari.*Chrome.*Bluefy"))
    expect(opens).to_have_attribute("href", "bluefy://open?url=" + quote(page.url, safe=""))
    expect(opens).to_have_attribute("target", "_top")  # its own page, not the frame's
    expect(gets).to_have_attribute("href", "https://apps.apple.com/app/id1492822055")
    seen = hint.evaluate(
        """hint => ({
            first: hint.getBoundingClientRect().bottom <= document.querySelector('.lead').getBoundingClientRect().top,
            links: [...hint.querySelectorAll('a')].map(a => [a.offsetHeight >= 44, a.scrollWidth <= a.clientWidth,
                getComputedStyle(a).color === getComputedStyle(document.body).color]) })"""
    )
    assert seen == {"first": True, "links": [[True] * 3] * 2}, seen
    wide, room, sticking_out = hint.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, sticking_out


@pytest.mark.parametrize("case", _BROWSERS)
def test_only_an_iphone_or_an_ipad_without_bluetooth_is_sent_to_bluefy(page: Page, live_server, case: str):
    browser, sent = _BROWSERS[case]
    page.add_init_script(_browser(browser))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#iosHint")).to_be_visible(visible=sent)
