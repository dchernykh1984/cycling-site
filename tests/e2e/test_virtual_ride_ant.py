"""ANT+ sensors through a USB stick on the virtual ride (the maintainer, 2026-12-05): heart rate straps, power meters,
speed and cadence sensors. The stick listens to every sensor near; the page's own chooser lists them for the member to
connect theirs, as Bluetooth's chooser does, and a sensor with Bluetooth too is in both. Nothing is sent to a sensor but
a power meter's calibration (the maintainer, 2026-12-24)."""

import json

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _trainer_in_its_menu
from tests.e2e.test_virtual_ride_sources import _BROKEN, _card_line, _said

# A stick as WebUSB hands one to a page. What the page writes is in `fakeStick.sent`, [id, ...bytes] a message, each
# command answered as a stick answers it; `hear` passes a sensor's broadcast on as the stick's scan does, the device it
# came from after it; `unplug` and `plug` as a hand does them -- the browser lists no stick while it is out --;
# `refuse`, an error claiming the stick throws; `device`, the stick itself. `slow`, what it hears is handed over only at
# a `moment`, a message to each read waiting then, as a page busy drawing takes it: one moment a frame. `tells`, how
# each message to a sensor (0x5E) goes, the last for all after it: [1, 5] the sensor heard it, [1, 6] it did not,
# [0x5E, code] the stick refuses to send it, null nothing said.
_STICK = """(() => {
  const HEARD_BYTES = 18; // a sensor's broadcast with the device it came from
  const message = (id, bytes) => {
    const m = [0xA4, bytes.length, id, ...bytes]; return [...m, m.reduce((x, b) => x ^ b, 0)];
  };
  const stick = globalThis.fakeStick = {
    sent: [], inbox: [], readers: [], granted: false, plugged: true, asked: 0, refuse: null, on: {}, slow: false,
    tells: [[1, 5]]
  };
  const give = (reader, bytes) => reader.resolve({ status: 'ok', data: new DataView(new Uint8Array(bytes).buffer) });
  stick.flush = () => {
    if (stick.slow || !stick.readers.length || !stick.inbox.length) return;
    give(stick.readers.shift(), stick.inbox.splice(0, 64));
  };
  stick.moment = () => stick.readers.splice(0, Math.ceil(stick.inbox.length / HEARD_BYTES))
    .forEach(r => give(r, stick.inbox.splice(0, HEARD_BYTES)));
  stick.put = (id, bytes) => { stick.inbox.push(...message(id, bytes)); stick.flush(); };
  stick.hear = (type, number, bytes) =>
    stick.put(0x4E, [0, ...bytes, 0x80, number & 255, (number >> 8) & 255, type, 0x01 | (number >> 16) << 4]);
  stick.drop = e => { stick.inbox = []; stick.readers.splice(0).forEach(r => r.reject(e)); };
  const device = {
    vendorId: 0x0fcf, productId: 0x1008, productName: 'ANT USBStick2', opened: false, configuration: null,
    async open() { this.opened = true; },
    async close() { this.opened = false; stick.drop(new DOMException('The device was closed.', 'InvalidStateError')); },
    async selectConfiguration() {
      this.configuration = { interfaces: [{ interfaceNumber: 0, alternate: { endpoints: [
        { endpointNumber: 1, direction: 'in', type: 'bulk' },
        { endpointNumber: 1, direction: 'out', type: 'bulk' }] } }] };
    },
    async claimInterface() { if (stick.refuse) throw stick.refuse; stick.claimed = true; },
    async releaseInterface() { stick.claimed = false; },
    async clearHalt() {},
    async transferOut(endpoint, data) {
      const b = [...data]; stick.sent.push([b[2], ...b.slice(3, -1)]);
      setTimeout(() => {
        if (b[2] === 0x4A) stick.put(0x6F, [0x20]);
        else if (b[2] !== 0x5E) stick.put(0x40, [0, b[2], 0]);
        else {
          const how = stick.tells.length > 1 ? stick.tells.shift() : stick.tells[0];
          if (how) stick.put(0x40, [1, ...how]);
        }
      }, 0);
      return { status: 'ok', bytesWritten: b.length };
    },
    transferIn() {
      return new Promise((resolve, reject) => { stick.readers.push({ resolve, reject }); stick.flush(); });
    }
  };
  stick.device = device;
  stick.unplug = () => {
    stick.plugged = false; device.opened = false;
    stick.drop(new DOMException('The device was disconnected.', 'NotFoundError'));
  };
  stick.plug = () => { stick.plugged = true; (stick.on.connect || []).forEach(f => f({ device })); };
  Object.defineProperty(navigator, 'usb', { configurable: true, value: {
    requestDevice: async options => {
      stick.asked++; stick.filters = options.filters; stick.granted = true; return device;
    },
    getDevices: async () => (stick.granted && stick.plugged ? [device] : []),
    addEventListener: (type, f) => { (stick.on[type] = stick.on[type] || []).push(f); }
  } });
})()"""
# what the page tells the stick as it opens it: a reset, the ANT+ network's key, channel 0 receiving with any device's
# id on 2457 MHz, each message with the device it came from, and the scan that listens all the time
_OPENING = [
    [0x4A, 0],
    [0x46, 0, 0xB9, 0xA5, 0x21, 0xFB, 0xBD, 0x72, 0xC3, 0x45],
    [0x42, 0, 0, 0],
    [0x51, 0, 0, 0, 0, 0],
    [0x45, 0, 57],
    [0x66, 0, 1],
    [0x5B, 0],
]
# ms: a wait polls by the clock, the page's animation frames being the test's own (_FRAMES)
_POLL = 100
# the maintainer's HRM-Pro Plus as their stick heard it (2026-12-05): device 16881, transmission type 0x81 -- the 8 in
# its top bits makes its number 8 * 65536 + 16881
STRAP = 541169


def _beat(count: int, time: int, before: int, bpm: int, page: int = 4) -> list[int]:
    """A strap's page: page 4 carries the time of the beat before; the times in 1/1024 s."""
    return [page, 0xFF, before & 255, before >> 8, time & 255, time >> 8, count, bpm]


def _power(watts: int, cadence: int, count: int = 1) -> list[int]:
    """A power meter's standard power-only page (0x10); cadence 0xFF where it counts none; `count`, of its readings."""
    return [0x10, count, 0xFF, cadence, 0, 0, watts & 255, watts >> 8]


def _turns(crank: int, crank_time: int, wheel: int, wheel_time: int) -> list[int]:
    """A speed and cadence sensor's counts of turns and their times (1/1024 s)."""
    return [
        crank_time & 255,
        crank_time >> 8,
        crank & 255,
        crank >> 8,
        wheel_time & 255,
        wheel_time >> 8,
        wheel & 255,
        wheel >> 8,
    ]


def _opened(page: Page) -> None:
    """Waits for the page to have told the stick all it tells one as it opens it."""
    page.wait_for_function(
        f"JSON.stringify(fakeStick.sent) === {json.dumps(json.dumps(_OPENING, separators=(',', ':')))}", polling=_POLL
    )


