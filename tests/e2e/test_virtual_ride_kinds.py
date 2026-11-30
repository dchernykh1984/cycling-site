"""How the virtual ride page names each kind of ride (the maintainer, 2026-11-30): a workout, a free ride, a ride
together, a group race, a time trial -- in its history, in the list of who is riding where, and on a ride's results."""

import json

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_cooldown import _riding


def _row(n: int, kind: str = "race", group_kind: str | None = None, group_mode: str | None = None) -> dict:
    """A saved ride as the site lists it."""
    return {
        "id": n, "finished_at": f"2026-11-2{n}T10:00:00Z", "kind": kind, "route": "center", "duration_s": 900,
        "avg_speed_kmh": 30, "avg_power_w": 200, "place": None, "field_size": None, "power_source": "measured",
        "wind_ms": 0, "wind_from_deg": 0, "group_kind": group_kind, "group_mode": group_mode,
    }  # fmt: skip


@pytest.mark.django_db(transaction=True)
def test_the_history_names_a_group_ride_as_its_card_did(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    # newest first, as the site lists them
    rides = [_row(5, group_kind="race", group_mode="itt"), _row(4, group_kind="race", group_mode="group"),
             _row(3, group_kind="ride", group_mode="group"), _row(2, "plan"), _row(1)]  # fmt: skip
    shown = page.evaluate(
        """rides => {
            const SUMMARY = { rides: 5, distance_km: 50, elevation_m: 0, time_s: 4500, routes: [], peaks: {} };
            Records.data = Object.assign(recordsFromServer(SUMMARY, rides, null), { owner: null });
            renderRecords();
            return [...document.querySelectorAll('#recHist li > span:nth-child(2)')].map(s => s.textContent);
        }""",
        rides,
    )
    words = page.evaluate("['hist.itt', 'hist.group', 'hist.ride', 'hist.plan'].map(k => t(k) + routeName('center'))")
    # a race alone says nothing before its route
    assert shown == [*words, page.evaluate("routeName('center')")], json.dumps(shown, ensure_ascii=False)


@pytest.mark.django_db(transaction=True)
def test_who_rides_where_says_what_their_group_is(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    rider = {"name": "B", "status": "ride", "route": "center", "mode": "race", "group_id": None}
    online = [
        {**rider, "user_id": 1, "group_id": 7, "group_kind": "ride", "group_mode": "group"},
        {**rider, "user_id": 2, "group_id": 8, "group_kind": "race", "group_mode": "group"},
        {**rider, "user_id": 3, "group_id": 9, "group_kind": "race", "group_mode": "itt"},
        {**rider, "user_id": 4, "mode": "plan"},
        {**rider, "user_id": 5},
    ]
    shown = page.evaluate(
        """online => {
            MP.status = 'on'; MP.online = online; renderMP();
            return [...document.querySelectorAll('.mp-chip small')].map(s => s.textContent);
        }""",
        online,
    )
    route = page.evaluate("routeName('center')")
    words = page.evaluate("['where.ride', 'where.group', 'where.itt', 'where.plan', 'where.race'].map(k => t(k))")
    assert shown == [f"{w}: {route}" for w in words], json.dumps(shown, ensure_ascii=False)


@pytest.mark.django_db(transaction=True)
def test_only_a_whole_route_ridden_once_sets_its_time_on_the_page(page: Page, live_server):
    # a ride together on a loop, ended anywhere, or a race of an event's laps rode other than the route once
    _trainer_in_its_menu(page, live_server)
    told = page.evaluate(
        """() => {
            Records.data = Records.empty();
            const ride = { id: 'r', date: Date.now(), route: 'center', time: 300, dist: 2, avgSpeed: 24, avgPower: 200,
                           real: true, demo: false, maxSpeed: 40, gain: 10, place: 1, of: 1, char: settings.char };
            const part = Records.add({ ...ride, whole: false }, []).news;
            const once = Records.add({ ...ride, time: 900, avgSpeed: 8 }, []).news;
            const route = Records.data.routes.center;
            return { part, once, time: route.time, avgSpeed: route.avgSpeed, attempts: route.attempts,
                     first: t('rec.first', { t: fmtTime(900) }) };
        }"""
    )
    assert told["part"] == [] and told["once"] == [told["first"]], told
    assert (told["time"], told["avgSpeed"], told["attempts"]) == (900, 8, 1), told


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_ends_with_no_place_and_is_kept_as_one(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    page.evaluate(
        """() => { bots.push({ name: 'B', s: world.S0 + 10, v: 5, finishT: null, color: 0xff0000, human: true,
                               remote: true, uid: 2, group: '' });
                   me.s = world.S0 + 500; me.stats.dist = 500; }"""
    )
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    shown = page.evaluate(
        """() => ({ sub: $('#resSub').textContent, title: $('#resTitle').textContent, route: world.route.name,
                    places: [...document.querySelectorAll('#resList li > span:first-child')].map(s => s.textContent),
                    kept: (({ place, of, held, whole }) => ({ place, of, held, whole }))(Records.data.history[0]),
                    finish: tr('res.finish') })"""
    )
    # nor a place among those still riding, settled as they finish
    assert (shown["sub"], shown["title"]) == (shown["route"] + ".", shown["finish"]), shown
    assert shown["places"] == ["", ""], shown
    assert shown["kept"] == {"place": 1, "of": 1, "held": "ride", "whole": False}, shown


@pytest.mark.django_db(transaction=True)
def test_the_history_says_where_a_ride_from_further_on_started(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    shown = page.evaluate(
        """ride => {
            const SUMMARY = { rides: 1, distance_km: 8, elevation_m: 0, time_s: 900, routes: [], peaks: {} };
            Records.data = Object.assign(recordsFromServer(SUMMARY, [ride], null), { owner: null });
            renderRecords();
            return [$('#recHist li > span:nth-child(2)').textContent,
                    routeName('center') + ', ' + t('sum.startKm', { km: kmWords(2000) })];
        }""",
        {**_row(1), "start_m": 2000},
    )
    assert shown[0] == shown[1], shown
