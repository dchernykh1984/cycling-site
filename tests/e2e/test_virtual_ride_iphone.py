"""The virtual ride where riders with an iPhone open it: Bluefy, which brings a Bluetooth of its own into the page, and
Chrome and Safari, which give a site none (riders' letters, 2026-12-26). The browsers themselves come from the App Store
alone and run nowhere in CI, so each is stood in for by what sets it apart, in every engine the suite runs in -- an
iPhone's own among them, "webkit, iPhone 15"."""

import json
import re
from urllib.parse import quote

import pytest
from playwright.sync_api import Frame, Page, Route, expect

from tests.e2e.test_virtual_ride import (
    _FRAMES,
    _SIDEWAYS,
    _ride_alone,
    _trainer_in_its_menu,
    came_to_its_menu,
    trainer_page,
)

# Bluefy: its own script runs before the page's, and a name declared there may not be declared again (TAKEN: as a var or
# a function takes one). It answers as riders and other sites' makers met it on real iPhones and iPads
# (specs/site/site-shell.md): a service named by its number is refused with a bare 2 and no error; a device not chosen
# in its list on this visit does not connect; and never answered are a subscription, though its readings come, and
# whatever a frame asks. Supposed, not met: a point named by its number, and what the device lacks, are refused the same
# way. A smart trainer is in reach: pedals(watts, rpm) has it say so, told is what the page has written to it
_BLUEFY = """(() => {
    for (const name of TAKEN)
        Object.defineProperty(window, name, { value() {}, writable: true, enumerable: true, configurable: false });
    const no = () => { throw 2; }, never = () => new Promise(() => {});
    const named = uuid => /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(uuid) ? parseInt(uuid, 16) : no();
    const point = () => ({ fns: [], addEventListener(name, fn) { this.fns.push(fn); }, startNotifications: never,
        say(...bytes) { const value = new DataView(new Uint8Array(bytes).buffer);
            this.fns.forEach(fn => fn({ target: { value } })); } });
    const told = window.told = [], bike = point(), control = point();
    control.writeValue = async bytes => { told.push([...bytes]); setTimeout(() => control.say(0x80, bytes[0], 1), 1); };
    window.pedals = (watts, rpm) => bike.say(0x44, 0, 0, 0, rpm * 2, 0, watts, 0);
    const trainer = { [0x2AD2]: bike, [0x2AD9]: control };
    const service = { getCharacteristic: async uuid => trainer[named(uuid)] || no() };
    const server = { getPrimaryService: async uuid => named(uuid) === 0x1826 ? service : no() };
    let chosen = false;
    const gatt = { connect: async () => chosen ? server : no(), disconnect() {} };
    const device = { id: 'A1', name: 'KICKR', addEventListener() {}, gatt };
    const requestDevice = async ({ filters, optionalServices }) => {
        [...filters.flatMap(filter => filter.services || []), ...optionalServices].forEach(named);
        chosen = true; return device;
    };
    const value = { getDevices: async () => [device], requestDevice: window === top ? requestDevice : never };
    Object.defineProperty(navigator, 'bluetooth', { value, configurable: true });
})()"""


def _in_bluefy(page: Page, taken: set[str] | None = None) -> None:
    bluefy = _BLUEFY.replace("TAKEN", json.dumps(sorted(taken or ())))
    page.add_init_script(_browser(_BROWSERS["bluefy"][0]) + ";" + bluefy)


def _a_trainer_drives(ride: Frame) -> None:
    """The trainer chosen in the browser's list connects, its power moves the rider and the road reaches it."""
    ride.wait_for_function("Sensors.known", polling=100)
    ride.click("#btnConnect")
    expect(ride.locator("#devList li small")).to_have_text("connected")
    ride.click("#modeSeg [data-mode='free']")
    ride.click("#btnStart")
    ride.wait_for_function("phase === 'countdown'", polling=100)
    ridden = ride.evaluate(
        """async () => {
            const from = me.s; phase = 'race'; cdT = -1; top.told.length = 0;
            for (let i = 0; i < 12; i++) {
                top.pedals(200, 85); drawFrame(250); await new Promise(done => setTimeout(done, 10)); }
            return { metres: me.s - from, power: $('#vPower').textContent, told: top.told.map(bytes => bytes[0]) };
        }"""
    )
    assert ridden["metres"] > 5 and ridden["power"] == "200", ridden
    assert 0x11 in ridden["told"], ridden  # the road, by the standard's "simulation"