def _hear(page: Page, kind: int, number: int, data: list[int]) -> None:
    page.evaluate(f"fakeStick.hear({kind}, {number}, {data})")


# a browser's Bluetooth whose chooser the member closes; how many times it was opened is in `btAsked`
_BLUETOOTH_CHOOSER = """Object.defineProperty(navigator, 'bluetooth', { configurable: true, value: {
  requestDevice: async () => {
    window.btAsked = (window.btAsked || 0) + 1;
    throw new DOMException('User cancelled the requestDevice() chooser.', 'NotFoundError');
  }
} })"""


def _listening(page: Page) -> None:
    """Connect via ANT+: the browser's chooser of sticks the first time, the stick told to listen, and the chooser of
    the sensors it hears."""
    page.click("#btnAnt")
    _opened(page)
    expect(page.locator("#antM")).to_be_visible()


def _chooser_with_a_strap(page: Page, live_server, lang: str = "en") -> None:
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server, lang)
    # sensors are kept for the rider the site names, once it has (review, 2026-12-06): what is read after waits for it
    page.wait_for_function("Sensors.known", polling=_POLL)
    _listening(page)
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 62))
    expect(page.locator("#antList li")).to_have_count(1)


@pytest.mark.django_db(transaction=True)
def test_ant_plus_has_a_button_of_its_own_beside_bluetooth_s_where_the_browser_opens_usb_devices(
    page: Page, live_server
):
    """(the maintainer, 2026-12-06) two ways, two buttons: Connect a device for Bluetooth, as before, and Connect via
    ANT+ beside it."""
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#btnAnt")).to_be_visible()  # a hidden button has its words too (review, 2026-12-05)
    expect(page.locator("#btnAnt")).to_have_text(page.evaluate("t('ant.connect')"))
    expect(page.locator("#btnConnect")).to_have_text(page.evaluate("t('dev.connect')"))


@pytest.mark.django_db(transaction=True)
def test_connect_a_device_opens_the_browser_s_bluetooth_chooser_at_once_as_before(page: Page, live_server):
    page.add_init_script(_STICK)
    page.add_init_script(_BLUETOOTH_CHOOSER)
    _trainer_in_its_menu(page, live_server)
    page.click("#btnConnect")
    page.wait_for_function("window.btAsked === 1", polling=_POLL)
    expect(page.locator("#antM")).to_be_hidden()
    assert page.evaluate("fakeStick.asked") == 0  # no stick asked for


@pytest.mark.django_db(transaction=True)
def test_a_browser_without_usb_for_sites_offers_no_ant_plus(page: Page, live_server):
    page.add_init_script("Object.defineProperty(navigator, 'usb', { value: undefined, configurable: true })")
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#btnAnt")).to_be_hidden()
    expect(page.locator("#btnConnect")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_browser_with_usb_but_no_bluetooth_offers_auto_connect_for_its_ant_sensors(page: Page, live_server):
    page.add_init_script("Object.defineProperty(navigator, 'bluetooth', { value: undefined, configurable: true })")
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#btAuto")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_the_stick_listens_to_every_sensor_near_and_the_chooser_lists_them_in_the_order_heard(page: Page, live_server):
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    _listening(page)
    expect(page.locator("#antWait")).to_have_text(page.evaluate("t('ant.listening')"))
    # the browser's chooser offered the ANT sticks alone, and the stick was told to listen to every device near
    assert page.evaluate("fakeStick.filters") == [
        {"vendorId": 0x0FCF, "productId": 0x1008},
        {"vendorId": 0x0FCF, "productId": 0x1009},
    ]
    _opened(page)
    # a strap, a power meter and a speed and cadence sensor, the sensor's counts twice to make its turns a minute
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 62))
    _hear(page, 11, 12345, _power(180, 85))
    _hear(page, 121, 777, _turns(10, 1024, 100, 1024))
    _hear(page, 121, 777, _turns(11, 1792, 102, 2048))
    rows = page.locator("#antList li")
    expect(rows).to_have_count(3)
    expect(page.locator("#antWait")).to_be_hidden()
    kinds = page.evaluate("[t('ant.kindHR'), t('ant.kindPower'), t('ant.kindSC')]")
    readings = page.evaluate(
        """() => [readingText('hr', 62), readingText('power', 180) + '\\n' + readingText('cadence', 85),
            readingText('cadence', 80) + '\\n' + readingText('speed', 120)]"""
    )
    for i, (kind, name, said) in enumerate(
        zip(kinds, [f"ANT+: {STRAP}", "ANT+: 12345", "ANT+: 777"], readings, strict=True)
    ):
        expect(rows.nth(i).locator("b")).to_have_text(kind)
        expect(rows.nth(i).locator("small")).to_have_text(name)
        expect(rows.nth(i).locator(".dev-vals")).to_have_text(said)  # a reading a line
        expect(rows.nth(i).locator("button")).to_have_text(page.evaluate("t('dev.connectSaved')"))
    # none of them is the ride's until the member connects it
    assert page.evaluate("Sensors.devs.length") == 0


