"""Sensors left alone until they fall asleep come back as they wake (issue #839): after ten or fifteen minutes in the
menu none did, in the app too, and "Find devices" did nothing until the page was opened anew. A browser gives each frame
one channel to its Bluetooth and, on a Mac, ends it for good when a device it was asked to connect has been silent for
three minutes: nothing asked in that frame is answered any more (seen in Chromium, with its own stand-in adapter)."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _ON_A_COMPUTER, _trainer_in_its_menu

STRAP, TRAINER, METER = "HRM Pro", "KICKR", "Stages"


@pytest.fixture(autouse=True)
def _a_browser_with_bluetooth(browser_name: str) -> None:
    if browser_name != "chromium":
        pytest.skip("only Chromium has a Bluetooth for pages, and only it loses the channel")


# The computer's Bluetooth, one for every frame of the page (its top window keeps it: air), each with a channel of its
# own. sleep(name), wake(name): a device goes silent, its link lost; is heard again, and comes in wherever it is waited
# for. threeMinutes(): a frame where a silent one is waited for has its channel ended. press(): a press reaches the
# frames there are, and only where one did is a device asked for. finds: the names a chooser takes a device by; asked:
# what each was opened for; told: what the trainer was told. deaf: found, and never takes a connection. limits: the
# page's long waits, by their milliseconds, for a test to end
_COMPUTER = """(() => {
    const kinds = { 'HRM Pro': ['hr-1', 0x180D], KICKR: ['tr-1', 0x1826], Stages: ['pw-1', 0x1818] };
    const air = top.air ||= {
        asked: [], finds: null, told: [], pressed: [], limits: {},
        press() { air.pressed = [top, ...[...top.document.querySelectorAll('iframe')].map(f => f.contentWindow)]; },
        devices: Object.fromEntries(Object.entries(kinds).map(([name, [id, has]]) =>
            [name, { id, has, asleep: false, deaf: false, waits: [], linked: [] }])),
        sleep(name) { const d = air.devices[name]; d.asleep = true; d.linked.splice(0).forEach(gone => gone()); },
        wake(name) { const d = air.devices[name]; d.asleep = false;
            d.waits.splice(0).forEach(w => w.channel.dead || w.comeIn()); },
        threeMinutes() { Object.values(air.devices).filter(d => d.asleep)
            .forEach(d => d.waits.splice(0).forEach(w => { w.channel.dead = true; })); } };
    const channel = { dead: false }, here = new Map(), refused = (why, name) => new DOMException(why, name);
    // nothing asked through an ended channel is ever answered
    const answer = async what => channel.dead ? new Promise(() => {}) : what();
    const point = () => { const heard = []; return {
        addEventListener(what, fn) { heard.push(fn); }, startNotifications: () => answer(() => {}),
        readValue: () => answer(() => new DataView(new ArrayBuffer(8))),
        // a trainer's point: each command told, and answered "done"
        writeValueWithResponse: bytes => answer(() => { air.told.push([...bytes]);
            const done = new DataView(new Uint8Array([0x80, bytes[0], 1]).buffer);
            setTimeout(() => heard.forEach(fn => fn({ target: { value: done } })), 0); }) }; };
    const device = name => {
        if (here.has(name)) return here.get(name);
        const d = air.devices[name], ended = [];
        const gone = () => { gatt.connected = false; if (!channel.dead) ended.forEach(fn => fn()); };
        const link = () => { gatt.connected = true; if (!d.linked.includes(gone)) d.linked.push(gone);
            return { getPrimaryService: uuid => answer(() => {
                if (parseInt(uuid, 16) !== d.has) throw refused('none', 'NotFoundError');
                return { getCharacteristic: () => answer(point) }; }) }; };
        const gatt = { connected: false,
            disconnect() { gatt.connected = false; d.linked = d.linked.filter(l => l !== gone); },
            connect: () => answer(() => d.asleep || d.deaf
                ? new Promise(done => d.waits.push({ channel, comeIn: () => done(link()) })) : link()) };
        const made = { id: d.id, name, gatt, addEventListener(what, fn) { ended.push(fn); } };
        here.set(name, made); return made;
    };
    // a frame taken away lets its devices go
    addEventListener('pagehide', () => { channel.dead = true; here.forEach(made => made.gatt.disconnect()); });
    window.Bluetooth = class Bluetooth { requestDevice(options) { return answer(() => {
        if (!air.pressed.includes(window)) throw refused('Must be handling a user gesture.', 'SecurityError');
        const names = options.filters && options.filters[0].name ? options.filters.map(f => f.name) : air.finds;
        air.asked.push(names);
        const name = (names || Object.keys(air.devices))
            .find(n => !air.devices[n].asleep && !air.devices[n].linked.length);
        if (!name) throw refused('User cancelled the requestDevice() chooser.', 'NotFoundError');
        return device(name); }); } };
    if (REOPENS) Bluetooth.prototype.getDevices = () => answer(() => Object.keys(air.devices).map(device));
    Object.defineProperty(navigator, 'bluetooth', { value: new Bluetooth(), configurable: true });
    ON_A_COMPUTER
    if (window !== top) return;
    addEventListener('click', air.press, true);
    const real = setTimeout;
    window.setTimeout = (fn, ms, ...more) => {
        if (ms !== 45000 && ms !== 240000) return real(fn, ms, ...more);
        (air.limits[ms] ||= []).push(fn); return 0; };
})()""".replace("ON_A_COMPUTER", _ON_A_COMPUTER)

# the desktop app round the page: its own search takes a device by the names the page gives it, with no window
_APP = """if (window === top) window.desktop = { expectDevice() {}, asset: () => null, quality: 'low',
    stopSearch: async () => {}, searchDevices: async names => {
        air.press(); air.finds = names;
        try { await Sensors.searched(names); } finally { air.finds = null; } return true; } };"""


def _with_sensors(page: Page, live_server, *names: str, app: bool = False, reopens: bool = False) -> None:
    """The page in its menu, each of these chosen in the browser's list, as a rider does before the first ride.
    reopens: the browser lets the site open them again by itself, as Chrome does with its flag."""
    page.add_init_script(_COMPUTER.replace("REOPENS", "true" if reopens else "false"))
    if app:
        page.add_init_script(_APP)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Sensors.known", polling=100)
    for name in names:
        page.evaluate("name => { air.finds = [name]; }", name)
        page.click("#btnConnect")
        page.wait_for_function(
            "name => Sensors.devs.some(d => d.name === name && d.status === 'online')", arg=name, polling=100
        )
    page.evaluate("air.finds = null; air.asked = []")


def _left_alone(page: Page, *names: str) -> None:
    """They fall asleep, the page waits for each, and the browser ends the channel it waits in."""
    page.evaluate("names => names.forEach(n => air.sleep(n))", list(names))
    page.wait_for_function("names => names.every(n => air.devices[n].waits.length)", arg=list(names), polling=100)
    page.evaluate("air.threeMinutes()")


def _all_in(page: Page, *names: str) -> None:
    page.wait_for_function(
        "names => names.join() === Sensors.devs.filter(d => d.status === 'online').map(d => d.name).join()",
        arg=list(names),
        polling=100,
        timeout=15000,
    )


@pytest.mark.django_db(transaction=True)
def test_in_the_app_sensors_asleep_since_before_the_start_come_back_as_they_wake(page: Page, live_server):
    # "Connect automatically" off: they were connected on this visit, and are searched for again all the same
    _with_sensors(page, live_server, STRAP, TRAINER, app=True)
    _left_alone(page, STRAP, TRAINER)
    page.evaluate("names => names.forEach(n => air.wake(n))", [STRAP, TRAINER])
    page.evaluate("takeTime(20000)")  # the app's next search
    _all_in(page, STRAP, TRAINER)
    # the frames they slept in go in time: one each is left, and the next device's
    frames = "document.querySelectorAll('body > iframe').length"
    assert page.evaluate(frames) == 5
    page.evaluate("air.limits[240000].forEach(over => over())")
    page.wait_for_function(f"{frames} === 3", polling=100)


@pytest.mark.django_db(transaction=True)
def test_find_sensors_brings_back_a_sensor_asleep_for_long(page: Page, live_server):
    _with_sensors(page, live_server, STRAP)
    _left_alone(page, STRAP)
    page.evaluate("name => air.wake(name)", STRAP)
    page.evaluate("takeTime(9000)")
    page.click("#btnFind")
    expect(page.locator("#devList li small")).to_have_text("connected")
    assert page.evaluate("air.asked") == [[STRAP]]


@pytest.mark.django_db(transaction=True)
def test_the_trainer_goes_on_taking_the_road_while_a_strap_sleeps(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, TRAINER)
    _left_alone(page, STRAP)
    told = page.evaluate(
        """async () => { air.told = [];
            const taken = Sensors.trainer().setGrade(5, { crr: .004, cw: .4, wind: 0 });
            const silent = new Promise(done => setTimeout(done, 3000, 'silent'));
            return [await Promise.race([taken, silent]), air.told.length]; }"""
    )
    assert told == [True, 1]


@pytest.mark.django_db(transaction=True)
def test_a_sensor_chosen_that_never_answers_is_said_and_let_go_of(page: Page, live_server):
    _with_sensors(page, live_server)
    page.evaluate("name => { air.finds = [name]; air.devices[name].deaf = true; }", STRAP)
    page.click("#btnConnect")
    page.wait_for_function("name => air.devices[name].waits.length === 1", arg=STRAP, polling=100)
    expect(page.locator("#devList li small")).to_have_text("connecting")
    page.evaluate("air.limits[45000].pop()()")
    said = page.evaluate("t('bt.failed') + ' ' + t('bt.why', { msg: t('dev.noAnswer') })")
    expect(page.locator("#btHint")).to_have_text(said)
    expect(page.locator("#devList li")).to_have_count(0)
    # answered after all, it is not kept connected with nobody to see it: another search would never find it
    page.evaluate("name => air.wake(name)", STRAP)
    page.wait_for_function("name => air.devices[name].linked.length === 0", arg=STRAP, polling=100)


@pytest.mark.django_db(transaction=True)
def test_a_sensor_taken_off_before_it_answered_is_not_spoken_of_again(page: Page, live_server):
    _with_sensors(page, live_server)
    page.evaluate("name => { air.finds = [name]; air.devices[name].deaf = true; }", STRAP)
    page.click("#btnConnect")
    page.wait_for_function("name => air.devices[name].waits.length === 1", arg=STRAP, polling=100)
    page.locator("#devList li").get_by_role("button", name=f"Disconnect: Bluetooth: {STRAP}").click()
    hint = page.locator("#btHint").text_content()
    page.evaluate("air.limits[45000].pop()()")
    page.evaluate("new Promise(done => setTimeout(done, 300))")
    assert page.locator("#btHint").text_content() == hint  # it said that the strap would not connect


@pytest.mark.django_db(transaction=True)
def test_the_app_s_searches_take_each_of_the_sensors_away_in_turn(page: Page, live_server):
    # one found first and taken each time, and never coming in, kept the others from ever being found
    _with_sensors(page, live_server, STRAP, TRAINER, METER, app=True)
    page.evaluate("clearInterval(Sensors.ticker)")
    page.evaluate("Object.entries(air.devices).forEach(([n, d]) => { air.sleep(n); d.deaf = true; d.asleep = false; })")
    page.wait_for_function("!Sensors.searching && Sensors.devs.every(d => d.reconnecting)", polling=100)
    asked = page.evaluate(
        """async () => { air.asked = []; Sensors.aside = [];
            for (let i = 0; i < 4; i++) await Sensors.appSearch();
            return air.asked; }"""
    )
    everyone = page.evaluate("Sensors.saved.map(s => s.name)")
    assert asked == [everyone, everyone[1:], everyone[2:], everyone]


@pytest.mark.django_db(transaction=True)
def test_with_the_box_off_the_app_searches_only_for_what_was_connected_on_this_visit(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, TRAINER, app=True)
    page.reload()
    page.evaluate("drawFrame(16)")
    page.wait_for_function("Sensors.known", polling=100)
    assert page.evaluate("Sensors.sought()") == []  # remembered, not used today
    page.locator("#devList li").get_by_role("button", name=f"Connect: Bluetooth: {TRAINER}", exact=True).click()
    _all_in(page, TRAINER)
    page.evaluate("name => air.sleep(name)", TRAINER)
    assert page.evaluate("Sensors.sought().map(s => s.name)") == [TRAINER]


@pytest.mark.django_db(transaction=True)
def test_a_sensor_the_browser_no_longer_allows_is_asked_for_in_its_list_by_the_same_press(page: Page, live_server):
    page.add_init_script(_COMPUTER.replace("REOPENS", "false"))
    page.add_init_script("Bluetooth.prototype.getDevices = async () => []")
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Sensors.known", polling=100)
    page.evaluate("Sensors.remember({ dev: { id: 'hr-0', name: 'HRM Pro' } })")
    page.locator("#devList li").get_by_role("button", name=f"Connect: Bluetooth: {STRAP}", exact=True).click()
    expect(page.locator("#devList li small")).to_have_text("connected")


@pytest.mark.django_db(transaction=True)
def test_a_sensor_taken_off_while_it_is_tried_stays_off(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, reopens=True)
    page.evaluate("name => air.sleep(name)", STRAP)
    page.wait_for_function("name => air.devices[name].waits.length", arg=STRAP, polling=100)
    page.locator("#devList li").get_by_role("button", name=f"Disconnect: Bluetooth: {STRAP}").click()
    page.evaluate("air.limits[45000].pop()()")
    page.evaluate("name => air.wake(name)", STRAP)
    # asked for again in another frame, it came in by itself, connected
    page.evaluate("new Promise(done => setTimeout(done, 500))")
    assert page.evaluate("Sensors.devs.length") == 0


@pytest.mark.django_db(transaction=True)
def test_a_sensor_that_does_not_come_in_is_said_once_in_a_ride_however_often_it_is_tried(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, reopens=True)
    page.evaluate("() => { window.said = []; toast = words => said.push(words); phase = 'race'; }")
    page.evaluate("name => air.sleep(name)", STRAP)
    for tried in range(1, 4):  # each try in a frame of its own
        page.wait_for_function("([n, k]) => air.devices[n].waits.length === k", arg=[STRAP, tried], polling=100)
        page.evaluate("air.limits[45000].pop()()")
    page.wait_for_function("name => air.devices[name].waits.length === 4", arg=STRAP, polling=100)
    words = page.evaluate(
        "name => [t('dev.lost', { name }), t('dev.lostWhy', { name, msg: t('dev.noAnswer') })]", STRAP
    )
    assert page.evaluate("said") == words


@pytest.mark.django_db(transaction=True)
def test_a_sensor_being_connected_comes_in_though_the_page_is_hidden_and_shown_meanwhile(page: Page, live_server):
    _with_sensors(page, live_server)
    page.evaluate("name => { air.finds = [name]; air.devices[name].deaf = true; }", STRAP)
    page.click("#btnConnect")
    page.wait_for_function("name => air.devices[name].waits.length === 1", arg=STRAP, polling=100)
    page.evaluate(
        """() => [true, false].forEach(hidden => {
            Object.defineProperty(document, 'hidden', { value: hidden, configurable: true });
            document.dispatchEvent(new Event('visibilitychange')); })"""
    )
    # a second try was begun beside the first, which ended as unanswered when the strap answered them both
    page.evaluate("new Promise(done => setTimeout(done, 1500))")
    page.evaluate("name => { air.devices[name].deaf = false; air.wake(name); }", STRAP)
    _all_in(page, STRAP)


@pytest.mark.django_db(transaction=True)
def test_a_browser_that_opens_remembered_sensors_brings_one_asleep_for_long_back_by_itself(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, reopens=True)
    _left_alone(page, STRAP)
    page.evaluate("air.limits[45000].pop()()")  # the try whose frame is answered no more ends
    page.wait_for_function("name => air.devices[name].waits.length", arg=STRAP, polling=100)  # the next, in another
    page.evaluate("name => air.wake(name)", STRAP)
    _all_in(page, STRAP)


@pytest.mark.django_db(transaction=True)
def test_a_trainer_that_wakes_is_taken_control_of_once_however_many_tries_waited_for_it(page: Page, live_server):
    _with_sensors(page, live_server, TRAINER)
    page.evaluate("name => { air.sleep(name); air.told = []; }", TRAINER)
    page.wait_for_function("name => air.devices[name].waits.length === 1", arg=TRAINER, polling=100)
    page.evaluate("air.limits[45000].pop()()")
    page.wait_for_function("name => air.devices[name].waits.length === 2", arg=TRAINER, polling=100)
    page.evaluate("name => air.wake(name)", TRAINER)
    _all_in(page, TRAINER)
    page.evaluate("new Promise(done => setTimeout(done, 500))")
    assert page.evaluate("air.told") == [[0], [7]]  # the control asked for, then the start; the first try's came too


@pytest.mark.django_db(transaction=True)
def test_a_trainer_that_wakes_between_two_tries_is_taken_control_of_once_by_the_next(page: Page, live_server):
    _with_sensors(page, live_server, TRAINER)
    page.evaluate("name => { air.sleep(name); air.told = []; }", TRAINER)
    page.wait_for_function("name => air.devices[name].waits.length === 1", arg=TRAINER, polling=100)
    page.evaluate("air.limits[45000].pop()()")
    page.evaluate("name => new Promise(done => setTimeout(() => { air.wake(name); done(); }, 50))", TRAINER)
    page.wait_for_function("!Sensors.devs[0].reconnecting", polling=100)  # the next try, 2 s later, is over
    _all_in(page, TRAINER)
    assert page.evaluate("air.told") == [[0], [7]]


@pytest.mark.django_db(transaction=True)
def test_a_try_given_up_while_it_reads_a_trainer_s_services_tells_the_trainer_nothing(page: Page, live_server):
    _with_sensors(page, live_server, TRAINER)
    page.evaluate(
        """name => {
            air.sleep(name); air.told = [];
            const d = Sensors.devs[0], svc = d.svc.bind(d);
            d.svc = async (...of) => {
                if (!window.goOn) await new Promise(go => { window.goOn = go; });
                return svc(...of);
            };
        }""",
        TRAINER,
    )
    page.wait_for_function("name => air.devices[name].waits.length === 1", arg=TRAINER, polling=100)
    page.evaluate("name => air.wake(name)", TRAINER)
    page.wait_for_function("!!window.goOn", polling=50)  # it answered, and is slow to say what it has
    page.evaluate("air.limits[45000].pop()()")
    _all_in(page, TRAINER)  # by the next try
    page.evaluate("() => { goOn(); return new Promise(done => setTimeout(done, 500)); }")
    assert page.evaluate("air.told") == [[0], [7]]


@pytest.mark.django_db(transaction=True)
def test_a_sensor_the_app_s_search_finds_in_a_ride_is_said_to_be_back_not_to_have_failed(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, app=True)
    page.evaluate("() => { window.said = []; toast = words => said.push(words); phase = 'race'; }")
    _left_alone(page, STRAP)
    page.evaluate("name => air.wake(name)", STRAP)
    page.evaluate("takeTime(20000)")  # the app's next search takes it while the page's own first try still waits
    _all_in(page, STRAP)
    words = page.evaluate("name => [t('dev.lost', { name }), t('dev.back', { name })]", STRAP)
    page.wait_for_function("said.length >= 2", polling=100)
    assert page.evaluate("said") == words


@pytest.mark.django_db(transaction=True)
def test_the_frame_of_a_sensor_taken_off_as_the_app_s_search_found_it_goes(page: Page, live_server):
    _with_sensors(page, live_server, STRAP, app=True)
    _left_alone(page, STRAP)
    page.evaluate("name => air.wake(name)", STRAP)
    page.evaluate(
        """async () => { Sensors.searchedAt = -Infinity; const search = Sensors.appSearch();
            Sensors.remove(Sensors.devs[0]); await search; }"""
    )
    page.evaluate("air.limits[240000].forEach(over => over())")
    page.wait_for_function("document.querySelectorAll('body > iframe').length === 1", polling=100)
