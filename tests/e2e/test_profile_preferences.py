"""Calendar defaults in the profile, as a member sets them."""

import re

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from calendar_app.models import Competition
from locations.models import Location
from tests.e2e.conftest import inject_session


def _member():
    return User.objects.create_user(
        username="e2e_prefs", email="e2e_prefs@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )


@pytest.mark.django_db(transaction=True)
def test_event_types_are_picked_from_a_dropdown_like_the_rest(page: Page, live_server, race_event_type):
    member = _member()
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/accounts/profile/edit/")

    # The same control as directions and locations, not a row of checkboxes.
    expect(page.locator("input[type=checkbox][name=preferred_event_types]")).to_have_count(0)
    page.locator("#pe-btn-1").click()
    page.locator(f"#pe-menu-1 input.mf-item[value='{race_event_type.pk}']").check()
    page.locator("form button[type=submit].btn-primary").click()

    expect(page).to_have_url(f"{live_server.url}/ru/accounts/profile/")
    assert list(member.preferred_event_types.values_list("pk", flat=True)) == [race_event_type.pk]

    page.goto(f"{live_server.url}/ru/accounts/profile/edit/")
    expect(page.locator("#pe-btn-1")).to_contain_text("Race")


@pytest.mark.django_db(transaction=True)
def test_each_menu_is_named_by_its_level(page: Page, live_server, location_tree, road_category):
    """All four menus of places said "Preferred locations, All" to a screen reader."""
    inject_session(page, live_server, _member())
    page.goto(f"{live_server.url}/en/accounts/profile/edit/")
    levels = {"pd-btn": ["Direction", "Discipline"], "pl-btn": ["Country", "Region", "City", "Location"]}
    for menu, names in levels.items():
        for number, name in enumerate(names, start=1):
            expect(page.locator(f"#{menu}-{number}")).to_have_accessible_name(f"{name} All")


@pytest.mark.django_db(transaction=True)
def test_a_direction_is_saved_with_the_discipline_chosen_in_it(page: Page, live_server, road_category, road_discipline):
    """As the calendar's filter sends them: the ticked direction stays saved, and the discipline wins."""
    member = _member()
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/accounts/profile/edit/")
    page.locator("#pd-btn-1").click()
    page.locator(f"#pd-menu-1 input.mf-item[value='{road_category.pk}']").check()
    page.locator("#pd-btn-2").click()
    page.locator(f"#pd-menu-2 input.mf-item[value='{road_discipline.pk}']").check()
    page.locator("form button[type=submit].btn-primary").click()

    expect(page).to_have_url(f"{live_server.url}/ru/accounts/profile/")
    assert list(member.preferred_directions.values_list("pk", flat=True)) == [road_category.pk]
    assert list(member.preferred_disciplines.values_list("pk", flat=True)) == [road_discipline.pk]


@pytest.mark.django_db(transaction=True)
def test_a_preferred_venue_is_typed_in_without_its_city_and_comes_back_alone(page: Page, live_server, location_tree):
    """The calendar's place filter: a venue is found at once, saved, and shown ticked on its own."""
    member = _member()
    venue = location_tree["real"]
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/accounts/profile/edit/")
    page.locator("#pl-btn-4").click()
    page.locator("#pl-menu-4 .mf-search").fill("velo")
    page.locator(f"#pl-menu-4 input.mf-item[value='{venue.pk}']").check()
    page.locator("form button[type=submit].btn-primary").click()

    expect(page).to_have_url(f"{live_server.url}/ru/accounts/profile/")
    assert list(member.preferred_locations.values_list("pk", flat=True)) == [venue.pk]

    page.goto(f"{live_server.url}/ru/accounts/profile/edit/")
    expect(page.locator("#pl-btn-4")).to_contain_text("Velodrome")
    expect(page.locator("#pl-btn-3 .mf-text")).to_have_class(re.compile(r"\btext-muted\b"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("answer", [None, "window.sitePlaces = [{"], ids=["refused", "cut off"])
def test_the_list_of_places_did_not_load_and_no_place_kept_is_wiped(
    page: Page, live_server, location_tree, kz_competition, answer
):
    """(review) The profile saved then lost the places its member prefers, a place an administrator corrected became a
    country, and an event repeated was published with no place, all unsaid."""
    member, venue = _member(), location_tree["real"]
    member.preferred_locations.set([venue])
    admin = User.objects.create_user(username="admin", email="admin@example.com", password="x", role=User.Role.ADMIN)
    page.route(
        "**/places.js*",
        lambda route: route.fulfill(body=answer, content_type="text/javascript") if answer else route.abort(),
    )
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/edit/")
    expect(page.locator("#places-failed")).to_be_visible()
    page.locator("form button[type=submit].btn-primary").click()
    expect(page).to_have_url(f"{live_server.url}/en/accounts/profile/")
    assert list(member.preferred_locations.all()) == [venue]

    inject_session(page, live_server, admin)
    page.goto(f"{live_server.url}/en/locations/{venue.pk}/edit/")
    expect(page.locator("#places-failed")).to_be_visible()
    page.locator("#id_name_ru").fill("Trek")
    page.locator("#location-form button[type=submit]").click()
    expect(page.locator("#location-form")).to_have_count(0)
    kept = Location.objects.get(pk=venue.pk)
    assert (kept.name_ru, kept.depth, kept.path) == ("Trek", venue.depth, venue.path)
    page.goto(f"{live_server.url}/en/locations/add/")  # a new one would have been a country
    expect(page.locator("#places-failed")).to_be_visible()
    expect(page.locator("#location-form button[type=submit]")).to_be_disabled()

    page.goto(f"{live_server.url}/en/calendar/{kz_competition.pk}/edit/")
    expect(page.locator("#loc-city")).to_contain_text(re.compile(r"\w"))  # its own place, which the page brings
    for level in page.locator(".loc-pick > button").all():
        expect(level).to_be_disabled()  # taken off by hand, it was kept all the same (review)
    page.goto(f"{live_server.url}/en/calendar/submit/?clone={kz_competition.pk}")
    expect(page.locator("#places-failed")).to_be_visible()
    page.locator("form[enctype] button[type=submit]").last.click()
    expect(page.locator("form[enctype]")).to_have_count(0)
    copy = Competition.objects.exclude(pk=kz_competition.pk).get()
    assert copy.location_id == kz_competition.location_id


@pytest.mark.django_db(transaction=True)
def test_every_region_of_a_country_ticked_is_saved_as_the_country(page: Page, live_server, location_tree):
    """(the maintainer, 2026-12-04) "All" under a few countries kept every city of them: the profile listed a few
    hundred places and the calendar opened on an address too long to be served. A level whole under the one above
    says no more, and is saved as that one, as the calendar's filter sends it."""
    member = _member()
    kz = location_tree["kz"]
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/accounts/profile/edit/")
    page.locator("#pl-btn-1").click()
    page.locator(f"#pl-menu-1 input.mf-item[value='{kz.pk}']").check()
    page.locator("#pl-btn-2").click()
    page.locator("#pl-menu-2 input.mf-all").check()
    page.locator("form button[type=submit].btn-primary").click()

    expect(page).to_have_url(f"{live_server.url}/ru/accounts/profile/")
    assert list(member.preferred_locations.values_list("pk", flat=True)) == [kz.pk]


@pytest.mark.django_db(transaction=True)
def test_a_tick_past_the_places_limit_is_taken_back_and_the_menu_says_so(page: Page, live_server, location_tree):
    """(the maintainer, 2026-12-04) "limit how many boxes can be ticked, and say so plainly": every town of a region
    ticked counts as the region, and one taken off it leaves 101 towns, past the limit -- the box stays ticked, the
    menu it was unticked in says why, and nothing else on the page moves."""
    from calendar_app.place_filter import MAX_FILTER_PLACES

    member = _member()
    region = location_tree["region"]
    towns = [region.add_child(name=f"Town {k}", name_ru=f"Town {k}") for k in range(MAX_FILTER_PLACES + 2)]
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/edit/")
    page.locator("#pl-btn-1").click()
    page.locator(f"#pl-menu-1 input.mf-item[value='{location_tree['kz'].pk}']").check()
    page.locator("#pl-btn-2").click()
    page.locator(f"#pl-menu-2 input.mf-item[value='{region.pk}']").check()
    page.locator("#pl-btn-3").click()
    page.locator("#pl-menu-3 input.mf-all").check()
    # the last town, at the foot of the menu scrolled down to it: the words right under it (review, 2026-12-04: at
    # the top of the menu they went unseen)
    town = page.locator(f"#pl-menu-3 input.mf-item[value='{towns[-1].pk}']")
    town.click()  # to untick it: the page ticks it back

    expect(town).to_be_checked()
    said = page.locator(f"#pl-menu-3 li:has(input[value='{towns[-1].pk}']) + li.mf-limit")
    expect(said).to_have_text(f"At most {MAX_FILTER_PLACES} places: pick their region or country instead.")
    expect(said).to_be_in_viewport()


@pytest.mark.django_db(transaction=True)
def test_a_filter_saved_past_the_places_limit_can_be_narrowed(page: Page, live_server, location_tree):
    """(review, 2026-12-04) a filter saved past the limit before it came in, taken back whole, sprang back from every
    untick: one that takes places off goes through, one that adds is taken back."""
    from calendar_app.place_filter import MAX_FILTER_PLACES

    member = _member()
    region = location_tree["region"]
    towns = [region.add_child(name=f"Town {k}", name_ru=f"Town {k}") for k in range(MAX_FILTER_PLACES + 3)]
    member.preferred_locations.set(towns[: MAX_FILTER_PLACES + 2])
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/edit/")
    page.locator("#pl-btn-3").click()
    first = page.locator(f"#pl-menu-3 input.mf-item[value='{towns[0].pk}']")
    first.click()
    expect(first).not_to_be_checked()
    page.locator("#pl-menu-3 .mf-search").fill(f"Town {MAX_FILTER_PLACES + 2}")
    added = page.locator(f"#pl-menu-3 input.mf-item[value='{towns[MAX_FILTER_PLACES + 2].pk}']")
    added.click()
    expect(added).not_to_be_checked()