@pytest.mark.django_db(transaction=True)
def test_a_strap_connected_in_the_chooser_gives_the_ride_its_pulse_and_rr_and_is_remembered(page: Page, live_server):
    _chooser_with_a_strap(page, live_server)
    page.locator("#antList li button").click()
    expect(page.locator("#antList li button")).to_have_text(page.evaluate("t('dev.disconnect')"))
    assert page.evaluate("Sensors.hr()") == 62
    # each new beat its RR interval: from page 4's beat before, from the last page's beat when it was the one just
    # before, and none across a beat the stick missed
    _hear(page, 120, STRAP, _beat(2, 2048, 1024, 63))
    _hear(page, 120, STRAP, _beat(3, 2867, 0, 64, page=0))
    _hear(page, 120, STRAP, _beat(5, 4500, 0, 64, page=0))
    page.wait_for_function("Sensors.hr() === 64", polling=_POLL)
    assert page.evaluate("Sensors.takeRR()") == [1000, 800]
    assert json.loads(page.evaluate("localStorage.getItem('virtual-ride:antDevices')")) == [
        {"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}
    ]
    # in the devices' list as any device is, closing the chooser keeps it and the stick
    page.click("#btnAntClose")
    expect(page.locator("#antM")).to_be_hidden()
    expect(page.locator("#devList li b")).to_have_text(f"ANT+: {STRAP}")
    expect(page.locator("#devList li .tag")).to_have_text(page.evaluate("t('role.hr')"))
    assert page.evaluate("fakeStick.claimed") is True


@pytest.mark.django_db(transaction=True)
def test_a_pulse_no_heart_beats_at_is_not_taken_and_the_one_before_it_stands(page: Page, live_server):
    """(the maintainer's ride of 2026-12-12) 1-2 bpm for a second every two minutes, written into the track."""
    _chooser_with_a_strap(page, live_server)
    page.locator("#antList li button").click()
    assert page.evaluate("Sensors.hr()") == 62
    _hear(page, 120, STRAP, _beat(2, 2048, 1024, 2))
    page.wait_for_timeout(300)
    # neither the pulse nor an RR interval from such a page
    assert page.evaluate("[Sensors.hr(), Sensors.takeRR()]") == [62, []]
    _hear(page, 120, STRAP, _beat(3, 3072, 2048, 63))
    page.wait_for_function("Sensors.hr() === 63", polling=_POLL)
    # a strap off the chest still says so with its 0
    _hear(page, 120, STRAP, _beat(3, 3072, 2048, 0))
    page.wait_for_function("Sensors.hr() === null", polling=_POLL)


@pytest.mark.django_db(transaction=True)
def test_a_power_meter_and_a_speed_and_cadence_sensor_give_their_readings(page: Page, live_server):
    _chooser_with_a_strap(page, live_server)
    _hear(page, 11, 12345, _power(180, 85))
    _hear(page, 121, 777, _turns(10, 1024, 100, 1024))
    expect(page.locator("#antList li")).to_have_count(3)
    page.locator("#antList li").nth(1).locator("button").click()
    page.locator("#antList li").nth(2).locator("button").click()
    _hear(page, 121, 777, _turns(11, 1792, 102, 2048))
    # a page that is not the power-only one leaves the power as it was
    _hear(page, 11, 12345, [0x12, 1, 2, 90, 0, 0, 0, 0])
    page.wait_for_function("Sensors.wheel() > 0", polling=_POLL)
    assert page.evaluate("[Sensors.power(), Sensors.wheel(), Math.round(Sensors.crank())]") == [180, 120, 85]
    # a speed sensor's 16-bit count of turns starting again from 0 is two more turns, not a wheel gone backwards
    _hear(page, 123, 9, [0, 0, 0, 0, 0, 0, 0xFF, 0xFF])
    _hear(page, 123, 9, [0, 0, 0, 0, 0x00, 0x04, 0x01, 0x00])
    page.wait_for_function("Ant.heard.get('ant:123:9').wheelRpm > 0", polling=_POLL)
    assert page.evaluate("Ant.heard.get('ant:123:9').wheelRpm") == 120


@pytest.mark.django_db(transaction=True)
def test_a_strap_with_bluetooth_too_is_listed_for_ant_plus_and_connected_both_ways_is_two_devices(
    page: Page, live_server
):
    """(the maintainer, 2026-12-05) "if a device has both Bluetooth and ANT+, show both, so the member chooses what to
    connect": a strap connected over Bluetooth is still in the ANT+ chooser."""
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const d = new BLEDev({ name: 'HRM-Pro+:541169', id: 'bt-1' }); d.status = 'online'; d.roles.add('hr');
            d.hrV = 61; d.at.h = performance.now(); Sensors.devs.push(d); Sensors.changed();
        }"""
    )
    _listening(page)
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 62))
    expect(page.locator("#antList li small")).to_have_text(f"ANT+: {STRAP}")
    page.locator("#antList li button").click()
    page.click("#btnAntClose")
    assert page.evaluate("Sensors.ranked('hr').map(d => d.name)") == ["HRM-Pro+:541169", f"ANT+: {STRAP}"]
    # listed apart, each with its protocol first (the maintainer, 2026-12-05)
    expect(page.locator("#devList li b")).to_have_text(["Bluetooth: HRM-Pro+:541169", f"ANT+: {STRAP}"])
    # and where the readings come from, each by its protocol too (the maintainer, 2026-12-06)
    expect(page.locator("#srcList .src-name")).to_have_text(["Bluetooth: HRM-Pro+:541169", f"ANT+: {STRAP}"])
    expect(page.locator("#srcBox")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_sensor_not_heard_for_five_seconds_is_reconnecting_until_it_is_heard_again(page: Page, live_server):
    _chooser_with_a_strap(page, live_server)
    page.locator("#antList li button").click()
    page.click("#btnAntClose")
    page.evaluate("takeTime(5100), Ant.check(performance.now())")
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.reconnecting')"))
    # a strap gone quiet gives a pulse of 0, not none: the ride keeps its mode
    assert page.evaluate("Sensors.reading('hr')") == 0
    _hear(page, 120, STRAP, _beat(2, 2048, 1024, 66))
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.online')"))
    expect(page.locator("#btHint")).to_have_text(page.evaluate(f"t('dev.back', {{ name: 'ANT+: {STRAP}' }})"))


@pytest.mark.django_db(transaction=True)
def test_remembered_sensors_connect_with_the_page_through_a_stick_the_browser_lets_it_open(page: Page, live_server):
    saved = [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}]
    page.add_init_script(_STICK)
    page.add_init_script(
        f"""fakeStick.granted = true;
        localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))});
        localStorage.setItem('virtual-ride:btAuto', 'true');"""
    )
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li b")).to_have_text(f"ANT+: {STRAP}")
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.connecting')"))
    _opened(page)
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 70))
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.online')"))
    assert page.evaluate("[fakeStick.asked, Sensors.hr()]") == [0, 70]  # no chooser of the browser's


@pytest.mark.django_db(transaction=True)
def test_a_remembered_sensor_off_is_listed_with_its_kind_to_connect_or_forget(page: Page, live_server):
    saved = [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}, {"id": "ant:5:1", "type": 5, "number": 1}]
    page.add_init_script(_STICK)
    page.add_init_script(f"localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))})")
    _trainer_in_its_menu(page, live_server)
    # a kind the page does not read is dropped as the page reads what it kept
    row = page.locator("#devList li.saved")
    expect(row).to_have_count(1)
    # under the name it connects by, its kind in the tag of its reading, as when it is connected
    expect(row.locator("b")).to_have_text(f"ANT+: {STRAP}")
    expect(row.locator(".tag")).to_have_text(page.evaluate("t('role.hr')"))
    row.locator("button").first.click()  # Connect: the stick, then the sensor connecting until it is heard
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.connecting')"))
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 70))
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.online')"))
    page.locator("#devList li button").click()  # Disconnect: listed as remembered again, the stick let go
    expect(page.locator("#devList li.saved")).to_have_count(1)
    page.wait_for_function("fakeStick.claimed === false", polling=_POLL)
    page.locator("#devList li.saved button").nth(1).click()  # Forget
    expect(page.locator("#devList li")).to_have_count(0)
    assert json.loads(page.evaluate("localStorage.getItem('virtual-ride:antDevices')")) == []


@pytest.mark.django_db(transaction=True)
def test_an_unplugged_stick_is_said_and_its_sensors_come_back_as_it_is_plugged_in_again(page: Page, live_server):
    _chooser_with_a_strap(page, live_server)
    page.locator("#antList li button").click()
    page.click("#btnAntClose")
    page.evaluate("fakeStick.unplug()")
    expect(page.locator("#btHint")).to_have_text(page.evaluate("t('ant.stickGone')"))
    page.evaluate("fakeStick.sent = []; fakeStick.plug()")
    _opened(page)
    page.evaluate("takeTime(5100), Ant.check(performance.now())")
    _hear(page, 120, STRAP, _beat(2, 2048, 1024, 66))
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.online')"))


@pytest.mark.django_db(transaction=True)
def test_a_stick_another_program_holds_is_said_with_the_browser_s_words(page: Page, live_server):
    page.add_init_script(_STICK)
    page.add_init_script("fakeStick.refuse = new DOMException('Unable to claim interface.', 'NetworkError')")
    _trainer_in_its_menu(page, live_server)
    page.click("#btnAnt")
    said = page.evaluate(
        "t('ant.stickFailed') + ' ' + t('bt.why', { msg: 'NetworkError: Unable to claim interface.' })"
    )
    expect(page.locator("#btHint")).to_have_text(said)
    expect(page.locator("#antM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_list_of_sticks_closed_with_none_chosen_says_what_it_takes(page: Page, live_server):
    """(the maintainer, 2026-12-26) a phone with ANT+ of its own opened the browser's empty list, and closing it said
    nothing: no page reaches that one."""
    page.add_init_script(_STICK)
    page.add_init_script(
        """{ const give = navigator.usb.requestDevice; fakeStick.none = true;
             navigator.usb.requestDevice = async options => {
                 if (fakeStick.none) throw new DOMException('No device selected.', 'NotFoundError');
                 return give(options); }; }"""
    )
    _trainer_in_its_menu(page, live_server)
    at_first = page.locator("#btHint").inner_text()
    page.click("#btnAnt")
    expect(page.locator("#btHint")).to_have_text(page.evaluate("t('ant.notChosen')"))
    expect(page.locator("#antM")).to_be_hidden()
    # the app runs on a computer: no word of a phone's there
    page.evaluate("() => { window.desktop = {}; Ant.choose(); }")
    expect(page.locator("#btHint")).to_have_text(page.evaluate("t('ant.notChosenApp')"))
    # a stick chosen after all: the words on none chosen are over (review)
    page.evaluate("() => { window.desktop = undefined; fakeStick.none = false; }")
    _listening(page)
    expect(page.locator("#btHint")).to_have_text(at_first)


@pytest.mark.django_db(transaction=True)
def test_closing_the_chooser_with_nothing_connected_lets_the_stick_go(page: Page, live_server):
    _chooser_with_a_strap(page, live_server)
    page.click("#btnAntClose")
    page.wait_for_function("fakeStick.claimed === false", polling=_POLL)
    # opened again, the browser's chooser is not: the stick is the site's already, and it listens at once
    page.evaluate("fakeStick.sent = []")
    page.click("#btnAnt")
    _opened(page)
    expect(page.locator("#antM")).to_be_visible()
    assert page.evaluate("fakeStick.asked") == 1


@pytest.mark.django_db(transaction=True)
def test_what_the_stick_sends_is_read_whole_however_it_comes(page: Page, live_server):
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate(
        """() => {
            const ok = [...antMessage(0x40, [0, 0x46, 0])], other = [...antMessage(0x6F, [0x20])];
            const bad = [...ok]; bad[4] ^= 1;
            const read = bytes => {
                const r = antMessages(new Uint8Array(bytes));
                return [r.found.map(m => [m[0], [...m[1]]]), [...r.rest]];
            };
            return [
                read([0x00, 0x13, ...ok, ...other]),      // noise before, two whole messages
                read([...bad, ...other]),                 // a message whose checksum is wrong is passed over
                read([...ok.slice(0, 4)]),                // half a message waits for the rest
                read([0xA4, 200, 1, 2, 3, ...other]),     // a length no message has
            ];
        }"""
    )
    assert found == [
        [[[0x40, [0, 0x46, 0]], [0x6F, [0x20]]], []],
        [[[0x6F, [0x20]]], []],
        [[], [0xA4, 3, 0x40, 0]],
        [[[0x6F, [0x20]]], []],
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_chooser_fits_a_narrow_phone_and_nothing_in_it_moves_as_sensors_come(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _chooser_with_a_strap(page, live_server, lang)
    close = page.locator("#btnAntClose").bounding_box()
    _hear(page, 11, 12345, _power(180, 85))
    _hear(page, 121, 777, _turns(10, 1024, 100, 1024))
    for number in range(1, 5):
        _hear(page, 120, number, _beat(1, 1024, 0, 60 + number))
    expect(page.locator("#antList li")).to_have_count(7)
    assert page.locator("#btnAntClose").bounding_box() == close
    # a row keeps its room as its button turns from Connect to Disconnect and as its readings go (review, 2026-12-05:
    # a kind's name wrapped anew and the rows under it moved 32 px)
    tops = (
        "() => [...document.querySelectorAll('#antList li')].map(li => li.offsetTop)"  # the list scrolls: its own room
    )
    before = page.evaluate(tops)
    page.locator("#antList li").nth(2).locator("button").click()
    page.evaluate("takeTime(6000), Ant.check(performance.now())")
    assert page.evaluate(tops) == before
    cut = page.evaluate(
        """() => [...document.querySelectorAll('#antM .card *')].filter(e => e.scrollWidth > e.clientWidth + 1
            && getComputedStyle(e).overflowX !== 'auto')
            .map(e => e.tagName + '.' + e.className + ' ' + e.textContent.slice(0, 30))"""
    )
    assert cut == [], cut
    small = page.evaluate(
        """() => [...document.querySelectorAll('#antM .btn')].filter(b => b.offsetParent)
            .map(b => [b.textContent, b.getBoundingClientRect().height])
            .filter(([, h]) => h < 44)"""
    )
    assert small == [], small
    # every kind's name whole beside its button or over it: a power meter's lost a letter to the next line (review)
    _hear(page, 122, 779, _turns(11, 1792, 102, 2048))
    _hear(page, 123, 778, _turns(11, 1792, 102, 2048))
    expect(page.locator("#antList li")).to_have_count(9)
    page.evaluate("() => { document.body.offsetHeight; return document.fonts.ready.then(() => true); }")
    broken = {}
    for width in (_PHONE_FRAME["width"], 320, 336, 366, 412):
        page.set_viewport_size({"width": width, "height": 700})
        broken[width] = page.evaluate(_BROKEN)
    assert not any(broken.values()), broken


@pytest.mark.django_db(transaction=True)
def test_coming_back_to_the_page_leaves_an_ant_sensor_as_it_was(page: Page, live_server):
    """Review, 2026-12-05: the page coming back looked for a dropped Bluetooth link on every device, and an ANT+
    sensor, which has none, went into Bluetooth's reconnecting for good, a toast each try."""
    _chooser_with_a_strap(page, live_server)
    page.locator("#antList li button").click()
    page.click("#btnAntClose")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(1500)  # Bluetooth's first try again came a second on
    assert page.evaluate(f"(d => [d.status, !!d.reconnecting, d.retries])(Ant.heard.get('ant:120:{STRAP}'))") == [
        "online",
        False,
        0,
    ]
    assert page.evaluate("Sensors.hr()") == 62


