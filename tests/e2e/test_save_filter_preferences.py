"""Saving the calendar filter into preferences (issue #322), as a member uses it."""

import contextlib
import re
import time

import pytest
from django.utils import translation
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, expect

from accounts.models import User
from calendar_app.place_filter import MAX_FILTER_PLACES, too_many_text
from tests.e2e.conftest import inject_session, open_filter_panel
from tests.e2e.contrast import legibility


def _member(**extra):
    return User.objects.create_user(
        username="e2e_saver", email="e2e_saver@test.local", password="testpass123!", role=User.Role.PARTICIPANT, **extra
    )


def _saved_types(user, timeout=10.0):
    """The member's saved event types, once the browser's request has landed."""
    deadline = time.monotonic() + timeout
    while True:
        saved = set(user.preferred_event_types.values_list("pk", flat=True))
        if saved or time.monotonic() > deadline:
            return saved
        time.sleep(0.2)


@pytest.mark.django_db(transaction=True)
def test_the_button_saves_the_filter_and_the_next_visit_opens_with_it(page: Page, live_server, race_event_type):
    race = race_event_type
    member = _member()
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/calendar/list/?event_type={race.pk}")
    open_filter_panel(page)

    button = page.locator("#save-filter-btn")
    button.click()
    expect(button).to_be_disabled()
    assert _saved_types(member) == {race.pk}

    page.goto(f"{live_server.url}/ru/calendar/list/")
    open_filter_panel(page)
    expect(page).to_have_url(re.compile(rf"event_type={race.pk}"))


@pytest.mark.django_db(transaction=True)
def test_the_button_still_reads_once_it_has_saved(page: Page, live_server, race_event_type):
    """Disabled, the button says the filter is saved: in the skin the suite runs in, that must still read.

    3:1 rather than 4.5:1, as a disabled control is drawn faded; Dark UBT drew it in Lux's near-black.
    """
    inject_session(page, live_server, _member())
    page.goto(f"{live_server.url}/ru/calendar/list/?event_type={race_event_type.pk}")
    open_filter_panel(page)
    button = page.locator("#save-filter-btn")
    button.click()
    expect(button).to_be_disabled()
    page.mouse.move(0, 0)
    button.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished.catch(() => {})))")
    assert legibility(button) >= 3


@pytest.mark.django_db(transaction=True)
def test_with_always_save_a_change_on_the_calendar_is_kept(page: Page, live_server, race_event_type):
    race = race_event_type
    member = _member(autosave_filters=True)
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/calendar/?reset=1")
    expect(page.locator("#save-filter-btn")).to_have_count(0)
    page.wait_for_load_state("load")

    open_filter_panel(page)
    page.locator("#et-btn-1").click()
    page.locator(f"#et-menu-1 input.mf-item[value='{race.pk}']").check()
    assert _saved_types(member) == {race.pk}


@pytest.mark.django_db(transaction=True)
def test_with_always_save_reset_clears_the_saved_filter(page: Page, live_server, race_event_type):
    race = race_event_type
    member = _member(autosave_filters=True)
    member.preferred_event_types.add(race)
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/calendar/list/?event_type={race.pk}")
    open_filter_panel(page)
    page.wait_for_load_state("load")
    page.locator("a[href*='reset=1']").click()
    page.wait_for_url(re.compile(r"reset=1"))
    deadline = time.monotonic() + 10
    while member.preferred_event_types.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not member.preferred_event_types.exists()


@pytest.mark.django_db(transaction=True)
def test_with_always_save_reset_clears_the_filter_even_when_the_save_is_slow(page: Page, live_server, race_event_type):
    """A browser may drop a request still in flight as the page goes: reset waits for its save."""
    race = race_event_type
    member = _member(autosave_filters=True)
    member.preferred_event_types.add(race)
    held = []
    page.route("**/accounts/preferences/filters/", lambda route: held.append(route))
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/calendar/list/?event_type={race.pk}")
    open_filter_panel(page)
    page.wait_for_load_state("load")
    page.locator("a[href*='reset=1']").click()
    page.wait_for_timeout(500)  # the server is slow to answer the save
    for route in held:
        # the page left without it, if it did not wait: then the save never reaches the server
        with contextlib.suppress(PlaywrightError):
            route.continue_()
    page.wait_for_url(re.compile(r"reset=1"))
    deadline = time.monotonic() + 10
    while member.preferred_event_types.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not member.preferred_event_types.exists()


def _towns(location_tree):
    """Places past the places limit: towns of one region, the region itself not whole."""
    region = location_tree["region"]
    return [region.add_child(name=f"Town {k}", name_ru=f"Town {k}") for k in range(MAX_FILTER_PLACES + 2)]


@pytest.mark.django_db(transaction=True)
def test_with_always_save_places_saved_past_the_limit_outlive_a_change_of_another_filter(
    page: Page, live_server, race_event_type, location_tree
):
    """(review, 2026-12-04) a filter saved past the places limit before it came in opens the calendar on every place:
    the first change of any filter there saved its places -- none -- over the member's."""
    race = race_event_type
    member = _member(autosave_filters=True)
    member.preferred_locations.set(_towns(location_tree))
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/calendar/")
    page.wait_for_load_state("load")
    open_filter_panel(page)
    page.locator("#et-btn-1").click()
    page.locator(f"#et-menu-1 input.mf-item[value='{race.pk}']").check()
    assert _saved_types(member) == {race.pk}
    assert member.preferred_locations.count() == MAX_FILTER_PLACES + 2


@pytest.mark.django_db(transaction=True)
def test_the_button_says_why_the_site_refuses_a_filter_past_the_places_limit(page: Page, live_server, location_tree):
    """(review, 2026-12-04) a link past the places limit, made before it came in, opens the page; saving it was refused
    without a word."""
    ids = ",".join(str(town.pk) for town in _towns(location_tree))
    inject_session(page, live_server, _member())
    page.goto(f"{live_server.url}/en/calendar/list/?location={ids}")
    open_filter_panel(page)
    page.locator("#save-filter-btn").click()
    with translation.override("en"):
        expect(page.locator("#save-filter-error")).to_have_text(too_many_text())
    expect(page.locator("#save-filter-btn")).to_be_enabled()


@pytest.mark.django_db(transaction=True)
def test_with_always_save_a_link_past_the_places_limit_saves_the_rest_and_says_why(
    page: Page, live_server, race_event_type, location_tree
):
    """(review, 2026-12-05) a link past the places limit, made before it came in: every change there was refused
    whole, and nothing said so."""
    race = race_event_type
    member = _member(autosave_filters=True)
    ids = ",".join(str(town.pk) for town in _towns(location_tree))
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/calendar/?location={ids}")
    page.wait_for_load_state("load")
    open_filter_panel(page)
    page.locator("#et-btn-1").click()
    page.locator(f"#et-menu-1 input.mf-item[value='{race.pk}']").check()
    with translation.override("en"):
        expect(page.locator("#save-filter-error")).to_have_text(too_many_text())
    assert _saved_types(member) == {race.pk}
    assert not member.preferred_locations.exists()
