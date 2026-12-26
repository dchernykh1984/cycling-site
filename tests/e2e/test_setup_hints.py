"""The setup hint (issue #319), as a visitor and a member meet it."""

import datetime

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from calendar_app.models import Competition
from registrations.models import CompetitionRegistration
from tests.e2e.conftest import inject_session


@pytest.mark.django_db(transaction=True)
def test_a_visitor_is_asked_to_sign_in_and_cannot_wave_it_away(page: Page, live_server):
    page.goto(f"{live_server.url}/ru/calendar/list/")
    hint = page.locator("#setup-hint")
    expect(hint).to_be_visible()
    expect(hint.locator("form")).to_have_count(0)
    expect(hint.locator(".btn-close")).to_have_count(0)
    hint.locator("a.btn-primary").click()
    expect(page).to_have_url(f"{live_server.url}/ru/accounts/login/?next=%2Fru%2Fcalendar%2Flist%2F")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_two_ways_in_stay_side_by_side(page: Page, live_server, lang: str):
    """ "Create account" alone went under the words, "Log in" left at their end (Kazakh, 1280 px, 2026-12-26)."""
    page.goto(f"{live_server.url}/{lang}/virtual-ride/")
    for width in (768, 1024, 1200, 1280, 1440):
        page.set_viewport_size({"width": width, "height": 800})
        boxes = page.evaluate("[...document.querySelectorAll('#setup-hint .btn')].map(b => b.getBoundingClientRect())")
        assert len(boxes) == 2, boxes
        middles = [box["top"] + box["bottom"] for box in boxes]
        assert abs(middles[0] - middles[1]) <= 2, (width, boxes)


@pytest.mark.django_db(transaction=True)
def test_a_member_turns_one_reminder_off_and_meets_the_next(page: Page, live_server):
    member = User.objects.create_user(
        username="e2e_rider", email="e2e_rider@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/calendar/list/")
    hint = page.locator("#setup-hint")
    expect(hint).to_have_attribute("data-hint", "preferences")

    # A dismissed confirmation keeps the reminder: closing it must be deliberate.
    page.once("dialog", lambda dialog: dialog.dismiss())
    hint.locator("button[type=submit]").click()
    expect(hint).to_have_attribute("data-hint", "preferences")

    page.once("dialog", lambda dialog: dialog.accept())
    hint.locator("button[type=submit]").click()
    expect(page.locator("#setup-hint")).to_have_attribute("data-hint", "registration_data")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("skin", ["orange", "light"])
def test_got_it_under_a_refused_entry_is_hit_by_a_finger(page: Page, live_server, skin):
    """(review) 31 px high on a phone in the default skin, the line's only button."""
    member = User.objects.create_user(
        username="e2e_rider", email="e2e_rider@test.local", role=User.Role.PARTICIPANT, theme=skin
    )
    race = Competition.objects.create(
        title_ru="RaceZ", date_start=datetime.date(2030, 5, 10), status=Competition.Status.APPROVED, submitted_by=member
    )
    entry = CompetitionRegistration.objects.create(
        competition=race,
        user=member,
        first_name="Ann",
        last_name="Lee",
        birth_date=datetime.date(1990, 1, 1),
        is_rejected=True,
        rejection_unread=True,
    )
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/ru/news/")
    button = page.locator("#refused-entry .btn")
    box = button.bounding_box()
    assert box is not None and box["height"] >= 43.5, box  # Firefox gives 43.99999 for its 44
    button.click()
    expect(page.locator("#refused-entry")).to_have_count(0)
    entry.refresh_from_db()
    assert not entry.rejection_unread