@pytest.mark.django_db(transaction=True)
def test_a_stick_pulled_out_while_the_chooser_is_open_is_said_there_and_listened_to_again(page: Page, live_server):
    """Review, 2026-12-05: with no sensor connected yet, nothing was said and the stick plugged in again stayed shut."""
    _chooser_with_a_strap(page, live_server)
    page.evaluate("fakeStick.unplug()")
    expect(page.locator("#antWait")).to_have_text(page.evaluate("t('ant.stickGone')"))
    expect(page.locator("#antWait")).to_be_visible()
    page.evaluate("fakeStick.sent = []; fakeStick.plug()")
    _opened(page)
    expect(page.locator("#antWait")).to_be_hidden()  # the rows heard before are there: no line above them
    _hear(page, 11, 12345, _power(180, 85))
    expect(page.locator("#antList li")).to_have_count(2)


@pytest.mark.django_db(transaction=True)
def test_the_chooser_opened_again_as_the_stick_closes_waits_for_it_to_close(page: Page, live_server):
    """Review, 2026-12-05: Chrome refuses to open a device while it closes; a tap right after Close said the stick
    was held by another program."""
    _chooser_with_a_strap(page, live_server)
    page.evaluate(
        """() => {
            const d = fakeStick.device, close = d.close.bind(d), open = d.open.bind(d);
            d.close = async () => {
                d.closing = true; await new Promise(r => setTimeout(r, 300)); d.closing = false; return close();
            };
            d.open = async () => {
                const busy = 'An operation that changes the device state is in progress.';
                if (d.closing) throw new DOMException(busy, 'InvalidStateError');
                return open();
            };
        }"""
    )
    page.click("#btnAntClose")
    page.evaluate("fakeStick.sent = []")
    page.click("#btnAnt")
    _opened(page)  # once it has closed, not refused as held by another program
    _hear(page, 120, STRAP, _beat(2, 2048, 1024, 63))
    expect(page.locator("#antList li")).to_have_count(1)
    expect(page.locator("#btHint")).not_to_contain_text("InvalidStateError")


