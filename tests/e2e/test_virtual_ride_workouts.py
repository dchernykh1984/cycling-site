"""Workouts planned in intervals.icu, ridden on the trainer page by their power (issue #471, phase 2).

The plan screen lists the member's workouts and rides the one picked; a workout's steps set power,
ramps and cues; a smart trainer holds a step's power by ERG while the rider leaves ERG on.
"""

import pytest
from playwright.sync_api import Page, expect

from tests import trainer_page
from tests.e2e.test_virtual_ride import _FRAMES, _ride_alone, _trainer_in_its_menu

_FILES = trainer_page.PAGE.parent / "virtual-ride"


def _with_bluetooth(page: Page) -> list[str]:
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=_FILES / name)
    page.evaluate(
        """() => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.renderDevs = () => {}; globalThis.updateModeUI = () => {};
        }"""
    )
    return errors


# a trainer under control that answers each command at once, as FTMS asks
_TRAINER = """range => {
    const trainer = new BLEDev({ name: 'trainer' }), sent = [];
    trainer.ctrl = true; trainer.roles.add('trainer'); trainer.ergRange = range;
    trainer.write = async bytes => {
        sent.push(Array.from(bytes));
        setTimeout(() => trainer.onCtrl(new DataView(new Uint8Array([0x80, bytes[0], 1]).buffer)), 5);
    };
    Sensors.devs.push(trainer);
    globalThis.sent = sent;
}"""


def test_a_trainer_that_holds_a_power_is_given_the_workout_s_watts_within_its_range(page: Page):
    errors = _with_bluetooth(page)
    page.evaluate(_TRAINER, [50, 400])
    sent = page.evaluate(
        """async () => {
            const settle = () => new Promise(done => setTimeout(done, 60));
            Trainer.update(10, 4, me, 250); await settle();   // ERG: the step's 250 W
            Trainer.update(10.5, 4, me, 260); await settle(); // within the second: nothing more
            Trainer.update(12, 4, me, 600); await settle();   // more than the trainer holds: its most
            Trainer.update(14, 4, me, null); await settle();  // ERG off: the grade, at once
            return { sent, held: Trainer.held, grade: Trainer.sent };
        }"""
    )
    assert [bytes[:5] for bytes in sent["sent"]] == [
        [0x05, 250, 0],
        [0x05, 400 & 255, 400 >> 8],
        [0x11, 0, 0, 400 & 255, 400 >> 8],
    ], sent
    assert (sent["held"], sent["grade"]) == (None, 4), sent
    assert errors == [], errors


def test_a_trainer_that_holds_no_power_keeps_the_grade(page: Page):
    errors = _with_bluetooth(page)
    page.evaluate(_TRAINER, None)
    sent = page.evaluate(
        "async () => { Trainer.update(10, 4, me, 250); await new Promise(done => setTimeout(done, 60)); return sent; }"
    )
    assert [bytes[:5] for bytes in sent] == [[0x11, 0, 0, 400 & 255, 400 >> 8]], sent
    assert errors == [], errors


@pytest.mark.parametrize("holds", [True, False])
def test_the_trainer_says_whether_it_holds_a_power_and_between_which_watts(page: Page, holds: bool):
    errors = _with_bluetooth(page)
    found = page.evaluate(
        """async holds => {
            // FTMS Fitness Machine Feature: the second field's bit 3 is Power Target Setting
            const feature = new DataView(new ArrayBuffer(8)); feature.setUint32(4, holds ? 8 : 0, true);
            const range = new DataView(new ArrayBuffer(6)); range.setInt16(0, 25, true); range.setInt16(2, 1200, true);
            const point = { addEventListener() {}, async startNotifications() {}, async writeValueWithResponse() {} };
            const quiet = { addEventListener() {}, async startNotifications() {} };
            const characteristics = { 0x2ACC: { async readValue() { return feature; } },
                                      0x2AD8: { async readValue() { return range; } }, 0x2AD9: point };
            const ftms = { async getCharacteristic(uuid) { return characteristics[uuid] || quiet; } };
            const server = { async getPrimaryService(uuid) {
                if (uuid === 0x1826) return ftms; throw new Error('-'); } };
            const gatt = { async connect() { return server; } };
            const trainer = new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
            trainer.command = async () => 1; // control granted at once
            await trainer.connect();
            return trainer.ergRange;
        }""",
        holds,
    )
    assert found == ([25, 1200] if holds else None)
    assert errors == [], errors


