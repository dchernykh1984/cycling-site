"""E2E: the event form asks for the link preview's picture right after the descriptions (issue #611).

The picture a chat shows beside a link is what a repeated ride most often changes. It used to sit below the
documents, near the foot of a long form; now it follows the descriptions and their preview lines, before the
dates, on the form for a new event and on the edit form alike.
"""

import pytest
from playwright.sync_api import Page, ViewportSize

from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING, inject_session

PHONE: ViewportSize = {"width": 360, "height": 740}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("form", ["submit", "edit"])
def test_the_picture_is_asked_right_after_the_descriptions(page: Page, live_server, organizer, form):
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    if form == "submit":
        page.goto(f"{live_server.url}/en/calendar/submit/")
    else:
        event = Competition.objects.create(
            title_ru="Saturday ride", date_start=UPCOMING, status=Competition.Status.APPROVED, submitted_by=organizer
        )
        page.goto(f"{live_server.url}/en/calendar/{event.pk}/edit/")

    def top(locator) -> float:
        box = locator.bounding_box()
        assert box is not None
        return box["y"]

    picture = top(page.locator("label[for='id_preview_image']"))
    # below the language tabs with the descriptions and the preview lines, above everything else
    assert top(page.locator(".tab-content")) < picture
    assert picture < top(page.locator("label[for='id_date_start']"))
    assert picture < top(page.get_by_role("heading", name="Documents"))
