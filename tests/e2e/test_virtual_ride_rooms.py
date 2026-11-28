"""Riding together on the page: Start rides the linked or the member's own ride, a latecomer joins from the start."""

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
