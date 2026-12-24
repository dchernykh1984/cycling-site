"""E2E for the registration category dropdown filtering by birth year.

A "2020-2025" year category must include the boundary years 2020 and 2025. The client-side filter
compared a locally-built birth date against a UTC-parsed bound, so in a timezone ahead of UTC the
lower boundary year was wrongly dropped -- this test runs the browser in Asia/Almaty (UTC+5/+6) to
reproduce that, and would fail against the old strict/UTC comparison.
"""

import datetime

import pytest
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from registrations.models import RegistrationCategory
from tests.e2e.conftest import inject_session

_CATEGORY_NAME = "Girls 2020-2025"


@pytest.fixture
def browser_context_args(browser_context_args):
    # The boundary-year bug only manifests when the browser is ahead of UTC.
    return {**browser_context_args, "timezone_id": "Asia/Almaty"}


@pytest.fixture
def year_competition(db, organizer):
    comp = Competition.objects.create(
        title_ru="Reg Boundary Race",
        date_start=datetime.date(2030, 9, 1),
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        birth_date_mode=Competition.BirthDateMode.YEAR,
    )
    RegistrationCategory.objects.create(
        competition=comp,
        name=_CATEGORY_NAME,
        male=False,
        female=True,
        birth_from=datetime.date(2020, 1, 1),
        birth_to=datetime.date(2025, 12, 31),
    )
    return comp


def _category_option(page: Page):
    return page.locator("#category-select option", has_text=_CATEGORY_NAME)


@pytest.mark.django_db(transaction=True)
def test_birth_year_boundaries_keep_category(page: Page, live_server, organizer, year_competition):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/competitions/{year_competition.pk}/register/")
    page.check("#gender_f")
    birth_year = page.locator('input[name="birth_year"]')

    # Lower boundary (the reported failing case) and upper boundary are both inclusive.
    birth_year.fill("2020")
    expect(_category_option(page)).to_have_count(1)

    birth_year.fill("2025")
    expect(_category_option(page)).to_have_count(1)

    birth_year.fill("2023")
    expect(_category_option(page)).to_have_count(1)

    # Just outside the range stays excluded.
    birth_year.fill("2019")
    expect(_category_option(page)).to_have_count(0)

    birth_year.fill("2026")
    expect(_category_option(page)).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_person_no_open_category_takes_is_told_so_under_the_menu(
    page: Page, live_server, organizer, year_competition
):
    """The menu emptied itself without a word, a mistyped year's too."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/competitions/{year_competition.pk}/register/")
    said = page.get_by_text("No open category of this event takes this gender and year of birth.")
    birth_year = page.locator('input[name="birth_year"]')
    page.check("#gender_f")
    birth_year.fill("199")  # a year half typed says nothing yet
    expect(_category_option(page)).to_have_count(1)
    expect(said).to_have_count(0)
    birth_year.fill("1990")
    expect(_category_option(page)).to_have_count(0)
    expect(said).to_be_visible()
    birth_year.fill("2023")
    expect(_category_option(page)).to_have_count(1)
    expect(said).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_list_keeps_its_first_line_in_the_pages_language(page: Page, live_server, organizer, year_competition):
    """The filter rebuilds the list: its first line stays the page's own, not a Russian one on every page."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/competitions/{year_competition.pk}/register/")
    page.check("#gender_f")
    page.locator('input[name="birth_year"]').fill("2021")
    expect(_category_option(page)).to_have_count(1)
    expect(page.locator("#category-select option").first).to_contain_text("select")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", Competition.RegistrationMode.values)
def test_an_event_without_categories_takes_an_entry_from_its_page(page: Page, live_server, organizer, mode):
    # its menu stood empty and required: "Register" did nothing but "Please select an item in the list" (audit)
    event = Competition.objects.create(
        title_ru="No categories",
        date_start=datetime.date(2030, 9, 1),
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=mode,
        birth_date_mode=Competition.BirthDateMode.YEAR,
    )
    organizer.first_name, organizer.last_name = "Rider", "Tester"
    organizer.gender, organizer.birth_date = "F", datetime.date(1990, 5, 1)
    organizer.save()
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/competitions/{event.pk}/register/")
    expect(page.locator("#category-select")).to_be_hidden()
    if mode == Competition.RegistrationMode.FREE:
        page.fill("#last_name", "Tester")
        page.fill("#first_name", "Child")
        page.check("#gender_f")
        page.fill("#birth_year", "2015")
    page.locator("#registration-form button[type='submit']").click()
    page.wait_for_url(lambda url: "/register/" not in url)
    assert event.registrations.count() == 1
