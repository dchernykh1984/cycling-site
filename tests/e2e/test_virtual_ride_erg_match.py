"""ERG by the trainer's power or by the ride's leading power (js/ride.js ErgMatch; the maintainer, 2026-12-03): by the
leading power -- a power meter's, as the member chose the power -- the trainer is told the target scaled by how its own
measure stands to the leading one over 10 s, so the leading power holds the target; a crank meter's jumps averaged out,
the scale kept within 0.7..1.3, nothing measured below 50 W."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a workout of one 200 W step on a trainer that holds a power, and a power meter beside it; `ride(seconds, own, lead)`
# rides at the trainer's own power and the leading one (a list of the leading powers is ridden in turn, a frame each),
# a frame every 0.1 s, and says what the trainer was told last
_WORKOUT = """(by) => {
    window.told = [];
    const trainer = { ctrl: true, ergRange: [0, 2000], status: 'online', roles: new Set(['trainer', 'power']),
                      powerV: 0, at: { p: 0 },
                      setPower: async w => { told.push(w); return true; }, setGrade: async () => true };
    const legs = { lead: 0, k: 0 };
    Sensors.trainer = () => trainer; Sensors.crank = () => 85;
    Sensors.power = () => Array.isArray(legs.lead) ? legs.lead[legs.k++ % legs.lead.length] : legs.lead;
    window.ride = async (seconds, own, lead) => {
        trainer.powerV = own; legs.lead = lead;
        for (let k = 0; k < seconds * 10; k++) { trainer.at.p = performance.now(); drawFrame(100); await null; }
        return told[told.length - 1];
    };
    Records.me = { authenticated: true, intervals_connected: true };
    settings.mode = 'plan'; settings.planIcu = 9; settings.erg = true; settings.ergBy = by;
    Icu.plan = { name: 'Steady', ftp: 250, cues: [], steps: [{ min: 30, w: 200, w2: 200, cad: null }] };
    startRace();
}"""


def _workout(page: Page, live_server, by: str) -> None:
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_WORKOUT, by)
    page.wait_for_function("phase === 'countdown'", polling=100)


# the trainer's own power and the leading one fed straight to ErgMatch, `seconds` of them a tenth of a second apart, the
# leading power a list ridden in turn; the power the trainer is told for the step's 200 W then
_MATCHED = """([seconds, own, lead]) => {
    const trainer = { status: 'online', roles: new Set(['trainer', 'power']), powerV: own, at: { p: 0 } };
    Sensors.trainer = () => trainer; ErgMatch.reset(); settings.ergBy = 'lead';
    for (let k = 0; k < seconds * 10; k++) {
        trainer.at.p = performance.now(); Sensors.power = () => Array.isArray(lead) ? lead[k % lead.length] : lead;
        ErgMatch.update(k / 10);
    }
    return ErgMatch.told(200);
}"""


@pytest.mark.django_db(transaction=True)
def test_erg_by_the_trainer_tells_it_the_target_as_before(page: Page, live_server):
    _workout(page, live_server, "trainer")
    assert page.evaluate("ride(10, 190, 200)") == 200  # the countdown, three seconds of pedalling, ERG


@pytest.mark.django_db(transaction=True)
def test_erg_by_the_leading_power_tells_the_trainer_the_target_scaled_by_its_measure(page: Page, live_server):
    _workout(page, live_server, "lead")
    # the trainer reads 190 where the meter reads 200: told 190 W, and the meter holds the step's 200
    assert page.evaluate("ride(10, 190, 200)") == 190


@pytest.mark.django_db(transaction=True)
def test_the_scale_smooths_a_jumping_meter_is_bounded_and_waits_for_50_w(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate(_MATCHED, [12, 190, 200]) == 190
    # a crank meter jumping 150..250 about the same 200: averaged out
    assert page.evaluate(_MATCHED, [12, 190, [150, 250, 170, 230]]) == 190
    assert page.evaluate(_MATCHED, [12, 100, 200]) == 140  # 0.5 kept at 0.7
    assert page.evaluate(_MATCHED, [12, 300, 200]) == 260  # 1.5 kept at 1.3
    assert page.evaluate(_MATCHED, [12, 40, 30]) == 200  # too little to compare: the target itself
    # by the trainer, whatever the two read
    assert page.evaluate("ErgMatch.update(20), settings.ergBy = 'trainer', ErgMatch.told(200)") == 200


@pytest.mark.django_db(transaction=True)
def test_what_erg_holds_is_chosen_beside_the_trainer_and_kept(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    choice = page.get_by_label("Power for ERG", exact=True)
    expect(choice).to_have_value("trainer")
    choice.select_option("lead")
    assert page.evaluate("settings.ergBy") == "lead"
    _trainer_in_its_menu(page, live_server)
    expect(page.get_by_label("Power for ERG", exact=True)).to_have_value("lead")