@pytest.mark.django_db(transaction=True)
def test_ticking_connect_automatically_with_only_ant_sensors_shows_no_bluetooth_warning(page: Page, live_server):
    """Review, 2026-12-05: in a Chrome that reopens no Bluetooth device by itself, the box's red warning said nothing
    would connect, while the member's ANT+ strap connected that very moment."""
    saved = [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}]
    page.add_init_script(_STICK)
    page.add_init_script(
        "Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice() {} }, configurable: true })"
    )
    page.add_init_script(
        f"fakeStick.granted = true; localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))})"
    )
    _trainer_in_its_menu(page, live_server)
    page.check("#btAuto")
    _opened(page)
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.connecting')"))
    expect(page.locator("#btHint")).not_to_have_text(page.evaluate("t('bt.autoBlocked')"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("lang", "width", "height"), [("kk", 640, 360), ("en", 568, 320)])
def test_the_chooser_s_close_is_in_sight_on_a_phone_held_sideways(page: Page, live_server, lang, width, height):
    """Review, 2026-12-05: the card was taller than a phone held sideways and its only way out was below it."""
    page.set_viewport_size({"width": width, "height": height})
    _chooser_with_a_strap(page, live_server, lang)
    _hear(page, 11, 12345, _power(180, 85))
    _hear(page, 121, 777, _turns(10, 1024, 100, 1024))
    expect(page.locator("#antList li")).to_have_count(3)
    on_top = page.evaluate(
        """() => { const r = $('#btnAntClose').getBoundingClientRect();
            return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) === $('#btnAntClose')
                && r.bottom <= innerHeight; }"""
    )
    assert on_top


@pytest.mark.django_db(transaction=True)
def test_remembered_sensors_connect_through_a_stick_plugged_in_after_the_page_opened(page: Page, live_server):
    """Review, 2026-12-05: with Connect automatically on, a stick plugged in late connected nothing until a tap."""
    saved = [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}]
    page.add_init_script(_STICK)
    page.add_init_script(
        f"""fakeStick.granted = true; fakeStick.plugged = false;
        localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))});
        localStorage.setItem('virtual-ride:btAuto', 'true');"""
    )
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.notConnected')"))
    assert page.evaluate("fakeStick.sent") == []
    page.evaluate("fakeStick.plug()")
    _opened(page)
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 70))
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.online')"))
    assert page.evaluate("[fakeStick.asked, Sensors.hr()]") == [0, 70]


@pytest.mark.django_db(transaction=True)
def test_a_remembered_sensor_not_heard_yet_is_not_in_the_chooser_until_it_is(page: Page, live_server):
    """Review, 2026-12-05: a remembered strap connecting with the page was listed as heard, and Listening went."""
    saved = [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}]
    page.add_init_script(_STICK)
    page.add_init_script(
        f"""fakeStick.granted = true;
        localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))});
        localStorage.setItem('virtual-ride:btAuto', 'true');"""
    )
    _trainer_in_its_menu(page, live_server)
    _opened(page)
    page.click("#btnAnt")
    expect(page.locator("#antWait")).to_be_visible()
    expect(page.locator("#antList li")).to_have_count(0)
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 70))
    expect(page.locator("#antList li button")).to_have_text(page.evaluate("t('dev.disconnect')"))  # the ride's already
    expect(page.locator("#antWait")).to_be_hidden()
    assert page.evaluate("Sensors.hr()") == 70


@pytest.mark.django_db(transaction=True)
def test_a_sensor_heard_again_after_a_long_silence_reads_its_wheel_anew(page: Page, live_server):
    """Review, 2026-12-05: a wheel's 16-bit event time goes round in 64 s; read against the last one from before a
    70 s silence, the first page after it made 3500 turns a minute."""
    _chooser_with_a_strap(page, live_server)
    _hear(page, 123, 9, [0, 0, 0, 0, 0x00, 0x00, 0, 0])
    _hear(page, 123, 9, [0, 0, 0, 0, 0x00, 0x04, 5, 0])  # 5 turns in a second: 300 a minute
    page.wait_for_function("Ant.heard.get('ant:123:9') && Ant.heard.get('ant:123:9').wheelRpm === 300", polling=_POLL)
    page.evaluate("takeTime(70000), Ant.check(performance.now())")
    # the stick out for 70 s while the wheel went on at 300 a minute: 350 turns more, and its time gone round to 6 s
    _hear(page, 123, 9, [0, 0, 0, 0, 0x00, 0x1C, 0x63, 0x01])
    page.wait_for_function("Ant.heard.get('ant:123:9').status === 'online'", polling=_POLL)
    assert page.evaluate("Ant.heard.get('ant:123:9').wheelRpm") <= 300


