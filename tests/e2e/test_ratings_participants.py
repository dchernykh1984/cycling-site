"""E2E for the participants' rating (issue #436): the Ratings tab opens on the organizers and switches to the
participants; on a phone, in all three languages, every control takes a tap and nothing scrolls sideways; the
filters change the list."""

import datetime
import re

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from calendar_app.models import Competition, Discipline, DisciplineCategory
from event_photos.models import IssuedBib
from locations.models import Location
from protocols.models import Protocol
from ratings.models import AgeGroup, RatingGroup
from registrations.models import CompetitionRegistration
from tests.e2e.conftest import inject_session

RIDDEN = datetime.date.today() - datetime.timedelta(days=5)
RIDERS = [("Dana", "Kim", "F"), ("Ivan", "Petrov", "M"), ("Oleg", "Sidorov", "M"), ("Aru", "Nurlanova", "F")]
#: Two who raced only each other: a pool of their own, which the lists link to
APART = [("Marat", "Aliev", "M"), ("Saule", "Bek", "F")]
BORN = datetime.date(1990, 1, 1)
COLUMNS = [
    {"id": "place", "label": "Place", "role": "place"},
    {"id": "bib", "label": "Bib", "role": "bib"},
    {"id": "name", "label": "Name", "role": "name"},
]


def _rider(first, last, sex):
    name = f"{first}{last}".lower()
    return User.objects.create_user(
        username=name,
        email=f"{name}@test.local",
        password="testpass123!",
        role=User.Role.PARTICIPANT,
        first_name=first,
        last_name=last,
        gender=sex,
        birth_date=BORN,
    )


def _race(discipline, venue, days_ago, finishers):
    """A rated race its ``finishers`` ended in that order, each tied to their entry by their bib."""
    race = Competition.objects.create(
        title_ru="Race",
        title_en="Race",
        date_start=RIDDEN - datetime.timedelta(days=days_ago),
        status=Competition.Status.APPROVED,
        location=venue,
    )
    race.disciplines.set([discipline])
    rows = []
    for place, user in enumerate(finishers, start=1):
        entry = CompetitionRegistration.objects.create(
            competition=race,
            user=user,
            first_name=user.first_name,
            last_name=user.last_name,
            gender=user.gender,
            birth_date=BORN,
        )
        IssuedBib.objects.create(competition=race, registration=entry, bib=str(place))
        rows.append({"cells": {"place": str(place), "bib": str(place), "name": f"{user.last_name} {user.first_name}"}})
    Protocol.objects.create(
        competition=race,
        protocol_type="absolute",
        is_live=False,
        document={"schema": 1, "sections": [{"type": "table", "columns": COLUMNS, "rows": rows}]},
    )


@pytest.fixture
def riders(db):
    """Four people who raced twice in a rated group, at a venue of a city of a region, and two who raced only each
    other -- another pool."""
    xco = Discipline.objects.create(name="XCO", category=DisciplineCategory.objects.create(name="Cycling"))
    RatingGroup.objects.create(name_ru="MTB", name_kk="MTB", name_en="MTB").disciplines.set([xco])
    AgeGroup.objects.create(name_ru="Adults", name_kk="Adults", name_en="Adults", age_from=None, age_to=None)
    venue = Location.add_root(name="Northland", name_ru="Northland", name_kk="Northland", name_en="Northland")
    for name in ("Long Valley Region", "Riverside City", "Stadium"):
        venue = venue.add_child(name=name, name_ru=name, name_kk=name, name_en=name)
    people = [_rider(*rider) for rider in RIDERS]
    _race(xco, venue, 7, [people[1], people[0], people[3], people[2]])
    _race(xco, venue, 0, people)
    _race(xco, venue, 0, [_rider(*rider) for rider in APART])
    return people


def _sideways(page: Page) -> bool:
    return page.evaluate("document.scrollingElement.scrollWidth > document.scrollingElement.clientWidth")