def test_a_workout_s_ramp_moves_its_target_and_its_cues_come_on_time(page: Page):
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            const cues = []; rideHooks.planCue = text => cues.push([Math.round(Work.t), text]);
            // a minute's ramp from 100 to 200 W, then half a minute at 150 W and 90 rpm
            Work.start([{ min: 1, w: 100, w2: 200 }, { min: 0.5, w: 150, cad: 90 }],
                       [{ at_s: 30, text: 'Halfway up' }, { at_s: 75, text: 'Hold it' }], 'Ramp');
            const targets = {};
            for (let i = 1; i <= 100 * 20; i++) {
                const w = Work.target();
                if (i % 300 === 0) targets[i / 20] = w;
                if (Work.update(0.05, 90, 'power', w)) break; // riding exactly at the target
            }
            const each = key => Work.ss.map(s => Math.round(s[key]));
            return { cues, targets, aimed: each('aimed'), zone: each('zone') };
        }"""
    )
    # read just before each step of the ride: at 59.95 s the ramp is at its top, then 150 W to the end
    assert ridden["targets"] == {"15": 125, "30": 150, "45": 175, "60": 200, "75": 150, "90": 150}, ridden
    assert ridden["cues"] == [[30, "Halfway up"], [75, "Hold it"]], ridden
    assert ridden["zone"] == ridden["aimed"] == [60, 30], ridden
    assert errors == [], errors


# the plan screen's own part of the page, the words and the store, and stand-ins for the rest
_PLAN_SCREEN = """
<style>.hidden{display:none}</style>
<div id="plIcu" class="hidden"><p id="plIcuHint"></p><div id="plIcuList"></div><p id="plIcuInfo"></p></div>
<div id="plOwn"><p>the own plan by gears and cadence</p></div>
<figure id="plChart" class="hidden"><svg id="plChartSvg"></svg><figcaption id="plChartCap"></figcaption></figure>
"""
_LIST = [
    {"id": 8, "date": "2026-11-20", "name": "Openers", "duration_s": None},
    {"id": 9, "date": "2026-11-21", "name": "Sweet spot", "duration_s": 3600},
]
_WORKOUT = {
    "id": 9,
    "date": "2026-11-21",
    "name": "Sweet spot",
    "duration_s": 3600,
    "ftp_w": 250,
    "steps": [
        {"duration_s": 300, "power_w": 100, "power_end_w": 200, "cadence_rpm": None},
        {"duration_s": 600, "power_w": 225, "power_end_w": 225, "cadence_rpm": 90},
    ],
    "cues": [{"at_s": 300, "text": "Hold it"}],
}


def _plan_screen(page: Page, connected: bool = True, workout_fails: bool = False) -> list[str]:
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content(_PLAN_SCREEN)
    for name in ("text/ru.js", "text/kk.js", "text/en.js", "js/page.js", "js/i18n.js", "js/helpers.js"):
        page.add_script_tag(path=_FILES / name)
    page.evaluate(
        """({ connected, list, workout, fails }) => {
            globalThis.asked = [];
            globalThis.settings = { plan: { steps: [{ f: 1, r: 1, cad: 80, min: 5 }] } }; globalThis.phase = 'menu';
            globalThis.planTotalMin = () => 28; globalThis.renderStartSum = () => {};
            globalThis.saveSettings = () => store.set('settings', settings);
            globalThis.Records = { me: { authenticated: true, intervals_connected: connected } };
            globalThis.Site = { get: async path => {
                asked.push(path);
                if (path.startsWith('/intervals/workouts?')) return list;
                if (fails) throw new Error('intervals.icu answered 503');
                return workout;
            } };
        }""",
        {"connected": connected, "list": _LIST, "workout": _WORKOUT, "fails": workout_fails},
    )
    page.add_script_tag(path=_FILES / "js" / "workouts.js")
    page.evaluate("() => loadIcuWorkouts()")
    return errors


def test_the_plan_screen_lists_the_week_from_intervals_icu_and_rides_the_one_picked(page: Page):
    errors = _plan_screen(page)
    options = page.locator("#plIcuList button")
    expect(options).to_have_count(3)
    expect(page.locator("#plIcuHint")).to_have_text(page.evaluate("t('icu.list')"))
    # the own plan comes first and is ridden until a workout is picked
    expect(options.nth(0)).to_have_attribute("aria-pressed", "true")
    expect(options.nth(0).locator("b")).to_have_text(page.evaluate("t('plan.mine')"))
    expect(options.nth(2).locator(".meta")).to_contain_text("1:00:00")
    # the list is asked for from the rider's own today
    assert page.evaluate("asked[0]") == page.evaluate("'/intervals/workouts?oldest=' + localDay(new Date())")
    options.nth(2).click()
    expect(options.nth(2)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#plOwn")).to_be_hidden()
    said = page.evaluate("t('icu.picked', { name: 'Sweet spot', n: 2, t: '15:00' }) + t('icu.ftp', { w: 250 })")
    expect(page.locator("#plIcuInfo")).to_have_text(said)
    ride = page.evaluate("planToRide()")
    assert ride == {
        "name": "Sweet spot",
        "cues": [{"at_s": 300, "text": "Hold it"}],
        "steps": [{"min": 5, "w": 100, "w2": 200, "cad": None}, {"min": 10, "w": 225, "w2": 225, "cad": 90}],
    }, ride
    assert page.evaluate("planWaits()") is False
    # the settings the page keeps in the browser carry only the picked event's id, not the workout
    assert page.evaluate("settings.planIcu") == 9
    assert errors == [], errors


def test_a_workout_that_did_not_load_says_why_and_holds_the_start(page: Page):
    errors = _plan_screen(page, workout_fails=True)
    page.locator("#plIcuList button").nth(2).click()
    said = page.evaluate("t('icu.pickFailed', { name: 'Sweet spot', msg: 'intervals.icu answered 503' })")
    expect(page.locator("#plIcuInfo")).to_have_text(said)
    assert page.evaluate("planWaits()") is True
    # the own plan is one tap away
    page.locator("#plIcuList button").nth(0).click()
    expect(page.locator("#plOwn")).to_be_visible()
    assert page.evaluate("planWaits()") is False
    assert errors == [], errors


def test_without_intervals_icu_the_plan_screen_is_the_own_plan_alone(page: Page):
    errors = _plan_screen(page, connected=False)
    expect(page.locator("#plIcu")).to_be_hidden()
    expect(page.locator("#plOwn")).to_be_visible()
    assert page.evaluate("asked") == []
    assert page.evaluate("planToRide().name") is None
    assert errors == [], errors


@pytest.mark.django_db(transaction=True)
def test_a_workout_by_power_shows_its_watts_and_cadence_on_the_hud(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, "kk")  # the longest titles, where a box too wide shows first
    # a wide screen, where the target stands over the plates (on a phone under them); a power meter's watts, the
    # rider's own
    page.set_viewport_size({"width": 1280, "height": 720})
    page.evaluate(
        """() => {
            const meter = new BLEDev({ name: 'Assioma', id: 'Assioma' }); meter.status = 'online';
            ['power', 'cadence'].forEach(r => meter.roles.add(r)); meter.powerV = 200; meter.crankRpm = 90;
            meter.at = { p: performance.now(), c: performance.now() }; Sensors.devs.push(meter);
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            Icu.plan = { name: 'Sweet spot', ftp: 250, cues: [],
                         steps: [{ min: 1, w: 200, w2: 200, cad: 90 }, { min: 1, w: null, w2: null, cad: null }] };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    expect(page.locator("#tVal")).to_have_text("200")
    expect(page.locator("#tUnit")).to_have_text(page.evaluate("t('u.w')"))
    # a line for each target: the power, and the cadence under it
    expect(page.locator("#tTitle")).to_have_text(page.evaluate("t('plan.holdPower')"))
    expect(page.locator("#tCad")).to_have_text(page.evaluate("t('plan.cadLine', { c: 90 })"))
    # held by ERG, the power's line says the trainer holds the power -- not the cadence, as one line could be read
    # (the maintainer, 2026-12-02)
    page.evaluate("() => { Trainer.held = 200; drawFrame(200); }")
    expect(page.locator("#tTitle")).to_have_text(page.evaluate("t('plan.ergHolds')"))
    expect(page.locator("#tCad")).to_have_text(page.evaluate("t('plan.cadLine', { c: 90 })"))
    page.evaluate("() => { Trainer.held = null; drawFrame(200); }")
    # the target over the plates on a computer, clear of them, whatever the words: with the power's four figures kept,
    # beside them it fitted in English alone (the maintainer, 2026-12-05)
    boxes = page.evaluate(
        "() => ['#target', '.pbox'].map(s => { const r = document.querySelector(s).getBoundingClientRect();"
        " return [r.top, r.bottom]; })"
    )
    assert boxes[0][1] <= boxes[1][0], boxes
    # with one, the next step asking no cadence (its line left empty), the box keeps its size and the power its place
    # from step to step and when ERG takes the power over -- its longer line moved the power to a row of its own
    places = page.evaluate(
        """() => { const at = () => ['#target', '.pbox'].map(s => {
                const r = document.querySelector(s).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; });
            Trainer.canErg = () => true; updatePlanHUD(0, 0);
            const seen = [at()]; Trainer.held = 200; updatePlanHUD(0, 0); seen.push(at());
            Trainer.held = null; Work.idx = 1; updatePlanHUD(0, 0); seen.push(at());
            Work.idx = 0; updatePlanHUD(0, 0); return seen; }"""
    )
    assert places[1:] == places[:1] * 2, places
    expect(page.locator("#plItems li")).to_have_count(2)
    # no trainer that holds a power is connected: no lock to hold the workout's power with
    expect(page.locator("#btnLock")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_target_box_keeps_its_width_as_the_seconds_go_by(page: Page, live_server):
    # in Russian the time left is the box's widest line when the next step asks a cadence too: figures of one width
    # keep the box, and the power beside it, from twitching every second
    _trainer_in_its_menu(page, live_server, "ru")
    page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            Icu.plan = { name: 'Sweet spot', ftp: 250, cues: [],
                         steps: [{ min: 20, w: 200, w2: 200, cad: 90 }, { min: 10, w: 140, w2: 140, cad: 85 }] };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    widths = page.evaluate(
        """() => [61, 111, 488].map(sec => { Work.t = sec; updatePlanHUD(0, 0);
            return document.querySelector('#target').getBoundingClientRect().width; })"""
    )
    assert len(set(widths)) == 1, widths


@pytest.mark.django_db(transaction=True)
def test_erg_lets_go_of_a_rider_who_stops_and_takes_the_power_back_once_they_pedal(page: Page, live_server):
    # holding a power, a trainer brakes a slow flywheel as hard as it can: a rider who stopped would get going again
    # against the step's whole power (the maintainer, 2026-12-02). Not yet off, stopped or paused, a flat road instead,
    # the power once they have pedalled for three seconds
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            window.told = []; const legs = { P: 0, cad: 0 };
            const trainer = { ctrl: true, ergRange: [0, 2000], status: 'online',
                              setPower: async w => { told.push('W' + w); return true; },
                              setGrade: async g => { told.push('G' + g); return true; } };
            Sensors.trainer = () => trainer; Sensors.power = () => legs.P; Sensors.crank = () => legs.cad;
            // seconds of riding at a power and a cadence, a frame every 0.1 s: what the trainer was told last
            window.ride = async (seconds, P, cad) => {
                legs.P = P; legs.cad = cad;
                for (let k = 0; k < seconds * 10; k++) { drawFrame(100); await null; }
                return told[told.length - 1];
            };
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            Icu.plan = { name: 'Sweet spot', ftp: 250, cues: [], steps: [{ min: 10, w: 200, w2: 200, cad: null }] };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    told = page.evaluate(
        """async () => [
            await ride(1, 150, 85), await ride(3, 150, 85),  // off from the start, then the power
            await ride(4, 0, 0), await ride(2, 150, 85), await ride(3, 150, 85),  // stopped, off again, the power
            (paused = true, await ride(2, 150, 85)), (paused = false, await ride(1, 150, 85)), await ride(4, 150, 85),
        ]"""
    )
    assert told == ["G0", "W200", "G0", "G0", "W200", "G0", "G0", "W200"], told


def test_a_trainer_that_refuses_to_hold_a_power_is_ridden_by_the_grade(page: Page):
    errors = _with_bluetooth(page)
    found = page.evaluate(
        """async () => {
            // it said it holds a power, then answers Set Target Power "Op Code Not Supported" (2)
            const trainer = new BLEDev({ name: 'trainer' }), sent = [];
            trainer.ctrl = true; trainer.roles.add('trainer'); trainer.ergRange = [0, 2000];
            trainer.write = async bytes => {
                sent.push(bytes[0]);
                const result = bytes[0] === 0x05 ? 2 : 1;
                setTimeout(() => trainer.onCtrl(new DataView(new Uint8Array([0x80, bytes[0], result]).buffer)), 5);
            };
            Sensors.devs.push(trainer);
            const settle = () => new Promise(done => setTimeout(done, 60));
            Trainer.update(10, 4, me, 250); await settle();
            Trainer.update(12, 4, me, 250); await settle();
            return { sent, range: trainer.ergRange, grade: Trainer.sent };
        }"""
    )
    # refused once, then no more power asked of it: the route's grade instead
    assert found == {"sent": [0x05, 0x11], "range": None, "grade": 4}, found
    assert errors == [], errors


def _menu_in_kazakh(page: Page, live_server, size) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.add_init_script(_FRAMES)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=kk")  # the longest words
    page.evaluate("() => { asleepS = Infinity; drawFrame(16); }")  # the page's clock is the test's
    if not page.evaluate("typeof phase !== 'undefined' && phase === 'menu'"):
        pytest.skip("this browser cannot draw 3D, so the page does not start in it")
    page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            Icu.list = [
                { id: 1, date: '2026-11-21', duration_s: 5400,
                  name: 'Sweet spot 3x12 with over-unders and a long cool-down' },
                { id: 2, date: '2026-11-22', name: 'VO2maxIntervalsWithoutAnySpacesInTheNameAtAll', duration_s: 3600 },
            ];
            settings.mode = 'plan'; settings.planIcu = 1;
            Icu.plan = { name: 'Sweet spot', ftp: 250, cues: [],
                         steps: [{ min: 1, w: 200, w2: 200, cad: 90 }, { min: 1, w: 100, w2: 300, cad: 95 }] };
            renderPlanEditor(); renderIcu();
        }"""
    )


@pytest.mark.parametrize("width", [360, 320])
@pytest.mark.django_db(transaction=True)
def test_the_workout_list_fits_a_narrow_phone_in_kazakh(page: Page, live_server, width: int):
    """Long names wrap rather than widen the page, and each workout is a whole button to tap."""
    _menu_in_kazakh(page, live_server, (width, 740))
    fit = page.evaluate(
        """() => ({ page: document.scrollingElement.scrollWidth,
            off: [...document.querySelectorAll('#plIcuList button')].map(b => b.getBoundingClientRect())
                .filter(r => r.height < 44 || r.right > innerWidth).length })"""
    )
    assert fit == {"page": width, "off": 0}, fit


@pytest.mark.parametrize("size", [(360, 740), (320, 640), (844, 390)])
@pytest.mark.django_db(transaction=True)
def test_the_power_target_fits_the_hud_on_a_phone_in_kazakh(page: Page, live_server, size):
    """The longest lines a power step shows -- held by ERG, and its cadence -- are not cut off on a phone."""
    _menu_in_kazakh(page, live_server, size)
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { Trainer.held = 200; drawFrame(200); }")
    lines, panel, width = page.evaluate(
        """() => [['#tTitle', '#tCad'].map(id => { const t = document.querySelector(id);
                      return { id, text: t.textContent, scroll: t.scrollWidth, client: t.clientWidth,
                               right: t.getBoundingClientRect().right }; }),
                    document.querySelector('#target').getBoundingClientRect().right,
                    document.scrollingElement.scrollWidth]"""
    )
    for line in lines:
        assert line["text"] and line["scroll"] <= line["client"] and line["right"] <= panel, (line, panel)
    assert width == size[0], width


@pytest.mark.django_db(transaction=True)
def test_a_child_s_power_is_on_its_target_within_5_w_and_near_it_within_10(page: Page, live_server):
    """5 % of a child's 40 W is 2 W, less than a reading jumps: the figure's colour and the step's time on its target
    count within 5 W and 10 W of it at the least (the maintainer, 2026-12-17)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            // a power meter's figures: the demo rides a workout's target itself
            const meter = new BLEDev({ name: 'Assioma', id: 'Assioma' }); meter.status = 'online';
            meter.roles.add('power'); meter.powerV = 44; meter.at = { p: performance.now() };
            Sensors.devs.push(meter); window.meter = meter;
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            Icu.plan = { name: 'Kids', ftp: 80, cues: [], steps: [{ min: 5, w: 40, w2: 40, cad: null }] };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; }")
    for watts, kept in ((44, "act-ok"), (48, "act-near"), (52, "act-off")):
        page.evaluate(
            f"() => {{ meter.powerV = {watts}; for (let i = 0; i < 4; i++) {{ meter.at = {{ p: performance.now() }};"
            " drawFrame(500); } }"
        )
        expect(page.locator("#vPower")).to_have_class(kept)
    # 44 W for its seconds counted on the target, 48 and 52 W not
    on, aimed = page.evaluate("[Work.ss[0].zone, Work.ss[0].aimed]")
    assert aimed > 5 and abs(on - aimed / 3) < 0.6, (on, aimed)


