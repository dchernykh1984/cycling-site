"""Workouts planned in intervals.icu, ridden on the trainer page by their power (issue #471, phase 2).

The plan screen lists the member's workouts and rides the one picked; a workout's steps set power,
ramps and cues; a smart trainer holds a step's power by ERG while the rider leaves ERG on.
"""

import pytest
from playwright.sync_api import Page, expect

from tests import trainer_page
from tests.e2e.test_virtual_ride import _FRAMES, _ride_alone, _trainer_in_its_menu, came_to_its_menu

_FILES = trainer_page.PAGE.parent / "virtual-ride"


def _with_bluetooth(page: Page) -> list[str]:
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=_FILES / name)
    page.evaluate(
        """() => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
        }"""
    )
    return errors


# a trainer under control that answers each command at once, as FTMS asks
_TRAINER = """range => {
    const trainer = new BLEDev({ name: 'trainer' }), sent = [];
    trainer.status = 'online'; trainer.ctrl = true; trainer.roles.add('trainer'); trainer.ergRange = range;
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
            const ftms = { async getCharacteristic(uuid) { return characteristics[parseInt(uuid, 16)] || quiet; } };
            const server = { async getPrimaryService(uuid) {
                if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('-'); } };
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
            // a minute's ramp from 100 to 200 W, then half a minute at 150 W and 90 rpm, each step's cues by its own
            // seconds (Training, FR-712-036)
            Work.start([{ min: 1, w: 100, w2: 200, cues: [{ at_s: 30, text: 'Halfway up' }] },
                        { min: 0.5, w: 150, cad: 90, cues: [{ at_s: 15, text: 'Hold it' }] }], 'Ramp');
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


def test_a_step_s_cues_are_said_at_their_seconds_whatever_their_order(page: Page):
    errors = _ride_alone(page)
    said = page.evaluate(
        """() => {
            // (review) a cue added later in the editor, listed last, waited behind the one before it
            const cues = []; rideHooks.planCue = text => cues.push([Math.round(Work.t), text]);
            const cuesListed = [{ at_s: 300, text: 'Halfway' }, { at_s: 30, text: 'Settle in' }];
            Work.start([{ min: 10, w: 150, cues: cuesListed }], 'Cues');
            for (let i = 0; i < 400 * 20; i++) Work.update(0.05, 90, 'power', 150);
            return cues;
        }"""
    )
    assert said == [[30, "Settle in"], [300, "Halfway"]], said
    assert errors == [], errors


def test_a_step_of_metres_ends_by_them_and_an_open_one_waits_for_the_rider_s_press(page: Page):
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            // 100 m at 150 W, then until the rider presses on, then half a minute (training_plan_generator's own kinds)
            Work.start([{ dist_m: 100, w: 150 }, { open: true }, { min: 0.5, w: 100 }], 'Mixed');
            const at = [];
            const ride = (seconds, metresEach) => {
                for (let i = 0; i < seconds * 20; i++) {
                    if (Work.update(0.05, 90, 'power', 150, false, metresEach)) return true;
                }
                return false;
            };
            ride(9.9, 0.5); at.push(Work.idx);   // 10 m/s: 99 m of 100
            ride(0.2, 0.5); at.push(Work.idx);   // past 100 m: the open step
            ride(60, 0.5); at.push(Work.idx);    // a minute on: it waits
            const left = Work.left(), ahead = Work.untimedAhead();
            Work.next(); at.push(Work.idx);
            const over = ride(31, 0.5);
            return { at, left, ahead, over, active: Work.active };
        }"""
    )
    assert ridden["at"] == [0, 1, 1, 2], ridden
    assert ridden["left"] is None and ridden["ahead"] is True, ridden
    assert ridden["over"] is True and ridden["active"] is False, ridden
    assert errors == [], errors