@pytest.mark.django_db(transaction=True)
def test_the_tab_opens_on_the_organizers_and_switches_to_the_participants(page: Page, live_server, riders):
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/ratings/")
    parts = page.locator(".ratings-parts")
    expect(parts.get_by_role("link", name="Organizers")).to_have_attribute("aria-current", "page")
    parts.get_by_role("link", name="Participants").click()
    expect(page).to_have_url(f"{live_server.url}/en/ratings/participants/")
    expect(page.locator(".ratings-parts").get_by_role("link", name="Participants")).to_have_attribute(
        "aria-current", "page"
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_every_control_takes_a_tap_and_nothing_scrolls_sideways(page: Page, live_server, riders, lang):
    small = []
    # signed in, so that the link to one's own row and the cabinet's "My ratings" are there to measure
    inject_session(page, live_server, riders[1])
    for path, controls in (
        (
            "/ratings/participants/",
            [
                ".ratings-parts .btn",
                ".rating-filters .form-select",
                ".rating-filters .btn",
                ".participant-ratings .list-group-item",
                ".rating-pools a",
                ".rating-you-link",
                "#filter-toggle",
            ],
        ),
        (f"/ratings/participants/u{riders[0].pk}/", [".rating-races .list-group-item"]),
        ("/accounts/profile/", [".my-ratings a"]),
    ):
        page.set_viewport_size({"width": 360, "height": 800})
        page.goto(f"{live_server.url}/{lang}{path}")
        assert not _sideways(page), path
        if page.locator("#filter-toggle").count():
            page.click("#filter-toggle")  # the places it folds are measured too
            expect(page.locator("#mf-btn-1")).to_be_visible()
        mine = page.locator("#ratings > summary")
        if mine.count() and not page.locator("#ratings").get_attribute("open"):
            mine.click()
        found = []
        for selector in controls:
            every = page.locator(selector).all()
            assert every, (path, selector)
            found += every
        for control in found:
            box = control.bounding_box()
            # to a tenth of a pixel: Firefox lays a 44 px line out as 43.99997
            if box and min(round(box["height"], 1), round(box["width"], 1)) < 44:
                small.append((path, control.inner_text(), box["width"], box["height"]))
        page.set_viewport_size({"width": 320, "height": 700})
        assert not _sideways(page), (path, 320)
    assert not small, small


@pytest.mark.django_db(transaction=True)
def test_the_filters_open_the_other_sexs_list(page: Page, live_server, riders):
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/ratings/participants/?sex=M")
    names = page.locator(".participant-ratings .list-group-item a")
    expect(names).to_have_text(["Petrov Ivan", "Sidorov Oleg"])
    # the other sex is a tap away, no button to press after it
    page.locator(".rating-sex").get_by_role("link", name="Female").click()
    expect(names).to_have_text(["Kim Dana", "Nurlanova Aru"])
    # which sex is on screen can be seen in every skin: its segment is filled unlike the other's
    filled = "getComputedStyle(el).backgroundColor"
    chosen = page.locator(".rating-sex .btn.active")
    expect(chosen).to_have_text("Female")
    assert chosen.evaluate(f"el => {filled}") != page.locator(".rating-sex .btn:not(.active)").evaluate(
        f"el => {filled}"
    )


@pytest.mark.django_db(transaction=True)
def test_a_place_ticked_or_a_sport_picked_shows_its_list_at_once(page: Page, live_server, riders):
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/ratings/participants/?sex=M")
    expect(page.get_by_role("button", name="Show")).to_have_count(0)
    country = Location.objects.get(name="Northland")
    # on a phone the places are folded behind the calendar's Filters button, which counts what is in force
    expect(page.locator("#mf-btn-1")).to_be_hidden()
    page.click("#filter-toggle")
    page.click("#mf-btn-1")
    page.click(f"#mf-menu-1 input[value='{country.pk}']")
    page.wait_for_url(re.compile(rf"location={country.pk}"))
    expect(page.locator(".participant-ratings .list-group-item a")).to_have_text(["Petrov Ivan", "Sidorov Oleg"])
    # opened once, the panel stays open as the list is shown again; the place is a chip and is counted
    expect(page.locator("#mf-btn-1")).to_contain_text("Northland")
    expect(page.locator("#filter-chips .filter-chip")).to_contain_text("Northland")
    expect(page.locator("#filter-toggle .filter-count")).to_have_text("1")
    page.locator("#rating-age").select_option(label="Adults")
    page.wait_for_url(re.compile(r"age=\d+"))
    # the place stays as the age group is picked
    assert f"location={country.pk}" in page.url


@pytest.mark.django_db(transaction=True)
def test_a_list_shows_the_ratings_links_the_other_pool_and_a_card_explains_the_number(page: Page, live_server, riders):
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/ratings/participants/?sex=M")
    first = page.locator(".participant-ratings .list-group-item").first
    # the rating is said in points, with no mark after it
    expect(first.locator(".fs-5")).to_have_text(re.compile(r"^\d{3,4} points$"))
    # the man who raced only the woman of his own pool is a link away, on a scale of his own
    page.locator(".rating-pools a").click()
    expect(page.locator(".participant-ratings .list-group-item a")).to_have_text(["Aliev Marat"])
    page.goto(f"{live_server.url}/en/ratings/participants/u{riders[1].pk}/")
    expect(page.locator(".rating-standing")).to_contain_text("1 of 2 overall")
    expect(page.locator(".rating-races .list-group-item").first).to_contain_text(
        re.compile(r"Place 2 of 4, race score \d+")
    )