@pytest.mark.django_db(transaction=True)
def test_a_workout_without_targets_tells_no_time_on_target(page: Page, live_server):
    """A workout by heart rate comes without power: no "0 % on target" for a rider who was never given one."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            Icu.plan = { name: 'Zone 2', ftp: null, cues: [], steps: [{ min: 1, w: null, w2: null, cad: null }] };
            startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    expect(page.locator("#plFoot")).to_have_text(page.evaluate("t('plan.footerStep', { i: 1, n: 1 })"))
    expect(page.locator("#tTitle")).to_have_text(page.evaluate("t('plan.freeHint')"))
    expect(page.locator("#tCad")).to_be_hidden()


def test_a_workout_s_steps_go_on_and_back_at_the_rider_s_word(page: Page):
    """The rider's own steps (the maintainer, 2026-12-22): on to the next step's start, none past the last; back to the
    step's own start past its first 5 s, else to the step before, as a player's back does. The steps passed over and
    their cues go unsaid, a step gone back to says its own again, and what was ridden of each step stays its own."""
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            const said = [];
            rideHooks.planStep = i => said.push(['step', i]); rideHooks.planCue = text => said.push(['cue', text]);
            Work.start([{ min: 1, w: 100 }, { min: 1, w: 200 }, { min: 1, w: 300 }],
                       [{ at_s: 30, text: 'warm' }, { at_s: 60, text: 'go' }, { at_s: 90, text: 'hold' },
                        { at_s: 120, text: 'easy' }], 'Steps');
            const ride = s => { for (let i = 0; i < s * 20; i++) Work.update(0.05, 90, 'power', Work.target()); };
            const at = () => [Work.idx, Math.round(Work.t), Work.target()];
            ride(10); const seen = [at()];
            Work.next(); seen.push(at()); // the second step from its start, its cue at its start said once ridden
            ride(1); seen.push(at());
            Work.back(); seen.push(at()); // within its first 5 s: the step before
            ride(40); seen.push(at()); // its cue said again
            Work.back(); seen.push(at()); // past its first 5 s: the same step again, the first having none before it
            Work.next(); Work.next(); seen.push([...at(), Work.canGoOn()]);
            Work.next(); seen.push(at()); // none past the last
            ride(1);
            return { seen, said, time: Work.ss.map(s => Math.round(s.time)) };
        }"""
    )
    assert ridden["seen"] == [
        [0, 10, 100],
        [1, 60, 200],
        [1, 61, 200],
        [0, 0, 100],
        [0, 40, 100],
        [0, 0, 100],
        [2, 120, 300, False],
        [2, 120, 300],
    ], ridden
    # "warm" passed over the first time, "hold" never ridden to; each step said as it was gone to
    assert ridden["said"] == [
        ["step", 0],
        ["step", 1],
        ["cue", "go"],
        ["step", 0],
        ["cue", "warm"],
        ["step", 0],
        ["step", 1],
        ["step", 2],
        ["cue", "easy"],
    ], ridden
    assert ridden["time"] == [50, 1, 1], ridden
    assert errors == [], errors


