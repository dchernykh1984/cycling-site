"""E2E tests for proposing a venue while submitting a competition (issue #111).

After picking a city the user can open a "propose a new venue" box that includes a
mini-map: clicking the map sets the coordinates. Picking an existing venue from the
dropdown hides the box and restores the propose button.
"""

import datetime
import re

import pytest
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from locations.models import Location
from tests.e2e.conftest import UPCOMING, choose_place, inject_session


def _tree():
    country = Location.add_root(name="KZ", name_ru="KZ", name_kk="KZ", name_en="KZ")
    region = country.add_child(name="Region", name_ru="Region", name_kk="Region", name_en="Region")
    city = region.add_child(name="Almaty", name_ru="Almaty", name_kk="Almaty", name_en="Almaty")
    city.add_child(name="Velodrome", name_ru="Velodrome", name_kk="Velodrome", name_en="Velodrome")
    return country, region, city


def _open_city(page, live_server):
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    choose_place(page, "city", "Almaty")


@pytest.mark.django_db(transaction=True)
def test_propose_box_with_minimap_appears_and_sets_coords(page: Page, live_server, organizer):
    _tree()
    inject_session(page, live_server, organizer)
    _open_city(page, live_server)
    # The venue map is always visible now (issue #118) and initialised (leaflet-container).
    expect(page.locator("#venue-map")).to_have_class(re.compile(r"leaflet-container"))
    expect(page.locator("#add-venue-btn")).to_be_visible()
    page.click("#add-venue-btn")
    expect(page.locator("#new-venue-box")).to_be_visible()
    # While proposing, clicking an empty spot on the map fills the latitude/longitude fields.
    page.click("#venue-map", position={"x": 110, "y": 110})
    expect(page.locator("#new-venue-lat")).not_to_have_value("")
    expect(page.locator("#new-venue-lng")).not_to_have_value("")