def test_an_open_last_step_is_ended_by_the_rider_s_press(page: Page):
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            // a cool-down until the rider presses on, as training_plan_generator writes one, last (review)
            let done = 0; rideHooks.planDone = () => done++;
            Work.start([{ min: 0.1, w: 150 }, { open: true }], 'Open end');
            for (let i = 0; i < 60 * 20; i++) Work.update(0.05, 90, 'power', 150);
            const before = { idx: Work.idx, can: Work.canGoOn(), active: Work.active };
            Work.next();
            return { before, done, active: Work.active, can: Work.canGoOn() };
        }"""
    )
    assert ridden["before"] == {"idx": 1, "can": True, "active": True}, ridden
    assert ridden["done"] == 1 and ridden["active"] is False and ridden["can"] is False, ridden
    assert errors == [], errors


def test_time_on_target_is_the_time_its_figure_shows_green(page: Page):
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            // 260-300 W held at 262 W, then 85-95 rpm ridden at 97, then 90 rpm alone ridden at 94 (review)
            Work.start([{ min: 1, w: 280, w2: 280, w_lo: 260, w_hi: 300 }, { min: 1, cad: 85, cad_hi: 95 },
                        { min: 1, cad: 90 }], 'Ranges');
            const ridden = [[262, 90], [0, 97], [0, 94]];
            for (let i = 0; i < 180 * 20; i++) {
                const [P, cad] = ridden[Math.max(Work.idx, 0)];
                if (Work.update(0.05, cad, 'power', P)) break;
            }
            return Work.ss.map(s => [Math.round(s.zone), Math.round(s.aimed)]);
        }"""
    )
    assert ridden == [[60, 60], [0, 60], [60, 60]], ridden
    assert errors == [], errors


@pytest.mark.django_db(transaction=True)
def test_the_line_under_a_step_names_the_next_step_in_its_own_words(page: Page, live_server):
    # (review) a gear step followed by a power step said "then undefined rpm"
    _trainer_in_its_menu(page, live_server)
    said = page.evaluate(
        """() => {
            Work.start([{ min: 1, f: 1, r: 5, cad: 90 }, { min: 1, f: 1, r: 4, cad: 95 }, { min: 1, w: 200 }], 'Mixed');
            return [stepSub(0, '1:00'), stepSub(1, '1:00')];
        }"""
    )
    assert said[0] == "1:00 left, then 95 rpm", said
    assert said[1] == "1:00 left, then 200 W", said


@pytest.mark.django_db(transaction=True)
def test_a_gear_step_s_cadence_range_is_said_whole(page: Page, live_server):
    # FR-712-036 (review): the steps' list, the line under a step and a gear step's notes showed a range's bottom alone
    _trainer_in_its_menu(page, live_server)
    said = page.evaluate(
        """() => {
            const notes = [];
            globalThis.toast = text => notes.push(text);
            Work.start([{ min: 1, f: 1, r: 5, cad: 85, cad_hi: 95 },
                        { min: 1, f: 1, r: 4, cad: 90, cad_hi: 100 }], 'Gears');
            updatePlanHUD(90, 0, 0);
            rideHooks.planSoon(Work.steps[1]);
            rideHooks.planStep(1, Work.steps[1], false);
            return { line: stepSub(0, '1:00'), list: document.querySelector('#plItems').textContent, notes };
        }"""
    )
    assert said["line"] == "1:00 left, then 90\u2013100 rpm", said
    assert "85\u201395 rpm" in said["list"] and "90\u2013100 rpm" in said["list"], said
    assert all("90\u2013100 rpm" in note for note in said["notes"]) and len(said["notes"]) == 2, said


@pytest.mark.django_db(transaction=True)
def test_an_open_step_s_line_counts_its_time_up(page: Page, live_server):
    # FR-712-036 (review): the time ridden on an open step, counted up on its plate
    _trainer_in_its_menu(page, live_server)
    said = page.evaluate(
        """() => {
            Work.start([{ open: true }, { min: 1, w: 200 }, { open: true }], 'Open');
            const s = Work.steps;
            return [stepSub(0, leftOf(s[0], null, 0, 135)), stepSub(2, leftOf(s[2], null, 0, 3725))];
        }"""
    )
    assert said == ["2:15, until you press \u23ed, then 200 W", "1:02:05, until you press \u23ed, the last step"], said