# three steps of power, a smart trainer told each power it holds
_STEPS = """() => {
    window.told = [];
    const trainer = { ctrl: true, ergRange: [0, 2000], status: 'online', roles: new Set(['trainer', 'power']),
                      powerV: 0, at: { p: 0 }, setPower: async w => { told.push(w); return true; },
                      setGrade: async () => true };
    Sensors.trainer = () => trainer;
    Records.me = { authenticated: true, intervals_connected: true };
    settings.mode = 'plan'; settings.planIcu = 9; settings.bots = 0;
    Icu.plan = { name: 'Steps', ftp: 250, cues: [],
                 steps: [{ min: 5, w: 120, w2: 120, cad: null }, { min: 3, w: 250, w2: 250, cad: 95 },
                         { min: 2, w: 100, w2: 100, cad: null }] };
    startRace();
}"""


def _frames(page: Page, seconds: int) -> None:
    page.evaluate(f"() => {{ for (let i = 0; i < {seconds * 2}; i++) drawFrame(500); }}")


@pytest.mark.django_db(transaction=True)
def test_the_step_s_buttons_and_arrows_go_on_and_back_and_none_goes_past_the_last(
    page: Page, live_server, browser_context_args
):
    _trainer_in_its_menu(page, live_server)
    page.set_viewport_size({"width": 1280, "height": 720})
    page.evaluate(_STEPS)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("updatePlanHUD(0, 0)")  # a frame drawn would end the countdown at once: the test's clock
    back, on = page.locator("#stepBack"), page.locator("#stepNext")
    expect(back).to_have_attribute("aria-label", page.evaluate("t('plan.stepBack')"))
    expect(on).to_have_attribute("aria-label", page.evaluate("t('plan.stepNext')"))
    if not browser_context_args.get("has_touch"):  # where a mouse is, the arrow written on each (the maintainer)
        expect(back.locator(".key-hint")).to_have_text("\u2190")
        expect(on.locator(".key-hint")).to_have_text("\u2192")
        expect(back).to_have_attribute("aria-keyshortcuts", "ArrowLeft")
        expect(on).to_have_attribute("aria-keyshortcuts", "ArrowRight")
    # the countdown's first step has not begun: neither the buttons nor the arrows go anywhere
    expect(back).to_be_disabled()
    expect(on).to_be_disabled()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("Work.idx") == -1
    page.evaluate("() => { phase = 'race'; cdT = -1; }")
    _frames(page, 3)
    expect(page.locator("#tVal")).to_have_text("120")
    on.click()
    page.evaluate("drawFrame(200)")
    expect(page.locator("#tVal")).to_have_text("250")
    said = page.evaluate("t('plan.stepToastW', { n: 2, what: stepWhat(Work.steps[1]) })")
    expect(page.locator("#toast")).to_have_text(said)
    _frames(page, 3)
    assert page.evaluate("told[told.length - 1]") == 250  # the trainer holds the step gone to
    # Space after the click pauses the ride, and presses no step again; the pause's window over the buttons, the arrows
    # take none either (review)
    page.keyboard.press(" ")
    expect(page.locator("#pauseM")).to_be_visible()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("Work.idx") == 1
    page.keyboard.press(" ")
    expect(page.locator("#pauseM")).to_be_hidden()
    # the demo's slider in hand: the arrows take the steps, and the slider stays where it was
    slider = page.locator("#demoP")
    slider.focus()
    before = slider.input_value()
    page.keyboard.press("ArrowRight")
    page.evaluate("drawFrame(200)")
    assert page.evaluate("Work.idx") == 2
    assert slider.input_value() == before
    expect(on).to_be_disabled()  # the last step: none past it
    page.keyboard.press("ArrowRight")
    assert page.evaluate("Work.idx") == 2
    page.keyboard.press("ArrowLeft")  # within the step's first 5 s: the step before
    assert page.evaluate("[Work.idx, Math.round(Work.t)]") == [1, 300]
    page.keyboard.press("ArrowLeft")
    assert page.evaluate("[Work.idx, Math.round(Work.t)]") == [0, 0]
    assert slider.input_value() == before
    page.keyboard.press("Control+ArrowRight")  # not a step
    assert page.evaluate("Work.idx") == 0