@pytest.mark.django_db(transaction=True)
def test_a_remembered_meter_not_heard_leaves_the_ride_s_mode_as_it_was(page: Page, live_server):
    """Review, 2026-12-05: a remembered ANT+ meter on another bike made the ride one on power at 0 W."""
    saved = [{"id": "ant:11:12345", "type": 11, "number": 12345}]
    page.add_init_script(_STICK)
    page.add_init_script(
        f"""fakeStick.granted = true;
        localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))});
        localStorage.setItem('virtual-ride:btAuto', 'true');"""
    )
    _trainer_in_its_menu(page, live_server)
    _opened(page)
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.connecting')"))
    assert page.evaluate("[Sensors.mode(), Sensors.power()]") == ["demo", None]
    _hear(page, 11, 12345, _power(180, 85))
    page.wait_for_function("Sensors.mode() === 'power'", polling=_POLL)
    assert page.evaluate("Sensors.power()") == 180


@pytest.mark.django_db(transaction=True)
def test_a_meter_s_row_keeps_its_lines_when_its_cadence_comes_late(page: Page, live_server):
    """Review, 2026-12-05: a crank meter heard first on a torque page grew a line once its cadence came, the rows
    under it moving 15 px."""
    page.set_viewport_size(_PHONE_FRAME)
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server, "kk")
    _listening(page)
    _hear(page, 11, 12345, [0x12, 1, 2, 90, 0, 0, 0, 0])
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 62))
    expect(page.locator("#antList li")).to_have_count(2)
    page.evaluate("renderAnt()")
    tops = "() => [...document.querySelectorAll('#antList li')].map(li => li.offsetTop)"
    before = page.evaluate(tops)
    _hear(page, 11, 12345, _power(180, 85))
    page.evaluate("renderAnt()")
    expect(page.locator("#antList li").first.locator(".dev-vals")).to_contain_text(
        page.evaluate("readingText('cadence', 85)")
    )
    assert page.evaluate(tops) == before


@pytest.mark.django_db(transaction=True)
def test_a_sensor_that_says_its_maker_is_named_by_it_and_remembered_so(page: Page, live_server):
    """(the maintainer, 2026-12-05) "ANT+: Garmin ...": a strap's maker on its page 2, a power meter's on page 80;
    one whose maker the page does not know keeps its number alone."""
    _chooser_with_a_strap(page, live_server)
    _hear(page, 120, STRAP, [0x82, 1, 0x34, 0x12, 0x00, 0x04, 1, 62])  # page 2, its toggle set: maker 1
    _hear(page, 11, 12345, [0x50, 0xFF, 0xFF, 1, 69, 0, 0x10, 0])  # page 80: maker 69
    _hear(page, 11, 777, [0x50, 0xFF, 0xFF, 1, 0xF0, 0x0F, 0, 0])  # a maker the page does not know
    rows = page.locator("#antList li small")
    expect(rows).to_have_text([f"ANT+: Garmin {STRAP}", "ANT+: Stages 12345", "ANT+: 777"])
    page.locator("#antList li button").first.click()
    page.click("#btnAntClose")
    expect(page.locator("#devList li b")).to_have_text(f"ANT+: Garmin {STRAP}")
    assert json.loads(page.evaluate("localStorage.getItem('virtual-ride:antDevices')")) == [
        {"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP, "maker": 1}
    ]
    page.locator("#devList li button").click()  # Disconnect: remembered under the same name
    expect(page.locator("#devList li.saved b")).to_have_text(f"ANT+: Garmin {STRAP}")


@pytest.mark.django_db(transaction=True)
def test_what_is_connected_before_the_site_says_who_rides_goes_with_the_rider_it_names(page: Page, live_server):
    """Review, 2026-12-05: a device connected, or Connect automatically ticked, before the site said who rides was
    kept for the guest -- the member's next visit did not find it, a guest's on that browser did. Bluetooth's too."""
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    before, after = page.evaluate(
        """() => {
            const keys = ks => ks.map(k => localStorage.getItem('virtual-ride:' + k));
            // the page as it is before the site's answer: no rider known yet
            Sensors.known = false; Sensors.rider = null; Sensors.saved = []; Ant.saved = [];
            ['devices', 'antDevices', 'btAuto'].forEach(k => localStorage.removeItem('virtual-ride:' + k));
            Sensors.remember({ dev: { id: 'bt-1', name: 'HRM Pro' } });
            const strap = new AntDev(120, 541169);
            Ant.connect(strap); Sensors.devs = Sensors.devs.filter(d => d !== strap);
            Sensors.setAuto(true);
            const before = keys(['devices', 'antDevices', 'btAuto']);
            Sensors.start(42);
            return [before, keys(['devices:42', 'antDevices:42', 'btAuto:42', 'devices', 'antDevices', 'btAuto'])];
        }"""
    )
    assert before == [None, None, None]  # nothing kept for a guest meanwhile
    assert json.loads(after[0]) == [{"id": "bt-1", "name": "HRM Pro"}]
    assert json.loads(after[1]) == [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}]
    assert after[2:] == ["true", None, None, None]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_two_connect_buttons_share_a_row_on_a_narrow_phone(page: Page, live_server, lang):
    page.add_init_script(_STICK)
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    tops = page.evaluate("[$('#btnConnect').getBoundingClientRect().top, $('#btnAnt').getBoundingClientRect().top]")
    assert tops[0] == tops[1], tops
    # each label inside its frame, in two lines at most (the interface's rule 10; review, 2026-12-05: at 296 px the
    # Russian ran past its frame and the Kazakh took three lines)
    fits = page.evaluate(
        """() => ['#btnConnect', '#btnAnt'].map(id => {
            const b = $(id), r = document.createRange(); r.selectNodeContents(b);
            const lines = new Set([...r.getClientRects()].map(x => Math.round(x.top))).size;
            return [id, b.scrollWidth <= b.clientWidth, lines];
        })"""
    )
    assert all(inside and lines <= 2 for _, inside, lines in fits), fits


@pytest.mark.django_db(transaction=True)
def test_connect_automatically_ticked_before_the_site_says_who_rides_is_judged_once_it_has(page: Page, live_server):
    """Review, 2026-12-06: ticked before the site's answer, the box was judged by lists not read yet, and a member whose
    only sensors are ANT+ got Bluetooth's warning (seen on WebKit under load)."""
    saved = [{"id": f"ant:120:{STRAP}", "type": 120, "number": STRAP}]
    page.add_init_script(_STICK)
    page.add_init_script(
        "Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice() {} }, configurable: true })"
    )
    page.add_init_script(
        f"fakeStick.granted = true; localStorage.setItem('virtual-ride:antDevices', {json.dumps(json.dumps(saved))})"
    )
    _trainer_in_its_menu(page, live_server)
    page.evaluate("Sensors.known = false; Sensors.saved = []; Ant.saved = []; btHint(''); Sensors.setAuto(true)")
    expect(page.locator("#btHint")).not_to_have_text(page.evaluate("t('bt.autoBlocked')"))
    page.evaluate("Sensors.start(null)")
    _opened(page)
    expect(page.locator("#devList li small")).to_have_text(page.evaluate("t('dev.connecting')"))
    expect(page.locator("#btHint")).not_to_have_text(page.evaluate("t('bt.autoBlocked')"))


