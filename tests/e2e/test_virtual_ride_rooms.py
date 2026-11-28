"""Riding together on the page: Start rides the linked or the member's own ride, a latecomer joins from the start,
and a race's rules keep apart -- not drawn, not drafting -- whom they keep apart, or show a time trial's as ghosts."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a ride on the page's lobby: started `ago` seconds ago (negative: to come), the member in it or not
_LISTED = """([ago, member, kind]) => {
    MP.status = 'on'; MP.offset = 0; Records.me = Object.assign({}, Records.me, { user_id: 7, authenticated: true });
    MP.groups = [{ id: 31, kind, route: 'center', route_name: 'Center', host: { user_id: 2, name: 'Org' },
        is_host: false, is_member: member, members: member ? [{ user_id: 7, name: 'Me' }] : [], cancelled: false,
        wind_ms: 0, wind_from_deg: 0, start_at: new Date(Date.now() - ago * 1000).toISOString(), mode: 'group',
        loop: true }];
    const joined = () => Object.assign({}, MP.groups[0], { is_member: true, members: [{ user_id: 7, name: 'Me' }] });
    Site.post = async path => path.endsWith('/join') ? joined()
        : ({ online: [], groups: MP.groups, riders: [], server_now: new Date().toISOString() });
    renderMP();
}"""


@pytest.mark.django_db(transaction=True)
def test_start_rides_the_member_s_own_ride_rather_than_leaving_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.evaluate(_LISTED, [-120, True, "ride"])
    said = page.evaluate("t('sum.groupRide')")
    expect(page.locator("#startSum")).to_contain_text(said[1:])
    # another route picked: the line names the ride's own, which Start rides
    name = page.evaluate(
        "() => { routeSel = ROUTES.find(r => r.id !== 'center').id; renderStartSum(); "
        "return ROUTES.find(r => r.id === 'center').name; }"
    )
    expect(page.locator("#startSum b")).to_have_text(name)
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("groupRide && groupRide.gid") == 31


@pytest.mark.django_db(transaction=True)
def test_a_member_s_ride_under_way_is_joined_from_its_card_and_start_and_gathering_are_theirs_again(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.evaluate(_LISTED, [600, True, "ride"])
    # ridden and left, or never come to: not the ride Start rides, nor one that keeps them from gathering another
    assert page.evaluate("[mpMyGroup() || null, mpStartTarget()]") == [None, None]
    expect(page.locator('.mp-group[data-gid="31"] .go')).to_have_text(page.evaluate("t('mp.joinLate')"))
    expect(page.locator("#mpCreate")).to_be_enabled()


@pytest.mark.django_db(transaction=True)
def test_a_latecomer_joins_a_ride_under_way_from_its_start_their_time_running_from_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.evaluate(_LISTED, [600, False, "ride"])
    card = page.locator('.mp-group[data-gid="31"]')
    go = card.locator(".go")
    expect(go).to_have_text(page.evaluate("t('mp.joinLate')"))
    expect(card.locator(".act")).to_be_hidden()
    expect(card.locator("small")).to_contain_text(page.evaluate("t('mp.going')"))
    go.click()
    page.wait_for_function(
        "groupRide && groupRide.gid === 31 && (phase === 'countdown' || phase === 'race')", polling=100
    )
    page.evaluate("() => { for (let i = 0; i < 3; i++) drawFrame(100); }")
    # on the line, the time already run since the start: the latecomer stood there, brakes on
    late = page.evaluate("() => [phase, Math.round(raceT), me.s === world.S0 || me.s - world.S0 < 1]")
    assert late[0] == "race" and 595 <= late[1] <= 610 and late[2], late


_RIDERS = """groups => {
    MP.riders = groups.map((g, i) => ({ user_id: 50 + i, name: 'R' + i, route: world.route.id, distance_m: me.s + 5 + i,
        lane_m: me.lane, speed_ms: 8, power_w: 200, cadence_rpm: 90, age_s: 0, group: g }));
    mpSyncRemotes(); return bots.map(b => [b.name, !!b.ghost]);
}"""


def _racing(page: Page, rules: dict):
    page.evaluate(
        "rules => { const at = Date.now() + 60e3; groupRide = { gid: 9, startAt: at, raceAt: at, wind: null,"
        " kind: 'race', race: rules, order: {} }; routeSel = 'center'; startRace(); }",
        rules,
    )
    page.wait_for_function("phase === 'countdown'", polling=100)


@pytest.mark.django_db(transaction=True)
def test_categories_riding_apart_and_a_time_trial_s_riders_see_none_of_the_others(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _racing(page, {"event": None, "mode": "itt", "draftBetween": True, "me": None, "ghosts": False})
    assert page.evaluate(_RIDERS, ["", ""]) == []
    page.evaluate("startMenu()")
    # a race whose categories ride apart: the other category is not on the road at all
    _racing(
        page, {"event": {"id": 1}, "mode": "group", "draftBetween": False, "me": {"group": "Elite"}, "ghosts": False}
    )
    assert page.evaluate(_RIDERS, ["Elite", "Masters"]) == [["R0", False]]


@pytest.mark.django_db(transaction=True)
def test_the_race_setup_says_whether_categories_ride_together_and_offers_their_gap_only_then(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    expect(page.locator("#mpRaceDraftL")).to_have_text(page.evaluate("t('mp.raceTogether')"))
    expect(page.locator("#mpRaceGapL")).to_be_visible()
    page.uncheck("#mpRaceDraft")
    expect(page.locator("#mpRaceGapL")).to_be_hidden()
    body = page.evaluate("() => { $('#mpRaceGap').value = '120'; return mpRace({ start_in_s: 60 }); }")
    assert (body["draft_between_groups"], body["group_gap_s"]) == (False, 0), body


@pytest.mark.django_db(transaction=True)
def test_a_time_trial_s_others_may_ride_as_ghosts_that_leave_no_wake_said_so_on_the_screen(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _racing(page, {"event": None, "mode": "itt", "draftBetween": True, "me": None, "ghosts": False})
    page.evaluate("drawFrame(200)")
    expect(page.locator("#ghostBanner")).to_be_hidden()
    page.evaluate("startMenu()")
    _racing(page, {"event": None, "mode": "itt", "draftBetween": True, "me": None, "ghosts": True})
    assert page.evaluate(_RIDERS, ["", ""]) == [["R0", True], ["R1", True]]
    # see-through, and no wake behind them
    opacity = page.evaluate("riderModels.get(bots[0]).g.children.find(o => o.isMesh).material.opacity")
    assert opacity == pytest.approx(0.35)
    assert page.evaluate("wakeOf(me, bots[0])") == 0
    page.evaluate("drawFrame(200)")
    expect(page.locator("#ghostBanner")).to_have_text(page.evaluate("t('hud.ittGhosts')"))


@pytest.mark.django_db(transaction=True)
def test_a_time_trial_s_setup_offers_its_ghosts(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    expect(page.locator("#mpRaceGhostsL")).to_be_hidden()
    page.select_option("#mpRaceMode", "itt")
    expect(page.locator("#mpRaceGhostsL")).to_have_text(page.evaluate("t('mp.raceGhosts')"))
    page.check("#mpRaceGhosts")
    assert page.evaluate("mpRace({ start_in_s: 60 }).show_ghosts") is True


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["kk", "ru", "en"])
def test_the_ghosts_banner_fits_a_320_px_phone_in_every_language(page: Page, live_server, lang):
    page.set_viewport_size({"width": 320, "height": 640})
    _trainer_in_its_menu(page, live_server, lang)
    _racing(page, {"event": None, "mode": "itt", "draftBetween": True, "me": None, "ghosts": True})
    page.evaluate("drawFrame(200)")
    banner = page.locator("#ghostBanner")
    expect(banner).to_be_visible()
    fit = page.evaluate(
        "() => { const e = $('#ghostBanner'), r = e.getBoundingClientRect(); "
        "return [e.scrollWidth <= e.clientWidth, r.left >= 0, r.right <= innerWidth, r.height < 80]; }"
    )
    assert fit == [True, True, True, True], fit