@pytest.mark.parametrize("size", [(360, 740), (320, 640), (844, 390)])
@pytest.mark.django_db(transaction=True)
def test_the_step_s_buttons_stand_still_and_take_a_finger_on_a_phone_in_kazakh(page: Page, live_server, size):
    """The step's plate keeps its size and the buttons their place from step to step -- on a short screen too, where the
    time left is not shown --, each button answering a finger across 44 px, inside the screen. A 320 px phone is not a
    focus (the interface skill): there only nothing spills over, and the time left may take a line more."""
    _trainer_in_its_menu(page, live_server, "kk")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.evaluate(_STEPS)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; }")
    _frames(page, 1)
    seen = page.evaluate(
        """() => { const at = s => { const r = document.querySelector(s).getBoundingClientRect();
                       return [r.x, r.y, r.width, r.height].map(Math.round); };
            const places = [];
            for (let k = 0; k < 3; k++) {
                if (k) Work.next();
                drawFrame(200); places.push(['#target', '#stepBack', '#stepNext'].map(at));
            }
            // a finger 21 px from a button's middle either way still presses it
            const reach = ['#stepBack', '#stepNext'].map(s => {
                const b = document.querySelector(s), r = b.getBoundingClientRect();
                const x = r.x + r.width / 2, y = r.y + r.height / 2;
                return [[x - 21, y], [x + 21, y], [x, y - 21], [x, y + 21]].every(([px, py]) =>
                    b.contains(document.elementFromPoint(px, py))); });
            const box = at('#target');
            return { places, reach, page: document.scrollingElement.scrollWidth, right: box[0] + box[2] };
        }"""
    )
    places = seen["places"] if size[0] > 320 else [[[x, w] for x, _y, w, _h in step] for step in seen["places"]]
    assert places[1:] == places[:1] * 2, seen["places"]
    assert seen["reach"] == [True, True], seen
    assert seen["page"] == size[0] and seen["right"] <= size[0], seen