def _declared() -> tuple[set[str], set[str]]:
    """Every name js/bluetooth.js declares, and those of them it hands the page's other files."""
    code = (trainer_page.PAGE.parent / "virtual-ride" / "js" / "bluetooth.js").read_text(encoding="utf-8")
    lines = re.findall(r"^(?:const|let) .*", code, re.MULTILINE)
    names = set(re.findall(r"^(?:class|function) (\w+)", code, re.MULTILINE))
    given = re.findall(r"^Object\.assign\(window, \{(.*?)\}\);", code, re.MULTILINE | re.DOTALL)
    return (
        names.union(*(re.findall(r"(?:^\w+|,) ([A-Za-z_]\w*)(?= = )", line) for line in lines)),
        set(re.findall(r"\w+", given[0])),
    )


@pytest.mark.django_db(transaction=True)
def test_the_ride_starts_and_a_trainer_drives_it_in_a_browser_that_has_taken_the_page_s_names(page: Page, live_server):
    """A rider in Bluefy read "Can't find variable: AVG_CHOICES" and no ride came: a browser that has taken one name of
    the Bluetooth file runs none of it. With each of them taken the page starts, the trainer connects, its power moves
    the rider and the road reaches it: a name the file keeps, however a script may take it; one it hands the other
    files, as a var or a function does. Over a let none can be handed: isIOS, a likely one, is not asked for there."""
    names, given = _declared()
    assert {"UUID", "SERVICES", "AVG_KEEP_MS"} <= names - given
    assert {"AVG_CHOICES", "Sensors", "isIOS"} <= given <= names
    by_let = f"<head><script>let {', '.join(sorted(names - given | {'isIOS'}))};</script>"

    def serve(route: Route) -> None:
        came = route.fetch()
        route.fulfill(response=came, body=came.text().replace("<head>", by_let, 1))

    page.route("**/virtual-ride.html*", serve)
    _in_bluefy(page, given - {"isIOS"})
    _trainer_in_its_menu(page, live_server)
    _a_trainer_drives(page.main_frame)


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_a_trainer_drives_the_ride_in_the_site_s_page_in_bluefy(page: Page, live_server):
    """There the ride stands in a frame, which that browser answers nothing: a rider's press on "Connect over Bluetooth"
    came to nothing (2026-12-26)."""
    _in_bluefy(page)
    page.add_init_script(_FRAMES)
    page.goto(f"{live_server.url}/en/virtual-ride/")
    page.locator("iframe.virtual-ride-frame").evaluate(
        "frame => frame.scrollIntoView({ block: 'end' })"
    )  # to its Start
    ride = page.frame(url=re.compile(r"/virtual-ride\.html"))
    assert ride is not None
    ride.evaluate("() => { asleepS = Infinity; drawFrame(16); }")
    came_to_its_menu(ride)
    ride.wait_for_function("MP.status !== 'connecting'", polling=100)
    _a_trainer_drives(ride)


@pytest.mark.django_db(transaction=True)
def test_a_remembered_device_is_chosen_in_bluefy_s_list_again(page: Page, live_server):
    """Asked to connect it by itself, the page says how a device is connected there, and of no flag of Chrome's: on an
    iPhone no flag does it (review, 2026-12-26)."""
    _in_bluefy(page)
    kept = {"devices": [{"id": "A1", "name": "KICKR"}], "btAuto": True}
    page.add_init_script(
        "".join(f"localStorage.setItem('virtual-ride:{k}', {json.dumps(json.dumps(v))});" for k, v in kept.items())
    )
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#btHint")).to_have_text(re.compile("^On iPhone and iPad.*press Connect beside the device.$"))
    page.get_by_role("button", name="Connect: Bluetooth: KICKR", exact=True).click()
    expect(page.locator("#devList li small")).to_have_text("connected")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("refusal", ["2", "undefined"])
def test_a_refusal_without_a_word_says_what_to_check(page: Page, live_server, refusal: str):
    """A rider in Bluefy read "Could not open the device picker: undefined" (2026-12-26): that browser refuses with a
    bare number, a list the rider closed as well as one it did not open."""
    _in_bluefy(page)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"() => {{ navigator.bluetooth.requestDevice = () => Promise.reject({refusal}); }}")
    page.click("#btnConnect")
    expect(page.locator("#btHint")).to_have_text(re.compile("^No device chosen.*wake the device, turn Bluetooth on"))
    expect(page.locator("#btHint")).not_to_have_class(re.compile(r"\bwarn\b"))
    # in a ride it stays as long as the list's other refusals: gone in four seconds, it was half read (review)
    stays = page.evaluate(
        """async () => { let stays; toast = (words, seconds) => { stays = seconds; };
            phase = 'race'; await Sensors.add(); return stays; }"""
    )
    assert stays == 8


