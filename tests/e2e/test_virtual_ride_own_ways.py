"""A smart trainer that knows no FTMS -- a ThinkRider X5 Neo, a Tacx NEO, a Wahoo from before 2020 -- rides the route by
its maker's own way: it was taken for a power meter, its climbs never came to the pedals and the page said nothing (a
rider at 100 %, 2026-12-25). Its messages byte by byte, worked out by hand from the makers' and the open projects'
descriptions."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _ON_A_COMPUTER, _ride_alone, trainer_page

# A trainer as Bluetooth shows it, with no FTMS: its power, and its maker's point that writes down what it is told.
# kind: "tacx"; "quiet", one that takes writes without an answer alone; "wahoo"; "meter", a power meter, no such point;
# "ftms", one with the standard; "both", a ThinkRider with the standard and Tacx's way; "flux", a Tacx with the two.
# told(grade, watts) has the page tell it the road, a second on
_TRAINER = """async kind => {
    Object.assign(globalThis, { settings: { difficulty: 100 }, toast() {}, updateModeUI() {},
        saveSettings() {} });
    const held = window.held = { written: [], lost: false }; let t = 10;
    const take = bytes => { if (held.lost) throw new Error('GATT operation failed'); held.written.push([...bytes]); };
    const char = more => ({ fns: [], addEventListener(name, fn) { this.fns.push(fn); }, async startNotifications() {},
        ...more });
    const answered = { properties: { write: true }, async writeValueWithResponse(bytes) { take(bytes); } };
    const quiet = { properties: { write: false, writeWithoutResponse: true },
        async writeValueWithResponse() { throw new Error('not permitted'); },
        async writeValueWithoutResponse(bytes) { take(bytes); },
        async startNotifications() { throw new Error('none'); } };
    const data = window.data = char();
    const standard = char({ async writeValueWithResponse(bytes) { take(bytes);
        setTimeout(() => standard.fns.forEach(fn => fn({ target: { value: new DataView(
            new Uint8Array([0x80, bytes[0], 1]).buffer) } })), 2); } });
    const tacx = { '6e40fec3-b5a3-f393-e0a9-e50e24dcca9e': char(kind === 'quiet' ? quiet : answered),
        '6e40fec2-b5a3-f393-e0a9-e50e24dcca9e': char({ async startNotifications() { held.heard = true; } }) };
    const services = {
        [0x1818]: { [0x2A63]: char(), [0x2A66]: char(),
            ...(kind === 'wahoo' ? { 'a026e005-0a7d-4ab3-97fa-f1500f9feb8b': char(answered) } : {}) },
        ...(['tacx', 'quiet', 'both', 'flux'].includes(kind) ? { '6e40fec1-b5a3-f393-e0a9-e50e24dcca9e': tacx } : {}),
        ...(['ftms', 'both', 'flux'].includes(kind) ? { [0x1826]: { [0x2AD2]: data, [0x2AD9]: standard } } : {})
    };
    const find = (from, uuid) => { const found = from[uuid] || from[parseInt(uuid, 16)];
        if (found) return found; throw new Error('none'); };
    const server = { async getPrimaryService(uuid) {
        const chars = find(services, uuid); return { async getCharacteristic(uuid) { return find(chars, uuid); } }; } };
    const trainer = window.trainer = new BLEDev({ name: kind === 'both' ? 'THINK X5' : 'trainer', addEventListener() {},
        gatt: { async connect() { return server; } } });
    Sensors.devs.push(trainer); await trainer.connect();
    held.woken = held.written.splice(0);
    // 80 kg on a bike of 9, 0.4 kg/m against 10 m/s of wind
    const rider = window.rider = { mass: 80, bike: 9, Crr: .004, CdA: .4, rho: 1, draft: 0, tail: -10 };
    // the devices' line under the list, each of its words handed over
    window.saidTo = hear => { const line = document.body.appendChild(document.createElement('p')); line.id = 'btHint';
        Object.defineProperty(line, 'textContent', { set: hear }); };
    window.told = async (grade, watts) => { held.written = []; Trainer.update(t += 1.01, grade, rider, watts);
        await new Promise(done => setTimeout(done, 40)); return held.written; };
}"""

# ANT's message: its start, its length, "broadcast", its channel, a page of FE-C, all of them XORed
_HEAD, _NO = [0xA4, 9, 0x4E, 5], 0xFF
_TACX = {
    "woken": [],
    # 80.00 kg; 9 kg in twentieths after the wheel's four bits; a wheel of 67 cm; no gear told
    "rider": [*_HEAD, 0x37, 0x40, 0x1F, _NO, 0x40, 0x0B, 67, 0, 0x79],
    # 0.40 kg/m; 36 km/h over 127; the drag whole
    "air": [*_HEAD, 0x32, _NO, _NO, _NO, _NO, 40, 163, 100, 0x3B],
    # a grade in hundredths over -200 %, the rolling resistance in 0.00005
    5: [*_HEAD, 0x33, _NO, _NO, _NO, _NO, 0x14, 0x50, 80, 0xC1],
    0: [*_HEAD, 0x33, _NO, _NO, _NO, _NO, 0x20, 0x4E, 80, 0xEB],
    # 200 W in quarters
    "power": [*_HEAD, 0x31, _NO, _NO, _NO, _NO, _NO, 0x20, 0x03, 0x0B],
}
_WAHOO = {
    "woken": [[0x20, 0xEE, 0xFC]],
    # 89.00 kg of rider and bike, 0.0040, 0.400 kg/m; it is not told the wind
    "rider": [0x43, 0xC4, 0x22, 0x28, 0, 0x90, 0x01],
    # a grade as a share of 100 % over -100 %, in 1/32768
    5: [0x46, 0x66, 0x86],
    0: [0x46, 0, 0x80],
    "power": [0x42, 0xC8, 0],
}


def _with_trainer(page: Page, kind: str) -> list[str]:
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    page.evaluate(_TRAINER, kind)
    return errors


@pytest.mark.parametrize(("kind", "says"), [("tacx", _TACX), ("quiet", _TACX), ("both", _TACX), ("wahoo", _WAHOO)])
def test_a_trainer_without_ftms_is_told_the_road_its_makers_way(page: Page, kind: str, says: dict):
    errors = _with_trainer(page, kind)
    who = [says[k] for k in ("rider", "air") if k in says]
    assert page.evaluate("[held.woken, trainer.ctrl, Sensors.trainer() === trainer]") == [says["woken"], True, True]
    assert page.evaluate("!!held.heard") == (kind != "wahoo")  # Tacx's pages listened to, as all that drive one do
    # who rides and the air with the first grade, then the grade alone until they change
    assert page.evaluate("told(5)") == [*who, says[5]]
    assert page.evaluate("[Trainer.info(), Trainer.trouble()]") == [5, None]
    assert page.evaluate("told(0)") == [says[0]]
    page.evaluate("rider.mass = 70")
    again = page.evaluate("told(5)")
    assert again[-1] == says[5] and len(again) == 2 and again[0][:-1] != who[0][:-1]
    page.evaluate("rider.mass = 80")
    # a workout's power held, and the road told whole after it
    assert page.evaluate("[Trainer.canErg(), trainer.ergRange]") == [True, [0, 2000]]
    assert page.evaluate("told(0, 200)") == [says["power"]]
    assert page.evaluate("Trainer.held") == 200
    assert page.evaluate("told(5)") == [*who, says[5]]
    # its zero is its own way's, not a power meter's: no Calibrate for it
    assert page.evaluate("trainer.zero") is None
    assert errors == [], errors


def test_a_trainer_that_rides_by_the_standard_goes_on_by_it(page: Page):
    errors = _with_trainer(page, "flux")
    # control asked for and the session started, then 5 % against 10 m/s of wind: 0.001 m/s, 0.01 %, 0.0001, 0.01 kg/m
    assert page.evaluate("[held.woken, trainer.way, trainer.ctrl]") == [[[0x00], [0x07]], None, True]
    assert page.evaluate("told(5)") == [[0x11, 0x10, 0x27, 0xF4, 0x01, 40, 40]]
    assert errors == [], errors


def test_a_trainer_told_its_makers_way_still_gives_its_readings_by_the_standard(page: Page):
    errors = _with_trainer(page, "both")
    # flags: the power after the speed; the pedals turning again after a rest tell the road at once, once
    ride = """watts => data.fns.forEach(fn => fn({ target: { value: new DataView(
        new Uint8Array([0x40, 0, 0, 0, watts, 0]).buffer) } }))"""
    page.evaluate(ride, 150)
    assert page.evaluate("[trainer.powerV, [...trainer.roles].sort()]") == [150, ["power", "trainer"]]
    page.evaluate("told(5)")
    page.evaluate("trainer.turnedAt = performance.now() - 6000")
    page.evaluate(ride, 200)
    assert page.evaluate("told(5)") == [_TACX[5]]
    assert page.evaluate("told(5)") == []
    assert errors == [], errors


def test_a_power_meter_stays_a_power_meter(page: Page):
    errors = _with_trainer(page, "meter")
    assert page.evaluate("[[...trainer.roles], trainer.ctrl, !!trainer.zero]") == [["power"], False, True]
    assert page.evaluate("told(5)") == []
    assert errors == [], errors


@pytest.mark.parametrize("kind", ["tacx", "wahoo", "ftms"])
def test_a_trainer_its_grades_do_not_reach_is_said_to_refuse_them(page: Page, kind: str):
    errors = _with_trainer(page, kind)
    page.evaluate("told(1)")
    page.evaluate("held.lost = true")
    # one lost now and then is only told again
    for _ in range(4):
        page.evaluate("told(5)")
        assert page.evaluate("Trainer.trouble()") is None
    page.evaluate("told(5)")
    assert page.evaluate("[Trainer.trouble(), Trainer.info()]") == ["refused", 1]
    # reached again: told whole, and nothing is said any more
    page.evaluate("held.lost = false")
    assert len(page.evaluate("told(5)")) == {"tacx": 3, "wahoo": 2, "ftms": 1}[kind]
    assert page.evaluate("[Trainer.trouble(), Trainer.info()]") == [None, 5]
    assert errors == [], errors


@pytest.mark.parametrize("kind", ["tacx", "wahoo", "ftms"])
def test_a_trainer_a_workouts_power_does_not_reach_is_said_to_refuse_it(page: Page, kind: str):
    errors = _with_trainer(page, kind)
    page.evaluate("() => { trainer.ergRange = [0, 2000]; held.lost = true; }")
    for _ in range(4):
        page.evaluate("told(0, 200)")
        assert page.evaluate("Trainer.trouble()") is None
    page.evaluate("told(0, 200)")
    assert page.evaluate("[Trainer.trouble(), Trainer.held]") == ["refused", None]
    page.evaluate("held.lost = false")
    assert len(page.evaluate("told(0, 200)")) == 1
    assert page.evaluate("[Trainer.trouble(), Trainer.held]") == [None, 200]
    assert errors == [], errors


def test_a_trainer_still_coming_in_is_told_nothing(page: Page):
    errors = _with_trainer(page, "tacx")
    # its link gone and back while the ride goes on, a frame before each of the page's requests: a phone does one thing
    # with a device at a time, and the road written meanwhile cost the trainer the readings being asked for
    page.evaluate(
        """async () => { const sub = trainer.sub; window.midway = 0; window.asked = 0; trainer.status = 'reconnecting';
            trainer.sub = async function (...of) {
                midway += (await told(5)).length; asked++; return sub.apply(this, of); };
            await trainer.connect(); }"""
    )
    assert page.evaluate("[asked > 0, midway, trainer.status]") == [True, 0, "online"]
    assert page.evaluate("told(5)") == [_TACX["rider"], _TACX["air"], _TACX[5]]
    assert errors == [], errors


def test_the_browsers_chooser_is_asked_for_the_makers_service_too(page: Page):
    errors = _with_trainer(page, "meter")
    service = "6e40fec1-b5a3-f393-e0a9-e50e24dcca9e"
    asked = page.evaluate(
        """async () => { let asked; const requestDevice = async options => {
                asked = options; throw new DOMException('closed', 'NotFoundError'); };
            Object.defineProperty(navigator, 'bluetooth', { configurable: true, value: { requestDevice } });
            await Sensors.add(); return asked; }"""
    )
    assert service in asked["optionalServices"] and len(asked["optionalServices"]) == 5
    assert any(service in f["services"] for f in asked["filters"])
    assert errors == [], errors


@pytest.mark.parametrize("added", [False, True], ids=["connect", "add"])
@pytest.mark.parametrize("asleep", [False, True], ids=["awake", "asleep"])
@pytest.mark.parametrize(
    ("kind", "again", "driven"), [("tacx", 1, True), ("both", 1, True), ("meter", 1, False), ("ftms", 0, False)]
)
def test_a_trainer_remembered_from_before_its_way_was_asked_for_is_to_be_chosen_again(
    page: Page, kind: str, again: int, driven: bool, asleep: bool, added: bool
):
    """Chrome opens a remembered device to the services asked for when it was chosen: a Tacx or a ThinkRider, whose own
    was not among them, came in by itself as a power meter, a ThinkRider with FTMS beside it as a trainer that does not
    change its resistance, and nothing was said (review, 2026-12-26) -- nor of one asleep as the page opened. A power
    meter says the same, once a visit; a trainer that rides by the standard is left alone. Chosen by "Add a device"
    while it stood there as a meter, it was "already connected" and stayed one (review, 2026-12-26)."""
    errors = _with_trainer(page, kind)
    page.evaluate("() => { " + _ON_A_COMPUTER + " }")
    said = page.evaluate(
        """async ([asleep, added]) => {
            const OWN = '6e40fec1-b5a3-f393-e0a9-e50e24dcca9e', out = [], listed = [], name = trainer.dev.name;
            let allowed = false, sleeps = asleep;
            saidTo(() => {}); toast = words => out.push(words); phase = 'countdown'; // said on the screen, each once
            const server = await trainer.dev.gatt.connect(), service = server.getPrimaryService;
            server.getPrimaryService = async uuid => { if (uuid === OWN && !allowed)
                throw new DOMException('Origin is not allowed to access the service.', 'SecurityError');
                return service(uuid); };
            const dev = { id: 'neo', name, addEventListener() {}, gatt: { connect: async () => {
                if (sleeps) { sleeps = false; throw new DOMException('Connection attempt failed.', 'NetworkError'); }
                return server; } } };
            Object.defineProperty(navigator, 'bluetooth', { configurable: true, value: {
                getDevices: async () => [dev],
                requestDevice: async options => { allowed = options.optionalServices.includes(OWN);
                    listed.push(dev.name); return dev; } } });
            const state = async () => {
                while (Sensors.devs[0].status !== 'online') await new Promise(done => setTimeout(done, 5));
                return [out.filter(words => words === t('bt.chooseAgain', { name })).length, listed.length,
                    !!Sensors.devs[0].way]; };
            Sensors.devs = []; await Sensors.open(dev, true); // with the page, by itself, or as it wakes
            if (asleep) Sensors.devs[0].wakeUp();
            const seen = [await state()];
            Sensors.devs[0].onDisc(); Sensors.devs[0].wakeUp(); seen.push(await state()); // its link gone and back
            for (let i = 0; i < 2; i++) { // chosen again, and by itself from then on
                if (added && !i) await Sensors.add();
                else { Sensors.devs = []; await Sensors.reopen({ id: 'neo', name }); }
                seen.push(await state()); }
            return seen;
        }""",
        [asleep, added],
    )
    chosen = 1 if added else again
    assert said == [[again, 0, False], [again, 0, False], [again, chosen, driven], [again, chosen, driven]], said
    assert errors == [], errors


@pytest.mark.django_db(transaction=True)
def test_the_word_that_a_trainer_is_to_be_chosen_again_stays_as_the_next_device_comes_in(page: Page):
    """The menu has one line for them all: a heart strap that came in half a second after the trainer wiped it off, and
    it is said once a visit. It names those still left: a trainer chosen again is named no more (review, 2026-12-26)."""
    errors = _with_trainer(page, "tacx")
    said = page.evaluate("""() => {
        const out = [], again = names => t('bt.chooseAgain', { name: names }), device = (id, role, unasked) =>
            ({ name: id, status: 'online', dev: { id }, roles: new Set([role]), way: null, unasked });
        const neo = device('Neo', 'power', true), meter = device('Meter', 'power', true);
        const strap = device('Strap', 'hr', false);
        saidTo(words => out.push(words)); phase = 'menu'; Sensors.devs = [neo, meter, strap];
        for (const d of [neo, strap, meter]) Sensors.cameIn(d, d.name + ' is in');
        Sensors.chooseAgain.delete('Neo'); neo.unasked = false; // chosen again
        for (const d of [neo, strap]) Sensors.cameIn(d, d.name + ' is in');
        meter.status = 'offline'; Sensors.cameIn(strap, 'Strap is in');
        return [out, [again('Neo'), again('Neo'), again('Neo, Meter'), again('Meter'), again('Meter'), 'Strap is in']];
    }""")
    assert said[0] == said[1], said
    assert errors == [], errors
