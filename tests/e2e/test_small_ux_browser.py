"""Small things of the pages a person meets, as a browser shows them (audit, 2026-12-24)."""

import pytest
from playwright.sync_api import Page, ViewportSize, expect

from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING

PHONE: ViewportSize = {"width": 360, "height": 740}


@pytest.fixture
def open_event(db, organizer):
    return Competition.objects.create(
        title_ru="Ride",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
    )


@pytest.mark.django_db(transaction=True)
def test_the_arrows_stay_under_the_finger_when_a_period_takes_two_lines(page: Page, live_server):
    """They went up and down with the lines of the period's name."""
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/ru/calendar/list/?date_from=2026-12-26&date_to=2026-12-27")
    arrow, label = page.locator("[data-period-step='1']"), page.locator("#period-label")
    tops, heights = set(), set()
    for _ in range(6):
        # a skin's own font comes after its page, and the wider one before it put more lines over the arrows
        page.evaluate("() => document.fonts.ready")
        tops.add(round(arrow.evaluate("b => b.getBoundingClientRect().top")))
        heights.add(round(label.evaluate("b => b.getBoundingClientRect().height")))
        with page.expect_navigation():
            arrow.click()
    assert len(heights) > 1, "no label of these weeks takes two lines any more"
    assert len(tops) == 1, tops


@pytest.mark.django_db(transaction=True)
def test_the_menu_marks_the_calendar_whichever_tab_was_open_last(page: Page, live_server, open_event):
    """Its link leads to the list or the map once one was open, and no section was marked then."""
    marked = page.locator(".navbar-nav .nav-link[aria-current='page']")
    for tab in ("", "list/", "map/"):
        page.goto(f"{live_server.url}/en/calendar/{tab}")
        page.goto(f"{live_server.url}/en/calendar/{open_event.pk}/")
        expect(marked).to_have_count(1)
        expect(marked).to_have_text("Calendar")