# the plan screen's own part of the page, the words and the store, and stand-ins for the rest
_PLAN_SCREEN = """
<style>.hidden{display:none}</style>
<div id="plIcu" class="hidden"><p id="plIcuHint"></p><div id="plIcuList"></div><p id="plIcuInfo"></p></div>
<figure id="plChart" class="hidden"><svg id="plChartSvg"></svg><figcaption id="plChartCap"></figcaption></figure>
"""
_LIST = [
    {"id": 8, "date": "2026-11-20", "name": "Openers", "duration_s": None},
    {"id": 9, "date": "2026-11-21", "name": "Sweet spot", "duration_s": 3600},
    {"id": 10, "date": "2026-11-21", "name": "Sent from the site", "duration_s": 1800},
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
_STEADY: list[dict] = [
    {"min": 20, "w": 200, "w2": 200, "w_lo": 190, "w_hi": 210, "cad": None, "role": "interval", "cues": []}
]
_MINE = [
    # today's, by the rider's own calendar (filled in below), one without a day, and one long past: not listed
    {
        "id": 1,
        "name": "Tempo",
        "date": None,
        "steps": _STEADY,
        "needs_ftp": False,
        "ftp_w": 250,
        "intervals_event_id": 10,
    },
    {
        "id": 2,
        "name": "My plan",
        "date": None,
        "steps": _STEADY,
        "needs_ftp": False,
        "ftp_w": 250,
        "intervals_event_id": None,
    },
    {
        "id": 3,
        "name": "Last year",
        "date": "2025-01-01",
        "steps": _STEADY,
        "needs_ftp": False,
        "ftp_w": 250,
        "intervals_event_id": None,
    },
]
_READY = [
    {
        "id": 5,
        "group": "ftp_test",
        "order": 1,
        "name": {"ru": "Ramp", "kk": "Ramp", "en": "Ramp"},
        "steps": [{"min": 1, "w": 100, "w2": 100, "cad": None, "cues": []}],
        "needs_ftp": False,
        "ftp_w": None,
    },
    {
        "id": 6,
        "group": "base",
        "order": 1,
        "name": {"ru": "Threshold", "kk": "Threshold", "en": "Threshold"},
        "steps": [],
        "needs_ftp": True,
        "ftp_w": None,
    },
]


def _plan_screen(
    page: Page, member: bool = True, connected: bool = True, workout_fails: bool = False, behind: bool = False
) -> list[str]:
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content(_PLAN_SCREEN)
    for name in ("text/ru.js", "text/kk.js", "text/en.js", "js/page.js", "js/i18n.js", "js/helpers.js"):
        page.add_script_tag(path=_FILES / name)
    page.evaluate(
        """({ member, connected, list, workout, fails, mine, ready, behind }) => {
            globalThis.asked = [];
            globalThis.settings = {}; globalThis.phase = 'menu';
            // an app newer than its site: no Training there yet
            globalThis.renderStartSum = () => {}; globalThis.siteBehind = feature => behind && feature === 'training';
            globalThis.saveSettings = () => store.set('settings', settings);
            globalThis.Records = { me: { authenticated: member, intervals_connected: connected } };
            const d = new Date(), two = n => String(n).padStart(2, '0');
            mine[0].date = d.getFullYear() + '-' + two(d.getMonth() + 1) + '-' + two(d.getDate()); // the rider's today
            globalThis.Site = { unconfirmed: () => false, get: async path => {
                asked.push(path);
                if (path === '/training/ready') return ready;
                if (path === '/training/workouts') return mine;
                if (path.startsWith('/intervals/workouts?')) return list;
                if (fails) throw new Error('The site cannot be reached.');
                return workout;
            } };
        }""",
        {
            "member": member,
            "connected": connected,
            "list": _LIST,
            "workout": _WORKOUT,
            "fails": workout_fails,
            "mine": _MINE,
            "ready": _READY,
            "behind": behind,
        },
    )
    page.add_script_tag(path=_FILES / "js" / "workout.js")
    page.add_script_tag(path=_FILES / "js" / "workouts.js")
    page.evaluate("() => loadPlanLists()")
    return errors


def test_an_app_newer_than_its_site_says_why_the_site_s_workouts_are_missing(page: Page):
    # FR-712-035 (review): a new app on a site without Training said only that there were no workouts
    errors = _plan_screen(page, behind=True)
    expect(page.locator("#plIcuList")).to_contain_text(page.evaluate("t('plan.siteBehind')"))
    assert not any(path.startswith("/training/") for path in page.evaluate("asked")), page.evaluate("asked")
    assert errors == [], errors


def test_the_plan_screen_lists_the_member_s_workouts_intervals_icu_s_and_the_ready_ones(page: Page):
    errors = _plan_screen(page)
    names = page.locator("#plIcuList button.route b")
    # the member's own in their eight days and the undated; intervals.icu's but the site's own sent there
    expect(names).to_have_text(["Tempo", "My plan", "Openers", "Sweet spot"])
    assert page.evaluate("planWaits()") is True  # nothing picked: no plan ride starts
    page.locator("#plIcuList button.route", has_text="Tempo").click()
    ride = page.evaluate("planToRide()")
    assert ride["name"] == "Tempo" and ride["from"] == {"workout_id": 1} and ride["steps"][0]["w_lo"] == 190, ride
    # an intervals.icu workout: its cues go to the step they fall in
    page.locator("#plIcuList button.route", has_text="Sweet spot").click()
    expect(page.locator("#plIcuInfo")).to_contain_text("Sweet spot")
    ride = page.evaluate("planToRide()")
    assert ride["steps"][1]["cues"] == [{"at_s": 0, "text": "Hold it"}] and ride["steps"][0]["cues"] == [], ride
    assert page.evaluate("settings.planPick") == {"src": "icu", "id": 9}
    # the ready ones behind their button, by group; one by FTP with none greyed
    page.get_by_role("button", name=page.evaluate("t('plan.readyOpen')")).click()
    expect(page.locator("#plIcuList button.route", has_text="Ramp")).to_be_enabled()
    expect(page.locator("#plIcuList button.route", has_text="Threshold")).to_be_disabled()
    assert errors == [], errors


@pytest.mark.parametrize(
    "who, offered", [("not connected", 1), ("connected", 0), ("not on this site", 0), ("guest", 0)]
)
def test_the_plan_screen_offers_intervals_icu_to_a_member_who_has_not_connected_it(page: Page, who: str, offered: int):
    """Its workouts showed only once it was connected: a member looking for their plan here never learnt of it (the
    maintainer, 2026-12-26)."""
    errors = _plan_screen(page, member=who != "guest", connected=who == "connected")
    page.evaluate(
        "on => { Records.accountUrl = '/kk/accounts/profile/'; Records.me.intervals_available = on; renderIcu(); }",
        who != "not on this site",
    )
    link = page.locator("#plIcuList a")
    expect(link).to_have_count(offered)
    if offered:
        expect(link).to_have_attribute("href", "/kk/accounts/profile/#service-intervals")
        expect(page.locator("#plIcuList p", has=page.locator("a"))).to_have_text(
            page.evaluate("t('plan.fromIcu') + ' ' + t('connect.icuLink')")
        )
    assert errors == [], errors


def test_a_workout_that_did_not_load_says_why_and_holds_the_start(page: Page):
    errors = _plan_screen(page, workout_fails=True)
    page.locator("#plIcuList button.route", has_text="Sweet spot").click()
    # the reason, a whole sentence, leaves its full stop to the one it stands in
    said = page.evaluate("t('icu.pickFailed', { name: 'Sweet spot', msg: 'The site cannot be reached' })")
    expect(page.locator("#plIcuInfo")).to_have_text(said)
    assert page.evaluate("planWaits()") is True
    # another one is one tap away
    page.locator("#plIcuList button.route", has_text="My plan").click()
    assert page.evaluate("planWaits()") is False
    assert errors == [], errors


def test_a_guest_rides_the_ready_workouts_alone(page: Page):
    errors = _plan_screen(page, member=False, connected=False)
    expect(page.locator("#plIcuList button.route b")).to_have_text(["Ramp", "Threshold"])
    assert page.evaluate("asked") == ["/training/ready"]
    expect(page.locator("#plIcuHint")).to_have_text(page.evaluate("t('plan.pickGuest')"))
    # (review) a guest's list is always open: a heading over it, not a button that folds nothing
    expect(page.locator("#plIcuList button[aria-expanded]")).to_have_count(0)
    expect(page.locator("#plIcuList button.route", has_text="Threshold")).to_contain_text(
        page.evaluate("t('plan.needsSignIn')")
    )
    page.locator("#plIcuList button.route", has_text="Ramp").click()
    assert page.evaluate("planToRide().from") == {"ready_id": 5}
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
            trainer.status = 'online'; trainer.ctrl = true; trainer.roles.add('trainer');
            trainer.ergRange = [0, 2000];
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
    # the page's own reads of its workout lists answered first: one answering late redrew the plan this sets (review)
    page.wait_for_load_state("networkidle")
    page.evaluate("() => { asleepS = Infinity; drawFrame(16); }")  # the page's clock is the test's
    came_to_its_menu(page)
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
            // each step's cues by its own seconds (Training, FR-712-036)
            Work.start([{ min: 1, w: 100, cues: [{ at_s: 30, text: 'warm' }] },
                        { min: 1, w: 200, cues: [{ at_s: 0, text: 'go' }, { at_s: 30, text: 'hold' }] },
                        { min: 1, w: 300, cues: [{ at_s: 0, text: 'easy' }] }], 'Steps');
            const ride = s => { for (let i = 0; i < s * 20; i++) Work.update(0.05, 90, 'power', Work.target()); };
            const at = () => [Work.idx, Math.round(Work.st), Work.target()]; // the seconds into the step under way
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
        [1, 0, 200],
        [1, 1, 200],
        [0, 0, 100],
        [0, 40, 100],
        [0, 0, 100],
        [2, 0, 300, False],
        [2, 0, 300],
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
    page.keyboard.press("ArrowLeft")  # within the step's first 5 s: the step before, from its own start
    assert page.evaluate("[Work.idx, Math.round(Work.st)]") == [1, 0]
    page.keyboard.press("ArrowLeft")
    assert page.evaluate("[Work.idx, Math.round(Work.st)]") == [0, 0]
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


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("picked", "where"),
    [
        ("{ src: 'icu', id: 9 }", "res.fromIcu"),
        ("{ src: 'site', id: 1 }", "res.fromSite"),
        ("{ src: 'site', id: 2 }", "res.fromIcu"),  # brought to the site from there
        ("{ src: 'ready', id: 3 }", "res.fromReady"),
    ],
)
def test_a_finished_workout_is_named_with_where_it_is_from(page: Page, live_server, picked: str, where: str):
    """(audit, 2026-12-24) The results said every workout was from intervals.icu, the site's own too."""
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function(
        "Train.ready !== null", polling=100
    )  # the page's own list, come later, took the test's place
    page.evaluate(
        """picked => {
            const steps = [{ min: 1, w: null, w2: null, cad: null }];
            const own = { steps, name: 'Ramp', date: null, needs_ftp: false };
            Records.me = { authenticated: true, intervals_connected: true };
            Icu.plan = { name: 'Ramp', ftp: null, cues: [], steps };
            Train.list = [{ ...own, id: 1, source: 'composed' }, { ...own, id: 2, source: 'intervals' }];
            Train.ready = [{ ...own, id: 3, name: { en: 'Ramp' }, group: 'base' }];
            settings.mode = 'plan'; settings.planPick = picked;
            startRace();
        }""",
        page.evaluate(f"({picked})"),
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; drawFrame(200); }")
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resSub")).to_contain_text("Ramp")
    expect(page.locator("#resSub")).to_contain_text(page.evaluate(f"'(' + t('{where}') + ')'"))