# a power meter, and what the page sends to calibrate it: an acknowledged message (0x5E) on channel 1 -- channel 0 only
# listens in the scan --, the meter's id as the stick heard it, the calibration page's request
METER = 12345
_METER_NAME = f"ANT+: {METER}"
_ZERO_ASKED = [0x5E, 1, 0x39, 0x30, 11, 1, 0x01, 0xAA, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]


def _zero_answer(how: int, number: int) -> list[int]:
    """A meter's answer to a calibration: 0xAC done, 0xAF failed; the offset it found, or an error's number."""
    return [0x01, how, 0xFF, 0xFF, 0xFF, 0xFF, number & 255, (number >> 8) & 255]


def _asked(page: Page) -> list[list[int]]:
    return page.evaluate("fakeStick.sent.filter(m => m[0] === 0x5E)")


def _with_a_meter(page: Page, live_server) -> None:
    """The trainer in its menu, a power meter heard over ANT+ connected."""
    page.add_init_script(_STICK)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Sensors.known", polling=_POLL)
    _listening(page)
    _hear(page, 11, METER, _power(180, 85))
    page.locator("#antList li button").click()
    page.click("#btnAntClose")


_LEGS = "[Sensors.power(), Math.round(Sensors.crank())]"


@pytest.mark.django_db(transaction=True)
def test_watts_no_rider_gives_are_not_taken_and_the_ones_before_them_stand(page: Page, live_server):
    """(the maintainer's ride of 2026-12-27) A meter sent some 12 000 W at 7 rpm for a second and a half: 3434 W over
    5 s and a top speed of 76 km/h were kept as records. A Bluetooth meter's and a smart trainer's are read alike."""
    _with_a_meter(page, live_server)
    # below nothing too, which an ANT+ page's two bytes read as 65 000 and more
    for count, watts in enumerate((12000, 3001, 65535), 2):
        _hear(page, 11, METER, _power(watts, 7, count))
    page.wait_for_function("!fakeStick.inbox.length", polling=_POLL)
    assert page.evaluate(_LEGS) == [180, 85]
    _hear(page, 11, METER, _power(3000, 110, 5))
    page.wait_for_function(f"{_LEGS}.join() === '3000,110'", polling=_POLL)
    read = page.evaluate(
        """() => { const packet = bytes => new DataView(new Uint8Array(bytes).buffer);
            const word = w => [w & 255, (w >> 8) & 255];
            const meter = new BLEDev({ id: 'm' }), trainer = new BLEDev({ id: 't' });
            return [200, 12000, 210].map(w => { meter.onCP(packet([0, 0, ...word(w)]));
              trainer.onIBD(packet([65, 0, ...word(w)])); return [meter.powerV, trainer.powerV]; }); }"""
    )
    assert read == [[200, 200], [200, 200], [210, 210]], read


@pytest.mark.django_db(transaction=True)
def test_a_meter_whose_pedals_stand_still_reads_0_though_it_goes_on_sending_its_last_page(page: Page, live_server):
    """(the maintainer, 2026-12-27) Off the bike, 70-80 W went on being shown; their ride ended in a minute of 39 W at
    31 rpm."""
    _with_a_meter(page, live_server)
    page.evaluate("takeTime(2900)")
    _hear(page, 11, METER, _power(180, 85))
    page.wait_for_function("!fakeStick.inbox.length", polling=_POLL)
    assert page.evaluate(_LEGS) == [180, 85]  # a slow turn of the pedals is no stop
    page.evaluate("takeTime(200)")
    _hear(page, 11, METER, _power(180, 85))
    page.wait_for_function(f"{_LEGS}.join() === '0,0'", polling=_POLL)
    # the same watts again, a new reading by its count: ridden at once
    _hear(page, 11, METER, _power(180, 85, 2))
    page.wait_for_function(f"{_LEGS}.join() === '180,85'", polling=_POLL)


# the wait before a meter that heard the request is asked again, cut short
_ASKED_AGAIN_SOON = """() => { const real = setTimeout;
  window.setTimeout = (f, ms) => real(f, ms === ANT_ZERO_AGAIN_MS ? 100 : ms); }"""


def _calibrate(page: Page) -> None:
    page.locator("#devList").get_by_role("button", name=_said(page, "dev.zero")).click()
    page.locator("#btnZeroGo").click()


@pytest.mark.django_db(transaction=True)
def test_a_power_meter_heard_over_ant_plus_is_calibrated_and_names_its_offset(page: Page, live_server):
    """(the maintainer, 2026-12-24) Calibrate on its card, in the window a Bluetooth meter's opens: the request goes to
    that meter, the stick listening on, and the meter's own number comes back. A strap has no such button."""
    _with_a_meter(page, live_server)
    page.click("#btnAnt")
    _hear(page, 120, STRAP, _beat(1, 1024, 0, 62))
    page.locator(f"#antList li[data-id='ant:120:{STRAP}'] button").click()
    page.click("#btnAntClose")
    expect(page.locator("#devList li")).to_have_count(2)
    expect(page.locator("#devList .zero-ask")).to_have_count(1)
    page.locator("#devList").get_by_role("button", name=_said(page, "dev.zero")).click()
    expect(page.locator("#zeroTitle")).to_have_text(_said(page, "zero.title", name=_METER_NAME))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.ready"))
    assert _asked(page) == []  # nothing asked of the meter until Start
    page.locator("#btnZeroGo").click()
    page.wait_for_function("fakeStick.sent.some(m => m[0] === 0x5E)", polling=_POLL)
    # silent while it measures, longer than a sensor out of reach is: not taken for a lost one, the calibration going on
    page.evaluate("takeTime(6000), Ant.check(performance.now())")
    meter = page.locator("#devList li", has_text=_METER_NAME)
    expect(meter.locator("small").first).to_have_text(_said(page, "dev.online"))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doing", name=_METER_NAME))
    _hear(page, 11, METER, _zero_answer(0xAC, 914))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_METER_NAME, v=914))
    expect(meter.locator(".zero-said")).to_have_text(_card_line(page, "zero.cardDoneAt", v=914))
    assert _asked(page) == [_ZERO_ASKED]
    page.evaluate("takeTime(6000), Ant.check(performance.now())")  # and once it is over, silence is silence again
    expect(meter.locator("small").first).to_have_text(_said(page, "dev.reconnecting"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("how", "number", "words", "values"),
    [
        (0xAF, 7, "zero.failed", {}),
        (0xAC, 0, "zero.done", {}),  # a 0 names no offset (the maintainer, 2026-12-16)
        (0xAC, -12, "zero.doneAt", {"v": -12}),
    ],
)
def test_how_an_ant_plus_meter_s_calibration_went_is_said(page: Page, live_server, how, number, words, values):
    _with_a_meter(page, live_server)
    _hear(page, 11, METER, _zero_answer(0xAC, 500))  # an answer to another display's request: nobody here waits for it
    _calibrate(page)
    _hear(page, 11, METER, _power(0, 0))  # its power goes on until its answer
    _hear(page, 11, METER, _zero_answer(how, number))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, words, name=_METER_NAME, **values))


