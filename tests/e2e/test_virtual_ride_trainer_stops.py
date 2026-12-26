"""A smart trainer whose session stops by itself while the pedals stand is started again as they turn: down a descent it
paused, took the next climb's grade and held none of it, the speed on the screen falling (a rider's complaint,
2026-12-25)."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _ride_alone, trainer_page

# A trainer connected as FTMS has it, its session its own: stopped, it takes a grade (1) and holds the one it had till
# it is started. `kind`: "says" it stopped, by its status; "silent", it does not; "mute", it answers no command;
# "fails", it answers a grade or a power with Operation Failed till started. ride(watts, seconds) sends its data for
# that long, by a clock of the test's own; told(grade, wait, watts) has the page tell it the road's grade, or the power.
_TRAINER = """async kind => {
    Object.assign(globalThis, { settings: { difficulty: 100 }, toast() {}, updateModeUI() {},
        saveSettings() {} });
    let ahead = 0, t = 10; const clock = performance.now.bind(performance); performance.now = () => clock() + ahead;
    const value = bytes => ({ target: { value: new DataView(new Uint8Array(bytes).buffer) } });
    const heard = () => ({ fns: [], addEventListener(name, fn) { this.fns.push(fn); }, async startNotifications() {},
        say(bytes) { this.fns.forEach(fn => fn(value(bytes))); } });
    const point = heard(), data = heard(), status = heard();
    const held = window.held = { grade: 0, on: false, written: [] };
    point.writeValueWithResponse = async bytes => {
        const op = bytes[0]; held.written.push(op);
        if (op === 7) held.on = true;
        if (op === 0x11 && held.on) held.grade = new DataView(new Uint8Array(bytes).buffer).getInt16(3, true) / 100;
        const failed = kind === 'fails' && op !== 0 && op !== 7 && !held.on;
        if (kind !== 'mute') setTimeout(() => point.say([0x80, op, failed ? 4 : 1]), 5);
    };
    const chars = { 0x2AD9: point, 0x2AD2: data, 0x2ADA: status };
    const ftms = { async getCharacteristic(uuid) {
        const found = chars[parseInt(uuid, 16)]; if (found) return found; throw new Error('none'); } };
    const server = { async getPrimaryService(uuid) {
        if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('none'); } };
    const gatt = { async connect() { return server; } };
    const trainer = new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
    Sensors.devs.push(trainer); await trainer.connect();
    window.ride = (watts, seconds, stops) => { for (let i = 0; i < seconds * 4; i++) { ahead += 250;
        // flags: the power after the speed
        data.say([0x40, 0, 0, 0, watts & 255, watts >> 8]); }
        if (stops) { held.on = false; if (kind === 'says') status.say([2, 2]); } };
    window.told = async (grade, wait = 80, watts) => { t += 1.01; Trainer.update(t, grade, me, watts);
        await new Promise(done => setTimeout(done, wait)); };
}"""


def _with_trainer(page: Page, kind: str) -> list[str]:
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    page.evaluate(_TRAINER, kind)
    return errors


@pytest.mark.parametrize("kind", ["says", "silent", "fails"])
def test_a_trainer_that_stopped_on_a_descent_holds_the_climb_s_grade_as_the_pedals_turn(page: Page, kind: str):
    errors = _with_trainer(page, kind)
    # ridden on the flat, then down 5 % with the pedals still, the trainer stopping meanwhile; then the climb's 6 %
    page.evaluate("async () => { ride(150, 3); await told(1); ride(0, 8, true); await told(-5); }")
    # one that fails the grade is started again at once; the others say they took it
    assert page.evaluate("held.grade") == (-5 if kind == "fails" else 1)
    page.evaluate("async () => { held.written = []; ride(200, 1); await told(6); }")
    assert page.evaluate("[held.grade, held.written]") == [6, [0x11, 0x07, 0x11]]
    # started once: the grades after it go alone
    page.evaluate("async () => { held.written = []; ride(200, 1); await told(4); await told(2); }")
    assert page.evaluate("[held.grade, held.written]") == [2, [0x11, 0x11]]
    assert errors == [], errors


def test_a_grade_that_did_not_change_is_told_at_once_to_a_trainer_started_again(page: Page):
    errors = _with_trainer(page, "says")
    page.evaluate("async () => { ride(150, 3); await told(3); ride(0, 2, true); await told(3); }")
    page.evaluate("async () => { held.written = []; ride(200, 1); await told(3); }")
    assert page.evaluate("held.written") == [0x11, 0x07, 0x11]
    assert errors == [], errors


def test_a_rest_of_a_moment_starts_nothing_and_a_mute_trainer_is_only_told_the_grade(page: Page):
    errors = _with_trainer(page, "silent")
    page.evaluate(
        "async () => { ride(150, 3); await told(1); ride(0, 3); held.written = []; ride(200, 1); await told(6); }"
    )
    assert page.evaluate("held.written") == [0x11]
    page.evaluate("() => { Sensors.devs = []; }")
    assert errors == [], errors


def test_a_trainer_that_answers_nothing_is_not_kept_waiting_for_its_climb(page: Page):
    errors = _with_trainer(page, "mute")
    page.evaluate("async () => { ride(150, 3); await told(1, 2100); ride(0, 8, true); held.written = []; }")
    page.evaluate("async () => { ride(200, 1); await told(6, 2100); await told(4, 100); }")
    assert page.evaluate("held.written") == [0x11, 0x11]
    assert errors == [], errors


@pytest.mark.parametrize(("says", "watts"), [(0x11, None), (0x05, 200)])
def test_a_trainer_that_fails_every_setting_is_started_again_for_the_first_alone(page: Page, says: int, watts: int):
    errors = _with_trainer(page, "fails")
    page.evaluate(
        """async watts => { const write = Sensors.devs[0].cpt.writeValueWithResponse;
            Sensors.devs[0].ergRange = [0, 1000]; // it holds a workout's power itself
            // one that never starts: each start is taken and undone
            Sensors.devs[0].cpt.writeValueWithResponse = async bytes => { await write(bytes); held.on = false; };
            held.on = false; held.written = []; ride(200, 1);
            for (let i = 0; i < 3; i++) await told(3, 80, watts); }""",
        watts,
    )
    assert page.evaluate("[held.written, Trainer.trouble()]") == [[says, 0x07, says, says, says], "refused"]
    assert errors == [], errors
