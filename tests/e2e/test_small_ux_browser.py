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
        tops.add(round(arrow.evaluate("b => b.getBoundingClientRect().top")))
        heights.add(round(label.evaluate("b => b.getBoundingClientRect().height")))
        said = label.inner_text()
        arrow.click()
        expect(label).not_to_have_text(said)
    assert len(heights) > 1, "no label of these weeks takes two lines any more"
    assert len(tops) == 1, tops