@pytest.mark.django_db(transaction=True)
def test_a_calibration_started_on_a_bike_computer_is_on_the_meter_s_card_too(page: Page, live_server):
    _with_a_meter(page, live_server)
    said = page.locator("#devList .zero-said")
    expect(said).to_have_count(0)
    _hear(page, 11, METER, _zero_answer(0xAC, 914))
    expect(said).to_have_text(_card_line(page, "zero.cardDoneAt", v=914))
    expect(page.locator("#zeroM")).to_be_hidden()
    assert _asked(page) == []
    # its word again, over and over for some seconds: that calibration still, at its time
    first = page.evaluate("Sensors.devs[0].zeroed.at")
    page.evaluate("takeTime(3000)")
    _hear(page, 11, METER, _zero_answer(0xAC, 914))
    assert page.evaluate("Sensors.devs[0].zeroed.at") == first
    # and one that failed, a while after
    page.evaluate("takeTime(60000)")
    _hear(page, 11, METER, _zero_answer(0xAF, 7))
    expect(said).to_have_text(_card_line(page, "zero.cardFailed"))
    expect(said).to_have_class("zero-said warn")


@pytest.mark.django_db(transaction=True)
def test_a_calibration_s_request_is_sent_again_until_the_meter_hears_and_answers_it(page: Page, live_server):
    """The ANT+ profile's own rule: a request that did not get through is sent again, and so is one the meter heard and
    left unanswered."""
    _with_a_meter(page, live_server)
    page.evaluate("fakeStick.tells = [[1, 6], [1, 5]]")
    _calibrate(page)
    page.wait_for_function("fakeStick.sent.filter(m => m[0] === 0x5E).length === 2", polling=_POLL)
    _hear(page, 11, METER, _zero_answer(0xAC, 914))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_METER_NAME, v=914))
    # heard at once and not answered
    page.evaluate(_ASKED_AGAIN_SOON)
    page.locator("#btnZeroGo").click()
    page.wait_for_function("fakeStick.sent.filter(m => m[0] === 0x5E).length >= 4", polling=_POLL)
    _hear(page, 11, METER, _zero_answer(0xAC, 915))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_METER_NAME, v=915))
    assert all(asked == _ZERO_ASKED for asked in _asked(page))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("tells", "got"),
    [
        ([[1, 5]], {"why": "silent"}),
        ([[1, 6]], {"why": "silent"}),
        ([[1, 5], None], {"why": "silent"}),  # the meter heard it once: what the stick says after is no refusal
        ([[0x5E, 0x28]], {"why": "refused", "msg": "the ANT+ stick answered 0x5e with 0x28"}),
    ],
)
def test_a_meter_that_does_not_answer_is_told_from_a_stick_that_does_not_send(page: Page, live_server, tells, got):
    _with_a_meter(page, live_server)
    page.evaluate(_ASKED_AGAIN_SOON)
    page.evaluate(f"fakeStick.tells = {json.dumps(tells)}")
    assert page.evaluate("Sensors.devs[0].setZero(400)") == got


@pytest.mark.django_db(transaction=True)
def test_a_request_waits_for_the_meter_to_speak_and_a_quiet_meter_is_not_laid_on_the_stick(page: Page, live_server):
    """(review, 2026-12-24) The stick sends the request as the meter next speaks, seconds on where few of its messages
    are heard: after one second it was taken for lost and sent again, and the words blamed the stick."""
    _with_a_meter(page, live_server)
    page.evaluate("fakeStick.tells = [null]")
    got = page.evaluate(
        "() => { setTimeout(() => fakeStick.put(0x40, [1, 1, 5]), 1500); return Sensors.devs[0].setZero(3500); }"
    )
    assert (got, len(_asked(page))) == ({"why": "silent"}, 1)  # heard, and then not answered
    page.evaluate(_ASKED_AGAIN_SOON)
    page.evaluate("takeTime(1000)")  # not a word from it since
    assert page.evaluate("Sensors.devs[0].setZero(400)") == {"why": "silent"}
    _hear(page, 11, METER, _power(180, 85))
    refused = {"why": "refused", "msg": "the ANT+ stick did not answer 0x5e"}
    assert page.evaluate("Sensors.devs[0].setZero(400)") == refused  # it spoke, and the stick sent nothing


@pytest.mark.django_db(transaction=True)
def test_a_calibration_ends_as_the_stick_is_pulled_out_or_the_meter_disconnected(page: Page, live_server):
    _with_a_meter(page, live_server)
    _calibrate(page)
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doing", name=_METER_NAME))
    page.evaluate("fakeStick.unplug()")
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.gone", name=_METER_NAME))
    expect(page.locator("#btnZeroGo")).to_be_disabled()
    page.locator("#btnZeroClose").click()
    page.evaluate("fakeStick.plug()")
    page.wait_for_function("!!Ant.usb && !Ant.opening", polling=_POLL)
    _hear(page, 11, METER, _power(180, 85))
    page.evaluate("void Sensors.devs[0].setZero().then(got => { window.zeroGot = got; })")
    page.evaluate("Sensors.remove(Sensors.devs[0])")
    page.wait_for_function("window.zeroGot && zeroGot.why === 'gone'", polling=_POLL)


@pytest.mark.django_db(transaction=True)
def test_an_ant_plus_meter_ticked_so_offers_its_calibration_as_it_connects_but_not_as_it_wakes(page: Page, live_server):
    """The box on its card, kept with the settings by the meter's number, the same in every browser: Connect in the
    chooser opens the window by itself, and a remembered meter's does once the stick hears it."""
    _with_a_meter(page, live_server)
    page.locator("#devList").get_by_role("checkbox", name=_said(page, "zero.ask")).check()
    assert page.evaluate("settings.zeroOnConnect") == [f"ant:11:{METER}"]
    window = page.locator("#zeroM")
    expect(window).to_be_hidden()
    # asleep, and awake again
    page.evaluate("takeTime(6000), Ant.check(performance.now())")
    _hear(page, 11, METER, _power(180, 85))
    expect(page.locator("#devList li small").first).to_have_text(_said(page, "dev.online"))
    expect(window).to_be_hidden()
    # disconnected, and connected again in the chooser, the stick having heard it all along
    page.click("#btnAnt")
    row = page.locator("#antList li button")
    row.click()
    row.click()
    expect(window).to_be_visible()
    page.locator("#btnZeroClose").click()
    page.click("#btnAntClose")
    # disconnected, the stick let go, and connected as a remembered one: once it is heard
    page.evaluate("Sensors.remove(Sensors.devs[0])")
    page.wait_for_function("!Ant.usb && !fakeStick.device.opened", polling=_POLL)
    page.locator("#devList li").get_by_role("button", name=_said(page, "dev.connectSaved")).click()
    expect(page.locator("#devList li small").first).to_have_text(_said(page, "dev.connecting"))
    expect(window).to_be_hidden()
    _hear(page, 11, METER, _power(180, 85))
    expect(window).to_be_visible()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.ready"))