@pytest.mark.django_db(transaction=True)
def test_selecting_existing_venue_hides_propose_box(page: Page, live_server, organizer):
    _tree()
    inject_session(page, live_server, organizer)
    _open_city(page, live_server)
    page.click("#add-venue-btn")
    expect(page.locator("#new-venue-box")).to_be_visible()
    choose_place(page, "venue", "Velodrome")
    expect(page.locator("#new-venue-box")).to_be_hidden()
    expect(page.locator("#add-venue-btn")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_new_venue_is_named_in_each_language_and_set_aside_whole(page: Page, live_server, organizer):
    _tree()
    inject_session(page, live_server, organizer)
    _open_city(page, live_server)
    page.click("#add-venue-btn")
    names = {"#new-venue-name": "Park RU", "#new-venue-name-kk": "Park KK", "#new-venue-name-en": "Park EN"}
    for field, text in names.items():
        page.fill(field, text)
    # Picking an existing venue sets the proposal aside, every language of its name with it.
    choose_place(page, "venue", "Velodrome")
    for field in names:
        expect(page.locator(field)).to_have_value("")


@pytest.mark.django_db(transaction=True)
def test_a_name_in_another_language_asks_for_the_russian_one_before_sending(page: Page, live_server, organizer):
    _tree()
    inject_session(page, live_server, organizer)
    _open_city(page, live_server)
    page.click("#add-venue-btn")
    russian = page.locator("#new-venue-name")
    expect(russian).not_to_have_attribute("required", "")
    page.fill("#new-venue-name-en", "Park EN")
    expect(russian).to_have_attribute("required", "")
    page.fill("#new-venue-name-en", "")
    expect(russian).not_to_have_attribute("required", "")


def _save(page: Page) -> None:
    page.locator("form[enctype='multipart/form-data'] button[type='submit']").last.click()


@pytest.mark.django_db(transaction=True)
def test_a_proposed_venue_comes_back_with_a_refused_save_and_is_saved_with_the_next(page: Page, live_server, organizer):
    # the menus and the proposal were empty after any error, and the next save published the event with no place (audit,
    # 2026-12-24)
    _tree()
    inject_session(page, live_server, organizer)
    _open_city(page, live_server)
    page.fill("#id_title_ru", "Ride")
    page.fill("#id_date_start", UPCOMING.isoformat())
    page.fill("#id_date_end", (UPCOMING - datetime.timedelta(days=3)).isoformat())
    page.click("#add-venue-btn")
    page.fill("#new-venue-name", "New park")
    page.fill("#new-venue-lat", "43.25")
    page.fill("#new-venue-lng", "76.95")
    _save(page)
    expect(page.locator("#new-venue-box")).to_be_visible()
    expect(page.locator("#loc-city .loc-pick-text")).to_have_text("Almaty")
    expect(page.locator("#new-venue-name")).to_have_value("New park")
    page.fill("#id_date_end", UPCOMING.isoformat())
    _save(page)
    page.wait_for_url(re.compile(r"/ru/calendar/\d+/$"))
    assert Competition.objects.get(location__name_ru="New park", location__lat="43.25", location__lng="76.95")


@pytest.mark.django_db(transaction=True)
def test_an_edit_keeps_the_venue_picked_through_a_refused_save(page: Page, live_server, organizer):
    # the old place came back with the error and was saved with the next press: riders sent to the wrong start (audit)
    _country, _region, city = _tree()
    stadium = city.add_child(name="Stadium", name_ru="Stadium", name_kk="Stadium", name_en="Stadium")
    event = Competition.objects.create(
        title_ru="Ride",
        date_start=UPCOMING,
        status=Competition.Status.APPROVED,
        submitted_by=organizer,
        location=Location.objects.get(name="Velodrome"),
    )
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/{event.pk}/edit/")
    choose_place(page, "venue", "Stadium")
    page.fill("#id_date_end", (UPCOMING - datetime.timedelta(days=3)).isoformat())
    _save(page)
    expect(page.locator("#loc-venue .loc-pick-text")).to_have_text("Stadium")
    page.fill("#id_date_end", "")
    _save(page)
    page.wait_for_url(re.compile(rf"/ru/calendar/{event.pk}/$"))
    event.refresh_from_db()
    assert event.location == stadium


@pytest.mark.django_db(transaction=True)
def test_a_wrong_point_of_a_proposal_set_aside_does_not_stop_the_save(page: Page, live_server, organizer):
    # left in the folded box, it made "Save" do nothing: the browser had nowhere to show its message (audit)
    _tree()
    inject_session(page, live_server, organizer)
    _open_city(page, live_server)
    page.fill("#id_title_ru", "Ride")
    page.fill("#id_date_start", UPCOMING.isoformat())
    page.click("#add-venue-btn")
    page.fill("#new-venue-lat", "143")
    choose_place(page, "venue", "Velodrome")
    _save(page)
    page.wait_for_url(re.compile(r"/ru/calendar/\d+/$"))
    assert Competition.objects.get(location__name="Velodrome")


@pytest.mark.django_db(transaction=True)
def test_an_admins_correction_keeps_the_place_still_waiting_for_review(page: Page, live_server, organizer, admin_user):
    # the form did not know the place of another's proposal, so a word put right in the title wiped it (audit)
    _country, _region, city = _tree()
    venue = Location.propose_venue(city, "New park", submitted_by=organizer)
    event = Competition.objects.create(title_ru="Ride", date_start=UPCOMING, submitted_by=organizer, location=venue)
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/calendar/{event.pk}/edit/")
    expect(page.locator("#loc-venue .loc-pick-text")).to_have_text("New park")
    page.fill("#id_title_ru", "Ride to the park")
    _save(page)
    page.wait_for_url(re.compile(rf"/ru/calendar/{event.pk}/$"))
    event.refresh_from_db()
    assert (event.title_ru, event.location) == ("Ride to the park", venue)
