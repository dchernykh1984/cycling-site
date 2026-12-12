"""E2E for the participants' rating (issue #436): the Ratings tab opens on the organizers and switches to the
participants; on a phone, in all three languages, every control takes a tap and nothing scrolls sideways; the
filters change the list."""

import datetime

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from calendar_app.models import Competition, Discipline, DisciplineCategory
from event_photos.models import IssuedBib
from protocols.models import Protocol
from ratings.models import AgeGroup, RatingGroup
from registrations.models import CompetitionRegistration

RIDDEN = datetime.date.today() - datetime.timedelta(days=5)
RIDERS = [("Dana", "Kim", "F"), ("Ivan", "Petrov", "M"), ("Oleg", "Sidorov", "M"), ("Aru", "Nurlanova", "F")]


@pytest.fixture
def riders(db):
    """A race rated in its group, its four finishers tied to their entries by their bibs."""
    xco = Discipline.objects.create(name="XCO", category=DisciplineCategory.objects.create(name="Cycling"))
    RatingGroup.objects.create(name_ru="MTB", name_kk="MTB", name_en="MTB").disciplines.set([xco])
    AgeGroup.objects.create(name_ru="Adults", name_kk="Adults", name_en="Adults", age_from=None, age_to=None)
    race = Competition.objects.create(
        title_ru="Race", title_en="Race", date_start=RIDDEN, status=Competition.Status.APPROVED
    )
    race.disciplines.set([xco])
    born = datetime.date(1990, 1, 1)
    people, rows = [], []
    for place, (first, last, sex) in enumerate(RIDERS, start=1):
        user = User.objects.create_user(
            username=f"rider{place}",
            email=f"rider{place}@test.local",
            password="testpass123!",
            first_name=first,
            last_name=last,
            gender=sex,
            birth_date=born,
        )
        entry = CompetitionRegistration.objects.create(
            competition=race, user=user, first_name=first, last_name=last, gender=sex, birth_date=born
        )
        IssuedBib.objects.create(competition=race, registration=entry, bib=str(place))
        rows.append({"cells": {"place": str(place), "bib": str(place), "name": f"{last} {first}"}})
        people.append(user)
    columns = [
        {"id": "place", "label": "Place", "role": "place"},
        {"id": "bib", "label": "Bib", "role": "bib"},
        {"id": "name", "label": "Name", "role": "name"},
    ]
    Protocol.objects.create(
        competition=race,
        protocol_type="absolute",
        is_live=False,
        document={"schema": 1, "sections": [{"type": "table", "columns": columns, "rows": rows}]},
    )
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
    for path, controls in (
        (
            "/ratings/participants/",
            ".ratings-parts .btn, .rating-filters .form-select, .rating-filters .btn, "
            ".participant-ratings .list-group-item",
        ),
        (f"/ratings/participants/u{riders[0].pk}/", ".rating-races .list-group-item"),
    ):
        page.set_viewport_size({"width": 360, "height": 800})
        page.goto(f"{live_server.url}/{lang}{path}")
        assert not _sideways(page), path
        found = page.locator(controls).all()
        assert found, (path, controls)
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
    page.locator("label[for='rating-sex-F']").click()
    page.get_by_role("button", name="Show").click()
    expect(names).to_have_text(["Kim Dana", "Nurlanova Aru"])
