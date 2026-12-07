"""E2E: once saved, a new event opens its own page, not the calendar (issue #611).

An author who has just saved an event is usually about to share it or to come back to it. The form used to
lead to the calendar, where the event had to be found again; now its own page opens, with Edit and Clone on a
phone's first screen and the Share button beside the title.
"""

import re

import pytest
from playwright.sync_api import Page, ViewportSize, expect

from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING, inject_session

PHONE: ViewportSize = {"width": 360, "height": 740}


@pytest.mark.django_db(transaction=True)
def test_a_saved_event_opens_its_own_page(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.fill("#id_title_ru", "Saturday ride")
    page.fill("#id_date_start", f"{UPCOMING:%Y-%m-%d}")
    page.locator("#id_title_ru").evaluate("title => title.form.requestSubmit()")

    page.wait_for_url(re.compile(r"/en/calendar/\d+/$"))
    event = Competition.objects.get(title_ru="Saturday ride")
    assert page.url.endswith(f"/en/calendar/{event.pk}/")
    expect(page.locator("h1")).to_have_text("Saturday ride")
    expect(page.get_by_role("button", name="Share")).to_be_visible()
    for name in ("Edit", "Clone"):
        expect(page.locator("#event-manage").get_by_role("link", name=name, exact=True)).to_be_in_viewport()