@pytest.mark.parametrize("size", [(768, 1024), (724, 1000)])
@pytest.mark.django_db(transaction=True)
def test_on_an_upright_tablet_the_step_s_plate_keeps_to_its_column_clear_of_the_steps_list(
    page: Page, live_server, size
):
    """Between the steps' list and the map the column is 300 px wide: the widest time left -- a ramp's, with a
    cadence, in Kazakh -- kept on one line beside the steps' buttons ran 14 px under the list (review, 2026-12-22); it
    takes two lines there, the plate its size from step to step."""
    _trainer_in_its_menu(page, live_server, "kk")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.evaluate(
        _STEPS.replace("steps: [{ min: 5, w: 120", "steps: [{ min: 12, w: 120").replace(
            "{ min: 3, w: 250, w2: 250, cad: 95 }", "{ min: 10, w: 150, w2: 280, cad: 100 }"
        )
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; }")
    _frames(page, 1)
    seen = page.evaluate(
        """() => { const at = s => { const r = document.querySelector(s).getBoundingClientRect();
                       return [r.left, r.right, r.height].map(Math.round); };
            const steps = [];
            for (let k = 0; k < 3; k++) {
                if (k) Work.next();
                drawFrame(200);
                const sub = document.querySelector('#tSub');
                steps.push({ box: at('#target'), cut: sub.scrollWidth > sub.clientWidth });
            }
            return { steps, list: at('#planList'), column: at('#hudTop') };
        }"""
    )
    box, list_, column = seen["steps"][0]["box"], seen["list"], seen["column"]
    assert column[0] <= box[0] and box[1] <= column[1] and list_[1] <= box[0], seen
    assert all(step == seen["steps"][0] for step in seen["steps"]) and not seen["steps"][0]["cut"], seen