def test_what_an_iphone_s_bluetooth_never_answers_holds_nothing_up(page: Page):
    """Bluefy never answers a subscription, nor a write that asks for no answer (other sites' makers, 2026-12-26), and
    may be as silent of what the device lacks: waited for, each kept a device "connecting" for ever, a calibration under
    way or the road half told; six seconds for each thing it lacks, a heart strap half a minute; a refusal that brings
    nothing at all stopped it (review, 2026-12-26)."""
    errors = _ride_alone(page)
    page.evaluate(_browser(_BROWSERS["bluefy"][0]))
    page.evaluate(
        """() => { window.later = setTimeout; window.waits = 0;
            // a wait called off is none waited; a whole try's limit, which nothing here comes to, is not hurried
            const clear = clearTimeout, asked = {};
            setTimeout = (fn, ms = 0) => { const id = later(fn, ms > 20000 ? ms : ms / 50);
                waits += asked[id] = ms; return id; };
            clearTimeout = id => { waits -= asked[id] || 0; clear(id); }; }"""
    )
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    met = page.evaluate(
        """() => Promise.race([(async () => {
            Object.assign(globalThis, { settings: {}, toast() {}, updateModeUI() {}, saveSettings() {} });
            const never = () => new Promise(() => {}), told = [];
            const point = more => ({ fns: [], addEventListener(name, fn) { this.fns.push(fn); },
                say(...bytes) { const value = new DataView(new Uint8Array(bytes).buffer);
                    setTimeout(() => this.fns.forEach(fn => fn({ target: { value } }))); },
                removeEventListener() {}, startNotifications: never, readValue: never, ...more });
            // a device by its services' numbers, their points by theirs, in 1.5 s; of any other nothing
            const found = async (all, uuid, lacks) => {
                await new Promise(done => later(done, 1500 / 50)); return all[parseInt(uuid, 16)] || lacks(); };
            const connected = async (name, services, lacks = never) => {
                const of = points => ({ getCharacteristic: async uuid => found(points, uuid, lacks) });
                const server = { getPrimaryService: async uuid => {
                    const points = await found(services, uuid, lacks); return of(points); } };
                const device = new BLEDev({ name, addEventListener() {}, gatt: { connect: async () => server } });
                await device.connect(); return device;
            };
            const zero = point({ async writeValue() { zero.say(0x20, 0x0C, 1, 0x63, 0x03); } }); // done, its offset 867
            const meter = await connected('meter', { [0x1818]: { [0x2A63]: point(), [0x2A66]: zero } });
            const { offset } = await meter.setZero();
            const control = point({ async writeValue(bytes) { control.say(0x80, bytes[0], 1); } });
            const kickr = await connected('KICKR', { [0x1826]: { [0x2AD2]: point(), [0x2AD9]: control } });
            const speed = await connected('speed', { [0x1816]: { [0x2A5B]: point(), [0x2A5C]: point() } });
            const quiet = point({ properties: { writeWithoutResponse: true },
                writeValueWithoutResponse(bytes) { told.push(bytes[4]); return never(); } });
            const tacx = await connected('Tacx', { [0x1818]: { [0x2A63]: point() },
                [0x6E40FEC1]: { [0x6E40FEC2]: point(), [0x6E40FEC3]: quiet } });
            const road = [5, { kg: 80, bike: 9, cw: .4, crr: .004, wind: 0 }];
            const pulse = { [0x180D]: { [0x2A37]: point() } }, refused = () => Promise.reject();
            waits = 0; const strap = await connected('strap', pulse), soon = waits <= 20000;
            const other = await connected('other strap', pulse, refused);
            return { soon, offset, online: [meter, kickr, speed, tacx, strap, other].map(device => device.status),
                driven: [await kickr.setGrade(...road), await tacx.setGrade(...road)], told };
        })(), new Promise((_, no) => later(() => no(new Error('still waiting')), 30000))])"""
    )
    assert met == {
        "soon": True,
        "online": ["online"] * 6,
        "offset": 867,
        "driven": [True] * 2,
        "told": [0x37, 0x32, 0x33],
    }
    assert errors == [], errors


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
